"""E103. Run the two cloud policies on stripped text, lock all forecasts, then unblind locally."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import getpass
import json
import os
from pathlib import Path
import time

from affinity_cases import cases
from bench_shared_evidence import digest, encoded, flash_chat

ARMS=('shared','masked')
CAP=256
SYSTEM=('你在分析去掉身份与时间标识的虚构通信。只据可见正文推断新消息接续哪一句历史，或另开任务。'
        '请推演接下来最可能被后续记录核验的两个不同具体事件、动作或测量值，每条一句且单一断言，不要只复述归属，'
        '不要列备选或写多个可能。以 JSON 回复，parent 为接续原话的逐字全文，另开用空串。'
        'predictions 是两个独立短句的数组；无需解释。')


def prepare(c, role, arm, flip):
    v=c['public']
    clues=v['clues'] if arm=='shared' else v['clues'][(role+flip)%2::2]
    # Histories are referenceable verbatim in both arms. No artificial conversation labels.
    return [dict(role='system',content=SYSTEM),
            dict(role='user',content=('先查前后相承的线索。' if role==0 else '先查可能改变任务的线索。')+'历史原话：'+encoded(v['history']).decode()+'\n新来的消息：'+v['message']+
                 '\n可用现场材料：'+encoded(clues).decode()+'\n请独立提交首轮预测。')]


def revised(c,draft,peer):
    return [*draft['messages'],dict(role='assistant',content=draft['text']),
            dict(role='user',content='双方现场材料现在合并：'+encoded(c['public']['clues']).decode()+
                 '\n同伴已锁定的初判：'+peer['text']+'\n请根据两人初判及已知材料推演后续，按同一 JSON 格式修订。')]


def parsed(r):
    try:
        d=json.loads(r['text'])
    except ValueError:
        return None
    if (r['finish']!='stop' or not isinstance(d,dict) or not isinstance(d.get('parent'),str)
            or not isinstance(d.get('predictions'),list) or len(d['predictions'])!=2
            or not all(isinstance(v,str) and v.strip() for v in d['predictions'])):
        return None
    return d


def save(p,value):
    with p.open('xb') as out:
        out.write(encoded(value))


def run(out, key):
    dataset=cases()
    out.mkdir(parents=True,exist_ok=False)
    public=[dict(case=c['case'],public=c['public']) for c in dataset]
    sealed=[dict(case=c['case'],sealed=c['sealed']) for c in dataset]
    save(out/'public.json',public)
    save(out/'sealed.json',sealed)
    save(out/'commit.json',dict(public=digest(encoded(public)),sealed=digest(encoded(sealed)),
                                sources={p.name:digest(p.read_bytes()) for p in
                                         [Path(__file__),Path(__file__).with_name('affinity_cases.py'),
                                          Path(__file__).with_name('bench_shared_evidence.py')]}))
    print('Pre-call seal',digest(encoded(sealed)),flush=True)
    locks=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i,c in enumerate(public):
            order=ARMS if i%2==0 else ARMS[::-1]
            for arm in order:
                prefix=f'{i:02}-{arm}'
                timings={}
                requests=[prepare(c,r,arm,i%2) for r in range(2)]
                for stage in ('first','final'):
                    start=time.monotonic()
                    jobs=[pool.submit(flash_chat,key,m,CAP) for m in requests]
                    replies=[]
                    for r,job in enumerate(jobs):
                        reply=job.result()
                        path=out/f'{prefix}-{stage}-{r}.json'
                        save(path,reply)
                        locks.append(dict(file=path.name,hash=digest(path.read_bytes())))
                        replies.append(reply)
                    timings[stage]=round(time.monotonic()-start,4)
                    if stage=='first':
                        requests=[revised(c,replies[r],replies[1-r]) for r in range(2)]
                save(out/f'{prefix}-timing.json',timings)
            print(f'Sealed both policy forecasts for case {i+1}/{len(public)}',flush=True)
    save(out/'locked.json',locks)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    key=os.environ.get('DEEPSEEK_API_KEY') or getpass.getpass('DeepSeek credential (hidden): ')
    run(args.out,key)
