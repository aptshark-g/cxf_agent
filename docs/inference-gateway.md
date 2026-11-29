# 持钥推理网关

`tools/inference_gateway.py` 需要 Python 3.9+。网关保管一个供应商 key，控制器各持自己的 mTLS 客户端证书和私钥。每台机器的 `agentctl` 仍访问本机回环 HTTP，由 bridge 经 mTLS 转发到网关。部署时把 bridge 所在主机及本机能访问回环的进程纳入信任边界。[接口与安全边界](design/distributed-control-v1.md#供应商-api-key-的持有范围)

## 本机一键启动

Finder 启动器可选已有 bridge、本机持钥或本机模拟，并与本地模型窗口分别保活。准备窗口时 `GET /health` 检查 bridge 到网关的 mTLS 链路，供应商调用只发生在提交任务后。[窗口使用方法](tui.md#双击启动与后端窗口)

在仓库目录执行。需要 Python 3.9+、OpenSSL 和现有 cxf 构建工具链。

```sh
./cxf.sh gateway --demo
```

启动器自动构建 `agentctl`、签发临时 mTLS 证书、启动本机网关和 bridge，然后进入 REPL。输入任意短文本可看到固定的模拟回复。演示只使用回环，不需要供应商 key，也不访问 DeepSeek。输入 `/quit` 或按 Ctrl+C 会关闭服务并清理临时文件。

在同一台机器持钥并跑真实 Flash 时，向网关提供当前有效且权限为 `0600` 的 key 文件。

```sh
./cxf.sh gateway --key-file /path/to/provider.secret
```

本地启动器用独立配置，只授权外发任务文本。网关进程负责读取供应商 key。接入已经部署的远端网关时，按[控制器接入](#接入控制器)使用该机器的 mTLS 证书。[本机启动验收](validation/inference-gateway-local-20261124.json)

## 流式本地审查

准备包含 `build/draftctl` 的本机构建、已验收的 Qwen3 GGUF 和配套 libllama 后端后，可用模拟上游启动普通 Agent REPL。

```sh
./cxf.sh gateway --demo --review-model "$MODEL" --review-backend "$LLAMA_RUNTIME"
```

默认策略为 `adaptive`，按到达节奏提前计算稳定前缀。加 `--review-policy wait-all` 可对照收齐后计算。连接已部署的网关时，在控制器的 `bridge` 命令上添加同样的模型和后端参数，再给普通 `agentctl` 加 `--sse-review`。供应商 key 留在持钥进程。网关支持已固定的 Flash Chat Completions 协议。

文本轮在 Mac 生成事实一致性审查并作为本轮答复，使用 E78 的固定提示和 32 token 上限。工具轮由云模型选工具，等完整结束标记、所有参数和工具权限通过后，宿主才开始派发。执行中的工具依然受各自的权限和错误处理约束。断流会结束本次请求并丢弃临时 KV。尚未通过校验的回复不进入终端，不自动重发。切到其他已配置的 HTTP runtime 使用其普通 JSON 路径，切回初始 bridge 恢复 SSE 审查。普通 JSON 模式仍是默认值。供应商 SSE 线缆预算为 1 MiB，规范化帧流为 128 KiB，正文上限为 8 KiB。[真实 Flash 按输出长度实测](benchmarks/METHODOLOGY.md#e111)。默认按笔启动；早期实验的时钟校正见 [E112](benchmarks/METHODOLOGY.md#e112)。[协议](design/hybrid-v1.md#常规-agent-经持钥网关流式审查) · [验收与计时](benchmarks/METHODOLOGY.md#e110)

### 保留 Mac 审查模型

在有匹配的 b10938 SDK、运行时和 Qwen3 GGUF 的 Mac 上，首次构建常驻审查器，然后用模拟上游启动。随后启动同一配置只需运行第二条命令。

```sh
make draftctl DRAFTCTL_OUT=build/draftctl-resident LLAMA_RUNTIME="$LLAMA_RUNTIME"
./cxf.sh gateway --demo --review-resident --review-model "$MODEL" --review-backend "$LLAMA_RUNTIME"
```

分开部署时，把 `--review-resident`、模型和后端参数传给 Mac 的 `bridge`，普通 Agent 继续使用 `--sse-review`。可以用 `--review-binary PATH` 指定刚构建的程序。省略常驻开关即按笔启动。bridge 就绪表示模型已加载，退出 bridge 会释放模型。

默认的单槽常驻 bridge 同时审查一笔。槽位占用时第二笔收到 HTTP 503，此时还没向持钥端发请求。每笔从空 KV 开始；上游截断时丢弃当笔草稿。已生成的答复只有完整校验通过后才进入 Agent。无法确认会话已关闭时，bridge 回收引擎；下一笔新请求才可重新加载。[三档离线对照与断流验收](benchmarks/METHODOLOGY.md#e113)

### 两笔同时审查

在 Mac 上构建双槽版本，启动时在常驻开关后加 `--review-slots 2`。两个普通 `agentctl --sse-review` 客户端须连接到**同一个** Mac bridge 的回环地址，才能共用这份模型。启动器打印 bridge 端口；单个 REPL 依然顺序提交。

```sh
make draftctl DRAFTCTL_OUT=build/draftctl-dual LLAMA_RUNTIME="$LLAMA_RUNTIME"
./cxf.sh gateway --demo --review-resident --review-slots 2 --review-model "$MODEL" --review-backend "$LLAMA_RUNTIME"
```

两笔分别持有输入、输出和 KV。模型和 llama context 各加载一份，稳定前缀和最终生成轮流使用引擎。双槽占满时第三笔收到 HTTP 503，上游请求数保持不变。单笔断流后收到明确取消确认即可复用该槽；确认丢失时，bridge 等另一笔结束后回收进程，由下一笔新请求重新加载。吞吐、内存代价与延迟见 [E114 对照](benchmarks/METHODOLOGY.md#e114)。

默认双槽按每笔最多 2048 个提示 token 和 32 个输出 token 预留容量。在内存较小的 Mac 上，可以让两笔按需分配同一个 2080-token 总预算。使用支持共享预算的构建，然后给同一个 bridge 加 `--review-kv-budget shared`。

```sh
make draftctl DRAFTCTL_OUT=build/draftctl-shared LLAMA_RUNTIME="$LLAMA_RUNTIME"
./cxf.sh gateway --demo --review-resident --review-slots 2 --review-kv-budget shared \
  --review-model "$MODEL" --review-backend "$LLAMA_RUNTIME"
```

两笔长请求争用时，先为正在提交的提示和输出预留空间，仅从另一笔已算的 KV 尾部回收缺口。另一笔提交时复用仍匹配的前缀，按其实际长度续算。[双草稿实测](benchmarks/METHODOLOGY.md#e116) 每笔的提示上限、输出上限和独立取消语义相同。按每槽峰值配置容量可显式选 `per-slot`。[内存分项与对照](benchmarks/METHODOLOGY.md#e115)

## 部署网关

给网关签发带 `serverAuth` 和准确 SAN 的证书。给每台控制器签发带 `clientAuth` 的独立证书。分别保存私钥。在网关端提供受信客户端 CA 及每台已授权客户端的公有证书指纹。

```sh
MAC_PIN=$(openssl x509 -in mac.pem -outform der | openssl dgst -sha256 -r | cut -d' ' -f1)
LINUX_PIN=$(openssl x509 -in linux.pem -outform der | openssl dgst -sha256 -r | cut -d' ' -f1)
python3 tools/inference_gateway.py serve --port 17445 \
  --ca client-ca.pem --cert gateway.pem --key gateway.key \
  --allow-client-sha256 "$MAC_PIN" --allow-client-sha256 "$LINUX_PIN" \
  --max-tokens 512 --key-file provider.secret
```

实模式需在持钥进程的环境变量 `CXF_PROVIDER_HOST` 或项目私有文件 `.cxf-launcher/provider-host` 中填写官方 API 主机名（仅主机名）。启动时核对允许的主机摘要，测试和模拟模式可离线运行。

`provider.secret` 由部署者在网关机用秘密管理器提供，属网关账号且权限为 `0600`。也可用 `--key-stdin` 由管道供给。网关固定通过 HTTPS 调用 DeepSeek 官方 Chat Completions 的 `deepseek-flash`，禁用思考，默认使用非流式响应，可显式启用本地流式审查。轮换 key 或撤销证书时更新配置后重启进程。未获授权的连接在请求转发前关闭。[DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)

### 同一局域网

控制器能直达网关的局域网 IPv4 时，可直接走 TCP+mTLS。网关默认绑定回环，局域网部署在上面的 `serve` 命令中增加 `--listen "$LAN_GATEWAY_IP"`，选用已有策略允许的端口。控制器使用 `--gateway "$LAN_GATEWAY_IP" --gateway-port 17445`，省略 `--socks5-port`。服务端证书 SAN 仍用 `--server-name` 单独校验。

已用 Mac 作为网关、Windows WSL2 作为控制器验收。Mac 观察到三次连接都来自 Windows 的局域网地址。同 CA 未授权证书及错误网关 SAN 均被拒绝，模拟上游只收到一条授权请求。[局域网验收](validation/mac-windows-lan-mtls-20261124.json)

已有 Windows 本地模型时，也可将 llama-server 绑定到 Windows 回环，经已授权的局域网 SSH 转发交给 Mac 的 `agentctl`，并声明 `--model-scope local`。Mac 对 Windows 的 Nemotron 4B 实际短文本调用已通过。这条路径使用 SSH，和本节的 mTLS 模拟上游分别验收。[真实模型验收](validation/mac-windows-llama-20261124.json)

### 需要跨地点时

在已有授权的 Tailnet 测试节点，把 7445 原始 TCP 转发到网关回环端口，保留端到端 mTLS。先用 `tailscale serve status` 查看并选择空闲端口。如果单独运行用户态 `tailscaled`，对以下命令加 `--socket` 指定该节点的控制 socket。测试结束关闭新增转发。[Tailscale 原始 TCP 转发](https://tailscale.com/docs/reference/tailscale-cli/serve#use-a-tcp-forwarder)

```sh
tailscale serve --bg --tcp=7445 tcp://127.0.0.1:17445
# 测试结束清理这一条转发
tailscale serve --bg --tcp=7445 off
```

## 接入控制器

每台控制器用自己的 `controller.pem` 和 `controller.key`，以网关证书 SAN 取代示例的 `gateway.test`。`GATEWAY_IP` 是部署给出的私网 IPv4。控制器与网关在同一台 Linux 时，也可用 `127.0.0.1` 和 `--gateway-port 17445`，仍执行 mTLS 校验。

```sh
python3 tools/inference_gateway.py bridge --port 17446 \
  --gateway "$GATEWAY_IP" --gateway-port 7445 --server-name gateway.test \
  --ca gateway-ca.pem --cert controller.pem --key controller.key
```

使用不含 `api.key` 的配置文件，并确保该进程环境未设置 `CXF_LLM_KEY`。如果限定为合成文本任务，使用 `--model-scope cloud --cloud-egress task`。默认的 `deny` 会在发出请求前拒绝云外发。需要发送工作区数据时，依照既有 D-DATA 授权决定范围。

```sh
printf '{}\n' > cxf-gateway-test.json
CXF_LLM_URL=http://127.0.0.1:17446/v1/chat/completions \
CXF_LLM_MODEL=deepseek-flash CXF_LLM_TIMEOUT_MS=45000 \
  ./build/agentctl --config cxf-gateway-test.json --model-scope cloud --cloud-egress task
```

## Windows 的 WSL2 控制器

通过 Windows OpenSSH 部署时，用 `wsl.exe --list --verbose` 确认目标发行版为版本 2。把源码解到发行版的 Linux 家目录，使用普通用户和 Linux 构建工具链。PowerShell 可以直接启动本机演示。`$Distro` 和 `$Repo` 分别填发行版名称与 WSL 文件系统内的源码目录。需要指定普通用户时，加 `--user`。[微软 WSL 命令](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)

```powershell
wsl.exe --distribution $Distro --cd $Repo --exec ./cxf.sh gateway --demo
```

接 Linux 网关时，WSL2 使用自己的客户端证书和私钥。Windows 只需 mTLS 凭据。如果 WSL2 已能直接路由到 Tailnet IPv4，使用前节的 bridge 命令。Windows 宿主未连接 Tailnet 时，可在 WSL2 用临时用户态 Tailscale。示例使用已安装的官方 `tailscale` 和 `tailscaled`，通过现有 Tailnet 的授权页加入。DNS 接管和子网路由均关闭。[Tailscale 的 WSL2 安装说明](https://tailscale.com/docs/install/windows/wsl2)

```sh
TS_STATE=$(mktemp -d)
tailscaled --tun=userspace-networking --socks5-server=127.0.0.1:10571 \
  --statedir="$TS_STATE" --state=mem: --socket="$TS_STATE/control.sock" --port=0 &
TS_PID=$!
# 等待 control.sock 就绪后，由 Tailnet 管理者确认入网
tailscale --socket="$TS_STATE/control.sock" up \
  --accept-dns=false --accept-routes=false --shields-up=true
```

保持启动用户态 Tailscale 的 WSL 终端或 SSH 会话在线。此次 Windows 10 验收机关闭启动会话时，后台 daemon 也随之退出。在同一 WSL2 中启动 bridge，给它 Linux 网关的 Tailnet IPv4、网关证书的准确 SAN、网关 CA，以及该发行版的客户端证书和私钥。`--socks5-port` 只连接回环代理，端到端 mTLS 仍由 bridge 与 Linux 网关完成。

需要重启后复用节点身份时，把 `TS_STATE` 设为 WSL2 家目录下权限为 `0700` 的专用目录，并将 `--state=mem:` 改为 `--state="$TS_STATE/tailscaled.state"`。状态留在发行版自己的文件系统。每次启动核对 DNS 接管和子网路由接收仍关闭。Windows SSH 只用于部署和观察进程，直连验收前停止旧的 SSH 端口转发。

```sh
python3 tools/inference_gateway.py bridge --port 17446 \
  --gateway "$GATEWAY_IP" --gateway-port 7445 --server-name gateway.test \
  --ca gateway-ca.pem --cert controller.pem --key controller.key --socks5-port 10571
```

按前节的 `agentctl` 命令启动控制器，保留 `--model-scope cloud --cloud-egress task`。Linux 验收网关先接模拟上游，核对授权请求得到响应，并确认未授权证书没有增加上游计数。结束后停止 bridge 和本次启动的 `tailscaled`，并关闭本次新增的私网转发。Windows 原生、WSL2 `test.run` 隔离和 GPU 推理分别验收。

对独立模拟网关可用下面的脚本复验。先运行 `make build/agentctl`。准备同一受信客户端 CA 签发的第二张证书，网关仅允许第一张证书的指纹。`--expect` 填入模拟服务的固定回复。该脚本先运行一次实际 `agentctl`，再验证未授权证书和错误 SAN 被拒绝。局域网复验使用网关 LAN 地址及监听端口，省略 `--socks5-port`。最后在网关侧确认模拟上游只收到一条调用。

```sh
python3 tests/test_inference_gateway.py --remote "$GATEWAY_IP" --socks5-port 10571 \
  --server-name gateway.test --ca gateway-ca.pem --cert controller.pem --key controller.key \
  --unapproved-cert unapproved.pem --unapproved-key unapproved.key --expect 'gateway mock ok'
```

Windows 10 上已验收一键演示。WSL2 随后独立加入 Tailnet，重启后保持同一身份。旧的 Windows SSH 转发关闭后，WSL2 仍可用自己的 Tailnet 连接完成到 Linux 的 mTLS 请求。同 CA 未授权证书和错误网关 SAN 均被拒绝，Linux 模拟上游只收到一条授权请求。首轮的 Mac 中继记录另行保留。[直连验收](validation/wsl2-tailnet-direct-20261124.json)及[首轮验收](validation/wsl2-inference-gateway-20261124.json)

## 验收和排查

运行 `make test-inference-gateway`。它用双身份实际运行 `agentctl`，检查上游只收到网关注入的占位凭据，验证同 CA 未授权、无证书、错误网关 SAN、默认禁止外发、请求上限、凭据回显及上游错误。实际部署验收先把网关设为 `--mock-upstream-port` 接本机假服务，从 Mac 和 Linux 各发一个请求并确认未授权连接未增加模拟上游计数。通过后停止模拟服务，切换至真网关，使用合成短文本。[验收记录](validation/inference-gateway-20261124.json)

`502` 表示网关或上游不可用、拒绝或回执不合规，可从网关端检查证书、允许指纹及供应商状态。`429` 表示上游限流。单个请求最多 256 KiB，响应最多 128 KiB，网关和 bridge 各最多 8 个并发连接。达到连接上限时关闭新连接。HTTP 有限空闲超时，网关不重试已发出的请求。网关与本机 bridge 不保存请求或响应正文。
