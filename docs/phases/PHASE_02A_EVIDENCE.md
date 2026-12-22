# Phase 02A · S1 美术风格工作台

02A.5 Provider Gateway 最终可靠性修复已完成实现与离线回归。真实付费通道默认关闭，本轮未调用真实收费 API，未实施 02B，未合并。保持 Draft 等待独立复审与用户 Mac 人工验收。

## 本轮四个阻断问题的修复

### P1-01 预算异常结算

`packages/pipeline/style_jobs.py` 在 `settle_receipt` 中校验 Usage 类型与边界、job 固定费率、预估输入上界与预留费用。当 `usage.input > estimated_input` 或 `estimate > maximum` 时进入终态 `budget_breach`：`estimated_cost` 保留原始估算（不截断、不置零）、`breach` 记录 `maximum/estimate/input/output` 证据、`billing=breach`，不生成 StyleProfile，并阻断本项目新的收费发送，直到人工 `acknowledge`。`cost()` 继续只对 Usage 形状做硬校验，上界判定在结算层完成。UI 明确显示“预计预留”而非“绝对上限”。

### P1-02 迟到回执与失效任务

生产 fence 与费用回执接收分离：`record_receipt` 只校验 job/attempt 身份、`client_id` 与供应商 `trace`，允许 running 或 unknown_outcome 状态落盘，且回执只结算一次；`settle_receipt` 幂等结算费用；`commit_output` 才要求 `guarded` 的 fresh lease/fence。过期 attempt 不生成或修改 StyleProfile，改标 `failed/expired_attempt`；过期、撤销批准、编辑、归档均不释放已确定的费用占用。

### P1-03 异常输出处理

`packages/providers/style.py` 的 `parse` 先要求 content 为字符串并限制长度，JSON 解析与 StyleProfile schema 校验失败都归一为 `invalid_output`。`OpenAI.generate` 对 null/空/对象/列表/非法 JSON/refusal/截断等 content 不再抛异常破坏 Usage；合法 Usage 结算为 `estimated_cost`，无效内容不产生草稿；Usage 缺失或损坏保持 unknown 占用。核账接口对供应商内容类型异常返回 409 而非 500。

### P1-04 项目归档门禁

`apps/api/service.py` 在归档事务内检查 `style_jobs.attention`：存在 `reserved>0`、`hold>0`、queued/running/paused/unknown_outcome 或未 acknowledge 的 `budget_breach` 时返回 409 `paid_attention`，UI 显示可操作提示。无阻断任务的项目归档保持 Phase 01A 行为。归档与任务完成在 SQLite `BEGIN IMMEDIATE` 事务内竞争，测试覆盖并发取消与归档。

## P2 补充

- `Style.tsx` 先解析 2xx 响应体再删除未决记录；响应体损坏时保留未决记录并提示核对，409 `budget_breach` 给出明确提示。
- `main.tsx` 对 409 `paid_attention` 给出归档阻断提示。
- Provider 模型采用显式允许列表 `STYLE_MODELS`（默认 `gpt-5.4-mini-2026-03-17`），不再仅用字符串正则判定支持。
- 供应商非成功响应保留 `x-request-id` trace 与安全错误分类（`ProviderError`），不记录 API Key 或响应正文；明确无费用状态（400/401/403/404/422）标 `failed/not_sent`，其余保持 unknown。
- 费率版本与请求参数在创建时固定（`rates`、`param_digest`），发送与结算均校验不变。

## 版本与受测 SHA

- 实际受测代码 SHA：`c2be52f561067b6584eb87b670ba63031d19d474`
- 最终提交 SHA：本证据提交（见 `git log`，仅更新 `docs/phases/PHASE_02A_EVIDENCE.md`）
- 上一轮基线：`995f6685eff72976250104b7605f4e24ba692a84`
- 上一轮受测代码：`6618805ba67730ded2b896a38a8a6f839ed26b9d`

## 契约变更

- `contracts/v0.1/domain.schema.json` BuildJob status 增加 `budget_breach`（终态，向后兼容的枚举扩展）。
- `contracts/v0.1/api-commands.schema.json` job_action action 增加 `acknowledge`。
- `docs/architecture/GAME_ASSET_STUDIO_ARCHITECTURE_V0.md` 状态机增加 `running→budget_breach` 与 `unknown_outcome→budget_breach` 两条边，并更新终态说明。

## 实际回归

独立工作树、独立 DATA_ROOT 与端口，未停止现有服务，未修改现有验收数据库。Blender 无头与 Chromium 因 GPU/mach port 在沙箱外运行。

```sh
npm --prefix apps/web run build
for d in contract local style; do PYTHONPATH=. .venv/bin/python -B -m unittest discover -s tests/$d; done
PYTHONPATH=. .venv/bin/python -B -m unittest discover -s tests/pilot
SMOKE_PORT=19766 node apps/web/smoke.mjs
SMOKE_PORT=19881 STYLE_PROVIDER=manual STYLE_TEST=0 node apps/web/style-smoke.mjs
SMOKE_PORT=19881 STYLE_PROVIDER=synthetic STYLE_TEST=1 node apps/web/style-smoke.mjs
SMOKE_PORT=19877 node apps/web/pilot-smoke.mjs
# ROOT 取 pilot-smoke 输出的已停止临时库
for t in audit gates; do PYTHONPATH=. .venv/bin/python tests/pilot/$t.py "$ROOT"; done
for t in recovery intent_faults; do PYTHONPATH=. .venv/bin/python tests/pilot/$t.py "$ROOT-prepared"; done
```

结果：

- TypeScript/Vite 退出 0，主包 825.36 kB，gzip 226.36 kB，保留 chunk 体积警告。
- contract 8 OK、local 8 OK、pilot 20 OK、style 25 OK。`tests/style/test_paid.py` 新增预算异常（预留 11508000、项目上限 50000000、Usage 估算 75900000 → `budget_breach`）、迟到回执、重复回执、错误身份回执、异常输出矩阵、Usage 缺失、归档门禁与并发竞争；`tests/style/test_styles.py` 更新过期 attempt 核账不生成草稿。
- Chromium 01A、02A 手工与 synthetic、01B Pilot 全通过，AI 结果仍需人工审核，未自动选定或发布。
- Blender/Godot P05 在隔离根运行，audit、gates、recovery、intent_faults 退出 0；GLB 157692 字节，SHA-256 `c82950824e6d97d9b92ef68b3b226ca96b3e6848b98e61810dd66bce82ef1c38`。

## 未完成的真实付费验收

- 真实 `x-request-id`、供应商账单文件与逐请求精确收费凭证未验证。
- 供应商最终发票核对流程未实现，`bill` 保持 `null`。
- 线上 smoke、错误响应体脱敏与长期运行未验收。
- 真实付费通道保持关闭：`STYLE_PAID=yes` 且提供 API Key 与已核实 `STYLE_PRICING` 才启用，本轮未开启。

真实 Transport 已实现并通过离线测试，线上调用未验收。

## 02A.UX 创作者工作台改版

### Synthetic 入口问题实际根因

- `packages/providers/style.py` 的 `enabled()` 要求同时满足 `STYLE_PROVIDER=synthetic` 与 `STYLE_TEST=1`；默认 `STYLE_PROVIDER=manual` 时 Style 页把“创意简报”整块折叠，且界面未显示当前运行模式、未给出切换说明，用户无从发现 Synthetic。
- `scripts/start.sh` 通过 `deploy.local.control` 继承环境变量，但无 UI 反馈；`/capabilities` 仅返回可用布尔与原因文本。

### 修正文件

- `apps/web/main.tsx`：项目总览、七阶段独立路由、P05 迁入“环境与设置 → 开发验证 → P05 Pilot”、AI 运行模式卡。
- `apps/web/Overview.tsx`（新增）：创作总览、当前风格、真实数量与七阶段进度，不含 P05 测试资产统计。
- `apps/web/Stages.tsx`（新增）：未实施阶段的真实空态（目的/输入/产出/前置/开发状态）。
- `apps/web/Style.tsx`：创作意图优先的空态、Synthetic 直接可见的生成入口、可读可编辑美术方案、高级设置折叠、多风格/版本/审批/选用、下一阶段引导。
- `apps/api/main.py`、`apps/api/styles.py`、`packages/providers/style.py`：新增 `/style/mode` 与 styles GET 的 `mode`/`hint`，明确 Manual / Synthetic / OpenAI Disabled / OpenAI Enabled。
- `apps/web/smoke.mjs`、`apps/web/style-smoke.mjs`、`apps/web/pilot-smoke.mjs`：更新入口定位与断言，不降低原有覆盖。

### 修复后回归

- contract 8 OK、local 8 OK、pilot 20 OK、style 29 OK；TypeScript/Vite 通过。
- Chromium 01A 通过（新建项目引导进入风格、七阶段独立内容、通用页无 P05 调试界面、环境页模式卡）。
- 02A 手工通过：手工创建、编辑、保存、审批、选用、重启保留；02A synthetic 通过：默认界面直接生成、编辑、审批、选用、第二份草稿不影响旧批准。
- 01B Pilot 通过：独立开发验证入口完整生产、审核、修改、发布与恢复闭环；audit、gates、recovery、intent_faults 退出 0。

### 真实截图

`docs/phases/screens/`：`overview.png`（新建项目总览）、`style-empty.png`（美术风格初始空态）、`style-synthetic-proposal.png`（Synthetic 生成后的美术方案）、`style-manual.png`（已批准并选定的风格）、`stage-scene.png`（场景参考图独立空态）、`pilot.png`（独立 P05 Pilot）、`environment.png`（AI 运行模式）。

- 实际受测代码 SHA：`379b720d3dd19ce505d33355119437b6a5f3e75f`
- 最终提交 SHA：本证据提交（仅更新本文件）

### Mac 人工验收

1. `export DATA_ROOT="$(mktemp -d)" PORT=19881 STYLE_PROVIDER=manual STYLE_TEST=0`，`scripts/start.sh && scripts/pair.sh`。
2. 新建项目后应直接进入“你的游戏是什么样的？”；手工创建、保存、批准并选用，重启后核对保留。
3. `scripts/stop.sh` 后改 `STYLE_PROVIDER=synthetic STYLE_TEST=1` 再启动；从默认风格页直接“生成建议”，确认无付费提示、结果可编辑、仍需人工审批。
4. 左侧浏览七个阶段，确认各阶段显示独立空态、无 P05 调试界面。
5. 环境与设置 → 开发验证 → P05 Pilot，完整跑通生产、审核、修改、发布与恢复。

## 02A.5.1 状态机加固（最小补丁）

本轮只做最小可靠性补丁，保留 record_receipt / settle_receipt / commit_output 三阶段架构。

### 修复前失败证据（基线 `191d6f7`）

| 测试 | 基线失败 |
|---|---|
| `test_claim_blocked_by_breach` | B 在 A 超预算后仍被发送，`sent` 含 1 个请求 |
| `test_invalid_usage_stays_unknown` | 非法 Usage 落入 `failed` 终态而非保持 unknown |
| `test_refusal_and_truncation_no_draft` | refusal/length/content_filter/非 assistant 仍生成草稿（`succeeded`） |
| `test_acknowledge_cas` | acknowledge 未推进 `row_version`（2 != 3） |

### 修复内容

- 新增 `gate()`：在 `claim()` 与发送边界检查未确认 `budget_breach`、累计占用仍在授权预算内、费率/请求参数/预留仍有效；门禁失败将 queued 任务取消为 `not_sent`，不会调用 Transport。
- `commit_output` 显式要求收费任务已完成费用结算（`settled`），否则绝不进入资产提交阶段；非法 Usage 保持 `unknown_outcome` 可核账。
- `write` 进入 unknown 时记录 `recovery`：有已存回执为 `receipt`，无回执为 `external_invoice`，不把未知金额写成 0，也不释放未知占用。
- `openai_http.generate` 仅在 `finish_reason==stop`、无 refusal、role==assistant 且 content 为合法字符串时返回可解析内容；否则 content 为 null，费用照常结算。
- `acknowledge` 更新 `row_version` 与 `updated_at`，保留审计中的人工原因与时间，并遵循 CAS/幂等；人工确认后仍重新检查剩余预算。

### 修复后通过证据

- 上述 4 个新测试全部通过；style 全量 29 OK（原 25 + 新增 4）。
- contract 8 OK、local 8 OK、pilot 20 OK；TypeScript/Vite 通过（主包 825.36 kB）。
- Chromium 01A、02A 手工与 synthetic、01B Pilot 全通过；audit、gates、recovery、intent_faults 退出 0。

- 实际受测代码 SHA：`fb2dd8517e5a78da3d765f50d769df6a30c08ad2`
- 最终提交 SHA：本证据提交（仅更新本文件）

### 尚未实现的外部账单核对

无已存回执的 unknown 任务被标记为 `recovery=external_invoice`；供应商最终发票核对、账单文件解析与人工调额仍是后续真实付费验收事项，本轮未实现、未调用真实收费 API。

## 剩余风险

- `project` 预算按累计占用（含 `pending_invoice` 的 `estimated_cost`）保守计算，发票核对前不释放。
- 输入 Token 估算用字节上界 + 512 余量，偏保守，不替代真实 Usage。
- 费率 7 天过期，模型允许列表需操作者更新。
- 未决操作放弃只清除本地记录，不撤销服务器账本。

## 02A.UX.1 UI 回归修复与功能保全

### 失败复现（基线 `4b8dde1`）

- 全局 `aside` 选择器同时命中内部 style-list 的 `<aside>`，导致内部列表变成 fixed 覆盖层，遮挡全局导航；编辑区被压至 280px。
- 已有风格后“＋ 新方向”进入新草稿（`ref=null`）时，审计行过滤访问 `ref.revision_id` 抛 `TypeError`，出现 pageerror。
- UX 改版删除了任务管理面板与色板/预算增删、历史对比，Provider Gateway 管理能力缺失。

### 修复

- `apps/web/main.tsx`、`style.css`：全局侧栏改用 `.app-sidebar` 作用域；style-list 由 `<aside>` 改为 `<div>`，消除覆盖与压缩。
- `apps/web/Style.tsx`：审计行按 `ref` 防护；`load(savedId)` 以 force 方式打开已保存修订，避免 dirty 切换确认误拦截；恢复 Provider Gateway 任务面板（状态/失败原因/pause/resume/cancel/reconcile/acknowledge/费用与审计），busy/pending 时显式禁用操作；恢复色板与分类预算增删、历史对比、修订来源/时间/摘要；状态区分草稿/历史/已批准/当前生效/拒绝/退回修改/撤销批准；未保存切换给出确认；选用后提示下一阶段未开放。
- `apps/web/style-smoke.mjs`：新增 1280/1440/1920 视口导航可见性、第二手工风格、色板与预算增删、历史对比、状态标签、任务面板、无 pageerror 断言。

### 修复后回归

- contract 8 OK、local 8 OK、pilot 20 OK、style 29 OK；TypeScript/Vite 通过。
- Chromium 01A 通过；02A 手工通过（第二风格创建、色板/预算增删、对比、审批状态）；02A synthetic 通过（全新项目完整创作闭环 + 任务面板 + 无 pageerror）；01B Pilot 通过。
- audit、gates、recovery、intent_faults 退出 0。
- 截图已更新：`overview.png`、`style-empty.png`、`style-manual.png`、`style-synthetic-proposal.png`、`style-synthetic.png`。

- 实际受测代码 SHA：`ef0f33c5ee0e0e8aca2ab0269357f174fb5d411a`
- 最终提交 SHA：本证据提交（仅更新本文件）

### 剩余风险

- 切换侧栏阶段（跨页面）时未保存的 Style 编辑暂未全局拦截，仅风格内部切换与浏览器刷新有确认/保留；跨页面前端未保存草稿仍可能丢失，后续可提升为全局路由守卫。

## 02A.UX.1.1 最终最小修正

### 失败复现（基线 `66ecb69`）

- `decisionOf()` 用 `find` 返回第一次审核决定，revoke 后仍显示 approve 状态。
- 新建草稿（`ref=null`）的 `dirty` 恒为 falsy；重复点击当前风格或新建方向会静默丢弃未保存内容。
- busy/pending 时生成、保存、审批、选用按钮未禁用，仅靠事件处理器 return，界面未反映真实状态。

### 修复

- `decisionOf()` 改为按 history 顺序取最后一次命中该 `revision_id` 的有效审核决定。
- `dirty` 对新建草稿用 `JSON.stringify(d) !== JSON.stringify(blank())`，已有修订用 payload 比较；`open()` 在 dirty 时统一确认，`load(savedId)` 以 force 打开；新增 `onDirty` 回调 + `beforeunload`，切换生产阶段/项目时若未保存则确认。
- busy/pending 时显式禁用生成、保存、审批、选用、列表切换与编辑区，显示“处理中…/待核对…”，保留核对与恢复按钮。

### 测试

- `tests/style/test_styles.py` 新增 `test_review_transitions`，覆盖 approve→select→revoke、revoke→approve、reject→approve、request_changes→approve。
- `style-smoke.mjs` 新增：revoke 覆盖 approve 的状态显示、dirty 取消保留/确认切换、pending 下生成与列表禁用。

### 修复后回归

- contract 8 OK、local 8 OK、pilot 20 OK、style 30 OK；TypeScript/Vite 通过。
- Chromium 01A、02A 手工与 synthetic、01B Pilot 全通过；audit、gates、recovery、intent_faults 退出 0。
- 截图已更新：`overview.png`、`style-synthetic.png`。

- 实际受测代码 SHA：`a36cda25507f184e6a301a168bd0629d66c8f1af`
- 最终提交 SHA：本证据提交（仅更新本文件）
