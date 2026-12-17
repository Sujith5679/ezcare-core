"""No OCR or network: three public-directory PDF pages under the parent's memory job."""

import io
import json
import sys

from pypdf import PdfReader


def main():
    raw = sys.stdin.buffer.read(2 * 1024**2 + 1)
    if len(raw) > 2 * 1024**2:
        raise ValueError("Byte bound")
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted:
        raise ValueError("Encrypted directory")
    pages = []
    for page in reader.pages[:3]:
        text = page.extract_text(extraction_mode="layout")
        if len(text) > 100000:
            raise ValueError("Text bound")
        pages.append(text)
    sys.stdout.buffer.write(json.dumps(pages, ensure_ascii=True).encode())


if __name__ == "__main__":
    main()
