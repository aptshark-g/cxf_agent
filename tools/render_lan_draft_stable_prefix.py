#!/usr/bin/env python3
"""Render E75 latency and discarded draft work."""
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import tempfile

from reportlab import Version
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import HexColor

from render_benchmark_figures import MUTED, label

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / 'docs/evidence/lan-draft-stable-prefix-20261125.json'
    evidence = json.loads(source.read_text())
    drawing = Drawing(925, 424)
    drawing.add(Rect(0, 0, 925, 424, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(drawing, 43, 384, 'Stable prefixes reduce work lost to draft edits', 25, bold=True)
    label(drawing, 43, 356, 'E75  |  Mac and native Windows over LAN mTLS  |  24 matched inputs per edit position', 13, MUTED)
    label(drawing, 228, 319, 'Submit to first generated token, p95 (seconds)', 14, bold=True)
    label(drawing, 724, 319, 'Discarded tokens', 13, bold=True)

    left, right = 228, 687
    limit = math.ceil(max(row['first_p95_ns'] for row in evidence['summary']) / 5e8) / 2

    def scale(seconds):
        return left + (right - left) * seconds / limit

    for tick in range(round(limit * 2) + 1):
        tick_s = tick / 2
        x = scale(tick_s)
        drawing.add(Line(x, 72, x, 299, strokeColor=HexColor('#d5e0ea')))
        label(drawing, x, 54, f'{tick_s:g}', 12, MUTED, 'middle')

    modes = {'cold': ('Cold', '#4f657b'), 'draft': ('Whole draft', '#3a6895'),
             'stable': ('Stable prefix', '#087d76')}
    for index, row in enumerate(evidence['summary']):
        title, palette = modes[row['mode']]
        position = 'Tail' if row['profile'] == 'late-edit' else 'Middle'
        y = 280 - 39 * index - (9 if index >= 3 else 0)
        color = HexColor(palette)
        value = row['first_p95_ns'] / 1e9
        x = scale(value)
        label(drawing, 43, y - 5, f'{position} | {title}', 14)
        drawing.add(Rect(left, y - 7, x - left, 14, fillColor=color, strokeColor=None))
        if x > right - 40:
            label(drawing, x - 8, y - 4, f'{value:.2f}', 11, HexColor('#ffffff'), 'end')
        else:
            label(drawing, x + 7, y - 4, f'{value:.2f}', 11, color)
        wasted = row['discarded_tokens'] / row['samples']
        label(drawing, 724, y - 5, f'{wasted:g} per input', 13, color)

    label(drawing, 43, 22, 'Bars show nearest-rank p95. Discarded tokens count edited KV positions. See the table for alignment replay.', 12, MUTED)

    stem = ROOT / 'docs/benchmarks/figures/lan-draft-stable-prefix'
    svg, png = stem.with_suffix('.svg'), stem.with_suffix('.png')
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix='cxf-stable-draft-chart-') as folder:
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
