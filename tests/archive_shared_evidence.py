"""Verify the E102 inputs and score real receipts; publish only synthetic evidence and metrics."""
import argparse
from datetime import date
import json
from pathlib import Path
import re

from bench_shared_evidence import ARMS, MODEL, OPTIONS, board, digest, encoded, fixtures, initial, revision, score, summarize


def solve(view):
    totals=dict.fromkeys(view['options'],0)
    for r in view['records']:
        if 'points' in r:
            delta=r['points']
        else:
            delta=[r['weight'] if x==r['observed'] else 0 for x in view['predictions'][r['id']]]
        for label,points in zip(view['options'],delta):
            totals[label]+=points
    ordered=sorted(totals,key=totals.get,reverse=True)
    if totals[ordered[0]]==totals[ordered[1]]: raise ValueError('ambiguous fixture')
    return ordered[0]


def check_call(r, expected, cap):
    payload=dict(model=MODEL,thinking={'type':'disabled'},temperature=0,stream=False,
                 response_format={'type':'json_object'},max_tokens=cap,messages=expected)
    if r['messages']!=expected or r['request_hash']!=digest(encoded(payload)) or r['cap']!=cap:
        raise ValueError('wire view or token budget differs')
    try:
        v=json.loads(r['text'])
    except ValueError:
        v={}
    accepted=(r['finish']=='stop' and isinstance(v,dict) and v.get('answer') in OPTIONS
              and isinstance(v.get('note'),str) and bool(v['note'].strip()))
    if r['valid']!=accepted or r['answer']!=(v['answer'] if accepted else None):
        raise ValueError('strict score differs from provider receipt')
    if not r['model'] or r['elapsed_s']<=0 or not 0<r['usage']['completion_tokens']<=cap:
        raise ValueError('invalid usage or timing')
    u=r['usage']
    if 'prompt_cache_miss_tokens' in u and u['prompt_cache_hit_tokens']+u['prompt_cache_miss_tokens']!=u['prompt_tokens']:
        raise ValueError('provider cache accounting disagrees')
    # Secondary reading of a syntactically complete first answer field when the rest was cut short.
    text=r['text']
    match=re.match(r'^\s*\{\s*"answer"\s*:\s*"([KMRT])"\s*[,}]',text)
    tentative=r['answer'] or (match.group(1) if match else None)
    return dict(request_sha256=r['request_hash'],reply_sha256=digest(text.encode()),model=r['model'],
                valid=accepted,answer=r['answer'],visible_choice=tentative,finish=r['finish'],
                cap=cap,elapsed_s=r['elapsed_s'],usage=u)


def verify(c,t,index):
    who=(index//2+index%2)%2
    if (solve(board(c)),[solve(board(c,r)) for r in range(2)])!=(c['gold'],c['local']):
        raise ValueError('oracle mismatch')
    if t['case']!=c['case'] or t['chair']!=who or set(t['arms'])!=set(ARMS):
        raise ValueError('trial identity mismatch')
    results=score(c,t)
    packed={}
    for arm,row in zip(ARMS,results):
        g=t['arms'][arm]
        roles=[who] if arm=='solo' else [0,1]
        cap=512//(2*len(roles))
        if g['roles']!=roles or len(g['first'])!=len(roles) or len(g['final'])!=len(roles):
            raise ValueError('missing task round')
        first=[]; final=[]
        for j,r in enumerate(roles):
            m=initial(c,r,arm in ('masked','reveal_only'))
            first.append(check_call(g['first'][j],m,cap))
            peer=g['first'][1-j] if arm in ('shared','masked') else None
            final.append(check_call(g['final'][j],revision(c,r,g['first'][j],peer),cap))
        row['choice_only_correct']=final[roles.index(who)]['visible_choice']==c['gold']
        row['chair_invalid']=not final[roles.index(who)]['valid']
        packed[arm]=dict(first=first,final=final,first_s=g['first_s'],final_s=g['final_s'])
    if t['arms']['masked']['first']!=t['arms']['reveal_only']['first']:
        raise ValueError('ablation draft reuse mismatch')
    return results,packed


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('--date',type=date.fromisoformat,required=True)
    args=ap.parse_args()
    raw=(args.folder/'fixtures.json').read_bytes()
    if raw!=encoded(fixtures()): raise ValueError('frozen fixture mismatch')
    rows=[]; receipts={}
    for i,c in enumerate(fixtures()):
        t=json.loads((args.folder/(c['case']+'.json')).read_bytes())
        group,receipts[c['case']]=verify(c,t,i)
        rows.extend(group)
    used=[r for arms in receipts.values() for arm,g in arms.items()
          for phase in ('first','final') if (arm,phase)!=('reveal_only','first') for r in g[phase]]
    data=dict(experiment='E102',measured_on=args.date.isoformat(),scope='Cloud-only masked versus full initial evidence on eight synthetic tasks with a paired evidence-only reveal.',
              model=MODEL,returned_models=sorted({r['model'] for r in used}),physical_calls=len(used),
              physical_usage={k:sum(r['usage'][k] for r in used) for k in ('prompt_cache_miss_tokens','completion_tokens','prompt_tokens','prompt_cache_hit_tokens')
                              if all(k in r['usage'] for r in used)},
              fixtures_sha256=digest(raw),runner_sha256=(args.folder/'source.txt').read_text().split()[0],
              fixtures=fixtures(),rows=rows,summary=summarize(rows),receipts=receipts,
              limits=['Two synthetic task families, stratified by the visible-evidence optimum. One draw per arm and case.',
                      'Two identities use the same provider alias. Billed prompt-cache usage is separate from engine prefill or physical KV.',
                      'Output caps match in total; actual billed tokens and per-call caps differ. Format and length failures count as failed tasks.',
                      'Eight task latencies per arm. The reveal control reuses masked first-round calls and timing; external provider cache and load are uncontrolled.'])
    with args.output.open('x') as out:
        json.dump(data,out,ensure_ascii=False,indent=2)
        out.write('\n')
    print('Verified physical calls:',len(used))


if __name__=='__main__': main()
