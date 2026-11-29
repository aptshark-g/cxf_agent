# 跨平台 test.run 执行隔离设计

2026-11-19。D-EXEC 的跨平台契约。Linux 原生后端已接入，WSL2、原生 Windows 和 gVisor 仍为候选。macOS 延续[Seatbelt 契约](test-sandbox-v1.md)。

WSL2 控制器与推理网关的验收见 [D-DIST](distributed-control-v1.md#供应商-api-key-的持有范围)。本页记录 `test.run` 隔离的独立验收边界。

## 首版范围

启动者固定命令、工作区和工具链。模型只能提交空参数。可信启动器先建立限制，再运行工作区代码。准备或回收失败要返回明确状态，保留已发生的副作用信息，禁止自动重跑。主模型、文件工具和外发策略继续由宿主控制。

首版用一份有容量上限的任务工作区副本。可信宿主按实际文件句柄选择允许的普通文件，排除敏感路径、配置、日志、异常链接和特殊文件。把工作区副本以只读方式提供给命令，将构建和测试产物写入独立临时目录。子进程退出后由宿主验证后代都已回收，再清理临时目录。首版只回传已有 `#test` 收据和有界输出。实时工作区写回、额外可写目录和联网授权需独立设计与验收。候选后端收到尚不支持的授权时应明确拒绝。

最小子环境、标准输入和输出句柄范围、超时及输出上限沿用当前契约。CPU、内存、进程数、临时存储和工作区副本预算在实现前明确默认值、单位与超限行为。能力探测以实际内核、权限和文件系统为准。缺少任何必需保护时，在运行工作区代码前拒绝任务，诊断仅记录能力缺项。

<a id="linux-候选"></a>

## Linux 轻量后端

首版使用独立 user、mount、PID、network、IPC、UTS 命名空间。部署者通过 `--test-cgroup DIR` 提供 cgroup v2 委派父目录，须启用 cpu、memory、pids 控制器并提供创建子组、入组、`cgroup.kill` 和回收权限。宿主运行在同一委派树的独立子组，任务进程在用户代码前进入唯一子组。缺少内核功能或权限时拒绝执行，启动诊断给出失败阶段。Linux 隔离模式只支持 clean 环境、禁网和发行版系统工具链，拒绝显式读写目录、SDK 绑定及联网授权。

每个作业最多复制 64 MiB、8,192 个目录项及 64 层本地工作区，按文件身份检查，跳过敏感内容、链接、挂载边界和特殊文件。沙箱内工作区为只读 `/work`，编译产物进入 64 MiB、8,192 inode 的私有 `$TMPDIR`。系统工具链只读，宿主 `/proc`、`/sys`、用户目录及 IPC 路径无映射。Landlock ABI 3+ 限制文件访问，默认禁网同时由独立网络命名空间和 seccomp socket 规则执行；进入命令前清除额外描述符、特权并设置 `no_new_privs`。
[Linux 命名空间](https://www.man7.org/linux/man-pages/man7/namespaces.7.html)、[Landlock](https://docs.kernel.org/userspace-api/landlock.html)及[seccomp](https://docs.kernel.org/userspace-api/seccomp_filter.html)。

每个子组限制一个 CPU 的持续带宽（100 ms 周期）、512 MiB 内存、零 swap、64 个线程／进程（含隔离启动器）。现有墙钟超时从启动隔离开始计。PID namespace 内的 init 回收子进程；外层监护进程在 PID1 结束、超时或宿主连接断开后调用 `cgroup.kill` 并核验子组回收。收尾无法确认时记录 I/O 错误，双方均不自动重跑。首版验收应覆盖普通退出、命令非零、独立会话后代、超时、宿主被终止和三项核内配额。作业回收仍依赖内核调度及监护进程存活，外部同时终止监护进程需要部署管理器清理。[Linux cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html)

目标部署需允许创建 user namespace，具备 Landlock ABI 3+、`openat2`、`close_range`、seccomp 和 `cgroup.kill`，编译需要含这些接口的 Linux UAPI 头。受信发行版工具链为固定只读目录，包含 Debian 的 `/etc/alternatives` 链接目录。运行 `make test-linux-sandbox CXF_TEST_CGROUP=/path/to/delegation` 前，把调用进程放在委派父目录下的另一控制子组，留空父目录以启用控制器。该验收需要本地回环服务及至少两个可用 CPU，测试只消费合成工作区。

```sh
./build/agentctl --config /path/to/config.json --model-scope local \
  --root /path/to/project --test-cgroup /sys/fs/cgroup/cxf-delegation \
  --test-command 'cc unit.c -o "$TMPDIR/unit" && "$TMPDIR/unit"' --repl
```

Linux 主机、嵌套容器和 WSL2 分别记录内核及 Landlock ABI、命名空间权限、cgroup 委派、架构和挂载环境。WSL2 候选仅使用 Linux 文件系统副本，并独立验证 Windows 盘挂载、Windows 进程互操作、宿主网络和共享句柄。[微软 WSL 配置](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)

多租户或运行来自其他团队的工作区代码时，评估 gVisor 的用户态应用内核作为 Linux 可选后端。使用同一文件、禁网、回收和限额矩阵，再比较冷启动、短命令、增量构建及高频文件访问。单独核对工具链和所需系统调用，后端失败时拒绝执行。MPI rank 和云网关由可信宿主管理，测试进程只能访问自己的输入、工具链和临时目录。[gVisor 架构](https://gvisor.dev/docs/architecture_guide/intro/)、[性能指南](https://gvisor.dev/docs/architecture_guide/performance/)及[分布式控制设计](distributed-control-v1.md)。

## 原生 Windows 候选

- 候选执行身份为低权限 AppContainer，优先验证 LPAC。为每任务身份只授予副本读取、指定工具链和私有产物目录权限。目标组合要验证完整性级别与 ACL 的实际生效。首版不授予网络能力，并确认生效的回环豁免、系统代理、命名管道、COM 和宿主进程访问均符合禁用策略。缺少所需能力时拒绝启动。[微软 AppContainer](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer)
- 启动时限定可继承的标准流句柄。命令线程运行前加入每任务 Job Object，禁止脱离、设资源上限并启用关闭回收。Job 管理成员进程和预算，文件及网络访问由执行令牌、ACL 和系统策略限制。验证嵌套 Job 与由系统服务代理启动的边界。启动、中止、主进程崩溃及回收测试均由外部见证检查是否有残留进程。[微软进程创建](https://learn.microsoft.com/en-us/windows/win32/procthread/creating-processes)及[Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
- 原生 Windows 文件工具和副本准备需要按实际句柄及文件身份验证路径。验收 NTFS junction、其他重解析点、硬链接、替代数据流和不同路径形式。第一阶段只验收本地 NTFS 和受支持的命令／编译器组合。UNC、共享盘、直接使用现有工作区与长期 ACL 更新均单独设计与验收。[微软重解析点](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-points-and-file-operations)

## 目标机验收矩阵

| 边界 | 通过条件 |
| --- | --- |
| 正常功能 | 普通用户执行只读测试、在私有目录编译并运行。核对退出事实、输出字节和工作区原样。记录文件工具写权限与进程写授权的独立结果。 |
| 启动失败关闭 | 模拟缺内核功能、缺权限、无效目录、预算配置和子进程无法纳入生命周期控制。检查命令确实未运行、无产物、无接收记录及无裸执行回退。 |
| 文件、宿主和凭据 | 用合成标记验证工作区外、敏感配置、宿主进程环境、命令行、继承描述符及本平台路径别名均无越权读取或写入。用真实产物和接收端检查，覆盖父目录变化、任务间临时区隔离与异常清理。 |
| 网络和 IPC | 检查 IPv4、IPv6、回环、TCP／UDP、本地 IPC 和可能代发请求的系统服务。接收端零请求，并有独立正对照证明接收器有效。Windows 记录系统网络策略及回环豁免，WSL2 记录互操作与网络模式。 |
| 后代和资源 | 正常退出、超时、取消、启动者异常退出后检查所有后代与任务目录。验证后代独立会话、持续派生、高输出与 CPU／内存／进程数超限，记录相应拒绝或终止事实。 |
| 应用层衔接 | 用本地桩校验未挂载与内部能力拒绝、段内子工具权限、已知秘密回执抑制、未知效果停止、不自动重跑。实际磁盘、进程和接收端是通过依据。 |

每个平台记录系统构建、内核功能、权限与策略、文件系统、实际生效配置、实测源码哈希、正常与拒绝结果。功能门槛和性能计时分开。缺失项、跳过项和异常均按原结果登记。只有目标平台通过本轮对应矩阵后，才更新手册的支持状态。
