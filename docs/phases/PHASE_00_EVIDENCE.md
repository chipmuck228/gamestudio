# Phase 00 验证记录

/Users/zhen/Documents/Codex/gamestudio，起始 docs/phase-00-design-baseline 9d08faa，干净，8 个 Markdown，无源图。PR #1 open。macOS 26.7 arm64，Python 3.13.7，Node v24.7.0，Git 2.50.1，Blender --version 4.5.1 LTS（USD cache line 警告），PATH 未发现 godot。默认 Python 无 jsonschema，使用已有 uv 环境 4.26.0，无安装。

在具备 jsonschema 4.26.0 的 Python 环境运行 python3 -B -m unittest discover -s tests/contract。本机实际解释器 ~/.cache/uv/archive-v0/9kX6XjZfQPeakLRtn9UVP/bin/python3，退出 0，5 tests OK。

- C00-01/02/03 执行。contracts/v0.1 下 domain、api-commands、job-io 原样提取 A/C/D，worker-policy 额外入口。fixtures/structure 为 B 拆分，domain/api/job 数组按 oneOf 顺序，仅结构占位，invalid 为文件、路径、替换值。未知字段逐例注入。
- C00-04 部分执行。semantic-chain 风格→场景和 tiny.json 核对实际字节，非图片、不可发布。非法图见 scenarios.json，仅设计。
- C00-05 静态比对 24 边、状态集合与终态，未执行调度。
- C00-06 至 11 见 REVIEW 和 scenarios.json，均设计场景，未测运行时。C00-12 离线引用和状态部分自动检查，其余人工复核。无 UI、数据库、引擎、AI 或部署测试。
- 变更清单用 git diff --stat 9d08faa HEAD。README 索引，REVIEW 汇总 ADR、领域、部署和试点，tests/contract 为只读验证。

## 人审门（均待签核）

- [ ] 核对原文、INV 与 ARCH、ADR 001–011、版本兼容
- [ ] 确认三份基线和策略叠加，评估项目 CRUD、远程协议、编辑规范化及非 build 类型约束细化
- [ ] 复核样例与未执行场景、授权、审核失效、恢复与备份
- [ ] 确认 Mac 硬件、工具版本、Godot 路径、P05 尺寸预算及素材权利，Provider 与费用上限待定
- [ ] 单独授权 01A，01B 另验
