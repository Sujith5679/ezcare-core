"""Use existing secrets in memory to check both isolated demo dashboards in Edge."""

import json
import time
from urllib.request import urlopen

from phase_e_staff_smoke import totp
from setup_demo_accounts import EMAILS
from verify_password_browser import run_browser

from ezcare_core.local_environment import ENVIRONMENTS


def main():
    with urlopen("http://127.0.0.1:8001/api/v1/auth/local/options", timeout=6) as response:
        data = json.load(response)
        if not data["test_email"] or data["method"] != "password":
            raise RuntimeError(
                "The browser check requires only the isolated password test profile."
            )
    with (ENVIRONMENTS["test"].home / "demo-accounts.json").open(encoding="utf-8") as stream:
        credentials = json.load(stream)

    def exercise(browser):
        def sign_in(role):
            browser.page("/sign-in", "Sign in to EzCare")
            if role == "doctor":
                browser.fill("#account-purpose", role, "HTMLSelectElement")
            browser.fill("#email", EMAILS[role])
            browser.fill("#password", credentials[role]["password"])
            browser.wait(browser.present("form button.primary:not([disabled])"), "sign-in form")
            browser.click("form button.primary")

        sign_in("patient")
        browser.heading("Welcome, Demo Patient")
        browser.wait("document.body.innerText.includes('My care team')", "patient care panel")
        browser.click('nav[aria-label="Patient navigation"] a[href="/chat"]')
        browser.heading("EzCare chat")
        browser.wait(browser.present("#chat-message:not([readonly])"), "patient chat")
        browser.click_button("Sign out")
        browser.wait("document.body.innerText.includes('You’re signed out.')", "patient logout")
        sign_in("doctor")
        browser.heading("Verify your authenticator")
        # A preceding owner check may already have used the current TOTP.
        time.sleep(31 - time.time() % 30)
        browser.fill("#passcode", totp(credentials["doctor"]["totp_secret"]))
        browser.click("form button")
        browser.heading("Doctor dashboard")
        browser.wait(browser.present('[aria-label="Assigned synthetic cases"]'), "doctor case queue")
        browser.click_button("Sign out")
        browser.wait("document.body.innerText.includes('You’re signed out.')", "doctor logout")
        print(
            "Edge verified both test dashboards, doctor TOTP, patient chat, the doctor case queue and logout.",
            flush=True,
        )

    run_browser(exercise, "http://127.0.0.1:5174")


if __name__ == "__main__":
    main()
