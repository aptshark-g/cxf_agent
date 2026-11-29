#!/usr/bin/env python3
"""Render the E71 measured p95 and the capacity gate from archived rows."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

from reportlab import Version
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Circle, Line, PolyLine
from reportlab.lib.colors import HexColor

from render_benchmark_figures import canvas, label, MUTED


ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    source = ROOT / 'docs/evidence/mpi-local-capacity-20261124.json'
    evidence = json.loads(source.read_text())
    rows = evidence['summary']
    capacity = evidence['capacity']
    colors = {'cold': '#64748b', 'reuse': '#087f8c', 'shared': '#b45309'}
    names = {'cold': 'Cold session', 'reuse': 'Resident session', 'shared': 'Shared prefix'}
    d = canvas('Local MPI session capacity', 'E71   |   3 ranks   |   4096 KV slots   |   2 GiB inference RSS gate',
               height=680, date='2026-11-24')
    left, right, bottom, top = 104, 1120, 144, 470
    loads = sorted({row['offered'] for row in rows})
    highest = max(row['p95_ns'] / 1e9 for row in rows if row['completed'] == row['submitted'])
    ceiling = max(4, math.ceil(highest / 2) * 2)

    def x(n):
        return left + (right - left) * (n - 1) / (loads[-1] - 1)

    def y(seconds):
        return bottom + (top - bottom) * seconds / ceiling

    for seconds in range(0, ceiling + 1, 2):
        yy = y(seconds)
        d.add(Line(left, yy, right, yy, strokeColor=HexColor('#e2e8f0')))
        label(d, left - 12, yy - 4, str(seconds), 13, MUTED, 'end')
    for n in loads:
        label(d, x(n), bottom - 23, str(n), 13, MUTED, 'middle')
    label(d, left, top + 15, 'Complete-task p95 (seconds)', 15, MUTED)
    label(d, (left + right) / 2, 68, 'Simultaneous tasks offered', 15, MUTED, 'middle')
    d.add(Line(left, y(2), right, y(2), strokeColor=HexColor('#475569'), strokeDashArray=[5, 5]))
    label(d, right + 9, y(2) + 4, '2 s', 13, MUTED)

    for i, mode in enumerate(colors):
        color = HexColor(colors[mode])
        legend_x = left + i * 335
        d.add(Circle(legend_x, 536, 5, fillColor=color, strokeColor=color))
        label(d, legend_x + 12, 531, f'{names[mode]}   |   {capacity[mode]} qualify', 15, color)
        points = []
        for row in sorted((r for r in rows if r['mode'] == mode), key=lambda r:r['offered']):
            xx = x(row['offered'])
            if row['completed'] == row['submitted']:
                yy = y(row['p95_ns'] / 1e9)
                points += [xx, yy]
                d.add(Circle(xx, yy, 5, fillColor=color if row['qualified'] else HexColor('#ffffff'),
                             strokeColor=color, strokeWidth=2))
            else:
                if len(points) > 2:
                    d.add(PolyLine(points, strokeColor=color, strokeWidth=1.5))
                points = []
                yy = bottom - 38 - i * 8
                d.add(Line(xx - 4, yy - 4, xx + 4, yy + 4, strokeColor=color, strokeWidth=2))
                d.add(Line(xx - 4, yy + 4, xx + 4, yy - 4, strokeColor=color, strokeWidth=2))
        if len(points) > 2:
            d.add(PolyLine(points, strokeColor=color, strokeWidth=1.5))
    label(d, left, 50, 'Filled: meets both gates. Hollow: p95 or RSS misses. Cross: incomplete, p95 omitted.', 13, MUTED)

    stem = ROOT / 'docs/benchmarks/figures/mpi-local-capacity'
    renderSVG.drawToFile(d, str(stem.with_suffix('.svg')))
    with tempfile.TemporaryDirectory(prefix='cxf-mpi-chart-') as folder:
        pdf = Path(folder) / 'figure.pdf'
        renderPDF.drawToFile(d, str(pdf))
        subprocess.run(['/usr/bin/sips', '-s', 'format', 'png', str(pdf),
                        '--out', str(stem.with_suffix('.png'))], check=True, capture_output=True)
    provenance = {'renderer': f'ReportLab {Version}', 'renderer_source_sha256': sha(Path(__file__)),
                  'evidence_sha256': {source.name: sha(source)},
                  'figures': {stem.with_suffix(ext).name: sha(stem.with_suffix(ext)) for ext in ('.svg', '.png')}}
    (stem.parent / 'mpi-local-capacity-provenance.json').write_text(json.dumps(provenance, indent=2)+'\n')


if __name__ == '__main__':
    main()
