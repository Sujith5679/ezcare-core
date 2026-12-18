"""Prepare E5 wiring without activating a corpus or inferring external-sharing rights."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class E5Configuration:
    root: Path
    enabled: bool = False
    external_sharing_authorized: bool = False

    @classmethod
    def from_env(cls):
        return cls(Path(os.getenv("EZCARE_E5_DATA_ROOT", "data")).resolve())

    def adapter(self, *, retrieval_authorized=False):
        if not (self.enabled and retrieval_authorized and self.external_sharing_authorized):
            raise PermissionError(
                "Separate corpus execution and exact source/provider-sharing authority required."
            )
        from ..knowledge.answers.retrieval import E5Adapter

        return E5Adapter(self.root)


def may_share(citation, grants):
    """Exact revision grants; unknown, community and restricted rights fail closed."""
    span = citation.span
    grant = grants.get((span.document, span.version))
    return bool(
        grant
        and grant.get("provider") == "groq"
        and grant.get("external_sharing") is True
        and grant.get("collection")
        in {
            "medical_textbooks",
            "research_publications",
            "patient_education",
            "authoritative_clinical_evidence",
        }
        and citation.license in {"cc0_1_0", "cc_by_4_0"}
    )
