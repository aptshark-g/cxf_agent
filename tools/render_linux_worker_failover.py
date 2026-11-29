#!/usr/bin/env python3
"""Render the archived E73 two-host timings as SVG and PNG."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile

from reportlab import Version
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.lib.colors import HexColor

from render_benchmark_figures import label, MUTED

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / 'docs/evidence/linux-worker-failover-latency-20261124.json'
    evidence = json.loads(source.read_text())
    drawing = Drawing(900, 423)
    drawing.add(Rect(0, 0, 900, 423, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(drawing, 44, 382, 'Worker failover over Tailscale', 26, bold=True)
    label(drawing, 44, 354, 'E73  |  macOS to Linux  |  Second read through confirmed receipt', 14, MUTED)

    left, right, bottom, top = 245, 817, 107, 315
    maximum = 7

    def to_x(seconds):
        return left + (right - left) * seconds / maximum

    for tick in range(maximum + 1):
        x = to_x(tick)
        drawing.add(Line(x, bottom, x, top, strokeColor=HexColor('#d5e0ea')))
        label(drawing, x, bottom - 23, str(tick), 13, MUTED, 'middle')

    rows = [('fresh-cold', 'Fresh TLS, cold standby'), ('reuse-cold', 'Reuse TLS, cold standby'),
            ('fresh-warm', 'Fresh TLS, warm standby'), ('reuse-warm', 'Reuse TLS, warm standby')]
    for index, (mode, title) in enumerate(rows):
        y = 287 - index * 51
        color = HexColor('#365f88' if mode.startswith('fresh') else '#087d76')
        label(drawing, 44, y - 5, title, 14)
        group = [row for row in evidence['rows'] if row['mode'] == mode and not row['warmup']]
        for row, delta in zip(group, (-7, 0, 7)):
            x = to_x(row['total_ns'] / 1e9)
            drawing.add(Circle(x, y + delta, 5, fillColor=HexColor('#ffffff'), strokeColor=color, strokeWidth=1.6))
        median_seconds = evidence['summary'][mode]['total_median_ns'] / 1e9
        median_x = to_x(median_seconds)
        drawing.add(Line(median_x, y - 14, median_x, y + 14, strokeColor=color, strokeWidth=2.5))
        label(drawing, median_x + 10, y + 14, f'{median_seconds:.2f}', 13, color)

    label(drawing, (left + right) / 2, 56, 'Elapsed time (seconds)', 14, MUTED, 'middle')
    label(drawing, 44, 22, 'Three timed runs per mode. Dots show runs and bars show medians. Warmup retained in the archive.', 12, MUTED)

    stem = ROOT / 'docs/benchmarks/figures/linux-worker-failover'
    svg, png = stem.with_suffix('.svg'), stem.with_suffix('.png')
    renderSVG.drawToFile(drawing, str(svg))
    with tempfile.TemporaryDirectory(prefix='cxf-failover-chart-') as folder:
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
