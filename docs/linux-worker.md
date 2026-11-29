# Linux 只读 worker 安装指南

Linux worker 提供 `fs.read`。运行推理的控制端保有会话和 KV。Linux 端只需普通用户、Python 3.9 以上、SQLite、支持 TLS 1.2 的 Python SSL 模块和构建用的 C 编译器。worker 监听 IPv4，控制器可使用 DNS 主机名或 IPv4 地址。消息和权限规范见 [D-DIST](design/distributed-control-v1.md#linux-跨机只读-worker)。

## 准备密钥和目录

为这套部署使用专用 CA。为 worker 签发带 `serverAuth` 用途和准确 DNS 或 IP SAN 的服务端证书。为控制器签发带 `clientAuth` 用途的单独客户端证书。各自主机保管自己的私钥，CA 私钥留在签发端。复制 CA 证书和各自签发的证书，私钥文件权限设为 `0600`。服务端 DNS SAN 可以与网络连接地址不同，控制端必须用该 SAN 值作为 `--server-name`。首版要求准确名称。

在控制器计算客户端证书指纹，把这一行复制给 worker 启动者：

```sh
openssl x509 -in controller.pem -outform der | openssl dgst -sha256 -r | cut -d' ' -f1
```

在 Linux 端创建独立的共享目录，先放一个无敏感数据的 `note.txt`。共享目录内容可以经 TLS 交给控制器和本地模型。另建一个权限为 `0700` 的账本目录。源码、执行器、证书、私钥和账本独立放置。运行账号须对共享目录有读取权限，并且应使用专用普通账号。

## 在 Linux 启动 worker

从源码包根目录执行：

```sh
mkdir -p build
cc -std=c11 -O2 -Iinclude -ffunction-sections -fdata-sections -Wl,--gc-sections \
  tests/agent_worker_read.c tests/agent_basic.c tests/agent_policy.c -o build/cxf-worker-read
```

设置 `WORKER_BIND_IP` 为 Linux 机器在测试网络上的 IPv4 地址，`CONTROLLER_SHA256` 为上一步得到的 64 个十六进制字符。首次在同一台 Linux 机器试跑可使用 `127.0.0.1`。跨机时开放控制器能够访问的 TCP 端口。下面的相对路径以源码包目录为基准：

```sh
mkdir -m 700 ./receipts
python3 tools/linux_worker.py serve --listen "$WORKER_BIND_IP" --port 7443 --epoch 1 \
  --root ./shared --ledger-dir ./receipts --executor ./build/cxf-worker-read \
  --ca ./tls/ca.pem --cert ./tls/worker.pem --key ./tls/worker.key \
  --client-sha256 "$CONTROLLER_SHA256"
```

看到 `worker ready` 表示已监听。保持该进程运行。

对动态 IP 部署，把固定 DNS 名指向 worker 当前 IPv4。worker 可监听有稳定地址的专用网络接口。如果要随接口地址变化继续监听，可显式绑定 `0.0.0.0`，并在主机防火墙上只对受信接口和控制器开放该端口。SSH 用于部署和排查，工具读取使用 TCP+mTLS。

## 从控制器调用

在 macOS 或 Linux 控制器使用同一版 `tools/linux_worker.py`。把 `WORKER_HOST` 设为 Linux 节点的固定 DNS 名或当前 IPv4，`WORKER_SAN` 设为证书 SAN。先用固定的一次性操作 ID 做读取探针。

```sh
JOB=$(openssl rand -hex 16)
python3 tools/linux_worker.py call --host "$WORKER_HOST" --server-name "$WORKER_SAN" \
  --port 7443 --epoch 1 --ca ./tls/ca.pem --cert ./tls/controller.pem --key ./tls/controller.key \
  --job "$JOB" --task 1 --op 1 note.txt
```

成功回执以 `#file` 开头，包含版本及正文。沿用同一操作 ID，再加 `--receipt-only` 可查账，参数字符串应与执行时一致。退出码为 `0` 时已确认成功，`1` 为明确拒绝，`2` 为未知或本地配置错误，结合终端提示检查。

再启动本机 bridge 并准备 Agent。在同一个控制器账号下使用同一绝对 socket 路径。Linux 源码包负责工具端，控制器直接在完整 cxf 仓库构建：

```sh
BRIDGE_DIR=$(mktemp -d /tmp/cxfw.XXXXXX)
printf '%s\n' "$BRIDGE_DIR/socket"
python3 tools/linux_worker.py bridge --host "$WORKER_HOST" --server-name "$WORKER_SAN" \
  --port 7443 --epoch 1 --ca ./tls/ca.pem --cert ./tls/controller.pem --key ./tls/controller.key \
  --socket "$BRIDGE_DIR/socket"
```

在另一个终端，把上一步打印的路径赋给 `BRIDGE_SOCKET`，使用已有本地模型配置：

```sh
make build/agentctl
./build/agentctl --config /path/to/agentctl.json --model-scope local \
  --read-worker-socket "$BRIDGE_SOCKET" --repl
```

Native 构建使用同一 socket 参数和既有 `--llama-model`／`--llama-backend` 参数。输入 `/tools` 应只显示 `fs_read`。然后要求 Agent 读取 `note.txt` 并复述，核对 Linux 文件原文。需要验收双机时，使用两台机器各自的终端，记录两端架构、进程和网络地址，以及成功、错误证书、越界路径、worker 停机分别得到的结果。

bridge 默认复用协商成功的 TLS 连接。每条连接最多 64 个串行请求，worker 空闲等待最多 8 秒，最多同时保留 8 条连接，读取执行串行。可用 `--fresh-tls` 对照逐次握手。旧版单帧端点仍可连接。

## 查账和轮换

首次发送前若连接失败，bridge 重新解析和建连。执行帧开始发送后如丢失回执，bridge 在单次操作的 16 秒总期限内只用同一操作 ID 和参数查账。取到确认回执时继续本轮。若返回 `result unknown`，保留作业、任务和操作号，用上述 `--receipt-only` 手动核查。

换 IP 或重启时保留原证书、世代和账本。处理中断的操作保留未知状态。账本含共享内容，应按相同数据权限备份或归档。单账本最多登记 4096 条操作，满额后仍可查询已登记的收据。变更节点身份或读范围时先停止旧部署，保留旧账本，配置新的正整数世代及私有账本目录。

在完整仓库中，可用 `make test-linux-worker` 在普通用户的 Linux 环境运行验收。在 macOS 控制器可追加 `CXF_WORKER_TEST_IMAGE=IMAGE`，镜像提供 Linux、Python、C 编译器及其开发头文件。测试使用临时目录、独立回环端口和临时证书。

在 Linux 完整仓库中构建 `make build/cxf-worker-read` 后，可运行 `python3 tests/test_linux_worker_reconnect.py --bench-out build/linux-worker-tls.json` 复测 p95。目标机验收应让同一 worker 在换地址后继续使用同一账本，核对原操作 ID、执行次数和恢复耗时。

## Tailscale 双机复跑

Mac 和 Linux 使用同一个已授权的私网。两个临时私网节点均运行在同一台 Linux，分别用原始 TCP 把测试端口转给两个回环监听。连接保留 cxf 的双向 TLS。测试解析器只在 Mac 探针进程内换地址，沿用同一证书、世代、读根和账本。Tailscale 入网和网络权限由部署者提供。运行脚本使用现有路径，无需变更安全组或系统 DNS。[Tailscale 原始 TCP 转发](https://tailscale.com/docs/reference/tailscale-cli/serve#use-a-tcp-forwarder)

在 Mac 生成本次作业标识，记下输出并同步给 Linux。

```sh
python3 tools/test_linux_worker_failover.py job
```

在 Linux 设置 `JOB` 为该标识，`RUN_DIR` 为尚未创建的测试目录。用现有批准的两个临时 Tailscale 节点转发私网 7443 至各自的回环后端。两个 socket 对应不同私网 IPv4。请用空闲测试端口，`serve status` 可查看现有转发。后端两端使用前文签发的 mTLS 证书。Linux 只需要 Mac 客户端的**公有证书**来计算指纹。本文示例的服务端 SAN 为 `localhost`，两条 Mac 命令都应代入实际 SAN。

```sh
tailscale --socket "$NODE_A_SOCKET" serve --bg --tcp=7443 tcp://127.0.0.1:17443
tailscale --socket "$NODE_B_SOCKET" serve --bg --tcp=7443 tcp://127.0.0.1:17444
make build/cxf-worker-read
python3 tools/test_linux_worker_failover.py linux --job "$JOB" \
  --workdir "$RUN_DIR" --executor build/cxf-worker-read \
  --ca tls/client-ca.pem --cert tls/worker.pem --key tls/worker.key \
  --client-cert tls/controller.pem
```

另在 Mac 设置同一个 `JOB` 和两个私网 IPv4。等 Linux 显示 `fixture ready` 后运行。默认由第一次正常读取暖起连接，再触发一次落账后丢回执。输出目录需要已存在，输出文件必须是新文件。

```sh
python3 tools/test_linux_worker_failover.py mac --job "$JOB" \
  --old "$NODE_A_IP" --new "$NODE_B_IP" --port 7443 \
  --server-name localhost --ca tls/worker-ca.pem --cert tls/controller.pem \
  --key tls/controller.key --output build/tailnet-run.json
```

Mac 记录收到的回执 SHA-256、帧序列和各阶段计时。在 Linux 写出账本与读取见证，通过已有的授权路径把 `witness.json` 带回 Mac。两端文件包含测试节点地址、作业标识或回执摘要，保存在私有测试目录。`compare` 离线核对两个操作的 ID 和回执，以及故意丢弃的回执。客户端应在故障操作发一次 `CXR1`，换地址后只发 `CXQ1`。Linux 应分别见证两个操作各读一次。

```sh
# Linux
python3 tools/test_linux_worker_failover.py verify --workdir "$RUN_DIR" > witness.json
# Mac
python3 tools/test_linux_worker_failover.py compare \
  --controller build/tailnet-run.json --witness witness.json
```

遇到超时、进程中断或结果不明时，保留输出中的 `job` 和操作号，并用 `receipt` 在仍可达的 worker 上查询。正常读取是 `1`，换址探针是 `2`。查回执仍不明就保留该状态。新对照实验使用新的作业 ID 和目录，并在前一次结果已对账后进行。

```sh
python3 tools/test_linux_worker_failover.py receipt --job "$JOB" --op 2 \
  --address "$NODE_B_IP" --port 7443 --server-name localhost \
  --ca tls/worker-ca.pem --cert tls/controller.pem --key tls/controller.key
```

Linux 加 `--warm` 可先启动备用监听。Mac 加 `--fresh` 可比较每次新连和复用已认证连接。两个选项独立。换另一台 Linux 时，可用两个已经可达的 IPv4 地址，Linux 传 `--old-bind "$NODE_A_IP" --new-bind "$NODE_B_IP" --old-port 7443 --new-port 7443`。单机隔离验收可改用 `127.0.0.2` 和 `127.0.0.3`，控制端也运行在该 Linux，步骤相同。

验收结束时可用 `touch "$RUN_DIR/stop"` 通知已启动备用监听的测试进程清理。测试默认 90 秒后回收子进程。以下命令只关闭本节新建的两条转发。

```sh
tailscale --socket "$NODE_A_SOCKET" serve --bg --tcp=7443 off
tailscale --socket "$NODE_B_SOCKET" serve --bg --tcp=7443 off
```

### 2026-11-24 实测

Mac 到托管 Linux 的直接文件读取和模拟换址查账通过。首次换址从发起读取到找回原回执为 7.334 秒。解析顺序为旧地址、旧地址、旧地址、新地址。发出读取前有两次连接阶段失败，丢回执后再尝试一次。按当时工具的 100／200／400 ms 退避可推得计划等待共 0.700 秒。该轮没有分段时间戳，无法从旧记录分配其余时间。[功能验收](validation/linux-worker-tailnet-20261124.json)

E73 在同一路径重测，保留 12 个正式样本和 4 个热身样本。最接近旧时长的冷备用热身为 7.622 秒。其中 TCP 建连 2.961 秒，mTLS 握手 3.180 秒，发送读取至发现丢回执 0.383 秒，实测退避 0.713 秒，发送查账至收到回执 0.381 秒，模拟解析约 0.6 毫秒。TCP 和 mTLS 合计约 81%。Linux 原生读取在全部样本中为 1.14–1.47 毫秒。两台主机分别用自己的单调时钟计时。[E73 原始样本](evidence/linux-worker-failover-latency-20261124.json)

| 故障读取连接 | 备用监听 | 端到端中位数 | 发现丢回执后中位数 |
| --- | --- | ---: | ---: |
| 逐次新建 | 冷启动 | 4.03 秒 | 2.00 秒 |
| 复用原连接 | 冷启动 | 2.45 秒 | 2.08 秒 |
| 逐次新建 | 提前就绪 | 4.55 秒 | 2.24 秒 |
| 复用原连接 | 提前就绪 | 2.42 秒 | 2.06 秒 |

端到端从第二次读取开始计时。既有连接复用省去这次读取前的重新建连和握手，6 组配对均更快。断线后的新地址仍要重新建立 mTLS。冷备用在 Linux 丢回执后约 110–149 毫秒就绪，提前启动的配对结果有快有慢。每组 3 个正式样本，仅报告中位数。下一轮可单独记录到备用地址的 Tailscale 路径类型和 RTT，并对照备用地址的预建 mTLS 与故障时新建。公网直连和实际 DNS 传播仍待独立验收。[汇总 CSV](benchmarks/data/linux-worker-failover.csv)
