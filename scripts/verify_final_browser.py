"""Exercise the clean password application in Edge with local QA accounts."""

import argparse
import secrets
from uuid import uuid4

from phase_e_staff_smoke import totp
from verify_password_browser import run_browser


def doctor(browser, suffix):
    browser.page("/register/doctor", "Register as a doctor")
    browser.fill("#email", f"ezcare-qa-doctor-{suffix}@example.org")
    browser.fill("#password", secrets.token_urlsafe(24))
    browser.click("form button")
    browser.heading("Verify your authenticator")
    browser.click_button("Set up an authenticator")
    browser.wait(browser.present(".message code.break-all"), "authenticator setup")
    browser.fill(
        "#passcode", totp(browser.evaluate("document.querySelector('.message code').textContent"))
    )
    browser.click("form button")
    browser.heading("Professional credentials")
    browser.wait(browser.present('input[name="full_name"]'), "credential form")
    for key, value in {
        "full_name": "EzCare QA Applicant",
        "number": "QA-" + suffix,
        "qualifications": "Software test fixture",
        "specialization": "Software test fixture",
        "year": "2020",
        "experience_years": "0",
    }.items():
        browser.fill(f'input[name="{key}"]', value)
    browser.fill('select[name="council"]', "Delhi", "HTMLSelectElement")
    invalid = browser.evaluate("[...document.querySelector('input[name=full_name]').form.elements].filter(e => e.willValidate && !e.validity.valid).map(e=>e.name)")
    if invalid:
        raise RuntimeError("Credential form validation failed for " + ", ".join(invalid))
    browser.evaluate("document.querySelector('input[name=full_name]').form.requestSubmit()")
    browser.wait(
        "[...document.querySelectorAll('[role=status] strong')].some(label => label.textContent.trim() === 'Pending verification')", "pending credential submission"
    )
    browser.page("/workspace", "Sign in to EzCare")
    assert not browser.evaluate(browser.present('[aria-label="Doctor navigation"]'))
    print("Clean doctor password, TOTP, pending credential evidence and workspace denial verified.")


def patient(browser, suffix):
    browser.page("/register", "Create your account")
    browser.fill("#email", f"ezcare-qa-patient-{suffix}@example.org")
    browser.fill("#password", secrets.token_urlsafe(24))
    browser.click("form button")
    browser.heading("Your health workspace")
    browser.page("/appointments", "Appointments")
    browser.wait("document.body.innerText.includes('No upcoming bookings.')", "empty new schedule")
    assert browser.evaluate("document.body.innerText.includes('No booking history.')")
    browser.page("/chat", "EzCare chat")
    browser.wait(browser.present("#chat-message:not([readonly])"), "chat composer")
    browser.fill("#chat-message", "What is a pulmonary embolism?", "HTMLTextAreaElement")
    browser.evaluate("document.querySelector('#chat-message').form.requestSubmit()")
    browser.wait(browser.present(".medical-sources a"), "grounded educational reply")
    print("Clean patient account received an empty schedule and a real local citation.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--section", choices=("all", "doctor", "patient"), default="all")
    args = parser.parse_args()
    suffix = uuid4().hex[:12]

    def exercise(browser, scenario):
        try:
            scenario(browser, suffix)
        except RuntimeError:
            print(
                "Local browser path and error",
                browser.evaluate(
                    "[location.pathname, document.querySelector('[role=alert]')?.textContent || '']"
                ),
            )
            raise

    if args.section in {"all", "patient"}:
        run_browser(lambda browser: exercise(browser, patient))
    if args.section in {"all", "doctor"}:
        run_browser(lambda browser: exercise(browser, doctor))


if __name__ == "__main__":
    main()
