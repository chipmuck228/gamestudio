# Game Asset Studio

Phase 01B · macOS 本地 P05 试点（待验收）。需要 Python 3.11+ 和 Node 22+、npm。仓库根目录执行：

```sh
scripts/setup.sh
scripts/start.sh
scripts/status.sh
```

打开 [本地工作台](http://127.0.0.1:8766)，用启动提示路径的 pair.key 内容配对。默认文件为 .local/pair.key，仅本人读取，勿分享。配对码 5 分钟内一次有效。运行 `scripts/pair.sh` 可无重启换码，原码立即失效，已有会话保留。重启后重新配对。使用 scripts/stop.sh 停止。可复制 .env.example 为 .env 配置。

[启动、实测与限制](docs/phases/PHASE_01A_EVIDENCE.md) · [设计基线](docs/README.md) · [Phase 00 评审](docs/phase-00/REVIEW.md)

**首次试用请设置独立 DATA_ROOT**，本版会将所选数据库原地迁移至 v2。已有服务可使用另一端口，建议独立检出以隔离静态构建目录。将 GODOT_PATH 指向 Godot 4 包内可执行文件。详见 [P05 试点、复测与人工验收](docs/phases/PHASE_01B_EVIDENCE.md)。
