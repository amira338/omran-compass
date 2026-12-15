"""LLM extractor: Claude reads each page image (plus its normalized text) and returns the numeric
requirements on that page, with the clause and printed page number, as structured output.

Reading the image is what makes the MoMAH guide usable: its PDF text layer is garbled.
The call goes through app.llm (LLM_PROVIDER in .env). With Claude, credentials come from
ANTHROPIC_API_KEY or `ant auth login`; with Ollama, OLLAMA_MODEL must be a vision model.
"""
from typing import Literal

from pydantic import BaseModel, Field

from app.ingest.normalize import normalize
from app.llm import LLMUnavailable, get_provider
from app.llm.usage import metered_structured

Metric = Literal["floors", "height_m", "coverage_ratio", "setback_front_m", "setback_side_m",
                 "setback_rear_m", "parking_per_unit", "ground_floor_level_m"]


class ExtractedRequirement(BaseModel):
    metric: Metric
    value: float | None = Field(description="The number as written. null if the rule is a formula; put the formula in condition.")
    operator: Literal["<=", ">=", "="]
    condition: str | None = Field(description="When it applies, in Arabic, e.g. 'المبنى بدون فناء داخلي' or 'خمس عرض الشارع'. null if unconditional.")
    building_type: str | None = Field(description="Building type the clause is about, as written, e.g. 'العمائر السكنية'.")
    article: str = Field(description="Clause / article number as printed (e.g. 'البند 2-4 فقرة 4'). If the page has no numbering, the section heading.")
    printed_page: int | None
    quote: str = Field(description="The exact Arabic sentence the value comes from, at most 30 words.")


class PageExtraction(BaseModel):
    requirements: list[ExtractedRequirement]


SYSTEM = """أنت تستخرج الاشتراطات العمرانية الرقمية من صفحة واحدة من دليل رسمي.
- استخرج فقط القيم المكتوبة صراحة في الصفحة. لا تستنتج ولا تكمل من معرفتك.
- المقاييس: عدد الأدوار، الارتفاع، نسبة البناء/التغطية (كنسبة مئوية)، الارتدادات (أمامي/جانبي/خلفي بالمتر)، المواقف لكل وحدة سكنية، منسوب الدور الأرضي عن الرصيف.
- "حد أدنى/لا يقل" = >=، "حد أقصى/لا يزيد" = <=.
- النص المرفق مستخرج آلياً وقد يكون مشوهاً؛ اعتمد على الصورة عند الاختلاف.
- إذا لا توجد اشتراطات رقمية في الصفحة، أعد قائمة فارغة."""


def extract_page(provider, png_bytes: bytes, text: str, page: int) -> list[dict]:
    parsed = metered_structured(
        provider, "extraction", SYSTEM,
        f"رقم الصفحة في ملف PDF: {page}\n\nالنص المستخرج:\n{normalize(text)[:6000]}",
        PageExtraction,
        images=[png_bytes],
        max_tokens=16000,
    )
    if parsed is None:
        return []
    return [{**r.model_dump(), "page": page, "method": "llm"} for r in parsed.requirements]


def extract_pdf(pdf_path, pages: list[int] | None = None, dpi: int = 110) -> list[dict]:
    import pymupdf

    provider = get_provider()
    if not provider.is_available():
        raise LLMUnavailable(f"LLM provider '{provider.name}' is not available (missing key or not running). "
                             "Use --method rules for the deterministic extractor.")
    out = []
    with pymupdf.open(pdf_path) as doc:
        for i in pages or range(1, len(doc) + 1):
            pg = doc[i - 1]
            out += extract_page(provider, pg.get_pixmap(dpi=dpi).tobytes("png"), pg.get_text(), i)
    return out
