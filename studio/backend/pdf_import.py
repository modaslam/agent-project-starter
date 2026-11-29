"""Extract page text from bounded PDF uploads in a short-lived local process."""

import base64
import os
import subprocess
import sys
import threading
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from runtime.environment import environment

from .management import ManagementError, reject_credentials
from .models import PDF_MAX_BYTES, PDF_MAX_PAGES, KnowledgePdfPage, KnowledgePdfPreview

SLOT = threading.Lock()
ERRORS = {
    2: "Password-protected PDFs cannot be imported",
    3: f"Choose a PDF with 1–{PDF_MAX_PAGES} pages",
    4: "No selectable page text fits the document limit. Scanned PDFs require OCR before import",
    5: "The extracted text exceeds 120,000 characters. Split the PDF into smaller files",
}


def preview(root: Path, encoded: str) -> KnowledgePdfPreview:
    try:
        content = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ManagementError("Invalid PDF upload encoding") from None
    if len(content) > PDF_MAX_BYTES:
        raise ManagementError("Choose a PDF up to 2 MiB", 413)
    if not content.startswith(b"%PDF-"):
        raise ManagementError("Choose a valid PDF file")
    if not SLOT.acquire(blocking=False):
        raise ManagementError("Another PDF is being processed. Try again shortly", 409)
    try:
        worker = subprocess.run(
            [sys.executable, "-E", "-m", "studio.backend.pdf_import"],
            cwd=Path(__file__).resolve().parents[2],
            env={key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ},
            input=content,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ManagementError("PDF extraction timed out. Try a smaller PDF", 422) from None
    except OSError:
        raise ManagementError("Could not start local PDF extraction", 409) from None
    finally:
        SLOT.release()
    if worker.returncode:
        raise ManagementError(ERRORS.get(worker.returncode, "Could not read the PDF"))
    result = KnowledgePdfPreview.model_validate_json(worker.stdout)
    reject_credentials("\n".join(page.text for page in result.pages), environment(root))
    return result


def main() -> int:
    try:
        content = sys.stdin.buffer.read(PDF_MAX_BYTES + 1)
        if len(content) > PDF_MAX_BYTES or not content.startswith(b"%PDF-"):
            return 1
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            return 2
        count = len(reader.pages)
        if not 1 <= count <= PDF_MAX_PAGES:
            return 3
        pages = []
        size = 0
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text().replace("\0", "").strip()
            if not text or len(text) > 12000:
                continue
            size += len(text)
            if size > 120000:
                return 5
            pages.append(KnowledgePdfPage(page=number, text=text))
        if not pages:
            return 4
        sys.stdout.buffer.write(
            KnowledgePdfPreview(page_count=count, pages=pages).model_dump_json().encode()
        )
        return 0
    except (PyPdfError, ValueError, TypeError, KeyError, RecursionError, OSError):
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
