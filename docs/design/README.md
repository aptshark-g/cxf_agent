# 推理适配设计入口

更新：2026-11-29。这里规定每个主题的契约位置与实现状态。当前功能看 [适配清单](../adaptation-status.md)，实测看 [成果报告](../benchmarks/README.zh-CN.md)，历史变化看 [CHANGELOG](../benchmarks/CHANGELOG.md)。

## 契约登记

当前工具使用统一见[工具手册](../tools-manual.md)；[维护协议](../benchmarks/MAINTENANCE.md)记录历史迁移、去重和超过10天的读取时提醒。手册是契约的使用视图，不建立第二套接口规范。

| ID | 主题 / 唯一维护位置 | 文档状态 | 运行时状态 / 证据 |
| --- | --- | --- | --- |
| D-FILES | [本机文件归属、盘点与逐文件清单](file-ownership-v1.md) | 创建、引用、保留、人工核查清单与执行回执 | Mac 宿主，gc --dry-run 与 gc manifest |
| D-TUI | [会话式 TUI 与统一运行时控制面](../tui.md) | 双击启动、编辑上下文、命名后端切换、同窗工具回执、SSH 和授权节点窗口已实现 | [跨节点窗口与恢复](../tui.md#跨节点工具窗口) · [本地服务生命周期](../tui.md#按名称托管本地服务已实现)。通用进程重启、任意会话持久化和自动选点待实现 |
| D-CTX | [核心 C token、session 和 KV](../llama-context-v1.md) | 可选原生后端已实现 | 状态归推理引擎所有；实测权重驻留范围见 [Mac Metal 验收](../llama-context-v1.md#mac-metal-权重验收) |
| D-CHAT | [原生模板、工具解析和 Native CLI](../llama-chat-v1.md) | 固定 Qwen3 模板已验收 | 工具使用内部 ID；模型自主调用的结果见 [E85–E87](../benchmarks/METHODOLOGY.md#e85) |
| D-KV | [KV owner worker v1](kv-worker-v1.md) | 从实现与阶段记录补齐的当前契约 | 新增[同模型跨节点单前缀接续](kv-worker-v1.md#同模型单前缀跨节点接续)；E10；E21–E26接Native工具窗／可选提前清理及unlink-hold诊断，未做通用自动调度 |
| D-STREAM | [Stream v1](stream-v1.md) | 从实现与阶段记录补齐的当前契约 | 已实现API／回放；E11/E28独立Stream真实进程常驻输入；tools仍为空。E29另在Native/test.run接线，独立草稿审查见 D-HYBRID/E78 |
| D-DRAFT | [局域网草稿预填充 v1](draft-prefill-v1.md) | 独立最小版已实现 | Mac 本机 C draftctl 直连 libllama，E77 为 CPU／Metal 实测。E75/E76 保留原型证据 |
| D-PREP | [提前意图与按需预热 v1](prewarm-v1.md) | Native 工具结果到达时可按显式策略预填充 | 单 owner；通用意图、ADOPT、跨请求调度与异步冷启动待实现。各策略与历史对照见契约 §21–33 |
| D-COST | [本机耗时估算 v1](cost-estimator-v1.md) | 当前独立契约／已实现 | E13–E17基础／形状；E18未完成记录、E19冻结coverage／残差对照；E20可选Kalman／EWMA回放；E21工具窗另用简单耗时EWMA，复杂成本API仍独立 |
| D-SPEC | [只读工具自预测 v1](self-speculation-v1.md) | 当前实验契约；默认关闭 | E58：fs.read 同模型分叉探针／提前读取／精确采纳与回退；24无模型及8 Native验收（含2注入流程）；未接默认CLI，目标机器命中率／性能待测 |
| D-MEM | [上下文表示与内存测量口径](../context-memory-audit.md) | 审计与优化阶段记录 | E07–09 核对原生上下文所有权，E99 测量 Windows Bonsai 的 [host KV 预算与工作集](../context-memory-audit.md#windows-bonsai-的-host-kv-预算对照)。E100 对照[主机检查点及剩余权重字节](../context-memory-audit.md#windows-bonsai-的主机检查点)，E101 验证[长会话切换与默认槽数](../context-memory-audit.md#windows-bonsai-的长会话切换) |
| D-NAME | [工具身份、对外名称与按需加载边界 v1](tool-names-v1.md) | 名称映射已实现；按需加载仅契约 | HTTP 声明／历史使用可移植别名，旧调用名兼容；Native 名称不变；动态发现／加载待实施 |
| D-TOOLS | [基础工具闭环](../basic-agent.md) | 13 个工具是跨部署并集 | 模型调用按实际公开清单整批准入。内部步进由宿主使用，节点窗口每轮只接受一个动作 |
| D-JSON | [JSON 后端及默认完整校验 v1](json-backends-v1.md) | 默认纯 C yyjson 完整校验 | simdjson 与其他性能候选的对照保留在契约和成果报告 |
| D-ACT | [动作粒度与失败后续做 v1](action-granularity-v1.md) | 可选串行段，默认关闭 | 成功前缀保留在当前任务内，unknown 后停止。跨进程查账适用范围见 D-DIST |
| D-EDIT | [多行编辑与版本前置条件v1](versioned-edit-v1.md) | 当前契约／CLI已接入 | E59：34状态／安全＋4CLI、363开销记录；E60：真实云DeepSeek Flash三任务；E61：153独立成本诊断；冲突不自动覆盖，默认权限未放宽 |
| D-HYBRID | [端云协同基础 v1](hybrid-v1.md) | 当前基础契约；E50功能与E62/E63逐轮云观测通过 | 主提供者调用回环文本辅助；只读提示按权限、relay紧凑UTF-8，50轮usage／缓存／等待与60离线block保留负对；自动路由／通用云SSE／跨模型KV待做；常规 Agent 和持钥网关按 D-HYBRID 接入流式审查（E110），E111 验收真实 Flash 及按输出长度的延迟，E112 校正时钟，E113 接入单槽常驻，E114 接入双槽并发和独立取消，E115 支持共享总 KV 预算，E116 在争用时按缺口裁剪同伴尾部；独立 draftctl SSE 审查已验收 E78，E79 自适应与长度复测；E102 [云端多 Agent 证据视图对照](hybrid-v1.md#云端多-agent-共享证据试验)和 E103 [匿名会话预测循环](hybrid-v1.md#匿名消息的会话续接与盲预测)均为独立实验 |
| D-DIST | [分布式控制与端云组合 v1](distributed-control-v1.md) | 同机 MPI／ULFM、Linux 只读 worker、持钥网关、[交付回执](distributed-control-v1.md#交付文件操作回执)、[单笔汇总接管](distributed-control-v1.md#已派发汇总的控制器接管)已实现 | [双机回放](distributed-control-v1.md#双连接正文审查)和 [TUI 实时审查](../tui.md#windows-实时生成与-mac-审查)已验收。自动多模型调度、Slurm 多机及网关高可用仍待验收 |
| D-DATA | [敏感文件与外发策略 v1](data-policy-v1.md) | 云外发默认拒绝，SSH 窗口默认 task | 显式工作区与节点授权各自限定窗口、可见工具和可发送数据。子进程隔离见 D-EXEC |
| D-EXEC | [test.run 进程隔离 v1](test-sandbox-v1.md) | 当前契约，含 [Linux 轻量后端](test-sandbox-portability.md#linux-轻量后端) | macOS Seatbelt，E70 候选未采纳。Linux arm64 VM 的禁网、失败关闭、进程树及资源限额通过功能验收。WSL2、Windows 和 gVisor 待验证 |
| D-OLD-CONC | `docs/concurrency-snapshot-experiment.md`：通用并发快照试验 | 未运行草案，不是上述模块的隐含依赖 | 未实现、无性能数据 |

完整仓库中的旧契约以上表代码路径为入口；离线展示包只携带已明确加入白名单的设计、状态与成果文件。未把旧文档整份复制进发布包。

## 研究参考（不作为运行时契约）

[无会话 ID 的协作设计讨论](../research/session-affinity-design-20261127.md)记录案例分视图讨论；[双向遮蔽与揭全](../research/session-affinity-two-way-20261127.md)改为对提案与诊断分次揭示，两轮均属研究，对应 [D-HYBRID](hybrid-v1.md#无会话-id-的协作方案讨论)。
同一协议下的端云角色互换、固定视图和图纸委托迁移见[三款模型实测](../research/session-affinity-hybrid-20261127.md)。

[跨平台执行隔离](test-sandbox-portability.md)记录 Linux 当前后端及 WSL2、原生 Windows 和 gVisor 的候选方案。

[动作粒度与失败恢复研究](../research/action-recovery-20261102.md)整理13组论文／官方文档／实现和故障注入建议；[机器可读来源目录](../research/action-recovery-sources-20261102.json)记录版本、阅读深度与证据边界。当前唯一行为契约仍为D-ACT，文献结论不自动变成cxf能力或性能数据。

## 阅读与裁决顺序

1. 本登记表确定当前契约在哪里、是否实施。
2. 对应契约决定接口、所有权、失效和验收口径。
3. 适配清单描述当前接线程度，不能替代详细契约。
4. 证据文件描述其实际测量版本；源码变化后不自动变成新版本成绩。
5. 阶段记录、实验设想、聊天记录只提供背景。发现冲突时记录差异并核对代码，不能从不同阶段拼出一个从未实现的版本。

2026-10-30 的 [缺口审计](audit-20261030.md) 逐项列出本轮补齐的文档和仍需实施／验收的问题。

## 文档生命周期

| 状态 | 使用规则 |
| --- | --- |
| 待实现设计 | 可以写拟议接口与验收；必须明确没有运行时／性能交付 |
| 当前契约 | 对应已有实现；新行为先改契约，验收后更新完成状态与证据 |
| 阶段记录 | 保留当时问题、配置、结果及限制；引用新契约，不继续添加新的规范要求 |
| 已取代 | 保留标题／旧锚点和替代链接；不要删除可追溯证据，也不要维护第二份现行规范 |

兼容的澄清直接改当前契约并写变更记录；接口、所有权或结果有效性发生不兼容改变时建立 v2，登记替代关系与迁移方案。不要为每一轮聊天建立新版本。代码路径迁移与文档编号分开，已有 A01–A14 / E01–E12 / L01 保持含义。

每个当前／待实现契约至少包含：状态、范围、基线、所有权、输入与版本、状态变化、取消／关闭、容量、失败行为、兼容性、验收和后续边界。实施前不能留会改变正确性的二选一决策；性能阈值可以明确留待测量。

维护步骤见 [MAINTENANCE](../benchmarks/MAINTENANCE.md)。本次不整理 `docs/agent.md` 等全部历史设计，不重写既有实验数据；它们在未来全仓库文档整理时单独审查。
