# EzCare Project Constitution
**Version:** 1.1.0 | **Ratified:** 2026-12-07

## I. Clinical authority and safety (NON-NEGOTIABLE)
AI assists; qualified clinicians retain clinical authority. No personalized treatment or prescription is released without backend-verified approval of the exact version. V1 approvals and prescriptions are simulated and visibly non-valid. Emergency guidance is never delayed for approval. Uncertainty must be surfaced and escalated conservatively. No model, prompt or agent can override safety or authorization rules.

## II. Sandbox-only clinical execution and truthful operation
V1.0 is a fully functional open-source reference implementation with strictly sandbox-only clinical execution. Use synthetic patient data throughout development and in the reference release. Simulated approvals, prescriptions, bookings and notifications are visibly labelled. Live hospital and doctor discovery is read-only and clearly sourced. Claims of completion require confirmation and must identify simulations. Clinical deployment requires independent governance and validation.

## III. Privacy, consent and least privilege
Collect minimum necessary data. Permanent clinical records require explicit consent and appropriate verification; temporary uploads expire. Caregiver access is scoped and revocable. Keep clinical facts separate from AI inferences and nonclinical preferences. Enforce patient isolation at API, database, retrieval and tool layers. No real patient data in public demos, Git, training or unapproved providers. Redact logs and protect secrets. Doctor/admin MFA required.

## IV. Evidence and transparency
Medical claims must be grounded in verified, traceable sources when appropriate. Track provenance, freshness, jurisdiction and license. Never invent drug identity, report values, evidence or availability. Distinguish educational information, AI drafts and authorized clinician outputs. Treat external content as untrusted. Do not imply fine-tuning or benchmark scores establish clinical safety.

## V. Modular, reusable architecture
Maintain three independent repositories and explicit versioned contracts. Gateway core is domain-neutral; medical policies are plugins owned by EzCare. Agents access models through the gateway and actions through authorized tools. Prefer deterministic workflows for safety-critical transitions; bounded agent autonomy elsewhere. Model and retrieval providers are interchangeable subject to regression evaluation. Avoid unnecessary microservices.

## VI. Open source, reproducibility and cost discipline
Publish source, documentation, training/evaluation pipelines and permitted artifacts. Check dependency, dataset and model license compatibility before adoption. Pin dependencies, record model/policy versions and provide reproducible local setup. Target INR 0 development. Paid services and automatic paid fallbacks require explicit approval. No free-tier assumption may justify unsafe or unreliable clinical deployment.

## VII. Accessibility and user control
One simple PWA chatbot; routing stays in backend. Design for mobile, desktop, elderly users and disabilities. Use clear language and accessible controls. Patient chooses doctor and confirms actions. Emergency contacts are opt-in. Guests can access general education; personalized records require authentication and consent. Language support must be evaluated rather than merely advertised.

## VIII. Spec-driven engineering and quality gates
Every feature follows specify, plan, implement, verify and commit. Codex follows AGENTS.md, uses PLAN.md for the current milestone, and updates STATUS.md after verification. Human review is required for architectural or safety changes. Define acceptance criteria and risk tests before release. Maintain unit, contract, integration, end-to-end, security and clinical scenario tests. Critical safety/authorization failures block release regardless of aggregate scores. Model replacement requires evaluation and documented approval. Record limitations and unresolved risks in release notes.

## Governance
This constitution takes precedence over feature plans and implementation shortcuts. Proposed amendments require written rationale, impact assessment, updated tests/specs and project-owner approval; clinical safety changes additionally require appropriate clinical review before any clinical deployment. Use semantic versioning for constitution amendments (major for incompatible principles, minor for new principles, patch for clarifications). Review compliance at every milestone and document exceptions; no exception may bypass non-negotiable safety or privacy requirements.

## Initial adoption checklist
- Reference a pinned canonical constitution from each repository's AGENTS.md.
- Keep PRD, SDD and roadmap canonical in the application repository; link from gateway/model repositories.
- Record architecture decisions and unresolved items; review license selection, provider terms, retention and clinical evaluation before implementation of affected features.
