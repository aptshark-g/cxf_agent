#!/usr/bin/env python3
"""Render E82 untraced task p95 and the separately traced decode peaks."""
import json
import math
import reportlab
from reportlab.graphics.shapes import Circle, Line, PolyLine
from reportlab.lib.colors import HexColor

from analyze_pipeline_threads import PATHS, POLICIES, THREADS, groups, native_steps, peak_block
from render_benchmark_figures import ROOT, OUT, COLORS, MUTED, canvas, label, legend, panel, save, sha

STEM = 'pipeline-threads'


def main():
    path = ROOT/f'docs/evidence/{STEM}-20261125.json'
    data = json.loads(path.read_text())
    cells = {(r['transport'],r['policy'],r['threads']):r for r in groups(data)}
    order = [(wire,policy) for wire in PATHS for policy in POLICIES]
    names = {'wait-all':'wait all','overlap':'fixed','adaptive':'adaptive'}
    labels = [f"{'Pipe' if wire == 'pipe' else 'mTLS'} / {names[policy]}" for wire,policy in order]
    chart = canvas('How many CPU threads should review the stream?',
                   'E82  |  Same Mac, Metal A at four host threads  |  512 source tokens, 32 review tokens',
                   height=1210, date=data['measured_on'])
    legend(chart, 1080, ['1 reviewer thread', '2 reviewer threads', '4 reviewer threads'])
    for y, field, title, unit, scale, digits in (
        (779, 'complete_off_p95_ns', 'Whole task with probe off', 'p95, seconds', 1e9, 2),
        (448, 'peak_decode_on_p95_ns', 'Longest decode in each task with probe on', 'p95 of task maxima, ms', 1e6, 1)):
        series = []
        for n in THREADS:
            values = [cells[wire,policy,n][field] / scale for wire,policy in order]
            series.append([dict(median=v, min=v, max=v) for v in values])
        panel(chart, y, title, labels, series, unit, height=218, width=1050, x=93, digits=digits)
    selected = peak_block(data)
    first = selected[0]
    label(chart, 55, 351, 'Individual decode times in the block containing the slowest token', 19, bold=True)
    label(chart, 55, 325, f"Matched block {first['case']}  |  {first['transport']} / {names[first['policy']]}  |  instrumented runs, same output positions", 14, MUTED)
    series = [[s['decode_ns']/1e6 for s in list(native_steps(r))[1:]] for r in selected]
    peak = max(max(v) for v in series)
    quantum = 10**math.floor(math.log10(peak))
    ceiling = math.ceil(peak/quantum*2)/2*quantum
    for fraction in (0, .5, 1):
        y = 125 + 149*fraction
        label(chart, 88, y-4, f'{fraction*ceiling:g}', 12, anchor='end')
        chart.add(Line(99, y, 1130, y, strokeColor=HexColor('#dde4e9')))
    label(chart, 55, 286, 'ms', 12, MUTED)
    for values, color in zip(series, COLORS):
        points = [(104 + i*34.0, 125 + v*149/ceiling) for i,v in enumerate(values)]
        chart.add(PolyLine(points, strokeColor=HexColor(color), strokeWidth=1.6))
        for x,y in points:
            chart.add(Circle(x,y,2.5,fillColor=HexColor(color),strokeColor=None))
    for i in range(0,31,2):
        label(chart, 104+i*34.0, 104, str(i+2), 11, anchor='middle')
    label(chart, 600, 79, 'B output token index', 12, MUTED, anchor='middle')
    label(chart, 60, 53, '12 measured tasks per bar. Nearest-rank p95 is the observed maximum. Decode peaks cover reviewer tokens 2-32.', 13, MUTED)
    save(chart, STEM)
    figures = OUT/'figures'
    (figures/(STEM+'-provenance.json')).write_text(json.dumps({
        'renderer': f'ReportLab {reportlab.Version}',
        'renderer_source_sha256': sha(ROOT/'tools/render_pipeline_threads.py'),
        'analysis_source_sha256': sha(ROOT/'tools/analyze_pipeline_threads.py'),
        'evidence_sha256': sha(path),
        'figures': {f'{STEM}.{ext}': sha(figures/f'{STEM}.{ext}') for ext in ('png','svg')},
    }, indent=2)+'\n')


if __name__ == '__main__':
    main()
