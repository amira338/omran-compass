"""Register the collected guides in data/guides/registry.json with status "collected".

Version and year come from each file's own cover page (read with PyMuPDF), not guessed.
effective_date stays empty until it is confirmed from the document's approval text.
Collected guides do not take part in the analysis until their requirements are extracted and verified.
Run after collect_guides:  python -m scripts.register_collected
"""
import json

from app.core.config import ROOT
from app.core.schemas import Guide, GuideScope, GuideStatus, ProjectType
from app.ingest.versioning import load_registry, save_registry

R, C, M = ProjectType.residential, ProjectType.commercial, ProjectType.mixed
ALL = [R, C, M]

# guide_id: (short_name, version as printed on the cover, applies_to, supersedes, related, note)
META = {
    "RCRC-WH-T3.1-2025": ("وادي حنيفة T3.1 (3.0)", "3.0 (2024)", [R], None, [], None),
    "RCRC-WH-T3.2-2025": ("وادي حنيفة T3.2 (3.0)", "3.0 (2024)", [R], None, [], None),
    "RCRC-WH-T4.1-2025": ("وادي حنيفة T4.1 (2.1)", "2.1 (2023)", [R, M], "RCRC-T4.1-v1.0", [],
                          "إصدار أحدث من 1.0 المستخدم حالياً في التحليل."),
    "RCRC-WH-T4.2-2025": ("وادي حنيفة T4.2 (3.0)", "3.0 (2024)", [R, M], None, [], None),
    "RCRC-WH-T5.2-2024": ("وادي حنيفة T5.2 (2.3)", "2.3 (2024)", ALL, "RCRC-T5.2-v2.0", [],
                          "إصدار أحدث من 2.0 المستخدم حالياً في التحليل."),
    "RCRC-WH-T5.1-2024": ("وادي حنيفة T5.1", "غير معروف", ALL, None, [], None),
    "RCRC-RUC-VILLA-A": ("كود الرياض فيلا A (1.0)", "1.0 (2025)", [R], None, [], None),
    "RCRC-RUC-VILLA-B": ("كود الرياض فيلا B (1.0)", "1.0 (2025)", [R], None, [], None),
    "RCRC-RUC-VILLA-C": ("كود الرياض فيلا C (1.0)", "1.0 (2025)", [R], None, [], None),
    "RCRC-RUC-VILLA-D": ("كود الرياض فيلا D (1.0)", "1.0 (2025)", [R], None, [], None),
    "RCRC-METRO-UDM": ("دليل محاور النقل العام", "غير معروف", ALL, None, [], None),
    "SBD-T3.1-v1.3": ("المسار الرياضي T3.1 (1.3)", "1.3 (2026)", [R], None, [], None),
    "SBD-T3.2-v1.3": ("المسار الرياضي T3.2 (1.3)", "1.3 (2026)", [R], None, [], None),
    "SBD-T4.1-v1.3": ("المسار الرياضي T4.1 (1.3)", "1.3 (2026)", [R, M], None, [], None),
    "SBD-T4.2-v1.3": ("المسار الرياضي T4.2 (1.3)", "1.3 (2026)", [R, M], None, [], None),
    "SBD-T5.1-v1.3": ("المسار الرياضي T5.1 (1.3)", "1.3 (2026)", ALL, None, [], None),
    "SBD-T5.2-v1.3": ("المسار الرياضي T5.2 (1.3)", "1.3 (2026)", ALL, None, [], None),
    "MOMAH-RES-2025-11": ("دليل الوزارة للمباني السكنية (ملف 2025)", "1446هـ / 2024", [R], None, ["MOMAH-RES-2024"],
                          "الغلاف يذكر نفس الإصدار (1446هـ / 2024م) لكن الملف 48 صفحة مقابل 42 في نسختنا. يلزم مقارنة المحتوى قبل اعتباره إصداراً أحدث."),
    "MOMAH-OFFICES-2024": ("اشتراطات المكاتب", "1446هـ / 2024", [C, M], None, [], None),
    "MOMAH-MALLS-2024": ("اشتراطات المجمعات التجارية", "1446هـ / 2024", [C, M], None, [], None),
    "MOMAH-TOWERS-2023": ("اشتراطات أبراج الاتصالات", "1445هـ / 2023", ALL, None, [],
                          "تنبيه: هذا الدليل خاص بأبراج وهوائيات الاتصالات، وليس بالمباني العالية. أثره على اشتراطات القطعة محدود."),
    "MOMAH-PARKING-2023": ("دليل تصميم مواقف السيارات", "1445هـ / 2023", ALL, None, [], None),
    "MOMAH-ROADS-BUILDINGS-LAW": ("نظام الطرق والمباني", "تعديل 1445/2/6هـ", ALL, None, [],
                                  "نظام قديم معدّل بقرار مجلس الوزراء رقم 113 وتاريخ 1445/2/6هـ (من الغلاف)."),
}


def main():
    manifest = json.loads((ROOT / "data/guides/collect_manifest.json").read_text(encoding="utf-8"))["guides"]
    status = json.loads((ROOT / "data/guides/collect_status.json").read_text(encoding="utf-8"))
    reg = load_registry()
    have = {g.guide_id for g in reg}
    added = 0
    for m in manifest:
        gid = m["guide_id"]
        if gid in have:
            continue
        short, version, applies, sup, related, note = META[gid]
        st = status.get(gid, {})
        ok = st.get("ok")
        notes = [n for n in [note, None if ok else f"تعذّر التنزيل: {st.get('error', 'غير معروف')}"] if n]
        reg.append(Guide(
            guide_id=gid, name=m["name"], short_name=short, version=version, effective_date=None,
            supersedes=sup, issuing_authority=m["issuing_authority"], scope=GuideScope(m["scope"]),
            applies_to=applies, zone_ids=[], file=m.get("file") if ok else None,
            source_url=m.get("url") or m.get("page_url"), notes=" ".join(notes) or None,
            status=GuideStatus.collected if ok else GuideStatus.unavailable,
            area=m.get("area"), pages=st.get("pages"), related_versions=related))
        added += 1
    save_registry(reg)
    print(f"registered {added} guides; registry now has {len(reg)}")


if __name__ == "__main__":
    main()
