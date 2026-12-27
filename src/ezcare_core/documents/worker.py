"""Gated child process for actual extraction, bounded by the parent process job/deadline."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader


def native(path, kind):
    # Select the replaceable open-source adapter when installed. An unavailable
    # dependency falls back to Windows; invalid/failed OCR remains an explicit error.
    from .ocr import executable, image_pages

    engine = os.environ.get("EZCARE_OCR_ENGINE", "auto")
    if engine == "paddle":
        from .paddle_ocr import PaddleOCR

        return image_pages(path, kind, PaddleOCR())
    if engine != "windows" and executable() is not None:
        try:
            return image_pages(path, kind)
        except ImportError:
            # Missing optional local decoding/rendering dependencies may use the
            # installed Windows adapter. Invalid documents and timeouts fail closed.
            pass
    if os.name != "nt":
        raise ValueError("OCR dependency unavailable")
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(Path(__file__).with_name("windows_extract.ps1")),
            "-InputPath",
            str(path),
            "-Kind",
            kind,
        ],
        capture_output=True,
        timeout=25,
        check=True,
    )
    if len(result.stdout) > 1_500_000:
        raise ValueError("OCR output budget exceeded")
    return json.loads(result.stdout.decode("utf-8-sig"))["pages"]


def extract(path, mime):
    raw = path.read_bytes()
    if len(raw) > 4 * 1024**2:
        raise ValueError("File limit exceeded")
    if mime == "text/plain":
        text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError("Invalid text")
        pages = [
            {
                "number": 1,
                "method": "plain_text",
                "lines": [{"text": line} for line in text.splitlines()],
            }
        ]
    elif mime == "application/pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF")
        reader = PdfReader(path, strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 3:
            raise ValueError("Encrypted PDF or page limit")
        root = reader.trailer["/Root"]
        if any(name in root for name in ("/OpenAction", "/AA", "/AcroForm", "/Names")):
            raise ValueError("Active PDF not accepted")
        pages, needs_ocr = [], []
        for number, page in enumerate(reader.pages, 1):
            if "/AA" in page or "/Annots" in page:
                raise ValueError("Active page not accepted")
            text = page.extract_text(extraction_mode="layout") or ""
            pages.append(
                {
                    "number": number,
                    "method": "embedded_pdf_text",
                    "lines": [{"text": line} for line in text.splitlines()],
                }
            )
            if not text.strip():
                needs_ocr.append(number)
        if needs_ocr:
            scanned = {p["number"]: p for p in native(path, "pdf")}
            pages = [scanned[p["number"]] if p["number"] in needs_ocr else p for p in pages]
    elif mime in {"image/png", "image/jpeg"}:
        if not (
            raw.startswith(b"\x89PNG\r\n\x1a\n")
            if mime == "image/png"
            else raw.startswith(b"\xff\xd8\xff")
        ):
            raise ValueError("Invalid image")
        # Header dimensions are checked before native bitmap allocation.
        if mime == "image/png":
            width, height = int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
            if not 0 < width <= 2600 or not 0 < height <= 2600 or width * height > 8_000_000:
                raise ValueError("Image dimension limit")
        pages = native(path, "image")
    else:
        raise ValueError("Unsupported type")
    from .contracts import Extraction

    return Extraction.model_validate({"sha256": hashlib.sha256(raw).hexdigest(), "pages": pages})


def main():
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (25, 25))
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))
    # Parent attaches the process-tree memory/kill boundary before permitting parsing.
    if sys.stdin.buffer.readline(16) != b"run\n":
        return
    try:
        value = extract(Path(sys.argv[1]), sys.argv[2])
        sys.stdout.buffer.write(value.model_dump_json().encode("utf-8"))
    except Exception:
        sys.stdout.write('{"error":"extraction_failed_or_dependency_unavailable"}')
        sys.exit(1)


if __name__ == "__main__":
    main()
