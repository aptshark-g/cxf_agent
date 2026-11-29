"""Verify private call records and export only the synthetic workshop dialogue."""
import argparse
import json
from pathlib import Path

from bench_shared_evidence import MODEL, digest, encoded
from discuss_session_affinity import (
    ARMS, CAP, CARDS, LATE, NAMES, STAGES, opening_layout, request_for, speakers,
)

LABELS = {"shared": "全共享组", "masked": "遮蔽组"}


def audit(folder, layout):
    result = {}
    expected = set()
    for arm in ARMS:
        history = {}
        for stage in range(len(STAGES)):
            for name in speakers(stage):
                path = folder / f"{arm}-{stage}-{name}.json"
                expected.add(path.name)
                record = json.loads(path.read_bytes())
                messages = layout(arm, name, stage, history)
                payload = dict(model=MODEL, thinking={"type": "disabled"}, temperature=0,
                               stream=False, response_format={"type": "json_object"},
                               max_tokens=CAP, messages=messages)
                if (record["messages"] != messages or record["request_hash"] != digest(encoded(payload))
                        or record["model"] != MODEL or record["cap"] != CAP or record["finish"] != "stop"):
                    raise ValueError(f"request or receipt mismatch: {path.name}")
                speech = json.loads(record["text"])["发言"]
                if not isinstance(speech, str) or not speech.strip():
                    raise ValueError(f"missing speech: {path.name}")
                history[stage, name] = speech
                result[arm, stage, name] = (speech, record["usage"], record["request_hash"])
    if expected != {p.name for p in folder.glob("*.json")}:
        raise ValueError("unexpected call record set")
    return result


def render(pilot, final):
    for arm in ARMS:
        for name in NAMES:
            if pilot[arm, 0, name] != final[arm, 0, name]:
                raise ValueError("opening was regenerated")
    lines = ["# 无会话 ID 的会话亲和设计讨论 · 发言实录", "",
             "2026-11-27。以下文字取自 DeepSeek Flash 的公开合成讨论发言。每组两位参与者，"
             "每次最多 1,400 个输出 token，temperature 0，关闭 thinking。"
             "每一轮先收齐双方发言再交换。合稿由甲执笔、乙复核。"
             "两组正式记录共 16 份，四份初稿与首轮试跑逐字相同，全程共 28 次实际 API 调用。", "",
             "[讨论结果与方案](session-affinity-design-20261127.md) · [全共享组](#shared) · "
             "[遮蔽组](#masked) · [首次交换的署名问题](#pilot)", "", "## 材料与视图", "",
             "全共享组初始均见 M1 至 M8；遮蔽组甲见奇数、乙见偶数。提出反例时各自可读对方初稿，"
             "因此能引用同伴透露的片段。修订时才共享八份原材料与两份反例。X1、X2 在双方修订封存后同时进入合稿与复核材料。", ""]
    for key, text in {**CARDS, **LATE}.items():
        lines.append(f"- **{key}**　{text}")
    for arm in ARMS:
        lines.extend(["", f'<a id="{arm}"></a>', "", f"## {LABELS[arm]}", ""])
        for stage, title in enumerate(STAGES):
            for name in speakers(stage):
                speech, use, request_hash = final[arm, stage, name]
                lines += [f'<a id="{arm}-{stage}-{NAMES.index(name)}"></a>', "",
                          f"### {title} · {name}", "", speech, "",
                          f"请求摘要 `{request_hash}`。输入／输出 token "
                          f"{use['prompt_tokens']}／{use['completion_tokens']}。", ""]
    lines += ['<a id="pilot"></a>', "", "## 首次交换的署名问题", "",
              "首次编排把按作者标记的发言都放在同一条用户消息内。遮蔽组乙在反例轮质疑了自己的第二条，"
              "后续出现错认发言人。正式讨论复用四份封存初稿，两组都重新交换，按对话角色传递自己的发言，"
              "并显式引用对方的原话。以下保留首次尝试后续 12 份发言，供核对。", ""]
    for arm in ARMS:
        lines.extend(["<details>", f"<summary>{LABELS[arm]}第一次交换至复核</summary>", ""])
        for stage, title in enumerate(STAGES[1:], 1):
            for name in speakers(stage):
                lines += [f"**{title} · {name}**", "", pilot[arm, stage, name][0], ""]
        lines.extend(["</details>", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    first = audit(args.pilot, opening_layout)
    second = audit(args.final, request_for)
    with args.output.open("x", encoding="utf-8") as out:
        out.write(render(first, second))
