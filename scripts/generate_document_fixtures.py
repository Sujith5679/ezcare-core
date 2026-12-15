"""Generate only fictional FR-03 fixtures with local PDF/System.Drawing; never real records."""

import hashlib
import json
import subprocess
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "local-data/document-fixtures"
REPORT = (
    "SYNTHETIC LAB REPORT — NOT A REAL PATIENT",
    "Report date: 2026-12-15",
    "Section: Fictional biochemistry",
    "Test: DemoMarkerA; Value: 8.2; Unit: demoU; Range: 4.0-7.0; Flag: H",
    "Test: DemoMarkerB; Value: ?; Unit: demoU; Range: 2.0-5.0; Flag: unreadable",
    "Qualifications: fictional adult display group only; no diagnosis.",
)
PRESCRIPTION = ("SYNTHETIC RX:", "Tab DEMO-Luma 10 mg 1 tablet BD for 3 days Qty: 6 tablets")


def text_pdf(path, lines):
    writer = PdfWriter()
    page = writer.add_blank_page(width=900, height=600)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Courier"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    escaped = [
        s.replace("—", "-").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        for s in lines
    ]
    stream = DecodedStreamObject()
    stream.set_data(
        (
            "BT /F1 14 Tf 36 550 Td 30 TL " + " ".join(f"({s}) Tj T*" for s in escaped) + " ET"
        ).encode("ascii")
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as file:
        writer.write(file)


def main():
    DESTINATION.mkdir(parents=True, exist_ok=True)
    text_pdf(DESTINATION / "synthetic-report.pdf", REPORT)
    text_pdf(DESTINATION / "synthetic-prescription.pdf", PRESCRIPTION)
    (DESTINATION / "synthetic-report.txt").write_text("\n".join(REPORT), encoding="utf-8")
    # Native OS drawing creates an actual raster scan, not an OCR mock.
    source = "\n".join(REPORT).replace("—", "-")
    payload = json.dumps({"text": source, "directory": str(DESTINATION)})
    script = r"""
Add-Type -AssemblyName System.Drawing
$value = [Console]::In.ReadToEnd() | ConvertFrom-Json
$bitmap = New-Object System.Drawing.Bitmap(2400,1100)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$font = New-Object System.Drawing.Font('Consolas',28)
$graphics.Clear([System.Drawing.Color]::White)
$y=40
foreach ($line in $value.text.Split("`n")) {
    $graphics.DrawString($line,$font,[System.Drawing.Brushes]::Black,40,$y)
    $y+=130
}
$bitmap.Save((Join-Path $value.directory 'synthetic-scan.png'),[System.Drawing.Imaging.ImageFormat]::Png)
$bitmap.Save((Join-Path $value.directory 'synthetic-scan.jpg'),[System.Drawing.Imaging.ImageFormat]::Jpeg)
$raw = New-Object System.IO.MemoryStream
$bitmap.Save($raw,[System.Drawing.Imaging.ImageFormat]::Bmp)
[IO.File]::WriteAllBytes((Join-Path $value.directory 'scan.bmp'),$raw.ToArray())
$raw.Dispose(); $font.Dispose(); $graphics.Dispose(); $bitmap.Dispose()
"""
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        input=payload.encode(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=15,
    )
    # BMP pixels are uncompressed BGR, bottom-up, with four-byte row alignment.
    bmp = (DESTINATION / "scan.bmp").read_bytes()
    offset = int.from_bytes(bmp[10:14], "little")
    width, height = 2400, 1100
    bits = int.from_bytes(bmp[28:30], "little")
    stride = ((width * bits + 31) // 32) * 4
    rgb = bytearray()
    for y in reversed(range(height)):
        row = bmp[offset + y * stride : offset + (y + 1) * stride]
        for x in range(width):
            pixel = row[x * (bits // 8) : x * (bits // 8) + 3]
            rgb.extend(reversed(pixel))
    writer = PdfWriter()
    page = writer.add_blank_page(width=900, height=413)
    image = DecodedStreamObject()
    image.set_data(bytes(rgb))
    image.update(
        {
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(width),
            NameObject("/Height"): NumberObject(height),
            NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        }
    )
    encoded = image.flate_encode()
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/XObject"): DictionaryObject(
                {NameObject("/Im0"): writer._add_object(encoded)}
            )
        }
    )
    stream = DecodedStreamObject()
    stream.set_data(b"q 900 0 0 413 0 0 cm /Im0 Do Q")
    page[NameObject("/Contents")] = writer._add_object(stream)
    with (DESTINATION / "synthetic-scanned-report.pdf").open("wb") as file:
        writer.write(file)
    (DESTINATION / "scan.bmp").unlink()
    hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in DESTINATION.iterdir()
        if p.suffix in {".pdf", ".png", ".jpg", ".txt"}
    }
    (DESTINATION / "manifest.json").write_text(
        json.dumps({"synthetic_only": True, "sha256": hashes}, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Generated {len(hashes)} fictional fixtures in local-data/document-fixtures; no OCR output was fabricated."
    )


if __name__ == "__main__":
    main()
