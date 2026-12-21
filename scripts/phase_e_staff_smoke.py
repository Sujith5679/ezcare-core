"""Actual fictional OTP/TOTP + reviewed owner provisioning + doctor/admin boundaries."""

import asyncio
import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx2
from operate_phase_e import provision
from phase_e_smoke import email_code

from ezcare_core.local_auth import application

HOME = Path(__file__).resolve().parents[1] / "local-data/phase-e"


def totp(secret):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    value = hmac.new(key, (int(time.time()) // 30).to_bytes(8, "big"), hashlib.sha1).digest()
    offset = value[-1] & 15
    return str((int.from_bytes(value[offset : offset + 4], "big") & 0x7FFFFFFF) % 1000000).zfill(6)


async def main():
    app = application()
    path = HOME / "fictional-staff-auth.json"
    fixtures = json.loads(path.read_text()) if path.exists() else {}
    results = {}
    clients = {}
    async with app.router.lifespan_context(app):

        async def login(name, role):
            client = httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://127.0.0.1:8000",
                headers={"Origin": "http://127.0.0.1:5173"},
            )
            email = "phasee." + name + "@example.test"
            r = await client.post("/api/v1/auth/otp", json={"email": email})
            assert r.status_code == 202
            code = await email_code(email)
            r = await client.post(
                "/api/v1/auth/local/verify", json={"email": email, "code": code, "purpose": role}
            )
            assert r.status_code == 200
            value = r.json()
            assert value["mfa_required"]
            if not value["factors"]:
                enroll = await client.post("/api/v1/auth/local/enroll", json={})
                assert enroll.status_code == 200
                data = enroll.json()
                fixtures[name] = {"secret": data["secret"], "factor": data["factor_id"]}
                path.write_text(json.dumps(fixtures), encoding="utf-8")
            fixture = fixtures[name]
            r = await client.post(
                "/api/v1/auth/local/mfa",
                json={"factor_id": fixture["factor"], "code": totp(fixture["secret"])},
            )
            assert r.status_code == 200
            value = r.json()
            assert value["mfa_verified"]
            if value.get("provisioning_required"):
                await provision(value["operator_proof"], role)
                # Role cutoffs invalidate the original session: fresh OTP + TOTP.
                await client.aclose()
                return await login(name, role)
            session = value["session"]
            assert (
                session["account"]["role"] == role
                and session["account"]["assurance_level"] == "aal2"
            )
            client.headers["Authorization"] = "Bearer " + session["access_token"]
            clients[name] = client
            return client, session

        try:
            doctor, doctor_session = await login("doctor", "doctor")
            admin, admin_session = await login("admin", "admin")
            results["actual_staff_otp_totp"] = True
            print("Distinct genuine local doctor/admin OTP+TOTP verified", flush=True)
            r = await doctor.get("/api/v1/care/state")
            assert r.status_code == 200
            own = next(
                (
                    x
                    for x in r.json()["doctors"]
                    if x["id"] == doctor_session["account"]["account_id"]
                ),
                {"revision": 0},
            )
            now = datetime.now(UTC)
            r = await doctor.post(
                "/api/v1/care/doctors/profile",
                json={
                    "expected_revision": own["revision"],
                    "synthetic": True,
                    "display_name": "SYNTHETIC Mira Dev",
                    "qualifications": "SYNTHETIC MBBS",
                    "registration": "SYNTHETIC-E-DEMO-001",
                    "specialties": ["general_medicine"],
                    "languages": ["en", "hi"],
                    "location": "SYNTHETIC Delhi",
                    "fee_inr": 0,
                    "available_from": now.isoformat(),
                    "available_until": (now + timedelta(days=1)).isoformat(),
                },
            )
            assert r.status_code == 200
            r = await admin.get("/api/v1/care/state")
            assert r.status_code == 200 and not r.json()["cases"]
            doc = next(
                x for x in r.json()["doctors"] if x["id"] == doctor_session["account"]["account_id"]
            )
            r = await admin.post(
                "/api/v1/care/doctors/verify",
                json={
                    "doctor_id": doc["id"],
                    "expected_revision": doc["verification_revision"],
                    "decision": "simulated_verified",
                    "reason": "SYNTHETIC credential review only; no actual registry verification",
                },
            )
            assert r.status_code == 200
            results["simulated_admin_doctor_verification"] = True
            results["admin_no_patient_history"] = (
                await admin.get("/api/v1/conversations")
            ).status_code == 403
            results["admin_no_private_case"] = (
                await admin.get("/api/v1/care/cases/" + str(uuid4()))
            ).status_code in {403, 404}
            results["doctor_no_patient_history"] = (
                await doctor.get("/api/v1/conversations")
            ).status_code == 403
            operational = await admin.get("/api/v1/admin/operations")
            assert operational.status_code == 200
            view = operational.json()
            results["admin_operational_metadata_only"] = (
                view["postgresql"] == "authorized_rpc_available"
                and view["clinical_use_enabled"] is False
                and isinstance(view["audit"]["events"], list)
            )
            results["doctor_no_admin_operations"] = (
                await doctor.get("/api/v1/admin/operations")
            ).status_code == 403
            assert all(results.values())
            (HOME / "staff-results.json").write_text(
                json.dumps(results, indent=2), encoding="utf-8"
            )
            print(json.dumps(results), flush=True)
        finally:
            for c in clients.values():
                await c.post("/api/v1/auth/local/logout", json={})
                await c.aclose()


if __name__ == "__main__":
    asyncio.run(main())
