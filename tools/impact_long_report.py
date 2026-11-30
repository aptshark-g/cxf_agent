"""Audit the two E120 transcripts and summarize every timed diagnosis."""
from collections import Counter
from hashlib import sha256
import json
import re
from math import ceil
from pathlib import Path
from statistics import median


def archive(whole,focused,question,plans,explanation):
    original=json.loads(plans.read_bytes())
    assert whole['cloud_requests']==focused['cloud_requests']==question['cloud_requests']==0
    assert whole['tool_executions']==2 and focused['tool_executions']==question['tool_executions']==0
    for key in ('model_sha256','binary_sha256','driver_sha256','runtime_sha256','total_kv','slo_ms','plans_sha256'):
        assert whole[key]==focused[key]
        if key!='binary_sha256':
            assert whole[key]==question[key]
    assert whole['plans_sha256']==sha256(plans.read_bytes()).hexdigest()
    out={k:v for k,v in whole.items() if k not in ('phases','rows','sources')}
    out['sources_by_condition']={'whole':whole['sources'],'excerpt':focused['sources'],'question':question['sources']}
    out['question_binary_sha256']=question['binary_sha256']
    out['output_caps']={'whole':32,'excerpt':32,'question':96}
    assert explanation['binary_sha256']==whole['binary_sha256'] and explanation['model_sha256']==whole['model_sha256']
    assert sorted(r['case'] for r in explanation['records'])==sorted(c for c in whole['cases'] if whole['cases'][c]['tool']['exit'])
    out['untimed_explanation']=explanation
    out['rows']=[]
    out['phases']=[]
    for name,cap in out['cases'].items():
        second=focused['cases'][name]
        assert cap['planner']==original['cases'][name]['planner']
        assert all(cap[k]==second[k] for k in ('planner','frames','tool','live'))
        third=question['cases'][name]
        assert all(cap[k]==third[k] for k in ('planner','frames','tool','live'))
        cap['excerpt_reference']=second['reference']
        cap['question_reference']=third['reference']
    for condition,data in [('whole',whole),('excerpt',focused),('question',question)]:
        out['rows'].extend(dict(condition=condition,**r) for r in data['rows'])
        out['phases'].extend(dict(condition=condition,**p) for p in data['phases'])
    summarize(out)
    return out


def summarize(data):
    groups=[]
    for name,cap in data['cases'].items():
        frames=cap['frames']
        body=''.join(part for _,part in frames[1:-1])
        status=frames[-1][1]
        assert status==f"#test exit={cap['tool']['exit']} signal=0 timeout=0 io_error=0 bytes={len(body.encode())}\n"
        assert sha256((body+'\n'+status).encode()).hexdigest()==cap['tool']['receipt_sha256']
        module=cap['planner']['plan']['affected_module']
        suite=cap['planner']['plan']['suite']
        progress=[s for s in body.splitlines() if ' complete; checked ' in s]
        assert progress==[f'{suite} batch {i} complete; checked {24*i} inputs' for i in range(1,25)]
        failure_lines=[s for s in body.splitlines() if s.startswith('not ok ')]
        assert failure_lines==([] if name=='shipping' else [f'not ok {module} input=12 expected=ACCEPT actual=REJECT'])
        assert cap['tool']['exit']==int(bool(failure_lines)) and cap['tool']['assertions']==576
    for condition in ('whole','excerpt','question'):
        for width in (1,2):
            for policy in ('wait-all','adaptive'):
                keys=dict(condition=condition,width=width,policy=policy)
                def subset(items):
                    return [r for r in items if all(r[k]==v for k,v in keys.items())]
                rows=subset(data['rows'])
                phases=subset(data['phases'])
                assert len(rows)==20 and Counter(r['case'] for r in rows)=={'shipping':10,'allocation':10}
                assert {(r['block'],r['trial']) for r in rows}=={(b,t) for b in range(2) for t in range(10)}
                assert sorted(p['block'] for p in phases)==[0,1]
                assertions=0
                for r in rows:
                    cap=data['cases'][r['case']]
                    ref=cap['live' if condition=='whole' else condition+'_reference']
                    assert r['input_sha256']==ref['input_sha256']
                    assert r['tokens_match']==(r['ids']==ref['ids'])
                    if cap['tool']['exit']:
                        expected=bool(re.fullmatch(r'(?:not ok\s+)?inventory\s+input=12\s+expected=ACCEPT\s+actual=REJECT[.]?',
                                                   r['answer'].strip(),re.I))
                    else:
                        expected=r['answer'].strip().upper().rstrip('.')=='NONE'
                    assertion_ok=expected
                    if condition=='question' and cap['tool']['exit']:
                        answer=' '.join(r['answer'].lower().replace('`','').replace('*','').replace('≥','>=').split())
                        assertion_ok=all(re.search(pattern,answer) for pattern in (
                            r'\binventory\b',r'\b12\b',r'expect\w*.{0,35}\baccept(?:ed)?\b',
                            r'(?:actual\w*|instead|but|got|returned).{0,40}\breject(?:ed)?\b'))
                        changed=re.search(r'(?:>=\s*12|-ge 12|greater than or equal to 12).{0,120}'
                                          r'(?:(?<![=>])>\s*12|-gt 12|greater than 12)',answer)
                        expected=assertion_ok and bool(changed)
                    assert r['correct']==expected
                    assertions+=assertion_ok
                    assert r['reused']+r['evaluated']==r['prompt'] and r['extra_evaluations']>=0
                    if policy=='wait-all':
                        assert r['pre_end_evaluated']==r['reused']==0
                seconds=sum(p['seconds'] for p in phases)
                good=sum(r['correct'] for r in rows)
                within=sum(r['correct'] and r['task_ms']<=data['slo_ms'] for r in rows)
                early=[r['pre_end_evaluated'] for r in rows]
                groups.append(dict(**keys,correct=good,n=len(rows),within=within,correct_min=60*good/seconds,
                    within_min=60*within/seconds,assertions=assertions,assertions_min=60*assertions/seconds,matched=sum(r['tokens_match'] for r in rows),
                    first_ms=sorted(r['first_ms'] for r in rows)[ceil(.95*len(rows))-1],
                    task_ms=sorted(r['task_ms'] for r in rows)[ceil(.95*len(rows))-1],
                    early=median(early),early_min=min(early),early_max=max(early),
                    reused=median(r['reused'] for r in rows),extra=max(r['extra_evaluations'] for r in rows)))
    return groups


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('whole','excerpt','question','explanation','out'):
        cli.add_argument('--'+name,type=Path,required=True)
    args=cli.parse_args()
    plans=Path(__file__).resolve().parents[1]/'docs/evidence/impact-review-20261129.json'
    data=archive(json.loads(args.whole.read_bytes()),json.loads(args.excerpt.read_bytes()),json.loads(args.question.read_bytes()),plans,json.loads(args.explanation.read_bytes()))
    with args.out.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')
