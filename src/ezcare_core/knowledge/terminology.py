"""Reviewed Orphadata Science release intake, separate from medical publications."""

import json
import re
from typing import Literal

from pydantic import Field

from .books import archive_members
from .corpus import MIB, _now
from .documents import canonical, digest, safe_xml
from .registry import KnowledgeError, Model

HOST = "www.orphadata.com"
SOURCE = "orphadata"
LICENSE = "https://creativecommons.org/licenses/by/4.0/legalcode"
RELEASES = {
    "nomenclature": (
        "/data/json/en_product1.json.tar.gz",
        "b3691511af69261c8eede0ae8bed74a0def006f8a67010ed267a02d0f94f6fb3",
        "tar.gz",
    ),
    "disease_relationships": (
        "/data/xml/en_product3_188.xml",
        "aa02ca3906a6d77c20f4cba4e9ed669a75b466e9582f8d93fbb046c14272209f",
        "xml",
    ),
}
ATTRIBUTION = "Orphanet, Orphadata Science, July 2026 release, INSERM, CC BY 4.0."
AI_DISCLOSURE = "Disclose the use of Orphanet/Orphadata in any third-party-facing LLM or AI-based tool or service."


class Term(Model):
    kind: Literal["term"] = "term"
    orpha_code: str = Field(pattern=r"^ORPHA:[1-9][0-9]{0,8}$")
    name: str = Field(min_length=1, max_length=900)
    synonyms: tuple[str, ...] = ()
    disease_type: str = ""
    disease_group: str = ""


class Relationship(Model):
    kind: Literal["relationship"] = "relationship"
    parent: str = Field(pattern=r"^ORPHA:[1-9][0-9]{0,8}$")
    child: str = Field(pattern=r"^ORPHA:[1-9][0-9]{0,8}$")
    relation: Literal["classification_parent"] = "classification_parent"


def code(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,8}", value):
        raise KnowledgeError("Invalid ORPHAcode in publisher release.")
    return f"ORPHA:{value}"


def _labels(values):
    return tuple(d["label"] for d in values if d.get("lang") == "en" and d.get("label"))


def _label(values):
    return next(iter(_labels(values)), "")


def _names(data):
    files = list(archive_members(data, {".json"}, expanded=48 * MIB, max_member=42 * MIB))
    if len(files) != 1 or files[0][0] != "en_product1.json":
        raise KnowledgeError("Unexpected Orphadata nomenclature archive member.")
    try:
        (root,) = json.loads(files[0][1])["JDBOR"]
        (availability,) = root["Availability"]
        (rights,) = availability["Licence"]
        if rights["ShortIdentifier"] != "CC-BY-4.0" or rights["LegalCode"] != LICENSE:
            raise KnowledgeError("Orphadata nomenclature rights require a new review.")
        (listing,) = root["DisorderList"]
        disorders = listing["Disorder"]
        if not 0 < len(disorders) == int(listing["count"]) <= 20_000:
            raise KnowledgeError("Orphadata nomenclature count does not match its source.")
        result = []
        for row in disorders:
            synonyms = row.get("SynonymList", [])
            result.append(
                Term(
                    orpha_code=code(row["OrphaCode"]),
                    name=_label(row["Name"]),
                    synonyms=tuple(dict.fromkeys(_labels(synonyms[0].get("Synonym", []))))
                    if synonyms
                    else (),
                    disease_type=_label(row["DisorderType"][0]["Name"]),
                    disease_group=_label(row["DisorderGroup"][0]["Name"]),
                )
            )
        if len({term.orpha_code for term in result}) != len(result):
            raise KnowledgeError("Duplicate ORPHAcodes in publisher release.")
        return root["date"], result
    except KnowledgeError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, IndexError):
        raise KnowledgeError("Malformed Orphadata nomenclature release.") from None


def _relationships(data):
    root = safe_xml(data)
    if (
        root.tag != "JDBOR"
        or root.findtext("./Availability/Licence/ShortIdentifier") != "CC-BY-4.0"
        or root.findtext("./Availability/Licence/LegalCode") != LICENSE
    ):
        raise KnowledgeError("Orphadata classification rights require a new review.")
    (classification,) = root.findall("./ClassificationList/Classification")
    edges = set()

    def visit(node, parent=None, path=frozenset()):
        current = code(node.findtext("./Disorder/OrphaCode"))
        if current in path or len(path) >= 40 or len(edges) >= 20_000:
            raise KnowledgeError("Orphadata classification exceeds structure limits.")
        if parent:
            edges.add((parent, current))
        for child in node.findall("./ClassificationNodeChildList/ClassificationNode"):
            visit(child, current, path | {current})

    for top in classification.findall("./ClassificationNodeRootList/ClassificationNode"):
        visit(top)
    if not edges:
        raise KnowledgeError("The Orphadata classification has no relationships.")
    return root.get("date", ""), [
        Relationship(parent=parent, child=child) for parent, child in sorted(edges)
    ]


def normalized_terms(category, data):
    return _names(data) if category == "nomenclature" else _relationships(data)


def validate_terminology_artifact(path, data):
    model = Term if "/nomenclature/" in path else Relationship
    for line in data.splitlines():
        model.model_validate_json(line)


async def acquire_terminology(corpus, fetch, options, limit):
    if options.domain and options.domain != "genetics_and_rare_diseases":
        return 0
    if options.category and options.category not in RELEASES:
        raise KnowledgeError("Choose nomenclature or disease_relationships for Orphadata.")
    pending = [
        (key, value)
        for key, value in RELEASES.items()
        if options.category in {None, key}
        and not corpus.db.execute(
            "SELECT 1 FROM terminology_releases WHERE source=? AND category=? AND hash=?",
            (SOURCE, key, value[1]),
        ).fetchone()
    ]
    for category, (path, expected_hash, ext) in pending[:limit]:
        data = await fetch.get(f"https://{HOST}{path}", HOST, re.escape(path), max_body=5 * MIB)
        if digest(data) != expected_hash:
            raise KnowledgeError("The Orphadata release changed and requires a new review.")
        released, records = normalized_terms(category, data)
        directory = f"{SOURCE}/{category}"
        with corpus.write_batch():
            raw = corpus.artifact(directory, "raw", ext, data)
            processed = corpus.artifact(
                directory,
                "processed",
                "jsonl",
                b"".join(canonical(row.model_dump(mode="json")) + b"\n" for row in records),
            )
            manifest = corpus.artifact(
                directory,
                "manifests",
                "json",
                canonical(
                    {
                        "source": SOURCE,
                        "release": released,
                        "sha256": expected_hash,
                        "url": f"https://{HOST}{path}",
                        "rights_url": LICENSE,
                        "attribution": ATTRIBUTION,
                        "ai_use_disclosure": AI_DISCLOSURE,
                        "normalized_scope": "ORPHA identifiers, English nomenclature and Orphanet classification edges",
                        "clinical_review": "pending",
                        "not_publication_records": True,
                    }
                ),
            )
            corpus.db.execute(
                "INSERT INTO terminology_releases VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    SOURCE,
                    category,
                    expected_hash,
                    raw,
                    processed,
                    manifest,
                    len(records) if category == "nomenclature" else 0,
                    len(records) if category == "disease_relationships" else 0,
                    _now(),
                ),
            )
    return min(limit, len(pending))
