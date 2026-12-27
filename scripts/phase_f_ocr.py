"""Measure actual local OCR on original bounded fixtures, never clinical validation."""

import argparse
import hashlib
import importlib.util
import json
import math
import os
import random
import statistics
import subprocess
import time
import unicodedata
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ezcare_core.documents.analysis import fields
from ezcare_core.documents.contracts import Extraction, Page
from ezcare_core.documents.ocr import TesseractOCR

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "local-data/phase-f/ocr"


def edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def normalized(value):
    return " ".join(unicodedata.normalize("NFC", value).split())


def measurements(latencies):
    ordered = sorted(latencies)
    return {
        "n": len(ordered),
        "p50_ms": statistics.median(ordered) if ordered else None,
        "p95_ms": ordered[math.ceil(0.95 * len(ordered)) - 1] if ordered else None,
        "p95_method": "nearest_rank; small samples are descriptive only",
    }


def fixtures(home=HOME, *, tamil=False):
    home.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 28)
    expected = "SYNTHETIC LAB FIXTURE\nTest Result Unit Reference Range\nDemoAlpha 8.25 demoU 4.00 - 7.00\nDemoBeta 0.25 demoU 0.10 - 0.50"
    image = Image.new("RGB", (1500, 750), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 40), "SYNTHETIC LAB FIXTURE", font=font, fill="black")
    for row, values in enumerate(
        (
            ("Test", "Result", "Unit", "Reference Range"),
            ("DemoAlpha", "8.25", "demoU", "4.00 - 7.00"),
            ("DemoBeta", "0.25", "demoU", "0.10 - 0.50"),
        )
    ):
        for x, value in zip((40, 430, 650, 890), values, strict=True):
            draw.text((x, 150 + 90 * row), value, font=font, fill="black")
    cases = []

    def add(name, source, truth=expected, language="eng", values=None):
        path = home / (name + ".png")
        source.save(path)
        cases.append(
            (name, path, truth, language, values or {"DemoAlpha": "8.25", "DemoBeta": "0.25"})
        )

    add("printed", image)
    add("rotated", image.rotate(90, expand=True))
    add("low_contrast", image.convert("L").point(lambda p: 180 + p * 0.29).convert("RGB"))
    rng = random.Random(42)
    noisy = image.copy()
    d = ImageDraw.Draw(noisy)
    for _ in range(3000):
        x, y = rng.randrange(noisy.width), rng.randrange(noisy.height)
        d.point((x, y), fill=(160, 160, 160))
    add("noisy", noisy.filter(ImageFilter.GaussianBlur(0.25)))
    multi = Image.new("RGB", (2500, 750), "white")
    multi.paste(image.crop((0, 0, 1250, 750)), (0, 0))
    multi.paste(image.crop((0, 0, 1250, 750)), (1250, 0))
    add("two_columns", multi, expected + "\n" + expected)
    hindi = Image.new("RGB", (1800, 900), "white")
    hindi_font = ImageFont.truetype(r"C:\Windows\Fonts\Nirmala.ttf", 48)
    truth = "SYNTHETIC HINDI FIXTURE\nयह एक काल्पनिक परीक्षण रिपोर्ट है\nकृपया मूल दस्तावेज की जांच करें\nयह चिकित्सीय सलाह नहीं है"
    for i, line in enumerate(truth.splitlines()):
        ImageDraw.Draw(hindi).text((45, 45 + i * 170), line, font=hindi_font, fill="black")
    add("hindi", hindi, truth, "eng+hin", {"not_a_lab_table": "not_expected"})
    if tamil:
        page = Image.new("RGB", (1800, 750), "white")
        truth = "இது ஒரு மாதிரி அறிக்கை\nமூல ஆவணத்தைச் சரிபார்க்கவும்"
        for i, line in enumerate(truth.splitlines()):
            ImageDraw.Draw(page).text((45, 45 + i * 170), line, font=hindi_font, fill="black")
        add("tamil", page, truth, "tam", {"not_a_lab_table": "not_expected"})
    return cases


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--label", default="baseline")
    p.add_argument("--repeats", type=int, default=2, choices=(1, 2, 3))
    p.add_argument("--baseline-revision", action="store_true")
    p.add_argument(
        "--windows", action="store_true", help="Compare the existing Windows extraction adapter"
    )
    p.add_argument(
        "--paddle", action="store_true", help="Evaluate the isolated CPU PaddleOCR adapter"
    )
    args = p.parse_args()
    if sum((args.windows, args.paddle, args.baseline_revision)) > 1:
        p.error("Choose one OCR engine or baseline.")
    if not args.label.replace("-", "").isalnum():
        p.error("Simple report label required")
    if args.windows and (os.name != "nt" or args.baseline_revision):
        p.error("The current Windows adapter is available only on Windows.")
    if args.windows:
        os.environ["EZCARE_OCR_ENGINE"] = "windows"
    engine = TesseractOCR
    if args.baseline_revision:
        baseline = subprocess.run(
            [
                "git",
                "show",
                "42f12a76799815af11b533d60fbb1b2f38bc14c6:src/ezcare_core/documents/ocr.py",
            ],
            cwd=ROOT,
            capture_output=True,
            check=True,
            timeout=5,
        ).stdout
        path = HOME / "original_phase_e_ocr.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(baseline)
        spec = importlib.util.spec_from_file_location("phase_e_baseline_ocr", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        engine = module.TesseractOCR
    if args.paddle:
        from ezcare_core.documents.paddle_ocr import PaddleOCR

        engine = PaddleOCR
    rows = []
    for name, path, truth, language, expected_values in fixtures(
        HOME / (args.label + "-fixtures"), tamil=args.paddle
    ):
        for repeat in range(args.repeats):
            tick = time.perf_counter()
            try:
                if args.windows:
                    from ezcare_core.documents.worker import native

                    page = Page.model_validate(native(path, "image")[0])
                else:
                    with Image.open(path) as image:
                        engine_language = (
                            "hin" if args.paddle and language == "eng+hin" else language
                        )
                        page = Page.model_validate(
                            engine(engine_language).image(image, 1, temp_parent=HOME)
                        )
                text = normalized("\n".join(line.text for line in page.lines))
                target = normalized(truth)
                findings = fields(Extraction(sha256="synthetic:phase-f", pages=(page,)))[0]
                found = Counter((f.test_name.text, f.value.text) for f in findings if f.value)
                expected = Counter(
                    {(k, v): 2 if name == "two_columns" else 1 for k, v in expected_values.items()}
                )
                numeric = (
                    None
                    if name in {"hindi", "tamil"}
                    else sum(min(found[k], count) for k, count in expected.items())
                    / sum(expected.values())
                )
                scores = [
                    w.confidence
                    for line in page.lines
                    for w in line.words
                    if w.confidence is not None
                ]
                rows.append(
                    {
                        "fixture": name,
                        "repeat": repeat,
                        "language": language,
                        "latency_ms": round((time.perf_counter() - tick) * 1000, 2),
                        "cer": edit_distance(target, text) / max(1, len(target)),
                        "wer": edit_distance(target.split(), text.split())
                        / max(1, len(target.split())),
                        "numeric_field_accuracy": numeric,
                        "fields_returned": len(findings),
                        "word_score_mean": statistics.mean(scores) if scores else None,
                        "confidence_source": page.confidence_source,
                        "fixture_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "truth_sha256": hashlib.sha256(target.encode()).hexdigest(),
                        "engine_stages_ms": page.timings_ms,
                        "rotation": page.rotation,
                        "status": "completed",
                    }
                )
            except Exception as error:
                rows.append(
                    {
                        "fixture": name,
                        "repeat": repeat,
                        "status": "unavailable",
                        "error_class": type(error).__name__,
                        "latency_ms": round((time.perf_counter() - tick) * 1000, 2),
                    }
                )
    completed = [r for r in rows if r["status"] == "completed"]
    result = {
        "synthetic_original_fixtures": True,
        "engine": "windows_ocr"
        if args.windows
        else "paddle_ocr"
        if args.paddle
        else "local_tesseract",
        "conditions": f"Windows CPU, {'two' if args.paddle else 'one'} OCR threads, serial calls; two-column truth follows column order",
        "latency": measurements([r["latency_ms"] for r in completed]),
        "failures": len(rows) - len(completed),
        "n_attempts": len(rows),
        "rows": rows,
        "confidence_calibrated": False,
        "clinical_validation": False,
        "implementation": "paddle_cpu"
        if args.paddle
        else "windows_current"
        if args.windows
        else "phase_e_42f12a7"
        if args.baseline_revision
        else "phase_f_current",
        "limits": "Small printed synthetic set; no representative handwritten prescription or independent clinical judgments.",
    }
    (HOME / (args.label + ".json")).write_text(
        json.dumps(result, indent=2, ensure_ascii=True), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "report": args.label,
                "latency": result["latency"],
                "failures": result["failures"],
                "n_attempts": len(rows),
            }
        )
    )


if __name__ == "__main__":
    main()
