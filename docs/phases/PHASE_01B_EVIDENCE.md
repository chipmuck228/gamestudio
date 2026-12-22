# Phase 01B · 单资产 P05 验收记录

**状态：隔离技术流程已运行。正式 Pilot 审批、Mac 人工验收及独立代码审核待完成。** 本文中所有审核操作和 v0001 都属于临时工作区中的自动化测试身份。没有替用户批准真实资产。临时数据没有注入日常环境，Git 仅跟踪浏览器截图，不跟踪生成模型、工作副本或密钥。

- main 基线 `b17e1fc98b4c326c2193d5f956a1eed40f467e3d`，实现分支 phase/01b-first-real-asset。
- 实现及受测代码 `91b047a81a84156e551f2cd3a60de4d81243d69b`。该提交后仅增加文档与截图。当前分支含证据的准确 SHA 由 `git rev-parse HEAD` 及 PR headRefOid 给出。
- macOS arm64，/opt/homebrew/bin/python3 3.13.7，Python sqlite3 3.50.4，PATH sqlite3 CLI 3.53.4，Node 24.7.0、npm 11.5.1、Three.js 0.180.0、Vite 6.4.3。Blender 4.5.1 LTS（后台 factory startup 读取到一个场景）。Godot 从用户提供的 Downloads 应用包执行，4.6.2.stable.official.71f334935。PATH 未提供 Godot；不配置路径的 01A 回归验证了降级。
- 预检在修改前执行，工作区干净，原契约 8/8、本地 API 8/8、Chromium 01A 回归通过。使用临时目录、19876 与 19877，未停用户 18766 实例，未访问日常 .local 数据。未安装大型软件、调用付费服务或进入 Phase 02。

## 实现与边界

|位置|职责|
|---|---|
|packages/storage/local.py|SQLite v1 → v2 在 IMMEDIATE 事务追加 pilot、events、intents。原项目、成员、幂等回执和归档状态保留。pilot 按项目保存单资产 head、审核索引、Job 与 Attempt JSON；文件记录为不可变事实。升级前先停目标实例并备份完整数据目录，回滚使用配套旧代码和整套备份。|
|packages/pipeline/core.py、draft.py|读取 0.1 Schema，离线校验。生成原创 SVG 街景立面作为上游输入，非模型预览。先存草稿 spec 供清单引用，再按风格、场景、清单、规格、计划顺序人审。仅支持 not_required，规格 inferences 保存理由，人审需补充说明。无 ReferenceSet 实例，不用空 Ref。未变化输入复用，变更清除受影响批准。仅能引用同项目已存在的记录，按追加顺序防环。历史 parent 作为 lineage 保留，不要求 parent 仍是 head。|
|packages/pipeline/jobs.py、coordinator.py|单本地协调线程、事务领取、30 秒租约、子进程轮询续租、attempt fence、两次尝试及 3 秒退避。过期且旧进程组可确认消失才回收，未确认时等待。取消或暂停停止进程组，恢复从新尝试开始。终态不复活。未接 Provider，unknown_outcome 保留。|
|packages/pipeline/worker.py、workers/blender|受限 box_builder 0.1，0.1-candidate，最多 240 个无旋转 box、32 种纯色材质，坐标绝对值 ≤5 m，边长 0.0005–5 m。操作、材质和部件显式检查。指纹含脚本及 Godot 校验脚本摘要，实际工具版本写入 job.json / stats.json。固定 argv、独立 HOME、进程组、时间及目录用量限制。协调器验证输出入库并写 result.json。|
|apps/api/pilot.py、apps/web/Pilot.tsx、Preview.tsx|同源工作台共用七阶段导航。手工输入、Schema 编辑、决议、队列、预览、修订、候选与库。只接受 session 中的 local 管理员写，reader 只读。浏览器须加载 GLB 与预览、勾选确认并说明理由。服务端核对该会话的工件请求，无法证明实际观看者身份或审美判断。|
|packages/pipeline/release.py|运行时 EditSession 及 PublishIntent。只读基底复制到 working/manual，提交时校验会话、基底、摘要、长度和外部依赖，重新导出及 QA。过期副本保留，需以最新基底新建会话并手工重放差异。自动生成不得移动 manual_edit head。版本目录独占创建，manifest 只列包内内容，自身及 COMMITTED.json 不进入摘要循环，独立批准记录由 marker 引用。|

规范映射采用 REVIEW 二审和 V0.2。未修改 Schema。Phase 01A 的 /projects、/health、/ready、/capabilities、/pair、/session 及严格路径保护保留。新增路由前缀为 `/api/v1/projects/{pid}/`。单试点使用受限复合草稿入口，客户端不能在其中传入决定、报告或系统生成引用。所有写入要求 Origin、CSRF、会话、Idempotency-Key，项目权限在回执重放前复核。命令体采用 command/payload，聚合 version 用于 CAS，job_action 用任务版本，queue_build 按精确 plan_ref 固定。

|相对路径|契约|
|---|---|
|GET assets、assets/P05、review-inbox|单资产投影、head、状态、记录、测试之外的空项目仅提供可编辑默认值|
|POST assets/P05/draft|候选扩展，draft + expected_row_version，显式创建或修订输入链|
|POST records，GET records、records/{revision_id}|new_revision 限已有 spec、plan 的允许字段，按项目唯一 revision_id 查询及列历史|
|POST reviews|submit_review，门与摘要绑定，模型及发布还要求对应技术与 Godot 证据|
|POST assets/P05/build，GET jobs、jobs/{jid}，POST jobs/{jid}/action|queue_build 202，job_action 暂停、恢复、取消或重跑|
|GET artifacts/{sha256}、artifacts/{sha256}/content|项目内元数据和验摘要字节|
|POST assets/P05/edit-sessions，GET edit-sessions/{sid}/artifact，POST assets/P05/edit-sessions/{sid}/submit|create_edit_session，读取受控工作副本摘要，submit_edit 202|
|POST assets/P05/release-candidates、assets/P05/publish|prepare_release、publish 均为 202 + job_id，独立批准后才可提交|
|GET publications、catalog|验包后返回 published 或 degraded，无直接导出端点|

## 复现与结果

仓库根目录，scripts/setup.sh 安装项目依赖。以下使用本机已安装的 Headless Chromium。其他 Mac 指定自己的 CHROME_BIN。每次 pilot-smoke 首行打印独立临时目录，后续将其设为 ROOT。切勿传入日常工作区。SCREENSHOTS=1 重新生成测试截图。

```sh
npm --prefix apps/web run build
.venv/bin/python -B -m unittest discover -s tests/contract
.venv/bin/python -B -m unittest discover -s tests/local
.venv/bin/python -B -m unittest discover -s tests/pilot
export CHROME_BIN="$(echo ~/Library/Caches/ms-playwright/chromium_headless_shell-1243/*/chrome-headless-shell)"
SMOKE_PORT=19876 node apps/web/smoke.mjs
export GODOT_PATH="$HOME/Downloads/Godot.app/Contents/MacOS/Godot"
SCREENSHOTS=1 node apps/web/pilot-smoke.mjs
export PYTHONPATH=.
.venv/bin/python tests/pilot/audit.py "$ROOT"
.venv/bin/python tests/pilot/gates.py "$ROOT"
.venv/bin/python tests/pilot/recovery.py "$ROOT-prepared"
```

最终 TypeScript / Vite 退出 0。Python 三组分别 8、8、11 通过，合计 27 通过、0 失败、0 跳过。两套 Chromium 流程、audit、gates、recovery 各退出 0。01A 仅把七阶段空态断言替换为新工作台标题。Vite 提示主包 811.74 kB，未做代码拆分。

![真实 GLB、Three.js 和 Blender 渲染](screens/pilot.png)

浏览器实测项目创建、输入批准、排队、真实 GLB 加载、三正交视图、线框、包围盒和透视切换、request_changes、重建、编辑副本、重新 QA、模型和候选分别审批、发布、停服重启及资产库。测试通过 tests/pilot/edit_copy.py 在临时副本上用 Blender 将 mint 改为紫色；这不是用户 GUI 编辑。截图为修改前。测试数据根目录如下，系统可能清理临时目录。

```text
/private/var/folders/nl/smdzxlv55y35040tbf0y4ntm0000gn/T/studio-mTiRE3
projects/prj_1d221dfcd9234c6a9d0d5a94e7424954/releases/P05/v0001/
```

|包内文件|字节|SHA-256|
|---|---:|---|
|model/asset.blend|1093924|7081a87b1202969ff6eb9720c70c4a980430ee8e01326ccb6d7fc7b377e1a2f7|
|model/asset.glb|157692|c82950824e6d97d9b92ef68b3b226ca96b3e6848b98e61810dd66bce82ef1c38|
|previews/preview.png|385795|f115d06cfd5dc823c4dd973ce314b92d2a7d73f771ae6c7760046e6c1456e121|

manifest 摘要 `37bd4218535efadd0fe08e3575af2817ae4ec7ee234b183309a5b34f810fe6d1`。审计按原始字节验证 25 条记录、全部输入先后顺序、3 次模型修订的原始文件、blob 和清单中 24 个文件。手工流程修订 r_8c8706b2e1ee4639aa8228a3f1383635，最终尝试相对项目路径 jobs/r_7949e7738f8445218e56c48ec6b9c549/r_f4674ea3f5104248aeaabc9f996a3fdc/。包含 build.log、job.json、result.json、output/、engine0/engine.log 和 engine1/engine.log。

Blender 使用 --background --factory-startup --disable-autoexec --python-exit-code 1 --python workers/blender/build.py，经 build 或 manual 和独立 roundtrip 进程。实测 1,224 三角面，Blender XYZ 0.95 × 0.75 × 1.85 m，基底 z=0。GLB 自含，无外部贴图。Godot 在两个新临时工程中各执行 `--headless --path DIR --import` 和 `--headless --path DIR --script res://verify.gd`。首次开发调试发现节点未进入树，已改为延迟检查。最终两次均得到：

```json
{"base":0.0,"right_front":true,"size":[0.949999988079071,1.85000002384186,0.75],"triangles":1224}
```

面板在右前方，底部中心、材质、无外部纹理和 BoxShape3D 覆盖通过。只由导出器执行 (x,z,-y)。技术结果只覆盖此 GLB 在该 Godot 版本上的 headless 导入和实例化。

## 不变量与故障矩阵

|范围|执行证据与边界|
|---|---|
|INV-01/03/04/06/16|test_chain、test_policy、gates 及 audit 检查跨项目、错摘要、过期目标、撤销、阻断 QA、拒绝后历史保留、自动化审核拒绝。DAG 由只能引用既有记录保证。未做任意数据库破坏下的图修复。|
|INV-05/07/14|test_worker 拒绝非法操作、未知材质、组件缺失和非有限值。模型数据与放置独立，gates 验证人工 head 保护。未实现自动 rebase 或多资产切换。|
|INV-08/09、ARCH-019|test_chain/test_policy 测重复入队、认领、错误 fence、迟到、输入变化、暂停、取消、存活进程组禁止重领、租约回收和有限重试。test_worker 用真实短命子进程测非零退出、超时、取消、稀疏文件磁盘限额。未做付费请求、并发压力或在 Blender 启动与首次心跳之间强杀协调器的实验。|
|INV-02/10/11/15、ARCH-020|test_policy 覆盖拒绝越权、路径、符号链接、篡改、迁移、独占 rename。gates 测重复发布返回原任务。recovery 在独立副本中以 os._exit(73) 强制退出，rename 前及 rename 后登记前两种情况各连续恢复两次，只有一个 published。篡改或撤回批准后 QUARANTINE，不上架。登记后移除 GLB 得到 degraded。未模拟物理断电。|
|INV-12/13、ARCH-017/018/021/022|真实 Blender、Godot、Chromium、最小进程环境、项目级访问测试。未做 Godot 图形窗口截图、物理碰撞运动实验、云部署、恶意文件沙箱认证或 Linux 实机验收。|

## Mac 人工操作与剩余门禁

为避免影响已运行实例，使用独立检出目录和新数据根，不要与旧版共用数据库。建议端口 19879。

```sh
export PORT=19879 DATA_ROOT="$(mktemp -d)"
export BLENDER_PATH=/Applications/Blender.app/Contents/MacOS/Blender
export GODOT_PATH="$HOME/Downloads/Godot.app/Contents/MacOS/Godot"
scripts/setup.sh
scripts/start.sh
scripts/status.sh
```

1. 在 http://127.0.0.1:19879 用启动提示的私有文件配对。保留同一终端和 DATA_ROOT 供重启、换码与停止使用。
2. 创建独立验收项目，打开「资产提取」，核对手工草稿 JSON、原创场景和每个输入快照。**请负责人在正式批准前确认宽深高 0.95/0.75/1.85 m、预算 3000、原创及外部素材权利、Godot 4.6.2 目标和无需多视图的理由。** 不认可就修改草稿或退回，不要批准。
3. 依次审核风格、场景、资产清单、规格和计划。提交构建，观察任务和 QA。拖动旋转、滚轮缩放，对照正交视图和 Blender 渲染。评语后退回、重建，检查 revision 和 SHA 变化。
4. 创建副本，在 DATA_ROOT 下显示的 working/manual 会话内用 Blender 打开 asset.blend，改纯色材质并保存。不要从发布目录编辑。提交说明，检查 manual_edit、重新导出及报告。若 head 变化，从最新版本重新创建副本并手动重做。
5. 仅在实际查看并接受后批准模型。准备候选、核对 manifest 摘要、独立审核发布。点击正式发布后，在资产库核对版本；scripts/stop.sh 后重新启动配对验证。结束执行 scripts/stop.sh。

本期只适合可信本机单用户试点。共享工作台按七阶段标示当前环节，编辑器为结构化 JSON；无独立多视图上传界面。无贴图、圆柱或复杂动画支持。受控副本仍由 Blender 解析，disable-autoexec、磁盘轮询和超时不能替代系统沙箱，无独立 CPU/内存硬限额，勿提交不可信 .blend。Godot 缺失或失败时阻断审批；没有发布导出或修复 UI。需要人工复核 UI、视觉质量、权利与真实审核身份。下一步先独立评审和 Mac 验收，后续能力另行授权。DSL 保持 Candidate。

## Phase 01B.1 · PR #4 可靠性复审

审核基线 `57706d6142aabe6ec6a2dc0f1f7a2d71e41099d6`，实际受测实现 `2707f4bcbe27bf588a9fa29972477720d5f7f84d`。随后只追加证据。上文数据为首轮，冲突处以下文为准。未改 0.1 Schema、DSL、UI 或数据库结构。未使用 18766 / 19879 服务及其数据。

### 五项根因与修正

1. **Worker 启动登记**。原 Popen 到首次心跳之间可以产生无登记的运行工具。jobs.claim 在事务中保存 claimed、attempt_id 和 fence。worker.execute 每次启动前通过 coordinator.pulses 提交 starting 和独立启动 token。新会话子进程先用隔离 Python 等待匿名管道，只有 PGID、attempt、fence 和 registered 状态落库后，唯一写端才发送许可字节；此前父进程死亡只产生 EOF，不能 exec 工具。注册之后用同一 PID exec，维持租约。恢复先扫描所有项目，检查启动状态及身份，旧组存在、权限不足、旧数据缺身份或登记不一致都停止派发。只向持有 Popen 且尚未回收的直接子进程组发送取消信号。重启后只做组存在性探测，不向历史 PID 发送终止信号。PID 复用按不确定处理，可能延迟恢复。旧版无启动证据的活动任务须人工核对，不能仅清空 PID 或删除文件强行恢复。
2. **发布恢复**。原普通异常路径会将 PREPARED 对应 job 置为 failed。现在 prepare_intent 核验有效租约并固定 job key、attempt、fence、candidate、approval 和摘要。提交之后由 release.recover 持单协调器写事务接管，不再依赖旧执行租约。普通异常或事务提交失败保留 PREPARED。只有 staging 存在时复核并独占 rename；只有正式目录存在时重新同步父目录、验包并登记；两者同时存在或均缺失、身份不一致、批准撤回、输入过期或内容损坏时 QUARANTINE。发布记录、索引、任务终态和 COMMITTED 回执同事务提交。版本从候选、intent 和目录保留情况分配。无原始 fence / job key 的旧 PREPARED 不猜测身份，不自动上架。原文件保留供人工审计。
3. **Attempt 上限**。原恢复与失败逻辑硬编码 2，暂停重领没有统一预算。max_attempts 是同一 Job 的总认领次数，包含第一次、已启动后暂停、失败、失租及自动重试。排队时暂停不消耗次数。运行中暂停须尚有下次额度，最后一次只能继续或取消。恢复回到 queued，claim 再次检查预算；旧数据若已耗尽则拒绝继续。状态转移白名单拒绝复活终态。人工重跑需新 nonce 和新 job_id，同请求回放仍去重。
4. **QA**。原报告复用了同一段总体统计。workers/blender/build.py 记录源网格与回读的最小面积、变换行列式、控制区位置、材质集和组件。check.gd 实测 AABB 及碰撞中心和尺寸。packages/pipeline/qa.py 分别计算 FILE_SET、COMPONENTS、GEOMETRY、DIMENSIONS、ORIGIN、TRANSFORM、MATERIAL_UV、GLB_ROUNDTRIP、GODOT_SMOKE、COLLISION。每项附 observed、expected、result、severity 和文件引用。纯色材质槽与无外部依赖仍是阻断检查，未使用贴图时单独 UV 为 not_applicable，规格声明 lod_required=false 时 LOD 为 not_applicable。core.qa 要求必需项全部有阻断级通过证据。无法生成可解析输出时任务失败，不捏造逐项报告。
5. **历史与正式版本**。artifacts/{sha256}/content 是授权范围内的历史工作字节，可用于回看。catalog / publications 按正式回执、marker、manifest 和正式目录逐文件验包，任何缺失或损坏都 degraded。未登记目录不可见。禁止以 Blob 自动补齐或冒充正式版。未来正式导出必须重新鉴权、锁定项目和版本、核对 COMMITTED 登记与候选及审批、检查来源权利与撤销策略、校验正式目录无链接或额外文件、逐文件验大小及摘要，并验证实际导出字节；任一失败停止导出。当前没有正式导出接口。

### 故障注入和回归结果

|执行项|实测证据|
|---|---|
|tests/pilot/test_process.py|7/7。子进程中断协调器，分别覆盖 Popen 前、Popen 后未登记、登记后未许可、已运行、取消中断、未知身份、真实 Blender 后台实例。重开 Store 后强制过期租约，活进程组阻止派发，旧进程结束后新 fence=2，取消保持 cancelled。真实 Blender 写出独立 old.blend 验证旧执行确实完成。|
|test_chain、test_policy|连续排队暂停恢复后仍为零次，运行暂停再恢复消耗第二次，最后一次暂停被拒，终态不再认领，新 nonce 建新 Job。保留旧失租、迟到、权限与路径测试。|
|test_measurements.py|实际 Blender 生成及回读宽度约 0.95 m，隔离规格故意设为 1.05 m；技术报告仅 DIMENSIONS 失败。人工批准入口及准备候选均被阻断。|
|tests/pilot/recovery.py|原 os._exit(73) 四个场景全部保留并通过。rename 前后恢复两次仍仅一个版本，篡改与撤回进入隔离，正式 GLB 缺失为 degraded。|
|tests/pilot/intent_faults.py|6 个分支全部通过。PREPARED、marker、rename 后 RuntimeError，以及延迟外键约束引发 SQLite COMMIT IntegrityError。四例均确认无上架、仍 PREPARED，再令租约过期、恢复再次抛错、连续两次恢复，仅一个发布记录。改写正式 GLB 后仍可读历史 Blob，正式包连续两次 degraded。另测错误 fence、上游批准失效均隔离。|
|构建与总回归|TypeScript / Vite 退出 0，主包大小警告仍在。契约 8/8、本地 8/8、Pilot 20/20，共 36 通过，0 失败，0 跳过。两套 Chromium、audit、gates、recovery、intent_faults 分别退出 0。|

本次 Chromium Pilot 测试根为临时目录 `/private/var/folders/nl/smdzxlv55y35040tbf0y4ntm0000gn/T/studio-MBlGlS`。隔离工作副本 r_98bf7a69d05d444b9609adeba96c86c3，发布目录 projects/prj_e91828a0b4ea4db8940ea2102f685590/releases/P05/v0001。核对 25 条记录、24 项清单文件。GLB 157692 字节，SHA-256 `c82950824e6d97d9b92ef68b3b226ca96b3e6848b98e61810dd66bce82ef1c38`。Blender 4.5.1 LTS 实际构建和 clean import，Godot 4.6.2 两个独立工程导入，1224 三角面，碰撞尺寸 XYZ 约 0.95 × 1.85 × 0.75 m，中心 (0,0.925,0)，右前侧检查通过。全部审批为隔离测试身份。

### Mac 复测与人工验收

在独立检出和临时根使用上文工具版本，已有依赖时执行下列命令。ROOT 取 pilot-smoke 首行实际输出，仅使用已停止的隔离测试目录。

```sh
export PYTHONPATH=. GODOT_PATH="$HOME/Downloads/Godot.app/Contents/MacOS/Godot"
export CHROME_BIN="$(echo ~/Library/Caches/ms-playwright/chromium_headless_shell-1243/*/chrome-headless-shell)"
npm --prefix apps/web run build
.venv/bin/python -B -m unittest discover -s tests/contract
.venv/bin/python -B -m unittest discover -s tests/local
.venv/bin/python -B -m unittest discover -s tests/pilot -v
SMOKE_PORT=19876 node apps/web/smoke.mjs
SMOKE_PORT=19877 node apps/web/pilot-smoke.mjs
PYTHONPATH=. .venv/bin/python tests/pilot/audit.py "$ROOT"
PYTHONPATH=. .venv/bin/python tests/pilot/gates.py "$ROOT"
PYTHONPATH=. .venv/bin/python tests/pilot/recovery.py "$ROOT-prepared"
PYTHONPATH=. .venv/bin/python tests/pilot/intent_faults.py "$ROOT-prepared"
```

人工验收沿用上文操作，将端口改为闲置的 19880。运行中暂停一次、恢复并核对第二次 attempt 和关闭页面后任务状态；查看技术与 Godot 报告逐项数据。只在可丢弃的测试目录演练故障。确认审批、发布和重启后库状态。尚未强制内核实际复用特定 PID，测试用独立现有进程组及缺失登记模拟歧义；未测试主动逃离进程组的非受信工具、物理断电、磁盘损伤或真实用户授权。未增加通用纹理或导出功能。等待独立审核和 Mac 人工验收。
