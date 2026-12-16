"""Distinct, fixed-role fictional identities. Reuses existing token/account boundaries."""

import json
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from ..api.errors import Failure, ServiceError
from ..api.schemas import Account, PatientProfile
from ..private_chat_demo import SimulatedStaff


class SyntheticIdentities:
    def __init__(self, ids=None):
        path = Path("local-data/care-demo-identities.json")
        if ids is None and not path.exists():
            path.parent.mkdir(exist_ok=True)
            path.write_text(
                json.dumps(
                    {name: str(uuid4()) for name in ("patient", "doctor", "alternative", "admin")}
                ),
                encoding="utf-8",
            )
        ids = ids or json.loads(path.read_text(encoding="utf-8"))
        self.people = {}
        for name, actor in ids.items():
            person = SimulatedStaff(actor_id=UUID(actor))
            role = "doctor" if name == "alternative" else name
            if role == "patient":
                person.claims = person.claims.model_copy(
                    update={
                        "aal": "aal1",
                        "amr": [person.claims.amr[0]],
                        "email": "patient@example.test",
                    }
                )
            self.people[name] = (person, role)

    def person(self, caller):
        for person, role in self.people.values():
            if (
                caller.claims.sub == person.claims.sub
                and caller.claims.session_id == person.claims.session_id
            ):
                return person, role
        raise ServiceError(Failure.DENIED)

    async def verify_token(self, token):
        for person, _ in self.people.values():
            if person.token == token:
                return await person.verify_token(token)
        raise ServiceError(Failure.UNAUTHENTICATED)

    async def account(self, caller, **_):
        person, role = self.person(caller)
        await person.verify_token(caller.bearer)
        return Account(
            account_id=caller.claims.sub,
            role=role,
            status="active",
            assurance_level="aal1" if role == "patient" else "aal2",
        )

    async def rpc(self, name, caller, model, *_):
        _, role = self.person(caller)
        await self.verify_token(caller.bearer)
        if name != "get_patient_profile" or role != "patient":
            raise ServiceError(Failure.DENIED)
        return PatientProfile(
            id=uuid5(NAMESPACE_URL, "synthetic-care-profile:" + caller.claims.sub),
            display_name="SYNTHETIC Case Patient",
            date_of_birth="1990-01-01",
            preferred_language="en",
        )

    async def logout(self, caller):
        self.person(caller)[0].active = False

    async def request_otp(self, *_):
        raise ServiceError(Failure.UNAVAILABLE)

    async def verify_otp(self, *_):
        raise ServiceError(Failure.DENIED)
