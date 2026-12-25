# EzCare local application setup

Run the app on loopback with Docker Desktop in Linux container mode, the Core Python environment, and the installed frontend dependencies. The database task uses pinned, cached images. It performs additive, checksum-checked migrations and retains named volumes, identities and records. Run each command in its own PowerShell terminal from the indicated directory.

### 1. Database and Supabase Auth

From Core, initialize once. Repeat after a schema or SMTP configuration change.

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment clean
```

The optional `--census-only` flag checks row counts without applying migrations. No database initialization runs during backend or frontend startup.

### 2. Backend

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8000 --no-access-log
```

The factory defaults to `clean`. API settings are read from the Core `.env` and process environment. Select the isolated test profile by setting `$env:EZCARE_LOCAL_ENVIRONMENT = 'test'` in its backend terminal. Use one profile at a time on the default ports.

### 3. Frontend

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core\frontend'
npm.cmd run dev
```

Open **http://127.0.0.1:5173**. For a combined launch after database setup, run `& '.\.venv\Scripts\python.exe' scripts/run_application.py --frontend` from Core.

## Brevo setup at INR 0

1. Use a Brevo Free account for transactional SMTP. Verify a sender email you control in Brevo and follow its sender-domain authentication instructions where applicable. Use a domain you already control if domain authentication is required. [Brevo transactional SMTP](https://help.brevo.com/hc/en-us/articles/7924908994450-Send-transactional-emails-using-Brevo-SMTP) · [Brevo Free limits](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan)
2. In Brevo, open **SMTP & API** and the **SMTP** tab. Copy the **SMTP login**, generate an **SMTP key**, and record the **verified From address**. The key is the SMTP password. Keep it local and out of chat, Git and any `VITE_*` setting. [Brevo SMTP keys](https://help.brevo.com/hc/en-us/articles/7959631848850-Create-and-manage-your-SMTP-keys)
3. Edit the ignored Core `.env.smtp.local` file. If it is missing, copy the `EZCARE_SMTP_*` lines from `.env.example` into a new file with that name.

```dotenv
EZCARE_SMTP_ENABLED=true
EZCARE_SMTP_HOST=smtp-relay.brevo.com
EZCARE_SMTP_PORT=465
EZCARE_SMTP_USERNAME=<Brevo SMTP login>
EZCARE_SMTP_PASSWORD=<Brevo SMTP key>
EZCARE_SMTP_FROM_EMAIL=<Brevo verified sender email>
EZCARE_SMTP_FROM_NAME=EzCare
```

4. Rerun the clean database/Auth setup, then restart Uvicorn. Auth uses implicit TLS on 465 and capped email sends. Only the clean Auth container gets SMTP egress when enabled. The PostgreSQL, PostgREST and template services retain private connectivity. The product status says email verification is unavailable while SMTP is disabled. [Brevo SMTP ports](https://help.brevo.com/hc/en-us/articles/10905415650322-Which-SMTP-port-should-I-use-Port-587-465-or-2525) · [Supabase custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp)
5. Register with an inbox you control. Verify that the message arrives from the configured sender, then complete the flow with the latest six-digit code. This is the acceptance check for genuine Brevo delivery. No mailbox delivery was verified in the implementation run.

Registration starts a Supabase signup. A valid email code is required to open an account session. Sign-in, resend and recovery use the same passwordless mechanism. Sign-in and recovery do not create an identity. The UI acknowledges an eligible request without confirming that an account exists or a message arrived. Browser reload can restore an active session through its HttpOnly cookie. Session expiry or backend restart requires another sign-in.

## Doctor and administrator approval

A doctor applicant verifies email and enrolls a TOTP authenticator. Application role approval requires the existing named operator and separate signed-proof verifier. Review the applicant and collect the short-lived approval proof privately. From Core, in a dedicated operator terminal, run the following and paste the proof only at the hidden terminal prompt.

```powershell
$env:EZCARE_LOCAL_ENVIRONMENT = 'clean'
& '.\.venv\Scripts\python.exe' scripts/operate_phase_e.py doctor
```

The same reviewed path can provision an administrator when the owner explicitly selects the `admin` role. After approval, the applicant signs in again with email and TOTP. Administrative account operations require an approved administrator and current MFA. If a staff authenticator is lost, the application requires administrator-assisted recovery. The doctor dashboard displays application-role status. Actual medical credential verification and registry integration remain unavailable, and application approval does not certify a medical license.

## Test and historical environments

| Profile | Storage | Email |
| --- | --- | --- |
| `clean` | Existing dedicated `ezcare-clean-*` stores | Configured TLS SMTP, disabled by default |
| `test` | Separate `ezcare-test-*` stores | Internal Mailpit for `.test` addresses |
| `development` | Preserved `ezcare-e-*` and historical clinical store | Product SMTP unavailable |

To run isolated Auth/SQL checks, prepare the test profile and run the existing verification script from Core.

```powershell
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment test
& '.\.venv\Scripts\python.exe' scripts/verify_clean_application.py
```

For interactive test mail, start the optional launcher with `--environment test --frontend`. Only that profile hosts the test inbox at `http://127.0.0.1:55524`. Test fixtures and the historical clinical workflows belong to their explicit local environments. The clean backend does not register the clinical fixture endpoints or run their scheduling worker.

## Available functionality and release limits

The application provides persistent account settings, family profile creation and switching, consent and opt-in conversation history using the existing database services. Use the active profile's storage consent under Family profiles before enabling saved conversations in Chat. Doctor and patient navigation reports unavailable areas explicitly. Medical records, report uploads, medical answers, doctor verification, assignments, clinical approvals, prescriptions, consultations, booking and reminders remain unavailable in the clean application.

Gateway, retrieval and OCR code remain separate. The clean launcher provides no model, corpus, OCR or clinical execution authorization. Do not enter real patient information. Loopback HTTP, the local Docker transport and the existing security approval requirements make this a local application deployment.

See [Core status](../STATUS.md) for verification completed on this worktree and the remaining SMTP and Docker checks.
