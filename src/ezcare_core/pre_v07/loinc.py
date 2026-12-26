"""Stage exact Group 1 code/name pairs for private terminology review."""

import csv
import io
import json
import re
from collections import Counter
from zipfile import ZipFile

from filelock import FileLock

from ..knowledge.documents import canonical, digest
from ..knowledge.product_index import HOME, write_atomic
from ..knowledge.registry import PROJECT_ROOT
from ..knowledge.selection.execution_manifest import file_hash

ARCHIVE_PIN = "077a0718e87d8309ffe3a673f75b836a8e783dc36a646413ef97c71c12eab27e"
LICENSE_PIN = "05eb5069f8352b0513fe8c911d8a432e8ddc2d09f999b6f153617f2afd16ad85"
LICENSE = "https://loinc.org/kb/license"
FIELDS = ("LOINC_NUM", "LONG_COMMON_NAME", "STATUS", "CLASS", "SYSTEM", "PROPERTY", "VersionLastChanged")


def stage():
    source = PROJECT_ROOT / "local-data/manual-acquisition/Loinc_2.83.zip"
    if file_hash(source) != ARCHIVE_PIN:
        raise PermissionError("This release archive needs exact rights review.")
    directory = HOME / "terminology/loinc-2.83"
    directory.mkdir(exist_ok=True, parents=True)
    output, receipt = directory / "laboratory.jsonl", directory / "results.json"
    with FileLock(directory / "staging.lock", timeout=0):
        if receipt.is_file():
            previous = json.loads(receipt.read_bytes())
            if file_hash(output) != previous["sha256"]:
                raise PermissionError("The existing terminology staging artifact changed.")
            return previous
        counts = Counter()
        seen = set()
        pending = output.with_suffix(".tmp")
        with ZipFile(source) as archive:
            if digest(archive.read("LoincLicense_5.8.txt")) != LICENSE_PIN:
                raise PermissionError("The embedded license changed.")
            with archive.open("LoincTable/Loinc.csv") as stream, pending.open("wb") as writer:
                rows = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
                for row in rows:
                    counts["inspected"] += 1
                    if row["EXTERNAL_COPYRIGHT_NOTICE"] or row["EXTERNAL_COPYRIGHT_LINK"]:
                        counts["third_party_held"] += 1
                        continue
                    code = row["LOINC_NUM"]
                    if (
                        row["CLASSTYPE"] != "1" or row["STATUS"] != "ACTIVE"
                        or not row["LONG_COMMON_NAME"] or not re.fullmatch(r"[0-9]+-[0-9]", code)
                    ):
                        counts["outside_active_laboratory_scope"] += 1
                        continue
                    if code in seen:
                        counts["duplicate"] += 1
                        continue
                    seen.add(code)
                    writer.write(canonical({key: row[key] for key in FIELDS}) + b"\n")
        pending.replace(output)
        result = {
            "release": "2.83", "member": "LoincTable/Loinc.csv", "archive_sha256": ARCHIVE_PIN,
            "license_member": "LoincLicense_5.8.txt", "license_sha256": LICENSE_PIN,
            "license_url": LICENSE, "publisher": "Regenstrief Institute, Inc. and the LOINC Committee",
            "source_url": "https://loinc.org/downloads/", "counts": dict(counts) | {"staged": len(seen)},
            "bytes": output.stat().st_size, "sha256": file_hash(output),
            "operations": {"local_terminology_review": "staged", "rag": "held", "evaluation": "held",
                           "fine_tuning": "held", "redistribution": "held", "external_provider_sharing": "held"},
        }
        write_atomic(receipt, result)
        return result
