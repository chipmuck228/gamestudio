# Phase 02B · S2 场景参考图工作台 验收

状态：Draft PR，未合并 main，未实施 Phase 03，未调用真实收费 API。本证据随实现持续更新。

## 本轮完成

- 02B.1：scene 领域模型（复用 SceneReference 契约）、`modules.scene=1` 迁移、真实 PNG/JPEG/WebP 上传与内容寻址存储、项目授权读取。
- 02B.2（部分）：离线提示词模板与可解码合成 PNG Provider；`scene_jobs` 持久化任务（claim/lease/fence/unknown/恢复）。真实收费通道默认关闭。
- 02B.3：七阶段导航中「场景参考图」替换为真实工作台；手工上传→编辑→保存→批准→选定闭环；无有效风格时显示前置门禁。

## 测试

- contract 8 OK、local 8 OK、style 30 OK、scene 3 OK、pilot 20 OK；TypeScript/Vite 通过。
- Chromium：01A 通过、02A 手工通过、01B Pilot 通过；新增 `apps/web/scene-smoke.mjs` 手工场景上传/批准/选定/重启通过。

## 截图

`docs/phases/screens/scene.png`（已批准并选定的场景参考图）。

## 尚未完成

- 02B.2 Synthetic 场景生成任务的浏览器闭环与依赖变更（样式撤销导致场景失效）的 Chromium 覆盖尚未完成；离线单元测试待补。
- 02B.4 依赖失效矩阵、图片提交中断恢复、来源/权利门禁的完整自动化仍在进行。

## SHA

- 受测代码 SHA：`3287ebfb673178126cb9142bfbc12cd4489c33c9`
- 最终 SHA：本证据提交（仅更新本文件）
