"""Verify synthetic task traces, then export public results without filesystem identifiers."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from bench_bonsai_agent_tasks import BRIEF_HINT, CASES, REVIEW_QUESTIONS, ROOT, STOP_HINT, grade, spec
from archive_affinity_reveal import read_run
from bench_xlam_full_agent import masked, trace_turns
from test_quantized_agent_tools import received


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_turn(trace, turn):
    raw = trace.read_bytes()
    summary = re.search(rb'=== summary ===\nfinal (\d+) B, failed (\d+), ticks \d+, calls (\d+)\n\Z', raw)
    if not summary:
        raise ValueError("incomplete trace")
    size, failed, calls = map(int, summary.groups())
    projected = trace_turns(raw)
    events = [dict(tool=n, rc=rc) for _, steps in projected for n, rc in steps]
    pairs = [list(item) for item in received(raw)]
    if (events != turn["events"] or pairs != turn["receipts"] or calls != len(projected)
            or (failed, calls) != (turn["failed"], turn["calls"])):
        raise ValueError("trace and task result disagree")
    # The launcher emits status as the first line when the final has zero bytes.
    answer = turn["answer"]
    if size == 0 and (not answer or answer.startswith(("[task] #", "[task] 续接暂停："))):
        answer = ""
    elif size:
        action = raw.rsplit(b"\n-- act (", 1)[1].split(b" --\n", 1)[1].split(b"=== summary ===", 1)[0]
        if not action.startswith(b"DONE ") or answer != action[5:].decode().strip():
            raise ValueError("trace and displayed final disagree")
    else:
        raise ValueError("unexpected text for an empty final")
    return dict(turn, answer=answer, trace_sha256=sha(trace))


def public_receipts(turn):
    return dict(turn, receipts=[dict(tool=n, args=masked(a), body=masked(b)) for n,a,b in turn["receipts"]])


def review_archive(folder, baseline, diagnostic, split):
    proposal = read_run(baseline)["common",0][1]
    source = "\n".join(k+"\n"+v for k,v in proposal.items())
    rows = []
    for source_folder, arm in ((folder,"default"), (folder,"stop_hint"), (diagnostic,"default"), (diagnostic,"brief")):
        loc = source_folder/arm
        row = json.loads((loc/"result.json").read_bytes())
        if row["arm"] != arm or len(row["turns"]) != 2:
            raise ValueError("unexpected review sequence")
        turns = [audit_turn(loc/f"turn-{i}.trace", t) for i,t in enumerate(row["turns"],1)]
        prompts = list(REVIEW_QUESTIONS)
        if arm == "stop_hint":
            prompts[0] += STOP_HINT
        if arm == "brief":
            prompts = [p + BRIEF_HINT for p in prompts]
        if [t["user"] for t in turns] != prompts:
            raise ValueError("review prompts differ")
        initial, final = row["states"]
        if (initial.get("features.md") != proposal["可观察特征"] or "proposal.md" in initial
                or final.get("proposal.md") != source):
            raise ValueError("sealed proposal view mismatch")
        if any(n == "fs.read" and source in b for n,_,b in turns[0]["receipts"]):
            raise ValueError("first review could read the full proposal")
        projection = []
        for record in row.pop("wire", []):
            choice = record["response"]["choices"][0]
            msg = choice["message"]
            calls = []
            for item in msg.get("tool_calls", []):
                func = item["function"]
                call = dict(name=func["name"])
                if func["name"] == "malformed_tool_call":
                    call["error"] = json.loads(func["arguments"])
                calls.append(call)
            projection.append(dict(status=record["status"], finish=choice["finish_reason"], calls=calls))
        provider_rc = [int(code) for i in (1,2) for code in
                       re.findall(rb"^=== call \d+ === rc=(-?\d+)$", (loc/f"turn-{i}.trace").read_bytes(), re.M)]
        if source_folder == diagnostic:
            # The brief arm's final RANGE is visible in agentctl without an outbound HTTP request.
            unmatched = len(provider_rc) - len(projection)
            if unmatched < 0 or (unmatched and provider_rc[-unmatched:] != [5]*unmatched):
                raise ValueError("HTTP receipts do not match the provider trace")
        rows.append(dict(row, turns=[public_receipts(t) for t in turns], observed_http=projection,
                         provider_return_codes=provider_rc))
    derived = json.loads((split/"split.json").read_bytes())
    derived["turns"] = [audit_turn(split/name, t) for name,t in zip(("read-0.trace","read-1.trace","write.trace"),derived["turns"])]
    for i, (path, content) in enumerate((("features.md", proposal["可观察特征"]), ("proposal.md", source))):
        receipt = next(b for n,a,b in derived["turns"][i]["receipts"] if n == "fs.read" and a == path and content in b)
        if not derived["dialogue"][i*2]["content"].endswith(receipt):
            raise ValueError("text chat did not receive the actual file receipt")
    if derived["exact_saved"] != (derived["saved"] == derived["dialogue"][-1]["content"]):
        raise ValueError("wrong save assessment")
    derived["turns"] = [public_receipts(t) for t in derived["turns"]]
    derived["dialogue"] = [dict(m, content=masked(m["content"])) for m in derived["dialogue"]]
    return dict(model="bonsai2-27b", proposal_source="sealed Flash opening", rows=rows, split=derived)


def archive(default, guided):
    rows = []
    tools = None
    for arm, folder, cases in (("default", default, CASES), ("stop_hint", guided, ("affinity","ledger"))):
        expected = {f"{case}-{i}" for case in cases for i in (1,2)} | {"ledger-3"}
        if expected != {p.name for p in folder.iterdir() if p.is_dir()}:
            raise ValueError("unexpected or missing case folder")
        for key in sorted(expected):
            location = folder/key
            row = json.loads((location/"result.json").read_bytes())
            case, num = key.split("-")
            seed = int(num)-1
            if (case, seed+1) != (row["case"], row["fixture"]):
                raise ValueError("case identity mismatch")
            _, prompts, target, _ = spec(case, seed)
            if arm == "stop_hint":
                prompts[0] += STOP_HINT
            if [t["user"] for t in row["turns"]] != prompts:
                raise ValueError("user task mismatch")
            if tools is None:
                tools = row["tools"]
            if row["tools"] != tools:
                raise ValueError("mounted tools differ across arms")
            row["turns"] = [audit_turn(location/f"turn-{i}.trace", t) for i,t in enumerate(row["turns"],1)]
            row["checks"] = grade(case, seed, row)
            row["strict_pass"] = all(row["checks"].values())
            row["turns"] = [public_receipts(t) for t in row["turns"]]
            if arm == "default" and case == "ledger" and not isinstance(row.get("inline_reply"), str):
                raise ValueError("missing text-only control")
            rows.append(dict(arm=arm,target=target,**row))
    return dict(model="bonsai2-27b", measurement_date="2026-11-27", max_tool_rounds=12, max_context=16384,
                bin_sha256=sha(ROOT/"build/agentctl"), stop_hint=STOP_HINT, public_tools=tools, rows=rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("default", type=Path)
    p.add_argument("guided", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--review", nargs=2, type=Path, metavar=("DIAGNOSTIC","SPLIT"),
                   help="interpret the positional inputs as review and baseline, and add the recorded diagnostics")
    opts = p.parse_args()
    data = review_archive(opts.default, opts.guided, *opts.review) if opts.review else archive(opts.default, opts.guided)
    with opts.output.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")
