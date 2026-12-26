"""Loopback demo: fictional clinical journeys and offline model providers.

Public discovery uses fixtures unless a separately authorized bounded live permit is provided.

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


def demo_app(
    service=None,
    *,
    memory_store=None,
    care_store=None,
    discovery=None,
    appointment_store=None,
    monitoring_store=None,
    family_store=None,
    intelligence=None,
    conversation_store=None,
    browser_auth=False,
    cors_origins=None,
):
    from .appointments.service import Appointments
    from .care.service import Care
    from .clinical_memory.service import ClinicalMemory
    from .discovery.service import DiscoveryAgent
    from .family.service import Family
    from .monitoring.service import Monitoring

    intelligence = intelligence or {}
    return create_app(
        AppSettings(_env_file=None, **({"cors_origins": cors_origins} if cors_origins else {})),
        conversation_store=conversation_store,
        browser_auth=browser_auth,
        supabase_service=service or SimulatedStaff(),
        chat_provider=intelligence.get("chat_provider"),
        knowledge_factory=intelligence.get("knowledge_factory", demo_agent),
        medication_factory=intelligence.get(
            "medication_factory", lambda service: demo_medication_agent(service, MockGroq())
        ),
        document_factory=intelligence.get(
            "document_factory", lambda service: demo_documents(service, MockGroq())
        ),
        intake_factory=intelligence.get(
            "intake_factory", lambda service: HybridIntakeAgent(OfflineIntakeProvider())
        ),
        triage_factory=lambda service: TriageAgent(),
        draft_factory=intelligence.get("draft_factory", demo_draft_agent)
        if memory_store is not None
        else None,
        memory_factory=(lambda service: ClinicalMemory(service, memory_store))
        if memory_store is not None
        else None,
        care_factory=(lambda service, chat: Care(service, chat, care_store))
        if care_store is not None
        else None,
        discovery_factory=lambda service: discovery or DiscoveryAgent(),
        appointment_factory=(lambda service, chat: Appointments(service, chat, appointment_store))
        if appointment_store is not None
        else None,
        monitoring_factory=(
            lambda care, appointments: Monitoring(care, appointments, monitoring_store)
        )
        if monitoring_store is not None
        else None,
        family_factory=(
            lambda service, chat, monitoring: Family(service, chat, monitoring, family_store)
        )
        if family_store is not None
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
    parser.add_argument(
        "--appointments",
        action="store_true",
        help="Enable consented synthetic PostgreSQL appointments with distinct fictional identities",
    )
    parser.add_argument(
        "--monitoring",
        action="store_true",
        help="Enable synthetic doctor-defined follow-ups and bounded local reminder worker; implies --care",
    )
    parser.add_argument(
        "--live-discovery-smoke",
        action="store_true",
        help="Operator-authorized 15-minute, three-request public Connaught Place hospital smoke only",
    )
    parser.add_argument(
        "--family",
        action="store_true",
        help="Enable isolated family profiles, scoped caregivers and simulated contacts; implies --monitoring --appointments",
    )
    parser.add_argument("--llm-mode", choices=("offline", "live"), default="offline")
    parser.add_argument("--authorization-sha256")
    parser.add_argument("--free-tier-confirmed", action="store_true")
    parser.add_argument(
        "--phase-d",
        action="store_true",
        help="Bounded permitted real-reference improvements in the existing chatbot",
    )
    parser.add_argument(
        "--share-source-evidence",
        action="store_true",
        help="Separately permit eligible source context in the Phase D live tasks",
    )
    args = parser.parse_args()
    if args.live_discovery_smoke:
        parser.error(
            "The historical discovery permit cannot be renewed. Use the current --phase-d permit and its explicit controls."
        )
    if args.share_source_evidence and (not args.phase_d or args.llm_mode != "live"):
        parser.error(
            "Source sharing needs --phase-d, live mode and its exact bounded authorization."
        )
    if args.family:
        args.monitoring = args.appointments = True
    if args.monitoring:
        args.care = True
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
    discovery = None
    if args.live_discovery_smoke:
        from .discovery.adapters import LivePermit, PublicQuery
        from .discovery.service import DiscoveryAgent

        discovery = DiscoveryAgent(
            permit=LivePermit(PublicQuery(28.6315, 77.2167, 3, ("hospital",)), time.time() + 900)
        )
        print(
            "READ-ONLY DISCOVERY SMOKE: requires owner authorization; Connaught Place public centre, hospitals, 3 km; at most 3 public HTTP requests/3 MiB, 15-minute permit. Explicit live-search checkbox required. No clinical data sent."
        )
    care_store = None
    appointment_store = None
    if args.care or args.appointments:
        from .care.demo import SyntheticIdentities
        from .care.store import PostgresCareStore

        service = SyntheticIdentities(family=args.family)
        care_store = PostgresCareStore() if args.care else None
    if args.appointments:
        from .appointments.store import PostgresAppointmentStore

        appointment_store = PostgresAppointmentStore()
    monitoring_store = None
    if args.monitoring:
        from .monitoring.store import PostgresMonitoringStore

        monitoring_store = PostgresMonitoringStore()
    family_store = None
    if args.family:
        from .family.store import PostgresFamilyStore

        family_store = PostgresFamilyStore()
    print(
        "PRIVATE SANDBOX: simulated staff/MFA and synthetic clinical evidence. Public discovery is separately gated."
    )
    print(
        (
            "Isolated synthetic PostgreSQL storage enabled. "
            if args.memory or args.appointments
            else "No database. "
        )
        + (
            "Live Groq selected under its bounded permit; no real corpus retrieval or clinical execution. Session lasts ten minutes."
            if args.llm_mode == "live"
            else "No real corpus retrieval, actual clinical execution or live LLM provider. Session lasts 10 minutes."
        )
    )
    print("Paste this ephemeral token into Private staff sandbox on the sign-in page:")
    if args.care or args.appointments:
        for name, (person, role) in service.people.items():
            print(f"SYNTHETIC {name} ({role}) token: {person.token}")
            if role == "patient":
                print(f"Synthetic patient receiving ID: {person.claims.sub}")
    else:
        print(service.token)
    runtime = None
    app_factory = demo_app
    if args.phase_d:
        from .phase_d.application import application as improved_application
        from .phase_d.permit import IntelligenceRuntime, Permit

        permit = Permit(args.authorization_sha256)
        if args.llm_mode == "live":
            runtime = IntelligenceRuntime(
                authorization=args.authorization_sha256,
                free_tier_confirmed=args.free_tier_confirmed,
                share_sources=args.share_source_evidence,
            )

        def app_factory(service, **stores):
            return improved_application(permit, runtime, service, **stores)

        print(
            "PHASE D: versioned real educational references, separate source-sharing control, synthetic clinical workflows only."
        )
    elif args.llm_mode == "live":
        from .phase_c.application import application
        from .phase_c.runtime import LiveRuntime

        runtime = LiveRuntime(
            authorization=args.authorization_sha256, free_tier_confirmed=args.free_tier_confirmed
        )

        def app_factory(service, **stores):
            return application(runtime, service, **stores)

        print(
            "LIVE GROQ: private synthetic inference; bounded owner permit; no real corpus or clinical execution."
        )
    uvicorn.run(
        app_factory(
            service,
            memory_store=store,
            care_store=care_store,
            discovery=discovery,
            appointment_store=appointment_store,
            monitoring_store=monitoring_store,
            family_store=family_store,
        ),
        host="127.0.0.1",
        port=8000,
        access_log=False,
    )


if __name__ == "__main__":
    main()
