"""Actual loopback Edge → React → Core → local Auth/PostgreSQL/OCR journey.

Offline inference, original fictional input, no external execution or permit use.
"""

import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.request import urlopen
from uuid import uuid4

import uvicorn
from phase_e_smoke import email_code
from websockets.sync.client import connect

from ezcare_core.local_auth import application

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "local-data/phase-e"


def main(
    public_only=False,
    runtime=None,
    roles_only=False,
    care_only=False,
    appointments_only=False,
    app_factory=None,
    phase_f_checks=False,
    reference_only=False,
    product_landing=False,
    result_home=None,
):
    output = result_home or HOME
    output.mkdir(parents=True, exist_ok=True)
    for port in (8000, 5173, 9236):
        with socket.socket() as s:
            s.bind(("127.0.0.1", port))
    server = uvicorn.Server(
        uvicorn.Config(
            app_factory(runtime) if app_factory else application(runtime),
            host="127.0.0.1",
            port=8000,
            access_log=False,
            log_level="error",
        )
    )
    thread = threading.Thread(target=lambda: asyncio.run(server.serve()), daemon=True)
    frontend = browser = None
    extra_connections = ExitStack()
    results = {}
    try:
        thread.start()
        frontend = subprocess.Popen(
            [shutil.which("node"), str(ROOT / "frontend/node_modules/vite/bin/vite.js"), "preview"],
            cwd=ROOT / "frontend",
            env={**os.environ, "VITE_API_BASE_URL": "http://127.0.0.1:8000"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            try:
                with urlopen("http://127.0.0.1:5173", timeout=1) as r:
                    if r.status == 200 and server.started:
                        break
            except OSError:
                pass
            time.sleep(0.2)
        else:
            raise RuntimeError("Local application did not start")
        browser = subprocess.Popen(
            [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disk-cache-size=0",
                "--remote-debugging-port=9236",
                "--remote-debugging-address=127.0.0.1",
                f"--user-data-dir={output / 'browser-profile'}",
                "http://127.0.0.1:5173",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        for _ in range(100):
            try:
                with urlopen("http://127.0.0.1:9236/json", timeout=1) as r:
                    page = next(
                        p
                        for p in json.load(r)
                        if p.get("type") == "page" and "5173" in p.get("url", "")
                    )
                break
            except (OSError, StopIteration):
                time.sleep(0.2)
        else:
            raise RuntimeError("Edge did not become ready")
        with connect(page["webSocketDebuggerUrl"], proxy=None) as ws:
            seq = 0

            def command(method, params=None):
                nonlocal seq
                seq += 1
                ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
                while True:
                    m = json.loads(ws.recv(timeout=40))
                    if m.get("id") == seq:
                        if "error" in m:
                            raise RuntimeError("Browser command failed")
                        return m["result"]

            def evaluate(js):
                v = command(
                    "Runtime.evaluate",
                    {"expression": js, "returnByValue": True, "awaitPromise": True},
                )
                if "exceptionDetails" in v:
                    raise RuntimeError("Browser expression failed")
                return v.get("result", {}).get("value")

            def wait(js):
                end = time.monotonic() + 85
                while time.monotonic() < end:
                    if evaluate(js):
                        return
                    time.sleep(0.2)
                raise RuntimeError("Browser step did not complete: " + js)

            def click(label):
                find = (
                    "[...document.querySelectorAll('button,a,summary')].find(e=>e.textContent.trim().startsWith("
                    + json.dumps(label)
                    + "))"
                )
                wait("!!(" + find + ") && !(" + find + ").disabled")
                evaluate("(" + find + ").click()")

            def fill(selector, value, kind="HTMLInputElement"):
                evaluate(
                    f"(()=>{{const e=document.querySelector({json.dumps(selector)});Object.getOwnPropertyDescriptor({kind}.prototype,'value').set.call(e,{json.dumps(value)});e.dispatchEvent(new Event('input',{{bubbles:true}}));e.dispatchEvent(new Event('change',{{bubbles:true}}));}})()"
                )

            def screenshot(path, width, height, mobile=False):
                command(
                    "Emulation.setDeviceMetricsOverride",
                    {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile},
                )
                time.sleep(0.3)
                assert evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(
                    base64.b64decode(
                        command(
                            "Page.captureScreenshot",
                            {"format": "png", "captureBeyondViewport": False},
                        )["data"]
                    )
                )

            wait("document.body?.innerText.includes('Healthcare feels better')")
            results["public_navigation_timing"] = evaluate(
                "(()=>{const n=performance.getEntriesByType('navigation')[0];return n?{n:1,dom_content_loaded_ms:Math.round(n.domContentLoadedEventEnd),load_event_ms:Math.round(n.loadEventEnd),transfer_bytes:n.transferSize,conditions:'Loopback production preview, headless Edge; one descriptive navigation, not a load benchmark'}:null})()"
            )

            if product_landing:
                assert not evaluate("document.body.innerText.includes('Sandbox mode')")
                screenshot(output / "clean-landing-desktop.png", 1440, 1000)
                screenshot(output / "clean-landing-mobile.png", 390, 844, True)
                click("Register as a doctor")
                wait("document.querySelector('h1')?.innerText==='Register as a doctor'")
                assert evaluate("document.querySelector('#account-purpose')?.value==='doctor'")
                assert not evaluate(
                    "document.body.innerText.includes('Sandbox staff access token')"
                )
                results["clean_landing_and_doctor_registration"] = True
                (output / "clean-browser-results.json").write_text(
                    json.dumps(results, indent=2), encoding="utf-8"
                )
                print(json.dumps(results), flush=True)
                command("Browser.close")
                return

            def public_offline():
                wait("!!navigator.serviceWorker.controller")
                cached = evaluate(
                    "(async()=>{const out=[];for(const name of await caches.keys()){const cache=await caches.open(name);for(const r of await cache.keys())out.push(new URL(r.url).pathname)}return out})()"
                )
                assert sorted(cached) == ["/icon.svg", "/offline.html"]
                results["public_only_pwa_cache"] = True
                # CDP's page-only offline emulation does not reliably take a
                # service worker's network offline. Stop the owned web server
                # instead, proving a genuine network failure for its fetch.
                frontend.terminate()
                frontend.wait(timeout=10)
                command("Page.navigate", {"url": "http://127.0.0.1:5173/workspace?offline-check=1"})
                wait(
                    "document.title.includes('Offline') && document.body.innerText.includes('call 112')"
                )
                assert not evaluate("!!document.querySelector('.chat-turn,.transcription-view')")
                results["pwa_offline_emergency_without_private_records"] = True

            if public_only:
                public_offline()
                (HOME / "pwa-results.json").write_text(
                    json.dumps(results, indent=2), encoding="utf-8"
                )
                print(json.dumps(results), flush=True)
                command("Browser.close")
                return
            if roles_only or reference_only:
                from phase_e_staff_smoke import totp

                fixtures = json.loads(
                    (HOME / "fictional-staff-auth.json").read_text(encoding="utf-8")
                )
                for role in ("doctor",) if reference_only else ("doctor", "admin", "caregiver"):
                    if not evaluate("!!document.querySelector('#email')"):
                        click("Get started")
                    wait("!!document.querySelector('#account-purpose')")
                    fill("#account-purpose", role, "HTMLSelectElement")
                    email = f"phasee.{role}@example.test"
                    fill("#email", email)
                    click("Send verification code")
                    wait("document.body.innerText.includes('Check your inbox.')")
                    fill("#passcode", asyncio.run(email_code(email)))
                    click("Verify and continue")
                    if role != "caregiver":
                        wait("document.body.innerText.includes('One more security step.')")
                        fill("#passcode", totp(fixtures[role]["secret"]))
                        click("Verify and continue")
                    label = (
                        "Caregiver workspace"
                        if role == "caregiver"
                        else "Doctor dashboard"
                        if role == "doctor"
                        else "Admin dashboard"
                    )
                    wait("document.body.innerText.includes(" + json.dumps(label) + ")")
                    if role == "doctor":
                        wait("document.body.innerText.includes('My fictional doctor profile')")
                    if role == "admin":
                        wait("document.body.innerText.includes('authorized rpc available')")
                    assert not evaluate(
                        "!!document.querySelector('.clinical-draft-view,.transcription-view')"
                    )
                    if reference_only:
                        evaluate(
                            "[...document.querySelectorAll('nav a')].find(link=>link.textContent.trim()==='Chat').click()"
                        )
                        wait(
                            "!!document.querySelector('#chat-message') && !document.querySelector('#chat-message').readOnly"
                        )
                        started = time.perf_counter()
                        fill("#chat-message", "asthma symptoms evidence", "HTMLTextAreaElement")
                        click("Send message")
                        wait("!!document.querySelector('.medical-answer .evidence-status')")
                        results["reference_status"] = evaluate(
                            "document.querySelector('.medical-answer .evidence-status').textContent"
                        )
                        results["reference_citations"] = evaluate(
                            "document.querySelectorAll('.medical-sources li').length"
                        )
                        results["reference_browser_ms"] = round(
                            (time.perf_counter() - started) * 1000, 2
                        )
                        results["genuine_doctor_mfa"] = True
                        (output / "reference-browser-results.json").write_text(
                            json.dumps(results, indent=2), encoding="utf-8"
                        )
                        print(json.dumps(results), flush=True)
                        command("Browser.close")
                        return
                    screenshot(HOME / f"{role}-desktop.png", 1440, 1000)
                    screenshot(HOME / f"{role}-mobile.png", 390, 844, True)
                    results[role + "_genuine_browser_workspace"] = True
                    click("Sign out")
                    wait(
                        "!!document.querySelector('#email') || document.body.innerText.includes('Healthcare feels better')"
                    )
                (HOME / "role-browser-results.json").write_text(
                    json.dumps(results, indent=2), encoding="utf-8"
                )
                print(json.dumps(results), flush=True)
                command("Browser.close")
                return
            screenshot(HOME / "landing-desktop.png", 1440, 1000)
            screenshot(HOME / "landing-mobile.png", 390, 844, True)
            command(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False},
            )
            click("Get started")
            wait("document.body.innerText.includes('Welcome to EzCare.')")
            email = (
                f"phasee.browser.{uuid4().hex[:8]}@example.test"
                if care_only or phase_f_checks
                else "phasee.browser@example.test"
            )
            fill("#email", email)
            click("Send verification code")
            wait("document.body.innerText.includes('Check your inbox.')")
            fill("#passcode", asyncio.run(email_code(email)))
            click("Verify and continue")
            wait("!!document.querySelector('[aria-label=\"Active fictional profile\"]')")
            evaluate(
                "(()=>{const e=document.querySelector('[aria-label=\"Active fictional profile\"]');e.value=[...e.options].find(o=>o.value).value;e.dispatchEvent(new Event('change',{bubbles:true}));})()"
            )
            wait("document.body.innerText.includes('Active: SYNTHETIC Self')")
            if evaluate(
                "document.body.innerText.includes('Explicitly consent to synthetic profile')"
            ):
                click("Explicitly consent to synthetic profile storage and access")
            wait(
                "!!document.querySelector('#display-name') || document.body.innerText.includes('Welcome, SYNTHETIC')"
            )
            if evaluate("!!document.querySelector('#display-name')"):
                fill("#display-name", "SYNTHETIC Alex Demo")
                fill("#birth-date", "1990-01-01")
                click("Save profile and continue")
            wait("document.body.innerText.includes('Welcome, SYNTHETIC Alex Demo')")
            print("Actual browser registration/profile/consent passed", flush=True)
            click("Open EzCare chat")
            wait(
                "!!document.querySelector('#chat-message') && !document.querySelector('#chat-message').readOnly"
            )
            if appointments_only:
                click("Find a doctor or hospital")
                fill(
                    '[aria-label="Public search location"]', "connaught_place", "HTMLSelectElement"
                )
                click("Search with these preferences")
                wait("document.body.innerText.includes('OFFLINE SYNTHETIC RESULTS')")
                click("Select preferred option 1")
                wait("document.body.innerText.includes('Preferred option selected')")
                click("My appointments")
                wait(
                    "document.body.innerText.includes('Allow storage and retrieval of synthetic appointments for this session') || !!document.querySelector('[aria-label=\"Fictional appointment slot\"]')"
                )
                if evaluate(
                    "document.body.innerText.includes('Allow storage and retrieval of synthetic appointments for this session')"
                ):
                    click("Allow storage and retrieval of synthetic appointments for this session")
                click("Propose simulated booking")
                wait("document.body.innerText.includes('Review book proposal')")
                evaluate(
                    "document.querySelector('.appointment-proposal input[type=checkbox]').click()"
                )
                click("Confirm simulated book")
                wait("document.body.innerText.includes('Simulated book: booked')")
                slots = '[aria-label="Fictional appointment slot"]'
                next_slot = evaluate(
                    "document.querySelector(" + json.dumps(slots) + ").options[1].value"
                )
                fill(slots, next_slot, "HTMLSelectElement")
                click("Propose reschedule")
                wait("document.body.innerText.includes('Review reschedule proposal')")
                evaluate(
                    "document.querySelector('.appointment-proposal input[type=checkbox]').click()"
                )
                click("Confirm simulated reschedule")
                wait("document.body.innerText.includes('Simulated reschedule: rescheduled')")
                click("Propose cancellation")
                wait("document.body.innerText.includes('Review cancel proposal')")
                evaluate(
                    "document.querySelector('.appointment-proposal input[type=checkbox]').click()"
                )
                click("Confirm simulated cancel")
                wait("document.body.innerText.includes('Simulated cancel: cancelled')")
                results["browser_synthetic_discovery_book_reschedule_cancel"] = True
                screenshot(HOME / "appointments-desktop.png", 1440, 1000)
                screenshot(HOME / "appointments-mobile.png", 390, 844, True)
                (HOME / "appointment-browser-results.json").write_text(
                    json.dumps(results, indent=2), encoding="utf-8"
                )
                print(json.dumps(results), flush=True)
                command("Browser.close")
                return
            fill(
                "#chat-message",
                "SYNTHETIC hello, how can I use this private app?"
                if runtime is not None
                else "How do I manage consent?",
                "HTMLTextAreaElement",
            )
            click("Send message")
            wait(
                "document.querySelectorAll('.chat-turn').length>0 && !document.querySelector('#chat-message').readOnly"
            )
            if runtime is not None:
                results["genuine_live_browser_conversation"] = evaluate(
                    "document.body.innerText.includes('Live Groq inference')"
                )
                assert results["genuine_live_browser_conversation"]
            checkbox = (
                "[...document.querySelectorAll('.conversation-library input[type=checkbox]')][0]"
            )
            if not evaluate(checkbox + ".checked"):
                evaluate(checkbox + ".click()")
            wait(
                "[...document.querySelectorAll('button')].some(b=>b.textContent==='Save conversation'&&!b.disabled)"
            )
            click("Save conversation")
            wait("document.body.innerText.includes('Conversation saved to PostgreSQL.')")
            results["genuine_browser_auth_history"] = True
            if phase_f_checks:
                # Native keyboard activation of explicit optional persistence.
                evaluate(
                    "document.querySelectorAll('.conversation-library input[type=checkbox]')[1].focus()"
                )
                command(
                    "Input.dispatchKeyEvent",
                    {"type": "keyDown", "key": " ", "code": "Space", "windowsVirtualKeyCode": 32},
                )
                command(
                    "Input.dispatchKeyEvent",
                    {"type": "keyUp", "key": " ", "code": "Space", "windowsVirtualKeyCode": 32},
                )
                wait(
                    "document.body.innerText.includes('Conversation automatically saved to PostgreSQL.')"
                )
                assert evaluate(
                    "document.querySelectorAll('.conversation-library input[type=checkbox]')[1].checked"
                )
                results["keyboard_explicit_autosave"] = True
                wait(
                    "!!document.querySelector('.conversation-items button') && !document.querySelector('.conversation-items button').disabled"
                )
                evaluate("document.querySelector('.conversation-items button').click()")
                wait("document.querySelector('.conversation-library .archive-dialog')?.open")
                assert evaluate(
                    "document.querySelector('.conversation-library .archive-dialog').contains(document.activeElement)"
                )
                command(
                    "Input.dispatchKeyEvent",
                    {
                        "type": "keyDown",
                        "key": "Escape",
                        "code": "Escape",
                        "windowsVirtualKeyCode": 27,
                    },
                )
                command(
                    "Input.dispatchKeyEvent",
                    {
                        "type": "keyUp",
                        "key": "Escape",
                        "code": "Escape",
                        "windowsVirtualKeyCode": 27,
                    },
                )
                wait("!document.querySelector('.conversation-library .archive-dialog')?.open")
                results["archive_modal_keyboard_focus_and_escape"] = True
            if care_only:
                wait("!!document.querySelector('[aria-label=\"Medical record set\"]')")
                existing = evaluate(
                    "[...document.querySelector('[aria-label=\"Medical record set\"]').options].find(o=>o.value)?.value"
                )
                if existing:
                    fill('[aria-label="Medical record set"]', existing, "HTMLSelectElement")
                else:
                    fill('[aria-label="Record set name"]', "Browser Care")
                    click("Create medical record set")
                wait(
                    "document.querySelector('.memory-panel')?.innerText.includes('Memory consent')"
                )
                if not evaluate(
                    "document.querySelector('.memory-panel').innerText.includes('Memory consent granted')"
                ):
                    evaluate("document.querySelector('.memory-panel input[type=checkbox]').click()")
                    click("Grant memory consent")
                wait(
                    "document.querySelector('.memory-panel')?.innerText.includes('Memory consent granted') && !!document.querySelector('#chat-message') && !document.querySelector('#chat-message').readOnly"
                )
            # Synthetic intake is collection-only: no patient clinical answer,
            # triage, draft or treatment authority is enabled by this capability.
            evaluate("document.querySelector('.intake-panel input[type=checkbox]').click()")
            click("Start synthetic intake")
            wait(
                "document.querySelector('.intake-panel').innerText.includes('symptoms') && !document.querySelector('#chat-message').readOnly"
            )
            if runtime is not None:
                fill(
                    "#chat-message",
                    "SYNTHETIC I have a headache in my forehead since this morning and it has stayed mild.",
                    "HTMLTextAreaElement",
                )
                click("Send message")
                wait(
                    "!document.querySelector('#chat-message').readOnly && document.querySelectorAll('.chat-turn').length>=3"
                )
                results["live_intake_provider_used"] = any(
                    c["task"] == "clinical_intake_extract" and c["status"] == "provider_response"
                    for c in runtime.check()["calls"]
                )
            fill(
                "#chat-message",
                "Symptoms: SYNTHETIC blue marker pain; onset: today; duration: 3 hours; severity: mild; location: forehead; progression: unchanged; associated_symptoms: none reported; medical_history: no reported conditions; allergies: no known allergies; medications: none reported; risk_factors: no reported exposures"
                if care_only
                else "Symptoms: SYNTHETIC headache; onset: today; duration: 3 hours; severity: mild; location: forehead; progression: unchanged; associated_symptoms: none; medical_history: none; allergies: none known; medications: none; risk_factors: unknown",
                "HTMLTextAreaElement",
            )
            click("Send message")
            wait(
                "document.querySelector('.intake-panel').innerText.includes('forehead') && !document.querySelector('#chat-message').readOnly"
            )
            results["patient_collection_only_intake"] = True
            # Actual OCR using an existing allowlisted original generated fixture.
            command("DOM.enable")
            doc = command("DOM.getDocument")
            node = command(
                "DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#report-file"}
            )["nodeId"]
            command(
                "DOM.setFileInputFiles",
                {
                    "nodeId": node,
                    "files": [str(ROOT / "local-data/document-fixtures/synthetic-table-v033.png")],
                },
            )
            evaluate("document.querySelector('.document-attachment input[type=checkbox]').click()")
            click("Upload and extract")
            wait(
                "document.body.innerText.includes('Review what the document says') && !!document.querySelector('.transcription-view tbody tr')"
            )
            results["actual_patient_ocr"] = True
            evaluate("document.querySelector('.report-review input[type=checkbox]').click()")
            click("Confirm displayed transcriptions")
            wait("document.body.innerText.includes('User-confirmed wording')")
            if care_only:
                click("Share intake with a doctor")
                source_select = '[aria-label="Consented synthetic case sources"] select'
                wait(
                    "!!document.querySelector("
                    + json.dumps(source_select)
                    + ") && document.querySelector("
                    + json.dumps(source_select)
                    + ").options.length>1"
                )
                chosen = evaluate(
                    "[...document.querySelector("
                    + json.dumps(source_select)
                    + ").options].find(o=>o.textContent.includes('Mira Dev')).value"
                )
                fill(source_select, chosen, "HTMLSelectElement")
                evaluate(
                    "document.querySelector('[aria-label=\"Consented synthetic case sources\"] input[type=checkbox]').click()"
                )
                click("Share current synthetic intake")
                wait(
                    "document.querySelector('[aria-label=\"Consented synthetic case sources\"]').innerText.includes('Awaiting fictional doctor assessment')"
                )
                results["browser_explicit_patient_packet"] = True
                packet_heading = evaluate(
                    "document.querySelector('[aria-label=\"Consented synthetic case sources\"] article h3').textContent"
                )
                patient_ws = ws
                with urlopen("http://127.0.0.1:9236/json/version", timeout=2) as response:
                    control_url = json.load(response)["webSocketDebuggerUrl"]
                ws = extra_connections.enter_context(connect(control_url, proxy=None))
                context = command("Target.createBrowserContext")["browserContextId"]
                target = command(
                    "Target.createTarget",
                    {"url": "http://127.0.0.1:5173", "browserContextId": context},
                )["targetId"]
                for _ in range(50):
                    with urlopen("http://127.0.0.1:9236/json", timeout=2) as response:
                        doctor_page = next(
                            (p for p in json.load(response) if p.get("id") == target), None
                        )
                    if doctor_page:
                        break
                    time.sleep(0.2)
                doctor_ws = extra_connections.enter_context(
                    connect(doctor_page["webSocketDebuggerUrl"], proxy=None)
                )
                ws = doctor_ws
                command("Page.enable")
                command("Page.bringToFront")
                wait("document.body?.innerText.includes('Healthcare feels better')")
                click("Get started")
                wait("!!document.querySelector('#account-purpose')")
                fill("#account-purpose", "doctor", "HTMLSelectElement")
                doctor_email = "phasee.doctor@example.test"
                fill("#email", doctor_email)
                click("Send verification code")
                wait("document.body.innerText.includes('Check your inbox.')")
                fill("#passcode", asyncio.run(email_code(doctor_email)))
                click("Verify and continue")
                wait("document.body.innerText.includes('One more security step.')")
                from phase_e_staff_smoke import totp

                fixture = json.loads(
                    (HOME / "fictional-staff-auth.json").read_text(encoding="utf-8")
                )["doctor"]
                fill("#passcode", totp(fixture["secret"]))
                click("Verify and continue")
                wait("document.body.innerText.includes('Doctor dashboard')")
                packet_article = (
                    "[...document.querySelectorAll('[aria-label=\"Consented synthetic case sources\"] article')].find(a=>a.querySelector('h3')?.textContent==="
                    + json.dumps(packet_heading)
                    + ")"
                )
                wait("!!(" + packet_article + ")?.querySelector('button:not(:disabled)')")
                evaluate("(" + packet_article + ").querySelector('button').click()")
                wait(
                    "document.querySelector('[aria-label=\"Clinician-only synthetic draft\"]')?.innerText.includes('Clinical case summary')"
                )
                results["browser_chosen_doctor_generation"] = True
                wait("!!(" + packet_article + ")?.innerText.match(/Case ([0-9a-f-]{36})/)")
                generated_case = evaluate(
                    "(" + packet_article + ").innerText.match(/Case ([0-9a-f-]{36})/)[1]"
                )
                click("Close clinical draft")
                ws = patient_ws
                command("Page.bringToFront")
                click("My care team")
                wait(
                    "document.querySelector('[aria-label=\"Offered synthetic case\"]')?.options.length>1"
                )
                case_choice = generated_case
                fill('[aria-label="Offered synthetic case"]', case_choice, "HTMLSelectElement")
                click("Find eligible fictional doctors")
                wait(
                    "[...document.querySelectorAll('[aria-label=\"Patient doctor selection\"] label')].some(l=>l.textContent.includes('Mira Dev')&&l.querySelector('input[type=radio]'))"
                )
                evaluate(
                    "[...document.querySelectorAll('[aria-label=\"Patient doctor selection\"] label')].find(l=>l.textContent.includes('Mira Dev')&&l.querySelector('input[type=radio]')).querySelector('input').click()"
                )
                evaluate(
                    "document.querySelector('[aria-label=\"Consent to exact synthetic case assignment\"]').click()"
                )
                click("Confirm chosen doctor assignment")
                wait("document.body.innerText.includes('Fictional case status and consultation')")
                ws = doctor_ws
                command("Page.bringToFront")
                click("Open assigned synthetic case " + generated_case[:8])
                wait(
                    "!!document.querySelector('[aria-label=\"Review exact revision and context\"]')"
                )
                evaluate(
                    "document.querySelector('[aria-label=\"Review exact revision and context\"]').click()"
                )
                click("Simulate approval of exact revision")
                wait(
                    "document.body.innerText.includes('Current exact-version fictional approval recorded')"
                )
                click("Prepare exact fictional prescription preview")
                wait(
                    "!!document.querySelector('[aria-label=\"Confirm exact simulated artifact\"]')"
                )
                evaluate(
                    "document.querySelector('[aria-label=\"Confirm exact simulated artifact\"]').click()"
                )
                click("Release exact simulated artifact to patient")
                wait("document.body.innerText.includes('Demo delivery status: released')")
                evaluate("document.querySelector('.case-review').scrollIntoView({block:'start'})")
                screenshot(HOME / "care-doctor.png", 1440, 1000)
                ws = patient_ws
                command("Page.bringToFront")
                click("Acknowledge viewing simulated output")
                wait("document.body.innerText.includes('Patient acknowledgement recorded')")
                assert not evaluate("!!document.querySelector('.clinical-draft')")
                results["browser_exact_approval_patient_safe_delivery"] = True
                evaluate("document.querySelector('.case-review').scrollIntoView({block:'start'})")
                screenshot(HOME / "care-patient.png", 1440, 1000)
                (HOME / "care-browser-results.json").write_text(
                    json.dumps(results, indent=2), encoding="utf-8"
                )
                print(json.dumps(results), flush=True)
                command("Browser.close")
                return
            screenshot(HOME / "chat-desktop.png", 1440, 1100)
            screenshot(HOME / "chat-mobile.png", 390, 844, True)
            results["desktop_mobile_no_overflow"] = True
            assert evaluate("localStorage.length===0 && sessionStorage.length===0")
            results["no_browser_record_or_token_storage"] = True
            click("Delete temporary document")
            wait("!document.querySelector('.transcription-view')")
            # No browser-cached authenticated records on refresh. Session-only
            # HttpOnly bridge rechecks the live Auth account on the server.
            command("Page.reload")
            wait("document.body.innerText.includes('Profile & family')")
            results["page_refresh_authorized"] = True
            if runtime is not None:
                from ezcare_gateway import ErrorCode, ProviderFailure

                class Outage:
                    def prepare(self, *_args):
                        raise ProviderFailure(ErrorCode.PROVIDER_UNAVAILABLE)

                original_provider = runtime.provider
                before = len(runtime.check()["calls"])
                runtime.provider = Outage()
                try:
                    click("New conversation")
                    wait(
                        "!!document.querySelector('#chat-message') && !document.querySelector('#chat-message').readOnly"
                    )
                    fill("#chat-message", "SYNTHETIC hello", "HTMLTextAreaElement")
                    click("Send message")
                    wait("document.body.innerText.includes('Live provider unavailable')")
                    assert len(runtime.check()["calls"]) == before
                    results["local_provider_outage_safe_fallback"] = True
                finally:
                    runtime.provider = original_provider
            server.should_exit = True
            thread.join(timeout=12)
            click("Emergency help")
            fill("#offline-emergency", "I cannot breathe", "HTMLTextAreaElement")
            wait(
                "document.querySelector('.emergency-dialog').innerText.includes('Emergency signs detected')"
            )
            results["emergency_with_api_stopped"] = True
            # Inspect actual production service-worker storage, then navigate
            # with the browser offline. No authenticated response may be cached.
            public_offline()
            (HOME / "browser-results.json").write_text(
                json.dumps(results, indent=2), encoding="utf-8"
            )
            print(json.dumps(results), flush=True)
            command("Browser.close")
    finally:
        extra_connections.close()
        for process in (browser, frontend):
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        server.should_exit = True
        thread.join(timeout=12)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-only", action="store_true")
    parser.add_argument("--live-authorization")
    parser.add_argument("--phase-f-checks", action="store_true")
    parser.add_argument("--free-tier-confirmed", action="store_true")
    parser.add_argument("--roles-only", action="store_true")
    parser.add_argument("--care-only", action="store_true")
    parser.add_argument("--appointments-only", action="store_true")
    args = parser.parse_args()
    runtime = None
    if args.live_authorization:
        from ezcare_core.phase_e_live import PhaseERuntime

        runtime = PhaseERuntime(
            authorization=args.live_authorization, free_tier_confirmed=args.free_tier_confirmed
        )
    main(
        public_only=args.public_only,
        runtime=runtime,
        roles_only=args.roles_only,
        care_only=args.care_only,
        appointments_only=args.appointments_only,
        phase_f_checks=args.phase_f_checks,
    )
