# S1 契约映射与兼容方案

> V0.3 更新：[个人项目生产规范](../architecture/PERSONAL_PROJECT_PIPELINE_V0_3.md) §2/3 为当前选择与导航规则。在一个游戏项目内保留多个独立美术方案，只选其中一份已批准精确修订用于本次生产；可手工定义或自然语言生成候选。切换当前选择不是撤销/编辑，不使原方案的历史参考图、清单、资产或有效批准失效；切回同一有效修订恢复之前生产上下文。真正编辑/撤销仍执行原精确 Ref 门禁。
核心 user_version=2 是 Pilot v1 迁移测试的明确后置条件。S1 采用独立事务迁移表，版本 1，保留核心版本与所有现有表。降级前停服，备份整个 DATA_ROOT，恢复时使用匹配代码及完整备份，禁止跨版本并行写。
项目 styles 命名空间隔离 P05。new_revision 和 submit_review 使用 0.1 原始命令。审批需额外 HTTP 确认头，绑定目标摘要。select_style 候选命令只接受 target_ref 和 expected_row_version。批准不自动选择，编辑或撤销清空受影响指针，后续依赖必须验证完整 Ref。不可变记录按实际 SQLite BLOB 摘要验证，指针由顺序事件重建。无通用授权素材目录时仅允许空引用。
AI 独立请求账本，外部发送前先持久化预算和发送状态。任何无法证实的结算均保留占用，拒绝自动重发。P05 保留独立路由与审批。

02A.1 隔离验证：unittest discover -s tests/style 3/3，npm --prefix apps/web run build 通过，Chromium style-smoke.mjs 在 19881 完成创建、改色与预算、审核、选定、重启和复查。初次运行发现 React 未导入，修复后重测通过。

02A.2 模块版本 2 添加 style_jobs。6/6 style 测试通过，包括回执落盘后中断、租约回收、旧 fence、一次性核账、超时、拒答。测试通道 20 次/项目、2 个未结占用、每次 1 测试额度，实际费用 0，未知为 null。真实通道缺乏可验证单次成本结算，按要求停止付费路径，仅离线适配，禁止发送。

## 02A.5 Provider Gateway 最终可靠性

02A.2 的「停止付费路径」说明已被 02A.4 起取代：真实 HTTP Transport 已实现但默认关闭，付费发送须显式授权；02A.5 补齐异常结算与账本一致性。预算账本区分 `reserved`（应用侧保守预留）、`hold`（无法确定的收费占用）、`estimated_cost`（按 Usage 与固定费率计算的预估实际成本）与 `bill`（供应商最终账单，暂为 null）。新增终态 `budget_breach`：经核验的 Usage 费用超过已批准预留时保留原始费用证据、不生成 StyleProfile、阻断同项目新的收费发送，需人工 acknowledge 后解除发送门禁；不得向用户承诺供应商未保证的绝对收费上限。

生产 fence 与费用回执接收分离：`record_receipt` 只按 job/attempt 身份、client request ID 与供应商 trace 落盘，不要求租约新鲜；`settle_receipt` 只结算费用且幂等；`commit_output` 才要求生产 fence，过期 attempt 不生成或修改 StyleProfile。费用解析与模型内容解析独立：无效 content 不产生草稿，已核验 Usage 保留为 `estimated_cost`，无法核实的费用保持 unknown 占用。存在运行中收费任务、未知费用或未解决 budget_breach 的项目禁止归档（409 paid_attention）。Provider 模型采用显式允许列表（`STYLE_MODELS`），费率版本与请求参数不可变。
