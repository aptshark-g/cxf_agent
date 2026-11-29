# 工具使用手册

最后更新：2026-11-28。覆盖当前 `agentctl` 的公开工具及相关宿主操作。维护与提醒规则见[维护协议](benchmarks/MAINTENANCE.md)。

本页是使用入口；接口和安全边界仍以[设计登记](design/README.md)中各主题的唯一契约为准。工具定义快照见[实际清单](tools-catalog.json)，可用 `python3 tools/check_tool_manual.py --live` 与当前二进制逐项核对。

本机窗口可先授权写目录和固定测试命令，再分两条指令改文件、跑测试。SSH 模型参与时，启动参数 `--ssh-workspace 窗口名 目录` 将工具回执授权给指定窗口，文件和测试位于控制器。切窗保留各自的工具回执。[使用、去重和重置](tui.md#同一窗口的跨轮工具任务)

使用 `./cxf.sh launch --node-tools 窗口名 配置文件` 将三个工具授给指定 SSH 窗口。目录参数是 `windows`，读取参数是 `windows/实际文件名`，Mac 分析参数是 `mac/实际文件名`。直接输入任务即可。`/receipts [任务或操作ID]` 对账，结果未知时只查原 ID。原窗口可离线查看已提交的分析。显示待汇总时，恢复连接会自动补最终答复。重开窗口可用宿主命令 `/resume-final 分析操作ID`。启用 Windows 汇总账本后，在线和恢复连接后的最终答复均可用 `/receipts 汇总操作ID` 查询。重启同一授权窗口会自动显示 Mac 已确认且记有窗口归属的答复、原汇总 ID。离线再重启，`/history` 里同一 ID 仍只有一条。旧回执可手动按 ID 查。仅 Windows 已落账时，原窗口先显示 `unknown`，连接恢复后自动按原 ID 查回并补记。Windows 明确返回 `unknown` 后，Mac 在账本中记下该部署与原汇总 ID。下次启动只显示手动查账提示，输入 `/receipts 汇总操作ID` 可再查一次。若原 worker 已提交，Mac 保存并显示答复，以后可离线回看。启用单笔租约时，Windows 备用进程等到期后才竞争接管，原窗口按同一 ID 查账。[TUI 入口](tui.md#跨节点工具窗口) · [宿主接管命令](design/distributed-control-v1.md#已派发汇总的控制器接管)

可选的同机 `agentctl-mpi` 首版只公开 `fs.read`。控制 rank 根据工具动作发给独立的只读 rank，回执交回驻留 Native 会话。启动方式见[单机 MPI 契约](design/distributed-control-v1.md#单机-mpi-首版2026-11-24)。

ULFM 验收入口把工具回执缺失的任务标为效果未知并暂停。仍有确认历史的会话可以续跑，故障后进入只推理状态。 [单机 ULFM 验收](design/distributed-control-v1.md#单机-ulfm-验收)。

可选的 `--read-worker-socket PATH` 通过本机 bridge 调用 Linux 只读 worker，工具清单只有 `fs.read`。模型使用本地提供者，远端读根由 Linux worker 启动者授权。 [安装和查账](linux-worker.md)。

## 宿主操作：查文件归属

在 Mac 项目目录运行 `./cxf.sh gc --dry-run`，查看 build 的已分配空间。用 `--json` 展开逐项原因、引用和打开进程。用 `--root DIR` 查单个目录，用 `--registered --json` 查创建者、引用及保留记录。工作区交付默认保留。

宿主运行 `./cxf.sh gc manifest capture` 保存当前归属快照。新进程用 `gc manifest list` 列出清单，`gc manifest show ID --files` 读取逐文件记录，`gc manifest trace PATH` 查一个路径的登记来源与历史回执。这些子命令均通过 `./cxf.sh` 运行。

执行人工核查清单时，用 `gc manifest import 目录 --sha256 核查文件摘要` 保存证据，再用 `gc manifest check ID` 只读复核。收到清理授权后，`gc manifest apply ID` 在 Mac 上逐文件执行并持久记录结果。未决项在 `trace` 中显示原路径和私有暂存位置。[清单格式、恢复条件与回执](design/file-ownership-v1.md#宿主保存和执行已核查清单)

## 宿主操作：交付文件与跨节点回执

`./cxf.sh receipt` 是宿主命令。worker 持有文件和回执库，控制器用自己的证书连接。先准备同一 CA 签发的两套证书、worker 证书上的 DNS 名以及控制器证书的 SHA-256 指纹。下面的 Mac 回环示例在两个终端运行，默认端口为 7446。状态目录须为当前用户私有，worker 的状态目录与交付根放在同一文件系统的不同目录。

```sh
# worker 终端，CLIENT_PIN 为控制器叶证书 DER 的 SHA-256 十六进制值
mkdir -m 700 -p worker-state deliveries
./cxf.sh receipt serve --node worker-a --root deliveries --state worker-state \
  --allow-file result.txt --allow-client-sha256 "$CLIENT_PIN" \
  --ca ca.pem --cert server.pem --key server.key
```

```sh
# 控制器终端，按实际证书名称设置 --server-name
mkdir -m 700 -p controller-state
receipt() {
  ./cxf.sh receipt "$@" --host 127.0.0.1 --server-name worker.example.com \
    --ca ca.pem --cert controller.pem --key controller.key
}
printf '%s\n' '交付内容' | receipt write --state controller-state --task task-123 --op op-1 --path result.txt
receipt trace --op op-1
receipt trace --path result.txt
```

`write` 从标准输入读最多 32 KiB UTF-8，只能新建明确放行的直接子文件。指定小写 ASCII 文件名，以字母或数字开头，其后可含数字、字母、点、下划线和连字符。新任务使用新的操作 ID。同一操作跨进程继续使用原 ID 和控制器状态目录。回执含任务、控制器证书指纹、worker 节点、放行策略版本及摘要；`confirmed` 时另含创建前状态和创建后文件的 SHA-256、大小、设备号与 inode。

查账需要原 worker 账本在线。`trace --path` 使用交付根相对路径，按时间顺序每页最多返回 32 笔，有下一页时传 `--after 返回的游标`。ID 查账或写入返回码 0 表示已确认，1 表示拒绝或请求冲突，2 表示无法确认或本地配置错误。丢应答用 `trace --op`；`unknown` 或 `not_found` 时保留原 ID，等待核查。运行 `make test-operation-receipts` 可用临时证书复跑。[契约与异常边界](design/distributed-control-v1.md#交付文件操作回执)

双机互交时，两端各启动一个接收端，并为反向派发配置独立的控制器证书、操作 ID 和状态目录。Windows 上可将交付目录放在 WSL2 内，Mac 经局域网 SSH 转发连接 WSL2，WSL2 处理已确认的文件后可用自己的证书直连 Mac 接收端写回。[双向文件与回执核对](validation/worker-operation-lan-20261128.json)

## 开始使用

先配置自己的提供者，再启动 REPL；仅当服务确实属于本地模型时声明 `local`：

```sh
make build/agentctl
./build/agentctl --config /path/to/agentctl.json --model-scope local \
  --root /path/to/project --repl
```

输入 `/tools` 查看本次部署实际发给模型的 JSON。工具是按启动参数挂载的，下面是不同配置的并集，不保证每次全部出现。`/tools` 只显示声明，不执行工具或请求模型。

需要编辑、运行固定检查时，由启动者分别启用文件写入和固定测试命令。需要保留编译产物时，再单独授予产物目录的进程写权限。测试命令可能加载可修改的源码、脚本和构建规则，部署时要把这些输入也视为可执行代码。主提供者为云端时，还须明确授权工作区外发。`cloud task` 模式只允许任务文本，工具调用会被拒绝。

### 名称和调用格式

内部 ID 用于运行时、日志及 Native 模板；HTTP 使用表中的对外名。HTTP 返回旧内部名仍兼容。名称映射不授予新权限；详细规则见[名称契约](design/tool-names-v1.md)。

每个工具都只有一个字符串参数 `args`。本页示例是解码后的 `{name, arguments}`，用于展示内容；实际 Chat Completions 的 `function.arguments` 要将 `arguments` 对象再编码成 JSON 字符串。不能把正文中的换行替换成两个普通字符 `\\n`。

单工具参数及其 JSON 编码受当前 1KiB 边界限制，包装／转义会占空间；完整请求上限16KiB。超限失败，不靠截断执行。表中路径均相对于部署根目录；敏感文件、配置、链接、越界路径及已知秘密继续受统一策略约束。

| 内部名 | HTTP 对外名 | 用途 | 启用条件 |
| --- | --- | --- | --- |
| `fs.list` | `fs_list` | 列目录 | `--root DIR` |
| `fs.read` | `fs_read` | 分页读文本及版本 | `--root DIR` 或 `--read-worker-socket PATH` |
| `fs.grep` | `fs_grep` | 根内子串检索 | `--root DIR` |
| `fs.diff` | `fs_diff` | 预览给定正文与文件的差异 | `--diff DIR` 或 `--write DIR` |
| `fs.write_new` | `fs_write_new` | 只新建文件 | `--create DIR` |
| `fs.write_apply` | `fs_write_apply` | 整文件写入／创建 | `--write DIR` |
| `fs.append` | `fs_append` | 向已有文件追加 | `--append DIR` |
| `fs.replace_line` | `fs_replace_line` | 唯一整行替换 | `--write DIR` |
| `fs.edit` | `fs_edit` | 有版本前置条件的唯一块替换 | `--write DIR` |
| `test.run` | `test_run` | 执行部署者固定的检查 | `--test-command COMMAND` |
| `http.post` | `http_post` | POST 到部署者固定对端 | `--net HOST:PORT` |
| `llm.local` | `llm_local` | 调用独立本地文本辅助 | `--local-config FILE` |
| `task.segment` | `task_segment` | 串行步骤和失败后后缀修订 | `--segments`；步骤能力还须另行挂载 |

`--create` 与 `--write` 互斥；`--write` 不额外挂载 `fs.write_new`。相关文件根必须与 `--root` 一致。`--segments` 下，清单保留工具卡以说明参数，但原始非只读调用受 guard 拒绝；可直接诊断的文件工具是 list/read/grep/diff。段内只允许已挂载的文件工具和固定 test.run，不能嵌套段，也不能调用 HTTP／LLM。该模式中看到 HTTP／LLM 工具卡不代表可以绕过段限制执行它们。

## 安全边界

启动者决定挂载、文件根、外发范围和进程权限。HTTP 与 Native 都在派发前按 `/tools` 对应的实际公开清单校验整批调用。任一工具未公开，任务本轮返回范围错误，整批调用都不会执行。HTTP 旧名继续兼容；仅任务模式的工具清单为空；`agent.step` 只供宿主推进模型。合法批次仍受能力、信任及各工具的权限检查。[基础工具契约](basic-agent.md#权限与所有权)及[功能验收](validation/public-tool-dispatch-20261119.json)。

| 范围 | cxf 应用层检查 | 内核隔离 |
| --- | --- | --- |
| `fs.list`、`fs.read`、`fs.grep`、`fs.diff` | 校验部署根、路径、真实文件身份和敏感项。列表及检索过滤受保护项目。 | 工具在 cxf 宿主内执行，由应用层收紧普通 OS 权限。 |
| Linux worker 的 `fs.read` | 双向 TLS、控制器证书指纹、部署世代、私有 SQLite 回执。Linux 执行器复用文件路径与内容检查。 | 专用普通用户及普通 Linux 文件权限；隔离执行命令由独立的 `test.run` 部署负责。 |
| `fs.write_new`、`fs.write_apply`、`fs.append`、`fs.replace_line`、`fs.edit` | 分别校验挂载与目标。`fs.edit` 另校验版本。检查模型参数和回执中的已知秘密。 | 工具在 cxf 宿主内执行。测试进程的写权限另行授权。 |
| `test.run` | 固定命令、空模型参数、最小子环境、输出上限、超时和回执检查。 | macOS 使用 Seatbelt；Linux 使用命名空间、Landlock、seccomp 及 cgroup v2。工作区只读，任务私有临时目录可写，默认禁网。 |
| `http.post` | 启动者绑定回环对端和认证，模型提供受约束的请求路径和正文。独立检查外发范围、请求与响应。 | 由 cxf 宿主建立连接。对端仍须执行自己的路由和凭据权限。 |
| `llm.local` | 独立回环配置和认证。辅助方只收到选定文本，响应作为数据回流。 | 由 cxf 宿主建立连接。辅助服务进程由部署者管理。 |
| `task.segment` | 校验段及每步挂载，检查参数和回执，遇到未知效果停止。 | 各步骤沿用自身权限。段内 `test.run` 使用同一进程隔离。 |
| 主提供者（HTTP 或 Native） | HTTP 的云端及未声明范围默认拒绝外发。Native 在宿主内处理，经同一输入及动作检查。 | Seatbelt 的执行范围是测试子进程，主提供者路径由应用层处理。 |

`--test-isolation off` 显式关闭执行隔离。macOS 隔离模式可由启动者显式授权继承环境、联网或读写目录。子进程直接发出的流量不经过 cxf 的 HTTP 外发检查。macOS 的宿主环境保护只覆盖 cxf 自身，超时回收仍依赖进程组。[macOS 进程隔离契约](design/test-sandbox-v1.md#边界与参考)

工具内容检查只识别已知秘密及常见模式。授权目录里的未登记机密、已放行服务转发的数据，以及子进程经显式联网授权发出的数据，需要由部署者控制。回执被拦截时应核实文件或对端状态，因为副作用可能已经发生。[数据策略契约](design/data-policy-v1.md#外发准入与凭据)

Linux 通过 `--test-cgroup DIR` 指定已委派的 cgroup v2 父目录。启动者须提供 cpu、memory、pids 控制器和清理权限。已验收默认禁网、启动失败零执行，以及命令完成、超时、宿主退出时的后代回收。WSL2、原生 Windows 和 gVisor 仍待验证。[Linux 部署要求](design/test-sandbox-portability.md#linux-轻量后端)及[验收记录](validation/linux-test-sandbox-20261119.json)。

## fs.list

**名称**：内部 `fs.list`；HTTP `fs_list`。

**启用**：`--root DIR`。

**用途**：查看目录的直接子项，按名称排序，不递归。节点工具窗口使用 `{"args":"windows"}`，返回 Windows 授权目录内可选的真实文件名。

**参数**：`args` 是相对目录；根目录使用 `.`。

**调用示例**：
```json
{"name":"fs_list","arguments":{"args":"."}}
```

**返回值**：条目形如 `f main.c`／`d src`，描述符还定义了 `l` 链接类型；当前安全策略会过滤不允许的条目。末尾为 `#list shown=N total=N omitted=N`，必要时带截断标志；最多展示128项，不能把部分清单当成完整目录。

**错误处理**：目录不存在、类型不符或不可访问时检查路径与权限。敏感项、控制字符文件名等可能被过滤／省略；不要用其他路径别名绕过。

## fs.read

**名称**：内部 `fs.read`；HTTP `fs_read`。

**启用**：本地用 `--root DIR`。跨机用 `--read-worker-socket PATH`，读取 Linux 端授权目录。

**用途**：读取普通文本，取得后续编辑所需版本；每页最多4096字节。节点工具窗口使用 `{"args":"windows/report.md"}`；文件名须来自本任务的目录回执。Windows 保存完整快照并返回引用、长度和 SHA-256。

**参数**：`path`，或 `path\n十进制字节偏移`。偏移省略为0；显式偏移必须是完整十进制整数，不能停在 UTF-8 续字节中间。

**调用示例**：
```json
{"name":"fs_read","arguments":{"args":"src/main.c\n0"}}
```

**返回值**：`#file path version=... offset=N bytes=N total=N next=N`，随后是本页正文。`next=-1` 表示读完；否则以该偏移继续。版本来自实际文件元数据，不是内容哈希。

**错误处理**：文件不存在、越界偏移、二进制NUL或读取期间变化均应停止依赖旧内容的编辑。分页版本变化时从头重读；不要把不同版本的页面拼成同一文件。用于 fs.edit 的版本必须来自最新实际回执。

跨机传输中断后，bridge 重连并以原操作编号只读查账。查到确认回执可以继续。仍不明时终止本次任务并保留操作编号，宿主可按需复查。

## fs.grep

**名称**：内部 `fs.grep`；HTTP `fs_grep`。

**启用**：`--root DIR`。

**用途**：在受控根内按字节子串查找文本行。

**参数**：非空搜索字符串；没有路径参数、正则或大小写折叠选项。

**调用示例**：
```json
{"name":"fs_grep","arguments":{"args":"TODO"}}
```

**返回值**：`path:line:content`，无命中时可能为空。默认最多32条命中、遍历深度4；长行仅提供有界前缀。超出命中展示范围时尾部有 `#truncated shown/total`。

**错误处理**：检查根目录、权限和参数是否为空。深度、过滤和截断都限制搜索范围；无结果不能证明所有未遍历／受保护内容都不含该字符串。

## fs.diff

**名称**：内部 `fs.diff`；HTTP `fs_diff`。

**启用**：`--diff DIR` 或 `--write DIR`。

**用途**：比较已有文件与拟议完整正文，不写文件。

**参数**：推荐统一为 `path\ncontent`；空拟议正文可传 `path\n`。第一行之后的字节是正文，不是局部patch。

**调用示例**：
```json
{"name":"fs_diff","arguments":{"args":"note.txt\nhello\n"}}
```

**返回值**：`same`；文件不存在时 `absent <字节> <行>`；不同时 `diff <旧字节> <新字节> +<新行> -<旧行>` 和 `@@` 块。还可能包含 `#eol`、`#coarse`、`#omitted`，表示换行或有界差异信息。

**错误处理**：这是预览，不代表已经应用。遇到省略／粗略结果先分段读取确认；路径、类型、容量和I/O错误不应靠授予写权限来解决。

## fs.write_new

**名称**：内部 `fs.write_new`；HTTP `fs_write_new`。

**启用**：`--create DIR`，不与 `--write` 同用。

**用途**：只创建新文件，已有文件不覆盖。

**参数**：`path\ncontent`，正文原样写入，不自动补末尾换行；创建空文件也必须保留路径后的分隔LF。

**调用示例**：
```json
{"name":"fs_write_new","arguments":{"args":"new.txt\nhello\n"}}
```

**返回值**：`new N` 表示本次创建；`exists N` 表示文件已存在、未写入，N为原大小。

**错误处理**：`exists` 不是创建成功，应读取已有内容再决定后续。格式、路径、权限或I/O失败应核对磁盘状态；不要自动换用覆盖工具。

## fs.write_apply

**名称**：内部 `fs.write_apply`；HTTP `fs_write_apply`。

**启用**：`--write DIR`。

**用途**：让文件等于给定完整正文；不存在时可以创建。

**参数**：`path\ncontent`。这不是追加或补丁；只有路径而没有分隔LF属于格式错误。空正文用 `path\n`。

**调用示例**：
```json
{"name":"fs_write_apply","arguments":{"args":"note.txt\nreplacement\n"}}
```

**返回值**：`wrote N` 表示写入；`same N` 表示内容已相同，没有写盘或改变inode。

**错误处理**：没有 fs.edit 的显式版本前置条件。修改已有文件前先读／预览，遇到并发变化或I/O错误先回读，不把重新覆盖当作冲突恢复。`--segments` 下必须包装进段。

## fs.append

**名称**：内部 `fs.append`；HTTP `fs_append`。

**启用**：`--append DIR`。

**用途**：向已有普通文件末尾追加正文。

**参数**：`path\ncontent`，正文与LF均原样保留；不创建缺失文件。

**调用示例**：
```json
{"name":"fs_append","arguments":{"args":"audit.log\ncompleted\n"}}
```

**返回值**：`wrote B @TOTAL`；尾部已经等于本次正文时为 `same TOTAL`；文件不存在为 `absent`，未创建。

**错误处理**：`absent` 不是追加成功。尾部比较不等于任意操作的全局去重或崩溃恢复；写入报错可能已有部分效果，先核对结果，不盲目重放。段的 `unknown` 必须停止。

## fs.replace_line

**名称**：内部 `fs.replace_line`；HTTP `fs_replace_line`。

**启用**：`--write DIR`。

**用途**：替换唯一精确匹配的完整行，保留原行尾格式。

**参数**：`path\nold_line\nnew_line`。old_line 非空；new_line 可以为空，不能包含额外换行或附加终止LF。目标文件受64KiB边界限制。

**调用示例**：
```json
{"name":"fs_replace_line","arguments":{"args":"config.txt\nmode=old\nmode=new"}}
```

**返回值**：`#edit status=applied/same/not_found/ambiguous matches=N bytes=N`；只有 applied 发生修改。

**错误处理**：not_found／ambiguous 时重新读取并选取唯一行，不扩大匹配或整文件覆盖。没有调用者提供的版本前置条件，需要版本冲突保护时使用 fs.edit。

## fs.edit

**名称**：内部 `fs.edit`；HTTP `fs_edit`。

**启用**：`--write DIR`。

**用途**：在已有普通文本文件中，用最新读取版本替换一个唯一精确字节块；支持多行与空新块删除。

**参数**：第一行path、第二行从 fs.read 原样复制的version，其后是 `<<<<<<< SEARCH`、旧块、`=======`、新块、`>>>>>>> REPLACE`。旧块非空；目标及结果文件最多64KiB。分隔LF不属于块，若块本身含末尾LF，需要在标记前额外保留LF。完整规则见[编辑契约](design/versioned-edit-v1.md)。

**调用示例**：先把占位版本替换为本次实际回执的版本。
```json
{"name":"fs_edit","arguments":{"args":"main.c\n<version from fs_read>\n<<<<<<< SEARCH\nreturn 1;\n=======\nreturn 0;\n>>>>>>> REPLACE"}}
```

**返回值**：`#edit status=applied/same/conflict/not_found/ambiguous reason=stale/busy/changed/none matches=N bytes=N version=...`。matches=2表示至少两处；版本未知可以为 `-`。

**错误处理**：conflict 时重读，再构造新版本编辑；not_found／ambiguous 时重新核对块。applied 后即使新版本为 `-` 也不要重放，先读。建议锁及版本复核不是对任意外部程序的文件系统原子CAS。

## test.run

**名称**：内部 `test.run`；HTTP `test_run`。

**启用**：`--test-command COMMAND`。macOS 以 `--root` 为工作目录，进程读写及联网由启动者单独授权。Linux 还需 `--test-cgroup DIR`，命令在只读副本 `/work` 中运行，产物写入 `$TMPDIR`。Linux 隔离模式只接受最小环境、禁网和内置文件权限。

**用途**：运行启动者预先固定的命令并取得退出事实，不提供任意Shell参数入口。

**参数**：只能是空字符串，模型不能覆盖命令、工作目录或环境策略。

**调用示例**：
```json
{"name":"test_run","arguments":{"args":""}}
```

**返回值**：`#test exit=N signal=N timeout=N io_error=N` 加合并的 stdout/stderr。输出过长有 `#truncated`。默认墙钟超时 30000 ms，可由启动者设置 `--test-timeout-ms`。Linux 每任务限一个 CPU 的带宽、512 MiB 内存、零 swap、64 个线程／进程和 64 MiB 私有临时盘。

**错误处理**：同时检查exit、signal、timeout和io_error；stdout的PASS不能盖过非零退出或超时。命令失败不回滚此前文件副作用。当前默认OS隔离验收平台为macOS，其他平台无后端时失败关闭；详细权限与环境见[进程契约](design/test-sandbox-v1.md)。段模式下必须通过 task.segment 执行。

## http.post

**名称**：内部 `http.post`；HTTP `http_post`。

**启用**：`--net HOST:PORT`，由部署者固定对端及网络／数据范围；段模式不支持执行此工具。

**用途**：向指定对端POST请求体，取得状态与正文。

**参数**：`/path\nbody`。模型只提供路径与正文，不能提供完整URL、host、port、认证或请求头。路径必须以 `/` 开始，不接受空段、点段、空格或控制字符。传输当前仅支持HTTP／回环边界，不是直接HTTPS客户端。

**调用示例**：
```json
{"name":"http_post","arguments":{"args":"/echo\n{\"message\":\"hello\"}"}}
```

**返回值**：第一行 `<status> <bytes>`，可能附 `#truncated`，后面是响应正文。4xx／5xx仍作为真实HTTP状态返回，不等于传输失败。

**错误处理**：先看状态、截断和正文；连接／超时失败可能无法确认远端效果。当前不跟随重定向、不自动重试；不能因缓冲不足或结果丢失盲目重复具有副作用的请求。不得从回环地址推断数据不会被代理转云。

## llm.local

**名称**：内部 `llm.local`；HTTP `llm_local`。

**启用**：`--local-config FILE`，使用独立的回环文本服务配置；段模式不支持执行此工具。

**用途**：把明确选定的文本交给辅助模型，结果只作为数据回到主模型。节点工具窗口使用 `{"args":"mac/report.md"}` 指定本任务已确认的快照。Mac 核对字节、保存副本，用 Native 模型分析并返回 `#local` 分析正文。

**参数**：非空文本，不包含端点、模型选择、凭据或工具权限。受当前1KiB参数边界限制。

**调用示例**：
```json
{"name":"llm_local","arguments":{"args":"概括以下文字：检查已完成，两个边界案例需要复核。"}}
```

**返回值**：`#local bytes=N` 加纯文本；最多4096字节，辅助生成预算256 tokens。辅助不获得工具或执行权限，也不自动读取工作区。

**错误处理**：每个主任务最多两次派发，失败也计次数。空结果、工具调用结果、非正常结束、截断／超限明确失败；不自动回落、重试或切云。辅助结果不保证正确，主模型为云端时，回流仍遵循工作区外发权限。配置与超时见[协同契约](design/hybrid-v1.md)。

## task.segment

**名称**：内部 `task.segment`；HTTP `task_segment`。

**启用**：`--segments`，文件／测试步骤还须分别挂载。它不增加原有权限。

**用途**：串行执行一段步骤，保留已确认成功前缀；失败后停止依赖后缀，再由模型修订未完成部分。

**参数**：`args` 本身是一段UTF-8 JSON字符串，字段为 `revision`、`from`、`steps`。新revision必须等于当前revision加1（首次为1），from等于当前committed数。每次最多8步；最多32个提交位置、16次修订、64条事件，不能依靠扩容重放。步骤可用已挂载工具的内部名或对外名。

**调用示例**：
```json
{"name":"task_segment","arguments":{"args":"{\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"fs_read\",\"args\":\"main.c\"},{\"tool\":\"test_run\",\"args\":\"\"}]}"}}
```

**返回值**：各步 `#step op=... revision=... tool=... state=... rc=... bytes=... shown=...` 与有界正文，最后 `#segment epoch=... revision=... committed=... status=... events=...`。步骤状态包括committed、failed、unknown、notrun；段状态还可能是invalid、denied、conflict、capacity、snapshot等。

**错误处理**：failed 后只提交新修订的未完成后缀；已提交前缀不可重放或换参。回执丢失时先用当前revision/from及空steps查询。unknown 表示效果无法确认，必须停止，不能靠换名称或修订号绕过。查询不保留／重建原结果正文。账本只在当前进程任务内，不承诺崩溃恢复、任意脚本内部续跑或通用DAG；见[串行段契约](design/action-granularity-v1.md)。

## 通用错误处理与当前边界

工具返回 `CXF_OK` 不保证语义任务完成：仍须检查exists／absent、edit状态、测试退出事实或HTTP状态。参数错误先修正格式；权限错误核对启动配置和 `/tools`，不能通过参数提权。I/O或结果交付失败时，先确认实际副作用再决定重试；段内unknown保持停止。

本页描述已经可用的工具。动态发现／按需加载定义、云SSE、持久恢复和任意Shell入口不在当前公开工具清单。独立自预测／流式实验不作为额外默认工具列出。历史阶段和性能结果见[历史入口](history/basic-agent-20261116.md)及[成果报告](benchmarks/README.zh-CN.md)，不据历史样本声称当前版本速度或模型能力。
