# Publication package

2026-11-16 functional supplement: portable HTTP tool names retain legacy-call compatibility; Native definitions are unchanged. The D-NAME deferred-loading protocol is design only. The separate validation receipt and acceptance matrix do not add performance evidence/rows/figures. Private build and model logs remain excluded; no Git commit or push this round.

E70（2026-11-13）：继续拆main前45.989ms。132正式诊断＋42冷控制；普通简单命令已exec同PID，constructor到main约0.03ms不是完整dyld。实验同profile应用9.860ms／CPU9.288ms，等价72→6组降到5.242／4.712ms。新副本首次main约321–323ms、重复21–24ms，预核验／ad-hoc重签名均未消除，签名／VM／loader／调度未精确拆开；DYLD统计变量可见但无输出、短runnable计数负对保留。198新CLI任务通过：hash／scan四格完整中位快6.150／4.518／5.025／3.277ms（3/36回退），新固定target C++两轮反慢17.234／1.287ms（11/18回退、最差+194.853ms），因此分组仍仅实验，默认179份原运行时源码逐字节保持。普通／SAN各561 C、各15组OS，诊断启动器修复后15组OS、460路径差分及7诊断门禁通过；误接OFF及C++收尾日志竞态、4条中止样本和全部旧负结果保留。71证据／39,233主记录／49图，旧70证据／48图不改；无模型／Native／Windows复测或推送。


E69（2026-11-13）：70 evidence files /39,035 main records /48 figure pairs.144 diagnostic,36 observer and176 fresh tasks are kept separate from72 preliminary/8 smoke tasks. Numeric-loopback candidate is a frozen experiment only: provider median−0.2635ms, full CLI+0.2395ms with20/36 regressions; default runtime remains E68. Historical69 evidence/47 figure pairs are unchanged. No private API URLs, keys, configs, models, binaries or raw logs; no push or model/Windows/Native retest.

E68（2026-11-13）：拆分旧+101.195ms，工具+76.633／provider+12.162／残差+12.400ms，缺失的历史分配／启动边界不补造。135诊断发现EOF轮询约11.004ms，已有事件路径约1.129ms；默认仅复用普通非tail事件回收，JSON仍为原heap，安全权限不变。528micro保留带计数／quiet控制，池差为亚微秒且未采纳。新复制程序首执行约307ms启动混杂单列；88新暖文件任务全通过，四格完整任务中位快9.780／6.282／0.148／7.315ms，9/36回退、最差+40.914ms保留。普通／SAN的50/50、181断言、各40CLI及新增默认EOF／超时／只执行一次测试和完整回归通过。simdjson仍为可选实验；两库均能一次解析后处理多字段，完整校验不放宽。当前69证据／38,859主记录／47图；旧68证据／46图原字节不改，无模型／Native／Windows复测或推送。 详见[D-JSON E68](../design/json-backends-v1.md)及D-EXEC生命周期。

E67（2026-11-13）已将纯C yyjson接入默认HTTP解析：完整校验后整批发布，失败输出不变、无宽松回退，权限／敏感文件／网络／外发限制保持。普通与完整ASan/UBSan各50/50、181断言、40真实CLI安全案例通过；22个OOM点和REPL错误恢复覆盖。272正式block中单工具持平、8工具4.905→1.175us；临时DOM峰值单调用931B、8调用4,934B、48KB输入176,977B，返回后释放。132E2E任务通过但无稳定因果提速，+101.195ms回退保留；18独立CLI RSS任务、文件增长另列。当前68证据／38,771主记录／46图，旧67证据／45图不改；没有模型调用／Native复测／Windows验收或推送。 现行契约及复现见[D-JSON](../design/json-backends-v1.md)。

E67源码例外：third_party/yyjson仅允许yyjson.c、yyjson.h、LICENSE、UPSTREAM.json四文件，保留上游MIT版权并校验固定hash；不是整库HPC复制。历史tests/fixtures/agent_llm_legacy_20261113.c只供对照，不进入默认链接。新结果用yyjson-default后缀，不覆盖旧包；API地址／key／配置／原始日志／模型／二进制仍排除。成果ZIP为数据报告，复现构建须完整源码包。

E66 JSON对照（2026-11-13）：先写D-JSON，再实现原C／simdjson5.1.1／yyjson0.13.0实验适配；业务投影为C，无Go运行时或HPC整库复制，默认解析器未替换。普通及完整ASan/UBSan各50案例，原C27/50、候选各50/50；既有权限／编辑／段套件通过，新增原C协议门禁各2项失败（非法metadata仍触发授权追加）单列，默认完整校验缺口待修。1056正式block：8工具tight复用4.630→1.315／1.320us，单工具0.265→0.265／0.295us；参数解析16→8，simdjson另9次detach解析。内存／库内未知复制分列，保留cold回退和2112初测行。两整轮84真实CLI任务全通过、请求逐字节一致；毫秒波动掩盖微秒收益，无稳定因果端到端改善，+149.531ms长尾保留。建议下一阶段优先纯C yyjson安全收口，未迁移默认；67证据／38,499主记录／45图，旧66证据／44图原字节不改。没有模型调用、推理复测或推送。 见[D-JSON](../design/json-backends-v1.md)。

E65串行段（2026-11-02）：先冻结[D-ACT](../design/action-granularity-v1.md)再实现可选--segments／task.segment；可信元数据账本4,144B，成功前缀不重放、失败依赖notrun、只修未完成后缀，unknown停止。138普通／SAN断言、各13CLI、3计时归属和默认回归通过。DeepSeek Flash12任务／97API严格on6/6、off0/6，格式失败／重复追加／绕过尝试保留；不同提示及完成结果不能作通用能力或因果提速。153本地同负载block，真实读取额外中位0.56–24.39us/段；云协调0.023–1.103ms，原错误负残差与重放修正并存。66证据／37,443主记录／44图；旧65证据／43图不改，未调用本地模型／未复测Native／未推送。


Research-only update2026-11-02: add13 source groups/22 primary-source links and engineering notes under docs/research. These are bibliography/design references, not experimental evidence;65 evidence files,37,290 main records and43 figure pairs remain unchanged. No runtime changes, model requests, external benchmark reproduction or push.

E64 local audit snapshot:65 evidence files,37,290 main records,43 figure pairs.6 mechanism cases,8 strict model tasks/46 rounds and1 raw-payload diagnostic are auxiliary capability evidence. Keep all strict failures, component checks and corrected/original batch metrics. Prior64 evidence and43 figure pairs unchanged. Runtime unchanged; no push this round.

Current authorized GitHub sync: E59–E63 source, tests, designs and results, plus privacy cleanup, are included in the561-file source allowlist.64 evidence files,37,290 main records and43 figure pairs; keep model identifier deepseek-v4-flash-0731 and all negative results. Real service addresses/hosts, keys, personal configs and private logs are excluded. Earlier “no push” notes describe preparation stages and are superseded by this explicit sync authorization. Verify the remote main commit after a normal fast-forward push.

The source release guard also rejects embedded non-placeholder chat-completions URLs without a version prefix. Model identifiers remain allowed. Five release-guard suites pass; findings contain locations/rules only.

Current E62/E63 snapshot:64 evidence files,37,290 main records,43 figure pairs.50 cloud rounds and60 offline serialization blocks;20 task and30 tool auxiliary records separately. Preserve prior62 evidence and42 figure pairs. No stable latency/cache gain; retain4/8 regressions and serialization wall-time increase. cloud-observe artifacts exclude actual URL/key/profile/private traces/models; no push this round.

Historical E59–E61 snapshot:62 evidence files,37,180 main records,42 figure pairs.363 handler block records and153 independent probes are separate from3 real-cloud tasks. Preserve all prior59 evidence and41 figure pairs; no private endpoint/config/key/trace/model. Versioned-edit artifacts only, no Git push this round. Large full-write controls are C handlers, not CLI capabilities.

Current E58 snapshot:59 evidence files,36,664 main records,41 figure pairs. Read-only self-prediction adds functional acceptance and target-machine handoff only; no new performance samples or model hit-rate claim. Preserve all prior58 evidence files and41 figure pairs. Use fresh self-speculation artifact names; do not include model/runtime/build logs or push Git.

Current E56/E57 snapshot:58 evidence files,36,664 main records,41 figure pairs. Old56 evidence files and40 pairs stay byte-identical. E55 bound deployment targets differed; preserve that limitation, aborted warmups and failed grouped-rule candidate. Optional one-task PCH is build-command work, not inference acceleration. Fresh sandbox-cpp artifacts only; no Git push.

Historical E54/E55 snapshot:56 evidence files,36,214 main rows,40 figure pairs and70 separately labeled direct-API records. All prior54 evidence files and39 pairs remain byte-for-byte unchanged. Same-Xcode binding is explicit, grants no permissions, and is separate from inference optimization. Preserve failed controls and residual pairs. Use fresh sandbox-cc-final exports; no Git push.

The historical E53 host-environment and OS-boundary snapshot contains: 54 evidence files, 35,980 main rows and 39 figure pairs. E52 is pre-fix; narrowed Seatbelt sysctl rules alone did not hide the parent environment. Current cxf protects and verifies its own startup environment, not all same-UID processes or argv. The new 230-row overhead experiment and all failures are separate. Preserve the prior 53 evidence files and 38 pairs; the test-sandbox-host exports remain the artifacts for that stage. No Git push.


E52 is retained as the historical initial macOS test.run isolation experiment: 230 overhead rows (44 warmups, 93 evaluation pairs), all negative values, a rejected localhost filter, and the later parent-environment gap. Its snapshot contains 53 evidence files, 35,750 main records and 38 figure pairs. It is superseded by E53; neither stage claims Linux/Windows sandbox acceptance or model/cloud speedup.

This directory is the public results entry point. Use [README.md](README.md) or [README.zh-CN.md](README.zh-CN.md) for GitHub presentation. The original JSON files in `docs/evidence/` remain the numerical source of truth; the reports, figures and CSV are derived views.

## Release contents

The exact allowlist is [publication-manifest.json](publication-manifest.json), with size and SHA-256 for every file except the manifest itself:

- Bilingual root project READMEs, MIT license, source release guide, current adaptation inventory, allowlisted design contracts/audit, English/Chinese benchmark reports, methodology, maintenance/change records and this publishing note. Planned designs are explicitly unimplemented.
- Sixty-five evidence JSON files, separated into raw/functional/sanitized-summary/reported-only classes.
- Full indexed raw records, tidy aggregate metrics, per-cell batch/context errors, frozen-calibration training/validation/anchor CSV, Kalman summary/per-cell/innovation/replay CSV, actual-tool task/summary/paired-difference/restore-component CSV, restore stage/ETA-audit/control/summary CSV, complete-task additive accounting and indexed historical-pair audit CSV, deletion resource/child-phase/last-close controls and executable-launch/incremental task CSV, resident tool-flow, real-process streaming call/task/pair/arrival CSV and actual CLI output task/stage/pair/overhead CSV, producer CPU/EOF/worker attribution and500 separately labeled exit-probe diagnostics, Metal per-command/per-wait and scope partitions, notification coverage, bare/probe/batch matched tasks/pairs, validation matrix, catalog, integrity checks and metadata-only run inventory.
- Forty-three vector SVG figures and their PNG previews.
- Standard-library report/check/export script and the ReportLab figure script.

Generate a deterministic, offline results bundle from repository root:

```sh
python3 tools/build_benchmark_report.py --check --export build/cxf-benchmark-results-20261102-public-model.zip
```

Extract it while preserving directories; both language reports and their local links work offline. The bundle is a **data/report release**, not the cxf executable or a source-code/model distribution. It does not require model weights or access to this machine’s build directory. Recomputing reports works from the bundle; rerunning inference requires the complete project and matching dependencies.

## Privacy boundary

Public model identification is allowed: `deepseek-v4-flash-0731` is the requested model alias for E60/E62. Per-round and per-task E62 CSV include a `model` column; source evidence, numerical values and negative results remain unchanged. The alias does not verify remote weights.

Do not publish real service URLs, host/IP hints, keys, authorization values, account identifiers, personal configuration paths, or the provenance of an individual's API configuration. Use placeholders in reproduction commands. Generic API schemas, loopback fixtures, protected-directory names, model aliases and the HTTP/TLS measurement boundary are technical documentation, not deployment credentials. Scan the complete source/result allowlists and packaged bytes; report only matching filenames/rules, never secret values.

The allowlisted package excludes `agentctl.json`, `.workbuddy/`, sibling projects, raw HTTP/config/request traces, engine logs, model weights, native binaries, KV snapshots and local runtime paths. Imported historical data was reduced to measured fields and hashes; private request logs were not copied. Static checks inspect the release for common credential strings, private endpoint URLs and home-directory paths. Do not print secret matches in a review log.

This remains a scoped data-release check. The 2026-11-01 [source release preparation](../RELEASING.md) separately checks the allowlisted public working tree and Git-visible candidate scope. Local configuration and ignored/private data remain excluded; static patterns do not prove the absence of every possible secret. The clean source export excludes Git objects; future pushed history requires its own review. No Git staging, commit, remote modification or push is performed by these scripts.

## Maintenance rules

The [current adaptation inventory](../adaptation-status.md), [detailed maintenance workflow](MAINTENANCE.md) and [change record](CHANGELOG.md) must stay aligned with later implementation and measurement changes.

1. Keep old evidence immutable. Add a new dated evidence file for a new trial and assign a new experiment/version ID.
2. Record hardware/backend, model/template/runtime hashes, source hashes, exact baseline, warmup/order, samples, units, exclusions, and failures.
3. Preserve unsuccessful controls and workload-dependent regressions; never replace the fair cached baseline with a cold baseline for a headline.
4. Rebuild both language reports and metrics from the same data. Keep physical storage, logical references, temporary heap, RSS and KV allocation distinct.
5. Re-render charts when their inputs or chart script change; inspect PNG previews. Regenerate the manifest and run `--check` before exporting.
6. Label missing provenance and unmeasured claims. Small-n ranges are descriptive, never p95/p99 or proof of stability.

The repository owner explicitly authorized the first GitHub source/data upload on 2026-11-01. This is separate from these report scripts, which never perform Git operations. The source manifest governs the actual commit; original performance data and negative results retain their measured revisions.

E50 adds functional tool/environment/local-helper acceptance only. The previous50 evidence files and37 figures remain unchanged historical measurements. Updated source and CLI behavior has no new performance result.


## E51 local functional update

E51 adds uniform protected-file access and default-deny cloud egress. Twelve synthetic-secret HTTP suites and445 policy checks pass under sanitizers, with the prior eight foundation suites and Native/14K/Stream/output compatibility. The prior51 evidence files and37 figure pairs remain byte-for-byte unchanged;52 evidence files still contain35,520 historical main records. No real cloud, universal DLP, process sandbox or new performance result. Export new agent-data-policy artifacts; do not overwrite prior releases or push Git automatically. See [D-DATA](../design/data-policy-v1.md).
