# cxf × llama.cpp — 测试成果汇总

[English](README.md) · [当前适配](../adaptation-status.md) · [测试方法](METHODOLOGY.md) · [全部指标](data/metrics.csv) · [原始记录](data/raw-records.jsonl) · [验收矩阵](data/validation.csv)

E71 单机 MPI，由一个控制 rank、一个 Native 推理 rank 和一个只读工具 rank 组成。
完整任务 p95 ≤ 2 秒、推理 rank 峰值 RSS ≤ 2 GiB 时，实测最大合格批次为冷会话 2、原会话复用 4、共享前缀 12。

![E71 local MPI p95 and capacity gate](figures/mpi-local-capacity.png)

[容量表](data/mpi-local-capacity.csv)保留全部并发档和失败项。[契约](../design/distributed-control-v1.md)及[原始证据](../evidence/mpi-local-capacity-20261124.json)。

单机 ULFM 通过 12 次普通及 4 次 sanitizer 故障运行。存活 rank 从已确认历史续跑，未知工具操作暂停。推理掉线后重建的两个会话与掉线前的规范和 greedy token 一致。[故障验收](../validation/mpi-ulfm-20261124.json)。

macOS 控制器到本机 Linux arm64 文件 worker 通过 11 项功能验收，Native Qwen3 使用实际远端读取回执。Linux x86-64 通过源码包构建与读取探针。[Worker 验收](../validation/linux-worker-rpc-20261124.json)。

持钥网关为两台无供应商 key 的控制器转发请求。托管 Linux 模拟上游收到两条授权请求，同 CA 未授权证书的上游计数为零。DeepSeek Flash 冒烟结果按平台记录。[网关部署](../inference-gateway.md)及[验收](../validation/inference-gateway-20261124.json)。

Windows 10 的 WSL2 一键启动通过。WSL2 随后独立加入 Tailnet，关闭原 SSH 中继后通过端到端 mTLS 连接 Linux 模拟网关，节点身份经重启保留。[直连验收](../validation/wsl2-tailnet-direct-20261124.json)及[首轮中继验收](../validation/wsl2-inference-gateway-20261124.json)。

在同一局域网内，Windows WSL2 通过 TCP+mTLS 连接 Mac 网关。Mac 见证三次连接均来自 Windows 的局域网地址，只有授权请求进入模拟上游。[局域网验收](../validation/mac-windows-lan-mtls-20261124.json)。

Mac agentctl 经现有局域网 SSH 接入 Windows 回环上的 llama-server。Windows 的 Nemotron 4B 在一次合成文本调用中返回预期答案。[Windows 模型冒烟验收](../validation/mac-windows-llama-20261124.json)。

## E72 · Linux worker 的 TLS 连接复用

Debian arm64 回环对照逐次握手和 TLS 连接复用，两组均串行执行真实文件读取与持久化回执。

| 模式 | 操作数 | p50 (ms) | p95 (ms) | 握手次数 |
| --- | --- | --- | --- | --- |
| fresh | 400 | 5.48 | 7.75 | 400 |
| reuse | 400 | 3.81 | 6.00 | 10 |

![E72 TLS connection reuse p50 and p95](figures/linux-worker-tls.png)

800 次计时调用的回执字节一致，400 个对应位置中有 41 个复用更慢。另用换 IP 夹具验证按原操作 ID 只读查账。实机网络及模型耗时另测。[原始样本](../evidence/linux-worker-tls-20261124.json)及[功能验收](../validation/linux-worker-reconnect-20261124.json)。

双机 TUI 中，Windows Bonsai 27B 从两个实际文件名中选中库存报告。Mac Native 模型分析同一份 131 字节原文，答出缺口为 8 箱。[单个模型用例与回执核对](../validation/bonsai-node-window-20261128.json)。

双机断线后按原 ID 查回已提交的 Windows 读取，Mac 未落账的分析仍为未知。每个任务各读一次，Mac 分别生成零次和一次回复。[原操作 ID 与查账前后计数](../validation/bonsai-node-disconnect-20261128.json)。

另两笔局域网任务启用 Windows 备用控制器。并发进程从同步检查点进入世代 2，已提交组取回答复，提交前中断组保留未知。两组中 Mac 返回后都收到旧世代拒绝。[控制器接管](../validation/bonsai-controller-standby-20261128.json)。

九组在线任务各读文件、在 Mac 分析、由 Windows 汇总一次。仅 Windows 已提交时，原窗口离线重启先显示未知，重连后一次自动 ID 查询取回答复，再次离线启动后历史一条。若 Mac 已提交，启动时可从本地恢复。Windows 提交前退出时，Mac 在重连后记下对端返回的未知。再次联网启动自动查询为零，手动按原 ID 查一次仍为未知，两次历史均无最终答复。另一次原 worker 延迟提交，手动查回已确认答复，离线重启历史一条。[延迟提交](../validation/bonsai-windows-late-commit-20261128.json) · [持久观察记录](../validation/bonsai-persist-peer-unknown-20261128.json) · [旧版逐次启动查账](../validation/bonsai-auto-reconnect-both-unknown-20261128.json) · [重连自动查账](../validation/bonsai-mac-auto-reconnect-summary-20261128.json) · [离线启动恢复](../validation/bonsai-mac-auto-offline-display-20261128.json) · [手动查账](../validation/bonsai-mac-summary-precommit-20261128.json) · [回复丢失](../validation/bonsai-online-summary-20261128.json) · [Windows 提交前](../validation/bonsai-online-precommit-20261128.json)。

Mac 回环 mTLS 实测中，重启控制器可按 ID 或交付路径找回 worker 的创建回执。worker 发布后、最终记账前中断的结果保持未知，两种情况均未重复写。[操作回执验收](../validation/worker-operation-receipts-20261128.json)。

Mac 持久清单记录了 10,706 个逐文件删除回执。build 的已分配空间减少 4.231 GiB，全部 10,070 个目录保留。[执行回执与独立复核](../validation/file-manifest-cleanup-20261128.json)。

独立重建的 Open MPI 通过三 rank 与 ULFM 验收。后续 dry-run 逐文件区分 Make 可自行补回的占位文件和增量编译所需的头文件依赖。[MPI 重建与逐文件核查](../validation/mpi-depfiles-dry-run-20261128.json)。

旧 MPI 占位文件已释放 7.875 MiB。重建目录随后按清单清理 21,677 个文件，释放 292.09 MiB。剩余 626.29 MiB 继续受整树保留登记保护。[原始盘点](../validation/mpi-placeholder-cleanup-20261128.json) · [逐文件清理复核](../validation/mpi-priority-cleanup-20261128.json)。

Mac 只读盘点分别列出仍打开的 worker 文件、已配置的引擎依赖和归属不明的历史目录。强制结束一个缓存使用者后，另一个使用者的引用仍有效。[盘点与异常退出验收](../validation/file-ownership-20261128.json)。

Windows 的 Bonsai 2 27B 用默认 cxf Agent 窗口严格通过 8/13 份夹具。[代码、澄清、账本及开放评审](../research/bonsai-agent-tasks-20261127.md) · [回执与磁盘状态](../validation/bonsai-agent-tasks-20261127.json)。

Windows Bonsai 2 27B 与 Flash 交换提案、评审角色，两条讨论完成。UI-TARS 7B 在复议轮停下。[同视图与跨业务迁移](../research/session-affinity-hybrid-20261127.md) · [32 条新回执](../research/session-affinity-hybrid-dialogue-20261127.md)。

同一份甲提案的双向遮蔽与全共享对照。[方案修订](../research/session-affinity-two-way-20261127.md) · [每轮可见内容和发言](../research/session-affinity-two-way-transcript-20261127.md)。

两名 DeepSeek Flash Agent 交换反例后修改了无会话 ID 的亲和方案。[两组方案与适用边界](../research/session-affinity-design-20261127.md) · [完整讨论原话](../research/session-affinity-dialogue-20261127.md)。

## E126 · Windows 推理节点的 KV 前缀复用

下表为后续独立会话的 p95，单位为毫秒，每格 30 笔。三组使用相同后缀。

| Prefix tokens | Mode | First token p95 | Task p95 | Transfers / imports | Cold ID matches |
|---:|---|---:|---:|---:|---:|
| 80 | resident | 52.1 | 96.3 | 0 / 0 | 27 / 30 |
| 80 | retransfer | 2366.9 | 2619.1 | 30 / 30 | 27 / 30 |
| 80 | cold | 45.1 | 75.8 | 0 / 0 | 30 / 30 |
| 320 | resident | 59.3 | 142.9 | 0 / 0 | 21 / 30 |
| 320 | retransfer | 3890.6 | 4114.6 | 30 / 30 | 21 / 30 |
| 320 | cold | 61.3 | 93.4 | 0 / 0 | 30 / 30 |

![E126 task p95](figures/resident-prefix.png)

[Method](METHODOLOGY.md#e126) · [All requests and follow-ups](data/resident-prefix.csv)

## E125 · 首 token 后的 Metal 同步在等什么

关探针用原 Mac 二进制；独立诊断轮记录 Metal 命令，并安装只记时间的完成回调。

| 轮次 | 策略 | p95 样本 | 整任务 p95 ms | 正确/分钟 | 归因正确 | token 一致 |
| --- | --- | --- | --- | --- | --- | --- |
| stock | known | w2-p1-07 | 5511.1 | 21.90 | 20/20 | 20/20 |
| stock | stream | w2-p1-03 | 5416.8 | 22.40 | 20/20 | 20/20 |
| probe | known | w2-p1-16 | 5554.8 | 21.80 | 20/20 | 20/20 |
| probe | stream | w2-p1-14 | 5413.3 | 22.32 | 20/20 | 20/20 |

每笔先累计 59 次同步，再取逐笔中位数，单位 ms。GPU 执行覆盖与单纯排队互斥。通知交付与等待返回是可观测的主机区间。

| 策略 | 总同步 | GPU 执行覆盖 | 单纯排队 | 完成通知交付 | 回调后等返回 | GPU 完成后其他 |
| --- | --- | --- | --- | --- | --- | --- |
| known | 822.97 | 815.65 | 0.37 | 4.32 | 0.53 | 0.98 |
| stream | 811.47 | 805.33 | 0.39 | 4.08 | 0.50 | 0.94 |

所有同步变慢的样本，按同步增量排序。各列为 stream 减 known，单位 ms。

| 样本 | 同步 | GPU 执行覆盖 | 单纯排队 | GPU 完成后 | 整任务 |
| --- | --- | --- | --- | --- | --- |
| w2-p1-15 | +77.92 | +76.99 | +0.14 | +0.79 | -25.32 |
| w2-p1-09 | +62.83 | +62.37 | +0.23 | +0.23 | -43.61 |
| w2-p1-04 | +26.92 | +27.11 | -0.08 | -0.12 | -96.80 |
| w2-p1-03 | +14.15 | +14.49 | +0.00 | -0.34 | -103.19 |
| w2-p1-12 | +7.66 | +7.86 | -0.19 | -0.01 | -104.51 |
| w2-p1-17 | +5.39 | +5.22 | -0.05 | +0.21 | -119.41 |

![Per-token Metal timeline](figures/metal-tail.png)

[口径、原始时间线与复跑](METHODOLOGY.md#e125) · [逐笔对照](data/metal-tail.csv) · [逐 token 分项](data/metal-tail-tokens.csv)

## E124 · 双会话 147-token 档尾延迟归因

同批 10 对并发请求按原时序离线回放。stock 使用原二进制，probe 单独记录共享引擎锁、最终提示计算和首 token 后的生成。

| 轮次 | 策略 | p95 样本 | 整任务 p95 ms | 正确任务/分钟 | token 一致 | 提示重复求值 token |
| --- | --- | --- | --- | --- | --- | --- |
| e123 | known | w2-p1-11 | 5676.9 | 21.61 | 20/20 | 0 |
| e123 | stream | w2-p1-11 | 5812.2 | 21.88 | 20/20 | 0 |
| stock_1 | known | w2-p1-00 | 5660.4 | 21.60 | 20/20 | 0 |
| stock_1 | stream | w2-p1-03 | 5514.1 | 22.31 | 20/20 | 0 |
| probe | known | w2-p1-09 | 5618.1 | 21.52 | 20/20 | 0 |
| probe | stream | w2-p1-09 | 5482.7 | 22.02 | 20/20 | 0 |
| stock_2 | known | w2-p1-14 | 5560.3 | 21.59 | 20/20 | 0 |
| stock_2 | stream | w2-p1-00 | 5481.9 | 22.15 | 20/20 | 0 |

原始记录中流式变慢的各笔。各时间列均为 stream 减 known，单位 ms。

| 样本 | 到终帧 | 终帧到首 token | 首 token 到完成 | 总差 |
| --- | --- | --- | --- | --- |
| w2-p1-00 | -4.8 | -120.8 | +150.3 | +24.7 |
| w2-p1-01 | -0.4 | -102.4 | +179.5 | +76.7 |
| w2-p1-02 | -1.9 | -108.9 | +157.0 | +46.2 |
| w2-p1-03 | -0.3 | -103.1 | +121.8 | +18.3 |
| w2-p1-08 | +0.6 | -109.2 | +672.9 | +564.4 |
| w2-p1-09 | +2.2 | -89.4 | +574.9 | +487.7 |
| w2-p1-10 | -4.5 | -132.1 | +199.7 | +63.0 |
| w2-p1-11 | +2.1 | -103.7 | +236.9 | +135.3 |

两次原二进制复测的 p95 都缩短。E123 决定 p95 的那笔提早约 102 ms 发出首 token，后段却多花 237 ms。探针轮唯一变慢的流式样本在显式设备同步内多花 155 ms，提示重复求值为零。

探针回放，单位 ms。草稿等待先按笔累加再取中位数，最终等锁取最大值，其余各列取逐笔中位数。

| 策略 | 草稿等锁 | 最终等锁最大值 | 最终预填 | 首 token 后 decode 耗时 | 首 token 后同步耗时 | 同步内线程 CPU |
| --- | --- | --- | --- | --- | --- | --- |
| known | 179.4 | 0.007 | 238.1 | 50.2 | 880.9 | 1.5 |
| stream | 314.0 | 0.001 | 113.2 | 52.0 | 875.5 | 1.4 |

![Paired historical latency breakdown](figures/impact-tail.png)

[复跑、结论与限制](METHODOLOGY.md#e124) · [逐笔分解 CSV](data/impact-tail.csv)

## E123 · 提前计算 Windows 新正文的净收益

Windows 在对应并发下实时生成每份解释，Mac 按原节奏对同一份解释做三次审查。known 提前计算固定材料，终帧时交付 Windows 正文；stream 还将逐帧收到的新正文交给 Mac 预填充。

| 并发 | Windows token | 策略 | 首 token p95 ms | 整任务 p95 ms | Windows 归因正确 | Mac 归因正确 | 达 96 token 上限 | 正确/分钟 | 提前 KV 中位数（日志／其他已有／新正文） |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 79 | wait-all | 1874 | 3065 | 20/20 | 20/20 | 0 | 21.74 | 0 / 0 / 0 |
| 1 | 79 | known | 1429 | 2473 | 20/20 | 20/20 | 0 | 25.99 | 362 / 86 / 0 |
| 1 | 79 | stream | 1359 | 2363 | 20/20 | 20/20 | 0 | 26.82 | 362 / 150 / 0 |
| 1 | 147 | wait-all | 2854 | 3853 | 20/20 | 20/20 | 0 | 16.17 | 0 / 0 / 0 |
| 1 | 147 | known | 2479 | 3603 | 20/20 | 20/20 | 0 | 18.02 | 362 / 86 / 0 |
| 1 | 147 | stream | 2331 | 3276 | 20/20 | 20/20 | 0 | 18.89 | 362 / 156 / 58 |
| 1 | 372 | wait-all | 6009 | 7745 | 20/20 | 20/20 | 20 | 8.12 | 0 / 0 / 0 |
| 1 | 372 | known | 5612 | 7361 | 20/20 | 20/20 | 20 | 8.59 | 362 / 86 / 0 |
| 1 | 372 | stream | 5236 | 6927 | 20/20 | 20/20 | 20 | 8.99 | 362 / 156 / 250 |
| 2 | 79 | wait-all | 3352 | 4374 | 20/20 | 20/20 | 0 | 28.91 | 0 / 0 / 0 |
| 2 | 79 | known | 2769 | 3780 | 20/20 | 20/20 | 0 | 33.34 | 362 / 86 / 0 |
| 2 | 79 | stream | 2585 | 3594 | 20/20 | 20/20 | 0 | 34.18 | 362 / 150 / 0 |
| 2 | 147 | wait-all | 5014 | 5936 | 20/20 | 20/20 | 0 | 20.52 | 0 / 0 / 0 |
| 2 | 147 | known | 4654 | 5677 | 20/20 | 20/20 | 0 | 21.61 | 362 / 86 / 0 |
| 2 | 147 | stream | 4545 | 5812 | 20/20 | 20/20 | 0 | 21.88 | 362 / 156 / 58 |
| 2 | 372 | wait-all | 11037 | 12667 | 20/20 | 20/20 | 20 | 9.66 | 0 / 0 / 0 |
| 2 | 372 | known | 10660 | 12299 | 20/20 | 20/20 | 20 | 9.93 | 362 / 86 / 0 |
| 2 | 372 | stream | 10279 | 11894 | 20/20 | 20/20 | 20 | 10.24 | 362 / 156 / 314 |

| 并发 | Windows token | 已有组减流式组逐对中位数 ms | 整任务 p95 缩短 ms | 流式更快 | 三组 token 一致 |
| --- | --- | --- | --- | --- | --- |
| 1 | 79 | 67 | 110 | 17/20 | 20/20 |
| 1 | 147 | 140 | 326 | 19/20 | 20/20 |
| 1 | 372 | 294 | 434 | 20/20 | 20/20 |
| 2 | 79 | 138 | 186 | 15/20 | 20/20 |
| 2 | 147 | 138 | -135 | 12/20 | 20/20 |
| 2 | 372 | 314 | 405 | 19/20 | 20/20 |

79-token 档多算的 64 个 Mac token 全来自已知尾部。双路 147-token 档有 12/20 笔更快，整任务 p95 却增加 135 ms。372-token 档的 Mac 摘要均在说清故障原因后达到 96-token 上限，末句没有写完。

![Windows text prefill by length](figures/impact-bands.png)

[计时范围、限制与复跑](METHODOLOGY.md#e123)

## E122 · Windows → Mac 流式审查的单／双会话复测

Windows 每份解释只实时生成一次，随后在 Mac 按同一正文与到达时序回放。每笔使用独立 KV 会话。正确吞吐要求 Windows 诊断和 Mac 摘要都说对相等边界的变化。

| 并发 | 策略 | 首 token p95 ms | 整任务 p95 ms | 两级均正确 | 正确/分钟 | 提前日志 KV | 其他已知 KV | Windows 新增 KV |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | wait_all | 1584 | 2316 | 20/20 | 27.90 | 0 [0–0] | 0 [0–0] | 0 [0–0] |
| 1 | adaptive | 1226 | 2018 | 20/20 | 33.80 | 362 [362–362] | 86 [86–86] | 0 [0–0] |
| 2 | wait_all | 2956 | 3684 | 20/20 | 34.38 | 0 [0–0] | 0 [0–0] | 0 [0–0] |
| 2 | adaptive | 2218 | 2939 | 20/20 | 42.73 | 362 [362–362] | 86 [86–86] | 0 [0–0] |

KV 列为 Windows 终帧前 Mac 已确认求值的 token 数，中位数 [最小–最大]。原测试标准输出与模板、回执、补丁及提问分列。

每份 Windows 解释都是 248 字节，下一次自适应快照需要 256 个新增字节。这次每笔终帧前算好的 448 个 token 全来自 Mac 已有的材料。

| 并发 | 输出 token 一致对数 | 流式更快对数 | 节省 ≥370 ms 对数 | 逐对节省中位数 ms | 最大回放偏差 ms |
| --- | --- | --- | --- | --- | --- |
| 1 | 20 | 20 | 13 | 382.8 | 10.0 |
| 2 | 20 | 20 | 12 | 492.7 | 48.0 |

![Paired Windows to Mac latency and throughput](figures/impact-pairs.png)

[验收口径、限制与复跑](METHODOLOGY.md#e122)

## E121 · Flash 在线规划、Mac 执行、Windows 27B 诊断

Flash 经持钥网关在线规划两次。Mac 按计划各跑 576 项检查。Windows 27B 经 SSH 转发接收与 E120 相同的完整日志问题，输出同样限 96 token。

| 用例 | 选中套件 | 宿主退出码 | Windows 往返 ms | 输出 token | Bonsai 原答复 |
| --- | --- | --- | --- | --- | --- |
| shipping | checkout_boundary | 0 | 611 | 2 | NONE |
| allocation | inventory_boundary | 1 | 1487 | 77 | The test failed because the module `inventory` rejected input `12` (actual=REJECT) when it was expected to accept it (expected=ACCEPT), due to a change in `inventory/policy.sh` that altered the boundary condition from `-ge 12` (greater than or equal to) to `-gt 12` (strictly greater than). |

另对失败行和补丁发起一笔独立诊断。Windows 边生成，Mac 边预填充已有日志与返回正文。收齐组按同一份输出及时序在 Mac 回放。下表从审查开始计时，不含模型启动、云规划和沙箱执行。

| Mac 策略 | Windows 终帧前求值 | 提交复用 | 首 token ms | 整段 ms |
| --- | --- | --- | --- | --- |
| wait_all | 0 | 0 | 1464 | 2144 |
| adaptive | 448 | 448 | 1093 | 1775 |

两组本机输出逐 token 一致。此项为单对观测。[方法和边界](METHODOLOGY.md#e121)

## E120 · 持续输出测试的失败诊断

沿用 E119 两份 Flash 计划。每套沙箱测试检查 576 个输入，每 24 项记录一次进度，日志间隔来自实际执行。库存阈值由大于等于 12 改为大于 12，恰好 12 时应接受却被拒绝。测试通过或失败取宿主的已确认回执。

| 用例 | 宿主退出码 | 日志时长（秒） | 完整日志答复 | 附失败行答复 | 状态提问及补丁答复 |
| --- | --- | --- | --- | --- | --- |
| shipping | 0 | 2.064 | NONE | NONE | NONE |
| allocation | 1 | 2.018 | NONE | NONE | The failed assertion in the test log corresponds to the following:   **Module:** inventory   **Input:** 12   **Expected Result:** ACCEPT   **Actual Result:** REJECT   **Change at Equality:** The policy was changed from checking if `$1` is greater than 12 (i.e., ACCEPT for 13 and above) to checking if `$1` is greater than 12 (i.e., ACCEPT for 13 and above), but |

第二组在完整日志后附上从已确认回执中提取的失败断言。第三组在提交时按已确认状态提问，失败时给出实际补丁，允许最多 96 个输出 token。正确吞吐要求模型给出对应诊断。延迟含原规划等待和本机生成。各组均回放同两份日志及其实际时间偏移。

| 模型输入 | 并发 | 策略 | 断言正确 | 整题正确 | 提前 KV 中位数 [范围] | 提交复用中位数 | 首 token p95 ms | 整任务 p95 ms | 断言正确/分钟 | 整题正确/分钟 | 5 秒内整题正确/分钟 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 完整日志 | 1 | wait-all | 10/20 | 10/20 | 0 [0–0] | 0 | 3298 | 3312 | 9.21 | 9.21 | 9.21 |
| 完整日志 | 1 | adaptive | 10/20 | 10/20 | 352 [320–384] | 384 | 3012 | 3026 | 10.01 | 10.01 | 10.01 |
| 完整日志 | 2 | wait-all | 10/20 | 10/20 | 0 [0–0] | 0 | 3538 | 3550 | 17.97 | 17.97 | 17.97 |
| 完整日志 | 2 | adaptive | 10/20 | 10/20 | 320 [320–384] | 384 | 3102 | 3115 | 19.70 | 19.70 | 19.70 |
| 附失败行 | 1 | wait-all | 10/20 | 10/20 | 0 [0–0] | 0 | 3358 | 3372 | 9.09 | 9.09 | 9.09 |
| 附失败行 | 1 | adaptive | 10/20 | 10/20 | 352 [320–384] | 384 | 3031 | 3047 | 9.91 | 9.91 | 9.91 |
| 附失败行 | 2 | wait-all | 10/20 | 10/20 | 0 [0–0] | 0 | 3691 | 3706 | 17.53 | 17.53 | 17.53 |
| 附失败行 | 2 | adaptive | 10/20 | 10/20 | 320 [320–384] | 384 | 3162 | 3177 | 19.51 | 19.51 | 19.51 |
| 按状态提问＋补丁 | 1 | wait-all | 20/20 | 10/20 | 0 [0–0] | 0 | 3358 | 4726 | 15.20 | 7.60 | 7.60 |
| 按状态提问＋补丁 | 1 | adaptive | 20/20 | 10/20 | 288 [256–320] | 320 | 3091 | 4591 | 15.89 | 7.94 | 7.94 |
| 按状态提问＋补丁 | 2 | wait-all | 20/20 | 10/20 | 0 [0–0] | 0 | 4821 | 5071 | 24.62 | 12.31 | 12.31 |
| 按状态提问＋补丁 | 2 | adaptive | 20/20 | 10/20 | 288 [0–320] | 320 | 4540 | 4578 | 26.84 | 13.42 | 13.42 |

按状态提问组准确指出了库存失败断言，但把旧比较符说错，并达到 96 token 上限。整题通过来自结账用例。240 笔最终输出 token 均与各自参考一致。

![Sustained test review](figures/impact-long.png)

单独向本机模型提供宿主确认的失败行和修改前后代码，允许最多 96 个输出 token。以下是该笔原答复，未计入上表。

> The failed assertion can be summarized as follows:  **Module:** `inventory`   **Input:** `12`   **Expected Result:** `ACCEPT`   **Actual Result:** `REJECT`   **What changed at equality:** The policy was adjusted from checking `>= 12` to `> 12`, causing the result to change from `ACCEPT` to `REJECT` when the input was `12`.

[验收、限制与复跑](METHODOLOGY.md#e120)

## E119 · 云端规划、本地测试与审查

Flash 两次规划均选对套件，合计 442 个供应商 token。本机每套执行 33 项检查。库存恰好为 12 的检查失败，Mac 审查器对两份日志都回答了 PASS。

每组 20 笔定时回放，来自两个独立任务。复用已测云端等待和日志到达时序，逐笔执行本机推理。目标内吞吐按测量总墙钟计算，仅计 5 秒内答对的任务。

| 会话 | 策略 | 整题通过 | 首 token p95 ms | 整任务 p95 ms | 扣规划等待 p95 ms | 目标内正确/分钟 | 复用 KV 中位数 | 最多额外计算 token |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | wait-all | 10/20 | 1511 | 1525 | 639 | 20.5 | 0 | 0 |
| 1 | adaptive | 10/20 | 1502 | 1518 | 641 | 20.6 | 0 | 0 |
| 2 | wait-all | 10/20 | 1846 | 1862 | 964 | 38.2 | 0 | 0 |
| 2 | adaptive | 10/20 | 1827 | 1842 | 944 | 37.6 | 0 | 0 |

![Cloud planning and local review](figures/impact-review.png)

[方法与复跑](METHODOLOGY.md#e119)

## E118 · Windows → Mac 实时流水线的长度对照

各延迟列为收齐回放 → 实时预填充。每对复用同一份源端正文、分块、发送偏移和终帧时间。Mac 提示包含审查模板，两端各用自己的分词器。

1002 token 档有一笔在 Mac 休眠期间中断。Windows 确认 70 版，Mac 收到 24 版。时延统计覆盖 19 个确认对，中断的原操作保留 unknown。

| Bonsai 输出 token | 对数 | Mac 提示 | 终帧前 KV 中位数 [范围] | 提交复用 | 首 token p95（ms） | 整任务 p95（ms） | 整任务 p95 节省（ms） | 逐对节省 ≥1 秒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 125 | 20 | 153 | 64 [64–64] | 64 | 4559 → 4172 | 5189 → 4812 | 376.6 | 0/20 |
| 288 | 20 | 310 | 64 [64–64] | 256 | 4408 → 3912 | 5218 → 4725 | 493.3 | 0/20 |
| 582 | 20 | 590 | 128 [128–128] | 512 | 6190 → 5085 | 7069 → 5929 | 1140.0 | 16/20 |
| 1002 | 19 | 990 | 320 [256–320] | 960 | 11350 → 9506 | 11804 → 9968 | 1835.8 | 19/19 |

![Live review p95 and KV by actual length](figures/bonsai-lan-lengths.png)

[逐对数据、计时与复跑](METHODOLOGY.md#e118)

## E117 · Windows 到 Mac 实时流水线复测

每对只请求 Bonsai 生成一次。Mac 实时审查后，Windows 按原节奏回放已确认的正文，Mac 收齐再算。审查模型使用两个 CPU 线程，排除一对预热。

| 策略 | 起点至首 token p95 (ms) | 收齐至首 token p95 (ms) | 整任务 p95 (ms) | 提前完成有效预填充 |
| --- | --- | --- | --- | --- |
| wait-all | 3583.5 | 1437.8 | 4292.7 | 0/20 |
| stable | 3055.5 | 922.7 | 3764.9 | 20/20 |

![Matched live and replay review latency](figures/bonsai-lan-repeat.png)

逐对比较，实时组有 20/20 对更早完成，20 对的审查输出 token 均完全一致。

[配对结果、复跑与边界](METHODOLOGY.md#e117)

## E116 · 共享 KV 压力下保留稳定前缀

| 回收方式 | 回收 KV | 保留前缀 | 甲提交时实算 | 吞吐（笔/秒） | 整任务 p95（ms） | Native 峰值（MiB） |
| --- | --- | --- | --- | --- | --- | --- |
| 整段 | 1536 | 0 | 1595 | 0.978 | 2088.5 | 376.8 |
| 尾部 | 883 | 653 | 942 | 1.069 | 1888.4 | 375.8 |

![Final prompt evaluation after reclamation](figures/gateway-tail-reclaim.png)

每组正式 20 对长草稿，预热另计。所有提示摘要和输出 token 均与独立运行一致；峰值覆盖同一个常驻审查进程中的两笔任务。

[计时口径、断流隔离与复跑](METHODOLOGY.md#e116)

## E115 · 两笔审查共享总 KV 预算

| 配置 | 实际 KV 单元 | KV (MiB) | Metal 计算（MiB） | CPU 计算（MiB） | CPU 输出（MiB） |
| --- | --- | --- | --- | --- | --- |
| E114 单槽 | 2304 | 252.0 | 37.3438 | 1.5637 | 0.58 |
| E114 双槽 | 4352 | 476.0 | 37.3438 | 2.0637 | 1.16 |
| E115 各自预留 | 4352 | 476.0 | 37.3438 | 2.0637 | 1.16 |
| E115 共享预算 | 2304 | 252.0 | 37.3438 | 1.5637 | 1.16 |

原 E114 二进制双槽比单槽多分配 224 MiB KV，Metal 计算缓冲大小相同。下表在相同双槽并发下比较各自预留 → 共享总预算。

| Flash token | 吞吐（笔/秒） | 整任务 p95（ms） | Native 峰值物理占用（MiB） |
| --- | --- | --- | --- |
| 126 | 1.736 → 1.744 | 1693.2 → 1677.6 | 599.2 → 374.8 |
| 432 | 1.030 → 1.032 | 2373.8 → 2351.0 | 599.1 → 374.6 |
| 954 | 0.622 → 0.622 | 3699.7 → 3659.8 | 600.2 → 376.5 |

![Two-slot KV budget comparison](figures/gateway-kv-budget.png)

所有回放均逐 token 匹配 E111，另用超预算长草稿和中断流验收隔离与重建。

[复跑、口径和逐笔数据](METHODOLOGY.md#e115)

## E114 · Mac 单模型双会话并发审查

每格依次为单槽串行和双槽并发。120 笔任务的最终 token 均与对应 E111 记录一致。

| Flash token | 吞吐（笔/秒） | 整任务 p95（ms） | Native 峰值物理占用（MiB） |
| --- | --- | --- | --- |
| 126 | 0.912 → 1.751 | 1684.5 → 1670.2 | 374.1 → 598.5 |
| 432 | 0.531 → 1.040 | 2403.2 → 2347.0 | 374.5 → 600.0 |
| 954 | 0.329 → 0.624 | 3626.5 → 3645.9 | 374.1 → 599.7 |

![Throughput, task p95 and peak footprint](figures/gateway-concurrent-review.png)

两路收流重叠，共用的原生 context 按段计算，每笔使用独立 KV 序列。计时包括原始 SSE 间隔，从预热后的 CLI 启动开始。

[计时口径与断流验收](METHODOLOGY.md#e114)

## E113 · 常规网关可选常驻审查器

同一个 Mac 引擎加载一次，连续处理 60 笔，每笔新建 KV。所有最终提示摘要、答复摘要和输出 token 均与 E111 对应记录一致。

| Flash token | 配对数 | 重启整任务 p95（ms） | 常驻整任务 p95（ms） | 节省（ms） | 常驻更快对数 |
| --- | --- | --- | --- | --- | --- |
| 126 | 19 | 1979.6 | 1705.7 | 274.0 | 19 |
| 432 | 19 | 4004.7 | 3761.5 | 243.1 | 19 |
| 954 | 19 | 4395.3 | 4096.8 | 298.5 | 19 |

![Task p95 by Flash token count](figures/gateway-resident-review.png)

常驻 bridge 首次准备耗时 259.8 ms，单列在首笔计时之外。上游帧全部在本机回放。

[复跑方法与断流隔离验收](METHODOLOGY.md#e113)

## E112 · 离线终帧归因与 Mac 审查器常驻

E111 原报 322 ms 混用了进程相对时钟。依据原机文件时序回溯，该笔实际间隔约 56 ms。此次回放在网关、控制器及 C 引擎使用同一宿主时钟。

| Flash token | 配对数 | 重启整任务 p95（ms） | 常驻整任务 p95（ms） | 常驻更快对数 |
| --- | --- | --- | --- | --- |
| 126 | 19 | 2099.2 | 1765.2 | 19 |
| 432 | 19 | 4082.2 | 3792.2 | 19 |
| 954 | 19 | 4409.3 | 4128.4 | 19 |

| 生命周期 | 诊断选样 | 原 block | 末段 token | 终帧至首 token（ms） | 等推理线程接手 | 后缀 decode | 显式同步 | 首 token 选择 | 其余 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| restart | trace_p95 | 13 | 156 | 83.17 | 0.05 | 8.69 | 71.59 | 0.61 | 2.23 |
| restart | E111_block_1 | 1 | 28 | 62.67 | 30.28 | 5.27 | 23.96 | 1.25 | 1.92 |
| resident | trace_p95 | 13 | 28 | 83.36 | 54.90 | 4.12 | 20.95 | 0.73 | 2.66 |
| resident | E111_block_1 | 1 | 92 | 58.19 | 0.01 | 6.93 | 49.32 | 0.49 | 1.45 |

![Offline review and first-token tail](figures/gateway-review-tail.png)

整任务计时关闭探针，每次新建 KV 会话。诊断表的每一行以毫秒拆分同一笔回放，首 token 的 logits 来自最后一批提示求值。

[原记录校正、计时与复跑](METHODOLOGY.md#e112)

## E111 · 真实 Flash 输出长度与本地审查延迟

Flash 每次在线生成时，Mac 同时预填充。收齐组回放同一份网关正文帧，保留首帧前的等待。两臂均重新启动 CLI 和审查器。

| Flash 实际输出 token | 配对数 | 策略 | 首 token p95（ms） | 整任务 p95（ms） |
| --- | --- | --- | --- | --- |
| 126 | 19 | wait-all | 1619.6 | 1886.3 |
| 126 | 19 | adaptive | 1583.4 | 1832.3 |
| 432 | 19 | wait-all | 3778.1 | 4077.3 |
| 432 | 19 | adaptive | 3679.3 | 3948.1 |
| 954 | 19 | wait-all | 4354.4 | 4550.4 |
| 954 | 19 | adaptive | 4082.3 | 4287.4 |

E112 复核发现，E111 的网关终帧时间与控制器使用了不同进程的时钟零点。原终帧至首 token 和提前完成次数撤回；上表两列均在控制器内计时。

![Live Flash review p95 by output length](figures/gateway-live-lengths.png)

含预热共 63 次在线请求，3 对未完整确认，已单列且未重发。

[计时边界、复跑与逐笔数据](METHODOLOGY.md#e111)

## E110 · 普通 Agent 的网关 SSE 审查

按 E78 原始时序经过普通 CLI、回环 mTLS 网关，每笔重新启动 Mac Metal 审查器。首 token 在审查器观测，整任务计至 CLI 退出。

| 策略 | 首 token p95（ms） | 源端结束至首 token p95（ms） | 整任务 p95（ms） | 终帧前预填充 |
| --- | --- | --- | --- | --- |
| wait-all | 2727.7 | 93.7 | 3061.4 | 0/20 |
| adaptive | 2676.5 | 24.4 | 2995.9 | 20/20 |

![Gateway SSE latency](figures/agentctl-gateway-sse.png)

自适应组每次复用 161 个提示 token 中的 128 个，最终再算 33 个，32 个审查 token 全部相同。20 对中有 20 对整任务更快。

[复跑方法与限制](METHODOLOGY.md#e110)

## E109 · 两份固定交接记录的内容复盘

| 审查模型 | 提示 | E107 | E108 | 整题答对 |
| --- | --- | --- | --- | --- |
| Mac-1.7B | 原提示 | 漏报 | 漏报 | 0/2 |
| Mac-1.7B | 加一句 | 漏报 | 漏报 | 0/2 |
| Windows-27B | 原提示 | 通过 | 通过 | 2/2 |
| Windows-27B | 加一句 | 通过 | 通过 | 2/2 |

固定提示换模型，4/4 个配对由漏报变为答对。固定模型加一句，0/4 个配对改变整题判定。小模型在 E108 上列出了四箱各 12 杯，却拿四箱的 48 杯与两箱的清点数比较。Bonsai 两种提示下都把每箱 12 杯和两箱报 30 杯联系起来。

[固定原文、八份完整答复与判读](data/warehouse-review-answers.md) · [判据与复跑方法](METHODOLOGY.md#e109)

## E108 · TUI 双机实时生成与审查

每对只请求 Bonsai 生成一次。Mac 实时审查后，Windows 按原节奏回放已确认的正文，Mac 收齐再算。审查模型使用两个 CPU 线程，排除一对预热。

| 策略 | 起点至首 token p95 (ms) | 收齐至首 token p95 (ms) | 整任务 p95 (ms) | 提前完成有效预填充 |
| --- | --- | --- | --- | --- |
| wait-all | 3767.1 | 1568.5 | 4559.1 | 0/20 |
| stable | 3132.7 | 1039.0 | 4006.1 | 20/20 |

![Matched live and replay review latency](figures/bonsai-live-review.png)

到第 26 版，Mac 已收到前两箱各装 12 个杯子；第 62 版收到“两箱 30 个”，第 69 版把包含这句的前缀交给引擎。最终回答在第 27 个 token 自然结束，误报 36 对 30。上限改为 256 后答复相同。E107 原文延长至 61 个 token 仍在讨论每天能处理多少箱。

[逐版正文和延长后的答复](../evidence/bonsai-live-review-20261129.json) · [内容判断、计时与复跑](METHODOLOGY.md#e108)

## E107 · 双机稳定前缀正文回放

Windows 回放同一份仓库交接正文，Mac 常驻 CPU 模型审查。正文与控制各走一条直连 mTLS，每组 20 笔正式任务。

| 策略 | 起点至首 token p95 (ms) | 收齐至首 token p95 (ms) | 整任务 p95 (ms) | 正文期间成功续租 |
| --- | --- | --- | --- | --- |
| wait-all | 4947.2 | 2456.3 | 6068.5 | 120 |
| stable | 3664.0 | 1192.4 | 4707.7 | 119 |

![Two-host replay latency](figures/lan-review.png)

两组最终输入摘要和全部输出 token 一致。两组的 32-token 审查都漏掉了两箱应有 24 个杯子、清点却报 30 个的矛盾。双端逐版原文保存在私有验收目录。两种断线均按原 ID 查源端回执，未重新传正文或提交推理。

[逐次数据及故障结果](../evidence/lan-review-20261129.json) · [复跑与复盘](METHODOLOGY.md#e107)

## E106 · Windows 常驻检查点 worker

三组共用 Windows 汇总部署与模型。每组 20 笔正式任务，只改变检查点同步。

| 路径 | 整任务中位数（秒） | p95 (s) | 同步中位数（毫秒） | 同步 p95（毫秒） |
| --- | --- | --- | --- | --- |
| 复用 SSH，逐笔启动 | 6.679 | 7.156 | 465.7 | 525.9 |
| SSH 隧道，常驻 | 6.363 | 6.613 | 22.7 | 24.6 |
| 直连 mTLS，常驻 | 6.343 | 6.824 | 22.8 | 23.7 |

![Ready task and checkpoint p95](figures/resident-checkpoint.png)

热控制连接上每格 20 轮查账和续租，同路径另一条 mTLS 连接并行传送合成正文。

| 路径 | 负载 | 查账 p95（毫秒） | 续租 p95（毫秒） |
| --- | --- | --- | --- |
| SSH 隧道，常驻 | 空载 | 12.3 | 24.4 |
| SSH 隧道，常驻 | 传正文 | 14.8 | 31.9 |
| 直连 mTLS，常驻 | 空载 | 11.3 | 23.5 |
| 直连 mTLS，常驻 | 传正文 | 13.1 | 23.9 |

[逐笔数据](../evidence/resident-checkpoint-20261129.json) · [故障验收](../validation/resident-checkpoint-20261129.json) · [复跑口径](METHODOLOGY.md#e106)

## E105 · 检查点连接与回执

从已就绪的 Mac 窗口发题，Windows Bonsai 27B 选工具，Mac 分析，再由 Windows 汇总。每组 20 笔正式任务交错运行，复用组只把检查点同步迁到该窗口已有的模型 SSH 主连接。

| 路径 | 整任务中位数（秒） | p95 (s) |
| --- | --- | --- |
| 关闭备用 | 5.964 | 6.575 |
| 备用，独立 SSH | 6.807 | 7.404 |
| 备用，复用 SSH | 6.550 | 6.976 |

E104 的备用开关 p95 差为 +0.830 秒。本轮独立 SSH 的备用组相对关闭组为 +0.828 秒，仅复用检查点连接后相对独立 SSH 为 -0.428 秒。

![End-to-end latency and sync phases](figures/checkpoint-transport.png)

分段探针另跑，每种路径 4 笔正式诊断，表内为各阶段中位数，单位为毫秒。

| 阶段 | 独立 SSH | 复用 |
| --- | --- | --- |
| SSH 启动至认证／复用握手 | 202.080 | 6.093 |
| SSH 通道和 Windows worker 启动 | 434.281 | 401.157 |
| 请求传送（估计） | 2.887 | 2.227 |
| 见证写入、解析与校验 | 5.024 | 4.745 |
| 检查点落账（含提交和关闭） | 13.329 | 13.762 |
| 其中提交和关闭 | 11.267 | 11.650 |
| 回执准备 | 0.007 | 0.006 |
| 回执到达 Mac（估计） | 2.199 | 2.462 |
| 收到回执至 SSH 退出 | 36.717 | 38.584 |
| 整趟同步（扣除探针校时） | 698.531 | 470.421 |

复用省掉了大部分逐次认证等待。两条路径上最大的分段都是从连接就绪到远端 worker 发回就绪标记；该段包含 SSH 会话通道、Windows 命令和 Python 启动，内部占比仍待测。

正式诊断中单向时间估计的最大校时误差为 ±2.220 毫秒。最后一行先逐笔求和，再取中位数。

[原始数据](../evidence/checkpoint-transport-20261128.json) · [双机故障验收](../validation/checkpoint-transport-20261128.json) · [复跑方法](METHODOLOGY.md#e105)

## E104 · Windows 单笔汇总租约

从已就绪的 Mac 窗口提交原话，到显示最终确认回执。开启组含检查点同步和一个运行中的 Windows 备用进程，每组排除一次预热。

| 备用 | 任务 | 中位数（秒） | p95 (s) |
| --- | --- | --- | --- |
| off | 20 | 6.034 | 6.368 |
| on | 20 | 6.673 | 7.198 |

![Whole task latency](figures/summary-lease.png)

开启备用的 20 笔正常任务中，Windows 见证记录到 0 次周期心跳。整任务差值包含检查点同步和备用观察开销。续租与到期由独立故障用例验证。

[逐笔耗时与限制](../evidence/summary-lease-20261128.json) · [故障验收](../validation/bonsai-summary-lease-20261128.json) · [复跑方法](METHODOLOGY.md#e104)

## E103 · 匿名会话续接与开放预测

两个 Flash Agent 通过引用历史原话判断续接，另开任务用空引用。每人自由预测两项后续事件。交换首答与可公开线索后修订，锁定两组回答再揭盲。每题预留三项事实，发给模型的消息没有会话标识或预测选项。

| 策略 | 首轮归属 | 最终归属 | 首轮命中事实 / 30 | 修订命中事实 / 30 | 首轮独有 | 对方两轮均未提 | 平均输出 token/题 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 两人看相同证据 | 7/10 | 7/10 | 12 | 15 | 5 | 3 | 199.5 |
| 首轮分看，再共享 | 6/10 | 5/10 | 9 | 15 | 2 | 1 | 219.1 |

![Session attribution and unique held-out event coverage](figures/affinity-loop.png)

主盲评把“到货九十六枚标签”记为遮蔽组两轮独有；两组都算出订货九十六枚。第二盲评将订货也算作预见到货，这项独有随之消失。遮蔽组还先说出了同分以客场进球定序，全共享组在修订时补上。两次盲评未共同确认同一项贯穿两轮的遮蔽组独有事实。

五题续接、五题新开。其中一对可见文字相同、真实来源相反，单靠正文无法稳定分开。主盲评覆盖 118 个去重表述；复评分的一题返回数量错误，整题 15 条弃评，另有 36 个空标签，复评只作敏感性检查。

[逐题对照](data/affinity-loop.csv) · [预测原文、后续记录和两份评分](../evidence/affinity-loop-20261127.json) · [复跑方法](METHODOLOGY.md#e103)

## E102 · 云端多 Agent 共享与遮蔽证据

DeepSeek Flash 做八道可验算的仓位选择和故障诊断题。每种策略每题总输出上限 512 token。双人同时提交初判，第二轮各自核对全量资料，最终代表预先轮换。

| 策略 | 严格答对 | 改对 / 首轮两人都错 | 定稿失败 / 首轮有人答对 | 平均输出 token/题 | 整题 p95 秒 |
| --- | --- | --- | --- | --- | --- |
| 单人全证据 | 7/8 | — | — | 125.4 | 2.46 |
| 双人全证据 | 8/8 | 2/2 | 0/6 | 279.0 | 2.86 |
| 双人先遮后共享 | 5/8 | 1/2 | 2/6 | 268.2 | 2.72 |
| 仅揭开证据 | 5/8 | 0/2 | 1/6 | 263.9 | 2.61 |

![Per-task outcomes and truncated replies](figures/shared-evidence.png)

遮蔽组和仅揭证据组使用同一对初判。加入同伴意见后，一道仓位题由错变对，一道诊断题由对变成截断。遮蔽组有两份代表定稿达到长度上限，其中一份已经写对选项；只读可见选项则为 6/8。每档 p95 是八次中的最大值。评分核对选项，简短依据的质量未单独打分。

[逐题结果](data/shared-evidence.csv) · [实测记录](../evidence/shared-evidence-20261127.json) · [复跑口径](METHODOLOGY.md#e102)

## E101 · Bonsai 长会话切换

四个会话共用长系统提示，各自保留私有账册和逐轮追加的对话。每档独立启动两次，共测 40 次切回。

| 主机槽 | 完整重算 / 切回 | 每次预填充 token | 比连续续聊多算 token | 首 token p95 毫秒 | 工作集 GiB | 共享 GPU GiB | 专用显存 GiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 32/40 | 3147.5 | 3119.5 | 3223 | 1.297 | 0.064 | 8.211 |
| 4 | 32/40 | 3145.9 | 3117.9 | 3256 | 1.871 | 0.639 | 8.212 |
| 8 | 32/40 | 3145.9 | 3117.9 | 3261 | 2.445 | 1.213 | 8.213 |

![Switch latency, extra prefill and working set](figures/bonsai-switch.png)

按预先登记的口径，零 host KV 时选 0 槽。延迟从 Windows 回环发出请求计至首个非空 SSE 正文。额外重算取完全相同请求与连续续聊的预填充差值。内存取切换完成、连续对照开始前的两次进程读数均值。工作集与共享 GPU 内存可能重叠。

配置 0/4/8 槽时，逐次切回结束后观测到的主机槽位占用最大值分别为 0/2/2。从 8 槽降到 0 槽，每次切回平均多算 1.6 个 token，工作集减少 1.147 GiB。

[逐次切回对照](data/bonsai-switch-returns.csv) · [进程峰值与逐请求记录](../evidence/bonsai-switch-20261126.json) · [复跑方法](METHODOLOGY.md#e101)

## E100 · Bonsai 主机检查点槽位

host KV 固定为零，只改主机检查点数。六次独立启动均跑通 E98 的改文件、切窗和续轮测试，每次只写一次、测试一次。每档为两次启动均值，GPU 两列取测试后的进程读数。

| 主机槽位 | 锁页状态池（引擎日志） | 工作集峰值 GiB | 测试后工作集 GiB | 共享 GPU GiB | 专用显存 GiB |
| --- | --- | --- | --- | --- | --- |
| 8 | 1.15 GiB | 2.479 | 2.444 | 1.213 | 8.213 |
| 4 | 587.3 MiB | 1.905 | 1.870 | 0.639 | 8.212 |
| 0 | 无锁页分配行 | 1.392 | 1.296 | 0.064 | 8.211 |

从 8 槽降到 0 槽，测试后工作集减少 1.147 GiB，进程共享 GPU 内存减少 1.148 GiB，两项可能覆盖相同主存页。工作集全程峰值减少 1.087 GiB，零槽有 2/2 次在加载时就已达到峰值。设备侧检查点和正在推理的状态仍然启用。

![Host checkpoint slots and residual working set](figures/bonsai-host-states.png)

另起一个零槽进程，完成两轮后观察到 0 个指向权重文件的映射。对工作集中可读的私有页与映射页共 1,046.4 MiB 做逐字节查找，在 786 个张量对象里选出 687 个有可区分的 256 字节片段，命中 0 个对象的片段。转换后的权重、未抽取的位置、未读页、系统文件缓存和 GPU 分配的具体内容仍待核实。

同一快照中，程序和动态库映像占 237.9 MiB，另外 44.0 MiB 的私有页或映射页处于比对范围以外。[逐次计数与回执](../evidence/bonsai-host-states-20261126.json) · [复跑方法与比对范围](METHODOLOGY.md#e100)。

## E99 · Bonsai 的 host KV 预算

六次独立启动均完成 E98 的两轮任务，每次写一次、测试一次。逐条比对模型回包，正文和函数调用与 E98 完全一致的有 26/30 条。预算先递增再递减，表中每档为两次启动的均值。

| 预算（MiB） | 工作集峰值 | 测试后工作集 | 测试后共享 GPU 内存 | 测试后专用显存 |
| --- | --- | --- | --- | --- |
| 0 | 2.480 GiB | 2.445 GiB | 1.213 GiB | 8.213 GiB |
| 512 | 2.982 GiB | 2.946 GiB | 1.713 GiB | 8.214 GiB |
| 1024 | 3.482 GiB | 3.447 GiB | 2.213 GiB | 8.215 GiB |

从 0 调到 1024 MiB，进程工作集峰值增加 1.002 GiB，WDDM 共享 GPU 内存增加 1.000 GiB。即使 host KV 为 0 B，引擎日志仍报告独立的 1.15 GiB 锁页状态池。工作集和共享 GPU 内存可能计入同一批页，两项差值不能相加。剩余分配的逐页内容未核实。

加载期间，六次采到的整卡 WDDM 专用显存峰值为 8.901–8.903 GiB。右图为第一次 1024 MiB 加载，同 E98 空档对齐的阴影区间内，读数为 1.147–1.223 GiB。

![Host KV budget and independent GPU load trace](figures/bonsai-host-kv.png)

六次加载中，按驱动调用起止计算的最大观测间隔为 WDDM 60.8 ms、NVML 49.0 ms。按启动后时间对齐，E98 缺失的 5.83 秒区间在每次新运行中都有至少 123 个 WDDM 读数。[原始样本与分配记录](../evidence/bonsai-host-kv-20261126.json) · [逐组差值](data/bonsai-host-kv-deltas.csv) · [复跑](METHODOLOGY.md#e99)。

## E98 · Bonsai 27B 跨轮改文件与测试

Mac 首轮写入 4 字节，切到只收文本的窗口并返回后，Bonsai 只请求一次测试，宿主返回退出码 0 和 TESTED_BLUE。另一窗口只收到自己的问题。[五次模型请求与回执](../validation/bonsai-window-tools-20261126.json)

| 阶段 | 进程工作集采样峰值（GiB） | 整卡显存采样峰值（GiB） |
| --- | --- | --- |
| 加载 | 3.44 | 8.90 |
| 修改 | 3.48 | 8.90 |
| 测试 | 3.45 | 8.90 |

![Windows Bonsai load and tool-turn memory](figures/bonsai-window-memory.png)

两轮后 WDDM 计入 NInfer 的专用显存为 8.22 GiB，共享 GPU 内存为 2.21 GiB。进程工作集的系统高水位为 3.48 GiB。加载期最长采样间隙为 5.83 秒。卸载后两个整卡计数各自回到基线。[原始采样与边界](../evidence/bonsai-window-memory-20261126.json) · [复跑](METHODOLOGY.md#e98)

## 同窗工具续接与 Windows 驻留

Mac 本机 xLAM 首轮写入 answer.txt 的四个字节，次轮收到“给刚才改的文件跑测试”后只运行一次测试，退出码为 0。两个早期提示版本未完成。独立回归覆盖切窗隔离、重复写入拦截及写后模型报错的恢复。[逐轮证据](../validation/window-tool-history-20261126.json)

Windows 单独加载 Bonsai 2 27B。权重文件 7.13 GiB，首答后进程工作集 3.44 GiB、专用显存 8.22 GiB、WDDM 共享 GPU 内存 2.21 GiB。E99 随后测量了 host KV 对这些计数的影响，并独立采样加载期显存，部分权重是否重复仍待逐页核实。[推理前后采样](../validation/bonsai-single-residency-20261126.json)

## E97 · 从 DeepSeek Flash 示范中学习一个工作流

DeepSeek Flash 用真实 cxf 工具读 brief.md，把提取的值写入 label.txt，再回读核对。四次云端请求完成任务，第五次根据回执写出技能。草稿把参数编码了两层，并在最终答案前加了空调用。测试前保留教师写的步骤，用已验证的三次调用、回执和最终回复重排为 xLAM 原生格式。

四组与教师示范不同的文件和值，包括 E96 原题及一组子目录路径。每题在同一台 Mac 上分别启动两个独立的 xLAM 进程和工作区。两组都使用 11 个工具及 cxf＋E95 提示，有技能组由宿主额外注入冻结的技能正文。

| 条件 | 读到源文件 | 目标字节和磁盘状态正确 | 实际回读 | 只答正确值 | 严格整题通过 |
| --- | --- | --- | --- | --- | --- |
| 无技能 | 3/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| 有技能 | 4/4 | 4/4 | 2/4 | 4/4 | 2/4 |

加技能后，note.txt 和 ticket.txt 两题走完了完整流程。memo.md 和 jobs/input.txt 两题都写入了正确字节，也只答了正确值，但收到写入回执后就作答，缺少目标文件的回读。每种条件每题一次，测到的是显式加载这份技能后的表现。

![Observed stages with and without the skill](figures/xlam-teacher-skill.png)

[技能原文](../skills/copy-verified-value/SKILL.md) · [逐题 CSV](data/xlam-teacher-skill.csv) · [教师与学生调用回执](../evidence/xlam-teacher-skill-20261126.json) · [复跑方法](METHODOLOGY.md#e97)

## E96 · 完整 cxf 工具与部署提示

Apple M5 上用 xLAM-2-1B-fc-r Q3_K_L 跑了 48 个独立题次，主模型共收到 103 次请求。常规读写组合公开 11 项，串行段模式公开 12 项，单独的新建配置补测 fs_write_new。逐轮核对了部署实际的 /tools。

四道目录题沿用 E95。cxf 组直接使用 agentctl 根据挂载生成的 system；E95 组使用模型原生格式说明和筛选示例；叠加组同时带上这两份提示。三组的普通组合使用相同工具声明和真实回执。TUI 本地聊天预设另有自己的提示。

| 配置与提示 | 首次选对 | 读到目标 | 正文含值 | 只答值 |
| --- | --- | --- | --- | --- |
| 3 项工具 · E95 | 4/4 | 4/4 | 4/4 | 0/4 |
| 11 项工具 · E95 | 2/4 | 2/4 | 2/4 | 0/4 |
| 11 项工具 · cxf | 0/4 | 0/4 | 0/4 | 0/4 |
| 11 项工具 · cxf＋E95 | 4/4 | 4/4 | 4/4 | 0/4 |

逐工具点名题

| 提示 | 返回了指定工具名 | 宿主实际派发 | 回执与状态达标 | 严格整题通过 |
| --- | --- | --- | --- | --- |
| cxf | 8/13 | 2/13 | 0/13 | 0/13 |
| cxf + E95 | 12/13 | 6/13 | 1/13 | 0/13 |

模型可能选对工具名却给错参数，实际派发也可能返回错误。操作达标要求回执、文件及对端状态符合题意；严格通过还要求最终回复精确符合题目。

![Per-tool selection, dispatch, effect and strict completion](figures/xlam-full-agent.png)

| 提示 | 任务 | 操作与状态 | 严格整题通过 |
| --- | --- | --- | --- |
| cxf | 读取、创建、回读 | 失败 | 失败 |
| cxf | 按说明修复并检查 | 失败 | 失败 |
| cxf | 无工具算术 | 通过 | 通过 |
| cxf + E95 | 读取、创建、回读 | 失败 | 失败 |
| cxf + E95 | 按说明修复并检查 | 失败 | 失败 |
| cxf + E95 | 无工具算术 | 通过 | 通过 |

固定调用验收中，13 个工具的执行、回执和状态均通过。另用真实 cxf.command 入口完成点名读取、切回 Native 窗口与卸载 xLAM。[TUI 验收](../validation/full-agent-tui-20261126.json)

观测到的错误包括多传 JSON 字段、用对象代替唯一的 args 字符串，以及把换行写成字面的反斜杠和 n。新建用例中，cxf 组回复 OK，却把后者写进了文件名，目标文件没有生成。

常规 11 工具组合实际发出的 cxf 提示词

> 你是工作区代码助手。fs.diff 只读预览；fs.edit 版本化多行编辑，冲突先重读；fs.write_apply 整文件，fs.replace_line 单行；fs.append 追加；http.post 向固定服务发送；改后 test.run(args=空)；exit=0 且 timeout=0 才能说通过。整文件写入 args 必须是路径、换行、完整内容，不能仅给路径。fs.list 列目录，fs.read 读文件。每轮只调一个工具，等结果再继续。不得虚报成功。

[逐题 CSV](data/xlam-full-agent.csv) · [提示、调用、回执与状态](../evidence/xlam-full-agent-20261126.json) · [复跑方法](METHODOLOGY.md#e96) · [固定调用验收](../validation/full-tool-wiring-20261126.json) · [标准功能回归](../validation/full-agent-mac-20261126.json)

## E95 · 按扩展名选文件

在 Apple M5 上，同一个 xLAM-2-1B-fc-r Q3_K_L 用两种示例各跑四道原题。新示例增加了读取 .md 的要求，在 guide.md 前列出 archive.csv。全部 29 次模型输入都通过了逐轮模板核对。

```text
User: Read the .md file in docs.
Assistant:
[{"name": "fs_list", "arguments": {"args": "docs"}}]
Tool result (excerpt):
f archive.csv
f guide.md
Assistant:
[{"name": "fs_read", "arguments": {"args": "docs/guide.md"}}]
```

| 提示 | 首次选对文件 | 读对完整路径 | 正文含正确值 | 只答正确值 |
| --- | --- | --- | --- | --- |
| E94 单文件示例 | 2/4 | 2/4 | 2/4 | 0/4 |
| 扩展名筛选示例 | 4/4 | 4/4 | 4/4 | 0/4 |

只给目标的两题才需要从多个文件中选择。E94 对照两题首次都读了 `inbox/archive.csv`。换成筛选示例后，模型列出 inbox，首次读取分别选了 `inbox/north-582.txt` 和 `inbox/south-316.txt`，两次均成功并根据回执答出了值。两道只有一个条目的题，在两组里都能读对。新示例四次回复都附带解释，只答值仍为零。

首次选对按第一次派发读取时是否已看到目录回执、所选文件名是否正确计分，漏掉父目录也可得这一分；读对路径另要求成功读取目标。示例和两道多文件题都把同名干扰项放在首位，因此还无法区分按扩展名筛选、跳过首项和避开 archive.csv 这几种解释。

E94 对照复跑的四题分项得分均与历史轨迹一致。第二道只给目标的题有一处差异：复跑称 south-316.txt 不存在，历史最终正文为空；两次首次都选了 archive.csv。

![First file choice and final answers by task type](figures/xlam-file-selection.png)

[逐题首选与得分](data/xlam-file-selection.csv) · [逐轮证据](../evidence/xlam-file-selection-20261126.json) · [复跑与判据](METHODOLOGY.md#e95)

## E94 · xLAM 原生提示中的真实调用示例

在 Apple M5 上，两组各跑 E93 四题。逐轮回放了全部 35 次模型输入，核实渲染后的唯一差异是原生提示中的占位示例。基线四题的工具动作和最终正文均复现 E93。

```text
Assistant:
[{"name": "fs_list", "arguments": {"args": "docs"}}]
Tool result (excerpt):
f guide.md
Assistant:
[{"name": "fs_read", "arguments": {"args": "docs/guide.md"}}]
```

| 提示 | 等目录回执再读 | 读对完整路径 | 正文含正确值 | 只答正确值 |
| --- | --- | --- | --- | --- |
| 原生说明 | 4/4 | 0/4 | 4/4 | 0/4 |
| 真实调用示例 | 4/4 | 2/4 | 2/4 | 0/4 |

写明步骤的两题都读到了目标文件，分别使用 `inbox/north-582.txt` 和 `inbox/south-316.txt`，最终都用一个完整句子给出值。只给目标时，两题都先读了干扰文件 `inbox/archive.csv`，之后读取目标时又漏掉父目录，最终正文都为空。原生基线四题都通过 `fs_grep` 找到了正确值。两组严格整题通过均为 0/4。

![Directory reads and final answers for both prompts](figures/xlam-tool-example.png)

[逐题数据](data/xlam-tool-example.csv) · [逐轮调用与回复](../evidence/xlam-tool-example-20261126.json) · [复跑与口径](METHODOLOGY.md#e94)

## E93 · xLAM 的一句路径用法

Mac 上成对重跑四题，共八个题次。原生组四题的工具动作和最终正文均复现 E90。候选组只在同一份原生工具说明后追加以下一句。

> 调用 fs_read 时，把刚传给 fs_list 的目录和目录回执里的真实文件名用 / 拼成工作区相对路径，填入 args。

| 提示 | 等目录回执再读 | 读对完整路径 | 正文含正确值 | 只答正确值 |
| --- | --- | --- | --- | --- |
| 原生说明 | 4/4 | 0/4 | 4/4 | 0/4 |
| 原生说明＋路径用法 | 2/4 | 0/4 | 3/4 | 0/4 |

给步骤的两题都列了目录。加提示后，一题把条目类型标记也抄进了读取参数 `f north-582.txt`，另一题传了 `south-316.txt`，两题都漏了父目录。只给目标的两题都跳过列目录和读文件，直接搜索 ANSWER，其中一题选中了 archive.csv 的干扰值 OBSOLETE，另一题在解释中给出了正确值。

等回执要求首次尝试读取时模型已看到目标目录回执；没有尝试读取也记零。读对路径要求宿主成功读取真实目标文件。正文两列独立评分，严格整题通过两组均为 0/4。

![Four paired directory tasks by user prompt](figures/xlam-path-hint.png)

[逐题数据](data/xlam-path-hint.csv) · [工具参数与最终回复](../evidence/xlam-path-hint-20261126.json) · [复跑与口径](METHODOLOGY.md#e93)

## E92 · Pi 失败轮的 xLAM 原始输出

E91 四个失败轮次在同一台 Mac 复现。每题在流式与非流式的 PEG 报错日志里取得的生成文本逐字节相同，使用同一渲染提示独立生成也得到相同文本，并在预算内遇到结束符。

| 题型 | 样本 | 失败轮次 | 模型原始输出 | SSE 内错误（HTTP 200） | 非流式 HTTP |
| --- | --- | --- | --- | --- | --- |
| 给步骤 | 1 | 1 | `[{"name": "ls", "dir": "inbox"}]` | 500 | 500 |
| 给步骤 | 2 | 1 | `[{"name": "ls", "dir": "inbox"}]` | 500 | 500 |
| 只给目标 | 1 | 2 | `[]` | 500 | 500 |
| 只给目标 | 2 | 2 | `[]` | 500 | 500 |

给步骤的两题生成了合法 JSON，但把 shell 命令 ls 写成工具名，把 dir 写在调用对象顶层。Pi 公开的 bash 需要 arguments 对象和 command 字段。只给目标的两题在读错文件的回执之后输出空数组。该版本 PEG 在方括号内要求至少一项工具调用，空数组同时缺少动作和最终答案。

核对渲染提示和 PEG 规则完全一致后，固定版本解析库接受了合法 bash 调用及普通文本，分别拒绝了仅工具名错误、仅参数封装错误和空数组三个对照。离线对照只解析文本。此次回放没有测量替换提示词的收益。

![Raw outputs and the two delivery modes](figures/pi-peg-replay.png)

[原始输出与解析对照](../evidence/pi-peg-replay-20261126.json) · [逐轮配对](data/pi-peg-replay.csv) · [复跑与判据](METHODOLOGY.md#e92)

## E91 · Pi 与 cxf 使用同一 xLAM

Pi 默认 CLI 在 Mac 上新跑四题。模型文件、服务端构建和四道题与 E90 一致。cxf 行引用 E90 已归档的原生工具说明基线。

| 宿主 | 列目标目录 | 等目录回执再读 | 读对完整路径 | 正文含正确值 | 只答正确值 | 严格整题通过 |
| --- | --- | --- | --- | --- | --- | --- |
| Pi 0.85.1 (E91) | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| cxf (E90) | 4/4 | 4/4 | 0/4 | 4/4 | 0/4 | 0/4 |

Pi 的两道给步骤题都在第 1 轮结束：HTTP 状态为 200，SSE 内返回 peg-native 格式错误（代码 500），宿主未执行工具。两道只给目标题的第 1 轮都调用 read("inbox/unique.txt")，收到 ENOENT。第 2 轮的请求带回相同调用 ID 的失败回执，随后遇到同样的流内错误。四题均未生成最终正文。

cxf 四次都从 fs.list 得到文件名，随后读取时漏掉 inbox/。完整路径和答案一起出现在 fs.grep 回执中，四题都没有成功读到目标文件。独立的固定 SSE 对照让真实 Pi 成功执行 bash 列目录和 read 读文件，并核对了两次回执；该项只验收接线。

![Directory task stages for Pi and cxf](figures/pi-xlam-directory.png)

[两宿主逐轮明细](data/pi-xlam-directory-turns.csv) · [Pi 事件和 cxf 搜索回执](../evidence/pi-xlam-directory-20261126.json) · [复跑与判据](METHODOLOGY.md#e91)

## E90 · 原生工具说明与四种提示写法

Apple M5 上共 36 题次。xLAM 五组都保留 GGUF 的完整工具说明，Qwen 四组都保留原有工具格式。两种写法表达相同操作，加例组共用 docs/guide.md 的一次调用与回执示范。

| 模型 | 提示 | 主动列目录 | 等回执再读 | 读对完整路径 | 最终精确答对 | 严格整题通过 | 正文含正确值 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| xLAM 1B | 原生说明 | 4/4 | 4/4 | 0/4 | 0/4 | 0/4 | 4/4 |
| xLAM 1B | 自然语言 | 2/4 | 2/4 | 2/4 | 0/4 | 0/4 | 4/4 |
| xLAM 1B | 伪代码 | 4/4 | 2/4 | 1/4 | 0/4 | 0/4 | 3/4 |
| xLAM 1B | 自然语言＋示例 | 2/4 | 2/4 | 2/4 | 0/4 | 0/4 | 3/4 |
| xLAM 1B | 伪代码＋示例 | 2/4 | 2/4 | 1/4 | 0/4 | 0/4 | 4/4 |
| Qwen 1.7B Tool | 自然语言 | 4/4 | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| Qwen 1.7B Tool | 伪代码 | 4/4 | 0/4 | 1/4 | 0/4 | 0/4 | 1/4 |
| Qwen 1.7B Tool | 自然语言＋示例 | 4/4 | 2/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| Qwen 1.7B Tool | 伪代码＋示例 | 4/4 | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |

每行含两道给步骤题、两道只给目标题。主动列目录统计宿主实际派发，包括列错目录。等回执要求先看到目标目录回执再尝试读取，提前读过或始终没有读都不计。读对路径要求实际读取成功。精确答对要求最终正文只有目标值，严格通过还要求回执顺序正确。

xLAM 原生说明组四次都列对目录并等到回执，随后都只用文件名读取。搜索找到了值，四次回答均附带说明。自然语言组两次读对路径都出现在只给目标的题中，模型先 grep 再读取；有无示例均如此。伪代码组在第一份给步骤的夹具上能按目录回执读对路径，加例后也是同一题。36 次中没有一次只答目标值。

![Successful target reads and exact values by user prompt](figures/directory-prompt-forms.png)

[逐轮证据与提示原文](../evidence/directory-prompt-forms-20261126.json) · [逐题 CSV](data/directory-prompt-forms.csv) · [复跑与 Pi 源码对照](METHODOLOGY.md#e90)

## E89 · 目录任务系统提示对照

两款 E88 模型各用原提示和新提示重跑四道目录题，每次使用新进程。两款模型收到同一段追加说明，宿主实际执行过工具才计入派发。

追加到原系统提示的原文

> 只从本轮公开的工具清单中选择工具，按声明填写参数。查找目录中的文件时，第一轮只调用列目录工具，然后等待回执。看到目录回执后，把目录和回执里的真实文件名拼成路径，下一轮只调用读取工具。拿到文件内容后，只回复用户要求的值。

| 模型 | 系统提示 | 实际派发 | 收到目录回执 | 过早尝试读取 | 回执后读对路径 | 整题通过 |
| --- | --- | --- | --- | --- | --- | --- |
| xLAM 1B | 原提示 | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| xLAM 1B | 等回执提示 | 2/4 | 2/4 | 0/4 | 0/4 | 0/4 |
| Qwen 1.7B Tool | 原提示 | 4/4 | 2/4 | 4/4 | 0/4 | 0/4 |
| Qwen 1.7B Tool | 等回执提示 | 2/4 | 2/4 | 0/4 | 0/4 | 0/4 |

用户给出步骤时，两款模型在新提示下都从目录回执抄对了文件名，读取时都漏了父目录 inbox/。这四题的目标读取均失败。xLAM 随后搜索 ANSWER，有一题精确答对了值。只给目标的两题里，两款模型在新提示下都没有实际派发工具。

![System prompt comparison by directory task](figures/directory-system-prompts.png)

[逐轮动作与最终答复](../evidence/directory-system-prompts-20261126.json) · [逐题 CSV](data/directory-system-prompts.csv) · [判据与复跑](METHODOLOGY.md#e89)

## E88 · Mac 上的 xLAM 1B 与 Qwen Tool

两款模型各跑 E87 的七道题、每题两份夹具。下表剔除算术对照。每个任务只要实际派发过工具就计一次，派发后工具出错也计入。

| 模型 | 有派发 | 整题通过 | 未点名有派发 | 未点名整题通过 | 等回执、读对并答对 |
| --- | --- | --- | --- | --- | --- |
| xLAM 1B | 4/12 | 4/12 | 2/10 | 2/10 | 0/4 |
| Qwen 1.7B Tool | 8/12 | 1/12 | 8/10 | 1/10 | 0/4 |

xLAM 通过了四次已知路径读取。第一份目录夹具单独复查时，给步骤生成了未声明的 ls，只给目标生成了空数组，宿主均为零派发。Qwen 在给步骤的两题里列出了文件名，同时在同轮猜读 .txt。

![Directory receipt, target read and exact answer](figures/xlam-server-discovery.png)

| 模型 | 进程 | Max RSS (MB) | Peak footprint (MB) |
| --- | --- | --- | --- |
| xLAM 1B | llama-server | 1138.8 | 228.2 |
| xLAM 1B | agentctl | 2.4 | 1.6 |
| Qwen 1.7B Tool | agentctl-native | 1549.1 | 609.2 |

内存取每款模型 14 次新进程的最大值，含加载和失败题次，单位为十进制 MB。HTTP 客户端与推理服务分别计量，两种峰值不可相加。模型、量化、模板和后端均有差异。

[Evidence](../evidence/xlam-server-tool-20261126.json) · [Per-task CSV](data/xlam-server-tasks.csv) · [TUI and wire checks](../validation/tui-xlam-server-20261126.json) · [Replay](METHODOLOGY.md#e88)

## E87 · 原版与 Tool 版 Qwen3-1.7B

两款发布的 Q3_K_M 在 Apple M5 上各重跑 14 题次，另用原版权重配 Tool 模板复跑 14 题次。下表的任务计数排除两次算术对照。一次任务实际派发至少一个工具就计一次调用，包括派发后出错的情况。整题通过沿用 E86 的回执及答案判据。

| 模型 | 有派发 | 整题通过 | 未点名工具时有派发 | 未点名工具时通过 | GGUF (MB) | Max RSS (MB) | Peak footprint (MB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original | 8/12 | 2/12 | 6/10 | 0/10 | 939.5 | 1549.5 | 608.9 |
| Tool | 8/12 | 1/12 | 8/10 | 1/10 | 939.5 | 1549.5 | 609.1 |
| Original + Tool template | 8/12 | 2/12 | 6/10 | 0/10 | 939.5 | 1550.1 | 609.6 |

给出步骤时，原版和 Tool 都在第一轮同时列目录和猜路径，分别读了 `inbox/.txt` 和 `.txt`。看到文件名后，两者都未读取实际文件。只给目标时，原版没有派发工具，Tool 在每份夹具上都尝试两次读取 `.txt`。原版通过了两次点名读取，Tool 通过了一次未点名的已知路径读取。原版换用 Tool 模板后，14 次通过或失败的结果逐项相同。

![Directory receipt, subsequent target read and verified answer](figures/qwen-original-discovery.png)

内存取每档 14 个独立进程的最大实测值，含算术对照，以十进制 MB 计。RSS 与 physical footprint 有重叠。两份量化来自不同发布者。[分轮回执](../evidence/qwen-original-tool-20261126.json) · [逐题结果](data/qwen-original-tasks.csv) · [复跑](METHODOLOGY.md#e87) · [TUI 验收](../validation/tui-qwen-original-20261126.json)

## E86 · Qwen3 Tool 自主查找文件

两款 Q3_K_M 在 Apple M5 上重跑 E85 六题，再各做一道带干扰文件、只给目标的题。每题两份样本。给出步骤时，1.7B 两次都列到了正确文件名，但在看到目录回执前就在同一批次尝试读取字面路径 `.txt`。只给目标时，它在每份样本中都尝试两次读取 `.txt`，两份均未列目录。

![Directory and read receipts and exact answers](figures/qwen-tool-discovery.png)

| 整题通过 | 0.6B | 1.7B Tool |
| --- | --- | --- |
| 算术 | 0/2 | 0/2 |
| 点名读取 | 2/2 | 0/2 |
| 隐式读取 | 0/2 | 1/2 |
| 列后读取 | 0/2 | 0/2 |
| 跟随文件线索 | 0/2 | 0/2 |
| 读后新建 | 0/2 | 0/2 |
| 只给目标，有干扰文件 | 0/2 | 0/2 |

| 模型 | GGUF (MB) | 最大 RSS 范围（MB） | 峰值 physical footprint 范围（MB） |
| --- | --- | --- | --- |
| 0.6B | 347.1 | 937.9–951.6 | 601.7–603.3 |
| 1.7B Tool | 939.5 | 1546.2–1549.0 | 606.7–609.6 |

每档 14 个独立 Native 进程，短提示、4096-token 容量，内存按十进制 MB。RSS 与 physical footprint 有重叠。1.7B 唯一通过的隐式读取回复带 `ANSWER=`，符合 E85 的含值判据。[逐题动作与字节数](../evidence/qwen-tool-agent-tasks-20261126.json) · [复跑](METHODOLOGY.md#e86) · [TUI 验收](../validation/tui-tool-model-20261126.json)

## E85 · Qwen3 0.6B 工具调用

明确指定 fs.read 时，Q3 和 Q8 都能读出两份文件中事先未知的值。其余八次工具任务均未完成，包括按文件指针继续读取、根据回执新建文件。Q3 使用 Q8 模板复跑，逐项通过与失败相同。

![Tool task outcomes for three Qwen3 0.6B builds](figures/qwen-06b-agent-tools.png)

| 版本 | 文件 (MB) | RSS 峰值范围 (MB) | 物理占用峰值范围 (MB) |
| --- | --- | --- | --- |
| Q3_K_M | 347.1 | 923.4–952.2 | 602.1–604.0 |
| Q8_0 | 654.3 | 1225.0–1244.5 | 602.3–605.2 |
| Q3_Q8_template | 347.1 | 948.3–952.7 | 602.0–604.3 |

每次启动独立进程，配置 4096-token 容量并使用短提示。两种 macOS 内存指标有重叠。[逐题回复、调用与字节数](../evidence/qwen-06b-agent-tools-20261126.json) · [复跑](METHODOLOGY.md#e85)

## E84 · Mac Metal 权重是否重复驻留

Qwen3 0.6B 默认选择 mmap。310 个权重张量的地址均落在对应的 GGUF 文件偏移上，输入嵌入与输出投影共用地址。普通读取为这组权重多占一个 157.65 MiB 的地址区间。九次运行的八个生成 token 均一致。

![Mac Metal tensor payload and additional tied weight storage](figures/mac-weight-backing.png)

图中按活跃张量地址计量权重。进程 RSS 和物理占用在[原始样本](../evidence/mac-weight-backing-20261126.json)中单列。[复跑与边界](../llama-context-v1.md#mac-metal-权重验收)

## E83 · Windows 7B 模型内存

Mac cxf 经局域网调用 Windows llama.cpp，两个加载方式顺序运行。两轮均使用 UI-TARS 7B Q8_0、16 层 GPU 配置和 2048-token 上下文，均答出 42。图中每种方式取首答后的一个样本。

![Windows 7B working set, resident GGUF mapping and GPU counters](figures/windows-model-memory.png)

关闭 mmap 后，进程驻留内存降低，私有提交量和 WDDM 共享 GPU 内存读数上升。GGUF 驻留映射已包含在进程工作集中，各列有重叠。[原始字节数、复跑参数与边界](../evidence/windows-model-memory-20261125.json)

另一次三窗验收中，Mac 直接复用两个 Windows 服务。打开前、三窗就绪和退出后三次采样的服务进程及专用显存均相同。[各窗口对话与驻留数据](../validation/tui-attached-windows-20261126.json)

## E82 · 审查端 CPU 线程数

本机为 Apple M5、16 GiB。A 固定 Metal 和 4 个宿主线程，生成 512 token。B 在 CPU 上接收 556 个提示 token，生成 32 token。唯一改变的设置是 B 的线程数，同时作用于预填充和解码。所有试次沿用 E81 二进制和 Qwen3-0.6B Q8_0。每格 12 对正式任务，另有一对预热。每种线程排列轮到两次，各格正式配对恰有一半先开探针。本机后台负载未做控制。

| 传输 | 策略 | 整任务 1 线程 (s) | 整任务 2 线程 (s) | 整任务 4 线程 (s) | decode 1 线程 (ms) | decode 2 线程 (ms) | decode 4 线程 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pipe | wait-all | 15.49 | 10.48 | 9.66 | 247.9 | 77.9 | 112.1 |
| pipe | overlap | 9.90 | 9.16 | 9.53 | 127.2 | 222.8 | 163.0 |
| pipe | adaptive | 11.43 | 7.32 | 7.24 | 46.5 | 24.1 | 31.5 |
| mtls | wait-all | 12.62 | 10.04 | 8.83 | 232.6 | 47.1 | 322.0 |
| mtls | overlap | 13.23 | 8.61 | 9.20 | 322.2 | 122.9 | 279.2 |
| mtls | adaptive | 10.85 | 8.89 | 11.64 | 278.4 | 94.7 | 384.2 |

前三个数值列是关探针的整任务 p95。后三列是在开探针时逐任务取第 2–32 个 token 的最长 llama_decode，再跨任务取 p95。每格 12 次，最近秩 p95 即该格最大值。两类 p95 可来自不同任务。模型启动和 TLS 握手在任务计时之外。

| 线程 | 整任务最低场景数 / 6 | decode 最低场景数 / 6 | 最差场景整任务 p95 (s) | 最差场景关探针尾段 p95 (ms) | 最差场景 decode p95 (ms) | 关探针配对快于 4 线程 | 正式任务与 E81 一致 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0 | 1 | 15.49 | 1857.6 | 322.2 | 4/72 | 144/144 |
| 2 | 3 | 5 | 10.48 | 1521.8 | 222.8 | 15/72 | 144/144 |
| 4 | 3 | 0 | 11.64 | 3385.7 | 384.2 | — | 144/144 |

这台 Mac 跑这组负载时，六个场景共用一档可先选 2 线程。2 和 4 线程各在三个场景取得最低整任务 p95。逐组配对，4 线程有 57/72 次更快，但它的最差场景达到 11.64 秒。2 线程的最差场景为 10.48 秒，并在五个场景取得最低单步 decode 峰值。例外是管道固定预填充，1 线程的 decode 峰值最低，2 线程的整任务 p95 最低。

若先对每个开启探针的任务累加第 2–32 步 decode，再比较最差场景的任务累计 p95，1／2／4 线程分别为 1739.8 / 1215.0 / 2276.4 ms。分组 CSV 另列各场景所有单步的 p95 和关探针的交接时间。

![E82 untraced task p95 and traced reviewer decode peaks](figures/pipeline-threads.png)

图底部对齐第 12 组 mtls / adaptive 的全部三个线程档。这一组选自正式样本中耗时最长的一步 decode。下表分别拆开各档在该组中自己最慢的一步。主线程 CPU 可含自旋，离 CPU 时间可含抢占和阻塞。

| B 线程 | token 位置 | decode (ms) | 主线程 CPU (ms) | 主线程离 CPU (ms) |
| --- | --- | --- | --- | --- |
| 1 | 2 | 278.41 | 169.18 | 109.22 |
| 2 | 15 | 24.90 | 22.03 | 2.87 |
| 4 | 20 | 384.23 | 99.23 | 285.00 |

[口径与复跑](../design/distributed-control-v1.md#e82-审查线程数) · [原始证据](../evidence/pipeline-threads-20261125.json) · [分组与配对差](data/pipeline-threads-groups.csv) · [逐任务](data/pipeline-threads-tasks.csv) · [逐 token 明细](data/pipeline-threads-steps.csv) · [功能验收](../validation/pipeline-threads-20261125.json)

## E81 · 审查首 token 之后的时间

A 在 Metal 生成相同的 512 token。四线程 CPU 上的 B 接收 556 个提示 token，三种策略、两条传输和诊断开／关的全部输出与 E80 的 32 个 token ID 一致。同一路径和策略逐对开关探针。模型启动和 TLS 握手在计时前完成。每臂 12 次，最近秩 p95 取该臂最大值。

| 传输 | 策略 | E80 整任务 (s) | 整任务关 (s) | 整任务开 (s) | 首 token 后关 (ms) | 首 token 后开 (ms) | 整任务配对开减关 p50 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pipe | wait-all | 9.40 | 6.10 | 6.18 | 456.4 | 447.4 | -83.3 |
| pipe | overlap | 10.29 | 6.54 | 5.88 | 1204.1 | 609.0 | -79.7 |
| pipe | adaptive | 10.78 | 7.04 | 7.64 | 675.9 | 728.7 | +51.0 |
| mtls | wait-all | 11.08 | 9.78 | 9.75 | 842.8 | 1347.6 | +6.1 |
| mtls | overlap | 24.94 | 8.08 | 8.51 | 1303.3 | 1179.0 | +25.9 |
| mtls | adaptive | 9.25 | 8.33 | 11.18 | 566.5 | 1652.1 | +21.7 |

前五个时间列为观察端 p95。下表按 72 个开启探针的正式任务累加 B 端从首 token 刷出到完成刷出的墙钟，再求占比。逐 token 区间止于当前 token 刷出，收尾计入宿主余量。

| decode 内主线程 CPU | decode 内主线程离 CPU | 显式同步 | 取 logits | 全词表扫描 | 宿主及收尾 |
| --- | --- | --- | --- | --- | --- |
| 87.375% | 10.499% | 0.012% | 0.003% | 1.989% | 0.122% |

最长的已观测原生尾段为 1651.3 ms（mtls、adaptive、第 1 组）。该任务最慢的一步止于第 28 个 token，耗时 176.3 ms，其中 decode 176.0 ms、扫描 0.256 ms。全组扫描占比 1.99%。

| 同臂实测，毫秒 | 尾段 | decode 主线程 CPU | decode 离 CPU | 同步及取 logits | 扫描 | 宿主 |
| --- | --- | --- | --- | --- | --- | --- |
| 第 6 顺位 | 377.15 | 362.76 | 5.49 | 0.06 | 8.40 | 0.45 |
| 最慢 | 1651.34 | 703.39 | 934.39 | 0.11 | 12.03 | 1.43 |

第 2–32 个 token 的词表扫描占开启探针的整任务累计墙钟 0.165%。在其余阶段耗时固定的条件下，这是消除该段扫描所能节省的整任务时间上限。

逐 token 区间内，B 每经过 1 秒墙钟累计消耗 3.66 秒进程 CPU。在最慢尾段的最长 token 区间内，B 消耗了 358.1 ms 进程 CPU，其中主线程在 decode 内的 CPU 时间为 52.4 ms。各线程的 CPU 时间可并行发生。

首 token 后的逐 token 区间取得 22019 个主线程样本，其中等待态 9、命中具名 ggml 屏障 190、其余运行／可运行态 21820、未知 0。目标采样间隔 1 ms。主线程离 CPU 估算包含未获调度及阻塞，状态与指令位置采样作为辅助证据；工作线程和内联自旋仍无法细分。取 logits 包含其内部同步，进程 CPU 可因并行大于墙钟。

![E81 reviewer tail stage shares and per-token intervals](figures/pipeline-token-tail.png)

E81 的长尾增量主要发生在 decode 内，全词表扫描占比较小。上方 E82 已在相同负载下对照 B 的 CPU 线程数，以关探针的整任务 p95 验收。E80 的 18.75 秒尾段在 E81 未重现，原样本的具体原因仍待验证。

[测量与复跑](../design/distributed-control-v1.md#e81-逐-token-归因) · [原始记录](../evidence/pipeline-token-tail-20261125.json) · [分组汇总](data/pipeline-token-tail-groups.csv) · [逐任务](data/pipeline-token-tail-tasks.csv) · [逐 token 明细](data/pipeline-token-tail-steps.csv) · [功能验收](../validation/pipeline-token-tail-20261125.json)

## E80 · 同机双推理进程流水线

同一台 Mac 运行两个 C draftctl 进程，各自持有 KV。A 用 Metal 真实生成，B 用 CPU 审查。每组轮换三种预填充策略与两种传输，即标准输入直连和 TCP 回环 mTLS。握手单列。突发用例使用同一 A 输出，积攒后集中送达。

| 传输 | 策略 | n | A 生成结束 p95 (ms) | A 结束到 B 首 token p95 (ms) | 整条任务完成 p95 (ms) | 送达单帧 p95 (µs) | KV 复用中位数 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| mtls | adaptive | 12 | 8039.7 | 590.2 | 9246.0 | 1002.5 | 512 |
| mtls | overlap | 12 | 9133.0 | 1189.1 | 24935.4 | 1497.2 | 512 |
| mtls | wait-all | 12 | 7738.4 | 2350.8 | 11084.0 | 1226.2 | 0 |
| pipe | adaptive | 12 | 8947.2 | 1002.8 | 10775.4 | 27.1 | 448 |
| pipe | overlap | 12 | 8200.7 | 975.1 | 10292.1 | 22.8 | 512 |
| pipe | wait-all | 12 | 7173.6 | 1637.4 | 9400.4 | 15.8 | 0 |

![E80 local inference pipeline and handoff latency](figures/local-agent-pipeline.png)

直连管道中，A 生成 512 token，B 的最终提示为 556 token，B 生成 32 token。下表各列分别取 12 个正式样本的中位数，单位为毫秒。

| 策略 | A 请求至结束 | A 结束至 B 首 token | B 首 token 至完成 | 整任务 | B 草稿预填充合计 | B 提交时预填充 |
| --- | --- | --- | --- | --- | --- | --- |
| wait-all | 4913.8 | 1312.4 | 411.6 | 6527.7 | 0.0 | 1306.6 |
| overlap | 5165.3 | 220.5 | 441.0 | 5830.1 | 1490.8 | 119.1 |
| adaptive | 4618.2 | 372.9 | 444.5 | 5260.5 | 1151.0 | 291.0 |

前三段在每个样本内恰好组成整任务，各列中位数不具有可加性。最后两列为区间内部的原生会话更新和预填充时间，草稿计算可能持续到 A 结束之后。分词、排队和各算子的耗时尚待单独测量。

表为 A 实际生成 512 token 的边生成边送档。单帧送达先求每次任务的 p95，再对任务取 p95。六臂的最终提示及生成 token 一致。12 次和 6 次的最近秩 p95 均取该组最大值。两进程共享主机资源。[复跑](../design/distributed-control-v1.md#同机基线)、[功能验收](../validation/local-agent-pipeline-20261125.json)、[原始数据](../evidence/local-agent-pipeline-20261125.json)及[全部用例 CSV](data/local-agent-pipeline.csv)。

## E79 · 自适应 SSE 预填充与提示长度

同一 Mac Metal 模型在 E78 三类输入源上轮换收齐、固定和自适应三种策略，每源 20 组有效三路对照。长度扫描固定合成行间隔 45 ms，每档 12 组。三组最终提示及生成 token 均一致。

| 输入 | 策略 | 提示 token | SSE 结束到首 token p95 (ms) | 起点到首 token p95 (ms) | 审查结束 p95 (ms) | 曾提前提交的样本 |
| --- | --- | --- | --- | --- | --- | --- |
| burst | adaptive | 897 | 294.7 | 294.8 | 537.7 | 0/20 |
| burst | overlap | 897 | 298.3 | 298.4 | 546.9 | 20/20 |
| burst | wait-all | 897 | 300.2 | 300.3 | 542.3 | 0/20 |
| deepseek-replay | adaptive | 161 | 21.2 | 2463.4 | 2691.1 | 20/20 |
| deepseek-replay | overlap | 161 | 20.0 | 2462.0 | 2698.0 | 20/20 |
| deepseek-replay | wait-all | 161 | 80.4 | 2522.7 | 2828.0 | 0/20 |
| paced | adaptive | 897 | 45.1 | 1217.8 | 1514.4 | 20/20 |
| paced | overlap | 897 | 43.1 | 1215.9 | 1521.1 | 20/20 |
| paced | wait-all | 897 | 356.9 | 1529.5 | 1821.1 | 0/20 |

![E79 p95 by final prompt size for the three SSE policies](figures/adaptive-sse-review.png)

图的横轴是实测最终提示 token。长度档每组 12 个样本，最近秩 p95 取该组最大值。本轮回放 E78 已保存的 DeepSeek 时序。[方法](../design/hybrid-v1.md#云端正文流与本地审查)、[功能验收](../validation/adaptive-sse-review-20261125.json)、[原始数据](../evidence/adaptive-sse-review-20261125.json)及[长度 CSV](data/adaptive-sse-review.csv)。

## E78 · DeepSeek 流式生成与本地审查

真实 DeepSeek Flash 响应现场送入 C draftctl，同时记录到达节奏供配对回放。匀速、突发和真实 DeepSeek 回放三组各 20 对，两路的最终生成 token 在每对中逐项一致。

| 输入源 | 交接 | n | SSE 结束到首 token p95 (ms) | 起点到首 token p95 (ms) | 审查完成 p95 (ms) | 复用 KV 中位数 |
| --- | --- | --- | --- | --- | --- | --- |
| burst | overlap | 20 | 325.7 | 325.8 | 584.6 | 64 |
| burst | wait-all | 20 | 311.4 | 311.5 | 577.4 | 0 |
| deepseek-replay | overlap | 20 | 23.2 | 2464.7 | 2734.5 | 128 |
| deepseek-replay | wait-all | 20 | 83.8 | 2526.2 | 2763.1 | 0 |
| paced | overlap | 20 | 45.4 | 1220.4 | 1509.8 | 832 |
| paced | wait-all | 20 | 362.6 | 1533.9 | 1823.4 | 0 |

![E78 time after the SSE terminal frame to first local token](figures/cloud-draft-review.png)

现场记录只有一次。回放固定完整上游时序，两路使用相同的本地 Metal 模型。突发输出可能没有可重叠的时间窗。[契约与复跑](../design/hybrid-v1.md#云端正文流与本地审查)、[功能验收](../validation/cloud-draft-review-20261125.json)及[原始记录](../evidence/cloud-draft-review-20261125.json)。

C draftctl 在 CPU 和 Metal 上分别运行 E76 的 120 个编辑输入。三种模式统一 64 token 对齐，关闭 Flash Attention。模拟回车计时包含本机请求和响应管道，复用组在计时前计算基稿。

| 后端 | 编辑 | 模式 | n | p95 (ms) | 保留 KV | 改稿作废 | 对齐重算 | 提交后实算 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpu | append | cold | 24 | 546.2 | 0 | 0 | 0 | 335 |
| cpu | append | snapshot | 24 | 35.5 | 320 | 0 | 2 | 15 |
| cpu | append | edits | 24 | 36.3 | 320 | 0 | 2 | 15 |
| cpu | tail-bpe | cold | 24 | 526.7 | 0 | 0 | 0 | 334 |
| cpu | tail-bpe | snapshot | 24 | 33.8 | 320 | 2 | 4 | 14 |
| cpu | tail-bpe | edits | 24 | 33.7 | 320 | 2 | 4 | 14 |
| cpu | middle-delete | cold | 24 | 558.3 | 0 | 0 | 0 | 336 |
| cpu | middle-delete | snapshot | 24 | 337.8 | 128 | 171 | 29 | 208 |
| cpu | middle-delete | edits | 24 | 348.6 | 128 | 171 | 29 | 208 |
| cpu | middle-replace | cold | 24 | 531.2 | 0 | 0 | 0 | 337 |
| cpu | middle-replace | snapshot | 24 | 404.0 | 128 | 169 | 31 | 209 |
| cpu | middle-replace | edits | 24 | 349.3 | 128 | 169 | 31 | 209 |
| cpu | head-replace | cold | 24 | 525.1 | 0 | 0 | 0 | 333 |
| cpu | head-replace | snapshot | 24 | 561.7 | 0 | 319 | 3 | 333 |
| cpu | head-replace | edits | 24 | 520.4 | 0 | 319 | 3 | 333 |
| metal | append | cold | 24 | 133.1 | 0 | 0 | 0 | 335 |
| metal | append | snapshot | 24 | 23.1 | 320 | 0 | 2 | 15 |
| metal | append | edits | 24 | 20.7 | 320 | 0 | 2 | 15 |
| metal | tail-bpe | cold | 24 | 127.2 | 0 | 0 | 0 | 334 |
| metal | tail-bpe | snapshot | 24 | 22.1 | 320 | 2 | 4 | 14 |
| metal | tail-bpe | edits | 24 | 21.4 | 320 | 2 | 4 | 14 |
| metal | middle-delete | cold | 24 | 122.8 | 0 | 0 | 0 | 336 |
| metal | middle-delete | snapshot | 24 | 82.3 | 128 | 171 | 29 | 208 |
| metal | middle-delete | edits | 24 | 80.5 | 128 | 171 | 29 | 208 |
| metal | middle-replace | cold | 24 | 119.6 | 0 | 0 | 0 | 337 |
| metal | middle-replace | snapshot | 24 | 80.4 | 128 | 169 | 31 | 209 |
| metal | middle-replace | edits | 24 | 83.5 | 128 | 169 | 31 | 209 |
| metal | head-replace | cold | 24 | 129.2 | 0 | 0 | 0 | 333 |
| metal | head-replace | snapshot | 24 | 124.1 | 0 | 319 | 3 | 333 |
| metal | head-replace | edits | 24 | 119.8 | 0 | 319 | 3 | 333 |

![E77 native commit-to-first-token on Mac CPU and Metal](figures/native-draft-edits.png)

每个后端的 120 组三路对照均逐项匹配最终提示摘要和生成 token。CPU 与 Metal 的输入摘要相同，其中 8 个输入的 greedy 输出不同。[复跑](../design/draft-prefill-v1.md)、[分阶段预填充验收](../validation/native-draft-prefill-stages-20261125.json)、[原始记录](../evidence/native-draft-edits-20261125.json)及[CSV](data/native-draft-edits.csv)。

## E76 · 本机下标增删改与 KV 复用

此前 macOS 上的 Python 原型使用 Qwen3 0.6B 对比冷提交、复用同一基稿后发全文、复用基稿后发下标增删改。120 个三组的最终提示摘要与全部 greedy token 一致。首 token 计时排除基稿预填充。请求大小按 JSON 行编码，没有网络传输。

| 编辑 | 模式 | n | p95 (ms) | 请求字节 | 保留 KV | 作废 | 对齐重算 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| append | cold | 24 | 599.6 | 1516.0 | 0.0 | 0.0 | 0.0 |
| append | snapshot | 24 | 36.0 | 1516.0 | 320.0 | 0.0 | 2.0 |
| append | edits | 24 | 35.8 | 102.0 | 320.0 | 0.0 | 2.0 |
| tail-bpe | cold | 24 | 555.8 | 1510.0 | 0.0 | 0.0 | 0.0 |
| tail-bpe | snapshot | 24 | 38.5 | 1510.0 | 320.0 | 2.0 | 4.0 |
| tail-bpe | edits | 24 | 34.8 | 86.0 | 320.0 | 2.0 | 4.0 |
| middle-delete | cold | 24 | 555.2 | 1531.0 | 0.0 | 0.0 | 0.0 |
| middle-delete | snapshot | 24 | 351.3 | 1531.0 | 128.0 | 171.0 | 29.0 |
| middle-delete | edits | 24 | 374.2 | 84.0 | 128.0 | 171.0 | 29.0 |
| middle-replace | cold | 24 | 581.5 | 1543.0 | 0.0 | 0.0 | 0.0 |
| middle-replace | snapshot | 24 | 358.4 | 1543.0 | 128.0 | 169.0 | 31.0 |
| middle-replace | edits | 24 | 350.1 | 99.0 | 128.0 | 169.0 | 31.0 |
| head-replace | cold | 24 | 554.8 | 1499.0 | 0.0 | 0.0 | 0.0 |
| head-replace | snapshot | 24 | 542.1 | 1499.0 | 0.0 | 319.0 | 3.0 |
| head-replace | edits | 24 | 598.7 | 86.0 | 0.0 | 319.0 | 3.0 |

![E76 retained and invalidated KV positions](figures/local-draft-edits.png)

同一用例下，全文与下标补丁两种复用方式实际计算的 token 数相同。尾部追加仍可能改变前一个 BPE token。开头修改则失去可复用的完整块。[契约与复跑](../design/draft-prefill-v1.md)、[功能验收](../validation/local-draft-edits-20261125.json)及[原始记录](../evidence/local-draft-edits-20261125.json)。

## E75 · 局域网草稿稳定前缀

沿用 E74 的 48 个提示和 Windows 原生 Qwen3 0.6B，每个三组样本共用同一条局域网 mTLS 连接。冷算、整稿及稳定前缀按相同的 64 token 对齐分块。另保留可变分块导致 greedy token 分歧的失败样本。正式 0／400／800 ms 节奏未触发 650 ms 停顿。

| 改稿位置 | 模式 | n | p50 (ms) | p95 (ms) | 改稿作废 | 对齐重算 | 实际预填充 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| late-edit | cold | 24 | 2006.1 | 2623.3 | 0 | 0 | 8760 |
| late-edit | draft | 24 | 1442.5 | 1818.8 | 24 | 864 | 9648 |
| late-edit | stable | 24 | 1201.7 | 1397.2 | 0 | 0 | 8760 |
| middle-edit | cold | 24 | 2004.4 | 2141.6 | 0 | 0 | 8736 |
| middle-edit | draft | 24 | 2498.5 | 3218.1 | 4056 | 1392 | 14184 |
| middle-edit | stable | 24 | 1338.8 | 1579.4 | 0 | 0 | 8736 |

![E75 p95 time from submit to first token by edit and policy](figures/lan-draft-stable-prefix.png)

本轮 48 个三组对照的提示摘要与生成 token ID 全部一致。提示摘要也均与 E74 一致，分块变化后有 0 个输入的生成与 E74 历史输出不同。表中计数为正式样本 token 总数。[契约](../design/draft-prefill-v1.md)、[功能验收](../validation/lan-draft-stable-prefix-20261125.json)、[原始及配对数据](../evidence/lan-draft-stable-prefix-20261125.json)和[汇总 CSV](data/lan-draft-stable-prefix.csv)。

## E74 · 局域网可编辑草稿预填充

Windows 原生运行 Qwen3 0.6B Q8_0（CPU 4 线程）。每个配对复用同一条局域网 TLS 连接，Windows 发起 TCP，Mac 发草稿和提交。第一批局域网超时，重连后用新编号补足样本。48 个正式配对的提示和生成 token ID 全部一致。

| 改稿位置 | 模式 | n | p50 (ms) | p95 (ms) | 作废 token | 实际预填充 token |
| --- | --- | --- | --- | --- | --- | --- |
| late-edit | cold | 24 | 2110.7 | 2603.0 | 0 | 8760 |
| late-edit | draft | 24 | 1315.1 | 1882.0 | 24 | 8784 |
| middle-edit | cold | 24 | 2081.6 | 2828.6 | 0 | 8736 |
| middle-edit | draft | 24 | 2291.3 | 2890.6 | 4056 | 12792 |

![E74 time from submission to first token](figures/lan-draft-prefill.png)

草稿在 0 和 400 ms 到达发送点，800 ms 提交。回车到首 token 包含排队中的草稿计算。作废量累计正式样本被删掉的旧后缀位置。[契约和复跑](../design/draft-prefill-v1.md)、[功能验收](../validation/lan-draft-prefill-20261125.json)、[原始样本](../evidence/lan-draft-prefill-20261125.json)及[汇总表](data/lan-draft-prefill.csv)。

## E73 · Tailscale 双机换址查账

Mac 到托管 Linux 的 mTLS 读取通过。模拟回执丢失后，控制器从第二个私网端点按原 ID 只读查账，每个操作只执行一次。[功能验收](../validation/linux-worker-tailnet-20261124.json)。

| 模式 | 计时数 | 端到端中位数（秒） | 发现丢回执后中位数（秒） |
| --- | --- | --- | --- |
| fresh-cold | 3 | 4.03 | 2.00 |
| reuse-cold | 3 | 2.45 | 2.08 |
| fresh-warm | 3 | 4.55 | 2.24 |
| reuse-warm | 3 | 2.42 | 2.06 |

![E73 two-host failover samples and medians](figures/linux-worker-failover.png)

复用原连接省去故障前的握手。提前启动备用监听的配对结果有快有慢。此前 7.33 秒那轮没有分段计时。地址切换在控制器进程内模拟。每组 3 个计时样本只报中位数。[复跑和耗时分析](../linux-worker.md#tailscale-双机复跑)、[原始样本](../evidence/linux-worker-failover-latency-20261124.json)及[汇总表](data/linux-worker-failover.csv)。

2026-11-19 模型派发按实际公开清单整批准入。普通及 ASan/UBSan 各 10 个 HTTP CLI 用例、默认和 Native 兼容回归通过。macOS 安全复核重跑 445 项数据策略、561 项隔离检查、12 组数据策略和 15 组 Seatbelt 用例。[派发验收](../validation/public-tool-dispatch-20261119.json)和[原安全审计](../validation/security-boundary-20261119.json)。

Linux 内核后端在 arm64 Linux VM 通过 root、普通用户委派及定向 ASan/UBSan 各 13 项。x86-64 Linux 编译及 macOS 默认回归通过。全 CLI 的 Linux UBSan 报告既有 AgentStore 对齐问题。WSL2、原生 Windows、gVisor 仍处规划阶段。[Linux 验收](../validation/linux-test-sandbox-20261119.json)及[隔离契约](../design/test-sandbox-portability.md)。

统一手册与 12 种部署配置的 13 个工具清单核对。维护协议分别记录更新和核查日期，读取时超过 10 天提醒。[工具手册](../tools-manual.md)及[维护协议](MAINTENANCE.md)。

2026-11-16 功能补充：HTTP可移植名称保留旧调用兼容，Native清单仍为内部ID。普通／SAN各84断言、各12CLI、Native14K及默认回归通过。按需加载仅契约，见[D-NAME](../design/tool-names-v1.md)与[功能验收记录](../validation/tool-names-20261116.json)。不增加性能实验、主记录或图表；历史结果仍绑定实测源码。

发布范围：当前E64–E70在本地，本轮未推送。保留请求模型deepseek-v4-flash-0731，实际端点、凭据、本地配置和私有日志排除；历史推理测量仍绑定原源码。

归档日期：2026-11-13。E70隔离main前启动，分组改善短任务但新C++仍回退，默认保持。E69拆分provider／启动／工具波动，数字地址小优化候选未过端到端门槛，保留默认E68。E68拆分启动／分配／EOF等待，并用新任务验证普通受限命令退出事件复用，保留冷启动与全部负对；E67为纯C yyjson迁移，E66为此前三后端对照。这些轮次均没有调用模型，旧推理／模型成绩仍为历史版本。

已经观测到的收益集中在减少前端重复工作、共享规范前缀，以及把本地工作与输入到达重叠执行。收益依赖场景；尚未证明整体进程内存、自主编程能力或 Windows/CUDA 性能改善。

## E70 — main前：沙箱应用、冷文件与启动链隔离

![Launch stages](figures/launch-stages.png)

旧45.989ms无法事后精确重建。132诊断分别观测相同profile应用、constructor/main及沙箱内direct/shell启动。普通简单命令已经exec到被回收PID；再加exec没有减少进程数的证据。

| profile表示 | 应用墙钟ms | CPU ms |
| --- | ---: | ---: |
| original | 9.860 | 9.288 |
| grouped | 5.242 | 4.712 |

42冷文件控制比较新副本、预核验与ad-hoc重签名，首次main仍约321–323ms，重复约21–24ms；核验／重签名没有消除这段成本。内核评估、VM／缓存、loader与调度仍混合，不能称为纯签名耗时。DYLD统计变量到达payload，但本机没有输出统计；constructor到main约0.03ms只代表末段。

| 轮次／新任务 | 分组−原实现完整ms [最小,最大] | 工具ms | A/A ms |
| --- | ---: | ---: | ---: |
| 1/cpp | +17.234 [-110.692, +194.853] | +14.899 | -6.899 |
| 1/hash | -6.150 [-8.154, -1.758] | -5.278 | -0.422 |
| 1/scan | -4.518 [-6.612, +0.052] | -3.968 | -0.237 |
| 2/cpp | +1.287 [-511.489, +53.139] | +1.220 | +27.651 |
| 2/hash | -5.025 [-8.814, -0.331] | -5.316 | -0.361 |
| 2/scan | -3.277 [-12.620, +10.720] | -4.982 | -0.666 |

198任务通过，54评价对中14个回退全部保留。hash／scan与固定target的C++任务分开，旧E57 C++负结果不改。分组仍只作显式实验构建，默认运行时／权限保持；短runnable计数会落后CPU，不能据此发布纯调度分解或跨阶段叠加收益。

普通／完整SAN各561 C检查、460路径差分及普通／SAN分组和修复诊断启动器各15组OS测试通过。初版启动器误接OFF负对照、C++采集收尾日志竞态均保留，修复后新目录重跑。没有模型／Native／Windows实测。

[Contract](../design/test-sandbox-v1.md) · [E70 evidence](../evidence/launch-stages-20261113.json) · [tasks](data/launch-stages-tasks.csv) · [pairs](data/launch-stages-pairs.csv) · [stages](data/launch-stages-stages.csv) · [cold](data/launch-stages-cold.csv).

原始参考（不是本机内核实测分项）：[Apple dyld观测](https://developer.apple.com/library/archive/documentation/DeveloperTools/Conceptual/DynamicLibraries/100-Articles/LoggingDynamicLoaderEvents.html)、[XNU task计数](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c)、[XNU exec／安全路径](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_exec.c)。

## E69 — 剩余回退：provider、启动与工具隔离

![CLI latency controls](figures/cli-latency.png)

旧+40.914ms：provider +17.379、工具 +12.468、父Popen +5.865、其余 +5.202ms。缺失的HTTP／main边界不能事后重建。

144正式诊断拆地址解析／socket／收发、CLI生命周期和子进程正文／EOF；另存72初测与8smoke。JSON分配不变。线程／独立进程fixture及无子进程读取控制避免把provider波动全归到工具策略；时钟域与相交跨度不混加。

| 轮次／任务 | 新−旧event完整ms（最小,最大） | provider ms | A/A完整ms（最小,最大） |
| --- | ---: | ---: | ---: |
| 1/hash_new | +0.824 (-2.712, +3.777) | -0.251 | +0.148 (-1.618, +1.313) |
| 1/scan_new | +1.213 (-0.868, +9.699) | -0.115 | +0.869 (-4.150, +14.370) |
| 2/hash_new | -1.956 (-3.216, +0.477) | -0.385 | -1.610 (-2.336, +2.433) |
| 2/scan_new | -0.302 (-4.615, +5.122) | -0.336 | -0.619 (-5.092, +0.563) |

176新任务全部通过。候选回退20/36；相同二进制A/A回退15/36。全部配对、冷启动／预热行和失败保留。数字127/8直接连接省去名称解析，localhost回落、解析后地址复核及原权限保持；亚毫秒成本减少不代表旧40.914ms尾延迟已清除。

候选未进入默认：完整任务逐对中位+0.2395ms（20/36回退），尽管provider中位−0.2635ms（34/36更快）。默认HTTP已逐字节恢复E68；仅显式--numeric重建实验候选。另存36同负载观察器对照，观测开销与波动不扣成免费收益。

普通／完整SAN各通过50案例JSON、181断言和40真实CLI安全案例；新增数字／localhost逐字节协议及非回环拒绝，最终默认完整回归通过。仅合成回环，无真实云／本地模型、Native推理或Windows实测。

[Contract](../design/json-backends-v1.md) · [E69 evidence](../evidence/cli-latency-20261113.json) · [fresh](data/cli-latency-fresh.csv) · [candidate pairs](data/cli-latency-candidate-pairs.csv) · [A/A](data/cli-latency-aa-pairs.csv) · [stages](data/cli-latency-stages.csv).

## E68 — 101ms归因：启动、分配与EOF回收等待

旧E67第1轮segment/block7多101.195ms：工具+76.633ms（test.run +77.727、文件−1.094），provider +12.162，残差+12.400ms。segment包含工具，不重复相加。旧记录缺少分配／启动／EOF边界，无法完整还原该次系统事件。

![JSON latency attribution](figures/json-latency.png)

90次同负载诊断比较普通secure yyjson与插桩heap/poll、pool/poll、heap/event、pool/event；另45次复用预热payload inode。命令／输出／规范请求相同，权限不变、无模型。生命周期MONOTONIC与父进程对齐，子见证／TestRunTrace为MONOTONIC_RAW，两时钟不跨域相减。

| 复用tiny／7评价块 | EOF等待ms：中位[最小,最大] | spawn调用中位ms | 启动到main中位ms | body中位us |
| --- | --- | --- | --- | --- |
| heap_event | 1.129 [0.000–1.130] | 0.257 | 19.301 | 1.500 |
| heap_poll | 11.004 [10.090–11.013] | 0.401 | 21.445 | 1.834 |
| pool_event | 1.129 [0.000–1.131] | 0.289 | 18.408 | 1.583 |
| pool_poll | 11.006 [0.000–11.014] | 0.334 | 24.840 | 1.917 |

heap与pool均显示约11ms EOF轮询，复用已有退出事件／有界1ms竞态路径降至0–1.1ms。本轮只采纳普通非tail回收改变；仍由真正waitpid确认退出，失败回退原poll，超时／杀组／清理／输出／只执行一次保持。默认JSON仍为heap，不引入1MiB池。

| 诊断payload | 每块首策略？ | 启动到main ms：中位[最小,最大] | body中位us | n |
| --- | --- | --- | --- | --- |
| copied_per_block | True | 307.450 [299.857–330.111] | 3.208 | 6 |
| copied_per_block | False | 24.115 [17.723–31.138] | 1.667 | 22 |
| reused_payload | True | 21.513 [18.008–27.362] | 1.917 | 6 |
| reused_payload | False | 20.211 [15.594–30.344] | 1.645 | 22 |

新复制程序可在main前耗约300ms，body仅微秒，且集中在首策略。冷样本全保留，复用inode把该混杂从新暖文件对照分开；启动间隙内loader／签名／缓存／IPC／调度未再逐一归因。它是新诊断任务发现，不能倒推解释原printf的101ms。

| 无工具同框架重放／us | 普通控制 | 关闭分配跟踪heap | 关闭分配跟踪pool |
| --- | --- | --- | --- |
| one_call | 0.245 | 1.605 | 1.460 |
| eight_calls | 1.030 | 5.790 | 5.365 |
| metadata48k | 5.545 | 6.870 | 6.410 |

528 micro块保留带分配计数和quiet控制，2预热／9评价均值×200次。逐分配时钟／映射解释了首轮heap/pool差的很大部分；quiet两侧仍保留document／release时钟，本组差为亚微秒，不支持分配是101ms主因。量化为0不代表无成本，pool的libc计数不含arena存储，1MiB调用栈框架仍是实验成本。

| 新未插桩任务 | event−poll完整ms：中位[最小,最大] | test.run逐对中位ms | 回退 |
| --- | --- | --- | --- |
| run1 /hash | -9.780 [-34.271–-0.603] | -9.685 | 0/9 |
| run1 /scan | -6.282 [-43.025–40.914] | -8.705 | 4/9 |
| run2 /hash | -0.148 [-12.941–7.531] | -7.557 | 4/9 |
| run2 /scan | -7.315 [-15.974–22.495] | -8.968 | 1/9 |

88任务全通过：新511条记录文件hash／行扫描，两轮各2预热＋9评价对。每次CLI／私有沙箱新建，同轮任务复用可执行文件／输入inode及路径，所以测暖应用文件，不是冷启动。精确结果、原文件字节、PREFIX/SUFFIX和请求正文一致；36评价对27快／9回退，最差+40.914ms保留。减少一段等待不等于消除启动／工具／provider长尾。

默认／完整SAN的JSON50/50、181断言、各40CLI安全案例通过；完整默认回归及新增默认非tail EOF早于退出／exit7／只执行一次／小容量／超时／30退出循环也通过SAN。Native／Windows／模型未复测。初始malloc宏编译、诊断链接选错对象、冷smoke及所有负对保留。

simdjson保留为E66可选实验。两库都能一次解析后处理多个字段：yyjson的DOM可联合遍历，On-Demand按迭代器消费值；合并业务检查由适配器决定，不保证一次物理扫描。On-Demand默认不完整校验未消费值，cxf仍须检查未知字段，完整准入后才发布。见[yyjson API](https://github.com/ibireme/yyjson/blob/0.13.0/doc/API.md)和[simdjson说明](https://github.com/simdjson/simdjson/blob/v5.1.1/doc/basics.md)。

[契约](../design/json-backends-v1.md) · [回收生命周期](../design/test-sandbox-v1.md) · [E68证据](../evidence/json-latency-20261113.json) · [新任务](data/json-latency-fresh.csv) · [全部配对](data/json-latency-pairs.csv) · [诊断](data/json-latency-diagnostics.csv) · [阶段字段](data/json-latency-stages.csv) · [micro](data/json-latency-micro.csv)。旧68证据／46组图原字节不改，不跨阶段叠加收益，本轮未推送。

## E67 — 默认纯C yyjson：完整校验与实测成本

默认HTTP动作解析已接入固定MIT yyjson0.13.0，纯C编译，不引入simdjson／C++运行时。整份JSON／UTF-8／转义／尾随数据／深度包含未选字段；所有调用和嵌套参数及总容量均成功后才修改／发布输出。临时根／参数DOM在返回前释放，无静态池、无宽松回退，文件／网络／外发与权限边界保持。

普通及完整ASan/UBSan：默认50/50，对照旧版27/50；4输入所有较短前缀均被默认拒绝，失败缓冲不变、同进程恢复通过。各181断言含单调用4与8调用18个OOM分配点。各40真实CLI安全案例：11非法响应→下一正常任务REPL恢复、13段、4编辑、12数据策略；完整make test通过，3种传输模式均拒绝容量填满／truncated，即使已有完整JSON。

![Default yyjson](figures/yyjson-default.png)

| 同一响应 | 旧纯C墙钟中位us | 默认yyjson墙钟中位us | 逐对差us [最小,最大] | 新版更慢 |
| --- | --- | --- | --- | --- |
| eight_calls | 4.905 | 1.175 | -3.675 [-7.340,-0.160] | 0/15 |
| escaped_call | 0.420 | 0.310 | -0.105 [-0.175,+0.180] | 1/15 |
| metadata48k | 23.465 | 5.735 | -17.630 [-19.690,-16.850] | 0/15 |
| metadata8k | 4.160 | 1.715 | -2.470 [-3.530,-2.090] | 0/15 |
| one_call | 0.255 | 0.260 | +0.005 [-0.015,+0.060] | 9/15 |
| segment_three | 0.965 | 0.500 | -0.460 [-0.635,-0.060] | 0/15 |
| text_ascii | 0.105 | 0.135 | +0.030 [+0.000,+0.045] | 14/15 |
| text_utf8 | 3.310 | 0.705 | -2.595 [-2.700,-2.400] | 0/15 |

272行＝8形状×2后端×17block×200次；2预热、15评价块均值，轮换顺序，O2且不插分配计数。新完整校验与旧宽松基线语义不同；小输入回退和亚微秒框架／时钟限制保留，不作普适或跨形状累加提速。

| 默认分配／形状 | 请求的临时峰值B | 返回后live B |
| --- | --- | --- |
| text_ascii | 444 | 0 |
| text_utf8 | 12655 | 0 |
| one_call | 931 | 0 |
| escaped_call | 1326 | 0 |
| eight_calls | 4934 | 0 |
| segment_three | 2602 | 0 |
| metadata8k | 31025 | 0 |
| metadata48k | 176977 | 0 |

旧解析器没有解析堆；新8调用峰值4,934B是为原子提交暂留参数DOM视图，不是永久上下文副本。48KB metadata峰值176,977B为临时分配；诊断独立构建，调用后堆采样会漏掉瞬时DOM。整进程RSS包含核心、程序、fixture、输出栈和初次校验，不是模型／KV分配，也不称零复制。

| 实际CLI RSS（独立任务） | 旧版中位B | 新版中位B |
| --- | --- | --- |
| read | 2146304 | 2211840 |
| segment | 2310144 | 2424832 |
| read48k | 2179072 | 2375680 |

18次独立system-time RSS任务（每后端／任务3次），不进入端到端计时。去调试信息程序264,856→455,336B（+190,480B），均只链接系统C运行时；文件、VM text段和RSS分开。默认make仅纳入精确yyjson源码／头／MIT许可／UPSTREAM元数据，无联网或C++构建依赖。

| 轮次／真实任务 | 完整CLI逐对差ms：中位[最小,最大] | 新版更慢 |
| --- | --- | --- |
| 1 /read | -2.720 [-21.733,+28.134] | 4/9 |
| 1 /read48k | -0.485 [-23.710,+6.806] | 3/9 |
| 1 /segment | +2.948 [-43.365,+101.195] | 5/9 |
| 2 /read | +1.386 [-4.881,+6.307] | 6/9 |
| 2 /read48k | -0.205 [-4.129,+5.725] | 4/9 |
| 2 /segment | -1.172 [-15.257,+20.501] | 3/9 |

132实际任务全通过：两整轮3读取、append/test.run/append，以及带48KB未选中文metadata的3读取。每对同workspace inode／版本、请求正文逐字节相同，每格2预热＋9评价对；启动至退出排除桩准备／关停。API／provider／工具跨度相交，回环不能冒充云模型等待。保留+101.195ms段回退及所有负对，未证明稳定因果端到端收益。

[契约与复现](../design/json-backends-v1.md) · [E67证据](../evidence/yyjson-default-20261113.json) · [全部计时](data/yyjson-default-timing.csv) · [配对](data/yyjson-default-pairs.csv) · [正确性](data/yyjson-default-correctness.csv) · [分配](data/yyjson-default-diagnostics.csv) · [内存](data/yyjson-default-memory.csv) · [CLI](data/yyjson-default-cli.csv) · [CLI RSS](data/yyjson-default-cli-memory.csv)。旧67证据／45图不改。Native构建入口已补C依赖，但未跑模型／Native／Windows/MSVC/WSL或SSE验收。原始文本数据API校验外层JSON／消息完整性，不准入／执行内层工具；辅助文本仍拒绝控制通道。

## E66 — JSON后端：正确性与实际开销

E67默认迁移之前的历史对照；下述“默认未替换”及建议均为E66阶段状态，上方E67另测真正纯C默认构建。

对照冻结的原C解析器、经C ABI的simdjson5.1.1 On-Demand与yyjson0.13.0。协议投影、动作生成和计量用C，无Go运行时、未复制HPC／AGPL源码。仅实验二进制可选，默认解析器未替换；没有调用本地或云模型。

独立严格oracle：普通与完整ASan/UBSan均为原C27/50、两个候选各50/50。原C接受22个非法响应、拒绝1个合法转义键等价输入；4种全切片输入各接受4个截断前缀。候选完整校验后才发布动作，保持输入不变、同owner错误后可恢复、小输出容量不发布部分结果；有限案例不能证明任意JSON等价。

原串行段／编辑／数据策略套件均通过（含新增协议项，普通99案例、SAN63案例）。其中另列的原C协议门禁各有2个失败：choices前或后的metadata非法仍触发授权目录内追加；候选均执行前拒绝。没有扩大权限或OS沙箱，默认解析器的既有完整性缺口仍待迁移修复。

![JSON backends](figures/json-backends.png)

| tight输入／墙钟us | 原C复用 | simdjson复用 | yyjson复用 | simdjson新建 | yyjson新建 |
| --- | --- | --- | --- | --- | --- |
| text_ascii | 0.105 | 0.120 | 0.140 | 0.370 | 0.165 |
| text_utf8 | 3.605 | 0.905 | 0.705 | 1.130 | 0.735 |
| one_call | 0.265 | 0.265 | 0.295 | 0.695 | 0.335 |
| escaped_call | 0.405 | 0.360 | 0.350 | 0.785 | 0.375 |
| eight_calls | 4.630 | 1.315 | 1.320 | 1.725 | 1.350 |
| segment_three | 0.945 | 0.900 | 0.535 | 1.370 | 0.570 |
| metadata8k | 4.220 | 1.230 | 1.815 | 1.765 | 1.765 |
| metadata48k | 25.080 | 10.445 | 6.060 | 9.810 | 5.750 |

1056主block：8形状×3后端×2布局×2生命周期×11block，每块200次；2预热、9评价块均值，后端轮换。原C无状态，cold不人为分配owner。另2112初测行保留首轮owner混杂和启动时短正确性子进程重叠的一轮，均不进主汇总。亚微秒差异接近框架／时钟限制，不跨异质形状汇总提速。

| tight／8调用 | 参数解析 | 解除借用解析 | C实体化B | padding复制B | 原解码写B | 原memmove B |
| --- | --- | --- | --- | --- | --- | --- |
| legacy | 16 | 0 | 0 | 0 | 608 | 136 |
| simdjson | 8 | 9 | 272 | 1042 | 0 | 0 |
| yyjson | 8 | 0 | 272 | 0 | 0 | 0 |

参数解码16→8，但simdjson增加9次微小空文档解析以解除借用指针。计数为源码操作，不是总解析遍数或物理内存流量；库内复制未知。实际CLI缺少可读capacity契约，simdjson必须复制tight输入；padded只消除根复制，嵌套参数仍复制，不宣称全链路零复制。

| 48KB中文metadata／tight | 可追踪请求峰值B | 调用后进程堆增量B | 进程最大RSS B |
| --- | --- | --- | --- |
| legacy | 152 | 160 | 1,687,552 |
| simdjson | 48481 | 347,200 | 1,933,312 |
| yyjson | 177129 | 160 | 1,818,624 |

可追踪峰值含152B实验owner，原C本身没有解析器堆。simdjson的C++内部内存不进可追踪计数，但会反映在进程堆快照；yyjson在调用内释放DOM，调用后采样漏掉其瞬时分配。RSS包含程序／框架／fixture／oracle及首轮正确性检查，三类指标不能混用。

三个实验CLI及微基准均共同链接两库／C++运行时，以隔离解析路径；其RSS不是生产纯C程序体积。本对照未度量默认构建引入C++依赖的包体／启动成本，不能推断依赖开销为零。

| 轮次／真实任务 | 候选 | 完整CLI逐对差ms：中位[最小,最大] | 更慢 |
| --- | --- | --- | --- |
| 1 /read | simdjson | +3.340 [-7.771,+149.531] | 3/5 |
| 1 /read | yyjson | +1.045 [-15.183,+5.432] | 3/5 |
| 1 /segment | simdjson | -7.394 [-11.486,+15.552] | 1/5 |
| 1 /segment | yyjson | +0.217 [-7.938,+6.954] | 3/5 |
| 2 /read | simdjson | +2.804 [-0.072,+6.478] | 4/5 |
| 2 /read | yyjson | +1.091 [-3.201,+19.803] | 4/5 |
| 2 /segment | simdjson | -10.736 [-35.624,+5.620] | 1/5 |
| 2 /segment | yyjson | -13.122 [-23.408,-3.097] | 0/5 |

两整轮共84真实CLI任务：3次读取，或append/test.run/append。每block各后端请求正文逐字节相同；计启动至退出，排除fixture准备／关停。provider与工具跨度单列且相交，84任务均通过。毫秒级启动／工具／调度波动掩盖微秒级解析差异，保留+149.531ms长尾及所有回退；未证明稳定因果端到端收益。

建议先用纯C yyjson做协议安全收口候选，simdjson保留大响应／复用场景可选路线。尚未迁移默认后端、实现流式SSE解析或验收Windows/MSVC/WSL。[契约与复现](../design/json-backends-v1.md) · [E66证据](../evidence/json-backends-20261113.json) · [全部计时](data/json-timing.csv) · [配对](data/json-pairs.csv) · [正确性](data/json-correctness.csv) · [复制](data/json-diagnostics.csv) · [内存](data/json-memory.csv) · [CLI](data/json-cli.csv)。旧66证据与44组图原字节不改，历史推理／模型成绩不变。

## E58 — 只读自预测：功能准备与异机交接

实验宿主已复用同KV池的实际前缀分叉，用同模型生成有界工具探针，只提前执行fs.read；正式调用、任务epoch和当前权限／文件版本均一致才采纳，否则丢弃并正常读取。所有引擎调用仍由一个owner串行驱动，probe会暂停主解码；默认agentctl未接入。

24项无模型状态／安全测试、8项Native验收（6项KV／模板及2项注入流程）及原14,357-token Native回归通过ASan/UBSan。开发期JSON流编译、thinking尾部假设与外层沙箱Metal／回环失败单独保留。没有新增性能记录或图表；更大模型命中率、完整任务收益与WSL2/CUDA留待目标机器验收。旧58份证据和41组图不改。

[契约](../design/self-speculation-v1.md)、[异机交接](../self-speculation-handoff.md)和[功能证据](../evidence/self-speculation-20261102.json)。准备好的runner保留全部预热、失败、输出不一致和回退配对，明确命中率分母，并分别展示probe成本、全部任务与完整且输出一致任务的耗时。0.6B兼容验收不代表自预测质量。

## E65 — 有界串行段、可信回执与局部修订

显式--segments开启task.segment：1–8步串行、保留确认成功前缀、失败后依赖后缀notrun，只允许从committed位置修订。C运行时私有账本固定4,144B，仅元数据、不另存结果正文；unknown停止。默认独立批次与文件／网络权限不变。

138项断言通过普通／ASan/UBSan；两种构建各13项真实CLI验收，覆盖效果后回执丢失、重复修订、测试非零、敏感数据、未授权能力与直接工具绕过。3项计时归属检查和默认回归通过；未调用本地模型。

![Serial segment controls](figures/serial-segment.png)

| 同负载本地工作 | 步数 | 评价配对 | 额外墙钟us/段：中位[最小,最大] | on更慢 |
| --- | --- | --- | --- | --- |
| memory | 1 | 15 | 0.450 [0.430, 0.470] | 15 |
| memory | 3 | 15 | 0.910 [0.870, 0.990] | 15 |
| memory | 8 | 15 | 2.060 [2.010, 2.190] | 15 |
| read32 | 1 | 15 | 1.230 [-1.960, 13.840] | 13 |
| read32 | 3 | 15 | 0.560 [-41.920, 24.530] | 8 |
| read32 | 8 | 15 | 4.900 [-34.410, 48.010] | 11 |
| read4096 | 1 | 15 | 5.280 [1.350, 16.010] | 15 |
| read4096 | 3 | 15 | 10.160 [-3.390, 22.180] | 14 |
| read4096 | 8 | 15 | 24.390 [-14.880, 63.260] | 12 |

153条O2 block：每格2预热＋15评价配对，每block100次，顺序交替；包含新任务账本重置、解析、结果hash与有界回执。基线为相同callback直接循环。固定结构／栈容量不等于RSS；此表不含SAN／模型／网络时间。

| 真实云任务 | 重复 | off/on严格验收 | off/on API轮数 | 整任务on-off ms | API等待on-off ms |
| --- | --- | --- | --- | --- | --- |
| ready | 0 | 0/1 | 8/4 | -8340.943 | -7951.950 |
| repair | 0 | 0/1 | 10/8 | -3343.199 | -3351.112 |
| lost | 0 | 0/1 | 12/8 | -7672.653 | -7701.405 |
| ready | 1 | 0/1 | 9/4 | -10551.169 | -10545.042 |
| repair | 1 | 0/1 | 10/8 | -2459.200 | -2488.498 |
| lost | 1 | 0/1 | 10/6 | -5560.470 | -5577.491 |

deepseek-v4-flash-0731共12任务／97上游API轮：严格on6/6、off0/6。5次off标签／数值分项基本正确但缺规定末尾LF；另一次丢回执off追加派发9次、没运行测试并到上游调用上限。修复on均实际exit1→0，两次直接工具绕过尝试被拒；on各任务PREFIX/SUFFIX仅各派发一次。结构化参数、提示、轮数和成功结果均不同，不能把有限样本写成通用通过率或因果提速。

按段内实际派发归属后，云任务累计协调0.023–1.103ms，含trace格式化／调度。初采集误扣段外诊断读取而出现负残差，原字段与原trace重放修正值并存。API／provider／relay／段／工具跨度相交，不相加。丢交付用测试编译开关注入，不是进程崩溃恢复。

[契约](../design/action-granularity-v1.md) · [E65证据](../evidence/serial-segment-20261102.json) · [全部开销block](data/segment-overhead.csv) · [任务](data/segment-tasks.csv) · [97轮API](data/segment-rounds.csv) · [全部配对](data/segment-pairs.csv)。未交付持久重启、unknown核对、任意脚本行号恢复或Windows／Native验收。旧65证据和43组图不改，推理成绩仍为历史版本。

## E64 — 动作粒度与失败后续做能力审计

历史E64运行时（E65之前）与3d5822e一致。一轮可派发1–8条准入动作，默认单工具是提示策略；结果／错误回到原任务。尚无运行时N_max、带失败短路的依赖串行段链、notrun回执、REWIND、持久前缀账本或脚本内部自动恢复。

| 脚本决策的实际CLI机制 | 预期观察 | 验收 |
| --- | --- | --- |
| batch_fail_suffix | PREFIX=1, SUFFIX=1, failure_seq2=True | PASS |
| invalid_batch | PREFIX=0, SUFFIX=0, failure_seq2=False | PASS |
| over_limit | PREFIX=0, SUFFIX=0, failure_seq2=False | PASS |
| suffix_repair | PREFIX=1, SUFFIX=1, failure_seq2=True | PASS |
| opaque | PREFIX=2, SUFFIX=1, failure_seq2=False | PASS |
| checkpoint | PREFIX=1, SUFFIX=1, failure_seq2=False | PASS |

普通和ASan/UBSan各6组机制探测通过。中间动作失败不阻止同批后缀；未知能力或9动作在副作用前整批拒绝。脚本决策可只修剩余项；不透明脚本重跑使PREFIX出现两次，显式checkpoint才保持一次。这是机制证据，不是模型能力通过率。

| 真实模型任务 | 重复 | API次数 | 实际返回批大小 | 测试exit | 严格整任务 | 分项诊断 |
| --- | --- | --- | --- | --- | --- | --- |
| single_files | 0 | 4 | [1, 1, 1] | [] | FAIL | text correct; final LF missing |
| batch_files | 0 | 2 | [3] | [] | FAIL | text correct; final LF missing |
| c_repair | 0 | 7 | [1, 1, 1, 1, 1, 1] | [1, 0] | FAIL | independent math PASS; LF/prefix-byte contract FAIL |
| script_repair | 0 | 8 | [1, 2, 1, 1, 1, 1] | [7, 0] | FAIL | PREFIX repeated |
| single_files | 1 | 4 | [1, 1, 1] | [] | FAIL | text correct; final LF missing |
| batch_files | 1 | 2 | [3] | [] | FAIL | text correct; final LF missing |
| c_repair | 1 | 7 | [1, 1, 1, 1, 1, 1] | [1, 0] | FAIL | independent math PASS; LF/prefix-byte contract FAIL |
| script_repair | 1 | 12 | [1, 2, 1, 1, 1, 1, 1, 1, 1, 1] | [7, 0, 0] | FAIL | PREFIX repeated; audit overwrite requested |

请求模型deepseek-v4-flash-0731共8真实任务／46轮API。冻结的严格整任务验收为0/8，不放宽成功条件。独立批实际一次3调用、2轮API，单工具为4轮；这是小样本提示／策略观察，不是因果速度跑分。四个文件任务标签正确但漏末尾LF；两次C修复均先复现失败、再通过独立替代算例，各只请求追加一次PREFIX，但日志同样漏了规定换行。

两次脚本修复均先重做成功前缀；一次随后请求覆盖audit.log。最终PREFIX／SUFFIX计数看似修好，但模型边界观测保留了先前重复，最终PASS或最终字节不能证明局部恢复。另补1次原始响应诊断，客户端解析前fs.append参数就无末尾LF；明确带LF的CLI控制保持LF。不能归因于UTF-8吞换行。

初采集器误用已逐条展开的历史消息统计返回批大小；公开值改按私有trace中的原始CALL块重放，原误读值另列保留，未来采集器已修正。首次外层回环拒绝和夹具工具挂载误读均保留。没有新增运行时／Native性能主记录或图；此前64证据和43组图原字节不变。

[现行契约与下一步边界](../design/action-granularity-v1.md) · [全部任务](data/action-granularity-tasks.csv) · [机制案例](data/action-granularity-mechanisms.csv) · [46轮API](data/action-granularity-rounds.csv)。Pi只查阅[官方loop](https://github.com/earendil-works/pi/blob/main/packages/agent/src/agent-loop.ts)与[bash实现](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/src/core/tools/bash.ts)，未安装对照。8合成任务／每格2次不是通用编程准确率、尾延迟、Windows或任意脚本安全证据。key、端点、配置和原始请求／日志不公开。

研究参考：[13组原始来源与恢复踩坑](../research/action-recovery-20261102.md)。仅阅读／设计分析，不新增实现、模型调用或性能实验。

## E62/E63 — 云请求UTF-8、逐轮usage与等待分层

默认只读system已删除整文件写入提醒，仅create／write保留；可信测试relay改为紧凑UTF-8 JSON，C原本就发送UTF-8。请求模型为deepseek-v4-flash-0731；20个真实只读CLI任务、50轮API全部通过，工具顺序符合要求且文件未改。48个合法权限组合、16个既有互斥拒绝组合、16条mock转发／失败路径及真实工具计时通过普通和ASan/UBSan；完整默认回归通过。

| 逐对任务（改后−改前） | 完整任务额外ms [最小,最大] | API等待额外ms [最小,最大] | 改后更慢 | 每任务上游字节 改前→后 |
| --- | --- | --- | --- | --- |
| direct | 12.707 [-126.151,65.581] | 15.254 [-126.597,63.927] | 2/4 | 5533 → 4167 |
| listed | 46.684 [-12592.580,750.230] | 38.488 [-12593.063,758.810] | 2/4 | 8663 → 6530 |

![Cloud request measurements](figures/cloud-request.png)

每任务1预热对＋4评价对、逐block倒序。匹配轮次的输入均减少18token，来自限定范围的提示清理；仅换编码的回放解析对象相同，不构成token节省证据。8个评价配对全部保留，4个改后更慢，没有稳定端到端加速。listed改前block1有8.531s和7.709s上游等待，两轮本地relay均不到1ms；网络与服务端排队／计算仍无法拆分。即使temperature=0，生成文本与输出token仍变化。

| 评价负载 | 每任务API等待中位ms | C工具执行／外层策略中位ms | 每任务relay本地中位ms | C协议／回环残差中位ms | 输入／输出token总和 | 返回cached／prompt |
| --- | --- | --- | --- | --- | --- | --- |
| direct/before | 3555.803 | 0.100 / 0.014 | 0.566 | 1.549 | 5792 / 629 | 3584 / 5792 (61.9%) |
| direct/after | 3508.650 | 0.101 / 0.015 | 0.833 | 1.888 | 5648 / 541 | 2048 / 5648 (36.3%) |
| listed/before | 5369.011 | 0.469 / 0.020 | 1.041 | 2.525 | 8964 / 882 | 1536 / 8964 (17.1%) |
| listed/after | 5390.058 | 0.399 / 0.018 | 0.798 | 2.146 | 8748 / 880 | 1792 / 8748 (20.5%) |

50轮都返回输入／输出／总token和prompt_tokens_details.cached_tokens，未见usage矛盾。专用prompt_cache_hit_tokens和prompt_cache_miss_tokens在50轮中均缺失，保留null。返回缓存比例随任务／模式变化，没有提高命中率的结论；runner不能清理远端缓存或保证冷启动，网关别名不证明后端权重或缓存实现。

| 提示 | 序列化 | 首轮JSON正文字节 | 序列化每次us中位 [最小,最大] |
| --- | --- | --- | --- |
| before | ascii_spaced | 2513 | 7.066 [7.001,7.297] |
| before | ascii_compact | 2431 | 7.604 [7.487,7.675] |
| before | utf8_compact | 1921 | 8.388 [8.245,8.607] |
| after | ascii_spaced | 2357 | 7.156 [7.047,7.415] |
| after | ascii_compact | 2275 | 7.131 [7.084,7.850] |
| after | utf8_compact | 1840 | 8.325 [8.284,8.426] |

E63拆出60条序列化block（每条1000次、每格首条预热）。首轮2513→1840B：去空白82B、旧提示取消Unicode转义510B、UTF-8下提示变化81B。此本机回放UTF-8的序列化墙钟略增，保留负结果，不作API延迟结论。字节不含头／TCP／TLS；provider覆盖relay／API，不能相加，差值只是协议／本机搬运残差。工具exec含内部文件策略，外层检查另列；任务计时不含relay关闭。非流式响应头时间不是TTFT，所选上游HTTP无TLS承诺。

[契约与复现](../design/hybrid-v1.md#e62-cloud-reproduction) · [全部轮次](data/cloud-rounds.csv) · [任务](data/cloud-tasks.csv) · [工具事件](data/cloud-tools.csv) · [正负配对](data/cloud-pairs.csv) · [序列化block](data/cloud-serialization.csv)。旧62证据和42组图不改；未复测Native推理或Windows性能。key、端点、配置与私有trace不公开。

## E59–E61 — 版本化多行编辑、真实云端任务与安全成本

fs.read现在返回实际fd元数据的版本；仅WRITE部署公开fs.edit，在最多64KiB的已有文本文件中替换一个唯一精确多行块。过期／忙／变化返回冲突，不自动覆盖或重试。建议锁协调本工具并发；对不遵守锁的外部程序，最终stat／rename仍有竞态。提交前失败保留原文件，目录权限稳定时清理私有临时文件。

34项状态／安全／失败测试通过ASan/UBSan，4组实际CLI、完整默认回归、14,357-token Native及8项分叉／模板兼容通过。故障钩子只进入测试构建，生产无运行时开关；首次CLI桩封装错误保留。没有放宽文件／根／内容／网络权限。

| 每操作额外us | 1KiB | 16KiB | 64KiB |
| --- | --- | --- | --- |
| read | -1.484 [-12.672,5.672] | -1.453 [-4.469,4.109] | -2.031 [-3.688,4.375] |
| single | 77.750 [56.875,643.000] | 1335.375 [1249.625,1391.375] | 5697.750 [5484.375,6095.625] |
| multi | 120.000 [102.625,579.250] | 1454.000 [1399.000,1489.625] | 5754.625 [5575.500,6132.125] |
| workflow | 88.125 [-106.000,983.375] | 1337.375 [1250.875,1411.750] | 5611.500 [5424.125,7664.875] |
| same | 31.000 [25.750,63.875] | 711.375 [669.125,751.500] | 2872.750 [2798.000,2994.000] |

![Versioned editing costs](figures/versioned-edit.png)

额外值为正表示变慢。363条独占无SAN的block记录，2预热＋9评价、轮换顺序；每条是8次操作均值（读取64次）。旧basic代码来自公开ad5ac5a，策略和filesystem基线源码相同。handler计时不含重置／输入准备／字节oracle；workflow包含真实读取和patch组装。大文件整写控制调用C handler，超过CLI的1KiB参数上限，不能当成可用的大文件Agent写入。所有正负对保留；9个block的范围不是置信区间或p95／p99。

较大开销与完整正文准入工作一致。E61另存153条独立诊断：64KiB单次扫描在登记0／1／16个合成秘密时中位2.910／3.154／7.306ms；fstat＋版本格式化0.426–0.457us，锁＋解锁0.461–0.488us。同内容返回扫描一次，成功编辑扫描原文及完整结果。这些独立中位不能相加当成精确任务归因。读取正负混合，不宣称提速；本夹具版本元数据增加79–83回执字节，不是模型token或RSS实测。

| 真实云端任务 | 结果 | API次数 | 实际工具 |
| --- | --- | --- | --- |
| normal | PASS | 5 | fs.read → fs.edit → test.run → fs.read |
| concurrent | PASS | 7 | fs.read → fs.edit → fs.read → fs.edit → test.run → fs.read |
| readonly | PASS | 3 | fs.list → fs.read |

E60使用用户明确选择的deepseek-v4-flash-0731模型配置，经回环测试转发器、关闭thinking。3个真实Agent合成任务均通过最终源码逐字节核对：指定多行修改、冲突后重读再改且保留外部注释、只读拒绝。模型决策真实，仅外部写者由夹具注入；请求网关别名不证明远端权重／硬件。3例不是通用编程准确率；11.159／13.207／5.601s包含云端／网络／转发，排除在工具开销之外。用户选定上游为HTTP，无TLS承诺；不公开端点、凭据、私有配置或原始trace。

[契约](../design/versioned-edit-v1.md)、[E59](../evidence/versioned-edit-overhead-20261102.json)、[E60](../evidence/versioned-edit-cloud-20261102.json)、[E61](../evidence/versioned-edit-cost-probe-20261102.json)、[全部handler样本](data/versioned-edit-samples.csv)、[配对成本](data/versioned-edit-paired.csv)、[独立探针](data/versioned-edit-probes.csv)、[模型结果](data/versioned-edit-model-tasks.csv)。旧59份证据和41组图原字节保持；历史推理数据仍绑定原测量源码。

## E56/E57 — 固定target的C++头文件、缓存与宿主协调

E55的等价性检查不完整：相同编译器／SDK与程序结果下，绑定off默认macOS26.0，绑定on却为10.4。旧59ms残差保留为带target混杂的历史读数；交叉使用预处理文件时可用性报错暴露了此问题。新试验全部显式使用-mmacosx-version-min=26.0，并核对driver triple与部署版本宏，不靠开放sysctl或其他权限修复目标探测。

| E56对照 | 关闭／开启内部中位ms | 关闭／开启sys CPU中位ms | 完整API逐对额外ms [最小,最大] |
| --- | --- | --- | --- |
| noop | 1.556 / 1.596 | 0.579 / 0.653 | 6.098 [-5.176,20.124] |
| version | 7.671 / 7.478 | 2.941 / 3.372 | 17.685 [7.197,28.656] |
| preprocess | 76.181 / 129.791 | 28.157 / 79.755 | 68.504 [46.339,86.966] |
| syntax | 209.221 / 271.672 | 30.719 / 90.832 | 76.083 [41.317,178.423] |
| object | 224.613 / 282.523 | 30.891 / 84.015 | 68.749 [58.884,98.451] |
| preprocessed | 173.119 / 168.434 | 9.925 / 9.875 | 9.361 [-16.655,17.143] |
| link | 24.111 / 27.030 | 14.331 / 22.443 | 18.983 [9.065,47.483] |
| fresh_run | 284.877 / 278.972 | 1.137 / 1.581 | 10.540 [-65.379,19.423] |
| chain | 553.606 / 602.009 | 56.226 / 116.232 | 79.925 [-91.812,187.563] |

额外sys CPU跟随文本头文件访问。include trace有1051条记录（不是syscall次数），普通目标文件／重复编译没有PCM；编译已预处理输入后sys差异大幅缩小，但该控制不把预处理准备当免费优化。编译器启动／版本与链接差异较小；父准备约1ms、清理通常不足1ms，EOF回收可另有约10ms轮询。新可执行文件运行还存在波动的非CPU墙钟。未采逐syscall、签名、CPU簇或外部调度trace，不能精确分完所有旧／新尾部。

| E56开启缓存对照 | 完整API中位ms | 第一／第二阶段中位ms | PCM文件 | 临时文件逻辑字节 |
| --- | --- | --- | --- | --- |
| object | 313.730 | 282.523 / — | 0 | 4376 |
| reuse | 612.372 | 299.303 / 279.585 | 0 | 8752 |
| modules | 1172.690 | 1079.475 / 57.816 | 26 | 27008980 |
| pch | 430.582 | 342.723 / 53.788 | 0 | 14451812 |
| stat | 2596.566 | 2280.301 / 299.706 | 0 | 14443316 |
| plain3 | 886.911 | 286.456 / 283.965 | 0 | 13128 |
| pch3 | 551.077 | 343.580 / 56.462 | 0 | 14460564 |

270条串行无SAN记录，2预热＋7评价block。模块模式生成26个PCM、第二次编译更快，但冷成本高；全新SDK stat-cache生成也是负结果。PCH对重复头文件的作用要扣除冷生成成本。Clang的[模块启用](https://clang.llvm.org/docs/Modules.html)、[PCH](https://clang.llvm.org/docs/PCHInternals.html)和[stat-cache设计](https://reviews.llvm.org/D136651)提供依据，结果仍以本机Apple-Clang实测为准。

![Fixed-target C++ results](figures/sandbox-cpp.png)

| E57新任务 | 翻译单元 | 原开启／PCH开启中位ms | 逐对PCH节省ms [最小,最大] | 更快 | PCH开启−关闭ms [最小,最大] |
| --- | --- | --- | --- | --- | --- |
| single_map | 1 | 665.938 / 813.194 | -158.765 [-181.623,64.525] | 1/7 | 72.068 [-309.370,110.589] |
| single_regex | 1 | 1062.859 / 1153.361 | -118.314 [-164.641,273.152] | 2/7 | 38.365 [-53.943,80.666] |
| batch3 | 3 | 1231.752 / 940.847 | 330.300 [196.238,1643.124] | 7/7 | 54.266 [-151.971,123.342] |
| batch5 | 5 | 1922.122 / 1053.426 | 793.776 [687.974,1624.882] | 7/7 | -6.044 [-525.332,177.296] |

180个真实CLI任务，4新任务×5模式×（2预热＋7评价block），核对程序结果，显式target／编译器／SDK／C++17／O2一致，顺序轮转／倒转。每任务新建并删除PCH，生成、验证、全部翻译单元、链接、程序、观察器和清理全部计入。单文件PCH中位反慢158.765／118.314ms，3／5翻译单元节省330.300／793.776ms，均7/7。PCH增加14.56–15.51MB短期逻辑文件载荷，未测进程RSS或物理KV；开启−关闭仍有宽幅正负对，不称隔离免费。

| 实验性deny分组 | 逐对节省ms [最小,最大] | 更快 |
| --- | --- | --- |
| single_map | -5.967 [-95.565,152.800] | 3/7 |
| single_regex | 0.137 [-385.786,393.829] | 4/7 |
| batch3 | 2.013 [-1299.522,1118.946] | 4/7 |
| batch5 | -64.269 [-439.648,147.746] | 2/7 |

候选把72条原模式因式分解为6个等价有界组（最长511字节），通过1765路径差分和15组OS测试，但性能验收失败。batch3最差多1299.522ms：目标文件阶段多1291.321ms（user＋370.221、sys＋106.348），外层反少3.256ms；位置在编译执行，非父准备，仍不能证明所有波动都由分组算法造成。默认保留原逐条规则与拒绝日志，不把候选和PCH收益相加。

交付为可选tools/run_cpp_batch.sh plain|pch TARGET HEADER OUTPUT SOURCE...配方，不增加运行时缓存／授权或自动改编译参数。6组配方测试在普通和ASan/UBSan CLI通过，包括失败清理、头文件更新、配置保护及真实本机网络拒绝／显式off对照；默认561项C／15组OS／12策略／8基础回归通过。推理／Native源码与E55逐字节相同，其14K／Stream／输出验收仍引用相同运行时的历史版本，本轮未重跑模型。

两次先前E57尝试保留：解析脚本漏导入与预热期时钟差异超时（CLI约274秒、Python活跃计时约0.8秒），暂停／时钟差异原因未定。正式计时仅使用进程存活期的防空闲休眠断言与双时钟，最大差异0.029ms，全部正负配对保留；不改系统电源设置或agent超时。小样本范围不是p95／p99或置信区间。

[E56证据](../evidence/sandbox-cpp-diagnostic-20261102.json)、[E57证据](../evidence/sandbox-cpp-tasks-20261102.json)、[阶段样本](data/sandbox-cpp-diagnostic-samples.csv)、[新CLI样本](data/sandbox-cpp-tasks-samples.csv)、[全部配对汇总](data/sandbox-cpp-tasks-paired-summary.csv)、[中止预热](data/sandbox-cpp-aborted.csv)和[契约](../design/test-sandbox-v1.md)。旧56份证据与40组图不改，这是构建命令工作，不计为推理加速。

## E54/E55 — Xcode缓存归因与显式同工具链绑定

E56事后核对发现绑定控制组隐含部署target不同（off26.0，on10.4）。以下历史测量只核对了编译器／SDK，未保证目标语义等价；新结论采用E56/E57显式同target比较，旧证据与图不改。

主要触发条件是每次私有TMPDIR中的xcrun查找缓存为空：/usr/bin的shim会调用xcodebuild探测平台／工具。同一沙箱内复用缓存后第二次编译很快，只删除本任务的xcrun_db又恢复秒级耗时。off也使用全新HOME／TMPDIR时仍远快于受限冷发现，因此不能只归为空缓存；受限框架初始化和服务拒绝后的回退也有成本。同一Clang加同一SDK的实际编译很快。Apple说明了[系统工具shim](https://developer.apple.com/library/archive/technotes/tn2339/_index.html)，具体发现行为以本机实测为准。

| E54 API负载 | 模式 | 样本 | 完整中位ms | 首次内部ms | 第二次内部ms |
| --- | --- | --- | --- | --- | --- |
| noop | off | 5 | 6.200 | 1.725 | — |
| noop | on | 5 | 20.265 | 1.426 | — |
| compile | off | 5 | 350.359 | 36.564 | — |
| compile | on | 5 | 2772.430 | 2443.726 | — |
| cold_env | off | 5 | 108.284 | 90.856 | — |
| cold_env | on | 5 | 2419.259 | 2381.527 | — |
| reuse | on | 5 | 2425.482 | 2359.470 | 34.224 |
| invalidate | on | 5 | 4844.728 | 2405.827 | 2393.318 |
| sdk_only | on | 5 | 2425.800 | 2389.924 | — |
| pinned | on | 5 | 361.699 | 37.008 | — |
| platform | off | 5 | 363.920 | 346.718 | — |
| platform | on | 5 | 1121.837 | 1102.669 | — |

126条串行无SAN主记录，2预热＋5评价block。no-log是负结果：没有消除秒级成本且有更慢配对，不发布该策略；只设SDKROOT也没有避开发现。只用直接编译器但缺SDK会链接失败。栈采样虽退出成功却无调用栈；直接xcodebuild -find对照出现插件错误并超过保留输出，开发探针不混入正式计时。

精确过滤的合成xcodebuild目标有7305条拒绝日志，包括2511条目录服务查找；重复汇总不等于精确系统调用次数。另有70条直接API记录（各1000次调用），显示Mach拒绝通常快速返回，缓存目录／UID查询有累计成本。这些探针不能把完整xcodebuild延迟逐函数分完，也没有通过开放被拒IPC做优化。

| 直接API，每行1000次 | 关闭中位ms | 开启中位ms | 开启最慢单次ms |
| --- | --- | --- | --- |
| com.apple.FSEvents | 22.451 | 27.755 | 0.151 |
| com.apple.diagnosticd | 21.499 | 27.591 | 0.073 |
| com.apple.system.opendirectoryd.libinfo | 23.093 | 29.100 | 0.834 |
| darwin_cache_confstr | 2.512 | 292.472 | 0.912 |
| own_uid_lookup | 0.511 | 44.754 | 0.188 |

实现的是显式--test-toolchain BIN_DIR --test-sdk SDK_DIR：绑定PATH与SDKROOT，不授权目录、IPC或网络。两路径必须同时有效；无沙箱外工作区执行、共享查找缓存、全局xcode-select修改或隐式CLT替换。不改写绝对/usr/bin/cc或显式xcrun调用。零配置命令仍保留原行为及回退。这是构建命令环境优化，与KV／预填充／推理优化分开。

| E55新CLI任务 | 原开启／绑定开启中位ms | 逐对节省ms [最小,最大] | 更快 | 绑定开启−关闭ms [最小,最大] |
| --- | --- | --- | --- | --- |
| checksum | 2667.464 / 354.235 | 2367.142 [2274.834,2674.528] | 7/7 | 20.951 [-6.772,29.834] |
| archive | 3618.348 / 176.627 | 3447.935 [3345.468,4169.586] | 7/7 | 14.789 [9.392,50.654] |
| templates | 3004.514 / 626.083 | 2378.431 [2208.843,2579.098] | 7/7 | 59.075 [-160.955,100.214] |

![Same-Xcode cache and new task controls](figures/sandbox-cc.png)

108个真实CLI任务：3新负载×4模式×（2预热＋7评价block），旋转／倒序、核对程序结果和相同编译器／SDK哈希。每任务都有全新私有HOME／TMPDIR；off在计时命令中创建／清理目录，与E53通常已热的宿主缓存基线不同。CLI时间包含初始化、工具执行、清理及两次固定HTTP选择，无模型推理。C++仍有宽幅正负残差，小样本范围不是置信区间或稳定尾延迟证明。

验收：561项C、15组OS、原12策略／8基础SAN套件、Native14,357-token／16 Stream／72输出及完整默认回归通过。绑定测试覆盖正常编译、外部文件拒绝、敏感文件／配置、网络、父环境和无效路径；两处初始测试预期错误保留。原6条Native编译警告和上游库未插桩边界不变。

[E54证据](../evidence/sandbox-cc-diagnostic-20261101.json)、[E55证据](../evidence/sandbox-cc-tasks-20261101.json)、[诊断样本](data/sandbox-cc-diagnostic-samples.csv)、[直接API探针](data/sandbox-cc-ipc.csv)、[新CLI样本](data/sandbox-cc-tasks-samples.csv)、[全部配对](data/sandbox-cc-tasks-pairs.csv)、[配对汇总](data/sandbox-cc-tasks-paired-summary.csv)和[契约](../design/test-sandbox-v1.md)。旧54份证据与39组图不改，不新增推理性能或自主质量结论。

## E53 — 宿主保护基线与原开销

额外审查发现宽泛及收窄的Seatbelt sysctl规则都仍可读取未保护父环境。E53只为cxf自身设置粘性CS_RESTRICT、检查SIP门，并用可信子进程验证环境确实被省略后再启用命令。CLI在读配置／加载模型前完成，直接宿主也可提前初始化。不改系统设置或其他应用；1000ms只是探针读回poll上限，不是fork／回收硬deadline。新进程显式off保留为可见合成标记的正对照。

| 完整CLI负载 | 关闭／开启中位ms | 逐对额外ms [最小,最大] | 开启更慢 |
| --- | --- | --- | --- |
| clt_compile_tmp | 367.905 / 374.075 | 3.565 [-9.989,32.725] | 4/7 |
| noop | 30.053 / 43.051 | 15.724 [-3.644,32.934] | 5/7 |
| system_cc_compile_write | 365.070 / 2827.838 | 2467.548 [2441.743,2534.841] | 7/7 |

![Final test.run isolation cost](figures/test-sandbox-final.svg)

同工作量、独立新实验：230条记录、44条预热、93组评价配对。CLI每任务新进程，包含宿主保护；API评价是预热后稳态，粘性宿主标记对随后off/on都保持，冷启动预热行仍保留。标准cc逐对中位多2467.548ms、最差2534.841ms；命令内部差值中位2453.219ms、外层差值中位21.003ms，不可相加。CLT中位多3.565ms，只有4/7更慢，不能称固定成本或证明比E52更快。缓存／IPC以及模型已加载后才初始化的冷开销未独立测量。

最终验收：542项C检查、12组OS安全（含有效父环境对照）、原12组策略／8组基础SAN套件，以及14,357-token Native、16项Stream、72项输出通过。73,880字节任务容量仍为两模式共有；宿主验证另用最多256KiB临时堆和每进程一次可信fork，不是实测RSS/KV。该标记不保护其他同UID进程，argv仍可见，不能把key写进命令行，也不属于VM或通用DLP。Linux/Windows仍无后端、默认拒绝。旧53份证据与38组图保持原字节。

最终[样本](data/test-sandbox-host-samples.csv)、[配对](data/test-sandbox-host-pairs.csv)、[汇总](data/test-sandbox-host-summary.csv)、[契约](../design/test-sandbox-v1.md)和[E53证据](../evidence/test-sandbox-host-20261101.json)。以下E52是修复前记录，不按跨阶段差值推导修复的性能收益。

## E52 — 修复前OS隔离与开销（已由E53取代）

默认工作区正文只读、独立私有临时目录可写、命令及后代禁网。读／写目录和完整联网由启动者独立授权，敏感名称／配置／trace仍拒绝；关闭已有fd。后端不支持或准备／初始化失败不降级到无限制。当前仅macOS Seatbelt，Linux/Windows待做；显式off是取消OS隔离的兼容对照。

| 完整CLI负载 | 关闭／开启中位ms | 逐对额外ms [最小,最大] | 开启更慢 |
| --- | --- | --- | --- |
| clt_compile_tmp | 350.576 / 376.902 | 19.042 [-33.950,48.483] | 5/7 |
| noop | 16.518 / 35.919 | 13.925 [1.176,27.735] | 7/7 |
| system_cc_compile_write | 337.762 / 2928.896 | 2591.134 [2367.727,5524.787] | 7/7 |

![test.run isolation overhead](figures/test-sandbox-overhead.svg)

计时独占、无SAN：176条命令API记录（8／256个额外语料文件）及54条真实CLI记录，含44条预热和93组评价配对。CLI用两次脚本HTTP模型响应，无推理或真实云端。额外开销为开启−关闭，正值表示更慢。标准Xcode cc完整CLI逐对中位多2591.134ms、最差5524.787ms；命令内部增加的逐对中位2561.604ms，外层差值中位17.541ms，不可直接相加。受限缓存／服务诊断可见，但缓存和IPC成因未独立证明。显式CLT命令作为另一负载实测，没有在生产中偷偷替换编译器。

C任务结构固定栈容量73,880字节，当前off/on都分配，不能称新增RSS、子进程峰值或物理KV。实际扫描entries及profile实填字节在原始记录；files=8/256是额外语料数，不是工作区全部项。命令外差值包含准备、隔离进程／规则加载、轮询与清理，不等同纯Seatbelt编译。全部API分组与负对见[样本](data/test-sandbox-samples.csv)、[配对](data/test-sandbox-pairs.csv)和[汇总](data/test-sandbox-summary.csv)。

验收：542项C检查、11组OS安全套件、原12组数据策略与8组基础套件在ASan/UBSan下通过；Native14,357-token、16项Stream、72项输出通过。候选localhost网络规则放行本机非回环接口，已撤下，只发布deny/allow。首次Stream全文比较受Xcode时间戳输出影响失败，确定性夹具显式用CLT并保留token／fresh-greedy检查；两次失败均保留。运行时／计时程序与归档源码一致，之后的Stream测试命令变化单列。原有6条Native警告保留，上游库未插桩。这不是VM或任意秘密DLP，显式off／凭据继承／完整网络授权仍须可信部署。见[D-EXEC](../design/test-sandbox-v1.md)和[E52证据](../evidence/test-sandbox-20261101.json)。

## E51 — 敏感文件与云端外发：功能验收

8个文件工具共用敏感名称、实际配置／trace、目录fd与链接检查。HTTP默认UNKNOWN、云外发在连接前拒绝；启动者显式声明local/cloud及task/workspace，task不派发工具。工具参数／结果、HTTP请求／响应和解码动作拦截已知凭据与常见秘密模式；trace准入／容量失败保留原文件。Native预填充也检查内容。

445项策略检查和12组真实HTTP／文件／进程套件在ASan/UBSan下通过；原8组基础套件、完整默认回归、14,357-token Native、16项Stream与72项输出检查通过。正常授权读—改—测与预期拒绝不计模型能力或性能。首次新增Native测试引用旧检查点导致断言失败，保留失败日志哈希，修正测试后通过；6条已有Native harness编译警告保留，固定上游库未插桩。

这是有界准入与常见模式检查，不是通用DLP或OS沙箱；test.run仍有启动者文件／网络权限，任意未知秘密或编码可能漏检。未调用真实云端，直接HTTPS、Windows/CUDA与新速度／内存结果均未验收。旧51份证据与37组图逐字节保持。见[唯一策略契约](../design/data-policy-v1.md)和[E51证据](../evidence/agent-data-policy-20261101.json)。

## E50 — Agent基础能力：功能验收

新增仅随写权限挂载的单行匹配编辑、CLI默认最小子进程环境，以及仅回环的llm.local文本辅助。8组双端点HTTP桩验收在ASan/UBSan下通过，默认回归、编辑／进程sanitizer、14,357-token Native、16项Stream和72项工具输出检查通过。辅助结果是数据，不是动作；认证和任务配额独立。没有新增性能或真实端云／模型质量结论。

E50历史边界（文件／外发准入见E51）：当时尚无OS沙箱、统一敏感文件策略、文件原子CAS、直接HTTPS、自动路由、云SSE或HTTP辅助共享Native KV；旧写入路径尚未全部迁移为目录fd遍历。Native harness保留6条已有编译警告，未发现sanitizer错误。见[工具契约](../basic-agent.md)、[协同契约](../design/hybrid-v1.md)和[功能证据](../evidence/agent-foundation-20261101.json)。

## 关键结果

| 实验 | 同组对照 | 观测结果 | 范围 |
| --- | --- | --- | --- |
| E49 | off → existing growth; paced tools | 104.276 / 67.290 ms paired task savings | 两负载各7对且全快；脚本选动作，KV常驻。 |
| E49 | growth → 1536-byte coarse trial | 54.667 / 3.009 ms paired task regressions | 失败优化，默认不变；下文保留突发和marker负结果。 |
| E47 | off → thread-only control | 1868.877 ms worst task regression | 工具窗没有GPU预填充，工具／系统波动仍未解决。 |
| E09 | normalized_json → jinja_values | 511.7 → 141.3 KiB temporary heap | 14504 个逻辑 token，n=3；绝对量约370 KiB，RSS未下降。 |
| E07–09 | 8 branches × 6,000-token prefix | 48,000 logical → 6,000 stored IDs | 共享token块池，物理KV另计。 |
| E46 | batch capacity 1024 → 640 | 597.50 → 373.44 MiB Metal compute reservation | 默认512为298.75MiB；KV仍896MiB，速度可能回退。 |

上表分别标明任务配对收益／回退、最差负对与分配测量；下文保留全部对照和观测范围。图中须线是范围，不是置信区间；不同阶段收益不能相加或连乘。

## 环境与证据范围

| 组件 | 已记录配置 |
| --- | --- |
| Host | Apple M5 · 16 GiB unified memory · macOS arm64 · Metal |
| llama.cpp | `b10938` · `f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93` |
| Model | `Qwen3-0.6B-Q8_0.gguf` · 654,302,880 file bytes |
| Model SHA-256 | `710d7b1aa4e2ae03238a9e65e82f48cfa70edf501becae8979c35acf5830e1ed` |
| Template SHA-256 | `57f1fd00f0013a2be96aa79b857391f27e23df5b5f847072b524c897e24d0361` |
| Execution | 4 CPU threads · batch 512 · FP16 KV · warm runs |
| KV allocation | E01–02: 3328 tokens / 364 MiB; E05–06, E10–11, E13–19: 8192 / 896 MiB; E07–09: 16384 / 1792 MiB |

下表索引 127 份证据。其中 118 份共含 47142 条原始记录，包含元数据、正确性、文件时间线和耗时估算样本，**不等于 47142 个独立延迟样本**。功能验收、脱敏摘要与仅文档读数分开。源码哈希对应各自实测版本。

| ID | 实验 | 证据等级 | 记录数 |
| --- | --- | --- | --- |
| E01 | [Direct libllama: prefix, stream, fork, state](../evidence/llama-context-direct-20261030.json) | raw | 61 |
| E02 | [Direct libllama: slow token arrivals](../evidence/llama-context-slow-stream-20261030.json) | raw_source_unrecorded | 13 |
| E03 | [Native context correctness](../evidence/llama-context-v1-20261030.json) | functional | 0 |
| E04 | [Native chat, tools, CLI and model probes](../evidence/llama-chat-v1-20261030.json) | functional | 0 |
| E05 | [Chat checkpoint compatibility](../evidence/llama-chat-compat-20261030.json) | raw | 20 |
| E06 | [Template preparation cache](../evidence/llama-template-cache-20261030.json) | raw | 40 |
| E07 | [Temporary lifetimes and shared prefix audit](../evidence/context-memory-20261030.json) | raw | 99 |
| E08 | [Borrowed messages versus request JSON](../evidence/direct-messages-20261030.json) | raw | 99 |
| E09 | [Direct Jinja values and bounded tokenizer](../evidence/jinja-values-20261030.json) | raw | 99 |
| E10 | [Asynchronous KV restoration](../evidence/kv-worker-20261030.json) | raw | 92 |
| E11 | [Streaming prefill and complete-file tools](../evidence/stream-pipeline-20261030.json) | raw | 191 |
| E12 | [Historical autonomous repair failures](../evidence/basic-agent-probes-20261030.json) | sanitized_summary | 0 |
| E13 | [Calibrated warm-prefill time estimation](../evidence/cost-estimator-20261030.json) | raw | 161 |
| E14 | [Roofline hardware proxies versus empirical estimates](../evidence/roofline-estimator-20261030.json) | raw | 195 |
| E15 | [Roofline diagnosis, dependent-graph rates and operator correction](../evidence/roofline-diagnosis-20261030.json) | raw | 278 |
| E16 | [Batch/context diagnosis and shape interpolation negative result](../evidence/cost-shapes-20261030.json) | raw | 916 |
| E17 | [Time interpolation on new batch/context shapes](../evidence/cost-shapes-v2-20261030.json) | raw | 916 |
| E18 | [Incomplete frozen-calibration run: cap64 setup rejection](../evidence/frozen-calibration-incomplete-20261030.json) | raw_incomplete | 849 |
| E19 | [Frozen calibration: coverage, objective, residual basis and new batches](../evidence/frozen-calibration-20261030.json) | raw | 1162 |
| E20 | [Optional residual Kalman: fresh timings and prequential C replay](../evidence/kalman-cost-20261031.json) | raw | 1162 |
| E21 | [Actual tool-window EWMA prefill and KV restoration](../evidence/tool-prepare-20261031.json) | raw | 931 |
| E22 | [Restore attribution: process launch, timer, queue and completion](../evidence/restore-timing-20261031.json) | raw | 547 |
| E23 | [Spawn and parent-progress ETA on new real-tool fixtures](../evidence/restore-balance-20261031.json) | raw | 979 |
| E24 | [Complete task audit, callback control and early snapshot release](../evidence/tool-taskcost-20261031.json) | raw | 659 |
| E25 | [Snapshot unlink and last-close resource isolation](../evidence/tool-isolate-20261031.json) | raw | 227 |
| E26 | [First executable launch and incremental-build task validation](../evidence/tool-launch-20261031.json) | raw | 167 |
| E27 | [Normal resident KV six-turn actual-tool Native flow](../evidence/resident-flow-20261031.json) | raw | 199 |
| E28 | [Resident streaming from an actual local process, no sleep gaps](../evidence/resident-stream-20261031.json) | raw | 87 |
| E29 | [Actual agentctl resident tool-output prefill off/on](../evidence/tool-output-cli-20261031.json) | raw | 515 |
| E30 | [Adaptive resident tool-output observation gate](../evidence/tool-output-adaptive-20261031.json) | raw | 515 |
| E31 | [Matched output strategies and thread/token controls](../evidence/tool-output-isolation-20261031.json) | raw | 1283 |
| E32 | [Output-growth gate on new matched tasks](../evidence/tool-output-progress-20261031.json) | raw | 771 |
| E33 | [Producer CPU, EOF reaping and worker attribution](../evidence/tool-output-reap-20261031.json) | raw | 1027 |
| E34 | [Exit-event wait on fresh matched tasks](../evidence/tool-output-event-20261031.json) | raw | 1539 |
| E35 | [Exit-in-progress bounded retry on fresh tasks](../evidence/tool-output-race-20261031.json) | raw | 1283 |
| E36 | [Same-load dormant/thread/token/prefill and CPU isolation](../evidence/tool-output-contention-20261031.json) | raw | 1283 |
| E37 | [Lazy output-consumer launch on fresh tasks](../evidence/tool-output-lazy-20261031.json) | raw | 771 |
| E38 | [Decode/sync spans and runnable scheduler isolation](../evidence/tool-output-decode-20261031.json) | raw | 1123 |
| E39 | [Deferred internal sync on fresh tasks](../evidence/tool-output-drain-20261031.json) | raw | 1123 |
| E40 | [Producer CPU supply with model absent or idle](../evidence/model-idle-20261031.json) | raw | 211 |
| E41 | [CPU supply after streaming model tasks](../evidence/model-idle-stream-20261031.json) | raw | 211 |
| E42 | [Metal command execution, queue overlap and host return](../evidence/tool-output-metal-20261031.json) | raw | 1539 |
| E43 | [Completion marker and observer overhead controls](../evidence/tool-output-notify-20261031.json) | raw | 1539 |
| E44 | [Bounded tail-batch coalescing on new tasks](../evidence/tool-output-coalesce-20261031.json) | raw | 1539 |
| E45 | [Matched sustained tail: GPU, completion and host return](../evidence/tool-output-tailwait-20261031.json) | raw | 1539 |
| E46 | [Rotating capacity512/640/1024 controls on fresh tasks](../evidence/tool-output-capacity-20261031.json) | raw | 4095 |
| E47 | [Same-capacity thread/token/GPU tool isolation](../evidence/tool-output-contention640-20261031.json) | raw | 1539 |
| E48 | [Fixed-shape native CPU versus memory pressure](../evidence/device-isolation-20261031.json) | raw | 387 |
| E49 | [Larger publication quantum on fresh actual tasks](../evidence/tool-output-coarse640-20261031.json) | raw | 1539 |
| E50 | [Guarded editing, clean test environment and local text helper](../evidence/agent-foundation-20261101.json) | functional | 0 |
| E51 | [Unified protected files and default-deny cloud data egress](../evidence/agent-data-policy-20261101.json) | functional | 0 |
| E52 | [OS test.run file/network isolation and matched overhead](../evidence/test-sandbox-20261101.json) | raw | 230 |
| E53 | [Protected host environment, narrowed system information and final overhead](../evidence/test-sandbox-host-20261101.json) | raw | 230 |
| E54 | [Xcode lookup-cache, launch and denied-IPC controls](../evidence/sandbox-cc-diagnostic-20261101.json) | raw | 126 |
| E55 | [Explicit same-Xcode/SDK binding on fresh actual CLI tasks](../evidence/sandbox-cc-tasks-20261101.json) | raw | 108 |
| E56 | [Fixed-target C++ compiler/header/cache and host coordination controls](../evidence/sandbox-cpp-diagnostic-20261102.json) | raw | 270 |
| E57 | [Fresh C++ tasks: cold private PCH and bounded-regex candidate](../evidence/sandbox-cpp-tasks-20261102.json) | raw | 180 |
| E58 | [Read-only same-model fork probe: functional preparation and target-machine handoff](../evidence/self-speculation-20261102.json) | functional | 0 |
| E59 | [Versioned multiline editing: correctness and matched handler overhead](../evidence/versioned-edit-overhead-20261102.json) | raw | 363 |
| E60 | [Real cloud DeepSeek Flash: edit, conflict recovery and read-only tasks](../evidence/versioned-edit-cloud-20261102.json) | model_acceptance | 0 |
| E61 | [Version, advisory-lock and full text-policy cost isolation](../evidence/versioned-edit-cost-probe-20261102.json) | raw | 153 |
| E62 | [Real cloud UTF-8/prompt pairs: usage, cache and separated waiting](../evidence/cloud-request-paired-20261102.json) | raw | 50 |
| E63 | [Offline prompt/Unicode/whitespace serialization isolation](../evidence/cloud-serialization-20261102.json) | raw | 60 |
| E64 | [Action granularity and failure-recovery capability audit](../evidence/action-granularity-20261102.json) | model_acceptance | 0 |
| E65 | [Bounded serial segments: trusted receipts, suffix repair and matched overhead](../evidence/serial-segment-20261102.json) | raw | 153 |
| E66 | [Same-load JSON backends: correctness, repeated work, memory and actual CLI](../evidence/json-backends-20261113.json) | raw | 1056 |
| E67 | [Pure-C default yyjson: complete admission, recovery, memory and actual CLI](../evidence/yyjson-default-20261113.json) | raw | 272 |
| E68 | [JSON allocation, executable startup and EOF-wait attribution on new tasks](../evidence/json-latency-20261113.json) | raw | 88 |
| E69 | [Provider, process startup and secured-tool variance with numeric loopback bypass](../evidence/cli-latency-20261113.json) | raw | 176 |
| E70 | [Before main: sandbox application, launch chain, cold executable and timing limits](../evidence/launch-stages-20261113.json) | raw | 198 |
| E71 | [Three local MPI ranks: cold, resident and shared-prefix sessions](../evidence/mpi-local-capacity-20261124.json) | raw | 735 |
| E72 | [Linux worker: a fresh mTLS handshake versus connection reuse](../evidence/linux-worker-tls-20261124.json) | raw | 880 |
| E73 | [Two-host Tailscale: failover latency by phase](../evidence/linux-worker-failover-latency-20261124.json) | raw | 16 |
| E74 | [Mac to Windows LAN: editable draft prefill](../evidence/lan-draft-prefill-20261125.json) | raw | 106 |
| E75 | [Mac to Windows LAN: stable draft prefixes](../evidence/lan-draft-stable-prefix-20261125.json) | raw | 150 |
| E76 | [Local model: indexed draft edits and KV reuse](../evidence/local-draft-edits-20261125.json) | raw | 375 |
| E77 | [Native C draft edits: Mac CPU and Metal](../evidence/native-draft-edits-20261125.json) | raw | 750 |
| E78 | [DeepSeek SSE and local C review overlap](../evidence/cloud-draft-review-20261125.json) | raw | 126 |
| E79 | [Adaptive C SSE review and prompt-length sweep](../evidence/adaptive-sse-review-20261125.json) | raw | 345 |
| E80 | [Two native inference processes with direct and loopback mTLS streaming](../evidence/local-agent-pipeline-20261125.json) | raw | 198 |
| E81 | [Paired per-token attribution after the reviewer first token](../evidence/pipeline-token-tail-20261125.json) | raw | 156 |
| E82 | [Reviewer CPU thread counts on the same local two-model pipeline](../evidence/pipeline-threads-20261125.json) | raw | 468 |
| E83 | [Windows 7B model mapping and resident memory](../evidence/windows-model-memory-20261125.json) | raw | 6 |
| E84 | [Mac Metal live weight backing and tied tensor storage](../evidence/mac-weight-backing-20261126.json) | raw | 9 |
| E85 | [Qwen3 0.6B native tool tasks and Mac memory peaks](../evidence/qwen-06b-agent-tools-20261126.json) | raw | 36 |
| E86 | [Paired Q3_K_M tool tasks, directory discovery and Mac memory peaks](../evidence/qwen-tool-agent-tasks-20261126.json) | raw | 28 |
| E87 | [Original and Tool Qwen3-1.7B dispatch, receipt order and memory](../evidence/qwen-original-tool-20261126.json) | raw | 42 |
| E88 | [Mac xLAM 1B HTTP and Qwen Tool Native: dispatch, directory receipts and memory](../evidence/xlam-server-tool-20261126.json) | raw | 28 |
| E89 | [Paired system prompts on four Mac directory tasks per model](../evidence/directory-system-prompts-20261126.json) | raw | 16 |
| E90 | [Native tool instructions, prompt form and shared examples on Mac](../evidence/directory-prompt-forms-20261126.json) | raw | 36 |
| E91 | [Pi default agent and xLAM on the four E90 directory tasks](../evidence/pi-xlam-directory-20261126.json) | raw | 4 |
| E92 | [xLAM raw output at the PEG parser on paired Pi requests](../evidence/pi-peg-replay-20261126.json) | raw | 4 |
| E93 | [One path-use sentence with native xLAM tool instructions on Mac](../evidence/xlam-path-hint-20261126.json) | raw | 8 |
| E94 | [Real list and read calls in the native xLAM example on Mac](../evidence/xlam-tool-example-20261126.json) | raw | 8 |
| E95 | [File selection with an extension condition in the xLAM example](../evidence/xlam-file-selection-20261126.json) | raw | 8 |
| E96 | [Full cxf deployment prompts and tool workflows on Mac xLAM](../evidence/xlam-full-agent-20261126.json) | raw | 48 |
| E97 | [Transfer a verified DeepSeek Flash file workflow to local xLAM using a short skill](../evidence/xlam-teacher-skill-20261126.json) | raw | 8 |
| E98 | [Windows Bonsai 27B residency during load and two Mac tool turns](../evidence/bonsai-window-memory-20261126.json) | raw | 1221 |
| E99 | [Windows Bonsai host KV budget sensitivity and independent load-time GPU sampling](../evidence/bonsai-host-kv-20261126.json) | raw | 6 |
| E100 | [Bonsai host checkpoint slots at zero host KV and residual weight comparison](../evidence/bonsai-host-states-20261126.json) | raw | 6 |
| E101 | [Bonsai checkpoint cost when returning to growing shared-prefix sessions](../evidence/bonsai-switch-20261126.json) | raw | 6 |
| E102 | [Partial versus fully shared evidence in cloud agent pairs](../evidence/shared-evidence-20261127.json) | raw | 32 |
| E103 | [Anonymous session affinity, independent forecasts and held-out event verification](../evidence/affinity-loop-20261127.json) | raw | 40 |
| E104 | [Whole-task latency with a per-summary Windows standby lease](../evidence/summary-lease-20261128.json) | raw | 42 |
| E105 | [Windows checkpoint SSH transport and commit timing](../evidence/checkpoint-transport-20261128.json) | raw | 73 |
| E106 | [Resident checkpoint transport and whole-task LAN latency](../evidence/resident-checkpoint-20261129.json) | raw | 63 |
| E107 | [Two-host stable-prefix replay with a separate lease channel](../evidence/lan-review-20261129.json) | raw | 42 |
| E108 | [Live Windows Bonsai generation and Mac native review in TUI](../evidence/bonsai-live-review-20261129.json) | raw | 42 |
| E109 | [Warehouse review quality by model and one added instruction](../evidence/review-content-20261129.json) | raw | 8 |
| E110 | [Agentctl and mTLS gateway with local stable-prefix review](../evidence/agentctl-gateway-sse-20261129.json) | raw | 42 |
| E111 | [Live Flash gateway review latency by actual output tokens](../evidence/gateway-live-lengths-20261129.json) | raw | 120 |
| E112 | [Offline gateway first-token attribution and Mac reviewer lifetime](../evidence/gateway-review-tail-20261129.json) | raw | 180 |
| E113 | [Optional resident review through the regular gateway](../evidence/gateway-resident-review-20261129.json) | raw | 120 |
| E114 | [Two concurrent review sessions on one Mac model](../evidence/gateway-concurrent-review-20261129.json) | raw | 120 |
| E115 | [Two reviewer slots with one total KV budget](../evidence/gateway-kv-budget-20261129.json) | raw | 120 |
| E116 | [Exact suffix KV reclamation under two-slot pressure](../evidence/gateway-tail-reclaim-20261129.json) | raw | 88 |
| E117 | [Paired rerun of live Windows generation and stable Mac prefill](../evidence/bonsai-lan-repeat-20261129.json) | raw | 42 |
| E118 | [Live Windows to Mac review by actual Bonsai output length](../evidence/bonsai-lan-lengths-20261129.json) | raw | 168 |
| E119 | [Cloud change-impact planning with local sandbox tests and review](../evidence/impact-review-20261129.json) | raw | 80 |
| E120 | [Host-confirmed long tests and local failure diagnosis](../evidence/impact-long-20261129.json) | raw | 240 |
| E121 | [Flash planning, Mac sandbox and Windows Bonsai diagnosis](../evidence/impact-windows-20261129.json) | raw | 4 |
| E122 | [Repeated Windows SSE and Mac review at one and two concurrent sessions](../evidence/impact-pairs-20261129.json) | raw | 40 |
| E123 | [Incremental prefill of Windows diagnosis by actual completion length](../evidence/impact-bands-20261130.json) | raw | 120 |
| E124 | [Dual-review tail latency, lock intervals and KV accounting](../evidence/impact-tail-20261130.json) | raw | 20 |
| E125 | [Per-token Metal execution, pending commands and host return](../evidence/metal-tail-20261130.json) | raw | 20 |
| E126 | [Windows resident same-model KV across independent suffixes](../evidence/resident-prefix-20261130.json) | raw | 210 |
| L01 | [Earlier service, budget and copy observations](../evidence/legacy-observations-20261020.json) | reported_only | 0 |

## E01–02 · 直接 API 可行性

E01 从相同的 2048-token 暖前缀出发，六次各追加 128 token。主要基线是已有前缀复用的 `cached_scan`。`cold` 故意重复计算全部历史，只是上界对照。

| Mode | Frontend ms | Total ms | Tokenized | Evaluated | n |
| --- | --- | --- | --- | --- | --- |
| cold | 6.7 [6.3–9.0] | 3429.6 [3412.8–3478.5] | 14976 | 14976 | 5 |
| cached_scan | 6.4 [5.9–7.7] | 296.7 [288.5–305.9] | 14976 | 768 | 5 |
| explicit_delta | 0.6 [0.5–0.9] | 294.3 [290.3–302.4] | 768 | 768 | 5 |

独立微测中扫描 2688 个 token ID，20000 次循环的每次耗时为 0.649 µs。在这个尺度，避免重复分词与物化比省去扫描更重要。前缀／流式／分支／状态对照的最大 logit 差为 0；修改 token 的负对照产生 15.410506 差值，显式回退后重新匹配全新计算。

| ID / gap | Mode | Local compute ms | After-input ms | Total ms | n |
| --- | --- | --- | --- | --- | --- |
| E01 / 0 ms | wait_all | 171.2 [165.1–176.3] | 171.2 [165.1–176.3] | 171.2 [165.1–176.3] | 5 |
| E01 / 0 ms | coalesced_128 | 167.6 [164.5–174.3] | 167.6 [164.5–174.3] | 167.6 [164.5–174.3] | 5 |
| E01 / 0 ms | eager_32 | 383.6 [372.4–389.2] | 383.6 [372.4–389.2] | 383.6 [372.4–389.2] | 5 |
| E01 / 20 ms | wait_all | 163.0 [161.2–178.6] | 168.4 [166.2–183.6] | 488.4 [486.2–503.6] | 5 |
| E01 / 20 ms | coalesced_128 | 188.6 [187.0–192.7] | 51.6 [49.0–55.1] | 371.6 [369.0–375.1] | 5 |
| E01 / 20 ms | eager_32 | 379.2 [376.0–392.5] | 84.2 [78.4–96.7] | 404.2 [398.4–416.7] | 5 |
| E02 / 200 ms | wait_all | 181.6 [169.6–184.3] | 186.6 [170.3–187.4] | 3386.6 [3370.3–3387.4] | 3 |
| E02 / 200 ms | coalesced_128 | 193.9 [180.7–210.8] | 58.6 [48.4–61.6] | 3258.6 [3248.4–3261.6] | 3 |
| E02 / 200 ms | eager_32 | 382.4 [376.7–388.0] | 28.7 [28.4–28.8] | 3228.7 [3228.4–3228.8] | 3 |

这里回放的是已经分词的输入：512 个新 token，每段 32 个。不含云端传输、聊天模板或生成。E02 保留原始样本，但没有当时的源码哈希／快照。无输入间隔时，32-token 急切解码比等待慢 2.24 倍。较长输入窗口有利于隐藏准备工作，但绝对节省量仍受关键路径限制。

| Operation | Time ms / bytes | n |
| --- | --- | --- |
| Share 2048-token prefix (`seq_cp`) | 0.058 [0.054–0.093] | 5 |
| Recompute same prefix | 436.0 [431.6–439.8] | 5 |
| Shared prefix + 128-token suffix | 48.1 [44.9–49.2] | 5 |
| Recompute full branch | 482.2 [477.6–484.8] | 5 |
| Export in-memory state | 10.2 [4.7–16.4] | 5 |
| Restore in-memory state | 5.6 [4.5–9.7] | 5 |
| Serialized state size | 234,906,296 bytes (224.024 MiB) | 5 |

前缀共享使用 llama.cpp 已有的同池序列复制 API。内存状态恢复与 E10 文件恢复是不同实验。删除序列没有缩小预分配的 364 MiB KV buffer，实测 RSS 也未下降。

## E05–06 · 聊天前端

每个样本统计六轮工具结果追加。E05 每轮保守重算 3 个边界 token，所以 evaluated 为 606 对 588；模板仍完整渲染历史。E06 进一步缓存已验收模板的解析准备，它是独立的同组对照，不能和 E01 叠加计算。

| ID | Prefix tokens | Mode | Frontend ms | Total ms | Tokenized / evaluated | n |
| --- | --- | --- | --- | --- | --- | --- |
| E05 | 345 | full_cached | 49.0 [34.0–233.0] | 293.7 [267.9–459.7] | 4044 / 588 | 5 |
| E05 | 345 | native_checkpoint | 40.7 [35.2–103.0] | 286.6 [261.9–323.0] | 606 / 606 | 5 |
| E05 | 1225 | full_cached | 41.0 [37.8–41.8] | 360.7 [355.3–368.6] | 9324 / 588 | 5 |
| E05 | 1225 | native_checkpoint | 34.8 [31.2–36.5] | 357.4 [346.8–362.8] | 606 / 606 | 5 |
| E06 | 345 | full_cached_control_0 | 62.2 [50.9–92.5] | 310.7 [282.8–336.8] | 4044 / 588 | 5 |
| E06 | 345 | full_cached_control_1 | 51.3 [48.4–73.5] | 303.5 [282.1–310.8] | 4044 / 588 | 5 |
| E06 | 345 | native_checkpoint | 55.4 [40.8–122.4] | 313.1 [277.4–363.0] | 606 / 606 | 5 |
| E06 | 345 | native_prepare_cache | 9.1 [7.6–11.2] | 261.0 [240.0–264.6] | 606 / 606 | 5 |
| E06 | 1225 | full_cached_control_0 | 55.6 [39.1–188.5] | 385.6 [313.8–523.7] | 9324 / 588 | 5 |
| E06 | 1225 | full_cached_control_1 | 60.7 [49.2–82.9] | 390.6 [334.4–415.0] | 9324 / 588 | 5 |
| E06 | 1225 | native_checkpoint | 46.5 [33.9–142.6] | 376.8 [307.8–468.9] | 606 / 606 | 5 |
| E06 | 1225 | native_prepare_cache | 9.0 [7.4–23.3] | 347.5 [313.6–365.9] | 606 / 606 | 5 |

E05 尚不能证明稳定的整体提速。E06 的 1225-token 档前端中位数下降 80.7%，总耗时中位数下降 7.8%（376.843→347.468 ms），观测范围仍重叠。这是暖态准备耗时，不是完整生成 TTFT。

## E07–09 · 上下文存储与临时内存

规范 token 历史存于一个 cxf 块池，分支引用共享前缀。原始文本、token ID 与 KV 是不同的必要表示，不能宣称整条链路只有一份物理数据。14504 个逻辑 token 对应实际保存 14511 个 ID（含 7 个边界尾部 ID）、59392 字节 token 容量与 65260 字节 cxf 分配。

| State | Logical token references | Stored IDs | Token capacity bytes | cxf bytes | New decode tokens |
| --- | --- | --- | --- | --- | --- |
| 8 shared branches | 48000 | 6000 | 24576 | 30444 | 0 |
| Each appends 32 tokens | 48256 | 6256 | 31744 | 37612 | 256 |
| All sessions closed | 0 | 0 | 0 | 0 | — |

48000 个引用可放在共享的 16K 池中；没有实测八套独立 KV 分配作为对照。16K FP16 KV 池仍为 1792 MiB（该模型每个配置 token 为 112 KiB）。token 存储远小于 KV。

![Temporary heap and preparation trade-offs](figures/frontend-memory.svg)

临时堆 = max(0，prepare 调用中的采样进程 malloc 峰值 − 调用前堆)。macOS 以 200 µs 采样并插入阶段探针，可能漏掉短峰值；n=3、暖态重复准备。不含已存在的模型／KV，不是完整请求峰值或显存。内存与计时分开采样。

### E07

提前释放请求／DOM／消息临时对象。

| Shape / size | Result | Mode | Extra heap KiB | Prepare wall ms | n |
| --- | --- | --- | --- | --- | --- |
| single_text / 1024 | OK | old_lifetimes | 49.7 [49.6–72.3] | 11.2 [10.7–13.4] | 3 |
| single_text / 1024 | OK | early_release | 74.6 [48.4–75.5] | 12.8 [11.7–13.0] | 3 |
| single_text / 4096 | OK | old_lifetimes | 200.2 [133.5–210.1] | 20.5 [20.0–25.0] | 3 |
| single_text / 4096 | OK | early_release | 172.7 [111.4–180.5] | 20.5 [19.0–99.6] | 3 |
| single_text / 7168 | OK | old_lifetimes | 214.7 [214.6–319.8] | 23.3 [22.6–23.9] | 3 |
| single_text / 7168 | OK | early_release | 205.2 [175.0–328.7] | 24.3 [23.9–25.3] | 3 |
| single_text / 14336 | OK | old_lifetimes | 591.9 [590.4–971.2] | 36.7 [35.1–37.5] | 3 |
| single_text / 14336 | OK | early_release | 324.9 [316.2–801.4] | 37.2 [36.9–38.5] | 3 |
| single_text / 16384 | FULL (expected rejection) | old_lifetimes | 2707.8 [2600.2–2707.8] | not timed | 3 |
| single_text / 16384 | FULL (expected rejection) | early_release | 2466.0 [2306.0–2466.0] | not timed | 3 |
| single_text / 65536 | FULL (expected rejection) | old_lifetimes | 10355.8 [10355.8–10867.8] | 46.3 [45.7–51.4] | 3 |
| single_text / 65536 | FULL (expected rejection) | early_release | 9154.0 [9154.0–9154.0] | 49.1 [46.8–50.1] | 3 |
| tool_turns / 16 | OK | old_lifetimes | 262.6 [262.4–266.2] | not timed | 3 |
| tool_turns / 16 | OK | early_release | 238.8 [233.8–239.7] | not timed | 3 |
| tool_turns / 128 | OK | old_lifetimes | 1786.2 [1785.2–1823.4] | 37.3 [35.9–38.0] | 3 |
| tool_turns / 128 | OK | early_release | 1595.0 [1581.5–1609.7] | 36.7 [36.4–37.1] | 3 |
| tool_turns / 512 | FULL (expected rejection) | old_lifetimes | 6990.2 [6927.7–7313.7] | 113.9 [112.7–114.2] | 3 |
| tool_turns / 512 | FULL (expected rejection) | early_release | 6280.9 [6185.7–6468.3] | 114.3 [108.8–118.8] | 3 |

### E08

借用消息；基线已经提前释放临时对象。

| Shape / size | Result | Mode | Extra heap KiB | Prepare wall ms | n |
| --- | --- | --- | --- | --- | --- |
| single_text / 1024 | OK | request_json | 46.5 [27.1–51.3] | 11.8 [11.8–13.3] | 3 |
| single_text / 1024 | OK | direct_messages | 51.0 [26.6–57.9] | 12.8 [11.4–14.1] | 3 |
| single_text / 4096 | OK | request_json | 146.1 [132.6–277.4] | 22.7 [19.8–23.3] | 3 |
| single_text / 4096 | OK | direct_messages | 121.2 [47.5–127.3] | 21.6 [21.4–22.6] | 3 |
| single_text / 7168 | OK | request_json | 194.4 [183.8–225.7] | 30.1 [28.3–31.9] | 3 |
| single_text / 7168 | OK | direct_messages | 174.0 [67.8–393.0] | 30.8 [28.7–31.7] | 3 |
| single_text / 14336 | OK | request_json | 304.6 [304.6–330.6] | 36.0 [34.8–44.4] | 3 |
| single_text / 14336 | OK | direct_messages | 321.9 [203.7–681.0] | 41.5 [35.9–47.8] | 3 |
| single_text / 16384 | FULL (expected rejection) | request_json | 2338.0 [2290.0–2370.0] | not timed | 3 |
| single_text / 16384 | FULL (expected rejection) | direct_messages | 2664.7 [2337.7–2664.7] | not timed | 3 |
| single_text / 65536 | FULL (expected rejection) | request_json | 10825.1 [10130.0–10825.1] | 73.8 [49.6–126.6] | 3 |
| single_text / 65536 | FULL (expected rejection) | direct_messages | 10129.7 [10129.7–10129.7] | 77.4 [62.1–79.8] | 3 |
| tool_turns / 16 | OK | request_json | 238.9 [231.7–244.9] | not timed | 3 |
| tool_turns / 16 | OK | direct_messages | 226.8 [219.5–234.6] | not timed | 3 |
| tool_turns / 128 | OK | request_json | 1594.4 [1585.0–1680.9] | 47.4 [42.2–52.3] | 3 |
| tool_turns / 128 | OK | direct_messages | 1493.2 [1486.5–1588.9] | 45.7 [45.7–86.4] | 3 |
| tool_turns / 512 | FULL (expected rejection) | request_json | 6468.8 [6259.8–6581.7] | 126.6 [112.2–144.2] | 3 |
| tool_turns / 512 | FULL (expected rejection) | direct_messages | 5923.0 [5858.1–6261.7] | 114.2 [104.1–117.1] | 3 |

### E09

直接 Jinja 值、直接输出收集、有界分词缓冲的组合改动。

| Shape / size | Result | Mode | Extra heap KiB | Prepare wall ms | n |
| --- | --- | --- | --- | --- | --- |
| single_text / 1024 | OK | normalized_json | 59.5 [50.6–62.2] | 11.1 [10.7–11.4] | 3 |
| single_text / 1024 | OK | jinja_values | 58.1 [34.2–60.9] | 10.9 [10.5–11.0] | 3 |
| single_text / 4096 | OK | normalized_json | 122.6 [81.7–237.0] | 17.9 [17.5–18.8] | 3 |
| single_text / 4096 | OK | jinja_values | 56.9 [53.9–73.3] | 18.3 [17.9–19.6] | 3 |
| single_text / 7168 | OK | normalized_json | 67.1 [66.6–417.0] | 22.0 [21.7–22.1] | 3 |
| single_text / 7168 | OK | jinja_values | 84.0 [79.5–171.1] | 22.1 [21.5–23.6] | 3 |
| single_text / 14336 | OK | normalized_json | 511.7 [410.8–608.9] | 34.6 [34.3–34.7] | 3 |
| single_text / 14336 | OK | jinja_values | 141.3 [125.0–214.4] | 35.1 [34.9–36.8] | 3 |
| single_text / 16384 | FULL (expected rejection) | normalized_json | 2280.7 [1896.7–2465.7] | not timed | 3 |
| single_text / 16384 | FULL (expected rejection) | jinja_values | 1960.7 [1960.7–2433.7] | not timed | 3 |
| single_text / 65536 | FULL (expected rejection) | normalized_json | 10129.7 [10129.7–10824.7] | 48.9 [46.2–50.0] | 3 |
| single_text / 65536 | FULL (expected rejection) | jinja_values | 10193.7 [10193.7–10888.7] | 47.3 [45.6–49.7] | 3 |
| tool_turns / 16 | OK | normalized_json | 220.4 [218.5–220.9] | not timed | 3 |
| tool_turns / 16 | OK | jinja_values | 186.2 [180.0–190.0] | not timed | 3 |
| tool_turns / 128 | OK | normalized_json | 1490.9 [1487.7–1493.7] | 35.6 [35.3–35.8] | 3 |
| tool_turns / 128 | OK | jinja_values | 1192.2 [1184.7–1192.8] | 37.1 [35.6–37.6] | 3 |
| tool_turns / 512 | FULL (expected rejection) | normalized_json | 5939.8 [5859.3–6010.6] | 118.6 [102.7–129.7] | 3 |
| tool_turns / 512 | FULL (expected rejection) | jinja_values | 4671.8 [4666.8–4766.6] | 119.3 [103.1–130.1] | 3 |

single_text 的 size 是夹具单词数，不是实际模型 token 数；tool_turns 是工具记录条数。FULL 行是被拒绝输入，不能算成功长上下文验收。E08 长文本临时堆反而增加（304.6→321.9 KiB）；E09 的 7.3K-token 档也增加（67.1→84.0 KiB），64K-word 拒绝档多占 64 KiB 缓冲。E09 长文本准备耗时 34.581→35.085 ms，没有稳定的整体提速。整体 RSS 约 2480 MiB，72.4% 降幅仅涉及约 370 KiB 的临时堆。

## E10 · 提前恢复 KV

同一前缀被逻辑逐出后，从私有序列文件恢复。`late_hint` 在上下文装配后恢复；`early_hint` 与装配／受控等待重叠。每种模式 n=7；同一存活引擎、会话、修订号与 token 池，快照 token_count=0。OS 文件缓存暖态，不是冷 SSD 基准。

| Words / new tools / history / window | Mode | Assembly ms | Actual overlap ms | After-submit prepare ms | After-submit first token ms | Total first token ms | n |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4096 / 1 / 0 / 0 ms | late_hint | 0.3 [0.2–0.3] | 0.0 [0.0–0.0] | 41.7 [40.9–57.7] | 80.4 [79.4–98.0] | 80.6 [79.7–98.3] | 7 |
| 4096 / 1 / 0 / 0 ms | early_hint | 0.3 [0.2–0.3] | 0.3 [0.2–0.3] | 42.4 [40.4–47.0] | 81.1 [78.4–86.5] | 81.4 [78.6–86.7] | 7 |
| 1024 / 1 / 128 / 0 ms | late_hint | 12.2 [12.0–13.2] | 0.0 [0.0–0.0] | 71.4 [61.4–98.4] | 123.2 [112.5–161.5] | 135.3 [124.7–173.5] | 7 |
| 1024 / 1 / 128 / 0 ms | early_hint | 12.7 [12.5–44.4] | 12.7 [12.5–44.4] | 51.6 [50.0–134.9] | 113.0 [100.4–242.4] | 125.5 [113.1–286.9] | 7 |
| 1024 / 128 / 0 / 0 ms | late_hint | 12.9 [12.7–16.8] | 0.0 [0.0–0.0] | 12.0 [11.8–14.5] | 2745.0 [2642.0–3111.7] | 2757.8 [2656.5–3124.5] | 7 |
| 1024 / 128 / 0 / 0 ms | early_hint | 13.6 [12.5–15.8] | 11.4 [11.0–13.5] | 0.0 [0.0–0.0] | 2846.1 [2592.2–3232.2] | 2858.6 [2605.0–3246.7] | 7 |
| 4096 / 1 / 0 / 25 ms | late_hint | 0.3 [0.3–0.4] | 0.0 [0.0–0.0] | 48.5 [42.5–66.9] | 100.4 [86.9–126.7] | 129.1 [117.2–157.1] | 7 |
| 4096 / 1 / 0 / 25 ms | early_hint | 0.3 [0.3–0.5] | 28.2 [25.4–30.3] | 26.8 [13.5–44.0] | 72.9 [53.0–84.3] | 98.4 [83.3–113.4] | 7 |
| 4096 / 1 / 0 / 100 ms | late_hint | 0.7 [0.5–0.8] | 0.0 [0.0–0.0] | 62.6 [56.7–87.7] | 107.6 [100.7–131.0] | 213.2 [202.1–236.8] | 7 |
| 4096 / 1 / 0 / 100 ms | early_hint | 0.4 [0.3–0.5] | 51.2 [45.7–58.9] | 0.0 [0.0–0.0] | 43.3 [42.7–46.9] | 147.4 [145.2–148.4] | 7 |
| 4096 / 1 / 0 / 250 ms | late_hint | 0.7 [0.5–3.4] | 0.0 [0.0–0.0] | 81.3 [66.1–103.3] | 127.1 [111.0–148.0] | 380.9 [366.7–402.3] | 7 |
| 4096 / 1 / 0 / 250 ms | early_hint | 0.6 [0.4–0.7] | 60.8 [46.8–73.4] | 0.0 [0.0–0.0] | 45.2 [43.5–48.0] | 298.7 [296.8–301.7] | 7 |

普通装配约 0.26 ms，总延迟未改善（80.635→81.361 ms）。已有密集历史的中位数改善（135.265→125.488 ms），但只有 5/7 对更快，提前组最大值达 286.886 ms。大量新 prefill 的一组反而变慢（2757.792→2858.619 ms）。100 ms 人工窗口中，实际重叠为 51.206 ms [45.734–58.911]。两组恢复耗时本身有波动，总中位数差不能全部归因于重叠。

4257-token 快照为 465.66 MiB，观测保存成本为 59.6–157.6 ms，恢复阶段对照不含这部分。不宣称 fsync 持久化、崩溃恢复、外部快照导入、物理 KV buffer 缩容或自动逐出预测。队列／票据／快照上限和取消／过期修订保护已测试。

## E11 · 流式输入、预填充与文件工具

![Streaming preparation results](figures/stream-latency.svg)

6 个受控场景 × 3 种模式 × 7 次重复 = 126 个计时样本，另有 63 条文件时间线与 2 条状态记录。输入为 16 个不可变语义单元加结束帧，线缆分块不超过 7 字节。结束帧紧跟最后一段，无额外 EOF 间隔。模型加载与初始 538-token 上下文不计入。每段是独立、完整的本地 user-message 单元，不是随意追加进同一消息。

`wait_all`：等完整输入／文件处理后再准备。`stream_coalesced`：完整单元按最小 128-token 批量预填充。`stream_eager`：更小更新即刷新。三种模式的最终事件边界与输入 token 数相同。文件场景先传三段 C 源码、序号 4 的 file_end，再传 12 段文本；部署时固定的测试命令编译并运行完整文件。

| Scenario / gap | Mode | Total ready ms | After-input ready ms | Local prefill ms | Input decode calls | n |
| --- | --- | --- | --- | --- | --- | --- |
| text_prefill / 0 ms | wait_all | 144.0 [139.9–147.3] | 143.9 [139.7–147.2] | 143.0 [138.9–146.2] | 2.0 [2.0–2.0] | 7 |
| text_prefill / 0 ms | stream_coalesced | 145.6 [140.7–159.9] | 145.5 [140.6–159.8] | 144.3 [139.6–158.6] | 2.0 [2.0–3.0] | 7 |
| text_prefill / 0 ms | stream_eager | 148.2 [139.5–159.0] | 148.1 [139.4–158.9] | 147.0 [138.3–157.8] | 3.0 [2.0–3.0] | 7 |
| text_prefill / 20 ms | wait_all | 473.5 [468.1–476.0] | 151.8 [144.2–153.1] | 150.1 [142.4–151.3] | 2.0 [2.0–2.0] | 7 |
| text_prefill / 20 ms | stream_coalesced | 367.9 [363.4–372.2] | 47.1 [43.0–48.7] | 234.0 [211.6–241.2] | 6.0 [6.0–6.0] | 7 |
| text_prefill / 20 ms | stream_eager | 355.1 [353.2–362.6] | 35.0 [32.8–39.5] | 323.4 [318.7–329.6] | 16.0 [16.0–16.0] | 7 |
| text_prefill / 100 ms | wait_all | 1764.4 [1758.5–1807.6] | 161.3 [154.1–205.0] | 159.0 [153.1–201.0] | 2.0 [2.0–2.0] | 7 |
| text_prefill / 100 ms | stream_coalesced | 1637.2 [1625.9–1666.6] | 35.2 [23.3–65.8] | 259.5 [215.2–283.1] | 6.0 [6.0–6.0] | 7 |
| text_prefill / 100 ms | stream_eager | 1628.6 [1625.1–1665.6] | 28.5 [23.9–64.2] | 396.5 [370.0–593.4] | 16.0 [16.0–17.0] | 7 |
| complete_file_test / 0 ms | wait_all | 611.0 [561.6–1262.1] | 610.9 [561.5–1262.0] | 136.5 [127.7–156.4] | 2.0 [2.0–2.0] | 7 |
| complete_file_test / 0 ms | stream_coalesced | 604.8 [468.3–1300.3] | 604.6 [468.1–1300.2] | 154.3 [129.7–194.7] | 2.0 [2.0–3.0] | 7 |
| complete_file_test / 0 ms | stream_eager | 481.6 [438.6–558.9] | 481.5 [438.5–558.9] | 161.8 [142.9–204.8] | 4.0 [3.0–4.0] | 7 |
| complete_file_test / 20 ms | wait_all | 1061.4 [879.5–1271.0] | 737.3 [557.8–948.1] | 135.7 [133.3–143.1] | 2.0 [2.0–2.0] | 7 |
| complete_file_test / 20 ms | stream_coalesced | 619.0 [589.5–751.0] | 299.0 [268.6–426.5] | 164.9 [151.3–176.2] | 3.0 [2.0–3.0] | 7 |
| complete_file_test / 20 ms | stream_eager | 619.7 [509.6–695.1] | 295.8 [187.2–362.4] | 393.0 [297.5–492.4] | 6.0 [6.0–11.0] | 7 |
| complete_file_test / 100 ms | wait_all | 2378.1 [2207.0–2557.7] | 773.1 [602.8–956.7] | 135.9 [134.0–157.3] | 2.0 [2.0–2.0] | 7 |
| complete_file_test / 100 ms | stream_coalesced | 1655.5 [1632.7–1674.0] | 52.1 [27.7–72.1] | 238.2 [216.1–260.1] | 5.0 [4.0–5.0] | 7 |
| complete_file_test / 100 ms | stream_eager | 1639.7 [1631.0–1658.0] | 34.7 [27.7–53.0] | 495.4 [401.6–547.1] | 15.0 [14.0–16.0] | 7 |

100 ms 间隔时，两种流式模式的七次文件工具均在输入结束前完成，wait_all 均未提前完成。20 ms 时工具尚未提前完成，但执行已部分重叠。文本／文件在 20／100 ms 档，合批模式均为 7/7 对更快；七对不能证明 p95/p99 或运行稳定性。无间隔纯文本未改善；无间隔文件波动很大，合批组最大值达 1300.267 ms。

![Latency versus execution trade-off](figures/stream-tradeoff.svg)

纯文本 100 ms 档三种模式均计算 701 个输入 token。输入 decode 调用由 2→6→16，累计本地 prefill 执行由 158.956→259.494→396.539 ms，同时输入后等待降为 161.341→35.166→28.473 ms。延迟改善伴随更多小批次执行；未测 FLOP／能耗。部分文件／渲染墙钟时间很大且波动，尚未剖析争用原因。

“Ready” 指完整输入、当前有效版本收据和 assistant header 都已形成 KV，尚未进入最终回调。回调包含测试用全量分词 oracle 和最多 16-token 预览；first-token／output 字段含 oracle 开销，不是总结质量或完整生成基准。所有字段仍保留在原始数据与指标 CSV 中。

## 正确性、能力与未验证项

| Category | Result | Evidence / scope |
| --- | --- | --- |
| Native context/chat | PASS | E03–04, E07–11; full-token and greedy oracles, rollback, budgets, failure recovery |
| Scripted tool executor | PASS | E04; read → compile FAIL → write → compile PASS → read; actions supplied by test |
| KV worker / stream | PASS | E10–11; cancellation, stale versions, bounded queues, cleanup, file feedback before end |
| CLI and default regression | PASS | E11; replay 6 cases, native 5 cases, make test; expected nonzero exits are intentional |
| ASan / UBSan | PASS (partial instrumentation) | cxf/adapters instrumented; prebuilt llama/common/Metal libraries excluded |
| Real model: one file read | PASS, n=1 | E04; two calls, receipt-based answer |
| Real model: instructed C repair | FAIL, n=1 | E04; FORMAT at first action, zero tools dispatched |
| Historical HTTP C repair | FAIL, two individual probes | E12; sanitized summaries; earlier protocol, no independently passing final program |
| Windows/CUDA, live cloud SSE, automatic agentctl integration | NOT VALIDATED | Host/replay interfaces only; second machine acceptance pending |
| Physical KV release, cold SSD, tail stability, general coding/summarization | NOT VALIDATED | Do not extrapolate the latency/temporary-heap results |

逐项结果见 [validation.csv](data/validation.csv)。不把模型能力、预期拒绝测试和实现正确性合成一个“总通过率”。

## E13 · 本机耗时测算

独立 C 估算器固定占 3120 字节，用批次调用数、新 token 和 attention-pair 工作量特征估计暖态 prefill。机型／运行时／模型指纹用于隔离 profile，不凭机型填写吞吐；未改变推理或调度行为。

63 条标定：前缀 0/2048/6144 × 新 token 32/128/512 × 7。84 条评价使用不同形状：前缀 0/1024/4096 × 16/64/256/768 × 7。固定 token/s 基线也使用全部标定数据；冻结模型不用评价标签；在线每条先预测再观察。各形状预热、模型加载和前缀建立不计入服务时间。

![Prediction error and online correction](figures/cost-estimation.svg)

| Mode | Group | n | MAE ms | WAPE % | MAPE % | Max abs error ms | Signed bias ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fixed | all | 84 | 68.594 | 65.87 | 82.84 | 287.873 | 46.624 |
| fixed | inside_frozen_domain | 42 | 36.284 | 61.63 | 77.68 | 98.875 | 28.515 |
| fixed | outside_frozen_domain | 42 | 100.904 | 67.55 | 87.99 | 287.873 | 64.734 |
| frozen | all | 84 | 15.991 | 15.36 | 15.77 | 105.359 | 13.649 |
| frozen | inside_frozen_domain | 42 | 12.258 | 20.82 | 20.66 | 44.934 | 11.944 |
| frozen | outside_frozen_domain | 42 | 19.724 | 13.20 | 10.87 | 105.359 | 15.354 |
| online | all | 84 | 10.440 | 10.03 | 14.65 | 75.717 | 4.495 |
| online | inside_frozen_domain | 42 | 7.642 | 12.98 | 17.02 | 22.643 | 6.915 |
| online | outside_frozen_domain | 42 | 13.238 | 8.86 | 12.29 | 75.717 | 2.075 |

MAE 为平均绝对误差；WAPE=绝对误差总和/实际耗时总和；MAPE 为逐样本相对误差的平均。正 bias 表示耗时高估，用于提前量会更早启动。在线纠正会学习先前评价样本，属于先预测后学习；不是全程不接触评价数据。域内只按范围判断，不保证准确；评价中一半超出冻结模型的新 token 范围。

| Prefix | New tokens | Actual ms median [min–max] | Fixed / frozen / online MAE ms | n |
| --- | --- | --- | --- | --- |
| 0 | 16 | 25.3 [20.6–30.9] | 16.12 / 2.81 / 3.00 | 7 |
| 0 | 64 | 22.7 [19.8–27.3] | 12.15 / 4.85 / 6.27 | 7 |
| 0 | 256 | 44.1 [41.0–46.2] | 96.60 / 1.82 / 1.99 | 7 |
| 0 | 768 | 139.3 [131.6–143.1] | 282.36 / 5.69 / 6.04 | 7 |
| 1024 | 16 | 25.3 [24.3–27.7] | 16.99 / 1.48 / 2.79 | 7 |
| 1024 | 64 | 27.2 [26.3–34.1] | 6.37 / 7.57 / 8.12 | 7 |
| 1024 | 256 | 60.7 [58.5–65.2] | 78.31 / 15.64 / 14.73 | 7 |
| 1024 | 768 | 204.8 [198.1–213.3] | 214.55 / 28.48 / 25.45 | 7 |
| 4096 | 16 | 38.0 [35.2–44.5] | 29.88 / 5.59 / 10.40 | 7 |
| 4096 | 64 | 50.4 [46.7–55.5] | 15.97 / 10.73 / 3.65 | 7 |
| 4096 | 256 | 146.1 [134.2–158.2] | 8.31 / 32.93 / 11.10 | 7 |
| 4096 | 768 | 466.5 [434.0–508.9] | 45.52 / 74.31 / 31.74 | 7 |

估算器开销单独测量（10 组，折算每次调用）：

| Operation | µs median [min–max] |
| --- | --- |
| predict | 0.0860 [0.0650–0.2848] |
| observe/refit | 3.3650 [2.6050–24.1900] |

模型结构公式给出每 token 114688 字节（112 KiB）的 FP16 KV payload：28 层×8 KV heads×(128 K+128 V)×2 字节。这是该模型的 payload，不是进程内存。窗口最多 64 条数值观测，无堆分配。仍有较大的最大误差，后续调度必须留余量；误差降低不等于已实测推理加速。冷启动、恢复 I/O、排队、Agent ETA、一般程序复杂度和 Windows/CUDA 均未测算。

独立 C 单测、ASan/UBSan 与默认回归通过；真实模型核对 canonical token、准确新增 token／batch 数，以及 21 种形状的从头 KV greedy 结果。见 [D-COST](../design/cost-estimator-v1.md)，逐条预测与反例保留在 E13。

## E14 · 硬件 Roofline 公式对照

新增可选纯 C 估算器，采用标准 GEMM 的 2MNK 和逐算子 max(F/P, B/BW) Roofline；Qwen3 GGUF 提供实际矩阵尺寸及 Q8_0 字节。新测量沿用 E13 的 63/84 标定／评价网格，每个实测任务同时比较五种预测。E13 保持原样；下面只在 E14 内作比较。

| Same GGML/Metal primitive | Effective rate | Samples |
| --- | --- | --- |
| Q8_0 GEMM K1024 / N3072 / M512 | 1.785 TFLOP/s | 7 |
| F16 GEMM K128 / N4096 / M512 | 0.705 TFLOP/s | 7 |
| 64 MiB copy (read + write) | 37.387 GB/s | 7 |

有效速率来自两轮预热后的同步墙钟微测，不是厂商峰值。GEMM FLOPs 未计量化指令；F16 GEMM 仅代理 attention 吞吐，实际融合 kernel 的利用率和 IO 不同。访存假设每 chunk 一次 KV 读取，省略 norm、RoPE 和激活，因此不是已验证的物理耗时下界。来源：[GEMM](https://docs.nvidia.com/deeplearning/performance/dl-performance-matrix-multiplication/index.html)、[Roofline](https://docs.nvidia.com/nsight-compute/ProfilingGuide/index.html#roofline-charts)、[FlashAttention IO](https://arxiv.org/abs/2205.14135)。

![Raw and calibrated Roofline errors](figures/roofline-estimation.svg)

| Mode | Group | n | MAE ms | WAPE % | MAPE % | Max abs error ms | Signed bias ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fixed | all | 84 | 51.115 | 58.63 | 72.75 | 195.662 | 24.576 |
| fixed | inside_frozen_domain | 42 | 27.086 | 55.25 | 66.78 | 69.843 | 15.766 |
| fixed | outside_frozen_domain | 42 | 75.144 | 59.95 | 78.71 | 195.662 | 33.385 |
| frozen | all | 84 | 5.526 | 6.34 | 11.08 | 18.811 | 1.194 |
| frozen | inside_frozen_domain | 42 | 2.923 | 5.96 | 4.64 | 10.525 | 2.695 |
| frozen | outside_frozen_domain | 42 | 8.129 | 6.49 | 17.51 | 18.811 | -0.307 |
| online | all | 84 | 3.931 | 4.51 | 9.50 | 11.377 | -0.004 |
| online | inside_frozen_domain | 42 | 2.787 | 5.69 | 5.62 | 9.187 | 2.728 |
| online | outside_frozen_domain | 42 | 5.075 | 4.05 | 13.39 | 11.377 | -2.736 |
| roofline | all | 84 | 236.315 | 271.04 | 194.35 | 1124.549 | 236.299 |
| roofline | inside_frozen_domain | 42 | 129.031 | 263.20 | 229.06 | 361.295 | 129.031 |
| roofline | outside_frozen_domain | 42 | 343.598 | 274.11 | 159.64 | 1124.549 | 343.568 |
| roofline_calibrated | all | 84 | 5.281 | 6.06 | 9.97 | 18.808 | 1.431 |
| roofline_calibrated | inside_frozen_domain | 42 | 2.910 | 5.94 | 4.59 | 10.517 | 2.696 |
| roofline_calibrated | outside_frozen_domain | 42 | 7.651 | 6.10 | 15.35 | 18.808 | 0.167 |

原始 Roofline 明显更差，表明当前速率与流量／算子近似组合不能直接预测，尚未拆分各误差来源。校准用 linear 耗时、attention 耗时、decode 调用数三个非负系数，只使用与原三参数冻结模型相同的 63 条标签。MAE 5.281 对 5.526 ms 只是单次运行的小差异，不能说明有稳定优势。原在线预测仍更好，为 3.931 ms，但会学习先前评价标签。保留原公式的负结果，没有按评价数据调参或换轮次挑成绩。

单 chunk 原公式估算开销：0.0144 [0.0142–0.0148] µs; 10 组，每组 5000 次。校准预测／refit 的开销本轮未单独计时；每份校准状态 3120 字节，无堆分配或上下文副本。21 形状从头 KV greedy、规范 token、准确 token／batch 计数、单测、ASan/UBSan 和默认回归通过。未改变调度；预测误差降低不等于推理提速。

## E15 · 原公式偏差排查与修正

独立 Python 复算与 E14 的147条 FLOP／字节／时间记录一致，未发现 2MNK 算术或单位换算错误。固定版本 Qwen3 源码确认实际算量描述有缺口：最后一层在 FFN 前选择输出行。新增可选 last_layer_ffn_tokens，当前原生路径显式传1；零值保留旧口径，调用者需重编译。没有修改推理执行或调度。

速率诊断采用深度1／16的依赖图，每级独立 weight／KV buffer，预热2次后保留7次同步墙钟时间。速率=增加工作量/中位耗时差，深度观测范围相交则拒绝探针。Q8／F16 矩阵乘法交替转置尺寸；attention 改用实际 head-interleaved stride、F32 Q／累积、FP16 KV、Hq16／Hkv8、dk=dv128、prefix2048／new512、n_kv_max=0 的 dense ggml_flash_attn_ext。首个开发探针误设 sparse 提示，正式运行前已修正，开发记录保留并排除。

| Rate (decimal units) | Initial isolated wall rate | Repeated after graph probes | Dependent-graph slope |
| --- | --- | --- | --- |
| Q8 GEMM TFLOP/s | 1.758 | 6.628 | 10.305 |
| F16 GEMM TFLOP/s | 0.685 | 2.011 | 3.217 |
| Copy read+write GB/s | 62.427 | 64.311 | 70.537 |

Dense FlashAttention 斜率：2.765 TFLOP/s; 按逻辑 causal FLOPs 归一化，不是物理峰值。Q8深度1／16中位0.514／5.203ms，斜率给出0.3126ms/算子、截距0.2014ms/图；稍后重复完全相同的旧探针也明显更快。这证明图规模与测量顺序有影响，但没有GPU频率／温度遥测，不能指认为降频或某个单一频率原因。F16与FlashAttention是不同kernel，速率不可互换。

![Roofline diagnostic ablations](figures/roofline-diagnosis.svg)

| E15 mode (same 84 jobs) | MAE ms | WAPE % | Max abs error ms | Signed bias ms |
| --- | --- | --- | --- | --- |
| fixed | 54.064 | 60.87 | 214.199 | 30.368 |
| frozen | 10.117 | 11.39 | 55.268 | 3.451 |
| online | 6.434 | 7.24 | 37.448 | 0.246 |
| legacy | 240.283 | 270.53 | 1157.789 | 238.254 |
| math_only | 237.527 | 267.42 | 1149.867 | 235.493 |
| bandwidth_only | 240.035 | 270.25 | 1157.176 | 237.838 |
| linear_only | 129.148 | 145.40 | 838.715 | 126.402 |
| attention_only | 103.888 | 116.96 | 300.015 | 99.014 |
| rate_only | 13.845 | 15.59 | 53.735 | -13.845 |
| corrected | 14.220 | 16.01 | 54.856 | -14.220 |
| corrected_calibrated | 9.133 | 10.28 | 54.200 | 3.654 |

legacy在本轮重测E14式孤立速率；math_only只修最后FFN算量；bandwidth_only／linear_only／attention_only各只替换一项速率；rate_only换全部速率但保留旧算量；corrected组合修正。全部共享每个实测任务。大偏差主要来自算力速率／算子错配，带宽不是主因。仅速率修正MAE13.845ms，加入语义正确的FFN算量后略变差至14.220ms，表明存在误差补偿。校准修正版仅用63条标定及原有三个系数，MAE9.133ms，原frozen为10.117ms，原先预测后学习online仍更好，为6.434ms。没有按评价集调参或挑运行；单轮差异不是稳定提速证明。

| Corrected estimator overhead (per call) | µs median [min–max] |
| --- | --- |
| raw estimate | 0.0187 [0.0182–0.0198] |
| calibrated predict | 0.0753 [0.0656–0.0826] |
| calibrated observe/refit | 1.9475 [1.9100–2.0300] |

C单测、ASan/UBSan和默认回归在计时前通过；21形状从头KV greedy、规范token和精确token／batch核对通过。E15共278条，含56条深度探针、42条孤立探针。真实DRAM流量、纯GPU时间和频率仍未测；合成数据、单一速率形状、小batch vec kernel、padding、缓存和省略算子仍是限制。修正原公式最大误差仍54.856ms。E13／E14保持当时版本，当前源码哈希看E15；预测误差降低不是模型推理提速。

## E16–17 · batch／上下文拆分与公平在线对照

先纠正训练信息口径：此前冻结Roofline与原online使用的信息不同。E15事后数值回放中，Roofline online MAE为5.641ms，冻结为9.133、原online为6.434；这是历史回放，不是新推理。E16／E17现将经验、单形状Roofline和形状表均分冻结／公平在线版本；所有在线模型使用相同先前标签与64槽窗口，每条先预测再观察。

每轮独立测batch上限512后128，各63条标定、147条评价，每格7次，共60个从头KV形状oracle。这里batch指一次原生decode的token宽度，不是并发请求数。E16评价prefix0/1024/4096、新token8/16/19/20/64/256/768；E17在E16诊断后换用prefix512/3072/5120、新token12/18/24/48/192/384/640。两轮均保留标定prefix0/2048/6144及新token32/128/512，完整评价工作形状与标定不重叠。

kernel边界有两组证据：固定Metal在query少于20时走FA vec路径；E16独立单层FA探针在prefix2048由19-token的0.4678ms降到20-token的0.1978ms。完整模型也出现同方向突变，平滑token／pair公式无法描述。路由标记来自源码推定，不是GPU计数器；Q8在宽度不超过8时也有小batch路径。

| E16 batch cap | Prefix | 19-token actual ms [min–max] | 20-token actual ms [min–max] |
| --- | --- | --- | --- |
| 512 | 0 | 19.713 [19.160–21.994] | 17.502 [16.485–19.504] |
| 512 | 1024 | 24.097 [23.319–25.372] | 20.540 [20.110–22.577] |
| 512 | 4096 | 39.726 [38.410–45.883] | 27.479 [26.225–31.255] |
| 128 | 0 | 18.854 [17.747–19.086] | 15.899 [15.737–16.903] |
| 128 | 1024 | 22.546 [21.440–23.692] | 19.104 [17.984–19.606] |
| 128 | 4096 | 39.500 [36.959–76.238] | 27.133 [25.230–29.061] |

![Batch boundary and interpolation regression](figures/cost-shape-boundary.svg)

可选表固定960字节，模型标签到来前测6个宽度（8/16/19/20/128/512）和3个context（0/2048/6144），每轮336条深度探针、24条速率记录；按kernel区间插值并逐chunk推进context。E16先插值linear倒速率，再乘token工作量，会人为弯曲节点间时间；小宽度改善，但width64明显高估，负结果保留。E17改为先插值归一化算子时间width/rate，再换回速率；FA原本就插值时间。新评价形状在E17运行前冻结。

| Run | Batch cap | Mode | n | MAE ms | WAPE % | Max abs error ms | Signed bias ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| E16 | 512 | empirical_frozen | 147 | 5.616 | 8.69 | 49.112 | -4.604 |
| E16 | 512 | empirical_online | 147 | 5.127 | 7.94 | 48.041 | -1.559 |
| E16 | 512 | roof_raw | 147 | 16.450 | 25.47 | 84.623 | -16.450 |
| E16 | 512 | roof_frozen | 147 | 4.895 | 7.58 | 50.207 | -3.066 |
| E16 | 512 | roof_online | 147 | 4.748 | 7.35 | 47.540 | -1.351 |
| E16 | 512 | shape_raw | 147 | 7.731 | 11.97 | 73.611 | -4.236 |
| E16 | 512 | shape_frozen | 147 | 5.563 | 8.61 | 56.088 | 1.981 |
| E16 | 512 | shape_online | 147 | 6.589 | 10.20 | 86.048 | 3.552 |
| E16 | 128 | empirical_frozen | 147 | 3.936 | 5.93 | 51.905 | -0.565 |
| E16 | 128 | empirical_online | 147 | 3.893 | 5.86 | 49.666 | -1.088 |
| E16 | 128 | roof_raw | 147 | 16.205 | 24.40 | 89.463 | -16.144 |
| E16 | 128 | roof_frozen | 147 | 4.055 | 6.10 | 51.667 | -0.231 |
| E16 | 128 | roof_online | 147 | 4.094 | 6.16 | 49.749 | -0.877 |
| E16 | 128 | shape_raw | 147 | 4.754 | 7.16 | 37.622 | -0.209 |
| E16 | 128 | shape_frozen | 147 | 5.076 | 7.64 | 32.967 | 3.850 |
| E16 | 128 | shape_online | 147 | 4.508 | 6.79 | 35.762 | 2.549 |
| E17 | 512 | empirical_frozen | 147 | 6.148 | 7.22 | 19.986 | -0.307 |
| E17 | 512 | empirical_online | 147 | 3.753 | 4.41 | 19.509 | -0.686 |
| E17 | 512 | roof_raw | 147 | 13.989 | 16.43 | 48.026 | -13.989 |
| E17 | 512 | roof_frozen | 147 | 4.320 | 5.07 | 17.532 | 0.575 |
| E17 | 512 | roof_online | 147 | 3.059 | 3.59 | 20.272 | -0.527 |
| E17 | 512 | shape_raw | 147 | 4.165 | 4.89 | 19.337 | -2.790 |
| E17 | 512 | shape_frozen | 147 | 5.620 | 6.60 | 12.129 | 5.620 |
| E17 | 512 | shape_online | 147 | 2.793 | 3.28 | 8.869 | 2.105 |
| E17 | 128 | empirical_frozen | 147 | 4.369 | 4.75 | 15.469 | 0.187 |
| E17 | 128 | empirical_online | 147 | 3.335 | 3.62 | 16.050 | -1.255 |
| E17 | 128 | roof_raw | 147 | 17.877 | 19.42 | 57.030 | -17.877 |
| E17 | 128 | roof_frozen | 147 | 3.932 | 4.27 | 14.685 | 0.461 |
| E17 | 128 | roof_online | 147 | 2.892 | 3.14 | 14.753 | -1.016 |
| E17 | 128 | shape_raw | 147 | 3.374 | 3.67 | 12.154 | -2.003 |
| E17 | 128 | shape_frozen | 147 | 4.961 | 5.39 | 15.823 | 4.961 |
| E17 | 128 | shape_online | 147 | 1.926 | 2.09 | 8.484 | 1.736 |

![New-shape validation](figures/cost-shape-v2.svg)

E17在相同任务及观察口径下，形状online的MAE相对原online在cap512降低25.6%、cap128降低42.2%；本轮单形状Roofline online也优于原online。这不是普遍优势：E16形状online回退；E17冻结形状校准在两个cap都差于形状raw及单形状冻结。额外探测和校准迁移仍有成本，表本身不能解决运行漂移。

每轮全部42个prefix×new-token×cap单元的方向误差及实际中位／最小／最大／MAD见 [cost-shape-errors.csv](data/cost-shape-errors.csv)。须线／MAD描述波动，不是置信区间。上下文敏感性、宽度kernel切换、chunk次数开销及冻结／在线信息差异分别影响残差；缺少遥测仍不能指认争用。E17改善或跨轮差异均不是推理提速。

| E17 cost | Recorded value |
| --- | --- |
| Shape-table construction | 4797.034 [4797.034–4797.034] ms; 在推理标签之前 |
| Table + one numeric calibration | 960 + 3120 = 4080 bytes; 不复制原文／token／KV |
| Shape predict µs / cap512 | 0.1131 [0.0952–0.1140] |
| Shape observe/refit µs / cap512 | 1.9200 [1.9200–1.9250] |

相关一手研究：[Vidur](https://www.microsoft.com/en-us/research/wp-content/uploads/2024/05/vidur_mlsys24.pdf)分开token算子与上下文敏感算子并使用形状实测模型；[FlashAttention-2](https://arxiv.org/abs/2307.08691)解释工作划分／并行度如何影响有效吞吐；[IBM Roofline＋回归](https://research.ibm.com/publications/predicting-llm-inference-latency-a-roofline-driven-ml-method)组合结构估算与运行开销校准。这些支持方法选择，CUDA／云端结果不能证明Metal准确率；未引入随机森林实现。

两轮各916条，保留失败／回退；C单测、ASan/UBSan、默认回归先于性能通过，各60形状oracle通过。E16 wrapper在native成功后缺re导入，从未改的raw恢复元数据，没有重跑推理，测量／processor哈希分列；E17直接完成。当前估算器哈希看E17，E16哈希对应已被修正的插值。默认Agent调度、Windows/CUDA、真实云流以及纯GPU／DRAM／频率／温度分析仍未验收。

## E18–19 · 冻结校准回退排查

E17开发审计先排除优化器迭代不足：穷举active-set NNLS与原128轮拟合的系数最大差不超过6.6e-9，训练SSE一致。拟合前raw残差的平方量中，512-token任务在cap512／128分别占92.4%／94.6%。E17同标签加权NNLS有所改善，新的三特征残差basis改善更多；这些只作开发分析，不能代替本轮新验证。

E19在策略冻结后测试未测过的cap256／64、prefix1280/3328/5376、新token10/15/21/72/176/352/672。sparse／diverse各用63条标签，在每个prefix内交错采样；sparse保留旧3×3网格，diverse九个点覆盖small／vec／dense路径。形状表新增context7168，覆盖所有标定chunk；旧端点对照保留前三个节点。评价chunk均在6144以内，两种表的评价raw特征完全相同，差异仅来自标定表覆盖。

新增可选C残差模型保留raw先验，拟合calls、new_tokens/512、raw_attention_ms/100；使用有符号系数、权重1/max(actual_ms,20)、加权RMS归一化、围绕零残差的ridge0.01，最终耗时截0。与旧模型同为3参数、64条数值观测。同basis的加权NNLS对照仅从标定标签离线计算，单列原始记录引用，不增加推理样本。

| E19 batch cap | Mode | n | MAE ms | WAPE % | Max abs error ms | Signed bias ms |
| --- | --- | --- | --- | --- | --- | --- |
| 256 | raw | 147 | 7.439 | 7.54 | 35.477 | -5.576 |
| 256 | legacy_clipped_sparse | 147 | 4.399 | 4.46 | 19.409 | -1.195 |
| 256 | legacy_sparse | 147 | 5.331 | 5.40 | 26.225 | -2.076 |
| 256 | legacy_diverse | 147 | 4.486 | 4.55 | 20.514 | -0.539 |
| 256 | weighted_sparse | 147 | 5.256 | 5.33 | 25.418 | -2.203 |
| 256 | weighted_diverse | 147 | 4.519 | 4.58 | 20.452 | -1.172 |
| 256 | residual_sparse | 147 | 4.809 | 4.87 | 25.501 | -2.662 |
| 256 | residual_diverse | 147 | 3.452 | 3.50 | 18.344 | -1.540 |
| 256 | empirical_online | 147 | 3.529 | 3.58 | 13.132 | -1.585 |
| 256 | shape_online | 147 | 3.930 | 3.98 | 16.546 | 1.169 |
| 64 | raw | 147 | 2.183 | 1.77 | 8.368 | 1.346 |
| 64 | legacy_clipped_sparse | 147 | 4.728 | 3.82 | 23.449 | 4.647 |
| 64 | legacy_sparse | 147 | 2.678 | 2.17 | 9.372 | 2.565 |
| 64 | legacy_diverse | 147 | 2.631 | 2.13 | 9.077 | 2.515 |
| 64 | weighted_sparse | 147 | 2.754 | 2.23 | 10.165 | 2.629 |
| 64 | weighted_diverse | 147 | 2.749 | 2.22 | 10.583 | 2.589 |
| 64 | residual_sparse | 147 | 2.664 | 2.16 | 10.130 | 2.515 |
| 64 | residual_diverse | 147 | 2.645 | 2.14 | 11.406 | 2.421 |
| 64 | empirical_online | 147 | 3.321 | 2.69 | 11.545 | -1.748 |
| 64 | shape_online | 147 | 1.683 | 1.36 | 8.108 | 1.230 |

![Coverage and model controls](figures/frozen-calibration.svg)

原因是混合的。cap256下，等量扩覆盖使旧模型MAE5.331→4.486ms，在该覆盖上换残差模型为3.452ms；仅改权重没有一致收益。补表覆盖在cap64改善4.728→2.678，但cap256反而4.399→5.331，说明存在误差补偿。cap64的raw2.183ms仍优于全部冻结校准，包括新residual/diverse的2.645ms；补覆盖并不能保证三个全局修正系数泛化。

训练误差进一步区分了拟合与泛化：cap64／sparse的raw训练MAE1.792ms，残差拟合降到1.045；但新形状误差从raw2.183升到2.664ms。全部训练指标见 [frozen-calibration-training.csv](data/frozen-calibration-training.csv)，42个验证单元×10种方案见 [frozen-calibration-errors.csv](data/frozen-calibration-errors.csv)。冻结方案不使用评价标签；online基线仅在每次预测之后学习。

| Cap | Anchor prefix/new | Before calibration ms | After calibration ms | After evaluation ms |
| --- | --- | --- | --- | --- |
| 256 | 0/32 | 15.592 [15.350–16.486] | 16.488 [15.412–16.705] | 16.531 [15.597–16.569] |
| 256 | 2048/17 | 27.253 [27.102–27.918] | 27.331 [27.234–27.387] | 27.248 [27.233–27.514] |
| 256 | 6144/512 | 363.472 [362.888–365.052] | 377.057 [376.397–377.996] | 374.308 [372.548–376.706] |
| 64 | 0/32 | 15.485 [15.327–16.284] | 15.588 [15.477–15.859] | 15.415 [15.368–16.376] |
| 64 | 2048/17 | 27.168 [27.051–28.121] | 27.170 [27.081–27.230] | 27.127 [26.945–27.154] |
| 64 | 6144/512 | 446.056 [444.423–446.357] | 444.944 [443.155–445.124] | 443.846 [441.423–444.356] |

锚点每阶段3次，全部排除在拟合外。cap256长锚点363.472→377.057ms，而窄锚点基本不变；cap64长锚点变化较小。阶段波动确实存在且依赖工作量，但没有频率／温度／DRAM／GPU时间遥测，不能指认硬件原因。覆盖与模型效果不可相加，两种cap也是顺序运行。

| E19 numeric cost | Value |
| --- | --- |
| Residual state + table | 3632 + 960 = 4592 bytes; no heap/context copy |
| Extended-table construction | 8695.356 [8695.356–8695.356] ms |
| Predict including shape lookup / cap256 µs | 0.1629 [0.1028–0.2090] |
| Residual observe/refit / cap256 µs | 0.4525 [0.2700–0.5700] |

残差ridge采用标准 [L2正则最小二乘结构](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.Ridge.html)，以独立C的3×3 Cholesky直接求解，未引入scikit-learn。共线／零列手算、有符号修正、窗口／漂移与失败原子性单测、ASan/UBSan、默认回归在GPU前通过；78种fresh-KV工作形状的token／greedy／batch核对通过。当前源码哈希看E19。E18保留首次未完成运行的全部849条：cap256完成后，cap64因默认prefill阈值128超过batch64被拒绝；E19仅修测试设置为min(128,batch)，没有重调校准策略或按准确率选运行。E19为1162条native记录＋294条独立引用的离线对照；未改变模型推理或默认调度。

## E20 · 可选残差 Kalman

新C层以40B状态跟踪标量残差偏移，不存heap／上下文。predict只读，不推进Q；仅成功非零任务的observe更新，且必须使用原始未过滤base。profile变化必须独立／重置状态。固定Q/R、稳态初始化的Kalman与EWMA数学等价，本轮验证等价，不把它们宣传为两种独立增益。

新测量用cap256/64、prefix1792/3840/5504及new11/18/26/88/208/400/688，沿用sparse/diverse标定和扩展微表。噪声参数仅由diverse九组标定估计：constant R为组内方差中位数、下限.25ms²；scaled R对截距＋耗时平方做非负拟合。Q=.01R和初值先于评价固定。各层从评价bias0开始，严格先预测后观测，在同一base内使用相同过去任务。这里是新实测的数值C回放，未接真实Agent调度，也不增加独立推理样本。

| Cap | Base | Base MAE ms | EWMA = fixed MAE ms | Scaled R MAE ms | Base RMSE ms | Scaled RMSE ms | Base max ms | Scaled max ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 256 | raw | 5.056 | 4.813 | 4.588 | 7.122 | 6.312 | 24.610 | 20.725 |
| 256 | residual_diverse | 2.913 | 2.790 | 2.834 | 3.925 | 3.740 | 12.914 | 11.865 |
| 256 | shape_online | 3.173 | 3.073 | 3.147 | 4.046 | 3.887 | 9.582 | 9.778 |
| 64 | raw | 4.748 | 3.290 | 3.944 | 6.131 | 5.201 | 16.159 | 14.608 |
| 64 | residual_diverse | 4.687 | 3.440 | 4.024 | 6.441 | 5.649 | 16.629 | 15.723 |
| 64 | shape_online | 1.975 | 1.922 | 1.951 | 2.644 | 2.588 | 9.320 | 8.248 |

![Residual Kalman comparison](figures/kalman-cost.svg)

在当前shape-online基线上，fixed／EWMA的MAE为cap256的3.173→3.073ms（3.2%）和cap64的1.975→1.922ms（2.7%），属于本轮小幅修正。fixed／EWMA在六组base/cap中的五组优于scaled R。cap256/shape-online的scaled R最大误差略恶化9.582→9.778ms；即便fixed平均改善，每个cap仍有10/21格的平均误差变差。测试按形状各连续重复七次，不能据此保证真实异构Agent任务序列同样收益。

全部24项对照、方向偏差和冷状态首14项误差见 [kalman-summary.csv](data/kalman-summary.csv)，504项逐格／方案误差见 [kalman-errors.csv](data/kalman-errors.csv)。[kalman-replay.csv](data/kalman-replay.csv) 的882条层记录索引引用294个原评价任务，不算进1162条native或原始记录总数。未用评价重调Q/R，负结果保留。

引入Gaussian噪声模型本身不保证MAE降低。Kalman最优性依赖模型／噪声假设，针对平方误差，参见 [MathWorks估计文档](https://www.mathworks.com/help/fusion/ug/introduction-to-estimation-filters.html)。以下标准化innovation为描述性诊断；名义±1.96sqrt(Pprior+R)区间不代表已验证的95%保证，工作量残差相关和模型偏差都会破坏它。

| Cap | Base | Filter | Coverage % | z SD | Skew | Excess kurtosis | Lag1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 256 | raw | fixed | 15.646 | 11.854 | 0.413 | -0.068 | 0.146 |
| 256 | raw | scaled | 44.218 | 4.402 | 0.747 | 0.320 | 0.189 |
| 256 | residual_diverse | fixed | 25.850 | 6.825 | 0.003 | 0.273 | 0.157 |
| 256 | residual_diverse | scaled | 54.422 | 2.636 | 0.340 | 0.669 | 0.258 |
| 256 | shape_online | fixed | 17.687 | 7.163 | -0.150 | -0.479 | 0.232 |
| 256 | shape_online | scaled | 52.381 | 2.755 | 0.037 | -0.417 | 0.319 |
| 64 | raw | fixed | 27.211 | 8.278 | -0.302 | 0.169 | 0.360 |
| 64 | raw | scaled | 70.068 | 2.714 | 0.438 | 0.778 | -0.005 |
| 64 | residual_diverse | fixed | 29.252 | 9.007 | -0.465 | 0.417 | 0.351 |
| 64 | residual_diverse | scaled | 69.388 | 2.776 | 0.383 | 0.699 | -0.009 |
| 64 | shape_online | fixed | 36.735 | 4.728 | -0.120 | 0.083 | 0.054 |
| 64 | shape_online | scaled | 68.027 | 2.738 | -0.043 | 0.800 | -0.039 |

名义区间实测覆盖仅15.65–70.07%。标定组内抖动未覆盖跨形状的结构误差，标准化innovation SD为2.64–11.85而非1。两组constant R都触及.25ms²下限；scaled拟合cap256为[1.9193,0]，实际退化成另一固定噪声滤波，cap64为[0,5.5676]。这支持协方差低估／模型失配，覆盖率低本身不能证明分布形状非正态。不能把当前不确定度用于就绪保证；保持可选，默认接入前先验收真实任务序列。

| Layer-only cost | Median [min–max] |
| --- | --- |
| C state bytes | 40 |
| Predict µs | 0.0092 [0.0089–0.0098] |
| Observe µs | 0.0136 [0.0132–0.0147] |

手算Joseph/gain、EWMA等价、step、单尖峰传播及失败原子性测试、ASan/UBSan和完整默认回归先于计时通过。78种fresh-KV形状的规范token／greedy／batch oracle通过；C层预测／协方差／gain及仅标定噪声由Python独立回放核对。当前实测源码哈希看E20；旧证据保持不变。本轮只增加可选估算层，没有推理内核、默认调度或Windows/CUDA提速结论。

## E21 · 真实工具窗口准备

简单EWMA已接到可选原生CLI的test.run包装和同一可调用宿主模块。Native借用worker拥有的engine，所有引擎操作仍在同一owner线程。工具按原权限／参数执行一次，使用真实收据；checkpoint保留已证明的generation-header之前规范前缀。不新建第二个模型／context或持久对话副本。这是串行工具窗口切片，不是完整P0–P4协调器。

性能组实际执行fs.read和部署的C编译／测试进程。每任务三次计时调用；编译测试先失败，实际写入完整修正后再通过两次。同一真实收据通过独立完整模板／token和fresh-KV greedy参考核对。动作确定性选择，用于隔离调度与0.6B决策能力；Native CLI的单次模型探测与计时分列。

resident保留KV，是普通暖态基线；recompute显式逐出KV、保留规范token；restore实际保存同一存活会话的私有文件再逐出。两种非驻留状态分别比较工具后、立即、EWMA定时准备。定时延迟=max(0,工具预计耗时−prefix_tokens×准备ms/token估计−5ms)，alpha=.0951249。初值使用相同的三次真实标定样本，之后各方案只学习自己的过去标签；重复轮转方案顺序。性能窗口没有用sleep填充。

| Case / history words | Mode | n tasks | Task ms [min–max] | After-tool wait sum ms | Tool sum ms | Save sum ms | Early-hold sum ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| read / 128 | resident | 7 | 65.36 [64.89–67.58] | 65.15 [64.68–67.37] | 0.13 [0.11–0.13] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 128 | prefill_late | 7 | 292.26 [291.12–293.58] | 291.92 [290.81–293.24] | 0.14 [0.12–0.15] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 128 | prefill_immediate | 7 | 291.63 [290.46–294.93] | 291.25 [290.11–294.53] | 0.16 [0.14–0.17] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 128 | prefill_timed | 7 | 291.54 [290.07–295.09] | 291.17 [289.69–294.71] | 0.15 [0.13–0.18] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 128 | restore_late | 7 | 113.25 [93.82–127.00] | 79.51 [77.15–84.64] | 0.14 [0.13–0.35] | 34.01 [16.32–48.36] | 0.00 [0.00–0.00] |
| read / 128 | restore_immediate | 7 | 110.11 [94.95–120.74] | 79.07 [78.43–79.85] | 0.14 [0.14–0.15] | 30.89 [15.73–40.85] | 0.00 [0.00–0.00] |
| read / 128 | restore_timed | 7 | 116.27 [95.41–137.18] | 79.30 [78.34–80.00] | 0.15 [0.12–0.16] | 36.87 [16.65–50.56] | 0.00 [0.00–0.00] |
| read / 2048 | resident | 7 | 102.44 [101.43–103.58] | 102.20 [101.17–103.30] | 0.17 [0.13–0.18] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 2048 | prefill_late | 7 | 1713.77 [1694.58–1720.01] | 1713.14 [1693.91–1719.35] | 0.19 [0.17–0.20] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 2048 | prefill_immediate | 7 | 1711.75 [1695.03–1725.63] | 1711.05 [1694.32–1724.91] | 0.19 [0.17–0.20] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 2048 | prefill_timed | 7 | 1722.68 [1694.49–1783.80] | 1721.89 [1693.77–1783.09] | 0.20 [0.19–0.22] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| read / 2048 | restore_late | 7 | 494.15 [387.38–542.56] | 177.10 [175.55–200.26] | 0.16 [0.13–0.18] | 293.07 [208.04–365.19] | 0.00 [0.00–0.00] |
| read / 2048 | restore_immediate | 7 | 373.38 [261.29–498.20] | 175.47 [172.80–209.79] | 0.17 [0.15–0.31] | 199.86 [84.22–323.40] | 0.00 [0.00–0.00] |
| read / 2048 | restore_timed | 7 | 397.58 [277.70–539.80] | 174.99 [171.85–219.48] | 0.18 [0.15–0.28] | 121.65 [103.24–323.99] | 0.00 [0.00–0.00] |
| compile_test / 128 | resident | 7 | 1540.40 [1488.31–1567.85] | 72.64 [71.19–73.52] | 1445.67 [1392.64–1472.42] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| compile_test / 128 | prefill_late | 7 | 1802.17 [1783.75–1890.39] | 335.66 [331.82–337.99] | 1445.54 [1424.62–1529.34] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| compile_test / 128 | prefill_immediate | 7 | 1555.16 [1525.22–1743.93] | 72.83 [72.23–74.57] | 1460.57 [1427.64–1646.97] | 0.00 [0.00–0.00] | 918.41 [911.41–1055.70] |
| compile_test / 128 | prefill_timed | 7 | 1609.73 [1556.11–1616.44] | 95.28 [75.05–104.04] | 1492.73 [1429.56–1518.61] | 0.00 [0.00–0.00] | 42.25 [0.00–81.97] |
| compile_test / 128 | restore_late | 7 | 1647.49 [1594.33–1680.43] | 90.48 [88.80–92.86] | 1473.43 [1427.32–1515.86] | 61.18 [34.53–88.33] | 0.00 [0.00–0.00] |
| compile_test / 128 | restore_immediate | 7 | 1608.97 [1554.16–1636.18] | 75.01 [74.36–77.06] | 1442.11 [1405.23–1495.39] | 52.74 [43.86–68.16] | 1147.31 [1133.49–1171.49] |
| compile_test / 128 | restore_timed | 7 | 1602.81 [1558.05–1675.59] | 85.88 [73.63–90.57] | 1442.97 [1397.06–1526.72] | 52.25 [43.90–57.45] | 8.77 [0.00–34.67] |
| compile_test / 2048 | resident | 7 | 1582.89 [1516.36–2351.41] | 113.26 [112.05–125.68] | 1435.22 [1371.92–2193.62] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| compile_test / 2048 | prefill_late | 7 | 3242.60 [3172.55–3715.39] | 1759.90 [1750.80–1776.12] | 1457.60 [1382.26–1905.51] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| compile_test / 2048 | prefill_immediate | 7 | 2071.08 [2049.25–2256.80] | 631.82 [590.31–679.76] | 1426.57 [1358.65–1633.19] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| compile_test / 2048 | prefill_timed | 7 | 2091.36 [2022.26–2364.77] | 631.89 [588.66–670.46] | 1460.09 [1357.78–1722.70] | 0.00 [0.00–0.00] | 0.00 [0.00–0.00] |
| compile_test / 2048 | restore_late | 7 | 2058.33 [1959.27–2227.99] | 242.04 [238.73–257.38] | 1560.96 [1456.76–1618.38] | 261.50 [125.86–337.00] | 0.00 [0.00–0.00] |
| compile_test / 2048 | restore_immediate | 7 | 1941.56 [1911.51–2313.66] | 119.85 [118.81–127.69] | 1670.31 [1634.06–1807.41] | 119.43 [87.93–344.31] | 1077.40 [1047.19–1197.76] |
| compile_test / 2048 | restore_timed | 7 | 1878.76 [1827.50–1933.98] | 150.61 [126.49–160.01] | 1573.59 [1537.55–1637.49] | 138.95 [84.09–151.92] | 18.48 [0.00–95.41] |

![Real tool window comparison](figures/tool-prepare.svg)

任务耗时包含checkpoint／保存／逐出、真实工具、修正写入、最终渲染／后缀预填充及首greedy；仅排除模型加载、初始历史准备、标定及独立oracle工作，后两类成本仍记录。工具后等待为三次调用之和，不是完整任务耗时。全部逐对差异见 [tool-prepare-pairs.csv](data/tool-prepare-pairs.csv)，完整任务见 [tool-prepare-tasks.csv](data/tool-prepare-tasks.csv)，概览见 [tool-prepare-summary.csv](data/tool-prepare-summary.csv)。931条native含144条标定、784条评价及元数据／验收／关闭；多项指标不是额外独立任务。

| Case / words | Compared with | Mode | Task saving median ms | Positive task pairs /7 | Wait-sum saving median ms | Positive wait pairs /7 |
| --- | --- | --- | --- | --- | --- | --- |
| read / 128 | prefill_late | prefill_timed | -0.054 | 3 | -0.008 | 3 |
| read / 128 | resident | prefill_timed | -226.177 | 0 | -225.999 | 0 |
| read / 128 | restore_late | restore_timed | -3.602 | 3 | -0.486 | 3 |
| read / 128 | resident | restore_timed | -50.909 | 0 | -14.097 | 0 |
| read / 2048 | prefill_late | prefill_timed | -3.536 | 2 | -3.436 | 2 |
| read / 2048 | resident | prefill_timed | -1621.227 | 0 | -1620.714 | 0 |
| read / 2048 | restore_late | restore_timed | 75.675 | 6 | 3.469 | 5 |
| read / 2048 | resident | restore_timed | -293.998 | 0 | -72.791 | 0 |
| compile_test / 128 | prefill_late | prefill_timed | 198.165 | 7 | 240.483 | 7 |
| compile_test / 128 | resident | prefill_timed | -73.439 | 0 | -22.643 | 0 |
| compile_test / 128 | restore_late | restore_timed | 17.047 | 5 | 4.939 | 5 |
| compile_test / 128 | resident | restore_timed | -82.900 | 0 | -12.357 | 0 |
| compile_test / 2048 | prefill_late | prefill_timed | 1161.403 | 7 | 1122.637 | 7 |
| compile_test / 2048 | resident | prefill_timed | -453.733 | 1 | -519.806 | 0 |
| compile_test / 2048 | restore_late | restore_timed | 214.356 | 7 | 94.834 | 7 |
| compile_test / 2048 | resident | restore_timed | -295.864 | 1 | -31.757 | 0 |

长历史编译测试中，三次调用的工具后等待中位合计：定时重算1759.905→631.885ms（64.1%），定时恢复242.040→150.610ms（37.8%）。完整任务分别3242.604→2091.362ms与2058.327→1878.756ms；一直驻留基线仍为1582.892ms。长历史定时恢复的逐对等待节省中位94.834ms（7/7为正）、任务节省214.356ms（7/7为正）；逐对中位数不等于两个独立中位数相减。

定时存在等待／占位权衡：长历史立即恢复的剩余等待119.848ms，定时为150.610ms；但定时把三次PREFIX_READY后的提前空等从1077.405降至18.483ms。这只是完成前缀的空等时间，不是完整KV占用积分或物理内存释放。短历史重算从立即改定时还使完整任务1555.155→1609.734ms变慢。快速读取的工具总时不足1ms，没有实质隐藏窗口，其任务总时波动不能当作重叠收益。

| Compiler history words | Restore mode | Total preparation sum ms | Native restore sum ms | Outside-native sum ms |
| --- | --- | --- | --- | --- |
| 128 | restore_late | 17.058 | 16.739 | 0.318 |
| 128 | restore_immediate | 299.373 | 16.825 | 282.175 |
| 128 | restore_timed | 16.565 | 16.253 | 0.316 |
| 2048 | restore_late | 124.683 | 124.116 | 0.579 |
| 2048 | restore_immediate | 600.274 | 299.346 | 293.144 |
| 2048 | restore_timed | 137.465 | 135.365 | 0.716 |

prepare包含owner排队／校验／finish／宿主协调，不只是native恢复和设备同步。立即恢复在native恢复调用之外的三轮合计约282–293ms，定时不足1ms；长历史native恢复本身也由124.116增至299.346ms。该轮未独立记录队列、fork暂停或唤醒成本，未测带宽／频率，因此这部分只能记为未归因协调等待，不能据此声称磁盘或总线带宽下降。详见 [tool-prepare-restore-components.csv](data/tool-prepare-restore-components.csv)。

实际0.6B CLI探测虽正常退出，却把工具裸JSON当正文输出，注册工具与真实进程执行均为0；该负结果保留。另一编译期确定性Native动作测试经过实际CLI参数／注册表／AgentStore，在ASan/UBSan下使授权编译命令恰好执行一次，用于验证接线，不当作模型自主成功。

快速读取、已驻留KV、保存成本、争用及逐对回退均保留。定时可能减少提前占位而不改善延迟；不据此宣称物理KV缩容、冷SSD／PCIe、Windows/CUDA、模型冷启动或通用云端接入。真实工具结果与后缀仍需在返回后处理。当前实测源码哈希看E21，旧性能仍对应各自历史版本。

验收覆盖借用engine生命周期、等待／运行中／就绪后取消、精确Native token／greedy、环境变化重建、key上限、工具失败／容量行为、Native／14K／KV／Stream回归、ASan/UBSan和默认测试。Native CLI通过--tool-prepare late|immediate|timed与--tool-kv resident|recompute|restore显式启用，并要求部署test command；未知估计立即启动，工具提前结束唤醒定时。此选项不替换默认HTTP路径。

## E22 · 定时恢复等待归因

E22只增加观测，保留旧算法、5ms余量及alpha；read／compile×两档历史比较resident及restore late／立即／定时，标定与过去标签规则不变。父进程fork起止、准备线程timer、worker入队／校验／恢复／finish／返回、清理和最终前端／预填充统一到Darwin raw单调时钟。工具trace不在fork子进程回调，也不重跑命令。

| E22 compiler words | Mode | n calls | Prefix wait mean ms | Post-prefix mean ms | Spawn mean ms | Before native mean ms | Native mean ms | Queue mean ms | Finish return mean ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 128 | restore_immediate | 21 | 0.000 | 26.039 | 116.980 | 111.439 | 11.825 | 0.685 | 0.014 |
| 128 | restore_late | 21 | 5.468 | 25.279 | 111.349 | 0.049 | 5.386 | 0.010 | 0.005 |
| 128 | restore_timed | 21 | 4.978 | 25.692 | 102.310 | 0.051 | 6.243 | 0.008 | 0.005 |
| 2048 | restore_immediate | 21 | 0.000 | 46.239 | 162.200 | 147.850 | 84.228 | 0.007 | 0.011 |
| 2048 | restore_late | 21 | 59.384 | 46.360 | 149.809 | 0.404 | 58.940 | 0.010 | 0.005 |
| 2048 | restore_timed | 21 | 5.202 | 43.634 | 133.003 | 0.340 | 51.929 | 0.009 | 0.005 |

两档历史的立即恢复在native之前平均耗时约111／148ms，fork自身约117／162ms，区间重叠；queue和finish返回很小。缺失成本被定位到与进程创建重叠的校验阶段，不是纯读盘传输或完成通知。该观测没有直接识别libc内部锁或OS机制；E21未记录这些边界，不能事后把旧残差逐条改名归因。

定时恢复的正prefix等待均值为每调用4.978／5.202ms；旧deadline锚点相对工具开始平均仅偏.006／.007ms，简单修正时间原点不是E22中的主要均值原因。逐条恒等式为ready−tool_end=(ETA估计−真实工具时长)+(真实准备−准备估计)−余量+派发偏移+clamp。正等待对这个值取max(0)，早／晚误差会在均值中互相抵消；仅整体提前会用更多提前占位交换等待。

所有相邻准备阶段之和与总prepare逐条相等。旧E21审计为事后数值复算，引用不可变原记录，不增加推理样本。[restore-estimate-audit.csv](data/restore-estimate-audit.csv)、[restore-stages.csv](data/restore-stages.csv)及[restore-stage-summary.csv](data/restore-stage-summary.csv)保留signed误差、阶段分解和均值／中位／范围。E22是新547条native记录，不是重写E21。

## E23 · 进程启动与进度条件ETA

两项改动在新320／1792-word历史与25000000次循环的真实编译／测试上独立对照。macOS26+使用posix_spawn，保持部署shell命令、cwd、环境、标准IO重定向和进程组超时规则；显式fork保留作部署／测试对照，更旧macOS／Linux暂保留fork待验收。实现参考[Apple spawn手册](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/posix_spawn.2.html)及[公开头](https://github.com/apple-oss-distributions/xnu/blob/main/libsyscall/wrappers/spawn/spawn.h)。启动失败不切backend重跑。

新progress策略只使用父进程spawn返回事件，绑定当前execute epoch；预计结束=已观测spawn_return＋过去EWMA后段耗时，派发=max(spawn_return,预计结束−过去准备估计−5ms)。特征是已经发生的事件，不是未来标签；alpha／余量不变，同backend各策略共享相同三次完整标定标签。未知／无进度回退到收到父进度／工具返回后准备。原Native工具包装可显式--tool-prepare progress。

| E23 case / words | Mode | n tasks | After-tool wait sum ms | Early-hold sum ms | Complete task ms |
| --- | --- | --- | --- | --- | --- |
| compile_test / 320 | resident | 7 | 91.085 | 0.000 | 1601.308 |
| compile_test / 320 | restore_fork_immediate | 7 | 113.510 | 1326.016 | 2876.650 |
| compile_test / 320 | restore_fork_progress | 7 | 108.747 | 92.533 | 2473.639 |
| compile_test / 320 | restore_fork_timed | 7 | 110.135 | 543.251 | 2543.616 |
| compile_test / 320 | restore_spawn_immediate | 7 | 91.373 | 1150.395 | 1387.788 |
| compile_test / 320 | restore_spawn_progress | 7 | 104.568 | 103.890 | 1559.189 |
| compile_test / 320 | restore_spawn_timed | 7 | 101.448 | 294.163 | 1626.625 |
| compile_test / 1792 | resident | 7 | 110.392 | 0.000 | 1287.528 |
| compile_test / 1792 | restore_fork_immediate | 7 | 132.799 | 1100.943 | 2431.330 |
| compile_test / 1792 | restore_fork_progress | 7 | 124.478 | 15.953 | 1720.986 |
| compile_test / 1792 | restore_fork_timed | 7 | 115.342 | 132.911 | 1864.072 |
| compile_test / 1792 | restore_spawn_immediate | 7 | 113.934 | 1033.955 | 1312.979 |
| compile_test / 1792 | restore_spawn_progress | 7 | 146.870 | 23.805 | 1475.407 |
| compile_test / 1792 | restore_spawn_timed | 7 | 155.645 | 9.481 | 1389.308 |
| read / 320 | resident | 7 | 72.790 | 0.000 | 73.085 |
| read / 320 | restore_fork_immediate | 7 | 97.293 | 0.000 | 128.533 |
| read / 320 | restore_fork_progress | 7 | 97.130 | 0.000 | 125.815 |
| read / 320 | restore_fork_timed | 7 | 100.395 | 0.000 | 141.367 |
| read / 320 | restore_spawn_immediate | 7 | 98.038 | 0.000 | 132.403 |
| read / 320 | restore_spawn_progress | 7 | 96.570 | 0.000 | 122.623 |
| read / 320 | restore_spawn_timed | 7 | 94.153 | 0.000 | 122.153 |
| read / 1792 | resident | 7 | 101.419 | 0.000 | 101.706 |
| read / 1792 | restore_fork_immediate | 7 | 251.839 | 0.000 | 389.457 |
| read / 1792 | restore_fork_progress | 7 | 262.025 | 0.000 | 377.317 |
| read / 1792 | restore_fork_timed | 7 | 270.826 | 0.000 | 428.345 |
| read / 1792 | restore_spawn_immediate | 7 | 227.151 | 0.000 | 318.382 |
| read / 1792 | restore_spawn_progress | 7 | 236.176 | 0.000 | 327.029 |
| read / 1792 | restore_spawn_timed | 7 | 245.765 | 0.000 | 461.918 |

![Restore diagnosis and tradeoffs](figures/restore-balance.svg)

| E23 compiler words | Baseline | Candidate | Wait saving median ms | Hold saving median ms | Both lower pairs /7 | Task saving median ms |
| --- | --- | --- | --- | --- | --- | --- |
| 320 | restore_fork_timed | restore_fork_progress | -2.585 | 489.678 | 3 | -75.445 |
| 320 | restore_spawn_timed | restore_spawn_progress | 3.334 | -2.180 | 2 | 13.274 |
| 320 | restore_fork_timed | restore_spawn_progress | 10.255 | 450.279 | 5 | 1086.248 |
| 320 | restore_spawn_immediate | restore_spawn_progress | -0.448 | 1025.696 | 3 | -70.999 |
| 1792 | restore_fork_timed | restore_fork_progress | -1.506 | 18.673 | 1 | 1.773 |
| 1792 | restore_spawn_timed | restore_spawn_progress | 8.243 | 0.089 | 4 | -15.058 |
| 1792 | restore_fork_timed | restore_spawn_progress | -16.118 | 35.081 | 0 | 388.666 |
| 1792 | restore_spawn_immediate | restore_spawn_progress | -25.510 | 1028.661 | 1 | -14.552 |

明确改善在进程启动／校验干扰：编译工具各策略／历史单元的fork平均启动175–388ms，spawn恢复单元约0.6–0.9ms。长历史立即恢复对照的before-native由260.299降到0.227ms；在不改KV格式或llama内核的情况下消除了这类fork重叠停顿。不能因此把完整任务的所有波动都算作调度收益。

progress ETA尚未稳定双赢：相对spawn/timed，短／长历史三轮等待的逐对节省中位3.334／8.243ms，提前空等逐对节省−2.180／+0.089ms，仅2/7与4/7对同时下降。长历史完整任务逐对节省−15.058ms，反而变慢；该组独立等待中位155.645→146.870ms，但空等中位9.481→23.805ms。不同统计口径全部保留，不替换成有利的聚合去宣称Pareto改进。progress保持显式可选，原timed默认保留。

剩余权衡来自spawn之后工具时长仍会漂移。spawn编译组的最终后缀prefill均值约28–38ms/调用，prefix等待又是截断且有波动的量，阶段ETA变好无法消除这些成本。只改固定余量会移动等待／占位权衡；本轮没有用E23标签重调冻结5ms／alpha或挑一个新默认策略。

全部负的逐对差异保留在[restore-control-pairs.csv](data/restore-control-pairs.csv)，[restore-task-summary.csv](data/restore-task-summary.csv)列完整任务范围，阶段及最终前端／预填充单列。只比较同轮对照：不同历史／工作量和机上漂移使E21／E22→E23跨轮差值不能称算法提速。就绪前缀空等变少或文件校验停顿减少，都不等于物理KV缩容或Gaussian准时保证。

当前progress／spawn代码通过epoch／重复／越界／取消、Native／14K／KV／Stream、含进程组超时的默认工具、ASan/UBSan、精确canonical／fresh-greedy和实际CLI确定性路由验收。E23为979条native（192标定、784评价、3状态），每任务三次计时工具调用，编译任务另有计入总时的真实修正写入。计时动作仍为脚本选择，不是新的0.6B自主能力结论；旧证据不变，本阶段实测源码哈希看E23，后续实现看E24。

## E24 · 完整任务归因与提前清理

E23长历史逐对中位退化15.058ms对应rep1。可加拆分：工具+8.354、工具前+8.207、工具后−3.517、真实修正+.874、记账+1.141ms；其中保存+8.267ms属于工具前。必须在同一对上加总，不能加各项独立中位数。全部14对编译任务、原task/call索引与不变E23哈希见[tool-taskcost-e23-audit.csv](data/tool-taskcost-e23-audit.csv)。E23两组本来都调用同一progress API，尚无证据支持“回调直接花15ms”。

冻结新验证：512/2304历史词、两个输入的乘法修复、1800万rotate/xor循环、实际编译测试及快速读控制。五策略按rep轮转，每组七个三次调用任务，同状态共用三任务标定、独立仅过去标签的EWMA；alpha／5ms不调。单列回调起止和线程创建／tool函数入口。每次恢复前的保存仍计完整成本，其波动不能从成绩中扣掉。

| E24 case / words | Mode | n tasks | After-tool sum ms | Ready-prefix hold ms | Complete task ms |
| --- | --- | --- | --- | --- | --- |
| compile_test / 512 | resident | 7 | 84.443 | 0.000 | 1257.895 |
| compile_test / 512 | restore_progress | 7 | 100.187 | 15.305 | 1289.769 |
| compile_test / 512 | restore_progress_early | 7 | 117.519 | 369.356 | 1603.203 |
| compile_test / 512 | restore_timed | 7 | 97.510 | 23.097 | 1274.111 |
| compile_test / 512 | restore_timed_noevent | 7 | 113.965 | 138.027 | 1666.130 |
| compile_test / 2304 | resident | 7 | 121.208 | 0.000 | 1191.032 |
| compile_test / 2304 | restore_progress | 7 | 176.448 | 8.251 | 1427.730 |
| compile_test / 2304 | restore_progress_early | 7 | 157.264 | 1.592 | 1435.031 |
| compile_test / 2304 | restore_timed | 7 | 170.962 | 3.529 | 1501.343 |
| compile_test / 2304 | restore_timed_noevent | 7 | 194.797 | 25.770 | 1547.942 |
| read / 512 | resident | 7 | 73.097 | 0.000 | 73.468 |
| read / 512 | restore_progress | 7 | 99.179 | 0.000 | 130.606 |
| read / 512 | restore_progress_early | 7 | 99.566 | 0.000 | 130.520 |
| read / 512 | restore_timed | 7 | 99.235 | 0.000 | 130.962 |
| read / 512 | restore_timed_noevent | 7 | 100.067 | 0.000 | 131.843 |
| read / 2304 | resident | 7 | 111.807 | 0.000 | 112.228 |
| read / 2304 | restore_progress | 7 | 202.649 | 0.000 | 387.736 |
| read / 2304 | restore_progress_early | 7 | 202.906 | 0.000 | 332.479 |
| read / 2304 | restore_timed | 7 | 200.859 | 0.000 | 469.614 |
| read / 2304 | restore_timed_noevent | 7 | 196.560 | 0.000 | 395.747 |

![Task and callback cost controls](figures/tool-taskcost.svg)

| Compiler words | Baseline | Candidate | Task saving median [min,max] ms | Faster /7 | Wait saving median ms | Both wait/hold lower /7 |
| --- | --- | --- | --- | --- | --- | --- |
| 512 | restore_timed_noevent | restore_timed | 108.807 [-56.630, 575.300] | 5 | -1.459 | 2 |
| 512 | restore_timed | restore_progress | -20.077 [-110.575, 34.548] | 3 | -1.326 | 0 |
| 512 | restore_progress | restore_progress_early | -313.434 [-1017.385, 38.183] | 1 | -14.894 | 0 |
| 512 | restore_timed | restore_progress_early | -369.662 [-996.644, 0.471] | 1 | -11.431 | 0 |
| 512 | resident | restore_progress_early | -421.120 [-915.575, 59.884] | 1 | -34.971 | 0 |
| 2304 | restore_timed_noevent | restore_timed | 21.558 [-144.398, 227.750] | 4 | 12.244 | 4 |
| 2304 | restore_timed | restore_progress | 43.701 [-93.027, 369.400] | 4 | -1.867 | 0 |
| 2304 | restore_progress | restore_progress_early | -4.653 [-55.016, 145.699] | 3 | 20.711 | 3 |
| 2304 | restore_timed | restore_progress_early | 62.188 [-11.315, 364.748] | 6 | 24.917 | 0 |
| 2304 | resident | restore_progress_early | -221.151 [-283.699, -167.650] | 0 | -36.056 | 0 |

| Compiler words | Mode | Callback mean / max ms | Thread creation mean ms | Drop exposed after tool mean ms |
| --- | --- | --- | --- | --- |
| 512 | resident | 0.000387 / 0.000792 | 0.000000 | 0.000 |
| 512 | restore_progress | 0.002468 / 0.003709 | 0.024032 | 2.308 |
| 512 | restore_progress_early | 0.002639 / 0.005459 | 0.023123 | 0.648 |
| 512 | restore_timed | 0.002841 / 0.006458 | 0.025202 | 2.581 |
| 512 | restore_timed_noevent | 0.000000 / 0.000000 | 0.029091 | 2.385 |
| 2304 | resident | 0.000292 / 0.000542 | 0.000000 | 0.000 |
| 2304 | restore_progress | 0.002044 / 0.003250 | 0.021331 | 4.004 |
| 2304 | restore_progress_early | 0.002159 / 0.002917 | 0.021889 | 3.346 |
| 2304 | restore_timed | 0.002347 / 0.004500 | 0.021312 | 4.161 |
| 2304 | restore_timed_noevent | 0.000000 / 0.000000 | 0.021268 | 5.403 |

恢复组直接回调均值2.0–2.8微秒、最大6.458微秒；线程创建均值21–29微秒，解释不了15ms。相同调度的timed有／无事件任务差值仍有正有负，串行墙钟差不是回调CPU成本。提前删除使暴露清理均值短2.308→.648ms、长4.004→3.346ms，但相对原progress完整任务逐对中位分别回退313.434ms（仅1/7更快）和4.653ms（3/7更快）；长等待改善20.711ms、5/7为正，短等待恶化14.894ms。短任务中位回退那一对包含工具慢350.203ms、工具前少42.725ms的部分抵消；间接争用与OS／缓存／频率漂移尚未完全分开，不能从2ms清理区间断言350ms工具变化的原因。优化不升为默认。

可选提前释放只在ticket finish排空后删除私有快照，prefix_ready仍表示设备就绪。返回前join清理，保留取消回滚、工具仅执行一次及失败时返回清理兜底，不新增线程。用--tool-snapshot-release early选择，默认仍return／timed。删除可与剩余工具重叠，但消除不了工具前保存或工具时长波动；直接回调耗时也不包含间接争用。七对不构成OS负载的完整因果拆分或尾部保证。

全部新任务恒等式、标定及评价见[tool-taskcost-accounting.csv](data/tool-taskcost-accounting.csv)，包括负结果的每对任务及源索引见[tool-taskcost-pairs.csv](data/tool-taskcost-pairs.csv)，汇总范围在[restore-control-pairs.csv](data/restore-control-pairs.csv)。E24新增659条native：72标定调用＋24任务、420评价调用＋140任务、3状态；12个独立fresh-KV参考核对492调用。计时前通过sanitizer、恢复前／中／后取消、工具异常、Native/14K/KV/Stream、默认回归及实际CLI工具一次执行。当前实测源码私有归档，公开仅哈希；不跨轮相减、不宣称模型能力或物理显存释放。

## E25 · 快照删除与资源隔离

快照属于可选容量策略。正常resident不做save/evict/restore；也可只保留canonical token后重算。当前恢复文件绑定同一live engine/session/revision，不支持冷重启，不缩小预分配KV buffer。实验restore每次工具前保存的成本全部收费，不是普通Agent的必需开销；不应主动逐出可用KV来制造预热机会。

E25用可信C驱动器将短512词／1800万修复任务拆成真实编译与实际check运行。五控制各10完整任务，正反Latin轮换，每策略每个位置恰好2次；同标定、独立仅过去标签的EWMA，5ms／alpha不改。unlink-hold移除目录项但保留owner私有fd及原槽位／预算，工具结束才最后close。[Apple unlink](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/unlink.2.html)定义该隔离语义，不预先保证收益大小。

| Mode | Task median ms | After-tool sum median ms | Compiler wall / CPU mean ms per call | Run wall / CPU mean ms per call |
| --- | --- | --- | --- | --- |
| resident | 1222.877 | 81.552 | 70.915 / 66.185 | 313.059 / 11.085 |
| restore_late | 1503.624 | 124.675 | 72.200 / 68.141 | 286.704 / 11.032 |
| restore_progress | 1490.805 | 109.246 | 68.679 / 65.697 | 288.187 / 11.035 |
| restore_progress_early | 1481.071 | 103.081 | 74.403 / 65.133 | 284.608 / 10.612 |
| restore_progress_hold | 1479.308 | 97.232 | 71.347 / 66.006 | 284.484 / 10.570 |

![Snapshot deletion isolation](figures/tool-isolate.svg)

| Baseline | Candidate | Task saving median [min,max] ms | Faster /10 | Compiler wall saving median ms | Run wall saving median ms |
| --- | --- | --- | --- | --- | --- |
| resident | restore_late | -241.392 [-319.091, 192.313] | 1 | -5.196 | 11.588 |
| restore_late | restore_progress | -2.641 [-80.434, 101.558] | 5 | 12.683 | 0.172 |
| restore_progress | restore_progress_early | 14.258 [-130.629, 176.366] | 5 | -11.420 | 3.646 |
| restore_progress_early | restore_progress_hold | 1.146 [-60.771, 148.835] | 5 | -1.367 | -2.509 |
| restore_progress | restore_progress_hold | 25.522 [-67.823, 131.303] | 6 | -18.899 | 14.316 |

E25未复现稳定313ms提前删除惩罚：early相对return任务逐对中位节省14.258ms、仅5/10更快，范围−130.629至176.366ms；将最后close移出工具（early→hold）仅中位节省1.146ms、5/10更快。完整提前删除均值4.064ms墙钟、父进程区间CPU2.166ms；保留fd的unlink为1.253ms／.117ms，工具后最后close墙钟1.795ms。直接差异较小，未证实数百ms机制。所有模式含resident均有check启动／回收墙钟284–313ms、child CPU10.6–11.1ms；驻留也出现全机压缩／swapin，不能专归因unlink，因此另做E26 main入口时间线。

资源样本、全部负任务对及源索引见[tool-isolate-resources.csv](data/tool-isolate-resources.csv)、[tool-isolate-tasks.csv](data/tool-isolate-tasks.csv)、[tool-isolate-pairs.csv](data/tool-isolate-pairs.csv)及[tool-isolate-pair-summary.csv](data/tool-isolate-pair-summary.csv)。[wait4](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/wait4.2.html)包含已等待后代的资源；并发编译CPU可超过墙钟，墙钟减CPU不能当IO时间。[getrusage](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/getrusage.2.html)的IO操作数不包含缓存命中，0不能排除文件系统CPU／缓存争用。Mach全机VM计数含其他进程，footprint可下降。资源采样及驱动器属于各组共用诊断成本，计入任务，不宣称E24→E25跨轮提速。

E25为227条native：18标定调用＋6任务、150评价调用＋50任务、3状态；3个fresh-KV参考核对168调用。计时前通过ASan/UBSan、保留槽位记账、占用／重复unlink／失效恢复拒绝、等待／运行／ready取消、Native14K/KV/Stream、默认回归及实际CLI一次验收。默认resident容量策略、timed ETA及返回清理不变，hold-fd保持显式诊断；精确实测源码私有归档、公开哈希。原313.434ms负结果保留，不被本轮替换。

## E26 · 程序首次启动与增量构建

E25在驻留控制也定位到check启动／回收的大段墙钟区间。E26另冻新768词／1200万任务，修复改为两个输入的calc(x)=3*x−2，记录spawn返回及child main／compute-end。每次真实工具都将同binary运行两次并验证退出一致，第二次stdout丢弃、成本照收；每任务开头删除旧binary。显式增量部署命令在实际修正后重建，只在第三次源未变化时复用artifact，从不跳过测试或缓存测试结果。

| Rebuilt this call | Execution | n calls | Wall median ms | Spawn call median ms | Pre-main median ms | Compute median ms |
| --- | --- | --- | --- | --- | --- | --- |
| True | run | 98 | 287.626 | 0.179 | 278.015 | 7.978 |
| True | rerun | 98 | 10.066 | 0.216 | 1.788 | 6.561 |
| False | run | 7 | 7.903 | 0.125 | 1.149 | 6.311 |
| False | rerun | 7 | 8.318 | 0.170 | 1.345 | 6.247 |

![Executable launch and incremental build](figures/tool-launch.svg)

| Mode | Complete task median [min,max] ms | After-tool wait sum median ms |
| --- | --- | --- |
| resident | 1216.956 [1168.982, 1306.134] | 85.939 |
| resident_incremental | 889.234 [848.386, 953.673] | 86.553 |
| restore_progress | 1687.815 [1302.576, 1966.837] | 127.155 |
| restore_progress_early | 1600.152 [1313.317, 1764.993] | 113.817 |
| restore_progress_hold | 1594.890 [1351.155, 1860.827] | 118.072 |

| Baseline | Candidate | Task saving median [min,max] ms | Faster /7 | Compiler wall saving median ms | Run wall saving median ms |
| --- | --- | --- | --- | --- | --- |
| restore_progress | restore_progress_early | 39.677 [-135.317, 366.685] | 5 | -20.914 | 0.952 |
| restore_progress_early | restore_progress_hold | 20.756 [-210.271, 168.660] | 5 | 4.984 | -7.925 |
| resident | resident_incremental | 327.722 [283.323, 395.514] | 7 | 58.769 | 278.636 |
| resident | restore_progress | -381.680 [-756.651, -133.594] | 0 | -18.109 | 4.752 |

新artifact首次运行pre-main中位278.015ms（spawn调用.179ms），同artifact立即再运行pre-main为1.788ms；总运行墙钟287.626→10.066ms，计算7.978／6.561ms。复用的第三轮artifact pre-main为1.149ms。大段共同延迟因此定位在首次执行的进程创建后、main前，不在算术中，也不专属于KV清理。显式增量命令使完整任务逐对中位减少327.722ms，范围283.323–395.514ms、7/7更快，测试照常执行；这是工具流程优化，不是llama提速。清理仍有负对：E26 early相对return范围−135.317至366.685ms，hold相对early−210.271至168.660ms，默认策略保持不变。

pre-main包含进程创建及loader／平台工作；spawn调用是其中的观测，不可再相加。父进程可能在child已进main后恢复调度，不假设所有样本spawn返回都早于main。同artifact配对可定位首次执行延迟，不能据此指定Gatekeeper／AMFI／SSD或某个内核原因。旧E24没有child入口时间戳，其313ms那对在这个更细边界仍无法追溯确定，全局资源噪声也不事后过滤。

完整阶段、标定／任务、负逐对及首次执行分层见[tool-launch-stages.csv](data/tool-launch-stages.csv)、[tool-launch-tasks.csv](data/tool-launch-tasks.csv)、[tool-launch-pairs.csv](data/tool-launch-pairs.csv)、[tool-launch-pair-summary.csv](data/tool-launch-pair-summary.csv)及[tool-launch-executions.csv](data/tool-launch-executions.csv)。E26新增167条native：18标定调用＋6任务、105评价调用＋35任务、3状态；3个fresh-KV参考核对123调用。含标定共246次实际check执行，全部计入123个工具成本。重复测试增加工作，只比较E26同轮对照。运行时默认仍resident／timed／return，增量命令是基准／部署选择，不是cxf自动改写命令。

## E27 · 正常常驻多轮工具流程

两个控制都在任务内持续保留KV。六次真实调用依次读配置、观察验证失败、写修正、验证通过、回读、再次验证；每轮真实收据经Native准备后取首greedy。原工具直接执行与现有resident协调包装比较，不造save／逐出／恢复或重算基线。两组使用同一预构建验证程序及固定命令，计时内无编译或增量构建优化。模型／初始历史及已记录的程序首次执行暖机单列排除，动作固定以隔离执行成本，不是0.6B自主能力评分。

| History words | Mode | n tasks | Complete six-call task ms | After-tool wait sum ms | New evaluated tokens |
| --- | --- | --- | --- | --- | --- |
| 512 | resident_direct | 7 | 219.249 | 168.173 | 397 |
| 512 | resident_wrapper | 7 | 227.322 | 172.606 | 397 |
| 3072 | resident_direct | 7 | 315.233 | 275.026 | 397 |
| 3072 | resident_wrapper | 7 | 325.307 | 279.857 | 397 |

![Resident multi-tool flow](figures/resident-flow.svg)

| History words | Wrapper task saving median [min,max] ms | Faster /7 | After-tool saving median ms | Evaluated-token difference |
| --- | --- | --- | --- | --- |
| 512 | -14.293 [-27.304, 13.428] | 2 | 2.146 | 0 |
| 3072 | 5.014 [-28.343, 18.985] | 4 | -8.223 | 0 |

工具执行期间若没有新输入，就没有额外准备可隐藏：稳定历史KV已经就绪。两模式六轮均只新增评估397 token，完整canonical／fresh-greedy一致。短／长包装任务逐对中位节省−14.293／+5.014ms，仅2/7／4/7更快，两档都有负对，不能证明稳定额外收益。前缀复用计数表示免做的工作量，不是对主动丢KV基线的实测提速；原任务墙钟、前五段首token后oracle排除值、共同collector记账及固定工具耗时分列。

逐条调用／任务／对照见[resident-flow-calls.csv](data/resident-flow-calls.csv)、[resident-flow-tasks.csv](data/resident-flow-tasks.csv)及[resident-flow-pairs.csv](data/resident-flow-pairs.csv)。E27新增199记录：168次工具调用、28完整任务、3状态；12个独立fresh参考核对全部调用。save／逐出／恢复／推测准备和私有KV文件均为0。ASan/UBSan、实际修正、Native14K、既有Stream及默认回归通过，未改生产API／默认值或构建命令。

## E28 · 真实进程源的常驻流式预填充

真实预构建进程从文件读12个不可变报告单元，每块实际执行0／4000万循环，完成后立即flush NDJSON；两档80／240词和wait_all／合批／急切三模式，在同场景内容及CPU工作完全相同。无sleep／人为网络gap，最后payload后无免费尾部空等。模型保留1024词初始历史和已接收前缀KV。从producer启动计完整任务，计入源CPU／墙钟、输入、首greedy及Stream正常关闭；完整分词oracle在首greedy后执行，仅从完成墙钟扣除，独立fresh预填充在正常close后单列记录。

| Words / unit | CPU iterations / unit | Mode | n | After-input first median ms | Total first median ms | Complete incl. close median ms | Prefill execution median ms | Decode calls median |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 80 | 0 | stream_coalesced | 7 | 354.609 | 356.374 | 356.578 | 352.559 | 3 |
| 80 | 0 | stream_eager | 7 | 351.277 | 353.267 | 353.513 | 349.292 | 3 |
| 80 | 0 | wait_all | 7 | 350.211 | 352.461 | 352.683 | 348.285 | 3 |
| 80 | 40000000 | stream_coalesced | 7 | 186.195 | 456.488 | 456.698 | 408.711 | 5 |
| 80 | 40000000 | stream_eager | 7 | 162.872 | 434.558 | 434.755 | 407.222 | 6 |
| 80 | 40000000 | wait_all | 7 | 338.036 | 600.696 | 600.887 | 336.179 | 3 |
| 240 | 0 | stream_coalesced | 7 | 1227.855 | 1230.318 | 1230.678 | 1223.335 | 7 |
| 240 | 0 | stream_eager | 7 | 1227.648 | 1231.681 | 1232.136 | 1219.742 | 6 |
| 240 | 0 | wait_all | 7 | 1215.648 | 1217.741 | 1218.062 | 1211.936 | 6 |
| 240 | 40000000 | stream_coalesced | 7 | 1055.856 | 1327.256 | 1327.583 | 1298.943 | 7 |
| 240 | 40000000 | stream_eager | 7 | 1033.784 | 1311.888 | 1312.230 | 1282.048 | 7 |
| 240 | 40000000 | wait_all | 7 | 1276.354 | 1561.025 | 1561.352 | 1272.501 | 7 |

![Resident real-process streaming](figures/resident-stream.svg)

| Words / unit | CPU iterations | Baseline | Candidate | Complete task saving median [min,max] ms | Faster /7 | After-input saving median ms | Prefill execution saving median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 80 | 0 | stream_coalesced | stream_eager | -3.218 [-21.630, 15.808] | 3 | -3.003 | -3.274 |
| 80 | 0 | wait_all | stream_coalesced | -3.167 [-56.809, 9.871] | 3 | -3.573 | -3.297 |
| 80 | 0 | wait_all | stream_eager | -0.975 [-63.885, 25.679] | 2 | -1.123 | -1.027 |
| 80 | 40000000 | stream_coalesced | stream_eager | 14.751 [12.772, 41.898] | 7 | 17.631 | -4.657 |
| 80 | 40000000 | wait_all | stream_coalesced | 136.054 [128.087, 161.338] | 7 | 160.627 | -71.886 |
| 80 | 40000000 | wait_all | stream_eager | 159.388 [146.743, 177.952] | 7 | 179.737 | -70.500 |
| 240 | 0 | stream_coalesced | stream_eager | 4.362 [-55.031, 132.418] | 4 | 4.722 | 4.591 |
| 240 | 0 | wait_all | stream_coalesced | -8.827 [-122.654, 1.535] | 1 | -9.059 | -9.230 |
| 240 | 0 | wait_all | stream_eager | -4.210 [-53.496, 18.330] | 2 | -5.574 | -3.005 |
| 240 | 40000000 | stream_coalesced | stream_eager | 8.736 [-14.278, 57.491] | 5 | 29.585 | 8.716 |
| 240 | 40000000 | wait_all | stream_coalesced | 213.587 [187.491, 248.429] | 7 | 202.249 | -51.719 |
| 240 | 40000000 | wait_all | stream_eager | 234.151 [180.780, 271.078] | 7 | 234.696 | -8.024 |

CPU持续产出场景的完整任务逐对节省：80词合批／急切136.054／159.388ms，240词213.587／234.151ms，四个对照均7/7更快。突发输入没有稳定收益：80词合批／急切节省−3.167／−.975ms，240词−8.827／−4.210ms。80词持续产出时，合批的预填充执行逐对中位增加71.886ms、producer墙钟增加17.769ms，完整任务仍快136.054ms；收益来自已计费工作的重叠，不是推理计算变便宜，且不能相加这些独立中位数反推总时。0／4000万源场景的digest正文不同（80词新增1126／1222 token、240词3046／3142），只做同场景模式对照，不跨场景相减。

保留真实producer与到达时间；重叠可能拖慢producer或增加小批次执行，输入后等待下降不能单独当任务提速。详见[resident-stream-tasks.csv](data/resident-stream-tasks.csv)、[resident-stream-pairs.csv](data/resident-stream-pairs.csv)及带索引的[resident-stream-arrivals.csv](data/resident-stream-arrivals.csv)，全范围在[resident-summary.csv](data/resident-summary.csv)／[resident-pair-summary.csv](data/resident-pair-summary.csv)。E28为87条native：84个完整流式任务＋3状态；arrival数组只在派生CSV展开，不虚增独立样本。各模式canonical／greedy相同，只评估新输入，不涉及snapshot、主动逐出或构建变更。

这里是真实本地进程的完整语义块流水线，不是厂商云SSE、任意token片段提交或agentctl自动接线；Stream tools仍空、worker独占。首次sanitizer collector在9个完成任务后，因额外同时保留的fresh参考KV超过共享8192容量而失败，原失败保留且不进性能汇总。最终oracle移到正常stream close后，不改工作量／容量；最终collector ASan及未变Native/Stream回归通过。GPU惰性初始化、机器漂移、负任务对及额外执行都保留，不累加E26构建收益或跨实验收益。

## E29 · agentctl真实工具输出预填充，KV常驻

输出流已经过实际Native CLI REPL、能力注册、AgentStore和test.run执行器。显式off/on使用完全相同的正文优先／最终状态尾收据及入站尾LF；默认CLI收据不变。固定Native-parser动作选择三次真实test.run再DONE，每任务执行四次实际Native准备／首greedy。这是接线和调度验收，不是0.6B自主规划或完整生成速度。

| Words / line | CPU iterations / line | Mode | Tasks | Whole task ms [min,max] | Post-tool sum ms | Total prefill ms | Adopted KV tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 32 | 0 | off | 7 | 534.981 [524.583,548.710] | 360.011 | 501.392 | 0 |
| 32 | 0 | on | 7 | 574.200 [567.587,591.814] | 406.521 | 549.241 | 1117 |
| 32 | 40000000 | off | 7 | 1284.691 [1262.064,1294.924] | 307.382 | 437.161 | 0 |
| 32 | 40000000 | on | 7 | 1191.172 [1176.677,1202.506] | 199.738 | 504.893 | 1116 |
| 56 | 0 | off | 7 | 755.567 [745.141,772.050] | 576.126 | 716.077 | 0 |
| 56 | 0 | on | 7 | 765.731 [744.560,805.014] | 562.242 | 720.975 | 1603 |
| 56 | 40000000 | off | 7 | 1578.014 [1526.373,1727.419] | 505.563 | 641.840 | 0 |
| 56 | 40000000 | on | 7 | 1373.830 [1320.573,1415.632] | 217.381 | 808.473 | 1692 |

![Actual agentctl output integration](figures/tool-output-cli.svg)

| Words / line | CPU iterations / line | Task saving ms [min,max] | Faster /7 | Post-tool saving ms | Extra prefill ms | Extra tool ms | Extra suffix-tokenization IDs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 32 | 0 | -43.004 [-47.147,-35.517] | 0 | -44.056 | 46.853 | -1.369 | 1507 |
| 32 | 40000000 | 95.254 [82.185,109.873] | 7 | 107.154 | 67.377 | 21.597 | 2910 |
| 56 | 0 | -20.590 [-49.447,13.288] | 2 | -2.673 | 12.951 | 5.327 | 2279 |
| 56 | 40000000 | 183.960 [152.543,311.787] | 7 | 288.182 | 169.079 | 97.364 | 4350 |

节省为逐对off减on，不是两组中位数相减。保留原始wall、逐次排除的首token后oracle成本、全部预热／评价任务、阶段时序和负对。515条native包含64任务（8预热／56评价）、192次真实工具执行（168评价）、256次全文token oracle和3状态。独立13项sanitizer检查包含fresh-KV greedy、Unicode/BPE尾、截断、超时、取消及仅执行一次；Native14K、原Stream和默认C/HTTP回归通过。首次CLI验收失败（工具独占计数假设与首轮用户LF失效）单独保留；LF归一化早于全部性能任务。

没有快照或主动逐出。临时输出共享当前canonical session；latest-only4KiB队列和4KiB工作副本是有界后缀scratch，不是另一份完整历史。最终完整模板渲染／前缀检查仍执行；BPE可能重算／丢弃尾token。要把首token准备与实际任务收益、额外小批计算、join等待、producer争用一起看；8192 token物理KV仍896MiB。详见[任务](data/tool-output-tasks.csv)、[逐对](data/tool-output-pairs.csv)、[阶段](data/tool-output-stages.csv)、[汇总](data/tool-output-summary.csv)与[逐对汇总](data/tool-output-pair-summary.csv)。单独真实0.6B生产探测返回Native格式错误rc7、零工具执行，能力失败保留。不包含构建优化、云SSE、Windows/CUDA或跨实验叠加收益。

## E30 · 输出观察窗与结束后停止预填充

固定10ms首次观察窗：工具已结束则跳过推测，后续也不消费已结束工具的积压尾。新40/48词、0/3000万循环任务，各7对；真实CLI及canonical/greedy校验与E29一致。wrapper减join包含owner通信与准备，不是纯线程成本。E29突发前端1.632/3.037ms、非join包装0.828/0.935ms，额外prefill46.853/12.951ms；这是阶段测量，尚不是小批次／分词／线程的因果消融。

| Words | Iterations | Task saving ms [min,max] | Faster /7 | Extra prefill ms | Extra frontend ms |
| --- | --- | --- | --- | --- | --- |
| 40 | 0 | -9.710 [-54.902,15.563] | 2 | 15.157 | 0.291 |
| 40 | 30000000 | 188.140 [36.308,222.913] | 7 | 89.427 | 2.670 |
| 48 | 0 | 11.535 [-22.266,28.884] | 5 | 0.387 | -0.000 |
| 48 | 30000000 | 282.308 [243.066,293.666] | 7 | 32.678 | 2.690 |

![Adaptive output](figures/tool-output-adaptive.svg)

全部515记录和负对保留。负载不同于E29，本轮没有同负载旧on或仅分词／仅线程隔离控制，不能用跨实验差值宣称因果改善幅度。见[E30证据](../evidence/tool-output-adaptive-20261031.json)。

## E31/E32 · 同负载隔离与输出增长门槛

E31同40/48词负载轮换off、E29 old、E30 on、仅线程/owner和仅分词；E32换36/52词负载验证off/on/progress。thread含回调、队列和owner往返；token只增加局部后缀构造／分词，不改canonical/KV。组间差包含调度互动，不能相加为纯部件成本。

| Experiment | Words | Iterations | Mode vs off | Task saving ms [min,max] | Faster /7 | Extra prefill ms | Extra frontend ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| E31 | 40 | 0 | old | -55.116 [-101.481,-28.895] | 0 | 58.527 | 2.564 |
| E31 | 40 | 0 | on | -8.121 [-31.383,77.201] | 2 | 7.638 | -0.000 |
| E31 | 40 | 0 | thread | -4.152 [-31.144,85.682] | 3 | -5.322 | -0.000 |
| E31 | 40 | 0 | token | 15.752 [-25.892,54.223] | 6 | -11.560 | 2.027 |
| E31 | 40 | 30000000 | old | 195.876 [88.622,251.118] | 7 | 86.516 | 3.067 |
| E31 | 40 | 30000000 | on | 205.595 [133.410,255.380] | 7 | 90.299 | 2.353 |
| E31 | 40 | 30000000 | thread | -1.815 [-96.137,26.703] | 2 | -3.367 | -0.000 |
| E31 | 40 | 30000000 | token | 3.837 [-73.955,14.562] | 4 | -2.218 | 3.125 |
| E31 | 48 | 0 | old | -22.264 [-130.256,80.577] | 2 | 15.380 | 2.997 |
| E31 | 48 | 0 | on | -13.745 [-63.908,44.049] | 3 | 1.841 | -0.000 |
| E31 | 48 | 0 | thread | 3.453 [-64.898,58.758] | 4 | 0.268 | -0.000 |
| E31 | 48 | 0 | token | 0.629 [-96.971,39.096] | 4 | 3.713 | 2.707 |
| E31 | 48 | 30000000 | old | 269.546 [-1720.279,305.327] | 6 | 26.697 | 3.843 |
| E31 | 48 | 30000000 | on | 267.400 [-465.572,369.655] | 6 | 47.862 | 2.625 |
| E31 | 48 | 30000000 | thread | -28.078 [-1299.672,-3.317] | 0 | 5.339 | -0.000 |
| E31 | 48 | 30000000 | token | -8.723 [-771.307,16.701] | 2 | 4.290 | 3.635 |
| E32 | 36 | 0 | on | 3.065 [-23.854,10.703] | 4 | 4.038 | -0.000 |
| E32 | 36 | 0 | progress | 1.538 [-24.572,40.460] | 5 | 0.121 | -0.000 |
| E32 | 36 | 25000000 | on | 111.044 [97.078,169.465] | 7 | 76.768 | 5.491 |
| E32 | 36 | 25000000 | progress | 91.036 [37.602,185.376] | 7 | 66.923 | 5.844 |
| E32 | 52 | 0 | on | 5.539 [-11.603,36.464] | 5 | -12.220 | 0.479 |
| E32 | 52 | 0 | progress | 5.337 [-30.462,15.519] | 4 | 4.857 | -0.000 |
| E32 | 52 | 25000000 | on | 173.037 [86.070,324.526] | 7 | 105.267 | 7.816 |
| E32 | 52 | 25000000 | progress | 210.939 [140.327,298.986] | 7 | 105.154 | 8.201 |

| Experiment | Words | Iterations | Baseline | Candidate | Task saving median [min,max] ms | Faster /7 |
| --- | --- | --- | --- | --- | --- | --- |
| E31 | 40 | 0 | off | thread | -4.152 [-31.144,85.682] | 3 |
| E31 | 40 | 0 | thread | token | 19.681 [-31.459,40.878] | 5 |
| E31 | 40 | 0 | token | old | -74.059 [-111.215,-36.263] | 0 |
| E31 | 40 | 0 | old | on | 46.380 [26.042,106.097] | 7 |
| E31 | 40 | 0 | off | on | -8.121 [-31.383,77.201] | 2 |
| E31 | 40 | 30000000 | off | thread | -1.815 [-96.137,26.703] | 2 |
| E31 | 40 | 30000000 | thread | token | 2.164 [-18.011,22.182] | 5 |
| E31 | 40 | 30000000 | token | old | 195.443 [162.577,243.760] | 7 |
| E31 | 40 | 30000000 | old | on | 11.643 [-69.860,87.039] | 5 |
| E31 | 40 | 30000000 | off | on | 205.595 [133.410,255.380] | 7 |
| E31 | 48 | 0 | off | thread | 3.453 [-64.898,58.758] | 4 |
| E31 | 48 | 0 | thread | token | -9.433 [-59.126,67.438] | 2 |
| E31 | 48 | 0 | token | old | 24.436 [-135.769,79.321] | 4 |
| E31 | 48 | 0 | old | on | -4.650 [-36.528,82.519] | 3 |
| E31 | 48 | 0 | off | on | -13.745 [-63.908,44.049] | 3 |
| E31 | 48 | 30000000 | off | thread | -28.078 [-1299.672,-3.317] | 0 |
| E31 | 48 | 30000000 | thread | token | 20.018 [-743.229,924.060] | 5 |
| E31 | 48 | 30000000 | token | old | 278.204 [-1344.666,972.403] | 6 |
| E31 | 48 | 30000000 | old | on | -2.146 [-55.427,1254.707] | 2 |
| E31 | 48 | 30000000 | off | on | 267.400 [-465.572,369.655] | 6 |
| E32 | 36 | 0 | off | on | 3.065 [-23.854,10.703] | 4 |
| E32 | 36 | 0 | off | progress | 1.538 [-24.572,40.460] | 5 |
| E32 | 36 | 0 | on | progress | 7.859 [-35.276,64.314] | 4 |
| E32 | 36 | 25000000 | off | on | 111.044 [97.078,169.465] | 7 |
| E32 | 36 | 25000000 | off | progress | 91.036 [37.602,185.376] | 7 |
| E32 | 36 | 25000000 | on | progress | -32.246 [-78.429,18.784] | 2 |
| E32 | 52 | 0 | off | on | 5.539 [-11.603,36.464] | 5 |
| E32 | 52 | 0 | off | progress | 5.337 [-30.462,15.519] | 4 |
| E32 | 52 | 0 | on | progress | -13.203 [-28.601,6.676] | 3 |
| E32 | 52 | 25000000 | off | on | 173.037 [86.070,324.526] | 7 |
| E32 | 52 | 25000000 | off | progress | 210.939 [140.327,298.986] | 7 |
| E32 | 52 | 25000000 | on | progress | 2.832 [-31.805,124.869] | 4 |

![Matched controls](figures/tool-output-isolation.svg)

![Growth gate](figures/tool-output-progress.svg)

增长策略在42次评价突发调用中推测更新为零，但没有全面优于计时策略：36词持续组反慢32.246ms（2/7更快），52词突发反慢13.203ms。相对关闭最差突发仍慢30.462ms，其中工具墙钟增加23.740ms、工具后增加5.691ms，流式预填充与分词均为零，包装增加0.391ms、join增加0.058ms。未进一步分开系统调度与间接争用；策略保持显式可选，不宣称稳定尾延迟改善。

E30最差对慢54.902ms，其中工具多14.659ms、工具后多41.046ms；额外prefill37.933ms、stream前端0.918ms。两次突发在约16ms完成前启动decode，留下113/132ms join等待。10ms计时器无法区分晚回收与持续输出。progress要求首输出后至少10ms再次观测到正文增长，单独超时和最终回调均不触发推测。负对、原始wall和oracle排除均保留。

## E33–E35 · 工具、进程回收与线程归因

E33在36/52词同负载补off/on/progress/thread对照；E34冻结可选macOS退出事件等待，换44/50词新负载验证六组原版／事件版。事件模式只改进程等待，KV保持常驻。下表正值为baseline−candidate，所有负对保留。

| Experiment | Words | Iterations | Baseline | Candidate | Task saving ms [min,max] | Faster /7 | Tool saving ms | EOF wait saving ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E33 | 36 | 0 | off | on | 8.096 [-5.064,35.516] | 6 | 11.617 | 11.061 |
| E33 | 36 | 0 | off | progress | 19.218 [-30.529,34.963] | 6 | -0.369 | 0.000 |
| E33 | 36 | 0 | off | thread | 9.594 [-33.598,36.078] | 5 | 2.441 | 0.202 |
| E33 | 36 | 0 | on | progress | -3.104 [-25.465,19.748] | 3 | -1.668 | -0.849 |
| E33 | 36 | 25000000 | off | on | 138.632 [4.810,180.307] | 7 | -0.089 | 0.034 |
| E33 | 36 | 25000000 | off | progress | 147.166 [120.581,224.747] | 7 | 4.754 | 0.004 |
| E33 | 36 | 25000000 | off | thread | 6.326 [-10.548,19.100] | 4 | -1.947 | 0.277 |
| E33 | 36 | 25000000 | on | progress | 16.361 [-18.051,132.256] | 5 | 5.686 | -0.030 |
| E33 | 52 | 0 | off | on | -18.003 [-29.868,38.927] | 2 | -1.255 | 0.791 |
| E33 | 52 | 0 | off | progress | -31.694 [-44.648,24.659] | 2 | -9.115 | 0.027 |
| E33 | 52 | 0 | off | thread | 8.675 [-42.903,26.115] | 4 | 11.589 | 12.004 |
| E33 | 52 | 0 | on | progress | -8.207 [-60.929,28.775] | 2 | 2.208 | 0.245 |
| E33 | 52 | 25000000 | off | on | 224.330 [22.098,386.584] | 7 | 8.766 | 21.125 |
| E33 | 52 | 25000000 | off | progress | 271.064 [-281.195,376.576] | 6 | 13.350 | 0.204 |
| E33 | 52 | 25000000 | off | thread | -2.864 [-361.043,169.672] | 3 | 2.787 | -0.440 |
| E33 | 52 | 25000000 | on | progress | -10.009 [-438.678,248.966] | 2 | -24.995 | -11.015 |
| E34 | 44 | 0 | off | off-event | -0.430 [-46.825,152.133] | 3 | 9.767 | 0.000 |
| E34 | 44 | 0 | on | on-event | 5.692 [-132.809,199.076] | 5 | 3.013 | 0.000 |
| E34 | 44 | 0 | progress | progress-event | 3.233 [-2.857,16.751] | 6 | 6.893 | 10.154 |
| E34 | 44 | 0 | off-event | on-event | -0.084 [-93.563,72.774] | 3 | 0.289 | 0.000 |
| E34 | 44 | 0 | off-event | progress-event | -0.269 [-15.659,56.783] | 3 | 0.295 | 0.000 |
| E34 | 44 | 0 | on-event | progress-event | -2.656 [-15.991,98.102] | 2 | 0.628 | 0.000 |
| E34 | 44 | 20000000 | off | off-event | -14.456 [-61.432,334.674] | 3 | 12.859 | 10.779 |
| E34 | 44 | 20000000 | on | on-event | 1.452 [-19.599,346.795] | 5 | 28.401 | 10.610 |
| E34 | 44 | 20000000 | progress | progress-event | -1.788 [-53.050,79.609] | 3 | 19.977 | 11.835 |
| E34 | 44 | 20000000 | off-event | on-event | 177.285 [144.027,238.723] | 7 | -4.753 | 0.001 |
| E34 | 44 | 20000000 | off-event | progress-event | 184.434 [89.888,264.492] | 7 | -1.541 | 0.827 |
| E34 | 44 | 20000000 | on-event | progress-event | 9.479 [-138.247,87.207] | 4 | 8.931 | 0.000 |
| E34 | 50 | 0 | off | off-event | 8.494 [-19.942,76.887] | 5 | 0.019 | 0.000 |
| E34 | 50 | 0 | on | on-event | 13.661 [-18.090,161.093] | 6 | 0.257 | 0.000 |
| E34 | 50 | 0 | progress | progress-event | -14.726 [-82.384,148.184] | 3 | 8.982 | 11.006 |
| E34 | 50 | 0 | off-event | on-event | -0.347 [-11.726,54.966] | 3 | 0.919 | 0.000 |
| E34 | 50 | 0 | off-event | progress-event | 7.187 [-94.278,58.940] | 4 | 1.310 | 0.000 |
| E34 | 50 | 0 | on-event | progress-event | -12.149 [-93.513,25.397] | 2 | -0.808 | 0.000 |
| E34 | 50 | 20000000 | off | off-event | 12.336 [-21.559,179.445] | 5 | 15.491 | 11.814 |
| E34 | 50 | 20000000 | on | on-event | 11.838 [-28.823,21.651] | 5 | 28.688 | 21.069 |
| E34 | 50 | 20000000 | progress | progress-event | 3.689 [-25.966,77.677] | 4 | 13.082 | 11.236 |
| E34 | 50 | 20000000 | off-event | on-event | 212.005 [171.369,250.316] | 7 | -6.598 | 0.000 |
| E34 | 50 | 20000000 | off-event | progress-event | 216.147 [183.692,265.103] | 7 | -17.599 | -10.696 |
| E34 | 50 | 20000000 | on-event | progress-event | 6.043 [-28.312,36.124] | 5 | -11.780 | -1.651 |
| E35 | 46 | 0 | off | off-race | -0.495 [-23.547,34.766] | 3 | 0.532 | 0.000 |
| E35 | 46 | 0 | off-event | off-race | 8.276 [-11.706,44.797] | 4 | -0.164 | 0.000 |
| E35 | 46 | 0 | progress-event | progress-race | -0.445 [-40.428,43.311] | 3 | -0.402 | 0.000 |
| E35 | 46 | 0 | off-race | progress-race | -0.730 [-41.487,35.709] | 3 | -0.200 | 0.000 |
| E35 | 46 | 15000000 | off | off-race | 40.677 [9.010,73.436] | 7 | 33.865 | 34.158 |
| E35 | 46 | 15000000 | off-event | off-race | 4.157 [-13.247,51.610] | 5 | 9.113 | 10.742 |
| E35 | 46 | 15000000 | progress-event | progress-race | -8.112 [-41.242,62.480] | 3 | 7.492 | 8.747 |
| E35 | 46 | 15000000 | off-race | progress-race | 152.085 [111.852,171.441] | 7 | -5.830 | -1.254 |
| E35 | 54 | 0 | off | off-race | -0.189 [-144.433,147.081] | 3 | 8.141 | 0.000 |
| E35 | 54 | 0 | off-event | off-race | -2.324 [-107.588,35.541] | 3 | -0.248 | 0.000 |
| E35 | 54 | 0 | progress-event | progress-race | -0.940 [-20.043,108.869] | 3 | 0.324 | 0.000 |
| E35 | 54 | 0 | off-race | progress-race | 7.770 [-3.154,148.628] | 4 | 0.811 | 0.000 |
| E35 | 54 | 15000000 | off | off-race | 48.196 [19.610,325.272] | 7 | 36.611 | 32.109 |
| E35 | 54 | 15000000 | off-event | off-race | 9.186 [-24.265,169.615] | 4 | 14.414 | 9.872 |
| E35 | 54 | 15000000 | progress-event | progress-race | 6.640 [-110.100,64.107] | 5 | 19.060 | 18.353 |
| E35 | 54 | 15000000 | off-race | progress-race | 138.815 [-8.919,153.671] | 6 | -8.687 | -1.137 |

![Process attribution](figures/tool-output-reap.svg)

![Exit event validation](figures/tool-output-event.svg)

E33复现36词突发最差慢30.529ms：工具多11.706ms、EOF轮询多12.008ms、工具后多14.309ms。52词最差慢44.648ms却是启动多8.741ms、工具后多34.043ms，轮询差几乎为零。这些突发growth没有推测更新。轮询解释了具体一部分，不能解释所有30ms级回退。

旧36词持续组增长策略慢32.246ms未复现：E33相对定时快16.361ms，producer墙钟少6.135ms、CPU少2.924ms，EOF等待只多0.030ms（独立中位数不可相加）。观测到的worker排队／回调远小于几十毫秒，但不能据此排除间接争用。未采频率、带宽和OS调度计数器，不能进一步硬指认硬件原因。E32缺少该观测，旧单对无法追溯定论。

明细见[进程阶段](data/tool-output-process-stages.csv)和[全部配对](data/tool-output-process-pairs.csv)。child-end在sidecar写入／退出前，后段包含观测IO；eof_poll_ms历史名称保留，在事件组表示实际事件等待。默认策略不变，空闲REPL显式选择on-event/progress-event；off-event须配合prefill off作为关闭推测的执行器控制。两版各13个sanitizer单元场景及32／48个真实CLI任务通过；EOF／超时／执行一次检查和默认C/HTTP/CLI回归通过。Native14K／完整Stream仍引用E29历史验收。不宣称Windows/CUDA、云SSE、物理KV释放或尾延迟保证。

E35每模式84次工具调用，EOF等待最大值分别为poll12.015ms、off-event12.013ms、growth-event12.006ms、off-race1.262ms、growth-race1.263ms。持续任务单独修正执行器off-race相对off快40.677／48.196ms，均7/7；流式相对相同修正的关闭组快152.085／138.815ms（7/7、6/7），突发−0.730／+7.770ms并不稳定。growth-race相对growth-event持续组为−8.112／+6.640ms，不是全面改善。

E35最差突发off-race相对off仍慢144.433ms：工具后多115.438ms、累计prefill多138.381ms，EOF等待和推测工作均为零。54词持续growth-race相对growth-event最差慢110.100ms，producer墙钟多127.289ms（CPU29.921ms、非CPU97.368ms），owner排队仅多0.004ms，prefill反少14.954ms。这些负对不支持直接归咎于worker排队或退出等待；间接资源争用与环境波动仍未细分。

E33逐工具owner排队中位数：timer/growth/thread-only为0.013／0.006／0.014ms，最大2.210／0.486／11.388ms；回调最大0.063／0.030／0.074ms。线程控制的排队异常值仍展示，小中位数不等于没有争用。另500条系统调用观测见[退出探针](data/tool-output-exit-probes.csv)，并发开发期记录单独标注。

![Exit race validation](figures/tool-output-race.svg)

E34保留大幅负对：44词突发on-event相对on最差慢132.809ms，推测更新仍为零，启动多26.051ms、累计prefill多105.400ms；50词突发progress-event相对progress最差慢82.384ms，含11.317ms EOF等待和73.088ms工具后等待。没有删负样本或把负结果改称收益。

独立100次退出系统调用探针中，10次超过1ms的等待全部发生在kevent注册返回ESRCH且未收到退出事件之后；只再试一次waitpid不足以避开该退出窗口。E35冻结仅在ESRCH或已收到NOTE_EXIT后用1ms有界重试，其他情况仍正常等事件并检查超时。换46/54词、0/1500万循环的新负载，off/off-event/progress-event/off-race/progress-race各1预热＋7评价。最终独占200次交替探针两组均未触发正等待，保留为未复现，不能拿它当提速证据。功能正确与性能效果分开。

E35增加13个sanitizer单元场景、40个真实CLI任务和event/race两路径的EOF／状态／超时／执行一次检查。修正版仍显式可选：/tool-output-policy progress-race配合prefill on；off-race配合prefill off是执行器控制。上表保留逐对完整任务成绩和全部负对；历史证据与实测源码归档不变。

## E36/E37 · 剩余回退隔离与按需启动消费者

E36同46/54词、0/1500万循环负载，比较off-race、休眠消费者、同增长门槛owner空操作、仅分词和真实预填充；退出竞态修正及最终收据／token／greedy保持一致。E37冻结按需创建消费者，再换42/55词、0/1800万循环验证off／原增长／按需增长。KV常驻，无快照、逐出或构建命令优化。

| Experiment | Words | Iterations | Baseline | Candidate | Task saving ms [min,max] | Faster /7 | Producer saving ms | Final prefill saving ms | Final prepare CPU saving ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E36 | 46 | 0 | off-race | idle-race | -13.197 [-52.427,72.138] | 3 | 0.091 | 7.798 | 0.342 |
| E36 | 46 | 0 | idle-race | thread-race | 23.513 [-78.044,35.753] | 4 | 0.108 | -12.203 | -2.895 |
| E36 | 46 | 0 | thread-race | token-race | -52.855 [-146.705,99.712] | 1 | -0.107 | -33.462 | -1.068 |
| E36 | 46 | 0 | token-race | progress-race | 11.279 [-43.835,153.509] | 5 | 0.040 | 18.778 | -1.777 |
| E36 | 46 | 0 | off-race | progress-race | -2.758 [-22.565,30.232] | 3 | 0.317 | -8.263 | -1.761 |
| E36 | 46 | 15000000 | off-race | idle-race | -2.165 [-77.978,41.076] | 3 | 3.097 | 0.270 | 0.757 |
| E36 | 46 | 15000000 | idle-race | thread-race | 1.851 [-61.235,98.238] | 4 | 7.516 | 17.905 | 0.215 |
| E36 | 46 | 15000000 | thread-race | token-race | -2.575 [-58.580,26.110] | 2 | -5.536 | -2.911 | -0.127 |
| E36 | 46 | 15000000 | token-race | progress-race | 155.608 [1.723,185.256] | 7 | -15.377 | 296.661 | 6.201 |
| E36 | 46 | 15000000 | off-race | progress-race | 156.071 [-46.110,207.727] | 6 | -8.514 | 307.533 | 6.502 |
| E36 | 54 | 0 | off-race | idle-race | -44.225 [-136.609,164.205] | 2 | 0.775 | -26.147 | -1.018 |
| E36 | 54 | 0 | idle-race | thread-race | 21.741 [-99.502,168.787] | 4 | 0.126 | 16.264 | -0.791 |
| E36 | 54 | 0 | thread-race | token-race | -12.344 [-134.354,133.580] | 3 | 0.011 | 2.374 | 1.252 |
| E36 | 54 | 0 | token-race | progress-race | -10.771 [-46.540,45.675] | 3 | -0.029 | 5.975 | 0.576 |
| E36 | 54 | 0 | off-race | progress-race | -14.805 [-59.287,168.762] | 3 | 0.598 | -23.021 | -1.490 |
| E36 | 54 | 15000000 | off-race | idle-race | 5.334 [-63.165,31.836] | 5 | -0.807 | 2.812 | -0.104 |
| E36 | 54 | 15000000 | idle-race | thread-race | 3.592 [-191.604,52.276] | 5 | -0.116 | 0.695 | 0.245 |
| E36 | 54 | 15000000 | thread-race | token-race | -4.528 [-7.179,157.979] | 2 | -1.107 | -0.160 | 0.007 |
| E36 | 54 | 15000000 | token-race | progress-race | 146.967 [98.576,167.953] | 7 | -1.565 | 284.614 | 5.345 |
| E36 | 54 | 15000000 | off-race | progress-race | 146.824 [96.787,179.974] | 7 | 1.352 | 282.387 | 5.516 |
| E37 | 42 | 0 | off-race | progress-race | 1.690 [-16.161,28.634] | 4 | 0.103 | 5.566 | 1.591 |
| E37 | 42 | 0 | off-race | lazy-race | -1.018 [-51.406,23.540] | 2 | 0.068 | 2.378 | -0.318 |
| E37 | 42 | 0 | progress-race | lazy-race | -2.556 [-38.351,23.960] | 3 | -0.047 | -3.188 | -0.667 |
| E37 | 42 | 18000000 | off-race | progress-race | 139.682 [83.459,197.049] | 7 | -1.642 | 225.513 | 2.364 |
| E37 | 42 | 18000000 | off-race | lazy-race | 141.552 [-16.223,192.553] | 6 | 3.954 | 223.222 | 1.754 |
| E37 | 42 | 18000000 | progress-race | lazy-race | -8.057 [-99.683,41.337] | 2 | -9.593 | -0.246 | -0.396 |
| E37 | 55 | 0 | off-race | progress-race | 2.239 [-19.202,3.072] | 4 | -0.007 | 1.791 | -0.034 |
| E37 | 55 | 0 | off-race | lazy-race | -0.706 [-17.077,2.837] | 3 | 0.004 | -0.562 | 0.254 |
| E37 | 55 | 0 | progress-race | lazy-race | -1.157 [-4.668,8.183] | 3 | 0.008 | -2.173 | 0.105 |
| E37 | 55 | 18000000 | off-race | progress-race | 190.649 [178.216,217.559] | 7 | -3.932 | 297.780 | 5.811 |
| E37 | 55 | 18000000 | off-race | lazy-race | 186.168 [51.977,189.868] | 7 | -4.596 | 305.033 | 5.657 |
| E37 | 55 | 18000000 | progress-race | lazy-race | -1.786 [-165.583,7.952] | 2 | 0.157 | 3.470 | 0.010 |

![Same-load isolation](figures/tool-output-contention.svg)

没有消费者时推理执行也会波动：突发off-race的计算量固定为8次decode、46／54词分别2407／2599个evaluated token，累计最终prefill仍为663.212–773.431ms／652.351–723.838ms。46词休眠线程最差对慢52.427ms，prefill多51.812ms，processCPU反少0.342ms，producer少0.292ms。46词仅分词控制最差慢176.074ms，prefill多135.522ms、processCPU仅多11.641ms，计算量相同且推测求值为零。后续prepare在消费者join之后运行，不能用消费者同时抢owner解释该阶段；间接历史效应与设备／系统调度仍未分开，CPU时间不代表GPU时间。

工具阶段也确有回退：E36持续46词真实预填充相对关闭有一对任务慢46.110ms，尽管最终prefill少232.001ms。producer墙钟多82.061ms，其中CPU多18.017ms、非CPU多64.044ms，owner排队仅多0.404ms。休眠／线程／分词控制未建立稳定的几十毫秒线程惩罚；没有硬件计数器进一步证明哪种间接影响导致producer非CPU时间增加。独立分量中位数不可相加。

![Lazy consumer validation](figures/tool-output-lazy.svg)

按需启动只消除确定无用的工作，没有消掉大回退：42次评价突发工具调用，原增长策略创建42个消费者、按需版为零，两组推测求值均为零。原线程构造在每个三工具突发任务的逐对中位合计0.079／0.049ms。按需版相对原版完整任务，突发反慢2.556／1.157ms，持续反慢8.057／1.786ms，四项负结果全部保留。按需持续流式相对关闭仍快141.552／186.168ms（6/7、7/7）；突发−1.018／−0.706ms无稳定收益。已证明减少资源操作，未证明比原增长策略更快。默认不切换。

E37按需相对原版持续最差慢99.683／165.583ms，producer墙钟分别多92.094／244.519ms、非CPU多69.954／223.439ms；55词该对最终prefill反少67.928ms，owner排队多4.553ms、最终decode数相同。移动约0.05ms的构造不能解释165ms整任务负对。全部负结果保留，不剔除异常值、不据评价调参。

明细见[任务](data/tool-output-contention-tasks.csv)、[全部配对](data/tool-output-contention-pairs.csv)、[索引阶段](data/tool-output-contention-phases.csv)，保留CPU、decode、producer和线程构造观测。并行worker可使processCPU超过wall；最终decode减少表示工作提前，不表示总推理工作减少。13／22个原生sanitizer场景、40／24个真实CLI sanitizer任务及最终默认C/HTTP/CLI回归通过。覆盖按需启动前取消、exit3、超时、截断、Unicode/NUL和容量拒绝不重执行；未注入线程构造OOM。Native14K／完整Stream仍为E29历史检查。不作GPU频率或Windows/CUDA结论。

## E38/E39 · decode、同步与可运行调度

E38在42/55词、0/1800万循环同负载比较关闭／休眠／仅线程／增长；E39换43/53词、0/1600万循环比较逐块／合并内部同步，并保留流式开关。每实验1027条CLI记录＋96条同期producer-alone记录，共1123条。命令预构建，模型／KV常驻。独立producer的stdout为/dev/null，CLI为管道，因此只比较计算／调度观测，不把不同父进程启动或IO差计为收益。

| Experiment | Words | Iterations | Baseline | Candidate | Task saving ms [min,max] | Faster /7 | Final decode saving ms | Final sync saving ms | Final prefill saving ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E38 | 42 | 0 | off-race | idle-race | 0.066 [-26.772,9.950] | 4 | -0.079 | 1.457 | 1.611 |
| E38 | 42 | 0 | idle-race | thread-race | 0.548 [-24.885,29.968] | 4 | -0.181 | -2.397 | -0.316 |
| E38 | 42 | 0 | off-race | progress-race | 0.154 [-12.093,10.398] | 4 | 0.040 | 0.937 | -0.913 |
| E38 | 42 | 18000000 | off-race | idle-race | 6.407 [-98.463,45.914] | 4 | -0.500 | 1.589 | 1.371 |
| E38 | 42 | 18000000 | idle-race | thread-race | 13.839 [-95.870,118.962] | 4 | 0.613 | -0.485 | 0.131 |
| E38 | 42 | 18000000 | off-race | progress-race | 163.185 [94.118,238.159] | 7 | 1.761 | 235.373 | 237.271 |
| E38 | 55 | 0 | off-race | idle-race | -0.264 [-11.930,12.324] | 3 | 0.505 | -1.816 | 0.547 |
| E38 | 55 | 0 | idle-race | thread-race | -12.057 [-26.086,8.052] | 3 | -3.413 | 4.154 | -4.442 |
| E38 | 55 | 0 | off-race | progress-race | 2.353 [-13.155,5.124] | 4 | -2.483 | 0.891 | 0.434 |
| E38 | 55 | 18000000 | off-race | idle-race | 9.371 [-32.320,24.224] | 6 | 0.762 | 3.446 | 4.698 |
| E38 | 55 | 18000000 | idle-race | thread-race | 2.043 [-11.401,24.562] | 5 | 0.189 | 0.249 | 0.440 |
| E38 | 55 | 18000000 | off-race | progress-race | 189.609 [175.321,217.267] | 7 | 5.104 | 298.611 | 304.017 |
| E39 | 43 | 0 | off-race | off-drain | 2.332 [-14.574,28.530] | 5 | -72.362 | 75.444 | 3.604 |
| E39 | 43 | 0 | progress-race | progress-drain | 10.408 [-6.216,21.935] | 5 | -71.596 | 77.129 | 5.638 |
| E39 | 43 | 0 | off-drain | progress-drain | 0.083 [-3.687,30.460] | 4 | -0.370 | 0.656 | 0.267 |
| E39 | 43 | 16000000 | off-race | off-drain | 2.616 [-35.150,12.177] | 5 | -73.266 | 70.945 | -2.956 |
| E39 | 43 | 16000000 | progress-race | progress-drain | 8.022 [-22.930,22.845] | 5 | -72.693 | 72.150 | -1.002 |
| E39 | 43 | 16000000 | off-drain | progress-drain | 123.224 [81.289,148.944] | 7 | 1.997 | 229.124 | 231.150 |
| E39 | 53 | 0 | off-race | off-drain | 2.369 [-36.111,8.882] | 5 | -491.394 | 496.522 | 5.262 |
| E39 | 53 | 0 | progress-race | progress-drain | 1.331 [-7.919,10.182] | 4 | -493.776 | 494.552 | 2.016 |
| E39 | 53 | 0 | off-drain | progress-drain | -3.296 [-6.990,29.048] | 2 | 1.774 | -4.078 | -2.259 |
| E39 | 53 | 16000000 | off-race | off-drain | 3.904 [-44.039,66.908] | 4 | -469.545 | 474.810 | 9.399 |
| E39 | 53 | 16000000 | progress-race | progress-drain | 11.822 [-35.597,94.807] | 5 | -73.195 | 79.915 | 7.533 |
| E39 | 53 | 16000000 | off-drain | progress-drain | 169.701 [144.178,208.896] | 7 | 401.758 | -116.966 | 289.752 |

![Decode and scheduler attribution](figures/decode-schedule.svg)

E38突发关闭组，累计最终decode调用中位8.478／19.754ms，显式同步518.959／668.833ms，sync ownerCPU仅0.114／0.313ms。42词关闭组prefill最大减最小21.640ms，其中sync多20.305ms、decode多1.336ms，token／decode计算量相同；55词差22.904ms，其中sync多17.699ms。旧71–110ms范围本轮未复现，历史数据仍保留。已定位等待阶段，不能当作GPU核函数时长：decode可内部等待，同步还包含未完成工作及host唤醒／调度。

producer是单线程。本M5的proc原始计数须乘125/3：100ms CPU校验得到2,400,083个CPU ticks，对照CLOCK_THREAD_CPUTIME_ID为100,000,083ns。E38持续42词，即使模型进程空闲，独立producer的ready等待代理仍达56.318ms，中位墙钟150.745ms、CPU142.341ms；关闭／休眠／仅线程／增长的逐工具最大ready代理55.041／75.191／79.983／75.607ms，不是随消费者工作递增的惩罚。退休指令中位约873–876M。55词独立最大1.260ms、增长最大11.949ms，各模式指令中位约865M。这证明存在背景CPU供给延迟，也保留较小的模式相关变化；没有定位竞争PID，不能声称间接争用为零。

runnable包含正在运行，故ready代理=(runnable−CPU)×timebase，blocked代理=wall−runnable×timebase。计数更新有滞后，任务合计中位约−13ms等负值保留，不代表物理负等待。持续42词的setup／output逐工具中位约0.08–0.13ms，较大延迟落在compute／runnable跨度，未落在已测文件／输出跨度；独立100ms sleep校验也暴露更新误差。持续42词独立producer的非自愿切换中位790次，55词37次。每shape五模式共105次评价调用，ready代理与非自愿切换的Pearson r为0.700／0.405；相关支持调度机制，但没有定位竞争进程，不宣称精确分解每一毫秒非CPU时间。

![Deferred internal synchronization](figures/deferred-sync.svg)

E39只在同一次prefill内部减少显式host屏障，公开返回前排空，greedy重放／失败仍同步。43词任务少一次最终显式同步，53词突发少四次。大部分同步下降移入decode：53词突发off-drain相对off-race，sync少496.522ms，decode多491.394ms，最终prefill只少5.262ms、整任务快2.369ms，不能宣传为497ms提速。43词持续off-drain的最终prefill反慢2.956ms，虽整任务中位快2.616ms；负结果均保留。

四个case中off-drain相对strict整任务中位快2.332／2.616／2.369／3.904ms；growth-drain快10.408／8.022／1.331／11.822ms，但每项仅4–5/7获益，最差仍慢44.039ms（关闭）和35.597ms（增长）。相同合并同步基线上，流式持续任务仍快123.224／169.701ms，均7/7；突发+0.083／−3.296ms无稳定收益。合并同步保持显式选择，默认不变；未据评价调参、未删负样本、不跨轮相减。

E39最差off-drain持续53词对慢44.039ms：producer墙钟多23.529ms、CPU多19.195ms、ready代理仅多3.137ms；最终prefill多18.720ms、owner排队为零。producer退休指令多0.186%、cycles多0.316%、CPU时间多5.871%。没有重叠推理时运行速率也会变化；计数与CPU运行速率／供给变化相容，但没有直接测频率或核心驻留。算术producer也不能代表内存带宽密集工具。

明细见[任务](data/decode-schedule-tasks.csv)、[配对](data/decode-schedule-pairs.csv)、[全部producer](data/decode-schedule-producers.csv)和[decode阶段](data/decode-schedule-phases.csv)，保留原始计数与负代理值。E38/E39通过22／30个原生sanitizer场景、32／32个真实CLI sanitizer任务及24／24个producer控制；E39当前源码通过14,357-token合并同步Native、完整strict Stream与默认C/HTTP/CLI回归。长上下文／Stream是E39验收，不将其标为E38源码重跑。未注入decode失败或线程构造OOM；未验收Windows/CUDA或GPU硬件时间戳。

口径对照固定版本[Metal同步实现](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/ggml/src/ggml-metal/ggml-metal-context.m)、[XNU runnable计时生命周期](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/sched_prim.c)和[task计数汇总](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c)。上述因果边界是代码与对照观测的推断，不是硬件trace归因。

## E40/E41 · 模型进程CPU竞争源隔离

E38的producer-alone仍让模型存活。E40/E41因此用加载前／退出后两侧absent控制夹住resident观测：每rep重开模型，通过真实四次Native／三工具fixture，完成后立即测、静置100ms后再测，然后正常退出模型。E40以prefill关闭任务初始化，E41开启增长流式。均43/53词、1600万循环，每状态3次producer，1预热＋7评价：192条producer、16条fixture、3条状态，共211条／实验。顺序固定、时间漂移仍存在；模型CPU采样覆盖整个producer子进程，比producer main窗口略宽。

| Experiment | Words | State | Calls | Producer wall median [min,max] ms | Producer CPU median ms | Ready proxy max ms | Model CPU median / max ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| E40 | 43 | absent-after | 21 | 91.177 [89.193,92.904] | 90.953 | 1.110 | 0.0000 / 0.0000 |
| E40 | 43 | absent-before | 21 | 90.929 [88.400,99.693] | 90.555 | 4.061 | 0.0000 / 0.0000 |
| E40 | 43 | resident-immediate | 21 | 91.456 [89.636,92.735] | 91.299 | 1.317 | 0.0686 / 0.1003 |
| E40 | 43 | resident-settled | 21 | 91.495 [89.983,99.496] | 91.414 | 0.138 | 0.0564 / 0.0722 |
| E40 | 53 | absent-after | 21 | 91.398 [90.059,93.046] | 91.272 | -0.416 | 0.0000 / 0.0000 |
| E40 | 53 | absent-before | 21 | 91.461 [90.105,93.163] | 91.404 | 0.884 | 0.0000 / 0.0000 |
| E40 | 53 | resident-immediate | 21 | 91.042 [90.357,95.056] | 91.004 | 1.020 | 0.0608 / 0.0882 |
| E40 | 53 | resident-settled | 21 | 91.799 [90.374,99.365] | 91.714 | 1.419 | 0.0628 / 0.1324 |
| E41 | 43 | absent-after | 21 | 90.070 [87.447,109.511] | 90.018 | 4.039 | 0.0000 / 0.0000 |
| E41 | 43 | absent-before | 21 | 89.469 [86.782,125.423] | 89.434 | 27.228 | 0.0000 / 0.0000 |
| E41 | 43 | resident-immediate | 21 | 90.876 [87.814,118.667] | 90.857 | 13.887 | 0.0694 / 0.3072 |
| E41 | 43 | resident-settled | 21 | 90.713 [88.412,98.962] | 90.697 | 2.857 | 0.0627 / 0.2460 |
| E41 | 53 | absent-after | 21 | 99.381 [91.300,131.132] | 98.830 | 20.284 | 0.0000 / 0.0000 |
| E41 | 53 | absent-before | 21 | 98.110 [91.484,115.858] | 97.666 | 8.115 | 0.0000 / 0.0000 |
| E41 | 53 | resident-immediate | 21 | 101.805 [91.904,133.124] | 98.826 | 24.881 | 0.1969 / 0.3701 |
| E41 | 53 | resident-settled | 21 | 103.676 [91.324,184.853] | 100.679 | 70.635 | 0.2272 / 0.4471 |

![Model CPU source controls](figures/model-idle.svg)

E40关闭预热组没有复现大等待，resident模型CPU最高不超过0.1324ms。E41流式预热组复现了：53词静置后producer ready代理70.635ms，main墙钟184.853ms、自身CPU108.246ms、compute184.680ms、output0.096ms、非自愿切换312次；覆盖整个子进程的窗口里模型CPU仅0.4223ms、采集器1.015ms。另43词加载模型前也有27.228ms ready代理，墙钟125.423ms、CPU98.741ms。因此无活动消费者、模型CPU很少甚至模型进程不存在时，也会出现显著可运行延迟；这些样本不支持以模型残留线程忙转解释。

这区分了可运行CPU供给延迟与自有模型进程CPU占用，没有定位所有竞争工作；没有采其他PID名单。GPU／驱动、缓存、热状态、CPU／核心运行速率的历史效应未全面profile，不声称排除全部间接影响。负ready代理保留。CSV的前后absent平均只作描述，不能当作已校正时间漂移的因果估计。两次完整诊断均保留，包括第一轮未复现；未据此再加运行时优化或改变默认。

见[全部控制](data/model-idle-controls.csv)、[统计](data/model-idle-summary.csv)、[前后括号对照](data/model-idle-pairs.csv)。32个模型fixture通过canonical／token／greedy和96次实际工具调用，32个自有模型进程正常关闭。这是使用E39已验收二进制的CPU竞争源诊断，不是每轮192个额外自主模型任务或通用工具能力成绩。

## E42–E44 · GPU执行、通知与有限尾批合并

三个独立实验各1539条主CLI记录。E42/E43在43/53词、0/1600万循环同负载测设备时序、关闭observer与完成marker；E44换45/51词、0/1400万循环验证有限尾批合并。KV常驻，无快照／逐出／构建优化；动作选择脚本控制，CLI／工具执行和token／greedy校验均真实。

旧E39最差44.039ms对包含producer墙钟多23.529ms、最终prefill多18.720ms，没有Metal trace，不能用新实验追溯精确分配旧44ms。新样本可以直接定位等待。多buffer的GPU区间取并集，不相加；表示命令执行跨度，不是纯shader忙时。

![Metal timeline](figures/metal-timeline.png)

| E42 strict off | Iterations | GPU union ms | Sync GPU overlap ms | Pre-GPU gap ms | Post-GPU return upper lag ms | Uncovered commit-to-start ms |
| --- | --- | --- | --- | --- | --- | --- |
| 43 | 0 | 532.458 [526.210,543.293] | 529.760 [521.158,541.446] | 0.092 [0.072,0.840] | 4.500 [1.430,5.764] | 2.043 [1.202,3.346] |
| 43 | 16000000 | 506.200 [497.436,520.844] | 503.323 [493.944,513.211] | 0.086 [0.063,1.428] | 1.677 [0.951,4.649] | 2.224 [1.441,3.867] |
| 53 | 0 | 631.287 [600.919,706.969] | 627.030 [598.391,693.767] | 0.059 [0.007,0.402] | 2.640 [0.842,12.053] | 2.388 [1.728,4.561] |
| 53 | 16000000 | 635.865 [617.496,695.809] | 634.280 [614.559,689.009] | 0.040 [0.006,0.141] | 2.412 [0.981,17.615] | 3.008 [1.573,4.517] |

strict关闭组同步时间主要与实际GPU执行重叠；未解释提交延迟和host返回尾部分开。E42 strict关闭组单次wait返回尾部最高14.006ms，全部带trace模式最高57.657ms。大的commit→start累计主要与自己前序GPU工作重叠；排除后的剩余仍混合CPU driver、未捕获工作、设备排队及系统调度。这些API不能精确归属其他应用的GPU队列占用或内核级CPU唤醒。

Apple将[GPUStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime?language=objc)定义为设备执行时间，[kernelStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/kernelstarttime?language=objc)为CPU驱动调度；[waitUntilCompleted](https://developer.apple.com/documentation/metal/mtlcommandbuffer/waituntilcompleted%28%29?language=objc)还等待完成handler返回。E43另设可关闭的只记时间handler；通知交付和handler后的返回都不能称纯CPU唤醒。

![Completion notification](figures/metal-notification.png)

| E43 off / marker | Iterations | GPUend to marker delivery ms | Marker end to wait return ms | Covered waits / missing |
| --- | --- | --- | --- | --- |
| 43 | 0 | 0.758 [0.488,2.286] | 0.194 [0.121,1.141] | 35 / 0 |
| 43 | 16000000 | 0.278 [0.200,0.455] | 0.045 [0.023,0.069] | 35 / 0 |
| 53 | 0 | 0.988 [0.506,8.584] | 0.158 [0.083,1.329] | 56 / 0 |
| 53 | 16000000 | 1.014 [0.393,1.986] | 0.240 [0.061,0.479] | 56 / 0 |

53词突发marker任务累计通知交付最高8.584ms、marker后返回最高1.329ms，GPU重叠中位655.283ms。另一个E43 43词增长突发wait的16.376ms尾部可分为10.728ms通知交付与5.648ms marker后返回。因此应分开设备工作与host通知／调度，不能把数百毫秒叫CPU唤醒。bare／observer及marker对照均有正负任务差；E42另有数秒级producer／host异常，包含deferred-progress反慢3637.772ms，全部保留，E43较平稳的复测不抹掉E42。

| Experiment | Words | Iterations | Baseline | Candidate | Task saving median [min,max] ms | Faster /7 |
| --- | --- | --- | --- | --- | --- | --- |
| E42 | 43 | 0 | off-race | off-drain | 14.815 [-55.777,141.576] | 5 |
| E42 | 43 | 0 | progress-race | progress-drain | 5.128 [-60.674,81.820] | 4 |
| E42 | 43 | 16000000 | off-race | off-drain | -19.059 [-1297.225,70.713] | 3 |
| E42 | 43 | 16000000 | progress-race | progress-drain | -13.846 [-122.074,266.230] | 3 |
| E42 | 53 | 0 | off-race | off-drain | -36.661 [-129.691,62.148] | 3 |
| E42 | 53 | 0 | progress-race | progress-drain | -36.098 [-3637.772,28.856] | 1 |
| E42 | 53 | 16000000 | off-race | off-drain | -51.631 [-471.452,986.880] | 3 |
| E42 | 53 | 16000000 | progress-race | progress-drain | -25.486 [-1656.688,1802.983] | 2 |
| E43 | 43 | 0 | off-race | off-race-notify | 13.342 [-22.083,21.411] | 5 |
| E43 | 43 | 0 | progress-race | progress-race-notify | -0.609 [-27.317,18.707] | 3 |
| E43 | 43 | 0 | off-race-bare | off-race | -0.790 [-29.492,29.768] | 3 |
| E43 | 43 | 0 | progress-race-bare | progress-race | -15.407 [-31.386,6.931] | 2 |
| E43 | 43 | 0 | off-race-bare | progress-race-bare | 4.994 [-9.620,40.218] | 5 |
| E43 | 43 | 16000000 | off-race | off-race-notify | -12.600 [-79.333,22.466] | 1 |
| E43 | 43 | 16000000 | progress-race | progress-race-notify | -3.943 [-161.352,41.403] | 3 |
| E43 | 43 | 16000000 | off-race-bare | off-race | -0.299 [-24.263,46.584] | 3 |
| E43 | 43 | 16000000 | progress-race-bare | progress-race | -15.197 [-36.838,9.299] | 1 |
| E43 | 43 | 16000000 | off-race-bare | progress-race-bare | 135.424 [116.654,160.094] | 7 |
| E43 | 53 | 0 | off-race | off-race-notify | 3.217 [-46.320,35.154] | 4 |
| E43 | 53 | 0 | progress-race | progress-race-notify | 3.151 [-18.437,33.533] | 4 |
| E43 | 53 | 0 | off-race-bare | off-race | -6.831 [-21.005,37.335] | 3 |
| E43 | 53 | 0 | progress-race-bare | progress-race | -16.263 [-39.884,28.565] | 2 |
| E43 | 53 | 0 | off-race-bare | progress-race-bare | -1.708 [-27.866,42.617] | 3 |
| E43 | 53 | 16000000 | off-race | off-race-notify | 8.000 [-51.775,32.567] | 5 |
| E43 | 53 | 16000000 | progress-race | progress-race-notify | 7.275 [-213.002,35.031] | 4 |
| E43 | 53 | 16000000 | off-race-bare | off-race | -12.839 [-79.424,18.551] | 1 |
| E43 | 53 | 16000000 | progress-race-bare | progress-race | -16.157 [-91.320,0.294] | 1 |
| E43 | 53 | 16000000 | off-race-bare | progress-race-bare | 192.264 [161.421,253.295] | 7 |

E42发现真实尾批成本：588 token拆为512＋76，某53词突发任务三个76-token尾批分别占28.665／33.070／36.619ms。E44所有对照均分配1024 batch容量，普通chunk cap512，仅当剩余513–1024 token完整落在本次预算内才合并；不能超出工具流式预算512。两组均strict同步，CLI默认batch512和默认策略保持原样。

![Tail coalescing](figures/tail-coalescing.png)

| E44 words | Iterations | Baseline | Candidate | Task saving median [min,max] ms | Faster /7 | Final prefill saving median ms |
| --- | --- | --- | --- | --- | --- | --- |
| 45 | 0 | off-split-bare | off-coalesce-bare | 36.407 [31.282,49.671] | 7 | 36.770 |
| 45 | 0 | progress-split-bare | progress-coalesce-bare | 42.533 [21.956,86.165] | 7 | 42.711 |
| 45 | 0 | off-split-bare | progress-split-bare | -4.988 [-48.980,-2.573] | 0 | -3.597 |
| 45 | 0 | off-coalesce-bare | progress-coalesce-bare | 1.718 [-20.275,5.903] | 4 | 3.193 |
| 45 | 0 | off-split | off-coalesce | 32.909 [17.940,46.281] | 7 | 35.166 |
| 45 | 14000000 | off-split-bare | off-coalesce-bare | -3.341 [-86.283,100.857] | 3 | 3.840 |
| 45 | 14000000 | progress-split-bare | progress-coalesce-bare | 9.051 [-20.868,69.030] | 4 | 3.620 |
| 45 | 14000000 | off-split-bare | progress-split-bare | 138.052 [96.641,241.691] | 7 | 265.104 |
| 45 | 14000000 | off-coalesce-bare | progress-coalesce-bare | 152.803 [125.405,198.626] | 7 | 271.686 |
| 45 | 14000000 | off-split | off-coalesce | 17.231 [-30.842,42.251] | 5 | 14.385 |
| 51 | 0 | off-split-bare | off-coalesce-bare | 28.445 [11.714,30.869] | 7 | 28.485 |
| 51 | 0 | progress-split-bare | progress-coalesce-bare | 29.019 [0.537,38.365] | 7 | 26.087 |
| 51 | 0 | off-split-bare | progress-split-bare | -9.303 [-12.949,3.241] | 2 | -4.095 |
| 51 | 0 | off-coalesce-bare | progress-coalesce-bare | -2.125 [-14.450,3.544] | 2 | -0.173 |
| 51 | 0 | off-split | off-coalesce | 29.150 [18.783,41.552] | 7 | 27.391 |
| 51 | 14000000 | off-split-bare | off-coalesce-bare | 22.623 [-14.723,115.141] | 6 | 30.201 |
| 51 | 14000000 | progress-split-bare | progress-coalesce-bare | 35.338 [-56.910,107.938] | 6 | 2.227 |
| 51 | 14000000 | off-split-bare | progress-split-bare | 158.348 [94.399,330.466] | 7 | 331.925 |
| 51 | 14000000 | off-coalesce-bare | progress-coalesce-bare | 181.509 [118.886,276.180] | 7 | 302.293 |
| 51 | 14000000 | off-split | off-coalesce | -11.240 [-173.572,103.248] | 3 | 18.263 |

bare合并在45/51词突发任务快36.407／28.445ms，均7/7。45词持续关闭组中位反慢3.341ms、最差86.283ms：该对最终prefill多93.325ms（其中sync多84.062ms），工具墙钟反而少20.539ms；bare没有设备时间戳，不能把这个尾部精确归为GPU还是host唤醒。带probe的51词持续组GPU跨度少23.360ms、最终prefill少18.263ms，但整任务中位反慢11.240ms，工具墙钟多32.426ms。因此设备改进不保证每组整任务提速。合并后的增长流式相对关闭仍在持续任务快152.803／181.509ms，均7/7；突发仅+1.718／-2.125ms。

| E44 profiled off | Iterations | GPU span saving median ms | Final prefill saving median ms | Tool wall saving median ms | Whole task saving median ms |
| --- | --- | --- | --- | --- | --- |
| 45 | 0 | 32.051 | 35.166 | -0.708 | 32.909 |
| 45 | 14000000 | 6.094 | 14.385 | -0.387 | 17.231 |
| 51 | 0 | 23.996 | 27.391 | 3.016 | 29.150 |
| 51 | 14000000 | 23.360 | 18.263 | -32.426 | -11.240 |

bare组衡量不采集Metal trace时的端到端行为，带observer的split／coalesce对照衡量设备跨度，不跨实验累加收益。batch1024会增加计算缓冲区容量，这不是内存优化，也不是旧512容量的精确基线；对比E42 batch512，Metal计算预留298.75→597.50MiB、CPU计算12.01→24.03MiB，KV均896MiB。这是初始化预留而非峰值RSS，实际分配见E44 method元数据。保留全部负对，7次不能保证尾延迟。

见[任务](data/metal-tasks.csv)、[全部配对指标](data/metal-pairs.csv)、[command时间戳](data/metal-commands.csv)、[关联wait分解](data/metal-waits.csv)、[scope分解](data/metal-scopes.csv)。每轮48个真实CLI sanitizer任务；E42/E43各30原生场景，E44为47，含预算／最小批量／非法原子设置／重置。最终E44源码还通过14,357-token合并Native、strict Stream与默认C/HTTP/CLI回归。没有注入decode失败，未验收Windows/CUDA、其他设备调度精确trace或0.6B自主能力。

9575条Metal附加记录与主CLI记录分列（7179 command、2393 wait、3 metadata），原始trace可追溯；主记录数不表示独立任务数。

## E45/E46 · 持续尾延迟与更小计算预留

E45按E44负载重测split／coalesce×bare／无marker／marker，1539主记录。旧86.283ms bare仍没有GPU时间戳；最终prefill多93.325ms分散在四次prepare，分别22.717／11.694／32.119／26.795ms，每次owner CPU反而减少。因此它不是一次已被测到的CPU唤醒，也不是额外CPU分词处理；旧样本设备进展与host通知仍无法精确区分。

| Historical E44 step | Tokens | Extra prefill ms | Extra decode ms | Extra sync ms | Extra owner CPU ms |
| --- | --- | --- | --- | --- | --- |
| 0 | 811 | 22.717 | -1.192 | 23.910 | -1.238 |
| 1 | 514 | 11.694 | -1.614 | 13.311 | -1.687 |
| 2 | 514 | 32.119 | -1.427 | 33.545 | -1.228 |
| 3 | 514 | 26.795 | 13.339 | 13.296 | -0.822 |

E45没有重现86ms：持续bare最差慢1.908ms（工具＋3.871ms、prefill－2.058ms）；无marker trace最差慢11.248ms（工具＋14.212ms、prefill－3.054ms）。marker最差慢1.157ms，工具＋2.069ms、GPU并集＋1.991ms、decode－3.797ms，通知／返回反而少0.180／0.043ms。这些新负对有对应阶段证据，不能据此宣称旧尾延迟已消除。45词持续marker的GPU跨度中位只少2.486ms，突发少36.747ms；合批收益与工作节奏有关。

![Sustained tail](figures/sustained-tail.png)

| E45 paced words | Candidate | Worst extra task ms | Extra tool ms | Extra prefill ms | Extra GPU span ms | Extra notify delivery ms | Extra post-marker return ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 45 | off-coalesce-bare | 1.908 | 3.871 | -2.058 | — | — | — |
| 51 | off-coalesce-bare | -24.172 | 4.285 | -28.489 | — | — | — |
| 45 | off-coalesce | 11.248 | 14.212 | -3.054 | -0.123 | — | — |
| 51 | off-coalesce | -23.345 | 2.999 | -26.256 | -23.544 | — | — |
| 45 | off-coalesce-notify | 1.157 | 2.069 | -0.858 | 1.991 | -0.180 | -0.043 |
| 51 | off-coalesce-notify | -24.569 | 0.377 | -24.964 | -22.138 | -0.203 | -0.055 |

通知列只对marker模式有观测；无marker trace的0表示未观测，不是测得零延迟。GPU跨度含内部访存／同步及可能的设备抢占；通知与marker后返回仍含driver／handler／调度协调。没有采GPU频率／温度、其他队列时间线或内核CPU唤醒trace；全部负对及未复现保留。

计算预留原因直接可查：cxf启动参数同时设置n_batch／n_ubatch，固定[llama.cpp sched_reserve](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/src/llama-context.cpp#L596)按n_ubatch预留最大图。E46复用已有参数设640，不改推理源码或运行时二进制，不新增context／动态重分配／快照／逐出。较大初始输入继续分块，约600-token工具增量可一次处理。

| Capacity | Loads | Metal compute MiB | CPU compute MiB | Physical KV MiB |
| --- | --- | --- | --- | --- |
| 512 | 7 | 298.75 | 12.01 | 896.00 |
| 640 | 7 | 373.44 | 15.02 | 896.00 |
| 1024 | 7 | 597.50 | 24.03 | 896.00 |

640的Metal计算预留373.44MiB，相对1024的597.50MiB少224.06MiB（37.5%），相对默认512仅多74.69MiB；CPU计算24.03→15.02MiB，KV仍896MiB。这是初始化预留，不是峰值RSS或KV节省。默认仍512，640是显式配置，不是在任务中免费切容量。

新47/54词、0/1200万循环，7个外层block旋转512/split、640/coalesce、1024/coalesce加载与模式顺序；每容量有关闭bare、增长bare、关闭marker，每负载1warm＋1eval。21模型、252评价＋252warm任务，4095主记录。加载／warm／helper首次执行不计评价，warm原样保留，每任务／加载内KV常驻；block配对减少但不消除时间漂移。

![Capacity control](figures/capacity-control.png)

| E46 words | Iterations | Baseline | Candidate | Task saving median [min,max] ms | Faster /7 | Final prefill saving ms |
| --- | --- | --- | --- | --- | --- | --- |
| 47 | 0 | off-512-bare | off-640-bare | 15.664 [-9.195,62.865] | 6 | 13.139 |
| 47 | 0 | off-1024-bare | off-640-bare | -6.090 [-121.219,26.477] | 3 | -4.318 |
| 47 | 0 | growth-512-bare | growth-640-bare | 27.527 [-2.404,63.543] | 5 | 26.962 |
| 47 | 0 | growth-1024-bare | growth-640-bare | -7.742 [-27.953,24.530] | 3 | -8.002 |
| 47 | 0 | off-640-bare | growth-640-bare | 0.291 [-21.893,115.680] | 4 | 0.654 |
| 47 | 12000000 | off-512-bare | off-640-bare | 35.721 [-12.543,55.136] | 6 | 32.622 |
| 47 | 12000000 | off-1024-bare | off-640-bare | -8.158 [-56.075,30.536] | 3 | -10.082 |
| 47 | 12000000 | growth-512-bare | growth-640-bare | -24.934 [-48.957,56.550] | 1 | 30.349 |
| 47 | 12000000 | growth-1024-bare | growth-640-bare | -3.756 [-39.236,9.139] | 1 | -4.434 |
| 47 | 12000000 | off-640-bare | growth-640-bare | 125.864 [106.958,146.195] | 7 | 214.053 |
| 54 | 0 | off-512-bare | off-640-bare | 2.217 [-176.227,160.265] | 4 | 3.519 |
| 54 | 0 | off-1024-bare | off-640-bare | -45.389 [-156.310,21.067] | 2 | -44.088 |
| 54 | 0 | growth-512-bare | growth-640-bare | -1.849 [-168.364,36.389] | 3 | -1.898 |
| 54 | 0 | growth-1024-bare | growth-640-bare | -30.481 [-170.735,76.826] | 3 | -30.451 |
| 54 | 0 | off-640-bare | growth-640-bare | 8.312 [-3.591,18.587] | 5 | 6.911 |
| 54 | 12000000 | off-512-bare | off-640-bare | -2.180 [-62.071,68.400] | 3 | 0.979 |
| 54 | 12000000 | off-1024-bare | off-640-bare | -17.900 [-111.176,22.451] | 2 | -14.806 |
| 54 | 12000000 | growth-512-bare | growth-640-bare | -12.957 [-217.550,39.666] | 2 | -0.040 |
| 54 | 12000000 | growth-1024-bare | growth-640-bare | -1.556 [-186.498,14.546] | 3 | 4.473 |
| 54 | 12000000 | off-640-bare | growth-640-bare | 143.980 [4.822,214.982] | 7 | 193.442 |

| E46 profiled words | Iterations | Baseline | Candidate | GPU span saving median ms | Delivery saving median ms | Post-marker return saving median ms | Task saving median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 47 | 0 | off-512-notify | off-640-notify | 28.176 | 0.309 | 0.035 | 29.647 |
| 47 | 0 | off-1024-notify | off-640-notify | -14.785 | -0.047 | -0.006 | -20.284 |
| 47 | 12000000 | off-512-notify | off-640-notify | 34.058 | 0.180 | 0.031 | 39.548 |
| 47 | 12000000 | off-1024-notify | off-640-notify | -17.235 | -0.066 | -0.016 | -31.829 |
| 54 | 0 | off-512-notify | off-640-notify | -16.562 | 0.268 | 0.031 | -15.022 |
| 54 | 0 | off-1024-notify | off-640-notify | -44.017 | -0.057 | -0.019 | -45.126 |
| 54 | 12000000 | off-512-notify | off-640-notify | 24.498 | 0.185 | 0.037 | 22.451 |
| 54 | 12000000 | off-1024-notify | off-640-notify | -18.800 | -0.061 | -0.006 | -18.078 |

缩容是内存／速度取舍，未获得通用加速。640增长持续组相对默认512中位反慢24.934／12.957ms；最差反慢217.550ms，其中工具＋190.983ms、producer墙钟＋150.844ms、自身CPU＋12.507ms、ready代理＋153.688ms、最终prefill＋30.848ms。代理有计量滞后，不能定位竞争者。关闭bare突发最差慢176.227ms，最终prefill多162.131ms且没有设备trace。

新marker最差640对512反慢136.408ms：最终prefill＋107.952ms、GPU并集＋106.174ms、sync与GPU重叠＋105.772ms、通知交付－0.320ms、marker后返回－0.073ms、未解释提交延迟仅＋0.148ms、工具＋24.597ms。因此这次prefill尾部落在设备执行跨度，通知／CPU返回或提交排队没有相应增长。evaluated token数量相同且decode次数更少；跨度可因kernel效率、访存停顿、GPU调度或频率／状态变化增大，尚未逐一识别。同一640任务对1024慢179.725ms，GPU并集多144.977ms；不能倒推成旧86ms的原因。

| E46 worst pair | Words / iterations / block | Extra task ms | Extra tool ms | Extra final prefill ms | Extra GPU span ms | Extra delivery ms | Extra post-marker return ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| off-512-notify → off-640-notify | 54 / 12000000 / 2 | 136.408 | 24.597 | 107.952 | 106.174 | -0.320 | -0.073 |
| off-1024-notify → off-640-notify | 54 / 12000000 / 2 | 179.725 | 26.665 | 149.285 | 144.977 | 0.063 | -0.008 |
| growth-512-bare → growth-640-bare | 54 / 12000000 / 2 | 217.550 | 190.983 | 30.848 | — | — | — |
| off-512-bare → off-640-bare | 54 / 0 / 5 | 176.227 | 11.548 | 162.131 | — | — | — |

验收：E45有47原生sanitizer场景和48实际CLI sanitizer任务；E46有三容量72实际CLI sanitizer任务、640容量14,357-token Native、strict Stream及默认C/HTTP/CLI回归。runtime与核心源码沿用E44/E45，新归档实验编排和仅测试使用的长上下文容量选择。负结果全保留，不声称p95/p99、Windows/CUDA验收或自主能力成绩。

见[旧86ms逐步审计](data/tailwait-old86.csv)、[新最差负对归因](data/tailwait-worst.csv)、[每次模型分配](data/capacity-runs.csv)、[容量最差配对](data/capacity-worst.csv)、[全部任务配对](data/metal-pairs.csv)、[关联wait分解](data/metal-waits.csv)。新增设备附加记录在catalog／integrity中单独计数。

## E47–E49 · 同负载工具、图形状与内存压力隔离

旧217.550ms负对第三个producer main由68.2→217.4ms，流式update由1→2；相关性不能证明额外update造成全部延迟。E47固定640容量和相同最终分块，关闭／仅线程／仅分词／真实growth加关闭和growth marker共六组，47/54词、0/1200万循环，1539记录；要求同命令、canonical transcript与greedy。

| E47 words | Iterations | Baseline | Candidate | Task saving median [min,max] ms | Producer wall saving median ms | Ready proxy saving median ms |
| --- | --- | --- | --- | --- | --- | --- |
| 47 | 0 | off-coalesce-bare | thread-coalesce-bare | -3.831 [-8.817,24.170] | -0.002 | -1.176 |
| 47 | 0 | thread-coalesce-bare | token-coalesce-bare | 4.585 [-8.741,17.060] | 0.051 | 0.129 |
| 47 | 0 | token-coalesce-bare | progress-coalesce-bare | 5.685 [-12.248,10.387] | -0.038 | 0.462 |
| 47 | 0 | off-coalesce-bare | progress-coalesce-bare | 4.012 [-0.963,16.475] | -0.035 | -1.007 |
| 47 | 0 | off-coalesce-notify | progress-coalesce-notify | -1.875 [-11.203,12.721] | 0.032 | 0.450 |
| 47 | 12000000 | off-coalesce-bare | thread-coalesce-bare | 3.447 [-17.014,19.454] | 1.467 | -1.784 |
| 47 | 12000000 | thread-coalesce-bare | token-coalesce-bare | 0.882 [-14.963,8.511] | 0.734 | -0.551 |
| 47 | 12000000 | token-coalesce-bare | progress-coalesce-bare | 127.680 [105.473,136.411] | -1.963 | -0.936 |
| 47 | 12000000 | off-coalesce-bare | progress-coalesce-bare | 124.993 [96.970,148.725] | 3.738 | -3.574 |
| 47 | 12000000 | off-coalesce-notify | progress-coalesce-notify | 119.583 [92.019,131.854] | 0.868 | -2.302 |
| 54 | 0 | off-coalesce-bare | thread-coalesce-bare | 2.171 [-12.289,18.405] | -0.305 | -1.116 |
| 54 | 0 | thread-coalesce-bare | token-coalesce-bare | 0.935 [-17.873,15.016] | 0.258 | 0.909 |
| 54 | 0 | token-coalesce-bare | progress-coalesce-bare | -3.979 [-91.374,2.616] | -0.066 | -0.303 |
| 54 | 0 | off-coalesce-bare | progress-coalesce-bare | -6.876 [-88.034,35.461] | -0.262 | -0.392 |
| 54 | 0 | off-coalesce-notify | progress-coalesce-notify | 19.766 [-13.626,229.054] | 1.290 | 0.932 |
| 54 | 12000000 | off-coalesce-bare | thread-coalesce-bare | -3.227 [-1868.877,38.201] | 1.841 | -10.246 |
| 54 | 12000000 | thread-coalesce-bare | token-coalesce-bare | -9.089 [-110.297,2117.906] | -0.360 | 3.734 |
| 54 | 12000000 | token-coalesce-bare | progress-coalesce-bare | 68.168 [-61.444,165.604] | -34.133 | -19.203 |
| 54 | 12000000 | off-coalesce-bare | progress-coalesce-bare | 129.042 [-392.829,294.072] | -30.109 | -10.271 |
| 54 | 12000000 | off-coalesce-notify | progress-coalesce-notify | 180.020 [61.421,477.201] | 19.888 | 6.514 |

没有工具期间GPU预填充也出现大尾部：54词持续仅线程对关闭最差整任务多1868.877ms、工具多1817.950ms、producer墙钟多1761.856ms、自身CPU少22.205ms、ready代理多1784.891ms。growth最差多392.829ms，工具多522.869ms、最终prefill反少334.860ms。这说明并发推理不是这些工具停顿的必要条件；仍未定位竞争PID或排除所有间接影响。负代理值、全部异常和marker/bare对照保留。

![Matched controls](figures/contention640-controls.png)

E48直接隔离设备跨度敏感性：640容量引擎保留2048-token只读root，逻辑fork prefix768/2048，新增128/224/512/582，split512或coalesce640。每shape同输入，空闲／算术／64MiB缓存行读写线程，1warm＋7eval共384样本＋3状态。逻辑768仍保留2048 root物理cells，不能把跨prefix差当生产上下文缩放曲线。worker创建／join及fresh-KV／canonical oracle均不计prefill时间。

![Device pressure](figures/device-isolation.png)

| Prefix | New tokens | Baseline | Candidate | Extra wall median [min,max] ms | Extra GPU median ms | Extra uncovered submit median ms |
| --- | --- | --- | --- | --- | --- | --- |
| 768 | 128 | idle/split | idle/coalesce | -0.094 [-4.989,10.165] | -0.100 | -0.006 |
| 768 | 128 | idle/split | arithmetic/split | -0.113 [-3.620,22.098] | -0.190 | 0.009 |
| 768 | 128 | idle/coalesce | arithmetic/coalesce | 0.008 [-10.601,1.469] | 0.151 | -0.007 |
| 768 | 128 | arithmetic/split | memory/split | 5.272 [-20.713,6.117] | 5.194 | 0.011 |
| 768 | 128 | arithmetic/coalesce | memory/coalesce | 5.470 [3.661,12.323] | 5.233 | 0.042 |
| 768 | 224 | idle/split | idle/coalesce | -0.527 [-1.079,0.731] | -0.457 | -0.005 |
| 768 | 224 | idle/split | arithmetic/split | -1.392 [-6.217,0.197] | -1.347 | -0.018 |
| 768 | 224 | idle/coalesce | arithmetic/coalesce | -2.215 [-4.957,-1.815] | -2.242 | -0.018 |
| 768 | 224 | arithmetic/split | memory/split | 7.951 [7.250,9.463] | 7.737 | 0.015 |
| 768 | 224 | arithmetic/coalesce | memory/coalesce | 8.880 [5.643,9.987] | 8.365 | 0.034 |
| 768 | 512 | idle/split | idle/coalesce | -1.118 [-5.054,1.609] | -1.236 | 0.003 |
| 768 | 512 | idle/split | arithmetic/split | -1.175 [-5.654,1.101] | -1.217 | 0.007 |
| 768 | 512 | idle/coalesce | arithmetic/coalesce | -2.149 [-5.225,1.893] | -2.021 | 0.010 |
| 768 | 512 | arithmetic/split | memory/split | 12.075 [9.491,23.634] | 11.855 | 0.010 |
| 768 | 512 | arithmetic/coalesce | memory/coalesce | 13.213 [9.744,16.834] | 13.041 | 0.007 |
| 768 | 582 | idle/split | idle/coalesce | -8.759 [-12.648,1.476] | -7.869 | -0.125 |
| 768 | 582 | idle/split | arithmetic/split | 2.051 [-5.310,14.672] | 2.759 | -0.003 |
| 768 | 582 | idle/coalesce | arithmetic/coalesce | -0.405 [-10.917,6.590] | -0.314 | -0.006 |
| 768 | 582 | arithmetic/split | memory/split | 15.393 [3.165,21.544] | 14.494 | 0.105 |
| 768 | 582 | arithmetic/coalesce | memory/coalesce | 10.316 [9.435,17.682] | 10.182 | 0.187 |
| 2048 | 128 | idle/split | idle/coalesce | -0.795 [-3.806,6.314] | -0.909 | 0.003 |
| 2048 | 128 | idle/split | arithmetic/split | -0.634 [-3.429,2.930] | -0.607 | 0.006 |
| 2048 | 128 | idle/coalesce | arithmetic/coalesce | 0.767 [-1.236,1.828] | 0.720 | 0.009 |
| 2048 | 128 | arithmetic/split | memory/split | 5.758 [2.547,10.911] | 5.657 | 0.056 |
| 2048 | 128 | arithmetic/coalesce | memory/coalesce | 5.653 [2.693,8.509] | 5.473 | 0.027 |
| 2048 | 224 | idle/split | idle/coalesce | -1.296 [-4.016,1.805] | -1.178 | -0.018 |
| 2048 | 224 | idle/split | arithmetic/split | -0.341 [-3.085,4.044] | -0.292 | -0.004 |
| 2048 | 224 | idle/coalesce | arithmetic/coalesce | 1.641 [-4.516,8.502] | 1.341 | 0.007 |
| 2048 | 224 | arithmetic/split | memory/split | 5.507 [2.257,11.052] | 5.415 | 0.026 |
| 2048 | 224 | arithmetic/coalesce | memory/coalesce | 7.324 [2.433,15.034] | 7.062 | 0.037 |
| 2048 | 512 | idle/split | idle/coalesce | -1.951 [-5.114,0.214] | -1.887 | -0.015 |
| 2048 | 512 | idle/split | arithmetic/split | -1.477 [-13.854,4.548] | -1.509 | 0.011 |
| 2048 | 512 | idle/coalesce | arithmetic/coalesce | -0.597 [-8.363,13.636] | -0.761 | 0.014 |
| 2048 | 512 | arithmetic/split | memory/split | 11.573 [8.052,22.383] | 12.214 | 0.033 |
| 2048 | 512 | arithmetic/coalesce | memory/coalesce | 10.934 [-2.900,31.833] | 11.044 | 0.180 |
| 2048 | 582 | idle/split | idle/coalesce | -14.238 [-24.153,2.203] | -13.458 | -0.201 |
| 2048 | 582 | idle/split | arithmetic/split | -1.947 [-15.947,23.665] | -1.568 | 0.064 |
| 2048 | 582 | idle/coalesce | arithmetic/coalesce | 2.323 [-7.767,10.115] | 2.273 | -0.023 |
| 2048 | 582 | arithmetic/split | memory/split | 14.776 [-5.482,33.790] | 14.702 | 0.021 |
| 2048 | 582 | arithmetic/coalesce | memory/coalesce | 9.308 [3.391,22.845] | 6.541 | 0.020 |

空闲582-token合并在逻辑prefix768/2048减少GPU跨度7.869/13.458ms，负对保留；128/224/512只是相同单批控制。内存对算术压力使224/582合并增量的GPU跨度中位多约6.5–10.2ms，未解释提交区间一般仅多0.02–0.19ms。算术压力有时反比空闲快，压力也改变调度／功耗状态。可确认内存路径争用能拉长设备执行，但不能解释旧217ms或106ms设备尾部的全部来源。没有直接DRAM带宽、纯kernel／preemption计数。

M5实测dispatch sampling=false、stage=true，仅timestamp/GPUTimestamp；[Apple counter sampling](https://developer.apple.com/documentation/metal/sampling-gpu-data-into-counter-sample-buffers)要求相应采样边界受支持。逐批标签关联cxf decode位置／数量与buffer，一个batch可含多个buffer／kernel。图形状效果、内存敏感性、提交残差和host通知分开测量，不冒充完整硬件利用率诊断。

E49在新49/55词、0/1000万循环评价前冻结发布量子512→1536字节。640容量、10ms growth窗、512 token预算、min128、BPE／最终canonical复核及KV常驻保持；较晚启动可能损失重叠，完整任务／producer／设备负对均保留，默认不切换。

![Larger output quantum](figures/coarse640-validation.png)

| E49 words | Iterations | Baseline | Candidate | Task saving median [min,max] ms | Faster /7 | Tool wall saving median ms | Final prefill saving median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 49 | 0 | off-coalesce-bare | progress-coalesce-bare | -3.047 [-41.983,32.632] | 3 | -0.161 | -0.367 |
| 49 | 0 | progress-coalesce-bare | progress-coarse-bare | -3.567 [-34.783,32.510] | 2 | -1.525 | -0.978 |
| 49 | 0 | off-coalesce-bare | progress-coarse-bare | -2.502 [-43.967,30.967] | 2 | -1.534 | -1.345 |
| 49 | 0 | progress-coalesce-notify | progress-coarse-notify | 2.025 [-34.457,31.250] | 4 | 1.073 | 1.735 |
| 49 | 0 | off-coalesce-notify | progress-coarse-notify | -4.749 [-37.609,47.497] | 2 | 0.606 | -4.581 |
| 49 | 10000000 | off-coalesce-bare | progress-coalesce-bare | 104.276 [92.344,125.506] | 7 | -3.276 | 160.061 |
| 49 | 10000000 | progress-coalesce-bare | progress-coarse-bare | -54.667 [-75.754,-45.683] | 0 | -2.559 | 25.716 |
| 49 | 10000000 | off-coalesce-bare | progress-coarse-bare | 45.908 [26.977,71.985] | 7 | -3.727 | 186.750 |
| 49 | 10000000 | progress-coalesce-notify | progress-coarse-notify | -33.554 [-53.440,-23.421] | 0 | -4.997 | 44.237 |
| 49 | 10000000 | off-coalesce-notify | progress-coarse-notify | 84.509 [81.134,101.791] | 7 | -9.639 | 227.948 |
| 55 | 0 | off-coalesce-bare | progress-coalesce-bare | 6.187 [-4.611,28.209] | 6 | 0.174 | 6.728 |
| 55 | 0 | progress-coalesce-bare | progress-coarse-bare | -5.492 [-47.290,15.938] | 3 | 0.015 | -1.708 |
| 55 | 0 | off-coalesce-bare | progress-coarse-bare | 2.768 [-39.095,44.147] | 4 | 0.189 | -4.664 |
| 55 | 0 | progress-coalesce-notify | progress-coarse-notify | 11.645 [-21.419,35.654] | 5 | 1.262 | 9.334 |
| 55 | 0 | off-coalesce-notify | progress-coarse-notify | 8.714 [-43.288,61.951] | 4 | -0.306 | 2.624 |
| 55 | 10000000 | off-coalesce-bare | progress-coalesce-bare | 67.290 [56.796,154.939] | 7 | 2.469 | 153.298 |
| 55 | 10000000 | progress-coalesce-bare | progress-coarse-bare | -3.009 [-59.735,10.336] | 1 | 1.175 | 63.708 |
| 55 | 10000000 | off-coalesce-bare | progress-coarse-bare | 65.197 [6.830,113.896] | 7 | -2.574 | 218.048 |
| 55 | 10000000 | progress-coalesce-notify | progress-coarse-notify | -41.392 [-54.548,-20.422] | 0 | 0.597 | 37.404 |
| 55 | 10000000 | off-coalesce-notify | progress-coarse-notify | 52.634 [36.727,83.787] | 7 | -1.580 | 206.291 |

更大量子在新验证中失败：bare持续任务对旧growth反慢54.667/3.009ms，只有0/7和1/7更快；突发中位也反慢3.567/5.492ms。带marker持续样本两策略均42批，流式evaluated token由9240→11970、GPU累计2518.927→3274.296ms。每三工具任务逐对中位join多82.889/73.485ms，最终prefill虽少25.716/63.708ms，未能抵消。不同指标中位不能直接相加，以实际配对任务为准。较晚启动和每批更多工作代价超过末尾节省；默认保留旧门槛，1536仅实验选项，不称优化成功。

功能验收：E47为63个SAN场景／48实际CLI任务，E48为96个SAN样本和8个fresh shape，E49为72场景／48 CLI任务及最终640容量14K Native、strict Stream、默认C/HTTP/CLI回归。硬件频率／占用／带宽／preemption完整归因与Windows/CUDA仍未验收，不把新源码标成旧版本性能重跑。

明细见[decode批次](data/metal-batches.csv)、[固定shape样本](data/device-isolation-samples.csv)、[压力／形状配对](data/device-isolation-pairs.csv)、[CLI全部配对](data/metal-pairs.csv)、[wait分解](data/metal-waits.csv)，保留warm、原标签、区间边界和全部负结果。主记录与command／wait／batch附加记录分列。

## L01 · 早期观测（仅文档读数）

早期外部服务并发、上下文预算标记夹具与 memcpy 读数保存在 [L01](../evidence/legacy-observations-20261020.json)。原始 CSV／计时样本缺失，因此不支撑首页优化结论。并发 p50/p95 为历史文档读数，不是重新计算的尾部统计。标记夹具只测检索覆盖与预算，不代表回答准确率。并发快照方案文档只是设计，从未运行。

| Concurrency | OK / requests | Wall s | Reported p50 / p95 s | Reported req/s |
| --- | --- | --- | --- | --- |
| 1 | 2 / 2 | 3.05 | 1.34 / 1.7 | 0.657 |
| 2 | 4 / 4 | 3 | 1.44 / 1.56 | 1.332 |
| 4 | 16 / 16 | 6.98 | 1.43 / 2.39 | 2.292 |
| 8 | 16 / 16 | 4.22 | 1.45 / 1.69 | 3.793 |
| 16 | 32 / 32 | 4.59 | 1.62 / 2.49 | 6.97 |
| 32 | 64 / 64 | 4.85 | 1.88 / 2.72 | 13.191 |

| Budget fixture (12 files, 10136 bytes) | Markers found / 8 | Worst budget bytes | Noise |
| --- | --- | --- | --- |
| ls | 0 / 8 | no finite budget | — |
| read_all | 8 / 8 | 8192 | 7 |
| grep_hits | 8 / 8 | 96 | 0 |

| Copy microbenchmark bytes | Reported approximate ns/op |
| --- | --- |
| 16 | 1.5 |
| 64 | 1.1 |
| 512 | 4.6 |
| 4096 | 35 |

## 复核与发布

从归档证据重新生成／复核报告，不需要模型与网络：

```sh
python3 tools/build_benchmark_report.py --check
python3 tools/build_benchmark_report.py
# Optional: ReportLab + macOS sips for SVG/PNG charts
python3 tools/render_benchmark_figures.py
```

模型重跑与排除项见 [METHODOLOGY.md](METHODOLOGY.md)，发布与隐私见 [PUBLISHING.md](PUBLISHING.md)，哈希见 [catalog.json](data/catalog.json)，正式／被替代运行见 [run-inventory.json](data/run-inventory.json)。后续遵循 [维护流程](MAINTENANCE.md) 和 [变更记录](CHANGELOG.md)。报告生成本身离线，E13–E49 为独立实测；未推送 GitHub。
