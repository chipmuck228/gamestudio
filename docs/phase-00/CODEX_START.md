# Phase 00 — Codex Startup Brief

> Status: **design baseline preparation only**. This document is a concise kickoff, **not a replacement** for the original full specifications.

## Objective
Establish reviewable, testable domain contracts and design artifacts for a local-first Game Asset Studio pipeline, with human approval at every major gate. Deliver a Phase 00 PR. Do **not** implement the application or invoke Blender, Godot or paid model APIs.

## Seven-stage production pipeline
1. Art direction and approved StyleProfile
2. Scene reference generation and approval
3. Asset identification, classification, de-duplication and approved AssetSpec
4. Per-asset reference views and ModelPlan/Asset DSL candidate
5. Blender Builder/Worker build with isolated attempt directories
6. Automated technical/visual QA followed by explicit human review
7. Atomic-ish, recoverable versioned publication into the asset library

Godot GLB validation and scene assembly remain an adapter and later extension rather than a replacement of the seven-stage flow.

## Required domain distinctions
Project; StyleProfile; SceneReference; AssetDefinition; AssetInstance; AssetSpec; ReferenceSet; ModelPlan; BuildJob; BuildAttempt; ReviewDecision; AssetRevision; PublishedAsset; SceneLayout; ArtifactManifest; provenance/lineage.

## Architecture baseline
React + TypeScript/Three.js (future UI), FastAPI/Pydantic (future application), SQLite and local filesystem, durable orchestration, AI Provider adapters, Blender CLI as production Worker, optional interactive Blender MCP, registration-based Builders. Godot via self-contained GLB and explicit importer contract. No app scaffolding in Phase 00.

## Required Phase 00 deliverables
- Status-marked ADR proposals with alternatives, trade-offs, migration/rollback conditions.
- Versioned candidate JSON Schemas: domain objects, commands/events, Worker I/O and published artifact manifest.
- Synthetic positive and negative fixtures for every critical schema.
- State transition matrix and approvals/invalidations policy.
- Dependency graph and immutable digest/lineage rules.
- SQLite task lease, fencing, idempotency, crash recovery and paid-request UNKNOWN handling design.
- Immutable artifact publication protocol with interrupted-write recovery.
- Blender coordinate/units/export convention and Godot interoperability acceptance contract.
- Path traversal prevention, untrusted code constraints, secrets policy, provenance/licensing policy.
- Explicit schema tests, documented commands, test evidence, residual risks and review checklist.

## Acceptance gates
- Every approval references the exact immutable revision + content digest.
- Editing a dependency invalidates only affected descendants; nothing is silently published.
- Replays do not duplicate publication or chargeable requests without explicit reconciliation.
- Workspace crashes cannot leave a half-published artifact referenced as complete.
- Positive fixtures validate; negative fixtures fail for meaningful reasons.
- The builder DSL is labeled Candidate only.
- No Blender/Godot tests are claimed run until actual integration work begins.

## Codex first task
Read the full documents provided by the owner, inventory the target repository, produce a gap analysis and contract plan, and deliver a documentation/schema/tests-only draft PR. Do not proceed to Phase 01 without explicit approval.

## Important
The repository's design-source transfer bundle must be extracted into `docs/architecture/GAME_ASSET_STUDIO_ARCHITECTURE_V0.md`, `docs/phase-00/GAME_ASSET_STUDIO_PHASE_00_CODEX_SPEC.md`, and `examples/sakura-town/Sakura_Town_Asset_Extraction_Prompts.md`. Do not treat this short brief as the complete specification.
