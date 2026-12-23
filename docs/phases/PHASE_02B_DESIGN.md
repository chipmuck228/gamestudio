# Phase 02B · S2 场景参考图工作台 设计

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

scene_events 按项目顺序重放，内容 SHA 校验。样式撤销、修订或切换后，场景修订仍不可变，但其当前选择需在样式仍为当前且批准时才有效；S3 只消费完整有效的选定 Ref。等待中的 scene 任务在样式失效时 superseded；运行中任务可完成隔离输出，不更新当前 head。

## Provider 边界

`packages/providers/scene.py` 提供离线提示词模板与可解码合成 PNG；`SCENE_PROVIDER=synthetic` + `SCENE_TEST=1` 才启用。真实图像生成通道默认关闭，未硬编码模型或费率；禁止将用户上传图自动发往第三方。

## 项目中心化组织

- 项目总览、七个生产阶段与当前打开项目绑定；「全部项目」与「环境与设置」为全局入口。
- 一个项目可保留多个风格候选，但同一时间最多一个有效项目风格；场景阶段只消费该有效风格，不提供第二套风格选定。
- 场景创作入口统一为「生成候选图」与「上传已有参考图」，复用同一有效风格与人工审核/选定流程。
- 提示词由当前有效 StyleProfile 精确 Ref 组合生成，场景补充描述可选；手工与 Synthetic 共享同一组合逻辑。
- P05 Pilot 保持独立开发验证入口，不参与通用生产统计。切换项目时按未保存保护与请求代次隔离，避免跨项目读写。

## 迁移与回滚

核心 `user_version=2` 不变，新增 `modules.scene=1`、`scene_events`、`scene_jobs`。降级停服并备份整个 DATA_ROOT；旧代码只打开备份副本。
