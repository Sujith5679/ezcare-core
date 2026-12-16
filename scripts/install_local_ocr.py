"""Owner-authorized INR 0 OCR install, bounded to 150 MB; no automatic app downloads.

Tesseract binaries/data stay under local-data/ocr. Pillow/PDFium install only in Core's
existing environment. Installation receipts include hashes and upstream license URLs.
"""

import ctypes
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OCR_HOME = ROOT / "local-data/ocr"
MAX_BYTES = 150_000_000
used = 0
receipts = []


def unpack_msi(source, home):
    """Read the approved MSI's embedded CAB using Windows APIs; no install/service."""
    home.mkdir(parents=True, exist_ok=True)
    msi = ctypes.WinDLL("msi")
    handle = ctypes.c_uint
    msi.MsiOpenDatabaseW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(handle)]
    msi.MsiDatabaseOpenViewW.argtypes = [handle, ctypes.c_wchar_p, ctypes.POINTER(handle)]
    msi.MsiViewExecute.argtypes = [handle, handle]
    msi.MsiViewFetch.argtypes = [handle, ctypes.POINTER(handle)]
    msi.MsiRecordGetStringW.argtypes = [
        handle,
        ctypes.c_uint,
        ctypes.c_wchar_p,
        ctypes.POINTER(ctypes.c_uint),
    ]
    msi.MsiRecordReadStream.argtypes = [
        handle,
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint),
    ]

    def text(record, column):
        size = ctypes.c_uint(0)
        msi.MsiRecordGetStringW(record, column, None, ctypes.byref(size))
        buffer = ctypes.create_unicode_buffer(size.value + 1)
        size.value += 1
        if msi.MsiRecordGetStringW(record, column, buffer, ctypes.byref(size)):
            raise RuntimeError("MSI string unavailable")
        return buffer.value

    db = handle()
    if msi.MsiOpenDatabaseW(str(source), None, ctypes.byref(db)):
        raise RuntimeError("MSI archive unavailable")

    def records(query):
        view = handle()
        if msi.MsiDatabaseOpenViewW(db, query, ctypes.byref(view)) or msi.MsiViewExecute(view, 0):
            raise RuntimeError("MSI table unavailable")
        try:
            while True:
                record = handle()
                status = msi.MsiViewFetch(view, ctypes.byref(record))
                if status == 259:
                    break
                if status:
                    raise RuntimeError("MSI read failed")
                try:
                    yield record
                finally:
                    msi.MsiCloseHandle(record)
        finally:
            msi.MsiCloseHandle(view)

    try:
        names = {
            text(r, 1): text(r, 2).split("|")[-1]
            for r in records("SELECT `File`, `FileName` FROM `File`")
        }
        for r in records("SELECT `Name`, `Data` FROM `_Streams`"):
            chunks = []
            while True:
                buffer = ctypes.create_string_buffer(65536)
                size = ctypes.c_uint(len(buffer))
                if msi.MsiRecordReadStream(r, 2, buffer, ctypes.byref(size)):
                    raise RuntimeError("MSI stream unavailable")
                if not size.value:
                    break
                chunks.append(buffer.raw[: size.value])
            data = b"".join(chunks)
            if data.startswith(b"MSCF"):
                cab = home / "payload.cab"
                cab.write_bytes(data)
                subprocess.run(
                    ["expand.exe", "-F:*", str(cab), str(home)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    timeout=30,
                )
        for key, name in names.items():
            if name in {"7z.exe", "7z.dll"}:
                matching = next(p for p in home.rglob(key) if p.is_file())
                target = home / name
                if matching != target:
                    shutil.copyfile(matching, target)
    finally:
        msi.MsiCloseHandle(db)


def download(url, filename, license_url, expected=None):
    global used
    target = OCR_HOME / "downloads" / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and expected and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        if sum(r["bytes"] for r in receipts) + target.stat().st_size > MAX_BYTES:
            raise RuntimeError("Approved OCR artifact budget exceeded")
        receipts.append(
            {
                "filename": filename,
                "url": url,
                "bytes": target.stat().st_size,
                "sha256": expected,
                "license_url": license_url,
                "reused_verified_download": True,
            }
        )
        return target
    digest = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(url, timeout=30) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 256):
            total += len(chunk)
            used += len(chunk)
            if used > MAX_BYTES or sum(r["bytes"] for r in receipts) + total > MAX_BYTES:
                raise RuntimeError("Approved OCR download budget exceeded")
            digest.update(chunk)
            output.write(chunk)
    sha = digest.hexdigest()
    if expected and sha != expected:
        raise RuntimeError("Upstream artifact hash mismatch")
    receipts.append(
        {
            "filename": filename,
            "url": url,
            "bytes": total,
            "sha256": sha,
            "license_url": license_url,
        }
    )
    return target


def main():
    OCR_HOME.mkdir(parents=True, exist_ok=True)
    # Pinned upstream Windows release linked by the project's installation wiki.
    installer = download(
        "https://github.com/tesseract-ocr/tesseract/releases/download/5.5.3/tesseract-ocr-w64-setup-5.5.3.20260724.exe",
        "tesseract-5.5.3-setup.exe",
        "https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE",
        "bee9e3434bd94fd65387d9be28cd467a41f61b1275383b55b0f59a1331270ae4",
    )
    binary_home = OCR_HOME / "tesseract"
    # Additional extraction helper was explicitly approved. Read its embedded CAB
    # directly; do not run an MSI installation or Tesseract's installer.
    helper = download(
        "https://github.com/ip7z/7zip/releases/download/26.06/7z2606-x64.msi",
        "7z2606-x64.msi",
        "https://www.7-zip.org/license.txt",
        "6dc822569e777d9a3ecd5ffcbc22b55600af87e6c5d9810a64e8566cf5a4af9f",
    )
    helper_home = OCR_HOME / "extraction-helper"
    unpack_msi(helper, helper_home)
    sevenzip = next(helper_home.rglob("7z.exe"))
    subprocess.run(
        [str(sevenzip), "x", "-y", "-o" + str(binary_home), str(installer)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=60,
    )
    binary_home = next(binary_home.rglob("tesseract.exe")).parent
    # Pin the official trained-data repository commit, then record each actual hash.
    commit = "87416418657359cb625c412a48b6e1d6d41c29bd"
    traineddata_hashes = {
        "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
        "hin": "4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825",
        "osd": "9cf5d576fcc47564f11265841e5ca839001e7e6f38ff7f7aacf46d15a96b00ff",
    }
    for lang in ("eng", "hin", "osd"):
        source = download(
            f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{commit}/{lang}.traineddata",
            lang + ".traineddata",
            "https://github.com/tesseract-ocr/tessdata_fast/blob/main/LICENSE",
            traineddata_hashes[lang],
        )
        (binary_home / "tessdata" / source.name).write_bytes(source.read_bytes())
    versions = {"pillow": "13.0.0", "pypdfium2": "5.15.2"}
    wheels = []
    for name, version in versions.items():
        with urllib.request.urlopen(
            f"https://pypi.org/pypi/{name}/{version}/json", timeout=20
        ) as response:
            meta = json.load(response)
        artifact = next(
            f
            for f in meta["urls"]
            if f["filename"].endswith("win_amd64.whl")
            and ("cp313-cp313" in f["filename"] or "py3-none" in f["filename"])
        )
        license_url = (
            "https://github.com/python-pillow/Pillow/blob/main/LICENSE"
            if name == "pillow"
            else "https://github.com/pypdfium2-team/pypdfium2/blob/main/README.md#licensing"
        )
        wheels.append(
            download(
                artifact["url"], artifact["filename"], license_url, artifact["digests"]["sha256"]
            )
        )
    # Existing uv is a host tool, not a new dependency; disable resolution/downloads.
    subprocess.run(
        [
            "py",
            "-3.13",
            "-m",
            "uv",
            "pip",
            "install",
            "--python",
            sys.executable,
            "--no-deps",
            "--no-index",
            *(str(w) for w in wheels),
        ],
        check=True,
        timeout=60,
    )
    version = (
        subprocess.check_output(
            [str(binary_home / "tesseract.exe"), "--version"], stderr=subprocess.STDOUT
        )
        .decode(errors="replace")
        .splitlines()[0]
    )
    (OCR_HOME / "installation.json").write_text(
        json.dumps(
            {
                "engine": version,
                "engine_path": str((binary_home / "tesseract.exe").relative_to(ROOT)),
                "traineddata_commit": commit,
                "downloaded_bytes": used,
                "artifacts": receipts,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "engine": version,
                "languages": ["eng", "hin", "osd"],
                "downloaded_bytes": used,
                "receipt": "local-data/ocr/installation.json",
            }
        )
    )


if __name__ == "__main__":
    main()
