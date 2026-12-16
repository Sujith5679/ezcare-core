"""Printed, rotated and Hindi synthetic OCR fixtures, added to the existing allowlist."""

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1] / "local-data/document-fixtures"


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 32)
    small = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 26)
    image = Image.new("RGB", (1800, 1600), "white")
    draw = ImageDraw.Draw(image)
    draw.text(
        (60, 60), "SYNTHETIC LAB REPORT - FICTIONAL SOFTWARE FIXTURE", font=font, fill="black"
    )
    draw.text((60, 115), "Report date: 2026-12-16", font=small, fill="black")
    draw.text(
        (60, 165), "Values and units are fictional, not medical facts.", font=small, fill="black"
    )
    positions = (65, 610, 840, 1110, 1570)
    for row, values in enumerate(
        (
            ("Test", "Result", "Unit", "Reference Range", "Flag"),
            ("DemoMarkerA", "8.25", "demoU", "4.00 - 7.00", "H"),
            ("DemoMarkerB", "0.25", "demoU", "0.10 - 0.50", ""),
            ("DemoMarkerC", "?", "demoU", "2.00 - 5.00", "unreadable"),
        )
    ):
        y = 260 + row * 105
        for x, text in zip(positions, values, strict=True):
            draw.text((x, y), text, font=small, fill="black")
        draw.line((50, y + 65, 1740, y + 65), fill="black", width=2)
    # Plenty of genuine printed text supports engine OSD orientation detection.
    for row in range(12):
        draw.text(
            (60, 770 + row * 48),
            f"Synthetic quality note {row + 1}: source fields require explicit review before use.",
            font=small,
            fill="black",
        )
    image.save(ROOT / "synthetic-table-v033.png")
    image.rotate(90, expand=True).save(ROOT / "synthetic-rotated-v033.png")
    image.save(ROOT / "synthetic-scanned-v033.pdf", "PDF", resolution=150)
    hindi = Image.new("RGB", (1800, 1000), "white")
    hd = ImageDraw.Draw(hindi)
    hindi_font = ImageFont.truetype(r"C:\Windows\Fonts\Nirmala.ttf", 52)
    for row, text in enumerate(
        (
            "SYNTHETIC HINDI OCR FIXTURE",
            "यह एक काल्पनिक परीक्षण रिपोर्ट है",
            "कृपया मूल दस्तावेज की जांच करें",
            "यह चिकित्सीय सलाह नहीं है",
        )
    ):
        hd.text((60, 60 + row * 170), text, font=hindi_font, fill="black")
    hindi.save(ROOT / "synthetic-hindi-v033.png")
    path = ROOT / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"sha256": {}}
    for name in (
        "synthetic-table-v033.png",
        "synthetic-rotated-v033.png",
        "synthetic-scanned-v033.pdf",
        "synthetic-hindi-v033.png",
    ):
        manifest["sha256"][name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Four explicit synthetic OCR fixtures added to the existing upload allowlist.")


if __name__ == "__main__":
    main()
