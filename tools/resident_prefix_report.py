"""Validate E126 source transfers, receiver receipts and matched suffix oracles."""
from math import ceil

MODES = ('resident', 'retransfer', 'cold')


def summaries(data):
    output = []
    for length in (80, 320):
        rows = [r for r in data['rows'] if r['prefix_tokens'] == length]
        indexed = {(r['block'], r['mode'], r['session']): r for r in rows}
        witness = data['publishers'][str(length)]
        assert len(rows) == len(indexed) == 105
        assert [s['sent'] for s in witness] == list(range(1, 40))
        receipts = []
        for block in (-1, 0, 1, 2):
            for mode in MODES[max(0, block):] + MODES[:max(0, block)]:
                for session in range(2 if block == -1 else 11):
                    r = indexed[block, mode, session]
                    assert len(r['ids']) > 0
                    if mode == 'resident':
                        assert r['ids'] == indexed[block, 'retransfer', session]['ids']
                    assert 0 < r['first_ms'] <= r['task_ms']
                    attach = mode == 'retransfer' or (mode == 'resident' and session == 0)
                    assert r['hit'] == (mode == 'resident' and session > 0)
                    assert r['transfers'] == r['imports'] == int(attach)
                    assert r['cached'] == (0 if mode == 'cold' else length)
                    if attach:
                        receipts.append(r['bytes'])
                    else:
                        assert not r['bytes']
        assert receipts == [s['bytes'] for s in witness]
        for mode in MODES:
            for population in ('all', 'followup'):
                group = [r for r in rows if r['mode'] == mode and r['block'] >= 0
                         and (population == 'all' or r['session'] > 0)]
                def p95(field):
                    return sorted(r[field] for r in group)[ceil(.95*len(group))-1]
                output.append(dict(prefix_tokens=length, mode=mode, population=population,
                                   samples=len(group), cold_matches=sum(r['ids'] == indexed[r['block'], 'cold', r['session']]['ids'] for r in group),
                                   first_p95_ms=p95('first_ms'), task_p95_ms=p95('task_ms'),
                                   transfers=sum(r['transfers'] for r in group), imports=sum(r['imports'] for r in group),
                                   payload_bytes=sum(r['bytes'] for r in group)))
    return output


def section(data, tr):
    rows = summaries(data)
    lines = ['## '+tr('E126 · KV prefix reuse on the Windows node', 'E126 · Windows 推理节点的 KV 前缀复用'), '',
             tr('p95 in milliseconds for independent follow-up sessions, 30 per cell. All three modes use the same suffixes.',
                '下表为后续独立会话的 p95，单位为毫秒，每格 30 笔。三组使用相同后缀。'), '',
             '| Prefix tokens | Mode | First token p95 | Task p95 | Transfers / imports | Cold ID matches |',
             '|---:|---|---:|---:|---:|---:|']
    for r in rows:
        if r['population'] == 'followup':
            lines.append(f"| {r['prefix_tokens']} | {r['mode']} | {r['first_p95_ms']:.1f} | {r['task_p95_ms']:.1f} | {r['transfers']} / {r['imports']} | {r['cold_matches']} / {r['samples']} |")
    return lines + ['', '![E126 task p95](figures/resident-prefix.png)', '',
                    '[Method](METHODOLOGY.md#e126) · [All requests and follow-ups](data/resident-prefix.csv)', '']
