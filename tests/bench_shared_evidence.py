"""E102. Synchronous cloud collaboration over synthetic, physically separated evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import getpass
import hashlib
import http.client
import json
import os
from pathlib import Path
import random
import statistics
import time

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from inference_gateway import provider_host

MODEL = 'deepseek-flash'
OPTIONS = ('K', 'M', 'R', 'T')
ARMS = ('solo', 'shared', 'masked', 'reveal_only')
ROLES = ('分析员甲', '分析员乙')
SYSTEM = ('仅解决给出的虚构任务。用可见记录独立核对候选。输出 JSON 对象，answer 为一个候选代号，'
          'note 为一句简短可复核的证据或计数。即使资料不齐也给当前最佳估计。')


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make_case(family, rng):
    if family == 'ledger':
        rule = '选择总积分最高的仓位。按可见记录相加，每行是四个候选的有符号积分。'
        rows = [dict(id=f'账{i+1}', points=[rng.randint(-7, 8) for _ in OPTIONS]) for i in range(9)]
        common = dict(options=OPTIONS, rule=rule, records=rows[:1])
        scores = [r['points'] for r in rows]
    else:
        rule = '诊断一个故障部件。每个检测有四个候选的预测读数。对每条观测，读数完全匹配的候选加该条权重，选总分最高者。'
        patterns = [[rng.choice(('高','低','中')) for _ in OPTIONS] for _ in range(9)]
        rows = [dict(id=f'测{i+1}', observed=rng.choice(('高','低','中')), weight=rng.randint(1,5)) for i in range(9)]
        common = dict(options=OPTIONS, rule=rule, predictions={r['id']:v for r,v in zip(rows, patterns)}, records=rows[:1])
        scores = [[r['weight'] if x == r['observed'] else 0 for x in v] for r,v in zip(rows,patterns)]
    def winner(indices):
        sums = [sum(scores[i][j] for i in indices) for j in range(len(OPTIONS))]
        return OPTIONS[sums.index(max(sums))] if sums.count(max(sums)) == 1 else None
    local = [winner([0,*range(1,5)]), winner([0,*range(5,9)])]
    return dict(family=family, common=common, panels=[rows[1:5],rows[5:9]], gold=winner(range(9)), local=local)


def fixtures():
    cases = []
    for i, target in enumerate((0,1,2,0)):
        for j,family in enumerate(('ledger','diagnosis')):
            rng = random.Random(58271+2*i+j)
            for _ in range(10000):
                c = make_case(family, rng)
                if c['gold'] and all(c['local']) and c['local'].count(c['gold']) == target:
                    c['case'] = f'{family}-{i+1}'
                    cases.append(c)
                    break
            else:
                raise ValueError('no fixture in predeclared stratum')
    return cases


def board(c, role=None):
    parts = c['panels'] if role is None else [c['panels'][role]]
    return dict(c['common'], records=c['common']['records']+[row for part in parts for row in part])


def initial(c, role, masked):
    view = board(c,role if masked else None)
    return [dict(role='system',content=SYSTEM),
            dict(role='user',content=ROLES[role]+'，提交初判。可见资料：'+encoded(view).decode())]


def revision(c, role, draft, peer=None):
    text = '请独立定稿。现在公开全部原始资料：'+encoded(board(c)).decode()
    if peer is not None:
        text += '\n另一位分析员的初判（可能有误）：'+peer['text']
    return [*draft['messages'],dict(role='assistant',content=draft['text']),dict(role='user',content=text)]


def flash_chat(key, messages, cap):
    body = encoded(dict(model=MODEL,thinking={'type':'disabled'},temperature=0,stream=False,
                        response_format={'type':'json_object'},max_tokens=cap,messages=messages))
    conn = http.client.HTTPSConnection(provider_host(),timeout=75)
    start = time.monotonic()
    try:
        conn.request('POST','/chat/completions',body,{'Content-Type':'application/json','Authorization':'Bearer '+key})
        res = conn.getresponse()
        if res.status != 200:
            raise RuntimeError(f'provider returned HTTP {res.status}')
        data = json.load(res)
    finally:
        conn.close()
    elapsed = time.monotonic()-start
    choice = data['choices'][0]
    raw = choice['message'].get('content') or ''
    use = data['usage']
    if not 0 <= use['completion_tokens'] <= cap:
        raise ValueError('completion usage outside declared budget')
    return dict(messages=messages,text=raw,
                elapsed_s=round(elapsed,4),cap=cap,request_hash=digest(body),model=data['model'],
                finish=choice['finish_reason'],usage={k:use[k] for k in
                ('prompt_tokens','completion_tokens','prompt_cache_hit_tokens','prompt_cache_miss_tokens') if k in use})



def live(key, messages, cap):
    reply=flash_chat(key,messages,cap)
    try:
        obj = json.loads(reply['text'])
        valid = (isinstance(obj,dict) and obj.get('answer') in OPTIONS and isinstance(obj.get('note'),str)
                 and bool(obj['note'].strip()) and reply['finish']=='stop')
    except ValueError:
        valid = False
    return dict(reply,answer=obj['answer'] if valid else None,valid=valid)


def phase(call, requests, cap):
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        futures = [pool.submit(call,m,cap) for m in requests]
        rows = [f.result() for f in futures]
    return rows, round(time.monotonic()-start,4)


def run_case(c, idx, call):
    chair = (idx//2+idx%2)%2
    order = list(('solo','shared','masked'))
    order = order[idx%3:]+order[:idx%3]
    results = {}
    for arm in order:
        roles = [chair] if arm=='solo' else [0,1]
        cap = 512//(2*len(roles))
        drafts,t1 = phase(call,[initial(c,r,arm=='masked') for r in roles],cap)
        finals = [arm]
        if arm=='masked':
            finals = ['masked','reveal_only'] if idx%2==0 else ['reveal_only','masked']
        for name in finals:
            requests = [revision(c,r,drafts[j],drafts[1-j] if name in ('shared','masked') else None)
                        for j,r in enumerate(roles)]
            replies,t2 = phase(call,requests,cap)
            results[name] = dict(roles=roles,first=drafts,final=replies,first_s=t1,final_s=t2)
    return dict(case=c['case'],chair=chair,order=order,arms=results)


def score(c, trial):
    rows = []
    for arm in ARMS:
        g = trial['arms'][arm]
        first = [r['answer'] for r in g['first']]
        final = [r['answer'] for r in g['final']]
        chair_idx = g['roles'].index(trial['chair'])
        right = final[chair_idx] == c['gold']
        initial_hits = first.count(c['gold'])
        valid_first = all(r['valid'] for r in g['first'])
        receipts = g['first']+g['final']
        row = dict(kind='collaboration',case=c['case'],family=c['family'],arm=arm,
                   gold=c['gold'],chair=ROLES[trial['chair']],initial=first,final=final,answer=final[chair_idx],
                   correct=right,initial_hits=initial_hits,both_wrong=valid_first and len(first)==2 and initial_hits==0,
                   had_right=bool(initial_hits),repaired=False,spoiled=False,invalid=sum(not r['valid'] for r in receipts),
                   total_s=round(g['first_s']+g['final_s'],4),out_cap=sum(r['cap'] for r in receipts))
        row['repaired']=row['both_wrong'] and right
        row['spoiled']=row['had_right'] and not right and len(first)==2
        for key in ('prompt_tokens','completion_tokens','prompt_cache_hit_tokens','prompt_cache_miss_tokens'):
            row[key]=sum(r['usage'][key] for r in receipts) if all(key in r['usage'] for r in receipts) else None
        rows.append(row)
    return rows


def summarize(rows):
    summary = {}
    for arm in ARMS:
        group = [r for r in rows if r['arm']==arm]
        summary[arm] = dict(n=len(group),passed=sum(r['correct'] for r in group),
                            repaired=sum(r['repaired'] for r in group),both_wrong=sum(r['both_wrong'] for r in group),
                            spoiled=sum(r['spoiled'] for r in group),had_right=sum(r['had_right'] for r in group),
                            invalid=sum(r['invalid'] for r in group),p95_s=max(r['total_s'] for r in group),
                            output_mean=statistics.mean(r['completion_tokens'] for r in group))
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'source.txt').write_text(digest(Path(__file__).read_bytes())+'  tests/bench_shared_evidence.py\n')
    cases=fixtures()
    (args.out/'fixtures.json').write_bytes(encoded(cases))
    print('Frozen fixture SHA256',digest(encoded(cases)),flush=True)
    key=os.environ.get('DEEPSEEK_API_KEY') or getpass.getpass('DeepSeek credential (hidden): ')
    for idx,c in enumerate(cases):
        t=run_case(c,idx,lambda m,cap:live(key,m,cap))
        (args.out/(c['case']+'.json')).write_bytes(encoded(t))
        print(c['case'],[(r['arm'],r['answer'],r['correct']) for r in score(c,t)],flush=True)


if __name__=='__main__':
    main()
