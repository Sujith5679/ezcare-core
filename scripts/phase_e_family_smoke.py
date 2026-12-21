"""Genuine local patient/caregiver identities, scoped PostgreSQL family access.

Original fictional fixtures only. No provider call, external message or token log.
"""

import asyncio
import json
from pathlib import Path
from uuid import uuid4

import httpx2
from phase_e_smoke import email_code

from ezcare_core.local_auth import application

HOME = Path(__file__).resolve().parents[1] / "local-data/phase-e"


async def main():
    app = application()
    clients = []
    results = {}
    async with app.router.lifespan_context(app):

        async def call(client, method, path, body=None, *, expected=200):
            async with asyncio.timeout(90):
                response = await client.request(method, "/api/v1" + path, json=body)
            assert response.status_code == expected, f"{method} {path}: HTTP {response.status_code}"
            return response.json() if expected == 200 else None

        async def login(name, role):
            client = httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://127.0.0.1:8000",
                headers={"Origin": "http://127.0.0.1:5173"},
            )
            clients.append(client)
            email = "phasee." + name + "@example.test"
            await call(client, "POST", "/auth/otp", {"email": email}, expected=202)
            view = await call(
                client,
                "POST",
                "/auth/local/verify",
                {
                    "email": email,
                    "code": await email_code(email),
                    "purpose": role,
                },
            )
            session = view["session"]
            assert session["account"]["role"] == role
            client.headers["Authorization"] = "Bearer " + session["access_token"]
            return client, session["account"]["account_id"]

        async def select(client, pid):
            state = await call(client, "GET", "/family/state")
            state = await call(
                client,
                "POST",
                "/family/select",
                {
                    "profile_id": pid,
                    "expected_revision": state["selection_revision"],
                    "confirmed": True,
                },
            )
            client.headers["X-EzCare-Profile-Context"] = state["active"]["context"]
            return state

        try:
            owner, owner_id = await login("familyowner", "patient")
            caregiver, caregiver_id = await login("caregiver", "caregiver")
            assert owner_id != caregiver_id
            results["distinct_genuine_patient_caregiver"] = True
            state = await call(owner, "GET", "/family/state")
            dependent = next((p for p in state["profiles"] if p["kind"] == "dependent"), None)
            if dependent is None:
                state = await call(
                    owner,
                    "POST",
                    "/family/profiles",
                    {
                        "operation_id": str(uuid4()),
                        "label": "SYNTHETIC Phase E Dependent",
                        "kind": "dependent",
                        "synthetic": True,
                    },
                )
                dependent = next(p for p in state["profiles"] if p["kind"] == "dependent")
            pid = dependent["id"]
            state = await select(owner, pid)
            if not dependent["consented"]:
                state = await call(
                    owner,
                    "POST",
                    "/family/consent",
                    {
                        "profile_id": pid,
                        "expected_revision": dependent["revision"],
                        "operation_id": str(uuid4()),
                        "granted": True,
                        "confirmed": True,
                    },
                )
            before = await call(caregiver, "GET", "/family/state")
            assert not before["profiles"]
            grant_id = str(uuid4())
            state = await call(
                owner,
                "POST",
                "/family/grants",
                {
                    "operation_id": grant_id,
                    "profile_id": pid,
                    "caregiver_id": caregiver_id,
                    "scopes": ["appointments.read", "contacts.inbox"],
                    "confirmed": True,
                },
            )
            grant = next(g for g in state["grants"] if g["id"] == grant_id)
            other = await call(caregiver, "GET", "/family/state")
            assert [p["id"] for p in other["profiles"]] == [pid]
            other = await select(caregiver, pid)
            safe = await call(caregiver, "GET", "/family/workspace")
            assert not safe["records"] and not safe["plans"]
            for path in ("/conversations", "/chat/memory", "/care/state", "/admin/operations"):
                await call(caregiver, "GET", path, expected=403)
            results["exact_profile_read_only_grant"] = True
            await call(
                owner,
                "POST",
                "/family/contacts",
                {
                    "operation_id": str(uuid4()),
                    "profile_id": pid,
                    "recipient_id": caregiver_id,
                    "label": "SYNTHETIC Family Contact",
                    "opted_in": True,
                    "in_app": True,
                    "confirmed": True,
                },
            )
            state = await call(owner, "GET", "/family/state")
            emergency = await call(
                owner,
                "POST",
                "/family/emergency",
                {
                    "operation_id": str(uuid4()),
                    "profile_id": pid,
                    "context": state["active"]["context"],
                    "message": "I cannot breathe",
                },
            )
            assert emergency["interrupted"] and emergency["external_dispatch"] is False
            assert emergency["notification"] == "simulated_in_app_only"
            safe = await call(caregiver, "GET", "/family/workspace")
            assert len(safe["notifications"]) >= 1
            results["simulated_emergency_contact_only"] = True
            await call(
                owner,
                "POST",
                "/family/revoke",
                {
                    "grant_id": grant_id,
                    "expected_revision": grant["revision"],
                    "operation_id": str(uuid4()),
                    "confirmed": True,
                },
            )
            after = await call(caregiver, "GET", "/family/state")
            assert not after["profiles"] and not after["active"]
            await call(caregiver, "GET", "/family/workspace", expected=403)
            results["revocation_immediate"] = True
            (HOME / "family-results.json").write_text(
                json.dumps(results, indent=2), encoding="utf-8"
            )
            print(json.dumps(results), flush=True)
        finally:
            for client in clients:
                await client.post("/api/v1/auth/local/logout", json={})
                await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
