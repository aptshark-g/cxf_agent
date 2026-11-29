#!/usr/bin/env python3
"""Render the E83 Windows memory comparison from archived after-reply snapshots."""
import json

from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    data = json.loads((ROOT / 'docs/evidence/windows-model-memory-20261125.json').read_text())
    snapshots = {r['mode']: r for r in data['rows'] if r['phase'] == 'after_reply'}
    chart = Drawing(840, 382)
    chart.add(Rect(0, 0, 840, 382, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(chart, 25, 344, 'Windows llama.cpp memory after one reply', 23, bold=True)
    label(chart, 25, 319, 'UI-TARS 7B Q8_0   /   RTX 3080 Laptop   /   16 GPU layers requested   /   2,048-token context', 13)
    colors = {'mmap': '#087f8c', 'none': '#596b7c'}
    for i, mode in enumerate(colors):
        x = 25 + 198 * i
        chart.add(Rect(x, 283, 13, 13, fillColor=HexColor(colors[mode]), strokeColor=None))
        label(chart, x + 20, 284, '--load-mode ' + mode, 13)
    metrics = [('Process working set', 'working_set_bytes'), ('Resident GGUF mapping', 'gguf_resident_bytes'),
               ('Dedicated GPU', 'dedicated_gpu_bytes'), ('Shared GPU', 'shared_gpu_bytes')]
    for i, (name, field) in enumerate(metrics):
        y = 246 - i * 55
        label(chart, 25, y - 8, name, 14)
        for j, mode in enumerate(colors):
            value = snapshots[mode][field] / 2**30
            width = 67 * value
            base = y - 18 * j
            chart.add(Rect(208, base, width, 11, fillColor=HexColor(colors[mode]), strokeColor=None))
            label(chart, 215 + width, base, f'{value:.2f} GiB', 12)
    chart.add(Line(208, 60, 208, 260, strokeColor=HexColor('#aab5bd')))
    label(chart, 25, 25, 'One snapshot per mode. GGUF resident pages are part of the working set. Counters overlap.', 12)
    save(chart, 'windows-model-memory')


if __name__ == '__main__':
    main()
