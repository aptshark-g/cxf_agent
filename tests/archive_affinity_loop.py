"""Verify sealed E103 exchanges and score open forecasts after an arm-blind semantic audit."""
import argparse
import json
from pathlib import Path

from affinity_cases import cases
from bench_affinity_loop import ARMS, CAP, parsed, prepare, revised
from bench_shared_evidence import MODEL, digest, encoded


def read(path):
    return json.loads(path.read_bytes())


def verify_wire(r,messages):
    body=dict(model=MODEL,thinking={'type':'disabled'},temperature=0,stream=False,
              response_format={'type':'json_object'},max_tokens=CAP,messages=messages)
    if r['cap']!=CAP or r['messages']!=messages or digest(encoded(body))!=r['request_hash']:
        raise ValueError('view or request budget mismatch')
    usage=r['usage']
    if not (0<usage['prompt_tokens']<=1536 and 0<usage['completion_tokens']<=CAP):
        raise ValueError('budget or accounting mismatch')


def load_trials(folder):
    lock=read(folder/'locked.json')
    paths=[f'{i:02}-{arm}-{stage}-{role}.json' for i in range(len(cases())) for arm in ARMS
           for stage in ('first','final') for role in range(2)]
    if len(lock)!=len(paths) or {r['file'] for r in lock}!=set(paths):
        raise ValueError('forecast lock incomplete')
    for r in lock:
        if r['hash']!=digest((folder/r['file']).read_bytes()): raise ValueError('changed after lock')
    commit=read(folder/'commit.json')
    for name in ('public','sealed'):
        raw=(folder/(name+'.json')).read_bytes()
        if digest(raw)!=commit[name] or json.loads(raw)!=[{'case':c['case'],name:c[name]} for c in cases()]:
            raise ValueError('fixture changed after commitment')
    rows=[]
    for i,c in enumerate(cases()):
        for arm in ARMS:
            base=f'{i:02}-{arm}'
            timing=read(folder/(base+'-timing.json'))
            first=[read(folder/f'{base}-first-{j}.json') for j in range(2)]
            for stage in ('first','final'):
                for role in range(2):
                    if stage=='first':
                        r=first[role]
                        m=prepare(c,role,arm,i%2)
                    else:
                        r=read(folder/f'{base}-final-{role}.json')
                        m=revised(c,first[role],first[1-role])
                    verify_wire(r,m)
                    answer=parsed(r)
                    rows.append(dict(case=c['case'],arm=arm,stage=stage,role=role,chair=role==i%2,
                                     parent=None if answer is None else answer['parent'].strip(),
                                     predictions=[] if answer is None else answer['predictions'],
                                     elapsed_s=r['elapsed_s'],phase_s=timing[stage],finish=r['finish'],
                                     model=r['model'],usage=r['usage'],request_sha256=r['request_hash'],
                                     reply_sha256=digest(r['text'].encode())))
    return rows,commit


def blind_sheet(rows):
    unique={(r['case'],p) for r in rows for p in r['predictions']}
    sheet={}
    for c in cases():
        claims=sorted((p for name,p in unique if name==c['case']),key=lambda p:digest(encoded([c['case'],p])))
        sheet[c['case']]=dict(reveal=c['sealed']['reveal'],facts=c['sealed']['facts'],claims=claims)
    return sheet


def tagged(codes,count):
    if len(codes)!=count: raise ValueError('one judgment required per blind claim')
    for token in codes:
        if token not in ('?','!','=') and (not token or any(ch not in '1234' for ch in token)
                                             or token!=''.join(sorted(set(token)))):
            raise ValueError('bad semantic label: '+token)


def parent_result(parent,c):
    if parent is None: return 'invalid'
    expected=c['sealed']['parent']
    if parent==expected: return 'continued' if expected else 'new'
    if not parent: return 'false_split'
    if parent not in c['public']['history']: return 'unresolved_quote'
    return 'wrong_parent' if expected else 'false_merge'


def analyze(rows,sheet,judgments,subset=None):
    gains=[]; stats=[]
    for c in cases():
        name=c['case']
        if subset is not None and name not in subset: continue
        claims=sheet[name]['claims']; codes=judgments[name]
        tagged(codes,len(claims))
        labels=dict(zip(claims,codes))
        hit={}
        for arm in ARMS:
            for stage in ('first','final'):
                group=[r for r in rows if (r['case'],r['arm'],r['stage'])==(name,arm,stage)]
                if len(group)!=2: raise ValueError('missing pair')
                chair,= [r for r in group if r['chair']]
                pred=[labels[p] for r in group for p in r['predictions']]
                hit[arm,stage]={int(n) for tag in pred if tag.isdigit() for n in tag if n!='4'}
                stats.append(dict(kind='affinity',case=name,arm=arm,stage=stage,
                                  outcome=parent_result(chair['parent'],c),truth='continue' if c['sealed']['parent'] else 'new',
                                  parent_correct=chair['parent']==c['sealed']['parent'],
                                  confirmed_facts=len(hit[arm,stage]),confirmed=sorted(hit[arm,stage]),
                                  additional_confirmations=pred.count('4'),verified_claims=sum(v.isdigit() for v in pred),unverified=pred.count('?'),
                                  contradicted=pred.count('!'),identity_only=pred.count('='),
                                  predictions=len(pred),invalid=sum(r['parent'] is None for r in group),
                                  prompt_tokens=sum(r['usage']['prompt_tokens'] for r in group),
                                  completion_tokens=sum(r['usage']['completion_tokens'] for r in group),
                                  phase_s=chair['phase_s']))
        for arm,other in (('shared','masked'),('masked','shared')):
            first,final=hit[arm,'first'],hit[arm,'final']
            isolated=first-hit[other,'first']
            gains.append(dict(case=name,arm=arm,first_unique=sorted(isolated),
                              other_caught_up=sorted(isolated & hit[other,'final']),
                              never_in_other=sorted(isolated-hit[other,'final']),
                              kept_after_exchange=sorted(isolated & final),new_on_revision=sorted(final-first),
                              unique_at_final=sorted(final-hit[other,'final'])))
    return stats,gains


def totals(stats,gains):
    result={}
    for arm in ARMS:
        measures={}
        for stage in ('first','final'):
            g=[r for r in stats if (r['arm'],r['stage'])==(arm,stage)]
            measures[stage]={k:sum(r[k] for r in g) for k in ('parent_correct','confirmed_facts','verified_claims',
                                                                'unverified','contradicted','identity_only','invalid','predictions','additional_confirmations')}
            measures[stage]['outcomes']={k:sum(r['outcome']==k for r in g) for k in
                ('continued','new','false_merge','false_split','wrong_parent','unresolved_quote','invalid')}
        g=[r for r in gains if r['arm']==arm]
        measures['novelty']={k:sum(len(r[k]) for r in g) for k in
            ('first_unique','other_caught_up','never_in_other','kept_after_exchange','new_on_revision','unique_at_final')}
        tasks=[r for r in stats if r['arm']==arm]
        measures['output_per_case']=sum(r['completion_tokens'] for r in tasks)/len(g)
        measures['input_per_case']=sum(r['prompt_tokens'] for r in tasks)/len(g)
        measures['p95_s']=round(max(sum(r['phase_s'] for r in tasks if r['case']==c['case']) for c in cases()),4)
        result[arm]=measures
    return result


def second_review(folder,sheet,rows,primary):
    from grade_affinity_loop import labels, SYSTEM
    if read(folder/'sheet.json')['sha256']!=digest(encoded(sheet)): raise ValueError('different judge sheet')
    codes={}; blanks=0; agreement=0; comparable=0; records=[]; excluded=[]
    for name,g in sheet.items():
        r=read(folder/(name+'.json'))
        body=dict(后续记录=g['reveal'],登记事实={str(i):s for i,s in enumerate(g['facts'],1)},预测=g['claims'])
        expected=[dict(role='system',content=SYSTEM),dict(role='user',content=encoded(body).decode())]
        if r['messages']!=expected or r['cap']!=512: raise ValueError('judge saw unexpected information')
        try: raw=labels(r,len(g['claims']))
        except (KeyError,TypeError,ValueError):
            excluded.append(name)
            records.append(dict(case=name,codes=None,usage=r['usage'],request_sha256=r['request_hash'],
                                response_sha256=digest(r['text'].encode()),model=r['model']))
            continue
        blanks+=raw.count('')
        for x,y in zip(raw,primary['labels'][name]):
            if x:
                comparable+=1
                agreement+=(set(x)&set('123')==set(y)&set('123'))
        codes[name]=[x or '?' for x in raw]
        records.append(dict(case=name,codes=raw,usage=r['usage'],request_sha256=r['request_hash'],
                            response_sha256=digest(r['text'].encode()),model=r['model']))
    scores,gains=analyze(rows,sheet,codes,subset=codes)
    matched,matched_gains=analyze(rows,sheet,primary['labels'],subset=codes)
    return dict(summary=totals(scores,gains),matched_primary=totals(matched,matched_gains),gains=gains,records=records,
                excluded_cases=excluded,ungraded_claims=blanks,
                comparable=comparable,agreed_primary_fact_sets=agreement)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('output',type=Path)
    ap.add_argument('--grades',type=Path,help='arm-blind annotations tied to sheet hash; omit to produce that sheet')
    ap.add_argument('--judge',type=Path,help='independent blinded Flash scoring receipts')
    args=ap.parse_args()
    rows,commit=load_trials(args.folder)
    sheet=blind_sheet(rows)
    if args.grades:
        grades=read(args.grades)
        if grades['sheet_sha256']!=digest(encoded(sheet)) or set(grades['labels'])!=set(sheet):
            raise ValueError('annotation sheet mismatch')
        stats,gains=analyze(rows,sheet,grades['labels'])
        data=dict(experiment='E103',measured_on='2026-11-27',scope='Two-agent anonymous session continuation and open held-out forecasts; 10 synthetic cases per arm.',
                  limits=['One run per policy, same cloud model. Eight distinct identifiable stories plus two identical observed inputs with opposite hidden origins.',
                          'Single arm-blind semantic audit, scored against precommitted observable events. No real user traffic or production routing.',
                          'Equal input/output ceilings. Real token usage differs. At n=10 nearest-rank p95 is the observed maximum.'],
                  commits=commit,locks_sha256=digest((args.folder/'locked.json').read_bytes()),fixtures=cases(),
                  rows=stats,gains=gains,summary=totals(stats,gains),receipts=rows,blind_grades=grades)
        if args.judge: data['second_review']=second_review(args.judge,sheet,rows,grades)
    else:
        data=sheet
    with args.output.open('x') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
        f.write('\n')


if __name__=='__main__': main()
