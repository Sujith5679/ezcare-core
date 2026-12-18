"""Private ephemeral upload lifecycle; only a trusted scanner may permit parsing."""

import asyncio
import csv
import hashlib
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from fastapi import HTTPException

from ..api.errors import Failure, ServiceError
from ..knowledge.answers.authorization import Denied
from .analysis import understand
from .contracts import DocumentStatus
from .pipeline import PROCESSING_SECONDS, extract

MIMES = {"application/pdf", "image/png", "image/jpeg", "text/plain"}


class Scanner(Protocol):
    async def scan(self, raw: bytes, mime: str) -> str | None: ...


class SyntheticAllowlist:
    """Known generated synthetic bytes only. This is NOT an antivirus verdict."""

    def __init__(self, hashes):
        self.hashes = frozenset(hashes)

    async def scan(self, raw, mime):
        return (
            "synthetic_allowlist_only" if hashlib.sha256(raw).hexdigest() in self.hashes else None
        )


@dataclass
class Entry:
    id: UUID
    key: tuple[str, str]
    snapshot: object
    path: Path
    mime: str
    expires_at: int
    screening: str
    sha256: str
    task: object = None
    timer: object = None
    extraction: object = None
    error: bool = False
    review_revision: int = 0
    corrections: list = field(default_factory=list)
    confirmed: set = field(default_factory=set)
    processing_started: float = field(default_factory=time.time)


def private_root(parent):
    root = parent.resolve() / f"documents-{uuid4()}"
    root.mkdir(parents=True, mode=0o700)
    if os.name == "nt":
        identity = (
            subprocess.check_output(
                ["whoami", "/user", "/fo", "csv", "/nh"], stderr=subprocess.DEVNULL
            )
            .decode()
            .strip()
        )
        sid = next(csv.reader([identity]))[-1]
        subprocess.run(
            [
                "icacls",
                str(root),
                "/inheritance:r",
                "/grant:r",
                f"*{sid}:(OI)(CI)F",
                "*S-1-5-18:(OI)(CI)F",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=5,
        )
    return root


class DocumentService:
    def __init__(
        self,
        *,
        authorization,
        root,
        scanner=None,
        education=None,
        medication=None,
        enabled=False,
        ttl=600,
        extractor=extract,
    ):
        self.authorization, self.scanner, self.education, self.medication = (
            authorization,
            scanner,
            education,
            medication,
        )
        self.enabled, self.ttl, self.extractor = enabled, min(600, max(1, ttl)), extractor
        self.root = private_root(Path(root))
        self.entries, self.cleanups = {}, set()
        self.cleanup_failed = False
        self.on_delete = lambda key, identity: None
        self.semaphore = asyncio.Semaphore(2)

    async def authorize(self, caller):
        if not self.enabled:
            raise ServiceError(Failure.DENIED)
        try:
            return await self.authorization.snapshot(caller, None)
        except Denied:
            self.forget_key((caller.claims.sub, caller.claims.session_id))
            raise ServiceError(Failure.DENIED) from None

    def owned(self, caller, identity):
        entry = self.entries.get(identity)
        if entry is None or entry.key != (caller.claims.sub, caller.claims.session_id):
            raise HTTPException(404)
        if entry.expires_at <= time.time():
            self.retire(entry)
            raise HTTPException(404)
        return entry

    async def check(self, caller, identity):
        snapshot = await self.authorize(caller)
        entry = self.owned(caller, identity)
        if snapshot != entry.snapshot:
            self.retire(entry)
            raise ServiceError(Failure.DENIED)
        return entry

    async def upload(self, caller, raw, mime, synthetic, identity=None):
        snapshot = await self.authorize(caller)
        if not synthetic or mime not in MIMES or not 0 < len(raw) <= 4 * 1024**2:
            raise ServiceError(Failure.INVALID)
        signatures = {
            "application/pdf": b"%PDF-",
            "image/png": b"\x89PNG\r\n\x1a\n",
            "image/jpeg": b"\xff\xd8\xff",
        }
        if mime in signatures and not raw.startswith(signatures[mime]):
            raise ServiceError(Failure.INVALID)
        if mime == "text/plain":
            try:
                text = raw.decode("utf-8-sig")
                if "\x00" in text or raw.startswith(tuple(signatures.values())):
                    raise ValueError
            except (ValueError, UnicodeError):
                raise ServiceError(Failure.INVALID) from None
        identity = identity or uuid4()
        digest = hashlib.sha256(raw).hexdigest()
        if identity in self.entries:
            previous = await self.check(caller, identity)
            if previous.sha256 != digest or previous.mime != mime:
                raise ServiceError(Failure.CHAT_CHANGED)
            return self.status(previous)
        if (
            len(self.entries) >= 16
            or sum(
                e.key == (caller.claims.sub, caller.claims.session_id)
                for e in self.entries.values()
            )
            >= 2
        ):
            raise ServiceError(Failure.RATE_LIMIT)
        if self.scanner is None:
            raise ServiceError(Failure.UNAVAILABLE)
        async with asyncio.timeout(5):
            screening = await self.scanner.scan(raw, mime)
        if screening not in {"synthetic_allowlist_only", "verified_scanner"}:
            raise ServiceError(Failure.INVALID)
        if await self.authorize(caller) != snapshot:
            raise ServiceError(Failure.DENIED)
        if identity in self.entries:
            previous = await self.check(caller, identity)
            if previous.sha256 != digest or previous.mime != mime:
                raise ServiceError(Failure.CHAT_CHANGED)
            return self.status(previous)
        if (
            len(self.entries) >= 16
            or sum(
                e.key == (caller.claims.sub, caller.claims.session_id)
                for e in self.entries.values()
            )
            >= 2
        ):
            raise ServiceError(Failure.RATE_LIMIT)
        path = self.root / str(identity)
        path.mkdir(mode=0o700)
        source = path / "source"
        source.write_bytes(raw)
        entry = Entry(
            identity,
            (caller.claims.sub, caller.claims.session_id),
            snapshot,
            source,
            mime,
            min(caller.claims.exp, int(time.time()) + self.ttl),
            screening,
            digest,
        )
        self.entries[identity] = entry
        entry.timer = asyncio.get_running_loop().call_later(
            max(0, entry.expires_at - time.time()), self.retire, entry
        )
        entry.task = asyncio.create_task(self.process(entry))
        return self.status(entry)

    async def process(self, entry):
        try:
            async with asyncio.timeout(PROCESSING_SECONDS):
                async with self.semaphore:
                    previous = next(
                        (
                            e
                            for e in self.entries.values()
                            if e is not entry
                            and e.key == entry.key
                            and e.snapshot == entry.snapshot
                            and e.sha256 == entry.sha256
                            and e.mime == entry.mime
                            and e.extraction is not None
                            and e.expires_at > time.time()
                        ),
                        None,
                    )
                    result = (
                        previous.extraction
                        if previous
                        else await self.extractor(entry.path, entry.mime)
                    )
                    if result.sha256 != entry.sha256:
                        raise ValueError("Source content changed during extraction")
                    if entry.id in self.entries:
                        entry.extraction = result
        except asyncio.CancelledError:
            raise
        except Exception:
            entry.error = True

    @staticmethod
    def status(entry):
        return DocumentStatus(
            id=entry.id,
            expires_at=entry.expires_at,
            state="failed" if entry.error else "ready" if entry.extraction else "processing",
            message="Extraction failed, limit exceeded or local dependency unavailable. Delete and retry a permitted synthetic file."
            if entry.error
            else "Local extraction complete; send the attachment to the chatbot for validated understanding."
            if entry.extraction
            else "Extracting locally; no partial document content is released.",
            screening=entry.screening,
            processing_deadline=int(entry.processing_started + PROCESSING_SECONDS)
            if not entry.extraction and not entry.error
            else None,
        )

    async def answer(self, caller, identity):
        entry = await self.check(caller, identity)
        if entry.extraction is None:
            raise ServiceError(Failure.CHAT_UNAVAILABLE)
        result = await understand(
            caller, entry, education=self.education, medication=self.medication
        )
        await self.check(caller, identity)
        if result.extraction is not None:
            from .review import reviewed

            result = result.model_copy(update={"review": reviewed(entry)})
        return type(result).model_validate(result.model_dump())

    async def review(self, caller, identity, change):
        from .analysis import fields
        from .contracts import ReportCorrection
        from .review import reviewed

        entry = await self.check(caller, identity)
        if entry.extraction is None or change.source_sha256 != entry.extraction.sha256:
            raise ServiceError(Failure.INVALID)
        if change.expected_revision != entry.review_revision or entry.review_revision >= 64:
            raise ServiceError(Failure.CONFLICT)
        findings = fields(entry.extraction)[0]
        if change.action == "correct":
            if (
                change.finding_index is None
                or change.finding_index >= len(findings)
                or change.field is None
            ):
                raise ServiceError(Failure.INVALID)
            original = getattr(findings[change.finding_index], change.field)
            entry.corrections.append(
                ReportCorrection(
                    finding_index=change.finding_index,
                    field=change.field,
                    original=original.text if original else None,
                    replacement=change.replacement,
                    revision=entry.review_revision + 1,
                )
            )
            entry.confirmed.discard(change.finding_index)
        else:
            if not change.confirm_indices or any(
                i < 0 or i >= len(findings) for i in change.confirm_indices
            ):
                raise ServiceError(Failure.INVALID)
            entry.confirmed.update(change.confirm_indices)
        entry.review_revision += 1
        self.on_delete(entry.key, entry.id)
        hook = getattr(self, "on_invalidate_async", None)
        if hook:
            await hook(entry.key, entry.id)
        return reviewed(entry)

    async def triage_findings(self, caller, identity, revision):
        from .review import reviewed

        entry = await self.check(caller, identity)
        if entry.extraction is None or entry.review_revision != revision:
            raise ServiceError(Failure.CONFLICT)
        review = reviewed(entry)
        if not review.confirmed_findings:
            raise ServiceError(Failure.DENIED)
        return review, entry.expires_at

    def retire(self, entry):
        if self.entries.pop(entry.id, None) is None:
            return None
        entry.timer.cancel()
        entry.task.cancel()
        self.on_delete(entry.key, entry.id)

        async def cleanup():
            await asyncio.gather(entry.task, return_exceptions=True)
            target = entry.path.parent.resolve()
            # Never recursively remove a computed target outside this owned temporary root.
            if (
                target.parent != self.root.resolve()
                or target.name != str(entry.id)
                or entry.path.parent.is_symlink()
                or entry.path.parent.is_junction()
            ):
                raise ValueError("Unsafe temporary deletion target")
            # Windows may retain a terminating renderer's directory handle briefly.
            # Retry only bounded sharing violations; never suppress a persistent failure.
            for attempt in range(30):
                try:
                    await asyncio.to_thread(shutil.rmtree, target)
                    break
                except FileNotFoundError:
                    if not target.exists():
                        break
                    raise
                except PermissionError:
                    if attempt == 29:
                        raise
                    await asyncio.sleep(0.05)
            entry.extraction = None

        task = asyncio.create_task(cleanup())
        self.cleanups.add(task)

        def finished(done):
            self.cleanups.discard(done)
            if not done.cancelled() and done.exception() is not None:
                self.cleanup_failed = True

        task.add_done_callback(finished)
        return task

    def forget_key(self, key):
        for entry in tuple(self.entries.values()):
            if entry.key == key:
                self.retire(entry)

    def prune(self):
        for entry in tuple(self.entries.values()):
            if entry.expires_at <= time.time():
                self.retire(entry)

    async def delete(self, caller, identity):
        entry = await self.check(caller, identity)
        task = self.retire(entry)
        hook = getattr(self, "on_invalidate_async", None)
        if hook:
            await hook(entry.key, entry.id)
        if task:
            await task

    async def close(self):
        for entry in tuple(self.entries.values()):
            self.retire(entry)
        if self.cleanups:
            await asyncio.gather(*tuple(self.cleanups))
        if self.cleanup_failed:
            raise RuntimeError("Temporary cleanup failed; source cleanup requires owner attention.")
        self.root.rmdir()
