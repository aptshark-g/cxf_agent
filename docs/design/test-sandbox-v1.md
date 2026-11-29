# test.run 进程文件与网络隔离 v1

契约ID：D-EXEC。2026-11-01首次冻结；E70完成启动隔离、分组候选未采纳，默认普通非tail退出回收仍为E68事件等待，安全边界仍为E55／E53，E57配方仍可选，E52为历史。D-DATA继续定义敏感名称与凭据规则，本契约负责把限制施加到命令及其后代的系统调用，不能用输出扫描替代。

## Linux 轻量后端（2026-11-19）

Linux 的首版目标、资源预算、清理语义和验收由[跨平台执行隔离契约的 Linux 节](test-sandbox-portability.md#linux-轻量后端)规定。此页以下 E52–E70 的平台事实和计时均属 macOS。

## E70 main前45.989ms隔离（2026-11-13，实施前冻结）

目标：细分E69 baseline/scan/thread/event/block2的工具49.458ms，其中spawn调用0.179ms、到payload main 45.989ms、正文0.192ms、EOF回收1.140ms。旧样本无法补造签名／dyld／内核事件；新同负载隔离只证明可重复机制，不追认该次OS事件。

默认运行时保持E68/E69精确源码与权限。新增仅实验的可信C探针：payload的constructor／main记录RAW时钟、CPU、自己PID的rusage／runnable（API拒绝则记失败或null，不开放process-info）；在已准许TMPDIR写纯数值，父进程回收前读取。fixture输入、结果、一次执行和状态保持，页缓存不清、不删除系统签名／dyld缓存、不读全局日志或无关进程。签名仅核验／对自己合成产物做ad-hoc副本干预，不能关闭AMFI/SIP、去签名或改变用户文件。

诊断分三层：原sandbox-exec链；同一现行profile的实验sandbox_init启动器（只比较自身入口／施加策略／exec后，不称为原system工具的精确内部时间）；原沙箱内可信driver再执行同一payload或经同一/bin/sh，隔离额外shell／加载。启动器只在受限工具子进程中运行，完整profile先成功应用再exec，失败退出，禁止修改父进程或降级无沙箱；不做生产替换。比较constructor与main、同inode热执行／全新副本首次执行、受限内DYLD_PRINT_STATISTICS观察（无输出也保留），CPU/runnable观测不当成精确调度全分解。观察器本身及新launcher的额外exec开销单列。

待诊断后才冻结候选。可尝试部署者明确的简单命令`exec ./payload MODE`配方减少shell残留；只适用于该固定命令，不自动重写任意shell、trap或流水线，不更改退出／超时／杀组、环境／fd、敏感文件／网络／外发约束。若无稳定收益保持默认并保存负结果。换未测输入，两轮各2预热＋9评价配对；先普通／SAN的正确性与文件／网络／敏感／失败关闭门禁，再串行测性能。所有失败／冷行／负对留存，E70新证据、图、CSV、源码及发布清单独立追加，旧70证据／48图不改。无真实模型／Native／Windows性能声明。

### E70诊断后候选冻结

66次诊断已见：普通简单命令的payload与被回收PID一致，shell已exec，不能宣称额外加exec节省一个进程。热启动main前约16.5ms；实验同profile启动器策略应用中位9.860ms／CPU9.288ms，目标constructor到main约0.03ms。DYLD统计变量在payload可见但本机未输出统计，不补造dyld分项。runnable累计可小于同段CPU，属于不可直接相减的负对，不能发布精确run-queue／阻塞分解。

候选改为复测E57有界regex并集表示：沿用原变换（旧1765路径结果属E57，本轮另建当前460路径语料），仍逐条复核公共前后缀与容量，不减少任意deny，不改扫描、allow、日志或临时目录。只在私有编译副本替换sandbox实现，默认不改。先补当前普通／SAN C门禁、真实15组OS及敏感策略，确认等价后比较同profile语义的施加成本，再用733行hash／577行scan新任务两轮轮换原A／原B同二进制与grouped。冷文件签名核验／重签名试验与热完整任务分开；采纳须同时通过安全门禁及新任务端到端验收，否则保留默认和负结果。E57旧C++回退不能改写或据此自动升级。

### E70完成结果与裁决

132正式诊断（原／分组各66）、42新inode冷控制、6初版smoke及7诊断门禁分开。热普通main前中位16.508ms／CPU14.146ms；显式exec 16.564ms／CPU14.254ms，二者payload都与被回收PID一致，不自动重写命令。沙箱内driver的直接子启动与再经/bin/sh中位分别1.518／5.115ms，包含内核、加载和初始化，不能全称dyld。constructor到main约0.03ms只覆盖末段；DYLD统计变量确实到达payload，但未输出统计，缺失分项不填0。

实验同profile启动器应用墙钟／CPU中位9.860／9.288ms；沿用E57有界并集候选后5.242／4.712ms。所有原deny与allow、扫描和日志保持，当前460路径差分0差异、普通／完整SAN各561 C、各15组实际OS门禁通过。诊断启动器最初误接显式OFF负对照，修正为仅替换原sandbox-exec作业后独立15组OS通过；它不进入默认执行链。短runnable delta小于CPU的负对及100ms busy/sleep校准保留；不以它发布精确run-queue／阻塞分解。

冷控制copy／pre-verified／ad-hoc-resigned首次main中位320.861／323.421／323.439ms，重复21.104／23.516／23.050ms；核验与重签没有消除冷启动。签名验证成本与内核执行评估不是同一观测，不能据此认定全部是AMFI或全部不是签名；未清OS缓存、未关闭AMFI/SIP、未改用户产物。编译／签名准备成本与执行时钟分列，不能免费抵扣。

198无插桩新任务：两轮733行hash、577行scan、613行C++，每格2预热＋9评价、原A／原B相同二进制与分组轮换。hash／scan完整中位差−6.150／−4.518／−5.025／−3.277ms，3/36回退、最差+10.720ms；C++显式同Xcode／SDK／C++17／O2／macOS26目标，两轮完整反慢17.234／1.287ms，11/18回退、最差+194.853ms，宽幅正负不能全归到regex表示。因此**不采纳到默认**，同E57旧负结果一起保留，179份原运行时源码hash全同。候选仅由`--grouped`实验builder生成，无默认配置／运行时开关。普通默认完整回归是相同源码的E69验收，本轮不冒充新推理／模型成绩。

首次C++对照完成4条后，run0/block1/grouped工具exit0、结果78464和两次provider均正确，但服务进程的最后一条post-close日志落盘前被收尾，误报仅一个请求；原日志／4条样本保留。E70在完整CLI结束时先停计时，再有界等待最多200ms确认两条fixture日志后退出，整轮在新目录重测66次全部通过。该等待不加入或扣除完整任务时间，不选择性删除性能负对。

旧45.989ms样本无法事后补足内部边界；新原实现热普通最大23.920ms，未完整重现该尾部。当前只能确认稳定策略应用成本、冷inode效应及简单命令的进程结构，不能精确排除签名／VM／loader／调度。原始资料是[Apple dyld观测](https://developer.apple.com/library/archive/documentation/DeveloperTools/Conceptual/DynamicLibraries/100-Articles/LoggingDynamicLoaderEvents.html)、[XNU task计数](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/kern/task.c)和[exec安全路径](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_exec.c)；上游main不是本机内核计时证据，没有复制上游实现。

[E70证据](../evidence/launch-stages-20261113.json)包含实际构建源／二进制／生成副本hash、当前复现helper版本及负结果；[成果入口](../benchmarks/README.zh-CN.md#e70--main前沙箱应用冷文件与启动链隔离)列CSV与新图。旧70证据／48图不改，源码包与成果包白名单重建，无实际端点／key／配置／私有日志／二进制纳入，无推送。

### E70复现

仅macOS；新目录、串行构建→正确性→性能，不清缓存。从`build_json_default.py`得到当前安全默认base；`--grouped`只在私有副本合并表示，默认源文件不改。完整SAN先另建`--sanitize` base再对builder加`--sanitize --grouped`，不能混用未完成构建。OS权限测试需要能真正运行Seatbelt的宿主环境。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_json_default.py --out build/e70-base
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_launch_stages.py --base build/e70-base --out build/e70-original
PYTHONDONTWRITEBYTECODE=1 python3 tools/build_launch_stages.py --base build/e70-base --out build/e70-grouped --grouped
PYTHONDONTWRITEBYTECODE=1 python3 tools/check_launch_equivalence.py --before build/e70-original/patterns --after build/e70-grouped/patterns --out build/e70-equivalence.json
PYTHONDONTWRITEBYTECODE=1 python3 tools/qualify_launch_stages.py --build build/e70-original --out build/e70-qualify
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_agent_sandbox.py --binary build/e70-grouped/agentctl-grouped --report build/e70-os.json
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_launch_stages.py --build build/e70-original --mode diagnose --out build/e70-diagnose
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_launch_stages.py --build build/e70-grouped --mode diagnose --out build/e70-grouped-diagnose
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_launch_stages.py --build build/e70-original --mode cold --out build/e70-cold
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_launch_stages.py --build build/e70-original --binary build/e70-base/current-agentctl --after build/e70-grouped/agentctl-grouped --mode fresh --out build/e70-fresh
PYTHONDONTWRITEBYTECODE=1 python3 tools/bench_launch_stages.py --build build/e70-original --binary build/e70-base/current-agentctl --after build/e70-grouped/agentctl-grouped --mode fresh --cpp-only --out build/e70-cpp
```

## E69归因边界（2026-11-13，实施前冻结）

继续隔离E68最差+40.914ms。默认保持E68事件回收及全部E55／E53权限、环境、超时与一次执行保证；只用实验构建增加CLI入口／工具阶段数值观测。同负载poll/event、无进程只读控制、fixture线程／独立进程控制区分provider、宿主启动和工具波动。子程序沿用已授权TMPDIR写数值见证，不增加文件或IPC能力；所有clock域与相交跨度按[D-JSON E69](json-backends-v1.md#e69剩余40914ms实施前冻结2026-11-13)分列。找不到稳定因果改进时不修改默认进程实现，不删负对。

E69已完成：默认进程实现逐字节保持E68。新任务event−poll四格中位快11.556／8.278／11.128／12.350ms，但9/36回退保留。A/A工具跨度也有15.362ms差；诊断event工具main前45.989ms／body0.192ms，未精确归因内核／签名／loader／IPC。未通过端到端门槛的数字回环候选未进默认；最终完整回归通过。全部时序与负对见D-JSON E69，不将时间边界观察升级为OS因果证明。

## E68退出回收候选（2026-11-13，实施前冻结）

E67的+101.195ms中旧工具跨度增加76.633ms，原数据不足以还原该次启动／分配／调度。E68同负载诊断的heap/pool均有约11ms EOF后poll等待；已有退出事件＋竞态1ms回退将中位降至0–1.1ms。候选仅让普通非tail的test_run_exec_observed（及其默认／traced包装）复用test_run_exec_full已有event_reap=2；显式output/prefill策略不变。不修改沙箱profile、宿主环境保护、目录／文件、网络／IPC、命令、超时／输出或执行次数，不减少任何准入检查。

退出事件不等于回收成功：仍只在waitpid确实返回该pid后置finished。EOF后才注册EVFILT_PROC／NOTE_EXIT，FD_CLOEXEC；注册期间退出时立即重试waitpid，ESRCH／退出通知后可用1ms有界重试；其它失败回退原10ms poll。所有队列在完成／取消／超时关闭，超时仍杀进程组并完成回收、最后清理私有沙箱目录。无全局信号handler、后台线程或丢弃子进程。非macOS保留原poll回退与现有失败关闭平台边界。

已按该单行策略验收：普通非tail默认／observed／traced均复用event_reap=2，显式output模式不改；JSON仍为原heap。EOF等待中位11.004→1.129ms；新hash／scan四格完整任务配对中位快9.780／6.282／0.148／7.315ms，9/36回退、最差+40.914ms也保留。正常／SAN各40CLI和JSON50/50／181断言通过，新增默认EOF早于退出／非零退出／一次执行／小容量拒绝／超时杀后代／30退出循环在SAN和完整默认回归通过。冷应用启动另列，未触碰签名、沙箱、环境或网络检查，也不声称原101ms完全解决。

换新文件hash与行扫描任务，以未插桩secure poll／event普通构建比较两整轮各2预热＋9评价对；精确结果、字节／请求／工具次数一致。保留负对、观察器开销、初测编译／诊断链接失误和原101ms，不称全部尾延迟已解决。验证默认／SAN的退出码、超时、无限输出、fd／后代、文件／网络、敏感数据与原段／编辑／JSON恢复；Native模型与Windows未实测，历史推理性能不升级。JSON归因及证据唯一入口为[D-JSON E68](json-backends-v1.md#e68延迟归因实施前冻结)。

## E56／E57目标（2026-11-02，实施前冻结，现已验收）

排查E55绑定后的C++约59ms中位残差与宽幅波动。先复核旧配对中的工具内部user／sys、墙钟及外层差值，再用相同Xcode／SDK、相同源码和编译参数对照空编译器、预处理、语法分析、目标文件、链接和程序运行。完整工具墙钟、子进程阶段和父进程prepare／spawn／EOF／cleanup分列；阶段之和不能和独立整编译任务直接相加。观察真实driver参数、模块文件与头文件数，不能仅凭CLANG_MODULE_CACHE_PATH存在就推断使用了模块缓存。

仅使用合成源码和既有文件／网络策略。off对照也有任务私有HOME／TMPDIR／模块目录；on不开放用户缓存、IPC、网络或新增系统目录，不关拒绝日志，不删除全局缓存，不主动逐出OS页缓存。页缓存冷热、系统调度与执行签名延迟未直接观测时明确保留不确定性。所有性能测量串行、无SAN，与正确性任务分开，至少2预热＋7评价block、模式轮转／倒序，保留所有负对及未复现旧59ms的结果。

根据E56诊断再冻结优化方案，可比较任务私有PCH／模块或SDK元数据缓存；冷准备／验证／清理成本必须计入完整任务，多翻译单元的摊销与单文件分开，不能把预先生成的缓存当免费。编译器、SDK、标准、优化级别、输入与程序结果保持同组一致，禁止隐式换编译器、改变模型代码或自动重写部署命令。若只证明构建配方改善，产物明确为可选命令示例／测试工具，不扩大成默认agent或推理提速声明。

E57在方案冻结后换未测过的C++任务验证；任何运行时变化先补本节所有权、失效与验收约束，再跑相应安全／SAN／Native回归。未改变运行时则逐文件核对E55源码哈希，功能／模型验收仍标实际版本。新增E56／E57证据，旧56份证据与40组图不覆盖；报告、CSV、图、状态与发布清单同步，暂不推送。

本轮预检已发现隐含target不等：E55同编译器／SDK下，off默认arm64-apple-macosx26.0.0，on为10.4.0，部署版本宏也不同。原E55输出一致不足以证明编译语义一致，旧数据标为带此混杂因素的历史读数，不改写。E56／E57固定相同显式`-mmacosx-version-min=26.0`，核对driver triple与宏后再比较；不开放sysctl或其他系统权限，不自动决定用户工程的部署版本。先前交叉使用预处理文件导致可用性报错的探针保留，不混入正式样本。若只调整构建配方，既有C运行时不增加自动缓存或目标推断逻辑。

拟评估的运行时优化仅限敏感名称regex分组：把现有逐条同动作deny表达式按完整表达式的并集`(r1|r2|...)`组成不超过511字节的组，保持原模式顺序、锚点、大小写与目录分量规则；所有allow、配置／inode／硬链接拒绝和日志不变。不生成一个超过解析器容量的大表达式。每任务局部缓冲、无跨任务缓存；单条模式／分组／profile溢出失败关闭。合并等价性由独立逐条匹配与实际生成组匹配的路径语料对照，以及全部OS越权／泄露测试验证。只有诊断与新任务证据支持时才启用；若回退则保留旧默认与候选负结果。缓存类构建配方继续只作独立实验，不自动改编译参数或忽略缓存校验。

分组可提取各原式完全相同的固定前缀`(^|/)(`与后缀`)(/|$)`，将中间主体作并集；生成时逐条核对前后缀，遇到不同结构失败关闭，不按猜测裁剪。这样减少对同一路径反复执行相同目录边界检查。E57冻结新任务为两个不同STL单文件和3／5翻译单元任务，比较原逐条on、分组on和off；全部显式固定相同部署版本、编译器、SDK、标准与优化级别，重查结果及目标宏，计入完整CLI和各编译／链接／运行阶段。PCH／module／stat-cache的E56结果单独保留，不叠加为分组收益。

E57另比较pch_on／pch_off，完整计入每次全新PCH的生成、全部翻译单元、链接、程序运行和清理。可选工具`tools/run_cpp_batch.sh plain|pch TARGET HEADER OUTPUT SOURCE...`固定Clang C++17／O2与显式部署版本，CXX只作为单个可执行路径，不eval；输入最多32个源文件。plain强制包含同一header，pch使用该header的新私有PCH，二者输入顺序和链接顺序一致。缓存只在本次私有临时子目录存在，保持编译器默认验证，成功／失败均清理，清理失败非零、不重跑。无跨任务PCH复用、不自动用于所有工程、不替代部署者构建系统。功能验收包括单／多文件结果、无效参数拒绝、失败清理、敏感文件／配置读取与网络拒绝；源码更新不能命中之前任务的缓存。

计时质量补充：E57首次脚本漏导入re，随后一次预热任务出现CLI单调钟约274秒、Python mach_absolute_time约0.8秒的计时差异并超时，原因未确定，不认定为PCH回退或框架超时错误。两次运行和全部预热行保留，不纳入正式评价。最终整轮重跑时仅对基准父进程使用caffeinate空闲休眠断言，退出即释放，不改系统电源设置／子进程权限；逐任务记录CLOCK_MONOTONIC和perf_counter，两者差异超过100ms即保留并中止整轮，不选择性删除负对。普通agent超时语义未改。

## E54／E55本轮目标（实施前冻结，现已验收）

排查E53标准Xcode cc多约2.47秒的原因。先在现有安全profile下拆开空进程、工具查找、预处理／编译／链接与重复执行；比较新私有缓存、同次命令内热缓存，以及相同Xcode工具链的直接路径。诊断使用合成源码、最小环境和仅目标子孙进程的观测，不读取无关进程参数或私有日志。系统缓存不删除、不修改全局xcode-select、不开放Mach服务／网络或用户缓存目录。被拒绝操作的日志与计时只作为定位线索，必须用同负载干预区分因果。

若确认工具发现／SDK探测是主要成本，可在保持同一工具链、SDK与命令语义的前提下，提供部署者显式选择的准备方式；不偷偷将Xcode替换为CLT，不在沙箱外执行任意工作区代码。任何新增准备／缓存都必须明确来源、所有权、生命周期、失效与冷启动成本；未知或不可验证的状态失败关闭。默认权限集合保持E53，优化不能靠授予被拒绝IPC实现。

先归档E54诊断，再冻结改进策略与未参与调参的新任务，追加E55配对评价。拆分沙箱准备／启动、命令内阶段与完整CLI，预热和评价分列，保留失败及所有负对。对安全层的任何代码改动重跑542项C、12组OS、策略／基础回归及相应Native验收；只有独立脚本／部署者显式命令优化则不得冒称默认运行时已提速。E52／E53及之前证据和39组图保持原字节，数据／报告／清单同步，不推送。

### E55显式工具链绑定（已实施）

零配置行为和安全profile不变。TestSandbox追加借用的toolchain_bin／sdkroot；启动者必须同时提供`--test-toolchain DIR --test-sdk DIR`，只绑定子环境的PATH前缀与SDKROOT，不授权这些目录、不扩大文件或IPC／网络权限。准备时要求两目录为绝对路径，规范化并检查存在、目录类型、敏感路径与容量；任一参数缺失、含控制字符／PATH分隔符或无效路径均不执行，不猜测另一个目录，也不回退到其他编译器。没有自动读取用户缓存或在沙箱外执行xcodebuild。

绑定后PATH为指定bin加固定系统搜索路径，SDKROOT为指定的规范目录；其余最小环境、私有HOME／TMPDIR和loader变量清理保持。即使显式inherit，也不能靠旧PATH／SDKROOT覆盖绑定；显式off对照使用相同绑定环境，但off本身仍是解除OS限制。两个字符串由部署配置持有至任务排空，规范环境缓冲由每任务AgentSandboxJob持有，退出清理，无跨任务缓存或常驻外部进程。目录内容由部署者管理，更新工具链／SDK须重新验收；当前只测macOS同一Xcode默认Clang与同一macOS SDK，不称任意Xcode工程、iOS或任意工具行为等价。

绑定只影响通过PATH查找的命令；不改写固定命令、Makefile中的绝对`/usr/bin/cc`或显式xcrun调用。这些调用仍可进入旧发现流程。部署者需要时应明确调整自己的构建命令／CC／CXX，运行时不解析并重写shell代码。

新任务在测量前冻结：标准库头文件的校验和程序、两个翻译单元的静态库链接、C++模板程序。每次任务新的CLI与私有临时目录，分别比较off、未绑定on、绑定on；绑定的off作为环境控制另列。编译后核对程序结果及同组编译器／SDK身份，不只看exit=0。记录全任务与命令内计时，所有配对与初始化开销纳入；不将E53旧样本与新任务拼接。另测绑定后敏感文件／配置、网络、fd与父环境限制，覆盖绑定无隐含读取／写入授权、无效参数和不可从模型／JSON更改。

## 默认与授权

TestRunCfg追加借用的TestSandbox指针，NULL也表示默认受限。CLI 各平台默认开启隔离，并保留固定命令、空模型参数、最小环境、有界输出、超时和不重跑语义。以下描述 macOS 默认权限。工作区只读，私有临时目录通过 TMPDIR 提供，网络默认拒绝，系统编译器与运行库目录有限只读授权。Linux 的部署参数、工作区副本和资源边界见[Linux 契约](test-sandbox-portability.md#linux-轻量后端)。

部署者可重复指定`--test-read DIR`、`--test-write DIR`（各最多4个存在的规范目录），显式扩展读取／写入；写入授权同时授予该目录读取。`--test-net deny|allow`独立决定命令网络范围。`--test-isolation off`是显式关闭OS隔离的兼容／诊断逃生口，仍保留宿主结果检查和最小环境；不可由模型参数、JSON热加载或工具输出修改。`--test-env inherit`仍是另一个显式放宽，网络与环境同时放宽会允许命令使用继承凭据出网，不能称通过云HTTP数据策略授权。

读／写授权不覆盖D-DATA默认敏感名称、主／辅助配置和trace。敏感目录、密钥、.env变体包括未来创建的名称；真实路径的规则在内核检查，不能靠绝对路径、符号链接、改名或硬链接别名绕过。启动前扫描允许的可变目录，拒绝/屏蔽已有普通文件硬链接，禁止命令创建硬链接；登记配置的父目录禁止改名/删除。检查有界，超过条目／路径／profile容量或验证失败时不执行。系统目录由管理员管理，不对其全树做逐文件扫描。

## 后端与生命周期

macOS Seatbelt 后端通过绝对路径 sandbox-exec 在执行 shell 前加载 deny-default profile，规则由父进程构造。进程及后代继承限制，默认无 Mach 服务和 AppleEvents 权限。只加入实际工具链所需的系统权限。系统工具／语言已被 Apple 弃用，必须做目标版本验收。后端不可用、嵌套环境拒绝或规则加载失败时拒绝命令。Linux 生命周期由[独立监护进程和任务 cgroup](test-sandbox-portability.md#linux-轻量后端)管理。

父进程建立独立临时目录并准备argv/env/profile，随后沿既有spawn／fork路径启动。标准输入为dev/null，输出管道继承；其余父进程fd关闭，不能靠已打开的配置／socket绕过。profile和临时环境生命周期覆盖执行与回收，不写入公开日志；配置／policy指针只借用，任务／worker排空之前不变。完成／失败后父进程清理临时目录，不跟随符号链接。清理失败明确记录，不以重跑命令补救。

隔离初始化失败返回非FULL错误或明确失败收据，禁止退回原命令执行。exit=0仅说明命令自己的状态；越权尝试被拒绝后仍可能吞错返回0，安全验收必须检查文件事实、接收端与泄露字节。网络授权不自动授权文件，文件写入不自动授权网络。

## 验收与开销测量

功能覆盖正常只读测试、显式写入的C编译和执行、动态配置保护、敏感文件读／写／改名、祖先目录改名、链接／硬链接与已有fd、越界home/邻接目录/公共tmp、子孙进程、TCP/UDP/Unix socket默认拒绝、显式网络授权、环境、超时／容量与失败不执行。仅合成秘密、本地接收桩，无真实云端请求。重跑旧基础／E51泄露套件，保留显式off能绕过OS边界的负对照。

追加E52证据，旧52份与37图保持字节不变。用未插桩二进制独占测量同负载off/隔离：空命令、只读搜索、私有tmp编译、显式工作区编译；交错顺序、预热和评价分开，记录墙钟、启动/准备及工具自身执行，不把Python进程启动误称sandbox成本。包含真正CLI完整工具回合，分别记录固定profile准备／扫描与Seatbelt启动成本。全部逐对值、失败、回退和额外开销保留，不跨阶段累加。功能、平台、模型兼容与性能分栏，不以SAN计时作性能。

## 边界与参考

2026-11-19 源码复核：固定命令仍会执行它消费的工作区代码与构建规则。Seatbelt 约束执行过程中发起的系统操作，退出码只代表命令自己的结论。现行 profile 允许派生与执行进程，尚无可执行文件白名单。超时路径按进程组发送终止信号，正常完成路径以直接子进程已退出和输出结束为准，因此这些路径都不足以证明所有后代已被回收。脱离进程组的生命周期和内核 CPU、内存、进程数配额尚未专项验收。宿主只负责本地工具回执过滤，显式允许测试进程联网后，命令流量不经宿主 HTTP 准入。

这是本机实测的OS文件／网络策略，不是虚拟机，也不承诺抵抗内核漏洞、恶意同权限外部进程竞态、无限资源消耗或所有IPC侧信道。敏感值已被启动者显式放进环境／命令或普通授权数据中的情况仍须按D-DATA处理。外部工具链与包管理器可能需要显式目录／网络授权，默认拒绝造成的兼容性负结果保留。

依据本机Apple SDK sandbox.h和系统公开profile；Apple将旧API标为deprecated。SBPL语义及子进程继承参考[Chromium自身Seatbelt实现说明](https://chromium.googlesource.com/chromium/src/sandbox/+/refs/heads/main/mac/)。本轮不承诺未验证macOS版本、Linux或Windows。

Linux 后端行为与 WSL2、原生 Windows 候选方案见[跨平台执行隔离](test-sandbox-portability.md)。

## 实施期负结果：撤下loopback候选

最初计划的loopback授权采用系统profile里的remote ip localhost规则。本机实测它也允许本机非回环接口的监听服务，不满足本契约的“仅回环”定义。保留候选二进制／失败日志／合成接收事实哈希；不发布该模式。CLI不接受loopback，底层保留值1也返回RANGE，只有deny(0)与显式allow(2)。目标级网络授权需后续独立代理／平台后端验收，不能用未经验证的SBPL地址过滤冒充。

验收补充：超时前输出是实际时序的有界前缀，不能跨两次独立超时任务强求字节相同。Native每次用实际回执核对完整上游token与fresh-greedy；非超时固定输出仍做off/on精确对照。执行超时覆盖包装器／命令启动与运行，不包含有界父进程profile准备／扫描；准备、清理时间另记。

实施期兼容性负结果：标准Xcode cc在隔离下会输出含时间／PID的诊断，导致Stream三种调度各自真实执行后全文不相同。生产默认未改成另一种编译器；计时仍保留标准cc的退化。仅确定性Stream oracle夹具显式选择CLT命令，保留原token／greedy比较与初次失败日志。性能源码归档在该测试命令调整之前，最终验收源码另记；不把测试夹具改变称推理加速。

## E52初版验收与展示（历史，已由E53修复）

542项C检查、11组OS隔离套件、原12组数据策略和8组基础套件在SAN下通过，完整默认回归与14K Native／16项Stream／72项输出通过。实际默认只读／禁网、敏感文件与配置inode、子孙进程、继承fd、改名／链接、新建保护名称、TCP/UDP/Unix socket和显式授权都有真实系统调用／接收事实；显式off泄露合成数据作为负对照。

独占无SAN计时包括176条API和54条真实CLI记录，44条预热、93组评价配对。8／256仅指额外语料文件，真实entries另列；显式写入同根会再扫描一次，保留实际成本。完整CLI逐对中位额外13.925ms（空工具）、19.042ms（显式CLT）、2591.134ms（标准Xcode cc，最差5524.787ms）。标准cc命令内部增加的逐对中位2561.604ms，外层差值中位17.541ms；不能相加中位数，也不能在未控制缓存／IPC前断言唯一成因。

AgentSandboxJob固定73,880B栈容量，当前off/on都分配，不是新增RSS；profile实填和扫描条目在原始数据。采用当前显式off作基线，不复原E51二进制。计时源码归档与最终验收源码区分，之后只有Stream测试夹具选择CLT，未修改生产／计时命令。配置／环境／profile／引擎原日志留本地，公开只含合成验收事实、数值和哈希。[E52](../evidence/test-sandbox-20261101.json)。

## E53修复目标：父环境旁路（实施前冻结）

E52额外审查复现：虽然文件／网络及fd限制通过，但全局sysctl-read允许读取父进程kern.procargs2，clean子环境不能阻止这条旁路。只在纯合成环境中复现，不读取真实凭据。E52数据保留为修复前阶段，不能宣传为最终完整隔离。

本轮移除profile中全局sysctl读取，仅给hw.*与明确OS版本／运行库限额项授权；这项声明并未封住procargs旁路，实际宿主保护以下述CS_RESTRICT与有效性验证为准，不承诺拦截所有进程环境读取。默认与显式network allow都不能据此获取父环境；off对照必须能找到合成标记以证明测试有效。增加真实父环境回归，再跑原C／31组HTTP及Native兼容，开销用同样工作量追加E53，不覆盖E52或将其数字冒充最终版本。过程／kernel漏洞与任意未知秘密的通用DLP边界仍不扩大。

E53调查补充：仅收窄sysctl规则仍读到父环境，已保留此负结果。Apple XNU的procargs实现按目标进程CS_RESTRICT、SIP等决定是否省略环境，不等同普通Seatbelt sysctl过滤。改为在CLI读配置／加载模型前只给cxf自身设置粘性的CS_RESTRICT，校验SIP门与实际跨进程环境省略，再启用受限命令。直接API也有公开host_protect初始化；首次prepare会补做，调用者宜在模型加载前调用。父进程probe有界、只返回是否出现环境、不输出其内容；读回poll上限1000ms，fork／调度／回收没有同样硬deadline；无支持／保护无效则不执行。标记直到该进程退出，之后off不解除它；不修改系统SIP或其他应用。

初始化临时缓冲最多256KiB，可信探针一次fork；CLI在大模型加载前完成，普通prepare缓存PID对应成功状态。直接API在大模型已加载后首次初始化的额外fork成本未另做性能承诺。E53新增计时包含实际CLI初始化，API预热／冷启动行分列。

边界明确：保护的是cxf自身启动环境，不声称阻止读取任意其他未保护同UID进程的argv/env；原始argv仍可见，不能把key放命令行。要隔离整个宿主进程空间需不同UID或VM等更强后端，本轮不声称已实现。依据[Apple procargs环境省略逻辑](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_sysctl.c)和[CS_RESTRICT接口](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/codesign.h)，并以本机有效性探针失败关闭。

## E53基线验收与当时数据

542项C检查、12组OS权限与原12／8组套件在SAN下通过，Native14K／16项Stream／72项输出通过。新增对照使用只有合成变量的cxf宿主：off可见标记，on及on+network allow均省略标记。自身仍可getenv用于认证或显式继承，保护不等于清空／加密内存。首次prepare缓存已验证PID；父环境初始化接口应在大型多线程引擎之前调用。

当前230条无SAN独占记录，44预热、93组评价配对；完整CLI中位额外15.724ms（空工具）、3.565ms（显式CLT）、2467.548ms（标准cc，最差2534.841ms）。CLT只有4/7更慢，范围保留，不能称固定开销；标准cc内部增加中位2453.219ms、外层差值中位21.003ms不可相加，也未证明具体缓存／IPC原因。每任务新CLI含宿主保护；API稳态的off/on共享粘性标记，初次初始化在原始预热行，不按跨阶段差值声称收益。

73,880B任务栈容量仍共用，宿主验证另有最多256KiB短期堆和一次可信fork；均非RSS或物理KV实测。晚于模型加载才调用初始化的冷代价尚未单独计时。E53计时后仅调整cxf.sh帮助文字，最终运行时、Native与计时源码保持实测字节。[E53证据](../evidence/test-sandbox-host-20261101.json)。E52及此前证据／图不可覆盖。

## E54／E55实测与当前验收

E54正式126条与另列70条API探针。空进程隔离开销约14ms；同一沙箱首次／热第二次编译中位2359.470／34.224ms，只删除任务自己的查找缓存又到2393.318ms。新HOME／TMPDIR的off仍明显快于on，区分了纯缓存冷和受限初始化。标准编译on−off逐对中位2399.949ms，no-log−on为−51.842ms，范围−144.934至93.246ms；未移除秒级成本且有负对，默认保留日志。SDKROOT单独设置也不解决；直接编译器无SDK失败。默认权限集合未改。

目标拒绝日志7305条（含2511条目录服务查找），存在重复汇总和交付延迟，不能当精确syscall计数／时间线。1000次受限Mach查找合计中位27.591–29.100ms，单次最差0.834ms；缓存目录／UID查询有累计成本。这些微探针不等同完整xcodebuild。sample退出0却无调用栈，仍未分完框架初始化／重试／调度；不声称单次长IPC等待已被证明。Apple说明[/usr/bin工具shim](https://developer.apple.com/library/archive/technotes/tn2339/_index.html)；本机xcrun verbose观察到xcodebuild的PlatformPath和find查询，方案依据实测而非假设所有版本实现一致。no-log候选参考[Chromium自身profile](https://chromium.googlesource.com/chromium/src/+/refs/tags/129.0.6666.0/sandbox/policy/mac/common.sb)，仅作未发布对照。

显式绑定同一Xcode默认工具链和macOS SDK后，E55三组新任务完整CLI逐对节省2367.142／3447.935／2378.431ms，均7/7；绑定on−off中位仍20.951／14.789／59.075ms，C++范围−160.955至100.214ms。108任务含2预热＋7评价，四模式轮转／倒序；全新私有HOME／TMPDIR，off生命周期也在计时命令内。与E53基线不同，不拼接旧样本。程序结果、选定编译器与SDK哈希核对通过；不是任意构建语义等价证明。零配置shim仍回退，不能说默认全部修复。

561项C、15组OS与原12／8组SAN套件、Native14,357-token／16 Stream／72输出、默认回归通过。绑定不授权外部文件／联网、敏感配置和父环境仍保护；仅显式off才解除OS边界。E53已有全局process-exec，本轮没有把它改为可执行路径白名单；测试核对的是外部文件正文不可读，而非假设所有外部可执行文件都不能启动。初始版本身份／外部执行断言两处夹具预期错误均保留。任务环境缓冲比E53增加两个固定数组，未测RSS／物理KV；无推理性能新结论。

[E54](../evidence/sandbox-cc-diagnostic-20261101.json)、[E55](../evidence/sandbox-cc-tasks-20261101.json)、[报告](../benchmarks/README.zh-CN.md)。旧54份证据和39组图不改，当前40组图；本地工作不推送。

## E56／E57当前结论与交付

默认C运行时与权限规则未改。等价分组只保留诊断生成器／候选源码重建方式，不启用默认：72条模式合并6组、上限511字节，1765条差分与15组OS通过，但单文件／多文件有混合正负结果，5文件中位慢64.269ms，3文件最差慢1299.522ms。最差额外1291.321ms在目标文件编译阶段，含user＋370.221／sys＋106.348，外层反少3.256ms；没有内核调度／频率／CPU簇证据，不将整个长尾归因于算法。

旧E55绑定off／on的隐含target26.0／10.4已作为混杂记录；新270条E56与180条E57用相同显式26.0。头文件阶段sys增加约50ms，预处理后输入则基本相同；普通模式PCM始终0，模块冷生成与SDK stat-cache为独立负对照。阶段CPU／API墙钟／完整CLI分开，独立中位数不能相加，不能反向精确解释旧负对。

可选PCH配方已经实现并进入make test，接口／生命周期按本节前述冻结方案。单文件不推荐PCH；新3／5翻译单元任务完整CLI逐对中位节省330.300／793.776ms（均7/7），两个单文件反慢158.765／118.314ms。短期PCH逻辑文件14.56–15.51MB不等于RSS／KV占用，缓存不跨任务。只验收有相同、可提前包含前缀头的Clang/macOS C++17／O2任务；一般工程宏／ABI等价与更多编译器待各自验收。部署版本必须由启动者决定，不自动放开OS查询或选择目标。

6组配方普通／SAN、原默认回归通过，Native源码哈希与E55相同，原生模型未重跑；候选15组OS验收不等于性能通过。两次中止预热（漏导入、计时钟差异）单独保留，最终父进程临时防空闲休眠、逐任务双时钟差异小于0.029ms。没有全局电源改动、关闭日志或修改agent超时。边界与失败均在[E56](../evidence/sandbox-cpp-diagnostic-20261102.json)、[E57](../evidence/sandbox-cpp-tasks-20261102.json)和[报告](../benchmarks/README.zh-CN.md)，旧56份证据与40组图不改。
