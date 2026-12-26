"""Check the running password application in Edge using Supabase and PostgreSQL."""

import argparse
import json
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4

from phase_e_staff_smoke import totp
from websockets.sync.client import connect

UI = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


class Browser:
    def __init__(self, connection, url=UI):
        self.connection = connection
        self.sequence = 0
        self.url = url

    def command(self, method, **params):
        self.sequence += 1
        self.connection.send(json.dumps({"id": self.sequence, "method": method, "params": params}))
        while True:
            result = json.loads(self.connection.recv(timeout=15))
            if result.get("id") == self.sequence:
                if "error" in result:
                    raise RuntimeError("Browser command failed: " + method)
                return result.get("result", {})

    def evaluate(self, expression):
        result = self.command("Runtime.evaluate", expression=expression, returnByValue=True)
        if "exceptionDetails" in result:
            raise RuntimeError("Browser evaluation failed.")
        return result["result"].get("value")

    def wait(self, expression, step):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.evaluate(expression):
                return
            time.sleep(0.15)
        raise RuntimeError("Browser did not complete " + step)

    def page(self, path, heading):
        self.command("Page.navigate", url=self.url + path)
        self.heading(heading)

    def heading(self, value):
        self.wait(f"document.querySelector('h1')?.textContent.includes({json.dumps(value)})", value)

    def fill(self, selector, value, element="HTMLInputElement"):
        self.wait(f"Boolean(document.querySelector({json.dumps(selector)}))", "field")
        self.evaluate(f"""(() => {{
            const node = document.querySelector({json.dumps(selector)});
            Object.getOwnPropertyDescriptor({element}.prototype, 'value')
              .set.call(node, {json.dumps(value)});
            node.dispatchEvent(new Event('input', {{bubbles: true}}));
            node.dispatchEvent(new Event('change', {{bubbles: true}}));
        }})()""")

    def click(self, selector):
        self.evaluate(f"document.querySelector({json.dumps(selector)}).click()")

    def click_button(self, label):
        value = json.dumps(label)
        self.evaluate(
            f"[...document.querySelectorAll('button')].find(b => b.textContent.trim() === {value}).click()"
        )

    def present(self, selector):
        return f"Boolean(document.querySelector({json.dumps(selector)}))"


def exercise(browser, public_only):
    browser.page("/register", "Create your account")
    browser.wait("Boolean(document.querySelector('#password'))", "registration password field")
    browser.page("/register/doctor", "Register as a doctor")
    browser.wait("Boolean(document.querySelector('#password'))", "doctor password field")
    browser.page("/sign-in", "Sign in to EzCare")
    assert not browser.evaluate(browser.present('a[href="/recover"], #passcode'))
    print("Public patient and doctor registration and password sign-in pages verified.", flush=True)
    if public_only:
        return

    suffix = uuid4().hex[:12]
    email = f"ezcare-patient-{suffix}@example.org"
    password, new_password = (secrets.token_urlsafe(24) for _ in range(2))
    profile = "Local check " + suffix[:6]
    browser.page("/register", "Create your account")
    browser.fill("#email", email)
    browser.fill("#password", password)
    browser.click("form button")
    browser.heading("Your health workspace")
    browser.click('a[href="/profile"]')
    browser.heading("Account settings")
    browser.fill("#display-name", profile)
    browser.fill("#birth-date", "1990-01-01")
    browser.click("form button")
    browser.heading("Welcome, " + profile)
    browser.command("Page.reload")
    browser.heading("Welcome, " + profile)
    print(
        "Patient registration, SQL-backed profile and browser session restore verified.", flush=True
    )

    browser.click('a[href="/family"]')
    browser.heading("Family profiles")
    browser.wait(
        "document.body.innerText.includes('Permit conversation storage')", "profile permission"
    )
    browser.click_button("Permit conversation storage")
    browser.wait(
        "document.body.innerText.includes('Withdraw storage permission')",
        "persisted profile permission",
    )
    browser.click('nav[aria-label="Patient navigation"] a[href="/chat"]')
    browser.heading("EzCare chat")
    browser.wait("Boolean(document.querySelector('#chat-message:not([readonly])'))", "chat")
    browser.fill("#chat-message", "How do I manage consent?", "HTMLTextAreaElement")
    browser.click_button("Send message")
    browser.wait(
        "document.querySelector('[role=log]')?.innerText.includes('How do I manage consent?')",
        "account-help reply",
    )
    browser.wait(
        browser.present('[aria-label="Saved conversations"] input[type=checkbox]'),
        "history settings",
    )
    browser.click('[aria-label="Saved conversations"] input[type=checkbox]')
    browser.wait("document.body.innerText.includes('Save conversation')", "history enabled")
    browser.click_button("Save conversation")
    browser.wait(
        "document.querySelectorAll('.conversation-items button').length === 1", "saved conversation"
    )

    browser.click('a[href="/security"]')
    browser.heading("Change password")
    browser.fill("#current-password", password)
    browser.fill("#new-password", new_password)
    browser.fill("#confirm-password", new_password)
    browser.click("form button")
    browser.wait(
        "document.body.innerText.includes('Your password was changed.')", "password change"
    )
    browser.click_button("Sign out")
    browser.wait("document.body.innerText.includes('You’re signed out.')", "logout")
    browser.page("/workspace", "Sign in to EzCare")
    browser.fill("#email", email)
    browser.fill("#password", password)
    browser.click("form button")
    browser.wait(
        "document.body.innerText.includes('Sign-in failed.')", "rejection of the old password"
    )
    browser.fill("#password", new_password)
    browser.click("form button")
    browser.heading("Welcome, " + profile)
    browser.click('nav[aria-label="Patient navigation"] a[href="/chat"]')
    browser.wait(
        "document.querySelectorAll('.conversation-items button').length === 1",
        "history after fresh login",
    )
    browser.page("/professional-profile", "Welcome, " + profile)
    assert not browser.evaluate(browser.present('[aria-label="Doctor navigation"]'))
    browser.click_button("Sign out")
    browser.wait("document.body.innerText.includes('You’re signed out.')", "patient logout")
    print(
        "Consented chat history, password change, logout and patient role isolation verified.",
        flush=True,
    )

    browser.page("/register/doctor", "Register as a doctor")
    browser.fill("#email", f"ezcare-doctor-{suffix}@example.org")
    browser.fill("#password", secrets.token_urlsafe(24))
    browser.click("form button")
    browser.heading("Verify your authenticator")
    browser.click_button("Set up an authenticator")
    browser.wait("Boolean(document.querySelector('.message code.break-all'))", "TOTP enrollment")
    secret = browser.evaluate("document.querySelector('.message code.break-all').textContent")
    browser.fill("#passcode", totp(secret))
    browser.click("form button")
    browser.heading("Professional credentials")
    browser.page("/workspace", "Sign in to EzCare")
    assert not browser.evaluate(browser.present('[aria-label="Doctor navigation"]'))
    print(
        "Doctor registration and TOTP verified. The unapproved account cannot open the workspace.",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-only", action="store_true")
    args = parser.parse_args()
    with urlopen(API + "/auth/local/options", timeout=5) as response:
        if json.load(response).get("method") != "password":
            raise RuntimeError("Start the clean password application first.")
    run_browser(lambda browser: exercise(browser, args.public_only))


def run_browser(scenario, url=UI):
    with tempfile.TemporaryDirectory(
        prefix="ezcare-password-edge-", ignore_cleanup_errors=True
    ) as profile:
        child = subprocess.Popen(
            [
                str(EDGE),
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--disable-extensions",
                "--disable-background-networking",
                "--remote-debugging-port=0",
                f"--user-data-dir={profile}",
                url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    port = (Path(profile) / "DevToolsActivePort").read_text().splitlines()[0]
                    with urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as response:
                        ws = next(
                            p["webSocketDebuggerUrl"]
                            for p in json.load(response)
                            if p["type"] == "page" and p["url"].startswith(url)
                        )
                    break
                except (OSError, URLError, IndexError, StopIteration):
                    time.sleep(0.15)
            else:
                raise RuntimeError("Edge did not become ready.")
            with connect(ws, proxy=None) as connection:
                scenario(Browser(connection, url))
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=10)


if __name__ == "__main__":
    main()
