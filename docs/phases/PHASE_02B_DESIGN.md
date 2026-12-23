# Phase 02B · S2 场景参考图工作台 设计

> V0.3 更新：[个人项目生产规范](../architecture/PERSONAL_PROJECT_PIPELINE_V0_3.md) §2–4 为当前权威选择及项目中心化契约，新增按精确 StyleProfile Ref 恢复上次选定图与生产进度。以下 API/图片验证和审批约束保留；实现尚需 02B.Project 验收。

## 领域与契约映射

复用 `contracts/v0.1` 既有 `SceneReference`、`Artifact`、`Provenance`、`Ref`、`ReviewDecision`。场景修订通过既有 `new_revision`（kind=scene_reference）写入，审批使用 `submit_review`（gate=scene），生成使用 `generate_scene`，上传复用 `import_artifact_meta` 语义并新增二进制上传端点。不另建平行规范。

每个 SceneReference 绑定精确 StyleProfile Ref（entity_id/revision_id/content_sha256）。批准与选定分离，历史记录、图片与审批不可变。

## API 路由

- `GET /api/v1/projects/{pid}/scenes`：快照 + 当前 Style + 任务 + 运行模式。
- `GET /api/v1/projects/{pid}/scenes/current`：当前选定场景 Ref 或 null。
- `POST /api/v1/projects/{pid}/scenes/upload`：原始字节上传，头 `X-Artifact-Mime`，返回 Artifact（含宽高，不写入修订 payload）。
- `POST /api/v1/projects/{pid}/scenes/{path}`：records/reviews/select/generate/action，复用 receipts 幂等与 X-Confirm。
- `GET /api/v1/projects/{pid}/scenes/artifacts/{sha256}/content`：按项目授权读取图片字节。

## 图片存储与恢复

服务端构造 `projects/{pid}/scenes/{sha256}.{ext}`，写入 `store.files`；临时文件 + `os.replace` 提交，历史图片按内容寻址不可覆盖。验证 magic、MIME、像素上限（40M）与大小上限（12MB），不依赖客户端路径。孤儿临时文件可安全忽略，重复上传按内容幂等。

## 版本与依赖失效

scene_events 按项目顺序重放，内容 SHA 校验。样式撤销或真正修订后，受影响场景修订保留但原依赖不可直接用于当前生产；单纯切换样式只让原图 inactive，不撤销旧批准。按 project + 完整 StyleProfile Ref 保留最近选定图，切回有效原修订时重新校验并恢复。S3 只消费当前风格下完整有效的选定图 Ref。等待中的 scene 任务在真实输入失效时 superseded；运行中任务不更新其他上下文 head。既有选定事件按 V0.3 §2.2 重放，不改原始 bytes/hash。

## Provider 边界

`packages/providers/scene.py` 提供离线提示词模板与可解码合成 PNG；`SCENE_PROVIDER=synthetic` + `SCENE_TEST=1` 才启用。真实图像生成通道默认关闭，未硬编码模型或费率；禁止将用户上传图自动发往第三方。

## 项目中心化组织

- 项目总览、七个生产阶段与当前打开项目绑定；「全部项目」与「环境与设置」为全局入口。
- 一个项目可保留多个风格候选，但同一时间最多一个有效项目风格；场景阶段只消费该有效风格，不提供第二套风格选定；一风格可有多个独立图和各自版本，每次选一张图进入资产提取。图库只展示该风格的图，不展示其他风格或其历史。
- 场景创作入口统一为「生成候选图」与「上传已有参考图」，复用同一有效风格与人工审核/选定流程。
- 提示词由当前有效 StyleProfile 精确 Ref 组合生成，场景补充描述可选；手工与 Synthetic 共享同一组合逻辑。
- P05 Pilot 保持独立开发验证入口，不参与通用生产统计。切换项目时按未保存保护与请求代次隔离，避免跨项目读写。

## 迁移与回滚

核心 `user_version=2` 不变，新增 `modules.scene=1`、`scene_events`、`scene_jobs`。降级停服并备份整个 DATA_ROOT；旧代码只打开备份副本。
