# Phase 02A · S1 美术风格工作台

02A.4 复核修正已完成实现与离线回归。真实付费通道已实现但未进行线上验收，付费发送默认关闭。仍不合并，等待下一轮独立源码复审与用户 Mac 人工验收。未实施 02B，未调用真实收费 API。

## 本轮根因与修正文件

| 问题 | 根因 | 修正文件 |
|---|---|---|
| P1 风格页与 Pilot 同时挂载 | `main.tsx` 中 `view === 1` 渲染 Style，`view > 0` 又渲染 Pilot | `apps/web/main.tsx`、`apps/web/smoke.mjs`、`apps/web/style-smoke.mjs` |
| P1 真实 Provider 安全发送协议 | 此前只有离线编解码，无真实 HTTP Transport、预算预留、结算与未知结果占用 | `packages/providers/openai_http.py`（新增）、`packages/providers/style.py`、`packages/pipeline/style_jobs.py`、`apps/api/styles.py`、`apps/web/Style.tsx`、`.env.example`、`deploy/local/control.py` |
| P1 S1 故障恢复 | 缺乏真实 SQLite 事务、独立子进程、COMMIT 失败与并发预算竞争测试 | `tests/style/test_paid.py`（新增）、`packages/pipeline/style_jobs.py` |
| P2 Web 未决操作恢复 | `Style.tsx` 的未决操作只存内存，刷新即丢失 | `apps/web/Style.tsx`、`apps/api/styles.py` |

## 版本与受测 SHA

- 实际受测代码 SHA：`6618805ba67730ded2b896a38a8a6f839ed26b9d`
- 其前一代码提交：`59aaf413a585b6a3e8d3cb6187a0fa3cf9c10786`
- 设计基线 `41461d271f41702778564bc8b0a9f82e29618baa`，见 [契约映射](PHASE_02A_DESIGN.md)
- 复核前头部：`5cc77b9620c117db3fa43374c962967221640e09`

证据提交仅更新本文；执行 `git diff --name-only 6618805 HEAD` 可核对该差异。

## 真实 Provider 安全发送协议

Transport 为 fail-closed 的 `http.client` 实现，无重定向、无 SDK 重试、无代理发现、不持久化凭据。API Key 仅存在于服务进程环境，不进入任务记录、回执或前端。

按当前官方 API 文档核实（`developers.openai.com`）：端点 `POST /v1/chat/completions`；请求字段 `model`、`messages`、`max_completion_tokens`、`response_format: {"type":"json_object"}`、`service_tier:"default"`、`store:false`；响应身份 `object=="chat.completion"`、`id` 以 `chatcmpl-` 开头、`usage.prompt_tokens + usage.completion_tokens == usage.total_tokens`。请求追踪使用客户端请求头 `X-Client-Request-Id`，提供方响应头 `x-request-id`。价格单位为每 1M tokens；默认模型 `gpt-5.4-mini-2026-03-17` 的官方费率为 Input $0.75、Cached input $0.075、Output $4.50。模型名可由 `STYLE_MODEL` 覆盖，费率必须由操作者放入 `STYLE_PRICING` 并携带 `version` 与 `verified`（UTC ISO），超过 7 天视为过期拒绝发送。所有金额以 nano-USD（1e-9 USD）整数存储，即 `input=750` 表示每 token 0.00000075 USD，等价 $0.75/1M。

四类金额在任务账本中显式区分：

| 字段 | 含义 | 生命周期 |
|---|---|---|
| `reserved` | 应用侧预算预留（发送前按费率估算的最高费用） | 创建时设为 `maximum`；终态归零 |
| `hold` | 无法确定的收费占用（结果未知） | 进入 `unknown_outcome` 时由 `reserved` 转入；核账或明确未发送时归零 |
| `estimated_cost` | 按 Provider 返回 Usage 与费率计算的应用侧预估实际成本 | 回执核验后写入；供应商最终账单核对前保持 |
| `bill` | 供应商最终账单 | 本轮保持 `null`，留作后续核对状态 |

`billing` 为文本状态：`reserved` / `not_sent` / `unknown` / `pending_invoice`。预留与结算算法：

- 发送前输入 Token 估算 `est_input = len(UTF-8(请求参数 JSON)) + 512`，字节长度是 byte-level BPE Token 的保守上界。
- 最高预留 `maximum = est_input * input_rate + 2048 * output_rate`。
- 事务内校验 `maximum <= single` 且 `occupied + maximum <= project`，其中 `occupied = Σ(reserved + hold + estimated_cost)`（仅计入带费率的任务）。
- 成功后 `estimated_cost = (input-cached)*input_rate + cached*cached_rate + output*output_rate`，`reserved` 归零，`billing=pending_invoice`。
- 超时、崩溃或响应缺失进入 `unknown_outcome`：`hold=maximum`、`reserved=0`、`billing=unknown`、`estimated_cost` 保持 `null`，未知金额绝不写成 0。

请求与响应追踪：任务 `client_id` 为本地唯一身份并作为 `X-Client-Request-Id` 发出；收到响应后把提供方 `x-request-id` 写入 `attempt.provider_request_id`，把 `chatcmpl-*` 写入 `completion`；核账要求 `receipt.request_id == client_id` 且 `receipt.trace == attempt.provider_request_id`。

拒绝发送的条件：模型不支持、价格无法确认或过期、超出单次或项目预算、未开启 `STYLE_PAID=yes` 或缺少 API Key，均直接拒绝且不产生未知占用（`billing=not_sent`）。`unknown_outcome` 禁止自动重发；人工风险确认后新建请求必须携带当前未知任务列表作为 `X-Confirm`，新请求使用新的任务身份，旧记录保留。

## 未知结果恢复矩阵

独立子进程 + 真实 SQLite 事务测试覆盖以下故障点。除非另有说明，重启后均不重复生成草稿、不自动重发收费请求、不把未知金额写成 0。

| 故障点 | 落盘状态 | 重启后行为 | 结果 |
|---|---|---|---|
| 意图落盘前退出 | 无任务 | 无任务 | 无草稿、无费用 |
| 意图已落盘、尚未发送时退出 | queued→running（租约内） | 租约过期后保守进入 unknown | `hold=maximum`，不自动重发，需人工风险确认 |
| 已发送、尚无响应时退出 | running | 租约过期后进入 unknown | 同上 |
| 收到响应、尚未保存回执时退出 | running | 租约过期后进入 unknown | 同上 |
| 回执已落盘、StyleProfile 未提交时退出 | running + receipt | 人工核账一次性成功，重复核账被拒 | 生成 1 条历史，`estimated_cost` 已计 |
| SQLite COMMIT 实际失败 | 全部回滚 | 重启后可恢复为 unknown 并核账 | 不丢已存回执，不生成草稿 |
| 错误 Fence / 过期 Attempt | running | `guarded` 拒绝，租约回收进入 unknown | 不覆盖新编辑 |
| 相同幂等键重复请求 | 回执 | 同键同体返回原结果，异体 409 | 不重复创建任务 |
| UNKNOWN 后重复启动 | unknown | 不重发，新请求需风险确认 | 旧任务保留 |
| 人工核账后重复操作 | succeeded | 再次核账 409 | 不重复入账 |
| 四并发请求对货币预算竞争 | 串行化事务 | 恰好预算内数量获准 | 不超预算 |

## 数据迁移与兼容

`packages/storage/local.py` 在核心 SQLite `user_version=2` 上用 `BEGIN IMMEDIATE` 维护 `modules` 表；`style` 模块 v1 建 `style_events`，v2 建 `style_jobs`，不重写 Pilot、intents、receipts 或 projects 表。StyleProfile 修订不可变、精确 Ref/Hash 审批、当前风格单独选定、撤销批准失效、同项目多风格、项目隔离、P05 独立生产链与已发布资产不被修改，均保持既有行为。AI 结果不会被提升为 approved，也不替换人工当前选择；未审或未知输入默认阻断。

## 实际回归

独立 DATA_ROOT 与独立端口，未停止现有服务，未修改现有验收数据库。Blender 无头模式与 Chromium 需要真实 GPU/mach port，在沙箱外运行；其余在沙箱内运行。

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

- TypeScript/Vite 退出 0，主包 824.52 kB，gzip 226.02 kB，保留 chunk 体积警告。
- contract 8 OK、local 8 OK、pilot 20 OK、style 17 OK。新增 `tests/style/test_paid.py` 覆盖付费通道 6 个崩溃点、SQLite COMMIT 失败、错误 fence、相同幂等键、UNKNOWN 后重复启动、人工核账重复操作、四并发货币预算竞争、真实 HTTP Transport 离线校验、价格策略阻断、发送前拒绝不产生未知占用。
- Chromium 01A 通过；02A 手工与 synthetic 通道均通过，含互斥路由、三次切换 + 刷新不重复挂载、丢失响应后先核对不重发、放弃本地记录不撤销服务器账本；01B Pilot 通过。
- Blender/Godot 原 Pilot 链在隔离根 `studio-KYCHla` 运行，25 记录、24 文件；GLB 157692 字节，SHA-256 `c82950824e6d97d9b92ef68b3b226ca96b3e6848b98e61810dd66bce82ef1c38`。audit、gates、recovery、intent_faults 退出 0。

## 未联网测试范围

真实付费通道默认关闭，本轮未调用真实收费 API。未运行线上 smoke、未验证供应商错误响应体脱敏、未验证真实 `x-request-id` 与账单文件、未完成供应商最终发票核对。供应商账单核对为后续人工流程，`bill` 保持 `null`。以上均为「真实 Transport 已实现并通过离线测试，线上调用未验收」。

## Mac 人工验收

在独立检出中执行 `scripts/setup.sh` 后，保持同一终端：

```sh
export DATA_ROOT="$(mktemp -d)" PORT=19881 STYLE_PROVIDER=manual STYLE_TEST=0
scripts/start.sh && scripts/status.sh && scripts/pair.sh
```

访问 `http://127.0.0.1:19881`，用一次性配对码连接，新建 Sakura Town 测试项目，进入风格建议：保存、改色与预算、比较历史、批准并明确设为项目风格；刷新并用 `scripts/stop.sh` / `scripts/start.sh` 重启后核对选择；撤销后核对生效指针清空。之后仅在隔离根执行 synthetic 通道：`STYLE_PROVIDER=synthetic STYLE_TEST=1` 重启，请求建议、选草稿、改名保存、批准、再请求第二份并确认旧批准不变。真实付费验收需用户先明确授权模型、费率、成本上限与发送范围，再单独提供 `STYLE_API_KEY` 与已核实的 `STYLE_PRICING`；本阶段未执行。

## 剩余风险与限制

- `project` 预算按累计占用（含 `pending_invoice` 的 `estimated_cost`）保守计算，供应商最终发票核对前不释放，可能长期占用项目额度。
- 输入 Token 估算用字节上界 + 512 固定余量，预留偏保守，不替代真实 Usage。
- 费率仅 7 天有效，模型名与费率均需操作者通过环境配置更新并重新核实。
- 未决操作放弃只清除本地记录，不撤销服务器账本；这是刻意设计，避免误解为未知收费请求的安全重试。
- 真实 HTTP 错误、供应商账单格式与长期运行尚需线上验收。
