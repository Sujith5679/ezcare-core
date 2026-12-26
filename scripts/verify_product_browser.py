"""Exercise the product UI with the already-provisioned local test identities."""

import argparse
import json
import time
from pathlib import Path
from urllib.request import urlopen

from phase_e_staff_smoke import totp
from setup_demo_accounts import EMAILS
from verify_password_browser import run_browser

from ezcare_core.local_environment import ENVIRONMENTS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8002")
    parser.add_argument("--ui", default="http://127.0.0.1:5173")
    parser.add_argument("--check-retained", action="store_true", help="Reopen saved history and test OCR without live inference")
    parser.add_argument(
        "--topic",
        choices=(
            "drug metabolism",
            "bioavailability",
            "drug absorption",
            "drug excretion",
            "pharmacokinetics",
        ),
        default="drug metabolism",
    )
    args = parser.parse_args()
    if args.api != "http://127.0.0.1:8002" or args.ui != "http://127.0.0.1:5173":
        parser.error("This walkthrough uses only its dedicated loopback addresses.")
    with urlopen(args.api + "/api/v1/auth/local/options", timeout=6) as response:
        options = json.load(response)
    if not options["test_email"] or options["method"] != "password":
        raise RuntimeError("The walkthrough requires the isolated password profile.")
    credentials = json.loads((ENVIRONMENTS["test"].home / "demo-accounts.json").read_bytes())

    def exercise(browser):
        def sign_in(role):
            browser.page("/sign-in", "Sign in to EzCare")
            if role == "doctor":
                browser.fill("#account-purpose", role, "HTMLSelectElement")
            browser.fill("#email", EMAILS[role])
            browser.fill("#password", credentials[role]["password"])
            browser.click("form button.primary")

        def open_saved():
            browser.wait(browser.present('[aria-label="Saved conversations"]'), "saved history")
            browser.evaluate(
                "document.querySelector('[aria-label=\"Saved conversations\"] button[aria-expanded=false]')?.click()"
            )
            saved = json.dumps(f"What is {args.topic}?")
            browser.wait(
                f"[...document.querySelectorAll('.conversation-items button')].some(b => b.textContent.includes({saved}))",
                "retained conversation",
            )
            browser.evaluate(
                f"[...document.querySelectorAll('.conversation-items button')].find(b => b.textContent.includes({saved})).click()"
            )
            browser.wait(
                "document.querySelector('dialog[open]')?.innerText.includes('Educational reference')",
                "saved source attribution",
            )
            browser.click_button("Close")

        def verify_report():
            fixture = Path(__file__).resolve().parents[1] / "local-data/document-fixtures/synthetic-table-v033.png"
            document = browser.command("DOM.getDocument")["root"]["nodeId"]
            field = browser.command("DOM.querySelector", nodeId=document, selector="#report-file")["nodeId"]
            browser.command("DOM.setFileInputFiles", nodeId=field, files=[str(fixture)])
            browser.click('.document-attachment input[type="checkbox"]')
            browser.click_button("Upload and extract")
            browser.wait(browser.present('[aria-label="Report transcription review"]'), "OCR and source fields")
            browser.click('.report-review input[type="checkbox"]')
            browser.click_button("Confirm displayed transcriptions")
            browser.wait(browser.present('[aria-label="Confirmed report transcriptions"]'), "explicit transcription confirmation")
            browser.click_button("Delete temporary document")
            browser.wait("!document.querySelector('.transcription-view')", "temporary source deletion")

        sign_in("patient")
        browser.heading("Welcome, Demo Patient")
        browser.click('nav[aria-label="Patient navigation"] a[href="/reports"]')
        browser.heading("Reports and prescriptions")
        browser.wait(browser.present("#report-file"), "patient report control")
        if args.check_retained:
            verify_report()
        browser.click('nav[aria-label="Patient navigation"] a[href="/chat"]')
        browser.wait(browser.present("#chat-message:not([readonly])"), "patient chat")
        if args.check_retained:
            open_saved()
            browser.click_button("Sign out")
            browser.heading("Sign in to EzCare")
            print("Edge reopened the retained cited conversation and verified OCR, user confirmation and deletion.", flush=True)
            return
        browser.fill("#chat-message", f"What is {args.topic}?", "HTMLTextAreaElement")
        started = time.monotonic()
        browser.evaluate("document.querySelector('#chat-message').form.requestSubmit()")
        while time.monotonic() - started < 65:
            state = browser.evaluate("""(() => {
                const answer = document.querySelector('.medical-answer');
                if (!answer) return null;
                return {citations: answer.querySelectorAll('.medical-sources li').length,
                        explanation: answer.innerText.includes('AI-generated educational claim'),
                        outcome: answer.querySelector('.evidence-status').innerText};
            })()""")
            if state:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("The education node did not return a response.")
        print(
            json.dumps(
                {
                    "topic": args.topic,
                    "patient_chat": state,
                    "elapsed_seconds": round(time.monotonic() - started, 2),
                }
            ),
            flush=True,
        )
        if state["citations"] == 0:
            raise RuntimeError("No cited educational answer was delivered.")
        browser.wait(
            browser.present('[aria-label="Saved conversations"]'), "consented history controls"
        )
        browser.evaluate(
            "document.querySelector('[aria-label=\"Saved conversations\"] button[aria-expanded=false]')?.click()"
        )
        browser.wait(
            browser.present('#conversation-library-content input[type="checkbox"]'),
            "history preference",
        )
        browser.evaluate("""(() => {
            const optIn = document.querySelector('#conversation-library-content input[type="checkbox"]');
            if (!optIn.checked) optIn.click();
        })()""")
        browser.wait(
            "[...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'Save conversation' && !b.disabled)",
            "save action",
        )
        browser.click_button("Save conversation")
        browser.wait("document.body.innerText.includes('Conversation saved.')", "persistent save")
        browser.command("Page.reload")
        browser.heading("EzCare chat")
        open_saved()
        browser.fill("#chat-message", "I cannot breathe", "HTMLTextAreaElement")
        browser.evaluate("document.querySelector('#chat-message').form.requestSubmit()")
        browser.wait(
            browser.present('[aria-label="Emergency interruption"]'),
            "deterministic emergency interruption",
        )
        browser.click_button("Sign out")
        browser.heading("Sign in to EzCare")

        sign_in("doctor")
        browser.heading("Verify your authenticator")
        time.sleep(31 - time.time() % 30)
        browser.fill("#passcode", totp(credentials["doctor"]["totp_secret"]))
        browser.click("form button")
        browser.heading("Doctor dashboard")
        browser.click('nav[aria-label="Doctor navigation"] a[href="/assignments"]')
        browser.heading("Patient assignments")
        browser.wait(
            browser.present('[aria-label="Assigned synthetic cases"]'), "assigned case queue"
        )
        browser.click_button("Sign out")
        browser.heading("Sign in to EzCare")
        print(
            "Browser verified password sign-in, doctor TOTP, role pages, cited education, saved history, emergency guidance and logout.",
            flush=True,
        )

    run_browser(exercise, args.ui)


if __name__ == "__main__":
    main()
