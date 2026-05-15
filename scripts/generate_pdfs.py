#!/usr/bin/env python3
"""Generate PDF copies of key documents for multi-format demo."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject


def _minimal_pdf(text: str, title: str) -> bytes:
    """Build a minimal single-page PDF with text (no external deps beyond pypdf)."""
    # Escape for PDF string
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = safe.split("\n")[:40]
    y = 750
    content_lines = ["BT", "/F1 10 Tf", f"50 {y} Td"]
    content_lines.append(f"({title}) Tj")
    for line in lines:
        y -= 14
        content_lines.append(f"0 -14 Td ({line[:90]}) Tj")
    content_lines.append("ET")
    stream = "\n".join(content_lines)
    stream_bytes = stream.encode("latin-1", errors="replace")

    objects = []
    xref = []

    def add_obj(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    add_obj(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
    )
    add_obj(
        f"<< /Length {len(stream_bytes)} >>\nstream\n".encode() + stream_bytes + b"\nendstream"
    )
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = b"%PDF-1.4\n"
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_start = len(out)
    out += f"xref\n0 {len(objects)+1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF\n".encode()
    return out


def main() -> None:
    docs = ROOT / "data" / "documents"
    for txt in docs.glob("*.txt"):
        text = txt.read_text(encoding="utf-8")
        pdf_path = txt.with_suffix(".pdf")
        pdf_path.write_bytes(_minimal_pdf(text, txt.stem))
        print(f"Created {pdf_path.name}")


if __name__ == "__main__":
    main()
