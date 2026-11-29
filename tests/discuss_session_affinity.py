"""Run a paired, qualitative DeepSeek Flash discussion on synthetic session affinity."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import getpass
import json
import os
from pathlib import Path

from bench_shared_evidence import digest, encoded, flash_chat

# Labels identify material for citation only. Each card is a separate observation.
CARDS = {
    "M1": "库房的纸上留着『把缺页的样册单放』。排版台上留着『签样还差一页』。有人问『那页到了吗，我等着往下做』。",
    "M2": "一段话说『把小林排到周三』。后来收到『周三不行，调到周五』。旁边的招募启事也写着小林周五才有空。",
    "M3": "茶室的人问『明天还按这个份量吗』。能找到的两段话都写着四十人，一段讲杯子，一段讲午饭。",
    "M4": "给两个场地都发过『先做小样』。纸厂随后送来两张不同克重的纸；一条新消息说『薄的那个边上再留一点』。",
    "M5": "手册封面已交付。新消息写『就用昨天封面的颜色，把前台的牌子也换一下』。前台有自己的验收安排。",
    "M6": "值班交接里记着『暂缓开灯，等配电复核』。舞台组问『复核说可以了，幕布也照上次的吗』。前一场的幕布还在库里。",
    "M7": "试片笔记写着『第二段少了一个呼吸』。过了几段无关留言，收到『我把那口气接回来了，听下衔接』，并附一段音频。",
    "M8": "餐牌和邀请函的校对都收到过『名字写错一个字』。之后只收到『字改了，麻烦再过一眼』，两处都还在等校对。",
}
LATE = {
    "X1": "筹备组收到『沿用那份顺序，但开场后面加一次休息』。先前只有一份流程表；随后才得知外地组也拿该表做了另一场活动。",
    "X2": "编辑看见『上一份不用了，还是按原来的做』。桌上有三份稿，都有手写改动，其中两份的正文逐字相同。",
}
NAMES = ("甲", "乙")
ARMS = ("shared", "masked")
STAGES = ("初稿", "反例", "修订", "合稿", "复核")
CAP = 1400
SYSTEM = ("你和一位同伴在设计无会话 ID、用户标识、线程号与可靠时间戳时的会话亲和方案。"
          "工作材料均为虚构片段，材料编号只供引用。讨论怎样形成可迁移、可修订的判断依据。"
          "用中文说明你的设计与简短依据。不要逐题判归属。仅输出 JSON，唯一键为“发言”，值为有段落的字符串。")
TASK = (
    "独立写下你目前最看好的两三条判断准则，各说出它从什么材料来、适用条件和可能推翻它的观察。面向同伴，限约350字。",
    "阅读同伴初稿，点名其中一条你认为最值得质疑的准则。用手上材料或标明为假想的反例，具体说明它会怎样失效，问同伴一个可回答的问题。限约300字。",
    "现在双方共享全部初始材料以及相互的质疑。回答对方的问题，修订自己的方案。指出哪条是初稿已有、哪条实际改动、改动缘由及适用条件。若仍有分歧请直说。限约400字。",
    "综合双方修订写一份可供实现者讨论的方案。下面另有两份首次公开的材料，用它们推演方案边界。区分已有、因反例而来的变化和仍待决定的事，允许保留并列意见。限约550字。",
    "逐项审阅同伴合稿，说明接受的部分、需要修改的部分和任何未解决的分歧。给出你能签认的最终版本或具体修订条文；也可指出无法由材料推出之处。限约450字。",
)


def first_view(arm, name):
    return dict(CARDS) if arm == "shared" else dict(list(CARDS.items())[NAMES.index(name)::2])


def speakers(stage):
    return NAMES if stage < 3 else (NAMES[stage - 3],)


def opening_layout(arm, name, stage, history):
    # Rebuild this agent's view on every call; history is limited to its own arm.
    user = [f"你是{name}。"]
    material = first_view(arm, name) if stage < 2 else CARDS
    user.append("可见材料\n" + "\n".join(f"{k} {v}" for k, v in material.items()))
    for previous in range(stage):
        for author in speakers(previous):
            user.append(f"{STAGES[previous]}·{author}\n{history[previous, author]}")
    if stage >= 3:
        user.append("补充材料\n" + "\n".join(f"{k} {v}" for k, v in LATE.items()))
    user.append(TASK[stage])
    return [dict(role="system", content=SYSTEM), dict(role="user", content="\n\n".join(user))]


def request_for(arm, name, stage, history):
    # The original openings and fixture stay byte-identical.
    first = opening_layout(arm, name, 0, {})
    if stage == 0:
        return first
    peer = next(other for other in NAMES if other != name)
    messages = list(first)
    for previous in range(stage):
        if name in speakers(previous):
            messages.append(dict(role="assistant", content=json.dumps(
                {"发言": history[previous, name]}, ensure_ascii=False)))
        step = previous + 1
        sections = [f"你始终是{name}。"]
        if peer in speakers(previous):
            sections.append(f"以下仅是对方{peer}的{STAGES[previous]}，请针对这段原文回应："
                            + history[previous, peer])
        if step == 2:
            sections.append("合并的原始材料：" + encoded(CARDS).decode())
        if step == 3:
            sections.append("首次公开的材料：" + encoded(LATE).decode())
        if step == 4 and name == "乙":
            sections.append("两人各自承担的立场以各自原话为准，请核对合稿有无误引。")
        instruction = TASK[step]
        if step == 1:
            instruction += f"先逐字引述对方{peer}初稿中的一句或短语，再质疑这个主张。"
        if step == 2:
            instruction += f"你只代表{name}。先引述对方刚才向你提出的问题，再给出你的答复。"
        if step == 3 and name == "乙":
            # B waits while A drafts. B sees A's revision and the late materials at review.
            instruction = "甲将起草合稿，请在甲合稿到达后一起审阅。"
        sections.append(instruction)
        if messages[-1]["role"] == "user":
            messages[-1]["content"] += "\n\n" + "\n\n".join(sections)
        else:
            messages.append(dict(role="user", content="\n\n".join(sections)))
    return messages


def run(folder, key, openings=None):
    folder.mkdir(parents=True, exist_ok=False)
    histories = {arm: {} for arm in ARMS}
    if openings:
        for arm in ARMS:
            for name in NAMES:
                path = openings / f"{arm}-0-{name}.json"
                raw = path.read_bytes()
                record = json.loads(raw)
                if record["messages"] != request_for(arm, name, 0, {}) or record["finish"] != "stop":
                    raise ValueError("opening does not match the frozen request")
                (folder / path.name).write_bytes(raw)
                histories[arm][0, name] = json.loads(record["text"])["发言"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for stage, title in enumerate(STAGES):
            if openings and stage == 0:
                continue
            pending = {}
            for arm in ARMS:
                for name in speakers(stage):
                    messages = request_for(arm, name, stage, histories[arm])
                    pending[arm, name] = pool.submit(flash_chat, key, messages, CAP)
            errors = []
            for (arm, name), job in pending.items():
                try:
                    record = job.result()
                    path = folder / f"{arm}-{stage}-{name}.json"
                    with path.open("xb") as stream:
                        stream.write(encoded(record))
                    speech = json.loads(record["text"])["发言"]
                    if record["finish"] != "stop" or not isinstance(speech, str) or not speech.strip():
                        raise ValueError("incomplete speech")
                    histories[arm][stage, name] = speech
                    print(arm, title, name, digest(path.read_bytes())[:12], flush=True)
                except Exception as exc:
                    errors.append(f"{arm}/{name}: {exc}")
            if errors:
                raise RuntimeError("stage incomplete: " + ", ".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--openings", type=Path, help="reuse the four sealed first responses")
    args = parser.parse_args()
    run(args.out, os.environ.get("DEEPSEEK_API_KEY") or getpass.getpass("DeepSeek credential (hidden): "), args.openings)
