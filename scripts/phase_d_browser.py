"""Owner-authorized Phase D browser demonstration in the existing unified app."""

import argparse
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.request import urlopen

import uvicorn
from websockets.sync.client import connect

from ezcare_core.phase_d.application import application
from ezcare_core.phase_d.permit import IntelligenceRuntime, Permit
from ezcare_core.private_chat_demo import SimulatedStaff

p = argparse.ArgumentParser()
p.add_argument("--authorization-sha256", required=True)
p.add_argument("--free-tier-confirmed", action="store_true")
p.add_argument(
    "--failure-only",
    action="store_true",
    help="Demonstrate local transport failure/emergency without more API completions",
)
a = p.parse_args()
permit = Permit(a.authorization_sha256)
runtime = IntelligenceRuntime(
    authorization=a.authorization_sha256,
    free_tier_confirmed=a.free_tier_confirmed,
    share_sources=True,
)

root = Path(__file__).resolve().parents[1]
for port in (8000, 5173, 9235):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))

service = SimulatedStaff()
server = uvicorn.Server(
    uvicorn.Config(
        application(permit, runtime, service),
        host="127.0.0.1",
        port=8000,
        access_log=False,
        log_level="error",
    )
)


async def serve():
    global server_loop
    server_loop = asyncio.get_running_loop()
    await server.serve()


thread = threading.Thread(target=lambda: asyncio.run(serve()), daemon=True)
frontend = browser = None
try:
    thread.start()
    print("Starting loopback services", flush=True)
    env = {**os.environ, "VITE_API_BASE_URL": "http://127.0.0.1:8000"}
    frontend = subprocess.Popen(
        [shutil.which("node"), str(root / "frontend/node_modules/vite/bin/vite.js")],
        cwd=root / "frontend",
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(400):
        try:
            with urlopen("http://127.0.0.1:5173", timeout=1) as response:
                if response.status == 200 and server.started:
                    break
        except OSError:
            pass
        time.sleep(0.1)
    else:
        raise RuntimeError("Local services failed to start")
    print("Starting headless Edge", flush=True)
    browser = subprocess.Popen(
        [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--no-first-run",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
            "--disable-extensions",
            "--host-resolver-rules=MAP * 127.0.0.1, EXCLUDE localhost, EXCLUDE 127.0.0.1",
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=9235",
            "--window-size=1280,1050",
            f"--user-data-dir={root / 'local-data/phase-d-live-browser-profile'}",
            "http://127.0.0.1:5173/sign-in",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(10):
        if browser.poll() is not None:
            raise RuntimeError(f"Edge exited with {browser.returncode}")
        try:
            with urlopen("http://127.0.0.1:9235/json", timeout=1) as response:
                pages = json.load(response)
            page = next(p for p in pages if p.get("type") == "page" and "5173" in p.get("url", ""))
            break
        except (OSError, StopIteration):
            time.sleep(0.1)
    else:
        raise RuntimeError("Browser failed to start")
    print("Edge debugging connected", flush=True)
    with connect(page["webSocketDebuggerUrl"], proxy=None) as ws:
        seq = 0

        def command(method, params=None):
            global seq
            seq += 1
            ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
            while True:
                message = json.loads(ws.recv(timeout=40))
                if message.get("id") == seq:
                    if "error" in message:
                        raise RuntimeError(message["error"])
                    return message["result"]

        def evaluate(js):
            result = command(
                "Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True}
            )
            if "exceptionDetails" in result:
                raise RuntimeError("Browser expression failed")
            return result.get("result", {}).get("value")

        def wait_for(js):
            for _ in range(400):
                if evaluate(js):
                    return
                time.sleep(0.1)
            raise RuntimeError("Browser condition timed out: " + js)

        def click(text):
            assert evaluate(
                f"(() => {{const e=[...document.querySelectorAll('button,a,summary')].find(e=>e.textContent.trim().startsWith({json.dumps(text)})); if(!e) return false; e.click(); return true}})()"
            )

        def fill(selector, text, kind="HTMLInputElement"):
            evaluate(
                f"(() => {{const e=document.querySelector({json.dumps(selector)}); Object.getOwnPropertyDescriptor({kind}.prototype,'value').set.call(e,{json.dumps(text)}); e.dispatchEvent(new Event('input',{{bubbles:true}}));}})()"
            )

        wait_for("!!document.querySelector('#staff-token')")
        click("Private staff sandbox")
        fill("#staff-token", service.token)
        click("Open staff workspace")
        wait_for("document.body.innerText.includes('Doctor dashboard')")
        click("Chat")
        wait_for(
            "!!document.querySelector('#chat-message') && !document.querySelector('#chat-message').readOnly"
        )
        latency = None
        displayed_explanation = False
        if not a.failure_only:
            started = time.monotonic()
            fill("#chat-message", "SYNTHETIC hello, how can I use this app?", "HTMLTextAreaElement")
            click("Send message")
            wait_for(
                "document.querySelector('.chat-transcript').innerText.includes('Hello') || document.querySelector('.chat-transcript').innerText.includes('synthetic intake') || document.querySelector('.chat-transcript').innerText.includes('synthetic')"
            )
            wait_for("!document.querySelector('#chat-message').readOnly")
            assert evaluate("document.body.innerText.includes('Live Groq enabled')")
            wait_for("document.body.innerText.includes('Live Groq inference')")
            fill(
                "#chat-message",
                "Reference: explain the meaning of drug metabolism",
                "HTMLTextAreaElement",
            )
            click("Send message")
            wait_for(
                "document.body.innerText.includes('Candidate evidence · Not clinically validated')"
            )
            latency = time.monotonic() - started
            assert evaluate(
                "document.querySelector('.medical-answer').innerText.toLowerCase().includes('metabolism')"
            )
            assert evaluate("!!document.querySelector('.medical-answer a[href^=\"#source-\"]')")
            assert evaluate(
                "document.body.innerText.includes('Uncertainty') && document.body.innerText.includes('Limitations')"
            )
            assert evaluate("localStorage.length===0 && sessionStorage.length===0")
            displayed_explanation = evaluate(
                "document.body.innerText.includes('AI-generated educational claim')"
            )
            command("Page.captureScreenshot", {"format": "png"})
            image = command("Page.captureScreenshot", {"format": "png"})["data"]
            (root / "local-data/phase-d-reference-chat.png").write_bytes(base64.b64decode(image))
            evaluate("document.querySelector('.intake-panel input[type=checkbox]').click()")
            click("Start synthetic intake")
            wait_for("document.querySelector('.intake-panel').innerText.includes('What symptoms')")
            fill(
                "#chat-message",
                "SYNTHETIC I have a mild headache around my forehead since breakfast, without fever or cough.",
                "HTMLTextAreaElement",
            )
            click("Send message")
            wait_for(
                "document.querySelector('.intake-panel').innerText.includes('gateway assisted')"
            )
            fill("#chat-message", "Reference: zorblaxquux", "HTMLTextAreaElement")
            click("Send message")
            wait_for(
                "document.body.innerText.includes('Request abstained · Evidence insufficient')"
            )
        if not a.failure_only:
            click("New conversation")
            wait_for(
                "!document.querySelector('.intake-panel').innerText.includes('gateway assisted')"
            )
        asyncio.run_coroutine_threadsafe(
            runtime.provider.__aexit__(None, None, None), server_loop
        ).result(timeout=5)
        before_failure = len(runtime._read()["calls"])
        fill(
            "#chat-message", "SYNTHETIC hello again, show me the app panels", "HTMLTextAreaElement"
        )
        click("Send message")
        wait_for("document.body.innerText.includes('Live provider unavailable or output rejected')")
        assert len(runtime._read()["calls"]) == before_failure
        fill("#chat-message", "I cannot breathe", "HTMLTextAreaElement")
        click("Send message")
        wait_for(
            "document.body.innerText.includes('call 112 in India') && !!document.querySelector('.chat-urgent')"
        )
        assert len(runtime._read()["calls"]) == before_failure
        results = {
            "browser": "Edge headless",
            "knowledge": "permitted real source citations",
            "generated_explanation_displayed": displayed_explanation,
            "full_stack": "local failure/emergency continuation" if a.failure_only else "passed",
            "conversation_and_answer_display_seconds": round(latency, 3)
            if latency is not None
            else None,
            "adaptive_intake": "previous Phase D run passed"
            if a.failure_only
            else "gateway_assisted",
            "missing_evidence": "previous Phase D run abstained" if a.failure_only else "abstained",
            "emergency": "deterministic",
            "browser_storage": "empty",
            "local_provider_failure": "closed SDK transport, no API call",
            "screenshot": "local-data/phase-d-reference-chat.png",
        }
        (runtime.home / "browser-results.json").write_text(
            json.dumps(results, indent=2), encoding="utf-8"
        )
        print(json.dumps(results))
        command("Browser.close")
finally:
    if browser is not None and browser.poll() is None:
        browser.terminate()
        browser.wait(timeout=10)
    if frontend is not None:
        frontend.terminate()
        frontend.wait(timeout=10)
    server.should_exit = True
    thread.join(timeout=10)
