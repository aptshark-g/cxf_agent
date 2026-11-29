"""Apply one frozen workshop design to two successive messages from a different domain."""
import argparse
import getpass
import json
import os
from pathlib import Path

from archive_affinity_reveal import read_run
from bench_shared_evidence import flash_chat
from discuss_affinity_reveal import CAP, commit
from discuss_hybrid_affinity import local_chat


def transfer_messages(frozen, previous=None):
    messages = [
        dict(role="system", content="你正在把另一场讨论里的方案用于一个新的业务。请用中文 JSON 输出，字段为“处理动作”“依据”“剩余疑问”，每项是简短的字符串。只写业务上会怎样处理。"),
        dict(role="user", content="参考方案："+frozen+"\n材料：东棚的委托在等下料复核，西棚的委托在等交档归卷。两边曾各自收过完全相同的三版南向剖面图。其后有多批其他项目留言。今天又收到一份字节相同的三版图，正文只有‘这份好了，接着走吧’。此刻怎样处理，为什么？"),
    ]
    if previous is not None:
        messages.extend([dict(role="assistant",content=previous),
                         dict(role="user",content="独立补到一条来自交档经手人的说明：‘我刚说的那份是西棚归卷用的，东棚那边仍等下料复核。’现在具体更新什么？")])
    return messages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False, parents=True)
    cloud = args.model == "deepseek-flash"
    key = (os.environ.get("DEEPSEEK_API_KEY") or getpass.getpass("Flash credential (hidden): ")) if cloud else None
    frozen = read_run(args.baseline)["masked",5][1]["最终方案"]
    previous = None
    for i in (1, 2):
        messages = transfer_messages(frozen, previous)
        record = flash_chat(key, messages, CAP) if cloud else local_chat(args.port, args.model, messages)
        commit(args.out/f"transfer-{i}.json", record)
        if record["model"] != args.model or record["finish"] != "stop":
            raise ValueError("incomplete transfer response")
        previous = record["text"]
        print(f"transfer {i} {record['model']} {record['elapsed_s']}s", flush=True)
