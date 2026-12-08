"""LLM extractor: Claude reads each page image (plus its normalized text) and returns the numeric
requirements on that page, with the clause and printed page number, as structured output.

Reading the image is what makes the MoMAH guide usable: its PDF text layer is garbled.
Credentials: `ant auth login` or ANTHROPIC_API_KEY (the SDK resolves either).
"""
import base64
from typing import Literal

from pydantic import BaseModel, Field

from app.ingest.normalize import normalize

MODEL = "claude-opus-5-5"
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


def extract_page(client, png_bytes: bytes, text: str, page: int) -> list[dict]:
    response = client.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.standard_b64encode(png_bytes).decode()}},
            {"type": "text", "text": f"رقم الصفحة في ملف PDF: {page}\n\nالنص المستخرج:\n{normalize(text)[:6000]}"},
        ]}],
        output_format=PageExtraction,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        return []
    return [{**r.model_dump(), "page": page, "method": "llm"} for r in response.parsed_output.requirements]


def extract_pdf(pdf_path, pages: list[int] | None = None, dpi: int = 110) -> list[dict]:
    import anthropic
    import pymupdf

    client = anthropic.Anthropic()
    out = []
    with pymupdf.open(pdf_path) as doc:
        for i in pages or range(1, len(doc) + 1):
            pg = doc[i - 1]
            out += extract_page(client, pg.get_pixmap(dpi=dpi).tobytes("png"), pg.get_text(), i)
    return out
