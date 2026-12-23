"""Download every guide in data/guides/catalog_manifest.json from its official URL and register it.

- PDFs go to data/guides/raw/ (gitignored: we link to the official source, we do not redistribute).
- Each guide is registered in data/guides/registry.json with status "collected" (file downloaded) or
  "unavailable" (official link did not answer). Collected guides are searchable and citable; they take
  part in the numeric parcel analysis only after their requirements are extracted and verified.
- Resumable: files already on disk are not downloaded again. Run again to retry the failed ones.
- Also fills land_types for guides registered before this catalogue (derived from applies_to and area).

Run from backend/:
    python -m scripts.collect_catalog              # download + register everything
    python -m scripts.collect_catalog --only-register
    python -m scripts.collect_catalog --limit 10   # first 10 not-yet-downloaded files (quick test)
"""
import argparse
import hashlib
import json
import sys
import time

from app.core.config import ROOT
from app.core.schemas import Guide, GuideScope, GuideStatus, ProjectType
from app.ingest.versioning import load_registry, save_registry
from scripts.collect_guides import download

CATALOG = ROOT / "data/guides/catalog_manifest.json"
STATUS = ROOT / "data/guides/catalog_status.json"
RAW = ROOT / "data/guides/raw"

# land types used for analysis (project types the engine knows) vs. library tags
TO_PROJECT = {"residential": ProjectType.residential, "commercial": ProjectType.commercial, "mixed": ProjectType.mixed}


def page_count(path) -> int | None:
    try:
        import fitz  # PyMuPDF
        with fitz.open(path) as doc:
            return doc.page_count
    except Exception:
        return None


def collect(guides: list[dict], status: dict, limit: int | None) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    fetched = 0
    for g in guides:
        gid, dest = g["guide_id"], RAW / g["file"]
        if not dest.exists():
            if limit is not None and fetched >= limit:
                continue
            fetched += 1
            print(f"downloading {gid} ...", flush=True)
            try:
                download(g["url"], dest)
            except Exception as e:
                status[gid] = {"ok": False, "error": str(e)[:200], "url": g["url"]}
                print(f"FAIL {gid}: {e}", file=sys.stderr, flush=True)
                STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
                time.sleep(1)
                continue
            time.sleep(1)  # be gentle with the official servers
        data = dest.read_bytes()
        status[gid] = {"ok": True, "file": g["file"], "size_mb": round(len(data) / 2**20, 1),
                       "sha256": hashlib.sha256(data).hexdigest(), "pages": page_count(dest)}
        print(f"ok   {gid}: {status[gid]['pages']} pages, {status[gid]['size_mb']} MB", flush=True)
        STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")


def legacy_land_types(g: Guide) -> list[str]:
    types = [p.value for p in g.applies_to]
    if "T2." in g.guide_id:  # Wadi Hanifa farm transects
        types = ["agricultural"] + types
    if g.guide_id in {"MOMAH-ROADS-BUILDINGS-LAW", "MOMAH-PARKING-2023", "MOMAH-TOWERS-2023"}:
        types = ["general"]
    return types


def register(guides: list[dict], status: dict) -> None:
    reg = load_registry()
    by_id = {g.guide_id: g for g in reg}
    for g in reg:
        if not g.land_types:
            g.land_types = legacy_land_types(g)
    added = 0
    for m in guides:
        st = status.get(m["guide_id"], {})
        ok = bool(st.get("ok"))
        applies = [TO_PROJECT[t] for t in m["land_types"] if t in TO_PROJECT]
        if "general" in m["land_types"] and m["shelf"] == "land":
            applies = list(TO_PROJECT.values())
        notes = [n for n in [m.get("note"), m.get("version_note"),
                             None if ok else f"تعذّر التنزيل من الرابط الرسمي: {st.get('error', 'لم يُجرَّب بعد')}"] if n]
        guide = Guide(
            guide_id=m["guide_id"], name=m["name"], short_name=None,
            version=f"منشور {m['published']}" if m.get("published") else "غير معروف",
            effective_date=None, supersedes=m.get("supersedes"), issuing_authority=m["issuing_authority"],
            scope=GuideScope(m["scope"]), applies_to=applies, zone_ids=[],
            file=m["file"] if ok else None, source_url=m["url"], notes=" ".join(notes) or None,
            status=GuideStatus.collected if ok else GuideStatus.unavailable,
            area=m.get("area"), pages=st.get("pages"), land_types=m["land_types"], shelf=m["shelf"],
            published=m.get("published"))
        if m["guide_id"] in by_id:
            old = by_id[m["guide_id"]]
            if old.status == GuideStatus.verified:
                continue  # never overwrite a hand-verified record
            reg[reg.index(old)] = guide
        else:
            reg.append(guide)
            added += 1
    save_registry(reg)
    n_ok = sum(1 for g in reg if g.status != GuideStatus.unavailable)
    print(f"registered {added} new guides; registry has {len(reg)} ({n_ok} with a file)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only-register", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args(argv)
    guides = json.loads(CATALOG.read_text(encoding="utf-8"))["guides"]
    status = json.loads(STATUS.read_text(encoding="utf-8")) if STATUS.exists() else {}
    if not args.only_register:
        collect(guides, status, args.limit)
    register(guides, status)
    ok = sum(1 for v in status.values() if v.get("ok"))
    print(f"done: {ok} downloaded, {len(status) - ok} failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
