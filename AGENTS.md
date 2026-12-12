# EzCare core instructions

- Own the application and clinical policy. Use the modular monolith from the [SDD](docs/SDD.md) for the API, PWA, orchestration, storage and workers. Keep deterministic authorization, approval, emergency fallback, scheduling and action execution in the application.
- Access models through the sibling gateway's versioned contract. Register healthcare policies from this repo. Limit agents to authorized tools and keep read-only discovery isolated from sandbox action adapters.
- Enforce actor, role, active profile and consent in the API, data layer, retrieval and tool executor. Prevent draft exposure through streaming and keep sensitive records out of PWA caches. Use synthetic fixtures and visibly label simulated approvals, prescriptions, bookings and notifications.
- Use the [PRD](docs/PRD.md), [SDD](docs/SDD.md), [Roadmap](docs/ROADMAP.md) and [Constitution](docs/CONSTITUTION.md) as the canonical sources. The constitutional reference is v1.1.0, ratified 2026-12-07 and pinned by checksum in [workspace instructions](../AGENTS.md).
- Check [PLAN.md](PLAN.md) before work and record verification and unresolved decisions in [STATUS.md](STATUS.md). Implementation requires owner approval.
- Operate the B2 knowledge pilot through its isolated, socket-only local CLI and the pinned 200-document cohort. Keep the knowledge schema outside the request-serving API. Full-corpus indexing and application retrieval require separate owner approval. [Pilot runbook](docs/knowledge/KNOWLEDGE_PILOT_RESULTS.md)
