# Phase 01A 本地工作台验收记录

基线 db6309a0c8fe037ed7e0b2a26fe1dc8514bfd130。Phase 00 已获授权进入 01A。仅实现本地项目管理、七阶段导航和环境检测。V0.2 与 REVIEW 二审增补优先，未修改契约 0.1。

## Mac 操作

实测 macOS arm64、Python 3.13.7、Node 24.7.0。使用现有 uv 和 npm，项目依赖装在 .venv 与 apps/web/node_modules，无全局升级。无 uv 时脚本走 venv + pip（本次未测该分支）。可选 .env 仅支持 .env.example 列出的原始 KEY=value，进程变量优先，路径不加引号。使用专属本地目录，当前用户所有，权限 0700。勿将自定义目录放入 Git。工具配置仅指向可信的绝对可执行文件。

```sh
scripts/setup.sh
scripts/start.sh
scripts/status.sh
```

访问 http://127.0.0.1:8766 。打开启动提示的一次性配对文件（默认 .local/pair.key），将内容粘贴到密码框。服务端核验后删除文件，发送 HttpOnly SameSite=Strict 会话 cookie。会话在内存中保留 12 小时。重启、过期或更换浏览器须执行 scripts/stop.sh 再启动并重新配对。日志位于数据目录 studio.log。停止使用相同 DATA_ROOT。

## 边界与决策

- apps/web 使用 React、TypeScript 和 Vite 静态构建，apps/api/main.py 同源提供 UI 和 FastAPI。packages/contracts/web.py 定义 Pydantic 类型。apps/api/service.py 协调成员、事务、回执与 CAS，packages/domain/project.py 管理项目生成，packages/storage/local.py 管理 SQLite 与 artifacts 入口。deploy/local/control.py 仅允许回环，进程独占文件锁。停止时核对 UID、PID、命令和实例随机值，通过私有文件请求退出，不发送 kill。
- POST /pair 只接受本机配对码头，GET /session 提供会话 CSRF 值。业务请求核验会话，写入要求匹配的 Origin、Host、CSRF、Idempotency-Key。单本地所有者 local，从服务端会话派生。授权数据保存在 members，admin 可写，reader 仅读。当前没有多用户管理，信任同一 OS 账户及本机工具，勿用代理公开服务。
- GET /projects 按 created_at、project_id 排序，游标取末项 ID，默认 20、最多 100。POST 仅 name、target=godot4。GET /projects/{id} 返回强 ETag，PATCH 传 name、expected_row_version，DELETE 无 body，强 If-Match。写事务 BEGIN IMMEDIATE，receipts 按身份、操作及资源、键去重，异体冲突或过期版本 409。projects.archived 仅为存储元数据，归档增加版本，保留原行、成员、回执和文件，列表与详情隐藏。无恢复 UI。响应继续使用 Project 0.1，style_head 当前为空。
- GET /health 表示进程存活。GET /ready 检查 SQLite 读写及 user_version=1、文件往返与协调器锁，失败 503。GET /capabilities 需认证，仅执行固定 --version，每项超时 4 秒。配置错误、迁移不兼容或端口冲突在启动时失败。

## 可重现测试

从暂存树用 git checkout-index 导出独立空目录，重新执行 scripts/setup.sh，TypeScript 检查和 Vite 构建成功。以下命令均退出 0。浏览器使用本机已有 Playwright Chromium headless shell 1243。其他环境设置 CHROME_BIN 为已有兼容 Chromium 可执行文件，或使用 Playwright 默认浏览器。Smoke 占用 8766，先停止日常实例。测试独立创建系统临时数据目录，保留该目录供核验，会刷新下方截图。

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
