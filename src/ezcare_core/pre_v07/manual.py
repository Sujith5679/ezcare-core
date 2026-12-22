"""Import owner-supplied publisher exports into private, inactive staging."""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from ..knowledge.diversification.parsers import export_parts, normalize, privacy_hold
from ..knowledge.documents import canonical, digest
from ..knowledge.oer import rights
from ..knowledge.registry import PROJECT_ROOT, safe_path

BOOKS = {"medterm", "healthalts"}
MAX_EXPORT = 24 * 1024**2


def checked_file(folder, item, limit):
    name = item["file"]
    if Path(name).name != name or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}", name):
        raise ValueError("Use a plain file name in the inbox")
    path = safe_path(folder, name)
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if not data or len(data) > limit or digest(data) != item["sha256"]:
        raise ValueError("File is empty, oversized, or differs from its declared SHA-256")
    return data


def import_book(folder, *, home=None):
    folder = Path(folder).resolve()
    repo_inbox = PROJECT_ROOT / "local-data/manual-acquisition"
    if home is None and not folder.is_relative_to(repo_inbox.resolve()):
        raise ValueError("Place the manifest and exports under local-data/manual-acquisition")
    with safe_path(folder, "manifest.json").open("rb") as file:
        manifest_bytes = file.read(16_385)
    if len(manifest_bytes) > 16_384:
        raise ValueError("Manifest exceeds its size limit")
    manifest = json.loads(manifest_bytes)
    book = manifest["book"]
    if manifest["schema_version"] != 1 or book not in BOOKS:
        raise ValueError("Unsupported publisher or export type")
    publisher = f"https://wtcs.pressbooks.pub/{book}/"
    export = publisher + "open/download?type=xhtml"
    if manifest["catalogue"]["url"] != publisher or manifest["export"]["url"] != export:
        raise ValueError("Use the official publisher catalogue and export URLs")
    if (
        urlsplit(export).scheme != "https"
        or manifest["acquisition"] != "owner_downloaded_with_permission"
    ):
        raise ValueError("Owner-acquired publisher files required")
    acquired = date.fromisoformat(manifest["acquired_on"])
    if acquired > date.today():
        raise ValueError("Acquisition date is in the future")
    catalogue = checked_file(folder, manifest["catalogue"], 2 * 1024**2)
    raw = checked_file(folder, manifest["export"], MAX_EXPORT)
    decision = rights(catalogue)
    if (
        decision["rights_state"] != "permitted_text_scope_with_conditions"
        or rights(raw)["no_ai_clause"]
    ):
        raise PermissionError("Exact publisher rights require review")
    admitted, held, seen = [], 0, set()
    for section, line, anchor in export_parts(raw):
        if len(admitted) + held >= 500:
            raise ValueError("Chapter count exceeds the batch cap")
        rows = normalize({"kind": "book", "url": export, "book": book}, section, parent=catalogue)
        for record in rows:
            usable = [
                s
                for index, s in enumerate(record["sections"], 1)
                if str(index) not in record.get("section_holds", {}) and not privacy_hold(s["text"])
            ]
            if record["state"] != "candidate" or not usable:
                held += 1
                continue
            signature = digest(canonical(usable))
            if signature in seen:
                held += 1
                continue
            seen.add(signature)
            admitted.append(
                {
                    "document_id": f"openrn:{book}:{anchor}",
                    "source_url": export + "#" + anchor,
                    "line": line,
                    "version": digest(section),
                    "record_sha256": signature,
                    "raw_sha256": digest(raw),
                    "training_split_group": f"openrn:{book}",
                    "acquired_on": acquired.isoformat(),
                    "license": record["license_id"],
                    "permissions": record["permissions"] | {"external_provider_sharing": "held"},
                    "clinical_review": "pending",
                    "training_execution_authorized": False,
                    "sections": usable,
                }
            )
    generation = digest(canonical(manifest))
    root = Path(home or PROJECT_ROOT / "local-data/manual-staging") / generation
    root.mkdir(parents=True, exist_ok=False)
    (root / "source-manifest.json").write_bytes(canonical(manifest))
    (root / "normalized.chapters.jsonl").write_bytes(
        b"".join(canonical(r) + b"\n" for r in admitted)
    )
    result = {
        "generation": generation,
        "chapters": len(admitted),
        "held_or_duplicate": held,
        "qualified_publications": 0,
        "application_activation": False,
        "training_cleared": 0,
    }
    (root / "results.json").write_bytes(canonical(result))
    return result
