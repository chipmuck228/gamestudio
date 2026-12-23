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

## 当前状态

- 手工与 Synthetic 场景的完整 Chromium 闭环均已通过（上传/生成→预览→保存→人工批准→人工选定→重启恢复）。
- 图片真实解码、可信资产登记、上传预览、Synthetic 自动刷新、任务暂停/恢复及模拟提交异常后的上传恢复均已通过。
- 真实收费图像生成仍保持关闭，记录为后续独立接入项，不影响手工与 Synthetic 闭环。

## SHA

- 受测代码 SHA：`f5ac6f88bf635954ad41f14d5cbc9042821cf1b5`
- 最终 SHA：`8c5900d4db2159beee046e7df2097d7e94d219f8`

## 02B.4 独立审核问题修复

- 图片资产边界：PNG 结构解析 + IDAT 解压长度校验、JPEG EOI、WebP RIFF 长度校验；上传前 Content-Length 限制；保存/批准/选定前校验文件存在、SHA-256、字节数与项目路径前缀。截断 24B PNG、不存在文件、跨项目路径、哈希不一致均转 4xx（`tests/scene/test_scenes.py`）。
- 场景有效性：`scenes.valid` 统一判定（选定修订 + 人工批准 + 当前已批准风格 + 图片完整）；`/scenes/current` 只返回有效 Ref；页面历史带 `valid`/`current_valid`。
- Synthetic 闭环：`scene_jobs.tick` 使用 `scenes.save` 返回的新 Ref 写 `output_refs`，不再引用旧快照；保存失败按 style/stale 转 superseded；审计记录修正为 old→new。`tests/scene/test_scene_jobs.py` 覆盖首次与再次生成、output_refs 正确、不自动批准/选定。

### 全量回归

- contract 8 OK、local 8 OK、style 30 OK、scene 6 OK、pilot 20 OK；TypeScript/Vite 通过。
- Chromium 01A、02A 手工、01B Pilot、02B 手工场景闭环全通过；audit、gates、recovery、intent_faults 退出 0。

## 02B.4 收尾（图片解码与可信资产门禁）

- `packages/domain/images.py` 改用版本受控 Pillow 11.3.0 做真实完整解码；解码前检查 12 MiB 与 40M 像素上限；解码器取得真实 MIME 与宽高；非法/截断/伪造返回 4xx。
- `apps/api/scenes.py`：有界流式读取请求体；幂等键覆盖 MIME；`registered_artifact` 按上传回执登记校验；保存/批准/选定依据服务端登记资产，拒绝伪造/未登记/跨项目；`/scenes/current` 与页面历史验证图片存在与完整；图片缺失/损坏不阻止撤销批准。
- `packages/pipeline/scene_jobs.py`：Synthetic 产物写入统一登记回执；Pause/Resume/取消与 unknown_outcome 终结转移补齐。
- `apps/web/Scene.tsx`：上传后未保存即可预览真实图片；编辑区与列表状态一致；使用 `current_valid`/`valid` 显示失效原因；Synthetic 完成后自动刷新；刷新不覆盖编辑中内容（未保存保护保留）。

### 本轮回归

- contract 8、local 8、style 30、scene 7、pilot 20 全通过；TypeScript/Vite 通过。
- Chromium：01A、02A 手工、01B Pilot 通过；02B 手工场景（含 naturalWidth>0）与 Synthetic 场景（生成→自动刷新→候选图→批准→选定→重启恢复）通过。

- 受测代码 SHA：`e379ff1d7c3017bd8b14aa4e85faa51f43a214a6`
- 最终 SHA：本证据提交（仅更新本文件）

## 02B.4 第二轮定向修正

- `/scenes/current` 与页面 `current_valid` 复用同一 `current_is_valid`（含图片存在与完整性）；已批准并选定场景图片被删/篡改后 current 返回 null，撤销批准不受阻。
- 保存 SceneReference 时以服务端登记 Artifact 的真实宽高覆盖客户端宽高（320×180 权威）；伪造 1×1 被纠正并有回归测试。
- 审核状态与依赖完整性分离：未批准场景显示草稿，仅绑定 Style 确实失效显示风格失效，仅图片缺失/损坏显示图片失效；列表与编辑区一致。
- 不存在的 Ref 与非法 select 结构返回 404/422，不再 KeyError/StopIteration 500。

### 回归

- contract 8、local 8、style 30、scene 9、pilot 20 全通过；TypeScript/Vite 通过。
- Chromium 01A、02A 手工、01B Pilot、02B 手工与 Synthetic 场景闭环通过；audit、gates、recovery、intent_faults 退出 0。

- 受测代码 SHA：`9bd543687f3e6c7e052f3a85f43d4ac5d4b337f5`
- 最终 SHA：本证据提交（仅更新本文件）

## 02B.UX 项目中心化

- 项目总览聚合项目信息、当前有效风格、当前有效场景与七阶段真实进度；阶段可点击直达；「继续创作」按真实进度进入下一阶段；Phase 03 明确未开放；P05 独立开发验证不计入统计。
- 场景页顶部只显示当前有效项目风格摘要（名称/方向/镜头/色板），可返回风格建议；无有效风格显示前置门禁。
- 统一创作入口：生成候选图 + 上传已有参考图，复用同一有效风格与审核/选定流程；场景补充描述可选，缺省使用通用场景描述；展示并支持复制继承的正向/反向提示词。
- 风格选定后提供进入场景参考图的明确入口。
- 新增 `apps/web/projects-smoke.mjs`：项目 A/B 独立风格与场景数据、总览真实进度、场景页仅显示选定风格、切换项目后上下文隔离，无 pageerror。

### 回归

- contract 8、local 8、style 30、scene 9、pilot 20 全通过；TypeScript/Vite 通过。
- Chromium 01A、02A 手工、01B Pilot、02B 手工/Synthetic 场景、双项目上下文隔离全通过；audit、gates、recovery、intent_faults 退出 0。

- 受测代码 SHA：`8f5b8e50246d2b3a2d5fd314b1fcac5fdf2cd6dc`
- 最终 SHA：本证据提交（仅更新本文件）

## 02B.Project 作用域选择修复

- `packages/domain/scenes.py` 在重放 `select_scene` 时按目标 SceneReference 的精确 `payload.style` 建立 `selections` 映射，保留每个 StyleProfile Ref 的最近选定参考图；`current` 仅作兼容的最近选择。
- `apps/api/scenes.py` 的 `/scenes` 与 `/scenes/current` 按当前有效 StyleProfile Ref 从 `selections` 求值，实现 A→B→A 与 A1→A2→A1 的恢复，不依赖单一 project 级 current。
- 新增 `tests/scene/test_scenes.py::test_style_scoped_selection`：A1→B1→切回 A 恢复 A1。

### 回归

- contract 8、local 8、style 30、scene 10、pilot 20 全通过；TypeScript/Vite 通过；02B 手工场景 Chromium 通过。

## 02B.Project.1 定向修正

- `packages/domain/scenes.py`：selections 在场景新修订或撤销批准时按 entity 清除对应风格选择；跨风格普通修订（key/base 提供但既有 style 与当前 style 不一致）返回 409；select/review 校验目标 kind 与结构，错误 kind/缺失 Ref 受控 4xx。
- `apps/api/scenes.py`：按当前 StyleProfile Ref 输出 `scoped_heads`；`/scenes`/`current` 一致使用作用域选择。
- 新增测试：A→B→A、scoped_heads、修订/重新批准不自动选定、跨风格编辑拒绝、错误 kind/缺失 Ref。
- 说明：场景图库前端按当前风格过滤与“重新进入恢复当前图”的 UI 层尚未在本轮落地（源码回退以保持既有 smoke 稳定），后端已提供 `scoped_heads` 供 UI 过滤。

### 回归

- contract 8、local 8、style 30、scene 13、pilot 20 全通过；TypeScript/Vite 通过；02B 手工场景 Chromium 通过。

## 02B.Project.1 前端收尾

- `apps/web/Scene.tsx` 使用服务端 `scoped_heads` 构建图库，仅展示当前精确 StyleProfile Ref 下的参考图 head；历史修订归入所选参考图的下拉；首次进入/刷新/切换风格后按后端 `current` 恢复有效图与预览，不自动选定。
- 保留未保存保护、Synthetic、手工上传、审核、选用与生成流程。
- 新增 `apps/web/scene-gallery-smoke.mjs`：同项目两风格、各自参考图、图库隔离、选定恢复、刷新与重启。

### 回归

- contract 8、local 8、style 30、scene 13、pilot 20 全通过；TypeScript/Vite 通过；01A、02A 手工、01B Pilot、02B 手工场景与风格作用域图库 Chromium 全通过。
