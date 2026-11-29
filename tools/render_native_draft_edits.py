#!/usr/bin/env python3
"""Render the separately measured local C CPU and Metal p95s."""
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
    source = ROOT / 'docs/evidence/native-draft-edits-20261125.json'
    summary = json.loads(source.read_text())['summary']
    profiles = [('append', 'Tail append'), ('tail-bpe', 'Tail BPE merge'),
                ('middle-delete', 'Middle deletion'), ('middle-replace', 'Middle replacement'),
                ('head-replace', 'Head replacement')]
    modes = [('cold', 'Cold', '#4f657b'), ('snapshot', 'Full-text reuse', '#386ba2'),
             ('edits', 'Patch reuse', '#087d76')]
    drawing = Drawing(1150, 463)
    drawing.add(Rect(0, 0, 1150, 463, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(drawing, 43, 421, 'Native C draft edits on CPU and Metal', 25, bold=True)
    label(drawing, 43, 392, 'E77  |  Apple M5 and Qwen3 0.6B Q8_0  |  24 matched inputs per edit position', 14, MUTED)
    for x, (_, title, color) in zip((44, 163, 321), modes):
        drawing.add(Rect(x, 357, 15, 12, fillColor=HexColor(color), strokeColor=None))
        label(drawing, x + 22, 358, title, 13)
    for index, (_, title) in enumerate(profiles):
        label(drawing, 44, 288 - 48 * index, title, 14)
    for backend, left, right, step in (('cpu', 230, 622, 200), ('metal', 685, 1084, 20)):
        panel = [r for r in summary if r['backend'] == backend]
        maximum = max(r['first_p95_ns'] for r in panel) / 1e6
        limit = math.ceil(maximum * 1.07 / step) * step

        def scale(ms):
            return left + (right - left) * ms / limit

        label(drawing, left, 326, 'CPU, p95 (ms)' if backend == 'cpu' else 'Metal, p95 (ms)', 15, bold=True)
        for tick in range(0, limit + 1, step):
            x = scale(tick)
            drawing.add(Line(x, 68, x, 311, strokeColor=HexColor('#d8e2ec')))
            label(drawing, x, 48, str(tick), 12, MUTED, 'middle')
        for index, (profile, _) in enumerate(profiles):
            for line, (mode, _, color) in enumerate(modes):
                row = next(r for r in panel if (r['profile'], r['mode']) == (profile, mode))
                value = row['first_p95_ns'] / 1e6
                y = 302 - 48 * index - 10 * line
                ink = HexColor(color)
                x = scale(value)
                drawing.add(Rect(left, y - 6, x - left, 7, fillColor=ink, strokeColor=None))
                label(drawing, x + 5, y - 5, f'{value:.1f}', 10, ink)
    label(drawing, 43, 21, 'Axes use different scales. Timing starts at the synthetic Enter commit. Initial draft prefill is measured separately.', 12, MUTED)

    stem = ROOT / 'docs/benchmarks/figures/native-draft-edits'
    svg, png = stem.with_suffix('.svg'), stem.with_suffix('.png')
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix='cxf-native-draft-chart-') as folder:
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
