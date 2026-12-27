"""Read exact names from retained terminology snapshots with their edition and source."""

import json
import sqlite3
from contextlib import closing

from filelock import FileLock

from .integrated_policy import HOME, PIN, policy
from .product_index import readonly, write_atomic
from .registry import PROJECT_ROOT
from .selection.execution_manifest import file_hash

LOINC = PROJECT_ROOT / "local-data/product-integration-001/terminology/loinc-2.83"
RXNORM = PROJECT_ROOT / "local-data/phase-d-functional-001/public"
TERMS = HOME / "terminology.sqlite3"
RECEIPT = HOME / "terminology.json"


def prepare(authorization):
    if authorization != PIN or not policy()["knowledge"]["terminology"]:
        raise PermissionError("Exact local terminology authorization required.")
    HOME.mkdir(parents=True, exist_ok=True)
    with FileLock(HOME / "terminology.lock", timeout=0):
        if RECEIPT.is_file() and TERMS.is_file():
            receipt = json.loads(RECEIPT.read_bytes())
            if receipt["authorization"] == PIN and receipt["sha256"] == file_hash(TERMS):
                return receipt
            raise ValueError("Existing terminology generation changed.")
        meta = json.loads((LOINC / "results.json").read_bytes())
        data = LOINC / "laboratory.jsonl"
        if (
            meta["release"] != "2.83"
            or data.stat().st_size > 20 * 1024**2
            or file_hash(data) != meta["sha256"]
        ):
            raise ValueError("LOINC source fingerprint differs from its local receipt.")
        with closing(sqlite3.connect(TERMS)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS laboratory(code TEXT PRIMARY KEY, label TEXT NOT NULL, search_name TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS lab_name ON laboratory(search_name);
                CREATE TABLE IF NOT EXISTS medication(term TEXT NOT NULL, concept TEXT NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL, PRIMARY KEY(term,concept));
            """)
            with db, data.open(encoding="utf-8") as stream:
                for line in stream:
                    record = json.loads(line)
                    label = record["LONG_COMMON_NAME"]
                    db.execute(
                        "INSERT OR IGNORE INTO laboratory VALUES (?,?,?)",
                        (record["LOINC_NUM"], label, label.casefold()),
                    )
                for term in ("acetaminophen", "paracetamol", "aspirin"):
                    source = RXNORM / f"rxnorm-{term}.json"
                    provenance = json.loads(source.with_suffix(".json.metadata.json").read_bytes())
                    if file_hash(source) != provenance["sha256"]:
                        raise ValueError("A retained RxNorm response changed.")
                    value = json.loads(source.read_bytes())
                    for group in value["drugGroup"]["conceptGroup"]:
                        for item in group.get("conceptProperties", []):
                            if len(item["name"]) <= 500:
                                db.execute(
                                    "INSERT OR IGNORE INTO medication VALUES (?,?,?,?)",
                                    (term, item["rxcui"], item["name"], group["tty"]),
                                )
            laboratory = db.execute("SELECT count(*) FROM laboratory").fetchone()[0]
            medication = db.execute("SELECT count(DISTINCT concept) FROM medication").fetchone()[0]
            if (
                db.execute("PRAGMA quick_check").fetchone() != ("ok",)
                or laboratory != meta["counts"]["staged"]
            ):
                raise ValueError("Terminology integrity check failed.")
        receipt = {
            "authorization": PIN,
            "sha256": file_hash(TERMS),
            "loinc_records": laboratory,
            "loinc_source": meta["source_url"],
            "loinc_license": meta["license_url"],
            "loinc_version": meta["release"],
            "rxnorm_records": medication,
            "rxnorm_version": json.loads((RXNORM / "rxnorm-version.json").read_bytes())["version"],
        }
        write_atomic(RECEIPT, receipt)
        return receipt


def search(kind, text):
    receipt = json.loads(RECEIPT.read_bytes())
    if receipt["authorization"] != PIN or file_hash(TERMS) != receipt["sha256"]:
        raise PermissionError("Terminology generation is unavailable.")
    term = " ".join(text.casefold().split())
    with readonly(TERMS) as db:
        if kind == "laboratory":
            rows = db.execute(
                "SELECT code,label FROM laboratory WHERE code=? OR search_name=? ORDER BY code LIMIT 8",
                (term, term),
            ).fetchall()
            return {
                "title": text.strip(),
                "count": len(rows),
                "candidates": [{"code": code, "name": name} for code, name in rows],
                "version": receipt["loinc_version"],
                "source": receipt["loinc_source"],
                "license": receipt["loinc_license"],
            }
        count = db.execute("SELECT count(*) FROM medication WHERE term=?", (term,)).fetchone()[0]
        rows = db.execute(
            "SELECT concept,name,type FROM medication WHERE term=? ORDER BY case when type='IN' then 0 when type='BN' then 1 else 2 end, name LIMIT 6",
            (term,),
        ).fetchall()
        return {
            "title": text.strip(),
            "count": count,
            "candidates": [{"code": code, "name": name, "type": tty} for code, name, tty in rows],
            "version": receipt["rxnorm_version"],
            "source": "https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html",
        }
