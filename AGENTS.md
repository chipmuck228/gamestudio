# Game Asset Studio — Codex Repository Instructions

> **V0.3 当前实施规范（2026-12-23）：** 必须先阅读 `docs/architecture/PERSONAL_PROJECT_PIPELINE_V0_3.md` 与 `docs/phases/PHASE_03_04_CODEX_START.md`。个人工作台，项目中心化、按风格/参考图恢复进度、逐资产串行生产。用户授权必要的 02B.Project 调整后连续实施 Phase 03A/03B/04 MVP，保留 PR 审核门、禁止未经授权的付费请求及合并 main。V0.3 优先覆盖冲突的范围、选择语义和交付顺序。

> **V0.2 更新 / Web-first:** 必须同时阅读 `docs/architecture/WEB_DEPLOYMENT_ADDENDUM_V0_2.md`。该补充规范优先于 V0.1 中冲突的部署、UI 交付和阶段编号。Phase 00 仍仅设计；Phase 01A 交付真实本地 Web UI/API，Phase 01B 交付真实 Blender/GLB 审核闭环，Phase 07 云端部署，Phase 08 可选 Godot 场景组装。保留七阶段生产流程、人工审核、DSL Candidate 和不可变发布契约。


## Source of truth
- V0.1 and Phase 00 are historical design baselines; V0.2 governs Web deployment and V0.3 governs current personal production scope and selection semantics. Phase 00–02A were implemented and accepted separately; Phase 02B remains a draft under review. Do not treat Phase 00 restrictions as a ban on the user-authorized current implementation.
- Read the current implementation brief before changing runtime code. Unapproved future phases remain out of scope.
- Treat Sakura Town's asset prompt catalog as a **pilot input**, not a normative Asset DSL standard.
- Where contracts conflict, document the conflict and proposed resolution; do not silently choose.

## Phase 00 allowed (historical scope)
- Design-only Markdown, ADRs, JSON Schemas, synthetic fixtures, schema validators, static contract tests, and reproducible read-only validation reports.
- Commit changes to a dedicated branch and open a PR for human review.

## Phase 00 prohibited (historical scope)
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
10. Keep the first version local-first for macOS with Blender CLI and real Godot GLB validation.
11. Preserve GAS-023…027 in V0.3: project ownership, scoped selection recovery and sequential real asset production.

## Workflow
Read the current V0.3 specification and implementation brief first, then `docs/phase-00/CODEX_START.md` for historical contract context. Read the full original architecture and Phase 00 specifications already present in the repository, plus the V0.2 addendum, before modifying contracts. If originals are missing, explicitly report this blocker and do not invent an authoritative substitute.
