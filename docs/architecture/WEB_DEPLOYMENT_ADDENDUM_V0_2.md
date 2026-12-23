# Game Asset Studio — Web-first deployment architecture V0.2

> **V0.3 precedence:** [Personal project pipeline](PERSONAL_PROJECT_PIPELINE_V0_3.md) defines the current single-operator, serial-production scope, project selection and phased delivery. Deployment and safety contracts here remain valid; multi-user/cloud/remote worker features are deferred. The roadmap below is the historical V0.2 plan; V0.3 §6 explicitly brings the minimum review and publication into Phase 04 MVP.

Status: user-confirmed product direction; technical design proposed for Phase 00 review. This addendum supersedes conflicting deployment, UI delivery and phase numbering in V0.1, not its domain, approval, DSL or publication contracts.

## Product and architecture
A browser-operated web application, runnable on macOS and deployable on a Linux cloud host from the same codebase. Seven production stages remain unchanged. React/TypeScript/Three.js UI, FastAPI application API, durable SQLite scheduler and separate Blender CLI worker. UI calls application commands; never writes DB or invokes arbitrary scripts. Core domain and contracts remain platform-neutral. Blender MCP is optional interactive editing, not required for batch production.

## Deployment profiles
- Local: bind 127.0.0.1:8766 by default, configurable; native Blender, local data root, single active coordinator. Same-origin UI/API, CSRF and upload controls even locally.
- Cloud single-host: Docker Compose on Linux, reverse proxy TLS, authenticated single operator and project-level authorization (future profile; multi-user management out of scope), persistent local disk, separate worker process/container, resource quotas, health checks, restart policy and backup/restore. SQLite only on local durable filesystem, never shared network volume; one active coordinator. No public exposure of raw worker or database ports.
- Hybrid future: outbound authenticated worker polling, no inbound connection to Mac required. Worker capability registration, leased jobs, fencing tokens, heartbeats, cancellation, artifact transfer by hash and scoped credentials. Not required in Phase 01.
- Storage port: immutable artifact put/get/stat/hash, staged upload and publish/recovery semantics. Local filesystem first; object storage adapter later, with conditional writes and manifest commit, not assumed POSIX rename. PostgreSQL optional later, not required initially.

## Repository and operational interfaces
apps/web, apps/api, packages/domain, packages/contracts, packages/pipeline, packages/providers, packages/storage, packages/asset_dsl, workers/blender, deploy/local, deploy/docker, scripts, tests, docs, examples. Data and secrets excluded from Git. Phase 00 defines only contracts and directory plan.
Phase 01A implements scripts/setup.sh, start.sh, stop.sh, status.sh, configurable port and data root, .env.example, /health and /ready. Start/stop idempotent, PID ownership verified, no killing unrelated processes. Cloud deployment target: docker compose up -d --build; actual production deployment gated by Phase 07. Configuration includes deployment mode, DB/store, Blender path, serial production limits, timeouts, provider credentials server-side only. No automatic paid calls or software upgrades.

## UI and API contracts
Project navigation; style editor; scene gallery; extraction with bbox; asset detail and reference views; model plan editor; build queue; review inbox; published library; settings. Image/model-focused workspace, not generic dashboard. Three.js loads actual GLB via authorized artifact endpoint; orbit/zoom, orthographic views, wireframe, bounds, triangle count and revision/hash. Show unavailable capabilities honestly. All mutations via validated domain commands with authorization, idempotency key and expected revision; stale edits return conflict. Job progress via polling initially, SSE optional; reconnect/reload recovers server truth. Add candidate endpoints for project list/create, job list/detail, artifact metadata/content, capability/health/readiness; remote worker claim/heartbeat/result/cancel contracts designed now but implemented later. No arbitrary filesystem path or client-supplied actor identity. Keep existing command envelopes; Phase 00 must reconcile names against appendices, not silently fork schemas.

## Invariants (additional)
ARCH-017 Web First: core workflow operable through UI.
ARCH-018 Deployment Neutral: same domain for Mac/Linux.
ARCH-019 Worker Isolation: no Blender execution inside HTTP request process; per-attempt isolated output.
ARCH-020 Storage Abstraction: artifact IDs/hashes not host paths in domain.
ARCH-021 Incremental UI Delivery: every implementation phase includes real browser acceptance; no fake success.
ARCH-022 Production Security: authenticated/authorized cloud mode, TLS, secret redaction, quotas, upload/path safety, restricted worker execution. Fail closed for unsafe public config.

## Revised implementation roadmap (replaces old phase table)
| Phase | Deliverable and exit gate |
|---|---|
| 00 | Design only: reconcile V0.1 and this addendum, ADRs, schemas, deployment/worker/API contracts, UI acceptance matrix, synthetic positive/negative fixtures. Human approval before implementation. |
| 01A | Running local Web UI/API, real project CRUD and persistence, navigation, local startup scripts, health/readiness, restart recovery, capability status. Browser smoke and API tests; no fabricated assets. |
| 01B | Real vending machine P05 build via registered Blender builder and durable queue; actual GLB browser preview, technical QA, human approval/rejection, immutable publish, restart/retry, manual edit protection; real Godot import smoke if installed, otherwise explicit blocker. |
| 02 | Style and scene generation/upload, editing, approval and version history in UI. Paid calls only with explicit authorization. |
| 03 | Extraction, deduplication, bbox, spec and multi-view editing/review in UI. |
| 04 | Candidate DSL and Builder expansion across props/buildings/vegetation; real previews and unsupported-op rejection. |
| 05 | Full technical/visual QA, manual Blender revision import and review, no overwrite. |
| 06 | Batch queue, recovery, search, reuse, export and immutable library; backup/restore. |
| 07 | Secure single-host Linux cloud deployment; actual Compose smoke, TLS/auth/access isolation, restart and backup restore. Remote worker optional separate acceptance; never claim hybrid support without evidence. |
| 08 | Optional Godot scene assembly and pinned published asset instances. |

Every implementation PR includes exact startup commands, browser URL, operation path, automated test results, manual acceptance steps, screenshots or other real evidence, and explicit untested items. Phase 00 remains design-only; no UI/server scaffolding, actual Blender/Godot builds, paid calls or deployment.

## Phase 00 additional acceptance
Document local/cloud/hybrid topology, trust boundaries, deployment config and fail-closed validation, storage capability differences, worker lease and artifact transfer contract, API/UI route mapping, health vs readiness semantics, local lifecycle scripts contract, and Phase 01A/01B separate acceptance. Add synthetic fixtures for unauthorized artifact access, stale revisions, unsafe cloud config, late worker result and invalid storage paths. Preserve all V0.1 invariants and schemas unless a reviewed ADR explicitly revises them.
