# Phase 00 验证记录

/Users/zhen/Documents/Codex/gamestudio，起始 docs/phase-00-design-baseline 9d08faa，干净，8 个 Markdown，无源图。PR #1 open。macOS 26.7 arm64，Python 3.13.7，Node v24.7.0，Git 2.50.1，Blender --version 4.5.1 LTS（USD cache line 警告），PATH 未发现 godot。默认 Python 无 jsonschema，使用已有 uv 环境 4.26.0，无安装。

## 二审复现

Python 3.13.7，jsonschema 4.26.0。以下为新环境准备说明，前两行仅在获准安装时使用。本次直接使用已有环境，未安装软件。

```sh
python3 -m venv /tmp/gas-contract-env
/tmp/gas-contract-env/bin/python -m pip install jsonschema==4.26.0
/tmp/gas-contract-env/bin/python -B -m unittest discover -s tests/contract -v
```

本机从仓库根目录实际运行
```sh
~/.cache/uv/archive-v0/9kX6XjZfQPeakLRtn9UVP/bin/python3 -B -m unittest discover -s tests/contract -v
```

初版 477a317 的 5 项仅覆盖结构、引用链和状态表，未读取 scenarios.json。二审 8 项 OK，退出 0。以下均为离线证据。

|测试|执行内容|未证明|
|---|---|---|
|test_schema、test_examples、test_invalid（C00-01…03）|五份候选 Schema 元模式、离线引用、结构正负例，附录 B 仅占位|业务可发布性|
|test_chain（C00-04）|风格、场景和 tiny.json 原始字节摘要|完整七阶段 lineage|
|test_states（C00-05）|24 边计数、状态集合及终态|转换守卫与进程恢复|
|test_review（C00-07）|真实嵌套结构的人与自动化决定组合、替换限制和命令身份字段拒绝|会话身份、审核权限|
|test_scenario_inputs|读取 18 例，核对反例条件和预期常量，执行环检测和字节篡改比较|任何真实拒绝、事务、隔离或恢复|
|test_web|资源请求、分页限制、版本必填和命令分离|HTTP 响应和持久化|

[场景矩阵](../../fixtures/trace.json) 以 scenarios.json 键关联规则、测试和后续阶段，review 另用 review.json。所有 runtime 均 not-run。C00-06、08…11 的运行行为仅设计，C00-12 仅部分静态核对。INV-11 断电、INV-12 轴向、INV-15 版本固定分别在 01B、01B、08 实测。无应用、数据库、引擎、AI 或部署执行。

## 待人工签核

- [ ] 复核 ADR 001–012、INV 与 ARCH、审核身份及历史决定隔离
- [ ] 确认 Web 资源接口、会话方案、部署与存储延期表、远程协议及非 build 约束
- [ ] 确认硬件、Godot 路径、P05 尺寸预算、素材权利、Provider 和费用上限
- [ ] 协调 #1 与 #2 合并顺序，另行批准 01A
