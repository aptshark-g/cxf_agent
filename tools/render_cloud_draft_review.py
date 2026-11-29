#!/usr/bin/env python3
"""Render E78 time from source completion to the first local token."""
import hashlib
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
    source = ROOT / 'docs/evidence/cloud-draft-review-20261125.json'
    summary = json.loads(source.read_text())['summary']
    modes = [('wait-all', 'Wait for full draft', '#426689'),
             ('overlap', 'Prefill during generation', '#087d76')]
    profiles = [('deepseek-replay', 'DeepSeek Flash trace'),
                ('paced', 'Paced SSE fixture'), ('burst', 'Burst SSE fixture')]
    drawing = Drawing(925, 375)
    drawing.add(Rect(0, 0, 925, 375, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(drawing, 42, 337, 'Local review after the cloud stream ends', 24, bold=True)
    label(drawing, 42, 310, 'E78  |  Mac Metal and native C Qwen3 0.6B  |  20 matched trials per source', 13, MUTED)
    for x, (_, title, color) in zip((43, 260), modes):
        drawing.add(Rect(x, 279, 16, 11, fillColor=HexColor(color), strokeColor=None))
        label(drawing, x + 23, 279, title, 13)

    left, right = 253, 848
    step = 50
    limit = math.ceil(max(r['after_end_p95_ns'] for r in summary) / 1e6 * 1.06 / step) * step

    def scale(ms):
        return left + (right - left) * ms / limit

    for tick in range(0, limit + 1, step):
        x = scale(tick)
        drawing.add(Line(x, 74, x, 253, strokeColor=HexColor('#d5e0ea')))
        label(drawing, x, 56, str(tick), 12, MUTED, 'middle')
    for index, (profile, title) in enumerate(profiles):
        y = 232 - index * 59
        label(drawing, 42, y - 16, title, 14)
        for offset, (mode, _, color) in enumerate(modes):
            stats = next(r for r in summary if (r['profile'], r['mode']) == (profile, mode))
            value = stats['after_end_p95_ns'] / 1e6
            x, bar_y = scale(value), y - offset * 18
            ink = HexColor(color)
            drawing.add(Rect(left, bar_y - 5, x - left, 11, fillColor=ink, strokeColor=None))
            label(drawing, x + 7, bar_y - 4, f'{value:.1f}', 12, ink)

    label(drawing, left, 23, 'Source sends the terminal SSE segment to first local token, p95 (ms)', 12, MUTED)
    stem = ROOT / 'docs/benchmarks/figures/cloud-draft-review'
    svg, png = stem.with_suffix('.svg'), stem.with_suffix('.png')
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix='cxf-cloud-review-chart-') as folder:
        pdf = Path(folder) / 'figure.pdf'
        renderPDF.drawToFile(drawing, str(pdf))
        subprocess.run(['sips', '-s', 'format', 'png', pdf, '--out', png], check=True, capture_output=True)
    provenance = {
        'renderer': f'ReportLab {Version}',
        'renderer_source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'evidence_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'figures': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (svg, png)},
    }
    stem.with_name(stem.name + '-provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')


if __name__ == '__main__':
    main()
