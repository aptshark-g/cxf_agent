# llama.cpp 适配现状

宿主可通过 mTLS 把同模型的一条完整前缀 KV 交给另一节点的专用 llama-server 槽，并从接收端继续生成。Windows 常驻接收端支持同一前缀的独立后缀顺序命中。E126 的驻留输出与逐次重传全部相同，部分输入与 Windows 整段冷算产生不同 token。[逐档结果](benchmarks/data/resident-prefix.csv)[入口与限制](design/kv-worker-v1.md#宿主运行方式)

独立 Metal 诊断构建可把双槽审查的 token ID、命令提交、GPU 起止和完成通知关联。原二进制另跑 p95 和正确吞吐。[双路逐 token 归因](benchmarks/METHODOLOGY.md#e125)

双槽审查可用独立诊断构建记录引擎锁和首 token 后的 decode／同步。原二进制复测与探针结果分别归档。[147-token 尾延迟](benchmarks/METHODOLOGY.md#e124)

Windows 正文经自适应快照进入 Mac 的本地 KV。E123 在 79／147／372 个实际 Windows token 下核对了 120 组三路输出；短档只提前完成已有材料的尾部，长档终帧前提前求值 250–314 个新正文 token。[分档复跑与限制](benchmarks/METHODOLOGY.md#e123)

E122 分开核算跨机流式审查中已有测试日志、其他已知输入和 Windows 新正文的预填充。单／双路各 20 对的最终 token 全部一致。[复测与口径](benchmarks/METHODOLOGY.md#e122)

E121 验收入口复用持钥网关与已加载的 Windows Bonsai，Mac 执行两个由 Flash 选定的套件。Windows 收齐日志再诊断，Windows 输出到 Mac 的方向支持实时预填充。[双机实测](benchmarks/METHODOLOGY.md#e121)

端云测试验收入口支持两个固定套件。Mac 按已确认的云端计划执行测试，常驻模型读取日志，最终状态由宿主回执确定。E120 增加持续输出、失败断言引用与独立诊断计分。[短日志基线](benchmarks/METHODOLOGY.md#e119) · [长日志对照](benchmarks/METHODOLOGY.md#e120)

当前公开工具覆盖普通工作区、Linux 只读 worker 和 Windows 文件／Mac 分析窗口。挂载条件、节点参数和回执格式见[工具手册](tools-manual.md)。

E118 Windows Bonsai → Mac 审查的四档实际输出为 125、288、582、1002 token。整任务 p95 分别缩短 0.377、0.493、1.140、1.836 秒。79 对完成样本的全部审查 token 一致，另有一次休眠期间中断，按原 ID 查账后保留 unknown。[分档图与复跑](benchmarks/METHODOLOGY.md#e118)

E117 实测 Windows Bonsai 27B 生成期间，Mac 审查器提前复用 64/153 个提示 token，20 对输出一致。整任务 p95 从 4.293 秒降至 3.765 秒。[双机复测](benchmarks/METHODOLOGY.md#e117)

E116 两条长草稿争用共享 KV 时按缺口回收尾部。Mac 实测保留 653 个 token，吞吐从 0.978 升至 1.069 笔/秒，整任务 p95 从 2089 降至 1888 ms，Native 峰值约 376 MiB。最终 token 与断流隔离通过。[对照与复跑](benchmarks/METHODOLOGY.md#e116)

E115 复核确认双槽多分配 224 MiB Metal KV，Metal 计算缓冲相同。双槽共享总预算后，三档 Native 峰值减少 223.7–224.4 MiB，吞吐变化均在 0.5% 以内。120 笔 token、断流隔离与超预算复算均通过。[分项与复跑](benchmarks/METHODOLOGY.md#e115)

E114 Mac 常驻审查支持双槽共享一份模型。一笔已预填充后断流，另一笔的最终 token 与串行相同。三档吞吐为串行的 1.90–1.96 倍，Native 峰值物理占用多约 224–226 MiB，954 token 档单笔 p95 增加 19 ms。[对照与复跑](benchmarks/METHODOLOGY.md#e114)

E113 普通 agentctl 和持钥网关可用 `--review-resident` 让 Mac 审查模型常驻。断流只丢当笔 KV；连续 60 笔只加载一次，三档最终 token 全部吻合。整任务 p95 分别节省 274、243、299 ms。[使用、验收与逐笔数据](benchmarks/METHODOLOGY.md#e113)

E112 复核原报 322 ms 的 954-token 样本。E111 跨进程时钟偏移约 266 ms，原机日志估算实际间隔约 56 ms。同一正文、同样剩余 92 token 的常驻诊断为 58.2 ms，其中显式同步 49.3 ms。关探针时长档整任务 p95 从重启 4409 降至常驻 4128 ms，三档最终 token 一致。[归因与复跑](benchmarks/METHODOLOGY.md#e112)

E111 用真实 DeepSeek Flash 在线生成，Mac 同时审查。126、432、954 个实际输出 token 三档各完成 19 对；最长档首 token p95 从 4354 降至 4082 ms，整任务从 4550 降至 4287 ms。三笔未确认请求保留 unknown。[长度曲线与复跑](benchmarks/METHODOLOGY.md#e111)

E110 在普通 agentctl 上验收了持钥网关 SSE 与 Mac 稳定前缀审查。20 对 E78 回放中，每次复用 128/161 个提示 token，最终 32 个 token 一致。源端结束至首 token 的 p95 从 93.7 降至 24.4 ms，含启动的整任务 p95 从 3061.4 降至 2995.9 ms。[运行方法](inference-gateway.md#流式本地审查) · [逐笔实测](benchmarks/METHODOLOGY.md#e110)

E109 单独检验审查内容，两款部署使用相同题文与配对提示。模型替换改变 4/4 个配对的判定，加一句核算要求改变 0/4；两份相似材料只支持本用例的结论。[固定材料与实测](benchmarks/METHODOLOGY.md#e109)

TUI 的 Bonsai 服务窗口已支持显式实时审查。Windows 模型只生成一次，Mac 用 Native 稳定前缀审查，按原 ID 可做配对回放和逐版复盘。20 对最终 token 一致，单题延长预算后仍判断错误。[E108 验收](benchmarks/METHODOLOGY.md#e108)

双链路审查已在 Windows 回放源和 Mac C 原生推理进程实测。相同 154 个最终提示 token、32 个输出 token；稳定组每次最终提交复用 64 个 token。支持双端逐版查看，完整性未确认时停止提交。E107 为独立实验入口，后续 TUI 实时接线见 E108。[契约](design/distributed-control-v1.md#双连接正文审查) · [实测](benchmarks/README.zh-CN.md#e107--双机稳定前缀正文回放)

Windows 检查点支持可选的常驻反向 mTLS 连接。E106 真实双机上，逐笔启动、隧道常驻、直连常驻的整任务 p95 分别为 7.156、6.613、6.824 秒。热连接只迁移了检查点同步；文件、推理与恢复查账沿用原路。[E106 分段、负载与故障](benchmarks/METHODOLOGY.md#e106) · [配置](tui.md#常驻-windows-检查点连接)

Windows 可按原汇总 ID 启用心跳和租约。真实局域网短断线后原主成功续租，到期后两个备用进程中一个取得世代 2。Mac 重启查回原答复，文件读取、本地分析和最终汇总各一次。[接管契约](design/distributed-control-v1.md#单笔汇总的心跳与租约) · [故障证据](validation/bonsai-summary-lease-20261128.json) · [E104 正常路径](benchmarks/METHODOLOGY.md#e104)。开启备用时可选择仅复用检查点 SSH，本轮整任务 p95 从 7.404 秒降至 6.976 秒。[E105 双机计时](benchmarks/README.zh-CN.md#e105--检查点连接与回执)

Windows Bonsai 可读取文件并交给 Mac 分析。重启原窗口时，Mac 已确认的答复可离线恢复；仅 Windows 已确认时，重连后自动按原 ID 查回。断网时等待重连。Windows 明确回过 `unknown` 后，Mac 记住这次查询，再次启动仅提示手动复核。原 worker 后来提交时，手动按原汇总 ID 可取回原答复，下次离线启动历史一条。[窗口用法](tui.md#跨节点工具窗口) · [延迟提交双机验收](validation/bonsai-windows-late-commit-20261128.json) · [双端未知的持久记录](validation/bonsai-persist-peer-unknown-20261128.json) · [Windows 已确认](validation/bonsai-mac-auto-reconnect-summary-20261128.json) · [Mac 已确认](validation/bonsai-mac-auto-offline-display-20261128.json)

宿主入口 `./cxf.sh receipt` 支持控制器通过 mTLS 向指定 worker 新建交付文件，按 ID 或路径查询任务、策略、节点和文件版本。已验收 Mac 回环故障恢复，以及 [Mac ↔ Windows WSL2 局域网往返交付](validation/worker-operation-lan-20261128.json)。[手册](tools-manual.md#宿主操作交付文件与跨节点回执)

Mac 启动器已在窗口、原生构建缓存、test.run 和 KV worker 接入文件归属登记。宿主可跨进程查询归属快照、导入核查清单以及逐文件执行回执。[文件归属契约](design/file-ownership-v1.md) · [MPI 重建树清理回执与保留范围](validation/mpi-priority-cleanup-20261128.json)

已通过 win-27b 的 cxf 工具窗口验证自主取值、回读写入、修复失败测试和跨文件工单。脚本显式交替 Agent 读写和普通聊天后，27B 能落盘复议原文，新增准则仍需复核。[能力边界与复跑](research/bonsai-agent-tasks-20261127.md)

局域网研究脚本已让 Windows 的 Bonsai 2 27B 和 DeepSeek Flash 互换提案、评审角色并完成双向揭全。UI-TARS 7B 的评审在复议轮停下。线上会话仍由宿主识别。[匹配视图与跨业务迁移](research/session-affinity-hybrid-20261127.md)

已用同一份 Flash 提案跑通两处独立遮蔽，核对每轮实发视图及反例修订。[双向揭全讨论](research/session-affinity-two-way-20261127.md)

全共享和分材料两种独立讨论流程已跑通，线上会话仍由宿主识别。[讨论设计及边界](research/session-affinity-design-20261127.md)

E103 的独立云端实验支持在缺少身份标识时自由引用历史、提出与修订预测、锁定后再揭盲。已核查 80 份求解回复，另有 10 份盲复评回复；归属评分与预测新颖性分别记录。线上会话仍沿用宿主身份机制。[结果与适用范围](benchmarks/README.zh-CN.md#e103--匿名会话续接与开放预测)

独立云端实验可为同一模型的两名 Agent 构造不同证据视图、交换首轮判断，并复用相同初判测只揭证据对照。E102 已核对 96 份真实 DeepSeek Flash 调用及真实请求中的字段。该实验尚未接入 TUI 或本地推理调度。[逐题结果与边界](benchmarks/README.zh-CN.md#e102--云端多-agent-共享与遮蔽证据)

TUI 为每个运行中的窗口分别保存用户任务和宿主工具回执。Mac xLAM 和 Windows Bonsai 已实测跨轮改文件与续跑测试，Native 已核对历史模板和 token。SSH 模型窗口支持显式授权控制器工作区。Windows 的 win-27b 由 NInfer 启动脚本设置 host KV 0 MiB 与 0 个主机槽；E101 已检查生效参数、真实回复和卸载。E99 与 E100 分别记录预算、锁页状态池和权重核查。[E101 长会话切换对照](benchmarks/README.zh-CN.md#e101--bonsai-长会话切换) · [E100 内存分项](benchmarks/README.zh-CN.md#e100--bonsai-主机检查点槽位) · [E99 预算对照](benchmarks/README.zh-CN.md#e99--bonsai-的-host-kv-预算) · [工具续接](validation/window-tool-history-20261126.json)

E96 的 13 个公开工具已在对应配置通过固定调用验收。E97 在其中的 11 工具组合上，由实验宿主显式加载一份从 Flash 真实调用提炼的技能。xLAM 在新文件和值上写对 4/4，完整执行读源、写入、回读和只答值 2/4，无技能组为 0/4。技能自动选择仍待验证。[技能原文](skills/copy-verified-value/SKILL.md) · [E97 对照](benchmarks/README.zh-CN.md#e97--从-deepseek-flash-示范中学习一个工作流) · [E96 工具与工作流](benchmarks/README.zh-CN.md#e96--完整-cxf-工具与部署提示)

E93 在 xLAM HTTP 测试配置中核对了原生格式和公开别名。一句路径用法未提高四题的实际读取成功数。[E93 逐题对照](benchmarks/README.zh-CN.md#e93--xlam-的一句路径用法)

Mac 的 Pi 默认 CLI 已接同一 xLAM 完成四题对照。真实 Pi 可回传文件读取错误；固定响应对照也验证了 bash 列目录及 read 成功读取。[E91 逐轮对照](benchmarks/README.zh-CN.md#e91--pi-与-cxf-使用同一-xlam) E92 在四个失败轮次逐字节核对了原始输出，流式／非流式均拒绝未声明的 ls 调用和空数组。[解析诊断](benchmarks/README.zh-CN.md#e92--pi-失败轮的-xlam-原始输出)

Mac 的 `xlam-1b` 窗口可按需加载本地 Salesforce xLAM-2-1B-fc-r Q3_K_L。点名读取通过了真实执行、回执配对、模板渲染与最终回答验收。E88 两款部署均未完成按目录回执读取新文件名的任务。E89 加入等待回执的提示后，两款在给步骤的两题中会使用列出的文件名，仍会漏掉父目录。[提示对照](benchmarks/METHODOLOGY.md#e89)[使用方式](tui.md#双击启动与后端窗口) · [E88 实测](benchmarks/METHODOLOGY.md#e88) E90 的 xLAM 原生说明基线在四题均能等到目录回执；两款模型四种提示的严格通过数均为零。[提示形式对照](benchmarks/README.zh-CN.md#e90--原生工具说明与四种提示写法)

Mac 的 1.7B 日常配置保留 `tool-1.7b`。E87 已验收原版与 Tool 版切换，原版现已归档。两款 1.7B 均可派发文件工具，但在当前两份目录夹具上都未完成按回执选文件和作答。[E87 分轮回执与峰值内存](benchmarks/README.zh-CN.md#e87--原版与-tool-版-qwen3-17b)

Mac Native 窗口 `tool-1.7b` 已通过启动、执行任务和切回验收。Qwen3-1.7B Tool Q3_K_M 在给定步骤时两次列出正确文件名，随后都未读到目标文件。只给目标时两次均未列目录。[E86 与 0.6B 对照](benchmarks/README.zh-CN.md#e86--qwen3-tool-自主查找文件)

2026-11-26 Mac Native Agent 已用 Qwen3-0.6B Q3_K_M 跑通明确命名的文件读取。两份样本都返回文件中的值，另外四种工具用例在 Q3、Q8 和同模板对照中均未通过。[E85 模型能力与内存](benchmarks/README.zh-CN.md#e85--qwen3-06b-工具调用)

2026-11-26 Native 可选择权重加载方式。Mac M5 上默认模式选择 mmap，310 个 GGUF 张量对应文件内原始位置，共享的输入和输出权重使用同一地址。普通读取多出 157.65 MiB 权重区间。九次运行输出 token 一致。[E84 复跑与范围](llama-context-v1.md#mac-metal-权重验收)

2026-11-26 Mac TUI 可按已保存的 SSH 配置连接 Windows 已加载的模型。Bonsai 2 27B（NInfer）、UI-TARS 7B（llama-server）和 Mac Native 同时就绪，来回切换保留各自完整消息。在三个采样时点，两个 Windows 服务的进程身份和专用显存相同。HTTP 服务端的物理 KV 复用程度待单独测量。[使用方法](tui.md#双击启动与后端窗口)、[三窗功能与驻留验收](validation/tui-attached-windows-20261126.json)

2026-11-25 Windows 原生 CUDA llama-server 已接入 Mac 的「已有服务」窗口，UI-TARS 7B Q8_0 两种加载方式均通过文本问答与资源采样。该次验收使用单 slot、2048-token 上下文并关闭视觉投影。[E83 数据与口径](evidence/windows-model-memory-20261125.json)

2026-11-25 后端窗口接入既有 C REPL，Native 继续直接使用 libllama。当前 Mac 已实测本地模型与回环模拟网关同时就绪、往返切换、回看及重开。当时的窗口每轮独立，同窗工具任务现由 D-TUI 续接。内置编辑器支持逐条及原始 JSON 编辑，共用快照和发送入口。Native 在检查点失配时核对已求值的 token 前缀。Mac Metal 与 WSL2 CPU 六组改稿均通过逐 token 冷算对照；Mac 局域网实收 WSL2 回执，Windows 原生 CUDA 服务另验输出 ID。[Mac 数据](validation/tui-json-prefix-20261125.json)、[Windows 数据](validation/windows-lan-editable-prefix-20261125.json)。可编辑对话支持连续提问，Native 按角色渲染，服务和网关走原有传输。[上下文验收](validation/tui-editable-context-20261125.json)。对同一条指定范围的列数请求，工具声明影响了 Qwen3-0.6B 的回答。[窗口契约](tui.md#双击启动与后端窗口)、[功能验收](validation/tui-launch-20261125.json)及[有无工具对照](validation/tui-native-replies-20261125.json)。

2026-11-25 TUI 新增按名称的 llama-server 生命周期管理。`/runtime start MODEL_ID` 直接 exec 后端并做有界健康检查，`stop` 仅处理 own 非当前项，`attach` 只检查已配置 HTTP 服务。11 项 C 进程检查、REPL 生命周期回归及真实 b10938 启动、切换、模型调用、切回停止和退出回收通过。HTTP service 仍只是 fallback；分布式托管、restart、持久会话和 KV 迁移未实现。[托管契约](tui.md#按名称托管本地服务已实现)。

2026-11-25 TUI 新增 `/models` 与 `/engines`。授权目录中的 GGUF 以稳定 ID 展示，`/runtime use MODEL_ID` 可在 Native 构建内直接加载，无需用户输入模型路径；重名拒绝、目录失败可见，候选失败保留旧引擎。真实 b10938 内部模型加载通过。[发现契约](tui.md#本地模型与引擎发现已实现)。

2026-11-25 Apple Silicon 的 C SSE 审查可开启逐 token 诊断。E82 的本地基准可独立设置 B 的 CPU 线程数，A 固定 Metal、4 个宿主线程。管道和回环 mTLS 的三种预填充策略在 B 的 1、2、4 线程下全部重现 E81 的提示和输出 token。六个场景共用一档时，2 线程的最差整任务 p95 最低。[E81 计时边界](design/distributed-control-v1.md#e81-逐-token-归因)、[E82 结果](benchmarks/README.zh-CN.md#e82--审查端-cpu-线程数)及[功能验收](validation/pipeline-threads-20261125.json)。

2026-11-25 新增 `./cxf.sh native` 一键 Native 入口。自动构建固定 b10938、进程内加载 GGUF 并进入同一 TUI，不启动 HTTP 服务；连续两次启动及线程／生成预算透传实测通过。[启动方法](tui.md#生命周期与任务语义)。

2026-11-25 单机 TUI 新增统一 runtime 控制面。严格 JSON 的 `runtimes` 支持命名 HTTP 与 Native profile；`/runtime` 展示实际能力，`/runtime use` 先准备候选再提交切换。HTTP 与真实 b10938 Native 双向切换、损坏模型失败保留、默认完整回归及真实 Native CLI 回归通过。Native 仍直接持有 token／KV，HTTP 仅标 fallback；独立服务托管见上方本轮更新，KV 迁移和持久会话仍未实现。[TUI 契约](tui.md#统一运行时控制面2026-11-25第一二阶段已实现)。

2026-11-25 Mac 同机两个 C 推理进程已跑通 A→B。E80 的逐次记录可分辨上游生成、交接和审查解码。该阶段只验同机。后续局域网回放和实时双机审查见 E107、E108；四机扇出和多轮并发仍待验收。[计算与优化验收](design/distributed-control-v1.md#本机计算与优化验收)、[分段实测](benchmarks/README.zh-CN.md#e80--同机双推理进程流水线)及[本轮功能核查](validation/pipeline-compute-audit-20261125.json)。

独立入口已在一次真实 DeepSeek Flash SSE 请求期间驱动 Mac 的 C 审查进程。E79 用该次时序回放、匀速和突发源评估自适应预填充。E110 将稳定前缀预填充接入[普通 agentctl 与持钥网关](inference-gateway.md#流式本地审查)。工具轮仍在终帧后整批校验，截断流零派发。[配对实测](benchmarks/METHODOLOGY.md#e110)。[契约与复跑](design/hybrid-v1.md#云端正文流与本地审查)、[功能验收](validation/adaptive-sse-review-20261125.json)及[长度图](benchmarks/figures/adaptive-sse-review.png)。

2026-11-25 本机 C draftctl 已复测 CPU、Metal 上的冷算、全文复用和补丁复用。规范 token 与 KV 归 C 引擎，终端经标准输入输出提交。E77 记录本机回车延迟和 KV 账目，E75/E76 为原型历史。[E77](evidence/native-draft-edits-20261125.json)及[分阶段验收](validation/native-draft-prefill-stages-20261125.json)。

2026-11-24 Windows 原生 llama-server 通过一次实际模型调用。Mac 通过局域网 SSH 访问 Windows 的回环接口，使用已有 LM Studio CUDA12 后端和 Nemotron 4B GGUF。此次验收覆盖 HTTP 客户端到 Windows 本地推理。[真实模型验收](validation/mac-windows-llama-20261124.json)。

2026-11-24 Mac 网关显式绑定局域网 IPv4，Windows WSL2 通过普通 TCP+mTLS 访问。Mac 收到三次来自 Windows LAN 的探针，授权请求收到模拟回复，同 CA 未授权证书和错误网关 SAN 均被拒绝。[局域网部署](inference-gateway.md#同一局域网)及[验收](validation/mac-windows-lan-mtls-20261124.json)。

2026-11-24 Windows 10 上的独立 Ubuntu WSL2 通过 PowerShell 一键模拟和网关回归。用户态 Tailscale 直达 Linux 网关，WSL2 节点身份重启后保留。授权 mTLS 请求通过，同 CA 未授权证书及错误 SAN 均被拒绝。Windows 无供应商 key，WSL2 的 `test.run` 隔离另行验收。[手册](inference-gateway.md#windows-的-wsl2-控制器)及[直连验收](validation/wsl2-tailnet-direct-20261124.json)。

2026-11-24 新增本机网关启动器。Mac 验证一条命令启动临时 mTLS 网关、bridge 和 REPL，并在正常退出或终止信号后回收。真实模式可读取网关私有文件，本轮启动器验收使用模拟上游。[启动](inference-gateway.md#本机一键启动)及[验收](validation/inference-gateway-local-20261124.json)。

2026-11-24 Linux 持钥网关及回环 bridge 已接入。Mac 和 Linux 控制器都无需供应商 key，通过 mTLS 共享 Linux 网关。模拟上游确认两条授权请求和零条未授权请求，两台机器随后各完成一次真实 DeepSeek Flash 短文本调用。网关高可用和按节点累计配额待实现。[部署](inference-gateway.md)及[验收](validation/inference-gateway-20261124.json)。

2026-11-24 Mac 与托管 Linux 在现有 Tailnet 上通过 mTLS 读取和进程内模拟换址。原操作 ID 只读查账，Linux 执行见证为一次。E73 分段计时确认连接复用省去故障前建连，备用监听提前就绪的收益不稳定。[双机验收](validation/linux-worker-tailnet-20261124.json)及[E73](evidence/linux-worker-failover-latency-20261124.json)。

2026-11-24 Linux worker 增加 DNS、mTLS 重连和连接复用。Linux arm64 本地模拟换地址，已落账的读取按原操作 ID 查回执，执行次数为一次。仍未知时由 Agent 停住本次任务。E72 同机读取 p95 从 7.75 ms 降至 6.00 ms。[本地验收](validation/linux-worker-reconnect-20261124.json)及[E72](evidence/linux-worker-tls-20261124.json)。

2026-11-24 接入 Linux 只读 worker。macOS Agent 通过双向 TLS bridge 调用 Debian arm64 Linux 容器，覆盖权限、断线、去重和重启对账。真实 Native Qwen3 完成远端文件读取及续轮。源码包在 x86-64 Linux 通过构建和读文件探针。[安装指南](linux-worker.md)及[验收记录](validation/linux-worker-rpc-20261124.json)。

单机 ULFM 用 Open MPI 5.0.9／ob1 验证工具三种掉线窗口及推理 rank 掉线。两个存活 rank 重组。已有回执继续使用，未确认操作停在效果未知。推理丢失时由存活 worker 按两份确认历史重建 KV，规范 token 和 greedy token 一致。11 月 28 日从原发行包独立重建，三个 rank 实际加载了新安装的 libmpi。[首次功能验收](validation/mpi-ulfm-20261124.json) · [重建复测与文件核查](validation/mpi-depfiles-dry-run-20261128.json)

2026-11-24 E71：可选 `agentctl-mpi` 已接上真实 Native 模型与只读工具。单机三个 rank 分别控制、推理和执行 `fs.read`，推理 rank 持有多个会话及 KV。统一 2 GiB 峰值 RSS 与 2 秒 p95 门槛下，实测最大合格批次为 2／4／12（冷／复用／共享）。[分布式契约](design/distributed-control-v1.md#单机-mpi-首版2026-11-24)及[证据](evidence/mpi-local-capacity-20261124.json)。

2026-11-19 Linux `test.run` 已接入命名空间、Landlock、seccomp 和 cgroup v2。arm64 Linux VM 完成 13 项专项验收，覆盖 root 与普通委派用户。macOS Seatbelt 继续走既有路径，进程树和资源配额结论按平台记录。[验收记录](validation/linux-test-sandbox-20261119.json)及[部署契约](design/test-sandbox-portability.md#linux-轻量后端)。

2026-11-19 公开工具准入。HTTP 与 Native 的模型动作经同一闸门，依据实际公开清单整批校验，内部步进由宿主保留。普通／ASan/UBSan 各 10 个 CLI 回归、默认完整回归、固定 b10938 的 Native 14,357-token 与 6 个 Native CLI 用例通过。[工具安全说明](tools-manual.md#安全边界)及[功能验收](validation/public-tool-dispatch-20261119.json)。

WSL2、原生 Windows、gVisor、MPI 双机和控制器接管待实施及目标机验证。[原安全审计](validation/security-boundary-20261119.json)及[分布式设计](design/distributed-control-v1.md)。

当前工具用法统一见[工具手册](tools-manual.md)，实际清单由 11 种部署配置的 `/tools` 核对。基础工具与维护页保留阶段记录和旧锚点。读取时超过 10 天核查提醒见[维护协议](benchmarks/MAINTENANCE.md)。

2026-11-16 工具名称兼容：HTTP 声明／历史使用 `fs_read` 等可移植名，返回旧名与新名均还原到已挂载的内部 ID；碰撞启动拒绝，Native 清单不变。普通／ASan/UBSan 各84断言、各12真实CLI、固定b10938／0.6B的14,357-token Native及实际Native清单检查、完整默认回归通过。按需加载仅完成协议边界和验收矩阵，尚未实施。见 [D-NAME](design/tool-names-v1.md) 与 `docs/validation/tool-names-20261116.json`。71份旧evidence原字节不变，无新性能实验／主记录／图表，旧性能不升级；本轮未提交／推送。

E70（2026-11-13）：继续拆main前45.989ms。132正式诊断＋42冷控制；普通简单命令已exec同PID，constructor到main约0.03ms不是完整dyld。实验同profile应用9.860ms／CPU9.288ms，等价72→6组降到5.242／4.712ms。新副本首次main约321–323ms、重复21–24ms，预核验／ad-hoc重签名均未消除，签名／VM／loader／调度未精确拆开；DYLD统计变量可见但无输出、短runnable计数负对保留。198新CLI任务通过：hash／scan四格完整中位快6.150／4.518／5.025／3.277ms（3/36回退），新固定target C++两轮反慢17.234／1.287ms（11/18回退、最差+194.853ms），因此分组仍仅实验，默认179份原运行时源码逐字节保持。普通／SAN各561 C、各15组OS，诊断启动器修复后15组OS、460路径差分及7诊断门禁通过；误接OFF及C++收尾日志竞态、4条中止样本和全部旧负结果保留。71证据／39,233主记录／49图，旧70证据／48图不改；无模型／Native／Windows复测或推送。


E69（2026-11-13）：继续隔离旧+40.914ms，provider +17.379／工具 +12.468／父Popen +5.865／余项 +5.202ms；旧缺失边界不补造。144正式诊断（另72初测、8smoke）、36同负载观察器控制及176无插桩新任务分列。数字回环省名称解析候选使provider 34/36更快、中位−0.2635ms，但完整任务中位+0.2395ms、20/36回退、最差+9.699ms，未进入默认；原HTTP逐字节恢复E68，候选冻结为显式重建fixture。相同二进制A/A最差+14.370ms（工具+15.362ms）；诊断另见main前45.989ms／正文0.192ms，不能进一步冒称已区分签名、loader、IPC与纯调度。E68退出事件在新任务四格仍中位快11.556／8.278／11.128／12.350ms，9/36负对保留。普通／完整SAN各50/50、181断言、40CLI，新增数字／localhost协议和越界拒绝及最终默认完整回归通过。70证据／39,035主记录／48图；旧69证据／47图不改，无真实模型／Native／Windows复测或推送。


E68（2026-11-13）：拆分旧+101.195ms，工具+76.633／provider+12.162／残差+12.400ms，缺失的历史分配／启动边界不补造。135诊断发现EOF轮询约11.004ms，已有事件路径约1.129ms；默认仅复用普通非tail事件回收，JSON仍为原heap，安全权限不变。528micro保留带计数／quiet控制，池差为亚微秒且未采纳。新复制程序首执行约307ms启动混杂单列；88新暖文件任务全通过，四格完整任务中位快9.780／6.282／0.148／7.315ms，9/36回退、最差+40.914ms保留。普通／SAN的50/50、181断言、各40CLI及新增默认EOF／超时／只执行一次测试和完整回归通过。simdjson仍为可选实验；两库均能一次解析后处理多字段，完整校验不放宽。当前69证据／38,859主记录／47图；旧68证据／46图原字节不改，无模型／Native／Windows复测或推送。 详见[D-JSON E68](design/json-backends-v1.md)及D-EXEC生命周期。

E67（2026-11-13）已将纯C yyjson接入默认HTTP解析：完整校验后整批发布，失败输出不变、无宽松回退，权限／敏感文件／网络／外发限制保持。普通与完整ASan/UBSan各50/50、181断言、40真实CLI安全案例通过；22个OOM点和REPL错误恢复覆盖。272正式block中单工具持平、8工具4.905→1.175us；临时DOM峰值单调用931B、8调用4,934B、48KB输入176,977B，返回后释放。132E2E任务通过但无稳定因果提速，+101.195ms回退保留；18独立CLI RSS任务、文件增长另列。当前68证据／38,771主记录／46图，旧67证据／45图不改；没有模型调用／Native复测／Windows验收或推送。 现行契约及复现见[D-JSON](design/json-backends-v1.md)。

E66 JSON对照（2026-11-13）：先写D-JSON，再实现原C／simdjson5.1.1／yyjson0.13.0实验适配；业务投影为C，无Go运行时或HPC整库复制，默认解析器未替换。普通及完整ASan/UBSan各50案例，原C27/50、候选各50/50；既有权限／编辑／段套件通过，新增原C协议门禁各2项失败（非法metadata仍触发授权追加）单列，默认完整校验缺口待修。1056正式block：8工具tight复用4.630→1.315／1.320us，单工具0.265→0.265／0.295us；参数解析16→8，simdjson另9次detach解析。内存／库内未知复制分列，保留cold回退和2112初测行。两整轮84真实CLI任务全通过、请求逐字节一致；毫秒波动掩盖微秒收益，无稳定因果端到端改善，+149.531ms长尾保留。建议下一阶段优先纯C yyjson安全收口，未迁移默认；67证据／38,499主记录／45图，旧66证据／44图原字节不改。没有模型调用、推理复测或推送。 见[D-JSON](design/json-backends-v1.md)。

2026-11-04 原生 REPL 控制：新增 `/native`、`/threads [N]`、`/max-tokens [N]`；显示模型、context、batch、GPU layers、线程、生成上限及 greedy。线程经 `cxf_llama_set_threads → llama_set_n_threads` 在任务边界调整，工具准备模式走既有 owner 队列；生成上限作用于下一任务，失败保留旧值。模型、context、batch、GPU layers 仍须重启，HTTP／非原生构建明确拒绝，不伪造采样或重建热加载。固定 b10938 与 Qwen3-0.6B 的 14,357-token Native、模板／消息／脚本集成及真实 CLI（含 owner 控制路径）通过；完整默认回归通过。仅功能兼容验收，无新性能样本、模型能力成绩或证据编号，未提交／推送。契约见 [TUI](tui.md)、[D-CHAT](llama-chat-v1.md) 与 [D-KV](llama-context-v1.md)。


E65串行段（2026-11-02）：先冻结[D-ACT](design/action-granularity-v1.md)再实现可选--segments／task.segment；可信元数据账本4,144B，成功前缀不重放、失败依赖notrun、只修未完成后缀，unknown停止。138普通／SAN断言、各13CLI、3计时归属和默认回归通过。DeepSeek Flash12任务／97API严格on6/6、off0/6，格式失败／重复追加／绕过尝试保留；不同提示及完成结果不能作通用能力或因果提速。153本地同负载block，真实读取额外中位0.56–24.39us/段；云协调0.023–1.103ms，原错误负残差与重放修正并存。66证据／37,443主记录／44图；旧65证据／43图不改，未调用本地模型／未复测Native／未推送。


E65实施前研究阶段（2026-11-02）：D-ACT补[13组相关来源](research/action-recovery-20261102.md)，区分节点／脚本恢复、已提交／未知效果、依赖失效、操作身份与现行权限。工程建议未成为运行时接口，不引入第二套完整上下文；无新模型测试或性能成绩，原65证据和43组图不改。

E64能力审计（2026-11-02）：底层1–8动作／默认单工具提示、多轮事实续接已存在；串行短路、notrun、REWIND和脚本自动断点未实现。6普通＋6SAN机制案例；DeepSeek Flash8任务／46API严格0/8，分项C修复2次计算通过但漏日志LF，批量实际3工具；两次脚本重做前缀，一次改写日志。新契约[D-ACT](design/action-granularity-v1.md)区分模型续做和运行时保证。65证据／37,290主记录／43图；旧数据不改，本地未推送。

2026-11-02同步范围：本轮获明确授权同步E59–E63及隐私整理到GitHub；64份证据／37,290主记录／43组图与对应源码／测试／设计一并纳入。模型标识保留，API地址、key、本地配置和私有日志排除；下文未推送描述同步前状态，不升级旧性能版本。

2026-11-02展示同步：模型标识deepseek-v4-flash-0731可公开；服务地址／简称、凭据、账号和个人配置来源不公开，逐轮／任务CSV已补model列。本次只做文档与派生数据整理，不新增性能读数。

## E62/E63 云请求提示、UTF-8与逐轮成本（2026-11-02）

只读system不再提醒整文件写入，create／write仍保留；C原本UTF-8，可信测试relay现发送紧凑UTF-8。显式trace增加真实工具执行／外层策略及provider跨度；默认不新增日志。唯一契约见[D-HYBRID](design/hybrid-v1.md#e62-cloud-reproduction)。

用户指定DeepSeek Flash20个真实只读任务／50轮API全部通过，工具顺序与文件不变，输入每轮少18token。direct上游每任务5533→4167B，listed8663→6530B；8评价对4个回退，逐对中位完整任务慢12.707／46.684ms，没有稳定提速。两轮8.531s／7.709s API等待保留，不能进一步拆网络／排队／计算；小文件工具执行＋外层检查约0.11／0.42–0.50ms，转发与C协议残差单独列出，跨度不重复相加。

50轮均返回cached_tokens，专用hit／miss均缺失记null；缓存比例有升有降，不声称命中提高。60条离线block拆出空白／转义／提示字节影响，首轮2513→1840B，但序列化墙钟7.066→8.325us／次略增，负例保留。64权限组合、16转发路径通过普通及ASan/UBSan，完整默认回归通过。Native推理与Windows未复测。当前64证据／37,290主记录／43图，20任务与30工具附表另列；旧62证据／42图不改。本轮未推送。

## E59–E61 多行编辑、版本冲突与真实云模型验收（2026-11-02）

已接入默认CLI的显式--write部署：fs.read返回fd元数据版本，fs.edit按该版本替换一个唯一精确多行块；过期／忙／变化返回冲突，必须重读。仅已有普通文本、64KiB文件与1KiB参数，沿用根／敏感文件／内容策略，不自动合并或重跑。建议锁协调本工具并发；对外部不遵守锁的程序不承诺文件系统原子CAS。唯一契约为[D-EDIT](design/versioned-edit-v1.md)。

34项状态／越权／故障保护通过普通与ASan/UBSan，4组实际CLI确定性套件、完整默认回归、Native14,357-token及8项分叉／模板验收通过。用户指定的真实云DeepSeek Flash三任务全部经最终源码逐字节核对：正常多行修复、冲突后重读且保留外部注释、只读未修改；分别5／7／3次API请求。0.6B仅用于兼容，云端三例不是通用能力分数，私有端点／key／配置／trace不公开。

E59保存363条无SAN开销记录：64KiB成功编辑额外约5.6–5.8ms，same约2.9ms；读取正负混合，没有稳定提速结论。E61另存153条诊断，64KiB单次正文扫描在0／1／16登记合成秘密时2.910／3.154／7.306ms；元数据＋版本与锁／解锁各约0.5us。支持主要成本来自完整正文扫描的量级判断；不相加独立中位作精确归因，未减少原文／结果检查。版本回执本夹具多79–83B，不是token／RSS。

目前62份证据、37,180主记录、42组图；真实模型三例单独登记，不混入工具计时。旧59证据与41组图保持。当前源码变化不升级历史推理成绩，Linux／WSL2工具锁与命令隔离仍待目标机器验收。本轮本地完成、未推送，旧E58等阶段的上传状态以发布记录为准。

## E58 只读自预测闭环与异机交接（2026-11-02）

实验宿主已实现同模型、同KV池的前缀分叉探针，提前执行单个fs.read；主分支正式调用的工具名／完整参数、任务epoch及文件／权限版本一致才采纳，否则丢弃并正常读取。所有推理调用仍由单owner串行执行，probe暂停主解码，其成本完整计入；普通工具权限不放宽，不做快照或逐出。默认agentctl未接入，唯一契约为[D-SPEC](design/self-speculation-v1.md)。

24项无模型状态／安全测试和8项Native验收通过ASan/UBSan，后者含2项注入token的完整采纳／回退流程；真实0.6B仅核对KV／模板／主greedy不变，原14,357-token Native回归及默认回归通过。开发期JSON流编译、thinking-header假设、外层Metal／回环限制及0.6B预算耗尽负例分别保留；没有从注入流程计算模型命中率。

off/on runner已准备任务轮换、完整参数命中与实际采纳率的明确分母、probe／工具／等待／回流／整任务阶段、输出哈希一致性，以及所有失败与负对。更大模型命中率、端到端收益和WSL2/CUDA仍待另一台机器实测。[交接操作](self-speculation-handoff.md)包含固定引擎构建、短验收、全量对照、自定义新任务与结果带回清单。当前59份证据／36,664主记录／41组图；旧58份证据和41组图不改，本轮不增加正式性能样本，未推送。

## E56/E57 固定目标的C++归因与私有PCH（2026-11-02）

旧E55的59ms残差带隐藏target差异：相同编译器／SDK和程序结果下，绑定off默认macOS26.0，绑定on为10.4。此前验收未检查这个条件，旧证据与40组图不改，报告新增限制，不能继续当同target成本。E56／E57全部显式-mmacosx-version-min=26.0并核对driver triple和部署宏，不开放版本查询权限，不替用户工程猜部署目标。

E56 270条正式阶段／缓存记录显示，额外sys CPU跟随头文件：预处理中位28.157→79.755ms、目标文件30.891→84.015ms；已预处理输入9.925→9.875ms。普通编译与重复编译没有PCM，1051条include trace不是syscall计数。父准备约1ms，EOF回收可能另有10ms轮询；新执行文件运行存在明显非CPU墙钟，未精确归因签名／调度／CPU簇。模块与SDK stat-cache冷成本高，单次PCH也会变慢，不发布免费预热收益。

交付可选tools/run_cpp_batch.sh plain|pch TARGET HEADER OUTPUT SOURCE...：同一公共前缀头，任务私有PCH，保持编译器验证，完整计入生成／编译／链接／运行／清理，不新增目录、IPC或网络授权，不自动修改agent命令。E57四组新任务180次CLI（2预热＋7评价，五模式轮转／倒序）：单文件PCH反慢158.765／118.314ms；3／5翻译单元分别逐对中位节省330.300／793.776ms，均7/7。PCH短期逻辑文件约14.56–15.51MB，未测RSS／KV；开启−关闭仍有宽幅正负对。

敏感规则72→6组候选通过1765路径差分与15组OS测试，但新任务性能失败：5翻译单元中位慢64.269ms、仅2/7更快，3翻译单元最差慢1299.522ms，主要在目标文件阶段（+1291.321ms，外层反少3.256ms）。不把全部波动归因于regex算法；默认继续原逐条规则及日志，未改生产C运行时。

6组新配方普通／ASan/UBSan测试通过，覆盖正常流程、失效／失败清理、头文件更新、敏感配置／网络拒绝与off负对照；默认561 C／15 OS／12策略／8基础回归通过。Native／推理源码与E55逐字节一致，仅Makefile增加新测试；E55的14K／Stream／输出是同运行时的历史验收，本轮未重跑模型。初次漏导入与预热双时钟差异超时的失败保留，正式轮次只用父进程存活期防空闲休眠及双时钟校验，最大差异0.029ms，不改系统电源或agent超时。

当前58份证据、36,664主记录、41组图；中止预热另列，旧56份证据及40组图逐字节保持。源码、数据和发布清单同步，只在本地工作，未推送。[E56](evidence/sandbox-cpp-diagnostic-20261102.json)、[E57](evidence/sandbox-cpp-tasks-20261102.json)、[完整报告](benchmarks/README.zh-CN.md)、[D-EXEC](design/test-sandbox-v1.md)。以下保留旧阶段背景。

## E54/E55 Xcode发现归因与显式工具链绑定（2026-11-01）

E54定位到每任务私有xcrun查找缓存为空后触发xcodebuild探测。126条正式记录中，空进程隔离配对开销约14ms；同一沙箱首次／热第二次编译中位2359.470／34.224ms，删除本任务自己的xcrun_db后第二次又到2393.318ms。off另用全新HOME／TMPDIR仍明显快于on，故不只空缓存本身；受限框架初始化／拒绝服务回退有额外成本。只设SDKROOT与no-log均未消除秒级回退，后者还有更慢配对，不发布、不扩大IPC／文件／网络权限。

精确目标有7305条拒绝日志，含2511条目录服务查找；重复日志不是精确系统调用次数。另70条API诊断（各1000调用）中，受限Mach查找合计中位约28–29ms、单次最差不足1ms；缓存目录／UID查询有累计成本。栈采样没有调用栈，尚不能把整个xcodebuild延迟逐函数精确分配，不能称一次IPC超时导致2.47秒。

新增显式`--test-toolchain BIN_DIR --test-sdk SDK_DIR`，只绑定PATH与SDKROOT，目录必须同时有效，不隐含读／写授权。默认profile及拒绝日志保持E53；无共享缓存、宿主外执行工作区代码、自动CLT替换或全局工具链修改。未指定绑定的标准shim仍有旧回退。详细契约为[D-EXEC](design/test-sandbox-v1.md)。

E55在三组未参与调参的新任务完成108次真实CLI执行，2预热＋7评价block、四模式旋转／倒序。相对未绑定on，完整任务逐对中位节省：校验和2367.142ms、静态库3447.935ms、C++2378.431ms，均7/7获益。绑定on对绑定off仍多20.951／14.789／59.075ms；C++范围−160.955至100.214ms，负对与波动保留。每任务全新私有HOME／TMPDIR，off的创建／清理也在计时CLI命令内，与E53通常已热宿主缓存不能跨阶段相减。编译器／SDK身份和程序结果一致，无LLM性能收益声明。

561项C、15组OS、12组策略／8组基础SAN套件、14,357-token Native／16 Stream／72输出及完整默认回归通过。原6条Native警告保留，上游库未插桩；初始两处测试预期错误保留。当前56份证据、36,214条主记录、40组图，70条直接API记录另列；旧54份证据与39组图逐字节保持。运行时／测试源码与E55计时归档一致，不把旧推理成绩升级为新源码。仅本地工作，未推送。

[E54诊断](evidence/sandbox-cc-diagnostic-20261101.json)、[E55新任务](evidence/sandbox-cc-tasks-20261101.json)和[完整结果](benchmarks/README.zh-CN.md)。下面保留旧阶段范围。

## E53 当前进程隔离与宿主环境保护（2026-11-01）

E52事后审查复现父环境可见，单靠收窄Seatbelt sysctl规则也未封住。当前只给cxf自身设置CS_RESTRICT、检查SIP门，并用可信子进程验证环境省略后才启用受限命令；CLI在配置／模型初始化前完成，标记对该进程粘性。不改系统SIP或其他应用，失败不裸执行。文件／网络默认仍是工作区只读、独立临时写、禁网；目录／联网由启动者分别授权。其他同UID进程环境、可见argv和VM隔离不在保证内，key不能放命令行。唯一契约[D-EXEC](design/test-sandbox-v1.md)。

542项C、12组OS权限（新增父环境正反对照）、原12组策略／8组基础SAN套件、14,357-token Native／16项Stream／72项输出全部通过。新进程off能找到合成父环境标记，默认及显式network allow都看不到；查询可能仍返回argv，不能写成整个sysctl接口已不可用。原6条Native警告、预编译库未插桩边界保留。

E53独立230条记录／93组评价配对，完整CLI的开启−关闭中位额外：空工具15.724ms（5/7更慢，−3.644至32.934ms），显式CLT3.565ms（4/7，−9.989至32.725ms），标准cc2467.548ms（7/7，最差2534.841ms）。没有按E52→E53差值声称优化；API评价为预热后的共享保护宿主，CLI每任务新进程含初始化，冷预热行保留。内存容量和一次可信fork另列，不冒充RSS／KV下降。

[E53证据](evidence/test-sandbox-host-20261101.json)与[完整报告](benchmarks/README.zh-CN.md)保留所有负对和失败。当前54份证据、35,980主记录、39组图；旧53份与38组图逐字节保持，E52明确是修复前阶段。计时后仅更新启动器帮助文本，运行时／Native／计时程序哈希一致。尚未实现Linux／Windows后端或整个宿主进程空间隔离；未推送。下面旧阶段保留原范围。


## E52 test.run文件／网络隔离与开销（2026-11-01）

当前macOS后端默认使用Seatbelt：工作区正文只读、独立临时目录可写、命令及后代禁网，关闭已有fd；读／写目录与完整联网需要启动者显式授权。敏感名称、真实配置／trace、链接别名与受保护祖先改名仍拒绝。`--test-isolation off`显式取消OS边界，不能从模型或JSON放宽。不支持后端／准备失败不降级。Linux／Windows后端尚待做。唯一契约为[D-EXEC](design/test-sandbox-v1.md)，敏感规则继续由D-DATA维护。

542项C检查、11组OS安全套件、原12组数据策略和8组基础套件在ASan/UBSan下通过；14,357-token Native、16项Stream和72项输出通过。候选localhost地址过滤放行本机非回环监听服务，已撤下，仅发布deny/allow；初次Stream比较因Xcode诊断时间／PID不同失败，仅确定性夹具显式用CLT后通过，原token／greedy检查保留。失败事实与日志哈希均保留；原6条Native警告、上游库未插桩边界不变。

新增230条独占无SAN记录、93组评价配对。完整CLI的开启−关闭逐对中位：空工具+13.925ms，显式CLT编译+19.042ms（5/7更慢，范围−33.950至48.483ms），标准Xcode cc+2591.134ms（7/7更慢，最差+5524.787ms）。大退化主要在命令内部，不能全归profile准备；具体缓存／IPC成因未分离。没有改变生产编译器或把CLT替换当优化。73,880字节固定任务栈容量在off/on均存在，不是新增RSS或KV指标。

[E52证据](evidence/test-sandbox-20261101.json)和[完整报告](benchmarks/README.zh-CN.md)保留全部样本、负对及分阶段口径。当前53份证据、35,750条主记录、38图；旧52份证据和37组图逐字节未改。计时后只有Stream测试命令改变，源码哈希另记；运行时／计时程序未变，历史推理成绩未复测，不跨阶段累加。当前仅本地工作，未推送；以下旧阶段保留其历史范围。


## E51 统一敏感文件与云端外发策略（2026-11-01）

所有文件工具接入同一敏感路径／实际配置／活动trace／inode规则，拒绝符号链接组件、普通文件硬链接及非规范路径；旧write/diff/append实际内容访问迁移到目录fd。list／grep跳过保护项，默认保护.env、密钥与本地配置，普通源码仍可读—改—测。宿主统一检查工具参数和结果，已知秘密在进入下一轮上下文前拦截；HTTP和模型解码边界再检查请求／响应。范围与限制只在[D-DATA](design/data-policy-v1.md)维护。

HTTP主提供者默认UNKNOWN，云端外发默认deny；启动者显式声明local或cloud，cloud可选task／workspace，task不派发工具，http.post另有独立scope。Native明确本地，llm.local也受凭据规则约束；回环不等于不会转云。当前HTTP仅回环，直接HTTPS未实现。策略来自CLI／启动环境，JSON和模型不能放宽。

445项策略检查、12组安全HTTP套件在ASan/UBSan下通过，原8组基础套件与完整默认回归通过；真实Native14,357-token、16项Stream和72项输出回归通过。初次新增Native测试引用旧检查点的断言失败保留，修正测试基准后通过；6条既有harness编译警告及预编译上游未插桩边界保留。无真实云端调用、模型能力或性能新结论。[E51功能证据](evidence/agent-data-policy-20261101.json)。

当前52份证据、35,520历史主记录、37图；旧51份证据逐字节保留。新增源码不继承旧性能成绩，策略扫描开销尚未测量。test.run仍无OS沙箱，不能阻止固定命令主动读取本机文件／联网，也不是通用DLP。当前工作仅本地整理，未提交／推送。下面E50等阶段记录保持其历史范围。

## E50 基础能力更新（2026-11-01）

新增 `fs.replace_line`（仅写权限挂载、唯一整行匹配、目录fd与原子替换、LF/CRLF保留），CLI `test.run` 默认最小环境（显式 `--test-env inherit` 放宽），以及 `--local-config` 启用的回环 `llm.local` 文本辅助。辅助仅接主模型显式选择的文本，独立认证、无工具权限、每任务两次配额；结果回到主提供者，不能称不会再到云端。契约见[工具基础](basic-agent.md)和[D-HYBRID](design/hybrid-v1.md)。

8组双端点桩在ASan/UBSan CLI上通过，基础编辑／环境sanitizer和默认完整回归通过；Native 14,357-token、16项Stream、72项工具输出回归通过。Native harness保留6条已有编译警告，固定上游库未插桩。[E50功能证据](evidence/agent-foundation-20261101.json)单列，不计作模型能力或性能；没有真实云请求／端云质量结果。

当前归档51份证据，35,520主记录和37图保持原历史测量口径。旧50份证据逐字节未改；本轮工具／CLI／协议源码已变化，旧性能不升级为当前版本数据。OS沙箱、统一敏感文件策略、全部旧文件路径硬化、原子文件CAS、HTTPS／云SSE／自动路由和辅助共享Native KV仍未完成。

## 首次 GitHub 发布（2026-11-01）

仓库所有者已明确授权将源码、文档、历史数据和图表上传至 `aptshark-g/cxf_agent`。本次发布按 438 文件源码白名单提交，保留远端只含 README 的初始化历史；密钥、本地配置、私有日志、模型／运行时、KV 快照、构建产物及独立项目继续排除。范围及校验见[发布指南](RELEASING.md)。

推理实现与策略不变；50 份 evidence、35,520 主记录和 37 图保留原测量版本及负结果。上传前重新检查清单与暂存树哈希，不重写旧数据、不把发布当成新模型／性能验收。以下“GitHub 发布准备”保留为本轮上传授权之前的阶段记录。

## GitHub 发布准备（2026-11-01）

中英文首页改为目的、使用、实测与限制的导航；MIT 已按所有者选择加入。公开源码中的本机模型默认目录改为仓库内 `local-model/`，三份脚本显式 SDK／runtime／model 参数不变。旧设计里的实际端点和凭据来源已脱敏；示例只保留空 key、通用回环地址／占位符。

新增源码白名单、内容／链接／哈希校验和确定性导出；忽略本地配置、会话历史、模型／运行时、日志、快照与独立项目。详细范围和验收见[发布指南](RELEASING.md)。本轮未改推理调度或实验策略，不新增 E 编号；50 份证据与原测量版本保持不变，35,520 主记录／37 图继续按历史实测解释，不标为当前源码重新测量。暂不提交或推送。

## E47–E49 当前更新（2026-10-31）

E47固定640容量、相同最终cap512／尾批合并，对关闭／仅线程／仅分词／真实growth做同负载控制（47/54词、0/1200万循环）。工具等待与GPU工作分开：仅线程没有工具期间GPU预填充，仍出现整任务多1868.877ms，其中工具多1817.950ms、producer墙钟多1761.856ms、自身CPU反少22.205ms、ready代理多1784.891ms；growth最差多392.829ms，工具多522.869ms、最终prefill反少334.860ms。这证明并发推理不是这些停顿的必要条件，不将其全归kernel效率或某个竞争PID。旧217ms bare仍不能追溯精确设备／通知归因。

私有逐批callback已接专用Metal harness，关联decode position／tokens与buffer，生产默认空hook，稳定C API和预算／同步语义不变。M5实测只支持stage timestamp、不支持dispatch sampling，也无公开带宽／占用counter；未采GPU频率或外部全设备调度。GPU区间仍含访存、内部停顿与抢占，不能称纯kernel忙时。

E48固定prefix768／2048、increment128／224／512／582，同shape比较空闲／算术／64MiB内存线程。582-token空闲合并GPU中位快7.869／13.458ms，负对保留；内存对算术压力使224／582-token合并的GPU跨度中位多约6.5–10.2ms，提交残差一般仅多0.02–0.19ms。说明内存路径竞争可体现在设备执行阶段，不是纯提交排队；不足以证明旧217ms全由内存或解释全部106ms设备尾部。root物理保留2048 cells，即使逻辑prefix768，不能从这组数据外推单会话上下文曲线；逻辑读写量不等于DRAM带宽。

E49先冻结更大输出发布量子1536字节（旧512），再测新49/55词、0/1000万循环。该优化尝试失败：新coarse相对旧growth，突发-3.567ms（2/7；最差-34.783ms）／-5.492ms（3/7；最差-47.290ms），持续-54.667ms（0/7；最差-75.754ms）／-3.009ms（1/7；最差-59.735ms）。带marker持续样本旧／新均42批，token从9240增至11970，GPU累计2518.927→3274.296ms，没有减少批次。较晚启动使每三工具任务join逐对中位多82.889／73.485ms，最终prefill虽少25.716／63.708ms，仍未抵消。默认保留旧门槛，coarse仅实验选项，不按这批评价继续调参。

旧growth对关闭在持续新任务仍快104.276ms（7/7；最差92.344ms）／67.290ms（7/7；最差56.796ms）；coarse对关闭仍快45.908ms（7/7；最差26.977ms）／65.197ms（7/7；最差6.830ms），这不能包装为对旧growth的改进。容量640的373.44MiB计算预留、896MiB物理KV保持，E49不额外施压、不做快照／逐出；默认容量仍512、预填充off。

E47为63个原生SAN场景／48真实CLI任务，E48为96个SAN样本／8个fresh shape，E49为72场景／48 CLI任务及最终640容量14,357-token Native、strict Stream、默认C/HTTP/CLI回归。三轮主记录1539／387／1539，现50份证据／35520主记录／37图，Metal附加记录共23465条（command／wait／batch分列）；主记录含warm／状态。旧47份证据保持原样，失败试验、负对与不能归因部分全部保留。[D-PREP §33](design/prewarm-v1.md)、[完整数据](benchmarks/README.zh-CN.md)。未推送GitHub。


## E45/E46 历史更新（2026-10-31）

旧E44的86.283ms bare负对无法追溯GPU／通知起止；多93.325ms prefill分散在四次prepare（22.717／11.694／32.119／26.795ms），每次owner CPU反而下降。E45同负载split／coalesce×bare／无marker／marker重测，没有复现86ms。持续bare最差慢1.908ms（工具＋3.871ms、prefill－2.058ms）；无marker trace最差慢11.248ms（工具＋14.212ms、prefill－3.054ms）；marker最差慢1.157ms，通知交付／marker后返回反少0.180／0.043ms。新负对可定位到对应阶段，但旧尾延迟仍未精确归因，不宣称已消除系统回退。45词持续的GPU跨度收益只有约2.5ms，合批不是各节奏都稳定获益。

计算缓冲区膨胀来自既有n_batch／n_ubatch耦合，llama.cpp按微批容量预留最大图。E46复用现有`--llama-batch 640`，较大初始输入继续分块、约600-token工具增量可合并，不改推理核心／固定runtime、不新增context／动态扩容。Metal计算预留373.44MiB，对比1024容量597.50MiB减少224.06MiB（37.5%）；只比默认512多74.69MiB，消除了原额外预留的75%。CPU计算24.03→15.02MiB，物理KV仍896MiB。这是初始化预留，不能称峰值RSS或KV下降。

E46新47／54词、0／1200万循环，7个block旋转三容量与模式、奇数block倒转词数顺序；21次模型加载、252评价＋252warm实际CLI任务。640关闭流式对默认512的任务收益：突发15.664ms（6/7；最差-9.195ms）／2.217ms（4/7；最差-176.227ms）；持续35.721ms（6/7；最差-12.543ms）／-2.180ms（3/7；最差-62.071ms）。640增长流式对默认512增长策略：突发27.527ms（5/7；最差-2.404ms）／-1.849ms（3/7；最差-168.364ms）；持续-24.934ms（1/7；最差-48.957ms）／-12.957ms（2/7；最差-217.550ms）。640关闭流式对旧1024：突发-6.090ms（3/7；最差-121.219ms）／-45.389ms（2/7；最差-156.310ms）；持续-8.158ms（3/7；最差-56.075ms）／-17.900ms（2/7；最差-111.176ms）。正值为640更快，负值为回退，全部保留；不能把重开模型的加载成本当在线换容量免费，容量不是只影响分块的单变量。

默认容量仍512、预填充仍off，640为显式可选配置。E45有47原生sanitizer场景／48实际CLI sanitizer任务，E46三容量72实际CLI sanitizer任务、640容量14,357-token Native、strict Stream和默认C/HTTP/CLI回归通过；性能无SAN且顺序独占。该阶段47份证据／32055主记录／34图，Metal附加记录共16477条；主记录含warm／状态，不能当独立延迟样本。旧45份证据保持原样，负结果和未复现均保留。[D-PREP §32](design/prewarm-v1.md)、[完整数据](benchmarks/README.zh-CN.md)。未推送GitHub。


E46新负结果进一步区分：640增长持续组对默认512中位反慢24.934／12.957ms，最差217.550ms中工具多190.983ms、producer墙钟多150.844ms、自身CPU多12.507ms、ready代理多153.688ms，最终prefill多30.848ms。marker最差640对512慢136.408ms：最终prefill多107.952ms，GPU并集多106.174ms，通知交付／marker后返回反少0.320／0.073ms，未解释提交延迟仅多0.148ms。可将这次新prefill尾部定位到设备执行跨度；GPU核效率、内部停顿、设备调度或频率状态尚未进一步识别，不能倒推旧86ms。640只作为显式内存／速度取舍，不升为推荐默认。

## E42–E44 历史更新（2026-10-31）

专用测试harness补Metal逐command／wait时间线，固定b10938运行时不改。同步等待主要与GPU命令执行重叠，commit→GPUStart的大部分区间与自己前序GPU执行重叠，不能全叫设备排队；CPU driver调度、GPU执行跨度、通知交付和host返回分列。E42 strict关闭组单wait GPU结束→返回最高14.006ms，全部带trace模式最高57.657ms；E43另加可关闭completion marker，53词突发累计GPU重叠中位655.283ms、通知交付最高8.584ms、marker退出→wait返回最高1.329ms。E43另一个43词增长突发单wait的16.376ms尾部可分为通知交付10.728ms和marker后返回5.648ms。后两段仍含驱动／handler／系统调度，不称纯CPU唤醒；未定位其他GPU队列或竞争PID，不能追溯精确分解旧44.039ms负对。

按实际设备工作优化有限尾批：E42看到588 token拆512＋76，76-token尾批仍占约29–37ms。E44在新45／51词、0／1400万循环任务比较同一1024容量下split512与可选合并<=1024尾批，不超预算、strict同步、单canonical／resident KV。关闭流式的整任务合并收益（突发45／51、持续45／51）为36.407ms（7/7，最差31.282ms）／28.445ms（7/7，最差11.714ms）／-3.341ms（3/7，最差-86.283ms）／22.623ms（6/7，最差-14.723ms）；已开启增长流式时为42.533ms（7/7，最差21.956ms）／29.019ms（7/7，最差0.537ms）／9.051ms（4/7，最差-20.868ms）／35.338ms（6/7，最差-56.910ms），负值即回退。合并后增长流式相对关闭，持续为152.803ms（7/7，最差125.405ms）／181.509ms（7/7，最差118.886ms），突发为1.718ms（4/7，最差-20.275ms）／-2.125ms（2/7，最差-14.450ms），全部配对保留。

`--llama-batch`默认512；尾批合并仍显式诊断策略。容量1024的Metal计算缓冲区597.50MiB，对比旧512容量298.75MiB，CPU计算缓冲区24.03对12.01MiB；物理KV均896MiB。当前对照两组都用1024，隔离分块效果，不证明扩容本身划算，也不是KV内存减少。observer／marker只在测试harness，bare性能组关闭采集；observer开销及E42数秒级producer／host异常全部保留。

三轮各1539主记录，该阶段45份证据／26421主记录／32图；另有9575条Metal附加记录（7179 command、2393 wait和3条metadata），以及此前500退出探针与2条忙／睡计量探针。E42/E43各30原生sanitizer场景、E44为47，每轮48实际CLI sanitizer任务；最终E44源码通过14,357-token合并Native、strict Stream与默认C/HTTP/CLI回归。当前实现／历史源码哈希分别归档，旧42份证据逐字节未变。[D-PREP §31](design/prewarm-v1.md)、[统一数据和负结果](benchmarks/README.zh-CN.md)。未推送GitHub。



E44剩余负对补充：45词持续关闭组最差反慢86.283ms，最终prefill多93.325ms（sync多84.062ms），工具墙钟反少20.539ms。该bare对没有设备trace，不能精确分配GPU／host原因。带probe的51词持续合并组GPU跨度少23.360ms、最终prefill少18.263ms，整任务却中位反慢11.240ms，工具墙钟多32.426ms；证明设备优化与工具／系统波动可以并存，不能宣布剩余回退已解决。

## E38–E41 历史更新（2026-10-31）

已把llama_decode调用和显式同步的wall／owner CPU拆开，加入producer compute/setup/output、Mach runnable／CPU计数、非自愿切换和同期独立producer对照。E38突发关闭组的最终同步中位519／669ms，ownerCPU不足0.4ms；本轮prefill最大减最小约22ms，主要随同步等待增加，旧71–110ms范围未复现。计时定位到等待已提交工作的阶段，尚未测Metal核函数起止，不能把全部等待称为GPU计算。

部分工具延迟已证实与系统背景CPU供给有关：模型空闲时，42词持续独立producer仍有56ms ready代理、非自愿切换中位790次。ready代理与非自愿切换相关，但runnable含运行态、计数有滞后，负代理值保留。55词独立背景较低，仍有较小模式相关变化；没有定位竞争PID，也未排除全部间接争用。M5原始proc计数须乘125/3，100ms忙／睡校验已单列。

新增显式off-drain／progress-drain，仅合并同次prefill内部屏障，公开返回前仍排空。E39新43/53词中位整任务收益：关闭2.3–3.9ms、增长1.3–11.8ms，每项4–5/7获益，最差仍慢44ms。53词突发sync虽少497ms，decode却多491ms，主要是等待转移。默认仍逐块同步；不将几百毫秒的计时搬移宣传为提速。

E40/E41补四状态竞争源控制：模型加载前也有27.2ms ready等待代理；70.6ms等待期间模型CPU仅0.42ms，系统侧CPU供给得到交叉支持，仍未定位竞争PID或排除所有间接历史效应。

E38/E39各1123主记录，包含每实验96条producer-alone；旧38份证据不改，该阶段42证据／21804主记录／29图（含E40/E41各211条诊断记录），另保留此前500退出探针与2条忙／睡计量探针。22／30个sanitizer场景、32／32个真实CLI sanitizer任务及24／24个独立producer控制通过；E39源码的14,357-token合并同步Native、完整strict Stream和默认C/HTTP/CLI回归通过。[D-PREP §30](design/prewarm-v1.md)、[完整数据与负结果](benchmarks/README.zh-CN.md)。未推送GitHub。

## E36/E37 历史更新（2026-10-31）

完成同负载off／休眠线程／owner空操作／仅分词／真实预填充隔离，新增逐次prepare进程CPU、owner CPU与decode次数。相同token／8次decode、无消费者时，累计prefill仍有71–110ms范围波动；后续prepare发生在消费者join后，不能把这些负对全归为直接抢owner。工具本身的CPU／非CPU时间也会突增；间接争用与设备／系统调度仍未完全细分。

新增显式`lazy-race`，首次合格输出增长才创建消费者。新42/55词任务，42次评价突发调用的消费者由42个降到0个，但每三工具任务原构造仅约0.049–0.079ms；按需版相对原增长策略，突发反慢2.556／1.157ms、持续反慢8.057／1.786ms，全部保留为负结果。按需持续输出相对关闭仍快141.552／186.168ms（6/7、7/7），没有证明比原增长策略更快。默认不切换，lazy仅可选资源实验，不将其包装为已解决大回退。

E36/E37各1283／771主记录；13／22个原生sanitizer场景和40／24个真实CLI sanitizer任务、最终默认回归通过。旧36份证据保持原样，当前38证据／19136主记录／26图，另有此前500条诊断探针。细节见[D-PREP §29](design/prewarm-v1.md)及[完整报告](benchmarks/README.zh-CN.md)；本轮仍未验收Windows/CUDA、GPU硬件计数器、云SSE或自主模型任务能力，未推送GitHub。

## E33–E35 历史更新（2026-10-31）

已补producer CPU/墙钟、EOF回收和worker排队归因，新增可选macOS事件等待及ESRCH退出竞态的1ms有界重试。默认不切换。E35每组84次调用的最大EOF等待由原poll/event约12ms降至修正版约1.26ms；完整任务仍有负对，不能当作稳定端到端加速。

新46/54词持续任务中，执行器修正单独相对原关闭组快40.677／48.196ms；在同样修正的执行器上，增长预填充另快152.085／138.815ms（7/7、6/7）。突发没有稳定收益。旧36词慢32ms未稳定复现，新的最差负对仍有启动、producer和推理波动。当前36证据／17082主记录／24图，另存500条诊断探针，历史证据不覆盖。

当前策略与验收见[D-PREP §28](design/prewarm-v1.md)，逐对数字／负结果见[成果报告](benchmarks/README.zh-CN.md)。显式profile中选择`progress-race`＋prefill on；`off-race`＋prefill off为执行器控制。Windows/CUDA未验收；最终sanitizer、真实CLI及默认回归通过，未推送GitHub。

更新：2026-10-31。当前实现清单；后续新增、改动与撤回都在这里更新，阶段历史见 [变更记录](benchmarks/CHANGELOG.md)。性能数字以 [成果报告](benchmarks/README.zh-CN.md) 和 [证据目录](benchmarks/data/catalog.json) 为准。

我们已经建立可选的 llama.cpp 原生上下文后端、Qwen3 聊天／工具桥、KV 文件恢复宿主模块和流式输入流水线。原生 CLI 可显式启用；E21在原生CLI显式选项下接入test.run工具窗口；E22补阶段观测，E23提供父进度ETA和macOS26+ spawn后端；E24完成整任务归因并提供可选提前释放；E25隔离unlink／最后close，E26定位新程序首次执行pre-main等待并验证显式增量构建命令；E29显式Native输出通道把test.run真实stdout接到同一canonical会话预填充；独立Stream仍由宿主调用，默认HTTP路径保持原样。

## 接入方式与验证范围

| 层次 | 当前方式 | 已验证范围 |
| --- | --- | --- |
| 推理引擎 | 直接链接 `libllama` / ggml，聊天桥另用上游 common/Jinja | 固定 llama.cpp b10938，commit `f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93` |
| 模型 | GGUF 加载、tokenize、prefill、greedy 生成 | Qwen3-0.6B-Q8_0；聊天关闭 thinking；已验收模板才启用准备快路径 |
| macOS arm64 | C 草稿在 CPU、Metal 分别验收，同机 A→B 用 Metal 生成、CPU 审查 | Apple M5、16 GiB 统一内存，E77／E80；同后端以冷算 token 为基准 |
| Windows | 原生 CUDA llama-server 聊天 API 冒烟，CPU 草稿为 E74／E75 的 Python 绑定原型；WSL2 控制器已连网关 | Windows 原生 C 双推理流水线待验。[模型冒烟](validation/mac-windows-llama-20261124.json)、[草稿验收](validation/lan-draft-stable-prefix-20261125.json) |
| Linux | 已验 arm64 worker 和持钥网关，x86_64 包验收了构建与读取 | 两架构的原生 C 双推理流水线、x86 SIMD 和 GPU 路径待验。[worker](validation/linux-worker-rpc-20261124.json)、[网关](validation/inference-gateway-20261124.json) |
| 默认 Agent | 既有 C 工具执行器与默认 HTTP 路径 | 工具链执行回归通过；默认构建不增加 libllama/C++ 依赖 |
| 原生入口 | 可选 `agentctl-native`、上下文C API、KV/Stream及工具准备宿主API | E21显式test.run窗口集成；通用策略整合仍未完成 |

适配代码在 cxf 一侧，调用 llama.cpp 已有接口；没有修改上游推理内核。底层会话和 token 块在 `src/llama.c`，聊天、KV worker、Stream 等可选宿主实现目前位于 `tests/`，由专用构建脚本链接。它们还不是统一安装的跨引擎 SDK。common/Jinja 部分依赖固定上游源码／ABI，不能假定升级版本仍兼容。

## 已实现适配清单

“已验证”指所列固定模型、版本和本机环境下的结果；宿主 API 可调用不代表默认 Agent 已自动使用。

| ID | 适配 | 具体行为与入口 | 当前状态 / 证据 |
| --- | --- | --- | --- |
| A01 | 原生推理后端 | `cxf_llama_open`、session、tokenize、piece、prefill、greedy；公开 C 头不暴露 llama 头文件 | 可选模块已验证；E03–04 |
| A02 | 单份规范 token 历史 | 每个引擎一个 cxf token 块池；session 持句柄和块视图；追加仅复制新后缀 | 核心已验证；E03、E07–09 |
| A03 | 显式变更与回退 | `append` / `replace(keep, suffix)` 加 revision；拒绝过期／跨引擎／复用句柄，失败不发布半次修改 | 核心已验证；E03 |
| A04 | 同引擎前缀分支 | `fork` 共享 token 块，调用 `llama_memory_seq_cp` 共享已计算前缀 KV；分支后缀独立追加 | 核心已验证；E01、E03、E07–09 |
| A05 | 预算预填充与采样状态 | token budget、最小批量、结束 flush；区分 committed/evaluated；必要时只重放最后 token 以恢复该 session 的 logits | 核心已验证；E03、E10–11 |
| A06 | Qwen3 聊天／工具协议 | 上游 Jinja 模板与工具输出解析器；映射到既有 action、权限与工具执行器；有界生成 | 原生提供者／CLI 已验证；E04–06 |
| A07 | 聊天稳定检查点 | 保存 generation-header 前的字节／token 边界及前缀哈希；后续只分词并替换后缀；前缀改变则重建 | 已验证；E04–05；仍完整渲染及校验前缀 |
| A08 | 模板准备缓存 | 缓存已验收模板的解析／工具语法元数据；工具 schema 改变使缓存失效；不缓存第二套对话历史 | 已验证；E06；未知模板快路径不自动启用 |
| A09 | 前端内存与复制缩减 | 提前释放临时对象；借用 transcript visitor 跳过完整请求 JSON；暖态直接 Jinja 值与结果收集；分词缓冲不足才重试 | 已验证；E07–09；部分尺寸无改善或回退 |
| A10 | KV 私有文件保存／恢复 | `cxf_llama_kv_save_file` / `evict` / `restore_file`；快照不附带 token 列表；只恢复同一存活引擎／会话／修订 | 私有边界及宿主接口已验证；E10；无外部导入／崩溃恢复 |
| A11 | 提前恢复的 owner worker | `AgentKvWorker` 单 owner 线程；异步 prepare ticket、poll、cancel、finish；可与宿主装配重叠 | 宿主模块已验证；E10；逐出和提前量由调用者决定 |
| A12 | 流式输入与持续预填充 | `AgentStream` 接收有序 NDJSON，重组任意线缆字节分块；完整语义单元到达后合批预填充 | 宿主API／回放及E28真实进程常驻计时通过；持续产出有收益、突发无稳定收益，尚未接厂商SSE |
| A13 | 完整文件处理与版本收据 | `file_end` 后运行配置的文件处理回调；输入结束前可取收据、发送新版本；旧收据标 stale，最终提示只收当前版本 | 宿主 API 已验证；E11；最终 CLI 回调仅有界预览 |
| A14 | 验收与成果归档 | 独立全文分词／greedy oracle、真实工具链、取消／资源边界、ASan/UBSan、分组性能和负结果 | 当前33份证据；统一报告、CSV、SVG/PNG与发布清单可离线复核 |
| A15 | 本机预填充耗时估算 | 固定 64 条数值窗口、工作量特征拟合、profile 隔离与在线纠正；`include/cxf/cost.h` / `src/cost.c` | 独立模块与 E13 实测通过；不改变推理或自动调度 |
| A16 | Roofline 结构估算与残差层 | GEMM FLOPs／量化字节／GQA，逐组 Roofline；同后端微测与可选三系数校准；`include/cxf/roofline.h` | E14–17速率／算量／形状；E19新增raw残差与等量coverage对照，cap64冻结仍回退；E20新增 `cost_kalman.h` 可选40B残差层，C回放／EWMA对照；shape-online本轮MAE改善约3%，区间失准；复杂成本API未接调度，工具窗另用E23阶段EWMA |
| A17 | 真实工具窗口准备 | `tests/agent_tool_prepare.h/.cpp`：单worker／借用Native，test.run期间late／立即／EWMA定时／父进度ETA；resident／重算／恢复，epoch取消排空；macOS26+用spawn | E21–E28验收；E27正常resident包装无稳定额外收益，已有前缀均复用。E28新输入流水线属独占Stream；E29在本worker新增真实CLI工具输出流，不含构建优化；不改默认，通用冷启动／多消费者未接 |
| A18 | 真实工具输出增量预填充 | 显式Native CLI通道、常驻同session、4KiB有界后缀、BPE复核接纳、取消排空 | E29已验收；持续输出有收益、突发回退，默认off；不含通用Stream/tools整合 |

## E29：真实agentctl工具输出流（2026-10-31）

新增显式`--tool-output-prefill off|on`（需`--llama-model`与`--test-command`、resident KV）；REPL空闲时可用`/tool-output-prefill off|on`切换同一通道。`test_run_exec_output`观察实际保留stdout/stderr前缀；`agent_tool_prepare_output`以latest-only4KiB队列、512新字节合批，单owner异步调用Native工具后缀预填充。规范token和已评估历史KV留在原session；最终正常模板／前缀guard与BPE LCP核对后接纳，只回退本次不匹配尾部。没有快照、主动逐出、第二个推理context或完整历史副本。仍保留原文和完整渲染临时量，不承诺全链路仅一个表示或物理KV缩容。

显式off/on共同采用正文优先、最终状态在尾部的收据，并在入站补缺失LF，使首轮用户消息边界稳定；不指定选项时保持原收据与默认行为。当前只支持固定test.run空参数和已验收Qwen3模板，非通用工具／云SSE；失败准备仅诊断，不重跑真实工具。默认不开启，recompute/restore组合拒绝。

E29经真实CLI REPL／registry／AgentStore／test.run路径：每任务三次实际工具、四次Native准备＋首greedy，动作选择固定。32／56词持续产出的完整任务逐对节省95.254／183.960ms，均7/7更快；突发输出反慢43.004／20.590ms（0/7／2/7更快）。额外预填充执行46.853–169.079ms／三轮任务，持续产出工具墙钟还增加21.597／97.364ms；不能只展示等待下降。515记录包含8预热＋56评价任务、192工具调用、256全文token oracle；13项独立正确性／fresh-greedy、16个CLI ASan任务、Native14K／原Stream／默认回归通过。数据和负结果见[成果报告](benchmarks/README.zh-CN.md)，规范见[D-PREP§25](design/prewarm-v1.md)。

## “上下文一份”目前做到哪里

| 表示 | 当前所有权／处理方式 | 仍保留的开销 |
| --- | --- | --- |
| 原始任务／工具事件 | 应用 transcript 或 Stream 的有界源事件存储 | 仍需要可重渲染、可审计的原文 |
| 规范 token ID | 每个引擎一个 cxf 块池；共享分支借用同一前缀 | 部分裁剪块尾部可暂留少量 ID；不是任意全文副本去重 |
| KV | llama.cpp 管理的同一 context；同池序列前缀可共享 | 预分配物理 KV buffer 大小未变；原文／ID／KV 仍是不同表示 |
| 聊天转换临时对象 | 借用 visitor、短生命周期对象、已验收模板快路径 | 完整模板输出、前缀哈希、部分上游对象复制仍存在 |
| KV 快照 | 私有临时文件，token_count=0 | 文件间可能重复共享前缀；保存与搬运本身有成本 |

底层 token API 已由调用者明确给出 `keep`，不走 llama-server 的完整输入前缀匹配。聊天桥为了验证渲染语义仍保留 O(n) 的完整渲染和前缀哈希，因此目前省掉了重复全文分词及引擎侧推测边界，并未消除所有线性前端工作。

## 工具闭环的接入程度

原生提供者沿用已有文件工具和 `test.run`：读文件 → 获得真实失败测试 → 写修正 → 获得通过测试 → 回读。脚本指定动作的执行链已经验证；真实 0.6B 单文件读取通过，代码修复探测未通过。工具链正确性与模型自主决策能力分别记录。

KV worker 与 Stream 给宿主提供提前行动的接口。宿主可以在装配上下文时提交恢复提示，也可以在接收完整语义单元时预填充／处理完整文件。E21新增显式原生CLI的test.run包装：工具执行期间按late／立即／EWMA定时准备，支持resident／重算／私有文件恢复。E23另有父进度ETA（--tool-prepare progress），默认timed不变；macOS26+进程启动改用posix_spawn。E24显式--tool-snapshot-release early可将已恢复快照的删除提前，默认return；短／长任务相对原progress逐对中位仍慢313.434／4.653ms，不升默认。尚未实现多工具／子Agent的通用计划、会话切换、容量或冷启动策略。

## 尚未完成的适配

| 项目 | 当前缺口 | 后续验收需要回答的问题 |
| --- | --- | --- |
| 通用 Agent 自动调度 | E21已接可选Native串行test.run；KV/Stream、HTTP及多消费者尚未统一编排 | 同一任务能否自动发提示、处理修订／取消、回收资源；保留默认行为与正确性 |
| 云端真实流接入 | 只有中立 NDJSON 回放；未接真实 SSE／tool-argument 增量 | 何时形成不可变单元；未闭合 JSON、Unicode、改写和断流如何处理 |
| 上下文压缩／摘要交接 | 可显式 replace／fork；尚无自动压缩和 KV 迁移策略 | 摘要改变前缀后怎样正确重建；何时值得预取／保存 |
| 事件级增量模板 | 每轮仍完整渲染与哈希 | token／工具语义保持一致时，能否进一步降低长历史的线性成本 |
| 原生 Windows/CUDA | 本机 macOS/Metal 已验收，第二台机器待运行 | 文件、进程、动态库、工具链 ABI、CUDA 同步和搬运收益是否成立 |
| 其他模型／模板／引擎 | 已验收 Qwen3 固定模板与 llama.cpp 固定版本 | 每种模板的稳定边界与工具协议；不同模型的等价性和资源开销 |
| 物理 KV 缩容／分页 | 当前释放逻辑单元供复用，物理预分配缓冲不缩小 | 是否需要引擎侧新能力；冷存储、PCIe 与共享前缀持久化成本 |
| 提前意图与预热时机 | E21–E26工具窗口用EWMA／可选父进度修正及提前释放；未接通用system/tools意图、多消费者deadline或异步冷启动 | 稳定前缀正确性；晚到、过早占位、作废计算与争用成本能否同时降低 |
| 稳定性和能力规模 | 暖态、单机、少量样本；0.6B 仅作载体 | 冷 SSD、长任务、多模型争用、尾延迟与较大模型任务结果 |

接下来的工程顺序建议：E29已接原生test.run真实输出，下一步扩展来源／策略前继续核对时序、最终模板和取消边界；Windows/CUDA 可在第二台机器上独立验收。新的调度必须同时报告保存成本、实际重叠、总耗时和无收益场景。

<a id="后续设计提前意图与按需预热未实现"></a>

## 后续设计：提前意图与按需预热（部分实现）

按用户调整，已先独立实现 [D-COST 耗时估算](design/cost-estimator-v1.md)：63 条标定、84 条评价；平均绝对误差从固定吞吐 68.59 ms 降至冻结 15.99 ms、在线 10.44 ms。E14原始负结果保留；E15已排查到孤立图墙钟速率／算子错配，补连续图差分、实际FA与最后FFN算量。E15旧式raw／修正raw／校准的MAE为240.283／14.220／9.133ms，同轮原frozen／online为10.117／6.434ms。E16／E17补了batch上限与context拆分、公平online、19/20边界和时间插值；E17形状online MAE为cap512的2.793ms、cap128的1.926ms，同轮原online为3.753／3.335ms，冻结形状校准仍有回退。E19再分开表覆盖／样本覆盖／目标与basis，新增3参数残差API；新cap256 residual/diverse MAE3.452ms，cap64为2.645ms仍差于raw2.183ms；不默认替换。E13–E20仅比较预测；E21新增工具窗口简单EWMA，复杂成本模型仍独立，完整P0–P4仍未整体实现。

详细方案统一维护于 [D-PREP v1](design/prewarm-v1.md)：版本化环境通知、不可变源借用、
稳定前缀候选与原子交接、按预计提交派发、容量／过期、异步冷启动和 P0–P4 验收。
正文默认等提交，输入开始只作软信号；前缀就绪和完整请求就绪分开计量。

当前Stream仍同步open、tools为空；Native已有独立／借用两模式；E21借用同一worker engine，worker仍为FIFO。
这些差异在 [缺口审计](design/audit-20261030.md) 中逐项标明，E21仅补齐借用Native与串行工具窗口子集；其余仍不能计入已有实验成绩。
所有当前／待实现契约的维护位置见 [设计入口](design/README.md)。

## 文件与文档入口

| 内容 | 当前位置 |
| --- | --- |
| 核心 C API / 实现 | `include/cxf/llama.h`、`src/llama.c`、`src/llama_internal.h` |
| 原生聊天／消息桥 | `tests/agent_native.h/.cpp`、`tests/agent_native_messages.h/.cpp` |
| KV owner worker | `tests/agent_kv_worker.h/.cpp` |
| 真实工具窗口 | `tests/agent_tool_prepare.h/.cpp`、`tools/bench_tool_prepare.py`、`tools/test_tool_prepare_cli.py` |
| Stream / 回放入口 | `tests/agent_stream.h/.cpp`、`tools/test_stream_replay.py`、`docs/examples/local-stream.ndjson` |
| 可选构建 / 验收 | `tools/build_agent_native.py`、`tools/test_llama_context.py`、`Makefile` 中的可选测试目标 |
| 设计契约 | `docs/llama-context-v1.md`、`docs/llama-chat-v1.md`、`docs/context-memory-audit.md`、`docs/basic-agent.md` |
| 数据与后续更新 | [成果报告](benchmarks/README.zh-CN.md)、[方法](benchmarks/METHODOLOGY.md)、[维护规则](benchmarks/MAINTENANCE.md)、[变更记录](benchmarks/CHANGELOG.md) |

最近更新已新增A15–A17和E13–E28；先前文档／设计整理没有冒充运行时交付。E01–E12/L01继续对应原实测版本，未覆盖旧证据。

E24完整任务归因：旧长任务中位退化15.058ms对应同一rep的工具+8.354、工具前+8.207（保存为主）、工具后−3.517ms，其余为真实修正及记账。新512/2304词与乘法修复／rotate-xor任务，659新记录、492调用的12fresh参考；直接回调最大6.458μs。提前drop使工具后暴露清理均值2.308→.648／4.004→3.346ms，却未稳定改善完整任务，负结果与间接争用未完全归因边界保留。详见[D-PREP §19](design/prewarm-v1.md#19-e24-当前结果与保留边界2026-10-31)及[E24报告](benchmarks/README.zh-CN.md#e24--完整任务归因与提前清理)。

E25/E26快照用途与归因：默认Native工具窗resident不save／evict／restore，文件只用于显式容量策略；当前snapshot仅同一live engine/session/revision，非冷重启，逻辑逐出不缩小预分配物理KV。E25用retain fd区分unlink和最后close，313ms系统性退化未复现，提前删除仍有负对。E26新程序首次运行的spawn返回到main逐条中位277.827ms，立即rerun的pre-main仅1.788ms；增量命令避免无变化第三轮重编译，任务逐对少327.722ms、7/7更快，测试仍实际执行，不自动改用户命令。详见[D-PREP §22](design/prewarm-v1.md#22-e25e26-最终结论与使用范围2026-10-31)和[E25/E26报告](benchmarks/README.zh-CN.md#e25--快照删除与资源隔离)。

E27/E28常驻结果：本轮不调用save/evict/restore，任务内保留KV，无.kv文件，生产API／默认未改。六轮真实配置修复都只算新增397token，resident包装相对直接工具的短／长任务逐对节省−14.293／+5.014ms，仅2/7／4/7更快，无稳定额外收益。真实进程持续输出完整语义单元时，合批／急切完整任务逐对节省136–234ms，各7/7更快；额外小批次工作、producer变慢及正常close已计费。突发输入略慢，负例保留。不是厂商SSE或Agent默认自动流式接线，与E26构建命令优化分开。见[D-PREP §24](design/prewarm-v1.md#24-e27e28-常驻结果与当前选择2026-10-31)及[E27/E28报告](benchmarks/README.zh-CN.md#e27--正常常驻多轮工具流程)。

## E30当前策略变更

显式输出on通道增加固定10ms首次观察窗，并在工具结束后停止消费积压队列；最终正常prepare负责剩余正文。保持同一常驻session、原收据和512字节阈值。新策略结果以E30为准，E29仅描述先前策略。分阶段观测显示E29突发额外prefill明显大于前端和非join包装；尚未用仅分词／仅线程消融建立精确因果比例。验收与新负载结果见统一报告，完整契约维护于D-PREP§26。

E30新任务实测（逐对off减on，ms）：

|词/段|循环/段|任务节省中位[min,max]|更快/7|额外prefill|
|---|---|---|---|---|
|40|0|-9.710 [-54.902,15.563]|2|15.157|
|40|30000000|188.140 [36.308,222.913]|7|89.427|
|48|0|11.535 [-22.266,28.884]|5|0.387|
|48|30000000|282.308 [243.066,293.666]|7|32.678|

13项ASan、16任务真实CLI验收通过；515正式记录、负对和源码ZIP保留。旧30证据与上一发布ZIP逐字节一致。突发组工具墙钟波动会贡献任务差异，不能将正中位全归给策略；同负载旧on及仅分词／仅线程消融尚未测。新数据支持继续保留显式策略，不保证所有短任务更快。

## E31/E32 historical results (2026-10-31)

已补关闭、E29旧策略、E30计时策略、仅线程和仅分词的同负载对照，并用新任务验证增长策略。增长策略避免了42次突发调用的无用推测，但对计时策略仍有负结果，保持显式可选；下表和统一报告保留完整范围。当前不能宣称已稳定降低所有任务的尾延迟。

Matched off/old/on/thread/token controls completed: E31 1283 records. Frozen output-growth gate tested on new tasks: E32 771 records. Forty-word burst old versus token costs74.059ms more task time and70.183ms more prefill.48-word controls do not reproduce the same ordering; all negatives retained. Token-only frontend medians2.027/2.707ms; whole-task noise is larger, so negative token-control task differences are not free tokenization.

|Words|Iterations|Baseline|Candidate|Task saving median [min,max] ms|Faster /7|
|---|---|---|---|---|---|
|36|0|off|on|3.065 [-23.854,10.703]|4|
|36|0|off|progress|1.538 [-24.572,40.460]|5|
|36|0|on|progress|7.859 [-35.276,64.314]|4|
|36|25000000|off|on|111.044 [97.078,169.465]|7|
|36|25000000|off|progress|91.036 [37.602,185.376]|7|
|36|25000000|on|progress|-32.246 [-78.429,18.784]|2|
|52|0|off|on|5.539 [-11.603,36.464]|5|
|52|0|off|progress|5.337 [-30.462,15.519]|4|
|52|0|on|progress|-13.203 [-28.601,6.676]|3|
|52|25000000|off|on|173.037 [86.070,324.526]|7|
|52|25000000|off|progress|210.939 [140.327,298.986]|7|
|52|25000000|on|progress|2.832 [-31.805,124.869]|4|

Progress performs zero speculative updates/evaluations across42 evaluated burst calls. It is not universally better than timer:36-word paced tasks regress32.246ms (2/7 faster),52-word burst regresses13.203ms. Worst burst versus off still regresses30.462ms:23.740ms extra tool wall,5.691ms post-tool, zero streaming prefill/tokenization,0.391ms wrapper and0.058ms join. No OS scheduler/child-CPU trace distinguishes external variation from indirect contention. Keep progress optional; do not replace E30 default or claim stable tail reduction.

Idle Native REPL: `/tool-output-policy progress`, then `/tool-output-prefill on`; old/on retain controls, thread/token are diagnostics. Resident KV, identical receipts/canonical/greedy, once-only tools. ASan13 unit cases each and40/24 real CLI tasks pass; final default C/HTTP/CLI regression passes. Native14K/Stream regressions remain historical E29 runs. Previous31 evidence files byte-identical; now33 evidence/13233 raw records/21 figures. Source archives verified; no Git push.
