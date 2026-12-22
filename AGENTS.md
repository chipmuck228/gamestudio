# Game Asset Studio — Codex Repository Instructions

> **V0.2 更新 / Web-first:** 必须同时阅读 `docs/architecture/WEB_DEPLOYMENT_ADDENDUM_V0_2.md`。该补充规范优先于 V0.1 中冲突的部署、UI 交付和阶段编号。Phase 00 仍仅设计；Phase 01A 交付真实本地 Web UI/API，Phase 01B 交付真实 Blender/GLB 审核闭环，Phase 07 云端部署，Phase 08 可选 Godot 场景组装。保留七阶段生产流程、人工审核、DSL Candidate 和不可变发布契约。


## Source of truth
- The architecture is **Proposed V0.1** and has not passed user acceptance.
- The Phase 00 specification defines the first task. No implementation is authorized until the user approves Phase 00.
- Treat Sakura Town's asset prompt catalog as a **pilot input**, not a normative Asset DSL standard.
- Where contracts conflict, document the conflict and proposed resolution; do not silently choose.

## Phase 00 allowed
- Design-only Markdown, ADRs, JSON Schemas, synthetic fixtures, schema validators, static contract tests, and reproducible read-only validation reports.
- Commit changes to a dedicated branch and open a PR for human review.

## Phase 00 prohibited
- No UI, application server, production database, Blender modeling, Godot scenes, billable AI provider calls, credential changes, deploy, or automatic publishing.
- Do not use arbitrary AI-generated Blender Python as an execution engine.
- Never report simulated fixtures as tested runtime or engine behavior.

## Architectural invariants
1. Human approval binds immutable content and its digest, not a mutable asset identifier.
2. AI cannot approve, publish or overwrite a human-edited asset.
3. AssetDefinition != AssetInstance != AssetRevision != PublishedAsset.
4. Worker attempts write only to their own directories; a coordinator performs audited publication.
5. Published versions are immutable and have content hashes, lineage and QA records.
6. Worker jobs are durable, retryable and recover from process crashes.
7. Unknown outcomes for paid AI requests require reconciliation before retry.
8. Domain contracts do not depend on Blender, Godot, a specific AI provider or UI framework.
9. Candidate Asset DSL stays experimental until cross-category pilot evidence and human approval.
10. Keep the first version local-first for macOS with Blender CLI and Godot GLB validation later.

## Workflow
Read `docs/phase-00/CODEX_START.md`. Read the full original architecture and Phase 00 specifications already present in the repository, plus the V0.2 addendum, before modifying contracts. If originals are missing, explicitly report this blocker and do not invent an authoritative substitute.
