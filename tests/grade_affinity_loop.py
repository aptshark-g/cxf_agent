"""Second, independent semantic audit after all E103 solver outputs were locked."""
import argparse
import getpass
import json
import os
import re
from pathlib import Path

from archive_affinity_loop import blind_sheet, load_trials, tagged
from bench_affinity_loop import save
from bench_shared_evidence import digest, encoded, flash_chat

SYSTEM=('你是独立评分员。对每条预测与事后记录做语义核验，不知道其来源。只计预测明确押中的实际未来事实，'
        '不同措辞但同一事件应该相同。仅提及对象、猜是否发生、泛泛计划、前提、或无法从记录确认的细节，不推出结果。'
        '区分订购数量和实际到货数量。必要时一句可命中多个已登记事实。主结论与记录冲突用 !，'
        '未验证用 ?，只重复归属或背景用 =。按输入原顺序输出 JSON 对象，键 labels 为字符串数组，'
        '命中项写按升序排列的事实编号字符串，否则写单个符号。不要输出解释。')


def labels(reply,n):
    items=json.loads(reply['text'])['labels']
    if not isinstance(items,list): raise ValueError('label vector required')
    def normalize(x):
        text=str(x).strip()
        if re.fullmatch(r'[1-3](?:[ ,，、+]*[1-3])*',text):
            return ''.join(sorted(set(re.findall(r'[1-3]',text))))
        return text
    codes=[normalize(x) for x in items]
    tagged([s or '?' for s in codes],n)
    if reply['finish']!='stop' or any('4' in s for s in codes): raise ValueError('unexpected judge reply')
    return codes


def judge(folder,out,key,resume=False):
    rows,_=load_trials(folder)
    sheet=blind_sheet(rows)
    out.mkdir(parents=True,exist_ok=resume)
    seal=dict(sha256=digest(encoded(sheet)))
    if resume:
        if json.loads((out/'sheet.json').read_bytes())!=seal: raise ValueError('blind sheet changed')
    else: save(out/'sheet.json',seal)
    for name,g in sheet.items():
        body=dict(后续记录=g['reveal'],登记事实={str(i):s for i,s in enumerate(g['facts'],1)},预测=g['claims'])
        messages=[dict(role='system',content=SYSTEM),dict(role='user',content=encoded(body).decode())]
        path=out/(name+'.json')
        if resume and path.exists():
            r=json.loads(path.read_bytes())
            if r['messages']!=messages: raise ValueError('saved call differs')
        else:
            r=flash_chat(key,messages,512)
            save(path,r)
        try: labels(r,len(g['claims']))
        except (KeyError,TypeError,ValueError):
            print('Unscored malformed judge output',name,flush=True)
        print('Scored blinded sheet',name,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--resume',action='store_true')
    args=ap.parse_args()
    key=os.environ.get('DEEPSEEK_API_KEY') or getpass.getpass('DeepSeek credential (hidden): ')
    judge(args.folder,args.out,key,args.resume)
