"""Experimental PaddleOCR adapter with original boxes and uncalibrated span scores."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from ..knowledge.registry import PROJECT_ROOT
from .ocr import TesseractOCR, executable, table_groups


class PaddleOCR:
    def __init__(self, language=None):
        self.language = language or os.getenv("EZCARE_PADDLE_LANGUAGE", "eng")
        if self.language not in {"eng", "hin", "tam"}:
            raise ValueError("PaddleOCR language is unavailable.")
        self.python = PROJECT_ROOT / "local-data/pretraining-runtime/data-tools/Scripts/python.exe"
        self.worker = PROJECT_ROOT / "scripts/paddle_ocr_worker.py"
        if not self.python.is_file():
            raise ValueError("The isolated PaddleOCR runtime is unavailable.")

    def image(self, image, number, *, temp_parent=None):
        from PIL import ImageOps

        start = time.perf_counter()
        exif_rotated = image.getexif().get(274, 1) != 1
        image = ImageOps.exif_transpose(image).convert("RGB")
        width, height = image.size
        if not 0 < width <= 2600 or not 0 < height <= 2600 or width * height > 8_000_000:
            raise ValueError("Image dimension limit")
        rotation = 0
        with tempfile.TemporaryDirectory(dir=temp_parent, prefix="paddle-ocr-") as directory:
            folder = Path(directory)
            if height > width * 1.2 and self.language in {"eng", "hin"} and executable():
                rotation, _ = TesseractOCR(self.language).orientation(image, folder)
            prepared = image.rotate(-rotation, expand=True)
            path = folder / "prepared.png"
            prepared.save(path)
            result = subprocess.run(
                [str(self.python), "-I", str(self.worker), str(path), self.language],
                capture_output=True,
                timeout=max(1, min(24, 26 - (time.perf_counter() - start))),
                check=False,
            )
        if result.returncode or len(result.stdout) > 1_200_000:
            raise ValueError("Bounded PaddleOCR extraction failed.")
        recognized = json.loads(result.stdout)
        if not isinstance(recognized, list) or len(recognized) > 500:
            raise ValueError("PaddleOCR span budget exceeded.")
        groups = {}
        for row in sorted(recognized, key=lambda item: item["bbox"][1]):
            x1, y1, x2, y2 = row["bbox"]
            if not (0 <= x1 < x2 <= prepared.width and 0 <= y1 < y2 <= prepared.height):
                continue
            text = row["text"].strip()
            confidence = row["confidence"]
            if not text or len(text) > 2000 or not 0 <= confidence <= 1:
                continue
            center = (y1 + y2) / 2
            line = next(
                (key for key in reversed(groups) if abs(key[-1] - center) < (y2 - y1) * 0.45), None
            )
            if line is None:
                line = (0, 0, center)
                groups[line] = []
            if rotation == 90:
                box = y1, height - x2, y2, height - x1
            elif rotation == 180:
                box = width - x2, height - y2, width - x1, height - y1
            elif rotation == 270:
                box = width - y2, x1, width - y1, x2
            else:
                box = x1, y1, x2, y2
            groups[line].append(
                {
                    "text": text,
                    "confidence": confidence,
                    "bbox": box,
                    "left": x1,
                    "width": x2 - x1,
                }
            )
        groups, split = table_groups(groups)
        lines = []
        for key, row in groups.items():
            text, spans = "", []
            for item in sorted(row, key=lambda word: word["left"]):
                if text:
                    text += "   "
                start_offset = len(text)
                text += item["text"]
                spans.append(
                    {
                        **{field: item[field] for field in ("text", "confidence", "bbox")},
                        "start": start_offset,
                        "end": len(text),
                        "block": key[0],
                        "layout_x": item["left"],
                    }
                )
            if len(text) <= 2000:
                lines.append({"text": text, "words": spans})
        return {
            "number": number,
            "method": "paddle_ocr",
            "confidence": None,
            "confidence_source": "paddle_recognition_span_score",
            "lines": lines,
            "width": width,
            "height": height,
            "rotation": rotation,
            "language": self.language,
            "coordinate_space": "exif_normalized_pixels"
            if exif_rotated
            else "original_image_pixels",
            "preprocessing": [
                "exif_orientation",
                *(["tesseract_orientation"] if rotation else []),
                *(["repeated_header_gutter_split"] if split else []),
            ],
            "timings_ms": {"total": round((time.perf_counter() - start) * 1000, 2)},
        }
