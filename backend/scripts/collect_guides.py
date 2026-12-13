"""Download the guides listed in data/guides/collect_manifest.json from their official URLs.

PDFs go to data/guides/raw/ (gitignored: we link to the official source, we do not redistribute).
Writes data/guides/collect_status.json: per guide ok/failed, size, sha256, page count, error.
Run:  python -m scripts.collect_guides
"""
import hashlib
import json
import sys
import time
import urllib.request

import fitz  # PyMuPDF

from app.core.config import ROOT

MANIFEST = ROOT / "data/guides/collect_manifest.json"
RAW = ROOT / "data/guides/raw"
STATUS = ROOT / "data/guides/collect_status.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) omran-compass/0.1"


def download(url: str, dest, tries: int = 3) -> None:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
            if not data.startswith(b"%PDF"):
                raise ValueError(f"not a PDF (got {data[:40]!r})")
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
            return
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(str(last))


def main():
    guides = json.loads(MANIFEST.read_text(encoding="utf-8"))["guides"]
    status = json.loads(STATUS.read_text(encoding="utf-8")) if STATUS.exists() else {}
    RAW.mkdir(parents=True, exist_ok=True)
    for g in guides:
        gid = g["guide_id"]
        if "url" not in g:
            status[gid] = {"ok": False, "error": "رابط صفحة فقط، لا يوجد رابط مباشر للملف", "page_url": g.get("page_url")}
            continue
        dest = RAW / g["file"]
        try:
            if not dest.exists():
                print(f"downloading {gid} ...", flush=True)
                download(g["url"], dest)
            data = dest.read_bytes()
            with fitz.open(dest) as doc:
                pages = doc.page_count
            status[gid] = {"ok": True, "file": g["file"], "size_mb": round(len(data) / 2**20, 1),
                           "sha256": hashlib.sha256(data).hexdigest(), "pages": pages}
            print(f"ok   {gid}: {pages} pages, {status[gid]['size_mb']} MB", flush=True)
        except Exception as e:
            status[gid] = {"ok": False, "error": str(e)[:200], "url": g["url"]}
            print(f"FAIL {gid}: {e}", flush=True, file=sys.stderr)
        STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for v in status.values() if v.get("ok"))
    print(f"done: {ok} ok, {len(status) - ok} failed")


if __name__ == "__main__":
    main()
