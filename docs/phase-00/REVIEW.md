# Phase 00 评审稿

沿用[架构](../architecture/GAME_ASSET_STUDIO_ARCHITECTURE_V0.md) §§4–12、14 的表格和 INV-01…16。架构附录冻结为历史输入，contracts/v0.1 为候选机器源。以 [Web 补充](../architecture/WEB_DEPLOYMENT_ADDENDUM_V0_2.md) ARCH-017…022、目录规划和阶段表覆盖旧路线。生产七阶段与交付阶段独立编号。70 个 Sakura 条目只提供试点提示，四图不构成全局要求，单图遮挡面标 inferred，尺寸记录依据与容差。

## ADR 补充决策表（全部 Proposed）

沿用 §2 同号背景。每行最后一栏是验证失败后的退路，切换须新 ADR、保留旧读取器并离线重放样例，禁止原地改写历史。

|ID|选择与代价|替代方案及切换条件|
|---|---|---|
|001|同源 Web、单协调器 SQLite，限制写并发|压测持续锁等待再评估 PostgreSQL，回退一致快照|
|002|按精确输入建 DAG，维护反向索引|全项目重算代价高，索引失配暂停派发并从记录重建|
|003|只追加快照，head CAS，消耗空间|拒绝可变覆盖，哈希不符冻结并恢复原字节|
|004|DSL 0.1-candidate 注册操作，覆盖有限|拒绝自由 Python，跨道具、建筑、植物试点及人工批准前保留人工建模|
|005|CLI 隔离，启动较慢|MCP 仅可选编辑，权限未知禁用，CLI 指纹不符停派|
|006|Provider gateway 需维护适配器|不用 Codex 常驻，回执核对失败关闭付费入口，人工导入|
|007|blend 与自含 GLB 双份占空间|拒绝单源直接交付，回读失败退回新修订|
|008|租约加 fence 需心跳|内存队列无法恢复，迟到注入失败暂停领取并核账|
|009|文件提交后登记，有孤儿窗口|拒绝 DB 先公开，断电演练失败只读并隔离|
|010|Godot wrapper 需版本测试|拒绝改写源模型，方向不符禁用适配器，固定上一兼容版本|
|011|保留附录 C/D 原字段，叠加 Worker 入口策略，增加校验步骤|单独 D 可接受失败输出，策略缺失停收。破坏性字段变更另升版|

## 聚合、写权限与门

项目成员按授权读。Project 是项目 ID + row_version 的可变导航根。下表业务记录均按项目、kind、entity、revision 唯一，父版本零或一，引用含原始存储字节 SHA256。应用签发记录，编辑者写草稿，审核者必须为认证人类。每行从左向右依赖，所有必需输入须当前有效。

|生产阶段|输入与输出、所有者及放行条件|
|---|---|
|1|项目有多份 StyleProfile，选一份人工批准的风格|
|2|一风格派生多 SceneReference，每张图单独审批|
|3|一场景提取 AssetManifest，内含多 AssetDefinition 原型及 AssetInstance 放置，每实例指一个原型。人核 bbox、去重、清单，再批每原型 AssetSpec|
|4|每 spec 按模式选零或一 ReferenceSet，必要时先批锚点，再批视图集。结合风格、规格审核 ModelPlan|
|5|每计划可排多个 BuildJob，每任务零至多 JobAttempt（启动简报 BuildAttempt 同义），调度器独占状态。成功仅创建工作 AssetRevision|
|6|每模型多 QAReport，由应用验收证据签发。阻断项不可豁免，建议豁免逐项留因。ReviewDecision 单目标单门追加，模型须人批|
|7|一 ReleaseCandidate 固定模型、批准、QA、文件清单和版号，再经独立发布批准，由协调器生成 PublishedAsset。SceneLayout 每实例锁一个已发布版本，新版不自动升级|

Artifact 是清单内角色、相对名、长度、类型和摘要，Provenance 随来源保存，聚合全部上游授权，未知或 review_required 阻断。ArtifactManifest 指候选包文件集合，不新增可变业务实体。读状态分别返回 head、有效批准、阻断原因、运行任务、历史发布。审批检查目标及证据、输入闭包和撤销事件。修改或撤销沿反向边仅失效依赖后代，禁止环、跨项目、悬空引用。构建中改 spec 则旧任务 superseded，迟到文件隔离。手改会话复制只读基底，提交新分支，自动结果永不移动手改 head，人工解决冲突。

## 并发与发布

§8.2 全部箭头为白名单，其余拒绝。jobs(status,not_before) 索引，attempt 唯一(job,fence)，edge 两端外键到 revision，反向索引 target，head 指向同项目 revision。短写事务 CAS 领取、递增 fence、记录 owner/expiry，心跳仅同 owner 且未过期可续。租约到期先封锁旧写，本地已知失败限次退避，耗尽 failed。暂停运行中任务先请求取消，确认安全点再 paused。外部发送前持久化请求键和预算预留，超限拒绝，超时不明停在 unknown_outcome，核对 provider 回执、账单和文件后按 §8.2 处理，禁止自动重发。终态 retry 新 nonce 新 job。

存储端口 stage/put/get/stat/hash/commit/recover 按项目及摘要授权。尝试目录 job/attempt/output 外不可写。拒绝绝对名、点段、反斜线、符号链接、归一化碰撞，逐级无跟随打开，流式限长验 MIME 和摘要。发布锁定唯一(project,asset,version)，准备日志固定候选摘要。同卷 staging 校验全包、刷盘、无覆盖 rename、刷父目录，再事务重验批准与版本、登记唯一 receipt 和审计。仅完整 receipt 可见。

|故障点|恢复|
|---|---|
|rename 前|清点 staging，匹配日志才续作，否则隔离|
|rename 后无 receipt|复算全部哈希及门，匹配补登记，冲突隔离告警|
|receipt 后丢文件|停止读取该版，从一致备份按摘要恢复，禁止重建替代|
|重复请求|同候选返回原回执，异摘要 409|

对象存储改用条件创建不可变对象和最后提交 manifest，禁止假设 rename。备份暂停提交，SQLite 一致快照配套可达 blob 清单，异机恢复逐项验哈希后开放。

## Web 与命令

§12 路由绑定附录 C 的 command + payload，响应采用实施规范 §5.1。以 C 为准，extract 的 parameters 收敛为 instructions，build 参数由 plan 固定，仅 rerun_nonce，编辑提交用 artifact_ref，浏览器只获会话 token。服务端从会话取 actor，项目+actor+action+Idempotency-Key 唯一，存请求摘要和响应，异体 409。修改 head 必带 expected_row_version，与 If-Match 一致，过期 409。每次写事务追加 request_id、操作者、前后 refs、事件类型、时间。无权 403，非法结构 422。查询 cursor 按时间和 ID 稳定翻页，返回 next_cursor、ETag。

|页面|操作与写入|
|---|---|
|项目、设置|GET/POST /projects，GET/PATCH/DELETE /projects/{p}，管理员以 name,target 创建，带版本改名或归档，返回项目及版本。独立资源接口，不扩充 C。GET /capabilities 显示缺项|
|风格、画廊、框选|编辑者 import_artifact_meta 核实上传后登记，suggest_style、generate_scene、extract_manifest 固定输入排队，new_revision CAS 保存草稿|
|资产、视图、计划|generate_references 分解 generate_anchor/generate_view，generate_plan 对应 plan_model，queue_build 对应 build。create_edit_session 和 submit_edit 固定基底，规范化复用 build，具体 profile 待审|
|队列|GET /projects/{p}/jobs 和 /jobs/{id}（项目内），轮询重连重读，操作员 job_action CAS，核账限管理员|
|审核、库|人审 submit_review，发布者 prepare_release、publish，export_godot 只读已发布 refs。GET /projects/{p}/artifacts/{id} 及 /content 每次校验成员与资源归属|

新增项目接口暂为文字契约。禁止 UI 写库或操作主机路径。远程预留 POST /worker/{claim,heartbeat,result,cancel}，出站短期令牌限项目和 attempt，claim 上报能力指纹返回 JobInput 或 204，心跳携 job/attempt/fence 返回截止时间及取消标志，cancel 确认停止，result 按 D 和策略复核，过期 409。只读下载、分块暂存回传均按摘要核验。build 成功须 blend、glb、preview，QA 须报告证据，生成任务须对应图或结构化草稿。publish 仅协调器内部执行。Builder 依 §7 和 Operation 白名单，注册前审代码、参数边界与资源预算，组件和材质引用唯一可解，退役版只读。禁执行上传脚本。

## 部署与验收

沿用 V0.2 Deployment profiles。mode、bind、port、data_root、DB/store、Blender 路径、并发、超时启动校验。Mac 默认 127.0.0.1:8766，同源会话和 CSRF。Linux Compose 仅 TLS 代理公开，鉴权、项目隔离、配额、健康重启、本机持久盘和独立 Worker 必需。公网不安全、网络 SQLite、第二协调器拒启。密钥只在服务端，日志脱敏。混合模式以后仅出站轮询。/health 反映进程存活，/ready 校验配置、库、存储、协调器，未就绪 503，可选工具缺失只降级能力。

01A 先交付 setup/start/stop/status.sh（scripts 下，幂等、核 PID 归属）、.env.example，再验真实项目增查改归档、导航、空态和能力页。浏览器刷新及重启保留修改，API 测过期写、重复请求、非法访问和端口占用。入口 http://127.0.0.1:8766 。每阶段附命令、操作路径、截图、自动测试和未测项。

01B 手写 P05 规格与完整计划，暂估 0.95×0.75×1.85 m、3000 三角面，红机身、展示窗、控制板、取物口、脚座。注册 Builder 真构建，clean import，浏览器授权加载真 GLB，旋转缩放、正交、线框、边界、面数、版本摘要逐项验。退回、手改、重审、发布，注入重启、过期租约、重复提交和 rename 中断。基底中心、米制，右侧凸钮前面开槽，Blender (x,y,z) → GLB (x,z,-y)，Godot +Y 上 +Z 前，不二次旋转。wrapper 加盒碰撞，验 AABB、左右、重导入和碰撞。缺 Godot 标阻断。禁止静态替身。
