"""Use live application identity/profile/consent checks; grant no new record permissions."""

import time
from dataclasses import dataclass
from uuid import UUID

from ...api.errors import Failure, ServiceError
from ...api.schemas import ConsentState, PatientProfile, is_synthetic_email
from ...supabase import Caller, Supabase


class Denied(Exception):
    pass


@dataclass(frozen=True)
class Snapshot:
    actor: str
    session: str
    role: str
    assurance: str
    expires_at: int
    profile: UUID | None = None
    consent_revision: int | None = None
    consent_event: int | None = None


class ApplicationAuthorization:
    def __init__(self, supabase: Supabase, *, synthetic_only: bool = True):
        self.supabase = supabase
        self.synthetic_only = synthetic_only

    async def snapshot(self, caller: Caller | None, profile: UUID | None, *, staff_only=True):
        try:
            return await self._snapshot(caller, profile, staff_only=staff_only)
        except ServiceError as error:
            if error.failure in {Failure.DENIED, Failure.UNAUTHENTICATED}:
                raise Denied from None
            raise

    async def _snapshot(self, caller, profile, *, staff_only):
        if caller is None:
            raise Denied
        fresh = await self.supabase.verify_token(caller.bearer)
        if (
            (fresh.claims.sub, fresh.claims.session_id)
            != (caller.claims.sub, caller.claims.session_id)
            or fresh.claims.exp <= time.time()
            or (self.synthetic_only and not is_synthetic_email(fresh.claims.email))
        ):
            raise Denied
        account = await self.supabase.account(fresh)
        if (
            str(account.account_id) != fresh.claims.sub
            or account.status != "active"
            or account.assurance_level != fresh.claims.aal
            or (account.role in {"doctor", "admin"} and fresh.claims.aal != "aal2")
        ):
            raise Denied
        if staff_only and account.role not in {"doctor", "admin"}:
            raise Denied
        values = dict(
            actor=fresh.claims.sub,
            session=fresh.claims.session_id,
            role=account.role,
            assurance=fresh.claims.aal,
            expires_at=fresh.claims.exp,
        )
        if profile is not None:
            # Existing application policy permits only a patient's own profile. Staff
            # have no delegated patient access; F does not add such a grant or RPC.
            if account.role != "patient":
                raise Denied
            owned = await self.supabase.rpc("get_patient_profile", fresh, PatientProfile | None)
            if owned is None or owned.id != profile:
                raise Denied
            consent = await self.supabase.rpc(
                "get_consent_state",
                fresh,
                ConsentState,
                {"p_scope": "synthetic_record_storage_and_access"},
            )
            event = consent.latest_event
            if (
                consent.scope != "synthetic_record_storage_and_access"
                or not consent.granted
                or event is None
                or event.action != "grant"
                or event.notice_version != consent.current_notice_version
            ):
                raise Denied
            values.update(
                profile=profile, consent_revision=consent.revision, consent_event=event.id
            )
        return Snapshot(**values)
