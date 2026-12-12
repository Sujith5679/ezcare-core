"""Immutable snapshots, incremental processing and the central dataset inventory."""

import json
import os
import re
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal

from filelock import FileLock
from pydantic import Field, ValidationError, model_validator

from .documents import Document, HexDigest, canonical, content_hash, digest
from .medlineplus import (
    MAX_ARCHIVE,
    MAX_TOPICS,
    NORMALIZER_VERSION,
    MedlinePlus,
    archive_topics,
    eligible_language,
    normalize,
    record_key,
)
from .registry import APPROVED_ID, ATTRIBUTION, KnowledgeError, Model, Registry, Source, safe_path

Version = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}-[a-f0-9]{64}$")]
_VERSION = re.compile(r"\d{4}-\d{2}-\d{2}-[a-f0-9]{64}")
MAX_PROCESSED = 64 * 1024 * 1024
MAX_MANIFEST = 5 * 1024 * 1024


class Download(Model):
    schema_version: Literal[1] = 1
    source_id: Literal["medlineplus_health_topics"] = APPROVED_ID
    version: Version
    publisher_date: date
    acquired_at: datetime
    url: str
    sha256: HexDigest
    size: int = Field(gt=0, le=MAX_ARCHIVE)
    topics_seen: int = Field(gt=0, le=MAX_TOPICS)
    license_id: str
    policy_url: str
    attribution: str
    fixture: bool

    @model_validator(mode="after")
    def consistent_release(self) -> "Download":
        if (
            self.version != f"{self.publisher_date}-{self.sha256}"
            or self.url
            != f"https://medlineplus.gov/xml/mplus_topics_compressed_{self.publisher_date}.zip"
            or self.acquired_at.utcoffset() is None
        ):
            raise ValueError("Download provenance is inconsistent.")
        return self


class Rejection(Model):
    record_number: int = Field(gt=0)
    document_id: str | None = None
    kind: Literal["quarantined", "duplicate"]
    reason: str


class Processed(Model):
    schema_version: Literal[1] = 1
    acquisition: Download
    normalizer_version: Literal[1] = NORMALIZER_VERSION
    baseline: Version | None = None
    processed_at: datetime
    document_sha256: HexDigest
    document_bytes: int = Field(ge=0, le=MAX_PROCESSED)
    rejection_sha256: HexDigest
    documents: dict[str, HexDigest]
    excluded_language: int = Field(ge=0)
    quarantined: int = Field(ge=0)
    duplicates: int = Field(ge=0)
    reused: int = Field(ge=0)
    added: tuple[str, ...]
    modified: tuple[str, ...]
    withdrawn: tuple[str, ...]
    withheld: tuple[str, ...]
    review_status: Literal["pending_clinical_review"] = "pending_clinical_review"

    @model_validator(mode="after")
    def counts_match(self) -> "Processed":
        if (
            len(self.documents) + self.excluded_language + self.quarantined + self.duplicates
            != self.acquisition.topics_seen
            or self.reused > len(self.documents)
            or self.processed_at.utcoffset() is None
        ):
            raise ValueError("Processed snapshot counts are inconsistent.")
        return self


def _bounded(path: Path, limit: int) -> bytes:
    try:
        with path.open("rb") as file:
            data = file.read(limit + 1)
    except OSError:
        raise KnowledgeError("A required dataset artifact is missing or unreadable.") from None
    if len(data) > limit:
        raise KnowledgeError("A local dataset artifact exceeds its size limit.")
    return data


def _read_model[Entry: Model](path: Path, model: type[Entry]) -> Entry:
    try:
        return model.model_validate_json(_bounded(path, MAX_MANIFEST))
    except ValidationError:
        raise KnowledgeError("A dataset manifest is malformed.") from None


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix="pending-", suffix=".tmp", delete=False
        ) as out:
            temporary = Path(out.name)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class Pipeline:
    def __init__(
        self,
        root: Path,
        registry: Registry,
        *,
        adapter: MedlinePlus | None = None,
        fixture: bool = False,
    ) -> None:
        self.registry = registry
        self.adapter = adapter if adapter is not None else MedlinePlus()
        self.fixture = fixture
        destination = root.resolve()
        self.root = (
            safe_path(destination, "evaluation", "ingestion_fixture") if fixture else destination
        )

    def path(self, source: Source, *parts: str) -> Path:
        return safe_path(self.root, "datasets", *source.directory.split("/"), *parts)

    def _lock(self) -> FileLock:
        path = safe_path(self.root, "registry", "pipeline.lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        return FileLock(path, timeout=60)

    @staticmethod
    def _approved(source: Source) -> None:
        if not source.enabled or source.id != APPROVED_ID:
            raise KnowledgeError("This source is disabled pending acquisition and rights review.")

    def _ensure_dataset(self, source: Source) -> None:
        for name in ("raw", "processed", "manifests", "quarantine"):
            self.path(source, name).mkdir(parents=True, exist_ok=True)
        readme = self.path(source) / "README.md"
        if readme.is_symlink() or readme.is_junction():
            raise KnowledgeError("A dataset README must remain inside its dataset directory.")
        if not readme.exists():
            text = (
                f"# {source.name}\n\n"
                f"Published by {source.publisher}.\n\n{source.reuse}\n\n"
                f"Documentation and conditions appear on the publisher's sites. [{source.name}]({source.official_url}) · [Reuse policy]({source.policy_url})\n\n"
                f"{'This is a synthetic evaluation fixture.' if self.fixture else 'Acquisition is permitted. Clinical review is pending.'}\n\n"
                f"Run `ezcare-knowledge stats {source.id}` from Core with this data root for current versions and counts.\n"
            )
            _write(readme, text.encode())

    def _manifest(self, source: Source, name: str) -> Path:
        return self.path(source, "manifests", name)

    def _downloads(self, source: Source) -> list[Download]:
        found = []
        for path in self.path(source, "manifests").glob("*.download.json"):
            version = path.name.removesuffix(".download.json")
            if _VERSION.fullmatch(version) is None:
                raise KnowledgeError("A download manifest filename is invalid.")
            entry = _read_model(self._manifest(source, path.name), Download)
            if (
                entry.version != version
                or entry.source_id != source.id
                or entry.fixture != self.fixture
                or entry.license_id != source.license_id
                or entry.policy_url != source.policy_url
                or entry.attribution != ATTRIBUTION
            ):
                raise KnowledgeError(
                    "A download manifest does not match its source or rights policy."
                )
            found.append(entry)
        return sorted(
            found, key=lambda value: (value.publisher_date, value.acquired_at, value.version)
        )

    def _processed(self, source: Source, downloads: list[Download]) -> list[Processed]:
        found = []
        for acquisition in downloads:
            path = self._manifest(source, f"{acquisition.version}.json")
            if path.is_file():
                record = _read_model(path, Processed)
                if record.acquisition != acquisition:
                    raise KnowledgeError("Processed and download manifests disagree.")
                found.append(record)
        return found

    def _raw(self, source: Source, entry: Download) -> bytes:
        data = _bounded(self.path(source, "raw", f"{entry.sha256}.zip"), MAX_ARCHIVE)
        if len(data) != entry.size or digest(data) != entry.sha256:
            raise KnowledgeError("Raw archive checksum or size does not match the manifest.")
        return data

    async def updates(self, source: Source) -> dict:
        self._approved(source)
        releases = await self.adapter.releases()
        newest = max(releases)
        cached = self._downloads(source)
        return {
            "source": source.id,
            "publisher_date": newest.isoformat(),
            "archive_url": releases[newest],
            "downloaded": any(item.publisher_date == newest for item in cached),
        }

    async def download(self, source: Source, release: date | None = None) -> tuple[Download, bool]:
        self._approved(source)
        with self._lock():
            cached = self._downloads(source)
            if release is not None and (
                entry := next((entry for entry in cached if entry.publisher_date == release), None)
            ):
                self._raw(source, entry)
                self._save_inventory()
                return entry, False
            catalog = await self.adapter.releases()
            selected = max(catalog) if release is None else release
            if selected not in catalog:
                raise KnowledgeError(
                    "Requested release is outside the publisher's current catalog."
                )
            if entry := next((item for item in cached if item.publisher_date == selected), None):
                self._raw(source, entry)
                self._save_inventory()
                return entry, False

            self._ensure_dataset(source)
            data = await self.adapter.archive(catalog[selected])
            signature = digest(data)
            version = f"{selected}-{signature}"
            try:
                topics = archive_topics(data, selected)
            except KnowledgeError as exc:
                _write(
                    self.path(source, "quarantine", f"rejected-{version}.json"),
                    canonical(
                        {
                            "url": catalog[selected],
                            "sha256": signature,
                            "bytes": len(data),
                            "reason": str(exc),
                        }
                    ),
                )
                self._save_inventory()
                raise
            entry = Download(
                version=version,
                publisher_date=selected,
                acquired_at=datetime.now(UTC),
                url=catalog[selected],
                sha256=signature,
                size=len(data),
                topics_seen=len(topics),
                license_id=source.license_id,
                policy_url=source.policy_url,
                attribution=ATTRIBUTION,
                fixture=self.fixture,
            )
            _write(self.path(source, "raw", f"{signature}.zip"), data)
            _write(
                self._manifest(source, f"{version}.download.json"),
                canonical(entry.model_dump(mode="json")),
            )
            self._save_inventory()
            return entry, True

    def _select(self, source: Source, version: str | None) -> tuple[list[Download], Download]:
        entries = self._downloads(source)
        entry = next(
            (item for item in reversed(entries) if version is None or item.version == version), None
        )
        if entry is None:
            raise KnowledgeError("No downloaded version matches the request.")
        return entries, entry

    def _documents(self, source: Source, manifest: Processed) -> dict[str, Document]:
        version = manifest.acquisition.version
        data = _bounded(self.path(source, "processed", f"{version}.jsonl"), MAX_PROCESSED)
        if len(data) != manifest.document_bytes or digest(data) != manifest.document_sha256:
            raise KnowledgeError("Processed document checksum or size does not match the manifest.")
        result: dict[str, Document] = {}
        try:
            for line in data.splitlines():
                document = Document.model_validate_json(line)
                if (
                    document.document_id in result
                    or not re.fullmatch(
                        rf"{re.escape(source.id)}:[0-9]{{1,15}}", document.document_id
                    )
                    or document.source_id != source.id
                    or document.source_version != version
                    or document.publisher != source.publisher
                    or document.attribution != ATTRIBUTION
                    or document.license_id != source.license_id
                    or document.policy_url != source.policy_url
                    or document.language != "en"
                    or not re.fullmatch(
                        r"https://medlineplus\.gov/[a-zA-Z0-9_-]+\.html", document.source_url
                    )
                    or content_hash(document.title, document.sections) != document.content_sha256
                ):
                    raise KnowledgeError(
                        "A document fails provenance, licensing or content validation."
                    )
                result[document.document_id] = document
        except ValidationError:
            raise KnowledgeError("Processed document data is malformed.") from None
        if {key: record.content_sha256 for key, record in result.items()} != manifest.documents:
            raise KnowledgeError("Processed document inventory does not match its manifest.")
        if len(set(manifest.documents.values())) != len(result):
            raise KnowledgeError("Processed documents contain an unrecorded duplicate.")
        return result

    def _validate_processed(self, source: Source, record: Processed) -> None:
        self._documents(source, record)
        version = record.acquisition.version
        rejections = _bounded(self.path(source, "quarantine", f"{version}.json"), MAX_MANIFEST)
        if digest(rejections) != record.rejection_sha256:
            raise KnowledgeError("Quarantine inventory checksum does not match the manifest.")
        try:
            reasons = [Rejection.model_validate(item) for item in json.loads(rejections)]
        except (TypeError, ValueError):
            raise KnowledgeError("Quarantine inventory is malformed.") from None
        counts = Counter(item.kind for item in reasons)
        if counts["quarantined"] != record.quarantined or counts["duplicate"] != record.duplicates:
            raise KnowledgeError("Quarantine counts do not match the manifest.")

    def validate(self, source: Source, version: str | None = None) -> dict:
        self._approved(source)
        with self._lock():
            entries, entry = self._select(source, version)
            archive_topics(self._raw(source, entry), entry.publisher_date)
            processed = next(
                (
                    record
                    for record in self._processed(source, entries)
                    if record.acquisition == entry
                ),
                None,
            )
            if processed is not None:
                self._validate_processed(source, processed)
            return {
                "version": entry.version,
                "archive": "valid",
                "processed": "valid" if processed is not None else "not_processed",
            }

    def process(self, source: Source, version: str | None = None) -> tuple[Processed, bool]:
        self._approved(source)
        with self._lock():
            entries, entry = self._select(source, version)
            data = self._raw(source, entry)
            processed = self._processed(source, entries)
            if current := next(
                (record for record in processed if record.acquisition == entry), None
            ):
                self._validate_processed(source, current)
                self._save_inventory()
                return current, False
            prior = next(
                (
                    record
                    for record in reversed(processed)
                    if record.acquisition.publisher_date < entry.publisher_date
                ),
                None,
            )
            previous = self._documents(source, prior) if prior is not None else {}
            record, normalized, quarantine = self._normalize(source, entry, data, prior, previous)
            _write(self.path(source, "processed", f"{entry.version}.jsonl"), normalized)
            _write(self.path(source, "quarantine", f"{entry.version}.json"), quarantine)
            _write(
                safe_path(self.root, "reports", source.id, f"{entry.version}.json"),
                canonical(record.model_dump(mode="json", exclude={"documents"})),
            )
            _write(
                self._manifest(source, f"{entry.version}.json"),
                canonical(record.model_dump(mode="json")),
            )
            self._save_inventory()
            return record, True

    def _normalize(
        self,
        source: Source,
        entry: Download,
        data: bytes,
        prior: Processed | None,
        previous: dict[str, Document],
    ) -> tuple[Processed, bytes, bytes]:
        topics = archive_topics(data, entry.publisher_date)
        english_topics = [
            (number, topic) for number, topic in enumerate(topics, 1) if eligible_language(topic)
        ]
        ids = Counter(topic.get("id", "") for _, topic in english_topics)
        present = {f"{source.id}:{item}" for item in ids}
        documents: dict[str, Document] = {}
        hashes: dict[str, str] = {}
        rejected: list[Rejection] = []
        added, modified = [], []
        reused = 0
        for number, topic in sorted(
            english_topics, key=lambda pair: (pair[1].get("id", ""), pair[0])
        ):
            identifier = None
            try:
                upstream_id, fingerprint = record_key(topic)
                identifier = f"{source.id}:{upstream_id}"
                if ids[upstream_id] != 1:
                    raise KnowledgeError("The source contains conflicting topic identifiers.")
                old = previous.get(identifier)
                if old is not None and old.source_record_sha256 == fingerprint:
                    document = old.model_copy(update={"source_version": entry.version})
                    copied = True
                else:
                    document = normalize(topic, source, entry.version, upstream_id, fingerprint)
                    copied = False
                if original := hashes.get(document.content_sha256):
                    rejected.append(
                        Rejection(
                            record_number=number,
                            document_id=identifier,
                            kind="duplicate",
                            reason=f"Same normalized title and text as {original}.",
                        )
                    )
                    continue
                hashes[document.content_sha256] = identifier
                documents[identifier] = document
                reused += int(copied)
                if old is None:
                    added.append(identifier)
                elif not copied:
                    excluded = {"source_version", "source_record_sha256"}
                    if old.model_dump(exclude=excluded) != document.model_dump(exclude=excluded):
                        modified.append(identifier)
            except KnowledgeError as exc:
                rejected.append(
                    Rejection(
                        record_number=number,
                        document_id=identifier,
                        kind="quarantined",
                        reason=str(exc),
                    )
                )

        normalized = b"".join(
            canonical(document.model_dump(mode="json")) + b"\n" for document in documents.values()
        )
        quarantine = canonical([entry.model_dump(mode="json") for entry in rejected])
        counts = Counter(entry.kind for entry in rejected)
        return (
            Processed(
                acquisition=entry,
                baseline=prior.acquisition.version if prior is not None else None,
                processed_at=datetime.now(UTC),
                document_sha256=digest(normalized),
                document_bytes=len(normalized),
                rejection_sha256=digest(quarantine),
                documents={key: doc.content_sha256 for key, doc in documents.items()},
                excluded_language=len(topics) - len(english_topics),
                quarantined=counts["quarantined"],
                duplicates=counts["duplicate"],
                reused=reused,
                added=tuple(added),
                modified=tuple(modified),
                withdrawn=tuple(sorted(set(previous) - present)),
                withheld=tuple(sorted((set(previous) & present) - documents.keys())),
            ),
            normalized,
            quarantine,
        )

    def inventory(self) -> dict:
        with self._lock():
            return self._save_inventory()

    def _save_inventory(self) -> dict:
        datasets = []
        for source in self.registry.sources:
            acquired = (
                self._downloads(source) if source.id == APPROVED_ID and source.enabled else []
            )
            processed = self._processed(source, acquired) if acquired else []
            latest = acquired[-1] if acquired else None
            snapshot = processed[-1] if processed else None
            complete = snapshot is not None and snapshot.acquisition == latest
            candidates = {entry.sha256: entry.size for entry in acquired}
            acquisition_status = (
                "downloaded" if latest else ("not_acquired" if source.enabled else "disabled")
            )
            logged_rejections = (
                list(self.path(source, "quarantine").glob("rejected-*.json"))
                if source.enabled
                else []
            )
            recovered = {f"rejected-{item.version}.json" for item in acquired}
            failed = sum(path.name not in recovered for path in logged_rejections)
            datasets.append(
                {
                    "source_id": source.id,
                    "name": source.name,
                    "publisher": source.publisher,
                    "directory": f"datasets/{source.directory}",
                    "enabled": source.enabled,
                    "acquisition_status": acquisition_status,
                    "processing_status": "processed"
                    if complete
                    else "pending"
                    if latest
                    else "not_started",
                    "latest_downloaded_version": latest.version if latest else None,
                    "last_acquisition": latest.acquired_at.isoformat() if latest else None,
                    "publisher_date": latest.publisher_date.isoformat() if latest else None,
                    "current_candidate_version": snapshot.acquisition.version if snapshot else None,
                    "approved_version": None,
                    "license_id": source.license_id,
                    "policy_url": source.policy_url,
                    "review_status": snapshot.review_status if snapshot else source.review,
                    "document_count": len(snapshot.documents) if snapshot else 0,
                    "raw_bytes": latest.size if latest else 0,
                    "processed_bytes": snapshot.document_bytes if snapshot else 0,
                    "total_versioned_raw_bytes": sum(candidates.values()),
                    "total_versioned_processed_bytes": sum(
                        entry.document_bytes for entry in processed
                    ),
                    "rejected_count": snapshot.quarantined + snapshot.duplicates if snapshot else 0,
                    "quarantined_count": snapshot.quarantined if snapshot else 0,
                    "failed_archives": failed,
                    "archive_rejections_logged": len(logged_rejections),
                    "excluded_language": snapshot.excluded_language if snapshot else 0,
                    "downloaded_versions": len(acquired),
                    "processed_versions": len(processed),
                }
            )
        inventory = {"schema_version": 1, "fixture": self.fixture, "datasets": datasets}
        _write(
            safe_path(self.root, "registry", "inventory.json"),
            (json.dumps(inventory, ensure_ascii=False, indent=2) + "\n").encode(),
        )
        return inventory
