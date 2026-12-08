"""Unified Arabic report: every requirement cited (guide, article, page) + audit trail."""
from app.core.schemas import Finding

DISCLAIMER = ("هذا التقرير استرشادي ولا يغني عن قرار الجهة المختصة. الوكيل لا يحسم التعارض بل يحيله. "
              "لا يتم حفظ أي بيانات للمستخدم.")


def build_report(parcel_id: str, findings: list[Finding], audit: list[str], guides: list[dict]) -> dict:
    return {
        "parcel_id": parcel_id,
        "disclaimer": DISCLAIMER,
        "guides": guides,
        # Precedence statements quoted from the guides themselves. Shown for the reviewer; the agent does not apply them.
        "precedence_clauses": [{"guide_id": g["guide_id"], "guide_name": g["name"], **g["precedence_clause"]}
                               for g in guides if g.get("precedence_clause")],
        "findings": [f.model_dump(mode="json") for f in findings],
        "audit_trail": audit,
    }
