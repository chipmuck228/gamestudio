# Phase 02A · S1 美术风格工作台

**部分交付，禁止合并。** 手工路径和 synthetic/test 浏览器闭环已验证。真实供应商安全结算未解决，付费发送停止，尚未达到 C02A-05、11、17。未进入 02B。

## 版本与变更

- main 63ac0fa75e3d2a84cb38544669d976c0ff17daa2
- 设计 41461d271f41702778564bc8b0a9f82e29618baa，见 [契约映射](PHASE_02A_DESIGN.md)
- 02A.1 1b11ab8807b845b9dbe18740f3e5f74e639f78a9，3 组测试及手工 Chromium 通过
- 02A.2 8c3c8a8dc42a28362a4785cd7195bcfc52eae82a，6 组测试通过，供应商适配仅离线
- 02A.3 实际受测代码 861552afbd2f172a16525b737f9bdeed9c80d269。证据提交仅增加本文和两张截图。执行 git diff --name-only 861552afbd2f172a16525b737f9bdeed9c80d269 HEAD 核对。

packages/storage/local.py 在核心 SQLite v2 上用 BEGIN IMMEDIATE 创建 modules，style 模块 v1 增加 style_events，v2 增加 style_jobs。旧表不重写。迁移测试从移除扩展表的临时 v2 库重开，核对项目、成员访问、幂等回执、Pilot 和 PREPARED 记录，再次重开读取风格。未在用户真实数据库演练。升级前停对应实例，将整个 DATA_ROOT 备份至另一私有目录并校验；回滚时停服、保留升级后的目录，旧代码只打开原备份副本。升级后新增记录不会自动回迁。

apps/api/styles.py 在 Pilot 通配路由前注册 /api/v1/projects/{pid}/styles。GET 返回 heads、history、reviews、current、jobs、version 与通道状态，GET /current 返回生效 Ref 或 null。写入均需本地会话、同源、CSRF、成员权限和 Idempotency-Key。POST 子路径及 command 如下。

|路径|命令|约束|
|---|---|---|
|records|new_revision|当前工作区 version 和精确 base_ref，创建时 entity_id 与 base_ref 均 null|
|reviews|submit_review|style 门，批准头 X-Confirm 为 budget-production- 加目标摘要，确认预算和生产用途|
|select|select_style 候选|payload 仅 target_ref 和 expected_row_version，必须已批准|
|suggest|suggest_style|brief 1 至 4000 字，source_artifacts 为空|
|action|job_action|排队暂停、恢复、取消及已存测试回执的核账|

packages/domain/styles.py 重放按项目隔离的记录，实际 BLOB 校验 SHA-256。审批及选择分离，编辑和撤销使对应选择失效。项目读模型 style_head 投影当前选择。P05 使用原有链，不自动接入。后续 02B 需在提交事务重新验证完整 Ref、当前批准和来源，不能只依赖早先的 GET。当前不接受参考图片，未实现通用下游图和 rebase。

packages/pipeline/style_jobs.py 只在测试配置启动后台线程。每个任务最多一次尝试，30 秒租约，发送意图先提交，回执和最终写入分事务。超时保留 unknown_outcome，禁止自动重发。只允许核对本地已存且摘要、请求身份匹配的合成回执。每项目累计 20 次，最多两个未结，已知测试费用为 0，未知为 null。这些是测试额度，不是货币预算。

packages/providers/style.py 提供合成实现与 OpenAI Chat Completions 离线编解码。参考 [输出格式](https://platform.openai.com/docs/guides/structured-outputs) 和 [用量接口](https://platform.openai.com/docs/api-reference/usage/costs)。未证明单笔账单可绑定本地 intent，未配置经授权的模型、费率、成本上限或可验证回执。没有真实网络传输、付费授权开关、货币预留结算、人工调额或真实账单核对。没有读取或传递 API Key。线上 smoke、真实错误脱敏、供应商超时和定价验证均 not-run。需要另行审核成本控制与回执协议，再明确授权模型、费用和发送范围。

## 实际回归

在独立工作树运行，所有服务使用脚本创建的临时数据根。命令如下。

~~~sh
export PYTHONPATH=. GODOT_PATH="$HOME/Downloads/Godot.app/Contents/MacOS/Godot"
export CHROME_BIN="$(echo ~/Library/Caches/ms-playwright/chromium_headless_shell-1243/*/chrome-headless-shell)"
npm --prefix apps/web run build
for d in contract local pilot style; do .venv/bin/python -B -m unittest discover -s tests/$d; done
SMOKE_PORT=19876 node apps/web/smoke.mjs
STYLE_PROVIDER=synthetic STYLE_TEST=1 node apps/web/style-smoke.mjs
STYLE_PROVIDER=manual node apps/web/style-smoke.mjs
SMOKE_PORT=19877 node apps/web/pilot-smoke.mjs
# ROOT 取 pilot-smoke 输出的已停止临时库
for t in audit gates; do .venv/bin/python tests/pilot/$t.py "$ROOT"; done
for t in recovery intent_faults; do .venv/bin/python tests/pilot/$t.py "$ROOT-prepared"; done
~~~

- TypeScript 和 Vite 退出 0，主包 822.16 kB，保留体积警告。
- contract 8 OK、local 8 OK、pilot 20 OK、style 10 OK，共 46。新增 tests/style/test_styles.py 覆盖 CAS、历史、撤销、篡改、项目隔离、并发 4 请求仅 2 获准、超时不重发、回执落盘后异常及重开、过期 fence、一次性对账、编辑后旧任务失效、拒答和非法内容。
- Chromium 01A 项目与配对、乱序、重试、归档通过。S1 输出 manual revision approval selection restart OK 和 synthetic draft edit approval and independent second draft OK。首次合成脚本把选定事件当成历史修订计数，修正定位后完整重跑。
- Chromium 01B 输出 input flow OK、manual QA revision OK、publication survives restart。Blender 和 Godot 原 Pilot 链运行，隔离根 studio-ktNQtK，25 记录、24 文件，GLB 157692 字节，SHA-256 c82950824e6d97d9b92ef68b3b226ca96b3e6848b98e61810dd66bce82ef1c38。audit、gates、recovery、intent_faults 退出 0，包括 prepared、marker、after、commit、identity quarantine、dependency quarantine。
- 尚未覆盖 S1 真正 SQLite COMMIT 故障、发送瞬间进程强杀、浏览器取消失败路径、同项目含完整旧发布包迁移、长期运行和人工 Mac 验收。S1 未决写入键仅驻留组件内存，刷新后先核对历史，不能依靠自动恢复。当前历史全量读取，长历史性能待测。审批 evidence_refs 仅支持空数组。尚无独立的选择命令 Schema 文件。未逐文件完成原规范要求的全量阅读复核。

## Mac 人工验收

在独立检出中使用已有项目依赖，干净检出先执行 scripts/setup.sh。以下环境变量保留在同一终端。

~~~sh
export DATA_ROOT="$(mktemp -d)" PORT=19881 STYLE_PROVIDER=manual STYLE_TEST=0
scripts/start.sh
scripts/status.sh
scripts/pair.sh
~~~

访问 http://127.0.0.1:19881 ，用本地一次性码连接。新建 Sakura Town 测试项目，进入风格建议，输入名称与方向，保存，改色和分类预算后再保存。比较历史，填写理由并批准，明确设为项目风格。刷新并用 scripts/stop.sh 和 scripts/start.sh 重启，重新配对核对选择。撤销后检查生效指针清空。仅在隔离测试根执行以下步骤。

~~~sh
scripts/stop.sh
export STYLE_PROVIDER=synthetic STYLE_TEST=1
scripts/start.sh
scripts/pair.sh
~~~

输入简报，请求建议，选择 Synthetic 草稿，手工改名保存后批准。再请求第二份并确认旧批准不变。完成后 scripts/stop.sh。测试数据来自固定合成实现，不代表模型真实生成能力。

![手工路径](screens/style-manual.png)
![合成测试路径](screens/style-synthetic.png)
