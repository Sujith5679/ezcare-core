"""Exercise guest tools and both logins in Edge through the running local product."""

import argparse
import json
import secrets
import time
from base64 import b64decode
from pathlib import Path
from uuid import uuid4

from capture_workspace_browser import sign_in, view
from verify_password_browser import run_browser

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "local-data/integrated-execution-001/screenshots"


def shot(browser, name):
    result = browser.command("Page.captureScreenshot", format="png", fromSurface=True)
    (OUTPUT / f"{name}.png").write_bytes(b64decode(result["data"]))
    print(f"Captured {name}.png", flush=True)


def guest(browser):
    view(browser, 1440, 900)
    browser.page("/", "How can we help you with your health today?")
    shot(browser, "guest-home")
    browser.page("/guest", "Personal health dashboard")
    browser.wait("document.body.innerText.includes('Allow device storage')", "storage choice")
    browser.click_button("Allow device storage")
    browser.wait("document.body.innerText.includes('Device storage enabled.')", "storage enabled")
    shot(browser, "guest-dashboard")
    browser.page("/guest/measurements", "Health measurement tracker")
    browser.fill("input[name=first]", "117")
    browser.fill("input[name=second]", "78")
    browser.click_button("Save measurement")
    browser.wait("document.body.innerText.includes('117/78 mmHg')", "saved measurement")
    shot(browser, "guest-measurements")
    browser.page("/guest/journal", "Symptom and wellbeing journal")
    browser.fill("input[name=symptom]", "Fictional knee marker")
    browser.fill("input[name=duration]", "A short while")
    browser.click_button("Save journal entry")
    browser.wait(
        "document.querySelector('.guest-list')?.innerText.includes('Fictional knee marker')",
        "saved journal",
    )
    shot(browser, "guest-journal")
    browser.page("/guest/reminders", "Medication reminders")
    browser.fill("input[name=medication]", "Fictional reminder")
    browser.fill("input[name=time]", "10:30")
    browser.click_button("Save reminder")
    browser.wait("document.body.innerText.includes('Fictional reminder')", "saved reminder")
    browser.click_button("Taken")
    browser.wait("document.body.innerText.includes('Daily at 10:30 · Taken')", "adherence")
    shot(browser, "guest-reminders")
    browser.page("/guest/tools", "Health tools and calculators")
    browser.fill("input[name=value]", "70")
    browser.fill("input[name=height]", "175")
    browser.click_button("Calculate")
    browser.wait("document.body.innerText.includes('22.9 kg/m²')", "BMI calculation")
    shot(browser, "guest-tools")
    browser.page("/guest/discovery", "Find doctors and hospitals")
    browser.fill('[aria-label="Public search location"]', "bengaluru", "HTMLSelectElement")
    browser.click_button("Search with these preferences")
    browser.wait("document.body.innerText.includes('Bowring Hospital')", "Bengaluru discovery")
    shot(browser, "guest-discovery")
    browser.page("/guest/medications", "Medication explorer")
    browser.fill("input[required]", "paracetamol")
    browser.click_button("Search medications")
    browser.wait("document.body.innerText.includes('concept IDs were retained')", "term lookup")
    shot(browser, "guest-medications")
    browser.page("/guest/library", "Health knowledge library")
    browser.wait(browser.present('a[href="/guest/article?topic=asthma"]'), "library catalogue")
    shot(browser, "guest-library")
    browser.page("/guest/article?topic=asthma", "Health article and condition explorer")
    browser.wait(browser.present(".medical-answer"), "cited article")
    shot(browser, "guest-article")
    browser.page("/guest/chat", "AI Health Assistant")
    browser.fill("#guest-message", "What is drug metabolism?", "HTMLTextAreaElement")
    browser.click_button("Send")
    browser.wait(browser.present(".medical-answer"), "guest cited answer")
    assert browser.evaluate(
        "document.querySelector('#guest-message').getBoundingClientRect().bottom <= innerHeight"
    )
    print(
        "Guest chat citations:",
        browser.evaluate("document.querySelectorAll('.medical-sources li').length"),
        flush=True,
    )
    shot(browser, "guest-chat")
    browser.page("/guest/reports", "Medical report analyzer")
    fixture = ROOT / "local-data/document-fixtures/synthetic-table-v033.png"
    document = browser.command("DOM.getDocument")["root"]["nodeId"]
    field = browser.command("DOM.querySelector", nodeId=document, selector="input[type=file]")[
        "nodeId"
    ]
    browser.command("DOM.setFileInputFiles", nodeId=field, files=[str(fixture)])
    browser.wait("document.body.innerText.includes('synthetic-table-v033.png')", "sample selected")
    browser.click("input[type=checkbox]")
    browser.click_button("Upload and extract")
    browser.wait(browser.present(".guest-table td"), "guest OCR")
    browser.click_button("Confirm displayed transcription")
    browser.wait(
        "document.body.innerText.includes('Confirmed for this browser view')",
        "transcription confirmation",
    )
    shot(browser, "guest-report")
    browser.click_button("Delete report and extracted fields")
    browser.wait("!document.querySelector('.guest-table')", "report deletion")
    browser.page("/guest/privacy", "Guest privacy and data management")
    browser.wait("document.body.innerText.includes('117/78 mmHg')", "guest storage across reloads")
    shot(browser, "guest-privacy")
    downloads = OUTPUT.parent / "browser-downloads" / uuid4().hex
    downloads.mkdir(parents=True)
    browser.command("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(downloads))
    browser.click_button("Export displayed records")
    exported = downloads / "ezcare-guest-records.json"
    deadline = time.monotonic() + 10
    while not exported.is_file() and time.monotonic() < deadline:
        time.sleep(0.15)
    assert any(
        row["value"] == "117/78 mmHg" for row in json.loads(exported.read_bytes())["entries"]
    )
    assert browser.evaluate("""(() => {
      const confirmOriginal = window.confirm;
      let shown = false;
      window.confirm = () => { shown = true; return true; };
      try { document.querySelector('[aria-label="Delete Fictional knee marker"]').click(); }
      finally { window.confirm = confirmOriginal; }
      return shown;
    })()""")
    browser.wait(
        "!document.querySelector('[aria-label=\"Delete Fictional knee marker\"]')",
        "journal entry deletion",
    )
    transfer(browser, use_saved_measurement=True)


def transfer(browser, *, use_saved_measurement=False):
    if not use_saved_measurement:
        view(browser, 1440, 900)
        browser.page("/guest/measurements", "Health measurement tracker")
        browser.wait("document.body.innerText.includes('Allow device storage')", "storage choice")
        browser.click_button("Allow device storage")
        browser.wait(
            "document.body.innerText.includes('Device storage enabled.')", "storage enabled"
        )
        browser.fill("input[name=first]", "117")
        browser.fill("input[name=second]", "78")
        browser.click_button("Save measurement")
        browser.wait("document.body.innerText.includes('117/78 mmHg')", "saved measurement")
    browser.page("/guest/transfer", "Move selected records")
    shot(browser, "guest-transition")
    browser.page("/register?from=guest", "Create your account")
    browser.fill("#email", f"integration-guest-{uuid4().hex[:10]}@example.test")
    browser.fill("#password", secrets.token_urlsafe(25))
    browser.click("form button")
    browser.heading("Move selected records")
    browser.wait(
        "document.body.innerText.includes('Blood pressure · measurement')", "transfer selection"
    )
    browser.click(".guest-main form input[type=checkbox]")
    browser.evaluate(
        "[...document.querySelectorAll('.guest-main form input[type=checkbox]')].at(-1).click()"
    )
    browser.click_button("Transfer selected records")
    browser.wait("document.body.innerText.includes('1 imported')", "persisted guest import")
    browser.click_button("Transfer selected records")
    browser.wait(
        "document.body.innerText.includes('0 imported. 1 were already')", "idempotent transfer"
    )
    shot(browser, "patient-import-confirmed")
    browser.click('a[href="/medical-history"]')
    browser.heading("Medical history")
    browser.wait("document.body.innerText.includes('117/78 mmHg')", "imported archive retrieval")
    shot(browser, "patient-health-history")


def patient(browser, credentials):
    view(browser, 1440, 900)
    sign_in(
        browser, credentials["patient"] | {"email": "patient@ezcare.test"}, "Welcome, Demo Patient"
    )
    pages = {
        "/workspace": ("Welcome, Demo Patient", "overview"),
        "/chat": ("EzCare chat", "chat"),
        "/appointments": ("Appointments", "appointments"),
        "/medications": ("My medications", "medications"),
        "/reports": ("Reports and prescriptions", "records"),
        "/report-viewer": ("Report viewer", "report-viewer"),
        "/health-tracker": ("Health tracker", "health-tracker"),
        "/care-plans": ("Care plans and reminders", "care-plans"),
        "/discovery": ("Find doctors", "discovery"),
        "/assigned-doctor": ("Assigned doctor", "assigned-doctor"),
        "/consultations": ("Messages", "messages"),
        "/family": ("Family profiles", "family"),
        "/notifications": ("Notifications", "notifications"),
        "/profile": ("Account settings", "settings"),
    }
    for path, (heading, name) in pages.items():
        browser.page(path, heading)
        if path == "/chat":
            browser.wait(browser.present("#chat-message:not([readonly])"), "signed-in composer")
            browser.fill("#chat-message", "What is bioavailability?", "HTMLTextAreaElement")
            browser.evaluate("document.querySelector('#chat-message').form.requestSubmit()")
            browser.wait(browser.present(".medical-answer"), "signed-in grounded answer")
        shot(browser, f"patient-{name}")
    view(browser, 390, 844, mobile=True)
    browser.page("/workspace", "Welcome, Demo Patient")
    assert browser.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot(browser, "patient-mobile")


def journey(browser, credentials, case):
    view(browser, 1440, 900)
    sign_in(
        browser,
        credentials["patient"] | {"email": "patient2@ezcare.test"},
        "Welcome, Journey Patient",
    )
    route = f"/consultations?case={case}"
    browser.page(route, "Messages")
    browser.wait(
        "document.body.innerText.includes('Reconfirm sharing for this conversation')",
        "assignment reconfirmation",
    )
    browser.evaluate("""(() => {
      const fetchOriginal = window.fetch.bind(window);
      window.integrationCaseResponses = {};
      window.fetch = async (...args) => {
        const response = await fetchOriginal(...args);
        const path = new URL(response.url, location.href).pathname;
        const action = path.split('/').at(-1);
        if (path.includes('/care/cases/') && ['reconfirm', 'review'].includes(action)) {
          window.integrationCaseResponses[action] = response.status;
        }
        return response;
      };
    })()""")
    label = "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(6))
    first = f"Sample consultation {label}. The blue marker is unchanged."
    second = f"I received your sample consultation note for {label}."
    sent_at = time.monotonic()

    def doctor(other):
        view(other, 1440, 900)
        sign_in(other, credentials["doctor"] | {"email": "doctor2@ezcare.test"}, "Doctor dashboard")
        shot(other, "doctor-dashboard")
        other.page("/review", "Review and approvals")
        other.wait(
            "document.body.innerText.includes('Current authorized sources')", "doctor source access"
        )
        shot(other, "doctor-review")
        browser.click_button("Reconfirm sharing for this conversation")
        try:
            browser.wait(
                "document.body.innerText.includes('The blue marker is unchanged in this practice case.')",
                "persisted patient consultation",
            )
        except RuntimeError:
            print("Case HTTP response status:", browser.evaluate("window.integrationCaseResponses"))
            shot(browser, "patient-case-reconfirmation")
            raise
        other.page(route, "Consultations")
        other.wait(
            "document.body.innerText.includes('The blue marker is unchanged in this practice case.')",
            "persisted doctor consultation",
        )
        browser.fill(
            'textarea[placeholder^="Write a non-urgent message"]', first, "HTMLTextAreaElement"
        )
        browser.click_button("Send message")
        other.wait(
            f"document.body.innerText.includes({json.dumps(first)})",
            "doctor receives patient message without reload",
        )
        other.fill(
            'textarea[placeholder^="Write a non-urgent message"]', second, "HTMLTextAreaElement"
        )
        other.click_button("Send message")
        browser.wait(
            f"document.body.innerText.includes({json.dumps(second)})",
            "patient receives doctor reply without reload",
        )
        browser.wait(
            "[...document.querySelectorAll('button')].some(button => /Mark \\d+ unread/.test(button.textContent))",
            "unread conversation count",
        )
        browser.evaluate(
            "[...document.querySelectorAll('button')].find(button => /Mark \\d+ unread/.test(button.textContent)).click()"
        )
        browser.wait(
            "![...document.querySelectorAll('button')].some(button => /Mark \\d+ unread/.test(button.textContent))",
            "marked through persisted message cursor",
        )
        other.wait(
            "document.body.innerText.includes('Share report transcription 1')",
            "authorized report share",
        )
        assert other.evaluate("""(() => {
          const original = window.confirm;
          let confirmed = false;
          window.confirm = () => { confirmed = true; return true; };
          try { [...document.querySelectorAll('button')].find(button => button.textContent.trim() === 'Share report transcription 1').click(); }
          finally { window.confirm = original; }
          return confirmed;
        })()""")
        browser.wait(
            "document.body.innerText.includes('Open shared transcription')",
            "unread attachment arrives",
        )
        browser.evaluate(
            "[...document.querySelectorAll('button')].filter(button => button.textContent.trim() === 'Open shared transcription').at(-1).click()"
        )
        browser.wait(
            browser.present('[aria-label="Shared sample report transcription"] li'),
            "authorized transcription contents",
        )
        shot(other, "doctor-case-conversation")
        shot(browser, "patient-case-conversation")

    run_browser(doctor)
    print(
        f"Two separate sessions exchanged persisted notes ({time.monotonic() - sent_at:.1f} s including doctor sign-in).",
        flush=True,
    )


def public(browser):
    view(browser, 1440, 900)
    for path, heading, name in (
        ("/account-type", "Choose your account type", "account-type"),
        ("/sign-in", "Sign in to EzCare", "sign-in"),
        ("/register", "Create your account", "register-patient"),
        ("/register/doctor", "Register as a doctor", "register-doctor"),
    ):
        browser.page(path, heading)
        shot(browser, name)
    view(browser, 390, 844, mobile=True)
    browser.page("/guest", "Personal health dashboard")
    assert browser.evaluate("document.documentElement.scrollWidth <= innerWidth")
    shot(browser, "guest-mobile")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--section",
        choices=("public", "guest", "transfer", "patient", "journey", "all"),
        default="all",
    )
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.section in {"public", "all"}:
        run_browser(public)
    if args.section in {"guest", "all"}:
        run_browser(guest)
    if args.section == "transfer":
        run_browser(transfer)
    if args.section in {"patient", "all"}:
        credentials = json.loads(
            (ROOT / "local-data/test-application/demo-accounts.json").read_bytes()
        )
        run_browser(lambda browser: patient(browser, credentials))
    if args.section in {"journey", "all"}:
        home = ROOT / "local-data/test-application"
        credentials = json.loads((home / "journey-accounts.json").read_bytes())
        case = json.loads((home / "journey-references.json").read_bytes())["case"]
        run_browser(lambda browser: journey(browser, credentials, case))


if __name__ == "__main__":
    main()
