# Clean local application

Use the clean profile for a product preview with empty storage, and the test
profile for registration and workflow checks. Both use the same application and
genuine local Auth. The development profile retains the earlier fictional
journeys and their records in the original volumes.

| Profile | Auth and storage | Local OTP inbox |
| --- | --- | --- |
| `clean` | New `ezcare-clean-*` containers, named volumes and credentials | `127.0.0.1:55424` |
| `test` | Separate `ezcare-test-*` containers, named volumes and credentials | `127.0.0.1:55524` |
| `development` | Existing `ezcare-e-*` Auth and `ezcare-clinical-memory-v032` | `127.0.0.1:55324` |

Start Docker Desktop in Linux mode. From Core, use the existing Python 3.13
environment, pinned cached images and installed frontend dependencies:

```powershell
.venv\Scripts\python.exe scripts/prepare_application.py --environment clean
.venv\Scripts\python.exe scripts/run_application.py --environment clean --frontend
```

Open `http://127.0.0.1:5173`. Use one frontend/API launch at a time because the
profiles share the loopback app ports. `prepare_application.py` adds the same
receipt-pinned schema to the selected profile and prints counts. Repeat with
`--census-only` to inspect without applying migrations. Existing rows are retained.
The initial clean count was zero across Auth users, accounts, profiles, chat
archives, medical facts, cases, drafts, appointments, plans and notifications.

For the separate synthetic verification environment:

```powershell
.venv\Scripts\python.exe scripts/prepare_application.py --environment test
.venv\Scripts\python.exe scripts/verify_clean_application.py
.venv\Scripts\python.exe scripts/run_application.py --environment test --frontend
```

The verification command uses only the test inbox for its patient and doctor
accounts. It checks the clean census before and after. Patient email OTP and
explicit consent enable account and conversation functions. Doctor registration
verifies email and an authenticator before the owner can provision the role. For
manual provisioning, run the existing `operate_phase_e.py doctor` or `admin`
with `EZCARE_LOCAL_ENVIRONMENT` set to the same profile in the operator terminal.
Supply the short-lived proof at the hidden prompt and sign in again to establish
the new role. Doctor profile verification stays simulated and admin-controlled.

The test-profile verification passed patient and doctor registration, archive save
and read, doctor denial, an empty case queue and emergency interruption. The clean
census remained zero afterward. Headless Edge checked the public landing page on
desktop and mobile and verified the doctor registration entry. The full browser
run was blocked by an unresponsive Docker engine after the API verification.

The preview keeps account help, opt-in history, consent and role workspaces.
Clinical answering, report uploads, fictional listings and draft generation are
currently unavailable in this profile. The medical corpus stays in its separate
existing local storage. The startup command does not authorize retrieval or a
provider call. All use remains limited to fictional data and local research.

To use the preserved Phase E/F workflows, launch with `--environment development`
and follow the existing setup and access rules. Existing volumes, identities,
migrations, evidence, indexes and execution receipts stay in their original locations.
