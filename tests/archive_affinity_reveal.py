"""Reconstruct the thirteen model inputs and export public, synthetic discussion material."""
import argparse
import json
from pathlib import Path

from discuss_affinity_reveal import ARMS, AUTHORS, CARDS, TASKS, TURN, verify_record


def read_run(folder):
    replies = {}
    name = "opening.json"
    opening = json.loads((folder / name).read_bytes())
    proposal = verify_record(opening, 0, None, {})
    replies["common", 0] = (opening, proposal)
    expected = {name}
    for arm in ARMS:
        speeches = {0: proposal}
        for stage in range(1, len(TURN)):
            name = f"{arm}-{stage}.json"
            expected.add(name)
            record = json.loads((folder / name).read_bytes())
            speeches[stage] = verify_record(record, stage, arm, speeches)
            replies[arm, stage] = record, speeches[stage]
    if expected != {p.name for p in folder.glob("*.json")}:
        raise ValueError("unexpected record set")
    return replies


def block_link(arm, label):
    if label.startswith("甲原案"):
        target = "common-0"
    elif label.startswith("乙给的"):
        target = f"{arm}-3"
    else:
        target = f"{arm}-{TURN.index(label)}"
    return f"[{label}](#{target})"


def text_fields(value):
    lines = []
    for field, content in value.items():
        lines.extend([f"**{field}**", ""])
        if isinstance(content, dict):
            lines.extend([f"- {k}　{v}" for k, v in content.items()])
        else:
            lines.append(content)
        lines.append("")
    return lines


def render(replies):
    lines = ["# 双向遮蔽与揭全 · DeepSeek Flash 讨论实录", "",
             "2026-11-27。每组沿用同一份甲原案；其余发言分别生成。下列材料均为合成，"
             "“设想输出”是乙构造的黑盒情境。模型提到的测试是建议。",
             "", "[分歧、最终方案与适用条件](session-affinity-two-way-20261127.md)", "",
             "## 每轮实际可见的内容", "",
             "表内逐项取自实际请求的可读发言字段。每轮另有相同的八张材料卡、对应的作者身份和本轮指令。"
             "原案摘录仅含可观察特征；乙给的两份假想现象仅含已见片段、追加消息和设想输出。", "",
             "| 轮次 | 组别 | 本次可读发言 | 输入／输出 token |",
             "| --- | --- | --- | ---: |"]
    labels = {"common": "两组共用", "shared": "全共享", "masked": "遮蔽"}
    for stage in range(len(TURN)):
        for arm in (("common",) if stage == 0 else ARMS):
            record, _ = replies[arm, stage]
            actual = json.loads(record["messages"][1]["content"])
            visible = "、".join(block_link(arm, k) for k in actual["可读发言"]) or "尚无发言"
            use = record["usage"]
            lines.append(f"| [{TURN[stage]}](#{arm}-{stage}) | {labels[arm]} | {visible} | "
                         f"{use['prompt_tokens']}／{use['completion_tokens']} |")
    lines.extend(["", "## 八份共同材料与本轮指令", ""])
    for key, value in CARDS.items():
        lines.extend([f"- **{key}**　{value}"])
    lines.extend(["", "两组各轮共用以下指令，结构字段见下方各轮原话。", ""])
    for name, instruction in zip(TURN, TASKS):
        lines.append(f"- **{name}**　{instruction}")
    for (arm, stage), (record, speech) in replies.items():
        title = f"{labels[arm]} · {TURN[stage]}"
        lines.extend(["", f'<a id="{arm}-{stage}"></a>', "", f"## {title}", ""])
        actual = json.loads(record["messages"][1]["content"])["可读发言"]
        if arm == "masked" and stage in (1, 4):
            key = "甲原案摘录" if stage == 1 else "乙给的两份假想现象"
            lines.extend([f"**新收到的对方材料全文（{key}）**", "", *text_fields(actual[key])])
        lines.extend([f"**{AUTHORS[stage]}的原话**", "", *text_fields(speech),
                      f"请求摘要 `{record['request_hash']}`。", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    report = render(read_run(args.folder))
    with args.output.open("x", encoding="utf-8") as out:
        out.write(report)
