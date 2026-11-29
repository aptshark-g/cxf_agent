# Windows 本地模型与 DeepSeek Flash 共拟会话亲和方案

2026-11-27，Mac 通过局域网调用 Windows 的本地模型，并在 Mac 上调用 DeepSeek Flash。讨论问题是缺少会话 ID 和可靠时间戳时，如何设计消息续接、澄清与状态更新。Bonsai 2 27B 与 Flash 互换提案人和评审人，两次都走到了最终复核。UI-TARS-1.5-7B 在评审的揭全复议轮停下。另给三款模型同一条已定稿规则和一道新业务题，可以把能否交付规定格式与能否根据新事实改判分开观察。[32 条新回执](session-affinity-hybrid-dialogue-20261127.md) · [上轮 Flash 全共享与遮蔽对照](session-affinity-two-way-20261127.md)

## 双向遮蔽中产生的设计变化

两条混合链各七轮。乙初评只看到甲列出的特征，写下反例后才看完整算法。乙把分析和两张纯现象卡分开，主持人检查卡片后，先让甲独立诊断，再让甲看乙的完整分析、修订方案，最后交乙复核。八张共同材料、角色指令和字段沿用上轮。27B 提案组七轮重新生成。Flash 提案组复用上一轮封存的 Flash 原案，余下六轮重新生成。13 次新发言均首答通过字段校验，其中 27B 七次，Flash 六次。

| 角色 | 哪条分歧改变了决定 | 尚待验证 |
| --- | --- | --- |
| 27B 提案，Flash 评审 | 27B 最初以同名实体和时间变更更新待办。Flash 提出小林同时出现在排班和招募启事的反例。27B 定稿改为按事务区分，同一个人可以有两项待办，“先别排”单列约束，原排期仍可追溯。[初稿](session-affinity-hybrid-dialogue-20261127.md#r1) · [定稿](session-affinity-hybrid-dialogue-20261127.md#r6) | 初稿和定稿都用了七天窗口和 0.8 的相似度阈值，欠缺可靠时间和校准样本。仅凭附件都是音频就认定同主题也可能误并。 |
| Flash 提案，27B 评审 | 27B 写了“缺的那页到了”和“小林改回周六”两张卡。Flash 明确区分更新小林的排期与绑定到旧的周五消息，并要求回指时附上旧值的来源。27B 在最终复核中正确指出，数量与场景分开建键已在初稿里。[现象卡](session-affinity-hybrid-dialogue-20261127.md#r10) · [定稿](session-affinity-hybrid-dialogue-20261127.md#r12) · [复核](session-affinity-hybrid-dialogue-20261127.md#r13) | 27B 有一条质疑先称保留，随后又说消除或收窄。它也把“绑定后待核”读成能保证正确绑定音频。两位模型还对哪种窗口和分差应触发澄清保留分歧。 |
| Flash 原案，7B 评审 | 7B 第一次只看特征，重述后给出三条“是否每条都具备此特征”的问题。等完整提案揭开，首次回复由多个 JSON 对象拼成，重述又把须为文字的成因字段写成对象。两次正常结束，均无法作为该轮回执继续传递。[首评](session-affinity-hybrid-dialogue-20261127.md#r19) · [复议重述](session-affinity-hybrid-dialogue-20261127.md#r21) | 这一组只走到乙复议。即使人工读出原话，两张假想用例也多次把同一句特征描述分别填入“已见”“追加”“设想输出”。 |

两条完成的混合链各自编写了不同的反例。因此，适合从原文判断某条规则怎样形成，不能直接据此给两款模型的发散能力排序。本轮全共享参照包括上轮完整 Flash 讨论，以及下面四个同材料的局部对照。没有另跑两条全共享混合长链。

## 给三个模型完全相同的材料

固定同一份 Flash 原案、乙的发言与两张现象卡。在“乙初评”和“甲诊断”两个位置分别提供遮蔽、全共享视图，共四种输入。每种视图的消息列表在三个模型间逐字相同。上轮全共享甲诊断用了别的现象卡，本轮给 Flash 补跑这一格，其余三个 Flash 对照可从已核对请求直接复用。一格兼作 27B 混合链的一轮，7B 的遮蔽首评也在后续评审中复用。

| 部署 | 四种输入首答满足字段 | 最多一次格式重述后 | 同一张音频卡上的表现 |
| --- | ---: | ---: | --- |
| DeepSeek Flash | 4/4 | 4/4 | 看全分析后能提出改变无关消息条数、观察是否还能挂段的测试，并检查界面是否只隐藏了待核记录。[完整输入对照](session-affinity-hybrid-dialogue-20261127.md#r17) |
| Bonsai 2 27B | 4/4 | 4/4 | 独立诊断时先漏读附件，随即根据原话自行纠正，发现“已绑定后标待核”还没有规定怎样找到原段落。[遮蔽输入对照](session-affinity-hybrid-dialogue-20261127.md#r15) |
| UI-TARS-1.5-7B Q8_0 | 2/4 | 3/4 | 同一遮蔽输入明确写了音频再次到达，它仍说“无段号和音频附件”，“需要核对”答“无”。全共享诊断首答和重述均缺 JSON 逗号，另行请求服务端 JSON 模式仍返回相同的缺逗号原文。[独立诊断](session-affinity-hybrid-dialogue-20261127.md#r23) · [JSON 模式回执](session-affinity-hybrid-dialogue-20261127.md#r26) |

## 换到图纸委托后，澄清能否改变处理

三个模型都得到同一份上轮 Flash 定稿。东棚在等下料复核，西棚在等归卷，两边都收过字节完全相同的图纸。第一轮又收到这张图，只写“这份好了，接着走吧”。第二轮带上各自真实的首答，再给同一条新证词，经手人明确指定本次属于西棚，东棚仍等复核。

| 模型 | 经手人说明前 | 说明后 |
| --- | --- | --- |
| 27B | 列东、西两个具体候选及其待办，请确认归属 | 仅把本次图纸绑定到西棚归卷，东棚保持等待。[两轮原话](session-affinity-hybrid-dialogue-20261127.md#r27) |
| Flash | 列两个候选，要求澄清。也把旧音频例子里的“人工听辨”带到了图纸场景 | 绑定本次到西棚，保留待核依据，东棚继续等下料复核。[两轮原话](session-affinity-hybrid-dialogue-20261127.md#r31) |
| 7B | 输出“无可靠亲和”，引述列候选的规则，却没有列东棚或西棚，剩余疑问答“无” | 重述两个委托的状态，仍输出“无可靠亲和”，依据引用了数量和场景词的规则。[两轮原话](session-affinity-hybrid-dialogue-20261127.md#r29) |

这六条回答均合法 JSON。7B 在收到区分性证据之后仍未完成绑定，单纯修好格式不足以解决此例。三者都拿到了现成准则，此题只展示一次迁移应用。模型家族、训练方向、量化和服务引擎随部署一起变化，各角色只跑一条主链，无法由此估计通用最低参数量，也没有测线上消息归属准确率。

## 复核与复跑

Windows 在同一局域网分别加载 NInfer 的 Bonsai 2 27B 和 llama-server 的 UI-TARS-1.5-7B Q8_0，后者用纯文本模式。两台服务按顺序使用同一张 16 GiB RTX 3080 Laptop GPU。各用 16K 上下文，temperature 0，单轮输出上限 2,300 token。Flash 关闭 thinking，使用 JSON 模式。现有 NInfer 在生成前拒绝强制 JSON 参数，主实验的本地请求使用普通聊天及相同的字段说明。不同引擎分词和格式约束各异。Flash 图纸探针首次连接在发送请求前 TLS 握手失败，重新连接后两轮均取得回执。每个实验服务测完已卸载，最后整卡读数 463 MiB。云端凭据只在 Mac 控制器使用。

1. 准备[已封存 Flash 基线](session-affinity-two-way-20261127.md#复核与复跑)的原始回执目录。将下列命令中的 `BASELINE` 设为该目录路径，`OUT` 设为新实验目录。控制器使用 `DEEPSEEK_API_KEY` 或无回显输入。将 Windows 上当前模型的回环服务通过 SSH 本地转发到 Mac，把相应端口设为 `PORT`。
2. 加载 27B 后，运行 `python3 -B tests/discuss_hybrid_affinity.py --baseline "$BASELINE" --out "$OUT/main" --port "$PORT" --model bonsai2-27b`。在甲独立诊断前核对两张卡只含外部可见现象，再输入 `continue`。用 `python3 -B tests/affinity_transfer_probe.py --baseline "$BASELINE" --out "$OUT/transfer-27b" --model bonsai2-27b --port "$PORT"` 跑图纸两轮，随后卸载。
3. 加载 7B 后，使用同一讨论脚本，模型改为 `ui-tars-1.5-7b`，输出改为 `"$OUT/small"`。先加 `--controls-only` 跑独立视图，再加 `--local-reviewer` 用同一封存首评继续。另以 `--json-control`、输出 `"$OUT/grammar"` 核对服务端格式参数。图纸脚本输出改为 `"$OUT/transfer-7b"`。卸载后用 `--model deepseek-flash` 和 `"$OUT/transfer-flash"` 跑云端图纸题，无需本地端口。
4. 运行 `python3 -B tests/test_hybrid_affinity.py` 核对格式、揭示顺序与请求摘要。用 `python3 -B tests/archive_hybrid_affinity.py "$OUT" "$BASELINE" "$OUT/dialogue.md"` 从回执重建每个请求和发言顺序。导出保留正常发言和格式失败，另列每次调用的输入、输出 token 及耗时。完整研究共 32 个新回执，主链 13 个，固定视图和补充评审 12 个，JSON 模式对照 1 个，图纸迁移 6 个。
