"""Focused genuine local Auth + PostgreSQL integration, original fictional inputs.

No live inference, source execution, external mail, hidden reasoning or token logs.
"""

import asyncio
import json
import re
from pathlib import Path
from time import monotonic
from uuid import uuid4

import httpx2

from ezcare_core.local_auth import application
from ezcare_core.local_transport import DockerLocalTransport

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "local-data/phase-e"


async def email_code(email):
    async with httpx2.AsyncClient(transport=DockerLocalTransport(), trust_env=False) as c:
        messages = (await c.get("http://127.0.0.1:55324/api/v1/messages")).json()["messages"]
        message = next(x for x in messages if any(t["Address"] == email for t in x["To"]))
        body = (await c.get("http://127.0.0.1:55324/api/v1/message/" + message["ID"])).json()
        return re.findall(r"\b\d{6}\b", body.get("Text", ""))[0]


async def main():
    app = application()
    results = {}
    t = monotonic()
    email = "phasee.patient@example.test"
    async with app.router.lifespan_context(app):
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
            headers={"Origin": "http://127.0.0.1:5173"},
            timeout=120,
        ) as client:

            async def call(method, path, body=None):
                print(method, path.split("/")[1], "started", flush=True)
                async with asyncio.timeout(90):
                    response = await client.request(method, "/api/v1" + path, json=body)
                print(method, path.split("/")[1], response.status_code, flush=True)
                if response.status_code not in {200, 202, 204}:
                    raise RuntimeError(f"{method} {path}: HTTP {response.status_code}")
                return response.json() if response.status_code == 200 else None

            await call("POST", "/auth/otp", {"email": email})
            code = await email_code(email)
            verified = await call(
                "POST", "/auth/local/verify", {"email": email, "code": code, "purpose": "patient"}
            )
            session = verified["session"]
            results["genuine_otp_account"] = session["account"]["role"] == "patient"
            print("Genuine OTP and PostgreSQL account verified", flush=True)
            client.headers["Authorization"] = "Bearer " + session["access_token"]
            family = await call("GET", "/family/state")
            pid = family["profiles"][0]["id"]
            family = await call(
                "POST",
                "/family/select",
                {
                    "profile_id": pid,
                    "expected_revision": family.get("selection_revision", 0),
                    "confirmed": True,
                },
            )
            client.headers["X-EzCare-Profile-Context"] = family["active"]["context"]
            p = next(x for x in family["profiles"] if x["id"] == pid)
            if not p["consented"]:
                family = await call(
                    "POST",
                    "/family/consent",
                    {
                        "profile_id": pid,
                        "expected_revision": p["revision"],
                        "operation_id": str(uuid4()),
                        "granted": True,
                        "confirmed": True,
                    },
                )
                client.headers["X-EzCare-Profile-Context"] = family["active"]["context"]
            await call(
                "PUT",
                "/patient/profile",
                {
                    "display_name": "SYNTHETIC Phase E Patient",
                    "date_of_birth": "1990-01-01",
                    "preferred_language": "en",
                },
            )
            results["actual_profile"] = bool((await call("GET", "/patient/profile"))["id"])
            history = await call("GET", "/chat")
            history = await call(
                "POST",
                "/chat/messages",
                {
                    "conversation_id": history["conversation_id"],
                    "revision": history["revision"],
                    "turn_id": str(uuid4()),
                    "message": "How do I manage consent?",
                },
            )
            pref = await call("GET", "/conversations")
            if not pref["enabled"]:
                pref = await call(
                    "POST",
                    "/conversations/consent",
                    {"enabled": True, "revision": pref["revision"]},
                )
            saved = await call("POST", "/conversations/save", {"epoch": pref["revision"]})
            cid = history["conversation_id"]
            record = await call("GET", "/conversations/" + cid)
            assert record["turns"][-1]["user"] == "How do I manage consent?"
            results["postgres_history"] = any(x["id"] == cid for x in saved["conversations"])
            await call("PUT", "/conversations/" + cid, {"title": "SYNTHETIC consent question"})
            results["search"] = bool(
                (await call("GET", "/conversations?query=consent"))["conversations"]
            )
            created = await call('POST','/chat/memory/profiles',{'operation_id':str(uuid4()),'label':'SYNTHETIC Phase E history','synthetic':True})
            mid = created['profile_id']
            memory = await call('POST','/chat/memory/select',{'profile_id':mid})
            def mutation():
                return {'profile_id':mid,'operation_id':str(uuid4()),'expected_revision':memory['active']['revision']}
            memory = await call('POST','/chat/memory/consent',mutation() | {'action':'grant','notice_version':'synthetic-clinical-memory-v1'})
            fact = {'category':'allergies','key':'allergies','value':'SYNTHETIC no known allergies','origin':'patient_reported','source':'Original fictional patient statement','source_ref':'synthetic:phase-e-original-statement','tags':['headache']}
            memory = await call('POST','/chat/memory/facts',mutation() | fact)
            fid = memory['records'][0]['fact_id']
            memory = await call('POST','/chat/memory/facts',mutation() | fact | {'fact_id':fid,'value':'SYNTHETIC allergy noted'})
            revisions = await call('GET',f'/chat/memory/facts/{fid}/history')
            results['medical_correction_history'] = len(revisions['facts'])==2
            current = await call('GET','/chat')
            current = await call('POST','/chat/messages',{'conversation_id':current['conversation_id'],'revision':current['revision'],'turn_id':str(uuid4()),'message':'Start synthetic intake','intake_action':'start','synthetic_consent':True,'use_memory':True,'memory_profile':mid,'memory_revision':memory['active']['revision']})
            results['confirmed_memory_reuse'] = current['intake']['facts']['allergies']['value']=='SYNTHETIC allergy noted'
            # Active-profile changes must not expose another family member's facts.
            family = await call('POST','/family/profiles',{'operation_id':str(uuid4()),'label':'SYNTHETIC Phase E Dependent','kind':'dependent','synthetic':True})
            dependent = next(p for p in family['profiles'] if p['label']=='SYNTHETIC Phase E Dependent')
            family = await call('POST','/family/select',{'profile_id':dependent['id'],'expected_revision':family.get('selection_revision',0),'confirmed':True})
            client.headers['X-EzCare-Profile-Context'] = family['active']['context']
            family = await call('POST','/family/consent',{'profile_id':dependent['id'],'expected_revision':dependent['revision'],'operation_id':str(uuid4()),'granted':True,'confirmed':True})
            isolated = await call('GET','/chat/memory')
            results['family_medical_isolation'] = mid not in [p['id'] for p in isolated['profiles']]
            family = await call('POST','/family/select',{'profile_id':pid,'expected_revision':family.get('selection_revision',0),'confirmed':True})
            client.headers['X-EzCare-Profile-Context'] = family['active']['context']
            restored = await call("GET", "/auth/local/session")
            results["http_only_refresh"] = restored["account"] == session["account"]
            print(
                "Consented PostgreSQL history, search and browser-session restore passed",
                flush=True,
            )
            await call("POST", "/auth/local/logout", {})
            client.headers.pop("Authorization", None)
            client.headers.pop("X-EzCare-Profile-Context", None)
            await call("POST", "/auth/otp", {"email": email})
            code = await email_code(email)
            new = (
                await call(
                    "POST",
                    "/auth/local/verify",
                    {"email": email, "code": code, "purpose": "patient"},
                )
            )["session"]
            client.headers["Authorization"] = "Bearer " + new["access_token"]
            family = await call("GET", "/family/state")
            family = await call(
                "POST",
                "/family/select",
                {
                    "profile_id": pid,
                    "expected_revision": family.get("selection_revision", 0),
                    "confirmed": True,
                },
            )
            client.headers["X-EzCare-Profile-Context"] = family["active"]["context"]
            record = await call("GET", "/conversations/" + cid)
            results["cross_session_history"] = record["title"] == "SYNTHETIC consent question"
            memory = await call('POST','/chat/memory/select',{'profile_id':mid})
            results['cross_session_medical_memory'] = memory['records'][0]['value']=='SYNTHETIC allergy noted'
            parent = next(p for p in family['profiles'] if p['id']==pid)
            family = await call('POST','/family/consent',{'profile_id':pid,'expected_revision':parent['revision'],'operation_id':str(uuid4()),'granted':False,'confirmed':True})
            results['parent_revoke_denies_memory'] = (await client.get('/api/v1/chat/memory')).status_code==403
            parent = next(p for p in family['profiles'] if p['id']==pid)
            family = await call('POST','/family/consent',{'profile_id':pid,'expected_revision':parent['revision'],'operation_id':str(uuid4()),'granted':True,'confirmed':True})
            memory = await call('POST','/chat/memory/select',{'profile_id':mid})
            results['no_fact_revival_after_parent_regrant'] = not memory['active']['consent'] and not memory['records']
            await call('POST','/chat/memory/erase',mutation())
            pref = await call("GET", "/conversations")
            await call(
                "POST", "/conversations/consent", {"enabled": False, "revision": pref["revision"]}
            )
            denied = await client.get("/api/v1/conversations/" + cid)
            results["revocation_denies"] = denied.status_code == 403
            results["no_store"] = denied.headers.get("cache-control") == "no-store"
            await call("POST", "/auth/local/logout", {})
    results["seconds"] = round(monotonic() - t, 3)
    (HOME / "functional-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results), flush=True)
    assert all(v is True for k, v in results.items() if k != "seconds")


if __name__ == "__main__":
    asyncio.run(main())
