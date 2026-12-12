"""Validated acquisition policy and portable workspace paths."""

import re
from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

PROJECT_ROOT = Path(__file__).resolve().parents[3]
APPROVED_ID = "medlineplus_health_topics"
APPROVED_METHOD = "medlineplus_health_topics_zip"
APPROVED_LICENSE = "nlm_us_public_domain_summaries"
CATALOG = "https://medlineplus.gov/xml.html"
ATTRIBUTION = "Source: MedlinePlus, National Library of Medicine."
_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,115}")
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?")
NonEmpty = Annotated[str, Field(min_length=1, max_length=600)]
NLM_REUSE = "https://medlineplus.gov/about/using/usingcontent/"
GOVERNMENT_TEXT = {
    "niddk": (
        "https://www.niddk.nih.gov/health-information/",
        "https://www.niddk.nih.gov/copyright",
        "niddk",
    ),
    "nci": (
        "https://www.cancer.gov/",
        "https://www.cancer.gov/policies/copyright-reuse",
        "nih/nci",
    ),
    "nhlbi": (
        "https://www.nhlbi.nih.gov/health",
        "https://www.nhlbi.nih.gov/about/contact/trademark-branding-and-logo",
        "nih/nhlbi",
    ),
    "nimh": (
        "https://www.nimh.nih.gov/health",
        "https://www.nimh.nih.gov/index.php/site-info/policies",
        "nih/nimh",
    ),
    "niams": (
        "https://www.niams.nih.gov/health-topics",
        "https://www.niams.nih.gov/disclaimer",
        "nih/other_institutes/niams",
    ),
    "nei": (
        "https://www.nei.nih.gov/eye-health-information",
        "https://www.nei.nih.gov/web-policies/copyright-policy",
        "nih/other_institutes/nei",
    ),
}
EXPANSION_POLICIES = {
    **{
        key: ("reviewed_item_manifest", f"{key}_agency_text", official, policy, {"html"}, directory)
        for key, (official, policy, directory) in GOVERNMENT_TEXT.items()
    },
    "ncbi_bookshelf": (
        "reviewed_litarch_bits",
        "bookshelf_item_license",
        "https://ftp.ncbi.nlm.nih.gov/pub/litarch/file_list.csv",
        "https://www.ncbi.nlm.nih.gov/sites/books/NBK554846/",
        {"xml"},
        "ncbi_bookshelf",
    ),
    "ahrq": (
        "reviewed_litarch_bits",
        "ahrq_item_license",
        "https://www.ahrq.gov/",
        "https://www.ahrq.gov/faqs/index.html?page=3",
        {"xml"},
        "ahrq",
    ),
    "orphadata": (
        "orphadata_exact_science_release",
        "orphadata_cc_by_4_0",
        "https://sciences.orphadata.com/alignments/",
        "https://www.orphadata.com/legal-notice/",
        {"xml", "json"},
        "orphadata",
    ),
    "medlineplus_genetics": (
        "nlm_genetics_bulk_and_index",
        "nlm_us_public_domain_summaries",
        "https://medlineplus.gov/about/developers/geneticsdatafilesapi/",
        NLM_REUSE,
        {"xml", "html"},
        "medlineplus/genetics",
    ),
    "medlineplus_medical_tests": (
        "nlm_medical_tests_index",
        "nlm_us_public_domain_test_information",
        "https://medlineplus.gov/lab-tests/",
        NLM_REUSE,
        {"html"},
        "medlineplus/medical_tests",
    ),
    "pubmed_central": (
        "pmc_cloud_versioned_jats",
        "pmc_article_license_required",
        "https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/",
        "https://pmc.ncbi.nlm.nih.gov/tools/openftlist/",
        {"xml", "json"},
        "pubmed_central",
    ),
    "europe_pmc": (
        "europe_pmc_open_jats",
        "europe_pmc_article_license_required",
        "https://europepmc.org/RestfulWebService",
        "https://europepmc.org/downloads",
        {"xml", "json"},
        "europe_pmc",
    ),
    "nhm": (
        "reviewed_item_manifest",
        "nhm_item_review",
        "https://www.nhm.gov.in/",
        "https://www.nhm.gov.in/nhm/nrhm/index4.php?lang=1&level=0&lid=13&linkid=8",
        {"pdf", "html"},
        "nhm",
    ),
    "ncvbdc": (
        "reviewed_item_manifest",
        "ncvbdc_item_review",
        "https://ncvbdc.mohfw.gov.in/",
        "https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&lid=3827&linkid=537",
        {"pdf", "html"},
        "ncvbdc",
    ),
    "who": (
        "reviewed_item_manifest",
        "who_item_license_required",
        "https://www.who.int/publications",
        "https://www.who.int/about/policies/publishing/copyright",
        {"pdf", "html"},
        "who",
    ),
    "cdc": (
        "reviewed_item_manifest",
        "cdc_item_license_required",
        "https://stacks.cdc.gov/",
        "https://stacks.cdc.gov/Content%20and%20Copyright",
        {"pdf", "html"},
        "cdc",
    ),
}


class KnowledgeError(ValueError):
    """An ingestion error safe to display in the local CLI."""


def component(value: str) -> str:
    if not _NAME.fullmatch(value) or value.endswith(".") or _RESERVED.fullmatch(value):
        raise KnowledgeError("Unsafe dataset path component.")
    return value


def safe_path(root: Path, *parts: str) -> Path:
    path = root
    for part in parts:
        path /= component(part)
        if path.is_symlink() or path.is_junction():
            raise KnowledgeError("Dataset paths must stay inside the configured root.")
    if not path.resolve().is_relative_to(root):
        raise KnowledgeError("Dataset paths must stay inside the configured root.")
    return path


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Source(Model):
    id: NonEmpty
    name: NonEmpty
    publisher: NonEmpty
    official_url: NonEmpty
    policy_url: NonEmpty
    method: NonEmpty
    formats: tuple[Literal["xml", "json", "html", "pdf", "zip"], ...] = Field(min_length=1)
    jurisdiction: NonEmpty
    license_id: NonEmpty
    reuse: NonEmpty
    published_on: date | None = None
    revised_on: date | None = None
    frequency: NonEmpty
    trust: NonEmpty
    review: NonEmpty
    audience: NonEmpty
    enabled: bool = Field(strict=True)
    directory: NonEmpty

    @field_validator("official_url", "policy_url")
    @classmethod
    def official_https(cls, value: str) -> str:
        url = urlsplit(value)
        if (
            url.scheme != "https"
            or url.hostname is None
            or not re.fullmatch(r"[a-z0-9.-]+", url.netloc)
            or "." not in url.netloc
            or url.fragment
            or any(char.isspace() for char in value)
        ):
            raise ValueError("Use a canonical HTTPS publisher URL.")
        return value

    @field_validator("id", "license_id")
    @classmethod
    def safe_id(cls, value: str) -> str:
        return component(value)

    @field_validator("directory")
    @classmethod
    def safe_directory(cls, value: str) -> str:
        parts = value.split("/")
        if len(parts) > 3:
            raise ValueError("Dataset directory is too deeply nested.")
        return "/".join(component(part) for part in parts)

    @model_validator(mode="after")
    def reviewed_acquisition(self) -> "Source":
        if self.enabled and self.id in EXPANSION_POLICIES:
            if (
                self.method,
                self.license_id,
                self.official_url,
                self.policy_url,
                set(self.formats),
                self.directory,
            ) != EXPANSION_POLICIES[self.id]:
                raise ValueError(
                    "Enabled sources require a supported acquisition and rights policy."
                )
            return self
        if self.enabled and (
            self.id != APPROVED_ID
            or self.method != APPROVED_METHOD
            or self.license_id != APPROVED_LICENSE
            or self.official_url != CATALOG
            or self.policy_url != "https://medlineplus.gov/about/using/usingcontent/"
            or set(self.formats) != {"zip", "xml"}
            or self.directory != "medlineplus/health_topics"
        ):
            raise ValueError("Enabled sources require a supported acquisition and rights policy.")
        return self


class Registry(Model):
    schema_version: Literal[1]
    policy_checked_on: date
    sources: tuple[Source, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def separated_datasets(self) -> "Registry":
        if len({source.id for source in self.sources}) != len(self.sources):
            raise ValueError("Source identifiers must be unique.")
        paths = sorted(source.directory + "/" for source in self.sources)
        if any(right.startswith(left) for left, right in zip(paths, paths[1:], strict=False)):
            raise ValueError("Registered dataset directories must be separate.")
        return self

    def source(self, source_id: str) -> Source:
        source = next((entry for entry in self.sources if entry.id == source_id), None)
        if source is None:
            raise KnowledgeError("Unknown source identifier. Run list-sources for available IDs.")
        return source


def load_registry() -> Registry:
    try:
        path = PROJECT_ROOT / "data" / "registry" / "sources.json"
        return Registry.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise KnowledgeError("The tracked source registry is missing or invalid.") from None
