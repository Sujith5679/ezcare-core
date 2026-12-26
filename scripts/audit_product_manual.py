"""Inspect owner publisher files and process only manifests with exact rights evidence."""

import argparse
import csv
import io
import json
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from ezcare_core.knowledge.diversification.parsers import export_parts
from ezcare_core.knowledge.product_index import HOME, write_atomic
from ezcare_core.knowledge.registry import PROJECT_ROOT, KnowledgeError
from ezcare_core.knowledge.selection.execution_manifest import file_hash
from ezcare_core.pre_v07.loinc import stage
from ezcare_core.pre_v07.manual import MAX_EXPORT, import_book, publisher_rights

INBOX = PROJECT_ROOT / "local-data/manual-acquisition"


def inspect(path):
    info = {
        "path": path.relative_to(INBOX).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": file_hash(path),
        "format": path.suffix.lower(),
        "staged": False,
    }
    if info["format"] in {".html", ".xhtml"} and info["bytes"] <= MAX_EXPORT:
        raw = path.read_bytes()
        info.update(
            chapter_slices=len(export_parts(raw)), imprint=publisher_rights(raw)["rights_state"]
        )
    elif info["format"] == ".pdf" and info["bytes"] <= 200 * 1024**2:
        with path.open("rb") as stream:
            reader = PdfReader(stream, strict=True)
            if not reader.is_encrypted and 1 <= len(reader.pages) <= 2000:
                info.update(
                    pages=len(reader.pages),
                    title=reader.metadata.title if reader.metadata else None,
                    boundary_text=bool(reader.pages[0].extract_text())
                    and bool(reader.pages[-1].extract_text()),
                )
    elif path.name == "Loinc_2.83.zip" and info["bytes"] <= 128 * 1024**2:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            info.update(
                entries=len(entries),
                declared_uncompressed_bytes=sum(row.file_size for row in entries),
            )
            member = archive.getinfo("LoincTable/Loinc.csv")
            if member.file_size > 128 * 1024**2:
                raise ValueError("LOINC core CSV is beyond the inspection limit")
            with archive.open(member) as stream:
                # Inspect one header without extracting any member or accepting its license terms.
                line = stream.readline(8193)
                if len(line) > 8192:
                    raise ValueError("LOINC header exceeds inspection bounds")
                header = next(csv.reader(io.StringIO(line.decode("utf-8-sig"))))
            info.update(
                core_csv_header_present="LOINC_NUM" in header,
                embedded_license_entries=[
                    row.filename for row in entries if "license" in row.filename.casefold()
                ],
            )
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-loinc", action="store_true")
    args = parser.parse_args()
    HOME.mkdir(parents=True, exist_ok=True)
    observations, manifests = [], []
    for path in sorted(INBOX.rglob("*")):
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(INBOX):
            continue
        relative = path.relative_to(INBOX)
        if relative.parts[0] == "wikipedia":
            continue
        if path.name == "manifest.json":
            try:
                result = import_book(path.parent)
            except (OSError, ValueError, KeyError, KnowledgeError) as error:
                result = {"status": "held", "failure_class": type(error).__name__}
            manifests.append({"path": relative.as_posix(), "result": result})
        elif path.suffix.lower() in {".pdf", ".html", ".xhtml", ".zip"}:
            try:
                observations.append(inspect(path))
            except (OSError, ValueError, KeyError, KnowledgeError, PdfReadError, BadZipFile) as error:
                observations.append(
                    {"path": relative.as_posix(), "failure_class": type(error).__name__}
                )
    result = {"files": observations, "manifest_imports": manifests, "wikipedia_reused": True}
    if args.stage_loinc:
        result["loinc"] = stage()
    write_atomic(HOME / "manual-inventory.json", result)
    print(json.dumps({"files": len(observations), "manifest_imports": len(manifests),
                      "loinc": result.get("loinc", {}).get("counts")}))


if __name__ == "__main__":
    main()
