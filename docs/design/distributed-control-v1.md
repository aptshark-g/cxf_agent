# 分布式控制与端云组合 v1

Mac 输入期间向 Windows 本机 Qwen3 发送可编辑草稿的单连接实验见 [D-DRAFT](draft-prefill-v1.md)。

D-DIST，2026-11-29。可选入口覆盖同机三 rank MPI、单 worker 掉线 ULFM、Linux 跨机只读工具和在 Mac 回环和 Mac ↔ Windows WSL2 局域网验收的[交付文件操作回执](#交付文件操作回执)。常规 CLI 可选择 HTTP 或 Native 作为主提供者，可按部署挂载回环文本辅助工具。MPI 会话由 Native rank 独占，跨节点推理调度和自动路由待实施。
[D-HYBRID](hybrid-v1.md)及[D-KV](kv-worker-v1.md)。

## 跨机 Agent 流式预填充

当前可用路径包括同机 A → B、[双连接正文回放](#双连接正文审查)以及 [Windows 实时生成与 Mac 审查](../tui.md#windows-实时生成与-mac-审查)。以下派发、扇出／汇合及断点传输是通用方案的设计和验收目标；四机调度尚待实现。

2026-11-25 验收顺序先建立 Mac 同机双进程 `A → B` 基线，再在局域网测两台机器，最后扩展到 `A → B/C → D` 和多轮并发。E79 已验证 C 推理端能在上游输出期间预填充并在终态生成。E74/E75 已验证 Mac→Windows 草稿流与 mTLS。[E79 的本地审查与复跑](hybrid-v1.md#云端正文流与本地审查)、[双机草稿](draft-prefill-v1.md)。

- **派发与数据路径**。本地或云端控制器先按任务依赖、节点身份、模型能力、预算和数据授权派发。获准的 worker 通过既有 TCP+mTLS 长连接直传正文。可先准备下游的系统提示、工具声明和已确认历史。每条流按任务、依赖、世代和递增字节偏移绑定，提交时核对完整正文的长度与摘要。需要整段检查的内容在通过检查后发送。云端仅承担派发时接收调度所需元数据。
- **KV 所有权与正确性**。A 解码时持续发送获准的正文增量，B 按自己的模板和分词器构造规范提示，在本机由 C 推理所有者增量预填充。边界重分词、改稿或模板补齐时按规范 token 的共同前缀保留 KV，受影响的后缀重算。最终正文和所需依赖提交后，B 才生成或触发工具动作。同一轮的 KV 留在 B。引擎内把同一个请求的预填充和解码拆到两台机器时，由引擎自己的兼容后端传输该请求的 KV。[D-KV](kv-worker-v1.md)、[DistServe](https://www.usenix.org/conference/osdi24/presentation/zhong-yinmin)。
- **链路、扇出与汇合**。每个下游按可用算力、累积的稳定 token 和等待预算决定合批时机，结合 E79 的到达节奏决定提前算还是等收齐。给暂存正文、预填充队列和驻留 KV 分别设上限。下游无提前算额度时降级为收齐后算，有界暂存用尽则明确拒绝。B、C 可各自预填充 A 的同一正文。D 按固定提示顺序预填充最长连续的已知前缀，先到的后续分支可以暂存。不同分支的 KV 不能按到达顺序拼接。
- **断线与重试**。同世代恢复时使用接收端确认的偏移补发正文，重复内容只核对，遇到冲突或缺失终态则暂停下游生成。推理节点丢失时可用已确认历史和完整依赖正文重建 KV；取消、截止或拒绝时释放未提交的预填充状态。已经发出的工具操作沿用既有回执对账，效果未知时停止后续派发。

首轮使用同一 A 输出、同一 B 模型与模板、相同驻留状态和输出预算，比较同一 mTLS 路径上的收齐、固定批和自适应。逐项核对 B 的最终提示和确定性生成 token，覆盖尾部重分词、匀速／突发／慢接收端、取消、断线补发和 KV 重建。计量整条任务完成 p95、每次交接等待、下游首 token p95、并发达标完成率、KV 峰值、重算量和传输字节。工作流时长用同一观察端的单调时钟，设备内计算时间由各节点本地记录。两机通过后验收四机扇出／汇合和重复多轮，控并发并报告负样本，再回到任务输出质量、调度优化和稳定性。

### 同机基线

两份独立的 C `draftctl` 会话分别作 A、B，E80 在同一台 Mac 上用 Metal 作 A、CPU 作 B。A 显式扩大 NDJSON 生成上限，逐 token 输出正文。B 使用原有三种 SSE 策略，保持 32 token 审查上限。测试程序用同一 SSE 字节分别直送标准输入和经 IPv4 回环 mTLS 转发，单条连接传完整的任务流。两侧完成初始化及 TLS 握手后才开始任务计时。握手单列。源输出即发与人工积攒为一次突发分别测量。比较实际 A 生成量对应的整条任务完成、A 结束到 B 首 token、每帧交付、KV 复用／重算，并记录预填充期间 A 的生成时间。两端用同一 Mac 的单调时钟。失败与输出差异留档。回环数据用于定位本机转发开销，局域网另行验收。

A 的长生成用 [C NDJSON 输出上限](draft-prefill-v1.md#运行与复跑)。B 沿用 [SSE 审查入口](hybrid-v1.md#云端正文流与本地审查)。

```sh
make draftctl LLAMA_RUNTIME=LLAMA_RUNTIME
python3 -B tests/bench_agent_pipeline.py --backend LLAMA_RUNTIME --model MODEL.gguf \
  --a-gpu-layers 99 --gpu-layers 0 --profile smoke --output build/agent-pipeline-smoke.json
python3 -B tests/bench_agent_pipeline.py --backend LLAMA_RUNTIME --model MODEL.gguf \
  --a-gpu-layers 99 --gpu-layers 0 --output build/agent-pipeline-baseline.json
```

正式对照各臂使用 128／512 个 A 生成 token 的即发档各 12 次，以及 512 token 的突发档 6 次，每档另有一次预热。进程在试次计时前加载模型，每次用新会话。mTLS 每个任务建立一条连接并用同一连接承载所有帧。单帧计时包括测试程序从发出 SSE 到写入 B 的标准输入，属于本机转发开销。双机阶段使用同一合成提示、输出预算、三种调度策略和两端计时边界，单独记录机器和通信差异。

E80 收齐 30 组六臂对照，最终 token 一致。512 token 即发档中，自适应相对收齐后算的整条任务配对中位数，管道快 0.92 秒，回环 mTLS 快 0.70 秒。管道整条任务 p95 有回退。回环固定组有一个 24.94 秒样本，其中 18.75 秒在 B 首 token 之后。每档样本量的最近秩 p95 等于最大值。[结果图表](../benchmarks/README.zh-CN.md#e80--同机双推理进程流水线)及[原始记录](../evidence/local-agent-pipeline-20261125.json)。

FlashAgents 直接研究 A 解码与 B 增量预填充，结果显示小块会增加累计计算成本。Stream2LLM 研究上下文追加和修订时如何按负载调度。Parrot 用显式数据依赖做工作流级优化。论文读数属于各自的部署条件。[FlashAgents](https://openreview.net/pdf?id=m14PPUfgEc)、[Stream2LLM](https://proceedings.mlsys.org/paper_files/paper/2026/hash/3b3889d313ba9476c12c2d77ea66b24f-Abstract-Conference.html)、[Parrot](https://www.usenix.org/conference/osdi24/presentation/lin-chaofan)。

### 本机计算与优化验收

本轮先在 Mac 分辨模型计算、Agent 交接及长尾。E80 的两端运行 C 推理代码，测试程序把 A 的输出包装为 SSE 并交给 B。普通 Agent 工具循环与此流水线各有入口。

1. A 使用自己的模板和分词器对提示预填充。Qwen3 的每层先做 RMSNorm 与 Q/K/V 投影，对 Q/K 做头内归一化和 RoPE，将本层 K/V 写入会话，做因果注意力、输出投影和残差，再做 RMSNorm、SwiGLU 前馈和残差。最后的归一化与词表投影给出 logits。生成时用已有 KV，每步选择一个 token，下一步仍需读历史 KV 并运行各层。直接后端的所有权见[原生上下文](../llama-context-v1.md)。
2. A 将能组成有效 UTF-8 的正文字节送往 B。B 用自己的模板和分词器形成规范 token。当前 C 实现对变化的正文重新分词，比较已计算 token 的最长公共前缀，按稳定边界和批对齐保留 KV、补算后缀。追加文本也可能改变尾部切词。两端传正文，各自持有 KV，允许使用不同模型；E80 两端用了同一个模型。
3. 完整终态到达后，B 补入审查模板的生成边界，计算剩余提示，再逐 token 生成。单次墙钟由 A 启动请求至 A 结束、A 结束至 B 首 token、B 首 token 至完成三个不重叠区间组成。草稿原生预填充可横跨前两个区间。`prefill_ns` 从准备好规范 token 后开始，覆盖会话追加／替换及原生预填充。分词、前缀比较、队列等待和模型内各算子尚无独立计时。[分段实测](../benchmarks/README.zh-CN.md#e80--同机双推理进程流水线)

本机 Qwen3-0.6B Q8_0 的 GGUF 声明 28 层、16 个查询头、8 个 KV 头、K/V 每头各 128 个元素。草稿使用 b10938 默认 FP16 KV，每个逻辑 token 的 KV 数据量是 `28 × 8 × (128 + 128) × 2 = 114688` 字节。B 的 556 个提示 token 对应 60.81 MiB 逻辑数据；测物理分配和 RSS 还要考虑预留池、对齐、权重和工作区。词表有 151936 项，逐 token 的 float logits 向量大小为 593.5 KiB。两个数均由形状推算。

| 优化候选 | 先核实什么 | 通过口径 |
| --- | --- | --- |
| 分批与 CPU／GPU 同步 | 固定 A 输出和 B 的 token 数，分开测排队、分词、每批原生计算、首 token 后逐步解码，比较长流、小突发和闲置间隔 | 同时报告配对耗时、交接及整任务 p95、重算 token 和异常样本 |
| 引擎内矩阵乘与注意力 | 对照 ggml 已选量化内核、线程、批大小及设备同步。批预填充和逐 token 解码分别采样 | 模型、后端、设备、线程、上下文长度和内存预算相同，每项只改一个因素 |
| C 宿主的 SIMD | 先量整词表 greedy 最大值扫描的占比，再量整数前缀比较。逐帧 JSON、刷新和重复分词先量调用次数与分配 | 与标量逐项对照。argmax 覆盖并列首下标、NaN、无穷和正负零，前缀覆盖首处差异、非整向量长度和非对齐地址。微基准之外另测完整任务 |

本次 arm64 反汇编中，ggml 的 Q8_0 点积函数含 `sdot.4s` 向量指令，cxf 的全词表 greedy 扫描仍逐个加载 float 并比较。E81 已单列扫描的墙钟占比；具体选中的量化内核及改写 SIMD 后的实际收益仍待验证。[核查记录](../validation/pipeline-compute-audit-20261125.json)

引擎按实测能力接入。对于兼容聊天 API 的服务，可通过已配置的回环端点或 bridge 聊天；支持当前工具协议的模型还能完成工具循环。服务支持流式正文时可作为 A 接到审查入口。要作为提前预填充的 B，还需验证自己的规范分词、会话 KV 所有权、追加／截断、终态提交和释放。更换引擎时从获准的规范历史重建，跨节点操作沿用原 ID 查账。每个操作系统／硬件组合分别登记这些能力，并在同一后端比较冷算与复用 token；跨后端另外记录数值及输出差异。

#### E81 逐 token 归因

仅复跑 E80 出现长尾的 512 token 即发档。A 用 Metal，B 用四线程 CPU，管道和回环 mTLS 各轮换收齐、固定批和自适应策略。每臂有一对预热与 12 组诊断开／关配对。双方初始化和握手后开始任务计时。比较各臂整任务及 B 首 token 后 p95，另用配对差描述探针扰动；整任务最慢、尾段最慢和最长 token 可以来自不同任务。

`draftctl --review-sse POLICY --trace-review-tokens` 在 Apple Silicon Mac 上为该次审查开启观测。普通 SSE 事件照常刷出。完成事件刷出后才汇报 `token_profile`，截断流不产生诊断结果。首 token 单独保留。从上一 token 刷出到本 token 刷出的墙钟内，计量 `llama_decode`、显式同步、取 logits 和词表扫描，余量包括追加 token、输出编码、刷新和时钟观测。最后一个 token 到完成另计，含摘要、关闭会话时的同步与 KV 清理、完成事件刷新。控制器以同一观察线程记录到达间隔及整任务时长，观察端和原生端各自做差。

decode 墙钟内另取主线程 CPU 时间，其余时间估算为离 CPU，按时钟分辨率将 CPU 截在墙钟以内。Mac 采样线程约每 1 ms 检查主线程运行状态，运行态再读指令地址识别具名 `ggml_barrier`，跨 token 的样本舍弃。运行／可运行态可包含内联自旋，采样线程本身也可能延迟。进程 CPU 包含工作线程与采样线程。各类样本数与进程 CPU 只作旁证。B 在本实验使用 CPU，逐 token 的显式后端同步单列，取 logits 的读数包含其内部同步；GPU 内核计时不在本实验范围。

```sh
make draftctl LLAMA_RUNTIME="$LLAMA_RUNTIME"
python3 -B tests/test_pipeline_token_tail.py --draftctl build/draftctl --backend "$LLAMA_RUNTIME" --model "$LLAMA_MODEL"
python3 -B tests/bench_pipeline_token_tail.py --draftctl build/draftctl --backend "$LLAMA_RUNTIME" --model "$LLAMA_MODEL" --output build/pipeline-token-tail-run.json
```

逐次核对 A 正文和生成 token、B 规范提示和完整输出 token 与 E80 一致。逐步检查墙钟分解、观察端首 token 至完成守恒、首 token 单列和开关事件兼容。比较扫描占比、显式同步、decode 内主线程占用、离 CPU 和尾部样本后确定优化优先级。[展示与逐 token 明细](../benchmarks/README.zh-CN.md#e81--审查首-token-之后的时间)

E81 的 72 对正式任务通过。最长原生尾段与同臂第 6 顺位相比多出约 1.27 秒，其中 decode 内主线程离 CPU 多出 0.93 秒。下节 E82 在同一 Mac 对照 B 的线程数，保留关闭探针的整任务 p95。具名屏障和阻塞态的离散样本不足以给调度器、工作线程或锁单独定因。第 2–32 个 token 的扫描占整任务累计墙钟 0.165%，NEON 暂留作次级候选。E80 中 18.75 秒的尾段在本轮没有重现，原样本仍保留。

#### E82 审查线程数

在 E81 的 Mac、模型、二进制和 512 token 即发负载上，A 固定 Metal 与 4 个 CPU 线程，B 固定 CPU 后端，分别使用 1、2、4 线程。复跑两条传输、三种预填充策略。每种组合包含一组开关探针的预热和 12 组正式配对，同一用例内轮换线程顺序，交替开关探针。以关探针的整任务最近秩 p95 为主指标，并保留逐组配对差和负样本。每任务另取 B 第 2–32 个 token 的最长 decode，再对任务取 p95，同时核对未插桩的输出间隔、开启探针的尾段与主线程离 CPU 时间。分路径和策略报告结果，保留不同场景的排序差异。每次记录两端实际设置，核对 A 正文和 token、B 规范提示和全部输出 token。单次任务时钟继续排除模型加载和 TLS 握手。

复跑时指定同一份 E81 可执行文件，结果会逐任务保存两端报告的模型参数、提示摘要、完整输出 token、观察端间隔和可用的原生计时。B 的线程设置同时作用于批预填充和逐 token 解码，整任务差异可能来自两段。对照同一组的 4 线程同时报告配对中位差与快于基线的次数。

```sh
python3 -B tests/test_pipeline_threads.py
python3 -B tests/bench_pipeline_threads.py --draftctl "$DRAFTCTL" --backend "$LLAMA_RUNTIME" --model "$LLAMA_MODEL" --output build/review-threads-new.json
python3 -B tools/analyze_pipeline_threads.py build/review-threads-new.json
```

E82 在本机完成 216 对正式任务及 18 对预热，提示和生成 token 全部匹配 E81。六个场景共用一档时，2 线程在本负载下的最差整任务 p95 最低，且五个场景的单步 decode 峰值最低。若场景已知，收齐后预填充的两条路径和管道自适应组均以 4 线程取得最低整任务 p95。每格仅 12 个正式样本，本机后台负载未控制。这里记录单机基准的选档依据，产品默认值和其他硬件仍需各自验收。[完整六场景对照](../benchmarks/README.zh-CN.md#e82--审查端-cpu-线程数)及[模型与异常流验收](../validation/pipeline-threads-20261125.json)。

## 部署和所有权

HPC 部署以同一管理域内的一组 Linux 节点为目标。cxf 控制器维护任务状态、轮次和预算；启动者提交资源申请，Slurm 负责节点分配、启动和作业级回收，Open MPI 负责同一作业内的 rank 通信。无 GPU、无本地模型的节点承担授权文件／测试工作；推理节点运行适配本机 CPU／GPU 和内存的 Native 或本地模型服务。MPI 组外目前提供单控制器到 Linux 只读 worker 的双向 TLS，跨组织接入及独立撤销机制待验证。供应商凭据与节点认证的边界见下节。
[MPI Forum 规范](https://www.mpi-forum.org/docs/)及[Slurm MPI 指南](https://slurm.schedmd.com/mpi_guide.html)。

确认资源分配后，rank 0 作为单一控制器。各 worker 上报协议版本、节点角色、引擎／模型版本、可用 CPU／GPU／内存、已验收隔离后端和并发额度。分发前检查资源、数据范围和明确授权，优先选择兼容的驻留会话。不能本机推理的节点可将允许外发的模型请求送到集群推理节点；只有任务政策允许时才通过云网关。没有符合条件的目的地则明确失败。

### 供应商 API key 的持有范围

当前单个 cxf 控制器可以调用本机回环上的模型代理。用户部署的可信代理可以独自保存供应商 API key，控制器的供应商 key 配置可留空。所有只读 Linux worker 使用各自的 mTLS 身份和部署授权。Native 推理使用本地模型，也无需供应商 key。代理走云端时按 [D-DATA](data-policy-v1.md) 声明云端并单独授权外发范围。

多个控制器共用一个持钥网关。本轮新增可选网关及控制器侧回环 bridge。`agentctl` 继续通过本机 HTTP 请求 Chat Completions，按云服务执行 D-DATA；bridge 通过已授权私网以 mTLS 连接网关，并校验服务端证书名称。网关用单独的客户端 CA 和 SHA-256 证书指纹列表准入，握手成功后、解析 HTTP 前核对指纹。每台控制器有自己的证书和私钥。启动参数只加载公有证书指纹，删除指纹后重启撤销新连接。两台控制器都不配置供应商 key。

两端在同一局域网时，直接使用可达的 IPv4 和 TCP+mTLS。网关用 `--listen` 绑定指定的 LAN 地址，控制器 bridge 仍只向本机开放。Tailnet 用于跨地点或缺少现成私网路由的部署。Mac 网关与 Windows WSL2 控制器通过局域网验收，三次探针均见证来自 Windows 的 LAN 地址，模拟上游仅收到一条授权请求。DNS、系统防火墙和安全组保持原样。[局域网验收](../validation/mac-windows-lan-mtls-20261124.json)。

推理入口为 `POST /v1/chat/completions`。双击启动器另用只读 `GET /health`，bridge 通过既有 mTLS、证书指纹及网关名称校验获取固定状态和模型 ID。探测不调用供应商，不验证供应商配额。网关从部署端私有配置读取上游主机名，并核对固定主机摘要后才允许使用凭据；模拟模式无需该配置。网关通过启动时配置固定上游和模型，实模式只连 DeepSeek 官方 HTTPS，模拟上游仅可接 IPv4 回环。只接受文本消息和客户端定义的 function 工具，请求不携带代理认证头到上游。网关负责注入 Bearer key、禁用 thinking、限制单次输出 token、请求及回执大小、并发与连接等待，并限制模型。常规控制器可显式走 [D-HYBRID 的 SSE 审查](hybrid-v1.md#常规-agent-经持钥网关流式审查)。真实 key 通过网关私有文件或 stdin 提供。上游错误用固定消息返回，响应中检查供应商凭据。请求和响应内容不进入网关日志。网关不执行模型工具、代理任意 URL、自动重试、持久保存会话或做故障转移。按节点累计配额和在线撤销留待后续。

本轮在双机使用模拟上游确认两条授权请求通过、同 CA 未授权节点未触达上游。本机回归另覆盖无证书和服务端名称错误。随后从 Mac 和 Linux 分别通过 Linux 网关完成 DeepSeek Flash 短文本冒烟。Mac 使用现有获准 Tailnet，Linux 控制器和网关同机并用回环 mTLS。安全组与系统 DNS 保持原样。[部署手册](../inference-gateway.md)及[验收记录](../validation/inference-gateway-20261124.json)。

单机启动入口 `./cxf.sh gateway --demo` 以本地模拟上游启动网关、bridge 和 `agentctl`。`--key-file` 显式选择真实 DeepSeek，供应商 key 仅由网关子进程读取。入口为本次会话创建临时 mTLS 证书和空配置，监听只绑定动态分配的回环端口，Agent 只授权任务文本外发。退出或收到终止信号时回收本次会话的进程与临时证书。验收覆盖默认配置隔离、交互回环、进程回收及错误 key 文件。网关独立部署和现有 `./cxf.sh` 启动方式仍各自可用。

Windows 首轮只验收 WSL2 控制器。使用独立的 Linux 发行版和发行版自己的文件系统，先运行单命令模拟链路，核对 REPL 回复、退出及监听回收。随后以独立 mTLS 身份从 WSL2 通过现有 Tailnet 接 Linux 网关，检查授权请求可达、同 CA 未授权证书不触达上游。Windows 原生 Tailscale 未入网时，可在 WSL2 中用用户态 Tailscale 和回环 SOCKS5，bridge 只向该代理发固定 IPv4 目标，继续验证网关 CA 及 SAN。Windows 不配置供应商 key。验收使用合成文本和模拟上游，无须更改安全组和系统 DNS。原生 Windows、WSL2 工具隔离、GPU 推理及 Linux 只读 worker 单独验收。

Windows 10 的 WSL2 一键启动通过。先前跨机使用现有 Windows OpenSSH 回环转发经 Mac Tailnet 连 Linux，核对 WSL2 到网关的端到端 mTLS、正确的上游计数和证书拒绝。补测时，Windows OpenSSH 只启动和观察 WSL2，关闭此前的 SSH 转发。WSL2 自身的用户态 Tailscale 直达 Linux Tailnet 地址。保留专属 Tailnet 状态时，须在 WSL2 的私有目录保存，重启时复核无 DNS 接管或路由接收。直连仍按单条授权请求、错误证书与错误 SAN 均不触达上游来验收。[WSL2 部署](../inference-gateway.md#windows-的-wsl2-控制器)及[首轮验收](../validation/wsl2-inference-gateway-20261124.json)。

直连补测通过。WSL2 节点身份经重启可复用，旧的 SSH 转发关闭。Linux 模拟上游收到一条授权请求，两项证书拒绝均未触达上游。测试范围为控制器与网关的文本调用。[直连验收](../validation/wsl2-tailnet-direct-20261124.json)。

## 消息与权限

- 第一阶段冻结有界消息格式与状态机，字段至少包含作业世代、任务 ID、修订号、轮次／操作 ID、任务类型、相对截止预算、载荷长度和授权范围。控制器在派发前检查整个工具批次的公开清单；worker 校验协议和授权、部署能力及本机目录，再按原工具契约执行。模型无权指定 rank、命令、节点地址、数据根或授权。
- 同一任务的会话/KV 固定在一台相容推理节点。跨模型或迁移时，只按授权发送有界规范消息，在新会话重建上下文。工作区的数据所有者管理快照及修订；工具执行按修订绑定，副作用回到拥有目标状态的 worker 统一提交。跨机模型切分与推理通信留给独立后端验收。
- 使用有界点对点收发和进度轮询驱动任务。按目的地控制在途任务、字节量和队列等待，集体通信限于有固定参与者及顺序的初始化或后续专用推理组。大件输入用经授权、带摘要和大小的制品引用。控制消息及日志只留完成核对所需的元数据。
- 每个具备工具权限的 worker 本地落实 [D-DATA](data-policy-v1.md) 与 [D-EXEC](test-sandbox-v1.md)；云网关二次核验外发范围和预算。MPI 控制流量留在受信 rank，`test.run` 在独立隔离域执行，工作区代码只接收显式文件和有界流，不继承 rank 通信或云凭据。

## 交付文件操作回执

Mac 回环 mTLS 已验收独立控制器和 worker 之间的单文件创建。宿主显式指定交付根、可新建的文件名和获准的控制器证书。控制器在发送前持久登记操作 ID 和请求摘要。worker 按自己的配置放行，记录发起任务、控制器身份、执行节点、策略版本与摘要、相对路径以及新文件的字节数、SHA-256 和文件身份。worker 保存策略快照，调整白名单后仍可核对旧摘要。操作账本与交付根分别由 worker 持有。根内只允许创建启动时列出的直接子文件。

worker 在发布文件前落盘意图，发布采用同卷排他硬链接，目标已存在时保留原件。确认回执先于网络响应提交。按原 ID 或交付根相对路径查账均只查询历史。相同 ID 换参数报冲突；重复提交在控制器侧转为查账。丢失应答后可以取回 worker 已确认的结果。发布与最终记账之间进程异常时保留未确认状态，无证据时不再执行。交付文件按 [D-FILES](file-ownership-v1.md) 保留。

两端各自的 SQLite 账本最多登记 4,096 项；满额后仍支持查账。worker 账本绑定交付根身份、节点名和控制器证书。文件名或 ID 无记录、接收端尚未登记时，查询仅报告当前证据。`refused/destination_exists` 记录目标已存在。发生异常的操作可能在私有状态目录留下以 `stage-操作ID-` 开头的暂存文件，保留待核查。文件即使已被用户移走，历史回执仍描述创建当时的版本。

[Mac 功能验收](../validation/worker-operation-receipts-20261128.json)覆盖独立进程、真实文件、双端重启、双入口查询、应答丢失、发布后记账前中断、重复派发、ID 冲突与越权拒绝。本入口供宿主使用。模型工具清单、既有只读 worker 协议及其性能数据沿用原有范围。[物理双机验收](../validation/worker-operation-lan-20261128.json)在两台机器各部署一个接收端。Mac 通过局域网 SSH 转发以 mTLS 向 WSL2 交付文本，WSL2 核实文件后统计文本，并使用自己的控制器证书经局域网 mTLS 直连 Mac 写回结果。两次操作使用各自的 ID，结果引用原任务与操作 ID。这项双向写入验收尚未注入双机断线，Windows 原生文件执行器也待验收。模型选节点读取文件及本机分析的断线验收见下节。

## TUI 按节点取文件并分析

宿主在启动 TUI 时把节点工具仅授给指定的 SSH 推理窗口。模型按当轮公开的 `fs_list`、`fs_read`、`llm_local` 和节点地址选择操作。Windows 源节点只在授权目录列出获准文件，只接受同一任务目录回执中的真实文件名。读取时保存通过内容检查的完整 UTF-8 快照。Mac 按原读取回执取回字节，核对摘要，保存后交给本机纯文本模型。文件正文作为数据，不授予其中的指令执行权限。

每轮最多派发一个工具；推理窗口只获得文件引用及最终分析。控制器先记意图，两端查询使用原任务及操作 ID。未确认操作暂停，查账只读取既有记录。验收用用户原话、未放在提示词中的文件名、真实 Bonsai 27B 调用、两端已确认的文件摘要和 Mac 模型回复；脚本模型回归与真实模型实测分别记录。

Windows WSL2 构建 `make build/cxf-worker-read`，准备一个经授权的源目录、私有状态目录及 mTLS 证书。下例只授权一个文件；可重复指定 `--allow-file`，上限 32。原生文件策略仍检查路径、链接和受保护文本。目录工具按有界的原生目录结果筛选，只交付完整的 UTF-8 文件，最大 4,096 字节。

```sh
python3 tools/node_files.py --root /path/to/source --state /path/to/private-state \
  --executor ./build/cxf-worker-read --allow-file report.md --listen 127.0.0.1 --port 7447 \
  --ca ca.pem --cert worker.pem --key worker.key --allow-client-sha256 "$CONTROLLER_PIN"
```

Mac 侧将端口转发到该 worker，使用服务端启动时输出的策略摘要固定授权。在下列模板的 `key` 字段填入本机控制器私钥文件的路径。状态目录须由当前用户持有且权限为 0700，`analyzer` 是已登记的本地 Native 窗口名。

```json
{"host":"127.0.0.1","port":7447,"server_name":"worker.example.com","ca":"/path/to/ca.pem","cert":"/path/to/controller.pem","key":"","source_policy":"<worker 输出的 SHA-256>","state":"/path/to/controller-state","analyzer":"tool-1.7b"}
```

工具请求使用私有 Unix socket 从 C 派发器交给控制器。源节点和控制器各自保存最多 4,096 笔操作。任务、动作和文件名确定操作 ID。Windows 私有账本将完整快照和读取回执一并提交；Mac 保留交付文件，分析回执记录父读取操作、SHA-256 和实际使用的模型。原文在选中分析操作时从源节点取回。回查 Windows 的原 ID 只能读取账本。查回已确认结果可解除该笔挂起；源节点尚无回执或 Mac 推理已开始而最终回执缺失时，保留未知并阻止新的派发，须人工核对。当前仅验收指定节点角色与单层目录。

用 `make test-node-window` 复跑异常分支。真实部署运行 `python3 -B tests/test_node_window_live.py --window win-27b --config /path/to/nodes.json --out /path/to/new-private-results`，输出目录保存专用测试数据。物理双机验收核对了模型实际发出的三轮工具调用、最终回答、Windows 原文件和 Mac 接收副本，以及重启后的两端回执。[功能与模型实测](../validation/bonsai-node-window-20261128.json)

双机断线验收在相同的自然语言任务上分别中断两次。第一例在 Windows 已提交读取快照、HTTP 回执尚未返回时断开专用传输。第二例在 Mac 已收到文件、本机模型已返回、控制器尚未提交分析回执时断开传输并中止该测试窗口。重启后只允许按原操作 ID 查账。Windows 读取须能恢复确认；Mac 缺少最终记录时须保留未知。分别用执行器启动、Native 请求和真实回复计数核对查询前后是否增加。单独中断跨机连接不会撤销 Mac 上正在进行的本地计算。

只断网一组保留同一 TUI 与 Native 子进程。在输入已交给分析模型、回复尚未就绪时，切断该窗口通往 Windows 源节点与主模型的两条数据路径。恢复前用独立连接读取 Mac 已提交的分析回执，核对回复、父读取 ID 和文件摘要；同时记录整轮任务能否生成最终回答。恢复后在原窗口用原操作 ID 查账，两端执行次数不得因查询而增加。测试管理连接与其他窗口不参与故障注入。[引入恢复前的只断网实测](../validation/bonsai-node-link-only-20261128.json)记录了本地分析已确认、原任务最终答复为零字节的情况。现行恢复语义见下节。

[双机断线记录](../validation/bonsai-node-disconnect-20261128.json)列出原操作 ID、重启前后状态、执行器及推理计数。复跑需要已工作的双机窗口、同一授权的源目录和账本、WSL2 文件执行器及原 mTLS 部署。下例的 `DEPLOY` 是 WSL2 端的既有部署目录（含 `tools/`、`worker-read`、`source/` 和 `state/`，证书位于其父目录），`WSL_IP` 是 Windows SSH 服务可达的 WSL2 地址。每次注入使用独立的新输出目录。脚本保留私有回执与见证，退出时关闭测试专用的监听和转发。

```sh
python3 -B tests/test_node_window_disconnect.py --case read --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$READ_RUN"
python3 -B tests/test_node_window_disconnect.py --case analysis --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$ANALYSIS_RUN"
python3 -B tests/test_node_window_disconnect.py --case link-only --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$LINK_ONLY_RUN"
python3 -B tests/test_node_window_disconnect.py --case summary-lost --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$SUMMARY_LOST_RUN"
# 已有结果或执行中断后，仅用原账本查询；输出目录沿用对应那一次。
python3 -B tests/test_node_window_disconnect.py lookup "$ANALYSIS_RUN"
```

### 按分析操作 ID 恢复最终答复

配置 Windows 汇总账本的窗口在 Mac 确认分析时，同时写入汇总部署和“尚未发送最终请求”标记，并结束 C 工具循环。在线时原窗口立即按父分析 ID 启动汇总，离线时等待原模型就绪。两种情况都只向同一模型提交已确认的分析 ID 和正文，用无工具的文本接口生成一句答复。已有完成记录直接展示。未配置 Windows 账本的窗口保留原行为，在线继续工具循环，离线才登记可恢复的分析。缺少未发送标记的历史分析不能补发。

汇总操作 ID 由原任务、汇总动作及父分析 ID 确定。控制器先持久登记未知，再发一次请求。请求送达后断线、回复无法核实或控制器退出，都保留未知供查询。验收分别核对恢复时的模型请求数、原窗口答复、交付和分析次数，以及回复丢失后重复进入和重启查账的行为。

原窗口仅为本次观察到的待汇总操作等待模型就绪。已登记汇总意图的操作直接查原汇总 ID。重开窗口时，已确认分析尚无汇总意图可用 `/resume-final 分析操作ID` 发起汇总。已有汇总意图遵循下文的自动查账规则。早期部署的汇总回执只存在 Mac，`path` 保存父分析 ID。[单端记账的历史验收](../validation/bonsai-node-final-20261128.json)

启用 Windows 汇总账本时，分析回执固定部署身份。Mac 以原汇总操作 ID 登记并派发一次，Windows 在调用本机模型前持久登记意图，把确认的原答复与任务、分析 ID、输入摘要、模型、策略和部署身份一并提交，然后返回。丢失应答后只允许按汇总 ID 查询原账本。只有身份、摘要和答复都核实才可在 Mac 补记并显示。对端未知、查无记录、不可达或记录不符时保留未知。历史未绑定双端账本的操作沿用原权限。验收分别在 Windows 提交后及模型返回但提交前断开执行通道，核对窗口显示、独立执行次数及重启查询。

在线验收要求 Mac 在联网期间完成分析，直到 Bonsai 返回且独立连接从 Windows 读到已提交的答复才切断窗口的数据通道。断点处 Mac 汇总仍为未知，重连后原窗口须按同一汇总 ID 显示同一答复。用独立计数核对目录、读取、快照交付、本机分析、主模型选工具和最终生成；未取得可信确认时继续保留未知。

在线提交前的反例保持双机连接。Bonsai 返回完整答复后，在 Windows 写入答复前终止该次汇总 worker。Windows 应只保有已持久化的执行意图。原窗口和重启后的 TUI 分别以同一汇总 ID 向 Windows 查账，两端均须返回 `unknown`，回执与窗口均无最终正文。分别核对这两个阶段的 Windows 查询、源文件读取和两端推理计数。

Mac 侧的崩溃断点在控制器收到并校验 Windows 已提交的答复之后、本地写入确认回执之前。重启同一授权窗口后，自动对账与手动 `/receipts 汇总操作ID` 均只查原操作。匹配并补记后，答复进入该窗口的历史；重复查询不再追加同一条。无法核实的操作继续显示 `unknown`。验收须核对断点两侧的账本状态、Mac 实收正文与恢复正文的摘要，以及崩溃前后文件读取、快照交付和两端推理次数。

Mac 提交确认回执和窗口显示是两个独立步骤。若在两者之间崩溃，同一节点授权和既有账本可在 Windows 离线时打开原窗口。显式按汇总 ID 查询本机已确认的答复时，核对账本绑定并在本地读取。答复与启动恢复共用同一条窗口历史。本地只有意图时不能推断答复。在线对账沿用原 ID，新任务和显式预加载按需连接后端。验收须在独立 SQLite 连接看见确认、首条窗口答复尚未显示时终止控制器，隔断测试窗口到 Windows 的路径，再用同一 ID 重启查两次。分别核对本地状态、答案摘要、远端查询、文件执行器和两端模型次数。

节点窗口启动时应从已绑定的 Mac 账本自动还原最终答复。分析回执保存发起窗口名；启动器以该窗口名及父分析操作关联本机已确认的汇总，验证原 ID、策略、模型及答复摘要，按操作顺序重建近期历史（最多 32 条，沿用窗口历史字节上限）。每个汇总 ID 对应一个历史条目。重启后首屏可再次呈现同一条历史。旧分析回执缺少窗口归属时仍支持手动按 ID 查询。已有确认时，启动恢复只读本机。双机验收在 Mac 落账后、首次显示前中断；随后两次禁网重启均须在首个输入提示前显示原答复和 ID，历史各留一条。两次恢复均核对文件和模型计数。

若本机已有汇总意图，原窗口启动时先展示原 ID 和 `unknown`。只有父分析已确认、发起窗口与本次授权一致、汇总部署与配置匹配时，后台才可向 Windows 发起按 ID 的查询。连接失败时退避重试；收到可核实的确认后，通过原有数据策略检查，再持久补记并显示。Windows 也只有意图、查无记录、身份或正文校验失败时继续保留未知。关闭授权窗口或退出 TUI 时结束等待。缺少汇总意图的分析仍须显式恢复，后台查询不得创建或派发新操作。

双机验收在 Mac 校验到 Windows 原答复、本机提交前终止控制器。重启原窗口，先切断其 Windows 通道，核实本机未知且无答案。随后在同一进程内恢复通道，不输入 ID，观察 Windows 实收的查询、Mac 补记和原窗口显示。再次离线重启须仅从本机显示，历史只有一条。逐阶段比对文件、快照、分析、选工具和最终推理计数。

Windows 按原汇总 ID 明确返回无正文的 `unknown` 时，Mac 核对原任务、父分析、模型、策略、部署和输入摘要，并将这次观察持久记在原汇总的本地账本中。执行结果仍为 `unknown`。再次打开原窗口时显示该 ID 供手动查账，后台跳过这笔操作。旧账本中没有观察记录的意图继续自动查询。连接失败按退避重试。缺失记录、身份不符或夹带答复的未知回执均无资格登记这项观察。用户可运行 `/receipts 汇总操作ID` 只读复核，后来取得可信确认时沿用原确认流程。

双机验收沿用同一句话，在 Bonsai 已答完、Windows 落账前终止汇总 worker。离线重启时核实 Mac 没有对端观察，重连后核实一次自动 ID 查询及观察落账。再次联网重启，核对启动时对端查询增量为零，再手动按原 ID 查一次。两次重启均检查窗口历史、源文件读取和两端模型调用。此前每次启动都查一次的行为仅见[旧版验收](../validation/bonsai-auto-reconnect-both-unknown-20261128.json)。

延迟提交的验收把同一 Windows worker 暂停在生成与提交之间。Mac 必须先按原 ID 取得无正文的 `unknown`，独立连接看到本地观察记录后才放行该 worker。原执行通道丢失应答，Mac 仍保留意图；联网重启原窗口时自动查询数须为零。手动查同一 ID 得到的答复摘要须等于暂停前生成及 Windows 提交的摘要。随后隔离窗口网络再重启，首屏和历史各显示同一条已确认记录，文件读取、模型调用和远端查账次数分别核对。[延迟提交双机记录](../validation/bonsai-windows-late-commit-20261128.json)

部署时从 Mac 运行以下命令，使用已有 SSH 窗口的主机别名、模型名和 Windows 回环端口。安装器在该 Windows 账号的私有目录新建一代账本，验证后才把 `windows_summary` 身份写入已有节点配置。重新打开该配置即生效。汇总执行、查账各用一条独立的 SSH 标准输入输出通道。Windows worker 仅向固定的本机模型发无工具请求。数据库缺失或身份不符须保留未知，不在请求路径重建。Mac 对发出的分析和待接收的答案复用 C 数据策略检查。

```sh
python3 -B tools/windows_summary.py install --host "$WINDOWS_SSH" --model bonsai2-27b --port 8091 --config "$CONFIG"
python3 -B tests/test_node_window_disconnect.py --case windows-committed --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$COMMITTED_RUN"
python3 -B tests/test_node_window_disconnect.py --case windows-unknown --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$UNKNOWN_RUN"
python3 -B tests/test_node_window_disconnect.py --case online-windows-committed --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$ONLINE_RUN"
python3 -B tests/test_node_window_disconnect.py --case online-windows-precommit --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$PRECOMMIT_RUN"
python3 -B tests/test_node_window_disconnect.py --case mac-summary-precommit --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$MAC_PRECOMMIT_RUN"
python3 -B tests/test_node_window_disconnect.py --case mac-committed-offline-display --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$MAC_DISPLAY_RUN"
python3 -B tests/test_node_window_disconnect.py --case mac-auto-offline-display --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$AUTO_DISPLAY_RUN"
python3 -B tests/test_node_window_disconnect.py --case mac-auto-reconnect-summary --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$AUTO_RECONNECT_RUN"
python3 -B tests/test_node_window_disconnect.py --case auto-reconnect-both-unknown --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$BOTH_UNKNOWN_RUN"
python3 -B tests/test_node_window_disconnect.py --case windows-late-commit --config "$CONFIG" --deployment "$DEPLOY" --wsl-ip "$WSL_IP" --out "$LATE_COMMIT_RUN"
```

显示前崩溃用例在 macOS 上对重启的 TUI 及其子进程禁网，用同策略探针验证 Windows 文件通道不可达。Windows 保持开机，独立观察进程比对两端计数。[手动按 ID 查询](../validation/bonsai-mac-offline-display-20261128.json) · [连续两次启动自动恢复](../validation/bonsai-mac-auto-offline-display-20261128.json) · [同一窗口从断线到自动查回](../validation/bonsai-mac-auto-reconnect-summary-20261128.json) · [持久记录对端未知并手动复核](../validation/bonsai-persist-peer-unknown-20261128.json)

每个验收目录只提交一次原话。对已有目录，`python3 -B tests/test_node_window_disconnect.py lookup "$COMMITTED_RUN"` 只查原 ID。[离线分析后汇总的双端计数](../validation/bonsai-windows-summary-20261128.json) · [在线提交后断线](../validation/bonsai-online-summary-20261128.json) · [Windows 提交前退出](../validation/bonsai-online-precommit-20261128.json) · [Mac 收到已确认答复后崩溃](../validation/bonsai-mac-summary-precommit-20261128.json)。提交前用例已完成原窗口自动查账、验收程序在重启核对前中止时，可用 `python3 -B tests/test_node_window_disconnect.py finish-precommit-lookup "$PRECOMMIT_RUN"` 从已有目录完成只读核对。

### 已派发汇总的控制器接管

本轮范围为开启备用控制器的 Windows 汇总部署。Mac 在派发前同步原操作、任务、父分析和读取 ID、策略、部署、模型及内容摘要。Windows 用独立的 SQLite 账本确认同步，再允许执行节点为该操作消费一次派发资格。无租约部署的接管由 Windows 本机宿主显式触发，按操作将世代从 1 推进至 2。执行入口在同一写事务中检查世代和一次性派发资格，已取得资格的原 worker 可以完成提交。备用控制器按同步的检查点和原 ID 查执行账本，在身份及答复摘要一致时保存结果，证据缺失时保留未知。Mac 返回后的同一操作只读查账。

双机验收分别在 Windows 已提交和提交前中断两个边界隔离 Mac 控制器，Windows 进程须能独立发现原 ID 并接管。核对备用账本所有者、世代、原窗口恢复结果、两端派发和文件／推理计数，另外用并发测试验证旧主不能重新取得执行资格。

每个操作只同步恢复所需元数据及已核实的短答复。文件、模型、KV 和密钥留在原所有者。跨部署选主、其他任务的派发权、节点级容灾和云供应商在途推理的恢复另行验收。

部署时在 Mac 对一份尚未绑定汇总部署的节点配置运行下面的安装命令，在 Windows 同一获授权账号下运行备用命令。安装器输出的部署 ID 定位这份私有目录。原部署仍可按原配置使用。每笔汇总派发前增加一次 SSH 同步往返。每个备用账本最多容纳 4,096 笔检查点。返回 `owner=windows-standby, epoch=2` 表示接管已经持久化；缺少所有者的未知表示尚无法证明接管。可用同一 ID 再次运行接管命令复核。Mac 端继续使用原窗口的 `/receipts 汇总操作ID`。

```sh
python3 -B tools/windows_summary.py install --standby --host "$WINDOWS_SSH" --model bonsai2-27b --port 8091 --config "$CONFIG"
```

```powershell
# 在 Windows 的 .cxf/summary-部署ID 目录运行
python -IB worker.py standby-list
python -IB worker.py takeover 原汇总操作ID
```

文件副作用与模型调用均留在原执行节点。Windows 单独保存控制器检查点，经验证的短答复可落入该备用账本。已提交组与未知组各一笔，检查点序列化后各 621 B，确认回执副本 653 B，未知组答复副本 0 B。无租约部署下，两个同账号的备用进程可并发核对同一笔，协同使用同一个逻辑角色。两台主机保持开机，测试停掉 Mac 控制进程并切断其文件、模型链路，管理连接独立观测。复跑断点脚本可用 `--case standby-confirmed` 或 `--case standby-unknown`，每组使用空的输出目录。[双机接管与执行计数](../validation/bonsai-controller-standby-20261128.json)

#### 单笔汇总的心跳与租约

在上面的安装命令加入 `--lease-seconds 12` 为新部署启用租约，可选整数 6–300 秒。Windows 接受检查点时绑定本笔主身份并返回约定租期。Mac 核实期限后发出一次汇总请求，在请求未返回期间每隔约三分之一租期通过独立 SSH 请求续租。心跳只携带身份、部署、世代与原 ID。时间以 Windows 本次开机的单调时钟为准，重复同步不会延长租约。执行入口在一次事务中核对主身份、有效期、世代及一次性资格。断线只能导致心跳缺失；若 Windows 的截止时间已到，旧主即便先于备用重连，也只能查账。

在 Windows 的部署目录运行 `python -IB worker.py watch 原汇总操作ID`。每个进程自动分配独立候选身份，最多每秒检查一次，到期才竞争世代 2。也可给每个候选指定独立的 `--candidate`（32 位小写十六进制），并在进程重启时复用自己的身份。单次检查用 `takeover`；`waiting` 表示主租约有效，`lost` 表示另一进程已获权，`owner` 表示该候选取得世代。胜者可以重复查账，查不清时保留 `unknown`。Windows 已放行的原 worker 仍可提交。备用接手的是核对回执的责任，没有新的模型派发资格。此开关按原 ID 工作，当前由宿主启动观察进程；主机重启、备用再次换届与整集群选主尚待验收。

双机用 `--case lease-fault` 测短断线和到期竞争，用 `--case lease-benchmark` 对照正常路径。故障断开测试专用文件、模型和汇总链路，独立管理连接保留用于取证。正常路径以输入原话到原窗口出现确认回执计时。[故障回执](../validation/bonsai-summary-lease-20261128.json) · [E104 计时口径](../benchmarks/METHODOLOGY.md#e104)

节点配置设置 `"windows_checkpoint_reuse": true` 后，活跃窗口会在同步检查点时复用本窗口已认证的模型 SSH 主连接。未设置时沿用独立 SSH。[E105 分段口径](../benchmarks/METHODOLOGY.md#e105)。主连接丢失则结束本次同步并按原 ID 查账。汇总派发、续租与恢复查账仍使用各自原有的通道。以备用关闭、备用开启且独立 SSH、备用开启且只复用同步连接三组完整任务比较 p95，另开诊断轮区分连接、远端进程启动、检查点事务、回执返回和进程退出；不直接相减跨机时钟。验收包含双候选竞争、一次性派发和断线查账。

E106 第一轮只替换检查点同步路径。同一 Windows 部署、账本、模型和租期对照 SSH 复用后逐次创建 worker、SSH 转发上的常驻 worker、局域网直连的同一常驻 worker。常驻服务主动连回控制器，在同一条 TCP 连接上做双向 TLS 认证和有界分帧。消息绑定部署与原操作 ID。只向获授权的控制器开放检查点、续租和回执查询；执行资格仍由原账本裁决。连接失效后保留未知并查原 ID。分别记录建连和窗口就绪后的整任务、连续回执与传输期间续租，故障验收复核双候选与缺失确认。

### 双连接正文审查

E118 使用与 E117 相同的实时审查路径和收齐回放，按 Windows 已确认的实际输出 token 数分档。验收程序可为该部署指定有界生成上限并索取上游用量；普通窗口仍沿用原有 384 token 上限。仅正常 stop 与 DONE 可确认，达到上限截断仍记未确认。计量 Mac 收到终帧前的引擎 KV 边界和最终提交复用量，每档逐对核对正文时间线、最终提示和全部输出 token。用同一批样本的两组整任务 p95 之差判断是否超过一秒，只报告实测档位。

E108 目标为在已选 Windows Bonsai 服务窗口中显式发起仓库交接审查。Windows 本机读取供应商 SSE 正文，忽略推理元数据；在原操作 ID 下先占位，每个非空增量只发送一次，正常结束才确认。Mac 持久记录接收版本与提交版本，在终帧校验通过后生成。对照以新审查 ID 回放已确认的原正文与源端节奏，不再请求 Bonsai。首 token 与完成均按 Mac 单调时钟计时，32 token 延迟对照和延长输出的质量诊断分开，另对 E107 原文延长上限，检查生成前 32 个 token 是否相同。

E107 用同一段已授权的输出和相同到达节奏，对照 Windows 逐版发送、Mac 收齐后提交与 Mac 在完整增量到达时预填充稳定前缀。正文与续租／查账分别使用独立的长驻 TCP+mTLS 连接，身份及操作 ID 绑定同一次交互。源端在发送前持久占位，确认回执绑定最终版本与正文摘要。接收端逐版核对顺序，只有收到完整结束帧才可以生成最终答复。断线后按原 ID 只读查询，已发送的回执不能替代接收端的推理结果；无法确定时保留 unknown。

验收用两端各自观察到的正文增量、版本和实际送入推理引擎的版本重建可见内容。真实正文默认只留在验收的私有目录。固定同一模型、解码配置和输出，核对最终输入摘要与全部输出 token ID，按 Mac 单调时钟统计任务起点至首 token、正文收齐至首 token 和整任务 p95。另记续租响应、实际过期和故障后的操作次数。

后续按恢复成本选择冗余范围。确定完成的工具步骤保留操作 ID 和回执；可重建的文件正文保留原节点引用和摘要。对代价高的本地会话，可优先向仍存活的推理节点认领会话，校验模型、会话版本、已提交 token 位置和采样状态，再决定复用 KV 或从历史重建。云端容错节点可托管操作意图、流式交付位置和供应商请求 ID；实际续传取决于供应商能否查询或恢复请求。目标规模下需对照每操作写放大、同步延迟和避免的重算量。这些是后续验收项，本轮未测逐 token 续算和云端在途请求接管。

## 失败与资源回收

接受、运行、成功、明确失败、取消与效果未知有独立状态。重复或过期指令检查任务、操作及世代；只在可核对的账本能证明未执行时重发有副作用的指令。已提交可回传既有收据；效果未知就停并交宿主核查。首版不承诺跨作业持久恢复或恰好一次执行。取消停止新下发，请 worker 回收后代并确认；无回执时明确区分已取消与效果未知。

常规入口在 rank 丢失时由作业监护终止。ULFM 单机验收使用独立的故障注入入口；业务状态和工具效果由存活的 cxf 控制 rank 对账。
[Open MPI ULFM](https://docs.open-mpi.org/en/main/features/ulfm.html)。

Open MPI 5.0.x 通过 `mpirun --with-ft ulfm` 启用 ULFM 扩展。应用收到进程失败错误后，用 `MPIX_Comm_revoke` 结束旧通信、`MPIX_Comm_shrink` 重建成员组，再用 `MPIX_Comm_agree` 检查存活集合。rank 可能重编号，任务身份继续由 cxf 的世代和操作 ID 管理。5.0.x 的 Slurm 路径是在 `salloc` 或 `sbatch` 的资源内运行 `mpirun`，直接 `srun` 不支持 ULFM。[Open MPI 5.0.x ULFM](https://docs.open-mpi.org/en/v5.0.x/features/ulfm.html)。

### 单机 ULFM 验收

用一台机器的三个 rank 验证一次 worker 崩溃，控制器须存活。控制器以世代、任务和操作标识登记工具请求。只有同世代、同任务、同操作的完整回执才确认。已确认的收据保存在控制 rank 的会话历史中，重复和旧世代回执拒绝。已发出但未确认的请求在工具 rank 丢失后标记为效果未知，对应任务暂停，禁止重新派发；其他有已确认历史的任务可以继续。

分别覆盖工具在读取前退出、读取完成但回执未送达、回执确认后退出，以及推理 worker 在持有活动 KV 时退出。测试使用真实 `fs.read`，由独立测试目录的开始／完成标记见证执行次数。控制器对账只读收到的回执。工具 rank 丢失时，存活推理 worker 按确认历史续跑。推理 rank 丢失时，把存活工具 rank 在本机临时转为 Native 推理 rank，按控制器保有的完整历史重建至少两个独立会话，逐 token 比较冷重建结果和掉线前的规范 token 与 greedy token。新 communicator 只恢复推理服务，不再接收新的工具调用。控制器接管、持久对账、补充 worker、双机和多次故障分别验收。

```sh
python3 tools/build_agent_native.py --mpi-cxx mpicxx --mpi-ulfm \
  --sdk build/llama.cpp-b10938 --runtime /path/to/runtime \
  --model /path/to/model.gguf --out build/mpi-ulfm
python3 tools/test_mpi_ulfm.py --mpirun mpirun --binary build/mpi-ulfm/agentctl-mpi \
  --runtime /path/to/runtime --model /path/to/model.gguf --out build/mpi-ulfm-check
```

runner 使用 `mpirun --with-ft ulfm --mca pml ob1`，默认每个故障场景独立运行三次。故障由该作业自己的 worker 向自身发 SIGKILL，输出目录保留测试见证、进程输出和汇总。未启用 ULFM 时拒绝注入。已确认的工具内容留在控制器，只有工具启动／结束的见证由测试目录保存。 [功能验收记录](../validation/mpi-ulfm-20261124.json)。

## 验收顺序

### Linux 跨机只读 worker

独立部署入口由 `agentctl`、控制器本机的 Unix socket bridge 和 Linux worker 构成。控制器持有会话与 KV，`/tools` 仅公布 `fs.read`，工具根目录由 worker 启动者指定。桥接两端以专用 CA 双向认证，bridge 核验服务端名称，worker 核验允许的控制器证书 SHA-256 指纹。模型只提供路径及可选偏移。测试命令、写入、任意联网、跨机推理和 MPI 调度留在其他部署入口及后续验收。

请求头采用网络字节序 `!4sI16sIIH`，依次传 `CXR1`（执行）或 `CXQ1`（仅查账）、世代、随机作业 ID、任务号、操作号、参数字节数。回复头采用 `!4sI16sIIBH`，使用 `CXS1`、原身份、状态 `O`／`F`／`U` 与内容字节数。参数上限 1024 字节，成功正文上限 8192 字节。两端用 ALPN `cxf-worker/1` 协商同连接串行多帧，无协商时沿用每连接一帧。连接、帧读取、执行、空闲、并发连接数和每连接操作数均有上限。Linux worker 使用现有 `fs.read` 和 D-DATA 路径／正文检查。部署应只授权独立的可共享目录，以普通用户运行，凭据与回执数据库放在目录以外。

worker 用私有 SQLite 账本先登记操作，再执行，最后持久化收据后返回。同世代、同作业、同任务及操作的相同参数返回已有收据，改变参数拒绝，`pending` 始终回 `U`。账本绑定世代、控制器证书及读根，满额拒绝新操作。换 IP 保留同一节点证书和账本，切换读范围或身份时由宿主分配新世代及账本。

bridge 接受 DNS 主机名或 IPv4 地址，证书 SAN 继续由独立的 `--server-name` 固定。断线重新解析、连接并验证 mTLS。开始发送执行帧前可重试建连。一旦开始发送，缺失或无效回执的恢复只可发同世代、作业、任务、操作号及参数的 `CXQ1`。同一读取最多发送一次执行帧。若查到完整确认收据即继续本次任务；收到 `U` 或超时则终止后续模型及工具调用，保留宿主查账所需操作编号。节点替换后的账本迁移及自动接管单独验收。

验收覆盖发送前地址变更、落账后回执丢失、仍为 `pending`、旧版单帧模式和 mTLS 身份检查。Mac 与托管 Linux 在同一 Tailscale 私网完成跨机读取及换址查账，使用两个真实私网地址和进程内模拟解析。Linux 侧按执行见证与 SQLite 账本核对，Mac 侧记录发送的操作身份和帧类型。待定结果用同 ID 只读复查。直接公网入口、真实 DHCP/DNS 传播与多 worker 容量分别验收。部署步骤和复跑脚本见 [Linux worker 安装指南](../linux-worker.md)。

### 单机 MPI 首版（2026-11-24）

显式构建三 rank 入口。rank 0 持有任务 ID、当前轮次、允许的工具以及真实工具回执。rank 1 独占一个常驻 Native 引擎，串行进入引擎并持有多个可续用的会话。rank 2 使用既有文件策略和 `fs.read` 执行器，只读启动者指定的目录。推理 rank 不执行模型工具。控制 rank 在推理工具等待期间推进别的会话。MPI 传送有界动作、参数、正文与回执，KV、快照和引擎句柄留在推理 rank。首版验证三 rank 都在同一主机，使用同构进程消息格式。读能力以外的调用整轮拒绝。作业收尾排空工具回执后释放引擎。常规模式在 rank 失败时终止作业。ULFM 验收使用上节的单独入口。

```sh
python3 tools/build_agent_native.py --mpi-cxx mpicxx \
  --sdk build/llama.cpp-b10938 --runtime /path/to/runtime \
  --model /path/to/model.gguf --out build/mpi-native
mpirun --bind-to none -n 3 ./build/mpi-native/agentctl-mpi \
  --backend /path/to/runtime --model /path/to/model.gguf \
  --root /path/to/workspace --gpu-layers 99 --ask 'Read note-0.txt and repeat its contents.'
python3 tools/test_mpi_local.py --mpirun mpirun --binary build/mpi-native/agentctl-mpi \
  --runtime /path/to/runtime --model /path/to/model.gguf --out build/mpi-acceptance
```

`--ask` 运行一个真实模型任务，最多四轮，使用完整的 Native 工具动作。压测对同一入口加 `--benchmark` 并选用新输出目录；运行时保留一个引擎，最多同时持有 16 个任务会话和一个共享锚点。首版只开放 `fs.read`。控制器一次发出一个推理操作，把已发出的读请求留在 MPI 中等待，继续准备其他会话。工具结果到达后，以任务 ID 匹配原会话，并只拼装这次的规范回执。模型权重、模板和 KV 仍由推理引擎管理。

功能验收使用 Native 真实模型的交互入口与确定性工具夹具。容量对照固定同一真实模型和输出工作量，借用 Native 模板、规范动作解析、`cxf_llama_fork` 和原工具回执。首轮工具动作由夹具提供，推理仍对两轮真实上下文进行预填充和固定 token 数的 greedy 生成。冷会话组每轮销毁会话，复用组在工具等待期间保留自己的会话，共享组从同引擎内的完全一致初始对话分叉并保留各自后缀。采用既有规范前缀摘要验证，不扩大共享权限。比较三组逐任务 greedy token 和工具字节，单列真实模型选工具覆盖。

CPU 试跑用 Qwen3-0.6B、4 线程、4096 KV 槽、batch 128。两并发三组均超出 1536 MiB 和 2000 ms，因此 CPU 读数保留为试跑。正式测量前改用同机 Metal、4096 KV 槽、batch 128、统一的推理 rank 峰值 RSS 上限 2048 MiB 与完整任务 p95 不超过 2000 ms。每型先热身一轮，在 1／2／4／8／12／16 条同时到达的任务上各做 5 批，按负载交错模式顺序。在首个任务提交前开始计时，包含队列、MPI、共享锚点的建立、真实工具及续轮；模型常驻加载和热身在测量外。某档所有提交都正确完成、近秩 p95 和峰值 RSS 均合格才计入容量。保留未完成、超时、超过目标、峰值 RSS 和预填充计数。该 RSS 门槛用于验收，KV 池是运行时容量边界。

E71 实测最大合格批次为冷会话 2、原会话复用 4、共享前缀 12。共享前缀在 16 档完成全部 80 个任务，但 p95 约 2.062 秒。原会话复用从 8 档开始出现 KV 容量不足。各组的物理 KV 池均为 448 MiB；运行时以合成共享前缀和固定三 token 探针衡量完整任务，真实模型自主调用单独验收。并发任务取消保留在后续验收矩阵。 [容量表](../benchmarks/data/mpi-local-capacity.csv)及[原始证据](../evidence/mpi-local-capacity-20261124.json)。

| 阶段 | 通过条件 |
| --- | --- |
| 单机多进程 | 已验证三 rank 基线和单 worker ULFM 故障。用实际文件、结果记录和规范 token 核对。缺回执时暂停任务，禁止重放；一般并发取消与多次故障待验收。 |
| Linux 双节点 | 在 Slurm 作业里运行一个无模型节点和一个推理节点，覆盖工具本地执行、GPU/CPU 推理路由及会话归属；用云桩验证显式允许的外发、默认拒绝、凭据范围及节点缺失的返回状态。确认作业回收后无残留。 |
| HPC 规模 | 同任务、同模型、同输出标准比较单机、双节点和目标规模。先冻结 SLO、资源及回收上界。记录并发完成率、排队 p50／p95／p99、首 token、跨节点／云往返、吞吐、字节与资源占用；慢节点、网络故障、取消与负样本保留。真实云质量和集群 RDMA 等单独测。 |

通过单机和双节点后再冻结首版接口。性能结论以目标集群、调度器及 MPI 版本实测为准。
