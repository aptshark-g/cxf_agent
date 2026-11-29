# cxf 工作约定

## 范围与入口

本文件适用于当前目录中的 cxf：`include/`、`src/`、`tests/`、`tools/`、cxf 的 `docs/` 和根目录构建／说明文件。同目录下的 `DialogMesh ` 是独立项目，遵循其自己的说明；不要把本文件中的实现状态套到该项目。

开始推理引擎、上下文、工具、KV 或流式适配工作前，先读：

- `docs/design/README.md`：每个主题的唯一契约与当前／待实现／历史状态。
- `docs/adaptation-status.md`：当前已经做了什么、如何接入、哪些边界未完成。
- `docs/benchmarks/MAINTENANCE.md`：改动与新测试的同步更新规则。
- 对应设计契约；原生上下文为 `docs/llama-context-v1.md`，聊天为 `docs/llama-chat-v1.md`。

## 用户要求的持续维护

用户要求后续改动／新增适配时持续补充或修改文档与测试成果，避免设计历史造成误读。

1. 改变接口、所有权、稳定边界、调度或资源策略前，先更新对应契约的本轮目标、限制与验收口径。
2. 实施后同步更新 `docs/adaptation-status.md`、`docs/STATUS.md` 和 `docs/benchmarks/CHANGELOG.md`。当前状态写实际完成程度，历史记录保留阶段背景。
   新契约登记到 `docs/design/README.md`；迁移／取代旧方案时保留旧锚点与跳转，不同时维护两份现行规范。
3. 新性能实验追加新的证据文件与实验编号；旧证据不可覆盖。新增／改变证据时更新报告生成器的注册、汇总与图表入口。功能验收、模型能力、性能、历史读数、未验证项分开记录。
4. 代码变化不自动使旧性能数据成为当前版本数据。写清仍适用的结果、待复测项目和实测源码哈希；未复测时明确标注。
5. 展示文档变化后重建发布清单，运行 `python3 tools/build_benchmark_report.py --check`；有新图表时先渲染并检查。推理代码变更还需执行该改动所需的正确性／模型验收，不能用文档校验替代。
6. 保留负结果与失败，不跨阶段累加收益，不把逻辑 token、临时堆、RSS 和物理 KV 分配混成同一种指标。

## 文档入口与读取时提醒

逐工具当前用法统一维护在 `docs/tools-manual.md`，历史阶段放 `docs/history/`，不再在当前手册追加实验战报。详细行为仍以 `docs/design/README.md` 登记的唯一契约为准；调整旧决定时同步替代关系和旧锚点，不能保留两份互斥的现行规范。工具清单／说明变化运行 `make test-docs`。

用户2026-11-16要求只在读取时提醒，不创建定时任务。读取本文件或维护协议时查看 `docs/maintenance-state.json`，按当前聊天日期／上海时区计算距 `last_reviewed` 的天数；超过10个自然日提醒核查，恰好10天不提醒，不阻断工作。可运行 `python3 tools/check_docs_maintenance.py --reminder-only --today YYYY-MM-DD`。记录 `last_updated` 与 `last_reviewed`；读文件、只读检查或重建清单不能刷新日期，实际核查范围及更新规则见 `docs/benchmarks/MAINTENANCE.md`。

## 发布约束

推送必须得到用户明确授权；2026-11-01 用户已授权向 `aptshark-g/cxf_agent` 上传源码、文档及历史测试成果。首次公开上传前另做公开候选范围的凭据／私人端点／本机路径检查。禁止把本地配置、私有请求日志、模型、运行时二进制、KV 快照或 sibling 项目纳入展示包；展示包白名单见 `docs/benchmarks/publication-manifest.json`。
