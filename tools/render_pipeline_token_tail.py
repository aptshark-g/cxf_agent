#!/usr/bin/env python3
"""Plot the native post-first-token partition and the slowest traced reviewer."""
import json
import math

import reportlab
from reportlab.graphics.shapes import Line, Rect
from reportlab.lib.colors import HexColor
from analyze_pipeline_tokens import STAGES, attributed, native_steps, summaries
from render_benchmark_figures import ROOT, OUT, MUTED, canvas, label, save, sha

STEM = 'pipeline-token-tail'
COLORS = ('#147d83', '#de8d34', '#7456a1', '#8974a7', '#40588b', '#949ea9')
NAMES = ('Decode: owner on CPU', 'Decode: owner off CPU', 'Explicit sync', 'Logits access', 'Vocabulary scan', 'Host / finish')


def main():
    evidence = ROOT / f'docs/evidence/{STEM}-20261125.json'
    data = json.loads(evidence.read_text())
    traced = [r for r in data['rows'] if r['case'] and r['trace']]
    worst = max(traced, key=lambda r: attributed(r)['native_tail_ns'])
    d = canvas('Where the reviewer spends time after token 1',
               'E81  |  512 source tokens on Metal, 32 review tokens on CPU  |  12 matched trials per policy and path',
               height=750, date=data['measured_on'])
    for i, name in enumerate(NAMES):
        x, y = 56 + (i % 3) * 375, 626 - (i // 3) * 26
        d.add(Rect(x, y-1, 13, 13, fillColor=HexColor(COLORS[i]), strokeColor=None))
        label(d, x+19, y, name, 14)
    label(d, 55, 557, 'Share of native tail wall time', 17, bold=True)
    label(d, 55, 535, 'Pooled over each arm, including the final flush', 13, MUTED)
    names = {'wait-all': 'Wait all', 'overlap': 'Fixed', 'adaptive': 'Adaptive'}
    for i, row in enumerate(summaries(data)):
        y, x = 494 - 32*i, 199
        label(d, 55, y+3, f"{row['transport']} / {names[row['policy']]}", 13)
        for k, color in zip(STAGES, COLORS):
            width = 735 * row[k] / row['native_tail_ns']
            d.add(Rect(x, y, width, 17, fillColor=HexColor(color), strokeColor=None))
            x += width
        share = 100 * row['scan_ns'] / row['native_tail_ns']
        label(d, 948, y+3, f'{share:.2f}% scan', 13)
    label(d, 55, 293, 'Every inter-token interval in the longest traced native tail', 17, bold=True)
    steps = list(native_steps(worst))[1:]
    tail = attributed(worst)['native_tail_ns']/1e6
    finish = worst['token_profile']['finish_ns']/1e6
    label(d, 55, 271, f"{worst['transport']} / {names[worst['policy']]}  |  block {worst['case']}  |  native tail {tail:,.1f} ms  |  final flush {finish:.3f} ms", 13, MUTED)
    top_ms = max(t['wall_ns']/1e6 for t in steps)
    quantum = 10 ** math.floor(math.log10(top_ms))
    ymax = math.ceil(top_ms/quantum*2)/2*quantum
    for fraction in (0, .5, 1):
        y = 99 + 137*fraction
        d.add(Line(102,y,1120,y,strokeColor=HexColor('#dde4e9')))
        label(d, 91, y-4, f'{ymax*fraction:g}', 12, anchor='end')
    for i, t in enumerate(steps):
        x, y = 104 + 32.7*i, 99
        for k, color in zip(STAGES, COLORS):
            height = 137*t[k]/1e6/ymax
            d.add(Rect(x,y,24,height,fillColor=HexColor(color),strokeColor=None))
            y += height
        if i == 0 or (i+2) % 2 == 0:
            label(d, x+12, 81, str(i+2), 11, anchor='middle')
    label(d, 43, 241, 'ms', 12, MUTED)
    label(d, 565, 57, 'B output token index', 12, MUTED, anchor='middle')
    save(d, STEM)
    figures = OUT/'figures'
    (figures / (STEM+'-provenance.json')).write_text(json.dumps({
        'renderer': f'ReportLab {reportlab.Version}',
        'renderer_source_sha256': sha(ROOT/'tools/render_pipeline_token_tail.py'),
        'analysis_source_sha256': sha(ROOT/'tools/analyze_pipeline_tokens.py'),
        'evidence_sha256': sha(evidence),
        'figures': {f'{STEM}.{ext}': sha(figures/f'{STEM}.{ext}') for ext in ('png','svg')},
    }, indent=2)+'\n')


if __name__ == '__main__':
    main()
