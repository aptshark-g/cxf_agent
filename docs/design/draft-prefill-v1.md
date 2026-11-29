# 局域网草稿预填充 v1

更新于 2026-11-25。本机草稿运行时使用 C `draftctl`，经 [D-CTX](../llama-context-v1.md) 直接链接 llama.cpp。终端也可以通过 TCP+mTLS 长连接向原有实验 worker 提交可编辑的单条用户消息。模型和 KV 始终留在推理端。这个入口独立于 [Stream v1](stream-v1.md) 的完整消息事件和 `agentctl` 的模型适配器。

本机路径消费逐行 JSON，也供现有终端界面用子进程管道调用。C 宿主保存正文、编辑版号和仅尚未交给引擎的 token 后缀，已提交的 token 由 D-CTX 持有。宿主通过 `cxf_llama_append`、`cxf_llama_replace` 提交明确的 token 边界，通过 `cxf_llama_prefill` 和 `cxf_llama_greedy` 推理。C 后端直接删除该序列失效位置以后的 KV 映射。C 草稿宿主从零统一对齐 64 token 批次。语义验收比较同一原生二进制的冷算、全文和补丁路径，核对全部生成 token、失效范围和版本拒绝。E76 保留原 Python 原型的历史性能。

固定版 b10938 的 CPU Flash Attention 在本机草稿的 ASan 验收中报告越界。C 草稿入口创建上下文时禁用 Flash Attention，以便 CPU 与含 CPU 回退的设备路径都使用已复测的常规注意力。原有上下文公共入口保留自己的默认策略。

## 连接与所有权

Mac 保存文本、修订号和提交状态。推理端运行单个 llama.cpp 上下文。跨机 worker 一次服务一条连接。Mac 验证 Windows 的证书链和 SAN，Windows 验证 Mac 的证书链及已登记的 SHA-256 证书指纹。两种 TCP 建连方向使用同一对 TLS 角色。常规模式由 Mac 拨 Windows 的局域网监听。反向模式由 Windows 拨 Mac 的局域网监听，TLS 仍由 Mac 发起并验证 Windows。反向模式服务一次连接，启动时先开 Mac 监听。用专用 CA 和证书，私钥各自保存在对应主机。

推理端在 `begin` 时清空上下文。跨机 worker 在已认证连接关闭后也清空上下文，每条连接可顺序执行多个会话。初始 TLS 握手超时 5 秒，连接空闲读取超时 60 秒。终端空闲时每 15 秒发 `ping`，心跳只确认会话连接仍可通信。推理在 Worker 单线程协议循环内串行处理，请求队列里的心跳会排在正在计算的草稿或生成之后。连接中断后重新开始会话，由操作者决定是否重新提交。

## 消息与状态

逐行 UTF-8 JSON，Worker 认证后先发 `ready`，其中包含协议版本和引擎配置。

| Mac 请求 | Windows 回复与行为 |
| --- | --- |
| `{"op":"begin","prefill":"stable"}` | `begun`，开启一个空会话并选择稳定前缀策略。显式 `"prefill":"whole"` 使用相同分块的整稿预填充。旧客户端省略 `prefill` 时沿用原方式。 |
| `{"op":"ping"}` | `pong`，不调用分词、预填充或生成。 |
| `{"op":"draft","revision":1,"text":"草稿","stable_chars":0}` | `drafted`。稳定前缀策略要求发送编辑边界，按 Unicode 码点计数。旧客户端的整稿策略使用原请求字段。 |
| `{"op":"pause","revision":1,"text":"草稿"}` | `paused`。仅稳定前缀会话接受，补齐该版剩余预填充。 |
| `{"op":"commit","revision":1,"text":"草稿","max_tokens":8}` | 逐个 `token` 事件，最后 `done`。返回最终提示及输出 token ID 的 SHA-256、提交阶段计数和 推理端预填充耗时。 |

草稿版本必须递增。Mac 终端默认请求稳定前缀策略，改动后 120 ms 发草稿，停顿 650 ms 发 `pause`。一段连续编辑内，纯尾部修改以当前末尾为边界；中段修改保留停顿前最早的修改位置。未发送的版本可以合并。停顿和提交可以附同版同文本，或附更新版本的正文。心跳不会延长、触发或替代停顿。

### 带下标的增删改

支持增量更新的 worker 在 `ready.features` 声明 `draft-edits`。本地直接会话使用同一入口。`draft`、`pause` 和 `commit` 可用 `base_revision` 和 `edits` 代替 `text`，其余字段保持原样。基准版本必须是该会话当前已确认版本。每批至多 32 项，按顺序应用，每一项的零基下标和长度以应用该项前正文的 Unicode 码点计数。

| 操作 | 示例 | 含义 |
| --- | --- | --- |
| 插入 `+` | `["+",5,"新字"]` | 在下标 5 前插入。下标等于正文长度时追加。 |
| 删除 `-` | `["-",5,2]` | 从下标 5 删除两个码点。 |
| 替换 `=` | `["=",5,2,"新字"]` | 从下标 5 替换两个码点。 |

例如 `{"op":"draft","base_revision":1,"revision":2,"edits":[["=",5,2,"新字"]],"stable_chars":5}`。插入和替换要求非空内容，删除和替换要求正长度。空列表可确认同一正文，停顿或提交时可使用同一版本。每项应用结果均受正文大小限制。越界、旧基准和无效批次整体拒绝，正文、版本与 KV 都保持在原状态。终端从上次收到回执的正文生成补丁，合并未发出的版本。正文回退仍使用旧 `text` 字段。

操作只在正文层应用。推理端对改后正文重新生成规范 token 序列，再按共同 token 前缀决定复用边界，以覆盖字符追加导致上一个 token 重新分词的情况。中段修改会使首个变化 token 及其因果后缀重算，尾部追加可从仍匹配的 KV 续算。停顿或提交同一正文时复用已分词草稿，提交只附固定助手后缀。E75 的对齐重算规则继续适用。

推理端对全文与编辑边界前的文本分别分词，只把两者的公共 token 前缀视为新的可预填充候选，并在候选末尾继续留出 8 个 token。此前已经计算且在新全文中仍然相同的 KV 可以保留。比较当前缓存与新全文的 token，丢弃真正失效的后缀。停顿补齐目前草稿，回车补齐最终提示后采样。显式选择策略的会话从第 0 个 token 起以 64 个 token 对齐分块，稳定前缀先向下取整到完整块。同一个模型在不同 prefill batch 形状下可能产生舍入差异。需要续算时，如果复用边界落在块内，会先回到该块起点重算。回复用 `replayed` 单列仍相同但被重新计算的 token，`discarded` 只计文本改动真正作废的坐标，`cached_tokens` 是本步结束时已经计算的前缀。草稿使用固定 Qwen3 用户前缀，提交时再附助手起始和关闭思考的固定后缀。普通用户文本作为单独的分词段，特殊标记只在固定模板里解析。所有模式使用相同的固定分段模板。它没有通用模板发现。

单帧 32 KiB，事件文本上限 8 KiB，最终提示上限 2,048 token，默认生成上限 32 token。超限、过期版本、同版本不同文本、提交后继续发草稿均拒绝。错误的业务请求不修改此前的有效草稿。帧错误关闭连接。引擎拒绝后缀删除或报告的 eval 数量异常时服务失败退出。v1 固定支持全注意力 Qwen3 GGUF 与 llama-cpp-python 0.3.21。生成使用 greedy。其他架构、会话迁移、重连恢复及多控制器并发是独立工作。

## 运行与复跑

本机运行时链接与 SDK 一致的 llama.cpp b10938，加载本地 Qwen3 GGUF。以下命令启动原生进程，在标准输入读取逐行 JSON。诊断写 stderr。

```sh
make draftctl LLAMA_RUNTIME=/path/to/llama-b10938
printf '%s\n' '{"op":"begin","prefill":"stable"}' \
  '{"op":"commit","revision":1,"base_revision":0,"edits":[["+",0,"列出两个颜色"]],"max_tokens":8}' |
  build/draftctl --backend /path/to/llama-b10938 --model Qwen3.gguf
```

C NDJSON 入口可通过 `--output-limit N` 显式设定 1–1536 token 的生成上限。运行时按上限预留额外上下文，`commit.max_tokens` 必须在上限以内。此选项只在启动时读取。以较长生成作上游的用法见 [D-DIST 同机基线](distributed-control-v1.md#同机基线)。

现有终端界面用 `python3 tools/draft_prefill.py local --backend /path/to/llama-b10938 --model Qwen3.gguf` 调用相同的 C 二进制。该界面依赖 Python 标准库。原生验收入口为 `make test-native-draft LLAMA_RUNTIME=/path/to/llama-b10938 LLAMA_MODEL=Qwen3.gguf`。原生验收记录模型正确性和 KV token 计数。E76 的历史性能由 `tests/test_draft_prefill.py local-edits` 和 [llama-cpp-python 0.3.21](https://github.com/abetlen/llama-cpp-python/releases/tag/v0.3.21) 测得，原有 E76 口径和数据保持归档。

本机 C 性能对照沿用 E76 的五类编辑和模型。每种编辑各有一组热身和 24 组正式三路对照，三种提交方式轮换顺序。先独立跑 CPU，再独立跑 Metal。回车到首 token 从发送最终提交帧前计到收到第一个生成 token 事件，包含本机管道与协议处理。两种复用组在计时前预填充同一份基稿，原始行保留这一步的工作量。逐条核对最终提示摘要、输出 token、保留、作废、对齐重算和总 eval。分阶段功能验收另记录打字期间稳定块、停顿补齐和从尾部转去改中段造成的作废。

```sh
python3 tests/bench_native_draft.py --backend /path/to/llama-b10938 --model Qwen3.gguf --gpu-layers 0 --output native-cpu.json
python3 tests/bench_native_draft.py --backend /path/to/llama-b10938 --model Qwen3.gguf --gpu-layers 99 --output native-metal.json
```

跨机模式的 Mac 控制器只需要 Python 3.9+ 标准库与终端。示例中 `draft-worker.example.com` 是服务器证书里的 SAN，连接地址另给，无需写系统 DNS。控制器证书 SHA-256 指纹输入 64 个十六进制字符。

Windows 换入自己的 LAN 地址、GGUF 路径及身份文件后运行。

```powershell
python tools/draft_prefill.py serve --listen WINDOWS_LAN_IP --port 17457 --model Qwen3.gguf --ca ca.pem --cert worker.pem --key worker.key --client-sha256 MAC_CERT_SHA256
```

Mac 运行下面命令。终端支持输入、左右光标、退格与删除，回车提交，Esc 退出。

```sh
python3 tools/draft_prefill.py edit --host WINDOWS_LAN_IP --port 17457 --server-name draft-worker.example.com --ca ca.pem --cert controller.pem --key controller.key
```

如果 Windows 不接收该端口的入站连接，Windows 将 `--listen WINDOWS_LAN_IP` 改为 `--dial MAC_LAN_IP`。Mac 先将 `--host WINDOWS_LAN_IP` 改为 `--accept --host MAC_LAN_IP` 后启动，TLS 证书和名称参数相同。实际使用条件是 Mac 已能接受指定端口的局域网连接。

本地协议和证书回归运行 `make test-draft-prefill`，测试使用 OpenSSL 生成临时证书。实际双机性能复跑用下面命令，同时启动 Windows Worker。使用直拨时移除 `--accept` 并将地址替换为 Windows LAN 地址。脚本逐对保存已完成样本。断开后可用 `--first-pair` 和 `--pairs` 另开一批全新编号，记录中断点后再汇总。

```sh
python3 tests/test_draft_prefill.py bench --accept --host MAC_LAN_IP --port 17457 --server-name draft-worker.example.com --ca ca.pem --cert controller.pem --key controller.key --pairs 24 --offset-ms 0 400 800 --output draft-prefill.json
```

## 验收口径

固定同一模型、模板、最终提示 token、greedy 和输入节奏。每个样本先清空上下文，在一条已经握手的连接上交替配对运行。用相同的对齐分块对同一输入轮换冷算、整稿预填充与稳定前缀三组，分别保留热身。沿用 E74 的尾部和中段两种改稿及 0、400、800 ms 节奏。两种草稿组同刻发两版，编辑边界从当时的编辑位置取得。该节奏下 400 ms 的间隔不会触发 650 ms 停顿，停顿补齐另做双机验收。首 token 计时从 Mac 发提交前开始，包含草稿排队、最终预填充、采样以及网络回复。按最近秩计算 p95，并逐对核对最终提示摘要和全部生成 token ID。

作废量按每次替换时删掉的旧 KV token 计数，实际预填充按引擎 eval 后的位置增量计数，包含为对齐而重新计算的有效 token。每组保留完整分段数据。这里的作废量和新增 token 量是计算工作代理指标，不能用来推断相同比例的 GPU 时间、内存容量或电力。
