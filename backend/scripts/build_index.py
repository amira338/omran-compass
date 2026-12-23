"""Build the guide text index (ChromaDB in data/index/chroma, not in git). Resumable: a guide whose file
and embedding model did not change since the last run is skipped.

Order: guides with verified requirement tables first, then the other verified guides, then the collected ones.
Pages without a text layer (scanned or blank) and pages whose font map is broken are reported; no OCR here.

Run from backend/:
    python -m scripts.build_index                  # everything, verified first
    python -m scripts.build_index --guides MOMAH-RES-2024 RCRC-T5.2-v2.0
    python -m scripts.build_index --budget-min 15  # stop starting new guides after 15 minutes
    python -m scripts.build_index --rebuild        # ignore the manifest
"""
import argparse
import ctypes
import json
import re
import sys
import time
from pathlib import Path

from app.core.config import settings
from app.ingest.versioning import load_registry
from app.rag.chunking import chunk_page, embedding_text, page_status

MANIFEST = settings.chroma_dir.parent / "build_manifest.json"


def peak_ram_mb() -> float | None:
    """Peak working set of this process (Windows); None elsewhere."""
    if sys.platform != "win32":
        try:
            import resource
            return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        except Exception:
            return None

    class PMC(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    c = PMC()
    c.cb = ctypes.sizeof(PMC)
    k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
        return None
    return round(c.PeakWorkingSetSize / 2**20, 1)


def pages_from_text_file(path: Path) -> list[str] | None:
    """Reuse text extracted earlier (data/guides/text/<file>.txt with ===== PAGE n ===== markers)."""
    if not path.exists():
        return None
    parts = re.split(r"^===== PAGE (\d+) =====\s*$", path.read_text(encoding="utf-8"), flags=re.M)
    pages = {int(parts[i]): parts[i + 1] for i in range(1, len(parts) - 1, 2)}
    return [pages.get(n, "") for n in range(1, max(pages) + 1)] if pages else None


def pages_from_pdf(path: Path) -> list[str]:
    import fitz  # PyMuPDF

    with fitz.open(path) as doc:
        return [p.get_text("text") for p in doc]


def signature(path: Path) -> str:
    st = path.stat()
    return f"{st.st_size}:{int(st.st_mtime)}"


def order(guides):
    has_table = {p.stem for p in settings.requirements_dir.glob("*.yaml")}
    rank = lambda g: (g.guide_id not in has_table, g.status.value != "verified", g.guide_id)  # noqa: E731
    return sorted(guides, key=rank)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--guides", nargs="*", help="only these guide ids")
    ap.add_argument("--budget-min", type=float, default=None, help="do not start a new guide after this many minutes")
    ap.add_argument("--rebuild", action="store_true")
    args = ap.parse_args(argv)

    from app.rag.embedder import get_embedder
    from app.rag.store import GuideIndex

    t0 = time.time()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() and not args.rebuild else {}
    guides = [g for g in order(load_registry()) if g.file and (not args.guides or g.guide_id in args.guides)]
    embedder = get_embedder()
    index = GuideIndex(settings.chroma_dir, settings.embedding_model)
    print(f"model {settings.embedding_model} | {len(guides)} guides with a file | index {settings.chroma_dir}")

    for g in guides:
        pdf = settings.guides_raw_dir / g.file
        if not pdf.exists():
            print(f"- {g.guide_id}: file missing ({g.file}), skipped")
            continue
        sig = f"{signature(pdf)}|{settings.embedding_model}"
        if manifest.get(g.guide_id, {}).get("signature") == sig:
            print(f"= {g.guide_id}: unchanged, skipped")
            continue
        if args.budget_min and (time.time() - t0) / 60 > args.budget_min:
            print(f"budget of {args.budget_min} min reached; stopping before {g.guide_id} (run again to resume)")
            break
        tg = time.time()
        reused = pages_from_text_file(settings.guides_text_dir / (Path(g.file).stem + ".txt"))
        pages = reused or pages_from_pdf(pdf)
        chunks, empty, garbled = [], [], []
        for n, raw in enumerate(pages, start=1):
            status = page_status(raw)
            if status == "empty":
                empty.append(n)
                continue
            if status == "garbled":
                garbled.append(n)
            chunks += chunk_page(raw, guide_id=g.guide_id, version=g.version, page=n, url=g.source_url)
        index.delete_guide(g.guide_id)
        for i in range(0, len(chunks), 64):
            batch = chunks[i:i + 64]
            index.add(batch, embedder.embed_passages([embedding_text(g.short_name or g.name, c.text) for c in batch]))
        secs = round(time.time() - tg, 1)
        manifest[g.guide_id] = {"signature": sig, "version": g.version, "pages": len(pages), "chunks": len(chunks),
                                "empty_pages": empty, "garbled_pages": garbled, "text_source": "text file" if reused else "pdf",
                                "seconds": secs, "with_clause": sum(c.clause is not None for c in chunks)}
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"+ {g.guide_id}: {len(pages)} pages, {len(chunks)} chunks, {len(empty)} without text, "
              f"{len(garbled)} garbled, {secs}s, peak RAM {peak_ram_mb()} MB")

    from app.rag.letters import write_fixes
    from app.rag.tables import embed_records
    ids, docs, metas = index.all()
    print(f"reversed-letter repairs: {write_fixes([(m['guide_id'], d) for d, m in zip(docs, metas)])} words")
    print(f"requirement records embedded: {embed_records(embedder)}")
    from app.rag.versions import version_info
    print(f"version fields updated on {index.set_version_fields(version_info())} chunks")
    total = round(time.time() - t0, 1)
    print(f"done in {total}s | chunks in index: {index.count()} | peak RAM {peak_ram_mb()} MB")
    manifest["_last_run"] = {"seconds": total, "peak_ram_mb": peak_ram_mb(), "chunks_total": index.count(),
                             "model": settings.embedding_model}
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
