#!/usr/bin/env python3
"""Render the E79 latency curves against measured local prompt token count."""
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
    source = ROOT / 'docs/evidence/adaptive-sse-review-20261125.json'
    evidence = json.loads(source.read_text())
    rows = [r for r in evidence['summary'] if r['profile'].startswith('lines-')]
    tokens = sorted({int(r['prompt_tokens_p50']) for r in rows})
    metrics = [('after_end_p95_ns', 'After SSE ends to first token, p95 (ms)'),
               ('review_done_p95_ns', 'Source start to review done, p95 (ms)')]
    styles = [('wait-all', 'Wait for full draft', '#4f657b'),
              ('overlap', 'Fixed prefill', '#386ba2'),
              ('adaptive', 'Adaptive prefill', '#087d76')]
    drawing = Drawing(1090, 468)
    drawing.add(Rect(0, 0, 1090, 468, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(drawing, 42, 428, 'Local review latency by prompt length', 25, bold=True)
    label(drawing, 42, 398, 'E79  |  Native Qwen3 0.6B on Mac Metal  |  One synthetic content line every 45 ms', 14, MUTED)
    for x, (_, title, color) in zip((44, 258, 431), styles):
        ink = HexColor(color)
        drawing.add(Line(x, 366, x + 23, 366, strokeColor=ink, strokeWidth=2))
        drawing.add(Circle(x + 12, 366, 4, fillColor=ink, strokeColor=None))
        label(drawing, x + 30, 362, title, 13)

    bottom, top = 96, 317
    for panel, (metric, heading) in enumerate(metrics):
        left, right = 103 + 519 * panel, 506 + 519 * panel
        x0, x1 = tokens[0] * .83, tokens[-1] * 1.05
        largest = max(r[metric] for r in rows) / 1e6
        step = next(step for step in (10, 20, 50, 100, 200, 500, 1000, 2000, 5000) if step >= largest/5)
        limit = math.ceil(largest/step) * step
        label(drawing, left, 337, heading, 14, bold=True)

        def x_of(token_count):
            return left + (right-left) * (token_count - x0) / (x1-x0)

        def y_of(ms):
            return bottom + (top-bottom) * ms / limit

        for tick in range(0, limit+1, step):
            y = y_of(tick)
            drawing.add(Line(left, y, right, y, strokeColor=HexColor('#d5e0ea')))
            label(drawing, left-11, y-4, str(tick), 12, MUTED, 'end')
        for n in tokens:
            x = x_of(n)
            drawing.add(Line(x, bottom, x, top, strokeColor=HexColor('#e8eef4')))
            label(drawing, x, bottom-19, str(n), 12, MUTED, 'middle')

        for mode, _, color in styles:
            ink = HexColor(color)
            points = sorted((r['prompt_tokens_p50'], r[metric] / 1e6) for r in rows if r['mode'] == mode)
            actual = [(x_of(n), y_of(ms)) for n, ms in points]
            for (a, b), (c, d) in zip(actual, actual[1:]):
                drawing.add(Line(a, b, c, d, strokeColor=ink, strokeWidth=2.2,
                                 strokeDashArray=[5, 3] if mode == 'overlap' else None))
            for x, y in actual:
                if mode == 'overlap':
                    drawing.add(Rect(x-4, y-4, 8, 8, fillColor=None, strokeColor=ink, strokeWidth=1.4))
                else:
                    drawing.add(Circle(x, y, 3.8, fillColor=ink, strokeColor=None))
        label(drawing, (left+right)/2, 49, 'Final local prompt tokens', 13, MUTED, 'middle')

    label(drawing, 43, 18, '12 trials per size and policy. Nearest-rank p95 is the maximum observed. Review output cap: 32 tokens.', 12, MUTED)
    stem = ROOT / 'docs/benchmarks/figures/adaptive-sse-review'
    svg, png = stem.with_suffix('.svg'), stem.with_suffix('.png')
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix='cxf-adaptive-sse-chart-') as folder:
        pdf = Path(folder) / 'figure.pdf'
        renderPDF.drawToFile(drawing, str(pdf))
        subprocess.run(['sips', '-s', 'format', 'png', pdf, '--out', png], check=True, capture_output=True)
    provenance = {
        'renderer': f'ReportLab {Version}', 'renderer_source_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'evidence_sha256': sha256(source.read_bytes()).hexdigest(),
        'figures': {p.name: sha256(p.read_bytes()).hexdigest() for p in (svg, png)}
    }
    stem.with_name(stem.name + '-provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')


if __name__ == '__main__':
    main()
