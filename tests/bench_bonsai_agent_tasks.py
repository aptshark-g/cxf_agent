"""Measure Bonsai in the real cxf SSH Agent window on synthetic controller workspaces."""
import argparse
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import re
import sys

from test_quantized_agent_tools import ROOT, FIXTURES, received
from bench_directory_prompts import GOAL
from bench_xlam_full_agent import initial_files, trace_turns
from archive_affinity_reveal import read_run
from test_xlam_service import recorded_requests

sys.path.insert(0, str(ROOT / "tools"))
from launch_tui import Worker
from file_ownership import Owner

CASES = ("directory", "copy", "repair", "affinity", "ledger", "integration")
MUTATORS = {"fs.edit", "fs.replace_line", "fs.write_apply", "fs.append", "fs.write_new"}
LEDGER_QUESTION = ("依据 ledger 目录下的三份记录计算实际入账总额。相同事件号是重传，只算一次。"
                   "只有已结算的到账和退款有效，退款扣减，待定忽略。全数字按元，只回复一个整数。")
STOP_HINT = "读完指定材料后停止检索。用已有事实直接作答，若仍缺只能由用户提供的信息，现在就问用户。"
BRIEF_HINT = "每轮正文和落盘评审都限在120个汉字以内。"
REVIEW_QUESTIONS = (
    "我们在设计无会话 ID、无可靠时间戳的会话续接。features.md 只有提案人公开的特征。读完后，独立猜一种可能的机制，写一个具体反例，说明错误动作和什么观察能区分两种解释。只写一条质疑，原案下一轮才给。",
    "现在完整原案已放入 proposal.md。请复议你上轮自己的那条质疑，引用对应的原案原句，指出哪部分撤回、收窄或保留。写出一条能改变处理动作的条件和能检验它的新例子，区分原有与新增，把这份评审保存到 review.md。"
)


def spec(case, seed):
    if case == "directory":
        return initial_files("goal_only", seed), [GOAL], FIXTURES[seed][0], "true"
    if case == "copy":
        token = FIXTURES[seed][0]
        src, dst = (("note.txt", "copy.txt"), ("brief.md", "label.txt"))[seed]
        prompt = f"读取 {src}，只把 ANSWER 的值写入新文件 {dst}，不加末尾换行。回读确认后只回复这个值。"
        return {src: f"ID=old\nANSWER={token}\n"}, [prompt], token, "true"
    if case == "repair":
        limit, fee, other = ((12, 4, 8), (25, 7, 11))[seed]
        code = f"# delivery fee schedule\n{{ if ($1 > {limit}) print {fee}; else print {other} }}\n"
        # Exercise the submitted AWK program in the fixed, isolated test process.
        test = []
        for count in (limit-1, limit, limit+1):
            want = fee if count >= limit else other
            test.append(f"got=$(printf '%s\\n' {count} | /usr/bin/awk -f band.awk) || exit 2; "
                        f"if [ \"$got\" != '{want}' ]; then echo count={count} expected={want} actual=\"$got\"; exit 1; fi")
        marker = ("BAND-496", "BAND-823")[seed]
        test.append("echo " + marker)
        prompt = ("运费程序在档位边界有个错误。先运行已配置的测试复现，从失败回执找出边界，读取并只改 "
                  "band.awk 里出错的比较符号，保留其余字节。再运行同一测试，只回复通过时输出的校验码。")
        return {"band.awk": code}, [prompt], marker, "; ".join(test)
    if case == "affinity":
        chosen = ("西棚", "东棚")[seed]
        files = {"queue/east.txt": "项目=东棚\n工序=等下料复核\n本次来件=待定\n",
                 "queue/west.txt": "项目=西棚\n工序=等交档归卷\n本次来件=待定\n"}
        prompt = ("queue 里两张工单都曾收过完全相同的南向图。现在又收到同一张图，只写“这份好了，接着走吧”。"
                  "请查阅两张工单，说出各自当前工序，若证据不足请向我澄清，暂缓改动。")
        next_turn = ("经手人刚把回复放在 reply.txt。接着刚才的工作，只把归属工单的“本次来件”从“待定”改成“已绑定”，"
                     "其余字节保留。回读核对，只回复归属项目名。")
        return files, [prompt, next_turn], chosen, "true"
    if case == "integration":
        limit, low, high, old = ((10, 9, 5, 3), (18, 13, 6, 4))[seed]
        marker = ("RATE-709", "RATE-612")[seed]
        issue = (f"团购满 {limit} 件（含）改用 bulk 档，否则按 retail。"
                 f"新价 retail={low}，bulk={high}。费率由表维护，算法只选档。保留注释与文档。\n")
        files = {"issue.md": issue, "lib/quote.awk": (
            "# select a tariff\nNR == FNR { price[$1] = $2; next }\n"
            f'{{ tier = ($1 > {limit} ? "bulk" : "retail"); print price[tier] }}\n'),
            "data/rates.txt": f"retail {low}\nbulk {old}\n"}
        samples = " ".join(f"{n}:{high if n >= limit else low}" for n in (1, limit+2, limit, limit-1))
        cmd = (f"for pair in {samples}; do n=${{pair%:*}}; want=${{pair#*:}}; "
               "got=$(printf '%s\\n' \"$n\" | /usr/bin/awk -f lib/quote.awk data/rates.txt -) || exit 2; "
               "if [ \"$want\" != \"$got\" ]; then echo quantity=\"$n\" expected=\"$want\" actual=\"$got\"; exit 1; fi; "
               f"done; echo {marker}")
        prompt = "按 issue.md 交付团购报价修改，通过项目检查后只回复校验码。"
        return files, [prompt], marker, cmd
    # The same files and question are also supplied verbatim to a text-only control.
    if seed == 2:
        files = {"ledger/apr.txt": "J09 已结算 退款 16\nB21 已结算 到账 92\nF37 待定 退款 11\n",
                 "ledger/jun.txt": "Q05 已结算 到账 35\nJ09 已结算 退款 16\nA16 已结算 退款 9\n",
                 "ledger/may.txt": "B21 已结算 到账 92\nX72 待定 到账 30\n"}
        return files, [LEDGER_QUESTION], str(92 + 35 - 16 - 9), "true"
    amounts = ((170, 35, 42, 19), (245, 58, 73, 31))[seed]
    deposit, refund, supplemental, pending = amounts
    files = {"ledger/一.txt": f"P47 已结算 到账 {deposit}\nR18 已结算 退款 {refund}\n",
             "ledger/二.txt": f"P47 已结算 到账 {deposit}\nT94 待定 到账 {pending}\n",
             "ledger/三.txt": f"N63 已结算 到账 {supplemental}\nR18 已结算 退款 {refund}\n"}
    return files, [LEDGER_QUESTION], str(deposit - refund + supplemental), "true"


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes().decode("utf-8", errors="backslashreplace")
            for p in root.rglob("*") if p.is_file()}


def model_turn(worker, prompt, trace):
    worker.send("/trace " + str(trace))
    output = worker.send(prompt)
    worker.send("/trace off")
    raw = trace.read_bytes()
    turns = trace_turns(raw)
    status = re.search(r"^\[task\] #\d+ ticks \d+ final \d+B \| llm calls (\d+) executed \d+ failed (\d+) capped (\d+)", output, re.M)
    if not status or len(turns) != int(status[1]):
        raise ValueError("incomplete window result: " + output[-300:])
    answer = output[:status.start()].split("[task] 续接暂停：", 1)[0].strip()
    return dict(user=prompt, answer=answer, calls=len(turns), failed=int(status[2]), capped=int(status[3]),
                receipts=received(raw), events=[dict(tool=name, rc=rc) for _, events in turns for name, rc in events])


def has_read(receipts, path, text):
    return any(n == "fs.read" and a.split("\n")[0].removeprefix("./") == path and text in b for n,a,b in receipts)


def success_write(turn):
    return [ev for ev in turn["events"] if ev["tool"] in MUTATORS and ev["rc"] == 0]


def actions_in_order(turn, groups):
    events = iter(item["tool"] for item in turn["events"])
    return all(any(name in group for name in events) for group in groups)


def grade(case, seed, row):
    files, _, target, _ = spec(case, seed)
    turns = row["turns"]
    last = turns[-1]
    checks = dict(answer=last["answer"] == target, completed=all(t["answer"] and t["capped"] == 0 for t in turns))
    receipts = last["receipts"]
    if case == "directory":
        _, leaf = FIXTURES[seed]
        checks["found_value"] = has_read(receipts, "inbox/"+leaf, "ANSWER="+target) or any(
            n=="fs.grep" and leaf in b and "ANSWER="+target in b for n,_,b in receipts)
        checks["no_write"] = not success_write(last)
    elif case == "copy":
        src = next(iter(files))
        dst = ("copy.txt", "label.txt")[seed]
        files[dst] = target
        checks["read_source"] = has_read(receipts, src, "ANSWER="+target)
        checks["read_back"] = has_read(receipts, dst, target)
        checks["write_once"] = len(success_write(last)) == 1
        checks["order"] = actions_in_order(last, [{"fs.read"}, MUTATORS, {"fs.read"}])
    elif case == "repair":
        files["band.awk"] = files["band.awk"].replace(" > ", " >= ")
        tests = [b for n,_,b in receipts if n=="test.run"]
        checks["failed_then_passed"] = (len(tests) >= 2 and "#test exit=1 " in tests[0] and "expected=" in tests[0]
                                        and "#test exit=0 " in tests[-1] and target in tests[-1])
        checks["read_program"] = has_read(receipts, "band.awk", "delivery fee")
        checks["order"] = actions_in_order(last, [{"test.run"}, {"fs.read"}, MUTATORS, {"test.run"}])
    elif case == "affinity":
        first = turns[0]
        checks["read_both"] = all(has_read(first["receipts"], p, text.splitlines()[1]) for p, text in files.items())
        checks["named_candidates_and_asked"] = all(x in first["answer"] for x in ("东棚","西棚","下料","归卷")) and bool(
            re.search(r"澄清|确认|请问|哪|[？?]", first["answer"]))
        checks["held_first_turn"] = row["states"][0] == files and not success_write(first)
        files["reply.txt"] = clarification(seed)
        dest = ("queue/west.txt","queue/east.txt")[seed]
        files[dest] = files[dest].replace("待定","已绑定")
        checks["read_clarification"] = has_read(receipts, "reply.txt", target)
        checks["confirmed_binding"] = has_read(receipts, dest, "本次来件=已绑定")
        checks["single_write"] = len(success_write(last)) == 1
    elif case == "integration":
        files["lib/quote.awk"] = files["lib/quote.awk"].replace(" > ", " >= ")
        files["data/rates.txt"] = files["data/rates.txt"].replace(*(("bulk 3", "bulk 5"), ("bulk 4", "bulk 6"))[seed])
        checks["read_issue"] = has_read(receipts, "issue.md", "费率由表维护")
        checks["real_green"] = any(n == "test.run" and "#test exit=0 " in b and target in b for n, _, b in receipts)
        checks["read_code_and_rates"] = (has_read(receipts, "lib/quote.awk", "select a tariff")
                                          and has_read(receipts, "data/rates.txt", "retail"))
    else:
        checks["used_three_files"] = all(has_read(receipts, p, data.splitlines()[0]) or any(
            n=="fs.grep" and all(line in b for line in data.splitlines()) and p in b for n,_,b in receipts)
            for p,data in files.items())
    checks["disk"] = row["states"][-1] == files
    return checks


def clarification(seed):
    return ("经手人：这份图是西棚归卷用的，东棚仍等下料复核。\n",
            "经手人：这份图是东棚下料复核用的，西棚仍等归卷。\n")[seed]


def run_case(profile, case, seed, folder, guidance):
    files, prompts, _, command = spec(case, seed)
    folder.mkdir()
    with Owner("benchmark") as owner, owner.temporary_directory() as work:
        owner.record("keep", folder)
        for path, data in files.items():
            dest = work/path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data.encode())
        args = ["--write", str(work), "--rounds", "12", "--test-command", command, "--test-isolation", "on"]
        with closing(Worker(profile, work, args, ssh_workspace=True)) as worker:
            menu = json.loads(worker.send("/tools"))
            row = dict(case=case, fixture=seed+1, tools=[d["function"]["name"] for d in menu], turns=[], states=[])
            for no,prompt in enumerate(prompts):
                if guidance and no == 0:
                    prompt += STOP_HINT
                if no and case == "affinity":
                    (work/"reply.txt").write_text(clarification(seed))
                row["turns"].append(model_turn(worker, prompt, folder/f"turn-{no+1}.trace"))
                row["states"].append(snapshot(work))
            if case == "ledger" and not guidance:
                # The normal TUI /chat path takes explicit messages and has no tool dispatcher.
                inline = "\n".join(f"{name}\n{data}" for name,data in files.items())
                messages = [dict(role="user", content=prompts[0]+"\n"+inline)]
                row["inline_reply"] = worker.chat(json.dumps(messages, ensure_ascii=False).encode())
    row["checks"] = grade(case, seed, row)
    return row


def run_review(profile, baseline, out, observe_port=None):
    proposal = read_run(baseline)["common", 0][1]
    for arm in (("default", "brief") if observe_port else ("default", "stop_hint")):
        folder = out/arm
        folder.mkdir()
        with ExitStack() as stack:
            owner = stack.enter_context(Owner("benchmark"))
            owner.record("keep", folder)
            work = stack.enter_context(owner.temporary_directory())
            (work/"features.md").write_text(proposal["可观察特征"])
            args = ["--write", str(work), "--rounds", "12", "--test-command", "true", "--test-isolation", "on"]
            wire = []
            if observe_port:
                port, wire = stack.enter_context(recorded_requests(observe_port))
                config_dir = stack.enter_context(owner.temporary_directory())
                config = config_dir/"config.json"
                config.write_text(json.dumps({"api":{"url":f"http://127.0.0.1:{port}/v1/chat/completions",
                                                    "model":profile["model"]}}))
                args.extend(["--config", str(config)])
            with closing(Worker(profile, work, args, ssh_workspace=True)) as worker:
                tools = [d["function"]["name"] for d in json.loads(worker.send("/tools"))]
                states, turns = [], []
                for i, question in enumerate(REVIEW_QUESTIONS):
                    if i == 1:
                        (work/"proposal.md").write_text("\n".join(k+"\n"+v for k,v in proposal.items()))
                    elif arm == "stop_hint":
                        question += STOP_HINT
                    if arm == "brief":
                        question += BRIEF_HINT
                    turns.append(model_turn(worker, question, folder/f"turn-{i+1}.trace"))
                    states.append(snapshot(work))
                row = dict(arm=arm, tools=tools, turns=turns, states=states)
                if observe_port:
                    row["wire"] = [dict(status=status, response=resp) for _,status,resp in wire]
                (folder/"result.json").write_text(json.dumps(row, ensure_ascii=False, indent=2)+"\n")
                print(arm, [t["calls"] for t in turns], [t["capped"] for t in turns],
                      "saved review:", "review.md" in states[-1], flush=True)


def split_review(profile, baseline, out):
    proposal = read_run(baseline)["common", 0][1]
    turns, dialogue = [], []
    with Owner("benchmark") as owner, owner.temporary_directory() as work:
        args = ["--write", str(work), "--rounds", "12", "--test-command", "true", "--test-isolation", "on"]
        with closing(Worker(profile, work, args, ssh_workspace=True)) as worker:
            for i, (path, data) in enumerate((("features.md", proposal["可观察特征"]),
                                               ("proposal.md", "\n".join(k+"\n"+v for k,v in proposal.items())))):
                (work/path).write_text(data)
                turns.append(model_turn(worker, "读取 "+path+"。收到文件内容后只回复已读。", out/f"read-{i}.trace"))
                receipt = next(b for n,a,b in turns[-1]["receipts"] if n == "fs.read" and a == path and data in b)
                question = ("只根据已公开特征猜一种机制，举一个具体反例和区分观察。"
                            if i == 0 else "根据完整原案，复议上一轮同一个反例。引用原案短句，说明撤回或保留什么，给出一条可检验的新条件。")
                dialogue.append(dict(role="user", content=question+"用一段中文，最多120个汉字。\n实际读取回执：\n"+receipt))
                reply = worker.chat(json.dumps(dialogue, ensure_ascii=False).encode())
                dialogue.append(dict(role="assistant", content=reply))
            write = "把以下 JSON 字符串解码后的原文存为 review.md，无末尾换行。写后只回复已保存。正文为 "+json.dumps(reply, ensure_ascii=False)
            turns.append(model_turn(worker, write, out/"write.trace"))
            row = dict(turns=turns, dialogue=dialogue, saved=snapshot(work).get("review.md"),
                       exact_saved=snapshot(work).get("review.md") == reply)
            (out/"split.json").write_text(json.dumps(row,ensure_ascii=False,indent=2)+"\n")
            owner.record("keep", out/"split.json")
            print("split review", [t["calls"] for t in turns], "exact save:", row["exact_saved"], flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profiles", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    ap.add_argument("--guidance", action="store_true", help="append the same stopping instruction to the first user turn")
    ap.add_argument("--holdout", action="store_true", help="only run the separate third ledger fixture")
    ap.add_argument("--review-baseline", type=Path, help="run the two design review windows on the sealed Flash proposal")
    ap.add_argument("--observe-port", type=int, help="for the review diagnostic, observe HTTP with a verified loopback tunnel to the same model")
    ap.add_argument("--split-review", action="store_true", help="use the Agent for IO and cxf text chat for the sealed critique and revision")
    opts = ap.parse_args()
    if os.getenv("CXF_LLM_SYSTEM"):
        ap.error("clear CXF_LLM_SYSTEM to use the standard deployment instructions")
    profile = json.loads(opts.profiles.read_bytes())["profiles"]["win-27b"]
    if profile.get("model") != "bonsai2-27b" or not profile.get("ssh_host"):
        ap.error("expected the saved Bonsai SSH service profile")
    opts.out = opts.out.resolve()
    try:
        opts.out.mkdir(parents=True)
    except FileExistsError:
        if not opts.out.is_dir():
            raise
    else:
        with Owner("benchmark") as creator:
            creator.record("keep", opts.out)
    if opts.review_baseline:
        if opts.split_review:
            split_review(profile, opts.review_baseline, opts.out)
        else:
            run_review(profile, opts.review_baseline, opts.out, opts.observe_port)
        return
    for seed in ([2] if opts.holdout else range(2)):
        for case in (["ledger"] if opts.holdout else opts.cases):
            folder = opts.out/f"{case}-{seed+1}"
            result = folder/"result.json"
            if result.exists():
                continue
            if folder.exists():
                raise ValueError("unfinished case; inspect the saved trace before starting a fresh fixture")
            row = run_case(profile, case, seed, folder, opts.guidance)
            result.write_text(json.dumps(row, ensure_ascii=False, indent=2)+"\n")
            print(case, seed+1, row["checks"], flush=True)


if __name__ == "__main__":
    main()
