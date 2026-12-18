"""POST /api/ask: «اسأل البوصلة» (app/rag/ask.py).

The question travels in the request body, which no log writes (app/core/privacy.py redacts query strings
from the access log; this route has none). Nothing is stored: the history the page sends is the user's
previous questions in this conversation, used for this request only. A small in-memory rate limit per
client keeps the endpoint from being flooded; it holds request times only, never content.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.rag.ask import MAX_HISTORY, MAX_QUESTION
from app.rag.store import IndexNotBuilt

router = APIRouter()

RATE_LIMIT = 20  # requests
RATE_WINDOW_S = 60  # per this many seconds, per client
_calls: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


class HistoryTurn(BaseModel):
    role: str  # "user" | "assistant": only the user's questions are used
    text: str


class AskRequest(BaseModel):
    question: str
    scope_guide_ids: list[str] | None = None
    history: list[HistoryTurn] | None = None


def _rate_ok(client: str) -> bool:
    now = time.monotonic()
    with _lock:
        q = _calls[client]
        while q and now - q[0] > RATE_WINDOW_S:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return False
        q.append(now)
        if len(_calls) > 10_000:  # forget idle clients
            for k in [k for k, v in _calls.items() if not v]:
                del _calls[k]
        return True


@router.post("/ask")
def ask(body: AskRequest, request: Request):
    """Answer a question from the guides: answer_md with [n] markers, citations (guide, clause, page, quote),
    conflicts between guides (referred to the competent authority), status and an audit trail."""
    q = (body.question or "").strip()
    if not q:
        raise HTTPException(422, "اكتب سؤالك")
    if len(q) > MAX_QUESTION:
        raise HTTPException(422, f"السؤال أطول من {MAX_QUESTION} حرف؛ اختصره من فضلك")
    if body.scope_guide_ids is not None and len(body.scope_guide_ids) > 300:
        raise HTTPException(422, "نطاق الأدلة أكبر من المسموح")
    if not _rate_ok(request.client.host if request.client else "local"):
        raise HTTPException(429, "أسئلة كثيرة في وقت قصير؛ انتظر دقيقة ثم أعد المحاولة")
    history = [t.text for t in (body.history or []) if t.role == "user"][-MAX_HISTORY:]
    from app.rag.ask import answer
    try:
        return answer(q, body.scope_guide_ids or None, history)
    except IndexNotBuilt as e:
        raise HTTPException(503, str(e))
