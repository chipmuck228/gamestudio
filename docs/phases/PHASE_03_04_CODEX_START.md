# Codex 实施任务 · 02B.Project → Phase 03 → Phase 04 MVP

用途：将项目中心化修正与真实资产生产作为连续实施任务，而非新一轮大架构研究。用户已确认单人、单项目当前上下文、顺序处理独立资产的产品方向。先执行必要修正，随后直接推进 S3-S7，不要求在每个小节点重新等待设计批准。本任务不包含 main 合并、实际付费请求、多用户/并行调度、云部署或完整场景组装。

## 复制以下内容给 Codex（本文件为实施指令）

你是 Game Asset Studio 的实现工程师。仓库 `chipmuck228/gamestudio`。当前设计基线是 `docs/architecture/PERSONAL_PROJECT_PIPELINE_V0_3.md`（V0.3，优先覆盖冲突）。先阅读 AGENTS.md、本文件、docs/README.md、V0.1 主架构、V0.2 Web 部署补充、Phase 00 契约/REVIEW、PHASE_02A_DESIGN.md、PHASE_02B_DESIGN.md、现有 evidence 与 contracts/v0.1。以实际代码/机器契约核对，不根据伪造的架构接口开工。

### 0. Git 与环境

1. 查看 status、worktree list、PR #6、最新远端 branch、main 及设计提交，确认所有变化。若有并行新增提交先理解、不可覆盖。设计更新的父提交为 `dfb9626c02f5f3d052804703e5167ff218bc7c15`（02B.UX evidence；PR #6 仍为 Draft）。以包含 V0.3 的最新实际远端提交为基线，不退回该父提交。
2. macOS GitHub 访问使用 `git -c http.proxy=http://127.0.0.1:7897 -c http.version=HTTP/1.1 fetch origin`，push 同样的 Git 参数。独立 worktree/唯一空闲 PORT/独立 DATA_ROOT；不 checkout 已被其他 worktree 使用的 main、不强行清理 .DS_Store 或用户改动。禁止停止不属于本工作树的服务。
3. 复用 `scripts/setup.sh/start.sh/status.sh/stop.sh`，探测实际 Blender/Godot 路径及版本；Mac 既有验证为 Blender 4.5.1、Godot 4.6.2，仅供参考。测试默认 offline/manual；合成测试显式启用。不得读取/打印用户真实 API key，禁止发送真实收费请求；原有用户数据、游戏目录和安装软件不改。
4. 记录 baseline：现有 contract/local/style/scene/pilot tests、TS/Vite build、smoke scripts 与 audit/gates/recovery/intent_faults。区分环境缺工具/既有失败和本轮回归，不为绿测删除门禁。

### 1. 02B.Project：只补必要领域/UX 缺口（继续 PR #6）

最新 02B.UX 已有 Overview、项目导航、风格摘要、生成/上传入口和 projects-smoke；不要整体重构。检查并修复 `packages/domain/scenes.py` 当前单一 scene current 造成的 A→B→A 记忆丢失，按 V0.3 §2.1–2.2 从历史事件建立 style Ref 作用域选择；`/scenes/current` 与 page/current_valid 一致。检查场景图历史是否按当前精确风格过滤、选择/重启恢复、当前风格摘要、从项目总览/选图一键到提取。历史数据只读验证、必要迁移增量并做好备份回滚。

具体测试：A/B 两风格均有已批准图，A1/A2 独立；A1→B1→A1→A2→A1；完整重启、跨项目隔离、真实 style/scene rev 编辑或 revoke、缺失图不能恢复成有效 current、旧事件重放、非法 Ref 受控 4xx。保留现有非选中历史及 S1/S2 人工和 Synthetic 路径。确保 P05 不出现在其他阶段。提交并 push 到 PR #6，保持 Draft；不要 merge。保存测试证据和受测 SHA。局部修正完成且自动化门通过即可继续，不等待额外 UI 装饰。

### 2. Phase 03A、03B：真正开始资产提取与模型方案

从已修正 PR #6 的代码建立独立分支 `phase/03-asset-extraction-planning`，可开 stacked Draft PR、base 为 PR #6 分支，避免重复审查；若已有同名分支先确认归属，不覆盖。实现不依赖 P05 的 S3/S4 项目工作台。

- S3：显示当前真实图，bbox 区域编辑、候选元素增删/拆合、重复实例映射独立资产原型、include/defer/exclude、可编辑的完整 AssetSpec、保存和明确批准清单及规格。现有 schema 的 Ref/hash/审批/依赖均要验证；草稿与历史不可随意覆盖。保存来源和估算依据。持久化当前图的清单与进度，切换图/风格回来恢复。
- 提供从场景生成结构化资产提取提示词、复制完整请求、候选 JSON 导入校验和手工录入的实际流程。为 Vision Provider 保留薄适配器接口；已有合适传输和权限门时可复用，但测试不发收费请求；没有则不要为 Provider 扩大本轮。Synthetic 模式明确标注，仅测试。真实图需要人工确认的内容可立即通过手工方式继续。
- S4：选一个已批准 include 资产，生成独立提取/补全与正交视图提示词、模型提示词，上传并查看真实单体参考；可按批准 spec 决定原/正/右/顶，严格区分源图裁剪、设计参考、模型 render。支持 ModelPlan/DSL 数据编辑或经 schema 校验的导入，审核必要参考与计划。简单资产如经人工说明可 not_required；不允许自动通过。先针对现有已支持 Builder，明确未支持类别，不任意执行 AI 的 Python。
- 实现必要的 project-scoped endpoint/模块持久化及进度查询，不新建多人权限、事件平台或第三方调度器。不同图、资产操作必须正确作用域；已批准 manifest/spec/plan 绑定真实摘要。S3/S4 可回退修订且保留进度。加入契约、API、浏览器与重启/串图/越界/假 Ref/未批准等负例。
- 使用一张有明确授权的真实或原创参考图（测试素材与用户正式数据分开），验证至少两个独立原型、重复实例去重、不同规格和计划，并确保输入来源真实可检查；不要拿合成纯色图或 P05 fixture 冒充真实 AI 分析。记录 AI 手工/测试/真实（未授权）三种路径状态。

### 3. Phase 04 MVP：从任意当前元素真实 Blender 造模、审核、落盘

在 03 分支通过本轮测试后继续，以小提交实现，单独 `phase/04-serial-asset-production` stacked Draft PR（base 为 03 分支），保持 03 可单独审查。不要等 Phase 05/06 大范围建设再提供发布能力。

- 审阅 `packages/pipeline/core.py`、`draft.py`、`jobs.py`、`coordinator.py`、`worker.py`、`qa.py`、`release.py`、`workers/blender/build.py`、`check.gd`、`apps/api/pilot.py`、`apps/web/Pilot.tsx`、`Preview.tsx` 等。提取可复用的底层能力，消除通用路径对 P05 单例、固定组件/坐标、固定版本目录、固定相机和测试源图的依赖。保留原 Pilot API/测试，不能把它复制成 N 套。
- 一个真实资产一次构建：锁定 project/style/scene/asset/spec/plan refs，一次一个生产作业，安全取消/重试/中断恢复，产物独立 attempt。以已验证 box_builder 先接通至少两个不同原型（如售货机与长椅/招牌/简单建筑，后一项必须非售货机），根据实际计划决定是否新增少量审核过的注册 op。仅做已支持路线，defer/人工编辑如实说明；不承诺一张图精确自动反演。
- 真 Blender CLI 生成独立 .blend + .glb + preview，浏览器实际 GLB 预览，真实 roundtrip 与 spec-driven QA；Godot 实测按原契约，不以 browser viewer 代替。支持人工退回、修改计划再生成，以及 .blend 独立工作副本编辑再提交新修订、再 QA。
- 推广已验证的发布候选/人工批准/intent/receipt 机制至每个独立项目 asset_id；唯一键 project/asset/version。独立真实文件包含 manifest/hash/审查/来源/模型与预览；只有实际完成注册才显示落盘。S7 展示项目资产全局库（可按来源筛选），可下载或复制路径/文件；版本独立、不覆写旧文件、不自动写用户游戏工程。审核前绝对不能落盘为发布资产。完成后返回当前图选择下一项。
- 自动验收：从通用 UI（严禁调用 P05 路由代替），当前真实/原创场景 → 人工提取 X、Y → 分别批准 → 真实生成两个不同模型 → QA → 退回/修订至少一个 → 批准候选及发布 → 重新打开模型、比较各自摘要与来源 → 切换 style/scene/project 与重启均恢复；再次发布 X v2 不改变 X v1/Y 的任何 bytes。中断/重复发布、非法路径、丢文件、错误上下文、未知 op、未批准或 blocking QA 不能假成功。现有回归全部保留。
- 若真实 Blender/Godot 不可用，明确标 blocked 并完成可测手工/离线/UI 路径，不声称生产验收完成。可继续必要非阻断实现；不要将所有 Builder 的完成作为先决条件。

### 4. 交付与停止条件

代码 PR 保持 Draft；同一轮依次推进 02B.Project、03A、03B、04 MVP，按阶段记录受测代码 SHA 与 evidence-only 最终 SHA。除安全、真实工具、数据或测试实质阻断之外，不需为每个小步骤请求我再次开工。如果真正需要付费调用，停在该调用之前，记录准确原因并继续零费用路径；不得默认接通或请求自动收费。不要合并 main，不要推进多用户、并行队列、云部署、自动 Godot 地图、全资产 DSL 标准化。

每节点在 docs/phases/ 中以实际 evidence 记录：
- 改动文件、架构边界、schema/API/迁移（若变更）、与前一节点关联及 Git SHA/PR base；
- 实际运行命令、通过/失败/跳过、浏览器截图、真实模型与产物 SHA/大小/QA、真实工具版本、明确未验证事项；不可将合成输出、空模型、自动审批脚本当人工美术批准；
- Mac worktree 拉取和启动命令（127.0.0.1:7897 HTTP/1.1 代理，另外选空闲 PORT，独立 DATA_ROOT），按 V0.3 §7 的人工验收步骤。
- 最终说明：真实的个人生产闭环已到哪一步；是否能从自己的图开始最终取得可导入 Godot 的独立 GLB 与可编辑 .blend；哪些能力仍手工/需要真实 AI 授权、哪些类别未支持。用户确认通过后另行审核、按依赖顺序合并。
