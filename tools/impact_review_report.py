"""Summarize confirmed plans, tool receipts, local verdicts and closed-loop timings."""
from math import ceil
from statistics import median


def summarize(data):
    cases=data['cases']
    assert data['plan_source']=='live-provider' and data['cloud_requests']==len(cases)==2
    assert data['tool_executions']==2
    groups=[]
    for width in (1,2):
        for policy in ('wait-all','adaptive'):
            rows=[r for r in data['rows'] if (r['width'],r['policy'])==(width,policy)]
            phases=[p for p in data['phases'] if (p['width'],p['policy'])==(width,policy)]
            assert {(r['block'],r['trial']) for r in rows}=={(b,t) for b in range(2) for t in range(10)}
            assert len(rows)==20 and len(phases)==2
            seconds=sum(p['seconds'] for p in phases)
            within=good=0
            local=[]
            for r in rows:
                c=cases[r['case']]
                assert all(r[k]==c['live'][k] for k in ('ids','answer','receipt_sha256','input_sha256','correct'))
                assert r['reused']+r['evaluated']==r['prompt'] and r['extra_evaluations']>=0
                if policy=='wait-all':
                    assert r['reused']==r['pre_end_evaluated']==0
                good+=r['correct']
                within+=r['correct'] and r['task_ms']<=data['slo_ms']
                local.append(r['task_ms']-c['planner']['planning_ns']/1e6)
            def p95(values):
                return sorted(values)[ceil(.95*len(values))-1]
            groups.append(dict(width=width,policy=policy,correct=good,within=within,n=len(rows),
                first_ms=p95([r['first_ms'] for r in rows]),task_ms=p95([r['task_ms'] for r in rows]),
                local_ms=p95(local),tasks_min=60*len(rows)/seconds,correct_min=60*good/seconds,
                within_min=60*within/seconds,pre_end=median(r['pre_end_evaluated'] for r in rows),
                reused=median(r['reused'] for r in rows),extra=max(r['extra_evaluations'] for r in rows)))
    return groups
