"""Public education, directory and ephemeral example transcription for the local UI."""

import asyncio
import json
import shutil
import time
from collections import deque
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import Field

from ..chat import emergency_reply
from ..discovery.contracts import Command, Preferences
from ..documents.analysis import fields
from ..documents.pipeline import PROCESSING_SECONDS, extract
from ..documents.service import MIMES, SyntheticAllowlist, private_root
from ..knowledge.integrated_policy import authorized_local
from ..knowledge.integrated_reference import candidates
from ..knowledge.integrated_terms import search as term_search
from ..knowledge.product_index import readonly
from ..knowledge.product_reference import GuestCaller
from ..knowledge.registry import PROJECT_ROOT
from .dependencies import _read
from .errors import Failure, ServiceError
from .schemas import Input

router = APIRouter(prefix="/api/v1/guest", tags=["guest"])


class Question(Input):
    message: str = Field(min_length=1, max_length=400)
    topic: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,120}$")
    previous_question: str | None = Field(default=None, max_length=300)


class Term(Input):
    message: str = Field(min_length=1, max_length=100)


class GuestLimit:
    def __init__(self):
        self.recent = deque()
        self.active = 0

    def admit(self):
        now = time.monotonic()
        while self.recent and self.recent[0] <= now - 60:
            self.recent.popleft()
        if self.active >= 4 or len(self.recent) >= 8:
            raise ServiceError(Failure.RATE_LIMIT)
        self.active += 1
        self.recent.append(now)


@router.get("/library")
async def library(request: Request):
    knowledge = request.app.state.chat._supervisor.knowledge
    if not authorized_local() or knowledge is None:
        raise ServiceError(Failure.UNAVAILABLE)
    return {"topics": [{"id": topic.id, "name": topic.name} for topic in knowledge.topics]}


@router.post("/library")
async def search_library(request: Request):
    body = await _read(request, Term)
    if not authorized_local():
        raise ServiceError(Failure.UNAVAILABLE)
    knowledge = request.app.state.chat._supervisor.knowledge
    archive = getattr(getattr(knowledge, "archive", None), "retriever", None)
    if archive is None:
        raise ServiceError(Failure.UNAVAILABLE)
    results = {}
    with readonly(archive.path) as db:
        for _, document, raw, _, _ in candidates(db, body.message):
            item = json.loads(raw)
            results.setdefault(
                document,
                {
                    key: item[key]
                    for key in (
                        "title",
                        "source_url",
                        "license_url",
                        "publication_type",
                        "published_on",
                        "publisher",
                    )
                },
            )
            if len(results) == 10:
                break
    return {"sources": list(results.values())}


@router.post("/chat")
async def chat(request: Request):
    body = await _read(request, Question)
    emergency = emergency_reply(body.message)
    if emergency:
        return emergency
    if not authorized_local():
        raise ServiceError(Failure.CHAT_UNAVAILABLE)
    limit = request.app.state.guest_limit
    limit.admit()
    try:
        supervisor = request.app.state.chat._supervisor
        task = asyncio.create_task(
            supervisor.reply_authorized(
                GuestCaller(),
                body.message,
                public_only=True,
                education_topic=body.topic,
                previous_education=body.previous_question,
            )
        )

        async def disconnect():
            while (await request.receive())["type"] != "http.disconnect":
                pass

        watch = asyncio.create_task(disconnect())
        try:
            done, _ = await asyncio.wait((task, watch), return_when=asyncio.FIRST_COMPLETED)
            if task not in done:
                raise ServiceError(Failure.CHAT_CANCELLED)
            reply = task.result()
        finally:
            for pending in (task, watch):
                if not pending.done():
                    pending.cancel()
            await asyncio.gather(task, watch, return_exceptions=True)
        if reply is None:
            raise ServiceError(Failure.CHAT_UNAVAILABLE)
        return reply
    finally:
        limit.active -= 1


@router.post("/discovery")
async def discovery(request: Request):
    body = await _read(request, Preferences)
    supervisor = request.app.state.chat._supervisor
    if supervisor.discovery is None:
        raise ServiceError(Failure.UNAVAILABLE)
    # Public caller cannot select or confirm an action or request a simulated listing.
    return await supervisor.discovery.handle(
        "Search healthcare listings",
        Command(
            preferences=body.model_copy(update={"live": True}),
        ),
    )


@router.post("/report")
async def report(request: Request):
    mime = request.headers.get("content-type", "").split(";", 1)[0].strip()
    if mime not in MIMES or request.headers.get("x-ezcare-synthetic") != "true":
        raise ServiceError(Failure.INVALID)
    limit = request.app.state.guest_limit
    limit.admit()
    try:
        raw = bytearray()
        async with asyncio.timeout(10):
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 4 * 1024**2:
                    raise ServiceError(Failure.BODY_TOO_LARGE)
                raw.extend(chunk)
        home = PROJECT_ROOT / "local-data"
        manifest = home / "document-fixtures/manifest.json"
        if not manifest.is_file():
            raise ServiceError(Failure.UNAVAILABLE)
        scanner = SyntheticAllowlist(json.loads(manifest.read_bytes())["sha256"].values())
        if not await scanner.scan(raw, mime):
            raise ServiceError(Failure.DENIED)
        temporary = private_root(home)
        try:
            path = Path(temporary) / "source"
            path.write_bytes(raw)
            async with asyncio.timeout(PROCESSING_SECONDS):
                extraction = await extract(path, mime)
            findings = fields(extraction)[0]
            return {
                "extraction": extraction,
                "findings": [f.model_copy(update={"comparison": "not_compared"}) for f in findings],
                "retention": "temporary",
            }
        finally:
            shutil.rmtree(temporary)
    except TimeoutError:
        raise ServiceError(Failure.CHAT_UNAVAILABLE) from None
    finally:
        limit.active -= 1


@router.post("/medications")
async def medication_names(request: Request):
    body = await _read(request, Term)
    return await terminology(request, "medications", body.message)


@router.post("/laboratory")
async def laboratory_names(request: Request):
    body = await _read(request, Term)
    return await terminology(request, "laboratory", body.message)


async def terminology(request, kind, message):
    if not authorized_local():
        raise ServiceError(Failure.UNAVAILABLE)
    limit = request.app.state.guest_limit
    limit.admit()
    try:
        return await asyncio.to_thread(term_search, kind, message)
    except (OSError, ValueError, KeyError):
        raise ServiceError(Failure.UNAVAILABLE) from None
    finally:
        limit.active -= 1
