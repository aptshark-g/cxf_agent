"""Replay actual hybrid request bodies, then export synthetic speeches and format failures."""
import argparse
import json
from pathlib import Path

from affinity_transfer_probe import transfer_messages
from archive_affinity_reveal import read_run
from bench_shared_evidence import digest, encoded
from discuss_affinity_reveal import CAP, SCHEMAS, TURN, request, schema_labels
from discuss_hybrid_affinity import parse


def wire(record, messages, json_mode=False):
    model = record["model"]
    if model == "deepseek-flash":
        data = dict(model=model, thinking={"type":"disabled"}, temperature=0, stream=False,
                    response_format={"type":"json_object"}, max_tokens=CAP, messages=messages)
    else:
        data = dict(model=model, messages=messages, temperature=0, max_tokens=CAP, stream=False)
        if json_mode:
            data["response_format"] = {"type":"json_object"}
    if record["cap"] != CAP or record["messages"] != messages or record["request_hash"] != digest(encoded(data)):
        raise ValueError("request or view mismatch")


def records(folder, baseline):
    checked = {}
    old = {0:baseline["common",0][1], **{i:baseline["masked",i][1] for i in range(1,7)}}
    def check(group, label, stage, messages, model):
        original = messages
        for i in range(2):
            path = folder/group/f"{label}-{stage}-{i}.json"
            record = json.loads(path.read_bytes())
            wire(record, messages)
            if record["model"] != model:
                raise ValueError("role model mismatch")
            try:
                result, format_name = parse(record, stage)
            except (ValueError,TypeError):
                result, format_name = None, "字段或 JSON 未通过"
            checked[path] = (record, format_name)
            if result is not None:
                return result
            messages = [*original, dict(role="assistant",content=record["text"]), dict(role="user",
                        content="请将你的回答以指定 JSON 字段完整重述，保留原意，各末级字段均为非空字符串。字段为："+json.dumps(schema_labels(SCHEMAS[stage]),ensure_ascii=False))]

    for group, local, roles in (("main","bonsai2-27b",("local-A","local-B")),
                                 ("small","ui-tars-1.5-7b",("local-B",))):
        for role in roles:
            h = {0:old[0]}
            stages = range(7) if role == "local-A" else range(1,7)
            for stage in stages:
                speaker_local = (stage in (0,4,5)) == (role=="local-A")
                label = "fixed-masked" if group=="small" and stage==1 else role
                h[stage] = check(group,label,stage,request(stage,"masked",h),local if speaker_local else "deepseek-flash")
                if h[stage] is None:
                    break
        for stage in (1,4):
            for view in ("masked","shared"):
                label = "local-B" if (group,stage,view)==("main",1,"masked") else "fixed-"+view
                messages = request(stage,view,old)
                check(group,label,stage,messages,local)
                if view=="shared" and stage==4:
                    check("main","flash-fixed-shared",4,messages,"deepseek-flash")
                else:
                    if messages != baseline[view,stage][0]["messages"]:
                        raise ValueError("frozen comparator has different messages")
    grammar = folder/"grammar/json-control.json"
    if grammar.exists():
        r = json.loads(grammar.read_bytes())
        if r["model"] != "ui-tars-1.5-7b":
            raise ValueError("unexpected JSON control model")
        wire(r,request(4,"shared",old),json_mode=True)
        try:
            _, form = parse(r,4)
        except (TypeError,ValueError):
            form = "字段或 JSON 未通过"
        checked[grammar] = r,form
    flash_folder = "transfer-flash"
    if not (folder/flash_folder/"transfer-1.json").exists():
        flash_folder = "transfer-flash-retry"
    for name,model in (("transfer-27b","bonsai2-27b"),("transfer-7b","ui-tars-1.5-7b"),(flash_folder,"deepseek-flash")):
        prev = None
        for i in (1,2):
            p=folder/name/f"transfer-{i}.json"
            r=json.loads(p.read_bytes())
            wire(r,transfer_messages(old[5]["最终方案"],prev))
            if r["model"] != model or r["finish"] != "stop":
                raise ValueError("incomplete transfer")
            prev = r["text"]
            try:
                speech = json.loads(prev)
                valid = (isinstance(speech, dict) and set(speech) == {"处理动作","依据","剩余疑问"}
                         and all(isinstance(v, str) and v.strip() for v in speech.values()))
            except ValueError:
                valid = False
            form = "strict" if valid else "字段未通过"
            checked[p] = r,form
    saved = set(folder.glob("*/*.json"))
    if saved != set(checked):
        raise ValueError(f"unaudited record(s): {saved.symmetric_difference(checked)}")
    return checked


def render(rows):
    lines = ["# 端云角色对调 · 发言与请求收据", "", "2026-11-27，材料与发言均为合成设计讨论。"
             "下表每行对应一个实际模型回执。重复使用的封存首答只计一次。可展开各条查看原话；格式失败保留模型返回的文字。"
             "历史 Flash 对照、八张材料和各轮指令见[双向揭全实录](session-affinity-two-way-transcript-20261127.md)。",
             "", "[实测结论、设计变化和迁移表现](session-affinity-hybrid-20261127.md)", "",
             "| 记录 | 模型 | 格式 | 输入／输出 token | 请求耗时（秒） |","| --- | --- | --- | ---: | ---: |"]
    items = list(rows.items())
    for n,(p,(r,form)) in enumerate(items,1):
        use=r["usage"]
        lines.append(f"| [{p.parent.name}/{p.stem}](#r{n}) | {r['model']} | {form} | {use.get('prompt_tokens','—')}／{use.get('completion_tokens','—')} | {r['elapsed_s']:.2f} |")
    lines += ["","主链编号 0 至 6 分别为"+"、".join(TURN)+"。主链中甲或乙的 local 指该组的 Windows 模型。"
              "fixed 为固定发言对照，masked 只给特征或纯现象卡，shared 提供完整发言。文件名末尾 0 为首答，1 为格式重述。"
              "transfer 编号表示图纸委托的第一、二轮。", ""]
    for n,(p,(r,form)) in enumerate(items,1):
        lines.extend([f'<a id="r{n}"></a>',"", f"<details><summary>{p.parent.name}/{p.stem} · {r['model']} · {form}</summary>","",
                      "`"+r["request_hash"]+"`","",r["text"],"","</details>",""])
    return "\n".join(lines)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder",type=Path)
    ap.add_argument("baseline",type=Path)
    ap.add_argument("out",type=Path)
    args=ap.parse_args()
    result=render(records(args.folder,read_run(args.baseline)))
    with args.out.open("x",encoding="utf-8") as f:
        f.write(result)
