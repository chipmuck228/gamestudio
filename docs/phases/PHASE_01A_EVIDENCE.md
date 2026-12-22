# Phase 01A 本地工作台验收记录

基线 db6309a0c8fe037ed7e0b2a26fe1dc8514bfd130。Phase 00 已获授权进入 01A。仅实现本地项目管理、七阶段导航和环境检测。V0.2 与 REVIEW 二审增补优先，未修改契约 0.1。

## Mac 操作

实测 macOS arm64、Python 3.13.7、Node 24.7.0。使用现有 uv 和 npm，项目依赖装在 .venv 与 apps/web/node_modules，无全局升级。无 uv 时脚本走 venv + pip（本次未测该分支）。可选 .env 仅支持 .env.example 列出的原始 KEY=value，进程变量优先，路径不加引号。使用专属本地目录，当前用户所有，权限 0700。勿将自定义目录放入 Git。工具配置仅指向可信的绝对可执行文件。

```sh
scripts/setup.sh
scripts/start.sh
scripts/status.sh
```

访问 http://127.0.0.1:8766 。打开启动提示的一次性配对文件（默认 .local/pair.key），将内容粘贴到密码框。服务端核验后删除文件，发送 HttpOnly SameSite=Strict 会话 cookie。会话在内存中保留 12 小时。配对码 5 分钟内有效。过期或更换浏览器执行 scripts/pair.sh，读取新文件，无需停服。日志位于数据目录 studio.log。停止使用相同 DATA_ROOT。

## 边界与决策

- apps/web 使用 React、TypeScript 和 Vite 静态构建，apps/api/main.py 同源提供 UI 和 FastAPI。packages/contracts/web.py 定义 Pydantic 类型。apps/api/service.py 协调成员、事务、回执与 CAS，packages/domain/project.py 管理项目生成，packages/storage/local.py 管理 SQLite 与 artifacts 入口。deploy/local/control.py 仅允许回环，进程独占文件锁。停止时核对 UID、PID、命令和实例随机值，通过私有文件请求退出，不发送 kill。
- POST /pair 只接受本机配对码头，GET /session 提供会话 CSRF 值。业务请求核验会话，写入要求匹配的 Origin、Host、CSRF、Idempotency-Key。单本地所有者 local，从服务端会话派生。授权数据保存在 members，admin 可写，reader 仅读。当前没有多用户管理，信任同一 OS 账户及本机工具，勿用代理公开服务。
- GET /projects 按 created_at、project_id 排序，游标取末项 ID，默认 20、最多 100。POST 仅 name、target=godot4。GET /projects/{id} 返回强 ETag，PATCH 传 name、expected_row_version，DELETE 无 body，强 If-Match。写事务 BEGIN IMMEDIATE，receipts 按身份、操作及资源、键去重，异体冲突或过期版本 409。projects.archived 仅为存储元数据，归档增加版本，保留原行、成员、回执和文件，列表与详情隐藏。无恢复 UI。响应继续使用 Project 0.1，style_head 当前为空。
- GET /health 表示进程存活。GET /ready 检查 SQLite 读写及 user_version=1、文件往返与协调器锁，失败 503。GET /capabilities 需认证，仅执行固定 --version，每项超时 4 秒。配置错误、迁移不兼容或端口冲突在启动时失败。

## 可重现测试

从暂存树用 git checkout-index 导出独立空目录，重新执行 scripts/setup.sh，TypeScript 检查和 Vite 构建成功。以下命令均退出 0。浏览器使用本机已有 Playwright Chromium headless shell 1243。其他环境设置 CHROME_BIN 为已有兼容 Chromium 可执行文件，或使用 Playwright 默认浏览器。初版 Smoke 占用 8766，补丁默认使用独立 18766。测试独立创建系统临时数据目录，保留该目录供核验，仅设置 SCREENSHOTS=1 时刷新下方截图。

```sh
.venv/bin/python -B -m unittest discover -s tests/contract
.venv/bin/python -B -m unittest discover -s tests/local
CHROME_BIN="$(echo ~/Library/Caches/ms-playwright/chromium_headless_shell-1243/*/chrome-headless-shell)" node apps/web/smoke.mjs
```

|执行项|结果|
|---|---|
|Phase 00|8/8 通过，原测试不变|
|本地 API 和 SQLite|6/6 通过，含项目生命周期、重开库、分页、CAS、重复及冲突请求、强 ETag、领域 Schema、无认证、配对复用、越权、只读权限、Host/Origin/CSRF、迁移异常、工具缺失及存储失败时 health 与 ready 分离|
|真实进程|重复 start/status 返回同一实例，另一端口争用同一根目录、另一根目录占用同一端口及 0.0.0.0 均被拒绝，重复 stop 成功|
|真实浏览器|配对 → 创建 Sakura Town · 测试 → 从列表打开 → 重命名 → 刷新 → 停服重启 → 重新配对 → 原项目恢复 → 逐一进入七阶段空态 → 环境 → 归档 → 空列表|
|停服后直接查询 SQLite|select name,row_version,archived from projects 得到 [('Sakura Town · 重启测试', 2, 1)]，归档行仍在|

### 实测截图

![项目列表](screens/projects.png)
![重启后的概览](screens/overview.png)
![运行环境](screens/environment.png)

## 未验证与下一阶段依赖

实测 Blender 4.5.1 LTS 版本可读，未找到 Godot。未测 Safari、多用户、Linux、断电、系统级攻击或高并发。工作区只显示空态，未运行建模、引擎导入、付费接口、资产审核、发布或部署。01B 需单独授权并确认 P05 规格、预算、授权素材、Godot 路径和版本，再接入独立 Worker、持久任务、真实 GLB 和人工门。Asset DSL 仍为 Candidate。

## Phase 01A.1 二审补丁

最新受测代码 SHA 为 `e2cd198321bb8611f41c862a542ffb4dbd539acd`。后续证据提交仅更新本文件，分支最新 SHA 用 git rev-parse HEAD 获取。上方截图为 01A 初版。未修改 contracts/v0.1。

|审核问题与根因|修正位置与策略|实际回归证据|
|---|---|---|
|每次 fetch 换键，丢失响应会重复创建|apps/web/requests.ts 与 main.tsx 先存键、路径、方法、原始 body 或版本，再发送。15 秒超时。冲突按 key_conflict 和版本分开提示。网络、超时和服务异常保留请求，禁止自动重发|smoke.mjs 连续两次 requestSubmit 只发一次。Playwright 取得真实 201 后断开响应，页面显示网络错误。刷新提示待确认，手动提交的键和 body 完全一致。列表一条，后续停服查询全表也仅一条|
|异步返回无顺序保护，单个 busy 提早清零|useRequests 使用读取代次、活动计数和同步写锁，旧响应及错误失效。取消只放弃客户端重试信息，不能撤销事务|真实 First 响应暂扣，快速打开 Second 后释放 First，等加载结束并刷新仍显示 Second|
|启动时生成的码无过期与续配|apps/api/pairing.py 以私有目录文件锁和原子替换轮换，scripts/pair.sh 核验本机进程，旧码立即失效，不撤销有效会话。请求时清理过期会话，无 HTTP 发码入口|test_repair 用时间偏移检查码过期、已用码、轮换、12 小时会话过期及恢复。浏览器运行 CLI 后核对 PID 不变，清 cookie 重新配对|
|PRAGMA 无法充分证明业务库可写|packages/storage/local.py 对 receipts 做实际 INSERT 后回滚，异常由事务上下文回滚|test_probe_rollback_and_failure 核对成功探测后回执行数，SQLite 触发器拒写时 ready 503、health 200、项目仍可读|

同一标签页通过 sessionStorage 恢复单个待确认项目写入，不保存配对码、会话或 CSRF。改名输入发生变化再提交会使用新键。明确取消后另开操作使用新键。关闭标签页或清除存储可能丢失重试信息，先核对项目再发起新操作。旧版进程首次升级需加载新代码，此后换码无需重启。

### Mac 复测

在已完成 scripts/setup.sh 的仓库根目录运行。测试使用独立临时根目录，未操作日常实例。

```sh
npm --prefix apps/web run build
.venv/bin/python -B -m unittest discover -s tests/contract
.venv/bin/python -B -m unittest discover -s tests/local
CHROME_BIN="$(echo ~/Library/Caches/ms-playwright/chromium_headless_shell-1243/*/chrome-headless-shell)" node apps/web/smoke.mjs
```

最终执行退出码均为 0。TypeScript 与 Vite 通过，契约 8/8，本地 8/8（原 6 项及新增 2 项），Chromium 在 18766 完成原流程及上述回归。未实际等待 12 小时，未注入物理磁盘满、跨标签并发或 Safari 故障，未执行 01B。

## Phase 01A.2 最终一致性修正

受测代码 SHA `23c9ce860dbfd4944c206a3f4d92e355c86b55d4`。本节覆盖 01A.1 关于修改输入和重试的描述。旧逻辑按动作和名称匹配，可能沿用其他项目的路径、版本，且首次明确拒绝后仍保留记录。

- apps/web/requests.ts 分离新建与重放。新操作从当前目标构造并冻结项目 ID、方法、路径、序列化正文（含 PATCH 版本）或 DELETE ETag 和键。旧版记录仅从原路径还原 ID。存在未决记录时禁止新建。清除须匹配键。
- apps/web/main.tsx 在恢复窗口展示原目标 ID 和请求名称，只读，提交前复核完整快照。明确放弃只清除本地记录。成功或首次明确拒绝清除记录，版本冲突重读项目列表。网络异常、超时、服务异常保留快照。未知结果的重试再被拒绝仍保留，配对后由用户确认，不自动重发。

### 复测结果

沿用上节四条 Mac 命令，TypeScript 与 Vite 成功，原契约 8/8、本地 API 8/8、Chromium 原流程和新增场景全部退出 0。独立临时目录，端口 18766。apps/web/smoke.mjs 增加以下断言：

1. 两个 Twin 项目，A 的 PATCH 已提交但丢弃响应，重试后仅 A 改名，版本分别为 2 和 1。
2. 刷新前将工作区选择置为 B，核对概览为 B，弹窗仍显示 A 的 ID。
3. 尝试键入其他名称，原输入及存储快照均不变。
4. 放弃 A 的另一次重试后，B 的同名请求使用 B 路径、版本 1 和新键，未继承 A 的版本 2。
5. 另一真实写入造成 409，自动读取 Latest；通过 Playwright 将请求改为空名称触发真实 422。两次均验证记录清空且刷新无恢复弹窗。
6. 清除浏览器 cookie 触发重试 401，重新配对后人工重试。三次 PATCH 路径、方法、正文及键完全一致。

未新增实测 DELETE 丢响应、旧版存储迁移、物理断网或跨标签并发。401 使用移除 cookie 模拟会话丢失，过期时钟仍由 API 测试覆盖。未改 Schema、UI 样式或 Phase 01B。
