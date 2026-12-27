"""Capture product routes in Edge using only the isolated, persistent test accounts."""

import argparse
import json
from base64 import b64decode
from functools import partial
from pathlib import Path

from phase_e_staff_smoke import totp
from verify_password_browser import run_browser

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "local-data/workspace-redesign/screenshots"


def capture(browser, name):
    browser.evaluate("document.fonts.status")
    browser.wait("document.fonts.status === 'loaded'", "loaded fonts")
    image = browser.command("Page.captureScreenshot", format="png", fromSurface=True)
    (OUTPUT / f"{name}.png").write_bytes(b64decode(image["data"]))
    print(f"Captured {name}.png", flush=True)


def sign_in(browser, entry, heading):
    browser.page("/sign-in", "Sign in to EzCare")
    if heading == "Doctor dashboard":
        browser.fill("#account-purpose", "doctor", "HTMLSelectElement")
    browser.fill("#email", entry["email"])
    browser.fill("#password", entry["password"])
    browser.click("form button")
    browser.wait(
        "Boolean(document.querySelector('.portal-shell, #passcode'))", "authorized workspace or MFA"
    )
    if browser.evaluate(browser.present("#passcode")):
        browser.fill("#passcode", totp(entry["totp_secret"]))
        browser.click("form button")
    browser.heading(heading)


def view(browser, width, height, mobile=False):
    browser.command(
        "Emulation.setDeviceMetricsOverride",
        width=width,
        height=height,
        deviceScaleFactor=1,
        mobile=mobile,
    )


def public(browser):
    view(browser, 1280, 850)
    browser.page("/register", "Create your account")
    capture(browser, "patient-registration")
    browser.page("/register/doctor", "Register as a doctor")
    capture(browser, "doctor-registration")
    view(browser, 390, 844, mobile=True)
    browser.page("/sign-in", "Sign in to EzCare")
    capture(browser, "mobile-sign-in")


def private(browser, role, entry):
    view(browser, 1280, 850)
    heading = "Welcome, Demo Patient" if role == "patient" else "Doctor dashboard"
    sign_in(browser, entry, heading)
    browser.wait("!document.querySelector('.portal-empty[role=status]')", "dashboard records")
    capture(browser, f"{role}-dashboard")
    if role == "doctor":
        return
    browser.page("/chat", "EzCare chat")
    browser.wait(
        "Boolean(document.querySelector('#chat-message:not([readonly])'))", "chat composer"
    )
    assert browser.evaluate(
        "document.querySelector('#chat-message').getBoundingClientRect().bottom <= innerHeight"
    )
    capture(browser, "chat")
    browser.page("/reports", "Reports and prescriptions")
    capture(browser, "medical-records")
    browser.page("/discovery", "Find doctors & hospitals")
    browser.fill('[aria-label="Public search location"]', "delhi", "HTMLSelectElement")
    browser.click_button("Search with these preferences")
    browser.wait(
        "document.body.innerText.includes('Dr. Ram Manohar Lohia Hospital')",
        "official directory result",
    )
    capture(browser, "discovery")
    view(browser, 390, 844, mobile=True)
    browser.page("/workspace", heading)
    assert browser.evaluate("document.documentElement.scrollWidth <= innerWidth")
    capture(browser, "mobile-dashboard")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-only", action="store_true")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    run_browser(public)
    if args.public_only:
        return
    credentials = json.loads((ROOT / "local-data/test-application/demo-accounts.json").read_text())
    for role, email in (("patient", "patient@ezcare.test"), ("doctor", "doctor@ezcare.test")):
        entry = credentials[role] | {"email": email}
        run_browser(partial(private, role=role, entry=entry))


if __name__ == "__main__":
    main()
