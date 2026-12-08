"""Unified Arabic report: every requirement cited (guide, article, page) + audit trail."""
from app.core.schemas import Finding

DISCLAIMER = ("هذا التقرير استرشادي ولا يغني عن قرار الجهة المختصة. الوكيل لا يحسم التعارض بل يحيله. "
              "لا يتم حفظ أي بيانات للمستخدم.")


def build_report(parcel_id: str, findings: list[Finding], audit: list[str], guides: list[dict]) -> dict:
    return {
        "parcel_id": parcel_id,
        "disclaimer": DISCLAIMER,
        "guides": guides,
        "findings": [f.model_dump(mode="json") for f in findings],
        "audit_trail": audit,
    }
