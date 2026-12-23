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
