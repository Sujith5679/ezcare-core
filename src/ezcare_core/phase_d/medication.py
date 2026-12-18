"""Offline, versioned RxNorm names acquired under the exact Phase D public permit.

No name lookup sends the current chat, identifiers or clinical records externally.
Source product names are candidates, never Indian brand/clinical verification.
"""

import json
import re
import time

from ..knowledge.documents import digest
from ..medications.contracts import ReferenceName
from ..medications.reference import normalized


class RxNormNames:
    def __init__(self, permit):
        self.permit = permit

    def lookup(self, text):
        self.permit.check()
        folder = self.permit.home / "public"
        version_path = folder / "rxnorm-version.json"
        if not version_path.exists():
            return ()
        version = self.read(version_path)
        version = str(version.get("version", "unknown"))
        candidates = []
        words = normalized(text)
        for key in ("aspirin", "acetaminophen", "paracetamol"):
            path = folder / f"rxnorm-{key}.json"
            if not path.exists():
                continue
            body = self.read(path)
            metadata = json.loads(
                path.with_suffix(".json.metadata.json").read_text(encoding="utf-8")
            )
            if time.time() - metadata["retrieved_at"] > 86400:
                continue
            for group in body.get("drugGroup", {}).get("conceptGroup", [])[:12]:
                tty = group.get("tty")
                if tty not in {"SCD", "SBD", "GPCK", "BPCK", "IN", "BN"}:
                    continue
                for item in group.get("conceptProperties", [])[:64]:
                    name, rxcui = item.get("name", ""), item.get("rxcui", "")
                    if (
                        not isinstance(name, str)
                        or not 1 <= len(name) <= 500
                        or not re.fullmatch(r"[0-9]{1,12}", str(rxcui))
                    ):
                        continue
                    aliases = [key, *re.findall(r"\[([^\]]+)\]", name)]
                    if not any(
                        re.search(r"(?<!\w)" + re.escape(normalized(a)) + r"(?!\w)", words)
                        for a in aliases
                    ):
                        continue
                    candidates.append(
                        ReferenceName(
                            name=name,
                            rxcui=str(rxcui),
                            term_type=tty,
                            source_url=metadata["url"],
                            source_version=version,
                            retrieved_at=metadata["retrieved_at"],
                            source_sha256=metadata["sha256"],
                        )
                    )
        return tuple(
            {c.rxcui: c for c in sorted(candidates, key=lambda c: (c.term_type, c.name))}.values()
        )[:8]

    def read(self, path):
        raw = path.read_bytes()
        meta = json.loads(
            path.with_suffix(path.suffix + ".metadata.json").read_text(encoding="utf-8")
        )
        if digest(raw) != meta["sha256"] or len(raw) > 1024**2:
            raise ValueError("RxNorm source receipt changed")
        receipt = next(
            (r for r in self.permit.read()["public_requests"] if r["url"] == meta["url"]), {}
        )
        if (
            receipt.get("status") != "retained"
            or receipt.get("sha256") != meta["sha256"]
            or receipt.get("file") != path.name
        ):
            raise ValueError("RxNorm data is not bound to the acquisition receipt")
        return json.loads(raw)
