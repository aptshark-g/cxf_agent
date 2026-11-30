"""E123 metrics. Phases are homogeneous replay waves including both concurrent jobs."""
from collections import Counter
from statistics import median

from impact_pair_report import p95, totals

MODES = ('wait-all', 'known', 'stream')


def token_band(count):
    if count < 1:
        raise ValueError('missing Windows completion usage')
    if count <= 110:
        return '1–110'
    if count <= 240:
        return '111–240'
    return '241+'


def aggregate(data):
    rows = data['rows']
    by_id = {r['sample_id']:r for r in rows}
    assert len(rows) == len(by_id)
    phases = data['waves']
    for mode in MODES:
        assert Counter(i for w in phases if w['mode']==mode for i in w['samples']) == Counter(by_id.keys())
    for phase in phases:
        members = [by_id[i] for i in phase['samples']]
        assert phase['span_ns']>0 and len(members)==members[0]['width']
        assert len({(r['width'],token_band(r['windows_tokens'])) for r in members})==1
    result = []
    for width in (1,2):
        for band in ('1–110','111–240','241+'):
            batch = [r for r in rows if r['width']==width and token_band(r['windows_tokens'])==band]
            if not batch:
                continue
            ids = {r['sample_id'] for r in batch}
            saved = [r['known']['task_ms']-r['stream']['task_ms'] for r in batch]
            match = sum(r['wait-all']['ids']==r['known']['ids']==r['stream']['ids'] for r in batch)
            for mode in MODES:
                samples = [r[mode] for r in batch]
                windows_ok = [data['grades'][r['source_sha256']]['correct'] for r in batch]
                mac_ok = [data['grades'][s['answer_sha256']]['correct'] for s in samples]
                good = sum(w and m for w,m in zip(windows_ok,mac_ok))
                span = sum(w['span_ns'] for w in phases if w['mode']==mode and w['samples'][0] in ids)
                usage = [r['windows_tokens'] for r in batch]
                early = [totals(s,r['cuts']) for s,r in zip(samples,batch)]
                result.append(dict(width=width, band=band, mode=mode, count=len(batch), token_matches=match,
                    windows_min=min(usage), windows_max=max(usage), windows_correct=sum(windows_ok),
                    mac_correct=sum(mac_ok), mac_at_limit=sum(len(s['ids'])==data['mac_generation_limit'] for s in samples),
                    correct=good, correct_min=60e9*good/span,
                    first_ms=p95([s['first_ms'] for s in samples]), task_ms=p95([s['task_ms'] for s in samples]),
                    incremental_ms=median(saved), incremental_wins=sum(v>0 for v in saved),
                    log_kv=median(e['log'] for e in early), other_kv=median(e['other_known'] for e in early),
                    new_kv=median(e['windows'] for e in early),
                    replay_jitter_ms=max(s['replay_jitter_ns'] for s in samples)/1e6))
    return result
