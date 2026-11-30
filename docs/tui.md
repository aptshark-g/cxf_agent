# agentctl 会话式 TUI 与统一运行时控制面

## 跨节点工具窗口

一台 Mac 和一台 Windows 在同一局域网时，可把一个已有 SSH 推理窗口绑定到 Windows 的文件节点与 Mac 的 Native 分析模型。启动 `./cxf.sh launch --node-tools win-27b /path/to/nodes.json` 后直接输入「去 Windows 找一份文件，交给 Mac 分析」。`/tools` 显示此窗口的三个工具。每次任务下方有宿主确认的节点、动作、状态和任务 ID。`/receipts` 查最近一次有操作的任务；指定任务或操作 ID 可以在重启后查询。源节点不可达时，已保存的回执带有 `peer_lookup=unavailable`。

Windows 原生服务提供 Bonsai 推理，文件工具在 WSL2 的授权目录执行。Mac 按原读取回执从 Windows 取回快照，并用本机 Native 模型分析。Mac 的接收文件保存在配置的 `state/deliveries/分析操作ID/实际文件名`。切到其他窗口会使用该窗口自己的工具权限。[部署与恢复边界](design/distributed-control-v1.md#tui-按节点取文件并分析) · [双机功能与模型验收](validation/bonsai-node-window-20261128.json)

断线后重启同一授权窗口，输入 `/receipts 原操作ID`。Windows 已保存快照时，查询会把读取从 `unknown` 更新为 `confirmed`。Mac 只有交付文件、缺少分析回执时，查询仍显示 `unknown`。保留操作 ID 和交付文件供核对，勿重新提交原话。[两个真实断点与执行次数](validation/bonsai-node-disconnect-20261128.json)

配置 Windows 汇总账本后，Mac 完成分析，Bonsai 生成最终答复。若在显示答复前退出，用相同的节点配置、窗口和账本目录重启 TUI。

| 重启时的状态 | 原窗口的行为 |
| --- | --- |
| Mac 已确认汇总，父分析回执记有当前窗口名 | 启动时自动从本机账本找回汇总 ID 和答复，在输入提示前显示。Windows 可离线。再次重启后，`/history win-27b` 中同一 ID 仍只有一条。 |
| 旧回执未记发起窗口 | 输入 `/receipts 汇总操作ID`，仍可离线查看 Mac 已确认的答复。 |
| Mac 只有汇总意图，父分析记有窗口和 Windows 汇总部署 | 首屏显示原 ID 和 `unknown`。保持窗口打开，Windows 可达后自动按该 ID 查账。取得确认回执后显示答复，再次重启可离线回看。 |
| Mac 已记下 Windows 对该汇总 ID 返回的 `unknown` | 首屏提示原 ID，后台跳过这笔查询，历史里没有最终答复。输入 `/receipts 汇总操作ID` 手动复核。若原 worker 后来已提交，窗口显示原答复并在 Mac 落账，离线重启后历史一条。 |
| Mac 已确认分析，汇总尚未派发 | 用 `/resume-final 分析操作ID` 恢复汇总。 |

首屏从本机账本恢复最近至多 32 条已确认汇总，历史沿用 128 KiB 上限。待查汇总使用独立的 SSH 查账通道。连接失败时逐步延长重试间隔，最长 30 秒；对端已响应但无法确认时停止，之后仍可用 `/receipts 汇总操作ID` 复核。关闭该窗口或退出 TUI 会结束等待。[部署与断点验收](design/distributed-control-v1.md#按分析操作-id-恢复最终答复) · [两次离线重启](validation/bonsai-mac-auto-offline-display-20261128.json) · [重连取回已确认答复](validation/bonsai-mac-auto-reconnect-summary-20261128.json) · [延迟提交与离线回看](validation/bonsai-windows-late-commit-20261128.json) · [双端未知的持久记录与手动查询](validation/bonsai-persist-peer-unknown-20261128.json)

启用 Windows 备用控制器后，Mac 在汇总前先同步一笔检查点。Mac 控制器离线时，Windows 可在该部署目录运行 `python -IB worker.py standby-list` 查原 ID。无租约部署用 `takeover 原汇总操作ID` 显式接手；租约部署用 `watch 原汇总操作ID` 等待到期并竞争下一世代。在节点配置设 `"windows_checkpoint_reuse": true` 可让检查点同步复用该窗口的模型 SSH 连接。复用连接中断时按原 ID 查账。原窗口回来后沿用原 ID 查账。确认的答复进入历史，未知的操作继续挂起。[安装与接管范围](design/distributed-control-v1.md#已派发汇总的控制器接管)

## 双击启动与后端窗口

本机托管的 llama-server 窗口由启动器在选择窗口时加载指定 GGUF，使用独立子进程、系统分配的回环端口和本地 HTTP 工具协议。启动时核对服务模型 ID，关闭窗口或退出时回收该服务。已有服务窗口维持原有的连接和所有权语义。这台 Mac 已登记 `xlam-1b`。双击 `cxf.command` 后用 `/use xlam-1b`，输入 `/agent` 可提交文件任务。`/use tool-1.7b` 切回 Qwen，`/close xlam-1b` 释放 xLAM 的模型进程。xLAM 使用修正了工具数组识别的 b10938 服务。[构建与验收](benchmarks/METHODOLOGY.md#e88)

这台 Mac 的 1.7B 日常窗口保留 Qwen3-1.7B Tool Q3_K_M。双击 `cxf.command` 后，用 `/use tool-1.7b` 进入。E87 的原版对照权重已移至本机 `local-model/archive/`。可用 `/agent` 提交带工具的任务，`/use local` 返回原窗口。其他机器可用 `/new` 选择本地 GGUF 并自行命名。[切换验收](validation/tui-qwen-original-20261126.json) · [同条件对照](benchmarks/README.zh-CN.md#e87--原版与-tool-版-qwen3-17b)

本机 Native 窗口默认使用 llama.cpp 的 `auto` 权重加载策略。这台 Mac 的日常启动保留默认即可。复测时可用 `CXF_LLAMA_LOAD_MODE=mmap ./cxf.sh launch`，或 `./cxf.sh native --llama-load-mode none`。可选值为 `auto`、`mmap`、`none`，显式命令行选项优先。`/native` 显示本次请求的方式。远端已加载服务的权重由服务主机管理。[Mac 权重验收](llama-context-v1.md#mac-metal-权重验收)

在 macOS 的 Finder 双击仓库里的 `cxf.command`，或在终端运行 `./cxf.sh launch`。第一次按提示选择后端和窗口名称。成功进入的窗口会成为下次启动的默认项。

| 首次选择 | 需要提供 | 就绪条件 |
| --- | --- | --- |
| 本地 GGUF | 选择列出的模型或输入文件路径，确认 b10938 运行库与 SDK 目录 | C 进程成功加载模型，出现带窗口名的提示符 |
| 本机 llama-server（选项 5） | GGUF、含 llama-server 的目录、服务模型 ID | 启动独立服务，取得动态回环端口并在 `/v1/models` 核对 ID |
| 已有本地服务 | 回环服务的端口和模型 ID | 服务健康端点返回就绪；无此端点时通过 `/v1/models` 核对模型 ID |
| 持钥网关 | 选择已有本机 bridge 的端口、本机私有 key 文件或本机模拟 | bridge 经 mTLS 确认网关在线。供应商可用性在实际推理请求时确认 |
| SSH 已有推理服务 | 提供控制器已有的 SSH 主机别名、远端回环端口和模型 ID | 使用已信任的主机密钥转发到服务，核对 `/v1/models` 公布的模型 ID |

复用已加载模型时，窗口只持有连接和自己的聊天历史。普通 SSH 窗口从配置重开时建立转发。带本机回执账本的节点窗口可先离线打开，使用后端时再建立转发。关闭窗口时回收自己的 SSH 进程，远端模型由原服务管理。Windows 独显上的权重放置由引擎决定；GGUF 文件映射、驻留文件页、私有提交量和专用显存分别计量。[7B 加载方式对照](evidence/windows-model-memory-20261125.json)

默认 SSH 窗口授权向指定主机发送本窗口的任务文字或对话消息。客户端沿用跨主机的 task 外发策略。转发断开后，重新 `/use 名称` 可重建连接并保留本次打开期间的对话，不自动补发上次输入。[外发策略](design/data-policy-v1.md)

例如，已在 `local` 窗口时输入 `/preload`，选择网关并命名为 `cloud`。原窗口可以继续输入。`/windows` 列出载入状态；`/use cloud` 进入网关，`/use local` 返回原有本地进程并显示该窗口的问答。`/history cloud` 可直接回看网关窗口。`/close local` 释放本地模型，保留窗口配置。`/quit` 退出并回收本次启动的进程。已有配置也可以通过 `/preload 名称` 提前加载。

后台进程按窗口独立。初始为 Agent 模式，每次输入创建新任务号，同窗任务沿用此前的工具记录。窗口回看最多保留 32 项、128 KiB。重开只加载上次选中的后端。配置存于项目私有的 `.cxf-launcher/windows.json`，保存部署路径及默认项，持钥配置仅保存 key 文件路径。启动失败时首屏给出原因，使用 `/edit 名称` 修正，或用 `/new` 另选后端。切换和预加载均在当前任务返回后执行。

### 同一窗口的跨轮工具任务

win-27b 的自主查找、跨文件修复、先问清归属再写入以及长评审验收见[Windows 工具窗口实测](research/bonsai-agent-tasks-20261127.md)。

SSH 窗口默认只发送任务文本。要让一个已配置的 SSH 模型参与指定项目，可在启动时加 `--ssh-workspace 窗口名 项目目录`，并按需提供目录内的 `--write` 和固定 `--test-command`。本次授权绑定窗口名及启动时的服务配置。使用此选项时，命令行授予的写入和固定测试仅交给该窗口。文件和测试在控制器执行，工具参数与回执经 SSH 送往所选模型。win-27b 的实机验收观察到一次写入、切窗返回后一次测试。可按[复跑方法](benchmarks/METHODOLOGY.md#e98)采集调用和 Windows 加载／推理的资源峰值。[真实请求和回执](validation/bonsai-window-tools-20261126.json) · [host KV 预算对照](benchmarks/METHODOLOGY.md#e99)

在项目目录运行以下命令，为本次启动的本机窗口开放写入，并指定一个真实的测试命令。示例检查项目内的 `answer.txt` 是否恰好包含四个字节。测试命令由启动者提供，模型调用 `test_run` 时参数为空。双击默认以只读工具启动。SSH 和网关窗口沿用各自的外发与挂载权限。

```sh
CXF_ROOT="$PWD" ./cxf.command --write "$PWD" --test-command 'test "$(wc -c < answer.txt)" -eq 4 && test "$(cat answer.txt)" = BLUE && printf TESTED_BLUE'
```

在同一个本机窗口输入“把 answer.txt 的内容改为 BLUE，只写四个字节”，收到写回执后再输入“给刚才改的文件跑测试”。每轮保存用户输入、宿主记录的工具名与参数、带同一调用 ID 的真实回执，以及已有的模型答复。即使模型在写入后返回错误，下一轮仍能查到已执行的写入。Mac 实机用 xLAM-2-1B-fc-r Q3_K_L 的本机托管窗口跑通这个流程。该配置在同时授权写入和测试时采用中文调用示例，示例文件和值与验收夹具不同。

同窗再次提交工具名和参数字节均相同的已成功文件写入时，宿主在执行前拦截，返回失败回执，原成功回执仍在历史中。针对同一文件的新修改可以继续。切到另一个窗口会使用该窗自己的进程和回执，切回即可接续。用 `/reset` 开始新的工具会话，卸载、退出或换掉后端进程也会结束这份内存记录。遇到写入结果不明时先核实磁盘状态。每窗上限为 128 条历史消息、16 KiB 正文与参数、64 个已确认写操作，打满后提示重置。HTTP 整包和模型上下文另有容量限制。文本快照只保存可编辑的对话。

复跑固定模型响应的切窗、重写与失败恢复回归用 `python3 tests/test_window_tool_history.py`（先 `make build/agentctl`）。复跑真实本机窗口用 `python3 tests/test_window_tool_history_live.py --profiles .cxf-launcher/windows.json --out build/cross-turn-run`，输出目录须为新目录。Windows 已部署 NInfer、psutil 及 NVIDIA 驱动时，用 `python tests/check_bonsai_residency.py --install <安装目录>` 单独采样 27B。脚本检测已有引擎进程，结束时释放自己启动的实例。[跨轮回执和失败样本](validation/window-tool-history-20261126.json) · [Windows 驻留采样](validation/bonsai-single-residency-20261126.json)

### 编辑对话上下文

在已加载窗口的空提示符按回车即可打开内置编辑器。用方向键选择「写消息」或「修改已有消息」，回车进入正文，直接输入或粘贴多行文字。正文中回车换行，Ctrl+A 可全选重写，Ctrl+Z 撤销输入。Tab 选中「完成」，再按回车返回菜单。Esc 取消本次编辑。可在菜单预览、撤销、保存或恢复快照。选「保存草稿并返回」才将编辑应用到当前窗口。选「预览并发送」会展示消息和目标窗口，再由用户确认发送一次。退出时可以放弃未应用的修改。

| 操作 | 命令和效果 |
| --- | --- |
| 连续对话 | `/chat` 进入当前窗口的文字对话，随后每次输入携带该窗口已完成的问答。`/agent` 切回本窗的工具任务与回执。 |
| 改提示词 | `/prompt 只用中文回答` 设置或替换第一条 system 消息，同时进入对话。 |
| 编辑整份消息 | 空行回车或 `/ctx edit` 打开内置编辑器。`/ctx` 预览角色与正文（对话模式也可用 `/context`）。需要直接编辑 JSON 时可用 `/ctx external` 调用外部编辑器或 `/ctx set [...]` 替换。system 只能放在开头。 |
| 原始 JSON | 在同一菜单选「编辑原始 JSON」，或用 `/ctx json` 直接打开。编辑对象是完整的 `messages` 数组。它和逐条编辑共用一份草稿、撤销和快照。语法错误可在原文上修正。完成后以 JSON 预览待发消息。 |
| 发送草稿 | 数组末尾已写好 user 消息时用 `/send` 原样发送。输入普通文字会在末尾新增一条 user 消息后发送。成功后将实际回复追加为 assistant。编辑、预览和恢复快照本身都不触发请求。 |
| 快照 | 在对话中用 `/snapshot 名称` 保存提示词和完整消息。`/snapshot` 列出当前窗口快照，重开同一配置后可用 `/restore 名称` 继续。快照存储的是选中的消息文本；后端密钥配置、进程和物理 KV 单独管理。 |
| 恢复初始 | `/reset` 清空当前窗口的编辑内容与回看，恢复初始 Agent 模式。已保存的快照仍可恢复。 |

预览会标出和本窗口上次成功发送的对话请求相比，有多少条开头消息相同、首个差异在哪里。首次发送前对比打开编辑器时的草稿。JSON 缩进、对象键序和等价转义不改变角色与正文；正文里的空格、换行和消息顺序会保留。Native 在发送时由 GGUF 模板生成 token，成功回复后显示本次提示实际保留与预填充的 token 数。HTTP 服务和网关接收同序消息，缓存复用由对端决定。编辑对话不派发工具。端点、凭据和外发权限由宿主管理。[上下文验收](validation/tui-editable-context-20261125.json)

Native 构建缓存校验编译器生成的实际依赖列表、源码、SDK 版本、工具链、运行库及可执行文件。更换 GGUF 会重新载入模型；构建输入一致时直接使用缓存。明确使用旧部署入口可运行 `./cxf.sh http`、`./cxf.sh native` 或 `./cxf.sh gateway --demo`。

每轮发送预留一个位置给回复，最多提交 127 条消息。消息数组的紧凑 JSON 须小于 16 KiB，HTTP 请求另受整包 16 KiB 上限约束，Native 还受模型上下文窗口限制。过长时可用 `/ctx edit` 精简。后端拒绝或超时后保留之前已完成的消息。只有手动保存的快照会跨启动保留，存于启动器私有状态目录的 `secrets/contexts/` 下，按窗口名和后端配置区分。同名快照禁止覆盖。

已有 Windows 模型服务时，用 `/new` 或 `/preload` 选「SSH 已有推理服务」，填窗口名、SSH 主机别名、服务的远端回环端口和模型 ID。保存后可直接 `/use win-27b` 再 `/chat`，用 `/use win-7b` 或 `/use local` 切换。在同一次打开期间，切回会接着该窗的对话。实机验收逐条核对了三个窗口的消息，Windows 两个服务在三次采样中均各有一个原进程。[三窗消息、内存与复跑](validation/tui-attached-windows-20261126.json)

win-27b 的日常启动参数为 `--host-kv-mib 0 --host-state-slots 0`，由 Windows 的 `start-16k.ps1` 设置。TUI 附加到已启动的模型服务；切回时仍发送该窗口的历史。四会话实测和适用范围见[E101 长会话切换对照](benchmarks/README.zh-CN.md#e101--bonsai-长会话切换)。

### Windows 实时生成与 Mac 审查

进入已连接的 `win-27b` 服务窗口，输入 `/review tool-1.7b` 运行仓库交接题。可在本机 Native 窗口名后附一段自选题目；Windows 只接收显式提交的题目，正文返回 Mac。首轮按已选 SDK 和运行库准备 C 审查程序，以后相同构建输入命中缓存。当前接口支持已启动的 Bonsai 2 27B 服务和本机 Qwen3 审查模型。

审查显示回复和原 ID。`/review-replay 原ID` 在同一会话回放已确认的正文，等收齐后生成；可追加输出上限，例如 `/review-replay 原ID 256`。新审查与回放分别留账，回放不请求 Bonsai 再生成。`/review-id 原ID` 在当前会话查询 Windows 源端回执。遇到中断保留未知。仅当 Mac 也已确认时才允许显式回放。

用 `/review-view 原ID 版本号` 查看当前窗口留存的接收正文、已提交给引擎的各版前缀。省略版本号可查看最终输入和回答；重开同名窗口仍可读取本机日志。正式测试另独立从 Windows 核对发送视图。[双机计时与内容复盘](benchmarks/METHODOLOGY.md#e108) · [按实际输出长度核对提前计算与最终复用](benchmarks/METHODOLOGY.md#e118)


HTTP 服务自行管理 KV。需要检查保留和重新预填充的提示 token 数时，cxf Native 的回执分别给出 `retained` 和 `evaluated`。Mac 到 WSL2 常驻 Native 的六组实测可单独复跑。[前缀验收](validation/windows-lan-editable-prefix-20261125.json)

真实 Mac Finder 与伪终端均验收了 Qwen3-0.6B Q8_0 的中文首答。最初窗口对简单加法返回过 `None.`，并在回答区显示 Metal 编译日志。启动器为本地聊天设置通用对话提示，并将推理后端诊断与回答分开。修正后，用户在新窗口得到“6加7等于13。”。[功能验收及复跑](validation/tui-launch-20261125.json)

在 Agent 模式输入追问后可用 `/context` 查看本次任务实际提交的内容。在连续对话模式，用 `/ctx` 查看当前完整消息。2026-11-25 的旧版窗口先被要求给出十个数，再收到“在0-100”时只提交了后一条。现行启动器按上节的跨轮协议续接，`/context` 仍单独展示最近任务的运行日志。同一台 Mac 的 Qwen3-0.6B 在默认文件工具开启时对完整的“0-100随机输出10个数”也回了 `None`。要在这个窗口得到指定格式的示例列表，实测可用“请列出 10 个 0 到 100 之间的整数，只写数字，用逗号分隔。”。[带工具与无工具的对照](validation/tui-native-replies-20261125.json)

## 统一运行时控制面（2026-11-25，第一、二阶段已实现）

`/runtime`、`/runtime use NAME` 和 `/runtime start/stop/attach` 已实现，并通过默认 HTTP 回归、真实 llama.cpp 服务生命周期及既有 Native CLI 回归。`/runtime restart`、`/nodes`、`/sessions` 和 `/session` 仍是后续规划。下方“第一版 REPL”保留原有命令和独立任务语义；公共注册表只描述控制面，不承载后端 KV。

### 目标与非目标

目标是一个 `agentctl` 会话统一管理本地推理、外部模型服务、云网关和分布式控制器，同时保留当前行式 REPL 的轻量部署。统一的是**控制、会话账本、能力描述和复盘语义**，不是所有推理数据都经过一个通用接口，也不是用最低公分母抹平引擎差异。

行式 REPL 继续负责运行时控制。启动器只在打开内置编辑器时加载标准库 curses，编辑后的消息沿用现有执行路径。模型不能选择 runtime、rank、节点地址、证书、数据根或外发权限；这些只能来自启动者和用户命令。

### 控制面与数据面

```text
agentctl TUI
├── 控制面：runtime 注册、启停／连接、健康检查、配置、任务边界切换
├── 会话面：规范历史、可信工具回执、会话世代、所有权和预算
└── 复盘面：任务事件、实际 runtime／节点、token／KV 账目、错误与恢复

数据面按适配深度直达，不经过统一的 HTTP 转发层：
├── 深度原生：进程内 API，直接 token、KV、sampler、decode／prefill
├── 专用适配：引擎私有协议、共享内存、优化网络流或 MPI 消息
└── 通用兜底：OpenAI-compatible HTTP、厂商 SDK 或进程标准输入输出
```

`runtime` 是控制与会话归属单位，不是数据必须穿过的代理层。llama.cpp 继续由原生 owner 持有引擎和 KV；其他引擎的专用 KV、prefix、批处理或流式能力由各自适配路径保留。HTTP 成功只证明回退调用可用，不能标为直接 KV 或完成深度适配。

跨引擎只共享获准的**规范历史与可信回执**。引擎句柄、token 序列、KV、采样器和会话指针属于后端私有状态；没有已验收的兼容路径时不得跨后端复用。换模型或节点默认新建会话并按历史重建，不承诺无损 KV 迁移。分布式正文流、预填充、KV 和恢复遵循 [D-DIST](design/distributed-control-v1.md)，草稿编辑遵循 [D-DRAFT](design/draft-prefill-v1.md)，本页不复制其协议。

### 需要稳定的公共数据结构

以下是控制面的职责划分，不要求把后端私有对象序列化成公共格式。`CxfRuntimeDescriptor` 与 `CxfRuntimeRegistry` 已在 `include/cxf/runtime.h` 实现；会话和事件公共结构仍待后续契约与实现。

| 结构 | 公共职责 | 不得混入 |
| --- | --- | --- |
| RuntimeDescriptor | 稳定名称、适配类型、模型／节点身份、配置版本、启动或连接方式 | 明文 key、可被模型修改的部署权限 |
| RuntimeCapabilities | 流式、工具格式、模板／分词、直接 KV、fork、增量预填充、取消、可调控制项及限制 | 未经实际适配与验收的能力位 |
| RuntimeControl | 打开、连接、健康检查、任务边界调整、关闭；不支持的操作明确返回不支持 | 强制所有引擎经过同一请求编码器 |
| SessionDescriptor | 会话 ID、runtime／模型／模板、节点归属、世代、修订、当前状态与保留策略 | 把私有 KV 句柄当作跨引擎身份 |
| SessionHistory | 有界规范消息、动作与可信回执；保留丢失计数和预算 | 把最近任务 `/context` 窗口冒充持久历史 |
| RuntimeEvent | 任务／会话／世代关联，状态、阶段、错误、用量、KV 与恢复元数据 | 无界限保存正文、凭据或另一套动作解析器 |

Native 数据面继续使用各自私有结构。公共能力查询只能描述真实路径，例如 `direct_kv`、`session_fork`、`incremental_prefill` 和 `fallback_http` 不能互相推导。

### 会话与切换语义

- 直接启动 agentctl REPL 默认每条输入独立，启动器使用 `--agent-history` 续接同窗工具任务。规划中的持久 `SessionDescriptor` 是新增结构，不从累计 `final_h` 或最近任务事件反推。
- 每个任务固定 runtime、会话世代和权限快照。切换只发生在任务边界；第一轮不中断正在执行的任务，也不伪造运行中 attach。
- 同 runtime、同模型和同世代的续用才能走后端已有的会话路径。跨 runtime 默认创建新会话；保留旧会话、切换后返回及销毁需要显式命令。
- 新 runtime 准备或校验失败时保留旧 runtime 和旧会话，不留下半切换状态。原 runtime 已关闭后才发现新配置错误不属于可回滚成功。
- 工具回执保留原任务和操作身份。效果未知时任务暂停，切换 runtime 不得清除 unknown 或授权重放。
- `/quit` 只回收本次 TUI 启动的进程；外部 attach 的引擎默认不停止，除非用户显式执行受控停止。

### 本地模型与引擎发现（已实现）

地址和绝对路径属于部署元数据，不再是用户选择模型的前提。`/models` 扫描 `CXF_MODEL_DIRS` 中以冒号分隔的 1–4 个目录；未设置时读取 `local-model/models`。`./cxf.sh native` 默认把启动 GGUF 所在目录传给发现模块。扫描只看目录直接包含的非空普通 `.gguf` 文件，不递归、不跟随符号链接。

`/models` 显示稳定模型 ID、完整来源和大小；文件名去掉 `.gguf` 后作为 ID，空白等不安全字符折叠为 `-`。同一 ID 出现多次时全部标为 `DUPLICATE (disabled)`，必须改用显式命名 profile，不能静默任选。目录打开失败数与扫描结果一起显示，容量为 16 个模型。

`/engines` 显示当前构建的 llama.cpp Native 能力、实际后端和已配置 HTTP fallback 数量。`/runtime use MODEL_ID` 在 Native 构建中按发现结果准备独立候选引擎，沿用当前 context、batch、GPU layers、线程和生成预算，成功后才替换旧实例；失败不注册半成品，也不破坏旧 runtime。默认 HTTP 构建会明确拒绝 Native 加载，不会自动退回 HTTP。

真实 b10938 已验收在 TUI 内通过 `/runtime use Qwen3-0.6B-Q8_0` 从目录发现结果加载模型。分布式节点发现仍由后续 `/nodes` 和 D-DIST 契约实现，本地文件扫描不冒充远端发现。

### 按名称托管本地服务（已实现）

`/runtime start MODEL_ID` 使用模型发现结果和已配置的 llama.cpp 后端，以明确 argv 的 C `fork/exec` 启动 `llama-server`，不经过 shell、不要求用户输入地址。后端依次取当前 Native backend、`CXF_LLAMA_RUNTIME`、已有 Native profile 的 `backend_path`，可执行文件必须是 `<backend>/llama-server`。控制面分配 `127.0.0.1` 临时端口，生成 `server-MODEL_ID`，经最长 30 秒的 `/health` 检查后才标记 ready；启动阶段不改变当前 runtime。分配端口与 exec 之间仍有竞争，失败会回收进程、显示日志并允许重试，不声称无竞态。

默认启动参数为 context 4096、batch 512、4 线程、99 GPU layers；Native 构建沿用当前对应值。启动日志为 `/tmp/cxf-agentctl-<pid>-<serial>.log`，以私有 `0600` 权限和排他创建写入。动态 profile 与注册表合计最多 8 项，只在当前 TUI 进程有效，不写回 JSON；重名和超容量在启动前拒绝。停止后的同名项保留为 `stopped`，本轮不隐式重启，`restart` 仍待实现。

`/runtime stop NAME` 只停止自己拥有且非当前的进程，先 SIGTERM、等待最多 2 秒后 SIGKILL 并 `waitpid`；当前项必须先切走。`/runtime attach NAME` 对已配置 HTTP／service target 做最长 5 秒的 `/health` 检查，成功才标 ready／attach，不取得 PID；失败保留当前 runtime，非当前候选标 stopped 以便重试。`/quit` 与 `atexit` 清理只回收 own 进程，重复清理无害，外部 attach 服务保持运行。独立 `llama-server` 只标 `fallback_http`，不得标直接 KV。分布式进程、证书调度、运行中取消和跨 runtime KV 迁移不在本模块内。

```text
/models
/runtime start Qwen3-0.6B-Q8_0
/runtime use server-Qwen3-0.6B-Q8_0
/runtime stop server-Qwen3-0.6B-Q8_0   # 若它是当前项，先 use 其他 runtime
/runtime attach local-http              # local-http 必须已在 JSON 配置
```

### 当前与规划命令

已实现的命令由真实控制表、进程所有权表和健康检查驱动；后续命令不能只打印静态描述。

| 命令 | 首轮目标语义 |
| --- | --- |
| `/models` | 已实现：发现授权目录中的 GGUF，显示模型 ID、来源、大小和重名状态 |
| `/engines` | 已实现：显示当前构建的 Native 能力、后端、HTTP fallback 和托管 service 数量 |
| `/runtime` | 已实现：列出命名 runtime、当前项、适配等级、模型、健康状态和直接 KV 等能力 |
| `/runtime use NAME` | 已实现：在任务边界选择已配置 runtime 或发现的 MODEL_ID；准备失败保留当前项 |
| `/runtime start MODEL_ID` | 已实现：按发现模型名启动本会话 own 的 llama-server，不自动切换 |
| `/runtime stop NAME` | 已实现：停止本会话 own 且非当前的服务；attach 项明确拒绝 |
| `/runtime attach NAME` | 已实现：检查已配置 HTTP 服务的 `/health`，不取得进程所有权；分布式控制器待 `/nodes` |
| `/runtime restart NAME` | 待实现：显式重建运行时；涉及模型／KV 失效，不能当普通字段热加载 |
| `/sessions` | 查看会话归属、模型、世代、状态、保留及 KV 信息；不展示秘密 |
| `/session new` / `/session use ID` / `/session drop ID` | 显式新建、返回或销毁会话；跨 runtime 返回只按已验收规则处理 |
| `/nodes` | 查看已接入推理／工具节点、角色、版本、连接和资源摘要，不开放模型调度权限 |
| `/native`、`/threads`、`/max-tokens` | 保留现有 llama.cpp 直达控制；后续映射到真实能力而不是改走 HTTP |

`/status` 增加当前 runtime／session 摘要；`/context` 增加每轮实际 runtime、节点、模型、会话世代及恢复事件。原始 prompt 和规范动作仍由现有共享记录／解码路径产生，禁止为每种引擎复制一份展示解析器。

### 配置与进程所有权

命名 runtime 配置与现有 HTTP `agentctl.json` 热加载需要明确分层：HTTP 字段继续沿用当前规则；Native 模型、context、batch、GPU layers 等启动参数不因写入 JSON 自动获得热重建能力。第一阶段先支持启动时读取命名配置，热切换与重建分开验收。

配置只允许引用部署者提供的凭据文件或既有安全来源，状态和帮助输出不得泄露 key。TUI 为每个托管进程记录所有权、生命周期和回收状态；attach 与 own 必须可见。复用现有网关启动器的清理语义，不另造一套只适用于 TUI 的后台服务管理器。

### 分阶段实施与验收

1. **控制面骨架：现有 Native 与 HTTP 两类接入（已实现）。** 已形成注册与能力边界，保持当前命令与一次性 CLI 可用。Native 请求字节、token／KV owner 和工具协议不变；HTTP 明确标为 fallback。公共会话描述仍属第四阶段。
2. **命名配置与安全切换（已实现）。** `/runtime`、严格配置校验、任务边界准备、Native 重建和失败保留旧值已验收。不承诺跨引擎续用 KV、命名 profile 热重注册或远端自动故障切换。
3. **本地引擎与已有服务托管（已实现）。** 本地 llama-server start／attach／stop、健康检查和退出回收已验收；11 项 C 进程检查及 REPL 外部进程边界测试通过。真实 b10938 完成启动、切换、一次模型调用、切回停止及当前 own 直接退出回收；Native 构建内启动独立服务也通过。未实现分布式托管、网关证书调度或远端自动故障切换。
4. **分布式观测与显式会话控制。** `/nodes`、会话世代、rank／worker 状态、可信回执、unknown 暂停和 KV 重建复盘。先接现有 Linux worker 和 MPI 控制路径，不让 TUI 绕过 D-DIST 直接调度。
5. **安全重建与组合路径。** 模型热切换、跨节点历史重建、A→B 流式预填充和扇出／汇合分别按对应契约验收；公共控制面不能改变其规范 token、权限或故障语义。

首轮验收至少覆盖：同一 Native 输入的既有字节／token 正确性不退化；HTTP 回退能力标记真实；失败切换不污染当前任务；不同会话不串历史；配置错误响亮拒绝；own／attach 退出回收边界正确；unknown 工具不会因切换而重发；复盘丢字节有明确计数。功能验收不新增性能结论，性能与分布式容量继续独立测量。

### 已实现的命名配置与切换

启动配置可增加 `runtimes` 数组。名称只能使用 ASCII 字母、数字、点、下划线和连字符；包括当前项在内最多 8 项。未知字段、重复字段、重名、非法 URL、非法数值和超容量均在启动时响亮拒绝。命名 profile 是**启动时快照**：本轮只保证原 `api`／`agent` 热加载规则，不声称修改 `runtimes` 数组后会在线重注册。

```json
{
  "api": {
    "url": "http://127.0.0.1:8000/v1/chat/completions",
    "model": "http-model"
  },
  "runtimes": [
    {
      "name": "local-native",
      "type": "native",
      "model_path": "/absolute/path/model.gguf",
      "backend_path": "/absolute/path/llama-runtime",
      "context_tokens": 4096,
      "batch_tokens": 512,
      "max_tokens": 512,
      "gpu_layers": 99,
      "threads": 4
    }
  ]
}
```

- HTTP profile 字段为 `name`、`type: "http"`、`url`、`model`，可选 `key` 和 `timeout_ms`；输出只显示非秘密 endpoint 和“已设置／未设置”，不显示 key。
- Native profile 需要 `model_path`；`backend_path` 可省略。数值为 0 或省略时，context／batch／max tokens／threads 分别采用 4096／512／512／4；GPU layers 直接使用配置值，省略即 0。
- `/runtime` 列出当前项、类型、状态、own／attach、模型、非秘密 target 与真实能力。HTTP 标 `fallback_http`；Native 标 `direct_kv` 和 `incremental_prefill`，未实现的能力不置位。
- `/runtime use NAME` 只在任务边界执行。HTTP 候选先完成 URL、模型和数据策略校验；Native 候选先在独立局部实例上完成真实模型打开，再提交注册表和全局实例交换。失败保留旧配置、旧实例和旧 KV。
- 成功切走 Native 会关闭旧实例；再次进入按 profile 重开模型。跨 runtime 的物理 KV 迁移和持久化 SessionHistory 仍待实现。
- 尚未打开的 Native profile 显示 `stopped`，成功准备后显示 `ready`。HTTP `ready` 表示配置已登记，不等于完成网络或模型健康检查。
- 当前构建不带 llama.cpp 时，Native profile 启动即拒绝，不会静默退化成 HTTP。

静态 HTTP profile 的初始 `ready` 仍只表示配置已登记；`/runtime attach NAME` 才执行网络健康检查。`start` 创建的 service 在健康检查通过后即为 ready／own。`/runtime restart` 尚未实现，停止项不会被 `use` 隐式重启。

`./cxf.sh native` 已实现：复用固定 b10938 原生构建脚本，使用显式 SDK、运行库与 GGUF 路径，进程内加载模型后进入同一 REPL。它不启动隐藏 HTTP 服务，不绕过原生模板／工具路径，额外部署参数原样透传。已连续两次实测真实构建、模型打开、`/runtime`、`/native` 和退出；第二次验证线程与生成上限参数透传。该入口管理 Agent 进程内的 Native 生命周期；独立引擎进程由上述 `/runtime start/stop/attach` 管理，二者不混为直接 KV 能力。

## 第一版 REPL：当前实现

### 目标与边界

第一刀是**行式会话 REPL**：一个持续运行的会话窗口，普通文本提交一次任务，斜杠命令在两次任务之间查看或调整配置。它不是 ncurses 全屏界面，不引入第二套 agent 引擎，也不改变现有 `agentctl` 的一次性执行模式。

复用边界保持在现有 `agentctl` 内：装配仍由 `ctl_setup` 完成，任务仍走 `ctl_submit → cxf_world_tick → agent_final`。交互层只负责输入、命令分发、配置写入和输出，不复制 INJECT / MATCH / EXECUTE / RECYCLE 控制逻辑。

本刀不做：流式 token 渲染、运行中取消或审批、rewind、GUI、能力根目录和信任级别热切换。后两者需要重建 world / 重渲染工具清单，不能伪装成普通配置项；`/context` 只做任务间复盘，不借机提供运行中 attach。

## 生命周期与任务语义

一键构建并进入会话：

```sh
# HTTP fallback：连接已经存在的 OpenAI-compatible 服务
./cxf.sh http

# llama.cpp 深度适配：构建 Native、进程内加载模型并进入同一个 TUI
CXF_LLAMA_SDK=/path/to/llama.cpp-b10938 \
CXF_LLAMA_RUNTIME=/path/to/llama-runtime \
CXF_LLAMA_MODEL=/path/to/model.gguf \
./cxf.sh native
```

Native 的三个路径变量默认值分别是 `build/llama.cpp-b10938`、`local-model/runtime/llama-b10938` 和 `local-model/models/Qwen3-0.6B-Q8_0.gguf`。SDK 与运行库必须同属固定 b10938；不匹配时构建脚本直接拒绝。原生启动不读取 HTTP `agentctl.json`，system 仍可用 `CXF_LLM_SYSTEM`，额外参数直接透传，例如 `./cxf.sh native --llama-threads 4 --llama-max-tokens 512`。双击窗口与显式 Native 入口共用 `build/cxf-native-cache` 下的已校验构建，按 SDK 和运行库目录区分。

显式 HTTP 入口默认连接 `http://127.0.0.1:8000/v1/chat/completions`，模型名为 `local-model`，工作根目录为脚本所在目录。

**三项都能改，但优先级不同，这一点文档上一版说错了**（写着"三项都可覆盖，无需修改脚本"，实测不成立）：

| 变量 | 生效条件 |
| --- | --- |
| `CXF_ROOT` | 只在命令行参数里出现，环境变量直接生效 |
| `CXF_LLM_URL` / `CXF_LLM_MODEL` | **只在 JSON 没声明该字段时**生效。若从示例复制的本地 `agentctl.json` 声明了这两个字段，改环境变量**不会**换端点；仓库仅发布 `agentctl.example.json` |

历史实测（2026-10-28 的 HTTP 默认入口）：`CXF_LLM_URL=http://… ./cxf.sh` 之后 `/status` 仍显示 `http://127.0.0.1:8000/…`。
原因在 `ctl_config_init`：先 `agent_llm_cfg_from_env`，再用 JSON 的 `present` 位图逐字段覆盖。

要临时换端点，两条路都对，选一条：

```sh
# ① 指向另一份 json（推荐：不碰仓库里的文件，key 也不会落进项目）
CXF_CONFIG=/tmp/my-endpoint.json ./cxf.sh http
# ② 或把 url / model 字段从 agentctl.json 里删掉，交给环境变量
```

`CXF_LLM_KEY` 按需从环境继承；JSON 里的 `key` 为空串表示清除。额外参数原样交给 `agentctl`，例如 `./cxf.sh --write /path/to/workspace`；`./cxf.sh --help` 查看启动说明。

等价的手动方式：

```sh
./build/agentctl --repl --root DIR [--config agentctl.json] [其他部署参数]
```

## JSON 配置与热加载

显式 HTTP 入口默认读取项目根目录的 `agentctl.json`；`agentctl.example.json` 是可分享的模板。本地文件已被 `.gitignore` 排除，写入真实密钥后建议执行 `chmod 600 agentctl.json`。

```json
{
  "api": {
    "url": "http://127.0.0.1:8000/v1/chat/completions",
    "model": "local-model",
    "key": "",
    "timeout_ms": 30000
  },
  "agent": {
    "budget": 0,
    "rounds": 8,
    "conc": 0,
    "rpm": 0
  }
}
```

- `api`：地址、模型、密钥和超时；密钥为空字符串表示清除。
- `agent`：上下文字节预算、轮数、并发声明和 RPM；0 的含义与对应斜杠命令一致。
- JSON 是持续配置源，字段优先于环境变量，也会覆盖会话中对应的临时修改。
- 每次普通任务提交前自动重读，无需重启；`/reload` 用于立即重读并查看结果。
- 解析或校验失败时保留上一份有效配置，并拒绝提交新任务。未知字段、重复字段、非法转义和数值溢出都会报错。
- 配置在任务边界生效；不会中断或改写正在执行的请求。目录根、写能力和信任级别不在 JSON 热加载范围内。

启动时装配一次 world，随后循环：

1. 打印 `cxf> ` 并读取一行；EOF 与 `/quit` 正常退出。
2. `/...` 进入命令分发，不提交给模型。
3. 非空普通文本调用同一个 run-one 辅助函数，任务结束后回到提示符。
4. 配置修改只发生在任务边界，对下一次提交生效。

当前引擎的 `final_h` 是累计终值日志，统计计数也是累计值。因此 run-one 在提交前记录终值偏移，结束后只显示本次新增部分；`/stats` 明确显示进程累计值。

直接启动的 `agentctl --repl` 默认为每条输入新建 `AGENT_PLAN_LOOP`。增加 `--agent-history` 后，新任务按[窗口工具协议](#同一窗口的跨轮工具任务)读取此前的真实回执。

## 第一刀命令

空参数表示查询；带参数表示设置并回显新值。非法命令、缺参数形式以外的多余参数、非数字和数值溢出都响亮报错，不猜测。

| 命令 | 行为 |
| --- | --- |
| `/help` | 命令帮助 |
| `/status` | 端点、模型、预算、轮数、配额、trace、信任级别与已提交任务数 |
| `/stats` | 当前 world 的累计执行统计 |
| `/tools` | 打印实际发给模型的工具清单 JSON |
| `/context` | 复盘最近一次任务的实际 LLM 输入、规范动作与结果码 |
| `/reload` | 立即重读 JSON；失败时保留旧配置 |
| `/model [NAME]` | 查询或修改 `g_llm.model`；若 JSON 含 model，下一任务前会被文件覆盖 |
| `/budget [N]` | 查询或修改 `agent_args_budget_set`；0 恢复引擎默认上限 |
| `/rounds [N]` | 查询或修改 `agent_set_max_rounds`；0 恢复引擎默认轮数 |
| `/conc [N]` | 查询或修改并发声明；实际与 RPM 一起通过 `agent_quota_set` 写入 |
| `/rpm [N]` | 查询或修改 RPM；`conc=0 && rpm=0` 为不限 |
| `/trace [FILE\|off]` | 查询、切换或关闭 trace；任务边界切换，新文件覆盖写 |
| `/native` | 查看 llama.cpp 模型、固定参数与可调整参数 |
| `/threads [N]` | 查询或在任务边界调整 llama.cpp 生成／批处理线程数 |
| `/max-tokens [N]` | 查询或调整下一次原生生成的 token 上限 |
| `/quit` | 关闭 trace、停止并释放 world，退出 |

只给 `/conc N` 且 `/rpm` 为 0 时必须警告：当前实现里它不会单独形成有效闸门。`/model` 只改模型名，不重渲染工具清单；`/trust` 本刀不提供。`/native`、`/threads`、`/max-tokens` 只在原生模式可用；线程与生成上限必须为正整数。

## 原生 llama.cpp 控制边界

原生 REPL 直接复用同一个 `AgentNative`／工具准备宿主，不启动第二个引擎。控制命令只发生在任务之间，运行中仍不可修改。

- `/threads N` 经 `cxf_llama_set_threads` 调用上游 `llama_set_n_threads`，同时设置单 token 生成与 batch 处理线程数。工具准备宿主经既有 owner 队列串行执行，不跨线程直接调用 llama。
- `/max-tokens N` 只修改下一次 `agent_native_chat_action` 使用的有界生成预算；不改变当前 prompt、KV 或工具协议。
- 模型文件、KV context、batch 和 GPU 层数参与引擎／缓冲创建，仍由启动参数固定。`/native` 必须标为重启生效，不提供假热加载。
- 当前采样仍为 greedy，未接入 temperature、top-p、grammar 等控制；没有真实后端能力的配置不得出现在 REPL。
- 修改失败时保留旧值并响亮报错；查询不泄露本地密钥，模型路径属于用户显式启动的本地部署信息。

## `/context`：最近任务的内存复盘

`/context` 无参数，在两次任务之间展示最近一次已结束任务。当前 REPL 阻塞执行任务，所以它不是运行中 attach；它也不是跨任务持久对话历史。尚无任务时明确提示，输出统一以 `[context] end` 结束，便于交互前端和测试确定边界。

每次 LLM 调用展示：

- 调用序号与 `agent_llm_chat_action` 的结果码；失败调用也保留，不只展示成功轮。
- 实际进入 LLM 能力的 prompt 原始字节，不从最终答案反推、不转述。
- 返回的规范动作：统一投影为 `DONE <args>` / `CALL <cap> <args>`；坏块报告偏移。
- 任务开始时的模型、端点、预算、轮数、工具清单长度快照，以及最终输出长度。热加载后的当前配置不能用来描述旧任务。

### 防过时契约

这里记录的是**真实 LLM 边界**，不是当前工具列表的格式化副本。唯一记录点在 `ctl_step_exec` 的 `agent_llm_chat_action(...)` 返回之后：`args/args_len` 是实际输入，`act/alen` 是实际规范动作。

1. 新增 `#call`、`#result` 以外的上下文记录类型时，prompt 仍按原始字节展示，**不得要求同步修改 `/context`**。
2. 新增工具时，展示只经共享 `agent_act_decode` / `agent_act_bytes` 遍历，不增加任何按工具名分支。
3. 底层动作编码变化时只更新共享解码器；禁止在 `/context` 养第二份动作解析逻辑。
4. 内存容量有界。事件表或字节池不足必须累计丢失事件数、prompt/action 丢失字节数并显示在摘要里，不能静默截断后伪装完整。
5. `/context` 独立于 `--trace` 和 `/trace`：trace 是落盘证据，内存事件日志是在线复盘数据源。
6. 不保存或展示 API key；任务快照不长期持有指向 store/blob 的指针。

容量是当前部署的复盘窗口，不是上下文协议的一部分。需要更长时间线时调整窗口或另做 trace 投影，不能为了展示改变引擎请求构造。

## 输出与错误

- REPL 默认在答案后打印一条本次任务摘要，不把累计计数冒充本次计数。
- `/stats` 才打印完整累计统计；段化直方图与耗时诊断仍保留在一次性模式。
- LLM 失败诊断沿用现有 `(last_status, last_rc)` 判据，成功不得打印成失败。
- 无法打开新 trace 时保留原 trace；命令错误不会终止会话。
- 单次任务没有新增终值时，REPL 回到提示符并可用 `/stats` 检查；进程退出码不因中途某个任务失败而钉死为 1。

## 后续扩展点

- 运行中取消、审批：需要 world tick 与终端输入的事件循环，不属于当前阻塞式 run-one。
- 持久对话：显式 session/transcript 数据结构、序列化与上下文预算，不能靠累计 `final_h` 或 `/context` 的最近任务窗口冒充。
- 公共 session／runtime 控制面按前述规划先服务现有 Native、HTTP 与后续分布式入口；只抽控制、账本和事件语义，不建立统一推理数据通道。第三个交互前端出现时复用该控制面，而不是再复制一套会话状态。

### 常驻 Windows 检查点连接

第一轮提供可选的单窗口接入。Windows 用获准的本机账号运行常驻进程，Mac 在指定接口监听。部署沿用已启用租约的汇总目录，把 `resident_checkpoint.py` 与 `windows_summary.py` 放在该目录，运行 `python -IB resident_checkpoint.py 私有配置.json`。Windows 配置含 `controller`（Mac 地址与端口的二元数组）、`ca`、`cert`、`key` 和 `client_sha256`（获准的 Mac 客户端证书 DER 指纹）。Windows 作为 TLS 服务端出示证书，即使 TCP 连接由 Windows 发起。

Mac 的节点配置保留原 `windows_summary`、`windows_standby` 与租期，增加 `windows_resident_checkpoint` 对象，提供 `bind`、`port`、`server_name` 和 Mac 本机 `ca`、`cert`、`key` 路径。`server_name` 匹配 Windows 证书。每窗口独占一个监听端口，等待已认证的 worker 就绪后再发起任务。热连接丢失时，当前同步保留原意图，沿用既有查账路径；重新打开窗口可建立新连接。正常 TUI 仅将检查点同步迁到常驻服务，模型生成、文件读取和恢复仍走已有路径。[双机复跑方法](benchmarks/METHODOLOGY.md#e106)
