"""Pair a local chat service and DeepSeek Flash on the frozen bilateral design workshop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import time

from archive_affinity_reveal import read_run
from bench_shared_evidence import digest, encoded, flash_chat
from discuss_affinity_reveal import AUTHORS, CAP, SCHEMAS, commit, read_speech, request, schema_labels


def local_chat(port, model, messages, json_mode=False):
    params = dict(model=model, messages=messages, temperature=0, max_tokens=CAP, stream=False)
    if json_mode:
        params["response_format"] = {"type":"json_object"}
    payload = encoded(params)
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=360)
    start = time.monotonic()
    try:
        conn.request("POST", "/v1/chat/completions", payload, {"Content-Type":"application/json"})
        res = conn.getresponse()
        if res.status != 200:
            raise RuntimeError(f"local HTTP {res.status}: {res.read(300).decode(errors='replace')}")
        data = json.load(res)
    finally:
        conn.close()
    choice = data["choices"][0]
    return dict(messages=messages, text=choice["message"].get("content") or "",
                finish=choice["finish_reason"], model=data["model"], usage=data.get("usage", {}),
                elapsed_s=round(time.monotonic()-start, 3), cap=CAP, request_hash=digest(payload))


def parse(reply, stage):
    try:
        return read_speech(reply, stage), "strict"
    except (ValueError, TypeError):
        # Remove only a single outer Markdown code fence, never edit model fields.
        fence = re.fullmatch(r"\s*```(?:json)?\s*\n(.*?)\n```\s*", reply["text"], re.S | re.I)
        if not fence:
            raise
        return read_speech(dict(reply, text=fence.group(1)), stage), "fenced"


def collect(folder, label, stage, local, args, key, messages):
    target = folder/f"{label}-{stage}"
    original = messages
    for attempt in range(2):
        path = target.with_name(f"{target.name}-{attempt}.json")
        if path.exists():
            reply = json.loads(path.read_bytes())
            expected = args.model if local else "deepseek-flash"
            if reply["messages"] != messages or reply["model"] != expected:
                raise ValueError(f"saved request mismatch: {label}/{stage}")
        else:
            reply = local_chat(args.port, args.model, messages) if local else flash_chat(key, messages, CAP)
            commit(path, reply)
        try:
            if reply["model"] != (args.model if local else "deepseek-flash"):
                raise RuntimeError("unexpected model identity")
            speech, form = parse(reply, stage)
            print(f"{label} {stage}: {reply['model']} {form} try={attempt+1} {reply['elapsed_s']}s", flush=True)
            return speech
        except (ValueError, TypeError):
            print(f"{label} {stage}: unusable output {attempt+1}, finish={reply['finish']}", flush=True)
            messages = [*original, dict(role="assistant", content=reply["text"]),
                        dict(role="user", content="请将你的回答以指定 JSON 字段完整重述，保留原意，各末级字段均为非空字符串。字段为："+json.dumps(schema_labels(SCHEMAS[stage]),ensure_ascii=False))]
    raise ValueError(f"format failed twice: {label}/{stage}")


def main(args):
    baseline = read_run(args.baseline)
    args.out.mkdir(parents=True, exist_ok=True)
    key = None
    if not (args.controls_only or args.json_control):
        key = os.environ.get("DEEPSEEK_API_KEY") or getpass.getpass("Flash credential (hidden): ")

    def run(label, stage, local, messages):
        return collect(args.out, label, stage, local, args, key, messages)

    old = {0: baseline["common", 0][1], **{i: baseline["masked", i][1] for i in range(1, 7)}}
    if args.json_control:
        path = args.out/"json-control.json"
        messages = request(4, "shared", old)
        if path.exists():
            reply = json.loads(path.read_bytes())
        else:
            reply = local_chat(args.port, args.model, messages, json_mode=True)
            commit(path, reply)
        if reply["messages"] != messages or reply["model"] != args.model:
            raise ValueError("JSON control request mismatch")
        try:
            _, form = parse(reply, 4)
        except (ValueError, TypeError):
            form = "invalid JSON or fields"
        print("JSON mode:", form, flush=True)
        return
    if not args.controls_only:
        histories = {"local-B": {0: old[0]}}
        if not args.local_reviewer:
            histories["local-A"] = {0: run("local-A", 0, True, request(0,None,{}))}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for stage in range(1, 7):
                tasks = {}
                for arm, history in histories.items():
                    label = "fixed-masked" if args.local_reviewer and stage == 1 else arm
                    local_speaker = (AUTHORS[stage] == "甲") == (arm == "local-A")
                    messages = request(stage, "masked", history)
                    tasks[arm] = pool.submit(run, label, stage, local_speaker, messages)
                for arm, job in tasks.items():
                    histories[arm][stage] = job.result()
                if stage == 3:
                    print(json.dumps({arm:h[3] for arm,h in histories.items()},ensure_ascii=False),flush=True)
                    if input("Inspect the observation-only cards [continue]: ") != "continue":
                        return
    if args.local_reviewer:
        return
    # These four probes have the same eight cards, initial proposal and B evidence in both models.
    # The local-B live first round is exactly the masked forward probe for the primary model.
    for stage in (1,4):
        for arm in ("masked","shared"):
            label = "local-B" if stage==1 and arm=="masked" and not args.controls_only else "fixed-"+arm
            try:
                run(label,stage,True,request(stage,arm,old))
            except ValueError as exc:
                if not args.controls_only or not str(exc).startswith("format failed twice"):
                    raise
                print(f"Independent control incomplete: {exc}", flush=True)
    if not args.controls_only:
        # Old Flash full-view reverse used different observations. Match it to the masked cards here.
        run("flash-fixed-shared",4,False,request(4,"shared",old))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--model",required=True)
    parser.add_argument("--port",type=int,required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json-control", action="store_true", help="repeat the shared reverse control with server JSON mode")
    mode.add_argument("--controls-only", action="store_true")
    mode.add_argument("--local-reviewer", action="store_true", help="run only the local B chain, reusing its masked forward control")
    main(parser.parse_args())
