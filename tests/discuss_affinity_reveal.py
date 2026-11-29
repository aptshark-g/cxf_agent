"""Pair two Flash discussions by freezing A's proposal, then vary two information views."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import getpass
import json
import os
from pathlib import Path

from bench_shared_evidence import MODEL, digest, encoded, flash_chat
from discuss_session_affinity import CARDS

ARMS = ("shared", "masked")
TURN = ("甲提案", "乙初评", "乙揭全复议", "乙现象卡", "甲诊断", "甲揭全修订", "乙复核")
AUTHORS = "甲乙乙乙甲甲乙"
CAP = 2300
SYSTEM = ("你始终是{}，正在与同伴讨论无会话 ID、用户标识、线程号、可靠时间戳时的会话亲和设计。"
          "虚构片段供启发，不要逐题判归属。作者标签表示真实署名。只用中文输出合法 JSON，"
          "区分真实给出的文字和假想情境。请给出简洁、可公开审阅的方案依据。")
OBS = {"已见片段": str, "追加消息": str, "设想输出": str}
SCHEMAS = (
    dict.fromkeys(("可观察特征", "算法", "判断条件", "适用边界"), str),
    dict.fromkeys(("机制理解", "Q1", "Q2", "Q3"), str),
    {"Q1": str, "Q2": str, "Q3": str, "现象一": OBS, "现象二": OBS, "成因分析": str},
    {"现象一": OBS, "现象二": OBS},
    dict.fromkeys(("现象一诊断", "现象二诊断", "需要核对"), str),
    dict.fromkeys(("现象一复议", "现象二复议", "最终方案", "保留分歧"), str),
    dict.fromkeys(("认可的修改", "既有或重命名", "仍有分歧"), str),
)
TASKS = (
    "自行设计可实施方案。自由选择算法、特征、判断条件及局限。把可直接观察的输入量单列于“可观察特征”，"
    "该栏只写可观测量，组合方式、决策及判据写进其他栏。给出能据以工作的新消息处理方式。",
    "根据你实际看到的甲原文，写出你对机制的理解，标明哪些属推测；独立提出三条不同的质疑 Q1、Q2、Q3。"
    "每条给出简短反例、预期会发生什么及什么信息可消除该质疑。不要假装知道未见内容。",
    "现在甲原案完整可见。按原编号逐一说明原质疑消失、收窄、保留或无法判断，引用原案并解释，允许没有变化。"
    "另构造两个最能区分设计的假想黑盒用例。不确定系统会不会失败时明说是假设。每个用例独立写已见消息原话、"
    "追加消息原话、假设在界面上实际看到的动作或输出。三栏只含外部可见现象，不写功能原理、阈值、归因、"
    "期望结果、建议或质疑编号。另在“成因分析”按现象一和二写来源质疑、可能原因、竞争解释与验证条件。",
    "你是乙。为让甲独立诊断，把你刚才两个用例各写成一张纯外部现象卡。每张只选一个具体的假想不良结果，"
    "可用你在分析里已经提出的区分性追加消息。三个字段分别只放：先前可见原话、追加消息原话、一句界面结果。"
    "设想输出请只写屏幕上哪一项出现了什么状态，例如只列文字或状态变化，不写所以/若/可能/机制解释/备选输出/设计建议。"
    "两张卡都交给甲；你的分析另外封存，不写进卡。不要新增与本组质疑无关的问题。",
    "针对乙给的两份假想失败现象，分别给出你认为最可能和一种竞争诊断、区分它们所需的额外观察。"
    "明确你的原案是否真的会产生所述输出；不确定时保留。你只能利用本轮看到的信息。",
    "现在乙的初评与完整复议都可见。逐个比较你先前的诊断和乙的分析，指出放弃、保留或改变什么。"
    "写出你最终认可的算法、条件与边界。逐项说明实际新增的准则源自哪次分歧、在哪些条件下改变处理，"
    "原有或只改措辞的也说明。允许无新增；仍无法裁定或不同意的点单列。",
    "对照甲原案、你的质疑、甲的先前诊断和最后方案。核对哪些是分歧促成的实际新增、哪些只是原有条件或尚未解决，"
    "逐项指出引文或现象，说明你认可的适用条件。准许继续不同意。",
)


def schema_labels(schema):
    return {k: schema_labels(v) if isinstance(v, dict) else "文字" for k, v in schema.items()}


def read_speech(record, stage):
    data = json.loads(record["text"])
    def check(value, schema):
        if isinstance(schema, dict):
            return (isinstance(value, dict) and set(value) == set(schema)
                    and all(check(value[k], v) for k, v in schema.items()))
        return isinstance(value, str) and bool(value.strip())
    if record["finish"] != "stop" or not check(data, SCHEMAS[stage]):
        raise ValueError(f"incomplete {TURN[stage]} reply")
    return data


def blocks(stage, arm, speeches):
    """Allowlist the records available inside a fresh stateless completion."""
    if stage == 0:
        return {}
    proposal = speeches[0]
    if stage == 1 and arm == "masked":
        return {"甲原案摘录": {"可观察特征": proposal["可观察特征"]}}
    visible = {"甲原案": proposal}
    if stage == 4 and arm == "masked":
        visible["乙给的两份假想现象"] = speeches[3]
        return visible
    for i in range(1, stage):
        visible[TURN[i]] = speeches[i]
    return visible


def request(stage, arm, speeches):
    body = {"共同材料": CARDS, "可读发言": blocks(stage, arm, speeches),
            "本轮任务": TASKS[stage], "回复字段": schema_labels(SCHEMAS[stage])}
    return [dict(role="system", content=SYSTEM.format(AUTHORS[stage])),
            dict(role="user", content=encoded(body).decode())]


def commit(path, value):
    with path.open("xb") as stream:
        stream.write(encoded(value))


def verify_record(record, stage, arm, speeches):
    messages = request(stage, arm, speeches)
    payload = dict(model=MODEL, thinking={"type":"disabled"}, temperature=0, stream=False,
                   response_format={"type":"json_object"}, max_tokens=CAP, messages=messages)
    if (record["model"] != MODEL or record["cap"] != CAP or record["messages"] != messages
            or record["request_hash"] != digest(encoded(payload))):
        raise ValueError("request or model mismatch")
    return read_speech(record, stage)


def run(folder, key, checkpoint, resume):
    if resume:
        expected = {"opening.json"} | {f"{arm}-{stage}.json" for arm in ARMS for stage in (1, 2)}
        if {p.name for p in folder.iterdir()} != expected:
            raise ValueError("resume requires exactly the frozen proposal and four B reviews")
        common = json.loads((folder/"opening.json").read_bytes())
    else:
        folder.mkdir(parents=True, exist_ok=False)
        common = flash_chat(key, request(0, None, {}), CAP)
        commit(folder/"opening.json", common)
    proposal = verify_record(common, 0, None, {})
    histories = {arm: {0: proposal} for arm in ARMS}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for stage in range(1, len(TURN)):
            if resume and stage <= 2:
                for arm in ARMS:
                    reply = json.loads((folder/f"{arm}-{stage}.json").read_bytes())
                    histories[arm][stage] = verify_record(reply, stage, arm, histories[arm])
                continue
            jobs = {arm: pool.submit(flash_chat, key, request(stage, arm, histories[arm]), CAP) for arm in ARMS}
            for arm, job in jobs.items():
                reply = job.result()
                commit(folder/f"{arm}-{stage}.json", reply)
                histories[arm][stage] = verify_record(reply, stage, arm, histories[arm])
            print(TURN[stage], "×2", flush=True)
            if stage == 3 and checkpoint:
                if input("Check the two observation-only forms before dispatch [continue]: ") != "continue":
                    raise SystemExit("stopped before reverse dispatch")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--checkpoint", action="store_true", help="inspect observations before A sees them")
    ap.add_argument("--resume-reviews", action="store_true", help="reuse a complete prefix through B review")
    args = ap.parse_args()
    run(args.out, os.environ.get("DEEPSEEK_API_KEY") or getpass.getpass("DeepSeek credential (hidden): "), args.checkpoint, args.resume_reviews)
