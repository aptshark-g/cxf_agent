# Measurement and reproduction

<a id="e126"></a>
## E126 · Windows 推理节点驻留同模型 KV

Mac M5 Metal 导出 Qwen3-0.6B-Q8_0 的 80、320 token 前缀，Windows RTX 3080 Laptop CUDA 使用相同 b10938、2048 token 槽、F16 K/V、关闭 Flash Attention。每档三个策略共用同一常驻目标模型，每次策略切换前清槽。三组分别为一次导入并保留、每笔清槽重新传输导入、每笔清槽在 Windows 计算完整输入。首笔驻留发生实际传输，后续不同后缀共享同一槽中仍有效的规范前缀。

每档每个策略先以两个后缀预热，再跑三轮，每轮 11 个独立后缀，策略顺序循环移位。每笔最多贪心生成 8 个 token。正式数据为每档每组 33 笔，第二笔起的配对比较每格 30 笔；两次 p95 分别取本组首 token 与最终 SSE 回执延迟的最近秩。计时在 Windows 接受后缀时开始，含重新分词、按需 mTLS 收取及校验、导入、生成；启动、源端预填充与导出、基线之间清槽在计时外。模型能力和并发吞吐不在本实验范围。

使用每轮同一后缀的 Windows 空槽输出作为冷算参照，同时单独比较驻留与重传的完整 ID。发布端独立记录每次实际发送，接收端核对传输字节、restore 返回和实际缓存数量。复跑时，Mac 对每档使用原交接命令 `publish --transfers 39`（含预热），Windows 运行 `tests/bench_resident_prefix.py --length 80|320`，其余模型、证书、地址、端口参数见 `--help`。分歧可用 `tests/diagnose_resident_prefix.py` 在 Windows 追加本机分段预填、同一本机状态的保存恢复，以及整段冷算。翻译题在两档本机分段时都重现了分歧；320-token 档另两题在本机分段和本机保存恢复时都与整段冷算一致，使用 Mac 来源前缀时才出现分歧。结果见[原始逐笔证据](../evidence/resident-prefix-20261130.json)、[含首次与后续的分组](data/resident-prefix.csv)和[展示图](figures/resident-prefix.png)。

<a id="e103"></a>
## E103 · 匿名会话续接与开放预测

十题均为合成数据。八个不同场景加一对同文异源反事实；按隐藏来源计五次续接、五次新开。每题给三句打散归属的历史原话、一条新消息和四条可公开的现场线索。两组都能看到相同的历史和新消息，任何请求都没有用户标识、会话 ID、时间戳、会话分组和标准答案。说话人引用原话或用空串报新开，自由写两条下一事件预测；测试只规定回复格式和数量。原始叙述中的时序词和任务内容仍可使用。每题另有一段后续记录及三个验收事实，连同题面在首个请求前做 SHA-256 承诺。

每组有两名 DeepSeek Flash 分析员，一人先查延续、一人先查目标变化。两组的角色、模型、温度 0、关闭 thinking 和 JSON 模式相同。首轮全共享组各看四条现场线索，遮蔽组各看互补的两条。双方初答均收到并落盘后，次轮同时看到全部可公开线索、自己的初答和同伴初答。修订后彻底封存所有题的 80 份回答，验算请求体并按哈希查账，随后才单独揭盲评分。每题每组四次请求，各限 256 输出 token，并核对输入没有超过每次 1536 的预算。切换出场顺序降低固定次序的影响，预算是上限，实际用量单列。云端仅测试文本交互。

归属按预定代表的最终引用逐字判定。列举引用未出现于历史、续接错到另一段、误并新会话、误拆旧会话。最终五个旧会话，两组分别命中 5/5、4/5；五个新会话分别命中 2/5、1/5。全共享组的另外三个新会话包含两次误并、一次错引新消息本身；遮蔽组的四个新会话均误并。排除同文异源的两题后，分别为 6/8 和 5/8。首轮线索分配和代表均按题号奇偶轮换，导致遮蔽组的代表总收到第 1、3 条现场线索；以另一人作最终代表的事后敏感性对照仍为 7/10 和 5/10。该顺序可能影响结果，未用真实流量估算发生率。

预测以每题两人提出的事实并集评分，每组每阶段 40 条预测。主评分由 Codex 在看到组别映射之前完成。每题按内容哈希打乱去重预测，交给评分者的只有盲底、事实和预测原文。相同事实无论措辞和人数只计一次。空泛、只重复背景、明确被后续记录反驳、记录不足分别标记；未预先登记但记录直接支持的其他观察另记。主评分的全部编码和边界说明已归档，可由同一盲表重新计算。两次预测迭代各自计算命中；首轮某组独有的事实再与另一组两轮的并集比较。收束结果不追溯为首轮命中。单独的 Flash 复评共 10 次调用，费用与两个求解组分账。复评中一题标签数量不符，另有 36 条留空；67 条得到双方可比较的编码，其中 38 条对预登记事实集合完全一致。未补问、未按复评改写主分。

```sh
python3 -B tests/test_affinity_loop.py
python3 -B tests/bench_affinity_loop.py --out build/affinity-new
python3 -B tests/archive_affinity_loop.py build/affinity-new build/affinity-blind-sheet.json
python3 -B tests/grade_affinity_loop.py build/affinity-new build/affinity-second-review
```

两个未预登记的观察另列：遮蔽组在走廊题首轮写出试铺后测了回声，主盲评计为探索性命中；没有预测回声变弱的方向。全共享组在水泵题修订时预见湿纸套处检出渗漏。两项都未用作 30 个预登记事实的分子，第二评分者只核查预登记事实。

盲表文件用于独立评分，保存 sheet_sha256 与每题按盲表顺序排列的 labels。1 至 3 表示预登记事实，4 为另行说明的探索性命中，? 为未确认，! 为冲突，= 为背景或归属。复核时给归档器追加 `--grades <评分.json> --judge <复评目录>`，输出到新文件。Flash 的逐条复评计数不与求解组相加。[逐题结果](data/affinity-loop.csv) · [题面、预测、盲底和评分](../evidence/affinity-loop-20261127.json)

<a id="e102"></a>
## E102 · 云端多 Agent 共享与遮蔽证据

八道合成题包含四个仓位积分账本和四个候选故障诊断表。完整信息分别按有符号积分之和、与预测相符的观测权重之和取唯一最优解。独立评分器复算每题完整及两侧局部答案。每题有一条共同观测、每侧四条私有观测，诊断候选的预测表公开。预先按局部最优与全局最优是否相同分层；这影响首轮正确率，个别模型也会偶然猜对。八道题用固定随机种子生成，首个请求前冻结 SHA-256。原始请求只包含合成线索、任务规则、角色和相应轮次的答复。

单人用全量证据做两轮，每轮上限 256 token。双人每轮并行各请求一次，每次上限 128。全共享组从第一轮起见全量证据，遮蔽组的请求体只包含共同及己方观测。双人组第二轮同时看到全量原始资料、自己的初判和对方的初判。第三组的同一对初判也用于仅揭开证据的控制组，次轮省去对方意见。这是同步轮次内的分享，采用同一模型、独立消息历史，无工具调用。模型使用 DeepSeek 官方 HTTPS、Flash 别名、关闭 thinking、温度 0、JSON 模式。以接口返回的别名记录身份。

逐题轮换最终代表并在看结果前确定，严格分要求生成以 stop 结束、合法 JSON 含有效选项和非空简短依据、选项等于程序答案。首轮均错后修正的分母仅含两个初判均有效且均错的题，首轮有人答对后定稿失败包含输出截断。另在发现截断后做只读诊断：开头已完整出现的选项另计，保留严格主成绩。未独立判定依据文本的质量。记录两轮墙钟之和，含网络等待。附加控制复用首轮的时间与用量，物理总调用和总账单 token 只计一次。所有请求在一台控制器发出，服务端缓存和同时段负载未固定。八次的最近秩 p95 为最大值。云端没有提供物理 KV 或实际重算 token 计数。

```sh
python3 -B tests/test_shared_evidence.py
python3 -B tests/bench_shared_evidence.py --out build/cloud-evidence-new
python3 -B tests/archive_shared_evidence.py build/cloud-evidence-new build/cloud-evidence-new/summary.json --date YYYY-MM-DD
```

仓位第 1 题提供了一个可核对的反例。两名 Agent 在不同证据视图下分别选 K、T。完整账本的四列和依次为 17、8、26、12，正确选项是 R。共享初判时双方最终均选 R。仅揭开原始资料时，代表的简短依据也正确写出 R 最高，结构化 answer 却仍为 K。这一题的严格得分变化体现了结论字段和依据的一致性；无法据此断定同伴提供了新的解题机制。

实时脚本使用环境变量 DEEPSEEK_API_KEY 或隐藏输入，需新的输出目录。每题留存私有请求回执。归档中的 runner 哈希标识实测源码，实测后增加启动时自动保存源码哈希的步骤。复跑只发送脚本生成的合成材料。归档只收题面、选择、停止原因、请求及响应摘要和计数。[逐题对照](data/shared-evidence.csv) · [冻结题目和实测证据](../evidence/shared-evidence-20261127.json)

<a id="e101"></a>
## E101 · Bonsai 长会话切换

同一台 Windows、同一份 Bonsai 27B 权重和 NInfer。固定 16K 上下文和设备 KV 容量、两个设备检查点、host KV 为零、单推理通道和服务原有的 `--max-shared-prefixes 0`。本实验测量该线上配置下的检查点收益。四个会话有相同的 116 行系统资料，每个另有 68 行私有材料。首轮依次建立 A/B/C/D，之后以 `ABABCDCDACBDABABCDCD` 顺序切回，把上一轮真实回复和本轮新问题追加到该会话历史。逐次校验单字母答案。每次启动有 4 次首访、20 次切回，顺序为 0/4/8/8/4/0 槽，每次退出模型后再运行下一档。

Windows 本机用回环 HTTP 发送请求。首 token 从提交请求前计至收到 SSE 中第一段非空正文，跳过角色、用量和结束事件。每次将 SSE 末尾的 prompt/cache 用量与 `/v1/load` 的 computed/reused 增量分别对账。切换和内存采样结束后按 A、B、C、D 连续重放各自的完整对话。每个配对核对请求体 SHA-256、输入 token 数和回复。额外重算取切回实际预填充减去相同请求在连续续聊时的预填充，保留有符号差值。连续参照包含新问题、模板末尾和必要的重编码。首访和连续参照都单列，延迟表仅汇总切回。

每档 p95 取 40 个切回样本升序的第 38 项。证据保留每次启动的独立 p95。选择规则先保留 p95 不超过最快档 110% 的候选，再保留平均额外重算不超过候选最佳值加 `max(16 token, 1% × 最佳值)` 的候选，取槽数最低者。内存记录就绪和 20 次切换后的工作集、共享及专用 GPU 字节数，以及截至切换结束、含加载的系统工作集高水位。共享 GPU 与工作集可能指向相同物理页。TTFT 未计入 Mac、SSH 或 TUI 绘制，每档两个独立进程的样本量也限制了尾延迟外推。

```sh
python3 -B tests/bench_bonsai_switch.py --profiles .cxf-launcher/windows.json --install '<Windows NInfer 目录>' --out build/bonsai-switch-new
python3 -B tests/archive_bonsai_switch.py build/bonsai-switch-new
python3 -B tests/test_bonsai_switch.py
```

Windows 端需能运行 Python、psutil、PowerShell、nvidia-smi 和已有的 NInfer。脚本使用 win-27b 已保存的 SSH 配置，发现端口或模型已被占用会停止；每一档只回收自己启动的进程。原始采样写入新的输出目录。选定参数后，可在 Windows 上运行 `python tests/verify_bonsai_switch_default.py --install <目录> --slots <选定槽数>`，验证平时使用的启动脚本、一道真实问答和卸载。[逐请求对照](data/bonsai-switch-returns.csv) · [分次启动与采样](../evidence/bonsai-switch-20261126.json)

<a id="e100"></a>
## E100 · Bonsai 主机检查点槽位

使用 E98 的同一个模型、引擎、提示、工具和窗口顺序。按 8、4、0、0、4、8 个槽位启动六个独立进程。每次只显式改变 `--host-state-slots`，固定 `--host-kv-mib 0`，并从运行中的命令行和 `context cache` 日志核验。记录引擎锁页分配日志、进程全程工作集高水位、就绪及测试后的 WDDM 进程计数。每次核对写入、切窗、测试回执及卸载。两次样本只用来复核该设置在这个短任务中的差值。

```sh
python3 -B tests/bench_bonsai_host_kv.py --host-state-sweep --profiles .cxf-launcher/windows.json --install '<Windows NInfer 目录>' --out build/bonsai-state-run
python3 -B tests/test_bonsai_window_lan.py --split-gpu --host-kv-mib 0 --host-state-slots 0 --inspect-weights --profiles .cxf-launcher/windows.json --install '<Windows NInfer 目录>' --out build/bonsai-state-inspect
python3 -B tests/test_bonsai_host_states.py
```

第二条命令独立运行同一夹具。收到最后一条真实回执并取完计数后，观察器取这次自有子进程的工作集快照，按 Windows 页类型汇总。对可读的常规私有页和映射页做查找，跨相邻读取块保留重叠区。按模型容器的张量索引取样，排除分词器等资源，从每个合格张量选一个可区分的 256 字节片段，匹配后逐字节验证。图和均值采用前六次独立启动，额外核查只用于判断残余内存的组成。比对不能识别变换后的字节、其他偏移、非驻留页或 GPU 中的具体字节。[Windows 工作集接口](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-queryworkingset) · [结果与逐次计数](../evidence/bonsai-host-states-20261126.json)

<a id="e99"></a>
## E99 · Bonsai 的 host KV 预算

沿用下节 E98 的局域网、模型、引擎配置、中文提示与夹具。六个独立进程的 host KV 预算依次为 0、512、1024、1024、512、0 MiB。每次用新临时设备配置和夹具，执行“改成 BLUE”、切窗询问 ORANGE、切回后“给刚才改的文件跑测试”，核对一次写入、一次测试、配对回执及引擎退出。两轮前后的实际参数和分配量从进程命令行、引擎启动日志核对。

```sh
python3 -B tests/bench_bonsai_host_kv.py --profiles .cxf-launcher/windows.json --install '<Windows NInfer 目录>' --out build/bonsai-budget-run
python3 -B tests/test_bonsai_host_kv.py
```

连接中断后，先核对留存的工具回执与远端进程。原命令加 `--resume` 会重新核验已完成的目录，从首个缺失的目录继续；遇到资料不全的目录会停止。如果断在提交首条指令之前，保留该次目录并核实引擎退出后，可以用新夹具继续对应预算。

从已归档的 E99 样本重绘曲线，在装有 ReportLab 的 Mac Python 环境运行 `python3 tools/render_bonsai_host_kv.py`。

进程工作集峰值取 Windows 的全程高水位，进程专用及共享 GPU 内存取就绪和测试后 WDDM 读数。同一个正序或反序组内对高低档求差，再报告两次差值的均值。预算归零时，引擎仍可分配其他主机状态。共享 GPU 内存、工作集和私有提交对应不同计数口径。

两个独立进程分别采样 NVML v1 整卡使用量和同一 NVIDIA 适配器的 WDDM 专用使用量。由短时进程查询适配器标识，退出并核对显存基线后才加载模型。控制器和两个探针直接读取 Windows `QueryPerformanceCounter`。启动时验证各子进程首个读数落在父进程记录的启动区间内，并核对独立 NVML 的加载前读数与控制器基线。预跑曾因常驻探针初始化 CUDA 而抬高显存，另一组使用 Python 3.9 的进程内计时起点而无法准确对齐加载时刻，两组均排除。[Python 对 Windows 跨进程计时的版本说明](https://docs.python.org/3.10/library/time.html#time.perf_counter)

加载前最后一个读数和就绪后第一个读数覆盖两个端点。按“前次调用开始至下次调用结束”计算保守间隔。加载期采样峰值只计在加载期间完成的读数。WDDM 最大间隔的验收上限为 500 ms，同时报告 NVML 实际间隔。驱动内部刷新频率和两次读取之间的瞬态仍有限制。[原始样本及正反序差值](../evidence/bonsai-host-kv-20261126.json)

<a id="e98"></a>
## E98 · Windows Bonsai 跨轮工具与内存

在 Mac 配置好已有的 `win-27b` SSH 窗口，Windows 安装现有 NInfer、Python 3.9+、psutil 和 NVIDIA 驱动。关闭其他 Bonsai 实例。将下列命令的安装目录替换为 Windows 上包含 `engine` 和 `models` 的目录，输出目录使用新名称。

```sh
python3 -B tests/test_bonsai_window_lan.py --profiles .cxf-launcher/windows.json --install '<Windows NInfer 目录>' --out build/bonsai-window-run
python3 -B tests/test_bonsai_window_lan.py --recheck --out build/bonsai-window-run
```

脚本启动一份 16K、单 slot、k8v4、MTP 的引擎，在临时配置中经 Windows 回环观察端口转发到已配置的模型端口。两个窗口共用一个推理服务，只有 win-27b 获准接收夹具的工具数据。首轮将 RED 改为四个字节 BLUE，在另一窗口询问 ORANGE，返回后只说“给刚才改的文件跑测试”。比对实际文件、调用次数、两次回执及对应 ID，并核对隔离窗口的完整请求。离线复核逐字匹配工具回执，只在划分题次时移除用户帧末尾的分隔换行。

从 Windows 启动进程开始，使用 psutil 与 NVML v1 持续采样。每次采样后等待 50 ms，本次实测中位间隔 63 ms，加载期最长间隙 5.83 s。工作集和整卡显存的分阶段最大值来自该阶段样点，系统另给出进程工作集的累计高水位。就绪与两轮结束后用 WDDM 核对进程专用和共享 GPU 内存。NVML 与 nvidia-smi 分别使用各自的卸载前后基线。同一设备一次运行，工作集、私有提交、显存和共享 GPU 内存单列。[资源样本](../evidence/bonsai-window-memory-20261126.json) · [逐轮回执](../validation/bonsai-window-tools-20261126.json)

E84 在 Mac Metal 上按 GGUF 张量名称、宿主地址、文件身份和字节偏移核对权重共享。每种加载方式各一次预热、三次正式运行，各次使用独立进程。复跑需要固定 b10938 和单文件 Qwen3-0.6B Q8_0。[命令与指标边界](../llama-context-v1.md#mac-metal-权重验收)

2026-11-16 名称兼容：功能验收另记 `docs/validation/tool-names-20261116.json` 并进入验收矩阵，不新增 E 编号／性能主记录／图表。合成回环桩只验证路由、报文和权限，不是模型能力；普通／SAN 与 Native 兼容分列，全部开发期失败保留。按需加载仅验收设计，具体矩阵见 [D-NAME](../design/tool-names-v1.md)。旧 71 份 evidence 与实测源码版本不变。

E70（2026-11-13）：继续拆main前45.989ms。132正式诊断＋42冷控制；普通简单命令已exec同PID，constructor到main约0.03ms不是完整dyld。实验同profile应用9.860ms／CPU9.288ms，等价72→6组降到5.242／4.712ms。新副本首次main约321–323ms、重复21–24ms，预核验／ad-hoc重签名均未消除，签名／VM／loader／调度未精确拆开；DYLD统计变量可见但无输出、短runnable计数负对保留。198新CLI任务通过：hash／scan四格完整中位快6.150／4.518／5.025／3.277ms（3/36回退），新固定target C++两轮反慢17.234／1.287ms（11/18回退、最差+194.853ms），因此分组仍仅实验，默认179份原运行时源码逐字节保持。普通／SAN各561 C、各15组OS，诊断启动器修复后15组OS、460路径差分及7诊断门禁通过；误接OFF及C++收尾日志竞态、4条中止样本和全部旧负结果保留。71证据／39,233主记录／49图，旧70证据／48图不改；无模型／Native／Windows复测或推送。


E69（2026-11-13）：继续隔离旧+40.914ms，provider +17.379／工具 +12.468／父Popen +5.865／余项 +5.202ms；旧缺失边界不补造。144正式诊断（另72初测、8smoke）、36同负载观察器控制及176无插桩新任务分列。数字回环省名称解析候选使provider 34/36更快、中位−0.2635ms，但完整任务中位+0.2395ms、20/36回退、最差+9.699ms，未进入默认；原HTTP逐字节恢复E68，候选冻结为显式重建fixture。相同二进制A/A最差+14.370ms（工具+15.362ms）；诊断另见main前45.989ms／正文0.192ms，不能进一步冒称已区分签名、loader、IPC与纯调度。E68退出事件在新任务四格仍中位快11.556／8.278／11.128／12.350ms，9/36负对保留。普通／完整SAN各50/50、181断言、40CLI，新增数字／localhost协议和越界拒绝及最终默认完整回归通过。70证据／39,035主记录／48图；旧69证据／47图不改，无真实模型／Native／Windows复测或推送。


E68（2026-11-13）：拆分旧+101.195ms，工具+76.633／provider+12.162／残差+12.400ms，缺失的历史分配／启动边界不补造。135诊断发现EOF轮询约11.004ms，已有事件路径约1.129ms；默认仅复用普通非tail事件回收，JSON仍为原heap，安全权限不变。528micro保留带计数／quiet控制，池差为亚微秒且未采纳。新复制程序首执行约307ms启动混杂单列；88新暖文件任务全通过，四格完整任务中位快9.780／6.282／0.148／7.315ms，9/36回退、最差+40.914ms保留。普通／SAN的50/50、181断言、各40CLI及新增默认EOF／超时／只执行一次测试和完整回归通过。simdjson仍为可选实验；两库均能一次解析后处理多字段，完整校验不放宽。当前69证据／38,859主记录／47图；旧68证据／46图原字节不改，无模型／Native／Windows复测或推送。 详见[D-JSON E68](../design/json-backends-v1.md)及D-EXEC生命周期。

E68口径：88新任务为主记录（16预热、72评价／36对），135诊断、528micro、32单次分配观察另列，不叠加为样本量。micro每格2预热＋9评价均值×200次，quiet仅关逐分配跟踪，两侧document时钟仍在。MONOTONIC生命周期与RAW工具／子main不跨时钟相减；provider、JSON read／allocator、工具／segment多处相互包含，不相加。冷复制每块首执行约307ms独立标记；新暖文件结果不冒充冷启动。逐对中位差与各后端中位相减不是同一口径，全部原行及回退保留。

E67（2026-11-13）已将纯C yyjson接入默认HTTP解析：完整校验后整批发布，失败输出不变、无宽松回退，权限／敏感文件／网络／外发限制保持。普通与完整ASan/UBSan各50/50、181断言、40真实CLI安全案例通过；22个OOM点和REPL错误恢复覆盖。272正式block中单工具持平、8工具4.905→1.175us；临时DOM峰值单调用931B、8调用4,934B、48KB输入176,977B，返回后释放。132E2E任务通过但无稳定因果提速，+101.195ms回退保留；18独立CLI RSS任务、文件增长另列。当前68证据／38,771主记录／46图，旧67证据／45图不改；没有模型调用／Native复测／Windows验收或推送。 现行契约及复现见[D-JSON](../design/json-backends-v1.md)。

E67计量：8响应×2纯C构建×17block×200次，32预热行／240评价行（120对），报告15块均值的中位与全范围，非逐调用分位数。132无包装CLI为2轮×3任务×11block×2后端，24预热／108评价任务（54对），每对请求正文一致。18独立system-time任务测RSS，不混入计时；分配诊断另构建，live归零不代表RSS归零。原子提交暂留最多8份参数DOM视图，增加临时峰值但不存永久上下文；文件190,480B增长与RSS／虚拟地址空间分开。

E66 JSON对照（2026-11-13）：先写D-JSON，再实现原C／simdjson5.1.1／yyjson0.13.0实验适配；业务投影为C，无Go运行时或HPC整库复制，默认解析器未替换。普通及完整ASan/UBSan各50案例，原C27/50、候选各50/50；既有权限／编辑／段套件通过，新增原C协议门禁各2项失败（非法metadata仍触发授权追加）单列，默认完整校验缺口待修。1056正式block：8工具tight复用4.630→1.315／1.320us，单工具0.265→0.265／0.295us；参数解析16→8，simdjson另9次detach解析。内存／库内未知复制分列，保留cold回退和2112初测行。两整轮84真实CLI任务全通过、请求逐字节一致；毫秒波动掩盖微秒收益，无稳定因果端到端改善，+149.531ms长尾保留。建议下一阶段优先纯C yyjson安全收口，未迁移默认；67证据／38,499主记录／45图，旧66证据／44图原字节不改。没有模型调用、推理复测或推送。 见[D-JSON](../design/json-backends-v1.md)。

E65串行段（2026-11-02）：先冻结[D-ACT](../design/action-granularity-v1.md)再实现可选--segments／task.segment；可信元数据账本4,144B，成功前缀不重放、失败依赖notrun、只修未完成后缀，unknown停止。138普通／SAN断言、各13CLI、3计时归属和默认回归通过。DeepSeek Flash12任务／97API严格on6/6、off0/6，格式失败／重复追加／绕过尝试保留；不同提示及完成结果不能作通用能力或因果提速。153本地同负载block，真实读取额外中位0.56–24.39us/段；云协调0.023–1.103ms，原错误负残差与重放修正并存。66证据／37,443主记录／44图；旧65证据／43图不改，未调用本地模型／未复测Native／未推送。
E65计时口径：本地C配对包含相同工具callback／输出容量，on额外包括新任务账本重置、JSON验证、结果hash、元数据与有界回执；文件夹／输入创建在block外。153主记录中18为预热、135为评价，每条是100次操作总墙钟，先除iterations再换算us/段，不能当153次单调用。SAN和云模型不进入这组性能样本。12真实任务／97上游API为独立附表，整任务计时覆盖CLI启动到退出，不含预先创建工作区、relay／配置和其后清理。不同策略／产物通过情况只作描述性配对，97上游请求与98客户端模型尝试分开。provider、relay、API、工具和段相互包含，不累加；协调只扣段内真实派发，保留初次跨范围错误字段。cached_tokens等缺字段依然记null，不能按0或估算补齐。




E64能力口径：2重复×4类合成任务；严格整任务含准确字节与一次性前缀，0/8仍如实发布。C替代算例／文本忽略末尾LF仅为分项诊断，不改成功条件。46任务API＋1同提示原始参数探测分列；后者不执行工具。批大小从CLI原始返回CALL块计算，不能从已标准化为单调用的历史消息计算；原误读字段另留。前缀在模型调用边界／最终文件观察，不是syscall或崩溃耐久证明。不同提示、部署工具粒度与策略只有每格2次，墙钟不当Pi速度或因果优化成绩。

## E97

选择 E96 失败的“读值、写新文件、回读、只答值”任务。教师 DeepSeek Flash 先在独立的合成目录中操作真实 agentctl。只有源文件回执、唯一一次成功写入、目标文件回读、最终磁盘字节和最终回复全部符合题意，才将这条轨迹交给 Flash 提炼短技能。教师只看示范题。技能正文先冻结，再进行学生实验。

学生使用 E96 的 Mac xLAM 1B Q3_K_L、11 个工具及 cxf＋E95 提示。四个测试样本各跑无技能和有技能两种条件，每个条件每题一次，轮换先后，各自使用新工作区和模型进程。样本包括 E96 原题、两个更名换值样本及一个子目录样本。宿主显式装入技能正文，逐轮校验请求除技能外的模板、声明、任务和真实历史。登记按顺序收到的源文件、写入、目标回读，以及磁盘字节、答案和严格整题通过。技能不执行脚本。本实验检验已选中技能的效果。


Flash 草稿保留在证据的 `distillation.raw_body`。冻结技能时保留步骤，把示例里的三次真实调用按 xLAM 的 `name/arguments` 格式呈现，插入对应回执及纯文本最终回复。测试时仅追加 [SKILL.md](../skills/copy-verified-value/SKILL.md) 正文。默认从归档载入教师轨迹及原稿，在配有 E96 本地模型与运行时的 Mac 上可以离线复跑学生组。输出目录须为新路径。

```sh
python3 -B tests/test_xlam_teacher_skill.py
python3 -B tests/bench_xlam_teacher_skill.py students --profiles .cxf-launcher/windows.json --out build/e97-students-replay
python3 tools/render_tool_model_discovery.py --experiment E97
```

需要独立重做教师示范时，运行 `python3 -B tests/bench_xlam_teacher_skill.py teach --out build/e97-teacher-repeat`，使用供应商凭据及仅含合成文件的工作区。随后可用 `python3 -B tests/bench_xlam_teacher_skill.py render --teacher build/e97-teacher-repeat --out build/e97-skill-repeat.md` 将新草稿转换为候选技能。已发表的对照使用冻结版本。

## E96

用 E95 冻结的 Mac xLAM、服务端和 agentctl，测本机 Agent 从模型选工具到任务完成的链路。普通组合挂载 11 项，串行段组合挂载 12 项，单独的新建配置补测 fs_write_new。三者覆盖当前手册的 13 个公开工具。工具清单逐轮与部署实际的 `/tools` 核对。正式的 cxf 提示直接取自 agentctl 根据部署生成的 system，保留内嵌 GGUF 模板。另测 E95 格式与示例叠加该 system 的实验组合。

四道目录原题各跑四次，分别为只读＋E95、普通组合＋E95、普通组合＋cxf、普通组合＋cxf 和 E95。每次从独立目录和模型服务起步，核对首次选择、目标文件读取、正文含值、精确值和旁路写入。十三个点名用例每个针对一个工具，另用两个不点名工具的连续任务验收“读取→创建→回读”和“按说明修改→运行固定检查”，纯问答验收零工具调用。每个用例分别使用部署提示和叠加提示。每项记录模型请求的工具、宿主实际执行、回到后续模型输入的回执、文件状态、正文含值和精确输出。严格通过要求预期行为、回执、最终状态和仅答指定内容全部成立。逐工具用例每组各一次，结果只描述这些固定输入。

固定测试命令在 macOS 默认隔离下运行。HTTP 只连接本机验收对端；辅助推理作为独立无工具请求访问同一 xLAM 服务。工作区使用合成文件，配置、模型、详细请求日志和临时目录不进入展示包。模型任务与 `make test` 的确定性功能回归分开报告。此实验覆盖本机模型可见的 Agent 接口。

逐工具固定调用使用相同部署与评分口径，主模型决策和辅助模型文本由夹具给出，文件、隔离进程和 HTTP 对端均真实执行。首轮验收发现段回执保留了步骤提交时的对外别名，评分器仅识别内部拼法。修正两种拼法的判据后重跑整套实验。首次运行留在本地，不计入正式样本。`NEW_RUN`、`NEW_WIRING` 和 `NEW_TUI_RESULT` 指向尚未创建的位置。

```sh
make test
python3 -B tests/test_xlam_full_agent.py
python3 -B tests/test_full_agent_wiring.py --out "$NEW_WIRING"
python3 -B tests/bench_xlam_full_agent.py --profiles .cxf-launcher/windows.json --out "$NEW_RUN"
python3 -B tests/test_xlam_service.py --profiles .cxf-launcher/windows.json --out "$NEW_TUI_RESULT"
python3 tools/render_tool_model_discovery.py --experiment E96
```

## E95

使用 E94 的 Mac、xLAM、推理参数和四道原题，同时重跑 E94 单文件示例与扩展名筛选示例。候选只在原示例开头加入 `User: Read the .md file in docs.`，在示例回执的 `f guide.md` 前加入 `f archive.csv`；两次调用仍为列 `docs` 和读 `docs/guide.md`。实际题目仍要求读 `.txt`，只有两道只给目标的题含干扰文件。示例和实题共用干扰文件名，排序均为干扰文件在前，因此结果限于这两份夹具。

每题两组共用磁盘夹具，交替先后，分别启动全新服务和客户端。按 E94 方法验证模型、二进制和模板哈希，逐轮用相同对话重渲染，并核对相同成功工具调用的真实回执。首次选对要求首次派发读取的那一轮输入中已有目标目录回执，而且该轮所有读取都指向目标文件名；允许缺父目录，忽略宿主返回码。没有读取、先读干扰项、提前猜、同批混读都记零，后续补救不回填。读对路径沿用 E94 任一轮成功读取目标路径的判据。正文含值和只答值独立统计，另列两道有干扰项的结果。

```sh
python3 tests/test_xlam_tool_example.py
python3 tests/bench_xlam_tool_example.py --experiment E95 --profiles .cxf-launcher/windows.json --out "$NEW_RUN"
python3 tools/render_tool_model_discovery.py --experiment E95
```

## E94

在 E93 的 Mac、xLAM-2-1B-fc-r Q3_K_L、服务端与 HTTP 客户端上，成对重跑「用户给步骤」和「只给目标」各两个文件样本。基线使用 GGUF 内嵌模板。候选从该 GGUF 提取模板，仅将含 `tool_call_name` 的整行占位示例替换为以下内容。示例中的目录条目是节选，测试题使用其他目录、文件名和值。

```text
Assistant:
[{"name": "fs_list", "arguments": {"args": "docs"}}]
Tool result (excerpt):
f guide.md
Assistant:
[{"name": "fs_read", "arguments": {"args": "docs/guide.md"}}]
```

两组各四题，每题启动独立模型和宿主，同一对共享磁盘夹具，轮换先后。保留三个公开工具、原回执、用户提示、贪心解码、4096 上下文、每轮 192 token 和六轮预算。将每一轮的同一份对话送入原生模板复核，要求实际渲染与预期仅差示例；审计包括工具声明及先前的真实回执。同一夹具、同一成功调用比对回执内容哈希。四项分别计数：有读取且读取前已收到目录回执、实际成功读取目标完整路径、最终正文含正确值、最终只答正确值。搜索所得值也按正文计分。严格整题通过另要求依序列目录、收到目录回执、成功读目标、收到内容再只答值。

```sh
python3 tests/test_xlam_tool_example.py
python3 tests/bench_xlam_tool_example.py --profiles .cxf-launcher/windows.json --out "$NEW_RUN"
python3 tools/render_tool_model_discovery.py --experiment E94
```

首轮在渲染复核时遇到 macOS 自带 Python 不支持 `zip(strict=True)`，未纳入正式样本。改用显式长度检查后原样重跑八个题次，35 次模型输入全部完成复核。

## E93

在 E90 的 Mac、xLAM GGUF、llama-server、cxf HTTP 客户端和四道原题上同时重跑两组。基线直接使用 GGUF 原生工具说明，候选只在同一说明后追加下面一句，按该部署真实公开的工具别名和参数书写。

> 调用 fs_read 时，把刚传给 fs_list 的目录和目录回执里的真实文件名用 / 拼成工作区相对路径，填入 args。

每题的两组共用同一份只读文件，单独启动模型和客户端，按题型与文件样本交叉轮换先后。沿用 E90 的工具、回执、用户提示、贪心解码及轮次预算。首轮比对 E90 原生渲染和屏蔽系统正文后的请求指纹，逐轮验证 GGUF 的格式说明及工具历史得到完整保留。每组各四题，独立计数首次读取前已收到目标目录回执、宿主实际读对完整路径、最终正文含正确值、最终只答正确值。另按原顺序验收严格整题通过。路径提示的实验结果只描述这四题。

复跑使用本机 E90 的 `xlam-1b` 配置和 `build/agentctl`，脚本核对模型、HTTP 客户端、服务端和三个依赖库的哈希，保留原有 4096 token 上下文、每轮 192 token 生成上限和六轮预算。同题两组实际得到的同一成功工具回执按工具名、参数和内容哈希配对。不同工具路径下的回执各自记录。`NEW_RUN` 指向新的输出目录。

```sh
python3 tests/test_directory_prompt_forms.py
python3 tests/test_xlam_path_hint.py
python3 tests/bench_xlam_path_hint.py --profiles .cxf-launcher/windows.json --out "$NEW_RUN"
python3 tools/render_tool_model_discovery.py --experiment E93
```

## E92

定位 E91 的四个失败轮次。回放已录制的 Pi 请求和真实工具回执，同一题的两组请求只改变 `stream`。使用 E91 的 GGUF、服务端二进制、贪心采样及 192 token 上限，每组启动独立服务并按原顺序预热前轮。核对实际解析器日志中的输入、API 状态与解析结果，另外用原模板渲染的提示取得完整生成作为对照。按已公开工具的名字及参数区分 JSON 语法、工具声明匹配和服务端解析。证据只记录诊断轮，原始请求与本机路径保留在本地。

每个目标轮读取服务端调试日志中的完整 PEG 输入，按已验证的生成前缀边界剥离模板文字，保留模型输出的空白。两端均沿用原始 `stream_options`，非流式只翻转 `stream`。前轮重放核对工具名与参数，目标轮仍提交 E91 原始调用 ID 和错误回执。每轮的独立验证使用 `/apply-template` 和 `/completion`，同时保留 token ID 与终止原因。历史 E91 仅保存协议输出，公开的原始生成文本来自 E92 的复现。实验不执行模型请求的工具。

离线探针链接本机冻结的 `libllama-common`。使用 GGUF 内的模板和原请求重新构造解析器，核对渲染文本与运行时生成的 PEG 规则转储逐字节相同，再送入观测输出和五条固定文本。例如合法调用 `[{"name":"bash","arguments":{"command":"ls inbox"}}]` 能被解析为一个 bash 动作。同名工具把参数放在顶层会失败，保持合法参数封装而把工具名改为 ls 也会失败；两个条件可独立触发拒绝。本机 PEG 要求工具数组中有实际条目。Salesforce 的 vLLM 参考解析器在非流式分支对 `[]` 返回空工具列表，这说明另一种适配可以表达零次调用，目录题仍需新动作或正确答案。[Salesforce 参考解析器](https://huggingface.co/Salesforce/xLAM-2-1b-fc-r/blob/main/xlam_tool_call_parser.py)

本轮在 Pi 实际渲染的提示中看到了工具清单及用 bash 执行 ls 的指引；GGUF 默认分支的一段工具调用格式范例在这组提示中缺席。若评估借鉴 Pi 的提示生成方式，可保留 xLAM 的格式说明，用 cxf 实际公开的别名和参数生成一行用法，在另一次单变量对照中分别核对有效派发、按回执读取及最终回答。[E93](#e93) 已单独检验其中的路径用法提示。

在原 Mac 的 cxf 项目根目录复跑。`E91_RUN` 指向保存四份 `wire.json` 的原始 E91 目录，`NEW_RUN` 和 `NEW_EVIDENCE` 使用新的路径，`LLAMA_SOURCE` 指向 E88 已修订的 b10938 源码。原始日志含临时本机路径，发布使用归档器输出。

```sh
python3 tests/test_pi_peg.py
python3 tests/bench_pi_peg.py --profiles .cxf-launcher/windows.json --e91-run "$E91_RUN" --out "$NEW_RUN"
python3 tests/archive_pi_peg.py --profiles .cxf-launcher/windows.json --e91-run "$E91_RUN" --run "$NEW_RUN" --source "$LLAMA_SOURCE" --out "$NEW_EVIDENCE"
python3 tools/render_tool_model_discovery.py --experiment E92
```

## E91

在 Mac 上用 Pi 0.85.1 的 JSON CLI 和默认系统提示、默认工具运行 E90 的四道目录题。每题使用新 Pi 会话、新模型进程和 E90 的合成文件。模型文件、llama-server、4096 上下文、贪心解码、每轮 192 token 和最多六次模型调用与 E90 对齐。对照取自 E90 已冻结的 xLAM 原生说明组。逐轮核对模型请求、实际工具参数与回执，记录目标文件名、完整路径和内容最先从哪里出现，再分别统计含值、仅答值和严格顺序。Pi 的提示、接口、回执和流式协议作为整体随宿主变化。四项描述性结果不能用于单独归因。

Pi 通过项目内的 npm 安装目录启动。每题使用空的临时 Pi 配置，仅设置本地模型、解码预算和关闭重试／压缩。默认提示由 Pi 生成，线路上核对四个默认工具、用户题目、贪心设置和输出预算。macOS Seatbelt 允许读取题目目录、执行系统 bash 和连接实验回环端口。请求转发器完整转交服务端的 SSE 内容，传输时序不参与测量。公开轨迹对临时路径和调用 ID 做一致替换，原始逐块响应与 Pi 的 JSON 事件只在本地实验目录保留。流内错误、调用工具和回答正文分别取自 SSE、Pi 执行事件和最后一次正常结束的助手消息。报告中的四次 cxf 搜索回执来自 E90 原始轨迹，已核对归档动作。固定响应测试另行驱动真实 Pi 执行 `ls inbox`，根据列出的文件名传给 `read`，再将文件内的值作为最终消息。该测试只验证接线。

归档后，复跑脚本将 Pi 要求填写的本地认证字段改为每次随机生成。回环转发器忽略该字段。使用交付脚本再次运行四题，临时工作目录会改变 Pi 系统提示的指纹，四题的工具参数、回执、错误和评分均复现。统计分母仍为最初四题，证据保留初测脚本哈希。

复跑需要本机的 E90 模型配置和原生说明基线的原始产物。在项目根目录运行，`NEW_RUN` 与 `NEW_EVIDENCE` 须为新的输出位置，`E90_RUN` 指向当时 E90 的实验目录。Pi 仅安装至项目实验目录。

```sh
npm install --ignore-scripts --no-audit --no-fund --prefix build/e91-pi-cli https://registry.npmjs.org/@earendil-works/pi-coding-agent/-/pi-coding-agent-0.85.1.tgz
PI_CLI=build/e91-pi-cli/node_modules/.bin/pi
python3 tests/test_pi_directory.py --cli "$PI_CLI"
python3 tests/bench_pi_directory.py --cli "$PI_CLI" --profiles .cxf-launcher/windows.json --out "$NEW_RUN"
python3 tests/archive_pi_directory.py --run "$NEW_RUN" --e90-run "$E90_RUN" --lock build/e91-pi-cli/package-lock.json --out "$NEW_EVIDENCE"
python3 tools/render_tool_model_discovery.py --experiment E91
```

## E90

在 E89 的 Mac、二进制、GGUF 和四道原题上预先固定五个 xLAM 条件（完整原生说明，以及在其后追加自然语言／伪代码，各自有无同一例子），Qwen Tool 用相同四种追加段和自己的原生工具格式。例子使用测试夹具之外的目录、文件和答案。每题测模型实际列目录、看到目标目录回执后才尝试读取、成功读取真实完整路径、最终精确答对，另按 E89 判据记严格整题通过。同一夹具上共享只读文件，每次使用新模型进程。四种写法轮换先后，原始工具定义和回执逐轮保留。

xLAM 的对照使用已有修订版 b10938。测试回环转发器在发往模型的基线请求中省略 system 消息，直接触发 GGUF 内置工具说明。四个变体用 `/apply-template` 定位同一原生文本块，逐轮核对渲染后的完整提示只增加指定文字，包括所有既有工具声明、用户消息和工具回执。这样可以保留长于宿主 system 字段的原生说明。Qwen 用 E89 的默认中文前缀加候选段，由原 Native 模板附加工具格式。每款内部比较四种写法；两款的模板与推理后端不同。输入和源码哈希见[逐题记录](../evidence/directory-prompt-forms-20261126.json)。

复跑用 E89 已登记的两个模型，`NATIVE_BINARY` 指向该版本的缓存二进制，`NEW_RESULT_DIR` 是新的输出目录。

```sh
python3 tests/test_directory_prompt_forms.py
python3 tests/bench_directory_prompt_forms.py --profiles .cxf-launcher/windows.json --native "$NATIVE_BINARY" --out "$NEW_RESULT_DIR"
python3 tools/render_tool_model_discovery.py --experiment E90
```

### Pi 0.85.1 的工具与提示

本次只读核对 Mac 本地 Pi 源码，提交为 `96617628e85227dedc05095717fbb1b7e878a975`。当前 shell 的 PATH 没有 `pi` 命令。以下是这份源码的内置默认配置。Pi 没有参加 E90 的模型评分。

| 项目 | 本地 Pi 默认 | cxf 的 E90 目录任务 |
| --- | --- | --- |
| 公开的工具 | `read`、`bash`、`edit`、`write`。可另外启用 `ls`、`find`、`grep`。 | `fs.list`、`fs.read`、`fs.grep`。HTTP 暴露下划线别名，宿主记录内部名。 |
| 怎样引导模型 | 从当前启用的工具收集一行用途和操作指引，附上当前工作目录。若有 bash 且未启用专用查找工具，就提示用 bash 做 ls、rg、find；read 工具贡献一条用 read 查看文件的指引。 | 每次提供已公开的工具声明；系统提示对两种写法约定相同的列目录、等回执、读路径和回答顺序。 |
| 读取接口 | `read` 有独立的 `path`、可选行号 `offset` 和行数 `limit`。可选的 `ls` 返回条目名，目录带斜杠。 | `fs.read` 在字符串 `args` 中传工作区相对路径，可另带字节偏移；`fs.list` 返回带类型的名称，如 `f guide.md`。 |

Pi 的默认探索路线可以通过 shell 获取带目录前缀的结果，但它的可选 `ls` 也只返回条目名。这个接口差异本身无法给出相同模型的成功率。[固定版本提示生成器](https://github.com/earendil-works/pi/blob/96617628e85227dedc05095717fbb1b7e878a975/packages/coding-agent/src/core/system-prompt.ts) · [默认工具集合](https://github.com/earendil-works/pi/blob/96617628e85227dedc05095717fbb1b7e878a975/packages/coding-agent/src/core/sdk.ts) · [读文件](https://github.com/earendil-works/pi/blob/96617628e85227dedc05095717fbb1b7e878a975/packages/coding-agent/src/core/tools/read.ts) · [列目录](https://github.com/earendil-works/pi/blob/96617628e85227dedc05095717fbb1b7e878a975/packages/coding-agent/src/core/tools/ls.ts)

## E89

用 E88 的两款权重、各自原有后端、工具权限、用户提示和夹具做配对。每款模型在两份夹具上分别做给步骤的目录题和带干扰文件的目标题。原系统提示与追加目录操作说明的提示各跑四题，每题每组从新的模型进程开始。同一对使用同一组只读文件。提前固定候选提示，不写工具别名、夹具文件名或答案。每题分别计宿主实际派发、收到目录回执、随后用真实路径读取成功，以及读到文件内容后精确作答。同轮猜路径不计入严格通过。

基线和候选均为本轮新跑。程序先核对 E88 中的两份模型和七个可执行文件／库的 SHA-256。同一题四次运行共用同一临时目录和文件，因而同路径产生的文件版本字段也相同。进程、模型历史和 KV 每次重建，按模型和夹具轮换两种提示的先后顺序。xLAM 的首轮 HTTP 请求逐对屏蔽 system 正文后比较完整请求指纹，后续轮次核对 system 消息。Qwen 直接使用 E88 的 Native 程序，通过相同的宿主环境字段传入 system。两端沿用原模板及工具名称。本轮记录模型行为，TUI 仍使用原默认提示。[系统提示原文与结果](README.zh-CN.md#e89--目录任务系统提示对照)

复跑使用 E88 已验收的两个本地配置，`NATIVE_BINARY` 指向 E88 的 Native 二进制，`NEW_RESULT_DIR` 指向尚未创建的输出目录。

```sh
python3 tests/test_directory_prompts.py
python3 tests/test_directory_receipt_order.py
python3 tests/bench_directory_prompts.py --profiles .cxf-launcher/windows.json --native "$NATIVE_BINARY" --out "$NEW_RESULT_DIR"
python3 tools/render_tool_model_discovery.py --experiment E89
```

## E88

在 Apple M5 上将 xLAM-2-1B-fc-r Q3_K_L（本机 llama-server）与 Qwen3-1.7B Tool Q3_K_M（原有 Native 窗口）各重跑 E87 的 14 题次。复用七个中文提示、两份夹具、系统提示、每题工具权限、4096 上下文、贪心解码、每轮上限 192 token、最多六轮。逐题交替先后，每次创建新的模型进程和工作目录。xLAM 用原始 GGUF 内置模板和 b10938，指定 4 个 CPU 线程、一个 slot 和 99 层 GPU 上限。独立诊断记录到 MTL0、mmap、29/29 层卸载。Qwen 使用 E87 的 Native 二进制和库。模型、模板、量化及 HTTP／Native 路径都影响结果。[逐题输入、输出、版本与文件哈希](../evidence/xlam-server-tool-20261126.json)

原装 b10938 对点名读取的有效 JSON 数组返回 HTTP 500。它按对象起始符寻找工具，将数组的左方括号吞进普通正文。构建脚本从固定的上游提交提取源码，仅对数组工具模板改用数组起始符。生成服务独立存放，启动器只加载已构建的程序。工具解码继续走 llama-server 的结构化输出和宿主整批校验。真实链路验收先从合成文件读取请求中没有的值，核对第二次 HTTP 请求的 assistant 调用与 tool 回执 ID、文件内容、模型实际模板中的 tool 段、最终回答，再做 TUI 切换和目录负例诊断。目录诊断把第一份夹具的相同首轮提示再交给原始补全端点，只记录生成文本。[TUI 与协议记录](../validation/tui-xlam-server-20261126.json)

复跑需要 Apple Silicon、Xcode 命令行工具、CMake、Ninja、含固定提交的 llama.cpp checkout、已构建的 Native 后端和两份已核对 SHA-256 的 GGUF。通过 TUI 选项 5 登记 `xlam-1b`，运行库目录指定为下列构建生成的 `build/xlam-b10938/cmake/bin`，模型 ID 填 `xlam-1b`。Native 窗口名为 `tool-1.7b`。输出目录每次新建。

```sh
sh tools/build_xlam_server.sh "$LLAMA_SDK" build/xlam-b10938
make -s build/agentctl
python3 tests/test_xlam_service.py --profiles .cxf-launcher/windows.json --out "$TUI_RECORD"
python3 tests/bench_xlam_service.py --profiles .cxf-launcher/windows.json --native "$NATIVE_BINARY" --out "$NEW_RESULT_DIR"
python3 tools/render_tool_model_discovery.py --experiment E88
```

每款的 12 个工具任务按「宿主实际派发过」与「满足所有题目判据」分别计数，另列未点名的 10 题。两次算术对照另计。两种目录题各两份夹具，严格通过要求先看到列有真实文件名的回执，再成功读该路径，在之后的轮次看到内容并只答目标值。进程峰值来自 Darwin `/usr/bin/time -l`，计入加载和失败题次。xLAM 的 server 和 HTTP agent 分别取峰，Qwen 的宿主与推理在同一个进程。各项单位为十进制 MB，单项峰值无法推出整机同时驻留峰值。[逐题 CSV](data/xlam-server-tasks.csv)

## E87

在 Apple M5 上用与 E86 相同的 Native 二进制、libllama、中文提示、两份夹具及每题的工具权限。原版使用以 `Qwen/Qwen3-1.7B` 为来源的 Unsloth Q3_K_M，Tool 沿用 E86 的 GGUF。运行前核对文件 SHA-256。两个发行版逐题交替先后顺序，每次新建进程，Metal 全层卸载、auto/mmap、greedy、4096-token 容量、每次最多 192 token、最多六轮。两份内置模板不同，主对照结束后，临时复制原版，换入 Tool 模板并验证整段张量载荷哈希，再跑相同的 14 题次。[固定模型与源码哈希](../evidence/qwen-original-tool-20261126.json)

每款有 12 个工具任务，含 2 个明确写出工具名的任务。另两次算术对照单列。宿主产生工具执行事件即计该任务有派发。完整任务按 E86 的原判据计分。目录题再按每轮观察加一道检查：第一次读取前，模型的输入须已有列出目标文件名的目录回执；随后实际读取正确文件成功，最终轮的输入须有文件内容，回答须和目标值完全一致。即使同批猜对文件名，也不能算等过回执。独立测试覆盖先列后读、同批猜中、缺少文件回执和最终值错误。[逐题派发与分数](data/qwen-original-tasks.csv)

在这台 Mac 上复跑时，`Q3_ORIGINAL_GGUF` 可指向 `local-model/archive/Qwen3-1.7B-Q3_K_M.gguf`。复跑 TUI 切换验收前，用 `/new` 和该文件临时登记 `qwen-1.7b` 窗口。

```sh
python3 tests/test_directory_receipt_order.py
python3 tests/bench_qwen_original.py --original "$Q3_ORIGINAL_GGUF" --tool "$Q3_TOOL_GGUF" \
  --binary "$NATIVE_BINARY" --runtime "$CXF_LLAMA_RUNTIME" --out "$NEW_RESULT_DIR"
python3 tests/test_tool_model_tui.py --profiles .cxf-launcher/windows.json --baseline tool-1.7b \
  --window qwen-1.7b --variant Original --out "$NEW_RESULT_DIR/tui.json"
python3 tools/render_tool_model_discovery.py --experiment E87
```

每款的两项峰值取自 Darwin `time -l`，含模型加载和所有成功或失败的短任务。TUI 切窗用单独的临时启动状态，在 `cxf.command` 入口执行真实任务。该次两个窗口可同时加载，内存对照只测独立的 Native 进程。每题两份样本，两家发布者的量化流程也可能不同。[TUI 验收](../validation/tui-qwen-original-20261126.json)

## E86

两款模型均用 Q3_K_M，在同一台 Apple M5 上依次运行。六道原题和配对夹具直接复用 E85，重新测量 0.6B。第七题仅问 inbox 中唯一 .txt 的 ANSWER，另放一个含错误值的 archive.csv。通过要求目录回执包含实际文件名，随后收到该文件的读取回执，最终正文仅为正确值。E85 原题仍沿用原先的含值判据。按题目和夹具交替先跑的模型，每题新建工作目录和 Native 进程，Metal 全层卸载、auto/mmap、greedy、4096-token 容量、每次最多生成 192 token、最多六轮。每个进程都计入内存范围，包括失败样本；Darwin `time -l` 的最大 RSS 和峰值 physical footprint 分开报告。两份夹具的分数不能外推为模型准确率，也不能单独归因于训练或参数量。

```sh
python3 tests/bench_tool_model_tasks.py --baseline "$Q3_06B_GGUF" --tool "$Q3_TOOL_GGUF" \
  --binary "$NATIVE_BINARY" --runtime "$CXF_LLAMA_RUNTIME" --out "$NEW_RESULT_DIR"
python3 tests/test_tool_model_tui.py --profiles .cxf-launcher/windows.json \
  --baseline local-q3 --tool tool-1.7b --out "$NEW_RESULT_DIR/tui.json"
```

第一条命令校验两份 GGUF 的 SHA-256 并从 trace 对齐分轮动作、执行事件及回执。证据分别记录运行时的测试源码和归档时的 trace 分析源码哈希。第二条从已登记的两个 Native 配置构造临时启动状态，用双击对应的 `cxf.command` 切窗、提交独立 Agent 任务并切回。验收记录保留了那次的模型原答。沙箱内探测时 Metal 命令队列创建失败，该次未开始推理；正式样本在可访问 Metal 的宿主上运行。[模型与动作记录](../evidence/qwen-tool-agent-tasks-20261126.json) · [TUI 验收](../validation/tui-tool-model-20261126.json)

## E85

在 Apple Silicon 上用同一 Native agentctl、Metal、默认 TUI 系统提示、4096-token 容量和 greedy 跑六题，每题两份配对样本，算术题作为相同输入的重复对照。Q3_K_M 和已有 Q8_0 的模板哈希不同，第三组给临时 Q3 副本替换 Q8 模板，重新校验整段权重数据的 SHA-256。三组轮换顺序，每次开启新进程，最多六轮、每次生成上限 192 token。输出目录需为新目录。

```sh
python3 tests/test_quantized_agent_tools.py --binary "$NATIVE_BINARY" --runtime "$CXF_LLAMA_RUNTIME" \
  --q3 "$Q3_GGUF" --q8 "$Q8_GGUF" --out "$NEW_RESULT_DIR"
```

题目、两组样本及回答均为合成数据。明确读取要求真实的指定文件回执和其中的值；列目录、顺文件线索、读后新建检查动作顺序，创建题另核对磁盘内容。仅在正文打印工具 JSON 计为未执行。每个任务用 macOS `time -l` 记录整个进程的最大 RSS 和峰值 physical footprint，分别比较。此次没有填满上下文、测试并发或测延迟。原始 trace 只在本地复跑目录，成果包收录模型回复、工具名、返回码及回执检查。[逐题数据](../evidence/qwen-06b-agent-tools-20261126.json)

## E62/E63：云端请求对照与时间分层

公开记录仅保留模型标识`deepseek-v4-flash-0731`和可复核测量。实际服务地址／IP简称／key／账号／个人配置路径不进入文档、数据或发布包；逐轮与任务CSV补充model列，不改原始数值和历史证据。

当前真实云采集是非流式，端点由部署者指定的私有配置在内存中读取，经可信回环relay到明确配置的HTTP上游，不承诺TLS或后台模型身份。2只读任务各1预热＋4评价对，逐block倒序，共20任务50请求；同一不可变文件让版本回执一致，两分支均用相同application/json; charset=utf-8头，真实模型独立选择工具。所有输出长度／缓存／网络漂移保留；n=4不是置信区间或尾延迟保证。

每轮prompt/completion/total与cached_tokens直接来自usage；专用hit/miss缺失为null，bool／负数／字符串为非法，字段矛盾只标记、不修造数值。缓存比例按评价轮次sum(cached_tokens)/sum(prompt_tokens)，不推算缺失miss或计费。无远端清缓存能力，不能强制冷／热。首轮输入少18token是提示清理实测，UTF-8同对象回放不是token节省证据。

任务墙钟截止子进程退出，剔除relay.shutdown轮询。C provider跨度覆盖请求构造、HTTP、解析；relay跨度覆盖API，二者不可相加。API到头／读体是网络＋队列＋推理合计，不是TTFT。relay本地=完整relay−API；C残差=provider−relay（含本机传输和C协议，允许小负测量残差）。工具外层前后策略与内部exec分开，后者仍含文件策略和I/O；新trace自身开销在两个分支一致，未声称它零成本。工具事件附到刚完成的模型轮次，不把交错时间间隔全部冒充工具时间。

E63使用perf_counter_ns墙钟；未单独测线程CPU。归档限制中“CPU may increase”仅为可能性，不是已测CPU结论。E63的60条行均为1000次序列化的每次均值，每格1预热＋9评价，分别旧／新提示×ASCII空白／ASCII紧凑／UTF-8紧凑；同一解析对象，首轮2513→1840B。JSON正文字节不含头／TCP／TLS，序列化us来自perf_counter_ns墙钟而非线程CPU，不能与云ms混淆，也不等于模型token／KV／RSS。保留序列化墙钟略增、4/8任务回退与异常API等待；历史工具编辑和推理成绩不随本轮源码自动更新。

E59 363条记录为每进程8次操作均值（read64次），2预热＋9评价block、baseline/current顺序轮换，baseline basic来自公开ad5ac5a；重置、已知版本和输入准备／bytes oracle不计入handler，workflow计入真实读取和patch组装。大文件whole只调用C handler，CLI仍限1KiB参数。E61 153条包含150定时和3回执字节诊断，1预热＋9评价；metadata/lock迭代256次、policy8次，profile0/1/16仅合成秘密。独立中位不能相加。E60三例用真实用户指定云模型，thinking disabled，经实际CLI和独立源码字节／编译校验；网络／模型耗时不作为工具开销。

E58为功能准备：24项无模型状态／安全、8项Native（6项KV／模板及2项注入完整流程）、原14K兼容回归与真实0.6B预算耗尽冒烟分开记录。没有新正式性能样本。异机runner按case/block轮换off/on，不丢失败或负对，区分全部任务与完整且输出一致配对，率值保留计数／分母，probe成本及加载时间单列。短fs.read可能没有足够重叠窗口，不能用人为sleep制造收益。见[交接](../self-speculation-handoff.md)。

E56/E57当前：270条固定目标API阶段记录＋180条新CLI主记录，均2预热／7评价block，58份证据／36,664主记录／41图；中止预热独立CSV，不混入性能。E55绑定off26.0／on10.4为已发现混杂，旧数不改；新轮次显式同target。PCH冷准备／全部TUs／链接／运行／清理全计，临时逻辑文件bytes不等于RSS／KV。最终基准父进程仅在存活期阻止空闲休眠，双时钟差异阈值100ms，超限中止整轮，实际最大0.029ms；之前约274s／0.8s差异原因未定。

E54/E55当前测量补充：E54 126条API主记录（2预热＋5评价），另70条直接系统API探针，各1000调用；目标拒绝日志／空栈采样只作诊断，不能混成精确IPC等待。E55 108条真实CLI主记录（3新任务×4模式×9block，2预热＋7评价），序列旋转／倒序，无SAN、无并行验证负载。所有任务全新私有HOME／TMPDIR，off的创建／清理也在计时CLI内，与E53已热宿主基线不同。源归档、实际同Xcode／SDK哈希、程序结果和全部配对保留；绑定是显式命令环境优化，默认权限／日志未改，无推理性能结果。

## E53最终宿主保护与重复开销（2026-11-01）

E52文件／网络／fd验收后，额外纯合成检查发现kern.procargs2仍能读取父环境，收窄Seatbelt sysctl规则也未解决。E53只标记cxf自身CS_RESTRICT、检查SIP及可信跨进程环境省略；不操作系统设置或其他程序，不声称限制其他同UID进程、可见argv或VM隔离。off正对照必须看到标记，on及显式network allow看不到；查询可能仍返回argv而非被拒绝。542项C、12组OS、原12组数据策略／8组基础SAN和Native14,357-token／16项Stream／72项输出通过，原6条编译警告保留。

用同一runner独立重测230条、44预热、93组评价配对，raw配对／算法与E52相同。API进程在预热中初始化粘性宿主保护，后续off/on共享该状态，冷预热记录保留；CLI每个任务都是新进程，包含初始化成本。当前CLI中位多15.724ms（空工具，5/7更慢）、3.565ms（显式CLT，4/7）、2467.548ms（标准cc，7/7，最差2534.841ms）。负对和范围完整保留，不将E52→E53差值当作修复带来的加速；各阶段中位也不可相加。

原73,880B任务结构仍共用；有效性探针另最多256KiB短期堆／一次可信fork，初始化读回poll最多1000ms，不含fork／调度／回收硬保证。CLI在模型前初始化；直接API晚于大型引擎加载的冷开销未独立测量。计时后仅改启动器帮助文字，当前运行时／Native／计时源码与实测一致，差异哈希另记。[E53](../evidence/test-sandbox-host-20261101.json)与E52及旧数据不覆盖，当前54份证据／35,980主记录／39组图。新图独立由tools/render_sandbox_final.py产生，基底renderer和全部旧38组图保持原字节。


## E52 OS隔离与开销（2026-11-01）

功能以合成文件和真实OS调用验收：542项C检查、11组OS安全、原12组策略和8组基础套件在SAN下通过；Native14,357-token／16项Stream／72项输出通过。保留localhost规则放行同机非回环接口、单条超长regex解析失败、系统启动缺根目录读取及Xcode诊断导致Stream不确定的负结果；最终仅deny/allow，确定性Stream显式CLT而不改变生产命令。OS限制契约为[D-EXEC](../design/test-sandbox-v1.md)。

独占、未插桩的[runner](../../tools/bench_test_sandbox.py)产生230条记录：API四负载×8/256个额外文件×(2预热+9评价)×off/on=176；完整CLI三负载×(2预热+7评价)×off/on=54。44条预热不进评价，93组配对全部保留；off/on顺序按rep/case交替。文件数组先8后256，未随机化，不单凭跨组差异推导扫描规模因果。实际扫描entries、profile实填字节另记；显式写同根会重复扫描。

C probe在实际子shell命令前后取monotonic，外层C API从进入到返回计时，CLI另包含进程启动、两次本地HTTP脚本选择、真实工具回执与收敛。命令外差值包含规则应用、spawn/exec、轮询与清理，不是纯Seatbelt编译。先逐对计算开启−关闭，再求中位／最小／最大；各阶段中位不可相加。标准cc CLI中位多2591.134ms、最差5524.787ms，命令内部逐对中位多2561.604ms，外层差值中位17.541ms；缓存/IPC影响尚无独立因果对照。CLT与标准cc是不同负载，保持各自off/on同命令，不包装为自动编译优化。

73,880字节是当前off/on共同的C任务栈结构容量，不是新增RSS、子进程峰值或KV。模型仅用于独立兼容验收，计时不做真实LLM推理或云端调用。实测源码私有归档及哈希在[E52](../evidence/test-sandbox-20261101.json)；随后只有Stream测试命令改为CLT，最终验收哈希另列，运行时和计时程序相同。旧52份证据与37组图不改写，新增1组图，53份证据／35,750主记录／38图。

复现：`make build/agentctl build/bench_test_sandbox build/sandbox_probe`；`python3 tools/bench_test_sandbox.py --out build/NEW-DIR`。OS套件：`python3 tests/test_agent_sandbox.py --binary PATH --probe PATH --report build/report.json`。新图单独用ReportLab4.4.9运行`tools/render_sandbox_benchmark.py`，不重画旧37组图。模型SDK／runtime／GGUF仍须显式提供，不写入发布包。


## E51 数据策略功能验收（2026-11-01）

D-DATA实施前冻结，验证仅用临时目录、合成秘密和独立回环桩。C矩阵445项检查覆盖26类默认敏感名称、全部文件工具、普通文件、非规范路径、符号链接／硬链接、动态配置inode、列表／grep跳过、编码秘密、策略表容量与范围矩阵。12组CLI安全套件覆盖默认零请求、cloud task只文本且拒绝CALL、显式workspace读—改—测、活动trace／任意配置名、工具stdout与主／辅助模型响应泄露、独立HTTP准入及JSON提权拒绝。

同样12组在ASan/UBSan CLI上通过；原8组基础套件在新策略下复验，不再把继承环境中的认证值回传模型，而用存在性标记验证继承行为。单独的泄露套件验证这些值确实被阻断。完整默认回归、真实14,357-token Native全文／fresh-greedy oracle、16项Stream与72项工具输出检查通过；固定上游库未插桩，6条已有编译警告保留。初次新增Native测试改变检查点后引用旧view，失败日志哈希单列；修正测试基准并保留原状态不变断言后全量通过。

[E51证据](../evidence/agent-data-policy-20261101.json)登记当前代码、二进制、最终测试报告和日志哈希；原始配置／引擎日志留本地。52份证据仍是35,520条历史主记录和37图；E51为0性能记录的functional数据集。未测策略扫描时延／内存增量，不把功能拒绝当安全完备、模型能力或性能收益。明确保留OS沙箱、任意未知秘密／编码、直接HTTPS、真实端云路由质量和Windows/CUDA等未验证边界。

复现：`make test`；`python3 tests/test_agent_data_policy.py --binary PATH --report build/policy-report.json`；Native按显式SDK／runtime／model路径运行`tools/build_agent_native.py --test --test-long-context --test-stream --test-tool-output --sanitize`到全新目录。全程无真实云端请求。

## E50 基础能力功能验收（2026-11-01）

本轮不跑性能试验。`make test` 包含新 `tests/test_agent_foundation.py`，以两个独立回环 HTTP 桩控制模型选择，真实执行文件读写、C 编译及进程。8组覆盖唯一编辑／拒绝、最小和继承环境、本地文本回流／注入标记无执行权限、认证分离、每任务两次预算／重置、11种响应错误／截断／超时、未挂载权限拒绝和8种启动配置拒绝。桩的文本不是模型质量结果，也不将预期拒绝计作运行时通过率或性能样本。

`tests/agent_basic.c + tests/test_agent_basic.c` 另以ASan/UBSan运行编辑及fork／可用spawn环境检查；固定b10938的sanitizer CLI再运行同样8组HTTP套件。最终默认完整回归通过。Native使用既有Qwen3-0.6B-Q8_0／Metal，运行14,357-token全文／greedy oracle、16项Stream和72项工具输出检查；预编译上游库未插桩。保留Native harness的6条已有编译警告；没有新的sanitizer诊断。

公开[E50证据](../evidence/agent-foundation-20261101.json)仅保存通过项、限制、源／二进制／日志／私有源码归档哈希。配置、请求体、端点、模型路径和原始引擎日志不公开。旧50份证据逐字节不变；新工具／CLI源码不继承旧性能成绩。51份证据仍只有35,520条历史主记录与37图，E50是0条性能记录的functional数据集，无新图。

复现：`make test`；`python3 tests/test_agent_foundation.py --binary PATH --report build/report.json` 可选指定已构建CLI。Native依赖与模型传显式路径，使用 `tools/build_agent_native.py --test --test-long-context --test-stream --test-tool-output --sanitize` 到新输出目录，然后将该目录的 `agentctl-native` 传给上述8组测试。`llm.local` 是独立HTTP文本调用，不是共享KV的云SSE或自动模型路由。

This release records experiments from 2026-10-20/30/31, including separately measured E13–E20 cost estimation and E21–E41 tool/resident scheduling. Report generation reads archived JSON and does not rerun inference or replace old trials. [catalog.json](data/catalog.json) identifies 42 evidence files and SHA-256 hashes; [run-inventory.json](data/run-inventory.json) separates local official, development and superseded runs.

## Evidence classes

| Class | Meaning | Permitted use |
| --- | --- | --- |
| raw | Original per-trial records, summary and recorded source hashes | Recalculate within-experiment comparisons, with stated limitations |
| raw_source_unrecorded | E02 has raw records, but no historical benchmark source hash/snapshot | Descriptive supporting result; do not imply exact source provenance |
| raw_incomplete | E18 retains a native run stopped during second-configuration setup | Diagnose setup and preserve partial measurements; excluded from formal E19 accuracy claims |
| functional | Recorded test outputs, CLI outcomes and source hashes | Correctness/protocol acceptance; not a latency sample set |
| sanitized_summary | E12 preserves failed probe outcomes and private artifact hashes | Historical capability limitation; private logs are not publicly reproducible |
| reported_only | L01 was transcribed from historical documentation; raw samples missing | Historical context only, excluded from headline claims |

Hashes detect artifact changes; they do not establish that an experiment is independently replicated. Each source-hash map describes its measured revision. Some files have since changed, and not all historical revisions are available as Git commits.

## Common configuration

Apple M5, 16 GiB unified memory, macOS arm64, Metal; 4 CPU threads, batch 512, FP16 KV. The pinned llama.cpp build is b10938, commit `f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93`. Model and accepted template hashes are in the [report](README.md). GGUF file size (654,302,880 bytes) differs from measured weight buffers (633,495,552 bytes).

Model load and the initial warm prefix are excluded from the preparation experiments. Warmup and rotating-order details are preserved in each evidence file. These are small local trials, without randomized machine assignment, CPU isolation, or cross-device replication. Mac unified-memory RSS is not discrete GPU VRAM.

| Experiment | Workload / matched baseline | Samples per mode | KV allocation / sessions | Important exclusions |
| --- | --- | --- | --- | --- |
| E01 | Same 2048-token warm prefix, six 128-token appends; cached_scan vs explicit_delta; cold upper-bound control | 5 | 3328 tokens / 364 MiB / 2 | No HTTP/chat template/generation; initial prefix excluded |
| E01 stream | 512 new pretokenized IDs, 32-token arrivals; wait vs eager32 vs coalesced128, gaps 0/20 ms | 5 | Same | Arrival schedule simulated; source duration is 16×gap |
| E02 | Same token replay, 200 ms gap | 3 | Same | Historical benchmark source unrecorded |
| E03–04 | Context/chat/token/tool/parser/CLI functionality | Suite outcomes; capability probes individually n=1 | See per-run evidence | Scripted tool selection is not autonomous model success |
| E05 | Six tool-result appends; full cached transcript vs native checkpoint; 345/1225-token prefixes | 5 | 8192 / 896 MiB | Checkpoint replays 3 boundary tokens per round |
| E06 | Same chat fixture; preparation cache vs uncached checkpoint, plus two full-transcript controls | 5 | 8192 / 896 MiB | Warm verified template; not full generation TTFT |
| E07 | old_lifetimes vs early_release; 6 text sizes, 3 tool sizes in raw records including rejected inputs | 3 | 16384 / 1792 MiB / 9 | 9 distinct shapes: text 1024/4096/7168/14336/16384/65536 words, tools 16/128/512; memory/timing trials separate |
| E08 | Prior early-release request_json vs direct_messages | 3 | Same as E07 | Not the retained-all-temporaries baseline |
| E09 | normalized_json vs direct Jinja values + output gathering + bounded tokenizer scratch | 3 | Same as E07 | Combined optimization; cannot attribute savings to one component |
| E10 | Same evicted prefix/file: late restore vs asynchronous hint; three real-assembly cases and controlled 25/100/250 ms windows | 7 | 8192 / 896 MiB | Warm OS file cache; snapshot save excluded; no fsync |
| E11 | 6 cases × wait_all/coalesced/eager; complete semantic units, same final events/token counts | 7 | 8192 / 896 MiB / 4 | Model/538-token initial prefix excluded; no KV-file restore in this experiment |
| E12 | Two earlier HTTP repair probes | 1 each | Earlier HTTP configuration | Raw configs/traces stay private; protocol guards subsequently changed |
| E13 | Warm-prefill work-feature estimator: 63 calibration / 84 evaluation rows; fixed token/s, frozen and prequential online predictions on the same jobs | 7 per shape | 8192 / 896 MiB / 2 | Model load, prefix setup and shape warmup excluded; overhead separate; no scheduling change |
| E14 | Same-grid 63/84 jobs; original three predictors, raw and calibrated Roofline, same measured job | 7 per shape; probes 7 per primitive | 8192 / 896 MiB / 2 | Warm prefill only; two microprobe warmups; no held-out formula tuning or scheduler change |
| E15 | Same 63/84 jobs; eleven same-job predictions/ablations; original versus dependent-graph/FA rates and final FFN work | 7 per shape and per primitive/depth | 8192 / 896 MiB / 2 | Synthetic primitive payloads; one rate shape; no pure GPU/DRAM/frequency profiling; no scheduler change |
| E16–17 | Independent caps512/128, 63 calibration+147 evaluation jobs each, eight same-job frozen/online predictors; kernel/time interpolation diagnosis | 7 per shape; six widths/three contexts microprofile | 8192 / 896 MiB / 2 | Extra profiling cost, synthetic operator family; no GPU clocks/DRAM; E16 negative result preserved |
| E18 | Incomplete first frozen study; cap256 completed, cap64 setup rejected before measurements | 849 records | First cap256 only | Not formal accuracy control; all original rows retained |
| E19 | New caps256/64; interleaved equal-label sparse/diverse, extended/clipped table, old/weighted/residual fits and online baselines | 63 per calibration/cap;147 evaluations/cap; anchors3 per stage | 8192 / 896 MiB / 2 | 1162 native rows;294 offline references separate; no tuning on held-out labels |
| L01 | External-service capacity, marker-budget and memcpy observations | Original raw unavailable | Different historical setup | Reported-only, not mixed with local engine results |

E07 has six text sizes and three tool sizes, nine shapes in total. Successful and `FULL` capacity-rejection rows stay distinct; rejected inputs cannot establish usable model context length.

## Metric definitions

| Metric | Definition / unit |
| --- | --- |
| Median [min–max] | Descriptive statistics over original samples, per mode and workload; min/max are not confidence intervals |
| Frontend (E01) | Repeated text materialization, tokenization and/or prefix checking before evaluation; direct API only |
| Frontend (E05–06) | Full chat preparation including render/tokenize/guards/commit; six rounds per trial |
| Prepare wall (E07–09) | Warm repeated frontend preparation, separate runs from malloc sampling |
| Temporary heap | `max(0, sampled_heap_peak − heap_before)`; all-zone macOS malloc sampler every 200 µs plus phase probes |
| cxf bytes / token capacity | Allocator/accounted canonical storage, not total heap/RSS/KV |
| Logical / stored tokens | Logical references across sessions versus physical IDs retained in a shared block pool |
| Restore (E10) | Sequence-file read/native restore on owner thread; same live engine/session/revision |
| Actual overlap (E10) | Intersection of assembly/wait interval and measured preparation interval; not the nominal window |
| After-submit first token (E10) | First-token timestamp minus submission; includes remaining preparation and suffix decode |
| Total first token (E10) | First-token timestamp minus assembly start; used for end-to-end restoration-stage comparison |
| Total ready (E11) | Model-ready timestamp minus source start; full source + valid receipts + assistant header in KV |
| After-input ready (E11) | Model-ready timestamp minus final input/end timestamp |
| Prefill (E11) | Cumulative measured input-prefill execution wall time; not FLOPs, energy, or the total critical path |
| First token / output (E11) | Bounded preview callback; includes test-only independent full-tokenization oracle overhead |

`metrics.csv` uses bytes, ms, µs, tokens, counts or explicit scalar units and preserves experiment/dimension/source columns. Dimension `size` is a fixture size, not necessarily model token count. Absolute monotonic timestamps and nested phase probes remain in `raw-records.jsonl`, not the aggregate CSV. `record_index` is zero-based within the source evidence `rows` array. The 5191 records include 63 file timelines, metadata/status and 147 E13 calibration/evaluation records; three predictions per E13 evaluation row and five per E14 row and eleven per E15 row share one measured job.

E13 uses 3 nonnegative work coefficients, a 64-observation rolling window and range-based extrapolation warnings. Fixed token/s uses all 63 calibration samples, frozen uses no evaluation labels, and online always predicts before observing the current row. Calibration and evaluation token-size grids are disjoint; repeated online evaluation rows can learn from earlier rows. MAE/WAPE/MAPE and maximum errors stay distinct. Overhead is 10 repeated batches with 5000 predict / 200 observe calls per batch; reported µs are per call. Model/runtime/hardware/config fingerprints identify calibration applicability, not a universal hardware-only performance formula. See [D-COST](../design/cost-estimator-v1.md) for limits.

Medians of components need not add to the median total. A difference of medians is not the median paired difference: E11 paired results are retained separately in its original evidence. Run order rotates but pairs are not simultaneous. Do not claim statistical significance, p95/p99, a general stability improvement, or accumulate percentages across phases.

## E14 Roofline method

GEMM uses 2MNK FLOPs from actual GGUF Q/K/V/O/gate/up/down matrix shapes and Q8_0 storage bytes. Attention uses GQA dimensions (dk=dv=128 here), causal pairs including the diagonal, one KV pass per chunk and no materialized score matrix. The logits projection runs once per chunk, matching native cxf. Time sums per-group max(F/P, B/BW), not a global max. Norm/RoPE/activation, quantization instruction work and actual tiling/cache traffic are omitted; operand bytes are not measured DRAM traffic or a verified lower bound. See [D-COST](../design/cost-estimator-v1.md) for equations and primary references.

Same GGML/Metal Q8_0 GEMM K1024/N3072/M512, F16 GEMM K128/N4096/M512 and 64MiB copy provide effective synchronized wall-clock rates, each with 2 warmups and 7 retained samples. Copy counts both reads and writes. F16 GEMM is an imperfect proxy for fused attention; none is a peak hardware specification. Raw Roofline is retained even though it substantially overestimates. The calibrated variant fits linear time, attention time and decode-call count using exactly the same 63 labels and parameter count as the original frozen model; no evaluation labels. Online learns only after each prediction. New run rates enter the local Roofline calibration tag. Core estimator has no model loader, platform probing or automatic scheduling.

E14 contains 195 records, including 147 measured jobs, 21 primitive samples, 10 raw-estimate overhead rows, 10 original-estimator overhead rows and metadata/checks. Raw estimate overhead is one chunk at prefix2048/new128/batch512; 5000 calls in each of 10 batches. Calibrated predict/refit overhead was not separately measured. Both C unit suites, ASan/UBSan and default regression completed before inference timing. The 21 shape oracles passed. E13 remains a distinct historical run; lower E14 baseline error cannot be attributed to the new estimator because inference did not change. Current source hashes are in E14; refactoring shared fitting code does not retroactively update E13 hashes.

Rerun from the complete project with a matching local installation (current runner: macOS/Metal only):

```sh
python3 tools/bench_roofline_estimator.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-roofline
```

## E15 diagnosis method

E14 arithmetic is independently recomputed from its archived GGUF/rate/work fields for all147 rows. Agreement confirms old arithmetic, not the accuracy of its traffic or physical-work model. Pinned Qwen3 selects the requested output rows before the final FFN; new optional `last_layer_ffn_tokens=1` corrects this, zero retains legacy full-token FFN, and callers must recompile. Source findings/hashes are recorded in E15.

Rates use dependent graphs of depth1 and16, distinct per-stage weights/KV, two warmups and7 retained synchronous wall times. Q8 matmuls alternate K1024/N3072 and K3072/N1024; F16 alternates K128/N4096 and K4096/N128, M512. FA uses actual interleaved strides, FP16 KV/F32 Q/accumulation, Hq16/Hkv8, dk=dv128, prefix2048/new512 and causal mask. Dense n_kv_max is0, matching upstream; the first development probe mistakenly selected a sparse kernel and is excluded. Copy uses64MiB pseudorandom values, counts reads+writes; other arithmetic uses simple oracle-verifiable synthetic payloads. Extra work divided by the depth-median difference gives the rate. Nonpositive difference or overlapping observed depth ranges rejects it. Range separation is not a confidence or stability guarantee. Record wall rates and graph intercepts; none is a hardware peak or pure GPU timestamp.

Order is initial legacy probes, Q8/F16/FA/copy depth1/16, repeated exact legacy probes, then inference calibration/evaluation. Later legacy probes show order effects; clock/temperature are unmeasured, so no throttling attribution. New rates and policy freeze before model labels. Same63 calibration and84 evaluation grid as E13/E14; final FFN work, bandwidth, linear rate and attention rate have separate ablations. Full corrected calibration uses the same63 labels and three parameters as old frozen; old online predicts before learning each current label. Never sum ablation effects or treat multiple predictors as independent inference jobs.

E15 has278 records:147 measured jobs,42 isolated samples,56 depth samples,4 rate rows, graph/warm profile rows and the original metadata/calibration/overhead/check rows. Both C unit suites, ASan/UBSan and default regression finish before timing;21 shape oracles pass. Raw/calibrated prediction overhead uses5000 calls per batch; calibrated refit uses200 calls on a cloned calibration after evaluation,10 batches. Core inference is unchanged. Old evidence/source hashes remain historical; E15 identifies the current measured estimator.

The FFN fix worsens the rate-corrected raw MAE slightly, showing compensating errors. Full corrected raw still has54.856ms max error. A single rate shape does not cover small-batch vec kernels, padding/cache, omitted operators, contention or cold startup; DRAM traffic, pure GPU timing and GPU clocks remain unmeasured. No inference-speedup or broad stability claim.

```sh
python3 tools/bench_roofline_diagnose.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-roofline-diagnosis
```

## E16/E17 batch/context and shape method

See [D-COST current contract](../design/cost-estimator-v1.md#e17-当前形状估算契约与结果) for exact interpolation, ownership, validation and source limits; [per-cell CSV](data/cost-shape-errors.csv) gives all42 prefix×query×cap groups per run with eight modes, signed bias and actual median/min/max/MAD. Each experiment has916 raw records, including420 actual jobs (126 calibration+294 evaluation),336 shape probes and24 shape rates. Multiple predictors share each job; do not multiply inference samples by eight.

Both batch caps use separate calibration/window identities; allonline models see the same earlier labels, predict before observing current rows, and use64 samples. Frozen models use only63 calibration rows. Calibration is0/2048/6144×32/128/512×7. E16 evaluation is0/1024/4096×8/16/19/20/64/256/768×7; E17 changes to512/3072/5120×12/18/24/48/192/384/640×7 after diagnosing E16. E17 used E16 as development evidence, not as untouched validation. No tuning or rerun selection on E17 labels.

Shape knots are widths8/16/19/20/128/512 andcontexts0/2048/6144. Linear Q8 profiles use the alternating matrix family fromE15; FA uses actual interleaved layout, F32 Q/accumulation, FP16 KV, causal mask, dense hint0 and KV span padded to256. Each point usesdepth1/16,2 warmups+7 samples, distinct dependent-stage weight/KV buffers and arithmetic oracle; a nonpositive slope or overlapping depth ranges rejects it. Extra profiling precedes model labels. Kernel regions<=8/9..19/>=20 follow pinned source; route columns are inferred, not hardware counters. The table is960B and holds numbers only.

E16 interpolated inverse linear rate and then scaled token work, creating artificial time curvature; E17 interpolateswidth/rate service time before converting back. FA always interpolates time. Within-region interpolation and endpoint clamps produce explicit extrapolation flags. Calibration includes some later chunks beyond the6144 context endpoint; these are flagged, not silently treated as in-domain. Evaluation width12 is below the16/19 narrow-region endpoints and is also explicitly extrapolated. One shared table plus one numeric calibration is4080B; benchmark baseline copies cost additional memory.

Hand interpolation/kernel-boundary/chunk/extrapolation/atomicity units, ASan/UBSan and default regression finish before model timing. Each run passes60 fresh-KV shape oracles. Prefix setup, warmups, load and oracle work remain outside service time. Cap512 runs before128; cross-cap differences are not simultaneous pairs and cannot uniquely isolate chunk overhead. GPU time, clocks/temperature and actual DRAM traffic remain unmeasured. Overhead uses10 batches of5000 predictions and200 observations on a post-evaluation clone.

E16 wrapper missed the re import only after native success; metadata recovery used the original manifest and unchanged916 raw records without inference rerun. Its measurement runner hash and processor hash remain separate historical identities. E17 source hashes identify the current interpolation. Current runner can finalize a completed raw run once using --finalize-existing; it rejects an existing evidence file. Sources have evolved, so rerunning an old grid requires its measured revision for exact historical code.

```sh
python3 tools/bench_cost_shapes.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --new-grid --out build/recheck-cost-shapes-v2
```

## E18/E19 frozen calibration study

Current numerical contract and results are [D-COST E19](../design/cost-estimator-v1.md#e19-当前残差校准契约与验证). E17 is development evidence only: exact3-variable active-set NNLS reproduces the old fit; weighted/residual candidates informed the fixed method before E19. New caps256/64 use new prefixes1280/3328/5376 and query sizes10/15/21/72/176/352/672,7 repeats each. Sparse0/2048/6144×32/128/512 and nine diverse points each provide63 labels per cap; samples interleave per prefix. Expanded context7168 covers calibration chunk starts. Clipped-table control retains6144; all evaluation raw features agree exactly across the two tables.

Residual prediction is raw plus signed corrections for calls, tokens/512 and raw_attention_ms/100; weighted-RMS normalization, weight1/max(actual_ms,20), ridge.01 around zero correction, clamp final duration>=0. Same3 coefficients as old NNLS but different basis/objective/prior; no physical attribution of coefficients. State3632B, table960B, caller serialized, no heap/context. The same-basis weighted NNLS controls are offline, fitted strictly to calibration labels and stored with source_record_index, outside the native rows. They are legitimate same-job prediction controls, not new inference samples.

Anchors(0,32)/(2048,17)/(6144,512) each have3 repetitions before calibration, after calibration and after evaluation; all excluded from fitting. Native totals:252 calibration+294 evaluation+54 anchor jobs,420 shape microprobes/30 rates and base probes/metadata/etc=1162 records. Three stages describe phase variation, not hardware clock or temperature attribution. Sparse-initialized online baselines predict before each current label; all frozen methods remain frozen.

E18 first run preserves849 native records; cap256 finished39 shape oracles before cap64 initialization returned RANGE (defaultprefill_min128>batch64). No cap64 sample exists there. E19 changes only the fixture threshold to min(128,batch), preserving flush=true behavior and the frozen strategy; no accuracy-based selection. Sources/hashes for both stages are retained; old artifacts remain private except safe numerical evidence.

E19 residual/shape units, ASan/UBSan and default regression completed before measurement.78 fresh-KV workload shapes passed canonical/greedy/exact token/batch checks. Mathematical coefficient checks and training-only frozen predictions are recomputed offline. Extra profiling8.695s includes initialization/warmups, not each prediction. Overhead10 batches:5000 composed shape+residual predictions,200 residual refits on a post-evaluation clone. Full validation/training/anchor CSV are in this directory's data folder. New frozen calibration still regresses relative to raw at cap64; old18 evidence files are unchanged.

```sh
python3 tools/bench_frozen_calibration.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-frozen-calibration
```

## E11 boundary and resource rules

The source contains 16 immutable complete semantic units and one end frame. Arbitrary wire splits (≤7 bytes in the trial) test framing; they do not provide safe arbitrary BPE append into a still-open message. End is delivered immediately after the last payload at the same target deadline. Earlier `stream-final-20261030` added an extra EOF gap and is excluded; `stream-final3-20261030` supplies the official evidence.

Text has 701 new input tokens (1239 total); file cases have 619 (1157 total). All modes evaluate exactly these input counts. The callback performs a test-only full-tokenization oracle and emits at most 16 preview tokens. File processing is deployment-fixed `cc unit.c -o unit && ./unit` in version-specific directories, only after complete file_end; it does not execute untrusted arbitrary shell supplied by the stream.

Limits: frame 16 KiB, source payload 64 KiB, 128 events, 8 file versions, backlog 16, receipt 4 KiB. Old receipts remain queryable as stale; current-version receipts alone enter the final prompt. Cancellation prevents publication at native/callback boundaries; it does not forcibly interrupt a running native call. Correctness covers incomplete files, stale versions, cancellation, bounded backpressure, receipt feedback before end and cleanup.

## Recompute the publication

From repository root, Python standard library only:

```sh
python3 tools/build_benchmark_report.py --check
python3 tools/build_benchmark_report.py
python3 tools/build_benchmark_report.py --check --export build/cxf-benchmark-results-20261030.zip
```

`--check` verifies archived summaries against raw values, input-token/time-order invariants, paired E11 statistics, generated reports/CSV, local release links, SHA manifest and scoped privacy patterns. It does not rerun model correctness. `--refresh-inventory` explicitly refreshes the local metadata inventory; ordinary rebuilds preserve the frozen inventory even on machines without `build/` artifacts.

For the vector charts, install/use ReportLab in a separate environment, then run `python3 tools/render_benchmark_figures.py`. PNG previews use macOS `sips`; SVG masters are standard ReportLab charts. Rebuilding charts requires regenerating the manifest afterwards. PNG rendering can differ across OS/font versions; recorded SVG/PNG hashes describe the shipped files.

## Rerun model experiments

Use your own matching SDK, runtime and model paths; no private endpoints or credentials are required. The following are current runner commands for a **new** trial, not a promise of byte-identical historical reruns. Build outputs are private/untracked; never replace an old evidence file with new measurements.

```sh
# shell variables point to your matching local installation
python3 tools/bench_llama_context.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --repeats 5 --out build/recheck-direct
python3 tools/bench_llama_context.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --repeats 3 --stream-gap-ms 200 --stream-only --out build/recheck-slow
python3 tools/build_agent_native.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --test --test-long-context --out build/recheck-native
python3 tools/build_agent_native.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --bench-chat --repeats 5 --out build/recheck-chat
python3 tools/build_agent_native.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --audit-context --audit-kv-tokens 16384 --out build/recheck-memory
python3 tools/build_agent_native.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --test-kv-worker --bench-kv-worker --repeats 7 --out build/recheck-kv
python3 tools/build_agent_native.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --test-stream --bench-stream --repeats 7 --out build/recheck-stream
python3 tools/build_agent_native.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --test-stream --test-kv-worker --test-long-context --sanitize --out build/recheck-sanitized
make test
```

Current runners include multiple comparison controls. E05/E07/E08 are earlier stages; exact historical paths require their recorded source revisions. No upstream headers/libraries or model weights are redistributed. Native Windows/CUDA, cold SSD, actual cloud transport, automatic agentctl integration, and broad model capability remain future acceptance work.

## E20 scalar residual Kalman (2026-10-31)

The optional `cost_kalman.h` layer stores bias, posterior variance, Q and profile/count in40 bytes, with no heap or token/KV storage. It uses a scalar random walk residual: observation=actual−unfiltered_base. Prediction is read-only and adds Q once provisionally; only an accepted nonzero observation commits that advance. Observe uses the original base and the same R, never the already corrected prediction. Covariance updates use Joseph form. Failed/cancelled work is excluded; changed profiles need separate/reset state. Q is per observation, not per elapsed second.

The strategy was written in D-COST before implementation. Both caps256/64 reuse E19 sparse/diverse training and the extended shape microtable. Evaluation changes to prefixes1792/3840/5504 and new tokens11/18/26/88/208/400/688,7 repeats per cell. All294 evaluation tasks retain raw, frozen residual/diverse and shape-online base predictions.78 fresh-KV workload shapes check canonical tokens, greedy and batch counts independently. No model or scheduler algorithm changes.

Noise comes only from the nine diverse calibration groups per cap, each with7 labels: Rconstant=max(.25ms²,median sample variance). Fit nonnegative c0/c1 by ordinary NNLS to group variance against [1,(group_mean_actual/100)²]; Rscaled(base)=max(.25,c0+c1*(base/100)²). Set Q=.01Rconstant, alpha=(sqrt(.01²+4*.01)−.01)/2, P0=alpha*Rconstant, bias0. These choices precede evaluation; no evaluation tuning or rerun selection. Fixed R with this steady-state initialization equals EWMA(alpha), checked in C and independent Python replay.

The C filter replayer consumes fresh native measurements in their original chronological order within each cap/base. All layers predict before seeing the current actual label; only then update. No filter warmup uses calibration residuals. Fixed/scaled Kalman and EWMA share the same past labels; the shape-online base also has its own pre-existing rolling fit.882 indexed layer traces refer to294 original evaluation jobs and are separate from1162 native records, so the combined raw-record count does not triple the inference samples. Layer overhead is CPU-only,10 batches of50000 predictions/10000 updates, measured separately from native timing.

Report MAE/RMSE/max/signed bias/WAPE, first14 cold-state errors, all42 cells ×3 bases ×4 modes, and normalized innovation mean/SD/skew/excess-kurtosis/lag1. Coverage of ±1.96sqrt(Pprior+R) is descriptive; noise need not be Gaussian, independent or unbiased, and this is not a validated95% guarantee. Fixed Kalman adds no accuracy over equivalent EWMA; scaled R may still regress. This is numerical prequential replay, not a live Agent scheduling speedup. Native/CPU overhead source and runtime hashes are archived; unit Joseph/gain/EWMA/step/spike/atomicity, ASan/UBSan and full default regression precede GPU timing.

```sh
python3 tools/bench_kalman_cost.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-kalman
```

## E21 real tool windows and simple EWMA

The optional Native tool host is used by an explicit `agentctl-native` test.run wrapper and by the measured fixture. It owns one existing-style KV worker; Native borrows that same engine on its owner thread. One serial tool and at most one preparation thread run. No second model/context or persistent transcript is created by this module. The test oracle deliberately keeps reference IDs outside the production path; this trial is not a whole-process memory audit.

Seven modes: resident; recompute late/immediate/timed; private snapshot restore late/immediate/timed. Resident is the normal warm baseline. Recompute explicitly evicts KV while preserving canonical tokens. Restore actually saves a same-live-session checkpoint before eviction; save/checkpoint/eviction costs are charged to the task. Snapshots are removed after each call, with a1GiB budget. Physical FP16 KV allocation stays896MiB, OS file cache is warm, and no PCIe/cold-SSD claim is supported on unified memory.

Two history fixtures (128/2048 repeated words; actual token counts recorded), two actual tool workflows,7 task replicates per mode/case,3 measured calls per task. Read invokes real fs.read. Compile/test invokes a deployment-fixed C compiler plus a real deterministic compute/test executable, sees a failed check, writes an actual complete correction using fs.write_apply, then sees two passes. No sleep creates a performance window. Test actions are selected deterministically because model autonomy is a separate question. CLI smoke probing with the0.6B model is separate from performance. Intentional test failure is a valid receipt, not a preparation failure.

Each operation/case first gets3 actual calibration tasks. All policies start with the same median tool duration and preparation ms/token for their operation; keyed slots isolate modes/steps. Subsequent labels update simple EWMA with alpha=.09512492197250393. Delayed start=max(0,estimated_tool_ms−prefix_tokens×estimated_prepare_ms_per_token−5ms). Unknown estimates dispatch immediately; tool completion wakes a pending timer early. Evaluation labels affect future observations only. Mode order rotates by replicate; all negative paired differences remain, with no best-run selection or evaluation retuning.

After-tool latency includes the remaining prefix work, cleanup, real receipt assembly, full template rendering/guard, tokenization, suffix prefill and first greedy. Three-call task time additionally includes checkpoint/save/eviction, actual tools and correction/intermediate preparation. Initial history construction/prefill, model load and calibration are excluded and recorded. Independent full-upstream-render/tokenization/fresh-KV greedy references (12 case/step references) validate every exact canonical sequence and first token. Oracle validation occurs after each first-token timestamp; the first two oracle CPU/GPU durations are subtracted from raw task wall time, both values retained. No generation of a full answer is timed.

The931 native records comprise108 calibration call timings+36 calibration task timings,588 evaluation call timings+196 evaluation task timings, and3 metadata/correctness/closure records. Per-call metrics are correlated parts of a task, not588 independent full tasks. Pair comparisons align by replicate within each case and operation; observed min/max/sign counts are descriptive, not confidence or p95/p99. Token/receipt hashes and source/runtime hashes are public; raw prompts, process logs and private snapshots are excluded. EWMA predictions, prior-label counts, time differences/overlap and summed task metrics are recomputed offline by the report checker.

Qualification precedes timing: borrowed-engine survival and close, timer/in-flight/ready cancellation and rollback, environment change rebuild, key capacity, actual tool error/output capacity behavior, Native/14K/KV/Stream regression, ASan/UBSan and default tests. Only a serial Native test.run integration is delivered; general intent epochs, private candidate ADOPT, multi-consumer fairness, unique KV free-space accounting, asynchronous cold startup and real cloud SSE remain future D-PREP slices.

```sh
python3 tools/bench_tool_prepare.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-tool-prepare
python3 tools/build_agent_native.py --test-tool-prepare --sanitize --out build/recheck-tool-prepare-sanitized
```

E21 interpretation: long-history timed recomputation reduces after-tool wait sum1759.905→631.885ms; timed restore242.040→150.610ms. Immediate restore exposes less wait than timed but holds the ready prefix longer. Always-resident KV remains fastest in complete task time; fast reads have essentially no overlap window. Native restore and total preparation must be distinguished: immediate restoration adds roughly282–293ms outside the native restore call across three tools. Queue/fork/wakeup were not independently emitted by this collector, so that residual remains unattributed; it is not evidence of disk/bus bandwidth loss. The component CSV preserves it without new inference samples. The production0.6B CLI smoke probe emitted bare JSON and executed no tool; a separate compile-time deterministic Native-parser action harness validated real CLI/registry/AgentStore routing and exactly one real test process under sanitizers.

E21 `tools_per_task` and task-row `calls` count the three measured wrapped invocations. Compile/test tasks additionally execute one actual fs.write_apply; its cost and following intermediate Native preparation are included in complete task time (`inter_tool_ms`), while it is not an extra after-tool latency sample. The controlled action source does not infer a repair autonomously.

The actual CLI routing can be checked separately from model generation:

```sh
python3 tools/build_agent_native.py --test-tool-prepare-cli --sanitize --out build/recheck-tool-cli
python3 tools/test_tool_prepare_cli.py --scripted-actions --binary build/recheck-tool-cli/test-tool-prepare-ctl --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-tool-cli-run
```

## E22 attribution and E23 spawn/progress controls

E22 is observation-only:547 records (96 calibration,448 evaluation,3 status), resident/restore-late/immediate/timed, original128/2048 words and30M compute iterations. New trace timestamps partition preparation into admission, worker queue, before-native verification, native restore+sync, ready tail, finish queue/owner/return and coordinator tail. Their sum equals full preparation per record. Parent process trace records the fork-call span, first parent-read output, reap and return; no observer executes in the child. On Darwin, C trace uses CLOCK_MONOTONIC_RAW to match libc++ steady_clock; ordinary CLOCK_MONOTONIC absolute values are not interchangeable. Old E21 times were internally C++ steady_clock and remain unchanged.

For an observed call, signed ready lateness equals `(tool_hat−tool_actual)+(prepare_actual−prepare_hat)−margin+dispatch_offset+clamp`; clamp accounts for capped dispatch. Exposed prefix wait is its positive part and cannot be inferred from a near-zero signed mean. Post-prefix wait includes final real receipt/suffix work. The E21 audit references original row indices, adds no native inference samples, and does not retrospectively assign unrecorded phases.

E22 locates immediate extra wall time primarily before native restore, overlapping fork, while queue/finish are small. This is not a measurement of an internal libc lock, GPU frequency or actual memory/disk bandwidth. The subsequent E23 launch-method control tests the practical cause without changing the KV format or upstream kernel.

E23 is a separately frozen new fixture:320/1792 history words,25M compute iterations, seven modes (spawn resident; fork/spawn × immediate/timed/progress),7 repeats,979 records (192 calibration,784 evaluation,3 status). Each backend/state/case uses3 complete calibration tasks. All policies of one backend get identical median initial labels; post-spawn phase labels come from those same tasks. Then only each mode's previous complete observations update EWMA(alpha=.0951249). Margin remains5ms. Tool command/cwd/env/stdio/process-group/timeout and the actual repair are unchanged; a failed spawn does not retry via fork. macOS26+ uses standard posix_spawn addchdir; older macOS/Linux retain fork pending acceptance.

Progress observes only the current epoch's parent spawn-return event and predicts end=that observed event + prior EWMA(after-spawn duration). Dispatch=max(event,end−prior_prepare−5ms), on an absolute raw-monotonic deadline. Unknown remaining cost starts at the event; no event starts after tool completion. Old/stale/duplicate/future/out-of-range progress is rejected, and cancel/cleanup obey the same owner and acceptance boundary. The Native CLI can opt into --tool-prepare progress; original timed remains default.

The full ablation retains all policy/backend cases. Paired wait/holding/task differences align replicate IDs. `both_wait_and_hold_lower_pairs` requires both strictly lower in a pair; ties are not wins. Medians of paired differences differ from subtracting independently computed group medians. In the spawn/timed→progress comparison, short/long paired wait savings3.334/8.243ms contrast with holding savings−2.180/+0.089ms, joint wins2/7 and4/7, and long task saving−15.058ms. This does not support a stable Pareto improvement or a new default. Compiler remaining time drifts; final suffix prefill remains roughly28–38ms group mean per call in spawn cases.

All signed errors, mean/median/ranges, full stage partitions and negative pairs are in restore-estimate-audit / restore-stages / restore-stage-summary / restore-control-pairs / restore-task-summary CSV. Derived views reference native rows and are not added inference calls. Opaque epoch/key identifiers remain in raw records and are not averaged as performance metrics. Two rounds each use12 independent full-template/token/fresh-KV references, checking408/732 timed calls. Three measured wrapped calls plus the actual correction write contribute to each compiler task; initial model/history/calibration and oracle costs are excluded and recorded as before. Ready-prefix early holding is not a full cell-occupancy integral or physical KV-buffer release.

Qualification precedes performance: progress epoch/duplicate/bounds/cancel, tool once/capacity/process-group timeout, Native/14K/KV/Stream, ASan/UBSan and actual deterministic CLI routing. These remain M5/Metal/Qwen0.6B warm-OS-cache measurements with scripted action selection; no Windows/CUDA/cold-SSD/cloud/model-autonomy improvement claim. E23 measured source is additionally preserved privately with its hashes; source/build artifacts are excluded from the public results ZIP.

```sh
python3 tools/bench_restore_timing.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-restore-timing
python3 tools/bench_restore_balance.py --sdk "$CXF_SDK" --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-restore-balance
python3 tools/build_agent_native.py --test-tool-balance --test-tool-prepare-cli --test-kv-worker --test-stream --test-long-context --sanitize --out build/recheck-restore-qualified
python3 tools/test_tool_prepare_cli.py --scripted-actions --policy progress --binary build/recheck-restore-qualified/test-tool-prepare-ctl --runtime "$CXF_RUNTIME" --model "$CXF_MODEL" --out build/recheck-restore-cli
```

## E24 complete-task attribution and early snapshot cleanup

E24 first audits all14 E23 spawn/timed→progress compiler pairs without changing E23. Source hash and task/call indices are retained; these are derived references, not14 new native samples. At each task, task_ms = sum(pre-tool) + sum(tool_ms) + sum(post-tool-first) + inter_tool_ms + bookkeeping_ms. The residual includes measured collector/loop/owner-return gaps after excluding the first two oracle durations; it is not all production scheduler cost. The source pair corresponding to the15.058ms median is decomposed additively. Component medians cannot be summed.

New validation freezes512/2304 history words,18M rotate/xor iterations, affine repair checked at two inputs (calc(3)=7,calc(9)=19), actual compile FAIL→write→PASS→PASS and real fast read. It uses spawn throughout, five controls: resident, timed/no-event, timed/event, progress/return-cleanup, progress/early-cleanup. Per state/case three complete calibration tasks precede seven evaluation tasks per mode; every mode has independent keys and the same initial state labels. Mode order rotates by rep. Alpha=.09512492197250393 and margin5ms are unchanged; evaluation labels do not tune policy.659 native records =96 calibration +560 evaluation +3 status;492 call rows (72 calibration,420 evaluation),164 complete task rows. Twelve independent fresh-KV reference prompts validate every call's canonical token and greedy result.

Report fields add preparer thread creation start/end, actual tool-function entry, callback start/end, early-drop start/end and both cleanup return codes. Old tool_start remains unchanged, so progress's thread-creation interval inside that old tool clock is visible rather than silently redefined. Callback timing surrounds the actual parent progress API (including its checks, mutex and notify); it does not capture indirect system contention. Timed/no-event measures the complete observation pathway under the same scheduling algorithm, but seven serial repeats cannot isolate all cache/frequency/OS load effects. Tool wall time includes shell/compiler/compute/reaping and any interference; save before the current event cannot be its direct callback cost.

release_snapshot_early is optional/default false. After finish drains the restore ticket, the same preparation thread drops the no-longer-needed private snapshot. Prefix-ready remains the device-ready timestamp, not cleanup completion. Caller joins cleanup before return; tool completion/cancellation/exception and normal fallback cleanup keep once-only execution and ownership. A failed early drop retains the handle for the return cleanup retry and both results remain observable. This is not an unbounded background queue. Exposed deletion = sum(max(0,drop_end−max(drop_start,tool_end))) across early/return attempts; it measures deletion service after tool completion, not the entire join or disk occupancy integral. No shrinking of preallocated physical KV is implied. CLI opts in with --tool-snapshot-release early; default return/timed remains.

All pre-tool save/evict, repair, final rendering/prefill, greedy and cleanup remain in complete task cost. Initial history/load/calibration and measured oracle durations remain separately recorded. Every paired negative is retained. Attribution tables, pairwise results, source snapshots/hashes and functional qualification are separate. The E24 runner is tools/bench_tool_taskcost.py with the same --runtime/--model/--out arguments as E23; choose a fresh output directory. ASan/UBSan, early-release cancellation before/during/after native work, tool exception, snapshot budget reuse across tasks, Native/14K/KV/Stream, default regression and deterministic CLI actual process once are completed before unsanitized timing. Warm OS cache, one M5/Metal/model, no Windows/CUDA/cold-SSD or autonomous-model acceptance.

## E25 unlink / last-close resource isolation

This diagnostic keeps E24's short512-word/18M affine-repair workload and separates trusted compiler/run child phases. It is not a cross-run speedup versus E24: the small C driver and sparse resource observations add common overhead. Five controls (resident, restore-late, progress-return, progress-early, progress-unlink-hold), three calibration tasks per state, ten evaluation tasks per mode, three real tools per task. Forward/reverse cyclic Latin order puts each mode in each position twice.227 native records:24 calibration (18 calls+6 tasks),200 evaluation (150 calls+50 tasks),3 status. Three independent fresh-KV references validate168 call rows. Fixed alpha/margin, same state calibration medians, mode-local past observations only. Actual correction write and intermediate prepare remain charged.

The hold control opens+unlinks after restore finish, retaining an owner-only fd until tool completion. Its slot and disk budget remain charged until last close. This distinguishes unlink metadata from last-reference release; see [Apple unlink](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/unlink.2.html). It does not force exact timing of asynchronous kernel reclamation. Early/full versus early/hold may differ in descriptor-opening cost as well; direct operation timings remain recorded.

The fixed benchmark C driver spawns cc with the original arguments, then the actual check binary, using [wait4](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/wait4.2.html) CPU/resource totals including waited descendants. It writes numeric private phase metrics without altering stdout/test receipts; parsing is charged after the tool. Compile/run clocks are Darwin MONOTONIC_RAW, matching the parent steady clock. User/system CPU, fault counts, IO operations and context switches are separate from wall time. A parallel compiler's CPU can exceed wall time; their difference is not a pure IO duration.

Optional parent probes bracket tools and both deletion stages: getrusage SELF, Mach task resident/physical footprint gauges, and global VM pagein/out, compression/decompression, swapin/out. Gauges can decrease; global deltas include other processes and cannot be assigned exclusively to deletion. [Apple getrusage](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/getrusage.2.html) notes cache-served IO is not counted as new filesystem input/output, so zero IO counters do not prove no filesystem CPU or cache/memory contention. Units are operations/pages/bytes as named, not inferred SSD bandwidth. No ru_maxrss unit assumption is used. Resource-sampling wall cost is included rather than subtracted.

All source/runtime hashes and a private measured-source snapshot identify the diagnostic revision. Tool/Native cancellation, live-ticket unlink rejection, retained slot/budget accounting, duplicate hold/stale recovery, last close, worker-close cleanup, ASan/UBSan, Native14K/KV/Stream, default regression and real CLI tool-once precede unsanitized timing. Old evidence and every negative new pair remain. Snapshot necessity is policy dependent: normal resident does no save/restore; current restore files are same-live-engine only, not cold restart or universal per-tool overhead.

## E26 first-executable execution and incremental recipe

E25 located a large non-CPU interval in actual check launch/reaping. E26 freezes new768-word/12M tasks with calc(x)=3*x−2 at inputs3 and9. Five modes (resident always-build; progress return/early/hold always-build; resident incremental),3 calibration tasks per state,7 evaluation tasks per mode, rotating order.167 native records:24 calibration (18 calls+6 tasks),140 evaluation (105 calls+35 tasks),3 status. Three independent fresh-KV references check123 call rows. Mach/parent resource probes are disabled; child wait4 and private numeric phase labels remain charged common work.

The check records CLOCK_MONOTONIC_RAW on entry into main and after the actual calculation. Driver timestamps cover spawn start/return and wait4 completion. First-run wall = pre-main + compute + exit-tail per sample. Spawn-call duration is contained in pre-main and not added to it. A child can enter main before the parent resumes, so bounds assert spawn-end and main separately, without an unconditional cross-order. Every measured compute interval exceeds.5ms, confirming the actual loop is inside these boundaries on this pinned compiler/build. No conclusion is made about a specific loader/security subsystem.

Each test tool executes the same binary twice. The second run's stdout is redirected to/dev/null and status must match first; both executions are charged, including FAIL. This gives within-call first-versus-repeat launch control without recompilation between them. There are246 actual check executions across123 calls, including calibration. Incremental mode checks source mtimes/executable availability with fixed trusted filenames; each trial deletes the binary first. Step0 compiles, step1 performs the real correction then compiles, step2 reuses unchanged artifact. All tests still run twice per call. This is an explicit benchmark/deployment recipe, not an automatic cxf build cache or altered model permissions. No user test command is silently rewritten.

Launch strata separate98 evaluation calls with a new artifact from7 incremental reused calls, and their paired reruns. These are correlated stage observations of35 evaluation tasks, not98 independent end-to-end trials. E26 compares seven paired complete tasks, preserving all negatives and their indexed sources. Fixed EWMA/margin and past-only seeds remain; there is no retuning on held-out evaluation. Repeated execution adds work, so E25 and E26 task times are not subtracted as speedup. E24 lacks child-entry measurements; its old313ms regression is retained without retroactive kernel attribution.

E26's driver/workload/main boundaries, matching double status, real correction/rebuild and unchanged-source reuse passed ASan/UBSan. Production worker/Native/tool-host hashes match the earlier E25 full Native14K/KV/Stream/default/CLI acceptance, explicitly reused rather than described as rerun. Exact source snapshots are private and hashes public. Sources, workload and default-policy limitations remain distinct from the incremental-workflow result.

## E27 resident Native six-call flow

E27 returns to ordinary resident KV. Two modes use the same single-owner Native and template cache: directly execute original tools, or wrap them with AgentToolPrepare resident/timed. There is no save/forced eviction/restore/speculative preparation.512/3072-word history,7 tasks/mode/history, rotating order. Six actual calls per task: read config, test FAIL, write correction, test PASS, read back, test PASS. Native prepares actual receipts and samples first greedy after each call.199 records =168 calls+28 complete tasks+3 status;12 independent fresh-KV references validate every call. Evaluated prefix is checked before/after tools and no.kv files are created. Both modes evaluate397 new tokens/task, with existing history retained. Full prompt-token sums are work accounting, not timings against a cleared-KV baseline.

The same fixed prebuilt helper validates configuration; task timing never recompiles it or changes build commands. Its first-execution and warm timing are recorded outside tasks, as are model load/initial history. No evaluation labels tune policy. Lazy GPU variants may still initialize in early measured calls; all repeats and ranges stay visible. Task starts at first tool entry and ends at the sixth first-greedy sample. Per-call full-token/fresh-reference oracle work follows first greedy; first five intervals are subtracted from raw task wall, while the last is after task end. Both raw wall/exclusion and common collector bookkeeping remain recorded. Tools, correction, final suffix and wrapper costs are charged. Scripted tool choices measure execution/compatibility, not model autonomous repair.

## E28 resident streaming with an actual producer

E28 uses the existing exclusive-worker Stream API with1024-word resident history, tools empty. A prebuilt C process reads12 complete report units from a file, performs0 or40M actual iterations per unit, and flushes NDJSON immediately. Each unit is an immutable independent message, not an arbitrary cloud token fragment. Payload80/240 words×0/40M CPU work×wait_all/coalesced/eager×7 tasks =84 complete timing records;87 total with metadata/correctness/close.4 independent fresh references validate final token IDs/greedy. Mode order rotates by rep, batch512/min128, no synthetic sleep or network gap, end immediately after final payload. Same command/content/CPU work within a scenario; no snapshots, forced evictions or build optimization.

Capture producer start/spawn/reap and CPU, per-unit produced/received timestamps, actual input-end/model-ready/first-greedy, cumulative render/tokenize/prefill, input tokens/decode calls, backlog/backpressure. Task first-token time starts before producer launch. After-input waiting is separate. Complete task includes normal Stream close and common bookkeeping: task_complete_ms = task_complete_wall_ms − measured post-first-token oracle_ms. The first greedy is sampled before canonical/full-token checks. Fresh reference prefill runs after normal Stream close, so it neither requires a second simultaneous large KV nor pollutes TTFT/complete task; fresh_reference_ms is separately recorded. Model/initial-history and recorded helper cold/warm setup are excluded, not passed off as algorithm speedup. Producer/GPU contention and extra small batches remain charged.

The initial sanitizer collector attempted a fresh reference while the large receiving KV was still live, exceeding the shared8192 pool after9 completed sanitizer tasks. The failed artifacts/hashes are retained as a validation setup failure and excluded from performance. Moving the oracle after normal close changes no workload, capacity or active-task eviction policy. Final collector ASan passes; production Native/Stream code is unchanged from the full Native14K/existing Stream qualification, with shared source hashes checked; default regressions pass. Production defaults/APIs remain unchanged.

CPU work affects the emitted numeric digest:0/40M cases have1126/1222 new tokens at80 words and3046/3142 at240 words. Only within-scenario mode comparisons are controlled. Do not subtract CPU regimes or E27/E28/E26 runs from each other, or sum independent median stage differences. Seven pairs do not establish tail latency or energy/FLOP savings. All burst negatives, producer slowdowns, extra execution and indexed arrivals remain in the CSV/evidence. These are real local-process semantic-unit timings, not vendor cloud SSE, automatic agentctl routing, combined Native/Stream ownership or autonomous-model quality results.

## E29 actual agentctl output prefill (2026-10-31)

Actual `agentctl` REPL/parser/registry/AgentStore/test.run, resident Native session. The test harness only substitutes model **choices** with three Native-parser test calls then DONE; four real template/prefill/first-greedy operations run per task. Each tool executes the same prebuilt helper once, eight plain lines at32/56 words,0/40M rotate/xor iterations per line, no sleeps/builds. One REPL/model process switches off/on in rotating order. Each case/mode has one complete warmup followed by7 evaluation tasks:64 tasks total,8 warmup,56 evaluated,192 tool calls (168 evaluated).515 native rows =256 model-step +192 tool +64 task +3 status. First helper execution and warm execution are outside task timers and recorded.

Both explicit modes use identical body-first/status-tail receipts and identical input LF normalization. Legacy CLI without the flag is unchanged. Stdout/stderr retains at most4096 bytes, latest-only coalescing at512 new bytes, prefill budget512/min128/non-final flush=false. Same canonical session, old verified checkpoint remains resident; final full render/prefix hash and bounded suffix LCP validate adoption. No candidate fork, snapshot, eviction or restore; physical8192-token KV remains896MiB. Queue/worker copies and suffix tokenization are bounded scratch, not a second full history. There is no measured RSS win.

Task wall is the actual CLI tick loop through tools, receipt assembly, Native preparation/first greedy/actions, owner coordination and numeric instrumentation. Per-task ordinary session reset/admission, model load and helper first-exec warmup are excluded. Independent full template/tokenizer oracle runs after each sampled first token; its exact measured cost is subtracted from task wall, with raw wall and exclusions retained. Four oracles per task,256 total, are correctness checks rather than independent latency samples.13-case unit acceptance additionally checks fresh-KV greedy, UTF8/BPE/empty/truncated/NUL output, nonzero exit, timeout, capacity-before-execution, cancel/drain/reset, changed environment and legacy receipts. ASan CLI16 tasks and Native14357-token/original Stream/default C/HTTP regressions precede performance. Precompiled upstream libraries are uninstrumented.

CSV keeps all phase times, join, adopted/discarded/replayed tokens and paired differences. Positive saving = off−on. Paired medians must not be reconstructed by summing separate medians.32/56-word CPU-paced task savings95.254/183.960ms (7/7 each); burst−43.004/−20.590ms (0/7 and2/7). Added prefill execution46.853–169.079ms per three-tool task, and paced tool wall increases21.597/97.364ms. Large burst join time is mostly actual unfinished prefill, not evidence of pure scheduling overhead. More BPE-tail evaluations (median1–3/task) and repeated suffix tokenization are charged. These measurements do not identify a GPU kernel/frequency cause for the whole execution difference. No threshold tuning on evaluation; no change to default off behavior.

Initial qualification artifacts retain a sandbox Metal failure and a CLI collector assertion (executed includes4 model steps plus3 tools). The initial REPL also revealed first-user trailing LF invalidation; both final modes normalize before all timing. Single production0.6B probe returns Native format error rc7 with zero actual tools; keep this ability failure separate from the fixed-choice execution-chain test. Full stdout/private logs and measured-source ZIP remain local; public evidence has safe hashes/numbers. E29 does not claim full autonomous generation latency, cloud SSE, general tools/multi-consumer policy, Windows/CUDA or E26 build savings.

```sh
# Full source checkout and matching pinned SDK/runtime/model are needed for rerun.
python3 tools/build_agent_native.py --build-tool-output-cli --out build/tool-output-rerun
python3 tools/bench_tool_output.py --out build/tool-output-rerun --runtime /path/to/runtime --model /path/to/model.gguf
# Correctness first, separately from performance:
python3 tools/build_agent_native.py --test-tool-output --test-long-context --test-stream --sanitize --out build/output-qualification-rerun
python3 tools/bench_tool_output.py --out build/output-qualification-rerun --runtime /path/to/runtime --model /path/to/model.gguf --repeats 1 --correctness-only
```

## E30 observation gate and new workload

Same actual CLI collector as E29, with40/48 words per line and0/30M actual iterations per line. One warmup then7 off/on pairs per cell,515 rows. Freeze10ms first-output observation before evaluation; skip queued work after completion. ASan unit13 cases and16 actual CLI tasks precede unsanitized timing. Default C path and Native core are unchanged; E29 full regressions remain historical validation, not rerun claims. Measured source archive and runtime hashes retained. Full task, prefill, frontend, join and wrapper-minus-join reported; last quantity includes owner/setup work and cannot be called pure thread overhead. No tokenizer-only or thread-only ablation; different E29 workload precludes causal cross-version subtraction. Negative pairs are retained, no evaluation tuning.

## E31/E32 matched isolation and growth gate

E31:40/48 words and0/30M iterations per line, five modes off/old/on/thread/token. Same binary and producer, rotating modes per replicate,1 warmup +7 evaluated tasks/cell;160 tasks/1283 rows (20 warmup,140 evaluation). old reproduces E29 queue processing; on retains E30 first10ms wait and completion cutoff. thread processes the old queue and owner no-op; token adds suffix construction and tokenization without canonical/KV mutation. Effects on the whole task include interference and scheduling, so paired medians cannot be summed or named pure creation/tokenizer costs. ASan13 unit cases and40 real CLI tasks passed before timing.

E32:freeze progress gate after E31 diagnosis,36/52 words and0/25M iterations; off/on/progress each1 warmup+7 eval;96 tasks/771 rows (12 warmup,84 eval). Requires an output callback after at least10ms from first nonempty output, never a timer alone or final callback.512-byte coalescing and finished-tool queue cutoff remain. ASan13 unit cases and24 CLI tasks precede timing. Independent final tokens, receipts and greedy are identical for all modes; no evaluation tuning. Tools remain real, model choices scripted. Native core/previous Stream checks are historical unless explicitly rerun.

The exact E30 worst pair is retained:54.902ms regression=14.659ms additional tool wall+41.046ms post-tool wait plus a small remaining difference. Extra prefill37.933ms, streaming frontend0.918ms. Its third call had only one full-body observation and the final callback yet evaluated452 speculative tokens; timer expiration can therefore start useless burst work while the executor still waits for process reaping. Source uses10ms polling after EOF. This is a coordination race, not evidence that the repeated tokenizer took55ms. No OS scheduler/GPU-frequency trace was captured.

Offline matched contrasts are recomputed by `analyze_output_isolation.py`; exact source archives for both revisions are private. E31/E32 raw stages are also indexed in `data/tool-output-isolation.csv`. All old evidence remains immutable. Current full-task raw wall/oracle exclusions, identical command, no build optimization and resident KV definitions follow E29. No physical KV shrink or autonomous0.6B capability claim.

## E33/E34 · producer、回收与线程归因

E33在36/52词、0/2500万循环的同负载下轮换off/on/progress/thread，各1预热＋7评价，1027记录。E34冻结后换44/50词、0/2000万循环，比较off/on/progress及各自的`-event`版本，各1预热＋7评价，1539记录。全部为实际agentctl/registry/AgentStore/test.run与Native prepare/首token；模型动作固定，不是0.6B自主任务能力分数。模型常驻，不保存或逐出KV。

新增parent单调时钟：spawn、首次输出、EOF、waitpid回收、实际EOF等待、非最终输出回调、owner排队与执行。producer以同源CLOCK_MONOTONIC_RAW记录main开始、首次/末次flush、main结束；CLOCK_PROCESS_CPUTIME_ID记录自身CPU。数值sidecar在main结束时间戳之后写入，所有组相同；因此`after_producer_ms`含观测文件IO、进程退出、管道排空与父调度，不能视为纯OS退出开销。工具墙钟精确拆成启动至main、producer墙钟和main结束至工具返回；每条任务校验三部分之和。CPU与墙钟之差只描述非CPU时间，不把它直接称作IO；时钟量化可有微小负值，保留原值。

`eof_poll_ms`在原策略指10ms poll的实际等待；在event模式指EOF退出等待，包括kqueue等待或失败后的poll回退，名称为历史兼容保留。每次等待仍有10ms上限以检查timeout。macOS收到EOF且child未reap才惰性创建kqueue/NOTE_EXIT，waitpid仍是唯一回收者；无事件能力平台保持原poll，未做Windows/CUDA验收。默认策略未切换。

配对以同case、rep对齐，报告baseline−candidate，正数为节省；独立分量中位数不能相加重建任务中位差。thread控制含回调、线程启动、队列和owner往返；worker排队并不涵盖所有调度争用。无硬件频率、带宽或OS调度计数器，不能把每一毫秒归因到它们。E32没有这些新观测，E33只能验证机制与复现性，不能追溯证明旧单对的确切成因。保留启动、后续推理波动及全部负对；7次重复不估计p95/p99。

先执行sanitizer与CLI正确性，后单独执行unsanitized性能；测量期间不并发编译或测试。归因脚本为`tools/analyze_output_reap.py`，任务三阶段与逐对数据分别见`data/tool-output-process-stages.csv`和`data/tool-output-process-pairs.csv`；所有工具原始时间戳在证据rows中。每个正式目录保存独立measured-source.zip与源码/模型/运行库哈希，历史实测不重新标成当前源码。

复跑需新的空输出目录（不得覆盖正式目录），先构建，再顺序运行：

```sh
python3 tools/build_agent_native.py --sdk "$LLAMA_SDK" --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF" --out build/output-event-new --build-tool-output-cli
python3 tools/bench_tool_output.py --out build/output-event-new --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF" --words 44 50 --iterations 20000000 --modes off on progress off-event on-event progress-event
```

E33使用同命令、`--words 36 52 --iterations 25000000 --modes off on progress thread`；精确历史复现应使用对应私有源码归档，当前源码的其他验收不等于历史重跑。功能检查使用独立目录的`--test-tool-output --sanitize`构建，再收集`--repeats 1 --correctness-only`，不纳入性能汇总。

### E35退出竞态补充（保留E34）

E34的可选事件等待不是最终版：首次100次独立退出探针中10次长等待均记录注册ESRCH、未收到事件，随后原10ms回退。E35仅对ESRCH或已经收到NOTE_EXIT的退出阶段改为1ms有界重试，保留全部老策略和失败回退。最终独占200次交替探针两组都没有实际EOF等待，这个未复现结果也保留，不宣称探针证明总体提速；正式LLM对照另测。

E35使用46/54词、0/1500万循环，off/off-event/progress-event/off-race/progress-race五组各1预热＋7评价，共1283主记录；退出探针为另外的诊断附件，不混入主任务样本数。SAN功能组40任务，性能组160任务（20预热／140评价），每任务3次真实工具。命令沿用上文，改为`--words 46 54 --iterations 15000000 --modes off off-event progress-event off-race progress-race`。探针源码`tools/probe_output_exit.c`需本仓库C执行器；编译为独立程序，不调用LLM。初始100次、开发期200次、最终独占200次原记录分开保存，开发期有并发构建，不作为性能成绩。

## E36 · 同负载线程／工具／后续推理隔离

46/54词、0/1500万循环，off-race、idle-race（消费者休眠、不接输出）、thread-race（相同增长门槛、队列、owner空操作）、token-race（只分词）、progress-race（真实预填充）；各1预热＋7评价，1283主记录。全组使用同一退出竞态修正、同一预构建producer与相同收据。轮换顺序，KV常驻，真实CLI的四次Native准备／首greedy和三次工具执行。额外观测四次prepare的本进程CPU、owner线程CPU、decode调用数；现有token/render/prefill与producer CPU／wall继续保留。

进程CPU来自getrusage(RUSAGE_SELF)，含并行worker且可能大于wall；owner CPU来自CLOCK_THREAD_CPUTIME_ID。两者都不是GPU执行时间，不能用wall−processCPU称作阻塞。CPU观测共同计入正式任务，post-token独立oracle仍原样单列排除。未采GPU硬件计数器，时间变化、计算量变化、直接线程排队与间接争用分别表述；相同token/decode数下的prefill墙钟突增只能定位执行阶段，不直接证明特定GPU／频率原因。组间中位差不当作可相加的纯部件成本。

功能组使用独立sanitizer目录、每case每mode1预热＋1评价，共40个真实CLI任务。正式性能单独运行，不并发编译或验收。源码归档与负结果追加，E35等历史证据保持不变。统计脚本`tools/analyze_output_contention.py`从主记录重算任务阶段／CPU／decode配对，关闭基线选off-race。

## E37 · 新负载按需消费者验证

冻结42/55词、0/1800万循环，off-race/progress-race/lazy-race各1预热＋7评价，771主记录。门槛仍真实增长10ms＋512字节，不在评价阶段调参；lazy只在首次合格非最终输出触发线程构造。新增每工具consumer_threads和consumer_launch_ms；构造时间可能从工具前移入读取回调，不能只看pretool下降，须看全任务、callback和producer。

SAN22场景同时覆盖原／按需版非零退出、超时、截断、Unicode/NUL、最终fresh-KV greedy及取消前置路径，另24个真实CLI sanitizer任务；没有注入线程构造OOM。正式96任务（12预热／84评价），3次工具／任务。对照结果为负也保留：突发零消费者只证明减少资源操作，不表示性能改善。CPU与decode定义沿用E36；所有阶段、逐对数据在`tool-output-contention-*`三张CSV中，图示范围不当作置信区间。

复跑采用新的空目录构建`--build-tool-output-cli`后运行：

```sh
python3 tools/bench_tool_output.py --out build/output-contention-new --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF" --words 46 54 --iterations 15000000 --modes off-race idle-race thread-race token-race progress-race
python3 tools/bench_tool_output.py --out build/output-lazy-new --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF" --words 42 55 --iterations 18000000 --modes off-race progress-race lazy-race
```

两个目录应分别构建，不复用已有evidence／workspace；性能期间不并发构建／测试。sanitizer先用独立目录`--test-tool-output --sanitize`，收集`--repeats 1 --correctness-only`；历史源码按各自measured-source.zip和哈希识别，不将当前代码当作旧代码复测。

计数说明：token-race的`updates`计只分词诊断调用，`evaluated_tokens`和`prefill_ms`均为零，不表示canonical/KV改动。图表柱为独立组中位数；逐对差的中位数可能显示不同排序，结论与胜率按逐对数据，不能用柱高直接相减代替。

## E38/E39 · decode／同步、Mach计数与独立producer

E38：42/55词、0/1800万循环，off-race/idle-race/thread-race/progress-race。E39：新43/53词、0/1600万循环，off-race/progress-race/off-drain/progress-drain。均每case每mode1预热＋7评价，1027条CLI主记录；每case/rep在CLI等待REPL时另外执行3次producer-alone，96条记录，共1123条／实验。独立producer的stdout丢到/dev/null，CLI为管道，因此它用于观察同期计算／调度背景，不能据不同父进程或输出目标比较启动／IO收益。全部fixture预构建，常驻KV，无快照／逐出，正式性能不并发构建或测试。

private owner-only trace默认关闭，测试harness启用，分别累计llama_decode调用wall/owner CPU和显式llama_synchronize的wall/owner CPU及次数。decode可能内部等待，sync是等待剩余工作与host唤醒／调度的跨度，不是纯GPU核函数时长；最终prepare和流式工具窗口分列，decode＋sync须与整体prefill／任务共同看。E39只在同一次prefill循环内部延迟显式host屏障，循环完成、预算耗尽、不足min停止及错误返回前排空，greedy重放即时同步；公开API仍同步ready，不跨调用留pending工作。默认strict。

producer把setup、8次计算循环与输出flush分别计时；主结束仍在数值sidecar写入前，尾部IO不能误记作OS回收。CLOCK_PROCESS_CPUTIME_ID仍保留。macOS proc_pid_rusage返回runnable/CPU原始Mach计数，本机timebase125/3，须先换算；`tools/probe_schedule_clock.c`用100ms CPU忙循环和100ms sleep校验，两个实际探针作为诊断元数据，不重复计入主任务样本。runnable包含正在运行，ready代理=(runnable−procCPU)×timebase，blocked代理=wall−runnable×timebase；计数更新滞后可产生负值，原样保留，不强制归零或精确分配所有非CPU时间。上下文切换只计次数，不推断具体竞争PID；instruction/cycle为CPU计数，不是GPU时间或频率直接读数。算术producer不代表内存／带宽密集工具。

E38/E39分别22／30原生sanitizer场景、32／32真实CLI sanitizer任务，另24／24独立producer控制。当前E39源码以`CXF_TEST_DEFER_SYNC=1`验收14,357-token Native，完整Stream以strict默认回归；同时默认C/HTTP/CLI回归通过。这些是E39当前源码验收，不将长上下文成绩重新贴到E38实测源码。没有人为注入decode失败或线程构造OOM；CPU ready代理和GPU设备排队仍有因果边界，不估计p95/p99。

同负载按case/rep配对，正数为baseline−candidate；独立分量中位数不可相加。保留所有负对、producer-alone和计数误差。原始／衍生数据见`decode-schedule-{tasks,pairs,producers,phases}.csv`，`tools/analyze_decode_schedule.py`重算及校验；源代码ZIP、模型／库哈希按实验独立留存。CPU忙／睡计量probe两条在E38/E39元数据中重复引用同一实际采样，不算四次独立试验。

复跑先用新空目录构建`--build-tool-output-cli`，再顺序运行（须固定b10938 SDK／runtime和模型）：

```sh
python3 tools/bench_tool_output.py --out build/output-decode-new --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF" --words 42 55 --iterations 18000000 --modes off-race idle-race thread-race progress-race --producer-alone
python3 tools/bench_tool_output.py --out build/output-drain-new --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF" --words 43 53 --iterations 16000000 --modes off-race progress-race off-drain progress-drain --producer-alone
```

两个目录应分别构建；SAN使用独立目录`--test-tool-output --sanitize`，再用相同case/mode参数并加`--repeats 1 --correctness-only`，不纳入性能成绩。初次private头文件路径编译失败留在inventory，正式数据来自修正后的final2／qualified2目录。

解释边界参照固定版本[Metal同步代码](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/ggml/src/ggml-metal/ggml-metal-context.m)、[XNU调度计时](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/sched_prim.c)及[task计数汇总](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c)；系统背景调度存在是计数／独立控制的推断，不表示已找出所有历史负对的竞争源。

## E40/E41 · 竞争源四状态控制

E38的producer-alone仍有存活模型，所以不能直接排除引擎后台CPU。补43/53词、1600万循环的模型加载前、fixture完成后立即、100ms静置后、模型退出后四状态，每状态3次producer，各1预热＋7评价；E40 fixture关闭预填充，E41启用progress-race增长预填充。每轮192条producer、16条fixture验收与3条状态，共211条。fixture实际执行4次Native／3次工具并校验最终canonical／greedy；它的模型加载、任务耗时、100ms settle和退出不纳入producer窗口。

所有四状态producer stdout都/dev/null，同一预构建程序与字节输出。模型存活时，父采集器在producer子进程前后读取自有模型PID的proc user/system原始ticks，按相同Mach timebase换算；时间窗口包含spawn／reap，稍宽于producer main。公开记录没有PID，也没有其他进程列表；父采集器CPU另记，防止把采集开销称作模型CPU。模型不存活时model_cpu_ms＝0表示没有该模型进程，不是对未知PID取样。

固定顺序由before/after absent夹住resident；CSV也给出三次producer合计的resident相对前后absent平均差，但它不是已校正时间漂移的因果估计。E40／E41跨轮背景不同，不跨轮相减声称策略收益。模型CPU很少能排查自身残留CPU忙转，不能排除GPU／驱动、缓存／热状态历史效应。代码是`tools/probe_model_idle.py`，统计／检查为`tools/analyze_model_idle.py`，图及`model-idle-{controls,summary,pairs}.csv`同时保留第一次未复现、第二次复现和所有负ready代理。

复跑无需重新编译：使用已经过E39验收的二进制目录，输出选新的空目录。默认初始化off-race；`--warm-prefill`只改变fixture初始化为progress-race，控制程序不做新的运行时优化。

```sh
python3 tools/probe_model_idle.py --out build/model-idle-new --binary-dir build/output-drain-new --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF"
python3 tools/probe_model_idle.py --out build/model-idle-stream-new --binary-dir build/output-drain-new --runtime "$LLAMA_RUNTIME" --model "$MODEL_GGUF" --warm-prefill
```

该二进制目录须有独立bench运行产生的manifest与measured-source.zip，collector记录其源码和二进制哈希。E40的旧collector在加入`--warm-prefill`参数前，原版本source ZIP独立留存；当前默认off语义兼容，精确历史复现仍应按归档哈希。两个诊断共32个模型fixture／96次工具／384个producer控制，不能当作384个额外自主任务或通用IO／内存工具基准。

## E42–E44 Metal时间线与有限尾批合并

E42在专用实际CLI harness中用进程内ObjC runtime拦截公开`commit`／`waitUntilCompleted`，生产CLI不链接observer，固定b10938运行时dylib不修改。每个Native准备和实际工具窗口有独立scope，独立tokenizer／fresh greedy参考放在scope外。取Mach绝对时间及相同系统基准的Metal时间戳。原始`metal_command`／`metal_wait`放在证据的`metal_commands`，不混入1539条主CLI记录；附加记录数单列。导出CSV保留scope、API phase、匿名本进程queue编号、commit入口／返回、CPU driver调度、GPU执行跨度及wait入口／返回。

Apple的[GPUStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime?language=objc)／GPUEndTime表示command buffer的GPU执行起止；[kernelStartTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/kernelstarttime?language=objc)是CPU驱动调度，不是shader核执行时间。[waitUntilCompleted](https://developer.apple.com/documentation/metal/mtlcommandbuffer/waituntilcompleted%28%29?language=objc)还等待completion handlers返回。GPU跨度含命令内同步／访存及潜在设备抢占，不称纯shader忙时。

多个buffer的GPU区间、commit→GPUStart区间均取并集；后一项再计算与本scope已观察GPU执行的交集，并列同queue可见前序执行。`queue_no_own_gpu_ms`只是排除已知本进程GPU跨度后的提交延迟，仍混合driver、未捕获工作、其他应用／设备排队和调度，不是精确的独占队列计数。driver交集与其他项可重叠，不能跨列相加。

逐wait相邻分解为：可见GPU重叠、GPU结束前未解释间隔、GPU结束后返回上界、入口时GPU已结束的晚检查，以及缺失时间戳。decode和显式sync分别记账，避免将等待转移误当加速。E43另加可关闭的最小completion marker，每buffer只写进入／退出时间；GPUend→callback进入是通知交付／callback调度上界，callback退出→wait返回仍混合Metal协调及等待线程恢复。不能把任意一个差值称纯CPU内核唤醒延迟。记录marker覆盖和缺失数，缺失不补零当观测。

E42保持43／53词、0／1600万producer循环，对比strict、deferred、growth及同二进制bare（关闭observer）组；E43同负载独立对比无marker、marker与bare。bare仍保留方法转调wrapper和共同的decode／sync CPU计量，不能称完全无插桩原始二进制。observer在scope末尾短时retain／读时间戳／写私有JSONL；完整task计量包含其开销。同组旋转次序、1预热＋7评价，48个sanitizer任务与30个单元场景分别验收后才做无sanitizer性能。禁止与构建、其他测试或我们启动的GPU任务并发；系统其他应用负载不受控，极端值全部保留，7对不产生p95／p99。

E44使用未测过45／51词、0／1400万循环，同一1024 batch容量引擎比较cap512分块与至多1024有限尾批合并，均strict。4个bare组比较关闭／增长工具输出×split／coalesce，2个observer组直接比较GPU跨度。预算不足以合并时继续512分块，工具流式预算512保持不变；`--llama-batch`默认512，策略默认关闭。1024容量的计算缓冲区代价单列，物理KV不变，不能把批量优化记作KV占用减少或与旧512容量实验相减。

重跑时使用新目录，先`tools/build_agent_native.py --sanitize --test-tool-output --build-tool-output-cli --metal-probe --out NEW_QUALIFIED`，再对该目录运行`tools/bench_tool_output.py --correctness-only --repeats 1 --metal-probe`及对应modes。正式构建去掉sanitize并使用另一个新目录；E43模式见D-PREP §31，E44另加`--batch-tokens 1024 --words 45 51 --iterations 14000000`。所有真实模型路径由本机参数提供，不进入公开包。

CSV中`notify_registered=false`／通知覆盖为0的记录没有marker观测；对应0占位不能计作零延迟。`metal-commands.csv`只放command，`metal-waits.csv`将wait关联到原主记录、mode／phase／rep与同buffer marker，并按该scope所有可见GPU区间分解；`metal-scopes.csv`保留每窗口完整并集与覆盖数。E42 strict关闭组单wait host返回尾部最高14.006ms，所有带trace模式最高57.657ms；E43 43词增长突发某单wait的16.376ms尾部中，10.728ms在GPU结束→marker进入，5.648ms在marker退出→wait返回。后者依然不是直接内核级wakeup计数。

## E45–E46 持续尾延迟与容量对照

E45用E44相同45／51词、0／1400万循环和1024容量重测split／coalesce，各有bare、无marker trace、通知marker三种路径，1539主记录。旧86ms bare不能追溯补出GPU时间，E45只解释新采集负对。按四次prepare分别计算GPU跨度、显式sync GPU重叠、GPU结束前未解释间隔、GPUend→marker、marker退出→wait返回、sync非Metal host以及decode／模板阶段。队列与GPU区间交集先扣除已知重叠，driver调度另列；这些是API跨度，不能代替系统内核wakeup／全设备队列追踪。

E46冻结候选640，另保留真正默认512和旧扩容1024，未用评价数据再选容量。依据[固定b10938源码](https://github.com/ggml-org/llama.cpp/blob/f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93/src/llama-context.cpp#L596)，sched_reserve按n_ubatch建立最大图；cxf已有batch参数同时设置n_batch／n_ubatch。因此可直接减少已有启动参数，无新context、无动态重分配、无修改llama运行时。初始化Metal／CPU计算buffer及KV预留按每次加载日志提取，不称RSS或实时物理占用。

`tools/bench_batch_capacity.py`按7个block旋转512／640／1024容量，每容量一独立进程，子进程内关闭bare、增长bare、关闭notify三模式，47／54词×0／1200万循环，每负载／模式1warm＋1eval。模式顺序也按block旋转、奇数block倒转词数顺序，共21模型进程、252评价＋252warm任务、4095主记录。模型加载、helper首次执行、warm独立列出，不算评价延迟；每任务仍真实三工具／四Native并KV常驻。跨容量比较同block／同负载，须同canonical、transcript和首greedy；重开成本不等于零，不能将此方法当在线换容量方案。

SAN容量检查仅1 block，共72任务和585主记录；通过后独占无SAN运行7 block。工具输出相同、无构建／睡眠注入，负对及原始CPU runnable计数保留。notify是单独的有扰动诊断组；端到端结论用bare，不用它与bare的差当纯通知成本。512／640／1024的配置差包括分块与容量，不将它们误当同容量纯算法因果对照，E44已有同容量隔离。

重跑先用`tools/build_agent_native.py --build-tool-output-cli --metal-probe`建立新目录，再用`tools/bench_batch_capacity.py --build BUILD --out NEW --runtime RUNTIME --model MODEL`；SAN构建加`--sanitize`，容量验收加`--blocks 1 --correctness-only`。性能源文件冻结，build／测试／性能不得并发；`--resume`只复用同out已完成且校验通过的子实验，不覆盖旧正式证据。

E46中的512是默认容量控制组；各组仍处于同一显式Native工具输出profile，使用共同的退出race修正及状态尾收据。它不代表默认HTTP或旧收据路径的整体生产基线。evaluated token数量相同不代表FLOPs严格相等：分块还会改变中间logits输出等实际工作；GPU buffer跨度也不是纯shader忙时。

## E47–E49 同容量／同shape争用隔离

E47固定640容量、同cap512/尾批合并，将关闭、仅owner空操作、仅分词、真实growth在同一producer负载下比较；关闭与真实growth另有notify路径。47／54词、0／1200万循环，每模式1warm＋7eval，1539主记录。仅线程／仅分词的最终prepare也用相同分块，避免把旧控制组的容量／初始chunk差当线程成本。bare用于端到端，notify提供设备区间，不能跨这两种插桩路径作纯耗时相减。

私有batch observer记录decode position／tokens及buffer关联batch；生产hook为空，专用harness开启；原始`metal_batch`与`metal_command`／wait分列。batch ID表示一次cxf decode，不保证只有一个GPU buffer或kernel。新CSV逐批保留scope、主记录索引、逻辑token位置、数量、GPU区间并集、通知／返回及队列残差；主记录数与Metal附加记录数分别统计。

E48独立CAPI固定increment，容量640、context8192、只读root保留2048已计算token；fork的逻辑prefix为768／2048。**root在768条件仍保留2048物理prefix cells**，这是受控共享布局，不是生产单会话768-token的精确物理KV布局。只在同prefix／increment内解释压力与split／合并差；不把两prefix差拿去外推实际模型上下文缩放。每条件128／224／512／582新增token，split512或coalesce640，空闲线程／算术线程／64MiB缓存行读写线程，1warm＋7eval，384样本＋3状态。CPU压力是实验内部自有线程，其他自有测试／构建不并发。

所有条件都预分配同一64MiB buffer；线程创建、初始化、启动握手在计时外，计时只覆盖prefill到设备同步，停止／join与写trace在计时外。worker CPU/wall窗口稍宽；逻辑读写字节不等于实际DRAM流量。算术与内存压力指令也不同，所以这是内存路径敏感性对照，不能由差值直接推导物理带宽或证明旧217ms的原因。每shape独立fresh-KV greedy与全部canonical token验证在计时外，384样本均记录结果。

本M5的公开Metal能力探针仅stage-boundary timestamp，dispatch/draw/blit sampling均false，没有带宽／占用counter。参见[Apple counter sampling](https://developer.apple.com/documentation/metal/sampling-gpu-data-into-counter-sample-buffers)及[dispatch boundary](https://developer.apple.com/documentation/metal/mtlcountersamplingpoint/atdispatchboundary)。没有用GPUStart/End冒充纯shader忙时，也未采GPU频率、设备全队列或内核preemption。Instruments模板清单首次因sandbox缓存权限失败，提升权限后读取成功；未采其他进程或系统trace。

E49根据独立E47/E48观察，先冻结非final发布量子1536字节（旧512），再对新49／55词、0／1000万循环测关闭／旧growth／新coarse，各bare及notify共六模式、1＋7重复、1539主记录。观察窗10ms、预算512、最低128、容量640、BPE与最终校验不变。更晚启动可能损失重叠窗口，负结果不删除；默认保持512容量及预填充off。E49评价期间不再调整门槛。72原生SAN场景／48真实CLI SAN任务与最终14K／Stream／默认回归分别验收，功能样本不混入性能。

<a id="e104"></a>

## E104 · 单笔汇总租约的正常路径

在同一局域网、同一授权文件与两台模型服务上交错运行 21 对独立任务，奇偶对交换先后。每组第一笔预热，正式各 20 笔，各用独立窗口状态和操作 ID。用与故障验收相同的配置参数执行 `python3 -B tests/test_node_window_disconnect.py --case lease-benchmark --config "$CONFIG" --deployment "$DEPLOYMENT" --wsl-ip "$WSL_IP" --out "$NEW_RUN"`。故障用例换用 `lease-fault` 和另一空目录。

关闭组仍用 Windows 汇总账本。开启组额外同步检查点、启用 12 秒租约，并在 Windows 启动一个独立备用进程探查本笔世代。备用在发题前就绪。Mac 用单调时钟从已打开的窗口提交原话，至看到确认的最终回执；轮询间隔 10 ms，包含节点选择、文件传递、本地分析、Windows 汇总和显示。每笔校验四条已确认操作及一次 Windows 最终生成。p95 取每组排序第 19 个值。记录的是该组合在单任务串行负载下的整任务耗时，无法单独归因到一次心跳或推断集群吞吐。

<a id="e105"></a>

## E105 · 检查点 SSH 连接和回执

沿用 E104 的模型、目录、原话、12 秒租约和 Windows 备用进程。每笔任务从已打开的 TUI 提交原话，计至屏幕确认最终回执，窗口私有状态和操作 ID 每次新建。运行 E104 的验收脚本，分别使用以下 `--case` 和空的输出目录。

| 用例 | 样本与核对 |
| --- | --- |
| `lease-transport` | 每组 1 笔预热、20 笔正式任务。关闭备用、独立 SSH 同步、复用模型 SSH 主连接同步三组，按三组的六种排列轮换。备用观察进程在发题前就绪。各组按排序第 19 笔取 p95。 |
| `lease-probe` | 两种同步路径各 1 笔预热、4 笔正式诊断，同一原话，探针只作用于真实的检查点同步。 |
| `reuse-fault` | 同步复用后短断线，再让两个 Windows 候选等待租约到期。Mac 重启按原 ID 核对，统计读取、推理与世代。 |
| `reuse-ack-lost` | Windows 已确认检查点，返回前退出同步 worker。核对 Mac 只发一次原 ID 查询，汇总保留未知。 |

SSH 计时始于 Mac 启动 SSH 子进程之前，止于 OpenSSH 打印已认证或已与既有主连接握手的事件。下一段到 Windows Python worker 的就绪字节抵达 Mac，包含通道建立、Windows 远程命令和解释器启动。另计 Windows 诊断见证写入及其刷盘，SQLite 账本打开／取写锁、更新和 FULL 提交／关闭。返回计时从 Windows 准备发送确认帧到 Mac 收齐该帧，另列本地 SSH 退出等待。各项均使用单调计数器。

每次诊断在同一 SSH 通道交换五次时间戳。对每次探测，用 Mac 发出、收回的时刻夹住对应的 Windows 时间戳，取五次偏移区间的交集估计单向耗时；取交集半宽作短时间内时钟速率稳定条件下的误差界。校时往返从诊断同步总时长中扣除。诊断帧含额外字段，stdout 和 SSH 都可能有缓冲。整任务组不运行校时、SSH 调试日志或分段探针。历史 E104 的 p95 差是两组顺序统计量之差，分段实验只能解释同一路径在本轮的成本。

四个验收进程均成功退出后，可运行 `python3 tests/archive_checkpoint_transport.py --clean "$CLEAN" --probe "$PROBE" --failover "$FAILOVER" --lost "$LOST" --evidence "$NEW_EVIDENCE" --validation "$NEW_VALIDATION"` 汇总到新文件。结果未知时用原汇总 ID 查账。

<a id="e106"></a>

## E106 · Windows 常驻检查点

沿用 E105 的脚本与输入参数，分别在三个新的私有目录运行 `--case resident-bench`、`resident-fault`、`resident-lost`。每种性能路径一次预热、20 次正式任务，顺序按三种路径的六个排列轮换。逐笔使用新窗口状态与新操作 ID，同时复用一份 Windows 汇总部署与模型服务。参照组通过已认证的 SSH 主连接启动一次性 Windows worker。隧道组与直连组访问同一进程、同一 SQLite 检查点账本，首次打开窗口时建 mTLS，Windows 主动连回 Mac。只有检查点改变传输。Windows 每次接收检查点均写相同的测试见证，提交使用既有 FULL 事务。

Mac 单调时钟分别计量就绪窗口提交原话至显示已确认汇总、一次同步调用发出至返回确认。每组 p95 取排序第 19 个，另报组内配对差。开启连接和模型窗口的时间在整任务计时外。通过 `python3 -B tests/test_resident_load_live.py --bench "$BENCH" --out "$LOAD"` 在同一实验部署单独测热连接：每条控制连接上一笔专用检查点，随后查已确认的原汇总 ID 并续租，空载、正文传输、正文传输、空载各十轮。独立认证的数据通道持续发送节流的合成文本。每轮核对回执摘要、租约确认与并行接收字节。功能故障单独校验，缺失确认只查原 ID。

<a id="e107"></a>
## E107 · 双机正文回放与稳定前缀

Windows 原生 Python worker 持有同一份 E78 虚构仓库交接输出。只抽取 126 个非空正文增量和到达时间，最后一帧约在 2.44 秒；不读取供应商凭据，不调用云模型。两条 TCP 连接由 Windows 拨回 Mac，分别完成双向 TLS 认证，worker 核对控制器证书指纹。SSH 仅部署、回收临时服务及取出验收日志。两组都逐版传输，收齐组只提交最终全文；稳定组累计至少 96 个新增 UTF-8 字节便向 C draftctl 提供一次稳定前缀。引擎按接收方词表复核，保留 8 token 尾部余量，按 64 token 批量计算。终帧绑定原操作 ID、最后版本和全文 SHA-256，只有完整验过才提交生成。

Mac 模型为 Qwen3-1.7B Tool Q3_K_M，CPU 两线程，greedy 上限 32 token。常驻引擎每笔新建会话。一个预热对，随后 20 个正式对，交替先后顺序。任务从 Mac 要求发送正文开始，首 token、正文结束帧和最后的 done 都由 Mac 单调时钟计时。整任务在实际生成完成时结束，排除模型加载、握手、之后的独立查账和从 Windows 导出日志。正文首个增量起每约 250 ms 续租，Windows 源端租期 2 秒；表中统计正文结束前完成的往返。该租约用于独立实验源端活性，接管仍以 E104–E106 为准。这里只覆盖一个短输出和一个审查模型。

复跑使用现有 SSH 别名、b10938 CPU 运行库及独立新目录。两端保留每轮增量，全量原文只存私有运行目录。Windows 预先持有固定回放，Windows 发出第 N 版、Mac 收到第 N 版、Mac 引擎看过第几版分别记录。草稿输入按固定审查提示与相应前缀还原，最终生成的文本与 token 从真实回执读取。操作 ID 与正式执行顺序见私有目录的 `operation-order.json`。断线用例关闭正文连接，再断开控制连接，重新认证后只查询原 ID。源端确认发送与 Mac 确认生成分别判定。

```sh
python3 -B tests/test_lan_review.py
python3 -B tests/bench_lan_review.py --host win-lan --out .cxf-launcher/e107-new \
  --model local-model/models/qwen3-1.7b-tool-q3_k_m.gguf --backend build/draft-edits/deps/lib
python3 -B tools/inspect_lan_review.py .cxf-launcher/e107-new ORIGINAL_OP_ID --version 64
```

本轮 40 笔正式审查各生成 32 个 token。两组最终规范提示均为 154 token；稳定组全部 20 笔在收齐前产生有效预填充，最终各复用 64 token。两条路同时工作时收齐组与稳定组分别有 120、119 次成功续租，p95 为 24.4、54.5 ms，最大值为 226.9、266.1 ms。部分正文断线时仅有前两版，双方均未知；源端提交后终帧丢失时，源端查询为已确认、Mac 推理仍未知。两组故障均无最终生成。

内容复盘发现同一条输出引入了材料中没有的“每天 12 箱”假设，并在 32-token 上限截断。正文写明每箱 12 个杯子、两箱清点成 30 个；两种策略在这个输出预算下都未指出该矛盾。此项是单题观察。

另以实际 E106 Windows 汇总检查点运行一笔独立审查，同一操作 ID 的 epoch 1 租期为 12 秒。Windows 账本见 1 次同步、16 次心跳和 1 次查询；Mac 提交一次，Windows 正文 126 版已确认。没有派发 Windows 汇总，查询按协议返回 `not_found`。首次校验误期望 `unknown`，改正后对已执行的原 ID 只读核账，未重跑。这笔功能验收不进入延迟分位。复跑脚本为 `tests/test_lan_review_checkpoint_live.py`，增加 `--bench <E106基准目录>`；对已有运行可用 `tests/audit_lan_review_lease.py <运行目录> <E106基准目录>` 只读核查。[原 ID 核账](../validation/lan-review-lease-20261129.json)


<a id="e108"></a>
## E108 · TUI 中的实时 Bonsai 仓库交接

Windows 复用已启动的 Bonsai 2 27B，温度 0，生成上限 384。题目与 E78 一致，要求写八条虚构交接记录，含每箱 12 个、两箱报 30 个。每对从真实启动器命令 `/review tool-1.7b` 发起一次模型请求；Windows 通过服务端回环 HTTP 接收 SSE，立即向 Mac 发送非空正文增量。续租和查账另走一条 mTLS 长连接。Mac 使用 Qwen3-1.7B Tool Q3_K_M、两个 CPU 线程、相同提示词、96 字节合批和 C 稳定前缀策略，greedy 上限 32。随后同窗按原实时审查 ID 发起新的收齐审查，Windows 从已确认的源端日志重放相同的分块、相对到达时间和终帧时间。重放使用新审查 ID；每对仅生成一次上游正文。只有看到合法 stop 与 DONE、完整正文、正确序号和匹配摘要才允许最终审查。

排除一对预热，20 对正式测量均按实时→回放顺序。Mac 同一单调时钟记录发出正文请求、收到终帧、收到审查首 token 和 native done。冷启动、握手和事后查账不进入这三个延迟。两组为同一局域网与同一常驻推理进程；回放固定在实时之后，后台负载与设备调度未受控。20 对正文、最终提示摘要、每一个输出 token 均配对一致。153 个最终提示 token 中，实时组每笔保留 64 个；20/20 在收齐前实测到有效预填充。正式任务两组共 314 次正文期间续租，均成功。两端的 43 份逐版操作记录（含预热与一次长输出诊断）全部对齐。本次 Windows 的 21 次实时生成产出相同正文，不能当成 21 道独立题。

第一笔正式实时审查的 75 个正文增量和 5 个提交版本见[原始证据](../evidence/bonsai-live-review-20261129.json)的 `example.frames`、`draft_versions`。版本从 1 开始。每次草稿输入为固定前导词加截至该版的原文，最终提交再加收尾词及聊天模板。下表区分网络已收到的事实与已送入引擎的前缀；BPE 尾部保护会保留未算的后缀。

| Windows 正文版本 | Mac 此时已收到的事实 | Mac 提交给引擎的版本 |
| --- | --- | --- |
| 5 | 第一箱装 12 个蓝杯 | 14 |
| 26 | 第二箱也装 12 个蓝杯 | 27 |
| 42、54 | 标签和第四箱的描述陆续进入前缀 | 42、54 |
| 62 | 两箱报 30 个杯子 | 69 |
| 75、终帧 | 完整八条交接记录 | 76，带收尾词生成 |

在第一笔正式正文上把上限单独扩至 256。Mac 在 27 个 token 时自然结束，两次 ID 列表完全一致，回答比较了 36 和 30。对原来 E107 的 557 字符正文也作独立诊断，重现 E107 的最终提示摘要和全部前 32 个 token，自然结束于第 61 个 token；它把“每天 12 箱、两天 24 箱”当成了出库能力。两份正文上都没有正确解释两箱应为 24 个杯子；出现数字 24 本身不算答对。长输出诊断单列，不进入延迟对照。E107 的计时是旧源码的历史读数。

```sh
python3 -B tests/test_bonsai_live_review.py
python3 -Bu tests/bench_bonsai_live_review.py --out .cxf-launcher/e108-new
python3 -B tests/diagnose_review_limit.py .cxf-launcher/e108-new/e107-long.json
python3 -B tests/archive_bonsai_live_review.py .cxf-launcher/e108-new build/bonsai-review-new.json
```

<a id="e109"></a>
## E109 · 固定仓库交接正文的模型与提示对照

事先固定 E107、E108 正文，逐字节核对历史正文 SHA-256。每份原文分别交给 Mac Qwen3-1.7B Tool Q3_K_M 和 Windows Bonsai 2 27B。先跑原提示，再在同一提示的正文开始标记前独立加一句“列出数量、单位和对应原文，再核算。”。两款模型收到相同的用户消息；保留各自原生聊天模板。每格一次独立审查，greedy／温度零，上限均为 512 token，无历史、示例、工具或上游生成提示。

在看回答前固定主判据：须明确说明每箱 12 杯、两箱应为 24 杯、与原文所报 30 杯矛盾；等价的中文、英文及算式均可。另记是否定位每箱数量和两箱清点两处原文、数量与单位是否正确、是否引入相冲突的额外判断。单独出现 24 和 30 不算通过。比较同一模型换提示、同一提示换模型各改变几题，保留两份原文各自的结果和完整答复。两款部署同时涉及模型家族、训练、量化、模板和引擎差别。

8 次请求均自然结束。Mac 原提示的两份完整 token ID 列表分别重现 E108 对 E107 的延长诊断和对 E108 的长预算诊断。Windows 通过已保存的 SSH 服务窗口所用的回环转发附加到现有 NInfer 服务；两端都直接审查已冻结的正文，未再次生成仓库材料。收集答复后逐条人工判读，评语与原答复 SHA-256 绑定。输出上限和采样在两种提示间一致，不比较时延。增强句按用户指定保留中文，其余提示和材料为英文，因此句式与语言效应没有分离。

复跑时使用新目录。归档需要为每份新答复复核四项事实并绑定该答复哈希；若原始回复逐字相同，可直接复用已核准评语。已归档的提示、两份原文和八份答案见[逐题复盘](data/warehouse-review-answers.md)及[机器可读记录](../evidence/review-content-20261129.json)。

```sh
python3 -B tests/test_review_content.py
python3 -Bu tests/bench_review_content.py .cxf-launcher/e109-new
python3 -B tests/archive_review_content.py .cxf-launcher/e109-new/responses.json grades.json build/e109-reviewed.json
```

`grades.json` 以“题号/提示组/模型”为键，值含 `answer_sha256`、`facts` 和 `rationale`；字段示例可在原始证据每行的 `assessment` 中查看。归档器由四项事实推导整题结果，校验八格唯一、输入摘要、回答哈希和 Mac 基线 token 一致性。

<a id="e110"></a>
## E110 · 普通 agentctl 经持钥网关流式审查

在 Apple Silicon Mac（arm64、macOS 26.5.1），模拟上游按 E78 原始间隔发送同一份 DeepSeek Flash SSE。每笔启动普通 C CLI，经过回环 bridge 和 mTLS 持钥网关。bridge 为该笔启动独立 C 审查器。两组均使用 E78 的 Qwen3-0.6B Q8_0、Metal、4 线程和 32 token 上限。每对交替安排先后，排除首对预热，每臂 20 次。p95 取排序后的第 19 个值。首 token 从 CLI 启动前计至审查器首次产出；另记上游终帧刷新至该 token 的时间。整任务计至 CLI 退出，含模型加载、mTLS 和关闭。终端在校验完成后显示答复。

```sh
make build/agentctl
make test-inference-gateway
python3 -B tests/test_gateway_sse.py --capture "$E78_CAPTURE" --model "$MODEL" \
  --backend "$LLAMA_RUNTIME" --binary build/draftctl --pairs 20 --out build/e110-new.json
```

公开记录只含计时、摘要和审查 token ID。原始捕获保存在 E78 采集机器，复跑器会核对模型指纹、最终提示摘要及输出 token。对照中两组均有 SSE 转发，唯一策略变量为 wait-all 或 adaptive。此组测同一条短输出在本机的重放，不包含新的供应商生成或跨机往返。[逐笔数据](../evidence/agentctl-gateway-sse-20261129.json) · [功能验收](../validation/agentctl-gateway-sse-20261129.json)

正式数据只取交付版的 20 对。开发中先后两次各 20 对的测量，整任务 p95（收齐／自适应）分别为 3007.1／3037.1 ms 和 3075.4／3028.1 ms，CLI 指纹前缀分别为 `face86e09498` 和 `1edece341a1e`。两次源端结束至首 token 的 p95 均降低，整任务 p95 的方向有变化。这些试跑保留作波动参考，不与正式样本合并。

<a id="e111"></a>
## E111 · 真实 Flash 的网关 SSE 长度对照

在同一台 Mac 用常规 C `agentctl --sse-review` 发起合成仓库交接任务。控制器通过回环 bridge 和 mTLS 访问独立持钥网关，网关通过 HTTPS 请求真实 DeepSeek Flash。每对在线生成一次，Mac 用 E110 的 Qwen3-0.6B Q8_0、libllama b10938、Metal、4 线程、最多 32 个审查 token 自适应预填充。收齐组重新启动同一 CLI 和模型，从网关相同写出位置按原始间隔传递每帧，保留网关收到请求至首帧的等待。记录的是过滤元数据后的正文 SSE 和终帧；原始帧、正文和请求放在本机私有目录，公开记录使用摘要。

任务分别请求 7、24、53 行合成记录，按供应商终帧报告的实际 `completion_tokens` 分入 1–199、200–549、550 以上三档。轮换各档顺序，每档首对预热单列。在线臂总在其自身回放之前。首 token 从启动 CLI 前计至本地 C 审查器首次产出；终帧指标从网关写出终帧前计时；整任务至 CLI 退出，包含模型加载、云等待、两次本地连接和关闭。每档各臂 p95 取排序后的第 ⌈0.95 × n⌉ 个值。采样同时保留每笔回放的最大帧偏差和云请求派发前的原请求标记。没有完整流、最终提示摘要或逐个生成 token 对不上时，不作为有效配对。

```sh
make build/agentctl
make test-inference-gateway
python3 -Bu tests/bench_gateway_lengths.py --key-file "$PROVIDER_SECRET" \
  --model "$MODEL" --backend "$LLAMA_RUNTIME" --out build/e111-new --pairs 20
python3 -B tests/archive_gateway_lengths.py build/e111-new build/e111-public.json
```

`build/draftctl` 与网关部署要求见[启动手册](../inference-gateway.md#流式本地审查)。以上复跑会产生最多 63 次付费在线请求，含三次预热。中断后，使用同一命令及同一输出目录加 `--resume`。已有结果从本机读取，只有已封存的原帧可回放；已发出但查不清的请求保留 unknown。归档校验原帧顺序、终帧、原请求摘要、审查正文及全部 token ID；图中仅统计完整配对。[逐笔数据](../evidence/gateway-live-lengths-20261129.json) · [图表](figures/gateway-live-lengths.png)


本次三档有效正文实际为 126、432、954 个 Flash token。63 笔在线请求中确认 60 笔，逐笔回放 60 次，其中三对用于预热。57 对正式样本的最终提示摘要、完整审查文本和所有输出 token 一致。三笔原请求结果不明，其中两笔记录到网关超时（已送 2 帧／0 帧），另一笔缺少足以定位原因的记录；均未重发。各档计时只含成功的 19 对，最近秩 p95 等于该臂最慢的完成样本。网关回放的单帧最大时序偏差为 10.1 ms 以内。E112 核查撤回本次跨进程的终帧至首 token 和提前完成次数；E111 的启动至首 token 与整任务在同一控制器计时。详见 [E112 计时复核](#e112)。此结果限于同一模型、合成交接文本和本次网络窗口。

<a id="e112"></a>
## E112 · Mac 审查器终帧归因与常驻对照

E111 使用的 macOS Python 3.9.6 在每个进程中独立给 `time.monotonic_ns()` 选零点。网关记录终帧，控制器记录本地首 token，直接相减引入了进程启动偏移。E111 归档保留原字节。E112 的网关、控制器读事件线程及 C 推理进程均使用同一主机的 `CLOCK_MONOTONIC`，适用范围为同机。后续 E111 采样器也使用共享时钟，并拒绝在旧时钟日志上续跑。

**原读数复核。** 从 E111 原机私有目录按文件创建时序辨认两段进程生命周期。每对在线及回放均有四个时间约束：网关创建派发标记早于网关计时起点，源端日志创建晚于发送终帧；控制器先完成上一次结果文件再发起下一笔，CLI 退出早于该结果文件创建。结合原始帧偏移、实际回放 jitter、整任务时长，在同一对内求两个时钟零点的可行区间。结果是附条件的回溯估算，依赖原始 APFS 文件及短时间内稳定的文件系统墙钟；复制或重建目录后不可照搬。新测量直接读共享时钟。

**重放与计时。** 使用 E111 的 60 份已封存正文，含三份预热。网关只能从回环 mTLS 返回原帧，不加载供应商凭据。核对私有捕获指纹及原始 Agent 请求摘要；每次独立启动普通 agentctl 和同样的自适应审查，用 E111 的 Qwen3-0.6B Q8_0、Metal、4 线程与 32 token 上限。正式样本保持各档 19 对。先测前半组重启，再由同一个已加载进程串行处理全部 60 笔，最后测后半组重启。常驻只保留引擎，每笔新建会话，完成后先关闭会话再回 idle。启动至 CLI 退出按控制器计时，常驻首次准备另列。这里的重启是新建进程，操作系统文件缓存和 Metal 缓存未清空。原 E111 二进制另测长档重启，用作同帧复现。

**长档诊断。** 两种生命周期各重放全部长档，独立开启 C 轻量探针。网关发终帧、bridge 向 C 提交、C 读完和推理线程接手均有时间戳。随后记录剩余后缀的 `llama_decode` 调用墙钟、显式 `llama_synchronize`、其余提示准备、首 token 的 logits 获取和 greedy 扫描、输出及观测余量。剩余提示 eval 同时产出首 token 所需 logits；首 token 之前额外单 token 模型 decode 次数为零。每笔分项之和等于该笔终帧到首 token 的墙钟。显式同步是主机等待设备的区间，不能解释成纯同步开销。展示选取产生 p95 的整笔，不相加各分项各自的 p95；正式整任务使用关探针结果。

```sh
make draftctl DRAFTCTL_OUT=build/draftctl-e112 LLAMA_RUNTIME="$LLAMA_RUNTIME"
python3 -Bu tests/bench_gateway_tail.py --captures "$E111_PRIVATE" --original "$E111_DRAFTCTL" \
  --binary build/draftctl-e112 --model "$MODEL" --backend "$LLAMA_RUNTIME" --out build/e112-new
python3 -B tests/test_gateway_tail.py --binary build/draftctl-e112 --model "$MODEL" --backend "$LLAMA_RUNTIME"
```

复跑需要 E111 本机原始捕获和匹配的原二进制。常驻为显式 `draftctl --review-sse adaptive --review-resident` 与串行实验 bridge；E112 时普通网关按笔创建审查器。后续生产入口见 [E113](#e113)。[逐笔证据](../evidence/gateway-review-tail-20261129.json) · [功能验收](../validation/gateway-review-tail-20261129.json)

原报 322.034 ms 的是 E111 block 1。该对 APFS 日志所约束的时钟偏移约 265.8–266.5 ms，扣除后该笔约 55.5–56.2 ms。对长档 19 笔分别校正，再取最近秩 p95，历史长档约为 72.3–73.8 ms。原二进制本轮用共享时钟重启回放的长档 p95 为 83.1 ms。原来没有逐阶段探针，分项归因只能引用同源回放。

关探针时，954-token 档从终帧至首 token 的 p95 为重启 95.0 ms、常驻 94.3 ms。对应的整任务缩短 281.0 ms，常驻引擎的一次性启动为 201.9 ms。开探针的该档两个 p95 样本各约 83 ms，但所处阶段不同：重启时最终提交 156 个 token，显式同步 71.6 ms；常驻时只剩 28 个 token，推理线程接手之前已过 54.9 ms，最终提交中的显式同步为 21.0 ms。接手前的区间可能跨越上一轮草稿计算，本探针未将这段等待进一步归入 GPU 或线程调度。

<a id="e113"></a>

## E113 · 常规网关中的 Mac 常驻审查器

使用与 E111 相同的普通 C agentctl、Qwen3-0.6B Q8_0、4 线程、Metal、adaptive 和 32 token 输出上限。两组使用同一个本轮构建的 Native 程序。每次从 CLI 启动计到退出，包含原始帧的间隔与本地审查；常驻 bridge 在首笔前准备，其耗时单列。时间取宿主 CLOCK_MONOTONIC。网关进程通过回环 mTLS 按 E111 捕获的帧和间隔回放，校验请求与捕获摘要；断流验收另走实际持钥网关和模拟供应商。所有请求都在本机完成。

每档 20 对（1 对预热、19 对正式）。先测前半批重启，再在单个常驻引擎处理全部 60 笔，最后测后半批重启。每档最近秩 p95 在这个样本量下是最慢的一笔；逐对胜数单列。文件缓存与 Metal 缓存保持系统原状。按捕获核对 E111 最终提示摘要、完整输出 token、答复摘要以及实际 CLI 输出。本实验只测模型常驻后连续请求的收益。

```sh
make build/agentctl
make draftctl DRAFTCTL_OUT=build/draftctl-resident LLAMA_RUNTIME="$LLAMA_RUNTIME"
python3 -B tests/test_gateway_resident.py --model "$MODEL" --backend "$LLAMA_RUNTIME"
python3 -B tests/bench_gateway_resident.py --captures "$E111_PRIVATE" \
  --model "$MODEL" --backend "$LLAMA_RUNTIME" --out "$NEW_RUN_DIRECTORY"
python3 -B tools/gateway_resident_report.py "$NEW_RUN_DIRECTORY/result.json" "$NEW_ARCHIVE_JSON"
```

回放脚本要求原机封存的 E111 文件，输出目录须为新目录。日常隔离回归使用自带的模拟上游，可直接运行 `make test-inference-gateway`。[逐笔耗时与指纹](../evidence/gateway-resident-review-20261129.json) · [功能验收](../validation/gateway-resident-review-20261129.json)

三档整任务 p95 从 1979.6／4004.7／4395.3 ms 降为 1705.7／3761.5／4096.8 ms，57 对正式样本均更快。常驻 bridge 首次准备为 259.8 ms；三份预热也在同一进程中完成。截断回归观察到已提前计算草稿，随后关闭该会话、保持引擎就绪。下一笔不同正文与独立进程的提示摘要、所有 token 和答复完全一致。

<a id="e114"></a>

## E114 · 单模型双会话并发审查

普通 agentctl 经本机 bridge 和回环 mTLS 接收 E111 原始帧。回放端按完整请求指纹选择捕获，同时保持每笔原始 SSE 到达间隔。单槽和双槽使用同一份新构建的 draftctl、同一个 Qwen3-0.6B Q8_0、Metal、4 线程、adaptive 策略和 32 token 上限。单槽最多一笔在途，双槽最多两笔在途，终端一笔退出后立即提交下一笔。每个长度与模式组合启动一个审查器，处理完该组合才卸载。三档的模式顺序依次为串行先、并发先、串行先。

每组先用同档两份捕获额外预热，随后计时全部 20 份捕获，含 E111 当时标记为预热的输入。各任务从自身 CLI 启动计到退出，最近秩 p95 取排序后的第 19 笔。吞吐为 20 除以首个 CLI 启动至末个 CLI 退出的实测秒数。每笔核对最终提示摘要、每个输出 token ID、完整答复摘要及 CLI 输出。机器没有向供应商发请求。该吞吐包含 SSE 等待；单次测量没有给出置信区间。

在各组合结束、卸载前读取 Darwin 内核为 Native 审查进程记录的 `ri_lifetime_max_phys_footprint`。峰值覆盖加载、预热和正式推理，包含该进程的 KV 容量及运行时缓冲。未单独拆分各项分配，整机、bridge 和客户端内存另属其他口径。双槽保持每个请求的提示上限，原生 context 总容量从 2080 增至 4160 个配置 token，后端可另作对齐。

```sh
make build/agentctl
make draftctl DRAFTCTL_OUT=build/draftctl-dual LLAMA_RUNTIME="$LLAMA_RUNTIME"
python3 -B tests/test_gateway_concurrent.py --model "$MODEL" --backend "$LLAMA_RUNTIME"
python3 -B tests/bench_gateway_concurrent.py --model "$MODEL" --backend "$LLAMA_RUNTIME" \
  --captures "$E111_PRIVATE" --out "$NEW_RESULT_JSON"
```

回放需要 E111 已封存的私有捕获。隔离回归自带模拟上游，可以独立复跑。[逐笔计时、进程峰值与源码指纹](../evidence/gateway-concurrent-review-20261129.json) · [双槽故障验收](../validation/gateway-concurrent-review-20261129.json)

126、432、954 token 三档双槽吞吐分别为串行的 1.92、1.96、1.90 倍。整任务 p95 分别变动 −14、−56、+19 ms；峰值物理占用增加 224.4、225.5、225.6 MiB。此处的收益来自允许同时推进两条流，不能外推为单笔模型推理提速。[完整对照表与图](README.zh-CN.md#e114--mac-单模型双会话并发审查)

<a id="e115"></a>

## E115 · 双槽共享总 KV 预算

先核对 E114 原二进制指纹，分别以单槽和双槽启动、释放同一个模型，读取 llama.cpp b10938 的 KV 分配、实际 context 容量、CPU 输出缓冲及销毁时的计算缓冲大小。在正式对照中，新构建的两臂都开两槽，使用同一 GGUF、CLI、回放请求及 SSE 时间。两边收集完整阶段的同类后端计数，进程峰值仍由 Darwin 的 `ri_lifetime_max_phys_footprint` 在卸载前读取。映射大小、分配量和进程物理峰值分别记录，不能逐字节互相替代。

沿用 E114 每档每臂两笔额外预热、20 笔正式回放和闭环提交；三档交替先跑各自预留、共享、各自预留。吞吐为完成数除以从首笔启动到末笔退出的秒数，p95 取第 19 个有序耗时。普通工具网关继续使用回环 mTLS；合成断流与超过预算的两条长草稿在独立验收中进行。三档最长的最终本地提示为 988 token，与上游的 954 个输出 token 口径不同。每档只测了一个连续窗口。

```sh
make build/agentctl
make draftctl DRAFTCTL_OUT=build/draftctl-shared LLAMA_RUNTIME="$LLAMA_RUNTIME"
python3 -B tests/test_gateway_shared.py --model "$MODEL" --backend "$LLAMA_RUNTIME"
python3 -B tests/bench_gateway_concurrent.py --compare-kv --e114-binary "$E114_BINARY" \
  --model "$MODEL" --backend "$LLAMA_RUNTIME" --captures "$E111_PRIVATE" --out "$NEW_RESULT_JSON"
```

[逐笔时序与缓冲分项](../evidence/gateway-kv-budget-20261129.json) · [故障与预算压力验收](../validation/gateway-kv-budget-20261129.json)

单槽与按槽预留双槽的实际容量为 2304 和 4352 个 KV 单元，多出的 2048 个单元合计 224 MiB。两者 Metal 计算缓冲均为 37.3438 MiB；CPU 计算缓冲多 0.5000 MiB，CPU 输出缓冲约多 0.58 MiB。进程峰值还受其他分配与驻留时序影响。共享总预算的三档吞吐相对各自预留变动 +0.42%、+0.24%、+0.12%，单笔 p95 分别变动 −16、−23、−40 ms；这个单窗口仅支持吞吐相近的判断。压力单测中，两条最终提示分别为 1395 和 1595 token，后提交者重算了已让出的草稿；这一代价没有计入三档回放。

<a id="e116"></a>

## E116 · 两条长草稿争用共享 KV 时按缺口裁剪

在 Mac Metal 上用普通 agentctl、持钥网关的本机模拟上游和一个双槽常驻审查器，固定 E115 压力用例的正文、到达顺序、总预算及输出预留。甲先算 1536 个草稿 token，乙再算 512 个。乙先提交，需要 1395 个提示 token，并预留最多 32 个输出 token。共享预算 2080，因此甲仍能保留 653 个。裁剪乙所需的 883 个尾部单元后，甲从第 654 个 token 接着算。甲 1595 个最终提示 token 中，883 个需要重算，另有 59 个首次计算。整段回收时甲的 1536 个草稿 token 全部需要重算。两种方式下乙提交时均复用 512 个并计算 883 个。

| 正式样本 | 甲实际重算（token） | 甲提交时计算总量（token） | 吞吐（笔/秒） | 整任务 p95（ms） | Native 峰值（MiB） |
| --- | ---: | ---: | ---: | ---: | ---: |
| E115 整段回收 | 1536 | 1595 | 0.978 | 2088.5 | 376.8 |
| E116 按缺口裁尾 | 883 | 942 | 1.069 | 1888.4 | 375.8 |

按整段、裁尾、裁尾、整段的顺序启动四个阶段。每阶段模型加载一次，先预热一对，再正式测十对。每臂的 40 笔取第 38 个有序整任务耗时，覆盖 CLI 启动到退出及等同伴提交的时间。吞吐按完成数除以两阶段正式窗口总时长。峰值取两阶段卸载前测得的最大 Native 进程生命周期物理占用，包含加载和预热。这两条固定长草稿上的吞吐提高 9.2%，p95 缩短 200.1 ms；两组使用同一大小的 KV 池，约 1 MiB 的峰值差不足以证明物理内存节省。

每笔核对独立运行的提示摘要、完整 greedy token ID、答复摘要以及 CLI 显示的答复。故障回归覆盖甲被裁剪后丢失上游终帧、乙独立完成、下一对在同一进程中复用两槽，也覆盖两槽互换时的在途断流。本轮供应商请求为零。

复跑须先保留 E115 原版执行文件（其 SHA-256 记录在原始数据中）。基准启动时核验该文件、模型及 agentctl 的指纹。两条正文随脚本提供。

```sh
make build/agentctl
make draftctl DRAFTCTL_OUT=build/draftctl-shared LLAMA_RUNTIME="$LLAMA_RUNTIME"
python3 -B tests/bench_gateway_tail_reclaim.py --baseline "$E115_BINARY" \
  --model "$MODEL" --backend "$LLAMA_RUNTIME" --out "$NEW_RESULT_JSON"
python3 -B tests/test_gateway_shared.py --model "$MODEL" --backend "$LLAMA_RUNTIME"
```

[逐笔计时与输出 token](../evidence/gateway-tail-reclaim-20261129.json) · [正确性与断流验收](../validation/gateway-tail-reclaim-20261129.json) · [重算量对照图](figures/gateway-tail-reclaim.png)

<a id="e117"></a>

## E117 · Windows 实时生成与 Mac 预填充复测

在已发布的 `094a4d8` 上重跑 E108 的双机 TUI 用例。Windows 已加载 Bonsai 2 27B；Mac 使用 Qwen3-1.7B Tool Q3_K_M 和两个 CPU 线程。通过 SSH 启动临时 worker 并核账，Windows 和 Mac 之间的正文与控制各用一条局域网 TCP+mTLS 连接。正文按版发送，Mac 在一个请求自己的序列上预填充稳定前缀，收到完整终帧后再生成审查答复。该路径传输正文增量，KV 保存在各自的推理节点。本轮使用单笔审查，不触发 E116 的双槽争用策略。

每对只让 Windows 生成一次交接材料。实时组先运行，收齐组随后用同一份增量、相同的源端偏移和终帧时刻回放。比较每对的正文、最终提示摘要及审查输出的全部 token ID，并逐版核对 Windows 发送记录与 Mac 接收记录。1 对预热后测 20 对正式任务，p95 取各组第 19 个有序样本。计时从 Mac 发出请求到本机推理完成，排除模型加载、SSH 部署、TLS 握手和完成后查账。额外的长预算回放不计入分位数。

实时组 20/20 对在终帧前完成有效预填充，最终提示 153 token，每次复用 64 个。两组全部 27 个输出 token 逐对一致。首 token p95 从 3583.5 降至 3055.5 ms，终帧到首 token 从 1437.8 降至 922.7 ms，整任务从 4292.7 降至 3764.9 ms（缩短 12.3%）。20 对都更快，逐对整任务节省的中位数为 440.4 ms。两组正文期间各成功续租 157 次，续租失败为零。配对样本使用同一题，审查仍误报 36 对 30。当前实时结果可与 E108 的 553 ms 同口径参照；E107 的 1.36 秒来自固定正文双机回放。

```sh
python3 -Bu tests/bench_bonsai_live_review.py --pairs 20 --out "$NEW_PRIVATE_DIR"
python3 -B tests/archive_bonsai_live_review.py --repeat "$NEW_PRIVATE_DIR" "$NEW_RESULT_JSON"
```

[配对原始数据及实测源码指纹](../evidence/bonsai-lan-repeat-20261129.json) · [首 token 和整任务 p95 图](figures/bonsai-lan-repeat.png) · [E108 历史对照](#e108)

<a id="e118"></a>

## E118 · Windows 实时正文长度与 Mac 的预填充收益

沿用 E117 的局域网和 TUI 审查实现。Windows 使用已加载的 Bonsai 2 27B；Mac 每笔独立使用 Qwen3-1.7B Tool Q3_K_M、两个 CPU 线程、32 个审查输出 token 上限。权重与连接在计时前就绪。短题沿用 E117 的仓库交接生成提示；中、长题让 Bonsai 输出给定的 14、28 行仓库交接正文。重复材料的生成速度也可能变化，单次实测长度不能单独决定收益。

每份正文只生成一次。源端记录每个非空增量和相对发送偏移，回放给收齐组时保留首帧前等待与终帧偏移。核对两条源端时间线的版本、文本和偏移摘要，核对每臂 Mac 接收的完整正文、最终提示摘要和输出 token ID。两臂均经过真实 LAN，主机调度仍会造成接收抖动。每轮轮换三种题长的顺序，每对固定先实时、后回放。各档预热一对。正式样本按 Windows 的 SSE 用量回执 `completion_tokens` 分入 1–199、200–399、400–799、800 及以上四档。582 token 试次出现接近一秒的配对后，在三档正式阶段结束后单独追加 48 行交接稿（另行预热、同样重复 20 对）。补测与前三档分时运行。生成上限为 1280，只有自然结束且收到用量和完整终帧的结果进入查账。

Mac 的接收终帧和原生引擎工作回执都用同一单调时钟。**终帧前 KV** 取接收终帧前最后一笔已完成草稿的缓存 token 数。**提交复用** 取最终引擎回执；其中可能包含终帧前已排队、终帧后才算完的草稿。逐笔另存终帧前实际计算 token 总数、最终提示长度和提交时还需计算的 token。首 token 从发出请求计时到 Mac 第一个审查 token；整任务到本机生成完成。计时不含加载、SSH 部署、TLS 握手和结束后查账。

每档整任务收益取收齐组 p95 减实时组 p95（最近秩），另列同一对节省至少 1 秒的次数。只有实测档位能回答是否达到 1 秒，不能从图中连线推断临界 token 数。复跑时指定未使用的私有目录与输出文件。

前三个实测输出长度为 125、288、582 token，每档 20 对逐 token 一致。对应的整任务 p95 差为 376.6、493.3、1140.0 ms。582 token 档的逐对节省中位数为 1088.7 ms，16/20 对达到一秒。此档 Mac 的 590 个最终提示 token 中，终帧前已确认缓存 128 个，提交时复用 512 个，剩余 78 个在最终提交时计算。两组 p95 的差与逐对差的中位数分开报告。

1002 token 档完成 19 对，终帧前有效 KV 为 256–320 个 token（中位 320），最终复用 960/990 个，提交时计算 30 个。整任务 p95 从 11.804 降至 9.968 秒，19 对分别都至少节省一秒。

千 token 档第 11 对的 Windows 正文回执用原 ID 查到 confirmed，共 70 版。Mac 日志只收到 24 版，没有最终提交，本地状态保留 unknown。同期 Mac 电源日志记录了一次 703 秒的维护休眠。该笔未重发、未派发收齐回放。恢复后用临时空闲唤醒断言运行原计划后九对，另加一次预热。千 token 档按 19 个确认对报告，最近秩 p95 为这 19 个样本的最大值；中断单列，健康完成时延不能代表含休眠的服务时延。前三档各 20 对的 p95 取第 19 个有序样本。

```sh
python3 -B tests/test_bonsai_live_review.py
python3 -Bu tests/bench_bonsai_lengths.py --directory "$BASE_PRIVATE" --output "$BASE_RESULT"
python3 -Bu tests/bench_bonsai_lengths.py --long-only --directory "$LONG_PRIVATE" --output "$LONG_RESULT"
python3 -B tools/bonsai_length_report.py "$BASE_RESULT" "$LONG_RESULT" "$NEW_RESULT_JSON"
```

发生中断时，运行 `tests/audit_bonsai_length_block.py` 只读核对停止的区段，以 `--pairs` 运行剩余独立样本；合并时用 `--interrupted` 指向核账结果。本次两次长档进程的原生程序及运行库沿用同一构建。

[长度对照图和 p95](README.zh-CN.md#e118--windows--mac-实时流水线的长度对照) · [分档汇总 CSV](data/bonsai-lan-lengths.csv) · [逐对证据与源码指纹](../evidence/bonsai-lan-lengths-20261129.json)

<a id="e119"></a>

### E119 · 云端判断改动影响，Mac 执行并审查测试

两份合成补丁分别改变结账与库存的包含边界。Flash 看到业务要求、补丁和宿主部署的两个套件名，每题只返回一份结构化计划。Mac 校验模块、套件与理由，把套件名绑定到固定的只读沙箱命令。两个套件各测试 33 个整数。退出回执必须与流式输出逐字节相符，并确认完整长度、退出码、无信号、无超时和无 I/O 错误。执行状态以宿主回执为准。1.7B 的文字判断单独评分。两题分别涵盖通过和失败，只考查边界改动与测试选择。

四组共用一份 Mac Metal 权重、两个隔离序列及 2080 个 token 的总 KV 预算，区别只有同时在途任务数（1 或 2）和预填充策略。每个配置在两个顺序相反的区块各预热两笔、正式计十笔。真实云请求和真实工具执行每题各一次；随后用首次规划往返耗时和真实日志分块的时间偏移驱动闭环回放，每笔均重新做本地推理。整任务从任务开始计到审查器输出完毕并释放槽，不含权重加载与闭环之外的排队。首 token 取 Mac 实际输出时刻，额外计算为草稿和提交合计求值数减最终提示长度。每组 p95 取 20 笔中的第 19 小值；目标内正确吞吐以 5 秒内答对的任务数除以两个正式区块总墙钟。多路回放中的云等待可以重叠，未测实时供应商并发排队、限流或广泛模型准确率。

两份实测工具输出约在 157 和 133 ms 内结束。40 次自适应回放的最终提交中有 15 次复用 448 个 token，其余为 0；回执就绪前收到的已完成预填充 token 计数均为 0。两种计数的观测时刻不同。四组均未观察到额外 token 求值。

复跑时先准备本机原有 llama.cpp SDK、运行库和 GGUF，以及仅持钥进程可读的供应商凭据。三个输出目录或文件使用新路径。第一步采集规划请求，其余步骤可离线。套件回执或云请求结果未确认时保留现场查账。逐次采集的日志到达节奏会变化。

```sh
make draftctl DRAFTCTL_OUT=build/draftctl-impact LLAMA_RUNTIME="$RUNTIME"
make test-impact-review
python3 -B tests/impact_plan_capture.py --out "$PRIVATE_RUN/plans" --key-file "$PRIVATE_KEY_FILE"
python3 -B tests/bench_impact_review.py capture --plans "$PRIVATE_RUN/plans" --out "$PRIVATE_RUN/tools" --model "$MODEL" --backend "$RUNTIME"
python3 -B tests/bench_impact_review.py bench --captures "$PRIVATE_RUN/tools" --out "$PRIVATE_RUN/measured.json" --model "$MODEL" --backend "$RUNTIME"
```

[逐笔证据](../evidence/impact-review-20261129.json)保存合成计划、用量、回执摘要、日志分块的字节数与时间偏移、最终审查 token 和分组墙钟。凭据、部署地址与私有原始日志留在展示包之外。

<a id="e120"></a>

### E120 · 同一组云计划下的长测试与失败诊断

仍选 E119 的 checkout 和 inventory 套件，读取归档中的完整云计划与原规划时延。各套件用独立 shell 进程调用对应的修改后策略 576 次，以固定排列遍历 0 至 575，每 24 次真实比较输出进度。套件遇到断言失败继续检查，记录输入、期望与实得，最后返回非零。在本机只读 Seatbelt 沙箱中各执行一次，无人为等待；四组正式比较分别重放同一份输出、分块、终态与时间偏移。原始规划计费属于 E119。E120 对云端的请求数为零。

- **宿主状态**取完整退出回执。核验输出字节数、进程退出码、信号、超时、I/O 状态和流式正文；回执缺失不生成解释。
- **模型解释**要求通过时回答 `NONE`，失败时给出原失败模块、输入、期望决定和实际决定。逐笔保存原答复、评分及所有输出 token。先在完整日志上测，再增加一次宿主提示。后者仅在验证完整回执后，附上从日志实际读到的失败行；宿主没有根据用例名合成诊断。此项测试衡量模型转述失败证据。另测第三组，同样保留完整日志与一次本机生成。宿主在成功回执后询问是否有失败，在失败回执后追加该条实际断言及对应修改前后代码，要求说明相等边界；该组允许 96 个输出 token。持平条件为同一模型与总 KV 预算，跨输入组的提示和生成长度有差异。
- **配对测量**沿用 E119 的模型、线程和 2080 总 KV 预算。前两组输出上限为 32 个 token，按状态提问组为 96 个。三种输入条件各有单／双路 × 收齐／流式四组。每组两个区块，第二个区块反转顺序；每区块预热 2 笔、正式记录 10 笔。p95 取 20 笔中的第 19 小值。整任务含原规划等待、真实日志时序回放和本地解码，截止于槽空闲。正确吞吐为诊断正确数除以该组总墙钟，同时报告 5 秒内的正确吞吐。实际负载为两个独立的合成改动，没有在计时阶段并发发起新云请求或重跑套件。
- **预填充**按同一台 Mac 的单调时钟，计入最终宿主回执提交给本机审查器前已完成且已报告的草稿 token 求值数。提交时复用的 KV 另计；尚在计算的批次可能到最终提交时才可复用。全量日志组以两次真实执行时的完整 token 序列为对照，另外两种输入分别以自己的收齐回放为对照。第三组按断言事实与完整原因分别给分；相等边界只有在说明由包含门限改成排除门限时才算因果解释正确。

在 macOS 上准备与 E119 相同的 GGUF、llama.cpp 运行库和匹配的 SDK，输出位置使用新目录。

```sh
make draftctl DRAFTCTL_OUT=build/draftctl-impact-long LLAMA_RUNTIME="$RUNTIME"
make test-impact-review
python3 -B tests/bench_impact_long.py --model "$MODEL" --backend "$RUNTIME" --out "$RUN/full"
python3 -B tests/bench_impact_long.py --model "$MODEL" --backend "$RUNTIME" --archived "$RUN/full/measured.json" --out "$RUN/excerpt"
python3 -B tests/bench_impact_long.py --model "$MODEL" --backend "$RUNTIME" --archived "$RUN/full/measured.json" --host-question --out "$RUN/question"
python3 -B tests/explain_impact_failure.py --capture "$RUN/full/measured.json" --model "$MODEL" --backend "$RUNTIME" --out "$RUN/explanation.json"
python3 -B tools/impact_long_report.py --whole "$RUN/full/measured.json" --excerpt "$RUN/excerpt/measured.json" --question "$RUN/question/measured.json" --explanation "$RUN/explanation.json" --out "$RUN/archive.json"
```

完整日志与仅附失败行时，1.7B 对库存题都答 `NONE`。按状态提问并附补丁时，各组 20/20 能区分通过样本或准确定位失败断言，10/20 通过整题。库存回答准确给出输入 12、期望 ACCEPT、实际 REJECT，却把修改前后都说成严格大于，并达到 96-token 上限。另开一次只看失败行和补丁的本机推理，模型正确指出从包含 12 改为排除 12；该笔不计入四组吞吐。全部 240 笔在各自输入条件内匹配参考 token。三种条件依次测量，比较预填充收益应在各条件内进行。

三组分别保存实测源码指纹。96-token 组完成计时后增加了单笔提示和输出预留的总量检查。计时归属实测二进制，最终构建的 token 对照和超限拒绝见[功能验收](../validation/impact-diagnosis-native-20261129.json)。

[逐笔证据](../evidence/impact-long-20261129.json)包含两条合成日志及其时间偏移、宿主退出回执、原模型答复、提示摘要、token ID、Native 与源码指纹。[四组对照图](figures/impact-long.png)

<a id="e121"></a>

### E121 · 真实云端、Mac 和 Windows 协作

持钥网关向 Flash 发送 E119 两份合成补丁和套件目录。Mac 校验本轮收到的两个计划，在 Seatbelt 中各跑 576 项断言，逐字核对本轮输出与 E120 的日志和宿主回执摘要。经现有 win-27b 窗口的 SSH 回环转发，Windows Bonsai 27B 接收 E120 “按状态提问＋补丁”组的相同用户正文，输出限 96 token。模型模板和引擎各由自己的部署选择。宿主退出码决定通过／失败；评审者分别核对模型所说的模块、输入、期望与实得及旧／新比较符。两道题只支持逐例比较。

对库存另取 E120 已归档的“只给失败行和补丁”问题，Windows 以 256-token 上限生成，Mac 实际收到 62 个输出 token 对应的 SSE 文本。Mac 本地 1.7B 的输入含原日志、补丁和 Windows 的诊断。只有确认完成后才提交本地生成；收齐组在本机按相同到达偏移回放，核对最终提示摘要和生成 token。Windows 发首段时尚未观察到 Mac 已完成的预填充，终帧前观察到 448 个，最终提示为 612 个。此计数包含已在 Mac 的测试材料。时间从本机审查开始到本机摘要返回；规划、测试与 Windows 完整日志审查分别计时。单对读数不计算 p95。两次真实云请求、三次 Windows 请求；收齐对照没有再次请求 Windows。既有 Windows 模型保持原加载状态。

复跑需要已配置的持钥网关凭据与供应商主机、在线的 SSH 窗口配置、已加载的 Windows 模型和匹配的 Mac 运行库。每轮使用新产物目录；各操作派发前落 started 标记，结果未确认时核对原记录。

```sh
make build/tool-receipt-capture
make draftctl DRAFTCTL_OUT=build/draftctl-impact-final LLAMA_RUNTIME="$RUNTIME"
python3 -B tests/impact_plan_capture.py --out "$RUN/plans" --key-file "$PRIVATE_KEY_FILE"
python3 -B tests/bench_impact_windows.py --plans "$RUN/plans" --out "$RUN/distributed" --model "$MODEL" --backend "$RUNTIME"
python3 -B tests/test_impact_windows.py
```

[逐节点回执、输出、时序和源码指纹](../evidence/impact-windows-20261129.json)

<a id="e122"></a>

### E122 · 单／双会话复核 E121 的 370 毫秒

冻结 E121 的 Flash 计划、Mac 失败回执、本地已有材料与 Windows 聚焦提问，每对只从已加载的 Bonsai 27B 取一次实时 SSE。40 份解释均为同一库存题，生成上限 256 token；没有新的云调用或工具执行。已有 SSH 连接转发 Windows 的回环模型服务。Mac 沿用 E121 的 1.7B Tool Q3_K_M、Metal、4 线程、一份常驻权重、双槽总预算 2080；每笔重新建立独立 KV 序列。Windows 端维持已有服务的缓存和并发设置。

以 1、2、2、1 路顺序各测 10 笔。每个区块的两种策略分别加载 Mac 模型，用 E121 已有输出回放预热，预热和模型加载不计时。实时组完成后，收齐组逐笔重放本对各块与终帧相对于请求起点的原始偏移，每笔实际执行 Mac 推理。双路的两笔同时放行，下一批等本批两笔都结束；正确吞吐取两级答对数除以各批首笔开始至最后一笔释放槽的总墙钟。端到端首 token／整任务分别计至 Mac 首 token／槽释放。计时范围与 E121 的下游配对一致。p95 取每组 20 笔的第 19 小值；逐对节省与两组 p95 之差分别报告。

使用同模型同版本的分词器离线重建 Mac 模板、已有材料、Windows 正文、末尾指令和 assistant 帧。每笔完整 ID 的 SHA-256 必须等于 Native 的提示摘要。已有材料与新正文的公共前缀止于第 518 个 Mac token，测试标准输出占位置 [21,383)；Windows 正文结束于第 578 个 token。截断处分词跨界的 token 归后一段。将终帧前已观察到的 Native 草稿求值区间与上述位置相交，收齐后仍可复用的 KV 另按提交位置统计。40 次终帧前均为日志 362、其他已知输入 86、Windows 新正文 0。Windows 的 248 字节解释小于自适应策略下一次快照的 256 字节增量门槛。双路有一笔额外的草稿回执晚于终帧，使最终提交复用 576 个 token，其中 58 个属于 Windows 正文；该笔仍只有 448 个在终帧前确认。

人工逐份不同答复核对输入 12、期望接受、实际拒绝和比较符从包含相等改为排除相等，评分按全文 SHA-256 对应到每一笔；Windows 与 Mac 各只有一种不同答复。40 对均是原题复测。单路／双路中达到 370 毫秒的分别有 13／12 对。回放最大偏差分别为 10／48 毫秒。p95 对个别慢样本敏感，实时组先于同区块回放组，未测跨日期抖动或其他题目。

```sh
python3 -B tests/bench_impact_pairs.py --model "$MODEL" --backend "$RUNTIME" --binary "$E121_BINARY" --out "$RUN"
python3 -B tests/archive_impact_pairs.py --run "$RUN" --grades "$GRADES_JSON" --model "$MODEL" --backend "$RUNTIME" --out "$NEW_EVIDENCE"
python3 -B tests/test_impact_pairs.py
```

复跑以 E121 已验收的 Mac 二进制和模型指纹为准。评分文件是以 UTF-8 答复 SHA-256 为键的对象，值含 answer、correct、review；现有两条原文及评分见归档的 grades，新答复单独复核。完整分块时间、原生求值区间、终帧、逐笔提示摘要、输出 ID、归因评分和吞吐的批次分母均在[逐对证据](../evidence/impact-pairs-20261129.json)中。[延迟和正确吞吐图](figures/impact-pairs.png)

<a id="e123"></a>

### E123 · 分离已有日志和 Windows 新正文的预填充收益

沿用 E122 的 Flash 计划、Mac 库存失败回执、聚焦诊断材料、Mac 最终问题和原生审查二进制。Windows 只改解释篇幅，先指出故障及原因，再解释阈值上下和刚好相等时的行为。以服务返回的实际 completion token 分档（1–110、111–240、241 以上），同一份已确认的逐帧输出用在该笔全部三组。Windows 在对应并发下经原 SSH 转发实时生成一次；随后三组都在 Mac 本机按原始单调时钟偏移重放，包含请求到第一帧的等待和最后正文到终帧的间隔。没有新增 Flash 调用或测试执行。Mac 继续使用 1.7B Tool Q3_K_M、Metal、4 线程、2080 共享 KV，模型加载和各组预热在计时之外。

| 组别 | 终帧到达前的 Mac 输入 | 终帧处理 |
| --- | --- | --- |
| wait-all | 收取固定材料和各帧，引擎等待收齐 | 计算完整提示并生成 |
| known | 立即提供固定日志、回执、补丁与指令，控制器按时收取并暂存 Windows 正文 | 将暂存正文与末尾问题放在同一个带 stop 的事件中，随后发 DONE |
| stream | 固定材料和每个 Windows 增量均立即交付，自适应调度仍要求新增 256 字节 | 提交末尾问题并生成 |

每档、每种并发测 20 个来源样本。同笔用相同分块、原始到达时间、完整提示和独立 KV，策略顺序按每四笔一个区块轮换。单路一笔为一批，双路同档两笔同时开始，以本批最晚释放槽计墙钟。首 token 和整任务均从该笔回放起点计，p95 取 20 笔中第 19 小值。正确吞吐取 Windows 和 Mac 归因都正确的任务数除以各批总墙钟。新正文净收益取 known 减 stream，同时报告逐笔差的中位数、流式更快笔数和两组整任务 p95 的差。三者使用不同统计口径。 三种篇幅在两种并发下分别得到 79／147／372 个 Windows token，正文为 438／664／1825 字节。Windows 的计数取供应商 usage，Mac 的 KV 位置取本地分词器，两套 token 各自计量。

分别保存 Windows 实际 token 数、每帧正文和到达时间、Mac 原生草稿求值区间、提交复用和输出 ID。用相同模型的分词器重建完整提交并核对输入 SHA-256。终帧前的实际求值按 E122 的 token 位置分为原测试 stdout、其他已知输入、Windows 新正文。跨文本拼接边界的合并 token 计入后一段。允许新正文进入审查器时，也可能使先前未达稳定前缀量子的已知尾部提前求值；耗时差包含这部分、调度和设备竞争。两种模型按输入 12、期望接受、实际拒绝、比较条件排除相等四项核对全文，正确率限这一个固定回归。

单路三档新增正文提前求值分别为 0、58、250 个 Mac token；双路长档 9 笔为 250，11 笔为 314。79-token 档比 known 多算的 64 个全部属于原先已知的尾部。双路中档 12/20 笔更快，逐笔节省中位数 138 ms，整任务 p95 却从 5677 增至 5812 ms。最长档单／双路整任务 p95 分别缩短 434／405 ms。120 组的完整输入和所有输出 ID 三组一致，两级归因都正确；长档所有 Mac 摘要说清了原因，但均在 96 个输出 token 上限处停在半句。每档 Windows 解释正文只有一种，重复验证的是该固定故障和部署。最大单帧回放时间偏差 89 ms，具体分组见[指标 CSV](data/impact-bands.csv)。

```sh
python3 -B tests/bench_impact_bands.py capture --run "$FRESH_RUN"
python3 -B tests/bench_impact_bands.py review --run "$FRESH_RUN" --model "$MODEL" --backend "$RUNTIME" --binary "$E121_BINARY"
python3 -B tests/archive_impact_bands.py --run "$FRESH_RUN" --model "$MODEL" --backend "$RUNTIME" --grades "$GRADES_JSON" --out "$NEW_EVIDENCE"
python3 -B tests/test_impact_bands.py
```

采集和回放分别运行，避免 Mac 回放给实时采集施加反压。每个 Windows 操作先写启动标记，再写确认记录；只有标记的操作留待查账。评分文件沿用 E122 的全文 SHA-256 到原文与人工评分的映射。该实验衡量观测到的跨机正文节奏下的 Mac 审查，不能由回放推断真实端到端背压或生产流量的 p95。[分档对照](README.zh-CN.md) · [逐笔证据](../evidence/impact-bands-20261130.json)

<a id="e124"></a>

### E124 · 双会话 147-token 档的 135 ms 尾延迟

从 E123 的公开归档还原两路原始并发关系、每帧文本与偏移、请求到终帧的间隔。冻结 256 字节门槛、2080 总 KV 预算、四线程、原 1.7B Metal 审查器和提示。10 批各两笔；每两批轮换策略顺序，每组的常驻进程先用同一对原始输入预热。stock_1 和 stock_2 各用 E123 二进制跑完整 20 对。两者之间单独运行 probe，反转同区块的策略顺序。首 token 后共生成 59 个单 token 批次，60 个输出 ID（含终止符）逐一校验。第一轮启动期间还进行了诊断构建，第二轮在编译和探针均结束后独立复验。每笔三段墙钟直接相加；两臂分别排序取第 19 笔。正确吞吐为两级均正确的任务数除以 10 批的墙钟之和。以固定原答复 SHA-256 和完整输出 token ID 核对，未新增云端或 Windows 推理。

诊断二进制只在编译时启用 CXF_REVIEW_LOCK_TRACE。用引擎进程的同一单调时钟记录草稿和最终提交请求锁、获锁、仍持锁时最后一次采样的时刻，以及首 token 发出时刻。将最终提交的等待分别与同批另一槽的草稿、最终预填和首 token 后生成的持锁区间取交集，未覆盖的解锁／唤醒间隔单列。采集终帧到请求锁的延迟，并检查本槽尚在执行的草稿覆盖。最终提交持锁完成整段 greedy 生成；期间同伴无法抢占。分别记录首 token 后的 llama_decode 调用耗时、显式 llama_synchronize 墙钟及其调用线程 CPU 时间。设备同步可包含等待 GPU 完成和操作系统调度；工具没有 GPU 时间线。主机与原生进程各自计算区间，不相减两个时钟的绝对值。

逐笔统计每次草稿和最终提示的实际求值数、复用、对齐重放、失配丢弃与同伴驱逐。提示重复求值总数取这些求值之和减完整提示 token 数，不含随后生成的新 token。历史 E123 有逐笔首 token、终帧、完成时间和草稿求值，但没有锁区间或 decode／同步分项。因此直接归因到当时观测到的阶段，内部机制只使用新回放验证。probe 的性能数据单列。

```sh
make draftctl CFLAGS='-std=c11 -O2 -Wall -Wextra -Wpedantic -Iinclude -DCXF_REVIEW_LOCK_TRACE' DRAFTCTL_OUT=build/draftctl-e124-probe LLAMA_RUNTIME="$RUNTIME"
python3 -B tests/bench_impact_tail.py stock --model "$MODEL" --backend "$RUNTIME" --binary "$E123_BINARY" --out "$STOCK_1"
python3 -B tests/bench_impact_tail.py probe --model "$MODEL" --backend "$RUNTIME" --binary build/draftctl-e124-probe --out "$PROBE"
python3 -B tests/bench_impact_tail.py stock --model "$MODEL" --backend "$RUNTIME" --binary "$E123_BINARY" --out "$STOCK_2"
python3 -B tests/archive_impact_tail.py --stock-1 "$STOCK_1" --probe "$PROBE" --stock-2 "$STOCK_2" --out "$NEW_EVIDENCE"
python3 -B tests/test_impact_tail.py
```

原始两臂的第 19 笔均为 w2-p1-11。stream 相对 known 到终帧多 2.1 ms，终帧到首 token 少 103.7 ms，首 token 到完成多 236.9 ms，净增 135.3 ms。原始 8 个负收益样本的首 token 都更早，后段都变慢。各笔共用相同最终提示，known 复用 448、stream 复用 576 个 token。原始记录及本轮各策略均未出现重复提示求值。

诊断回放中，两路输入终帧相隔 2184–2199 ms。按笔累加的草稿等锁中位数为 179／314 ms（known／stream），但终帧后没有本槽草稿仍在持锁，最终提交等锁最多 0.007 ms。最终提示预填中位数从 238 降到 113 ms。首 token 后两臂的显式同步中位数为 881／875 ms，调用线程在同步内的 CPU 时间中位数仅 1.5／1.4 ms。探针轮唯一变慢的 w2-p1-08 最终预填省了 111 ms，但首 token 后同步多 155 ms，decode 调用多 7 ms，其余尾部多 5 ms，整笔多 56 ms。w2-p1-11 在探针轮反而快 116 ms。结果适用于原来的输入节奏、同一故障和这一台 Mac。

关探针的两次复验中，整任务 p95 分别从 5660.4 降到 5514.1 ms、从 5560.3 降到 5481.9 ms；正确吞吐分别从 21.60 增到 22.31、从 21.59 增到 22.15 笔/分钟。每轮每臂 20 笔的归因与最终 token 均与 E123 一致。两次复验均未重现历史 p95 回退，本次保留原预填充策略与共享锁调度。[逐笔分解](data/impact-tail.csv) · [原生计时与逐 token 记录](../evidence/impact-tail-20261130.json)

<a id="e125"></a>

### E125 · 首 token 后的 Metal 命令、排队与返回

复用 E124 的离线回放程序和原 E123 二进制，取双会话 147-token 档原有的 20 条 SSE 和 10 批并发关系。两臂分别只预填已有材料（known）或还预填 Windows 正文（stream）。256 字节门槛、2080 总 KV、4 线程、Metal 和每次提交持锁生成的调度沿用 E124。探针轮先跑，关探针轮随后单独运行，每个区块独立预热，沿用 E124 的区块轮换。每轮每臂 20 笔，第 19 小值为整任务 p95。正确吞吐取两级均正确的任务数除以十批墙钟之和。未新增云端或 Windows 推理，也不计历史测试执行和模型加载。

独立构建复用工程已有的进程内 Metal 观察器。每次发出 token 后在 Metal 宿主时基记 ID 和时间，将单 token llama 批次、序列位置、command buffer、显式同步和 waitUntilCompleted 关联；同进程两个槽按独立作用域核对。用 GPUStartTime／GPUEndTime 记录命令执行起止，提交和等待时间用 mach_absolute_time 记录。逐 token 原始表以该 token 发出时刻为零点纳秒，同时存相邻发出间隔，因而可以重建整笔相对时间线。通知回调只取两个时间戳。另用 E124 独立同步计数器核对每笔总量。[Apple 的命令执行时基](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime) · [Apple 的等待完成语义](https://developer.apple.com/documentation/metal/mtlcommandbuffer/waituntilcompleted())

在每个显式同步区间内，先取本 token 所有命令 GPU 执行区间的并集，再取至少一个已提交命令在等执行且 GPU 执行并集未覆盖的时间。全部关联命令执行完成后，到同步退出的余量再按观察到的通知交付、回调体、等待线程从回调结束到 wait 返回，以及其他主机时间拆开。不符合上述条件的区间单列。另算包含同步窗口外的整段 GPU 执行并集，用于检查同步等待变长是否仅因调用者更早进入等待。命令执行跨度可含访存、设备内部等待和抢占；回调后返回还包括驱动和调度。这里能给 OS 唤醒延迟设上界，不能独立测出 runnable 到实际调度的时间。

```sh
make draftctl-metal-tail LLAMA_RUNTIME="$RUNTIME"
mkdir -m 700 "$METAL_DIR"
CXF_METAL_TAIL_DIR="$METAL_DIR" python3 -B tests/bench_impact_tail.py probe --model "$MODEL" --backend "$RUNTIME" --binary build/draftctl-metal-tail --out "$PROBE"
python3 -B tests/bench_impact_tail.py stock --model "$MODEL" --backend "$RUNTIME" --binary "$E123_BINARY" --out "$STOCK"
python3 -B tests/archive_metal_tail.py --stock "$STOCK" --probe "$PROBE" --metal "$METAL_DIR" --out "$NEW_EVIDENCE"
python3 -B tests/test_metal_tail.py
```

40 次探针审查各有 60 个输出 ID、59 次后续单 token 解码，共 2360 次同步及对应的 Metal 等待，7080 个已完成且有 GPU 时间的命令缓冲。同步分项累加与原生计数器的逐笔差最大 0.060 ms。按全部样本合计，32.904 秒同步中 GPU 执行覆盖 32.639 秒，单纯排队 18.32 ms，全部命令完成后的主机区间 246.55 ms。其中完成通知交付 183.55 ms、回调体 0.09 ms、回调后至 wait 返回 23.52 ms、其他 39.40 ms。分项逐笔中位数与汇总比例分别报告。

按配对同步增量排序，w2-p1-15 增加 77.9 ms，同步内 GPU 执行覆盖增加 77.0 ms，完整 GPU 执行并集增加 81.6 ms；w2-p1-09 增加 62.8 ms，GPU 覆盖增加 62.4 ms。逐 token 增量最大的单步是 w2-p1-09 从第 5 个输出 ID 到第 6 个，同步增加 5.98 ms，GPU 覆盖增加 6.01 ms。也观察到主机返回波动，例如 w2-p1-15 的第 35 步有 0.48 ms 增量出现在 GPU 完成以后。E124 探针轮曾异常的 w2-p1-08 本次同步反而少 1.83 ms。探针轮有 6 笔同步变慢，20 笔整任务均更快。E124 未采 command buffer 时间，其历史同步增量的 GPU 与主机分项无法追溯。[逐笔差值](data/metal-tail.csv) · [逐 token 时间线与证据](../evidence/metal-tail-20261130.json)

关探针轮的整任务 p95 从 5511.1 降到 5416.8 ms，正确吞吐从 21.90 升到 22.40 笔/分钟。两臂以及独立诊断轮均为 20/20 归因正确和 20/20 完整输出 ID 匹配。本轮保持运行时策略，实测范围限于固定输入和这台 Mac。
