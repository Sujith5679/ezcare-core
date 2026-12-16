"""Explicit loopback-only, fictional G demonstration. No database, models or network providers.

Run with ``python -m ezcare_core.private_chat_demo``. This is an authentication simulation,
never a production authentication adapter or a clinical knowledge source.
"""

import secrets
import time
from uuid import uuid4

from ezcare_gateway import ProviderResult

from .api.errors import Failure, ServiceError
from .api.schemas import Account
from .config import Settings as AppSettings
from .documents.fixtures import demo_documents
from .drafts.fixtures import demo_draft_agent
from .hybrid_intake import HybridIntakeAgent, OfflineIntakeProvider
from .knowledge.answers import MedicalKnowledgeAgent, Settings, Topic
from .knowledge.answers.authorization import ApplicationAuthorization
from .knowledge.documents import canonical, digest
from .knowledge.evaluation.contracts import Span
from .knowledge.realtime.contracts import Citation, Context, Evidence, Response
from .main import create_app
from .medications.fixtures import demo_medication_agent
from .supabase import Caller, Claims
from .triage import TriageAgent

TEXT = (
    "SYNTHETIC FIXTURE: Asthma may affect the blue marker. Evidence is uncertain and "
    "applies only to the fictional adult group, not children."
)


class SimulatedStaff:
    """One ephemeral synthetic session with explicitly simulated MFA; no OTP/provisioning."""

    def __init__(self, *, actor_id=None):
        now = int(time.time())
        self.token = secrets.token_urlsafe(32)
        self.claims = Claims(
            sub=str(actor_id or uuid4()),
            session_id=str(uuid4()),
            email="staff@example.test",
            role="authenticated",
            is_anonymous=False,
            aal="aal2",
            amr=[{"method": "otp", "timestamp": now}, {"method": "totp", "timestamp": now}],
            iat=now,
            exp=now + 600,
        )
        self.active = True

    async def verify_token(self, token):
        if (
            not self.active
            or self.claims.exp <= time.time()
            or not secrets.compare_digest(token, self.token)
        ):
            raise ServiceError(Failure.UNAUTHENTICATED)
        return Caller(token, self.claims)

    async def account(self, caller):
        await self.verify_token(caller.bearer)
        return Account(
            account_id=self.claims.sub, role="doctor", status="active", assurance_level="aal2"
        )

    async def logout(self, caller):
        await self.verify_token(caller.bearer)
        self.active = False

    async def request_otp(self, email):
        raise ServiceError(Failure.UNAVAILABLE)

    async def verify_otp(self, email, code):
        raise ServiceError(Failure.DENIED)


def fixture_response():
    span = Span(
        document="synthetic:asthma",
        version="synthetic-v1",
        section=1,
        start=0,
        end=len(TEXT),
        sha256=digest(TEXT.encode()),
    )
    context = Context(id=digest(canonical(span.model_dump())), span=span, text=TEXT)
    citation = Citation(
        span=span,
        url="https://example.test/fictional-asthma-fixture",
        publisher="EzCare fictional fixture",
        license="cc0_1_0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        attribution="EzCare synthetic demonstration fixture",
        jurisdiction="fictional",
    )
    unit = Evidence(
        id="synthetic-asthma", citation=citation, matched_spans=(span,), context_ids=(context.id,)
    )
    return Response(
        outcome="candidate_evidence",
        evidence=(unit,),
        context=(context,),
        generation="synthetic-only",
    )


class SyntheticRetrieval:
    synthetic = True

    async def retrieve(self, request, check, deadline, stop):
        await check()
        if stop.is_set() or time.monotonic() >= deadline:
            return Response(outcome="cancelled")
        if request.allowed_sources != ("synthetic:asthma",) or request.topic != "asthma":
            return Response(outcome="unsupported_scope")
        if "missing evidence" in request.query.casefold():
            return Response(outcome="missing_evidence")
        return fixture_response()


class MockGroq:
    name = "groq"

    def prepare(self, request, settings):
        async def invoke(seconds):
            return ProviderResult(
                {"disposition": "answer", "evidence_ids": [request.context[0].id]}, 256, 40
            )

        return invoke


def demo_agent(service):
    return MedicalKnowledgeAgent(
        authorization=ApplicationAuthorization(service),
        retriever=SyntheticRetrieval(),
        topics=(
            Topic(
                id="asthma",
                name="Asthma fictional fixture",
                aliases=("asthma",),
                sources=("synthetic:asthma",),
            ),
        ),
        settings=Settings(enabled=True, seconds=10),
        mock_provider=MockGroq(),
    )


def demo_app(service=None, *, memory_store=None, care_store=None):
    from .care.service import Care
    from .clinical_memory.service import ClinicalMemory

    return create_app(
        AppSettings(_env_file=None),
        supabase_service=service or SimulatedStaff(),
        knowledge_factory=demo_agent,
        medication_factory=lambda service: demo_medication_agent(service, MockGroq()),
        document_factory=lambda service: demo_documents(service, MockGroq()),
        intake_factory=lambda service: HybridIntakeAgent(OfflineIntakeProvider()),
        triage_factory=lambda service: TriageAgent(),
        draft_factory=demo_draft_agent if memory_store is not None else None,
        memory_factory=(lambda service: ClinicalMemory(service, memory_store))
        if memory_store is not None
        else None,
        care_factory=(lambda service, chat: Care(service, chat, care_store))
        if care_store is not None
        else None,
    )


def main():
    import argparse
    from pathlib import Path
    from uuid import UUID

    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--memory", action="store_true", help="Enable isolated synthetic PostgreSQL memory"
    )
    parser.add_argument(
        "--care",
        action="store_true",
        help="Enable distinct synthetic patient/doctor/admin case journey",
    )
    args = parser.parse_args()
    if args.care:
        args.memory = True
    store = actor = None
    if args.memory:
        from .clinical_memory.postgres import PostgresMemoryStore

        store = PostgresMemoryStore()
        path = Path("local-data/clinical-memory-demo-actor.txt")
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            path.write_text(str(uuid4()), encoding="ascii")
        actor = UUID(path.read_text(encoding="ascii").strip())
    service = SimulatedStaff(actor_id=actor)
    care_store = None
    if args.care:
        from .care.demo import SyntheticIdentities
        from .care.store import PostgresCareStore

        service = SyntheticIdentities()
        care_store = PostgresCareStore()
    print("PRIVATE FICTIONAL DEMO ONLY: simulated staff/MFA, synthetic evidence, mocked Groq.")
    print(
        ("Isolated synthetic PostgreSQL memory enabled. " if args.memory else "No database. ")
        + "No real corpus retrieval, clinical approval or live provider. Session lasts 10 minutes."
    )
    print("Paste this ephemeral token into Private staff sandbox on the sign-in page:")
    if args.care:
        for name, (person, role) in service.people.items():
            print(f"SYNTHETIC {name} ({role}) token: {person.token}")
            if role == "patient":
                print(f"Synthetic patient receiving ID: {person.claims.sub}")
    else:
        print(service.token)
    uvicorn.run(
        demo_app(service, memory_store=store, care_store=care_store),
        host="127.0.0.1",
        port=8000,
        access_log=False,
    )


if __name__ == "__main__":
    main()
