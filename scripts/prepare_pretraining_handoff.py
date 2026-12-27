"""Export review-only instruction candidates and source metadata from the audited archive."""

import json
import re
from collections import Counter

from ezcare_core.knowledge.diversification.parsers import privacy_hold
from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.integrated_index import active, usable_paragraph
from ezcare_core.knowledge.integrated_reference import source_section
from ezcare_core.knowledge.product_index import readonly, write_atomic
from ezcare_core.knowledge.registry import PROJECT_ROOT

HOME = PROJECT_ROOT / "local-data/pretraining-runtime/training-review"
THIRD_PARTY = re.compile(
    r"\b(?:reprinted|adapted from|reproduced|express permission|case series|case report)\b", re.I
)
OPERATIONS = {
    "rag": "local_educational_reference",
    "evaluation": "independent_review_required",
    "fine_tuning": "held_pending_exact_source_and_dataset_review",
    "redistribution": "held",
    "external_provider_sharing": "held",
}


def export():
    archive, generation = active()
    home = HOME / generation["generation"]
    home.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    manifest, drafts, documents, unique = [], [], set(), set()
    with readonly(archive) as db:
        cursor = db.execute("SELECT record FROM passages ORDER BY document,id")
        for (raw,) in cursor:
            packet = json.loads(raw)
            license_id = packet["license_id"]
            counts["reviewed_passages"] += 1
            if license_id not in {"cc_by_4_0", "cc0_1_0"}:
                counts["rights_held"] += 1
                continue
            document = packet["document_id"]
            if document in documents:
                continue
            body = packet["text"]
            if not usable_paragraph(body) or privacy_hold(body) or THIRD_PARTY.search(body):
                counts["privacy_or_content_held"] += 1
                continue
            if packet["span_sha256"] in unique or not source_section(packet):
                counts["duplicate_or_untraceable"] += 1
                continue
            documents.add(document)
            unique.add(packet["span_sha256"])
            row = {
                "document_id": document,
                "version": packet["version"],
                "raw_sha256": packet["file_sha256"],
                "record_sha256": packet["span_sha256"],
                "source_url": packet["source_url"],
                "license": license_id,
                "license_url": packet["license_url"],
                "attribution": packet["attribution"],
                "operations": OPERATIONS,
                "training_execution_authorized": False,
            }
            manifest.append(row)
            drafts.append(
                {
                    "document_id": document,
                    "version": packet["version"],
                    "instruction": "In the supplied excerpt, reproduce the source's wording with its citation. Interpret it as general education only.",
                    "evidence": body,
                    "response": {
                        "excerpt": body,
                        "citation": packet["source_url"],
                        "status": "source_excerpt",
                    },
                    "license_url": packet["license_url"],
                    "attribution": packet["attribution"],
                    "review_status": "held_pending_rights_quality_and_independent_clinical_review",
                    "training_execution_authorized": False,
                }
            )
    artifacts = {"source-metadata.jsonl": manifest, "instruction-candidates.jsonl": drafts}
    for name, rows in artifacts.items():
        encoded = b"".join(canonical(row) + b"\n" for row in rows)
        path = home / name
        if path.exists() and path.read_bytes() != encoded:
            raise ValueError("The versioned training-review export changed.")
        if not path.exists():
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(encoded)
            temporary.replace(path)
    result = {
        "source_generation": generation["generation"],
        "source_sha256": generation["sha256"],
        "candidate_count": len(drafts),
        "dispositions": dict(counts),
        "training_cleared": 0,
        "training_executed": False,
        "artifacts": {name: digest((home / name).read_bytes()) for name in artifacts},
    }
    write_atomic(home / "results.json", result)
    return result


if __name__ == "__main__":
    print(json.dumps(export()), flush=True)
