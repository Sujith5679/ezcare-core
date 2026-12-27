# EzCare local application setup

The clean application runs on loopback and uses the existing Supabase Auth and PostgreSQL stores. Start Docker Desktop in Linux container mode. Use the Core Python environment and installed frontend dependencies.

## Start the three services

### Database and Supabase Auth

Run this additive setup from Core once and again after upgrading an existing installation. It retains named volumes, accounts and records. The `--census-only` flag checks row counts without applying migrations.

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment clean
```

### API

In a separate terminal from Core, run Uvicorn. This command does not migrate the database.

```powershell
$env:EZCARE_LOCAL_ENVIRONMENT = 'clean'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8000 --no-access-log
```

The clean application defaults to `password`. The extra environment assignment makes the command safe to reuse in a terminal previously set to email-code mode. Optional API settings come from the ignored Core `.env`; `.env.example` lists the defaults.

### Frontend

From Core in another terminal, start Vite. Open **http://127.0.0.1:5173**.

```powershell
Set-Location frontend
npm.cmd run dev
```

After database setup, `& '.\.venv\Scripts\python.exe' scripts/run_application.py --frontend` optionally starts the API and frontend together.

If registration returns HTTP 503, check that Docker Desktop's Linux engine is running and that the existing clean services have started.

```powershell
docker --context desktop-linux ps --filter 'name=ezcare-clean-'
```

Look for `ezcare-clean-db`, `ezcare-clean-auth`, `ezcare-clean-rest` and `ezcare-clean-clinical`. If any are missing after Docker starts, rerun the database setup above. This retains the existing volumes. Once Docker is ready, keep Uvicorn running and retry.

## Register and sign in

Use an email address as the sign-in ID and choose a password with at least 12 characters and no more than 72 UTF-8 bytes. Supabase hashes passwords and checks the current password before updating it. Change it under **Account security**. Email-based password reset is unavailable in password mode.

Automatic confirmation is a local Supabase setting. It allows a new password account to sign in immediately and provides no evidence that the registrant owns the address. EzCare never uses the address to link profiles or grant roles. Browser reload restores a live session through its HttpOnly cookie. Expiry and backend restart require another sign-in. [Pinned Supabase signup implementation](https://github.com/supabase/auth/blob/v2.199.0/internal/api/signup.go) · [Pinned password update implementation](https://github.com/supabase/auth/blob/v2.199.0/internal/api/user.go)

### Existing email-code accounts

Existing accounts and records stay attached to their original Supabase user IDs. Creating an account again with the same address cannot claim an old identity. The password application offers no conversion or password reset for a passwordless account. To access an existing passwordless account, the owner can restore the dedicated verified-email flow below when a transactional provider is available. Any future password enrollment for that identity needs a separately reviewed ownership-verification flow.

### Doctor and administrator approval

A doctor registers with a password, verifies an authenticator and submits their legal name, registration number, issuing council, optional NMR ID, registration year, qualifications, specialization, experience and affiliation. Reviewers use the **Doctor credential review** panel in the administrator workspace.

No permitted, documented public credential API was identified. Open the official sources manually and comply with their access rules. The IMR states that it is being updated. A missing entry or a listing with no current status is insufficient for approval. [NMR search](https://nmr.nmc.org.in/search-doctor) · [Indian Medical Register](https://nmc.org.in/information-desk/indian-medical-register)

1. Start the application review. Check the exact registration number and issuing council, and compare the registry name and available qualifications. Investigate a duplicate claim before proceeding.
2. Require explicit evidence of active registration. Record the official source, lookup reference, observed fields and decision reason. Use **Unable to verify** when the registry or status cannot be confirmed. Use **Suspended** for a confirmed suspension or local hold.
3. Confirm identity independently in person or through a separately contacted institution. Record an internal reference for that check. Keep government ID numbers, scans and private contact information outside EzCare. Registry information and the sign-in email cannot establish applicant identity.
4. Once an administrator records **Verified**, ask the applicant to sign in again, complete MFA and provide the short-lived approval proof privately. The owner grants the application role using the existing signed operator path.

```powershell
$env:EZCARE_LOCAL_ENVIRONMENT = 'clean'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' scripts/operate_phase_e.py doctor
```

For first-time administrator setup only, launch Vite with `$env:VITE_ENABLE_LOCAL_ADMIN_BOOTSTRAP='1'` in its terminal. Use the separate owner-only `admin` command and the **Owner-only administrator setup** proof from that registration flow. Keep the proof private. Close that frontend session and remove the environment option before ordinary startup. After role approval, the applicant signs in again with MFA. Verified credentials are due for review after 365 days. An expired or suspended review prevents current doctor access. The administrator can start a recheck and submit new evidence. Clinical use stays disabled for clean accounts.

## Persistent demo accounts

Run the following from Core. Use the demo passwords and doctor TOTP setup key only in a private, interactive terminal and only with the test profile. The setup command creates or reuses the two named local identities. `--case` also confirms a fictional shared case for the walkthrough.

```powershell
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment test
# Generate the allowed report fixtures if local-data/document-fixtures is absent.
# & '.\.venv\Scripts\python.exe' scripts/generate_document_fixtures.py
& '.\.venv\Scripts\python.exe' scripts/setup_demo_accounts.py --case --show-private
```

- `patient@ezcare.test` opens the Demo Patient workspace.
- `doctor@ezcare.test` opens the fictional Demo Doctor workspace. Add the displayed setup key to an authenticator using time-based six-digit codes.

Start the test API in a new terminal from Core.

```powershell
$env:EZCARE_LOCAL_ENVIRONMENT = 'test'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8001 --no-access-log
```

Start the same frontend in a different terminal from Core. The Vite flag allows the test server to coexist with the normal frontend.

```powershell
Set-Location frontend
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8001'
npm.cmd run dev -- --port 5174 --bypass-lock
```

Open **http://127.0.0.1:5174** if running both environments concurrently. For
one local application URL, stop the clean API and use port **8000** with
`EZCARE_LOCAL_ENVIRONMENT=test`. Use the standard frontend command and open
**http://127.0.0.1:5173**. Both accounts use that same sign-in page. Use
separate browser contexts when exploring both roles at once.

For a temporary password-only walkthrough, set `$env:EZCARE_TEST_DOCTOR_SKIP_CODE = '1'` in the **test API** terminal before starting Uvicorn. On port 5174, the server uses the existing demo authenticator after the correct Demo Doctor password. Supabase still checks the factor. This option affects only that pre-provisioned fictional account and ends when the test API restarts without the variable. Remove it with `Remove-Item Env:EZCARE_TEST_DOCTOR_SKIP_CODE` before restarting to require manual codes again.

1. As patient, open **Family profiles**, select your own profile and permit storage. In **Chat**, ask “What is drug absorption?” when the knowledge index is prepared, enable conversation history, or ask about the fictional medication `DEMO-Luma`. Open **Reports and prescriptions** to use the generated sample files. Image OCR needs the existing local OCR dependencies.
2. Open the offered case in **Overview**, choose **Demo Doctor** and confirm sharing. After a fresh login or API restart, the doctor opens the retained intake in **Chat** and the patient reconfirms the exact assignment in **Overview**. The case can expire and be regenerated with the setup command.
3. As doctor, open the assigned synthetic case. Review evidence and uncertainty, modify or reject the draft, or request clarification. Simulated approval remains bound to the exact revision. The patient can reply in their workspace or enter the consultation when offered.
4. Explore fictional appointment availability and the monitoring tools. Follow-ups and alerts require a valid simulated care target and consent. Every clinical action is simulated. The demo doctor has no NMC verification.

## Local knowledge and inference

The API opens the verified active generation when present. It starts normally
when that resource is missing or invalid. Use the independent preparation
command in the [product integration runbook](PRODUCT_INTEGRATION.md). Genuine
Groq requests require a current bounded authorization and a free-only account.
The existing ignored Gateway `.env` supplies `GROQ_API_KEY`, or the backend can
read that variable from its process environment.

## Optional email-code mode

The isolated `test` profile continues to use internal Mailpit with `.test` accounts. The clean profile only loads SMTP settings when the owner explicitly selects `EZCARE_LOCAL_AUTH_MODE=otp` for both database preparation and the backend. Stop the backend before switching modes. Leave the test and development stores separate.

To reactivate verified email access, supply a verified sender address, SMTP login and SMTP key in ignored `.env.smtp.local`, following the sample names in `.env.example`. Enable SMTP only for that explicit mode, rerun preparation and restart Uvicorn with the matching mode. The local app has no automatic fallback between methods. [Brevo transactional SMTP](https://help.brevo.com/hc/en-us/articles/7924908994450-Send-transactional-emails-using-Brevo-SMTP)

## Focused browser check

With the test backend and frontend running, check the two existing demo accounts from Core. It uses their stored credentials in memory and leaves the clean database untouched.

```powershell
& '.\.venv\Scripts\python.exe' scripts/verify_demo_browser.py
```

Run `scripts/verify_credential_review.py` to exercise manual-review transitions and audit history in a rolled-back test transaction. This uses fictional source observations and a genuine test MFA session. See [Core status](../STATUS.md) for completed checks. Keep real patient information out of EzCare.
