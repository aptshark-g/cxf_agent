# JSON解析后端同负载对照 v1

契约ID：D-JSON。E69归因完成，数字回环候选未过端到端门槛；默认保持E67纯C yyjson与E68退出事件（2026-11-13）。E66保留为可选simdjson等后端的历史实验。现行工具／权限／外发仍由D-ACT、D-DATA、D-EXEC、D-HYBRID决定。

E70对子进程main前的进一步隔离与分组候选裁决见[D-EXEC](test-sandbox-v1.md#e70完成结果与裁决)。默认JSON／传输／工具权限保持E69，本页不维护第二份进程启动规范。

## E69剩余40.914ms：实施前冻结（2026-11-13）

目标：追踪E68 run0/scan/block10的event−poll +40.914ms。旧跨度可分为provider +17.379、全部工具 +12.468、父Popen调用 +5.865、余项 +5.202ms；Popen是父调用返回时间，不等同子进程main之前的完整启动。旧样本没有HTTP内部、子main与fixture时间戳，不能追认具体系统事件。

先保持默认纯C yyjson／heap和E68安全退出事件不变。独立实验构建只观察HTTP入口、connect、发送、读EOF、返回的单调墙钟／线程CPU，以及CLI main／任务边界和原工具RAW时钟／子main数值见证；不插桩JSON分配。HTTP各阶段相互不重叠，provider包含HTTP，工具包含启动与回收，RAW不可与MONOTONIC跨域相减。CPU差不是精确纯调度，缺失的签名／loader／IPC边界仍未知。

同输入、同回复、同权限、同执行次数轮换secure poll/event；另以同线程fixture／独立进程fixture隔离测试服务协调，增加只读无进程工具控制。fixture记录接收完整请求／响应发送／关闭，公开只发布数值与合成标签，不发布端点或正文。观察器对照与无观察器最终验证分列；所有失败、最差对、预热行保留，不因波动剔除。

仅当阶段干预可重复支持原因才改变生产策略；不能通过放宽沙箱／敏感检查、跳过宿主环境保护或重跑工具预热来压低延迟。若证据指向环境非CPU等待而没有稳定策略差，应保留现行策略，明确没有新的运行时提速。若小包发送是可重复成本，可实验合并header/body发送，必须保留EINTR／部分发送及原协议／安全检查，先独立门禁再换未测任务验证，不自动采纳。

追加E69独立证据、CSV、图、源码hash和发布清单；旧69证据／47图原字节不变。新任务至少两轮、两预热＋九评价配对，按provider／工具／启动／余项分列，不能将回环结果称为云推理收益。无真实模型／Native／Windows验收。

### E69完成结果与采纳裁决

旧40.914ms只能按现有跨度分解，不能事后重建HTTP内部或OS事件。144正式诊断由旧传输／候选各72组成，含read无子进程控制和scan进程工具、thread／process fixture轮换；72未拆resolver初测、8smoke、36独立观察器任务另存。JSON未插桩／未改分配。旧scan/process/event两请求解析中位0.388ms、socket连接0.199ms、发送0.022ms；候选解析／转换显示0.000ms（粗时钟非零成本）、连接0.187ms、发送0.019ms。receive、线程CPU、服务器发送／关闭交付边界单列，不能把全部非CPU时间称为调度。

176新任务（877行hash／321行scan，两轮、每格2预热＋9评价、四策略）全部通过。候选event−旧event完整任务中位依次+0.824／+1.213／−1.956／−0.302ms，整体逐对中位+0.2395ms，20/36回退、最差+9.699ms；provider逐对中位−0.2635ms、34/36更快。**候选未通过端到端采纳门槛，默认HTTP恢复原E68精确字节**；`tests/fixtures/agent_http_numeric_20261113.c`仅为不可变历史候选，`--numeric`实验构建，不是运行时开关或第二份现行规范。

相同旧event二进制A/A最差完整任务+14.370ms，其中test.run +15.362ms、provider仅+0.089ms；诊断最慢event工具49.458ms中main前45.989ms、正文0.192ms、EOF回收1.140ms，父spawn调用0.179ms。支持剩余工具波动主要在正文前且不必由策略差触发；缺少内核／签名／loader／IPC边界，不能将其全称为系统调度或证明原40.914ms同因。只读无子进程控制也有provider波动，send稳定微小；没有支持合并发送、共享JSON池或放宽沙箱的证据。

旧event−poll在四新任务格完整任务中位−11.556／−8.278／−11.128／−12.350ms，36评价对9回退、最差+3.278ms。E68仍有可测收益，但新较小尾部不证明历史40.914ms永久消失。观察器同负载read／scan完整差中位+1.231／−1.126ms，范围−0.329至+2.683／−7.542至+7.198ms，不能把负数称为观察器提速，也不从最终性能中扣除。普通／完整SAN的JSON50/50、181断言、40CLI与新增数字／localhost字节协议及拒绝测试通过；恢复后最终默认完整回归通过。默认运行时没有本轮新提速／权限改变；无真实模型／Native／Windows实测。

证据见[E69](../evidence/cli-latency-20261113.json)，报告／CSV／图登记在成果入口。旧69证据与47图保持原字节。实测候选源码hash指向冻结fixture；实测builder旧hash保留在build记录，后续仅加显式fixture复现入口，不能把新helper hash冒充旧测量生产者。

### E69复现

先生成E68入口的50-case fixtures，构建当前安全默认；性能、编译和SAN串行。用新目录，不复用已存在目录。poll重建仍使用E68单行退出策略反向控制，不能用legacy JSON的before-agentctl。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_default.py --out build/e69-base
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_latency_poll.py --base build/e69-base --out build/e69-poll
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_cli_latency.py --base build/e69-base --out build/e69-clocks
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_cli_latency.py --base build/e69-base --out build/e69-numeric --numeric
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_cli_latency.py --build build/e69-clocks --stage diagnose --out build/e69-diagnose
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_cli_latency.py --build build/e69-numeric --stage diagnose --out build/e69-candidate-diagnose
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_cli_observer.py --build build/e69-clocks --plain build/e69-base/current-agentctl --out build/e69-observer
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_cli_latency.py --build build/e69-numeric --stage fresh --before build/e69-poll/agentctl-poll --current build/e69-base/current-agentctl --after build/e69-numeric/agentctl-numeric --out build/e69-fresh
```

## E68延迟归因：实施前冻结

目的：拆解E67首轮segment/block7的+101.195292ms，不从微基准推断原因。旧记录可重放：tools +76.633ms（test.run +77.727ms、文件工具合计−1.094ms，按实际跨度重算），provider +12.162ms，完整任务扣二者残差+12.400292ms；segment跨度包含工具，不再相加。旧日志缺少解析分配／进程内部时间，无法事后补造。

实验保留默认纯C yyjson与已有simdjson可选实验。yyjson可在一个DOM遍历中做多字段提取／检查；本工程目前还有完整深度遍历和unique扫描，不能把这当作库只能做一件事。simdjson On-Demand可按需联合消费字段，但仍须完整检查未知字段、UTF-8／转义／尾随数据；不以跳过校验制造性能收益。本轮不改变默认JSON安全语义、不启用simdjson自动回退、不复制HPC。

先建立诊断专用构建：保留当前yyjson严格路径，通过生成的私有翻译单元计根／参数read、doc释放、库内malloc/realloc/free的墙钟和线程CPU，记录调用数与请求字节／live／peak。对照相同校验的调用内1MiB固定池，heap对照保留同一栈框架；池只作分配隔离，返回前借用失效，非默认策略。诊断时钟／记录本身有开销，须另列普通构建对照，不拿插桩时间冒充默认精确成本。

真实CLI诊断拆出main进入→配置／保护准备→任务开始→退出，使用同一CLOCK_MONOTONIC与父进程对齐；TestRunTrace仍为Darwin MONOTONIC_RAW，子命令见证也用RAW，不能跨时钟相减。受控C命令只把main进入／结束、CPU和结果计数写入已允许的私有TMPDIR；父进程在原清理前读取数字，工具正文保持固定，配对请求必须逐字节相同。不扩大目录、文件／网络、环境、外发或exec权限，不在子进程调用不安全回调。诊断wait4计子进程CPU；启动、输出、EOF、reap和原沙箱prepare/cleanup分列。

同负载诊断：普通secure构建、插桩heap/poll、pool/poll、heap/event、pool/event，轮换顺序；原printf任务与新受控短命令各2预热＋7评价block，全部保留。event为原有有界EOF退出事件／1ms竞态回退，保持非tail的状态头／正文和一次执行语义；先只在诊断构建比较。另做相同8形状的无工具JSON重放，隔离malloc/free量级与观察开销。不得将未知时间都归到调度或分配。

插桩控制修正：逐次分配的时钟／跟踪本身会放大heap相对pool成本，因此另加heap_quiet／pool_quiet关闭分配跟踪的同框架微重放；两者仍有相同document／release时钟，不能把带计数差直接当作malloc收益。旧带计数数据原样保留。池侧零libc调用不等于零存储，保留1MiB调用栈容量且不采用到默认路径。

有实测原因才选择候选优化；若EOF轮询确有可避免等待，独立比较原poll与保持权限／输出完全相同的event候选，不混入pool改变。新任务使用文件校验和与行扫描，固定输入／精确结果／动作与输出相同；普通非插桩构建做两轮各2预热＋9评价对，另列诊断样本与观察器开销。不稳定或负结果也保留；无可靠收益不强改默认。

候选已依据90次正式诊断选择：保留默认heap、不引入1MiB池，只让普通非tail observed/default/traced命令复用原event_reap=2；约11ms poll有可测改善空间。具体收回所有权／取消／失败回退见[D-EXEC E68](test-sandbox-v1.md#e68退出回收候选2026-11-13实施前冻结)。新任务验证之前不将诊断微秒差等同整任务收益，也不把77ms工具增量全归到10ms轮询。

诊断追加控制（先于新任务正式验证）：新复制payload的每组首执行可有约300ms启动到main、body仅微秒，形成顺序／冷可执行文件混杂；不能将其算成yyjson或回收回退，更不能倒推旧printf的101ms原因。原90行全保留，另补45行tiny同inode／路径预热后复用（5策略×9block），不删除全局缓存或关闭系统检查。正式hash／scan每轮／任务共用一个workspace及payload inode，经2预热对后比较9评价对；CLI进程及每次沙箱私有目录仍全新，输入／产物核对不放宽。此数据只证明暖应用文件的收益，冷启动另列不做隐藏。

E68新证据／图／CSV独立登记，先冻结旧68证据／46图和实测源码／二进制。正确性沿D-JSON完整50案例、错误原子性／恢复／OOM及原权限／OS回归；进程策略改变同时由D-EXEC维护。Windows、Native推理、模型质量及云端等待不在本轮验收，不调用本地0.6B或真实云模型。所有私有日志／数值见证留build，公开只含合成标签、数字、hash和公共上游来源。

### E68已完成结果

135诊断任务（90原对照＋45复用payload）、528无工具重放block及88新未插桩任务独立保留。复用tiny时heap/poll EOF等待中位11.004ms，heap/event 1.129ms，pool对照也相同量级；因此默认只复用既有event_reap=2，未采用池或修改默认JSON代码。quiet同框架微重放heap/pool中位：单调用1.605／1.460us、8调用5.790／5.365us、48KB 6.870／6.410us；这些带相同document时钟的控制差为亚微秒，不支持分配是101ms主因，也不证明极端压力下永不阻塞。

新复制payload首策略启动到main中位307.450ms、body3.21us；后续策略24.115ms。复用inode后首策略21.513ms、后续20.211ms，body约2us。冷启动观察与原printf不是同一任务，且启动内签名／loader／缓存／IPC／系统调度未分别证明。最初将malloc宏替换误作用于allocator字段导致编译失败；随后选择最后编译的diag/fault对象而非实际链接对象导致观察器未启用；均保留日志，修正后以profile数量／live归零门禁重新验收，旧100结果不当机制证明。

新hash／scan两轮各9评价对，event−poll完整任务中位：−9.780／−6.282／−0.148／−7.315ms；test.run分别−9.685／−8.705／−7.557／−8.968ms。88任务全部通过，36评价对27快／9回退，最差+40.914ms保留。不能把降低约10ms等待说成旧101ms全消除，或推广到冷应用、云模型／Native吞吐。

普通／完整SAN各50/50、181断言与40真实CLI安全案例通过；默认非tail新增EOF早于退出、exit7、一次追加、小容量不执行、超时杀后代、30次快速退出在SAN与完整make test通过。旧68证据／46图原字节不变；[E68证据](../evidence/json-latency-20261113.json)与[报告](../benchmarks/README.zh-CN.md#e68--101ms归因启动分配与eof回收等待)记录源码／二进制／命令和全部负结果。

### simdjson保留范围

“一次解析”“一次遍历”“单次物理扫描”是不同口径。yyjson返回DOM，应用可以在一次object/array遍历中联合做字段提取、类型／重复检查及统计；本项目还有独立深度遍历和unique扫描，属于可优化的适配层，并非库只能做一件事。simdjson On-Demand用迭代器按需消费，可减少不必要实体化，但默认只完整验证消费的值；cxf继续保留E66全量walk／C ABI路径，不允许跳过未知字段或提前执行尚未整包校验的动作。参见[yyjson0.13.0 API](https://github.com/ibireme/yyjson/blob/0.13.0/doc/API.md)及[simdjson5.1.1说明](https://github.com/simdjson/simdjson/blob/v5.1.1/doc/basics.md)。

当前simdjson仍是实验，可按E66入口重建；没有自动回退、默认C++依赖或声称已通过E67新增id／function_call门禁的统一验收。

### E68复现

新目录执行；编译、正确性、性能串行，当前仅macOS受限工具已验收。先用tools/bench_json_compare.py生成50-case fixtures，再构建当前secure默认基线；**fresh的poll对照必须保留yyjson**，不能用build_json_default的legacy JSON before-agentctl代替。build_json_latency_poll.py按E68公开单行差异重建poll控制，不改源码，并校验其agent_basic源码hash与旧基线一致；此复现只适用于E68测量源码，后续变更须新编号。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_compare.py --fixtures build/json-latency-fixtures-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_default.py --out build/json-latency-base-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_latency.py --base build/json-latency-base-replay --out build/json-latency-diag-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_latency_poll.py --base build/json-latency-base-replay --out build/json-latency-poll-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_latency.py --build build/json-latency-diag-replay --fixtures build/json-latency-fixtures-replay --mode qualify --out build/json-latency-qualify-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_latency.py --build build/json-latency-diag-replay --fixtures build/json-latency-fixtures-replay --mode micro --out build/json-latency-micro-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_latency.py --build build/json-latency-diag-replay --fixtures build/json-latency-fixtures-replay --mode micro --quiet --out build/json-latency-quiet-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_latency.py --build build/json-latency-diag-replay --mode diagnose --out build/json-latency-diagnose-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_latency.py --build build/json-latency-diag-replay --mode diagnose --reuse --case tiny --out build/json-latency-warm-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_latency.py --build build/json-latency-diag-replay --mode fresh --before build/json-latency-poll-replay/agentctl-poll --after build/json-latency-base-replay/current-agentctl --out build/json-latency-fresh-replay
```

## E67默认迁移：现行契约与验收

本节在实施前冻结，以下验收结果实施后补入；“目标”现已按下述范围交付。

采用纯C yyjson0.13.0替换默认HTTP响应解析，依赖源码／MIT许可／固定上游hash仅将yyjson纳入third_party/yyjson白名单，离线make不联网；不带simdjson、C++或HPC／Go。E66的“依赖仅在build”属于旧实验范围，本轮默认依赖是明确例外。旧解析器完整源码作为不可变历史fixture，只供对照重建，不提供运行时切换或出错回退。

默认actions、单动作包装、parse_tool_call、parse_response及仅文本辅助统一完整JSON／UTF-8／转义／尾随数据和深度检查（输入≤64KiB、值深度≤64）。选中choices/message/role/content/tool_calls等字段重复拒绝；动作路径所有call的function/name/arguments及内层唯一args严格校验，最多8条。parse_response保持只取数据文本的兼容语义，不将tool_calls转为控制；仅文本辅助继续拒绝任何工具／function_call、非assistant或非stop完成。

动作入口也拒绝旧function_call控制字段和重复tool id。输出沿caller capacity，不新增16KiB硬上限（16KiB是本轮微基准容量）；parse_tool_call兼容入口失败将结构／present清零，调用者必须先检查错误码，不能据present=false擅自回落。空文本保持0字节，不伪造成功。原数据API不准入／验证内层工具schema，完整动作API才具有工具准入语义。

根DOM与最多8份嵌套参数DOM仅在同步调用内存活，业务只保留短期视图；全部校验及总输出预算成功后才编码，失败out_len/count归零且原输出缓冲不变。无静态parser／共享池／后台线程，借用不越过return；错误与分配失败释放全部DOM，后一次有效输入正常。空content保持现有0字节行为，不伪造完成；普通文本与CALL/DONE格式不补末尾LF，输出沿用canonical编码器。未知字段仍全量语法／深度验证，不扩大任何能力或放宽文件、网络、敏感数据／云外发策略；传输标记truncated时也拒绝。

验收：独立50案例／每字节截断＋输出不变＋同进程坏→好恢复，逐分配点OOM注入、small capacity／多动作原子性，普通及ASan/UBSan；真实CLI非法metadata前／后、非法参数后缀、重复字段、UTF-8及尾随数据均不得工具派发／写标记／泄露；REPL失败任务后新任务成功，原权限／编辑／段／数据策略／OS安全回归。

E67性能不沿用E66数值：新建纯C旧版与纯C默认新版，8形状各2预热＋15评价block×200操作，轮换顺序；诊断分配另构建，不进时间。独立进程测requested peak/live／Darwin heap／RSS／可执行文件字节，明确共同核心和采样盲点。真实CLI同字节HTTP回复、同workspace版本、3读取与串行段各2预热＋9评价对，两整轮；另测长metadata读响应，API等待／工具／完整进程分列，不推断云模型耗时。保留所有负对、失败、前缀及库分配成本；不以更严格校验与原C构成语义等价速度承诺。

旧67证据／45图先冻结hash；E67追加独立证据、CSV、图／provenance和源码／两类发布清单。Native推理与目标Windows不在本轮性能验收内；原生构建入口更新依赖但不跑本地0.6B模型，未实测项明确记录。

### E67已验收结果与限制

实现正本为tests/agent_json.c（含所有响应解析入口）与agent_yyjson.c（固定reader深度65／非标准语法关闭）；agent_llm.c只保留请求／HTTP及调用。默认make、optional Native两个构建入口已补依赖，生产不链接tests/fixtures/agent_llm_legacy_20261113.c，也无错误时回退开关。make自动跟踪新头／vendor依赖，公开源码白名单仅增加固定yyjson四文件和历史fixture。

普通及完整ASan/UBSan：独立50/50（旧版27/50）、4输入逐字节截断全拒绝、小容量输出不变、坏→好恢复；各181断言，4个单调用和18个8调用OOM点全部零泄漏／零发布。各40真实CLI案例：11非法JSON／重复字段／非法后续参数后REPL恢复、13段（含可信丢回执测试专用构建）、4编辑、12数据策略。默认make test全通过，新增HTTP缓冲恰满时三模式拒绝且长度归零。常规CLI没有CXF_SEGMENT_TEST，另有专用fault二进制仅验证丢回执。

272正式micro block（32预热、240评价；每块200次）：单工具旧0.255／新0.260us基本持平，8工具4.905→1.175us，48KB中文23.465→5.735us。短英文0.105→0.135us略慢；旧宽松语义不是等价安全基线，不跨负载相加收益。新临时请求分配峰值931／4,934／176,977B（单／8工具／48KB），live返回后0；后两项不与E66的owner／流式投影峰值混用。独立CLI RSS中位读取2,146,304→2,211,840B、段2,310,144→2,424,832B、长metadata2,179,072→2,375,680B，每格3次。去调试程序264,856→455,336B（+190,480B），只链接系统C运行时；这些都不冒充模型／KV或纯解析器RSS。

两整轮3任务共132真实CLI全部通过，逐对请求正文完全一致；每格2预热＋9评价对。普通读取配对中位第1轮−2.720ms、第2轮+1.386ms，段+2.948／−1.172ms，长响应−0.485／−0.205ms，完整范围及+101.195ms回退保留。启动／工具／系统波动掩盖微秒级解析变化，尚无稳定因果端到端收益。18独立system-time任务测RSS，不进入132次计时。

完整数据、构建命令／源码／依赖hash见[不可变E67](../evidence/yyjson-default-20261113.json)，展示见[报告](../benchmarks/README.zh-CN.md#e67--默认纯c-yyjson完整校验与实测成本)。没有模型调用或Native推理复测；Windows/MSVC/WSL、SSE及既有truncated标志以外的HTTP framing加固仍未验收。有限用例不是任意JSON或框架安全形式证明。

### E67复现

完整源码包含固定MIT依赖，make不联网；新目录不能复用，性能必须等编译／SAN／正确性结束后串行运行。bench_json_default.py的fixtures默认指向本机旧合成目录，异机必须显式传下列新生成目录。E66复现入口保留在文末，属于历史三后端实验。

```sh
PYTHONDONTWRITEBYTECODE=1 make test
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_compare.py --fixtures build/json-default-fixtures-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_default.py --out build/yyjson-default-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_default.py --out build/yyjson-default-san-replay --sanitize
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_default.py --build build/yyjson-default-replay --fixtures build/json-default-fixtures-replay --mode correctness --out build/yyjson-default-correctness-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_default.py --build build/yyjson-default-san-replay --fixtures build/json-default-fixtures-replay --mode correctness --out build/yyjson-default-correctness-san-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_default.py --build build/yyjson-default-replay --mode validate --out build/yyjson-default-validation-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_default.py --build build/yyjson-default-san-replay --mode validate --out build/yyjson-default-validation-san-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_default.py --build build/yyjson-default-replay --fixtures build/json-default-fixtures-replay --mode micro --out build/yyjson-default-micro-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_default.py --build build/yyjson-default-replay --mode cli --out build/yyjson-default-e2e-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_default.py --build build/yyjson-default-replay --mode cli-memory --out build/yyjson-default-memory-replay
```

## E66实验契约（历史）

以下“默认未替换／待迁移”等为E66当时状态；当前行为以上方E67为准，旧性能只对应旧hash。

### 目标与基线

比较本地LLM响应到规范agent.action的三条路线：当前手写C解析器（冻结的原函数）、simdjson On-Demand经C ABI、yyjson经C适配。请求序列化、HTTP、文件／进程工具、策略和回执保持相同；不能把只校验JSON的时间与完整工具提取比较。成熟库从官方release解析到固定tag／文件hash，依赖放忽略的build目录；下载／编译不进入性能样本。

业务投影、预算、动作生成、指标和调度代码用C实现，simdjson只在独立C++翻译单元中提供解析事件。HPC只借鉴共享输入、同步借用、坐标／片段交付和独占owner的架构；本轮不复制其Go算法或AGPL源码。无Go、CGO、第二套完整聊天／DTO树。yyjson自身DOM作为依赖成本如实计入，不另建一份业务值树。

### 输入、语义与安全

- 输入是同步借用的不可变UTF-8字节，最大64KiB；动作输出最大16KiB；每响应1–8个工具调用、工具名／参数沿原协议容量。投影深度以根为0、所有值计层，上限64；yyjson内部以根容器为1计数，库限65后再由共享C投影严格检查值深度64。超过或容量不足拒绝，不截断动作集合。
- 新后端完整检查JSON、UTF-8、字符串转义、尾随数据和数字语法，包括未选字段。只使用choices[0].message；其它字段仍校验。选中协议字段的重复键、错误类型、非法工具名、工具参数中的NUL和缺失必需字段拒绝；arguments必须为JSON字符串且解码后为仅含args字符串的对象。已有普通文本DONE／CALL规范化按原通道语义处理，不擅自补末尾LF。
- JSON正确性、协议正确性、权限准入分别验收。独立oracle给出合法／非法及预期完整动作字节；原解析器若接受非法数据或拒绝合法等价输入，保留为基线负结果，不放宽新后端标准以制造一致。发现既有差异先单列，不以本轮对照默默重标原源码结果。
- 三后端均只生成动作，不直接执行。out_len/count仅在整份响应和所有参数验证完成后发布；错误不能派发前缀。成熟库不能赋予能力、绕过秘密检查、扩大目录／网络授权或把未知效果重标成功。真实CLI对照复用已有策略／工具／串行段，损坏及越权输入只能在合成工作区测试。

### 所有权、重复工作与失败

每个实验owner持有独立解析状态，不并发重入；嵌套arguments使用独立的有界解析状态，不能在外层文档存活时重置同一parser。C投影同步消费事件，输出复制必要的name/args，借用不跨parse/reset/owner销毁；没有长期保留整份响应。selected call使用有界临时C状态，避免两遍parse_one_call；未完成输出绝不发布。

输入容量分两种：tight只保证len字节，simdjson必须计入padding缓冲复制；padded由可信owner额外保证所需可读padding，才可借用。测试全部输入字节、容量、布局相同，不假定const char*后天然安全。实际CLI旧接口没有capacity证据，候选必须走tight路径。解析／库内临时缓冲与canonical输出、RSS分别计量；不因使用SIMD或On-Demand就声称零复制。

错误、超限和解析异常返回明确错误、out_len/count归零；已用资源在owner销毁前清理。C ABI捕获C++异常，不穿越C；没有后台线程或网络。可复用owner在失败后须能接收下一份正常输入。cold仅对有状态候选每次建立／销毁解析器；原C无状态，实验owner在计时外建立，不能给基线人为加入分配。steady重复使用状态。首轮全后端逐次建立实验owner的数据保留为控制口径修正前的辅助证据，不与修正后主样本合并。

### 冻结负载与计量

性能使用8个公开合成形状：短英文文本、中文／emoji文本、单工具、嵌套转义工具、8工具、3步串行段、8KiB未选metadata、48KiB未选metadata。完整预期动作相同；metadata既不能跳过合法性，也不能当作工具输出。每格cold／steady、tight／padded，三后端顺序逐block轮换，2预热＋9评价block，各200次。全部行保留，不按最快样本选路；评价只用正确合法输入，错误输入单列正确性与诊断。

不插桩O2／O3一致优化级别二进制计wall与线程CPU；SAN只做正确性。重复工作及复制用单独诊断构建：现有函数精确计parse_one_call／解码／键查找调用及可观测memcpy/memmove；候选记录根／参数解析次数、C输出／scratch复制和padding整文复制。逻辑调用不是CPU物理加载；第三方内部阶段／复制不能可靠观测时记null，不补估算。

内存另用独立进程：显式scratch／输出容量、可追踪分配的live／peak／累计字节、Darwin allocator在owner前／后／释放后采样、进程最大RSS分栏。实验owner的152B另标，不属于原C解析器堆；内存流程先执行正确性检查，RSS包含该初始化及fixture/oracle，不能当作纯解析器RSS。采样峰值不冒充真实瞬时堆峰值；库的capacity不冒充分配总量。yyjson allocator可追踪，simdjson内部不可见部分明确边界；cold与steady均包含各自应该承担的初始化／重置成本。

端到端使用相同合成HTTP回复、真实agentctl及文件／受限进程工具，固定工作量与输出。分别计provider、工具、请求／响应字节和进程完整耗时；复用串行段正常／失败／回执丢失／越权套件。HTTP回环及本地工具时间不是云模型推理；本轮不调用本地或云端模型，避免网络与模型决策掩盖解析差异。重跑直接相关默认安全回归，保留所有未通过／容量／负开销结果。

### 验收、证据与裁决

先冻结基线源码／旧66份证据／44组图hash，再运行新后端普通和ASan/UBSan正确性、全切片／转义／重复／嵌套／容量／错误恢复及受控CLI测试；Windows只记录实现／构建边界，未实测不声称通过。

新E66记录依赖版本／许可／源码hash、构建命令、机器、全部样本、正确性差异、诊断、内存与完整任务。报告生成器注册CSV／汇总／新图，状态／适配／CHANGELOG与两类发布清单同步，旧证据不覆盖。依赖源码／二进制及私有运行文件不入展示包；自有适配、公开来源与hash可入包。

本轮以数据给出候选建议，默认替换须同时通过现有权限／错误行为门禁，且端到端或资源成本有可解释收益。只快于自身旧实现、只在长ASCII有收益或以多内存换速度，都不能写成普适提升。未完成项按真实进度记录，不因部分测试通过而声称接入默认Agent。

## E66实现与裁决（2026-11-13）

实现位于tests/json_compare.c／.h（C状态与投影）、json_compare_yyjson.c、json_compare_simdjson.cpp（仅C ABI桥接）及json_compare_cli.c。上游依赖固定为simdjson5.1.1和yyjson0.13.0，公开来源／许可／文件SHA见docs/dependencies/json-libraries-20261113.json；源码下载到忽略目录，不将依赖二进制或HPC整库入包。C业务实现不依赖Go／CGO，simdjson自身仍需C++17。

普通和完整ASan/UBSan各50案例：原C27/50、两候选50/50；原C接受22非法响应、拒绝1合法转义键。4输入全切片原C各接受4截断前缀，候选0；同owner恢复和小容量零发布均通过。原权限／编辑／段套件通过，另新增协议门禁中原C各2次仍在非法metadata下执行授权追加，候选执行前拒绝。**默认解析器源码未改，完整校验缺口尚未消除；不能以旧权限测试通过宣称默认协议已加固。**

主计时1056block，tight复用的单工具为0.265／0.265／0.295us（原C／simdjson／yyjson），8工具4.630／1.315／1.320us，48KB中文metadata25.080／10.445／6.060us。小输入没有普适收益，simdjson cold单工具0.695us。参数解析8工具由16→8，但simdjson另9次解除借用解析；库内部复制未知，不能称总遍数减半或零复制。

48KB输入的诊断可追踪峰值为152／48,481／177,129B（含152B实验owner，simdjson不含C++内部分配）；独立进程调用后堆增量160／347,200／160B。yyjson的DOM已在调用内释放，不能用调用后160B掩盖瞬时峰值。RSS另列，含程序、fixture/oracle、首轮校验，不代表单独解析器内存。

两整轮84次真实CLI全通过，同block请求正文完全一致。每格5评价对，首轮simdjson读取存在+149.531ms长尾；启动／工具／调度波动远大于微秒解析差异，尚无稳定端到端因果收益。保留全部回退和2112初测block（owner混杂／启动重叠两轮），不并入正式主汇总。yyjson深度边界旧失败、首次编译和采集口径失败也保留。

三个CLI与微基准均链接同一套候选库／C++运行时，以隔离解析路径；进程RSS包括这些共同代码，不是原生产纯C二进制的RSS。端到端对照不能度量“从纯C默认构建引入C++依赖”的安装体积、启动或运行时成本；默认选型仍需独立构建验收，不能从本轮共同链接对照推断依赖成本为零。

主微基准在修正无状态cold计费后重新构建；CLI／诊断／SAN保留release构建，解析适配与核心源码一致，差别只在未使用的基准timing分支。E66分别保存构建命令、二进制hash及修正前／后源码hash；不把不同二进制写成同一实测产物。

裁决：下一阶段优先以纯C yyjson做默认协议安全收口候选；simdjson保留大响应／复用可选路线。本轮没有替换默认后端，也未验收Windows/MSVC/WSL、SSE、真实模型或改变KV／推理代码。完整数值、逐对范围和限制见[成果报告](../benchmarks/README.zh-CN.md#e66--json后端正确性与实际开销)及[不可变E66](../evidence/json-backends-20261113.json)。

<a id="复现入口"></a>

## E66历史复现入口

以下在完整源码仓库执行，目录必须是新的；下载／编译与计时分开。当前CLI安全验收仅macOS，依赖现有受限命令后端；不通过外层环境检查时失败关闭，不关闭工具沙箱绕过。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_compare.py --fetch build/json-deps-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_compare.py --fixtures build/json-fixtures-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_compare.py --deps build/json-deps-replay --build build/json-compare-replay --cli
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_compare.py --deps build/json-deps-replay --build build/json-compare-diag-replay --kind diagnostic
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_compare.py --deps build/json-deps-replay --build build/json-compare-san-replay --kind san --cli
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_compare.py --binary build/json-compare-replay/json_compare --correctness build/json-fixtures-replay --out build/json-correctness-replay.json
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_compare.py --binary build/json-compare-san-replay/json_compare --correctness build/json-fixtures-replay --out build/json-correctness-san-replay.json
PYTHONDONTWRITEBYTECODE=1 python3 tools/test_json_compare_cli.py --build build/json-compare-replay --out build/json-cli-validation-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/test_json_compare_cli.py --build build/json-compare-san-replay --out build/json-cli-san-replay --skip-policy
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_json_compare.py --binary build/json-compare-replay/json_compare --diagnostic build/json-compare-diag-replay/json_compare --measure build/json-fixtures-replay --out build/json-compare-measure-replay
PYTHONDONTWRITEBYTECODE=1 python3 tools/test_json_compare_cli.py --build build/json-compare-replay --out build/json-cli-measure-replay --measure
```

测量不与编译、SAN、正确性子进程或另一组性能任务并行。新结果用新实验编号归档；archive_json_compare.py只冻结本轮已核对目录，不用于覆盖E66。报告生成器离线重放analyze_json_compare.py校验所有派生表，图由render_json_compare.py独立生成，旧图不重渲染。
