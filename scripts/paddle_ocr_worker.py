"""Run one trusted, explicitly installed PaddleOCR recognizer in its own environment."""

import contextlib
import ctypes
import hashlib
import json
import os
import sys
import sysconfig
from pathlib import Path

LOCAL_DATA = Path(__file__).resolve().parents[1] / "local-data"
HOME = LOCAL_DATA / "pretraining-runtime"
LANGUAGES = {"eng": "en", "hin": "devanagari", "tam": "ta"}


def read_page(path, language):
    cache = HOME / "paddle-cache"
    os.environ.update(
        PADDLE_PDX_CACHE_HOME=str(cache),
        PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        OMP_NUM_THREADS="2",
    )
    models = HOME / "paddle-models"
    detection = "PP-OCRv5_mobile_det"
    recognition = f"{LANGUAGES[language]}_PP-OCRv5_mobile_rec"
    paths = [models / (model + "_infer") for model in (detection, recognition)]
    for model in paths:
        if not all(
            (model / name).is_file()
            for name in ("inference.json", "inference.yml", "inference.pdiparams")
        ):
            raise ValueError("Explicit local PaddleOCR weights are required.")
    native = LOCAL_DATA / "b1-native-runtime"
    openmp = HOME / "paddle-native/runtime/vcomp140.dll"
    with contextlib.ExitStack() as stack, contextlib.redirect_stdout(sys.stderr):
        if os.name == "nt":
            libraries = Path(sysconfig.get_path("platlib")) / "paddle/libs"
            stack.enter_context(os.add_dll_directory(str(libraries)))
        if os.name == "nt" and native.is_dir():
            stack.enter_context(os.add_dll_directory(str(native)))
        if os.name == "nt" and openmp.is_file():
            expected = "d5ef4be381928612d118ada9aa8700bd2e23d46abe1124d7ec716897cf1b2012"
            if hashlib.sha256(openmp.read_bytes()).hexdigest() != expected:
                raise ValueError("The app-local Microsoft OpenMP runtime changed.")
            stack.enter_context(os.add_dll_directory(str(openmp.parent)))
            # The Paddle wheel's Windows loader otherwise misses transitive
            # OpenMP dependencies even with the package directories registered.
            ctypes.WinDLL(str(openmp))
            for name in ("mkldnn.dll", "libiomp5md.dll", "common.dll", "phi.dll"):
                ctypes.WinDLL(str(libraries / name))
            ctypes.WinDLL(str(libraries.parent / "base/libpaddle.pyd"))
        from paddleocr import PaddleOCR

        engine = PaddleOCR(
            text_detection_model_name=detection,
            text_detection_model_dir=str(paths[0]),
            text_recognition_model_name=recognition,
            text_recognition_model_dir=str(paths[1]),
            device="cpu",
            enable_mkldnn=False,
            cpu_threads=2,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )
        result = next(iter(engine.predict(path)))
    return [
        {"text": text, "confidence": float(score), "bbox": [int(v) for v in box]}
        for text, score, box in zip(
            result["rec_texts"], result["rec_scores"], result["rec_boxes"], strict=True
        )
    ]


if __name__ == "__main__":

    def offline(event, _args):
        if event.startswith("socket."):
            raise PermissionError("Document OCR uses local models exclusively.")

    sys.addaudithook(offline)
    try:
        rows = read_page(sys.argv[1], sys.argv[2])
        print(json.dumps(rows, ensure_ascii=True, allow_nan=False))
    except Exception as exc:
        print(type(exc).__name__, file=sys.stderr)
        raise SystemExit(1) from None
