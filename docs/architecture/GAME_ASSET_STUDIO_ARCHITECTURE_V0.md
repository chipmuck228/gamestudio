# Game Asset Studio — 技术架构设计 V0.1

> **V0.3 当前补充规范：** [PERSONAL_PROJECT_PIPELINE_V0_3.md](PERSONAL_PROJECT_PIPELINE_V0_3.md) 优先覆盖本文冲突的个人产品范围、项目/风格/参考图归属与选择恢复（尤其 §4.1、§4.2、§5）、UI（§13.3）及路线（§15）。选择另一风格/图不等于编辑或撤销已有批准；切回有效精确修订须恢复其进度。保留正式 schema、审批、Builder 安全、任务恢复和发布契约。本文及附录保留为历史基础。当前实施见 [Phase 03/04 Codex 任务](../phases/PHASE_03_04_CODEX_START.md)。

> **V0.2 更新 / Web-first:** 必须同时阅读 `docs/architecture/WEB_DEPLOYMENT_ADDENDUM_V0_2.md`。该补充规范优先于 V0.1 中冲突的部署、UI 交付和阶段编号。Phase 00 仍仅设计；Phase 01A 交付真实本地 Web UI/API，Phase 01B 交付真实 Blender/GLB 审核闭环，Phase 07 云端部署，Phase 08 可选 Godot 场景组装。保留七阶段生产流程、人工审核、DSL Candidate 和不可变发布契约。


**状态：** Proposed / 待人工评审（非实施结果）  
**日期：** 2026-12-22 · **适用环境：** 本地 macOS、Blender、目标 Godot 4.x  
**伴随文件：** `GAME_ASSET_STUDIO_PHASE_00_CODEX_SPEC.md`

> 本文是项目长期技术设计及架构契约提案。Phase 00 只完成设计基线、契约与设计验证，不建设工作台、不调用收费 AI、不运行 Blender 或 Godot 正式生产任务。所有阶段以人工确认后进入下一阶段；候选 DSL 尚不是已经证明通用的标准。

## 1. 产品目标与边界

Game Asset Studio 是本地优先、人机协作的 3D 游戏资产生产系统。它将原创美术方向和场景参考图转化为可编辑、独立、可复用、可追溯、能够导入目标引擎的资产，而不是一键生成最终游戏。首个试点为 Sakura Town（现代日式都市 RPG）；后续允许多项目、多种美术风格复用同一生产架构。不复制既有商业游戏的角色、地图、原画或专有资产；参考作品仅抽象为镜头、比例、配色、材质与表现手法。

### 1.1 业务成功条件

- 一项资产可以从规格进入建模、审核、发布，全过程重启可恢复；其他资产不会因它失败而被阻塞。
- 人工可以改提示词、规格、参考图、建模计划及实际 .blend；批准以精确版本为对象。
- 正式资产可单独复制到另一个 Godot 项目，渲染和碰撞不依赖原场景或工作目录。
- 历史源图、模型与审批可追溯，已批准但尚未发布的内容可安全保存；禁止把未审核结果当作发布资产。
- 成本与质量可衡量，重复生成/失败时可控制预算，所有不可辨认区域标识为推断。

### 1.2 首版非目标

不实现完整游戏、运行时 NPC AI、任意图像到精确几何反演、任意自由建模代码执行、自动高质量人体绑定/动画、云端多租户、共享在线协作、完整素材交易市场，也不承诺自动建模达到概念参考图的美术质量。复杂有机和汽车可在后期接入外部 3D Provider 或人工建模，第一版先验证小型硬表面道具与简单建筑。初版是单用户单机器工作台，两人团队可先通过 Git 同步代码/设计，不共享活动 SQLite 数据库。

## 2. 核心架构决策（ADR 索引）

| ID | 决策 | 取舍/理由 |
|---|---|---|
| ADR-001 | 本地优先 React/TypeScript + Python/FastAPI + SQLite + 文件系统 | 降低运维成本；跨机器同步以后定义，不在共享网盘上运行数据库 |
| ADR-002 | 七阶段流水线，资产级依赖 DAG | 场景是上游，资产可独立生产，修改仅影响依赖后代 |
| ADR-003 | 不可变修订、审批绑定内容哈希；可变 head 指针 | 支持审计、恢复和防止过期批准 |
| ADR-004 | 声明式 Asset DSL + 注册 Builder；先 Candidate 后 Standard | 约束 AI 输出，避免任意 Python；先试点积累证据 |
| ADR-005 | Blender CLI 作正式构建、MCP 作可选交互入口 | 后台独立作业更易隔离；不假定 MCP 写入可用 |
| ADR-006 | Provider 适配器与工作流解耦 | 不依赖 Codex 会话、不锁定模型名、模型额度可控制 |
| ADR-007 | 每个资产 .blend + 自含 GLB + QA/出处清单 | Blender 是可编辑源，GLB 是交换产物；导出需单独验证 |
| ADR-008 | 队列使用持久化租约、fencing 与未知结果状态 | 进程崩溃、外部请求结果不明时不盲目重复计费 |
| ADR-009 | 发布为两阶段文件提交 + SQLite 登记 | 文件系统和 DB 无分布式事务，用恢复协议解决窗口 |
| ADR-010 | Godot 适配层独立于领域数据，先 GLB 后场景组装 | 将艺术资产与引擎交互/脚本解耦 |

ADR 经人工批准后方可标记 Accepted；替代方案、影响、回滚条件记录在独立 ADR。Phase 00 不将以上推断冒充已实现事实。

## 3. 总体组件与依赖方向

```mermaid
flowchart TD
  U[本地 Web 工作台] --> API[FastAPI Application API]
  API --> CMD[Command Service / Review Service]
  API --> QUERY[Read Model / Artifact Viewer]
  CMD --> DOM[Domain: Contract + Policy + State Transitions]
  CMD --> REPO[SQLite Repository]
  CMD --> ORCH[Pipeline Orchestrator / Persistent Queue]
  ORCH --> GW[AI Provider Gateway]
  ORCH --> BW[Blender Worker Gateway]
  ORCH --> QA[QA and Godot Adapter]
  BW --> BL[Isolated Blender process / Registered Builders]
  GW --> AI[LLM / Vision / Image / Optional 3D]
  QA --> BL
  BW --> STORE[Artifact Store]
  GW --> STORE
  REPO --> DB[(Local SQLite)]
  QUERY --> REPO
  QUERY --> STORE
  CMD --> PUB[Publication Coordinator]
  PUB --> STORE
  PUB --> REPO
```

**依赖方向：** 领域不 import FastAPI、bpy、Three.js 或任何具体 AI SDK。Application 层管理事务、权限、审批和业务命令；基础设施实现 ports；UI 仅调用 API，不写 DB、不直接执行 shell，不通过修改文件伪造批准。Blender 内嵌 Python 与后端 Python 运行时严格分离，只交换版本化 JSON 和文件。每个 Worker 只能写其 attempt 目录，不能修改资产 head、审批或 published。Codex 是开发、维护、扩展 Builder 的工具，不是生产任务调度器。人工批准是领域命令，AI 不具备该权限。

## 4. 七阶段 Pipeline（不改变用户提出的主顺序）

| 阶段 | 输入 | AI/程序工作 | 人工修改/审核门 | 输出 |
|---|---|---|---|---|
| S1 美术风格建议 | 用户 brief、原创/授权参考 | 生成 StyleProfile 与负约束 | 编辑色板、比例、平台预算；批准 style | 不可变 StyleProfile rev |
| S2 生成参考图 | 已批准 style、场景 brief | 生成正/负提示词、候选图；上传或局部修改亦可 | 选图、拉远镜头、重绘；批准 scene | SceneReference rev、图片与 provenance |
| S3 提取资产要求 | scene、style | 识别、标 bbox、按原型去重、列观察与推断、实例位置；生成 AssetSpec | 删增/拆合、补全、设优先级、尺寸及交互；批准 manifest 和 spec | AssetManifest rev + N 个 AssetSpec rev |
| S4 生成模型提示词/方案 | approved spec/style | 4A 单体 anchor；4B 独立多视图；4C LLM 建模计划、DSL、提示词 | 批准 anchor、references、plan；可上传/替换、重生成单视图 | ReferenceSet rev(s)、ModelPlan rev |
| S5 调用 Blender 挨个构建 | approved plan & pinned inputs | 逐资产选择已注册 Builder，构建模型、材质、UV、碰撞/LOD（按 spec）、导出/渲染 | 可中止、退回计划、交互编辑并提交新模型 | AssetRevision rev、artifact set、日志 |
| S6 审核 | revision 与预览 | 技术 QA、视觉 QA、Godot smoke（按政策） | 对照参考、交互预览、人工修改/退回/批准具体 revision | QAReport(s)、ReviewDecision(model) |
| S7 资产落盘存储 | S6 合格 rev、授权信息 | 生成 ReleaseCandidate、包 manifest、原子落盘、登记 | 对候选包批准 publication，正式发布或撤回推荐 | PublishedAsset vN、资产索引与包 |

S8 **可选** 引擎场景重建（不属于七阶段必需）：以审批后的 SceneLayout 和 **已发布且固定版本** 的资产实例为输入生成 Godot 场景；不影响 S7 单体资产发布资格。地面单一贴图和模块化道路分别作为 ground/infrastructure 资产；平面纹理可使用专用平面网格材质 Builder，不能自动宣称是测绘地图。

### 4.1 节点和批准因果关系

项目可以存在多个场景；同一资产可供多个场景复用，AssetDefinition 与 AssetInstance 分离。DAG 边总是指向不可变输入 revision/hash。实际生产顺序：style approved → scene approved → manifest approved（固定 list of spec refs）且单体 spec approved → anchor approved → required views approved → plan approved → build → technical QA + visual QA → human model approval → candidate package → human publication approval → published。手工上传的参考图也经过同样的门。若 spec 声明 `reference_mode=not_required`，允许 plan references=null，但必须有 spec 审核理由；不得偷偷跳过要求的视图。对于首个试点用原视角/正/右/顶四图可选；简单道具可经人工批准少量图。

Anchor 是只含 original 的 ReferenceSet 修订；批准后创建包含所需 views 的新修订，锁定 anchor revision 和 original SHA。改变 anchor 会使相关 views 失效。多视图生成不能互相假设上下文；每次调用提供固定源图、规格、锚点及独立提示词。保留模型名称、输入图片 hash、完整提示词/负约束、参数、请求时间和成本；模型不可用视为 blocked，不虚构成功。

### 4.2 人工修改和依赖失效政策

| 修改 | 新修订 | 失效/保留 |
|---|---|---|
| Style | style rev | 仅引用旧 style 的候选 scene/spec/plan 标 stale，用户明确选择 rebase；历史发布版本保持可用 |
| 场景 | scene rev | 旧 manifest 和对应推导 spec/refs 成为 stale；其他独立资产不受影响 |
| 资产抽取清单/规格 | manifest/spec rev | 被改动 spec 下游 stale；其他原型不受影响；重新发布 manifest 绑定新 spec refs |
| anchor/单张 view | reference_set rev | anchor 改动使依赖视图失效；单视图改动保留其余图，完整 references 门重审、plan/build 下游 stale |
| Plan | plan rev | 旧 build 可以作为历史，不得作为当前候选发布；新构建需新批准 |
| 模型 | asset_revision rev | QA、model approval 和 candidate 均重做；原 .blend 保留 |
| 纯标签 | catalog metadata | 不改模型内容，更新索引 row_version；包内元数据若改仍生成新 release |

等待中的 stale job 标 superseded；运行 job 允许完成隔离输出但不能更新当前 head；必要时取消。旧发布版本不是 stale 下游工作草稿，项目可以显式 pin 它；废弃/撤回仅改变索引可发现性，不删除历史。每次提交使用 expected_row_version / If-Match，不静默覆盖别人当前编辑。已批准记录撤回通过 append-only revoke 决议，不能改旧记录；发布后的撤回需另行目录级标记和说明，旧引用仍可解析。

## 5. 领域模型与存储关系

**定义 vs 实例：** 同一樱树原型 V01 对应多处实例；建筑可以包含固定门窗部件，独立招牌/售货机另建 asset_id；Variant 通过 variant_of 明确，不复制场景中每个重复物体。场景参考图估计的是 2D 区域，不是可靠 3D 坐标（估算值标 confidence）。模型类型和类别约束可扩展，暂不保证所有类别自动构建。

| 实体 | 关键身份与字段 | 语义 |
|---|---|---|
| Project | project_id, style_head, row_version | 项目边界及可变 head |
| StyleProfile | style_id/rev, palette, camera, budgets | 项目 art direction 与规格默认值 |
| SceneReference | scene_id/rev, style ref, image hash, prompts | 单张候选图/版本、来源 |
| AssetManifest | manifest id/rev, scene ref, definitions, instances | 清单快照（不是运行状态） |
| AssetDefinition | stable asset_id, name, category, spec ref, variant_of | 原型身份；由 manifest 记录与资产索引维护 |
| AssetInstance | instance_id, asset_id, region, estimated_transform | 识别到的重复场景实例 |
| AssetSpec | asset_id/rev, style/scene, regions, dimensions, required_components, budget, route | 可检验生产要求，观察/推断分列 |
| ReferenceSet | refs id/rev, style/spec ref, views & anchor hashes | 独立视觉输入 |
| ModelPlan | plan id/rev, spec/style/ref, route, DSL, ops | 可审查执行方案 |
| BuildJob | job_id, status, input refs, attempts, idempotency_key | 一次计划执行请求（不代表资产可发布） |
| JobAttempt | attempt_id, lease/fence, worker, results | 单次真实执行隔离 |
| AssetRevision | revision id, spec/plan refs, attempt, parent, artifacts | 实际模型结果或人工编辑版本 |
| QAReport | target revision, type, checks, tool version, evidence | 自动检查/视觉建议，只能形成 QA 证据 |
| ReviewDecision | gate, human/automation, decision, target, evidence | append-only 决议，人工是唯一批准者 |
| ReleaseCandidate | candidate rev, asset_rev, QA, proposed_version, package digest | 审核具体候选包，不自动发布 |
| PublishedAsset | publish id, asset_id, release vN, candidate, proofs, manifest | 正式不可变版本，不同于 working revision |
| SceneLayout | scene ref, instances of pinned published refs, transforms | S8 可选输出 |
| Artifact | role, path, bytes, sha256, mime | 仅文件元数据；实际 bytes 在 store |
| Provenance | source_type, rights, evidence, provider/model, prompt hash | 来源/授权；未知需人工处理 |

关系：Project 1:N Style、Scene、Asset；Scene 1:N Manifest rev；Manifest M:N AssetDefinition/Spec（通过 ref）；Asset 1:N Spec、RefSet、Plan、AssetRevision、PublishedAsset；Job 1:N Attempts；Review、QA 指向一个具体不可变记录；ReleaseCandidate 绑定 revision、QA 与审批；PublishedAsset 绑定 candidate 与其 publication approval。

### 5.1 身份、版本、内容哈希

不可变记录公共 envelope：schema_version, kind, project_id, entity_id, revision_id, parent_revision_id, created_at (UTC ISO8601), input_refs, payload。Ref：kind/entity_id/revision_id/content_sha256；project_id 由当前命令上下文提供，不允许跨项目隐式读写。跨项目复用须明确 import 已发布包、建立本项目身份和 provenance。revision id 仅在 project/kind/entity 内唯一；同一父可产生分支；当前 head 单独存储 CAS；release version 单调递增整数 v001…，不是工作修订编号。

内容哈希指记录最终 UTF-8 JSON 的字节 sha256；存储该原始字节，不在读取时重新序列化比较。生成记录的 serializer 固定（键排序、紧凑 UTF-8、禁止 NaN/Infinity、数字格式规范、schema_version 一致）；引用/审批以实际存储 bytes hash 为准，而非 hash 自身字段。文件 hash 按原始 bytes。人工编辑必须创建新 rev，source original 与其产物不能混写。

### 5.2 SQLite 逻辑表（设计，非迁移脚本）

| 表 | 主键/唯一约束 | 职责 |
|---|---|---|
| projects | project_id | project 配置，row_version |
| entities | project_id, kind, entity_id | stable identity/current_head/row_version |
| revisions | project_id, kind, entity_id, revision_id; immutable | JSON bytes/sha256/parent id/schema version |
| revision_edges | child composite ref + parent composite ref | 依赖图，反查 descendants，禁止环 |
| artifacts | sha256 | 文件大小/MIME/对象路径 |
| revision_artifacts | composite revision ref + role + path | revision 到 artifact 的关联、角色与相对路径 |
| scene_asset_index | project_id, scene_id, manifest_rev, asset_id | 清单查询投影 |
| reviews | review revision composite ref; target index | append-only 带 gate 的决议投影 |
| jobs | job_id; unique(project_id,idempotency_key) | 状态、row_version、not_before、active_attempt、priority |
| job_dependencies | job_id, prerequisite_id | 依赖作业成功/有效输入检查 |
| job_attempts | job_id, attempt_id; unique(job_id,fence) | 租约、deadline、provider id、错误/证据 |
| publish_intents | project/asset/version; unique(candidate ref) | 发布 intent、状态、目标路径、package digest |
| publications | project_id, asset_id, version | 不可变发布登记 |
| catalog | project_id, asset_id; mutable | latest pointer、tags、retired |
| audit_events | event_id; entity/time index | command/request id、actor、before/after refs、reason |
| idempotency_requests | project_id, request_key | API body hash/response receipt |
| budget_ledger | entry_id; attempt id | reserve/settle/release/unknown 与成本、货币 |

外键、唯一性、事务检查域规则；SQLite WAL（仅本机磁盘）、busy_timeout、短写事务、单写协调器。不要长时间持有事务做网络/Blender。索引从 revisions/publications 重建，DB 是生命周期/审批真相，blob 与包 bytes 是内容真相。备份使用 SQLite Backup API 或停止 writer 后一致性复制，不能只复制运行中的 .sqlite 而忽略 WAL；备份验证 hash、恢复演练。禁止直接手改 SQL 跳过 API。

## 6. JSON Schema 及语义校验

附录 A 提供完整可解析的 Draft 2020-12 候选 schema，覆盖顶层 Project、BuildJob 与所有不可变记录；附录 B 为结构 fixture。它不是数据库 DDL，也不表达跨对象规则。Phase 00 将代码块提取为版本化 schema，执行结构验证并补足引用图与语义测试设计，不建设业务运行时。未知字段默认拒绝。API 命令 envelope 见第 12 节；实际 OpenAPI 在 Phase 01 生成，不能与领域 schema 自动混为一谈。

**必须额外应用层验证：**
- Ref.kind 必须与用途一致；记录存在、project 一致、内容 digest 匹配（输入 refs 包含 payload 内业务依赖），父实体相同、无环。顶层 entity_id 与 payload asset_id（spec/revision/发布）在 asset scoped records 通过绑定表一致；plan_id / QA_id 独立。
- bbox x+w<=1、y+h<=1，w/h>0；实例和定义 ID 唯一、instance asset_id 必须在 include/defer/exclude 清单明确存在；禁止对 exclude 建造，defer 人工启用后才建造。
- 预算每 category 唯一；required components 非空且唯一；views 去重，generate/uploaded 要有 original，anchor 阶段只含 original，references 正式批准必须满足 spec.required views（not_required 路由明确理由）；不适用底/背视可缺。source_anchor_sha256 与 approved original 一致，source anchor ref 精确锁定。
- plan.route 与 spec.route 相同；procedural 必须非空 ops、builder_id/version 非空、external_input=null；external_3d/manual 可不执行 ops，输入必须在正式构建时通过检疫，不能走自由脚本；required component 覆盖、material/operation id 唯一、引用材质存在、预算与空间边界成立。
- Artifact 路径必须安全相对、在允许 root 下 canonicalize，拒绝 symlink、NUL、绝对路径、..、覆盖；格式、实际 magic bytes、尺寸、sha 全检查；schema regex 是初筛非路径安全保证。
- Review actor=human 才可 approve/revoke；其他 automation 决议仅作建议。批准证据必须对应确切 target revision/hash、gate 匹配；reason 必填，waiver 只针对 advisory。批准时重新求值有效祖先、blocking QA、权利状态。
- BuildJob 状态/attempt 列表/active fence/时间戳/输出必须一致；queued 不得被多个 worker claim；succeeded output 需存在，未知结果不得自动转 retry。
- QA 代码唯一；blocking fail 不能被常规批准覆盖；not_applicable 必须说明 policy 不要求；视觉模型仅 advisory，技术 check 本身不能给人工批准。
- candidate/release 的 package digest 与 artifacts 实际内容一致，版号唯一；publication approval 目标必须是 candidate ref，不是笼统 model；权利为 owned/licensed 且证据满足政策才发布。revoke/stale/损坏时禁止新发布（历史已发布仍可解析）。
- SceneLayout 只引用同项目可用 published ref；引擎 adapter 做一次坐标变换，不通过参考图估算当作精确场景。

Schema 版本 0.1 仅候选，修改需迁移/兼容约定和 ADR；支持明确 migration，不自动接受未知版本。结构 fixture 使用占位 digest、缺少实际上下游和箱体细节，仅验证结构而非运行成功。

## 7. Asset DSL 与 Builder 协议

### 7.1 DSL Candidate（不是标准）

DSL 是数据，不是 Python、Shell、可执行表达式或自然语言。ModelPlan 出自 LLM/人工，先 schema validate，再 semantic validator，再人审核。有限原语 `box`、`cylinder`、`gable_roof`、`window_grid` 为 pilot candidate；已注册的 `builder_id@version` 决定可支持的操作、参数区间和执行能力。操作定义见附录 A。原语以米、局部 X/Y/Z、rotation_deg_xyz（固定 XYZ Euler 旋转顺序，实际实现对齐测试）、component_id 和 material_id 描述。box/cylinder 中心在 location，gable_roof 基准为檐口中心、沿 +Y 方向屋脊，window_grid 基准为窗阵列中心、local 正面 -Y，panel_size_m 按单窗 X/Y/Z；参数与输出拓扑 QA 由各 Builder 审核后定义。超出能力应返回 UNSUPPORTED_OPERATION，而不是静默生成任意几何。

DSL 不保证作品质量，也不覆盖角色/复杂有机结构；不能把初版 Builder 候选抽象成通用标准。每一个新 DSL op 提交：实际样本需求、参数语义、几何输出、边界测试、版本迁移、与旧操作可组合性；至少 3 个非同源资产试验后才提议标准化。新增 Builder 代码通过 Git 审核，CI 能力注册/固定版本；外部 image-to-3D provider 产物只作为非可信 geometry 输入，Blender 统一整理。

### 7.2 Builder 能力矩阵（拟议）

| Builder 候选 | 首期/后期 | 输入 → 产物 |
|---|---|---|
| Primitive/Prop | Phase 01 | 箱体、圆柱、简单材质 → 售货机、灯杆；优先验证最小闭环 |
| Building | Phase 04 | 主体、楼层、屋顶、窗框/门、阳台/招牌组件 → 咖啡馆等 |
| Road/Track | Phase 04/07 | 米制模块、边缘连接点、线条、碰撞 → 独立路、铁路、地面模块 |
| Vegetation | Phase 04+ | seed、冠形、分枝参数、材质 → 程序化树木；透明叶片与LOD需实测 |
| ExternalMeshAdapter | Phase 05+（可选） | 检疫后 mesh/texture → 规范化、UV、优化、导出 |
| Character/Vehicle | 后续 | 非首期，外部 mesh / 人工精细建模、绑定与动画专项验收 |
| Manual Import | Phase 01 | 人工编辑 .blend 工作副本 → 新 revision，经相同 QA |

Builder registry 每项含 id、version、source git commit、capabilities、accepted_dsl、input_limits、supported export/profile、hash/fingerprint。Worker 输入 `job_input.json`：pinned spec/plan/ref/artifact hashes、builder resolution、attempt_id/fence、目录、tool profile、seed、预算、deadline；Worker 输出 `result.json`：status、生成物 role/path/hash/size、日志、计数、异常 code、实际 tool/version、fingerprint。输出 schema 见附录 D，Phase 00 需提取、校订并扩充 job I/O fixture；不让 Worker 自行签发 Review、PublishedAsset。每个 attempt 创建新目录、独立 scene、可取消进程组。

### 7.3 可重复性与安全

固定 Builder 和 Blender 版本、seed、材质/输入 hash、导出设置、平台/tool fingerprint。不能承诺各 GPU、版本及外部 AI 的字节级可重复性；procedural 在相同配置下应满足几何/材质语义等价，记录实际哈希。新 Builder 先通过 reviewed code + 单元/集成测试，禁止用户上传任意 .py 后自动执行；不信任 LLM 文本或图片中的指令，所有来源视为数据。

## 8. 持久化任务、审批和故障处理

### 8.1 业务状态不是 Job 状态

工作资产可派生为 draft / spec_review / refs_pending / refs_review / plan_review / build_pending / building / qa_pending / model_review / approved / release_review / published / attention / stale；根据当前 ref+review+job 计算，不用单一 enum 覆盖所有阶段。Published 仅描述 release；同一资产可有 v1 已发布 + v2 草稿。Review 状态为 pending/approved/request_changes/rejected/revoked/stale，按 gate + target ref 计算，review append-only。技术和视觉报告单独保存；AI 不可能通过修改 job.status 使资产 approved。

### 8.2 Job 状态机（规范）

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running: claim + lease + fence
    queued --> paused: pause
    paused --> queued: resume
    queued --> cancelled: cancel
    paused --> cancelled: cancel
    queued --> superseded: input becomes stale
    paused --> superseded: input becomes stale
    running --> succeeded: fenced commit
    running --> retry_wait: retryable + known failure
    running --> failed: permanent or exhausted
    running --> budget_breach: verified usage exceeds approved reservation
    running --> unknown_outcome: external result uncertain
    running --> cancel_requested: cancel or pause request
    cancel_requested --> cancelled: process stopped, known outcome
    cancel_requested --> paused: safe checkpoint, no external ambiguity
    cancel_requested --> unknown_outcome: provider uncertain
    running --> superseded: stale output quarantined
    retry_wait --> queued: due and still valid
    retry_wait --> paused: pause
    retry_wait --> cancelled: cancel
    retry_wait --> superseded: stale
    unknown_outcome --> succeeded: reconciled result + still current
    unknown_outcome --> failed: reconciled known failure
    unknown_outcome --> budget_breach: reconciled usage breaches reservation
    unknown_outcome --> superseded: reconciled result but stale
    unknown_outcome --> cancelled: confirmed cancellation
```

Terminal succeeded/failed/cancelled/superseded/budget_breach 不复活；budget_breach 表示经核验的 Usage 费用超过已批准预留，保留原始费用证据并阻断同项目新的收费发送，需人工 acknowledge 后才解除发送门禁。人工重跑创建新 job（explicit rerun nonce，保留原 key 及 parent event）；retry_wait 为同 job 新 attempt。unknown_outcome 非 terminal，未核对不得自动付费重发；若服务不提供查询，人工可以记录风险/可能重复成本，再显式批准创建新 job；原请求保持 unknown 后续可追溯。确认未知成功由 reconciler 在事务内验证 provider receipt、artifact、input currentness；不使用已失效 lease commit。

### 8.3 并发、幂等、取消与恢复

- 入队 key = SHA256(job_type + canonical project/subject + sorted pinned refs & hashes + parameters + tool/provider fingerprint + rerun nonce)。相同 key 返回既有 job；API Idempotency-Key 与 body digest 绑定，同 key 不同 body 409。依赖 DAG 不允许环；worker claim 前检查所有依赖和当前有效批准。
- SQLite 短事务 claim 采用 CAS：queued 且 not_before<=now，生成 attempt_id 与严格递增 fence，记录 lease deadline，job.running。heartbeat 续租只能由活跃 fence 更新；结果提交 CAS 同时检查 status/attempt/fence、有效期、input refs、输出 digest。晚到旧 attempt 不得更新 head。单 Blender worker 默认 1 并发；AI 小批 2（可配置）和预算上限；单资产同一 mutable head 只允许一个 active writer。
- lease 到期：本地 Builder 可确认已杀死/退出并且没有外部副作用时标 lost，再重试；不确认结束先隔离 attempt 并核验，禁止两个 Blender 编辑同一文件。外部生成可能返回未知，持久化 provider request/idempotency key（若提供）及请求 intent；网络超时按 unknown 而非假定失败。最多 N 次、退避+jitter，永久错误立即失败；显式码 RETRYABLE_NETWORK、RATE_LIMIT、INVALID_SPEC、UNSUPPORTED_OPERATION、BLENDER_EXIT、QA_BLOCKED、STALE_INPUT、BUDGET_EXCEEDED、PROVIDER_UNKNOWN。
- 人工 pause：未启动则暂停；运行本地任务请求取消/安全检查点后暂停，不承诺 Blender 进程可逐帧暂停；外部请求若不可取消进入 unknown。close UI 不取消后台 job；重启 orchestrator 恢复 queued/paused/retry_wait，扫描 expired leases 和 publish intents。
- Budget：项目允许生成次数/预计成本上限，按 attempt reserve，settle actual（未知保留 reserve），失败可退 reserve 仅当供应商确认；不将 token/image 单价写死。超过预算阻塞并请求人工提高预算。全量历史账单可汇总。
- 任务日志脱敏，进度仅基于真实阶段/已完成工作；未知进度显示运行时间而非编造百分比。Worker 错误只影响对应 job 和依赖后续，其他资产继续。

### 8.4 审核门与不变量

| 门 | 检查 | 拒绝后的退回 |
|---|---|---|
| style | 风格可操作、原创/授权、预算 | S1 |
| scene | 可走动/镜头/风格、无 UI 污染 | S2 |
| manifest/spec | 原型拆分、实例去重、推断标注、尺寸合理 | S3 |
| anchor/references | 单体完整、背景统一、视图一致 | S4A/B |
| plan | DSL 合法、组件齐全、预算、能力支持 | S4C |
| model | tech QA pass、visual report、人工实际查看 | S4C 或 S5 |
| publication | candidate digest、来源、包完整、版本无冲突 | S6/S7 |

人工操作 `approve/request_changes/reject/revoke` 带 actor_id/reason/target ref/expected head、所有关联证据；批准时核验人类身份（本地 session，不能让模型 provider impersonate），不接受 UI 传来的 actor=human 作为认证本身。审批 reject 可决定该候选弃置而保留历史；request_changes 创建修订流程，修改意见不能覆盖旧版。批量批准仅对用户明确选择的完整 target refs，逐项记录失败；分项操作不因其他资产失败回滚已成功项目。

## 9. Blender 构建、人工编辑和 QA

### 9.1 本地执行

采用绝对路径、argv 参数列表（不拼 shell），例如拟议 worker：
```bash
"/Applications/Blender.app/Contents/MacOS/Blender" \
  --background --factory-startup --disable-autoexec \
  --python-exit-code 1 --python "/approved/worker/build_asset.py" \
  -- --input "/job/attempt/job_input.json" --output "/job/attempt/output"
```
路径由自检确定，4.5 LTS/所装版本实测参数，示例并非声称当前运行环境已有可写 Blender。CLI 官方支持后台脚本及退出码，disable-autoexec 不是 sandbox；信任边界靠操作系统账号/权限、只读 inputs、受控 outputs、清理环境和已审阅代码。生产 Python 进程不得携带 AI API key；执行前限制文件路径、磁盘/时间/内存（能实现的资源限额需实测），进程组超时/取消，stdout/stderr 逐 attempt 留档。MCP 能力探测 read/write 区分；写入只开放指定工作副本，若不可用手动打开 .blend，不将只读 MCP 误当 Builder。

### 9.2 人工编辑防覆盖

`create edit session` 锁定 base revision，复制已批准/待审 .blend 与其贴图到 working/manual/session_id，记录 base hash；GUI Blender 手动修正。提交时只接受会话路径中的新文件、无逃逸/危险外部链接；隔离扫描、重新导出 GLB 并生成 preview，创建 origin=manual_edit 的新 AssetRevision，记录 parent ref + 人工说明/编辑者、同样 QA。旧 head 已变化就提示 branch 或 rebase，不默默合并。自动再生成只可生成另一分支，用户可选择以人工模型为 base 或回到计划，严禁覆盖手工成果。禁止把已发布 .blend 直接打开写回发布目录。

### 9.3 QA 规范（具体阈值由 spec/profile 决定）

| 代码 | 类型 / 方法 | 门槛 |
|---|---|---|
| FILE_SET | 技术：实际读取文件、magic、hash、相对路径 | required blend/glb/preview/metadata 存在 |
| GEOMETRY | 技术：evaluated mesh 三角面、非有限坐标、零面积/退化、意外反面/边 | 三角面≤budget；特殊双面叶片等按策略 not_applicable，不强制所有资产水密 |
| DIMENSIONS | 技术：应用 transforms 合并 bounds；仅 render meshes，不算相机/碰撞 | 各轴误差≤spec tolerance；1 Blender unit=1m |
| TRANSFORM | 技术：轴向、原点基底、scale、命名 | 底部中心原点、无意外 negative scale；朝向夹具验收 |
| COMPONENTS | 技术：group/component ids 对照 | required_components 完整，无独立邻居物体 |
| MATERIAL_UV | 技术：材质槽、UV、纹理尺寸、色彩空间、无缺失依赖 | 贴图≤budget，必要 UV 存在，所有依赖 pack/self-contained |
| COLLISION | 技术：policy、collision geometry 覆盖，Godot 包装层检查 | none 可不做；box/convex/custom 实测 |
| LOD | 技术：按 spec 生成/检查层级及面数 | 不需要 LOD 时标 N/A；需要时缺失阻断 |
| GLB_ROUNDTRIP | 技术：独立干净进程 re-import、bounds、材质、组件、贴图 | 可打开、可读、轴向正确，无外部依赖 |
| VISUAL | AI/人工：固定镜头原/正/右/顶渲染对照目标，轮廓/门窗/材质/比例 | AI 评分 advisory；指出差异，不以分数代替人审 |
| GODOT_SMOKE | 引擎：隔离测试 project import、实例化与渲染，collision 检查 | 必需于 Godot 正式发布（Phase 01 先单体 smoke gate；若未装 Godot 不得称 Godot-ready） |

预览相机与 style/spec 成对记录，默认45°正面及三正交，统一中性光/背景，不烘焙源图阴影；QA 固定 camera transform/renderer/tool revision。可交互 Three.js GLB viewer 只能辅助审核，不能取代真实 Godot smoke。自动 QA 失败留存报告和日志，阻断正式发布；advisory 由人明确理由 waiver；所有人工修正再次触发检查，自动检查不能“修好后不审”。

## 10. 文件目录、版本与正式发布

### 10.1 源码仓库（不包含生产大文件）

```text
game-asset-studio/
  AGENTS.md
  README.md
  docs/
    architecture.md
    phase-00.md
    domain/
    adr/
    phases/
  contracts/
    v0.1/domain.schema.json
    v0.1/job-io.schema.json       # Phase 00 候选设计补充
    v0.1/api-commands.schema.json # Phase 00 候选设计补充
  fixtures/
    sakura-town/
      valid/
      invalid/
  tests/
    contract/                    # Phase 00 仅结构/契约测试
    domain/                      # Phase 01+
    integration/
  apps/
    api/                         # Phase 01+
    web/
  packages/
    domain/
    application/
    infrastructure/
    providers/
  workers/
    blender/
      registry/
      builders/
    godot/
  scripts/
  .gitignore
```

代码仓库与生产 data root 分离。Phase 00 只创建 docs/contracts/fixtures/tests/contract 和最小文档校验脚本，不创建空应用骨架冒充成果，也不将源图、.blend、GLB、API key 或付费输出提交 Git。

### 10.2 本地数据根目录（未来运行时）

```text
~/GameAssetStudioData/            # 用户可设 GAS_DATA_ROOT
  studio.sqlite3
  config/
    settings.toml                # 非 secret
  blobs/sha256/ab/abcdef...        # content-addressed immutable bytes
  projects/prj_sakura/
    records/<kind>/<entity>/<revision>.json
    jobs/<job_id>/<attempt_id>/
      job_input.json
      input/                     # verified copies or readonly links (no untrusted symlink)
      output/
      result.json
      logs/
    working/manual/<session_id>/
    release_staging/<intent_id>/
    releases/P05/v0001/
      manifest.json
      source/
        reference_original.png
        front.png
        right.png
      specs/
        asset_spec.json
        model_plan.json
      model/
        asset.blend
        asset.glb
      textures/
      previews/
      reports/
        technical_qa.json
        visual_qa.json
        godot_smoke.json
      reviews/
        model_review.json
      provenance.json
      COMMITTED.json
  backup/
```

对象 store 按 sha 去重；records、release 中的授权所需图片/元数据与贴图可物理复制，便于迁移，不强制符号链接。staging 不在正式目录可见列表；用户可以选择仅导出 GLB+游戏所需 metadata，但完整发布包保留原始输入、源文件、Builder/tool 指纹、QA、审查和 provenance。固定名称与 MIME，release 路径以受控 ID 生成而非用户任意名字。禁止跨 volume rename fallback 假装原子；staging 与 target 必须同本地文件系统。对象写入使用临时文件→校验→原子 rename，异常中间文件可回收。阶段产物先落盘在 working store，并不代表 S7 入库。

### 10.3 Publish 两阶段恢复协议

1. 在 DB 事务中为项目/资产分配候选版号，锁定 asset_revision + model approval + QA reports + provenance；不得重用已占用版号，允许跳号。生成 candidate package manifest（排序的 relative_path、role、hash、size，引用输入版本），package_sha256 为 manifest 的准确 bytes hash；manifest 本身、publication receipt、COMMITTED marker 不参与其自引用清单。
2. 将候选文件复制至 staging，校验所有字节和可重开性；创建不可变 ReleaseCandidate，用户查看 candidate 及 package digest，追加 publication approve。若内容/审查在此后变化，candidate 不变，旧批准不得用于新包。
3. publish job 事务生成 intent（PREPARED），锁定 version 和 candidate；重新核验 head/current refs（或用户明确选取有效非当前分支并重新提交为当前候选）、未撤回审批、blocking QA 与 rights；同 candidate/idempotency key 返回同 intent。写 COMMITTED.json 内容包含 intent id/candidate ref/package digest，fsync 文件及目录（平台能力需测试），同卷原子 rename staging→release final。不得覆盖已有目录。
4. 单 DB 事务检查 intent、候选当前有效性、final marker 和 digest；登记 publications、更新 catalog（latest pointer/row_version）、记录审计，intent→COMMITTED。若在文件已移动而 DB 未提交的窗口发生撤回/失效，标 ABORTED 并隔离该目录，不得上架。只有 DB committed + 文件完整方可展示为已发布。
5. 启动恢复扫描 PREPARED：staging 存在且 final 不存在→验证并继续；final 存在→验证 marker/digest、授权与当前审批再登记；内容冲突/缺失→QUARANTINED，需要人工处理。已 DB committed 但 bytes 缺失→catalog 标 degraded，禁止导出，提示从备份恢复；不得假装发布成功，不重写既有版本。并发 publish 由唯一约束与 CAS 阻止。
6. `publication approval` 本身存放不可变 review registry 和发布登记所引用的 receipt（避免包自引用循环）；外部导出附审批/最终 receipt 作为附加 sidecar，不改变已批准的 package hash。后续纠错创建 v0002，不编辑 v0001。

## 11. Godot 适配契约

首选 GLB 交换制品，Blender .blend 作为生产编辑源。用户既不必在 Godot 中安装同一套 Builder，也不依赖直接 .blend 导入。采用米制，Blender +Z up、模型面向 -Y；Godot +Y up、面向资产前方 +Z，摄像机前方 -Z，两者不是同一概念。Blender→glTF 的 Y-up 导出应做一次转换；在 layout adapter 使用向量映射 (x,y,z)→(x,z,-y)，旋转以基变换 R' = C R C^-1，非均匀 scale/旋转需用矩阵验证。不得额外对 GLB 全体旋转 “修正” 第二次。由夹具（带 FRONT/UP 标识、不对称体、已知尺寸与碰撞）验证实际 exporter+Godot import; 如 Blender exporter 版本行为不同，依测试更新适配，不改变领域坐标。

### 11.1 导出及引擎验证
- Blender 渲染模型根部 base-center，独立 render nodes/mesh/material，碰撞与 attachment markers 可在资产元数据中记录。GLB 包内纹理自含、无需绝对路径；不应含构建相机、灯光、隐藏参考图或其他资产。
- PBR 基本材质在 glTF 中传输；复杂 Blender shader 节点、程序材质不保证直接导出，必须烘焙/转换可用通道，验证颜色、alpha/双面/culling。UV、纹理边长、LOD profile 与目标平台一致。
- Godot adapter 按已发布版本生成/复制到明确的 `res://assets/<asset_id>/v0001/`（用户指定测试项目）；版本 pin 不覆盖游戏已有资产。GLB import 与碰撞包装 .tscn（或后续生成工具）分离；优先使用可控 wrapper、明确 CollisionShape3D 与空节点 marker，避免依赖某个 importer 后缀的隐式副作用。初版静态 box/convex 适配，复杂碰撞另行设计。角色/动画不在首版。
- Smoke 启动隔离临时项目，用配置的 Godot binary 按其已验证命令行方式导入、实例化、读取 AABB / material / missing resources，检查朝向/比例、碰撞。实际安装路径和 CLI 版本必须探测；截图或 CLI 日志作为 QA evidence，失败不可跳过必需门。
- Phase 07 场景组装读取 SceneLayout：地面与建筑实例分离，原型通过重复 instantiate/可选 MultiMesh（仅适用于同网格材质、无每实例交互要求）复用。根据人工测定尺度放置；参考图 bbox 不能直接当三维坐标。导航、可行走连通性、水平路标、碰撞和视角由关卡验收。项目 game logic 不进入 GLB。

## 12. API 设计（候选 HTTP 契约）

所有业务端点为 `/api/v1`；本地认证 session/CSRF 防护，绑定 loopback；鉴别 human vs worker/service scope，审批只接受 UI 或明确人工 CLI 认证通道。禁止 UI 直接写目录或暴露任意文件读取。分页 cursor、limit（默认 50，上限 200）与过滤，UTC 时间。POST 需 Idempotency-Key（非只读命令），修改 head 要求 If-Match 行版本或 body expected_row_version；不匹配返回 409，不默认覆盖。读文件返回安全 artifact id/hash 内容，不能传任意 OS path。

| Method / path | Request 关键字段 | 响应/前置条件 |
|---|---|---|
| POST /projects | name, target, optional config | 201 project id |
| GET /projects/{id} | — | heads, counts, version |
| POST /projects/{p}/styles/suggest | brief, approved source refs | 202 job |
| POST /projects/{p}/records | kind, entity id or new, base ref, payload, input refs, expected_row_version | 201 new revision/ref（结构+领域合法；服务端分配 revision_id） |
| GET /projects/{p}/records/{kind}/{entity}/revisions/{rev} | — | exact record/ref、etag |
| GET /projects/{p}/records/{kind}/{entity}/history | cursor | revisions、review/QA refs |
| POST /projects/{p}/scenes/generate | style ref, brief, source images, prompt overrides | 202 job；style approved |
| POST /projects/{p}/scenes/{scene}/extract | exact scene ref, parameters | 202 job；scene approved |
| GET /projects/{p}/assets | scene/category/status/priority/search/cursor | candidates 与 published 同时展示但分字段 |
| GET /projects/{p}/assets/{a} | — | spec/reference/plan/revision heads, blockers, timeline |
| POST /projects/{p}/assets/{a}/references/generate | spec ref, view list, anchor ref (when required), prompt | 202 jobs；spec/manifest/anchor gates |
| POST /projects/{p}/assets/{a}/plans/generate | spec/style/references refs, route | 202 job |
| POST /projects/{p}/assets/{a}/build | plan ref, explicit params | 202 job；依赖批准 |
| POST /projects/{p}/assets/{a}/edit-sessions | base revision ref | 201 session + controlled working path/token |
| POST /projects/{p}/assets/{a}/edit-sessions/{s}/submit | base ref, submitted_artifact_id, note, expected version | 202 import/normalize build job；冲突 409 |
| POST /projects/{p}/reviews | gate, target ref, decision, reason, evidence refs, waived_advisory_codes, expected_row_version | 201 review ref；human 授权、valid graph |
| GET /projects/{p}/reviews/inbox | gate/category/status | actionable target refs/exact previews |
| POST /projects/{p}/assets/{a}/release-candidates | asset revision ref, QA/model approval refs | 201 candidate 或 202 preparation job；contract 决定异步统一 |
| POST /projects/{p}/assets/{a}/publish | candidate ref, publication approval ref | 202 publish job |
| GET /projects/{p}/publications/{a}/{version} | — | immutable metadata + package hash |
| GET /projects/{p}/catalog | tags/type/retired/include_history/cursor | published versions only |
| POST /projects/{p}/catalog/{a}/retire | reason, expected_row_version | metadata update；不删除历史 |
| GET /jobs/{job_id} | — | state/attempts/next retry/errors/log refs |
| GET /projects/{p}/jobs | status/type/asset/cursor | job read model |
| POST /jobs/{id}/pause | reason | 202/200 state command |
| POST /jobs/{id}/resume | reason | 200 queue |
| POST /jobs/{id}/cancel | reason | 202 cancel request 或 terminal |
| POST /jobs/{id}/retry | reason, rerun_nonce, expected_row_version | 202 new job；unknown_outcome 禁止默认 retry |
| POST /jobs/{id}/reconcile | evidence, resolution | 200/409；权限限制且须可信 receipt |
| POST /projects/{p}/artifacts/import | multipart, source/right info | 201 verified artifact metadata；size/MIME limits |
| GET /projects/{p}/artifacts/{sha256} | Range optional | streamed bytes，仅 authorized ref |
| POST /projects/{p}/godot/exports | pinned published ref(s), profile id, destination profile | 202 verified export job；S8+ scene layout 可选 |
| GET /health | — | db/store/worker/provider readiness（不返回 secret） |
| GET /projects/{p}/events | cursor/Last-Event-ID | SSE 可选，首版轮询即可；重连从事件游标 |

候选 release prepare 实现时统一为 202 + job_id（小工作量也走持久化），不得设计双重语义。API 层接受用户创建的 style/scene/manifest/spec/reference/plan/layout 草稿；asset_revision、QA、review、release_candidate、published 不能通过通用 records endpoint 伪造，只由专用受权限的 command/worker ingest 创建。Worker gateway 不暴露给一般 UI；internal claim/heartbeat/result 可以本地 IPC/应用调用，字段及 CAS 依第8节。Phase 00 提取附录 C API commands schema，对关键命令独立封装；不会直接实现 OpenAPI 服务。

**例：审批请求**（示意，digest 为占位而非真实内容）：

```json
{
  "gate": "spec",
  "target": {
    "kind": "asset_spec",
    "entity_id": "P05",
    "revision_id": "rev_001",
    "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  },
  "decision": "approve",
  "reason": "尺寸为试点暂定值，保留四个必要组件。",
  "evidence_refs": [],
  "waived_advisory_codes": [],
  "expected_row_version": 4
}
```

服务端根据认证会话确定 actor_id，不信任请求声明的 human 值；服务端分配 decision id。成功 mutation 返回 `{"request_id":"req_001","record_ref":...,"row_version":5}`（JSON 示例中的 ... 仅表示 Ref），异步命令返回 `{"request_id":"req_002","job_id":"job_001","status":"queued"}`。错误 envelope：`{"error":{"code":"STALE_INPUT","message":"输入已修改，请刷新","retryable":false,"details":[]},"request_id":"req_003"}`。400 syntax、401 session、403 permission、404 not found、409 CAS/gate/idempotency、413 size、422 schema/domain validation、429 quota/rate、503 local dependency unavailable。不得泄露密钥、真实 OS 路径、provider 原始敏感响应。GET 无副作用；审核门不通过返回 blockers（code/ref/required gate）。

## 13. 本地部署、Provider 与 UI 设计

### 13.1 macOS 目标方案

- 首选 Mac 上的 Python 虚拟环境（backend）与 Node 前端 dev/build，Blender 单独安装。版本不在本设计里硬锁 latest；Phase 00 记录实际 `python3 --version`、`node --version`、`blender --version`、`godot --version` 可用性，Phase 01 再选并 pin 兼容版本、锁依赖。用户曾使用 Blender 4.5.1 LTS，作为基线候选，不假设本环境具备。
- 本地 Web + API 绑定 127.0.0.1（建议开发 port 8766，可配置以避开已有工具端口），未来可通过 app launcher；仅一个 orchestrator active per data root，通过 lock + DB lease 防止重复。启动执行 schema version check、store hash/read/write/free space、recover intents/jobs、Blender/Godot capability probe。
- 配置项：GAS_DATA_ROOT、GAS_BLENDER_BIN、GAS_GODOT_BIN、AI provider/model per role、max_image_jobs、max_blender_jobs、timeouts、budget、proxy（按用户本机实际需要，如 Git/外部 API 代理分别设置）、render profile；secret 使用 OS Keychain 或本地 .env（gitignore，最少权限），不存 DB 日志、不传给 Blender。
- 生产数据不默认存入 iCloud/Dropbox 同步活动目录；本地磁盘空间预检、定期备份与恢复。发布后可按用户指定复制备份至其他磁盘。Phase 01 定义 start/stop 命令、health 与恢复演练，不在 Phase 00 启动服务。
- Localhost 亦不等于可信：同源或严格 CORS/CSRF，upload limits，文件 MIME 验证，安全路径，最小权限、无 shell interpolation，无外网监听。复杂 3D 输入可有恶意 payload，禁自动执行脚本；必要时用独立 OS 用户或更强隔离执行。

### 13.2 Provider Gateway

Ports：StyleAdvisor/SceneGenerator/AssetExtractor/ViewGenerator/ModelPlanner/VisualReviewer/External3DGenerator（可选）。统一 request：project/subject、approved/pinned refs、full prompt、input artifact hashes、schema_version、mime limits、seed if supported、deadline、idempotency/correlation id。统一 result：provider name/model/version（如可用）、request id、state known/unknown、payload/artifacts、usage/cost、safe error。LLM structured result 先验证再入库；遇到不符合 schema 不自动修改已批准输入；provider 不能直接修改 domain。空 mock 可用于 Phase 01 契约/测试；真实 provider 无法连接时显式不可用，禁止 mock 假成功。模型 ID 从配置/API 实测后选择，不由旧视频名称假定。所有发给第三方的源图须由用户授权；守住来源、隐私与预算。

### 13.3 UI 信息架构（未来实现）

1. Project 首页：场景、生产进度、blocked/待审核计数、成本，保持真实状态。
2. Style editor：色板、参考、参数、版本 diff 与人工批准。
3. Scene gallery：候选/approved 参考图、prompt 编辑、重绘/上传、选版。
4. Asset extraction：源图可缩放 bbox、清单与原型/实例切换、合并拆分、观察/推断、规格编辑。
5. Asset detail：source/anchor/front/right/top 并列、模型计划可编辑但需重新验证、结构化 diff、生产记录。
6. Review inbox：原图与 Blender render/可交互 GLB、按阻断问题筛选、人工修改/退回/批准，清晰显示版本/hash 与 stale。
7. Jobs：队列状态、attempt、重试、暂停/取消、错误、成本；关闭 UI 不丢任务。
8. Asset Library：仅正式发布模型、预览、筛选、版本/来源、导出；与草稿明确区分。

## 14. 架构不变量及测试策略

| ID | 不变量 | 验证方法 |
|---|---|---|
| INV-01 | 人工批准唯一；AI/worker 不得 approve/revoke/publish bypass | 权限 negative test，伪造 actor 被拒 |
| INV-02 | 已发布版本及 immutable revision 不可覆盖/删除 | hash before/after、唯一版号 |
| INV-03 | 每个批准绑定 target ref/hash + gate + evidence | 改任一输入或 target 后旧批准不生效 |
| INV-04 | 每个 job pin 输入、仅有效依赖执行 | stale job fenced、DAG cycle blocked |
| INV-05 | asset 级工件隔离，重复实例不重复建模 | 两资产失败隔离，实例都引用同 asset |
| INV-06 | 半成品、失败、未知结果不进入 published | 阻断 QA/无 approval/文件缺失的 publish 测试 |
| INV-07 | 手工编辑永不被自动覆盖 | edit base 不变、生成分支、冲突 409 |
| INV-08 | exactly-once logical commit，attempt 可多次 | 重复 command/worker late result/lease expiry |
| INV-09 | 不清楚外部结果不盲目重发 | timeout→unknown_outcome，人工 reconcile |
| INV-10 | 工件安全路径、hash/bytes、来源权利 | traversal/symlink/tamper/unknown rights 阻断 |
| INV-11 | DB/index 与 FS 发布一致、可恢复 | crash before/after rename、DB commit/restart |
| INV-12 | 引擎适配只转换一次、独立 GLB 可读 | 非对称夹具 Godot reimport + bounds |
| INV-13 | 可配置预算、provider 不越审批和 secret 边界 | cost cap、redacted logs、no key in worker |
| INV-14 | schema/DSL 不允许隐式逃逸或未知指令 | validator invalid fixtures、registry checks |
| INV-15 | 已发布与草稿并存，修订不自动升级游戏资产 | layout pinned v1，v2 发布时间不波及 |
| INV-16 | 技术报告/视觉建议不等于人审 | valid QA 但未 approve -> blocked |

测试分层：contract（JSON Schema + fixtures、schema migration）、domain（转移矩阵/review/lineage）、application（并发 CAS、budget、authorize、幂等）、infra（SQLite crash recovery、artifact path/byte/publish）、Builder unit（每 op 几何/材料/尺度）、integration（真实 Blender CLI roundtrip、真实 Godot test import）、E2E（人审、手动 .blend edit、重启恢复、回退）、性能/预算（批次时长、RAM、磁盘、API 花费）。测试不使用真实用户数据或收费 credentials；provider 用录制的授权 fixtures/mock，真实调用须显式测试配置与用户同意。所有门禁失败必须有可读诊断。Phase 00 只运行契约校验，不把契约测试视为 runtime 验证。

## 15. 分阶段路线与验收标准

| Phase | 目标/范围 | 退出条件（必须提供证据） |
|---|---|---|
| 00 设计基线 | ADR、领域、schema、状态机、API I/O、目录、fixture、试点矩阵 | 人工批准设计；schema 校验、正/负 fixtures、决策与未决项记录；无 runtime/付费调用 |
| 01 最小真实闭环 | 本地 CLI/API 最小控制、SQLite queue、人工规格 + 最简单已注册 Builder、preview QA → approve → publish | P05 售货机真实 .blend/.glb；复导入+Godot smoke；reject/修订/重启恢复；未审/错 lease/错误 hash 发布被拒；手工 edit 保护；实际工具证据 |
| 02 S1/S2 | style + scene 管理、Provider adapter、上传/生成、审核 | 不依赖云就能上传图；真实调用需许可；scene/style 新修订不污染历史；prompt/version/usage 追踪 |
| 03 S3/S4A/B | 资产抽取/去重、bbox、anchor 多视图、审批 | Sakura 试点原型/实例、观察/推断分离；能手改 spec/单视图；未批准不能 build；失败独立恢复 |
| 04 S4C/S5 | DSL candidate 与 Builder 增强，建筑、路灯、铁路模块、植被试验 | 3类以上真实资产；unsupported 闭锁、可复用、布置比例一致；不合格返工；DSL 扩展有实测证据 |
| 05 S6 | 技术 QA 完整、视觉模型 advisory、GUI 人工编辑 | 断纹理/超面/错轴失败样例；视觉&人审分开；新 manual rev 重新 QA；旧已发布不变 |
| 06 S7 批量库 | 任务并发/恢复、预算、目录与资产复用/发布 | ≥10 个已批准资产（不要求全 70），job 失败隔离；publish crash recovery 各窗口；搜索/导出/同名版本；备份与恢复可复核 |
| 07 可选引擎布局 | scene_layout、Godot wrapper/碰撞/导航 | 复用独立 published assets 构成小街区；实际 Godot 检查朝向、碰撞、通行、版本 pin，不宣称自动还原整图 |

Phase 01 优先 P05 红色售货机（简单硬表面），随后 P03 街灯、B01 咖啡馆（复杂组件）、S03 铁轨模块/十字路口、V01 樱树（程序化有机）；是否高质量取决于试点，不预先承诺。使用来源：之前生成的《樱花小镇春日街景.png》及资产分解 Markdown 清单（70 个候选、可选视图）；原图仅作项目参考，数字和尺寸非测量。Phase 00 不需要实际图像生成、模型产物或付费。

### 15.1 未决项 / 必须人工确认

| 问题 | 默认建议 | 决定时机 |
|---|---|---|
| 最低目标设备与帧预算 | Godot 4 static 3D，小型街区，预算 spec 可配置 | Phase 01 前 |
| Blender/Godot/Python/Node 精确版本 | 探测 Mac；固定可用基线而非 latest | Phase 01 前 |
| image/LLM/3D provider 及 API 成本 | adapter configurable；不假定特定 model ID | Phase 02/03 前 |
| 是否所有资产四视图 | 建筑默认 4，简单摆件按 spec，手工确认 | Phase 03 |
| roof/window/vegetation DSL 细节 | Candidate，pilot 后确认 | Phase 04 |
| 真实商业素材来源许可 | 各资产记录权利证据；不明则阻断 | 每次发布前 |
| 备份位置与容量 | 本地独立卷、用户决定；只在实施时设定 | Phase 01 前 |
| 多人协同与远程渲染 | 暂不做，后续重新设计认证/存储和锁 | 未来 |

## 16. 参考官方资料与验证边界

- Blender CLI 参数：<https://docs.blender.org/manual/en/5.0/advanced/command_line/arguments.html>（后台脚本、autoexec 和退出码；实际 4.5.x/已安装版本须实测）
- Godot 官方 3D 格式：<https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/available_formats.html>（GLB/glTF 及 .blend 导入）
- Godot 模型方向说明：<https://docs.godotengine.org/en/latest/tutorials/assets_pipeline/importing_3d_scenes/model_export_considerations.html>（资产前方与相机前方区别；latest 文档仅用于轴约定，目标版本必须实测）
- SQLite WAL：<https://www.sqlite.org/wal.html>（单机器一写者/WAL 约束）

以上截至 2026-12-22 的架构设计参考，不是实际本机安装或构建证据。附录 A/C/D Schema 结构与示例经校验；Builder 能力、AI 质量、GPU/性能、Godot 导入均未实际运行。附录 A/B/C/D 是候选契约，实际 Phase 00 repository 文件需要由 Codex 按伴随规范提取与校订，不是已创建仓库。

## 附录 A — 可提取的 JSON Schema v0.1（单一完整 JSON 对象）

将下列完整代码块保存为 `contracts/v0.1/domain.schema.json`；使用 Draft202012Validator + FormatChecker。JSON Schema 管结构、域层管跨记录/状态/批准；不允许把 placeholder fixture 当有效批准。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "urn:game-asset-studio:contracts:0.1",
  "title": "Game Asset Studio candidate domain contracts",
  "description": "Draft structural contracts. Relational invariants and state transition checks belong to application/domain validation.",
  "oneOf": [
    {
      "$ref": "#/$defs/Project"
    },
    {
      "$ref": "#/$defs/BuildJob"
    },
    {
      "$ref": "#/$defs/StyleProfileRecord"
    },
    {
      "$ref": "#/$defs/SceneReferenceRecord"
    },
    {
      "$ref": "#/$defs/AssetManifestRecord"
    },
    {
      "$ref": "#/$defs/AssetSpecRecord"
    },
    {
      "$ref": "#/$defs/ReferenceSetRecord"
    },
    {
      "$ref": "#/$defs/ModelPlanRecord"
    },
    {
      "$ref": "#/$defs/AssetRevisionRecord"
    },
    {
      "$ref": "#/$defs/QAReportRecord"
    },
    {
      "$ref": "#/$defs/ReviewDecisionRecord"
    },
    {
      "$ref": "#/$defs/ReleaseCandidateRecord"
    },
    {
      "$ref": "#/$defs/PublishedAssetRecord"
    },
    {
      "$ref": "#/$defs/SceneLayoutRecord"
    }
  ],
  "$defs": {
    "Id": {
      "type": "string",
      "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
    },
    "Ref": {
      "type": "object",
      "properties": {
        "kind": {
          "enum": [
            "style_profile",
            "scene_reference",
            "asset_manifest",
            "asset_spec",
            "reference_set",
            "model_plan",
            "asset_revision",
            "qa_report",
            "review_decision",
            "release_candidate",
            "published_asset",
            "scene_layout"
          ]
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "content_sha256": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        }
      },
      "required": [
        "kind",
        "entity_id",
        "revision_id",
        "content_sha256"
      ],
      "additionalProperties": false
    },
    "Artifact": {
      "type": "object",
      "properties": {
        "role": {
          "type": "string",
          "minLength": 1,
          "maxLength": 80
        },
        "relative_path": {
          "type": "string",
          "minLength": 1,
          "maxLength": 240,
          "pattern": "^(?!/)(?!.*(?:^|/)\\.\\.?(?:/|$))(?!.*[\\\\:\\u0000-\\u001f])[^/]+(?:/[^/]+)*$"
        },
        "sha256": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "bytes": {
          "type": "integer",
          "minimum": 1
        },
        "mime": {
          "type": "string",
          "minLength": 1,
          "maxLength": 120
        }
      },
      "required": [
        "role",
        "relative_path",
        "sha256",
        "bytes",
        "mime"
      ],
      "additionalProperties": false
    },
    "Provenance": {
      "type": "object",
      "properties": {
        "source_type": {
          "enum": [
            "user",
            "generated",
            "licensed",
            "procedural",
            "manual_edit",
            "imported"
          ]
        },
        "source_label": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "rights": {
          "enum": [
            "owned",
            "licensed",
            "review_required",
            "prohibited"
          ]
        },
        "evidence": {
          "type": "array",
          "items": {
            "type": "string",
            "minLength": 1,
            "maxLength": 2048
          },
          "minItems": 0
        },
        "provider": {
          "anyOf": [
            {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            {
              "type": "null"
            }
          ]
        },
        "model": {
          "anyOf": [
            {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            {
              "type": "null"
            }
          ]
        },
        "prompt_sha256": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[0-9a-f]{64}$"
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "source_type",
        "source_label",
        "rights",
        "evidence",
        "provider",
        "model",
        "prompt_sha256"
      ],
      "additionalProperties": false
    },
    "Project": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "name": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "target": {
          "const": "godot4"
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "style_head": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "row_version": {
          "type": "integer",
          "minimum": 0
        }
      },
      "required": [
        "schema_version",
        "project_id",
        "name",
        "target",
        "created_at",
        "style_head",
        "row_version"
      ],
      "additionalProperties": false
    },
    "Category": {
      "enum": [
        "building",
        "vegetation",
        "prop",
        "infrastructure",
        "vehicle",
        "character",
        "ground",
        "other"
      ]
    },
    "StyleProfile": {
      "type": "object",
      "properties": {
        "name": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "art_direction": {
          "type": "string",
          "minLength": 1,
          "maxLength": 4000
        },
        "negative_constraints": {
          "type": "array",
          "items": {
            "type": "string",
            "minLength": 1,
            "maxLength": 512
          },
          "minItems": 1
        },
        "palette": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^#[0-9a-fA-F]{6}$"
          },
          "minItems": 1,
          "maxItems": 24
        },
        "geometry_style": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "material_style": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "character_heads": {
          "anyOf": [
            {
              "type": "number",
              "minimum": 1,
              "maximum": 10
            },
            {
              "type": "null"
            }
          ]
        },
        "camera": {
          "type": "object",
          "properties": {
            "pitch_degrees": {
              "type": "number",
              "minimum": 0,
              "maximum": 90
            },
            "yaw_degrees": {
              "type": "number",
              "minimum": -180,
              "maximum": 180
            },
            "projection": {
              "enum": [
                "orthographic",
                "perspective"
              ]
            }
          },
          "required": [
            "pitch_degrees",
            "yaw_degrees",
            "projection"
          ],
          "additionalProperties": false
        },
        "unit": {
          "const": "m"
        },
        "target": {
          "const": "godot4"
        },
        "budgets": {
          "type": "array",
          "items": {
            "type": "object",
            "properties": {
              "category": {
                "$ref": "#/$defs/Category"
              },
              "max_triangles": {
                "type": "integer",
                "minimum": 1
              },
              "max_texture_edge": {
                "type": "integer",
                "minimum": 1,
                "maximum": 8192
              },
              "lod_required": {
                "type": "boolean"
              }
            },
            "required": [
              "category",
              "max_triangles",
              "max_texture_edge",
              "lod_required"
            ],
            "additionalProperties": false
          },
          "minItems": 1
        },
        "reference_images": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Artifact"
          },
          "minItems": 0
        }
      },
      "required": [
        "name",
        "art_direction",
        "negative_constraints",
        "palette",
        "geometry_style",
        "material_style",
        "character_heads",
        "camera",
        "unit",
        "target",
        "budgets",
        "reference_images"
      ],
      "additionalProperties": false
    },
    "SceneReference": {
      "type": "object",
      "properties": {
        "style": {
          "$ref": "#/$defs/Ref"
        },
        "title": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "prompt": {
          "type": "string",
          "minLength": 1,
          "maxLength": 16000
        },
        "negative_prompt": {
          "type": "string",
          "minLength": 0,
          "maxLength": 10000
        },
        "image": {
          "$ref": "#/$defs/Artifact"
        },
        "width_px": {
          "type": "integer",
          "minimum": 1
        },
        "height_px": {
          "type": "integer",
          "minimum": 1
        },
        "provenance": {
          "$ref": "#/$defs/Provenance"
        }
      },
      "required": [
        "style",
        "title",
        "prompt",
        "negative_prompt",
        "image",
        "width_px",
        "height_px",
        "provenance"
      ],
      "additionalProperties": false
    },
    "Region": {
      "type": "object",
      "properties": {
        "image_sha256": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "bbox_xywh_norm": {
          "type": "array",
          "items": {
            "type": "number",
            "minimum": 0,
            "maximum": 1
          },
          "minItems": 4,
          "maxItems": 4
        },
        "occlusion": {
          "enum": [
            "none",
            "partial",
            "heavy",
            "cropped",
            "unknown"
          ]
        },
        "confidence": {
          "enum": [
            "high",
            "medium",
            "low"
          ]
        },
        "observed": {
          "type": "string",
          "minLength": 1,
          "maxLength": 4000
        },
        "inferred": {
          "type": "array",
          "items": {
            "type": "string",
            "minLength": 1,
            "maxLength": 1000
          },
          "minItems": 0
        }
      },
      "required": [
        "image_sha256",
        "bbox_xywh_norm",
        "occlusion",
        "confidence",
        "observed",
        "inferred"
      ],
      "additionalProperties": false
    },
    "AssetDefinition": {
      "type": "object",
      "properties": {
        "asset_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "name": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "category": {
          "$ref": "#/$defs/Category"
        },
        "spec": {
          "$ref": "#/$defs/Ref"
        },
        "priority": {
          "enum": [
            "P0",
            "P1",
            "P2"
          ]
        },
        "disposition": {
          "enum": [
            "include",
            "defer",
            "exclude"
          ]
        },
        "variant_of": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "asset_id",
        "name",
        "category",
        "spec",
        "priority",
        "disposition",
        "variant_of"
      ],
      "additionalProperties": false
    },
    "AssetInstance": {
      "type": "object",
      "properties": {
        "instance_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "asset_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "region": {
          "$ref": "#/$defs/Region"
        },
        "estimated_transform": {
          "anyOf": [
            {
              "type": "object",
              "properties": {
                "position_m": {
                  "type": "array",
                  "items": {
                    "type": "number"
                  },
                  "minItems": 3,
                  "maxItems": 3
                },
                "rotation_deg_xyz": {
                  "type": "array",
                  "items": {
                    "type": "number"
                  },
                  "minItems": 3,
                  "maxItems": 3
                },
                "scale_xyz": {
                  "type": "array",
                  "items": {
                    "type": "number",
                    "exclusiveMinimum": 0
                  },
                  "minItems": 3,
                  "maxItems": 3
                }
              },
              "required": [
                "position_m",
                "rotation_deg_xyz",
                "scale_xyz"
              ],
              "additionalProperties": false
            },
            {
              "type": "null"
            }
          ]
        },
        "confidence": {
          "enum": [
            "high",
            "medium",
            "low"
          ]
        }
      },
      "required": [
        "instance_id",
        "asset_id",
        "region",
        "estimated_transform",
        "confidence"
      ],
      "additionalProperties": false
    },
    "AssetManifest": {
      "type": "object",
      "properties": {
        "scene": {
          "$ref": "#/$defs/Ref"
        },
        "definitions": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/AssetDefinition"
          },
          "minItems": 1
        },
        "instances": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/AssetInstance"
          },
          "minItems": 0
        }
      },
      "required": [
        "scene",
        "definitions",
        "instances"
      ],
      "additionalProperties": false
    },
    "AssetSpec": {
      "type": "object",
      "properties": {
        "asset_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "name": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "category": {
          "$ref": "#/$defs/Category"
        },
        "style": {
          "$ref": "#/$defs/Ref"
        },
        "scene": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "regions": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Region"
          },
          "minItems": 0
        },
        "observations": {
          "type": "array",
          "items": {
            "type": "string",
            "minLength": 1,
            "maxLength": 512
          },
          "minItems": 1
        },
        "inferences": {
          "type": "array",
          "items": {
            "type": "string",
            "minLength": 1,
            "maxLength": 512
          },
          "minItems": 0
        },
        "dimensions_m": {
          "type": "object",
          "properties": {
            "width": {
              "type": "number",
              "minimum": 0.001,
              "maximum": 10000
            },
            "depth": {
              "type": "number",
              "minimum": 0.001,
              "maximum": 10000
            },
            "height": {
              "type": "number",
              "minimum": 0.001,
              "maximum": 10000
            },
            "tolerance_fraction": {
              "type": "number",
              "minimum": 0,
              "maximum": 0.5
            },
            "basis": {
              "enum": [
                "estimated",
                "measured",
                "authored"
              ]
            }
          },
          "required": [
            "width",
            "depth",
            "height",
            "tolerance_fraction",
            "basis"
          ],
          "additionalProperties": false
        },
        "required_components": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
          },
          "minItems": 1
        },
        "excluded_components": {
          "type": "array",
          "items": {
            "type": "string",
            "minLength": 1,
            "maxLength": 512
          },
          "minItems": 0
        },
        "reference_views": {
          "type": "array",
          "items": {
            "enum": [
              "original",
              "front",
              "right",
              "back",
              "left",
              "top",
              "bottom"
            ]
          },
          "minItems": 0,
          "maxItems": 7
        },
        "reference_mode": {
          "enum": [
            "generate",
            "uploaded",
            "not_required"
          ]
        },
        "build_route": {
          "enum": [
            "procedural",
            "external_3d",
            "manual"
          ]
        },
        "triangle_budget": {
          "type": "integer",
          "minimum": 1
        },
        "texture_max_edge": {
          "type": "integer",
          "minimum": 1,
          "maximum": 8192
        },
        "collision_policy": {
          "enum": [
            "none",
            "box",
            "convex",
            "custom"
          ]
        },
        "lod_required": {
          "type": "boolean"
        },
        "origin": {
          "const": "base_center"
        },
        "orientation": {
          "const": "blender_z_up_front_minus_y"
        },
        "provenance": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Provenance"
          },
          "minItems": 1
        }
      },
      "required": [
        "asset_id",
        "name",
        "category",
        "style",
        "scene",
        "regions",
        "observations",
        "inferences",
        "dimensions_m",
        "required_components",
        "excluded_components",
        "reference_views",
        "reference_mode",
        "build_route",
        "triangle_budget",
        "texture_max_edge",
        "collision_policy",
        "lod_required",
        "origin",
        "orientation",
        "provenance"
      ],
      "additionalProperties": false
    },
    "ReferenceSet": {
      "type": "object",
      "properties": {
        "spec": {
          "$ref": "#/$defs/Ref"
        },
        "style": {
          "$ref": "#/$defs/Ref"
        },
        "background": {
          "type": "string",
          "pattern": "^#[0-9a-fA-F]{6}$"
        },
        "views": {
          "type": "array",
          "items": {
            "type": "object",
            "properties": {
              "view": {
                "enum": [
                  "original",
                  "front",
                  "right",
                  "back",
                  "left",
                  "top",
                  "bottom"
                ]
              },
              "image": {
                "$ref": "#/$defs/Artifact"
              },
              "source_anchor_sha256": {
                "anyOf": [
                  {
                    "type": "string",
                    "pattern": "^[0-9a-f]{64}$"
                  },
                  {
                    "type": "null"
                  }
                ]
              },
              "provenance": {
                "$ref": "#/$defs/Provenance"
              }
            },
            "required": [
              "view",
              "image",
              "source_anchor_sha256",
              "provenance"
            ],
            "additionalProperties": false
          },
          "minItems": 1,
          "maxItems": 7
        }
      },
      "required": [
        "spec",
        "style",
        "background",
        "views"
      ],
      "additionalProperties": false
    },
    "MaterialSpec": {
      "type": "object",
      "properties": {
        "material_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "base_color": {
          "type": "string",
          "pattern": "^#[0-9a-fA-F]{6}$"
        },
        "roughness": {
          "type": "number",
          "minimum": 0,
          "maximum": 1
        },
        "metallic": {
          "type": "number",
          "minimum": 0,
          "maximum": 1
        },
        "alpha_mode": {
          "enum": [
            "opaque",
            "mask",
            "blend"
          ]
        },
        "base_color_texture": {
          "anyOf": [
            {
              "$ref": "#/$defs/Artifact"
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "material_id",
        "base_color",
        "roughness",
        "metallic",
        "alpha_mode",
        "base_color_texture"
      ],
      "additionalProperties": false
    },
    "Operation": {
      "oneOf": [
        {
          "type": "object",
          "properties": {
            "op_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "op": {
              "const": "box"
            },
            "component_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "material_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "location_m": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "rotation_deg_xyz": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "params": {
              "type": "object",
              "properties": {
                "size_m": {
                  "type": "array",
                  "items": {
                    "type": "number",
                    "exclusiveMinimum": 0
                  },
                  "minItems": 3,
                  "maxItems": 3
                }
              },
              "required": [
                "size_m"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "op_id",
            "op",
            "component_id",
            "material_id",
            "location_m",
            "rotation_deg_xyz",
            "params"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "op_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "op": {
              "const": "cylinder"
            },
            "component_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "material_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "location_m": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "rotation_deg_xyz": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "params": {
              "type": "object",
              "properties": {
                "radius_m": {
                  "type": "number",
                  "minimum": 0.001,
                  "maximum": 1000
                },
                "height_m": {
                  "type": "number",
                  "minimum": 0.001,
                  "maximum": 1000
                },
                "segments": {
                  "type": "integer",
                  "minimum": 3,
                  "maximum": 128
                }
              },
              "required": [
                "radius_m",
                "height_m",
                "segments"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "op_id",
            "op",
            "component_id",
            "material_id",
            "location_m",
            "rotation_deg_xyz",
            "params"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "op_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "op": {
              "const": "gable_roof"
            },
            "component_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "material_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "location_m": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "rotation_deg_xyz": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "params": {
              "type": "object",
              "properties": {
                "width_m": {
                  "type": "number",
                  "minimum": 0.001,
                  "maximum": 1000
                },
                "depth_m": {
                  "type": "number",
                  "minimum": 0.001,
                  "maximum": 1000
                },
                "rise_m": {
                  "type": "number",
                  "minimum": 0.001,
                  "maximum": 1000
                },
                "overhang_m": {
                  "type": "number",
                  "minimum": 0,
                  "maximum": 5
                }
              },
              "required": [
                "width_m",
                "depth_m",
                "rise_m",
                "overhang_m"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "op_id",
            "op",
            "component_id",
            "material_id",
            "location_m",
            "rotation_deg_xyz",
            "params"
          ],
          "additionalProperties": false
        },
        {
          "type": "object",
          "properties": {
            "op_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "op": {
              "const": "window_grid"
            },
            "component_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "material_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "location_m": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "rotation_deg_xyz": {
              "type": "array",
              "items": {
                "type": "number"
              },
              "minItems": 3,
              "maxItems": 3
            },
            "params": {
              "type": "object",
              "properties": {
                "panel_size_m": {
                  "type": "array",
                  "items": {
                    "type": "number",
                    "exclusiveMinimum": 0
                  },
                  "minItems": 3,
                  "maxItems": 3
                },
                "columns": {
                  "type": "integer",
                  "minimum": 1,
                  "maximum": 32
                },
                "rows": {
                  "type": "integer",
                  "minimum": 1,
                  "maximum": 32
                },
                "spacing_m": {
                  "type": "array",
                  "items": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 100
                  },
                  "minItems": 2,
                  "maxItems": 2
                },
                "frame_width_m": {
                  "type": "number",
                  "minimum": 0.001,
                  "maximum": 1
                }
              },
              "required": [
                "panel_size_m",
                "columns",
                "rows",
                "spacing_m",
                "frame_width_m"
              ],
              "additionalProperties": false
            }
          },
          "required": [
            "op_id",
            "op",
            "component_id",
            "material_id",
            "location_m",
            "rotation_deg_xyz",
            "params"
          ],
          "additionalProperties": false
        }
      ]
    },
    "ModelPlan": {
      "type": "object",
      "properties": {
        "spec": {
          "$ref": "#/$defs/Ref"
        },
        "style": {
          "$ref": "#/$defs/Ref"
        },
        "references": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "dsl_version": {
          "const": "0.1-candidate"
        },
        "route": {
          "enum": [
            "procedural",
            "external_3d",
            "manual"
          ]
        },
        "builder_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "builder_version": {
          "anyOf": [
            {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            {
              "type": "null"
            }
          ]
        },
        "seed": {
          "type": "integer",
          "minimum": 0,
          "maximum": 2147483647
        },
        "materials": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/MaterialSpec"
          },
          "minItems": 0
        },
        "operations": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Operation"
          },
          "minItems": 0,
          "maxItems": 512
        },
        "external_input": {
          "anyOf": [
            {
              "$ref": "#/$defs/Artifact"
            },
            {
              "type": "null"
            }
          ]
        },
        "notes": {
          "type": "string",
          "minLength": 0,
          "maxLength": 4000
        }
      },
      "required": [
        "spec",
        "style",
        "references",
        "dsl_version",
        "route",
        "builder_id",
        "builder_version",
        "seed",
        "materials",
        "operations",
        "external_input",
        "notes"
      ],
      "additionalProperties": false
    },
    "AssetRevision": {
      "type": "object",
      "properties": {
        "asset_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "spec": {
          "$ref": "#/$defs/Ref"
        },
        "plan": {
          "$ref": "#/$defs/Ref"
        },
        "build_job_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "attempt_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "origin": {
          "enum": [
            "generated",
            "manual_edit",
            "imported"
          ]
        },
        "parent_model": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "artifacts": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Artifact"
          },
          "minItems": 2
        },
        "builder_fingerprint": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "manual_note": {
          "anyOf": [
            {
              "type": "string",
              "minLength": 1,
              "maxLength": 4000
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "asset_id",
        "spec",
        "plan",
        "build_job_id",
        "attempt_id",
        "origin",
        "parent_model",
        "artifacts",
        "builder_fingerprint",
        "manual_note"
      ],
      "additionalProperties": false
    },
    "QAReport": {
      "type": "object",
      "properties": {
        "target": {
          "$ref": "#/$defs/Ref"
        },
        "qa_kind": {
          "enum": [
            "technical",
            "visual",
            "godot_smoke"
          ]
        },
        "tool_version": {
          "type": "string",
          "minLength": 1,
          "maxLength": 512
        },
        "checks": {
          "type": "array",
          "items": {
            "type": "object",
            "properties": {
              "code": {
                "type": "string",
                "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
              },
              "result": {
                "enum": [
                  "pass",
                  "fail",
                  "warn",
                  "not_applicable"
                ]
              },
              "severity": {
                "enum": [
                  "blocking",
                  "advisory"
                ]
              },
              "observed": {
                "type": "string",
                "minLength": 1,
                "maxLength": 4000
              },
              "expected": {
                "type": "string",
                "minLength": 1,
                "maxLength": 4000
              },
              "evidence": {
                "type": "array",
                "items": {
                  "$ref": "#/$defs/Artifact"
                },
                "minItems": 0
              }
            },
            "required": [
              "code",
              "result",
              "severity",
              "observed",
              "expected",
              "evidence"
            ],
            "additionalProperties": false
          },
          "minItems": 1
        },
        "summary": {
          "type": "string",
          "minLength": 1,
          "maxLength": 4000
        }
      },
      "required": [
        "target",
        "qa_kind",
        "tool_version",
        "checks",
        "summary"
      ],
      "additionalProperties": false
    },
    "ReviewDecision": {
      "type": "object",
      "properties": {
        "target": {
          "$ref": "#/$defs/Ref"
        },
        "gate": {
          "enum": [
            "style",
            "scene",
            "manifest",
            "spec",
            "anchor",
            "references",
            "plan",
            "model",
            "publication"
          ]
        },
        "actor": {
          "enum": [
            "human",
            "automation"
          ]
        },
        "actor_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "decision": {
          "enum": [
            "approve",
            "reject",
            "request_changes",
            "revoke"
          ]
        },
        "reason": {
          "type": "string",
          "minLength": 1,
          "maxLength": 4000
        },
        "evidence_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "waived_advisory_codes": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
          },
          "minItems": 0
        },
        "supersedes": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "target",
        "gate",
        "actor",
        "actor_id",
        "decision",
        "reason",
        "evidence_refs",
        "waived_advisory_codes",
        "supersedes"
      ],
      "additionalProperties": false
    },
    "ReleaseCandidate": {
      "type": "object",
      "properties": {
        "asset_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "proposed_version": {
          "type": "integer",
          "minimum": 1
        },
        "asset_revision": {
          "$ref": "#/$defs/Ref"
        },
        "model_approval": {
          "$ref": "#/$defs/Ref"
        },
        "technical_qa": {
          "$ref": "#/$defs/Ref"
        },
        "visual_qa": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "godot_qa": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "package_sha256": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "manifest": {
          "$ref": "#/$defs/Artifact"
        },
        "artifacts": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Artifact"
          },
          "minItems": 2
        },
        "provenance": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Provenance"
          },
          "minItems": 1
        }
      },
      "required": [
        "asset_id",
        "proposed_version",
        "asset_revision",
        "model_approval",
        "technical_qa",
        "visual_qa",
        "godot_qa",
        "package_sha256",
        "manifest",
        "artifacts",
        "provenance"
      ],
      "additionalProperties": false
    },
    "PublishedAsset": {
      "type": "object",
      "properties": {
        "candidate": {
          "$ref": "#/$defs/Ref"
        },
        "asset_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "version": {
          "type": "integer",
          "minimum": 1
        },
        "asset_revision": {
          "$ref": "#/$defs/Ref"
        },
        "model_approval": {
          "$ref": "#/$defs/Ref"
        },
        "technical_qa": {
          "$ref": "#/$defs/Ref"
        },
        "visual_qa": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "godot_qa": {
          "anyOf": [
            {
              "$ref": "#/$defs/Ref"
            },
            {
              "type": "null"
            }
          ]
        },
        "publish_approval": {
          "$ref": "#/$defs/Ref"
        },
        "package_sha256": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "manifest": {
          "$ref": "#/$defs/Artifact"
        },
        "package_dir": {
          "type": "string",
          "minLength": 1,
          "maxLength": 240,
          "pattern": "^(?!/)(?!.*(?:^|/)\\.\\.?(?:/|$))(?!.*[\\\\:\\u0000-\\u001f])[^/]+(?:/[^/]+)*$"
        },
        "artifacts": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Artifact"
          },
          "minItems": 2
        },
        "provenance": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Provenance"
          },
          "minItems": 1
        }
      },
      "required": [
        "candidate",
        "asset_id",
        "version",
        "asset_revision",
        "model_approval",
        "technical_qa",
        "visual_qa",
        "godot_qa",
        "publish_approval",
        "package_sha256",
        "manifest",
        "package_dir",
        "artifacts",
        "provenance"
      ],
      "additionalProperties": false
    },
    "SceneLayout": {
      "type": "object",
      "properties": {
        "scene": {
          "$ref": "#/$defs/Ref"
        },
        "unit": {
          "const": "m"
        },
        "coordinate_space": {
          "const": "blender_z_up_front_minus_y"
        },
        "instances": {
          "type": "array",
          "items": {
            "type": "object",
            "properties": {
              "instance_id": {
                "type": "string",
                "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
              },
              "published_asset": {
                "$ref": "#/$defs/Ref"
              },
              "position_m": {
                "type": "array",
                "items": {
                  "type": "number"
                },
                "minItems": 3,
                "maxItems": 3
              },
              "rotation_deg_xyz": {
                "type": "array",
                "items": {
                  "type": "number"
                },
                "minItems": 3,
                "maxItems": 3
              },
              "scale_xyz": {
                "type": "array",
                "items": {
                  "type": "number",
                  "exclusiveMinimum": 0
                },
                "minItems": 3,
                "maxItems": 3
              }
            },
            "required": [
              "instance_id",
              "published_asset",
              "position_m",
              "rotation_deg_xyz",
              "scale_xyz"
            ],
            "additionalProperties": false
          },
          "minItems": 1
        }
      },
      "required": [
        "scene",
        "unit",
        "coordinate_space",
        "instances"
      ],
      "additionalProperties": false
    },
    "JobAttempt": {
      "type": "object",
      "properties": {
        "attempt_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "fence": {
          "type": "integer",
          "minimum": 1
        },
        "worker_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "started_at": {
          "type": "string",
          "format": "date-time"
        },
        "finished_at": {
          "anyOf": [
            {
              "type": "string",
              "format": "date-time"
            },
            {
              "type": "null"
            }
          ]
        },
        "lease_expires_at": {
          "type": "string",
          "format": "date-time"
        },
        "result": {
          "enum": [
            "running",
            "succeeded",
            "failed",
            "cancelled",
            "lost",
            "unknown_outcome"
          ]
        },
        "error_code": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "provider_request_id": {
          "anyOf": [
            {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            {
              "type": "null"
            }
          ]
        },
        "log": {
          "anyOf": [
            {
              "$ref": "#/$defs/Artifact"
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "attempt_id",
        "fence",
        "worker_id",
        "started_at",
        "finished_at",
        "lease_expires_at",
        "result",
        "error_code",
        "provider_request_id",
        "log"
      ],
      "additionalProperties": false
    },
    "BuildJob": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "job_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "job_type": {
          "enum": [
            "suggest_style",
            "generate_scene",
            "extract_manifest",
            "generate_anchor",
            "generate_view",
            "plan_model",
            "build",
            "technical_qa",
            "visual_qa",
            "godot_smoke",
            "release_prepare",
            "publish",
            "godot_export"
          ]
        },
        "subject_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "depends_on": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
          },
          "minItems": 0
        },
        "idempotency_key": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "status": {
          "enum": [
            "queued",
            "running",
            "retry_wait",
            "paused",
            "cancel_requested",
            "cancelled",
            "succeeded",
            "failed",
            "unknown_outcome",
            "superseded"
          ]
        },
        "row_version": {
          "type": "integer",
          "minimum": 0
        },
        "active_attempt_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "attempts": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/JobAttempt"
          },
          "minItems": 0
        },
        "max_attempts": {
          "type": "integer",
          "minimum": 1,
          "maximum": 20
        },
        "not_before": {
          "anyOf": [
            {
              "type": "string",
              "format": "date-time"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "updated_at": {
          "type": "string",
          "format": "date-time"
        },
        "output_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "error_code": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        }
      },
      "required": [
        "schema_version",
        "job_id",
        "project_id",
        "job_type",
        "subject_id",
        "input_refs",
        "depends_on",
        "idempotency_key",
        "status",
        "row_version",
        "active_attempt_id",
        "attempts",
        "max_attempts",
        "not_before",
        "created_at",
        "updated_at",
        "output_refs",
        "error_code"
      ],
      "additionalProperties": false
    },
    "StyleProfileRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "style_profile"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/StyleProfile"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "SceneReferenceRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "scene_reference"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/SceneReference"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "AssetManifestRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "asset_manifest"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/AssetManifest"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "AssetSpecRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "asset_spec"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/AssetSpec"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "ReferenceSetRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "reference_set"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/ReferenceSet"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "ModelPlanRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "model_plan"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/ModelPlan"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "AssetRevisionRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "asset_revision"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/AssetRevision"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "QAReportRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "qa_report"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/QAReport"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "ReviewDecisionRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "review_decision"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/ReviewDecision"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "ReleaseCandidateRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "release_candidate"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/ReleaseCandidate"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "PublishedAssetRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "published_asset"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/PublishedAsset"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    },
    "SceneLayoutRecord": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "kind": {
          "const": "scene_layout"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "entity_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "revision_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "parent_revision_id": {
          "anyOf": [
            {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            {
              "type": "null"
            }
          ]
        },
        "created_at": {
          "type": "string",
          "format": "date-time"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "#/$defs/Ref"
          },
          "minItems": 0
        },
        "payload": {
          "$ref": "#/$defs/SceneLayout"
        }
      },
      "required": [
        "schema_version",
        "kind",
        "project_id",
        "entity_id",
        "revision_id",
        "parent_revision_id",
        "created_at",
        "input_refs",
        "payload"
      ],
      "additionalProperties": false
    }
  }
}
```

## 附录 B — 结构示例（测试假数据，非生产批准或真实资产）

以下 JSON 数组中的每个条目分别用附录 A 校验。哈希、外键引用和 P05 的箱体操作均为说明用占位；由于完整组件与签发依赖未齐备，业务上必须阻止实际构建/发布。Phase 00 需用合成记录构建一条语义完整链路的 fixtures，并独立验证无效链。

```json
[
  {
    "schema_version": "0.1",
    "project_id": "prj_sakura",
    "name": "Sakura Town",
    "target": "godot4",
    "created_at": "2026-12-22T03:00:00Z",
    "style_head": null,
    "row_version": 0
  },
  {
    "schema_version": "0.1",
    "kind": "asset_spec",
    "project_id": "prj_sakura",
    "entity_id": "P05",
    "revision_id": "rev_001",
    "parent_revision_id": null,
    "created_at": "2026-12-22T03:00:00Z",
    "input_refs": [
      {
        "kind": "style_profile",
        "entity_id": "style_sakura",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      {
        "kind": "scene_reference",
        "entity_id": "scene_sakura",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      }
    ],
    "payload": {
      "asset_id": "P05",
      "name": "红色自动售货机",
      "category": "prop",
      "style": {
        "kind": "style_profile",
        "entity_id": "style_sakura",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      "scene": {
        "kind": "scene_reference",
        "entity_id": "scene_sakura",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      "regions": [
        {
          "image_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
          "bbox_xywh_norm": [
            0.27,
            0.45,
            0.025,
            0.06
          ],
          "occlusion": "partial",
          "confidence": "medium",
          "observed": "红色箱体与商品展示窗",
          "inferred": [
            "完整背壳",
            "机器脚座"
          ]
        }
      ],
      "observations": [
        "红色矩形箱体",
        "正面商品格与出货口"
      ],
      "inferences": [
        "背面接缝"
      ],
      "dimensions_m": {
        "width": 0.95,
        "depth": 0.75,
        "height": 1.85,
        "tolerance_fraction": 0.05,
        "basis": "estimated"
      },
      "required_components": [
        "body",
        "display",
        "panel",
        "slot"
      ],
      "excluded_components": [
        "周围建筑",
        "地面"
      ],
      "reference_views": [
        "original",
        "front",
        "right"
      ],
      "reference_mode": "generate",
      "build_route": "procedural",
      "triangle_budget": 3000,
      "texture_max_edge": 1024,
      "collision_policy": "box",
      "lod_required": false,
      "origin": "base_center",
      "orientation": "blender_z_up_front_minus_y",
      "provenance": [
        {
          "source_type": "generated",
          "source_label": "Sakura Town pilot (design fixture only)",
          "rights": "review_required",
          "evidence": [],
          "provider": null,
          "model": null,
          "prompt_sha256": null
        }
      ]
    }
  },
  {
    "schema_version": "0.1",
    "kind": "model_plan",
    "project_id": "prj_sakura",
    "entity_id": "plan_P05",
    "revision_id": "rev_001",
    "parent_revision_id": null,
    "created_at": "2026-12-22T03:00:00Z",
    "input_refs": [
      {
        "kind": "asset_spec",
        "entity_id": "P05",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      {
        "kind": "style_profile",
        "entity_id": "style_sakura",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      {
        "kind": "reference_set",
        "entity_id": "refs_P05",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      }
    ],
    "payload": {
      "spec": {
        "kind": "asset_spec",
        "entity_id": "P05",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      "style": {
        "kind": "style_profile",
        "entity_id": "style_sakura",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      "references": {
        "kind": "reference_set",
        "entity_id": "refs_P05",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      "dsl_version": "0.1-candidate",
      "route": "procedural",
      "builder_id": "primitive_builder",
      "builder_version": "0.1",
      "seed": 42,
      "materials": [
        {
          "material_id": "red_body",
          "base_color": "#B74843",
          "roughness": 0.7,
          "metallic": 0.0,
          "alpha_mode": "opaque",
          "base_color_texture": null
        }
      ],
      "operations": [
        {
          "op_id": "op_body",
          "op": "box",
          "component_id": "body",
          "material_id": "red_body",
          "location_m": [
            0,
            0,
            0.925
          ],
          "rotation_deg_xyz": [
            0,
            0,
            0
          ],
          "params": {
            "size_m": [
              0.95,
              0.75,
              1.85
            ]
          }
        }
      ],
      "external_input": null,
      "notes": "仅展示候选 DSL 箱体操作；不完整资产，不可进入构建或批准。"
    }
  },
  {
    "schema_version": "0.1",
    "job_id": "job_001",
    "project_id": "prj_sakura",
    "job_type": "build",
    "subject_id": "P05",
    "input_refs": [
      {
        "kind": "asset_spec",
        "entity_id": "P05",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      {
        "kind": "model_plan",
        "entity_id": "plan_P05",
        "revision_id": "rev_001",
        "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      }
    ],
    "depends_on": [],
    "idempotency_key": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "status": "queued",
    "row_version": 0,
    "active_attempt_id": null,
    "attempts": [],
    "max_attempts": 2,
    "not_before": null,
    "created_at": "2026-12-22T03:00:00Z",
    "updated_at": "2026-12-22T03:00:00Z",
    "output_refs": [],
    "error_code": null
  }
]
```

## 附录 C — API command 候选 JSON Schema

保存为 `contracts/v0.1/api-commands.schema.json`。完整 envelope 为 command + payload；HTTP 表中的 body 是 payload，Idempotency-Key 为 HTTP header。外部 Ref 引用附录 A 的 URN，由 offline registry 解析。结构验证通过不表示已授权。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "urn:game-asset-studio:api-commands:0.1",
  "title": "Candidate API command body envelope",
  "oneOf": [
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "new_revision"
        },
        "payload": {
          "type": "object",
          "properties": {
            "kind": {
              "const": "style_profile"
            },
            "entity_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "base_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "input_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "payload": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/StyleProfile"
            },
            "expected_row_version": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 0
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "kind",
            "entity_id",
            "base_ref",
            "input_refs",
            "payload",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "new_revision"
        },
        "payload": {
          "type": "object",
          "properties": {
            "kind": {
              "const": "scene_reference"
            },
            "entity_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "base_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "input_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "payload": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/SceneReference"
            },
            "expected_row_version": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 0
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "kind",
            "entity_id",
            "base_ref",
            "input_refs",
            "payload",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "new_revision"
        },
        "payload": {
          "type": "object",
          "properties": {
            "kind": {
              "const": "asset_manifest"
            },
            "entity_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "base_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "input_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "payload": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/AssetManifest"
            },
            "expected_row_version": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 0
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "kind",
            "entity_id",
            "base_ref",
            "input_refs",
            "payload",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "new_revision"
        },
        "payload": {
          "type": "object",
          "properties": {
            "kind": {
              "const": "asset_spec"
            },
            "entity_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "base_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "input_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "payload": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/AssetSpec"
            },
            "expected_row_version": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 0
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "kind",
            "entity_id",
            "base_ref",
            "input_refs",
            "payload",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "new_revision"
        },
        "payload": {
          "type": "object",
          "properties": {
            "kind": {
              "const": "reference_set"
            },
            "entity_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "base_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "input_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "payload": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/ReferenceSet"
            },
            "expected_row_version": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 0
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "kind",
            "entity_id",
            "base_ref",
            "input_refs",
            "payload",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "new_revision"
        },
        "payload": {
          "type": "object",
          "properties": {
            "kind": {
              "const": "model_plan"
            },
            "entity_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "base_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "input_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "payload": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/ModelPlan"
            },
            "expected_row_version": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 0
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "kind",
            "entity_id",
            "base_ref",
            "input_refs",
            "payload",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "new_revision"
        },
        "payload": {
          "type": "object",
          "properties": {
            "kind": {
              "const": "scene_layout"
            },
            "entity_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "base_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "input_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "payload": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/SceneLayout"
            },
            "expected_row_version": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 0
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "kind",
            "entity_id",
            "base_ref",
            "input_refs",
            "payload",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "suggest_style"
        },
        "payload": {
          "type": "object",
          "properties": {
            "brief": {
              "type": "string",
              "minLength": 1,
              "maxLength": 16000
            },
            "source_artifacts": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Artifact"
              },
              "minItems": 0
            }
          },
          "required": [
            "brief",
            "source_artifacts"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "generate_scene"
        },
        "payload": {
          "type": "object",
          "properties": {
            "style_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "brief": {
              "type": "string",
              "minLength": 1,
              "maxLength": 16000
            },
            "source_artifacts": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Artifact"
              },
              "minItems": 0
            },
            "prompt_overrides": {
              "anyOf": [
                {
                  "type": "string",
                  "minLength": 1,
                  "maxLength": 16000
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "style_ref",
            "brief",
            "source_artifacts",
            "prompt_overrides"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "extract_manifest"
        },
        "payload": {
          "type": "object",
          "properties": {
            "scene_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "instructions": {
              "type": "string",
              "minLength": 1,
              "maxLength": 16000
            }
          },
          "required": [
            "scene_ref",
            "instructions"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "generate_references"
        },
        "payload": {
          "type": "object",
          "properties": {
            "spec_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "views": {
              "type": "array",
              "items": {
                "enum": [
                  "original",
                  "front",
                  "right",
                  "back",
                  "left",
                  "top",
                  "bottom"
                ]
              },
              "minItems": 1,
              "maxItems": 7
            },
            "anchor_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "per_view_prompts": {
              "type": "array",
              "items": {
                "type": "object",
                "properties": {
                  "view": {
                    "enum": [
                      "original",
                      "front",
                      "right",
                      "back",
                      "left",
                      "top",
                      "bottom"
                    ]
                  },
                  "prompt": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 16000
                  }
                },
                "required": [
                  "view",
                  "prompt"
                ],
                "additionalProperties": false
              },
              "minItems": 1,
              "maxItems": 7
            }
          },
          "required": [
            "spec_ref",
            "views",
            "anchor_ref",
            "per_view_prompts"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "generate_plan"
        },
        "payload": {
          "type": "object",
          "properties": {
            "spec_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "style_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "reference_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "route": {
              "enum": [
                "procedural",
                "external_3d",
                "manual"
              ]
            },
            "instructions": {
              "type": "string",
              "minLength": 1,
              "maxLength": 16000
            }
          },
          "required": [
            "spec_ref",
            "style_ref",
            "reference_ref",
            "route",
            "instructions"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "queue_build"
        },
        "payload": {
          "type": "object",
          "properties": {
            "plan_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "rerun_nonce": {
              "anyOf": [
                {
                  "type": "string",
                  "minLength": 1,
                  "maxLength": 512
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "plan_ref",
            "rerun_nonce"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "submit_review"
        },
        "payload": {
          "type": "object",
          "properties": {
            "gate": {
              "enum": [
                "style",
                "scene",
                "manifest",
                "spec",
                "anchor",
                "references",
                "plan",
                "model",
                "publication"
              ]
            },
            "target_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "decision": {
              "enum": [
                "approve",
                "request_changes",
                "reject",
                "revoke"
              ]
            },
            "reason": {
              "type": "string",
              "minLength": 1,
              "maxLength": 4000
            },
            "evidence_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            },
            "waived_advisory_codes": {
              "type": "array",
              "items": {
                "type": "string",
                "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
              },
              "minItems": 0
            },
            "expected_row_version": {
              "type": "integer",
              "minimum": 0
            }
          },
          "required": [
            "gate",
            "target_ref",
            "decision",
            "reason",
            "evidence_refs",
            "waived_advisory_codes",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "create_edit_session"
        },
        "payload": {
          "type": "object",
          "properties": {
            "base_model_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "expected_row_version": {
              "type": "integer",
              "minimum": 0
            }
          },
          "required": [
            "base_model_ref",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "submit_edit"
        },
        "payload": {
          "type": "object",
          "properties": {
            "session_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "base_model_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "artifact_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Artifact"
            },
            "note": {
              "type": "string",
              "minLength": 1,
              "maxLength": 4000
            },
            "expected_row_version": {
              "type": "integer",
              "minimum": 0
            }
          },
          "required": [
            "session_id",
            "base_model_ref",
            "artifact_ref",
            "note",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "prepare_release"
        },
        "payload": {
          "type": "object",
          "properties": {
            "asset_revision_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "model_approval_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "technical_qa_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "visual_qa_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "godot_qa_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "expected_row_version": {
              "type": "integer",
              "minimum": 0
            }
          },
          "required": [
            "asset_revision_ref",
            "model_approval_ref",
            "technical_qa_ref",
            "visual_qa_ref",
            "godot_qa_ref",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "publish"
        },
        "payload": {
          "type": "object",
          "properties": {
            "candidate_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "publication_approval_ref": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
            },
            "expected_row_version": {
              "type": "integer",
              "minimum": 0
            }
          },
          "required": [
            "candidate_ref",
            "publication_approval_ref",
            "expected_row_version"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "job_action"
        },
        "payload": {
          "type": "object",
          "properties": {
            "job_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "action": {
              "enum": [
                "pause",
                "resume",
                "cancel",
                "retry",
                "reconcile"
              ]
            },
            "reason": {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            "expected_row_version": {
              "type": "integer",
              "minimum": 0
            },
            "rerun_nonce": {
              "anyOf": [
                {
                  "type": "string",
                  "minLength": 1,
                  "maxLength": 512
                },
                {
                  "type": "null"
                }
              ]
            },
            "evidence_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 0
            }
          },
          "required": [
            "job_id",
            "action",
            "reason",
            "expected_row_version",
            "rerun_nonce",
            "evidence_refs"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "import_artifact_meta"
        },
        "payload": {
          "type": "object",
          "properties": {
            "file_name": {
              "type": "string",
              "minLength": 1,
              "maxLength": 240
            },
            "mime": {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            "expected_sha256": {
              "type": "string",
              "pattern": "^[0-9a-f]{64}$"
            },
            "expected_bytes": {
              "type": "integer",
              "minimum": 1
            },
            "provenance": {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Provenance"
            }
          },
          "required": [
            "file_name",
            "mime",
            "expected_sha256",
            "expected_bytes",
            "provenance"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    },
    {
      "type": "object",
      "properties": {
        "command": {
          "const": "export_godot"
        },
        "payload": {
          "type": "object",
          "properties": {
            "published_refs": {
              "type": "array",
              "items": {
                "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
              },
              "minItems": 1
            },
            "layout_ref": {
              "anyOf": [
                {
                  "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
                },
                {
                  "type": "null"
                }
              ]
            },
            "destination_profile_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            }
          },
          "required": [
            "published_refs",
            "layout_ref",
            "destination_profile_id"
          ],
          "additionalProperties": false
        }
      },
      "required": [
        "command",
        "payload"
      ],
      "additionalProperties": false
    }
  ]
}
```

## 附录 D — Job I/O 候选 JSON Schema

保存为 `contracts/v0.1/job-io.schema.json`。相同 URN 注册方式；不同 job_type 的输入批准集合及成功输出角色属于语义政策。tool_profile 中 model/provider_request_key 可选，实际调用时按 route 要求；JobResult 包含 job_type，非 succeeded 必须有 error（cancelled 也记录理由）。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "urn:game-asset-studio:job-io:0.1",
  "title": "Candidate Worker I/O contracts",
  "oneOf": [
    {
      "$ref": "#/$defs/JobInput"
    },
    {
      "$ref": "#/$defs/JobResult"
    }
  ],
  "$defs": {
    "JobInput": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "job_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "attempt_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "fence": {
          "type": "integer",
          "minimum": 1
        },
        "job_type": {
          "enum": [
            "suggest_style",
            "generate_scene",
            "extract_manifest",
            "generate_anchor",
            "generate_view",
            "plan_model",
            "build",
            "technical_qa",
            "visual_qa",
            "godot_smoke",
            "release_prepare",
            "publish",
            "godot_export"
          ]
        },
        "subject_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "project_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "input_refs": {
          "type": "array",
          "items": {
            "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Ref"
          },
          "minItems": 0
        },
        "input_artifacts": {
          "type": "array",
          "items": {
            "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Artifact"
          },
          "minItems": 0
        },
        "tool_profile": {
          "type": "object",
          "properties": {
            "tool_id": {
              "type": "string",
              "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
            },
            "version": {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            "builder_id": {
              "anyOf": [
                {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                {
                  "type": "null"
                }
              ]
            },
            "builder_version": {
              "anyOf": [
                {
                  "type": "string",
                  "minLength": 1,
                  "maxLength": 512
                },
                {
                  "type": "null"
                }
              ]
            },
            "fingerprint": {
              "type": "string",
              "pattern": "^[0-9a-f]{64}$"
            },
            "model": {
              "anyOf": [
                {
                  "type": "string",
                  "minLength": 1,
                  "maxLength": 512
                },
                {
                  "type": "null"
                }
              ]
            },
            "provider_request_key": {
              "anyOf": [
                {
                  "type": "string",
                  "minLength": 1,
                  "maxLength": 512
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "tool_id",
            "version",
            "builder_id",
            "builder_version",
            "fingerprint"
          ],
          "additionalProperties": false
        },
        "seed": {
          "anyOf": [
            {
              "type": "integer",
              "minimum": 0,
              "maximum": 2147483647
            },
            {
              "type": "null"
            }
          ]
        },
        "limits": {
          "type": "object",
          "properties": {
            "timeout_seconds": {
              "type": "integer",
              "minimum": 1
            },
            "max_output_bytes": {
              "type": "integer",
              "minimum": 1
            },
            "max_triangles": {
              "anyOf": [
                {
                  "type": "integer",
                  "minimum": 1
                },
                {
                  "type": "null"
                }
              ]
            }
          },
          "required": [
            "timeout_seconds",
            "max_output_bytes",
            "max_triangles"
          ],
          "additionalProperties": false
        },
        "output_rel_dir": {
          "const": "output"
        }
      },
      "required": [
        "schema_version",
        "job_id",
        "attempt_id",
        "fence",
        "job_type",
        "subject_id",
        "project_id",
        "input_refs",
        "input_artifacts",
        "tool_profile",
        "seed",
        "limits",
        "output_rel_dir"
      ],
      "additionalProperties": false
    },
    "JobResult": {
      "type": "object",
      "properties": {
        "schema_version": {
          "const": "0.1"
        },
        "job_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "attempt_id": {
          "type": "string",
          "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
        },
        "fence": {
          "type": "integer",
          "minimum": 1
        },
        "job_type": {
          "enum": [
            "suggest_style",
            "generate_scene",
            "extract_manifest",
            "generate_anchor",
            "generate_view",
            "plan_model",
            "build",
            "technical_qa",
            "visual_qa",
            "godot_smoke",
            "release_prepare",
            "publish",
            "godot_export"
          ]
        },
        "status": {
          "enum": [
            "succeeded",
            "failed",
            "cancelled",
            "unknown_outcome"
          ]
        },
        "output_artifacts": {
          "type": "array",
          "items": {
            "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Artifact"
          },
          "minItems": 0
        },
        "safe_log": {
          "anyOf": [
            {
              "$ref": "urn:game-asset-studio:contracts:0.1#/$defs/Artifact"
            },
            {
              "type": "null"
            }
          ]
        },
        "tool_fingerprint": {
          "type": "string",
          "pattern": "^[0-9a-f]{64}$"
        },
        "provider_request_id": {
          "anyOf": [
            {
              "type": "string",
              "minLength": 1,
              "maxLength": 512
            },
            {
              "type": "null"
            }
          ]
        },
        "cost_usage": {
          "anyOf": [
            {
              "type": "object",
              "properties": {
                "currency": {
                  "type": "string",
                  "pattern": "^[A-Z]{3}$"
                },
                "estimated": {
                  "type": "number",
                  "minimum": 0
                },
                "actual": {
                  "anyOf": [
                    {
                      "type": "number",
                      "minimum": 0
                    },
                    {
                      "type": "null"
                    }
                  ]
                }
              },
              "required": [
                "currency",
                "estimated",
                "actual"
              ],
              "additionalProperties": false
            },
            {
              "type": "null"
            }
          ]
        },
        "error": {
          "anyOf": [
            {
              "type": "object",
              "properties": {
                "code": {
                  "type": "string",
                  "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
                },
                "message": {
                  "type": "string",
                  "minLength": 1,
                  "maxLength": 4000
                },
                "retryable": {
                  "type": "boolean"
                }
              },
              "required": [
                "code",
                "message",
                "retryable"
              ],
              "additionalProperties": false
            },
            {
              "type": "null"
            }
          ]
        },
        "metrics": {
          "type": "array",
          "items": {
            "type": "object",
            "properties": {
              "name": {
                "type": "string",
                "pattern": "^[A-Za-z][A-Za-z0-9_-]{1,79}$"
              },
              "value": {
                "type": "number"
              },
              "unit": {
                "type": "string",
                "minLength": 1,
                "maxLength": 512
              }
            },
            "required": [
              "name",
              "value",
              "unit"
            ],
            "additionalProperties": false
          },
          "minItems": 0
        }
      },
      "required": [
        "schema_version",
        "job_id",
        "attempt_id",
        "fence",
        "job_type",
        "status",
        "output_artifacts",
        "safe_log",
        "tool_fingerprint",
        "provider_request_id",
        "cost_usage",
        "error",
        "metrics"
      ],
      "additionalProperties": false,
      "allOf": [
        {
          "if": {
            "properties": {
              "status": {
                "const": "succeeded"
              }
            }
          },
          "then": {
            "properties": {
              "error": {
                "type": "null"
              }
            }
          },
          "else": {
            "properties": {
              "error": {
                "type": "object"
              }
            }
          }
        }
      ]
    }
  }
}
```
