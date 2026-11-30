"""Paired task p95 on a common logarithmic time axis."""
import json
import math
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save
from resident_prefix_report import summaries


def main():
    rows = summaries(json.loads((ROOT/'docs/evidence/resident-prefix-20261130.json').read_bytes()))
    fig = Drawing(860, 350)
    fig.add(Rect(0, 0, 860, 350, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(fig, 26, 315, 'Windows follow-up latency with a shared KV prefix', 21, bold=True)
    label(fig, 26, 292, 'Complete task p95  /  30 independent suffix requests per strategy and length', 12)
    colors = {'resident':'#087d68', 'retransfer':'#97451e', 'cold':'#335c98'}
    def x(ms):
        return 158 + 520*(math.log10(ms)-1)/3
    for ms in (10, 100, 1000, 10000):
        fig.add(Line(x(ms), 62, x(ms), 250, strokeColor=HexColor('#d6dce0')))
        label(fig, x(ms)-10, 40, str(ms), 10)
    label(fig, 722, 40, 'milliseconds (log)', 10)
    for i, length in enumerate((80, 320)):
        y = 233-99*i
        label(fig, 25, y-22, f'{length} tokens', 15, bold=True)
        for j, r in enumerate(r for r in rows if r['prefix_tokens']==length and r['population']=='followup'):
            val, mode = r['task_p95_ms'], r['mode']
            at = y-24*j
            fig.add(Circle(x(val), at, 4.5, fillColor=HexColor(colors[mode]), strokeColor=None))
            label(fig, x(val)+9, at-4, f'{mode}  {val:.0f} ms', 11)
    save(fig, 'resident-prefix')


if __name__ == '__main__':
    main()
