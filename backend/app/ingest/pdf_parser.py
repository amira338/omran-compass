"""Extract text chunks with page numbers from guide PDFs (PyMuPDF), tables via pdfplumber."""
from pathlib import Path


def extract_pages(pdf_path: Path) -> list[dict]:
    import fitz  # PyMuPDF

    chunks = []
    with fitz.open(pdf_path) as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text")
            if text.strip():
                chunks.append({"page": i, "text": text})
    return chunks


def extract_tables(pdf_path: Path) -> list[dict]:
    import pdfplumber

    tables = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            for t in page.extract_tables():
                tables.append({"page": i, "rows": t})
    return tables

# TODO: article detection (المادة ...) and Arabic normalization before indexing.
