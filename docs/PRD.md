# EzCare — Product Requirements Document
**Version:** 1.1 draft | **Updated:** 2026-12-07 | **Status:** Approved V0.1 decisions incorporated

## 1. Vision and problem
EzCare is an India-first, open-source, self-hostable agentic healthcare reference implementation. It aims to improve medical literacy, help people navigate care, and demonstrate how clinician-supervised automation could reduce avoidable outpatient workload. Reduced visits are a hypothesis, not a demonstrated outcome. Apparently minor symptoms may be serious.

V1.0 is a fully functional open-source reference implementation. It supports live, read-only hospital and doctor discovery. All clinical execution is sandbox-only. Cases use synthetic records, and approvals, prescriptions, bookings and notifications are simulated and labelled. Clinical deployment remains outside the reference release.

## 2. Users and access
| Actor | Requirements |
|---|---|
| Guest | General educational queries without registration; no persistent clinical profile or personalized treatment. |
| Patient | Supabase Auth with email OTP initially, plus name, DOB, language, consent and an optional progressive health profile. Mobile OTP later if affordable. Aadhaar/ABHA not mandatory. |
| Caregiver | Separate dependent profiles, verified authorization and guardian permissions; revocable access; explicit active profile. |
| Doctor | Email/mobile account, qualifications, specialty, council and registration number, credentials, language, availability and fees; simulated verification in sandbox. Real registry and identity verification required before clinical use. |
| Admin | Review doctor onboarding, suspend accounts, manage policies and audit system operations; no blanket access to clinical records. |

V0.1 covers guest, patient, doctor and admin roles. Caregiver functionality is deferred. Supabase Auth MFA is mandatory for doctor and admin access. Demo identities must never be mistaken for verified real clinicians.

## 3. Functional requirements
| ID | Requirement | Acceptance scenario |
|---|---|---|
| FR-01 | Single accessible React PWA chatbot; backend routes all intents. | User switches from medication question to report to symptom query without selecting agents. |
| FR-02 | Medical literacy: explain medicines, composition, purpose, side effects, precautions and terminology with verified evidence. | Ambiguous brand prompts clarification; answer cites sources and does not invent prescriber intent. |
| FR-03 | Report understanding: PDF/text and scanned report extraction, units, ranges, uncertainty and simple explanations. | Unreadable value is flagged rather than guessed; consent is requested before permanent storage. |
| FR-04 | Adaptive symptom assessment using authorized history, reports, allergies and medication context. | Missing facts prompt questions; red flags and uncertainty route to appropriate escalation. |
| FR-05 | Clinician-facing draft differential, treatment and investigations with evidence and safety checks. | Draft remains inaccessible to patient until authorized; demo outputs visibly non-valid. |
| FR-06 | Hybrid asynchronous review/live consultation workflow. | Doctor can approve, modify, reject, ask questions or require consultation; every transition audited. |
| FR-07 | Automatic doctor matching with patient choice. | Preferred doctor checked first; alternatives ranked by specialty, language, location, fees and confirmed availability when known. |
| FR-08 | Live hospital/doctor discovery using APIs or web search. | Results contain source, retrieval time, location and known contact details; unknown availability explicitly marked. |
| FR-09 | Booking, rescheduling and cancellation with explicit confirmation. | Sandbox adapter returns labelled simulated confirmation; unsupported providers return manual links/contact information. |
| FR-10 | Proactive follow-ups, adherence, side effects and recovery summaries. | Durable scheduled jobs collect updates and escalate deterioration; never change dosage autonomously. |
| FR-11 | Emergency detection across all workflows. | Emergency guidance interrupts ordinary processing, including during model outage; optional caregiver notification is simulated. |
| FR-12 | Consent-based records and family profiles. | Revoking access prevents subsequent retrieval; no cross-profile leakage; temporary reports expire. |
| FR-13 | Patient, doctor and admin portals. | End-to-end synthetic case can be completed through all three interfaces. |
| FR-14 | Configurable language and accessibility. | Keyboard navigation, screen-reader labels, readable text and clear status; English initially, Indian languages phased and evaluated. |

## 4. Scope boundaries
V1 includes textual reports and OCR of scanned documents, not diagnostic interpretation of X-rays, CT/MRI or injury photographs. Voice, additional Indian languages, hospital systems and ABDM integration are phased extensions. Training a foundation model from scratch is a long-term research goal. Guest education is not a substitute for medical consultation. No emergency dispatch or actual prescription issuance is implied.

## 5. Care journeys
- WF-01: identify query → verify medicine/topic → retrieve evidence and permitted context → explain → escalate if concerning.
- WF-02: upload → validate/extract → check values/units → evidence and safety review → explain → ask storage consent.
- WF-03: screen emergencies → collect history and adaptive questions → assess uncertainty → draft for review or referral.
- WF-04: case summary → match doctor → review/modify/reject/request information/live consultation → authorized demo output → monitoring.
- WF-05: specialty/urgency → preferences → live discovery → present options → patient confirmation → sandbox booking or manual handoff.
- WF-06: doctor-defined schedule → check-in → assess changes → continue, review or escalate; patient notification preferences respected.
- WF-07: continuous safety screening → interrupt on red flags → immediate guidance (India 112 where appropriate) → optional authorized contact notification; never claim dispatch without confirmation.

## 6. Nonfunctional requirements and success
Reproducible local installation, independently replaceable model and retrieval adapters, least-privilege access, auditability, accessible UI, safe degradation, durable jobs and clear source provenance. Use synthetic patient data throughout development. Permanent medical record storage requires explicit consent. The development budget target is INR 0. Paid services and automatic paid fallbacks require explicit approval. Measure workflow completion, retrieval grounding, clinical safety failures, tool correctness, latency, token usage, accessibility and reproducibility. Numerical targets require baseline measurements and clinician input; critical authorization failures block release regardless of aggregate score.

## 7. Release boundaries and open decisions
V1 ships source, installation instructions, synthetic scenarios, evaluation results and model artifacts where licensing permits. A clinical deployment requires independent clinical validation, verified doctors, privacy/security assessment, operational coverage, and review of applicable Indian telemedicine, data protection and medical-device requirements. It is not enabled by a simple flag. Open: model variant, datasets/licenses, provider terms/quotas, clinical evaluation partners, language priorities, retention durations and exact release thresholds.
