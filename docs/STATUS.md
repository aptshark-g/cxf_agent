# 项目状态（一页纸）

同模型跨节点 KV 接续已有显式宿主入口。Windows 可常驻一个已导入前缀，供多个独立后缀顺序复用。自动调度仍待实现。[运行方式与双机验收](design/kv-worker-v1.md#宿主运行方式)

E125 对齐了双路中档 2360 次单 token 同步，GPU 命令执行覆盖占同步总时长的 99.2%。[逐笔结论与限制](benchmarks/METHODOLOGY.md#e125)

E124 将双路中档历史 p95 回退定位在同笔首 token 后的 237 ms 增量；原始样本流式先出首 token。独立锁和设备计时见[逐笔复盘](benchmarks/METHODOLOGY.md#e124)。

E123 保持 256 字节门槛，372-token 解释的全流式组比仅预填已有材料逐笔节省中位数 294 ms（单路）和 314 ms（双路）。双路 147-token 档的整任务 p95 增加 135 ms。[三组分档对照](benchmarks/METHODOLOGY.md#e123)

E122 沿用 E121 的库存题，单／双会话各 20 对都更快，整任务 p95 分别缩短 298／744 ms。终帧前完成的 448 个 Mac token 全来自已有材料。[复测与口径](benchmarks/METHODOLOGY.md#e122)

E121 真实端云三段跑通。Windows Bonsai 27B 在完整库存日志中准确说明了相等边界回归；其独立诊断流回 Mac 时，Mac 在 Windows 终帧前完成 448 个提示 token 的预填充。[双机实测](benchmarks/METHODOLOGY.md#e121)

E120 在原两套策略上各执行 576 项检查。完整日志流式审查在回执前完成 320–384 个 token 的预填充，单／双路整任务 p95 分别缩短约 0.29／0.44 秒。按宿主状态提问并附补丁后，1.7B 能报告库存失败的输入、期望与实得，但带完整日志时仍解释错旧比较符；双路整任务 p95 从 5.071 降至 4.578 秒。[结果与复跑](benchmarks/METHODOLOGY.md#e120)

E119 跑通两笔真实 Flash 规划和 Mac 沙箱测试。双路回放把正确吞吐从约 21 提至 38 笔/分钟；本机 1.7B 对失败回执误报通过，两道题只答对一道。[方法与逐笔结果](benchmarks/METHODOLOGY.md#e119)

当前 Agent 工具按部署挂载。参数与回执见[工具手册](tools-manual.md)，普通工作区和 Windows 文件／Mac 分析窗口分别列出。

E118 Windows Bonsai → Mac 审查的四档实际输出为 125、288、582、1002 token。整任务 p95 分别缩短 0.377、0.493、1.140、1.836 秒。79 对完成样本的全部审查 token 一致，另有一次休眠期间中断，按原 ID 查账后保留 unknown。[分档图与复跑](benchmarks/METHODOLOGY.md#e118)

E117 实测 Windows Bonsai 27B 生成期间，Mac 审查器提前复用 64/153 个提示 token，20 对输出一致。整任务 p95 从 4.293 秒降至 3.765 秒。[双机复测](benchmarks/METHODOLOGY.md#e117)

E116 两条长草稿争用共享 KV 时按缺口回收尾部。Mac 实测保留 653 个 token，吞吐从 0.978 升至 1.069 笔/秒，整任务 p95 从 2089 降至 1888 ms，Native 峰值约 376 MiB。最终 token 与断流隔离通过。[对照与复跑](benchmarks/METHODOLOGY.md#e116)

E115 复核确认双槽多分配 224 MiB Metal KV，Metal 计算缓冲相同。双槽共享总预算后，三档 Native 峰值减少 223.7–224.4 MiB，吞吐变化均在 0.5% 以内。120 笔 token、断流隔离与超预算复算均通过。[分项与复跑](benchmarks/METHODOLOGY.md#e115)

E114 Mac 常驻审查支持双槽共享一份模型。一笔已预填充后断流，另一笔的最终 token 与串行相同。三档吞吐为串行的 1.90–1.96 倍，Native 峰值物理占用多约 224–226 MiB，954 token 档单笔 p95 增加 19 ms。[对照与复跑](benchmarks/METHODOLOGY.md#e114)

E113 普通 agentctl 和持钥网关可用 `--review-resident` 让 Mac 审查模型常驻。断流只丢当笔 KV；连续 60 笔只加载一次，三档最终 token 全部吻合。整任务 p95 分别节省 274、243、299 ms。[使用、验收与逐笔数据](benchmarks/METHODOLOGY.md#e113)

E112 复核原报 322 ms 的 954-token 样本。E111 跨进程时钟偏移约 266 ms，原机日志估算实际间隔约 56 ms。同一正文、同样剩余 92 token 的常驻诊断为 58.2 ms，其中显式同步 49.3 ms。关探针时长档整任务 p95 从重启 4409 降至常驻 4128 ms，三档最终 token 一致。[归因与复跑](benchmarks/METHODOLOGY.md#e112)

E111 用真实 DeepSeek Flash 在线生成，Mac 同时审查。126、432、954 个实际输出 token 三档各完成 19 对；最长档首 token p95 从 4354 降至 4082 ms，整任务从 4550 降至 4287 ms。三笔未确认请求保留 unknown。[长度曲线与复跑](benchmarks/METHODOLOGY.md#e111)

E110 在普通 agentctl 上验收了持钥网关 SSE 与 Mac 稳定前缀审查。20 对 E78 回放中，每次复用 128/161 个提示 token，最终 32 个 token 一致。源端结束至首 token 的 p95 从 93.7 降至 24.4 ms，含启动的整任务 p95 从 3061.4 降至 2995.9 ms。[运行方法](inference-gateway.md#流式本地审查) · [逐笔实测](benchmarks/METHODOLOGY.md#e110)

E109 复盘两份固定仓库交接材料。原提示和加一句核算要求时，Windows Bonsai 27B 均答对 2/2，Mac 1.7B 均为 0/2。[八份实际答复与判读](benchmarks/data/warehouse-review-answers.md)

E108 已将 Windows Bonsai 的实时正文接入 TUI。Mac 可边收边预填充、按源操作回放，并按版本复盘。20 对任务的整任务 p95 为实时 4.006 秒、收齐 4.559 秒。延长输出仍未答对仓库数量题。[用法](tui.md#windows-实时生成与-mac-审查) · [实测](benchmarks/METHODOLOGY.md#e108)

E107 在真实 Windows → Mac 局域网上将正文与续租／查账分到两条常驻 mTLS 连接。20 对同源回放，稳定前缀组整任务 p95 从 6.068 秒降至 4.708 秒。双端逐版可复盘，断线只查原 ID。当前入口为独立验收程序。[数据与复跑](benchmarks/METHODOLOGY.md#e107)

Windows 检查点支持可选的常驻反向 mTLS 连接。E106 真实双机上，逐笔启动、隧道常驻、直连常驻的整任务 p95 分别为 7.156、6.613、6.824 秒。热连接只迁移了检查点同步；文件、推理与恢复查账沿用原路。[E106 分段、负载与故障](benchmarks/METHODOLOGY.md#e106) · [配置](tui.md#常驻-windows-检查点连接)

Windows 可按原汇总 ID 启用心跳和租约。真实局域网短断线后原主成功续租，到期后两个备用进程中一个取得世代 2。Mac 重启查回原答复，文件读取、本地分析和最终汇总各一次。[接管契约](design/distributed-control-v1.md#单笔汇总的心跳与租约) · [故障证据](validation/bonsai-summary-lease-20261128.json) · [E104 正常路径](benchmarks/METHODOLOGY.md#e104)。开启备用时可选择仅复用检查点 SSH，本轮整任务 p95 从 7.404 秒降至 6.976 秒。[E105 双机计时](benchmarks/README.zh-CN.md#e105--检查点连接与回执)

Windows Bonsai 可读取文件并交给 Mac 分析。重启原窗口时，Mac 已确认的答复可离线恢复；仅 Windows 已确认时，重连后自动按原 ID 查回。断网时等待重连。Windows 明确回过 `unknown` 后，Mac 记住这次查询，再次启动仅提示手动复核。原 worker 后来提交时，手动按原汇总 ID 可取回原答复，下次离线启动历史一条。[窗口用法](tui.md#跨节点工具窗口) · [延迟提交双机验收](validation/bonsai-windows-late-commit-20261128.json) · [双端未知的持久记录](validation/bonsai-persist-peer-unknown-20261128.json) · [Windows 已确认](validation/bonsai-mac-auto-reconnect-summary-20261128.json) · [Mac 已确认](validation/bonsai-mac-auto-offline-display-20261128.json)

Mac 上的交付文件 worker 已验证回执丢失后的恢复。控制器重启后可按 ID 或文件路径查同一笔创建，文件发布后、最终记账前中断则保留未知。[Mac 故障验收](validation/worker-operation-receipts-20261128.json) · [Mac 与 Windows WSL2 双向交付实测](validation/worker-operation-lan-20261128.json)

Mac 宿主支持跨进程查询逐文件回执。MPI 重建目录按获准清单清理 21,677 个文件，释放 292.09 MiB，剩余 626.29 MiB 继续受原保留登记保护。旧树的 2,369 份真实依赖表仍供增量编译。[本次清理与复核](validation/mpi-priority-cleanup-20261128.json) · [占位文件清理与原始盘点](validation/mpi-placeholder-cleanup-20261128.json) · [首次清理](validation/file-manifest-cleanup-20261128.json) · [用法](tools-manual.md#宿主操作查文件归属)

Windows Bonsai 2 27B 用默认 cxf 工具窗口严格完成 8/13 个合成任务。附加停止检索提示后，两份歧义工单均走通澄清与更新，换编号和排列的新账本仍触及轮数上限。[逐项结果与方案评审](research/bonsai-agent-tasks-20261127.md)

Windows Bonsai 2 27B 与 Flash 完成了两条端云方案讨论。新图纸委托中，27B 和 Flash 在经手人指明后都只更新西棚，UI-TARS 7B 仍无法确定归属。[角色对调与逐轮回执](research/session-affinity-hybrid-20261127.md)

DeepSeek Flash 双向揭全讨论得到了窗口外查候选、待定恢复及覆盖前澄清的候选准则。[每轮视图、修订和分歧](research/session-affinity-two-way-20261127.md)

DeepSeek Flash 双人讨论已核对首轮视图、反例来源与修订记录，形成无会话 ID 时挂起、回问和合并待办的候选规则。[两组方案与完整实录](research/session-affinity-design-20261127.md)

E103 在十份匿名会话输入上测试 DeepSeek Flash 两人协作；全共享和首轮遮蔽的最终归属分别答对 7、5 题。两组修订后的开放预测各命中 15/30 个预留事实，未得到两份盲评共同确认的持续遮蔽独有命中。[结果与适用范围](benchmarks/README.zh-CN.md#e103--匿名会话续接与开放预测)

E102 云端共享证据实验已完成。DeepSeek Flash 在八道合成题上，单人全证据通过 7 题、双人全证据通过 8 题、双人先遮后共享通过 5 题。两份遮蔽组定稿被截断。[逐题结果与边界](benchmarks/README.zh-CN.md#e102--云端多-agent-共享与遮蔽证据)

Windows 的 win-27b 已用正常启动脚本验证 host KV 为 0、主机检查点为 0 槽。Bonsai 27B 在四个约 4K token 的会话间切换，三档首 token p95 为 3.223、3.256、3.261 秒（0/4/8 槽），每档 40 次切回。验证后已卸载。Mac xLAM 和 Windows Bonsai 均完成了跨轮改文件、跑测试。Windows 在两条指令之间切窗后，仍只写入一次、测试一次。[E101 长会话切换对照](benchmarks/README.zh-CN.md#e101--bonsai-长会话切换) · [E98 跨轮实测](benchmarks/README.zh-CN.md#e98--bonsai-27b-跨轮改文件与测试) · [同窗工具用法](tui.md#同一窗口的跨轮工具任务)

Mac 上的 xLAM 1B 使用 DeepSeek Flash 示范后提炼的短技能，四题都写对文件并只答正确值，其中两题实际回读，严格通过从 0/4 升到 2/4。两组均挂载 E96 的 11 个组合工具。[E97 技能对照](benchmarks/README.zh-CN.md#e97--从-deepseek-flash-示范中学习一个工作流) · [E96 完整工具验收](benchmarks/README.zh-CN.md#e96--完整-cxf-工具与部署提示)

Mac 上给 xLAM 原生说明追加一句路径用法，四题成功读取仍为 0/4，等目录回执再读由 4/4 降至 2/4。[E93 逐题对照](benchmarks/README.zh-CN.md#e93--xlam-的一句路径用法)

Mac 已验证 Pi 0.85.1 默认工具直连本地 xLAM。在四道目录题中，两题首轮遇到流内解析错误，另两题读错文件，四题均无最终正文。[E91 逐轮对照](benchmarks/README.zh-CN.md#e91--pi-与-cxf-使用同一-xlam) E92 在四个失败轮次逐字节核对了原始输出，流式／非流式均拒绝未声明的 ls 调用和空数组。[解析诊断](benchmarks/README.zh-CN.md#e92--pi-失败轮的-xlam-原始输出)

2026-11-26 Mac TUI 已接入 xLAM 的本机 llama-server。E88 各 12 个工具任务，xLAM 实际派发 4 个、整题通过 4 个，Qwen Tool 派发 8 个、通过 1 个。两者的严格目录题均为 0/4。E89 改系统提示后，两者在给步骤的两题里均等到了目录回执，因读取路径缺少父目录，严格通过仍各为 0/4。[E89 对照](benchmarks/README.zh-CN.md#e89--目录任务系统提示对照)[展示与内存](benchmarks/README.zh-CN.md#e88--mac-上的-xlam-1b-与-qwen-tool) E90 的 xLAM 原生说明基线在四题均能等到目录回执；两款模型四种提示的严格通过数均为零。[提示形式对照](benchmarks/README.zh-CN.md#e90--原生工具说明与四种提示写法)

2026-11-26 Mac TUI 日常保留 Qwen3-1.7B Tool，原版对照已归档。E87 的 12 个工具任务中两者各有 8 个实际派发，整题分别通过 2 个和 1 个，均未等到目录回执后再读取正确路径。[E87 实测](benchmarks/README.zh-CN.md#e87--原版与-tool-版-qwen3-17b)

2026-11-26 Mac TUI 已接入 `tool-1.7b`。E86 重测 1.7B Tool 和 0.6B 的 Q3_K_M；只给目录查找目标时两款均为 0/2。1.7B 的单进程最大 RSS 为 1549.0 MB。[逐步回执与峰值](benchmarks/README.zh-CN.md#e86--qwen3-tool-自主查找文件)

2026-11-26 Mac 上的 0.6B Q3_K_M 可用作显式 `fs.read` 端到端冒烟。隐式选择、列后读取、跟随文件线索和读后创建共八次均未通过。短任务峰值与实际回答见 [E85](benchmarks/README.zh-CN.md#e85--qwen3-06b-工具调用)。

2026-11-26 Mac Metal 默认模式下，Qwen3-0.6B 的输入和输出共享权重地址，已在全部 310 个张量上验证文件映射。Windows 独显仍以 E83 的进程与设备计数为依据。[E84 实测](benchmarks/README.zh-CN.md#e84--mac-metal-权重是否重复驻留)

2026-11-26 Mac TUI 已接入 Windows 正在运行的 Bonsai 2 27B。27B、Windows 7B 和 Mac 本地三窗切回后均能续答。三窗就绪时，27B 进程工作集为 0.20 GiB，专用显存为 8.22 GiB。两个 Windows 模型服务在切换前后均复用原进程。[三窗验收与计量边界](validation/tui-attached-windows-20261126.json)

2026-11-25 Windows 7B 文本推理已通过 Mac TUI 启动与重开。UI-TARS 7B Q8_0 在相同 GPU 层数下，关闭文件映射后首答时的进程工作集由 7.43 降到 3.98 GiB。[E83 内存对照](benchmarks/README.zh-CN.md#e83--windows-7b-模型内存)

2026-11-25 窗口支持逐条和原始 JSON 编辑、预览、快照恢复。六组改稿在 Mac Metal 和 Windows 主机的 WSL2 CPU 上均与各自冷算逐 token 一致，Mac 可经局域网收到 WSL2 Native 的前缀回执。Windows 原生 CUDA 服务另通过六组输出 ID 对照。[上下文使用说明](tui.md#编辑对话上下文)、[Mac 验收](validation/tui-json-prefix-20261125.json)、[Windows 局域网验收](validation/windows-lan-editable-prefix-20261125.json)

2026-11-25 Mac 已验收从 Finder 双击到真实模型首答。启动器记住后端，支持提前加载、本地与网关切换、独立回看及 Native 构建缓存。Qwen3-0.6B 在默认工具窗口仍会对完整的列数请求回答 `None`。[双击使用](tui.md#双击启动与后端窗口)及[模型复核](validation/tui-native-replies-20261125.json)

2026-11-25 单机 TUI 已支持 `/runtime start MODEL_ID`、`stop NAME` 和 `attach NAME`。用户按名称启动 llama-server，健康检查通过后显式切换；own 进程可停止并在退出时回收，attach 外部服务不被误停。真实 b10938 启动、模型调用、切回、停止及退出回收通过；独立 HTTP 服务不冒称直接 KV。[服务托管](tui.md#按名称托管本地服务已实现)。

2026-11-25 用户可在 TUI 内用 `/models`、`/engines` 查看本地模型与推理后端，再以 `/runtime use MODEL_ID` 加载 Native，无需手填地址。真实 b10938 按名加载通过；分布式节点发现仍待 `/nodes`。[发现与选择](tui.md#本地模型与引擎发现已实现)。

2026-11-25 E82 在 E81 的 Mac 同机流水线上只调整 B 的 CPU 线程数。关探针的整任务 p95，2 和 4 线程各赢三个场景。跨六个场景取最差值，2 线程最低，为 10.48 秒，且五个场景的单步 decode 峰值最低。468 次任务的提示和输出均匹配 E81。[六场景结果与逐 token 图](benchmarks/README.zh-CN.md#e82--审查端-cpu-线程数)

2026-11-25 `./cxf.sh native` 已可一键构建并进入进程内 llama.cpp TUI。连续启动和原生参数透传通过真实模型验收；独立引擎服务另由 `/runtime start/stop/attach` 管理。[使用](tui.md#生命周期与任务语义)。

2026-11-25 单机 TUI 已能列出并切换命名 HTTP／Native runtime。候选 Native 先打开成功再交换，失败保留旧引擎；切走 Native 会关闭旧实例，不声称 KV 迁移。完整默认回归与真实 b10938 Native CLI 通过。`restart`、持久会话和分布式控制待实现。[使用与配置](tui.md#已实现的命名配置与切换)。

2026-11-25 Mac 同机 A→B 已有可复跑的原生流水线。E80 分开呈现上游生成、下游交接及首 token 后的耗时。当前核查本机调度和算子，局域网双机、四机及多轮并发待验。[分段实测](benchmarks/README.zh-CN.md#e80--同机双推理进程流水线)、[接入范围](adaptation-status.md#接入方式与验证范围)及[本轮功能核查](validation/pipeline-compute-audit-20261125.json)。

独立入口已在一次真实 DeepSeek Flash SSE 请求期间驱动 Mac 的 C 审查进程。E79 用该次时序回放、匀速和突发源评估自适应预填充。E110 将稳定前缀预填充接入[普通 agentctl 与持钥网关](inference-gateway.md#流式本地审查)。工具轮仍在终帧后整批校验，截断流零派发。[配对实测](benchmarks/METHODOLOGY.md#e110)。[契约与复跑](design/hybrid-v1.md#云端正文流与本地审查)、[功能验收](validation/adaptive-sse-review-20261125.json)及[长度图](benchmarks/figures/adaptive-sse-review.png)。

2026-11-25 Mac C 草稿完成本机 CPU／Metal 性能对照和分阶段验收。已知编辑边界时先算稳定块，停顿或回车补齐。跨后端输出差异与单后端复用正确性分别记录。[E77](evidence/native-draft-edits-20261125.json)及[分阶段验收](validation/native-draft-prefill-stages-20261125.json)。

2026-11-24 Mac `agentctl` 经局域网 SSH 调用 Windows 已有的 CUDA llama-server，Nemotron 4B 返回正确的合成短文本答案。[真实模型验收](validation/mac-windows-llama-20261124.json)。

2026-11-24 Mac 网关与 Windows WSL2 通过局域网 TCP+mTLS 验收。Mac 确认对端 LAN 地址，模拟上游仅收到一条授权请求。跨地点继续可用 Tailnet。[局域网验收](validation/mac-windows-lan-mtls-20261124.json)。

2026-11-24 Windows 10 上的 WSL2 通过一键启动和网关回归。WSL2 独立加入 Tailnet 后直接通过 mTLS 连 Linux 模拟网关，旧的 SSH 转发已关闭。Windows 无供应商 key，未授权证书未触达上游。[部署](inference-gateway.md#windows-的-wsl2-控制器)及[直连验收](validation/wsl2-tailnet-direct-20261124.json)。

2026-11-24 持钥推理网关通过 Mac／Linux 双机 mTLS 验收和真实 DeepSeek Flash 冒烟。Mac 可用 `./cxf.sh gateway --demo` 一键启动本地模拟并在退出时清理。[部署](inference-gateway.md)及[双机验收](validation/inference-gateway-20261124.json)。

2026-11-24 Mac 到托管 Linux 的 Tailscale 双机 mTLS 读取和模拟换址查账通过。换址后按原操作 ID 找回回执，Linux 见证一次执行。E73 冷备用组复用连接后端到端中位数从 4.03 秒降至 2.45 秒，发现丢回执后的恢复约 2 秒。公网直连和真实 DNS 传播待验收。[双机验收](validation/linux-worker-tailnet-20261124.json)及[复跑指南](linux-worker.md#tailscale-双机复跑)。

2026-11-24 Linux 只读 worker 已接入 Agent。控制器保有推理与 KV，Linux 端执行 `fs.read` 并持久化操作回执。macOS 到本机 Linux 容器通过证书、文件权限、断线、重启验收和真实模型续轮。E72 回环读取 p95 为逐次握手 7.75 ms、复用 6.00 ms。[功能验收](validation/linux-worker-rpc-20261124.json)及[E72](evidence/linux-worker-tls-20261124.json)。

2026-11-24 同机 ULFM 单 worker 掉线验收通过。确认回执可续用，未知工具暂停；丢失推理 KV 时从两份会话历史重建并逐 token 核对。[验收记录](validation/mpi-ulfm-20261124.json)。

2026-11-24 E71 单机三 rank 已跑通。可选 `agentctl-mpi` 由控制器接续会话和工具回执，Native rank 持有 KV，工具 rank 只执行 `fs.read`。2 GiB RSS 与 2 秒 p95 门槛下，最大合格批次 2／4／12（冷／复用／共享）。[契约](design/distributed-control-v1.md)及[完整测量](benchmarks/data/mpi-local-capacity.csv)。

2026-11-19 Linux `test.run` 内核后端已接入。arm64 Linux VM 通过 C/C++ 构建、默认禁网、失败关闭、完整进程树回收及 CPU、内存、进程数和临时盘限额验收。macOS Seatbelt 回归通过。[工具手册](tools-manual.md#安全边界)及[本轮验收](validation/linux-test-sandbox-20261119.json)。

HTTP／Native 按实际公开清单整批校验，内部步进由宿主保留。[调用范围验收](validation/public-tool-dispatch-20261119.json)。

WSL2、原生 Windows、gVisor、MPI 双机和控制器接管处于规划阶段。[隔离后端](design/test-sandbox-portability.md)及[分布式控制](design/distributed-control-v1.md)。

工具清单及文档检查使用 `make test-docs`。更新和核查日期单独记录，读取时距上次核查超过 10 天提醒。[维护协议](benchmarks/MAINTENANCE.md)。

2026-11-16 工具名称兼容：HTTP 清单／历史使用可移植别名，旧调用名仍兼容，Native 清单不变。普通／SAN各84断言、各12真实CLI、14,357-token Native及完整默认回归通过。按需发现／加载仅契约，仍待实施。见 [D-NAME](design/tool-names-v1.md)；功能验收单列 `docs/validation/tool-names-20261116.json`，不增加性能实验、主记录或图表，71份旧evidence原字节保留。本轮未提交／推送。

E70（2026-11-13）：继续拆main前45.989ms。132正式诊断＋42冷控制；普通简单命令已exec同PID，constructor到main约0.03ms不是完整dyld。实验同profile应用9.860ms／CPU9.288ms，等价72→6组降到5.242／4.712ms。新副本首次main约321–323ms、重复21–24ms，预核验／ad-hoc重签名均未消除，签名／VM／loader／调度未精确拆开；DYLD统计变量可见但无输出、短runnable计数负对保留。198新CLI任务通过：hash／scan四格完整中位快6.150／4.518／5.025／3.277ms（3/36回退），新固定target C++两轮反慢17.234／1.287ms（11/18回退、最差+194.853ms），因此分组仍仅实验，默认179份原运行时源码逐字节保持。普通／SAN各561 C、各15组OS，诊断启动器修复后15组OS、460路径差分及7诊断门禁通过；误接OFF及C++收尾日志竞态、4条中止样本和全部旧负结果保留。71证据／39,233主记录／49图，旧70证据／48图不改；无模型／Native／Windows复测或推送。


E69（2026-11-13）：继续隔离旧+40.914ms，provider +17.379／工具 +12.468／父Popen +5.865／余项 +5.202ms；旧缺失边界不补造。144正式诊断（另72初测、8smoke）、36同负载观察器控制及176无插桩新任务分列。数字回环省名称解析候选使provider 34/36更快、中位−0.2635ms，但完整任务中位+0.2395ms、20/36回退、最差+9.699ms，未进入默认；原HTTP逐字节恢复E68，候选冻结为显式重建fixture。相同二进制A/A最差+14.370ms（工具+15.362ms）；诊断另见main前45.989ms／正文0.192ms，不能进一步冒称已区分签名、loader、IPC与纯调度。E68退出事件在新任务四格仍中位快11.556／8.278／11.128／12.350ms，9/36负对保留。普通／完整SAN各50/50、181断言、40CLI，新增数字／localhost协议和越界拒绝及最终默认完整回归通过。70证据／39,035主记录／48图；旧69证据／47图不改，无真实模型／Native／Windows复测或推送。


E68（2026-11-13）：拆分旧+101.195ms，工具+76.633／provider+12.162／残差+12.400ms，缺失的历史分配／启动边界不补造。135诊断发现EOF轮询约11.004ms，已有事件路径约1.129ms；默认仅复用普通非tail事件回收，JSON仍为原heap，安全权限不变。528micro保留带计数／quiet控制，池差为亚微秒且未采纳。新复制程序首执行约307ms启动混杂单列；88新暖文件任务全通过，四格完整任务中位快9.780／6.282／0.148／7.315ms，9/36回退、最差+40.914ms保留。普通／SAN的50/50、181断言、各40CLI及新增默认EOF／超时／只执行一次测试和完整回归通过。simdjson仍为可选实验；两库均能一次解析后处理多字段，完整校验不放宽。当前69证据／38,859主记录／47图；旧68证据／46图原字节不改，无模型／Native／Windows复测或推送。 详见[D-JSON E68](design/json-backends-v1.md)及D-EXEC生命周期。

E67（2026-11-13）已将纯C yyjson接入默认HTTP解析：完整校验后整批发布，失败输出不变、无宽松回退，权限／敏感文件／网络／外发限制保持。普通与完整ASan/UBSan各50/50、181断言、40真实CLI安全案例通过；22个OOM点和REPL错误恢复覆盖。272正式block中单工具持平、8工具4.905→1.175us；临时DOM峰值单调用931B、8调用4,934B、48KB输入176,977B，返回后释放。132E2E任务通过但无稳定因果提速，+101.195ms回退保留；18独立CLI RSS任务、文件增长另列。当前68证据／38,771主记录／46图，旧67证据／45图不改；没有模型调用／Native复测／Windows验收或推送。 现行契约及复现见[D-JSON](design/json-backends-v1.md)。

E66 JSON对照（2026-11-13）：先写D-JSON，再实现原C／simdjson5.1.1／yyjson0.13.0实验适配；业务投影为C，无Go运行时或HPC整库复制，默认解析器未替换。普通及完整ASan/UBSan各50案例，原C27/50、候选各50/50；既有权限／编辑／段套件通过，新增原C协议门禁各2项失败（非法metadata仍触发授权追加）单列，默认完整校验缺口待修。1056正式block：8工具tight复用4.630→1.315／1.320us，单工具0.265→0.265／0.295us；参数解析16→8，simdjson另9次detach解析。内存／库内未知复制分列，保留cold回退和2112初测行。两整轮84真实CLI任务全通过、请求逐字节一致；毫秒波动掩盖微秒收益，无稳定因果端到端改善，+149.531ms长尾保留。建议下一阶段优先纯C yyjson安全收口，未迁移默认；67证据／38,499主记录／45图，旧66证据／44图原字节不改。没有模型调用、推理复测或推送。 见[D-JSON](design/json-backends-v1.md)。

2026-11-04 原生 REPL 控制：`/native` 查看后端与固定／可调参数，`/threads` 在任务边界经 llama.cpp 原生接口调整生成及 batch 线程，`/max-tokens` 调整下次生成预算。工具准备模式保持单 owner；模型、context、batch、GPU layers 重启生效，保持 greedy，失败保留旧值。固定 b10938／Qwen3-0.6B 的 14,357-token Native、真实 REPL 两次生成、owner 控制与完整默认回归均通过。仅功能验收，不增加性能证据或模型能力结论，未提交／推送。详见 [TUI](tui.md)。


E65串行段（2026-11-02）：先冻结[D-ACT](design/action-granularity-v1.md)再实现可选--segments／task.segment；可信元数据账本4,144B，成功前缀不重放、失败依赖notrun、只修未完成后缀，unknown停止。138普通／SAN断言、各13CLI、3计时归属和默认回归通过。DeepSeek Flash12任务／97API严格on6/6、off0/6，格式失败／重复追加／绕过尝试保留；不同提示及完成结果不能作通用能力或因果提速。153本地同负载block，真实读取额外中位0.56–24.39us/段；云协调0.023–1.103ms，原错误负残差与重放修正并存。66证据／37,443主记录／44图；旧65证据／43图不改，未调用本地模型／未复测Native／未推送。


E65实施前研究整理（2026-11-02）：已补动作粒度／失败恢复的13组原始来源和边界／踩坑／故障注入清单，见[研究笔记](research/action-recovery-20261102.md)。只做公开资料研究；没有新模型调用、实现或性能样本，65证据／37,290主记录／43图不变，未推送。

2026-11-02 E64：完成动作粒度／失败续做审计，未改生产运行时。底层多动作可用，默认提示单工具；短路／notrun／REWIND待做。6普通＋6SAN机制通过，真实8任务严格0/8；C计算修复与文件文本分项成功不抵消LF和前缀重复失败。见[D-ACT](design/action-granularity-v1.md)。65证据／37,290主记录／43图，能力附表另列，未推送。

2026-11-02发布范围：E59–E63源码、文档与测试成果及后续隐私整理已纳入本轮获授权的GitHub同步；64证据／37,290主记录／43图，公开保留模型名，私有连接信息、配置和日志排除。下文“未推送”均为准备阶段状态，实际上传结果以远端main提交核对为准。

2026-11-02展示隐私复核：模型标识保留为deepseek-v4-flash-0731；旧说明中的服务简称及个人配置位置已泛化，逐轮／任务CSV补model列。64证据、37,290主记录和43图的原始数值不改；仅更新说明／派生数据／发布清单，未新增模型测试或推送。

## 2026-11-02 E62/E63 云请求观测

只读默认提示去掉写入残留，relay发送紧凑UTF-8；显式trace可分层计时。20真实DeepSeek Flash任务／50请求通过，每轮输入少18token，字节减少，8评价对有4回退，逐对中位慢12.707／46.684ms；无稳定加速。cached_tokens50轮返回，专用hit／miss缺失记null，不把缓存变化当优化成果。离线60block显示序列化墙钟略增；完整默认回归及新64组合／16转发路径普通与SAN通过。64证据／37,290主记录／43图，旧证据和图不改，Native／Windows未复测，本地未推送。详细口径和复现见[D-HYBRID](design/hybrid-v1.md#e62-cloud-reproduction)。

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

## E31/E32 historical results (2026-10-31)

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

## 2026-10-31 E30：输出观察窗与新任务验证

E30新任务实测（逐对off减on，ms）：

|词/段|循环/段|任务节省中位[min,max]|更快/7|额外prefill|
|---|---|---|---|---|
|40|0|-9.710 [-54.902,15.563]|2|15.157|
|40|30000000|188.140 [36.308,222.913]|7|89.427|
|48|0|11.535 [-22.266,28.884]|5|0.387|
|48|30000000|282.308 [243.066,293.666]|7|32.678|

13项ASan、16任务真实CLI验收通过；515正式记录、负对和源码ZIP保留。旧30证据与上一发布ZIP逐字节一致。突发组工具墙钟波动会贡献任务差异，不能将正中位全归给策略；同负载旧on及仅分词／仅线程消融尚未测。新数据支持继续保留显式策略，不保证所有短任务更快。

> **2026-10-31 E29：流式预填充接入真实agentctl工具输出，KV常驻**。显式`--tool-output-prefill off|on`经过实际REPL／registry／AgentStore／test.run，同一会话有界后缀预填充／最终guard接纳，不做快照或主动逐出。三轮任务持续产出32／56词的逐对中位快95.254／183.960ms（均7/7），突发反慢43.004／20.590ms（0/7、2/7）；额外预填充46.853–169.079ms，负结果保留，默认不开启。显式两组收据与入站LF一致，默认收据不变。515条记录／64任务（8预热）／192真实工具／256全文oracle；13项fresh-greedy等正确性、16任务CLI ASan、Native14K／原Stream／默认回归通过。动作选择固定，非自主规划成绩；当前30证据／10664记录／18图。[当前适配](adaptation-status.md)与[结果](benchmarks/README.zh-CN.md)。以下是历史阶段口径。

> **2026-10-31 E27/E28：正常KV常驻工具与真实进程流式计时完成**。本轮无主动快照、逐出、恢复或构建命令优化。六轮真实配置修复都只新增397token，resident包装对直接工具的短／长任务逐对节省−14.293／+5.014ms，仅2/7／4/7更快，无稳定额外收益。真实CPU/file源持续产出时，流式完整任务逐对快136–234ms，各7/7更快，计入额外预填充、producer争用和正常close；突发输入略慢，负例保留。初次诊断双KV参考超共享8192容量，9个ASan完成任务不入性能，改为正常close后独立参考并通过最终验收；Native14K／Stream及默认回归通过。新增199/87记录、12/4fresh参考；累计29证据／10149条／17图。生产API／默认未改，仍非云SSE或agentctl自动流式接线。[报告](benchmarks/README.zh-CN.md#e27--正常常驻多轮工具流程)。以下保留历史口径。

> **2026-10-31 E25/E26：删除资源隔离及新程序首次执行归因完成**。E25 retain-fd控制区分unlink／最后close，旧313ms退化未稳定复现，early/return仅5/10任务更快。E26新任务首次执行pre-main中位278.015ms、同binary rerun1.788ms，计算6–8ms；显式增量构建避免无变化重编译／新artifact首次执行，完整任务逐对少327.722ms、7/7更快，测试每次照跑。未指定OS安全机制，旧负例保留；清理默认不变。正常resident不需要snapshot，restore为显式容量实验、物理KV不缩容。两轮227/167新记录、168/123调用fresh参考核对；E25全回归／ASan和CLI通过，E26新驱动ASan通过、生产源码未变复用原运行时回归。累计27证据／9863条／15图。[报告](benchmarks/README.zh-CN.md#e25--快照删除与资源隔离)。以下历史口径保留。

> **2026-10-31 E24：完整任务归因与新任务负结果已归档**。旧15.058ms同对退化中工具+8.354、工具前+8.207（保存为主）、工具后−3.517ms；不是直接progress花15ms。新回调均值2–3μs、最大6.458μs，线程创建21–29μs。提前drop减少暴露删除时间，长任务三次等待逐对少20.711ms，但完整任务仍慢4.653ms；短任务慢313.434ms，工具波动／间接争用未完全分因，保留可选，默认return／timed不变。新659条、12fresh参考／492调用，ASan/UBSan、Native/14K/KV/Stream、默认回归和实际CLI一次通过；累计25证据／9469条／13图。[E24报告](benchmarks/README.zh-CN.md#e24--完整任务归因与提前清理)。以下保持历史口径。

> **2026-10-31 E22／E23：定时恢复归因与父进度ETA验收完成**。E22同策略分段观测定位大段额外时间到与fork重叠的快照校验，queue／finish很小；timer原点平均偏差非主因，正等待来自ETA／服务耗时波动与截断。E23新320/1792历史、2500万循环，fork/spawn×立即/定时/父进度对照：macOS26+ spawn使长历史立即before-native260.299→0.227ms；保持原timed默认。progress相对spawn/timed的长历史三轮逐对等待节省8.243ms、空等仅0.089ms、双降4/7，完整任务逐对反慢15.058ms，不能宣称稳定双赢；其余负例保留。两轮547／979原始记录，当前24证据／8810条／12图；ASan/UBSan、进度epoch／取消、Native/14K/KV/Stream、默认工具及实际CLI执行一次通过。[E22/E23报告](benchmarks/README.zh-CN.md#e22--定时恢复等待归因)。以下保持历史口径。

> **2026-10-31 E21：简单EWMA已接真实工具窗口并完成计时**。可选Native CLI的test.run和宿主API共用单worker／借用Native；支持驻留、重算、私有文件恢复与late／立即／定时策略。长历史三轮编译工具后等待：重算1.760→0.632s，恢复242→151ms；恢复完整任务含保存2.058→1.879s，驻留基线1.583s仍最快。快读无实质重叠；定时恢复减少提前空等但比立即恢复多剩余等待。立即恢复的未归因协调成本与native恢复分列；0.6B裸JSON未实际调工具的失败保留，确定性CLI路由真实执行一次通过。ASan/UBSan、取消边界、Native/14K/KV/Stream、默认回归和12fresh参考／696计时行核对通过。累计22证据／7284原始记录／11图；[E21报告](benchmarks/README.zh-CN.md#e21--真实工具窗口准备)。这仍是模型常驻的串行工具窗口切片，完整P0–P4、云流、多消费者、冷启动和Windows/CUDA待验收。以下保持历史阶段口径。

> **2026-10-31 E20：可选Kalman残差层实现并完成新网格回放**。纯C数值状态40B，predict只读、成功后observe、profile隔离／Joseph更新，无上下文复制。固定噪声稳态Kalman＝EWMA；当前shape-online MAE为cap256的3.173→3.073ms、cap64的1.975→1.922ms（3.2%／2.7%）。scaled R多数不如简单平滑，一组max略恶化；名义95%覆盖仅16–70%，组内噪声低估跨形状模型误差，不能当就绪保证。78真实形状oracle、882条C层的独立Python回放、单测／ASan/UBSan／默认回归通过。累计21证据／6353原始记录／10图；新层数值回放与原294评价任务单列，无默认调度改动。[E20完整结果](benchmarks/README.zh-CN.md#e20--可选残差-kalman)。以下保持历史阶段口径。

> **2026-10-30 E18／E19：冻结回退分因与新batch验收完成**。原NNLS与精确解差<6.6e-9，未收敛不是主因；交错等量63标签，分开表覆盖／样本覆盖／权重与raw残差basis，并重复anchor。新cap256：legacy sparse5.331→diverse4.486→residual diverse3.452ms；cap64全部冻结仍差于raw2.183ms，新residual diverse2.645ms。扩表在256反而回退，负结果保留。E18初始化设置失败的849条完整归档，E19一次完成1162条＋294离线引用对照；78形状oracle及回归／ASan/UBSan通过。当前20证据／5191条原始记录／9图；[最新报告](benchmarks/README.zh-CN.md#e1819--冻结校准回退排查)。以下维持旧阶段口径。

> **2026-10-30 E16／E17：batch与context误差拆分、时间插值验收完成**。先补公平online比较；定位19/20-token FA边界（prefix4096实际39.726→27.479ms）、初次倒速率插值回退及chunk/上下文差异。E17改为服务时间插值，在新评价网格上shape online MAE为cap512的2.793ms、cap128的1.926ms，原online3.753／3.335ms；冻结shape仍有回退，E16负结果保留。两轮各916条／60形状oracle；回归、ASan/UBSan通过。当前18份证据／3180条／8张图，新增逐格误差CSV及研究出处。[最新成果](benchmarks/README.zh-CN.md#e1617--batch上下文拆分与公平在线对照)。以下旧阶段保留原口径。

> **2026-10-30 A16／E15 原公式偏差已定位并修正**：E14的147条算术／字节／时间独立复算一致；主因是孤立小图墙钟速率与算子不匹配，另修最后FFN输出行算量。E15同84个任务上，旧raw240.283ms、仅带宽240.035ms、仅linear129.148ms、仅attention103.888ms、完整修正14.220ms、校准9.133ms MAE；原frozen10.117ms、原online6.434ms。速率单修13.845ms，加入正确FFN算量反而略变差，负结果保留。回归／ASan/UBSan／21模型形状验收通过，推理与调度没有变化。[排查结果](benchmarks/README.zh-CN.md#e15--原公式偏差排查与修正)。当前16份证据／1348条记录／6张图；以下旧阶段维持当时口径。

> **2026-10-30 A16 Roofline 公式接入／E14 实测完成**：新增纯 C `roofline.h`，GGUF 结构和 GGML/Metal 微测提供参数，保留原经验模型。同一84条评价上 MAE：fixed51.115ms、原frozen5.526ms、原online3.931ms、raw Roofline236.315ms、校准Roofline5.281ms。原公式负结果保留；校准差0.245ms，尚不能证明稳定优势。单测、ASan/UBSan、默认回归和21形状真实模型核对通过。未改变调度。当前15份证据／1070条记录／5张图；[新结果](benchmarks/README.zh-CN.md#e14--硬件-roofline-公式对照)。下列旧阶段数字维持当时口径。

> **2026-10-30 A15 耗时估算已实现，先于调度接入**：[D-COST](design/cost-estimator-v1.md) 与 E13 独立实测；63 条标定、84 条评价，固定吞吐／冻结／在线的 MAE 为 68.59／15.99／10.44 ms。在线最大误差仍 75.72 ms，不能保证刚好就绪。状态 3120 B；predict／observe 中位 0.086／3.365 µs。
> 真实模型 21 形状从头 greedy、token/batch 计数、C 单测、ASan/UBSan 和默认回归通过；未改变现有推理调度。[完整结果](benchmarks/README.zh-CN.md#e13--本机耗时测算) 分列域内／外推和反例。当前归档 14 份证据、875 条原始记录，旧证据保留。

> **2026-10-30 预热设计成文与旧契约缺口审计**：[设计入口](design/README.md) 登记当前／待实现／历史状态；[D-PREP v1](design/prewarm-v1.md) 补齐接口、所有权、状态、原子交接、预算和 P0–P4 验收。
> [审计](design/audit-20261030.md) 同时补齐已有 KV worker / Stream 独立契约，指出 engine 所有权、源借用与唯一 KV 空闲观测仍需代码接线。原预热提纲改为跳转，不平行维护两套方案。本轮只有设计／文档变化，无新推理或性能验收。

> **2026-10-30 新增提前意图／按需预热设计，尚未实现**：system/tools 确定后先通知环境版本，模板／工具准备和稳定前缀 KV 分层处理；按预计提交、排队和准备耗时决定启动时间，同时衡量提前占位、作废计算与争用。
> [公开设计摘要](adaptation-status.md#后续设计提前意图与按需预热未实现)；当时提纲现已迁至 [D-PREP](design/prewarm-v1.md)，旧末节保留跳转。本次未改推理代码、未新增性能成绩；已有 13 份证据保持原样。

> **2026-10-30 当前适配清单与持续维护**：[A01–A14 适配现状](adaptation-status.md) 汇总原生后端、共享上下文、聊天工具、前端内存、KV worker 和 Stream。
> 接的是上游原生库，未修改推理内核；可选原生 CLI 已接入，KV/Stream 仍由宿主显式调用。后续按 [维护规则](benchmarks/MAINTENANCE.md) 同步更新实现状态与证据，[变更记录](benchmarks/CHANGELOG.md) 保留历史版本。本次盘点未重测性能。

> **2026-10-30 测试成果统一归档**：[中文成果汇总](benchmarks/README.zh-CN.md) · [English](benchmarks/README.md) · [完整指标 CSV](benchmarks/data/metrics.csv) · [方法与复核](benchmarks/METHODOLOGY.md)。
> 当前归档含 13 份分级证据、714 条原始记录（包含元数据／状态／文件时间线，不是 714 个延迟样本）。
> 正式实验、功能验收、失败能力探测、历史仅文档读数分别展示；旧运行与被替代的开发记录单列。下方按历史保留，各阶段的收益不能累加。

> **2026-10-30 流式本地流水线已实现并验收**：有界 NDJSON 接收、持续预填充、完整文件处理，
> 可在结束前取失败收据并发送修正版，旧版本结果标记失效；文件／stdin 入口可运行。
> [七样本数据](llama-context-v1.md#流式流水线实测2026-10-30)：每 100 ms 一段且含真实编译测试时，
> 输入结束后模型准备等待 773→52 ms，总准备阶段 2378→1655 ms；纯文本同档总阶段仅下降约 7%。
> 分批调用及本地执行时间增加，无间隔纯文本没有改善。数据为受控回放；不是厂商 SSE／真实云端接入，
> CLI 仅生成有界本地预览。ASan／UBSan、KV worker、14K 聊天和默认回归通过，尚未自动接管 agentctl。

> **2026-10-30 提前恢复 KV 的宿主模块已实现并实测**：单 owner 工作线程、有界异步提示、
> 私有 KV 文件、版本／取消校验；宿主可并行使用现有 Jinja 快路径装配上下文。
> [七样本对照](llama-context-v1.md#提前恢复的实测数据2026-10-30)：100 ms 受控窗口下，
> 提交后准备等待 62.6→0 ms，提交后首 token 107.6→43.3 ms；真实普通装配窗口太短，没有整体改善。
> 数据为 OS 文件缓存暖态／Metal，尚未证明冷 SSD 或尾延迟改善；未自动接管 agentctl。
> KV／取消正确性、14K 聊天 ASan／UBSan 和默认回归通过；预分配 KV buffer 大小未变。

> **2026-10-30 直接 Jinja 值与有界分词已接入**：已验收模板暖态绕过规范化消息 JSON，
> 保留上游 AST／输入来源标记，结果树只读收集；分词先给缓冲，容量不足才重试。
> [实测与验收](context-memory-audit.md#直接-jinja-值的实现与实测)：14.5K token 暖态临时堆峰值
> 中位数 512→141 KiB，128 条工具记录 1491→1192 KiB；整体耗时未稳定改善，64K 文本拒绝档
> 多 64 KiB。14K token／KV、中文重试、CLI、ASan／UBSan 和默认回归通过；完整渲染与 KV 内存仍在。

> **2026-10-30 原生直接消息路径已接入**：共享无分配 transcript visitor，跳过完整请求
> JSON 字符串／DOM；快路径直接构造上游消息，仍有上游对象复制和完整渲染。
> HTTP golden、消息字段／256 组字节语料、14K token／动作、CLI、ASan／UBSan 和默认回归通过。
> [实际收益与未改善项](context-memory-audit.md#实现与兼容)：密集消息峰值下降，单段长文本
> 未观察到峰值改善；不宣称普遍省内存或提速。

> **2026-10-30 单份上下文审计完成**：核心 token／显式分支共享成立，全链路仍有多种表示
> 和临时副本。[长上下文与内存记录](context-memory-audit.md)：14K 实际 token 对照通过；
> 8×6000-token 分支仍只存 6000 个前缀 token，各追加 32 后仅新增 decode 256 token。
> 已提前释放请求／DOM／messages：正常长输入的采样临时堆峰值中位数 592→325 KiB；
> 原文、token、KV 仍分别存在，16K FP16 KV 池 1792 MiB。默认回归、CLI、ASan／UBSan 通过。

> **2026-10-30 解析准备复用已实现**：保持原消息／token／动作语义，复用已验收 Qwen3
> 模板的解析元数据；未知模板保留原流程。五样本同进程对照中，大前缀六轮前端
> 46.5→9.0 ms，总同步 376.8→347.5 ms（本机中位数，不是跨模型保证）。
> [证据与边界](llama-chat-compat-benchmark.md#后续优化复用模板解析准备)。兼容对照、CLI、ASan／UBSan 通过。

> **2026-10-30 适配验收聚焦兼容与优化**：0.6B 只作载体，不以任务能力作为门槛。
> [当前聊天路径对照](llama-chat-compat-benchmark.md) 已验证相同 token／采样结果；
> 大前缀档六轮分词 9324→606，但保守边界使 prefill 588→606，整体耗时尚无稳定提速结论。
> 优化重点转向完整模板／解析准备的重复工作；不继续追调小模型的代码修复提示词。

> **2026-10-30 Qwen3 原生聊天／工具提供者已接入并验收**：
> [本轮契约](llama-chat-v1.md)。复用上游 Jinja／工具输出解析；显式模板检查点与后缀分词。
> 新远程仓库已提供，暂不推送；上传前清理凭据、私人端点及本机路径。
> 可选 `agentctl-native` 复用既有工具执行器；脚本选择的六轮真实读写／编译测试闭环、
> 真实模型简单生成、原生 REPL、默认回归及 ASan／UBSan 通过。完整模板渲染和前缀哈希
> 仍有线性开销，尚未完成事件级增量模板；不将脚本闭环当成模型自主修复验收。
> 真实 Qwen3 0.6B 的 fs.read→按收据回答通过；一次真实 C 修复探测首轮格式拒绝，尚未通过。

> **2026-10-30 原生上下文后端 v1 已实现并通过真实模型验收（先立契约）**：
> [唯一设计与验收文档](llama-context-v1.md)。实现共享 token 块、显式边界、
> 同模型前缀分支、预算预填充；复用现有单所有者池／句柄，不新增引用计数。
> 不改 HTTP 默认路径；物理 KV 卸载、完整聊天模板接入、原生 Windows 尚未完成。
> 共享／逐 token 追加、回退、预算、KV 容量失败恢复及真实 WorkItem 原生调用均已验收；
> 默认完整回归及 ASan／UBSan 通过。这不代表 Qwen3 0.6B 的自主多轮工具任务已通过。

> **2026-10-30 直接 libllama 实验完成**：固定 b10938、Qwen3 0.6B、M5 Metal，
> 对照已有前缀缓存、显式 token 边界、流式预填充、共享分支和状态恢复。
> 分词前端收益可达；当前尺度下总耗时提升小且范围重叠。共享分支、预填充的收益已观测；
> 删除序列没有释放预分配 KV buffer。数据与适用边界见 [实验报告](llama-context-experiment.md)。
> 实验结果现已用于上面的可选原生后端，尚未替换 `agentctl` 的默认 HTTP 路径。

> **2026-10-30 基本工具闭环补齐**：`agentctl` 增加 `fs.list`、分页 `fs.read`、
> 部署时指定命令的 `test.run`；实际清单移除演示能力。新增真实 C 编译／测试失败→修正→
> 重测→回读的本地 HTTP 桩回归。执行链回归通过；真实 Qwen3 0.6B 两次试跑未通过，
> 据此收紧漏正文写入校验并隐藏内部 `agent.step`；后续真实模型验收转移到另一台机器。
> 本轮契约、命令与边界见 [basic-agent.md](basic-agent.md)。推理引擎适配排在基本任务实测之后。

> **本页只做索引与裁决，不重复正文。** 任何细节去正本（见 §1）。
> 更新：2026-10-23。当前正式版本：`agent.md` **v1.14.24**（§4.8 多轮闭环 + §4.9 字节账 + §4.10 协议层 +
> §4.11 本地推理 + §4.12~§4.15 上下文经济 / 公理升格 / 注意力分差 + §4.15.1 预算对比台 +
> §4.15.2 真实能力落地 + §4.16 工具调用 + §4.16.1 结果回流 + §4.16.2 装配预算 +
> **§4.16.3 可执行回路** + §4.17 延迟与配额 + §4.18 能力边界与安全（§4.18.4~§4.18.10 五刀真实能力）+
> §7.3 索引层 / §7.5 小模型可靠性；
> **§4.8~§4.11 + §4.15.1 + §4.15.2 + §4.16~§4.18.10 + §4.9-A3 已落码，§4.12~§4.14 + §7.x 零代码**）。
> **v1.10 是"第一次真跑"**：`tests/agentctl.c` 接真实 endpoint 跑通整条回路，
> 并由此修订四件（接头分隔符 / `#result` 汇聚头 / `stat_capped` / 三个"测试里自己写死的格子"）。
> **v1.11 是"第一次量延迟"**：`[time] wait 100.0%` —— 回路的墙钟全在 `recv()` 里。
> 新仪器 `make probe`（`build/latency.csv`）：K=32 时 13.19 rps（串行 20 倍）、p50 只涨 40%，
> 但**单任务墙钟一分不救**。结论：**异步买吞吐不买延迟**，而唯一同时改善两者的是
> **轮内 fan-out**（把 3 轮压成 1 轮）⇒ 它就是下一刀（v1.13 已落地）。
> **v1.12 §4.17.8 配额落码**：`conc_max` × `rpm` **两个正交闸门**（只给 rpm 是"限了总量没限形状"），
> 毫令牌桶 + `burst = conc_max` + 惰性补充 + 天花板；**默认 0 = 不限**（新约束的默认值必须是"没有约束"）。
> 挡回去留 `WI_RUNNING` + `stat_quota_wait`、闸门在 `tries++` 之前；`AgentStore.clock` 可注入。
> 已知代价：tick 忙循环 ⇒ 等令牌那段空转，该数即 A5 的需求计数器。
> **v1.13 §4.17.9 轮内 fan-out 落码**：一轮产出 N 条动作。前提是**每块自定界**（头 5→9 字节，
> 显式 `args_len`；不选"外套总长前缀"——长度信息写上两处就多一条静默可违约的不变式）。
> **本轮动作 = 一次事务**：先解完全部再派第一条、`intent_ok` 预检、`pending` 只数 RESUME 子项；
> 超 `AGENT_FANOUT_MAX` 整条失败**不截断**。`demand` 侧从此可测（`stat_fanout_kids / 轮数`）。
> 并回答了一个前提性质疑：**模型声明的是"我需要这两条信息"，不是"请并发执行"** ——
> 并发是我们的推断，依据是 DAG 事实（`pending` 只对父记账，兄弟间无边），
> 所以**并发不引入新语义**；而"模型编造分解"这个真问题的解法是**改契约粒度**
> （判据见 §4.17.9「分发粒度归契约，不归模型」），**不是关掉 fan-out**。
> **v1.13.1 补上一个一直存在的静默洞**：一条子项落地时有三种结局，
> 改动前只有"成功且有产出"会写进 args（条件是 `res != NULL && res_len > 0`），
> 于是**"成功但空"与"失败"合并成"什么都不写"** —— 模型看到 args 一字节没长，
> 分不清"工具跑了但空了"和"工具根本没跑成"，只能再发一次同样的调用。
> 现在三种各占一行：`#result … 31B` / `#result … 0B` / `#fail …`。
> 判据是 `#budget` 那条的第二次应用：**上下文悄悄不长，和悄悄变短一样，必须留标记。**
> 两处变异（恢复旧条件 / 失败也写 `#result`）都被 `test_fanout_note` 抓住。
> **v1.14.1 §4.18.6 / §4.18.7 两刀落码**：`fs.write_new`（写，第一个改变外部世界的能力）
> 与 `fs.diff`（dry-run）。后者**不是前者的一个开关** —— 方言承载不下第三段，且部署侧
> 要能分别声明"能看"与"能覆盖"（只读部署挂 diff、不挂 apply，于是 diff 的 `trust` 是 `IO`）。
> LCS 行对齐 + `same` / `absent` / `diff` + `#eol` / `#coarse` / `#omitted`，而"没写全"
> 首次分成三种报法：**容量不够走 `FULL`（扩容有用）、界到了走标记（扩容没用）、
> 未知写成 `-?`（不拿 0 冒充）**。两刀框架侧都零改动；工具卡单价 488 B/能力
> （实测 1872 → 2360 → 2848 B）。
> **v1.14.2 §4.18.8 `fs.write_apply` 落码（覆盖 = 第一刀不可逆）**，并**纠正 v1.14.1 的一句结论**：
> `write_apply` **不是** A1 的读者 —— 收据有上界 ⇒ 永不 `FULL` ⇒ 框架的重跑碰不到它；
> "模型发两次同一个调用"由内容幂等答成 `same`。~~`CapRerun` 的读者是 `fs.append` / `fs.move`~~
> —— **这句也在 v1.14.3 被推翻**：框架的重跑只在 `FULL` 后发生，fs 族收据定长 ⇒ 永不 `FULL`，
> 这个字段对 fs 族整族不生效；第一个真读者在出网族（`http.post`）。见下文"下一刀"。
> 核心是**失败停在"旧内容还在"那一侧**：`O_TRUNC` 在写之前就毁了旧内容，而 `write_new` 的
> 逃生路线（失败 `unlink`）在覆盖场景下关闭 ⇒ 替换走"同目录临时文件 + `rename`"。
> 一个动词覆盖 diff 的三种结局；`same` 是能力（inode 可区分"没动"与"写了相同内容"）；
> 覆盖**保留权限位**。部署矩阵 3 格 → 4 格（1872 / 2360 / 2360 / 2848 / 2803 B）。
>
> **v1.14.4 §4.18.9 `fs.append` 落码（第四刀 = 第一个"重复调用会真的多写一份"的能力）。**
> 它不靠框架字段自证（框架看不见"模型把同一个调用发两次"），而是**看尾部**：追加前读文件
> 最后 `blen` 字节逐字节比，相同即 `same` 且一个字节不写。于是判据第一次落在**位置**上 ——
> 内容在开头/中间出现过不构成"已经追加过了"。两条边界必须一起读：**挡不住并发写者**
> （TOCTOU，要 `flock`）、**连续两次追加完全相同内容会被判 `same`**。
> 不带 `O_CREAT`：不存在报 `absent`，创建是 `write_apply` 的 `absent` 那一格（两能力咬合）。
> 部署矩阵 4 格 → 5 格（`--append` 与 create/write **正交**，实测 1872 / 2360 / 2360 / 2803 /
> 2392 / 2880 / 3323 / 3368 B）。**框架第四刀零改动。**
>
> **v1.14.5 §4.18.10 `http.post` 落码（第五刀）：第一次让副作用发生在我们的世界之外。**
> 它占着 `CapRerun` 唯一的那一格（输出不可预测 + 有副作用），落下来的结论却是**它必须
> 主动拒绝 `FULL`**：`FULL` 的框架语义是"再给一倍、把 exec 从头再调一次"，对出网就是
> **再发一次请求**（对方收两次、且是钱）⇒ 响应超限改报 `#truncated` + `CXF_OK`，只有
> 输出缓冲本身太小才报 `RANGE`（把重跑许可收回去）。同批修掉一个**既有静默缺陷**：
> `agent_http_post` 在 cap 满时停止读、却按正常路径解析 ⇒ 调用方拿到"看起来完整"的短响应；
> 现在由传输层标记 `truncated` —— **"是否读全"只能在产生处判定**，能力层眼里
> "body_len 恰好等于容量"与"body_len 是真实的全部"完全一样。
> 凭据的三个"不"靠结构而非检查（只给 path 不给 URL / 不回显收据 / 不进输出缓冲）；
> SSRF 靠**收窄自由度**挡（host·port 来自 `ctx`，与 `fs.*` 的"根来自部署"同构），不靠黑名单。
> 部署矩阵加一档 `--net HOST:PORT`（凭据走 `CXF_NET_AUTH`），实测 2312 / 2832 / 3763 / 3808 B。
> **框架第五刀零改动。**
>
> **v1.14.6 A3 落码：`stat_cost` 统一成"按实际调用"，`CapRerun` 就此判死。**
> §4.9 留了四年的那个"待定语义决定"定了：**钱一律按实际调用计**，改名那条候选是错的
> （`cost` 已在 §4.7 的路由与投机政策里当量级用）。落法一行 + 五条断言，
> 三个计数器（`stat_llm_calls` / `stat_exec_calls` / `stat_cost`）同口径，
> 于是 `stat_exec_calls − stat_executed` 的差值就是**浪费量**。
> 实测同用例 cost 205 → **445**：差 240 正是 `quote.llm` 被扩容逼着重跑那三次的钱。
> 旧口径下"这个回路很便宜"是个看起来成立的错结论 —— 同 `stat_llm_calls` 的老账。
> **同批核对出一个事实：`CapRerun` 零行代码**（`grep -rn CapRerun tests/` 只命中注释），
> 它唯一的候选读者已在上一刀拒绝 `FULL` ⇒ **A1 的半数改判"确定不做"**，
> 除非将来出现"输出不可预测**且**必须重跑"的实现。少建一个字段也是进展。
> **框架第六次零改动。**
>
> **v1.14.7 第二条真实轨迹（云端服务，`deepseek-v4-flash-0731`，4 轮）抓到一个真 bug 并修掉。**
> `fs.grep` 的 `fgets` 在 `FS_GREP_LINE_MAX-1` 处**按字节**硬切，多字节字符被劈成半个 ⇒
> 进上下文的是非法字节，进请求体 JSON，严格的服务端直接 400，而能力层报 `rc=OK` 无标记。
> 这是"有界可以，静默不行"的第三个实例，且比前两个毒：**坏的不是数量，是字节本身**。
> 修法 `utf8_clip`（切口退到最后一个完整字符边界，不猜不修坏字节）；测试 6 条断言
> （3 长度 + 3 整串 UTF-8 合法性，本仓库第一个"断言字节本身合法"的用例），
> 变异（去掉 clip）恰好 6 红、不多不少。同条轨迹还回答了"为什么请求体只有 system + user
> 两条消息"—— **是设计不是 bug**，三条理由（无状态 args blob / 确定性契约 / 零新增结构）
> + 一条已度量代价，见 §4.16.4。`#truncated` 报行数而切的是字节，口径不一致，**已定位未决**。
> **框架第七次零改动。**
>
> **v1.14.8（同日，零代码）：§4.16.4「没有 assistant 是设计」的辩护被质疑后部分承认。**
> 「模型分不清」与「上下文操作少标识」两条都成立：调用不在 transcript 里（只有 24B
> 参数摘要）、配对靠顺序、mid-loop prose 全丢；且**顺序今天就是倒序/完成序**
> （`recycle_tick` 倒序回收 + 配额闸门摊 tick），没有测试钉它。原辩护第 2 条
> （确定性契约）当时说重了。处置未定：候选 `#call`/`#result` 同 id 配对
> （+20B/轮，零新结构）vs verbatim assistant 回合（贵）。见 `agent.md` §4.16.4 末更正块。
>
> **v1.14.9 §4.16.4 续块落码：标准 tool-calling messages，框架第八次零改动。**
> 用户裁决"按正常的谁的就放在谁那里，因为这是模型后训练的"之后落地：① args blob 每轮多存
> **完整调用记录**（`#call`+入参、`#result`/`#fail`+正文），blob 仍是 prefix-stable append log；
> ② `build_request` 渲染成标准 messages，`tool_call_id` 渲染期编号 `c1/c2/…` **不进 blob**；
> ③ `arguments` 双层转义与解码器**严格互逆**（round-trip 测试钉着）—— 写错时请求体看着仍是
> 合法 JSON，服务端不报错，只有模型对着乱码发呆。同批修掉两个已披露问题：`#budget:` 标记
> 不补分隔符（粘在问句上，渲染器按行判别不认它）；丢弃口径改**整条记录**（标记与账同一个数）。
> 验证：11 个变异全红；"标记前多写换行"一度假绿（只在连丢第二条时显形）⇒ 补案例④后转红，
> 并钉住"标记之和 == 账"。三构建（ASan+UBSan / `-O0 -g` / `-O2`）全绿，`make gen` 两次无漂移。
> **新工程教训（§3 第 32 条）**：本机沙箱的文件写入 / `os.utime` / `os.remove` 均**延迟**，
> "变异已还原"可能是假的 ⇒ 变异验证必须**二进制 sha256 前后必变**。
>
> **v1.14.10（同日，零代码）：纠正 L4 的适用面 —— 表达空间是闭包，不是逐能力之和。**
> 上一版把 L4 写成"挡整个进程越界"，读出来是"逻辑不自破就不用接"。漏的边是
> **写入面 → 执行面**：`fs.write_apply` 单独看只是改文件，配上「`make` 读 `Makefile` /
> `git commit` 跑 `.git/hooks/*` / `npm ci` 跑 `postinstall`」就变成**写代码**，而执行者不是我们。
> 契约层准入看不见（只答"在不在 root 内"），OS 隔离也挡不住写入（写入合法）⇒
> **L4 的作用是压爆炸半径，某些部署下是准入条件**。两条判据：默认拒绝改带执行位的文件；
> 可写面由部署声明（可写子树，默认空）。见 `agent.md` §4.18.2 补块与 §3 第 34 条。
>
> **v1.14.11（同日，零代码）：`agent.md` 新增 §4.18.11 —— 表达能力表 + 分层准入 + 怀疑索引。**
> 把 11 个实现填成一张表（模型能挑什么 / 写到哪 / 读到哪 / 被谁消费 / 到执行面的路径），
> 三件事被这张表逼出来：① **读面宽度由 `root` 决定，不由能力决定** —— `fs.diff` 给空 content
> 时输出即整文件内容，「只读部署」不等于「小权限」；② 三档 trust 把"可逆"与"不可逆"压成一档；
> ③ **对称的一条新边：读 × 出网 = 外泄**（`fs.diff` 读全文 + `http.post` 发出，零脚本）⇒
> 准入要判"这一对是否同时授予"。另立三条判据（§3 第 35~37 条）：**准入是逐层合取，不是跨层取
> `min`**（`min` 让"可回溯缺失"关掉只读）；**LLM 不能进准入路径**（判据必须可复现，LLM 的产出
> 是证据不是判据）；**权限动词必须带边界量纲**（读=路径集合 / 写=子树 / 出网=对端 / 执行=进程视图，
> 四者压不进一个序）。
>
> **v1.14.12（同日，零代码，待裁决）：`agent.md` §4.18.12 —— 意图粒度 vs 机制粒度。**
> 回应"不收功能面、给最高权限、越权降级往复"。方向同意（**机制知识不该进提示词**），三处要挪：
> ① **不需要往复**（`chain_pick` 分解期已按 `trust_max` 选最弱够用的实现，同一轮内）；
> ② 省的是卡片数，而 `cat_count`/`cap_count` 共用 `CAP_MAX = 16` 且实现槽更紧，`fallback`
> 单指针 ⇒ **一个弱档只能服务一条链** ⇒ 合并上限只有 1 张卡；③ 徽标只对强模型有信息量，
> `trust` 过滤不能取消。两条新判据（§3 第 38/39 条）：**省上下文靠"机制不进提示词"而非减条目**、
> **条目可合并但收据不能合并**（落在弱档必须报 `diff …` 而不是让模型以为写了）。
> 另记一条**待实测猜想**：给小模型写权限的真实理由是"把中间状态卸载到磁盘"，绕开量化在
> 长上下文上的弱项 —— 附可测形式（轮数 / 上下文 token 峰值 / 成功率 × 全精度 vs 量化）。
>
> **v1.14.13（同日，零代码，待裁决）：`agent.md` §4.18.13 —— 折叠与展开。**
> 用户澄清提案是"折叠 + 展开"而不是"合并/收窄"：**工具不都被调用 ⇒ 多余的是开销，且是乘法项
> （每轮重付）；需要调用就展开，否则使用面不足。** 这条改的是阶：`轮数 × 能力数 × 卡字节` →
> `1 次展开 + 轮数 × 展开数 × 卡字节`（4 轮任务 21.6 KB → 4~8 KB）。三条硬约束（§3 第 40 条）：
> **展开必须 append-only**（目录一变前缀就变，KV cache 全失效）；**前缀缓存边界是第一个要裁决的**
> （tools 今天进程启动时渲染一次、static 天然稳定，折叠后稳定区只能放固定域名入口、叶子必须进
> 缓存边界之后）；**猜错工具名 = 免费的展开请求**（那次往复是唯一必要的一次往返）。
> 连带：**折叠不解除 `CAP_MAX = 16`，但它是扩容的前置条件**；与 §3-38 的合并正交。
>
> **v1.14.14（同日，零代码）：`agent.md` §4.18.14 —— 可变内容只能追加在最新处。**
> 用户纠正"不是放在最前破坏前缀的，我们是放在最新的地方……否则省下那点缓存就白费了"。
> 这条把 §4.18.13 的"待裁决 1"降级为已定，同时精确化一件被混为一谈的事（§3 第 41 条）：
> **折叠省下来的从来不是缓存，是每轮的窗口占用与计费 input token；缓存是折叠新增的一次性成本。**
> 三个资源必须分开：prefill 计算量（缓存命中决定）/ 窗口占用（每轮 token 数）/
> 计费 input token（命中部分打折**不免费**）。⇒ **展开次数 << 轮数 ⇒ 净赚**。
> 两条已定形状：① "放最新处"**不能在 JSON 字段层解决**（token 顺序由 chat template 定，
> `agent_llm.c:493-499`），必须内容层 —— 目录分两份：`tools` 追加式 + 叶子进最后一条 user 消息；
> ② 三候选中选 **B**（A 推翻 v1.14.9 刚落码的标准 messages；C 丢掉 append-only、失效退化 O(轮数)）。
>
> **v1.14.15（同日，零代码）：§4.18.14 第九节 + §3 第 42 条 —— KV 命中率是架构判据，但只守得住一半。**
> 核完代码：**六条不变式已落地且全在我们这边**（目录按名排序 `agent.c:891` / 渲染纯函数两次相同
> `test_agent.c:389` / 同轨迹两次运行请求体逐字节相同 `test_agent.c:1554-1557` / blob
> prefix-stable `agent.c:2264` / 世代真变才前进 `agent.c:514` / schema 前移）。
> **缺口在另一半**：`AgentHttpResp` 只有 `status/body/body_len/truncated`（`agent_http.h:43-62`）
> ⇒ 引擎报的 cached tokens 被当不透明正文递给模型，框架零计量
> ⇒ **为一条判据落了六条不变式，却从不知道它有没有生效。**
> 判据与证据必须分开：**判据（我们守）= 请求体逐字节确定，可测已测**；
> **证据（引擎给）= cached tokens，口径不由我们定 ⇒ 只能做回归基线、不能做验收条件**。
> 最小接法 `stat_cache_hit_tokens`；触发条件 = 第一个真报该字段的引擎（在那之前接它是在猜格式）。
>
> **v1.14.16（同日，零代码）：§4.18.13 第十节 + §3 第 43 条 —— 堆叠式生成，回退拆两轴。**
> 用户要的形状：一次产出多段、**错只影响后缀**、**可回退**，同时拿到"整轮少次数"与"轮次可回退"。
> 两条硬判据：① **前缀可判定性** —— 段边界必须落在"不看后缀就能判定合法性"的位置
> （`agent_action.h` A4 已具备：每块结束位置由自己的头决定，v1.13 头 5→9 字节；反之
> **端口类型匹配天生非前缀可判定**，这才是 `pipe-plan` P1 选错的深层原因）；
> ② **回退拆两轴** —— 生成可回退（无条件）/ 执行可回退（受可逆性限制），回退点不得越过
> 最后一个不可逆副作用，`rewind` 必须带收据。
> **Spark 断点**：RDD↔段等四组映射成立，但 Spark 的 recompute 确定性、我们的"重发"是模型
> 重新生成 ⇒ **不是 recompute 是 retry** ⇒ 只保证「不重复副作用 + 结果可对账」，不保证最终一致。
> 反哺 §4.18.13：**生成可分是折叠展开的前置条件**（生成整块不可分 ⇒ 折叠粒度被生成粒度锁死）。
>
> **v1.14.17（同日，零代码）：新增 §4.18.15 + §3 第 44 条 —— 失败回执：位置归运行时，归因归模型。**
> 三件事：① **`#fail <cap>` 是真实缺陷** —— `recycle_tick` 倒序回收（`agent.c:2163`）⇒ 记录是
> **派出序的倒序**，同名能力两条动作一成一败时无法配对，而"配对靠顺序"从没测试钉过 ⇒ 必须带 `seq`，
> `err` 也必须带（四种错的下一步动作相反）；② **新增只需三行共 53 B**
> （`#fail` 28 / `#notrun` 12 / `#rewind_min` 13），而"报成功清单"同样 53 B 却信息更少；
> ③ **反馈的格式在教模型怎么改** —— 前缀已是 `#result` ⇒ 模型自然只写后缀，散文式 ⇒ 整篇重写。
> 两条判据：**回执只描述已发生的事实（过去时），不描述计划**；**位置归运行时、归因归模型**。
> **Spark 第二个断点**：它的 lineage 真实可信、我们的只是模型推测 ⇒ "重算失败分区"只是下界。
> 代码缺口：blob 只有追加，回退需要"截断到段边界"（预算那套「整条丢弃」已是它的只读版本）。
>
> **v1.14.18（同日，零代码）：新增 §4.18.16 + §3 第 45 条 —— `rewind` 是第三个 kind，不是能力。**
> 用户判断"这可能是第一个有别于这些 agent 的核心优化"，要先讨论清楚。
> ① **控制流不是能力**（四条谓词：会被拒绝吗 / 会失败吗 / 有输出吗 / 占信任量纲吗，`rewind` 全否）
> ⇒ 套不上 `CapDef` 也不需要套，**不占 `CAP_MAX` 的 5 个实现槽**；决定性论据：**CALL 与 DONE
> 本来就是控制流**，REWIND 只是同一枚举族第三项。形状 `AGENT_ACT_REWIND 2u`，`args` = 段号。
> ② **必须首块，且前缀可判定**（判第 k 块合法只需 `k == 1`）；**截断点不必记**
> —— 回执三行永远在 blob 尾部，截断点可由结构推出。
> ③ **收益是两笔账，我上一轮算错了**：**prefill 次数 N → 2**，这笔**与 k 无关**；
> 可回退那笔才与 k 相关 ⇒ 修正"最坏情形贵 2~3 倍"：贵的是输出 token（很少），
> 真正贵的是每轮重来的 prefill ⇒ **最坏也不亏**。
> 派生：`AGENT_ACT_BATCH = 4` **就是堆叠式段数上限**（先不扩）；**k 的分布今天完全没测，先测再推广**。
>
> **v1.14.20（同日，零代码）：新增 §4.18.17 + §3 第 46 条 —— 分档的轴不是参数量。**
> 用户问"本地小模型和 27B 不是一回事，要不要分档"。**要，但不按参数分。**
> 三件事被"大小"混在一起：**窗口**（限 N，算术）/ **守格式率 p**（限 N，且 `p^N`）/
> **前缀正确率 k**（只限回退，不影响 N）⇒ `N_max = min(窗口, 格式)`。
> 核心算术：`intent_ok` **原子**（`agent.c:1473`）⇒ N=4 时 `p=0.95→81%`、`p=0.80→41%`
> ⇒ 小模型不是"收益低"，是**段化根本起不来**（死在派发前，连 `#fail` 都不产生）。
> 反直觉：**p≈1 之后模型再大也不改善段化**（瓶颈转到任务难度）⇒ 27B 与更大可能无可测差别，
> 断崖在"守得住/守不住格式"之间。量化最伤长输出一致性 ⇒ **尾段漂移** ⇒ 该用 `N=2` 不是 `N=4`。
> 三个旋钮（`N_max` / `atomic_batch` / `rewind`）**默认位等于现状**，且应由 `p̂`/`k̂` 算出来。
> **测量顺序 p → N → k 不能反**：下一刀是 `stat_batch_rejected` / `stat_batch_ok`，不是 `#notrun`。
>
> **读法**：§1 是骨干对账的正本。**§4.12 之后除 §4.15.2 / §4.16~§4.18.14（含 KV 命中率观测缺口）外的一切（上下文树 / 公理升格 / 索引层 /
> 小模型整理工）都是旁支设计，没有一行落码** —— 它们量的是真实上下文，而回路里直到 2026-10-20
> 才有了第一个真实能力（`fs.grep`）。判断"能不能开始做"先看 §1.1，不看 §5。

## 0. 一句话

cxf = **C 之上的组件框架**（超高性能 / 白盒 / 分层上手）+ 上层 **agent 协调织物**
（tick × 四 phase）。判据一律是**"有没有真实调用方"**，不是"教科书上有没有"。
**LLM 的角色不预设**（规划者 / 裁判 / 算子都合法）；唯一的划线判据是
**决策必须落成数据，不能藏在控制流里** —— 正本见 `agent.md` §1（v1.9 修正）。
**回路已经能跑**：`make live ROOT=docs Q="…"` 接真 endpoint，模型自主调工具、
工具真读盘、结果回流、给出与 `docs/` 一致的结论（§4.16.3）。
**但它一次只做一件事**：`wait 100.0%`（§4.17）—— 单任务墙钟 = 轮数 × 单次生成时长，
吞吐锁死在 1/延迟。

## 1. 三层现状

| 层 | 内容 | 状态 | 正本 |
|---|---|---|---|
| **L0 地基 + 库** | 结构 13 件（arena / table / ring / str / sb / bitmap / buf / blob / namemap / csr / pqueue / vec / handle）+ 算法 6 个 + 契约（handle 世代与 class、phase、HARD/SOFT、allocator） | ✅ **待建 0 件** | `ds-lib.md` |
| **L1 运行时** | 注册表（三前缀枚举 / 稠密 id / 降级链 / 类型图）、world（tick × phase）、生成器（clang AST JSON → 描述符） | ✅ 三构建全绿 | `registry.md` / `type-layout.md` |
| **L2 agent** | 第一刀（INJECT/MATCH/EXECUTE/RECYCLE）、多轮闭环（`agent.action`）、信任天花板、目录渲染、**观测层三件**（停滞观测 / 审计器 / 终值 blob）、**协议层接入**（`agent_http` + `agent_llm` + `CapImpl.ctx/out_hint`）、**文本动作 + `system`**（小模型可跑）、**真实能力 6 个**（`fs.grep` 2026-10-20；`fs.write_new` / `fs.diff` / `fs.write_apply` / `fs.append` / `http.post` 2026-10-21）、**工具调用闭环**（`tools` 字段 + `tool_calls` 译回线格式 + 结果回流 `S'`，§4.16 / §4.16.1）、**装配预算**（`args_budget` + 尾部整条丢 + `#budget` 标记，§4.16.2）、**可执行回路 `agentctl`**（真 endpoint 实测，§4.16.3）、**标准 tool-calling messages**（blob 存完整调用记录 + 渲染成 assistant(tool_calls)/tool(tool_call_id) + 双层转义与解码器互逆，§4.16.4，2026-10-22） | ✅ 已落地 | `agent.md` §4~§6 / §10.7 / §4.10 / §4.11 / §4.15.2 / §4.16~§4.16.4 / §4.18 |
| **L3 分解器** | 任务 → 能力 DAG（神经符号，三档输出）；**拆分粒度判据已定**（§2.5：原子 ≠ 一次能力调用） | ⏸ **暂缓**（缺输入，非太难）；恢复前判据已经钉住，不用重新推演 | `l1-decomposer.md` |
| 上下文经济 | 树分层 / 两段式线性化 / 公理升格 / 注意力分差（§4.12~§4.15） | 📐 **设计已收敛，零代码**；下一步 = 闭环测拐点 `b*` | `agent.md` §4.12~§4.15 |
| 预算对比台 | `tests/bench_budget.c` + `make budget`：3 个检索候选并排量 `b*`/噪声 | ✅ **已落码**（最坏预算 85×、噪声 7→0） | `build/budget.csv` |
| **延迟仪器** | `tools/probe_latency.py` + `make probe`：K 档并发 × R 轮闭环，出 `build/latency.csv`（与 `make budget` 同族：产出曲线，不产出过/不过） | ✅ **已落码**（K=32 → 13.19 rps / 串行 20×，p50 1.34→1.88 s） | `agent.md` §4.17 |
| **可执行回路** | `tests/agentctl.c` + `make live`：`agentctl --root DIR [--diff] [--create] [--write] [--append] [--net HOST:PORT] [--budget N] [--rounds N] [--conc N] [--rpm N] [--trace F] < 问题`。真 key 跑通（模型自主调 `fs.grep`、真读盘、结果回流、给出正确结论）；**第二条轨迹（云端服务，2026-10-21）抓到 `fs.grep` 的 UTF-8 切字 bug 并修掉**（§4.16.4） | ✅ **已落码**（不进 `make test`：产出证据不产出过/不过） | `agent.md` §4.16.3 / §4.16.4 |
| **配额闸门** | `--conc` × `--rpm` 两个正交闸门（毫令牌桶，默认 0 = 不限）；`stat_quota_wait` / `[闸门]` 诊断行 | ✅ **已落码**（`test_quota` + `test_quota_gate`，四处变异验证） | `agent.md` §4.17.8 |
| **轮内 fan-out** | 一轮产出 N 条动作（头 5→9 字节，显式 `args_len` 自定界）；一次事务：先解完全部再派、`intent_ok` 预检、`pending` 只数 RESUME；`AGENT_FANOUT_MAX 8` 超限失败不截断。**顺手补上"三种结局各留一行"**：`#result … 31B` / `#result … 0B`（成功但空）/ `#fail …`（没成）—— 后两种改动前**都不写任何字节** | ✅ **已落码**（`test_fanout` / `test_fanout_note` / `test_fanout_gated` / `test_fanout_reject`，六处变异验证） | `agent.md` §4.16.1 / §4.17.9 |
| **标准 tool-calling messages** | v1.14.8 裁决的落码（框架零改动）：args blob 每轮多存**完整调用记录**（`#call`+入参、`#result`/`#fail`+正文，长度前缀自定界）；`build_request` 渲染成标准 messages（问题→user、调用→assistant(tool_calls)、结果→tool(tool_call_id)）；`tool_call_id` 渲染期编号 `c1/c2/…` **不进 blob**；`arguments` 双层转义与解码器**严格互逆**。同批修两个已披露问题：`#budget:` 标记不补分隔符、丢弃口径改整条记录 | ✅ **已落码 2026-10-22**（`test_convo_render` 9 用例含 round-trip 互逆 + 案例④连丢两条；11 处变异全红；三构建全绿；`make gen` 无漂移） | `agent.md` §4.16.4 |
| **安全边界** | L0 契约（接口窄）+ L1 调用准入（trust 天花板 / `chain_reachable`）+ **L2 参数准入（两条谓词：`resolve_in_root` 供 write_new / diff / write_apply / append 共用；`http_path_ok` 供 post —— 一条挡"写到哪"，一条挡"打到哪"，都是"根来自部署、路径来自模型"）**已有；L3 污点 / L4 OS 沙箱 / L5 可逆性兜底**零代码** | 📐 层已分，**两处有实现**（`agent.md` §4.18）；L4/L5 **不进仓库**（机械，随部署换） | `agent.md` §4.18 / §4.18.6~§4.18.10 |
| 真实能力（读） | `fs.grep`（`tests/agent_fs.c`）：真 open/readdir/lstat，经 tick 全流程，幂等可重跑 | ✅ **已落码并接进回路**（2026-10-20） | `agent.md` §4.15.2 |
| **真实能力（写）** | `fs.write_new`（`O_CREAT\|O_EXCL`）：目录里第一个**会改变外部状态**的能力。`realpath(父) ⊆ 写根` 的参数准入 + `EEXIST ⇒ DONE` + 写失败 unlink（路径存在 ⟺ 内容完整）+ 天花板 WRITE + `agentctl --write DIR` | ✅ **已落码 2026-10-21**（`test_fs_write`：单元 / 回路 / 天花板 / 半写，三处变异验证；**框架零改动**） | `agent.md` §4.18.6 |
| **真实能力（dry-run）** | `fs.diff`：LCS 行对齐 → `same` / `absent` / `diff` 块；`#eol` / `#coarse` / `#omitted` 三个标记写进输出；三个上限（字节 / 行数 / 块数）**都不是性能参数**；`trust = IO`（只读部署可只挂它）+ `agentctl --diff DIR` | ✅ **已落码 2026-10-21**（`test_fs_diff`：14 组单元 / 有界 / 回路一挡一放 / 零副作用，五处变异验证；框架仍零改动） | `agent.md` §4.18.7 |
| **真实能力（覆盖）** | `fs.write_apply`：目录里**第一个不可逆**的能力。失败必须停在"旧内容还在"那一侧 ⇒ **同目录临时文件 + `rename`**（`O_TRUNC` 会留下"半截新文件 + 旧内容已不存在"，而 `unlink` 那条逃生路线在覆盖场景下关闭）。内容幂等答 `same`（不改 inode）、覆盖**保留权限位**、一个动词接住 diff 的三种结局；`agentctl --create` / `--write` | ✅ **已落码 2026-10-21**（`test_fs_apply`：单元 / 半写留旧内容 / 权限位 / 部署两格，四处变异验证；**框架第三刀零改动**） | `agent.md` §4.18.8 |
| **真实能力（追加）** | `fs.append`：目录里**第一个"重复调用会真的多写一份"**的能力。不靠框架字段自证 —— 追加前读文件最后 `blen` 字节逐字节比，相同报 `same` 且一个字节不写（**判据是位置，不是"内容出现过"**）。不带 `O_CREAT`：不存在报 `absent`，创建是 `write_apply` 的 `absent` 那一格；`agentctl --append DIR` | ✅ **已落码 2026-10-21**（`test_fs_append`：单元 12 组 / 重跑不二次生效 / 只比尾部 / 不创建 / 部署两格，五处变异验证；**框架第四刀零改动**） | `agent.md` §4.18.9 |
| **真实能力（出网）** | `http.post`：目录里第一个**副作用落在我们世界之外**的能力，也是第一个**主动拒绝 `FULL`** 的能力（`FULL` ⇒ 框架把 exec 从头再调 ⇒ 对方收两次）。响应超限报 `#truncated` + `CXF_OK`，输出缓冲太小报 `RANGE`；`truncated` 由传输层标记（修掉"cap 满却按正常路径解析"的既有静默缺陷）；凭据只从 `ctx` 来（不入 args / 不回显 / 不进缓冲）；host·port 由部署定，模型只给 path；`agentctl --net HOST:PORT` | ✅ **已落码 2026-10-21**（`test_http_post`：7 组含请求体逐字节 / 环回只一个连接 / 6 种路径拒绝 / 截断 / 缓冲不足不重跑，三处变异验证；**框架第五刀零改动**） | `agent.md` §4.18.10 |
| 索引层 | 多颗粒度四条轴（文档/符号/交互/时序）+ 分工判据 + 锚点 | 📐 **设计落地，零代码**（§7.3） | `agent.md` §7.3 |
| 外部对照 | DialogMesh（原件 `DialogMesh-main.zip`，08-22 快照） | 已归档；**该学**：掩盖/暴露、覆盖率判据、注意力分差；**不学**：多树通信（C 里代价极高且已退化） | `dialogmesh-*.md` / `agent.md` §4.14~§4.15 |

**代码面**（2026-10-22 实测）：`include/cxf/` 21 头 · 1934 行 · `src/` 19 `.c` · 2516 行 ·
`tests/` 18268 行（手写 18008 + 生成 260；`test_agent.c` 4464 / `agent.c` 2394 /
`agent_fs.c` 1328 / `test_ds` 935 /
`agent_llm.c` 1176 / `test_llm.c` 1123 / `agent.h` 783 / `test_stress` 729 / `agentctl.c` 699 /
`agent_fs.h` 446 / `bench_budget.c` 377 / `agent_llm.h` 350 / `agent_caps.h` 304 /
`agent_caps.c` 252 / `agent_http.c` 239 / `agent_net.c` 172 / `agent_net.h` 125 /
`agent_args.h` 41）·
8 个测试二进制 + `bench_ds` + `bench_budget`（`make budget`）+ `agentctl`（`make live`）+ `probe_latency.py`（`make probe`）——
后两个都不进 `make test`：它们产出曲线与证据，不产出过/不过。
**代码总量 22718 行，其中内核 4450 行、agent 层 + 协议层 + 测试 18268 行** ——
比例本身说明重心在哪一层。**内核连续八刀零改动。**

### 1.1 内核成熟度：形状收敛，验证停在"单线程 + 剧本负载"

内核 5 件事逐项（**接口已定，不会再改签名**）：

| 职责 | 落地 | 缺口 |
|---|---|---|
| 内存 | `alloc`（唯一函数指针点）+ `arena`（chunked + 帧栈） | 只有 heap backend 一个（池 / 共享段 / 越界检测明确不做） |
| 标识 | `handle` = index 32 + gen 32，typed class 占 gen 高 8 位 | 无 |
| 存储 | `table`（稀疏集）+ `soa`（列式）+ `layout`（type-tree 展平） | 无 |
| 通信 | `ring`（SPSC，`head`/`tail` 各占一条 cache line，`_Atomic`） | **全仓库唯一用 atomics 的地方，却没有任何线程测试** —— 内存序未被验证 |
| 调度 | `world`（registry / phase / tick / 帧 arena / `phase_ns[]`） | 单线程顺序跑 phase（设计如此）；`cxf_module_unload` 有，但**服务与类型没有 unregister** |

**"差不多了吗"的准确答案**：接口差不多（§4.8 多轮闭环落地时内核**零改动**，只动 agent 层 —— 这是"内核能承载没预想到的用法"的强信号）；工程成熟度不满，最实的四条缺口是
① ring 无并发测试 ② tick 无并行 ③ **能力只能"插"不能"拔"**（`world.services` 与 agent 的 `cap_count` 都只增，`registry_sync` 的 `scanned` 游标只前进）④ ~~只有一个真实消费方，且它的能力实现全是 mock~~ → **真实实现已开出 6 个（fs 族 5 + 出网 1），而静态 bundle 里那 6 个仍全是 mock**（2026-10-21）。

> ③ 是**文档承诺与代码落差最大的一处**：多处写"能力热插拔"，实际能做到的是"热插"。拔需要删服务项 + 让游标失效 + 走 §6.3 不变式 7 的对称项（删边查孤岛），三件都没做。

**④ 的精确口径（别笼统说"全是 mock"，那句话不准确）**：

| 层 | 真 / 假 | 证据 |
|---|---|---|
| `agent_http`（socket / 请求行 / chunked / 响应解析） | **真**，真的开 socket、真的收字节 | `tests/agent_http.c` 239 行；`test_llm.c` 417 行对它做协议级断言 |
| `agent_llm`（请求体确定性 / JSON 提取） | **真**，且入参相同则请求体逐字节相同；**工具清单与 `tool_calls` 解码也已是真的**（§4.16） | `tests/agent_llm.c` 703 行；`agent_llm_build_request` / `agent_llm_render_tools` 都是纯函数 |
| **打过去的对端** | 测试里**假**（`LbSrv` 回放写死 JSON）；`agentctl` 里**真**（`CXF_LLM_URL` 指向真 endpoint，2026-10-20 首次跑通） | `test_agent.c:1520` `static const char json[]` 是回放桩；真跑的 trace 原本在 `build/trace*.txt`，**已随 `make clean` 丢失**（2026-10-21，见 §5 的教训条） |
| **静态 bundle 里 6 个能力**的 exec | 全员 mock（`cap_mock_price` 把 args 哈希成价格）；**真实实现 6 个（fs 族 `fs.grep` / `write_new` / `diff` / `write_apply` / `append` + 出网 `http.post`），6 个都**不进 bundle** | `tests/agent_caps.c:26` 起（假）/ `tests/agent_fs.c` + `tests/agent_net.c`（真） |

所以准确的说法分两句：
**测试里**骨架、协议、执行层都是真的，载荷此前全假，现在有了第一条真的；
**`agentctl` 里**连模型与端点都是真的 —— 于是"答不答对 / 调几次工具 / 会不会打转"
第一次成为可测的量（§4.16.3 的实测表就是它的第一批读数）。
模型那里仍有假的一格：`test_llm.c` 的对端是 `loopback.h`（回放写死 JSON），
它测协议，不测模型 —— 两件事分开是刻意的。

**⑤ 工具结果没有回流路径 —— 已补（§4.16.1，v1.7）。**
现在的准确说法是"**能调用、能真执行、结果回到发起调用的那一行**"：派生时若工具是终态
（`cap_acts[cid] == false`），原控制流条目**就地**改成续跑节点 `S'`（`status=BLOCKED`、
`pending=1`、`rounds+1`），工具结果的 `parent` 指向它 ⇒ 结果 append 进 `S'.args` ⇒
`pending` 归零 ⇒ 下一轮模型拿"原 args + 工具输出"再问一次。
"就地"这个选择消掉了一整类所有权问题：`args` 转移这个动作根本不存在，也就没有"谁 free、
失败怎么退回"。
> 当年那条根因记在这里留着：**控制流派生要"父节点消失"，数据流汇聚要"父节点存在"** ——
> 两个方向的需求顶在一起。§4.8 选了前者（正确，否则半成品会被当最终答案），
> 代价是工具输出失去默认接收者；补法是让 `parent` **只承担同轮数据流**，
> 而跨轮 lineage 继续由 `rounds` 承担（两者刻意是两个字段）。

### 1.2 库件的消费方审计（按 `include` 反查，2026-10-19）

**13 件里 8 件有真实调用方，5 件只被自己的测试 `#include`：**

| 件 | 真实调用方 | 在 agent 层的手写替代 |
|---|---|---|
| `arena` / `table` / `handle` / `vec` / `algo` / `csr` / `bitmap` / `ring` / `str` | ✅ world / service / type / soa / agent / blob / buf / namemap / algo | —— |
| `blob` | ❌ 无 | `agent.c` 自己一份 `cxf_table{ptr,len,cap}` 池（`blob_alloc` / `blob_reserve` / `blob_append_grow`，约 120 行） |
| `sb` | ❌ 无 | `agent.c` 的 `Out` + `out_mem/out_str/out_u32`（约 40 行） |
| `buf` | ❌ 无 | 被上面那份 `blob_reserve` 吸收（翻倍逻辑） |
| `namemap` | ❌ 无 | `agent_cat_id_n` 的线性 `memcmp` 扫描 |
| `pqueue` | ❌ 无 | 无替代，**也不需要**（MATCH 是 `cap_id` 直取） |

**结论不是"这 5 件该删"，而是三件不同的事**：

1. **`sb` 可以直接换掉 `Out`** —— 低风险，且给 `sb` 找到第一个真实调用方。（待做）
2. **`blob` 是接口缺口，不是浪费**：`cxf_blobpool` 只给 `view`（const）与 `append`/`assign`，
   **不交可写裸缓冲**（L5 保护），而 handler ABI 恰恰需要 `out` + `out_cap` 写进去。
   所以要么给池加一个明确的"可写区 + 跨增长失效"出口，要么让 handler 走 `sb` —— **这是设计决定，不是重构。**
3. **`pqueue` / `namemap` 违反了自己立的第三边界**（"没有真实调用方不进库"）。
   处置原则：**在 `ds-lib.md` 里如实标注"当前无调用方"**，并写明什么调用方会让它成立
   （`pqueue` = 跨 rank 按负载挑 rank；`namemap` = 目录规模上千后的名字解析），
   **不删也不假装在用**。

## 2. 文档地图

| 文件 | 行 | 管什么 | 什么时候读 |
|---|---|---|---|
| `agent.md` | 4284 | 上层运行时：执行模型 / 分发 / 切片 / **多轮闭环 §4.8** / **字节账 §4.9** / **上下文经济 §4.12~§4.15** / **工具调用 §4.16** / **可执行回路 §4.16.3** / **第二条真实轨迹与 UTF-8 切字 §4.16.4** / **同步 RPC 与并发度 §4.17** / **配额闸门 §4.17.8** / **轮内 fan-out §4.17.9** / **能力边界与安全 §4.18** / **目录形状 §4.18.4 / 语义在组合里 §4.18.5 / 第一刀 §4.18.6 / dry-run 是能力 §4.18.7 / 覆盖与 O_TRUNC §4.18.8 / 追加与尾部自证 §4.18.9 / 出网与永不 FULL §4.18.10** / **索引层 §7.3** / **小模型可靠性 §7.5** | 改 agent 层必读 |
| `ds-lib.md` | 169 | 库的正本：形状 × 生命周期、逐件规格、**明确不做的 7 项 + 触发条件** | 想加结构之前必读 |
| `l1-decomposer.md` | 1021 | 分解器算法路线 + 形态×档位双轴 + **§2.5 拆到哪一层停（原子 ≠ 一次能力调用）** + **§2.6 可逆性不是操作的内禀属性（`trust` 挡不住组合 ⇒ 需要污点）** | 恢复 L1 时读 |
| `registry.md` | 168 | 注册期三阶段那一米距离 | 动注册表时读 |
| `type-layout.md` | 215 | 类型树 / SoA / 生成器 | 动 `tools/gen_registry.py` 时读 |
| `harness-vs-graph.md` | 366 | 会话 harness 与图编排的四条并发路线 | 纠结定位时读 |
| `concurrency-snapshot-experiment.md` | 210 | 并发状态访问对照实验（草案，未落地） | 做快照方案时读 |
| `dialogmesh-review{,-v2,-blueprint-review}.md` | 1451 | 外部样本对照（prefix contract / 疑点三档 / 飞轮顺序） | 只在需要"别人踩过的坑"时读 |

## 3. 已定，不再讨论（列出来防重复推演；共 51 条）

1. 内核只做 5 件事：内存 / 标识 / 存储 / 通信 / 调度。日志 / 配置 / 统计 / 错误一律 SOFT。
2. 白盒优先：结构体公开、无 opaque pointer、热路径不用函数指针多态（改 switch 内联特化）。
3. 热路径零分配（显式 allocator + arena 帧）；**无回调**（显式 tick phase）；**无全局单例**（一切挂 `world *`）。
4. 三层分类：**结构**（拿掉它不自洽）/ **算法**（自洽但缺一种变换）/ **契约**（结构没事，用法失去保证）。
5. **没有真实调用方不进库。** 已实证：§4.8 落地**零新增结构**（`acts[4]` 定长、`cap_acts[16]` 用 bool 不用 bitmap）。
6. 三阶段纪律：装配期查找 → 固化期缓存 → 调用期零查找。度量用内核槽位 `service_find_count` / `type_find_count`，不自造计数器。
7. `vec` 是**增长策略的唯一实现**；**两个值必须一起变，就让它们同住一个结构**；**释放用的 size 必须是申请时存下的值**（不能事后从可变状态重算）。
8. string 三段路线：① schema 前移（首选）② intern ③ 规模上万再换哈希。**明确不做 SSO / 拥有型 string**。判据：**热路径上出现字符串操作 = 设计错误的症状**，能删掉的优先于能加速的。
9. **字节搬运不是瓶颈**（实测占 0.5%，差 2~3 个数量级）。要动的是**重复执行 handler**，不是 string。
10. `agent.action` 是**接口类型**（方案 D）；**控制流条目在 RECYCLE 不回收**（交接一行所有权）；**`parent` ≠ `rounds`**（同轮 fan-in vs 跨轮 lineage）；**动作里的名字是切片不是 C 串**。
11. 未加载模块在图里是孤立点 ⇒ `cxf_algo_toposort` 判全图与旧 Kahn 判 loaded 等价。**若允许边指向未加载模块，这个等价就破。**
12. 生成物只写表达式（`sizeof`/`_Alignof`/`offsetof`），**绝不写死数值**；生成物进版本库、生成器不进构建（`make gen` 手跑）。
13. **"成熟"的判据不是用例通过，是任意操作顺序下不静默错** ⇒ 模型对照随机序列 + 三构建同跑。
14. **观测层的判据是"判推进，不判完成"**：以完成为判据会把所有长任务误判成卡住，那种计数器上线即废。
    停滞阈值必须跟着业务上限走（`(AGENT_MAX_ROUNDS+1)×2`）而不是写死 —— 写死会在调大上限后变成误报源。
15. **有界可以，静默不行**：`AGENT_FINAL_MAX` 允许存在，但超限必须计数（`stat_final_lost`）。
    同理 `AGENT_ACT_BATCH` / `AGENT_MAX_ROUNDS` / `AGENT_RESULT_TRIES` 超限一律走失败路径 + 计数器。
16. **结构化停顿优先于行为化停顿**：A4（`pending` 必须等于活子项数）能当场判定的，
    不要留给"跑 K tick 没动静"去猜。前者是结构，后者是症状。
17. **能力实现不许读文件级全局**：端点 / 密钥 / 超时由描述符的 `ctx` 显式传入（`CapImpl.ctx`）。
    "这个 handler 连了哪里"必须是注册期事实，不是翻源码才知道的事。一个进程一个端点，
    多端点 = 构造两份描述符。
18. **输出长度不可预测的实现，起始容量在注册期声明**（`CapImpl.out_hint`）。
    容量不足触发的是**重跑**，而重跑的返回字节不保证与第一次相同 ⇒ 那是正确性问题不是成本问题。
    实测：同一份 700 字节响应，`out_hint 8192` 请求 1 次、`0` 请求 4 次，且起始容量不足可以
    把一次本可成功的调用变成 FAILED（四跳已接近 `AGENT_RESULT_TRIES = 5`）。
19. **文本动作的语法是"头一行 + 体原样"**，不是 JSON：`CALL|<cap>\n<args>` / `DONE\n<payload>`。
    理由是转义的必要性 —— 一旦要转义，读写两端就得有两份对称的解码器，不同步的表现是
    "某些参数被静默截断"。把"头"缩到一行之后体是纯载荷，转义的需求消失。
    解析器**不自己拼头**（走 `agent_act_encode` → `agent_act_decode`），所以布局只有一个正本。
20. **模型到动作的转换落在 handler 里，不落在运行时**（与 `ctx` 同构：谁知道背后的东西，
    谁负责）。于是 `CapImpl` 不必为"格式可靠性"加字段，RECYCLE 一行不改；而失败确实响亮
    （`FORMAT` ⇒ 条目 FAILED + `stat_failed`），缺的只是**归因**，那属于每实现健康度（§5.3）。
    三种错必须分开报：`FORMAT` 重试没用 / `RANGE` 设计边界 / `FULL` 唯一该扩容的一种。
21. **清单走协议、动作走文本**（§4.16）：工具清单必须结构化（`tools` 字段），动作表达保持文本
    （`CALL|<cap>\n<args>`）。判据是**两件事的消费者不同** —— 清单是模型每轮都要读的固定前缀，
    动作是我们要解码的一次事件。附带两条硬约束：① 每个工具只有**一个字符串参数 `args`**
    （否则解码器数量随工具数线性增长，违反第 19 条）；② `tool_calls` 必须译回同一份文本
    再校验，**下游零改动、解码器仍只有一份**。
    抓包实测补一个尺度：tools 定义 54–84 KB，是固定前缀的**最大单项，比 system 还大**。
22. **拆分单位是"语义闭环"，不是"运行时记账闭合"**（正本 `l1-decomposer.md` §2.5）。
    后者每个 row 自动成立（都有 `parent` / `pending` 归零 / 终值）⇒ 按它拆等于没约束。
    语义闭环三条：独立验收 / 独立重跑且代价可声明 / 副作用同生共死。
    拆分的下界 = **写操作的原子边界**，上界 = **目录里没有能力能整体承接**。
    **责任只能在分解期**：运行时的 `pending` 在子项失败时也递减（否则永远等不到 S'），
    所以它分不清"失败一条但语义仍完整"与"失败一条导致语义残缺" ——
    **`pending` 会掩盖分解错误，不会暴露它**。
23. **可逆性不是操作的内禀属性，是"恢复所需信息在不在系统里"**（正本 `l1-decomposer.md` §2.6）。
    判据一条：`可逆 ⇔ 存在逆操作，且执行它所需的信息在正操作完成后仍然存在`。
    ⇒ 读可逆 / 写自己创建的新路径可逆 / **覆盖与删不可逆**（旧内容已消失，除非有版本库·快照）/ 出网不可逆。
    三句流行说法都是错的：**"单行为安全"**（单个 `write` 覆盖配置就能让服务起不来）、
    **"删能复原"**（`rm` 在 git worktree 里可逆、在 `/tmp` 里不可逆 —— 那是存储系统的属性）、
    **"组合才有风险"**（组合的两种风险是"半完成"与"权限合成"，后者与可逆性无关）。
24. **`trust` 是能力级属性，而风险是数据级 / 目标级 —— 同一处根因，两种表现。**
    ① **挡不住组合**："读敏感 + 出网写 = 外泄"，两个能力各自都合法，数据流向仍然非法。
    **不加第四级 trust**（那还是能力级）；要的是**污点标记**（LOCAL 读出的字节不得进 IO/WRITE 的入参）。
    ② **挡不住"写到哪里"**：`CapImpl.trust` 是**常量**，而写同一个字节到 `docs/` 与写到
    `~/.zshrc` / `.git/hooks/*` / `Makefile` / `crontab` 是**延迟执行**，风险差好几个数量级。
    常量只能取最高级（于是天花板必须开到 WRITE = 门禁失效）或取平均（于是高风险的漏掉）。
    **解法不加新结构**：`ctx` 随部署来 ⇒ 一个 `fs.write` 描述符绑定**一个 root**，
    该 root 的信任级由部署声明；要写第二片根就注册第二个描述符，天花板自然挡住。
    **两者现在都零代码且不该建**：目录里没有出网写能力，也没有任何写能力 ⇒ 没有真实调用方，
    约束会写成"永远成立"从而永不被验证。触发条件 = **第一个写能力落地，同一个提交**里加。
25. **四层边界，只有两层该写在这份代码里**（正本 `agent.md` §4.18）。
    **分层不是优点，除非每层的违约能在这一层判出来** —— 一个"层"的全部内容就是
    **一行只用到本层信息的谓词**：`realpath(target) ⊂ root`（L2）、`taint(src) ⊆ allow(dst)`（L3）。
    三条推论：① 不能自己判定违约的"层"只是注释（"有安全意识"/"prompt 里写了"都不算）；
    ② **多层挡同一类 = 只算最内层**，各挡一类才是纵深（重复挡的那层测试永远绿，安全感是假的）；
    ③ **层的边界 = 谁负责的边界** ⇒ L4/L5 不进仓库不是不重视，是"主语不是我们"。
    L0 契约（模型表达不出来）/ L1 调用准入（表达出来但不许调）**已有**；
    L2 参数准入 / L3 数据流**归我们、零代码**；**L4 OS 强制 + L5 可逆性不进仓库**。
    **顺序是先 L2/L3、后 L4**：进程级沙箱对进程内的信息流是瞎的
    （`fs.read` 读出密钥、`http.post` 送出去，OS 只看得见 socket 被打开）。
26. **契约的来源必须比契约本身更可信。** 出处是 Codex 的 CVE-2025-61260（CVSS 9.8）：
    仓库里的 `.env` 把 `CODEX_HOME` 重定向到项目内 `.codex/` ⇒ CLI 自动加载并执行其中的
    MCP 条目，无审批。根因不是"解析有漏洞"，是 **trust is resolved at the config location,
    not at the config contents**。映射到 cxf：`registry_sync` 现在读的是**编译期 bundle**
    （`tests/agent_caps.gen.c`）⇒ 安全，但这是"恰好如此"不是不变式。
    **判据（注册期，不是部署纪律）：契约的来源必须在 workspace 的可写根之外。**
    "能力由谁定义"不能落进"能力能写的地方"。
27. **`ctx` 是隐式入参，凭据装进去就必须保证它没有任何一条路写进产出。** 触发条件
    （"第一个需要凭据的出网能力"）**已在 2026-10-21 兑现**，而兑现的方式**推翻了这个条目
    原来的措辞**，所以措辞要跟着改：`http.post` 的凭据**就在 `ctx` 里**（`HttpCfg.auth`，
    来自 `CXF_NET_AUTH`）—— 没有别的通道，"只装部署事实"这条在字面上守不住。
    改写后的口径按"**能不能漏**"判，不按"在不在"判，而"能不能漏"靠三个结构事实：
    ① 不从 payload 来（方言只有 `path\nbody` 两段，没有第三段可塞）；
    ② 不回显进收据（收据是 `<status> <b>`，与凭据无关）；
    ③ 不进输出缓冲（缓冲里只有状态码与响应体，凭据不参与拼接）。
    ⇒ **原判据（"ctx 类型里出现 key/secret/token 即拒绝注册"）是错的测试**：它拦住的是
    一个**合法部署**（凭据只能来自部署侧），而真正该拦的"凭据进 prompt / 进日志 / 进 KV cache"
    它一条也没看到。Codex 那件事真正说明的是"**隐式入参会漏**"，不是"隐式入参不许存在"。
    **残余缺口（没有闭合，如实记）**：三个"不"目前只由**代码事实 + 一条测试断言**
    （凭据不在 body、不在收据）保证，没有注册期谓词能判它。**下一个凭据能力落地时，
    要么把这三个"不"收成一条可复用的不变式，要么找出判不了的实例** —— 那才配写进宪法。
28. **目录形状是"条数 × 每条自由度"两个轴，不是"少而精 vs 多而全"**（正本 `agent.md` §4.18.4）。
    Unix 的位置是"**很多窄接口**"（正交 = 语义不重叠，不是数量少；POSIX 几十个工具）；
    PowerShell 的 verb-noun 反而是正交的显式编码。
    ⇒ **加新能力的正当理由不是"它能做一件新事"，是"它引入了一个新的自由度维度"** ——
    `fs.grep path` 引入了 path 这个维度（该加）；`fs.grep_todo` 只是 preset 的 pattern（是 alias，
    该沉进蓝图）。把"预设参数"当"新能力"就是目录膨胀而模型能用错的地方一个没少的病根。
    **第二笔预算**：条数线性推高**固定前缀**（4 个能力 `tools` 1477 B，真实抓包 54–84 KB，
    且在 KV cache 救不了的头部）⇒ 条数与自由度一样，只该花在"新维度"上。
    **两种味道在一起的方式是"在同一个能力内部"，不是"在目录里"** ——
    **实现可以复杂，契约必须窄**（`fs.grep` 实现 244 行，契约一个 pattern）。
    蓝图是窄接口的**后果**（窄 ⇒ 组合必然 ⇒ 需要声明/检查/复用），不是它的替代；
    **顺序是 L0 纪律 → 组合 → 蓝图**。
29. **出网能力的四条不变量**（`http.post` 落码时定，再想问就引这一条）：
    ① **永不 `FULL`** —— `FULL` 的框架语义是"再给一倍、把 exec 从头再调一次"，对出网就是
    **再发一次请求**（对方收两次、按次计费、副作用不可撤）⇒ 响应超限报 `#truncated` + `CXF_OK`，
    我方容器不够报 `RANGE`（宁可失败也不重发）。**契约的目的不是"让重跑安全"，是让重跑走不到。**
    ② **凭据的三个"不"靠结构而非检查** —— 不从 payload 来（方言只有 `path\nbody` 两段，没有第三段
    可塞）、不回显进收据、不落进输出缓冲。检查会漏，结构不会。
    ③ **收窄自由度代替黑名单** —— host·port 来自 `ctx`（部署事实），模型只给 path；与 `fs.*` 的
    "根从部署来、路径从模型来"是同一个谓词在两条轴上的两副面孔。黑名单挡不住 `//evil.example`
    这种（实测第一版就漏了：斜杠合法、`..` 检查不触发）。
    ④ **5xx 不映射成错误码**（`<status> <b>` 原样）—— "对方拒绝我"与"我没问出口"混成一件，
    下一步该做的事相反；而协议层的 `truncated` 由**产生处**标记（"body_len 恰好等于容量"与
    "body_len 是真实的全部"在能力层眼里一样，这个事实只能在产生处判定）。
30. **同族计数器只准有一个口径：凡是钱 / 出网 / 重试，一律按实际调用计**（A3，2026-10-21）。
    `stat_cost` × `stat_llm_calls` × `stat_exec_calls` 三件同口径，于是
    `stat_exec_calls − stat_executed` 的**差值**就是浪费量 —— 一个数同时回答
    "花了多少钱"和"其中多少是白花的"。**报"条目数"的计数器在这里一律是错的**：
    低报会给出"这个回路很便宜"这种看起来成立的结论（实测低报 2.7×）。
    配套两条：断言**钉差值不钉绝对值**（换 handler 后仍成立的才是不变式）；
    **判死一个字段用 grep 不用推演**（`CapRerun` 四轮没定案，一次 grep 给出"零行代码"）。
31. **按字节切的东西，切口必须落在字符边界上**（`utf8_clip`，2026-10-21，v1.14.7）。
    这是第 15 条"有界可以，静默不行"的第三个实例，且比前两个毒：前两个坏的**是数量**
    （`#truncated` / `#fail` 至少数是对的），这个坏的**是字节本身** —— `fgets` 在 511 处
    硬切，一个 3 字节汉字的引导字节进了上下文、后续两字节丢了，进请求体 JSON，
    宽宏大量的服务端照收、严格的直接 400，而能力层报 `rc=OK` 一个标记都没有。
    ⇒ **判据分两层**：① 超长行只给首段是可接受的设计（界），② 但切口必须退到最后一个
    完整字符边界（静默）。修法三条边界：不猜不修坏字节（引导字节非法按长度 1 放过）；
    病态输入（连续 4+ 续字节）原样返回，不因"修不了"把整行吃掉；只动切口不动行号规则。
    测试形态：**断言字节本身合法**（整串输出是完整 UTF-8 + 行内容长度精确等于 pre），
    不是只断数量 —— 这是本仓库第一个这类用例。同源未决项：`#truncated` 报行数而切的是字节。
32. **"我改了但行为没变"之前，先证明二进制真的变了**（2026-10-22，v1.14.9，本机沙箱实测）。
    文件写入 / `os.utime` / `os.remove` 都被 WorkBuddy 沙箱代理**延迟**：变异写进盘了、
    回读校验也过了，但 make 按 mtime 判断不重建 ⇒ 跑的仍是旧二进制 ⇒ **假绿**。
    同族三症状：还原后 make 不重建（变异留在二进制里，污染下一个用例）、touch 不触发重编、
    删 `.o` 不生效。解法四件套（`tools/mutate_check.py`）：写后回读校验 + `make -B` 强制全建
    + **二进制 sha256 前后必须变**（没变 = 没建进去，重试）+ 还原后自检。
    **判据**：凡结论是"改了没生效"，先证二进制变了再信；GREEN 先怀疑构建竞态，再怀疑测试空白
    （本轮一个变异两者都发生过：M5/M6 是竞态，M10 是真空白）。
33. **手数字节数必错，用程序自身输出反算校准**（2026-10-22，同一轮连错三处）。
    `TOK_05` 少数一个字符 ⇒ 记录 74 算成 73、`bytes_lost` 74 写成 75、断言头 `fs.grep 5` 应为 6。
    判据：blob/记录长度这类数，**先跑一遍让程序打印，再拿打印值写断言**；
    反过来用手算值写断言，红的时候分不清是实现错还是算术错。
34. **表达空间是"闭包"，不是各能力表达空间的和**（2026-10-22，v1.14.10）。
    `fs.write_apply` 单独看只是"改一个文件"；配上「`make` 读 `Makefile` / `git commit` 跑
    `.git/hooks/*` / `npm ci` 跑 `postinstall` / `pytest` 导入 `conftest.py`」就变成**写代码**，
    而**执行者不是我们**。⇒ 「沙箱强度匹配表达空间宽度」要按闭包算：
    ① 契约层准入看不见（谓词只答"在不在 root 内"）；② OS 隔离也挡不住写入（写入合法）。
    L4 的作用因此不是"防越权"而是**压爆炸半径**，在某些部署里是**准入条件**而非可选加固。
    同族两条：**默认拒绝改带执行位的文件**（`write_apply` 保留旧权限位是正确设计，代价是
    它能把已存在的可执行文件换成模型写的代码）；**可写面由部署声明**（可写子树，默认空），
    不用黑名单 —— 黑名单（`.git/`、`node_modules/`）永远漏。
35. **准入是"逐层合取"，不是"跨层取最小值"**（2026-10-22，v1.14.11）。
    默认形状 `天花板 = min(部署档, 模型档, 可回溯性, 索引判定)` 是错的：它让某一维的缺失
    **传播成所有层都不许**。只读层没有副作用，"可回溯"对它无意义 ⇒ 一个无关维度的缺失
    关掉了一整片能力。正确形状是每层一组合取式，`model_tier` 只出现在 `need(L) > 0` 的层
    （L0 读对任何模型档放行）。这是 §4.18.0「每层一行谓词」的第四条推论 ——
    **层怎么分**它讲了，**层的准入怎么组合**没讲，而默认答案恰好是错的。
36. **准入判据必须可复现 ⇒ LLM 不能进准入路径**（同上）。
    「可归因」的第一要件是"同一输入两次得到同一判定"。LLM 生成的拒绝理由不满足这条，
    于是"理由"退化成一段看起来很有道理的文本。LLM 只能出现在**非准入**位置（事后审计 /
    给模型的自查提示），产出是**证据**不是**判据**。
    ⇒ 这把既有的"LLM 只做 zero-shot 先验分类器"**收窄**了一次：先验可以做，先验不能当判据。
    同族两条：**索引版本要进收据**（`(能力名, bit, 索引版本)`，否则三个月后没人知道它在拒什么）；
    **命中不必然拒绝**（`SUS_EXEC_SURFACE` 拒绝；`SUS_VOLUME` 转配额闸门 = 资源型可等待；
    `SUS_SECRET_SHAPE` 只给产出打标 —— 拒绝它会误伤 `fs.grep` 命中一行含 `sk-` 的正常文档）。
37. **"只读"不等于"小权限"：读面宽度由 `root` 决定，不由能力决定**（同上，本轮自查发现）。
    `fs.diff` 给空 content 时**每一行都是 `-`**，输出即指定文件的全文（`agent_fs.c:697`）⇒
    只读部署挂 `--diff` 拿到的是**整库可读**，不是"差分摘要"。这不是漏洞（是 diff 的定义），
    但它与 §3-34 合起来给出对称的一条边：**读 × 出网 = 外泄**（`fs.diff` 读全文 + `http.post`
    发出，两个能力、零脚本）。⇒ **准入不能逐能力判，要判"这一对是否同时被授予"。**
    判据：描述一个能力的权限时，"能读/能写"这个动词不够，必须带**边界量纲**
    （读=root 路径集合 / 写=可写子树 / 出网=对端集合 / 执行=进程视图）—— 四者量纲不同，
    压不进一个 `CapTrust` 的序。**同一个 trust 值下面是不同量纲的边界，这是三档不够用的真原因。**
38. **条目该合并，但决定边界的是可逆性与收据，不是字节账**（2026-10-22，v1.14.12）。
    提案"给最强权限、越权就降级往复"方向对，但三处落点要挪：
    ① **不需要往复** —— `chain_pick`（`agent.c:278`）在分解期就按 `trust_max` 取第一个够得着的
    实现，**同一轮内**完成；往复只是花一整轮 LLM 调用去买框架免费做的事（且弱模型读不懂拒绝
    理由，会反复试同一个）。② **省的是卡片数不是权限**，而 `cat_count` 与 `cap_count` 共用
    一个 `CAP_MAX = 16`（`agent.c:215` / `:256`），**实现槽更紧**；且 `fallback` 是单指针
    （注册期不变式"每个能力恰好一个链头"）⇒ **一个弱档只能服务一条链** ⇒ 合并上限只有 1 张卡
    （`fs.write` = `diff`→`apply`）。③ **徽标 `script|llm,io` 只对强模型有信息量**，
    对弱模型是噪音 ⇒ `trust` 过滤不能取消，它就是"帮弱模型缩小选择面"。
    **字节账（实测，`agent_llm.c:535-556` 逐字面量算）**：一张卡固定 JSON 脚手架 **203 B ≈ 41%**，
    `in/out_schema` ~23%，`desc` 只占 ~16% ⇒ **减条目是唯一能省掉那 41% 的办法**，压文案只省
    一成六。~~我最初写的是"压文案比减条目省得多"，写完核一遍数据反过来~~ ——
    判据：**"少而精 vs 多而全"必须逐字节算到固定开销那层，靠直觉会算反。**
    但**能不能合不由字节账决定**，由第 39 条与可逆性边界决定；字节账只回答"合了值多少"。
    **合并的边界是"可逆性"，不是"语义相近"** ——「已存在时拒绝还是覆盖」是意图不是强度
    （做成参数就撞"加参数 = 新能力"那条）。
39. **条目可以合并，收据不能合并**（同上）。合并后落在弱档时收据是 `diff 16 15 +1 -1`、
    落在强档时是 `wrote n`，**两者必须保持可区分** —— 否则模型说"写这个文件"、我们只给了差异，
    它以为写成了，接着基于"已写入"做下一步 = 最坏的一类静默错。
    ⇒ **一个能力允许多个强度，当且仅当它的收据能说出实际落在哪个强度上。** 不满足时宁可不合。
    同族：§3 那条"我这次没做"必须能当场说清（靠收据，不靠重跑）。
40. **折叠（fold/unfold）改的是复杂度的阶，不是常数**（2026-10-23，v1.14.13）。
    提案"不只是省，是折叠 + 展开：工具不都被调用，多余的是开销；需要调用就展开，否则使用面不足"。
    平铺成本 = `轮数 × 能力数 × 卡字节`；折叠后 = `1 次展开 + 轮数 × 展开数 × 卡字节`
    （4 轮任务 21.6 KB → 4~8 KB）。**省的是乘法项**：一个只用 2 个能力的任务，平铺 11 个就是
    9 张卡的浪费，且每轮重付一遍。三条硬约束：
    ① **展开必须 append-only（单调、不回收）** —— 目录每变一次前缀就变一次，KV cache 全数失效
    （`agent_llm.c:493-499` 已写死）；与 args blob 的 prefix-stable 是同一条纪律。
    ② **前缀缓存边界是第一个要裁决的** —— tools 今天在进程启动时渲染一次（`agentctl.c:517`，
    static ⇒ 天然稳定）；折叠要求每轮重渲 ⇒ **稳定区只能放固定域名入口，展开出的叶子必须进缓存
    边界之后**，否则省下的字节用缓存赔回去。
    ③ **猜错工具名就是免费的展开请求** —— 折叠态下模型直接猜 `fs.write_apply`，未命中即它在告诉
    我们需要哪个域；拒绝理由从"错误"改成"该域已展开，下一轮可用"。⇒ 那次往复不是浪费，是折叠
    方案**唯一必要的一次往返**，且由模型真实意图驱动，比框架预测准。
    连带结论：**折叠不解除 `CAP_MAX = 16`，但它是扩容的前置条件** —— 上下文成本不再随能力数
    线性    增长后，cat 放到 64 才有意义（先折叠、后扩容）。与 §3-38 的合并**正交**：
    合并减"注册了多少"（解容量），折叠减"这轮用几个"（解上下文）。
41. **折叠省的不是缓存，是窗口与计费；缓存是折叠新增的成本**（2026-10-23，v1.14.14）。
    用户纠正："不是放在最前破坏前缀的，我们是放在最新的地方，这个是要考虑清楚的，
    否则我们省下那点缓存就白费了。"⇒ 三个资源必须分开，混成一个"缓存"会连"有没有省"都判错：
    **prefill 计算量**（缓存命中决定：平铺首次一次、之后全命中；折叠每次展开后重算一次前缀）/
    **窗口占用**（每轮实际 token 数决定）/**计费 input token**（token 数 × 单价，命中部分打折**不免费**）。
    ⇒ 折叠省的是后两个（乘法项），新增的是第一个（`O(展开次数)` 的一次性）。
    **判据：展开次数 << 轮数 ⇒ 净赚**（典型 轮数 4~8、展开 1~3）。且失效点选得巧：
    展开发生时正是模型还不确定要用什么的时候，那一刻前缀本来就没多大价值。
    两条已定的形状：① **"放最新处"不能在 JSON 字段层解决** —— `agent_llm.c:493-499` 已写明
    token 顺序由 chat template 定（模板总把 tools 渲染在 messages **之前**）、不由字段序定；
    必须在内容层：目录分两份，`tools` 追加式（给协议）+ 叶子进**最后一条 user 消息**（给模型看），
    与 §4.16「清单走协议、动作走文本」同构。② 三候选中选 **B**（追加式 + 文本一份）：
    A（叶子只走文本调用）会推翻 v1.14.9 刚落码的标准 messages；C（每轮全量重渲）丢掉 append-only、
    失效退化成 `O(轮数)`，三者最差。
42. **KV 缓存命中率是架构判据，但今天只守得住一半：确定性有测试，命中率零观测**（2026-10-23，v1.14.15）。
    已落地的六条不变式全在我们这边：目录按名排序与注册顺序无关（`agent.c:891`）、渲染是纯函数
    两次逐字节相同（`test_agent.c:389`）、同轨迹两次运行请求体逐字节相同（`test_agent.c:1554-1557`）、
    blob 是 prefix-stable append log（`agent.c:2264`）、世代只在真变时前进（`agent.c:514`）、
    schema 前移减少每轮可变字节。**缺口在另一半**：`AgentHttpResp` 只有
    `status/body/body_len/truncated`（`agent_http.h:43-62`）⇒ 引擎报的 cached tokens
    （`usage.prompt_cache_hit_tokens` / llama.cpp `timings.*`）被当不透明正文直接递给模型，
    框架一个 bit 都没计量。⇒ 为一条判据落了六条不变式，却从不知道它有没有生效。
    两条必须分开：**判据（我们守）= 请求体逐字节确定，可测已测**；
    **证据（引擎给）= cached tokens，口径不由我们定，只能做回归基线、不能做验收条件**
    （同族：LLM 不能进准入路径；买来的契约不是可观测事实）。
    ⇒ 每立一条架构判据问两句：**我这边守得住的那半有测试吗？引擎那边那半有读数吗？**
43. **堆叠式生成：段的边界必须是"前缀可判定"的；回退要拆生成/执行两轴**（2026-10-23，v1.14.16）。
    用户要的形状：一次产出多段、**错只影响后缀、前面依旧可用**、且**可以回退** ——
    同时拿到"整轮的少次数"与"轮次的可回退"。两条硬判据：
    ① **前缀可判定性**：段的边界必须落在"不看后缀就能判定合法性"的位置。代码已具备一半
    （`agent_action.h` A4「每块的结束位置由它自己的头决定」，v1.13 头 5→9 字节）⇒ 任意前缀合法。
    **反例**：端口类型匹配天生不是前缀可判定的（判第 k 步接不接得上要先知道第 k+1 步是谁）
    ⇒ 这就是 `pipe-plan` P1 选错层面的深层原因，不只是换层，是换**可判定性类别**。
    ② **回退拆两轴**：生成可回退（无条件，纯字节删除）/ 执行可回退（受可逆性限制）。
    回退点不能越过最后一个不可逆副作用的段；`rewind` 必须带收据说清"哪些已经发生了"。
    **断点（必须写明，否则会被按 Spark 语义误用）**：RDD↔段 / lineage↔派生 / checkpoint↔blob /
    分区重算↔回退只重发 k..N 四组映射都成立，但 Spark 的 recompute 是**确定性**的，
    我们的"重发"是**模型重新生成** ⇒ **不是 recompute 是 retry** ⇒ 只保证
    「不重复副作用 + 结果可对账」，**不保证最终一致**。
    ⇒ 回退粒度 v1 取**动作边界 = 段边界**（最细、最自然、零新参数），
    等 `blob_bytes` 峰值 × 回退重发字节量出来再谈合并。
    ⇒ 对 §4.18.13 的反哺：**生成可分段是折叠展开的前置条件** ——
    生成整块不可分 ⇒ 展开只能发生在块边界 ⇒ 折叠粒度被生成粒度锁死。
44. **失败回执：位置归运行时，归因归模型；只报过去时，不报计划**（2026-10-23，v1.14.17）。
    用户问"反馈给 llm 哪些成功了、得到了什么、哪里开始失效"。核完代码四条：
    ① **"哪里第一次没成功"运行时可判（`rc`+`cap_id`，可复现）；"哪里开始错"只有模型能判**
    —— 静默错误里第 3 段把路径写错、第 2 段"成功"但结果已错、第 4 段才失败，
    运行时看到的是"第 4 段失败"，永远说不出"第 3 段开始错"（**运行时不判语义，也不许进归因**）
    ⇒ **运行时给下界，模型给上界**。
    ② **反馈的格式在教模型怎么改**：前缀已是 `#result`（事实）⇒ 模型自然只写后缀；
    散文式反馈 ⇒ 模型整篇重写。**想让"错只影响后缀"发生，反馈必须先长成堆叠的形状。**
    ③ **`#fail <cap>` 今天是真实缺陷，不是可读性问题**：`recycle_tick` 倒序遍历
    （`agent.c:2163`）⇒ blob 记录是**派出序的倒序**，而同名能力两条动作一成一败时
    `#fail <cap>` 无法配对，且"配对靠顺序"这个隐式契约从没测试钉过 ⇒ 必须带 `seq`；
    `err` 也必须带（`FORMAT`/`RANGE`/`FULL`/`DENIED` 四种错的下一步动作**相反**，
    今天模型只能盲试）—— 这是既定判据「三种错分开」的兑现点。
    ④ 新增只需三行共 **53 B**（`#fail` 28 / `#notrun` 12 / `#rewind_min` 13）；
    对照：三行"逐段成功清单"**也 53 B 但信息更少**（无位置配对、无错类、与 `#result` 重复）
    ⇒ **报清单是同样字节买更少信息。**
    **两条判据**：**回执只描述已发生的事实，不描述计划** —— 总数/剩余/进度在模型重写后缀时
    立刻失真，所以回执必须是"过去时"；**位置归运行时，归因归模型**，两侧都不越界。
    配套三条：失败**短路**（继续跑 = 白花钱 + 可能产生副作用 + `#notrun` 连续后缀消失，
    但这只对串行段成立 ⇒ **管道语义 = 串行是前提**）；`#rewind_min` 由**逐能力可逆性**算
    （`CapTrust >= WRITE` 只是近似：`fs.write_new` 可逆、`fs.apply` 覆盖不可逆）；
    报"得到了什么"只载入**失败段的输入邻域**（上游 1~2 段全量 + 更早各段收据），
    且**只有段化之后"邻域"才可定义**。
    **Spark 第二个断点**：第一个是 retry ≠ recompute（第 43 条）；第二个更致命 ——
    **它的 lineage 由调度器按真实依赖构建、可信；我们的 lineage 是模型声明的、可能一开始就错**
    ⇒ Spark 里"重算失败分区"是充分策略，我们这里只是**下界**。
    **代码缺口**：blob 只能追加（`blob_append_grow`），回退要换掉尾部几行 ⇒ 需要"截断"原语；
    不必新造 —— 预算那套「整条丢弃」（`agent.c:2251-2271`）已是**"截断到记录边界"的只读版本**，
    而截断必须对齐段边界（又一次落到 A4 自定界）。
45. **`rewind` 是第三个 kind，不是能力；且它必须是首块**（2026-10-23，v1.14.18）。
    用户判断"这可能是第一个有别于这些 agent 的核心优化"。三条：
    ① **控制流不是能力**，判据是四条谓词 —— 会被拒绝吗 / 会失败吗 / 有输出吗 / 占信任量纲吗。
    `rewind` 四条全否（越界是**准入**不是执行失败；它不产出、不碰世界）
    ⇒ 套不上 `CapDef` 也不需要套 ⇒ **不占 `CAP_MAX` 那剩下的 5 个实现槽**。
    决定性论据：**CALL 与 DONE 本来就是控制流**（派发 / 终止），REWIND 只是同一枚举族的第三项
    —— 这不是往线格式塞新东西，是补齐一个本来就该有三项的枚举。
    形状 `AGENT_ACT_REWIND 2u`，`args` = 十进制段号，文本 `REWIND|3\n`（同 `CALL` 一样一行无转义）；
    A2 从"只有两个值"改成三个 —— **闭集是对的，"两个"这个数会变**。
    ② **必须首块，且这条校验是前缀可判定的**：判第 k 块是否合法只需知道 `k == 1`，不看后缀。
    对照反例：`pipe-plan` 的端口类型匹配要**先看第 k+1 步**，所以它做不了段边界。
    落点现成（`inject_actions`「第一遍：只读，不改」，`agent.c:1436`）：与"最后一条坏掉整批不派"
    是同一遍扫描里的两条结构断言。
    **截断点不必记** —— 回执三行永远在 blob 尾部 ⇒ 截断点 = 删掉尾部所有非 `#call`/`#result`
    记录，**可由结构推出**，不必退化成字段。推论：`#fail` 之后不许再追加任何东西，否则这条推不出来了。
    ③ **收益是两笔账，我上一轮算错了**：**prefill 次数从 N 降到 2**
    （逐步式每段一次请求、上下文递增 = `O(N²)` token；堆叠 = 1 次生成 + 1 次重发），
    **这笔与"第几段失败"（k）无关**，只要 N ≥ 3 就净赚；可回退那笔（不重复副作用 + 不重写已对段）
    才与 k 相关。
    ⇒ 修正上一轮的悲观结论（"k 集中在开头时可能贵 2~3 倍"）：**贵的是输出 token，而它很少**；
    真正贵的是每轮重来的 prefill ⇒ **最坏情形也不亏**。同族于 §4.18.14 那次：
    **混资源比算错数更常见。**
    **派生两条**：`AGENT_ACT_BATCH = 4`（`agent.h:92`）**就是堆叠式的段数上限**（先不扩，
    扩了会让每轮提示词与派发宽度一起涨）；诚实边界 —— 这形状要求"一次产出多段且自洽"，
    弱模型最弱在此 ⇒ **判据 `E[N-k] > 0` 且 N ≥ 3，而 k 的分布今天完全没测 ⇒ 先测再谈推广。**
    **2026-10-23 已落码（v1.14.19）—— 但只落了仪器，没落结论**：
    `WorkItem.seq`（1 基，最后一列，既有列号不变）+ `inject_derive(..., seq)` 在**派生点**赋值
    + `#fail <seq> <cap>`（`0` = 单条派发，一种格式）+ `stat_seg_hist[] / stat_fail_seq[]`
    + `agentctl` 的 `[seg]` 读数行。
    真实跑通（stub 对端 → 真 HTTP / 真 `tool_calls` / 真 `fs.grep`）：`#fail 2 fs.grep` **排在**
    `#result fs.grep 0B` **之前**（倒序回收，第一次有真实字节证据）；读数 `n: 2=1 | k: 2=1 | E[N]-E[k] 0.00`。
    **三处变异全红** + 本仓库**第一条顺序断言**（`pos_of`）。
    未落：`err`（要 `WI_FAILED` 带错误类别）/ `#notrun`（要短路）/ `#rewind_min`（要逐能力可逆性）。
    ★ 一次跑出 `E[N]-E[k]=0` 恰好说明**单跑没有统计意义，要的是分布**。
    ★ 顺带纠正上一版一句过强的话："`#fail` 无法指认是哪一条"是错的 —— `#call` 与结局
    紧挨着，能指认哪一条；**丢的是"第几段"**。两个说法指向的修法不同（改配对 vs 加 seq）。
46. **段化分档的轴不是参数量，是"守格式率 p"；且损失是 `p^N` 超线性**（2026-10-23，v1.14.20）。
    用户提出"本地模型过小，和 27B 不是一回事，要不要分档"。**要分档，但别按参数分。**
    三件被"大小"混在一起的事，处置完全不同：
    **窗口**（限 N，纯算术）/ **守格式率 p**（限 N，且 `p^N`）/ **前缀正确率 k**（**只限回退，不影响 N**）
    ⇒ `N_max = min(窗口, 格式)`；回退开关由 k 定。
    **算术是这条线的核心**：`intent_ok` 是**原子**的（全合法才派，`agent.c:1473`）
    ⇒ N=4 时 `p=0.95 → 81%`、`p=0.80 → 41%` ⇒ 小模型不是"收益低"，是**段化根本起不来**
    （死在派发之前，连 `#fail` 都不产生，`stat_failed` 里看不出是哪一类）。
    **反直觉推论**：p 接近 1 之后，模型再大也不改善段化 —— 瓶颈从"能不能产出多段"
    转到"前缀对不对"，后者取决于任务难度而非参数量 ⇒ **27B 与更大可能没有可测差别**，
    断崖在"守得住/守不住格式"之间（≈本地 ≤8B / 量化后那档）。⚠️ 是假设，可测且不需任务成功。
    **量化的伤害路径具体**：最伤长输出一致性 ⇒ **尾段漂移** ⇒ 量化模型该用 `N=2` 不是 `N=4`；
    可测形式：同模型跑 N=2 / N=4 比 `stat_fail_seq` 的形状（集中后半 = 漂移；形状一致 = 整体难）。
    **一个当下的张力**：原子性对小模型**有害**（"3 对 1 坏"→"4 全不派"）。
    A（降到 N=2，零代码）先做；B（部分应用 + `#dropped` 收据）只在 `p̂∈[0.7,0.9]` 时做；
    **C（运行时替模型切分）永不** —— 同族于「运行时不能进归因」。
    **三个旋钮**（`N_max` / `atomic_batch` / `rewind`）**默认位必须等于现状** ——
    否则引入段化会悄悄改掉既有部署；且应由测量的 `p̂` / `k̂` **算出来**，不是被人调出来。
    **测量顺序不能反：p → N → k**（p 低则产生不了批次，测 k 是测空集合）
    ⇒ 下一刀的仪器是 `stat_batch_rejected` / `stat_batch_ok`（`agent.c:1473` 那一个分支），
    **不是** `#notrun` / `rewind`：它便宜、有 endpoint 就能测、且不需要任务成功。
47. **观测量与语义要分开处置：错误码可以归并，读数不能归并**（2026-10-23，v1.14.21）。
    这一条是第 46 条那句"下一刀的仪器"落地时**跑出来的**，不是想出来的 —— 三处新判据：
    **① `E[N]-E[k]` 不是 `E[N-k]`。** 它除的两个分母不同（`E[N]` 除全部批次，
    `E[k]` 除**有失败的**批次），且方向恰好反：失败率越低这个差越大，"只失败一次"
    会看起来像"能省很多段"。`agentctl` 与探针**都**印过这个数（两处都犯过错）。
    修法：**逐批配对**；一个进程里只有一批时相减才是精确值 ⇒ `agentctl` 在 `nN==1`
    印精确 `N-k`，多批时明说"这里算不了"并把配对交给探针（探针把"N 不唯一"的 run 单列）。
    **② 「进程崩了」与「模型一条都不发」都是零尝试，处置相反** —— 一个查端点、一个改提示词。
    合成一句"没有任何产出尝试 ⇒ 先改提示词"会把人送去改白改的地方。
    **③ 非 2xx 一律归 `FORMAT` 是对的，把 `status` 也抹掉不是。** 归并错误码是为了
    不把重试策略塞进协议层（`agent_llm.h` 文件头的边界）；抹掉状态码则是把唯一能区分
    "凭据错 / 被限速 / 对端抖动"的事实扔了 —— 而这三者下一步动作完全相反，错判的代价是
    **"以为模型不肯分片"**。⇒ `AgentLlmCfg` 加 `last_status` / `last_rc` 两个**观测量**
    （在判 2xx **之前**写下），`chat_impl` 拆成"执行层 + 唯一写回点"（否则加第 7 条 return
    时必漏），**签名去掉 `const` 是刻意的**（留着再强转会让人以为它无副作用）。
    判据：**码合成一个，事实不能不留** —— 同族于"A5 混资源"与"低报的计数器比没有更坏"。
    **实测五档各自打对**：`http 0/io` · `401` · `429` · `503` · `200+format`；
    探针四条分支靠四个 `--scenario`（fail-last / fail-first / ok / idle）点亮 ——
    **一条剧本只点亮一条分支，没跑到的分支等于没写**（M10 全绿是因为从没被跑到）。
48. **测"愿不愿意分段"时，题目里不能出现段数**（2026-10-23，v1.14.22，第一次真实读数）。
    上一轮所有 `N=2` 都来自我题目里那句"**一次给出两个查询**"。同一批模型换成
    "尽量一次查完"/"这几个都查出来"之后给出 **1 / 4 / 6** ⇒ 那个 2 量的是我的指令。
    **读到 N 之前先读题目。** 同族于"判据必须可复现"：题目里写死了答案，读数就只是回声。
    同时被真实端点证伪的四处诊断，错误是同一个：**把 status 当判据**。
    `0+FULL`（请求体超 `REQ_CAP`）/ `200+RANGE`（段数超 `FANOUT_MAX`，不是模型不守格式）/
    `200+OK`（那条是成功的） / `404`（模型名不在分组，不是路径错；路径错的典型是 `200+HTML`）。
    ⇒ 判据 = **(status, rc) 二元组**：`rc` 是我们的结论，`status` 只是对端的态度。
    **`stat_batch_bad` 曾低报**（低报第三例）：超 `AGENT_FANOUT_MAX` 的拒绝在 `agent_llm`
    内部就返回 `RANGE`，**不经过 `intent_ok`** ⇒ 三个计数器一个没动 ⇒ 印"没有任何产出尝试"。
    模型明明产出过、被我们拒了，读数却说它没尝试 —— 丢掉的恰好是"要不要抬上限"的唯一证据。
    **两个上限已成真实瓶颈**：`REQ_CAP` 16KB（4 段 grep 结果回填即爆）、`FANOUT_MAX` 8（9 段被拒）。
    附纠正：`AGENT_ACT_BATCH=4` 是**每 tick 执行容量**，实测 n=6 正常派发（分两 tick）；
    批的解码上限是 `AGENT_FANOUT_MAX=8`，两个数此前一直混着说。
    ★ **k 仍无样本，且不是采样不足**：只读族（幂等、参数宽松、**零命中合法**）几乎不产生
    可定位的执行失败 —— 让模型读不存在的文件，它改用 `fs.grep`，而 0 命中是合法结果
    （`executed 4 failed 0`，两 rep 复现）⇒ **在只读族上谈"回退省几段"是拿空集合算期望**；
    k 要有读者，前提是先有写族那种"会失败且失败有位置"的能力。
49. **失败短路的代价不在"多跑一段"，在"决策被推给模型"**（2026-10-23，v1.14.23，写族实测）。
    上一轮说"k 要有读者，前提是先有写族"——**同一天被兑现**：把 `fs.write_apply` 打到不存在的
    父目录，`k` 立刻有了三个样本（`k=1 / 1 / 2`，单批那次 `N-k = 1` 精确）。
    但比 `k` 本身更值钱的是**同一批收据里的两行并存**：`#fail 1`（seq 1）与 `#result`（seq 2）
    ⇒ 第 1 段失败后第 2 段照常执行，且落盘字节可核对（`a.c` 确实被改成 43）。
    ⇒ 今天模型拿到的事实是"两件事都做了、一件失败"，**"哪件其实没做成"要它自己推**。
    run C 的轨迹把这笔账记下来了：为搞清 `nodir/z.c` 为什么失败，它花了 **3 次调用**
    （`fs.grep` → `fs.grep .` → `fs.diff`），而"父目录不存在"**运行时那一刻就知道**。
    ⇒ `err`（`WI_FAILED` 带错误类别）的价值第一次有量级：**省 3 次调用**，不是"少一句话"。
    边界不提：完整归因仍归模型（§4.18.15：位置归运行时、归因归模型），
    但"父目录不存在"属于**运行时已持有的既有事实**，不是语义判断。
    **推论一（`k` 的可信性来自字段不是顺序）**：`#fail <seq> <cap>` 的 `seq` 是派发时写进
    `WorkItem` 的座位号，与回填文本里排第几无关（三种顺序都真实存在，`agent_types.h:51`）。
    ⇒ 若哪天 `k` 变成"数到第几个 `#call`"，这份读数立刻作废。
    **推论二（`p̂` 高不等于给得宽）**：同一句任务三次跑出 `N=2 / 2 / E[N]=1.25`。
    `p̂` 只说明"给的都合法"，不说明"肯一次给几段"。⇒ 分档定 `N` 必须 reps；
    "读数之前先读题目"再下一层：**读完题目还要问"这个数在重跑下变不变"**。
50. **观测字段的价值要分"被读到"与"改变行为"两件事记**（2026-10-23，v1.14.24，`err` 落码）。
    `#fail <seq> <cap> <why>` 上线后，模型确实读了新字段 —— 收尾措辞从"写入失败（`#fail 1`）"
    变成"写入失败（**IO 错误**）"。但**它仍然 `fs.grep` + `fs.diff` 各探一次**，
    只比上一跑少 1 次调用（4 vs 5）⇒ **我上一轮预测的"省 3 次调用"被这一跑证伪**。
    根因不是字段没写对，是**粒度不对**：`io` 说的是"哪一侧出错"，
    而模型要的是"为什么"（父目录不存在）—— 后者只有实现知道（errno）。
    ⇒ 判据①：**"读数进了上下文"与"读数改变了下一步"是两件事，必须分开报**；
    只报前者会把一个观测升级说成一次收益。
    ⇒ 判据②：观测的粒度停在**运行时能确定的那一侧**是对的（归因归模型，§4.18.15 同源）。
    想把"为什么"也给出去，就得动 `CapImpl.exec` 的签名 —— **先不建**：
    收益是 1 次调用/失败，代价是 12 个实现改 ABI。触发条件：探查类调用
    （`grep`/`diff`/`ls` 指向同一路径）占失败次数的比例持续 > 1。
    ★ **上面这条"只能动 ABI"当场被自己查代码推翻**（同日，追问"LLM 会不会问为什么、加剧用量"时）：
    信息链是 `errno → rc → why → 模型`，而 `agent_fs.c` 里**每一个** `open/lstat/realpath`
    失败都 `return CXF_ERR_IO` —— 15 个 errno 在**第一跳**就塌成一个码。
    ⇒ 我在第三跳加六个词，**漏斗在下游没有任何意义**。判据③（新）：
    **"下游加词"之前先看"上游有没有把信息扔掉"** —— 观测宽度的瓶颈通常在漏斗，不在管道末端。
    便宜的那条路在实现里：`ENOENT` 单独映射成 `CXF_ERR_DEP`（一个 `errno` 分支、零新增结构），
    先当**实验代理**跑 2~3 reps，看模型是否少探一次；它证明了"给事实有用"，再讨论
    要不要新增 `CXF_ERR_NOENT` 让它转正。
    结构侧三条（都进代码）：① `WorkItem.err` **追加在末尾**——第一版放在 `status` 旁边，
    被 `test_types` 的"既有列号不变"契约挡下（语义要同表、布局要追加，两者不冲突）；
    ② 写入口从 6 处收敛成 `item_fail()`，因为 `status`/`err`/`stat_failed` 是同一件事的
    三个投影，"同住一个结构"要推进到"同一个入口"；
    ③ `err_word` 未知值返回 NULL 让调用方印 `e<num>`，`CXF_OK` 印 `?` ——
    兜底成 `"?"` 会让"枚举加了值、表没跟上"变成一句**正常**回执。
    ★ 新断言的最有价值一条是**反断言**（`!fs_has(… "#fail 2 fs.grep ?")`）：
    正向断言只证明"对的那条写对了"，反断言才抓"别处漏设"（M2 变异红 2 处，其中一处就是它）。
51. **工具面的开销不在"放哪"，在"改的时机"**（2026-10-29，v1.14.25，两次实测）。
    用户的反驳把一条判据改对了：**改 `tools[]` 不是"KV 命中率归零"，是"一次全量 prefill"** ——
    改完新前缀照常被缓存。所以问题不是"能不能改"，是"这次改动值不值一次 prefill"。
    算术：prefix ≈ `tools 2803 B + system 91 B + 问题 209 B ≈ 3.3 KB`；一个工具 ≈ **250 B**
    （203 B 脚手架 + desc）⇒ 要把一次 prefill 赚回来，新增工具得在 **≈13 轮**里被用到。
    一次会话 4~8 轮 ⇒ **单会话内晋升几乎永不划算**；常驻集只能按**跨会话复用率**定。
    ★ **冷窗口（长空窗）只是必要条件**：它让"那一次 prefill"变便宜，不能让单会话内晋升变划算。
    ⇒ 推论一：**折叠的展开落在后缀，一次都不改 prefix**（`tools[]` 在 prefix 上，展开在 suffix 上）。
    ⇒ 推论二（实测）：`tools` 只声明 `fs.grep`、`fs.write_apply` 只写在正文里，模型**直接发出一个
    未声明的 `tool_call`**（args 连 `\n` 都对）⇒ 折叠可行；但这条依赖**对端不校验 name**
    （严格实现会 400），属于买来的契约 ⇒ 只能当证据，落码必须**明示 `CALL|` 语法**。
    ⇒ 推论三：**"运行时自增长"只剩两层 —— 组合（配方）与折叠（说明）**。"写新能力"要编译，
    且 `resolve_in_root`/`path_shape_ok`/`within` 全是 `static`（新文件用不上，只能复制，
    而**安全边界最不该有两份**）⇒ 那一层是**提案**（人/CI 合入），不是热加载。
    ⇒ 推论四（劝退数据）：让它写 80 行 C 的 `CapImpl.exec`，三次尝试 = 180 s 超时 / 连接被拦 /
    **21 分钟未返回**（人工中止）⇒ 长输出在这条中转链路上**取不回来**。要下"模型写不出"的结论，
    得先换一条能返回长输出的通道。

## 4. 未决

### A. 现在挡路（6 条；A2 / A3 / A4 已清）

| # | 事项 | 挡什么 | 状态 |
|---|---|---|---|
| A1 | **result 容量策略**：`CapRerun` + `out_max`（C 方向 + 3 条注册期不变式） | LLM 一次逻辑调用被计费 4 次、且重跑可能返回不同字节 | ⚠️ **一半已落**（`out_hint`）；**另一半 2026-10-21 判死**：`CapRerun` 零行代码，唯一候选读者 `http.post` 已拒绝 `FULL` ⇒ 不再建（`out_max` + 不变式 9~11 保持"未落码"记录，触发器改为"出现输出不可预测**且**必须重跑的实现"）。**注：被计费 4 次那件事已由 A3 变成可观测的账（cost 445/205）** |
| A2 | ~~观测层三件~~ | ~~不收敛不可观测~~ | ✅ **已落地 2026-10-19**（`agent_observe` / `agent_audit` / 终值 blob） |
| A3 | ~~**`stat_cost` 口径**：按条目 vs 按实际调用~~ | ~~两个"钱"代理互相矛盾~~ | ✅ **已落地 2026-10-21**（v1.14.6）：统一成按实际调用，与 `stat_llm_calls` / `stat_exec_calls` 同口径；"改名说明不计量级"那条候选被否（`cost` 在路由与投机政策里是量级）。实测 205 → 445，差 240 = 扩容重跑 3 次 × 80；断言钉差值不钉绝对值（`test_wire`：同一结果两次运行 `b.cost − a.cost == 3 × 90`） |
| A4 | **轮内 fan-out**：一轮里允许多个工具在飞（`pending = N`；解码器不再丢 `tool_calls[1..]`） | 单任务墙钟 = 轮数 × 延迟，**这是唯一能减轮数的杠杆**（3 轮压成 1 轮 = 3×）；也是异步的前提形状 | ✅ **已落地 2026-10-21**（§4.17.9）：头加显式 `args_len`（5→9）使块自定界、N 块首尾相接；本轮动作 = 一次事务；`stat_fanout_kids` 报真实宽度。四格测试 + 四处变异 |
| A5 | **异步能力 ABI**（submit / poll / cancel）+ **配额槽**：并发度 = `min(demand, quota)`，`quota_source` ∈ {`FIXED`, `WATERMARK`, `AIMD`}（§4.17.7） | 多任务吞吐锁死在 1/延迟（实测串行 0.657 rps vs K=32 的 13.19 rps） | ⚠️ **ABI 未落码**；**前置 = A1 + A4**：没有多个在飞就没有多路；超时重试 = 重跑 ⇒ 幂等必须先成契约。**其中"配额"已落地**（§4.17.8：`conc_max` × `rpm`，默认不限）；**`demand` 侧现在可测了**（§4.17.9 的 `stat_fanout_kids / 轮数`）—— 宽度恒 1 时 submit/poll 无处可用，这正是 A5 的触发判据 |
| A6 | **段化（stacking）余下三格**：`err`（`WI_FAILED` 带错误类别）/ 失败**短路** + `#notrun` / `#rewind_min`（逐能力可逆性）+ `AGENT_ACT_REWIND 2u` | 段化只落了仪器（`seq` + 两个直方图，v1.14.19），**收益仍是假设** | ⚠️ **未落码，且顺序不能反**：三者各自卡在一个未验证的前提上（`err` 卡在"错误类别能不能从 `execute` 传到 `recycle`"、`#notrun` 卡在"短路后同批最多一次失败"、`#rewind_min` 卡在"可逆性是不是一个有读者的字段"），捆在一起落，红时分不清谁错。**触发顺序**：先跑 k/N 分布（有 endpoint 之后）→ 若 `E[N-k] > 0` 再落 `err` → 再落短路 + `#notrun` → `REWIND` + `#rewind_min` 最后。**2026-10-23 v1.14.21：仪器侧已齐**（`tools/seg_probe.py` 批量聚合 + `tools/seg_stub.py` 四种剧本 + `[batch]` 三格 + `[llm]` 五档失败诊断），桩上四条分支全跑过。**v1.14.22 真实读数已到手**（云端服务，三模型）：`p̂=1.00`、N=1/4/6、**k 仍无样本**。
    ⚠️ **k 的触发条件被这一轮改写了**：原来写"先跑 k/N 分布"，但实测 k 在**只读能力族上造不出来** —— 零命中是合法结果，格式/上限的失败又都停在派发之前。⇒ 要测 k，**先得有写族那种"会失败且失败有位置"的能力**（`write_apply` 部分成功 / 路径不存在 / 格式错），否则 `E[N-k]` 是在算空集合。三者仍未落码是对的。
    ✅ **2026-10-23 v1.14.23：写族一换，`k` 当天到手**（`k=1/1/2`，`N-k=1` 精确），且**失败不短路被真实字节证实**（`#fail 1` 后 seq 2 仍执行并落盘）⇒ 三格的前两格触发条件已满足。
    ✅ **2026-10-23 v1.14.24：`err` 已落码**（`#fail <seq> <cap> <why>`，§4.18.21）。**但收益要按更正后的口径读**：模型确实读了它（措辞变成"IO 错误"），**却仍然探了两次** ⇒ 省 1 次调用而非预测的 3 次；根因是 `io` 只说"哪一侧"、"为什么"（父目录不存在）只有实现知道 ⇒ 要再进一步就得动 `CapImpl.exec` 签名，**先不建**（触发条件见 §3-50）。
    ⏳ **余下两格的顺序不变**：短路 + `#notrun`（反证已在手）→ `REWIND` + `#rewind_min` 最后 |
| A8 | **示例能力与部署没分开**：`agent_caps.c` 里 4 个 demo 能力带 `CXF_SERVICE` ⇒ **任何部署**（含 agentctl）的 bundle 里都有 `market.secondhand` / `price.quote` / `travel.train` / `plan.merge` | 它们占 `tools` 预算（实测 `2803B`），并把一个只读本地任务暴露成"能买二手 / 能查车票"；与 `fs.write_new` 的理由（"只读部署不该被迫声明写根"）自相矛盾 | ⚠️ **已复现（v1.14.23，`--repl` 的 `/tools` 直接看出来）**。修法是把示例移出 `CXF_SERVICE`、改由测试自己注册；代价是动 `test_agent` 的装配（**14 个 `cxf_world_start` 装配点**，我原先估"便宜"是错的）⇒ 单独一刀 |
| A9 | **工具面的加载策略**：折叠渲染（`catalog_tools` 只渲 base 集）+ 冷窗口开关（部署位，允许改常驻集） | `tools 2803 B` 里只有一半是当前任务要用的；而"何时把折叠的东西晋升进 `tools[]`"没有判据 | ⚠️ **判据已齐、零代码**（§3-51）：`prefix ≈ 3.3 KB`、一个工具 ≈ 250 B ⇒ 新增工具要 ≈13 轮才回本 ⇒ 常驻集按**跨会话复用率**定。折叠渲染**不新增结构**（`catalog_tools` 本来就是运行时回调）。缺的是"索引里写什么"的格式（§4.18.13 待裁决） |
| A7 | **两个真实撞到的上限**：`AGENT_LLM_REQ_CAP` 16KB（4 段 grep 结果回填即爆，实测 `0+FULL`）、`AGENT_FANOUT_MAX` 8（模型对"九个符号"回 9 条，当场 `200+RANGE`） | 前者把"上下文长大"变成整通失败；后者把模型的段化意愿截掉，且**读不到形状** | ⚠️ **判据已达到**（两个都真实撞上，v1.14.22）。抬 `REQ_CAP` 要顺带决定"这 16KB 栈上缓冲什么时候换成调用方给的缓冲"（同一手法已在 scratch 用过）；抬 `FANOUT_MAX` 要连带 `stat_seg_hist` / `stat_fail_seq` 的数组尺寸与 `acts[]` 的分片节奏。**先抬哪个**：`REQ_CAP` 优先，因为它让整通失败；`FANOUT_MAX` 只影响观测上限 |

> A2 落地的副产品：修掉了 `cap_step_exec` 一个一直存在的 mock 缺陷 —— 它在返回 `FULL`
> 之前就推进剧本，于是**扩容重试看到的是"剧本用尽"**，任何大于起始容量的结果都测不出来。
> 这是 `CapRerun`（A1）那条线的一个实例：脚本档重跑代价为 0，必须不改变自身状态。
>
> A1 的论证在 v1.9 又硬了一层（§1 措辞修正的副产品）：把 LLM 的三种合法角色
> （规划者 / 裁判 / 算子）排成表，**它们唯一的实质差别就是"重跑一次付多少"** ——
> 整棵子树 / 一条边 / 一次调用。于是 `CapRerun` 从"那个 mock 有缺陷"升格为
> **框架层前提**：没有它，"这个能力能不能安全重跑"就只写在实现者的脑子里。
> 但判据在 2026-10-21 被改了两次，两次是同一个错 —— **把"需要它"当成"读它"**：
> ① 先把 A1 的**语义**（`EEXIST ⇒ DONE`）当成 A1 的**枚举**，于是以为 `fs.write_new`
> 能顺带把枚举带进库；② 又把**写能力**当成枚举的**读者**，于是以为触发条件是它。
> 实情：**调用方一直是 LLM 能力**（`agent.c:1830` 的扩容循环对它重跑，实测一次逻辑调用
> 计费 4 次），写能力只出"0 字节"或"写了多少字节"这句收据，**永不 `FULL`**，碰不到那行。
> 所以 A1 卡住的不是调用方，是 **`out_max` 的值从哪来** —— "声明上界 + 超了硬失败"这条策略
> 只有一个样本，等第二个 `COSTLY` 实现才有底气定。
> 判据的形状从此固定：**问"哪一行代码会分支"，不问"哪个能力会受益"。**
>
> **v1.14.5 又改了第三次，这一次不是改错，是候选者自己关掉了这条路**：`http.post` 作为
> "输出不可预测 + 有副作用"的唯一候选落地时，**主动拒绝返回 `FULL`**（`FULL` ⇒ 框架把
> `exec` 从头再调 ⇒ 再发一次请求）。于是"哪一行代码会分支"这个问法给出的答案是：
> **没有任何一行会去读 `CapRerun`**。上一条判据（问分支不问受益）仍然是对的，
> 它只是如实指出了一个字段正在空转 —— 而"空转"和"还没到"在推演里长得一模一样。
>
> **v1.14.6 把它钉死，靠的是 grep 而不是推理**：`grep -rn CapRerun tests/` 只命中注释
> ⇒ 这个字段**零行代码**，连"待实现"都算不上，是**为一个不存在的读者设计的**。
> 于是 A1 的处置从"等触发器"变成**两句话的判据**（写进 §4.9 的更正里）：
> `out_hint` 那一半保持有效并在用；`out_max` + 不变式 9~11 只在
> "输出不可预测**且**必须重跑"的实现出现时才回来取。**在那之前不建。**

### B. 有触发条件才动（7 条）

| # | 事项 | 触发条件 |
|---|---|---|
| B1 | L1 分解器（`plan_search` 一行代码都还没有） | ≥1 条**真实**多轮任务轨迹（剧本 mock 不算） |
| B2 | 跨 rank 全套（寻址 / 心跳 / failure detector / 联邦目录） | 单 rank 跑通真实载荷。**前置**：契约要允许 0 实现（生命周期不对称） |
| B3 | 目录分层 `ds/` `algo/` | 下一次新增结构 —— 一次搬完，别搬两次 |
| B4 | `catalog_rebuild` 增边查环改用 `csr` + `reach` | `CAP_MAX` 调大，或"增边"路径真出现（现在只有全量重建） |
| B5 | **重复调用去重**（按 lineage 记"做过的调用集"） | `#result` 头已在读的前提下，重复率仍 > 50% **且** `capped` 成为常态。理由：它要一个新结构，而现在唯一的依据是"模型不够聪明" |
| B6 | **强制作答轮**（tools 置空再问一次 ≡ `tool_choice:none`） | 出现第一个必须交付的真实任务，或 `capped` 率 > 20%。理由：退出策略属回路的所有者（部署），不属框架 |
| B7 | **`#truncated` 的口径统一**（报行数 vs 实际按字节切超长行；候选：行尾加 `#cut <kept>/<total>B`） | 用户对输出格式拍板。它是**输出格式决定**（影响模型对每一行的解读），按项目约定先问再落；两选项与代价见 `agent.md` §4.16.4 |

### C. 远期（只在 `agent.md` §8 展开，此处不占版面）

联邦目录与转诊 / 学习门控 L2 / 投机胜者判定（judge）/ HEDGE 阈值定标 /
LLM 生成代码的沙箱与授权 / 语义去重与命名规范化 / 基座升降级信号。

## 5. 下一步

**建议：闭环第一刀 —— 上下文预算曲线（`agent.md` §4.15）。**

理由：§4.12~§4.14 讨论的每一件（树分层、两段式排版、公理升格）都需要一个**我们还没有的量**：
"给多少上下文 → 质量如何"。而 context rot 的实证（Chroma 2025：18/18 全退化、10K→100K 掉 20–50%、
32K 即悬崖、**语义邻近的无关内容比更短的上下文更差**）说明这个量不是单调的，
所以"给全部"和"尽量少"都错，**只有拐点 `b*` 是对的**。

改动面极小，**全在已有代码上**：`AgentLlmCfg` 加一个预算字段（一个字段）+
一个带判据的任务集（一个测试文件）+ 观测器加一行 CSV。不建树、不建公理、不加结构。
产物是每条任务的拐点，它同时给出"必需集"和"稳定前缀长度"（⇒ §4.13 的排版策略不用另立一套）。

**第一版取 Pi 的只读档（§4.15.1）**：三个**候选实现**（`ls` / `read_all` / `grep_hits`）
先进对比台，**不进目录** —— 目录是结论，不是实验场（三个变体同时注册会污染类型图，
且 `test_agent` 有精确计数断言 `cat_count==4 / cap_count==5 / iface_count==3`）。

**✅ 对比台已落码（2026-10-20）：`tests/bench_budget.c` + `make budget`。** 首次实测：
语料 12 文件 / 10136 B，8 条任务，11 档预算 —— `ls` 0/8；`read_all` 最坏 8192 B、噪声 7；
`grep_hits` 96 B、噪声 0 ⇒ **最坏预算 85×、噪声归零**。逐点数据 `build/budget.csv`。
副产品：`b*min 48` 与 `b*max 8192` 的裂口证明**"平均预算"是错指标，只能按最坏值给**。

**✅ 下一刀已落地（2026-10-20）：`fs.grep` 成为目录里第一个真实实现。**
`tests/agent_fs.c`（244 行）+ `tests/test_agent.c` 的 `test_fs`。三条实质结论：

1. **载荷第一次是真的**。真 `open/readdir/lstat`，真经 tick × 四 phase，真按 blob 交接。
   回路层断言 `exec 1 / executed 1 / out 30B`（30 = `<path>:<line>:<content>\n` 的精确长度）。
2. **重跑幂等第一次被实测**。同一语料 `out_hint 4096` ⇒ `1 call / 1 exec / 30B`；
   `out_hint 16`（装不下 30 字节）⇒ `2 call / 1 exec / 30B`。**产出逐字节同长** ——
   这是"重跑代价为 0 的实现必须不改变自身状态"的正面样本，反例是同仓库那个 mock。
3. **注册期不变式当场拦住了一次设计错误**。最初把 `impl` 放在 `cxf_world_start` 之后注册
   （照抄 `wire_loop` 的热插写法）⇒ `store_init` 内部的 `registry_sync` 返回 `RANGE`：
   此时 `cap/fs.grep` 已存在、实现还没到，目录项悬空。这正是 §10.6 那条
   "类型 + 契约 + 实现必须在同一次 sync 里到达"在起作用 —— 契约随 bundle 来、
   `ctx` 随部署来，但两者都必须在 sync 之前到齐。

**✅ 又下一刀已落地（2026-10-20）：工具调用（§4.16，`agent.md` v1.6）。**
上游那一段通了：模型第一次**看得见**工具清单（`tools` 字段），能按协议回 `tool_calls`，
而动作被译回同一份文本再校验 —— **下游零改动、解码器仍只有一份**。三条实质结论：

1. **尺度读数变了**。我们 4 个能力的 tools 数组 1162 B（`CAP_MAX=16` 外推约 4.6 KB），
   而抓包里真实 agent 是 54–84 KB。原来"请求体只有 300 B"那个读数**是玩具尺度**，
   加上 tools 才进入真实量级 ⇒ 前缀缓存要缓存的主角是 `tools + system`，不是对话。
2. **向后兼容是一条断言，不是一句注释**。`tools_len==0` 时请求体与旧版本**逐字节相同**
   （`test_build_request_tools` 用写死的期望串比）。理由：请求字节是 CDC 输入与前缀缓存键，
   多发一个空数组就等于悄悄改一次缓存键。
3. **"没有这个通道"与"这个通道坏了"必须分得开**。`agent_llm_parse_tool_call` 用 `present`
   出参区分（前者回落文本、后者 `FORMAT`）—— 与 `agent_act_decode` 同一条原则。

**✅ 再一刀已落地（2026-10-20）：装配预算（§4.16.2，`agent.md` v1.8）。**
这一轮**先撤回了一条自己写下的提议**：上一版这里写"让 `AgentLlmCfg` 的预算字段驱动
`fs.grep` 的 `max_hits`"—— 层错（传输层不该对内容有意见）、方向错（装配方的最优值
不该去驱动产出方的上限，否则"产得太多"与"装得太多"再也分不开）、可变性错
（`FsCfg` 是共享的注册期 ctx，运行期改它 = 把部署事实变成运行时数据）。改成两个预算分家：

| 预算 | 谁定 | 何时 | 落在哪 |
|---|---|---|---|
| 产出预算 | 能力 | 注册期 | `FsCfg.max_hits` / `CapImpl.out_hint` |
| **装配预算** | **回路** | **运行期** | **`AgentStore.args_budget`** |

超预算时**尾部整条丢**（不截半条 / 不判失败 / 不丢头部），并往 args 写
`#budget: dropped <N>B`。三条各挡一个具体的错，其中"丢尾不丢头"是
**prefix-stable append log 的直接推论** —— 丢头 ⇒ 从第一个字节起 KV cache 全失效。
实测：默认 丢 0 / 32B 丢 30B / 1KiB 丢 4461B，三条都 `failed 0` 且标记与账一致。
同版把 `wire_loop` 的 tools 接到**真实目录渲染**（1477B / 6 能力）。**零新增结构**。

**✅ 再一刀已落地（2026-10-20）：可执行回路（§4.16.3，`agent.md` v1.10）。**
这一刀补的不是机制，是**测试里我们自己写死、所以永远绿的三格**：入口没有载荷
（`InjectMsg` 只有类别）、轮数上限是编译期常量、模型的"我说完了"是一句人话
（不是 `DONE` 前缀）。三格补齐后 `tests/agentctl.c`（377 行）+ `make live` 成为
第一个可执行回路，**同一份代码接真实 endpoint 跑通**：模型自主发 `CALL|fs.grep\ndecrease-key`、
工具真读盘、结果回流、给出与 `docs/ds-lib.md` 一致的结论。

第一条真实轨迹（原 `build/trace1.txt`，**原始文件已随 `make clean` 丢失，教训见 §5 末**）比任何 mock 都硬，四件事按危害排序：

1. **接头缺分隔符** —— 首轮 args 是外部问题、末尾无换行，第一份结果直接粘上
   （prompt 里出现 `用一句话回答agent.md:332:`）。**装配方不能靠模型容错**来保证两个语义块可分。
2. **transcript 不自描述** —— args 是"问题+结果+结果"，**没有任何一条记录模型自己发过什么**。
   补 `#result <能力> <参数前24B> <产出量>B` 头（26 B/轮），重复调用于是对模型与日志同时可见。
3. **同一调用被重复执行** 1~4 次。三轮实验否掉了"补信号"这条路的三个假设：
   加 `#result` 头照旧重复 / **绕开我们的代码直接用真 messages 结构 curl 仍返回 2 个新
   `tool_calls`**（还自己编了 `-n -C 5` 这种 grep 参数 ⇒ 不是渲染问题）/ 换 `deepseek-v4-pro` 也打转。
   ⇒ **模型停不下来不归框架管**，框架只守三条：可观测 / 有界 / **可归因**。
4. **撞上限 ⇒ 什么都不剩**，而且 `stat_failed` 与"工具坏了"同数。拆出 `stat_capped`。
   **两个原因共用一个计数器，得到的不是"不够精确"，是"看起来成立"的错误结论**（同 `stat_llm_calls`）。

实测（同一问题、`--rounds 4`、请求体逐字节相同、`temperature:0`）：
`flash 5/4/3 calls（其中 1 次 capped）· pro 2/4/3 calls · flash rounds=8 → 5 calls`。
两句读法：① 调用数在 2..5 间散开，**请求体的确定性我们守住了，服务端不保证同一条轨迹**；
② `capped` 不是防御性代码，它真的会发生 —— 所以 `agentctl` 在 `capped > 0` 时打一行
`[未收敛] 已拿到工具结果 N 份、模型被问 M 次 —— 证据在上下文里，缺的是收口`。

**顺手否掉了一件事**：不要先补 `fs.ls` / `fs.read`。真实轨迹说它要的是"一次看到更多上下文"
（自己编 `-n -C 5`），那是 `fs.grep` 的参数语义问题，不是目录里缺一件工具。
**"缺哪个工具由第一条真实轨迹回答"** 这句话这次真的兑了现。

**同版再补两件（由"端点上为什么有大量相同请求"这个问题逼出来的）**：

| 件 | 内容 | 为什么必须做 |
|---|---|---|
| **诊断头** | `X-CXF-Ctx: run=<pid> call=<n>`（`AgentLlmCfg.hdr` → `AgentHttpReq.extra_hdr`，那个字段一直是空的） | 服务端只看得见 body，于是 N 条逐字节相同的请求**无法归属**。有 (run, call) 就能和 trace 对齐：同 run 内 call 递增 = 回路在推进，跨 run 相同 = 有人在重复跑 |
| **超时可配** | `CXF_LLM_TIMEOUT_MS`（1 s~600 s，非法值 `RANGE`） | 写死 30 s 的代价是实测到的：让模型输出 3000 行时**先撞超时** ⇒ `CXF_ERR_IO` ⇒ 整条失败（IO 不重试）⇒ **长输出原本是死路** |

诊断头**不进 body**：§4.9 的确定性契约约束 body（CDC 输入 + 前缀缓存键），header 两者都不是。
断言钉住这一点（`cfg.hdr` 改变时 `build_request` 输出逐字节不变）；端到端也验过
（本地抓包服务端看到 `x-cxf-ctx='run=17872 call=1'`）。

**✅ 上一刀已落地（2026-10-21）：轮内 fan-out（A4，§4.17.9，`agent.md` v1.13）。**
它当初被排在 `b*` 前面的理由没有变：单任务墙钟 = 轮数 × 单次生成时长（§4.17 实测
1.3 s 短答 / 16.5–40.8 s 长答），fan-out 是**唯一能减轮数**的杠杆（3 个工具从 3 轮压成 1 轮
= 3×）；而且它会改变 `b*` 实验的形状 —— 一轮里同时到达 N 份结果，"给多少上下文"的分母变了。

**落码时和当初的计划有两处不同，值得记下来**（先写计划仍然值，但计划的形状会错）：

1. 原计划写的是"`args` 一次接 N 份结果、每个子项的 `#result` 头要能区分"。真做的时候发现
   **瓶颈不在结果端，在动作端**：老的头是"args = 头之后的其余全部"，N 块**根本拼不起来**
   （第二条的字节会被算进第一条的 args）。所以先把头从 5 字节改成 9 字节、加显式 `args_len`，
   **块自定界**之后"拼接"才是免费的。结果端的 `#result <cap> <args> <N>B` 反而一行没改。
2. 原计划说"有一个子项失败时 `S'` 不能永远等 —— 现在'失败也递减 pending'已经覆盖这条"。
   **没覆盖**：那条只对派出去之后失败的子项成立，而"第 3 条在派出之前就是坏的"是另一种形状，
   它会变成**部分应用**（模型要 3 件、我们派了 2 件）。所以补了 `intent_ok` 预检 + 先解完再派。

**✅ 本刀已落（2026-10-21）：`fs.write_new`。** 一个提交、一个能力、**框架零改动**。

- 目录里唯一的真能力是只读的 ⇒ agent 做不完一件会改变外部状态的事。这条缺口关了：
  现在它能建一个文件，失败**不会留下半截**（`unlink` 在失败路径上），重跑**不会破坏**任何东西。
- 五条判据里**四条**有了观测对象（第五条只到"事件存在"，见下）：**L2 参数准入**
  （`realpath(父) ⊆ 写根`，用符号链接实体考过）、**写原子性**（用 `RLIMIT_FSIZE` 造半写）、
  trust 天花板、幂等键。**"拒绝可归因"还差一个计数器** —— 越界尝试只返回 `RANGE`，
  而 handler 拿不到 store（宪法 5），所以这件事属于观测层，是下一刀之后的事。
- trust 那条判据第一次可测：天花板 IO 时能力**既不在工具卡里、也选不中**，而且 `stat_denied` 记得。
- 落码时撞出五条设计时没看见的东西（含一条新规则"先判容量，再动世界"），记在
  `agent.md` §4.18.6 文末那张表里。**其中第 3 条是结构性的**：契约不能进 bundle ——
  否则只读部署会被"链头不变式"逼着声明一个写根。

**已落五刀（2026-10-21）：`fs.write_new` / `fs.diff` / `fs.write_apply` / `fs.append` / `http.post`，框架零改动。**
部署矩阵现在是 6 档（前 5 个是 fs，第 6 个与它们**正交**）：`--root`（只看）/ `--diff`（能看差异）/
`--create`（能建不能改）/ `--write`（能改，含 diff）/ `--append`（能追）/ `--net HOST:PORT`（能出网）。
实测工具卡 1872 / 2360 / 2360 / 2848 / 2803 / 2392 / 2880 / 3323 / 3368 B（单能力 ≈ 488~520 B），
加 `--net` 后 2312 / 2832 / 3763 / 3808 B。**每一档都是"加一个描述符"，没有一档是"改一个开关"。**

**第五刀改了上一段的结论一次，不是补了一刀：`http.post` 本来是"`CapRerun` 的第一个真读者"，
落下来它却主动拒绝了 `FULL`** —— 所以 `CapRerun` 至今**仍是零读者**，那半块 A1 的处境
比上一版更糟，不是更好。

推演只有一步。框架的 `FULL` 语义是"再给一倍、把 `exec` 从头再调一次"（`agent.c:1829-1843`，
下面这段代码没变过）：

```c
/* tests/agent.c:1829-1843（节选） */
rc = CXF_ERR_FULL;
for (uint32_t a = 0; a < AGENT_RESULT_TRIES; a++) {
    rc = api->exec(api->ctx, args, args_len, out, res_cap, &out_len);  /* ← 从头再调一次 */
    if (rc != CXF_ERR_FULL) break;
    blob_reserve(s, res_h, res_cap * 2u); res_cap *= 2u;
}
```

对 fs 族"从头再调一次"是白写一次；对 `http.post` 是**再发一次 HTTP 请求** —— 对方收两次、
按次计费、可能已经产生了不可撤的副作用。"把它写对一点，让重跑安全"这条路不存在：
**世界已经动过了**。所以唯一正确的选择是**不让这次重跑发生**：响应超限 ⇒ `#truncated` + `CXF_OK`，
输出缓冲本身太小 ⇒ `RANGE`（把重跑许可收回去，宁可失败也不重发）。

| 能力 | 会 `FULL` 吗 | 重跑会二次生效吗 | 谁该负责 |
|---|---|---|---|
| `fs.write_new` / `fs.diff` / `fs.write_apply` | 不会 | 不会（幂等 / 纯函数） | 不需要 |
| `fs.append`（已落码） | 不会（收据定长） | **会**（内容多一份） | **能力契约**（尾部比较，§4.18.9） |
| `http.post`（已落码） | ~~会~~ → **主动不 `FULL`**（改报 `#truncated` / `RANGE`） | 会（对方收两次，且是钱） | **能力契约**（§4.18.10） |

⇒ **判据第三次收紧，这一次是往回缩**：不再是"谁会发起那次重跑"，而是
"**这次重跑该不该被允许存在**"。fs 族的"重复生效"来自模型的重复调用（框架看不见，靠能力契约挡）；
出网族的"重复生效"更彻底 —— **框架也不该有机会发起它** ⇒ 契约的目的不是"让重跑安全"，
是**让 `FULL` 这条路根本走不到**。
两句话合成一条：**能当场说清"我这次没做"的（fs 族）靠收据，说不清且世界已动过的（出网族）靠不让它重跑。**

**`CapRerun` 的处置（v1.14.6 已判死，这一段是当时的推理，留着当反例）**：
它当时的定位是"**为一个不存在的读者预留的字段**"。而 grep 给出的实情更干脆 ——
**零行代码**，连"预留"都只在注释里。⇒ **不删（没得删），也不建**：
`out_hint` + `#truncated` + `RANGE` 三件已经覆盖了它想解决的问题
（起始容量 / 读全没有 / 我方容器不够），将来只有"输出不可预测**且**必须重跑"的实现
能让它复活，届时连 `out_max` 与不变式 9~11 一起取，`agent.md` §4.9 留着完整设计。

**`fs.move` 从这一格里移出**：它的重跑世界不变（源已不在 = 已经搬完），只是收据措辞容易
误读成"源本来就不存在"。那是**报错精度**问题，不是"静默二次生效"，靠收据分档
（`absent-src` 与 `moved` 分开报）就够了，不需要幂等键、更不需要 `CapRerun`。
把这两件事并列会让人以为"报不清"和"多做了"是同一类风险。

| 实现 | 会 `FULL` 吗 | 重跑代价 |
|---|---|---|
| `fs.grep` / `fs.diff` | 会 | 0（只读 / 纯函数） |
| `fs.write_new` / `fs.write_apply` | 不会（收据有上界） | `write_new` 是 0（`EEXIST ⇒ DONE`）；`write_apply` 是 0（内容幂等 ⇒ `same`） |
| `fs.append` | 不会（收据有上界） | 0，但**靠尾部比较自证**，不是靠框架 |
| `http.post` | **不会**（主动改报 `#truncated` / `RANGE`） | **不许发生** —— 世界已动过 |
| LLM 能力 | 会 | 不是 0（采样随机性） |

⇒ **顺序是"先把不可逆变成可逆，再谈重跑代价"** —— 第一半（diff）2026-10-21 完成；
第二半的结论是**能不让它重跑就别让它重跑**，而不是"为它准备一条安全的重跑路"。

**之后**：出网读（`http.get`）—— 它**不是**"`http.post` 的一个 method 参数"：
GET 的语义差异不在动词，在**它的产出会流进上下文** ⇒ 那时第一次触发 L3 污点
（`fs.read` 读出的字节不许进 `http.post` 的 body）与"凭据边界"（读回来的东西里可以有凭据）。
**`shell.run` 明确不做**：自由度归部署不归模型，要执行就加"命令写在 `ctx` 里"的 `build.run` / `test.run`。

**`b*` 曲线因此让位，不是取消。** 判据：`b*` 量的是"产出量 vs 质量"的拐点，而产出量的分布
**由能力集决定** —— 只有一个 `grep` 时测得的是 `grep` 的 `b*`，换一个目录就不成立。
这与"fan-out 先于 `b*`"是同一条逻辑：**属性变了，先测等于用错的形状测。**
它前面还横着一个**台子**问题：`bench_budget`（`make budget`）仍是不链内核的量尺，
而回路里的截断只有"整条丢"一档粒度。所以顺序是
① ~~先让目录里有第二个真实维度（`write_new`）~~ ✅ 2026-10-21；
② ~~再让第二个维度**不需要写权限**（`fs.diff`，dry-run 是能力不是开关）~~ ✅ 2026-10-21；
③ 再让 `bench_budget` 或新用例**驱动真 world**（N 档预算 × 真实能力）；
④ 那时才谈"丢哪几条"（§4.12 的必需集 / 可丢集，设计已收敛、零代码）。
**在拿到那条曲线之前不建树、不建公理** —— 这是 §4.15 立下的规矩，不是拖延。
> 做这条曲线前先记住新的前提：**`capped` 会污染测量**。预算压小时若模型因"信息不足"
> 多打转几轮，观测到的失败里混着"预算太小"与"模型没收敛" —— 所以每一档都要同时报
> `calls / capped / args_lost`，只看"答对率"会把两件事算成一件。

**已从待办删除**：多树通信（在 C 里 = 位置重对齐 ⇒ kv 全失效；已退化成"只交换终值"，
`parent+pending` + result blob 就是正解，§4.8 已落地）。

**A1 剩下的部分**（`CapRerun` + `out_max` + 不变式 9~11）**已于 v1.14.6 判死一半，处置写在下面两行里。**
这段历史留着，因为它比结论值钱：**判据被改写了四次**，前两次是同一个错 ——
**把"需要它"当成"读它"**（先把 A1 的语义当成枚举、又把写能力当枚举的读者）。
第三次不是推理错，是候选者自己关掉了路；**第四次靠的既不是推理也不是落码，是一次 grep**：
`grep -rn CapRerun tests/` 只命中注释 ⇒ 这个字段**零行代码**，
连"待实现"都算不上，是**为一个不存在的读者设计的**。
⇒ 处置（`agent.md` §4.9 的更正块）：`out_hint` 那一半保持有效并在用；
`out_max` + 不变式 9~11 **不建**，除非出现"输出不可预测**且**必须重跑"的实现。
**"被计费 4 次"那件事本身已被 A3 变成可观测的账**（cost 445 / 旧口径 205）——
所以 A1 剩下的不是一个待办，是一条判据。

**✅ 上一刀已落地（2026-10-21，v1.14.6）：A3（`stat_cost` 口径）+ A1 半数判死。**
改动一行（`agent.c:1835`）+ 五条断言 + 一处观测口径。三条判据值得留下：

1. **"改名说明它不计量级"是错的那条候选。** 同一个 `cost` 已经在路由与投机政策（§4.7）
   里当量级用 —— 改名只会让一个字段在两处有两种读法，比两种口径更糟。
2. **钉差值，不钉绝对值。** `test_wire` 断的是 `b.cost − a.cost == 3 × 90`
   （同一结果的两次运行，只差容量）：换 handler、换 cost 都不失效。
   绝对值断言（`188 + 240`）只用来记录"这一次的量"，将来 `out_hint` 给对了它会变。
3. **判死一个字段最便宜的证据是 grep，不是推演。** 前面三轮都在推"谁会读它"，
   而 `grep -rn CapRerun tests/` 一次就给出"零行代码"这个事实。
   ⇒ **推演能判"该不该有读者"，只有检索能判"有没有读者"。**

**✅ 本轮已落地（2026-10-21，v1.14.7）：`fs.grep` UTF-8 切字修复（§4.16.4）。**
第二条真实轨迹（云端服务，4 轮，cost 630，`fanout_kids 8` 第一次在野，未收敛 capped 1）
读出的六个发现里只有一个是框架/能力的真 bug，但它值得单独一刀：
`fgets` 在 511 处按字节硬切 ⇒ `STATUS.md:352` 那行 553 字节被切开，切口是 3 字节序列的
引导字节 ⇒ trace 文件 `decode('utf-8')` 失败。修法 `utf8_clip` + 6 条断言（3 长度 + 3 合法性），
变异验证恰好 6 红。三条判据：

1. **"坏的是字节本身"比"坏的是数量"毒一个数量级。** 数量错有 `#truncated` 这类标记兜底
   （模型知道"没看全"）；字节非法时模型看到的是**半行乱码或无提示的截断**，
   而能力层报成功 —— 严格的服务端还会直接 400，钱花了、账上是 OK。
2. **断言要断"字节合法"，不能只断数量。** 旧用例全断数量与格式（几行、几字节、什么顺序）；
   这条性质只有"整串是完整 UTF-8"能表达，所以它是本仓库第一个这类用例。
   变异时死 6 条且全在新格子里 ⇒ 专属；若死一堆格式断言，说明断言在验排版。
3. **同一份轨迹里"给了写能力模型也不用"与"编造不存在的调用"同时出现** ⇒
   模型的真实诉求是读更多上下文（第 5、3 条发现），与 §4.15.1"取 Pi 只读档"的判断一致；
   补 `fs.ls` / `fs.read` 的触发条件仍然没到。

同条轨迹回答了一个被追问的问题：**请求体只有 system + user 两条消息是设计，不是 bug**
（三条理由 + 一条已度量代价，§4.16.4 末）—— **该辩护同日被再次质疑后部分承认，
见 v1.14.8 更正块：模型侧"分不清"与上下文操作侧"少标识"两条都成立，确定性那条
理由当时说重了；处置（`#call` id 配对 vs verbatim assistant 回合）未定，等设计裁决。**

**同轮的工程事故（如实记，不悄悄翻篇）：两条真实轨迹的原始 trace 文件丢了。**
它们被 `--trace` 写进 `build/`，而 `build/` 既是 `.gitignore` 的对象又是 `make clean`
`rm -rf` 的对象 ⇒ 本轮三构建第一次 `make clean` 就连同 `.o` 一起扫走了。
判据与 `.gitignore` 互补：**"能被一条命令重建的"不进历史，而 trace 花过钱、不可重建**。
本轮六个发现的分析全部落档，丢的只是原始字节。处置：以后 trace 写 `build/` 之外
（候选 `traces/`，待设计者定）；**文档是耐久层，文件只是证据**。

**✅ 本轮已落地（2026-10-22，v1.14.9）：标准 tool-calling messages（§4.16.4 续块）。**
v1.14.8 留下的处置未定项，用户裁决"按正常的谁的就放在谁那里，因为这是模型后训练的"后落码。
改动三处 + 框架零改动：① `agent.c` 每轮写**完整调用记录**（`#call`+入参、`#result`/`#fail`+正文），
blob 仍是 append log；② `agent_llm.c` 加 `convo_render`，把 blob 渲染成标准 messages，
`tool_call_id` 渲染期编号**不进 blob**；③ `wb_json2` 双层转义与解码器互逆（round-trip 测试钉着）。
三条判据值得留下：

1. **互逆性是这条格式唯一的硬断言。** 转义写错时请求体看着仍是合法 JSON，服务端不报错，
   只有模型对着乱码 arguments 发呆 ⇒ 测试从请求体抠出 `arguments` 原样拼响应喂回解码器，
   还原逐字节相同入参。普通 ASCII 单双层转义结果相同，所以这条用例是**唯一**能杀它的断言。
2. **假绿要先杀构建竞态，再补测试空白。** 11 个变异里两个一度报 GREEN：手动重放证明是
   make 没重建（沙箱延迟，见 §3-32），另一个（"标记前多写换行"）是**真空白** ——
   它只在连丢第二条时显形，既有用例全是单丢弃。补案例④（fan-out 连丢两条）后转红，
   同时钉住"标记之和 == 账"这个此前无断言的不变式。
3. **一段都不丢是渲染器的底线。** 孤儿 `#call` 必须补 `tool("#lost")`（协议要求 tool 挂在
   带 tool_calls 的 assistant 之后，少一个整个请求 400）；未识别残余归入相邻 user 段。
   "猜不出该归谁"与"归错了"之间，选前者 —— 前者模型能看见，后者不能。

**下一刀：观测层的"拒绝可归因"计数器**（`stat_denied` 现在只数 trust 挡下的，
`RANGE` 挡下的越界尝试没有计数 —— 六个真实能力、两条准入谓词已经在跑，事件正在发生却不在账上）。
它是这一轮剩下的唯一"有真实调用方"的观测缺口；难点与价值同源：handler 拿不到 store
（宪法 5），所以要么把计数器下沉成 registry 侧的一次记录，要么让准入谓词自己回报。
**两种都要先想清楚，别先写。**

**再下一刀：`http.get`**（新能力，不是 method 参数）—— 它进来那天第一次踩 **L3 污点**
（`fs.read` 读出的字节不许进出网 body）与凭据边界。届时会把"凭据三个不"收成可复用不变式，
或找出判不了的实例（§3-27 的残余缺口）。

**不做的**：再往库里加结构（待建 0 件，且这一轮再次实证了"先做"能挡掉新件 ——
观测层三件一个结构都没加，用的是 `cxf_str` + 已有的 blob 池 + 定长数组）；
恢复 L1（缺输入，且现在有了 B1 的更准触发条件：需要 ≥1 条真实轨迹 + 拐点）；跨 rank（单 rank 还没跑过真实载荷）。

**✅ 本轮已落地（2026-10-23，v1.14.23）：写族拿到 `k`，段化的触发条件全部满足。**

只读族三轮零样本之后换写族（`fs.write_apply` 打到不存在的父目录），`k` 当天到手：
`k=1 / 1 / 2`，单批那次 `N-k = 1` 精确。三条可迁移的判据已收进 §3-49，此处只留**下一步的顺序**：

1. ~~**先 `err`**~~ ✅ **2026-10-23 v1.14.24 已落**（`#fail <seq> <cap> <why>`）。
   **收益按更正后的口径读**：模型确实读了它（收尾措辞从"写入失败"变成"IO 错误"），
   **却仍然 `grep`+`diff` 各探一次** ⇒ 省 1 次调用，不是原先预测的 3 次。
   根因是**漏斗**：`agent_fs.c` 把 15 个 errno 全塌成 `io`，所以在回执上加词没用。
   ⇒ 便宜的那条路在实现里（`ENOENT → CXF_ERR_DEP`，一个分支零结构），先当实验代理（§3-50 判据③）。
2. **再短路 + `#notrun`（当前这一格）。** 反证已在手：同一批 `#fail 1`（seq 1）与 `#result`（seq 2）并存，
   `a.c` 的落盘字节可核对。短路之后每批最多一次失败 ⇒ 现有 `stat_fail_seq` 直方图
   **自动变成"第一次失败"的分布**，不用换仪器（`agent.h:602` 记着这个选型理由）。
   `err` 刚给这一格添了第一个**可判的**输入：`format`/`range`（我们这侧）之后剩下的段
   **大概率一起错**，`io`（世界那侧）之后剩下的段**可能没事** —— 短路不是"一失败就停"，
   而要先按 `err` 分类。
3. **最后 `REWIND` + `#rewind_min`。** 它是唯一还要新增结构的一格，且"可逆性是不是一个有
   读者的字段"仍未被验证 ⇒ 排最后。
4. **插队项（便宜、且现在就能做）**：抬 `AGENT_LLM_REQ_CAP`（A7，它让整通失败）、
   把 4 个 demo 能力移出 `CXF_SERVICE`（A8，`tools` 实测 2803B）。
   两者都是"判据已满足、只需决定形状"，与上面三格不冲突。
   ⚠️ **更正一处估计**：A8 我原先写"便宜"，实查是 **14 个 `cxf_world_start` 装配点 + 12 行注解 + `make gen`**
   ⇒ 不便宜，也不该和别的事捆在一起做。
5. **A9（工具面加载）**：判据已齐、零代码 —— 折叠渲染改的是 `catalog_tools` 的函数体（运行时回调），
   缺的只是"索引里写什么"的格式。它与 §1~§3 都不冲突，且**不动内核**；
   但**依赖一条尚未验证的契约**：模型守不守明示的 `CALL|` 语法（见 §3-51 推论二）。
   ⇒ 先测那一条（不给 `tools`、只给语法），再落折叠。
