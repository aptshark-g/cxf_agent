#!/usr/bin/env python3
"""Render archived E74 first-token latency."""
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import tempfile

from reportlab import Version
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.lib.colors import HexColor

from render_benchmark_figures import MUTED, label

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / 'docs/evidence/lan-draft-prefill-20261125.json'
    evidence = json.loads(source.read_text())
    rows = [row for row in evidence['rows'] if row['primary'] and not row['warmup']]
    ordered = sorted(evidence['summary'], key=lambda r: (r['profile'], r['mode']))
    step = .5
    maximum = math.ceil(max(row['first_token_ns'] for row in rows) / 1e9 / step) * step
    drawing = Drawing(925, 415)
    drawing.add(Rect(0, 0, 925, 415, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(drawing, 42, 374, 'First-token latency after submitting an edited prompt', 24, bold=True)
    label(drawing, 42, 346, 'E74  |  Mac and Windows over LAN mTLS  |  Qwen3 0.6B, 4 CPU threads', 14, MUTED)

    left, right, bottom, top = 215, 813, 105, 306

    def to_x(ns):
        return left + (right - left) * (ns / 1e9) / maximum

    for tick in range(round(maximum / step) + 1):
        value = step * tick
        x = to_x(value * 1e9)
        drawing.add(Line(x, bottom, x, top, strokeColor=HexColor('#d5e0ea')))
        label(drawing, x, bottom - 23, f'{value:g}', 13, MUTED, 'middle')

    for index, summary in enumerate(ordered):
        profile, mode = summary['profile'], summary['mode']
        title = f"{'Tail' if profile == 'late-edit' else 'Middle'} edit · {'cold' if mode == 'cold' else 'draft'}"
        y = 278 - 48 * index
        color = HexColor('#365f88' if mode == 'cold' else '#087d76')
        label(drawing, 42, y - 5, title, 15)
        group = [row for row in rows if (row['profile'], row['mode']) == (profile, mode)]
        for row in group:
            jitter = (row['pair'] % 5 - 2) * 2.8
            x = to_x(row['first_token_ns'])
            drawing.add(Circle(x, y + jitter, 2.6, fillColor=HexColor('#ffffff'),
                               strokeColor=color, strokeWidth=1.1))
        p95 = summary['first_p95_ns']
        x = to_x(p95)
        drawing.add(Line(x, y - 13, x, y + 13, strokeColor=color, strokeWidth=2.4))
        label(drawing, x + 7, y + 12, f'{p95 / 1e9:.2f}', 13, color)

    label(drawing, (left + right) / 2, 56, 'From submit to first generated token (seconds)', 14, MUTED, 'middle')
    label(drawing, 42, 22, '24 measured runs per row. Dots show runs. Labeled ticks show nearest-rank p95.', 12, MUTED)

    stem = ROOT / 'docs/benchmarks/figures/lan-draft-prefill'
    svg, png = stem.with_suffix('.svg'), stem.with_suffix('.png')
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix='cxf-draft-chart-') as folder:
        pdf = Path(folder) / 'figure.pdf'
        renderPDF.drawToFile(drawing, str(pdf))
        subprocess.run(['sips', '-s', 'format', 'png', pdf, '--out', png],
                       check=True, capture_output=True)
    provenance = {
        'renderer': f'ReportLab {Version}',
        'renderer_source_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'evidence_sha256': sha256(source.read_bytes()).hexdigest(),
        'figures': {p.name: sha256(p.read_bytes()).hexdigest() for p in (svg, png)},
    }
    stem.with_name(stem.name + '-provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')


if __name__ == '__main__':
    main()
