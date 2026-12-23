# Game Asset Studio — Phase 00 Codex 实施规范

> 历史 Phase 00 契约规范，保留原任务边界。当前范围及优先级参见 [V0.3](../architecture/PERSONAL_PROJECT_PIPELINE_V0_3.md)，当前实施入口为 [Phase 03/04 Codex 任务](../phases/PHASE_03_04_CODEX_START.md)。

> **V0.2 更新 / Web-first:** 必须同时阅读 `docs/architecture/WEB_DEPLOYMENT_ADDENDUM_V0_2.md`。该补充规范优先于 V0.1 中冲突的部署、UI 交付和阶段编号。Phase 00 仍仅设计；Phase 01A 交付真实本地 Web UI/API，Phase 01B 交付真实 Blender/GLB 审核闭环，Phase 07 云端部署，Phase 08 可选 Godot 场景组装。保留七阶段生产流程、人工审核、DSL Candidate 和不可变发布契约。


**版本：** V0.1 / Proposed · **日期：** 2026-12-22  
**配套基线：** `GAME_ASSET_STUDIO_ARCHITECTURE_V0.md`（包括附录 A/B/C/D）  
**任务性质：** Design-only。先确立共享领域语言、契约、决策、测试与验收基线；不实现工作台。

## 1. 给 Codex 的实施指令

把本文件与架构设计文档放入用户指定的仓库或新建的本地项目目录，先确认工作目录、Git 状态、已有 AGENTS.md、README、设计文件与授权范围。若用户尚未指定 repo/path，只输出拟议文件变更及问题，不自行创建远程仓库、提交/推送到其他项目或修改现有工作区。不要选择 Lampy、Word Town 或既有业务 repo 代替本项目。

你是 Phase 00 的架构设计执行者，不是 Phase 01 开发者。以架构设计为基线，保留七阶段 pipeline、可追溯人工审核、资产实例/原型区分、Asset DSL Candidate + 经审核的 Builder registry、持久化 job、不可变版本、本地 Mac、Godot 适配。指出冲突/未决项并以 ADR 记录，不能默默修改方向。设计以真实的小型资产试点为将来验收目标，但本阶段不运行实际生图、Blender 构建或 Godot 导入。所有生成的 JSON 样例均是假数据或纯契约，不展示为已生产资产。

**用户需要确认的事项**：仓库位置、是否允许执行 Phase 00 仅设计文件与结构测试、目标 Mac 工具基线候选。不得以未安装工具为由自动安装、升级或改现有 Blender/Node/Python/Godot。

## 2. Scope：允许 / 禁止

| 允许 | 禁止 |
|---|---|
| 读取仓库与已有设计；新增/修订 Markdown、ADR、契约 JSON、合成 fixtures、最小结构校验脚本与报告 | 建立 React/FastAPI 工作台、启动 HTTP 服务、生成空 SPA/后端 skeleton 冒充设计 |
| 本地 read-only tool discovery、已安装版本探测（无需安装） | 安装依赖工具、更新系统/环境、调用收费 LLM/图像/3D API |
| 运行 JSON Schema validator 与设计级约束测试；记录 pass/fail | 开发 worker、调度器、DB migration 运行、持久化业务数据库、执行 Blender Python/真实 build、Godot import |
| Git diff、基于当前分支创建仅设计变更（用户已授权或既有开发约定适用时） | 擅自 push、merge、release、调用 MCP 写入场景；写入现有其他项目或覆盖资产 |
| 记录真实待办、风险、未决问题及下一阶段计划 | 宣称已经有工作台、已经通过真实模型 QA、或把模拟输出标成生产结果 |

Phase 00 完成后停止并等待用户审核。Phase 01 不自动开始。即使工期很短也不跨阶段；没有凭据/工具时继续进行纯设计，不尝试私密账号或伪造能力。

## 3. 建议目录与必需交付物

```text
game-asset-studio/
  AGENTS.md
  README.md
  docs/
    architecture.md                 # 从配套文档整理，保留无损基线
    phase-00.md                      # 本执行规范
    domain/
      glossary.md
      invariants.md
      lifecycle.md
      api-contract.md
      storage-contract.md
      builder-contract.md
      godot-adapter-contract.md
      test-and-acceptance.md
      decisions-open.md
    adr/
      ADR-001-local-first.md
      ADR-002-pipeline-dag.md
      ADR-003-immutable-revisions.md
      ADR-004-dsl-candidate.md
      ADR-005-blender-cli-mcp.md
      ADR-006-provider-ports.md
      ADR-007-glb-release-package.md
      ADR-008-job-leases.md
      ADR-009-crash-safe-publication.md
      ADR-010-godot-adapter.md
    phases/
      PHASE_01_PILOT_PLAN.md
      PHASE_00_EVIDENCE.md
  contracts/
    v0.1/
      domain.schema.json
      api-commands.schema.json
      job-io.schema.json
      README.md
  fixtures/
    sakura-town/
      valid/
      invalid/
      README.md
  tests/
    contract/
      test_contracts.py              # 验证器/测试，可为 unittest；非业务服务
      scenario_matrix.md
  scripts/
    validate_contracts.py            # 最小入口（仅若有必要）
  .gitignore
```

文件不必因目录树而无意义重复；同一条不变量只有一个 normative source，其它文档引用稳定 ID/章节。README/AGENTS 写清阶段边界、执行方法、自动化安全禁令。不得把 schema 附录、实际 schema 和不同文档重复维护产生三份权威版本：Phase 00 初始按照附录提取，之后 repo 中 `contracts/v0.1` 是可机器校验候选源，`docs/architecture.md` 描述语义；变更同步 ADR、fixtures、docs。设计文档所有尚未批准的 ADR 为 Proposed，只有用户批准后 Accepted。标明 schema 0.1 与 DSL 0.1-candidate，不用 1.0/production-ready。

## 4. 逐任务执行顺序

### Task 00.1 — Read-only 仓库与环境基线

- 记录 repo/path、git status/branch（如有）、已有 docs/AGENTS、用户提供源图/清单位置（无需打开大图验证模型）。
- 在 Mac 工具可访问时探测 `sw_vers`、`uname -m`、`python3 --version`、`node --version`、`git --version`、已配置 Blender/Godot binary 的 --version。Blender / Godot 探测只读取版本，不打开 GUI、项目或脚本。路径默认候选 /Applications/Blender.app/Contents/MacOS/Blender，Godot binary 由用户配置；不能假设已经装了。
- 若执行环境非用户 Mac，标记 remote contract-validation only，不将环境输出当本机能力证明。MCP 只读/写能力未知时不测试写入，不阻塞文档工作。
- 产出 evidence 中 environment 与 missing requirements，保留版本待定。

### Task 00.2 — 确立领域语言和架构决策

梳理 Project、StyleProfile、SceneReference、AssetManifest、AssetDefinition、AssetInstance、AssetSpec、ReferenceSet、ModelPlan、BuildJob、JobAttempt、AssetRevision、QAReport、ReviewDecision、ReleaseCandidate、PublishedAsset、SceneLayout、Artifact、Provenance。对每个定义 aggregate boundary、identity、revision semantics、reference cardinalities、read/write owner、审查 gate、状态来源。定义 mutable head 与 immutable snapshot 区别，资产独立原型与实例，working revision 与 published version。

整理架构文档 ADR-001…010，逐项说明背景、选择、替代方案、影响、风险与验证。尤其强调：
1. 不将 Codex 作为运行服务；Provider Gateway 解耦。
2. 不建立复杂平台/队列基础设施；SQLite + 本地 FS 足够试点。
3. 不自动执行 AI 输出 Python；注册 Builder 严格 schema、能力和代码审查。
4. 不把单图反演当精确几何，标注推断和尺寸基准。
5. 不宣称 Blender MCP 有写入权限，CLI 是正式构建候选。
6. 不把所有资产都强制四视图；受批准 spec 控制，符合原场景工作方式。
7. 发布需人工审核 exact digest，任何来源 license 不明阻断。

### Task 00.3 — 提取领域 schema 与补充接口契约

从架构附录 A 复制完整 JSON 至 `contracts/v0.1/domain.schema.json`，Draft 2020-12，检查 metaschema；从附录 B 获取**结构** fixture，拆分每个顶层对象。它们有占位 hash/外键和不完整 plan，必须显式分类为 structure-only，不纳入 approved semantic chain。

从架构附录 C/D 提取另外两个候选 schema，并根据本规范 §5 核对字段、补齐 fixtures 与语义规则（不是从零重写）：
- API command schema：draft revision、artifact import metadata、submit review、queue build/scene/reference/plan、edit session submit、create candidate、publish、job action 等。每种命令使用 discriminator/oneOf；拒绝未知字段、非法 kind/decision/enum，明确 If-Match/expected version，Idempotency-Key 是 header 还是 envelope；不得由客户端供应 actor=human。
- Worker Job I/O：固定 input refs、resolved artifact set、tool profile/fingerprint、job/attempt/fence、resource limits、适配器参数、output artifact roles、status/result code/usage/request id；Worker 无 ReviewDecision/PublishedAsset 生成权限。路径字段仅相对，绝对执行目录来自可信 orchestration context，不由模型控制。无自由 Python/source code 字段。

schema `$id`、`$ref` 用离线解析 registry（不从网络下载引用）；未知 schema_version/DSL version 拒绝。列出结构验证 vs semantic validation（见主文 §6）；语义关系不能通过写成不受约束 object 隐藏。若发现 schema 与叙述不一致，先记录 issue、决定修订方式，增加正/负例；不靠跳过校验。

**Schema 兼容原则：** 基线中增加 required 字段、删除枚举值、改变语义或坐标需版本升级和 ADR。Phase 00 尚无生产数据，可提议修订并记录 diff；不进行生产迁移。跨记录 hash 校验使用存储 bytes 的 SHA256，fixture 必须是真实计算或明确占位仅用于结构。

### Task 00.4 — 定义生命周期、审批及并发/恢复契约

- 按架构 §4、§8 写 DAG gate 表、Job 状态转移表（from/action/guard/to/effect/recovery）、资产派生 read state 与 review 有效性。明确 terminal 状态与 unknown_outcome。
- 分离 job.succeeded 与 model.approved 与 publication.committed；不能给一个 Asset.status 塞全部语义。
- 写明每个命令会读写哪些 refs/row_version/审计记录，过期 input 的处理、人工修订与已发布历史保护，取消/暂停/重试、claim/heartbeat/fence、幂等。
- 写恢复场景：本地构建崩溃、网络响应不明、迟到结果、发布文件已 rename DB 未 commit、DB 已 commit 文件遗失、重复发布、用户在 build 时改 spec。
- 场景依赖测试可以用静态表/合成 graph 验证设计；禁止开发实际调度器/持久化状态机。

### Task 00.5 — 资产目录、文件/发布/安全合约、API

- 设计 logical table/unique keys/FK 与索引、DB authority vs content store；首版不创建数据库、不执行 migration。
- 完整描述 staging → immutable release → DB receipt、crash matrix、备份策略、quarantine 和权限检查、no symlink/traversal、rights 阻断。
- 制定 API endpoint、request/response、错误 envelope、actor scopes、expected row version、idempotency、分页与 artifact access。整理 command service vs query projection，UI 不直接写 FS/DB。
- 定义 Builder registry 与 op lifecycle，明确候选操作的单位/轴向/参数/边界/组件 ids、output contract；不要写实际 bpy。
- Godot adapter 记录 +Y up/+Z model front、Blender -Y front/+Z up、GLB 一次转换；计划非对称 test fixture、碰撞与 wrapper、引擎实测；不生成 Godot 项目。

### Task 00.6 — 契约 Fixtures、验证与试点验收

- 为核心 domain/schema/API/job-io 建立至少一组 valid 和 invalid JSON fixtures。含来源/尺寸/视角、revision ref、review、JobAttempt、Candidate、Publication、SceneLayout；结构样例不能伪造实际生产事件。
- 建立合成的 `semantic-chain` fixtures，生成 record bytes/hash、artifact 仅使用 tiny synthetic file 或 manifest（不得是真实模型），所有 refs 按实际 hash 对应，预期 publish eligibility 由场景矩阵描述。测试 hash/revision/graph 能在纯校验工具中完成，但不要实现生产审批/状态机。
- 构造以下 invalid fixtures：未知字段/版本，负尺寸，无 required component，bbox 溢出，未知 op/材质或 script，重复 asset/instance/material id，丢失引用、跨项目 ref、DAG cycle、伪造 human、错误 digest、旧 approval，QA blocking fail，路径 `../`/absolute、发布 rights review_required、unauthorized publish、重复版号。部分是结构错误，部分是 semantic design cases；必须注明哪类由 schema 拒绝、哪类仅由未来 runtime test 验证，禁止把未实现的 domain 规则称为已测试。
- 预期 Phase 00 只有结构验证、hash/refs/fixtures 检查及文档一致性静态测试；运行命令和结果真实记录，未运行 test 标 Not Run/Planned。
- 定义 Phase 01 Pilot，明确单个 P05 的手动合法完整 AssetSpec/Plan、真 Blender 构建/导出、QA、人工退回/修订/审批、Godot smoke、持久化和 publish crash tests。用户批准 Phase 00 后才可开始。

## 5. 候选 API 与 Worker I/O 精确补充契约

这部分不是实际接口实现；Codex 应写 schema 和测试样例。所有 `Ref`、`Artifact` 用 domain schema 的定义；使用独立绝对 `$id` + offline registry。消息结构除明确 optional 外必填；未知字段拒绝。所有字段如 `id`、`hash`、`date-time` 与主 schema 同类型。

### 5.1 API command envelope

HTTP 认证由服务器 session/CLI token 提供，不在 JSON 中接受 actor_id 或 actor_type。幂等 header `Idempotency-Key`：由客户端生成的 1..128 简单字符 token，作用域 project+action+actor；same key/different body -> 409。采用 body `expected_row_version`（integer>=0 对 current head 修改必填）；HTTP If-Match 若支持必须对应同一版本，不能两者冲突。

| command discriminator | payload 必填字段 | guard/response |
|---|---|---|
| new_revision | kind（限用户草稿 kind）, entity_id（新建可 null）, base_ref（新建 null）, input_refs[], payload, expected_row_version（新建 null） | 结构/权限/parent & CAS；201 ref |
| suggest_style | brief, source_artifacts[] | 202 job |
| generate_scene | style_ref, brief, source_artifacts[], prompt_overrides (nullable string) | style approved；202 |
| extract_manifest | scene_ref, instructions | scene approved；202 |
| generate_references | spec_ref, views[], anchor_ref nullable, per_view_prompts[] with view+prompt | approved spec、anchor if necessary；202 job list |
| generate_plan | spec_ref, style_ref, reference_ref nullable, route, instructions | approved mandatory refs；202 |
| queue_build | plan_ref, rerun_nonce nullable | approved plan/ancestors + budget；202 |
| submit_review | gate, target_ref, decision, reason, evidence_refs[], waived_advisory_codes[], expected_row_version | human authentication + eligible target；201 |
| create_edit_session | base_model_ref, expected_row_version | 201 session |
| submit_edit | session_id, base_model_ref, artifact_ref, note, expected_row_version | 安全工作副本与 CAS；202 normalize job |
| prepare_release | asset_revision_ref, model_approval_ref, technical_qa_ref, visual_qa_ref nullable, godot_qa_ref nullable, expected_row_version | 202 release_prepare job；阻断 QA 未通过 |
| publish | candidate_ref, publication_approval_ref, expected_row_version | 202 publish job；exact candidate digest |
| job_action | job_id, action enum pause/resume/cancel/retry/reconcile, reason, expected_row_version, rerun_nonce nullable, evidence_refs[] | 合法转移；200/202，unknown retry guard |
| import_artifact_meta | file metadata (name/mime/expected sha/bytes), provenance | multipart bytes 传输另约，验证真实内容；201 |
| export_godot | published_refs[], layout_ref nullable, destination_profile_id | 202 godot_export job |

响应 record: request_id + record_ref + row_version；async job: request_id + job_id(s) + status；error: request_id, error.code, message, retryable, details[]（每项 path / code / safe message 或 blocking ref）。schema 不允许客户端直接构造 Released/QA/Decision record 充当命令。每个查询返回 exact ref/hash 和 ETag，用户看到的是派生状态而非一个可直接 patch 的 status 字段。

### 5.2 Worker I/O contracts

**JobInput**（示例 JSON）：

```json
{
  "schema_version": "0.1",
  "job_id": "job_001",
  "attempt_id": "try_001",
  "fence": 1,
  "job_type": "build",
  "subject_id": "P05",
  "project_id": "prj_sakura",
  "input_refs": [
    {
      "kind": "model_plan",
      "entity_id": "plan_P05",
      "revision_id": "rev_001",
      "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    }
  ],
  "input_artifacts": [],
  "tool_profile": {
    "tool_id": "blender",
    "version": "unverified-pilot",
    "builder_id": "primitive_builder",
    "builder_version": "0.1",
    "fingerprint": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  },
  "seed": 42,
  "limits": {
    "timeout_seconds": 600,
    "max_output_bytes": 104857600,
    "max_triangles": 3000
  },
  "output_rel_dir": "output"
}
```

真实 worker claim 前验证 tool fingerprint 与实际 registry/path；输入 artifacts 只读、relative path 安全。deadline/heartbeat 由 scheduler 控制，timeout 限额是计划值，内存与 OS 级隔离另行实测。非 build job 的 tool_profile 允许 provider ID、model name、idempotency token/receipt；op 输入必须通过引用已审核 ModelPlan，不携带可执行代码。Phase 00 用不同 job_type 的 oneOf 或 if/then 约束输入；provider 请求同一 job/attempt correlation，不暴露 API key。job_type enum 与 domain 同步。

**JobResult**（设计字段）：schema_version、job_id、attempt_id、fence、job_type、status enum(succeeded/failed/cancelled/unknown_outcome)、output_artifacts[]、safe_log nullable Artifact、tool_fingerprint、provider_request_id nullable、cost_usage nullable {currency, estimated, actual nullable}、error nullable {code, message, retryable}、metrics[] {name, value, unit}。仅 succeeded 可携带可提交输出，但 final ingest 仍验证文件、input_currentness、lease/fence、artifact hashes、schema 与依赖；未知/失败产物留 quarantine/attempt。技术 QA worker 返回 report payload/证据由 application 签发 QAReport record；不能返回 human approval。明确 success 的必需 artifact roles 由 job_type policy 验证（build: .blend, .glb, preview 等）。Worker 不拥有 publication commit authority。每种任务的 output schema 可按阶段逐渐扩展，但不能无约束脚本。

Schema 示例中的占位工具版本与 hash 是演示，不能作为可生产 job。

## 6. 契约测试与验收矩阵

Phase 00 由 Codex 实际运行的命令应尽可能短、可重现；建议已存在 jsonschema 时：

```bash
python3 -m unittest discover -s tests/contract -p 'test_*.py'
```

如环境没有 validator，记录 Not Run/缺失依赖，等待用户授权安装或使用现有开发环境；不能假造 pass。最低测试覆盖：

| Test ID | Phase 00 验证 | 后续实际运行阶段 | 关联 |
|---|---|---|---|
| C00-01 | metaschema 校验三份 schema，离线 refs 可解析 | 每阶段 CI | INV-14 |
| C00-02 | 正例各记录/API/worker 结构通过 | 每阶段 | INV-03/14 |
| C00-03 | 非法版本/未知 key/负尺寸/未知 op/路径穿越拒绝 | Phase 01 runtime path checks | INV-10/14 |
| C00-04 | 合成 ref graph hash 对照、引用完整，非法外键样例分类 | Phase 01+ runtime gate | INV-03/04 |
| C00-05 | DAG/state table 全覆盖：禁止 transition 的设计 case | Phase 01 | INV-04/08/09 |
| C00-06 | 源/实例、working/published schema 语义一致 | Phase 01/03 | INV-05/15 |
| C00-07 | 过期 review、伪造 actor、blocking QA、rights 设计负例 | Phase 01/05 | INV-01/06/16 |
| C00-08 | 3 个 publish crash windows + duplicate version 的恢复设计场景 | Phase 01/06 | INV-02/11 |
| C00-09 | manual edit concurrent job 设计 case | Phase 01/05 | INV-07 |
| C00-10 | Godot 轴向矩阵/不对称 test fixture 设计 | Phase 01 actual Godot | INV-12 |
| C00-11 | cost cap/unknown receipt/secret logging 设计 case | Phase 02/06 | INV-09/13 |
| C00-12 | 文档术语/API/状态枚举/Schema ref 类型一致，阶段边界无越界 | phase reviews | 全部 |

每项注明 Evidence Type: executed schema/static check/design scenario/planned runtime，不能把设计 case 写成 E2E 执行成功。

### 6.1 Phase 01 未来 pilot 的明确验收

首个 P05 红色自动售货机，从人工 authored spec 开始，不使用 AI API。参考约 0.95×0.75×1.85 m（暂定非实测）；完整 body/display/panel/slot/脚座等组件，简单原创材质，初始三角面预算可取 3000（用户确认后固定）；GLB 只含单体、origin 基底中心、+Z up in Blender、-Y front。必须真实构建、Blender clean import、Godot import AABB/朝向/碰撞 smoke，实际 render 与授权参考由用户审查。批准前不能发布；退回修改后新 revision，旧输出/旧 approval 不可被改；重启/lease/late result/duplicate publish 测试至少覆盖一个本地故障窗口。随后才扩展街灯、咖啡馆、轨道、树。

## 7. Phase 00 Definition of Done（人工审核清单）

- [ ] 已核实项目目录与 Git 工作区，未擅改其他项目。
- [ ] 架构主文、7阶段表、domain glossary / ADR、数据边界和依赖失效规则完整。
- [ ] 完成三份 candidate JSON Schema（domain、api commands、job I/O），实际通过结构/metaschema 检查或如实记录阻断。
- [ ] 结构与语义场景 fixture 分开，覆盖正/负例；列出测试执行证据和未执行项。
- [ ] 状态机、review gates、lease/fence、unknown_outcome、publish crash recovery、manual edit branching 一致。
- [ ] 目录、路径安全、来源权利、配置/数据/密钥边界、备份策略、Mac/Godot 对接计划齐备。
- [ ] API commands/worker I/O、错误/幂等/CAS/权限契约可供 Phase 01 使用。
- [ ] 试点与阶段验收已写清；未运行实际建模、AI/收费接口、工作台、DB migration。
- [ ] 未决项及待人工确认问题清单存在，所有 ADR仍 Proposed（除非实际人工批准）。
- [ ] `git diff --stat`、变更清单、验证命令及真实结果附 Phase00 evidence；完成后停止等待用户批准。

## 8. Codex 最终汇报模板

1. **任务结果**：Phase 00 design baseline complete / blocked，不能用含糊“全链路通过”。
2. **变更文件**：逐文件列出 key decision、schema/fixture 位置及 diff。
3. **验证证据**：实际执行命令、退出码、pass/fail/skip、测试范围；缺环境注明。
4. **发现的冲突或未决项**：例如 Builder registry 具体参数、真实 API provider、Blender/Godot 版本、授权与预算、具体 target hardware。
5. **风险和非目标**：未运行实际生图/3D 构建/Godot，不确认视觉质量、不声称所有图能自动还原。
6. **Phase 01 提案与启动门**：待用户审核 Phase 00 后单独下达下一阶段任务，优先 P05。不得自动开 PR 合并、实施、生成大批收费任务。

## 9. 可直接提交给 Codex 的启动 Prompt

> 阅读仓库 AGENTS.md（如有）、GAME_ASSET_STUDIO_ARCHITECTURE_V0.md 与 GAME_ASSET_STUDIO_PHASE_00_CODEX_SPEC.md，执行 Phase 00 design-only。先输出仓库范围和风险，完成 docs/ADR、领域模型、JSON Schema、API/Worker I/O、结构 fixtures、状态机/批准/发布恢复/人工编辑契约、分阶段验收和 Phase 01 pilot 计划。仅做设计与合成契约校验，不实现 React/FastAPI/SQLite 运行时，不调用任何付费 AI、Blender 建模或 Godot import，不安装软件，不改其他 repo，不擅自 push/merge。保持人工审批绑定不可变 revision/hash、DSL 为 Candidate、Blender CLI 与 MCP 能力分离、Godot 轴向只转换一次。有冲突先标记与提出 ADR，所有真实验证结果/未运行项记录于 docs/phases/PHASE_00_EVIDENCE.md。完成后停止，在汇报中列出需要我审核确认的具体问题，不开始 Phase 01。
