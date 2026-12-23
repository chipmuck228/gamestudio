# Phase 03A · 资产提取工作台 证据（进行中）

状态：Draft PR #7（stacked on PR #6），未合并 main，未调用真实收费 API。

## 已完成

- `modules.extraction=1`（`extraction_events`），复用 AssetSpec/AssetManifest 契约。
- `packages/domain/extraction.py`：asset_spec 按当前有效 style/scene 精确 Ref 保存，服务端生成稳定 asset_id；asset_manifest 通过 scene 派生风格，校验 spec 精确引用/资产身份/实例；审批绑定 X-Confirm 摘要、gate-kind、当前上下文、来源授权、region 图片哈希与 bbox 边界；base_ref/head/kind 与跨场景写入门禁。
- `apps/api/extraction.py`、`apps/web/Extraction.tsx` 最小工作台。

## 回归

- contract 8、local 8、style 30、scene 13、extraction 1、pilot 20 全通过；TypeScript/Vite 通过。

## SHA

- 受测代码 SHA：`d46ad9b8f39c88e98bae8eafad571a7937e5eb06`（上一轮）+ 本轮待提交。

## 本轮审核修正

- 统一 S2/S3 上下文：`scenes.current_ref` 按当前风格解析，API 层用 `verify_artifact` 校验当前图文件。
- Manifest 保存/批准不再要求 Spec 已批准；允许先保存草稿 Spec、组装并审清单、再逐个审 Spec。
- Spec 修订严格校验 entity_id/base_ref/kind/head/场景，禁止跨 kind 覆盖与伪造 parent。
- Region 统一校验 image SHA、归一化 bbox；Manifest 实例映射校验。

## 03A.Final 完整工作台

- 后端：GET/records/reviews 统一 `resolve_context`（当前有效风格 + 经文件校验的当前参考图）；幂等回执在上下文校验前返回；Manifest 保存/批准不要求 Spec 提前批准；Spec/Manifest 严格修订门禁；Region 校验。
- 前端 `apps/web/Extraction.tsx`：源图显示、bbox 数值编辑、资产元素新增/规格编辑/删除、include/defer/exclude、提取提示词复制、外部 JSON 导入、清单保存与批准、逐个规格批准。
- 负例测试覆盖非法 bbox、清单未批 Spec、过期 Spec Ref、跨 kind 覆盖。

### 回归

- contract 8、local 8、style 30、scene 13、extraction 2、pilot 20 全通过；TypeScript/Vite 通过。

## 03A 实际运行验收修正

- Extraction.tsx 新增规格使用占位合法 asset_id，服务端覆盖真实 ID；保存失败不清空表单；JSON 导入直接按每次最新 row_version 提交；disposition 按资产独立；清单按精确 scene Ref 过滤。
- 领域层：审批使用与 GET/records 相同的 context（style/scene）；Manifest 审批重查每个精确 Spec Ref；bbox 正数宽高与重复 definition/instance/mapping 校验。

## 03A 收尾定向修正

- Manifest 复用 Spec 的 entity_id/base_ref/kind/head/scene 严格修订门禁；AssetInstance.region 复用 Spec Region 校验；从已保存 Manifest 恢复逐资产 disposition。
- 新增负例：manifest 跨 kind base_ref、instance 错误图片哈希。
