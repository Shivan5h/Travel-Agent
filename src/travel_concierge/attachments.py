"""Safe multimodal attachment parsing for Photos, PDFs, CSV, Excel, and short Videos."""

import csv
import io
import logging
from pathlib import Path

from google.genai import types

logger = logging.getLogger(__name__)

MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024  # 15 MB limit
_TEXT_PREVIEW_CHARS = 16000

_DIRECT_MEDIA_MIMES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}


class AttachmentError(ValueError):
    """Raised when an uploaded file is unsupported or exceeds size limits."""


def _parse_csv_bytes(data: bytes, filename: str) -> str:
    text = data.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = []
    for idx, row in enumerate(reader):
        if idx >= 100:
            rows.append("... (truncated after 100 rows)")
            break
        rows.append(" | ".join(cell.strip() for cell in row))
    preview = "\n".join(rows)[:_TEXT_PREVIEW_CHARS]
    return f"[Attached CSV: {filename}]\n{preview}"


def _parse_excel_bytes(data: bytes, filename: str) -> str:
    try:
        import openpyxl
    except ImportError as exc:
        raise AttachmentError(
            "Excel support requires openpyxl. Run `uv pip install -e .` and restart."
        ) from exc

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sections: list[str] = [f"[Attached Excel: {filename}]"]
    try:
        for sheet_name in wb.sheetnames[:3]:
            ws = wb[sheet_name]
            sections.append(f"\n--- Sheet: {sheet_name} ---")
            for idx, row in enumerate(ws.iter_rows(values_only=True)):
                if idx >= 100:
                    sections.append("... (truncated after 100 rows)")
                    break
                cells = [str(c).strip() if c is not None else "" for c in row]
                if any(cells):
                    sections.append(" | ".join(cells))
    finally:
        wb.close()

    return "\n".join(sections)[:_TEXT_PREVIEW_CHARS]


def build_attachment_part(data: bytes, filename: str, content_type: str = "") -> types.Part:
    """Convert an uploaded file into a Gemini-compatible `types.Part`."""
    if not data:
        raise AttachmentError("Uploaded file is empty.")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise AttachmentError("File exceeds the 15 MB upload limit.")

    ext = Path(filename).suffix.lower()
    logger.info("Processing attachment", extra={"ext": ext, "bytes": len(data)})

    if ext in _DIRECT_MEDIA_MIMES:
        mime = _DIRECT_MEDIA_MIMES[ext]
        return types.Part.from_bytes(data=data, mime_type=mime)

    if ext == ".csv":
        return types.Part.from_text(text=_parse_csv_bytes(data, filename))

    if ext in {".xlsx", ".xlsm"}:
        return types.Part.from_text(text=_parse_excel_bytes(data, filename))

    if ext in {".txt", ".md"}:
        text = data.decode("utf-8", errors="replace")[:_TEXT_PREVIEW_CHARS]
        return types.Part.from_text(text=f"[Attached Text: {filename}]\n{text}")

    raise AttachmentError(
        f"Unsupported file type '{ext or content_type}'. Supported: JPG, PNG, WEBP, PDF, CSV, XLSX, MP4, WEBM."
    )
