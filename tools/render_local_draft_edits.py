#!/usr/bin/env python3
"""Render the fate of the previously computed KV positions in E76."""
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
    source = ROOT / 'docs/evidence/local-draft-edits-20261125.json'
    evidence = json.loads(source.read_text())
    rows = [row for row in evidence['summary'] if row['mode'] == 'edits']
    titles = {'append': 'Tail append', 'tail-bpe': 'Tail append with BPE merge',
              'middle-delete': 'Middle deletion', 'middle-replace': 'Middle replacement',
              'head-replace': 'Head replacement'}
    metrics = [('reused', 'Retained', '#087d76'), ('replayed', 'Recomputed for alignment', '#b67b24'),
               ('discarded', 'Invalidated by edit', '#8c4b72')]
    drawing = Drawing(930, 386)
    drawing.add(Rect(0, 0, 930, 386, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(drawing, 42, 351, 'What happens to the draft’s cached KV after an edit?', 23, bold=True)
    label(drawing, 42, 324, 'E76  |  Local Qwen3 0.6B  |  24 matched inputs per edit type', 13, MUTED)
    for x, (_, title, color) in zip((42, 220, 485), metrics):
        drawing.add(Rect(x, 291, 15, 13, fillColor=HexColor(color), strokeColor=None))
        label(drawing, x + 22, 292, title, 13)

    left, right = 288, 849
    step = 64
    limit = math.ceil(max(sum(row[key] for key, _, _ in metrics) for row in rows) / step) * step

    def scale(tokens):
        return left + (right - left) * tokens / limit

    for tick in range(0, limit + 1, step):
        x = scale(tick)
        drawing.add(Line(x, 68, x, 274, strokeColor=HexColor('#d5e0ea')))
        label(drawing, x, 49, str(tick), 12, MUTED, 'middle')
    for index, row in enumerate(rows):
        y = 252 - 41 * index
        label(drawing, 42, y - 4, titles[row['profile']], 14)
        position = 0
        for key, _, color in metrics:
            count = row[key]
            if not count:
                continue
            width = scale(count) - left
            drawing.add(Rect(scale(position), y - 9, width, 18, fillColor=HexColor(color), strokeColor=None))
            if width >= 22:
                label(drawing, scale(position + count / 2), y - 4, f'{count:g}', 11,
                      HexColor('#ffffff'), 'middle')
            position += count
    label(drawing, 42, 22, 'Median positions from the old draft. New tokens and assistant framing are outside the bars.', 12, MUTED)

    stem = ROOT / 'docs/benchmarks/figures/local-draft-edits'
    svg, png = stem.with_suffix('.svg'), stem.with_suffix('.png')
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix='cxf-local-edits-chart-') as folder:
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
