"""E113 task p95 by original Flash completion length."""
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from gateway_resident_report import summarize
from render_benchmark_figures import ROOT, label, save


def main():
    directory = ROOT/'docs/evidence'
    data = json.loads((directory/'gateway-resident-review-20261129.json').read_bytes())
    original = json.loads((directory/'gateway-live-lengths-20261129.json').read_bytes())
    rows = summarize(data, original)
    fig = Drawing(860, 345)
    fig.add(Rect(0, 0, 860, 345, fillColor=HexColor('#ffffff'), strokeColor=None))
    label(fig, 24, 307, 'Regular agentctl review on Mac Metal', 23, bold=True)
    label(fig, 24, 281, 'Task p95 / CLI launch to exit / original E111 SSE timing', 14)
    modes = [('restart','#52667d'), ('resident','#087959')]
    for i,(mode,color) in enumerate(modes):
        x=515+i*145
        fig.add(Rect(x,279,12,10,fillColor=HexColor(color),strokeColor=None))
        label(fig,x+17,279,mode.capitalize(),12)
    top=max(r[name] for r in rows for name,_ in modes)
    for i,r in enumerate(rows):
        y=238-i*69
        label(fig,24,y-8,f"{r['tokens']} tokens",14)
        for j,(name,color) in enumerate(modes):
            width=565*r[name]/top
            fig.add(Rect(136,y-j*21,width,13,fillColor=HexColor(color),strokeColor=None))
            label(fig,145+width,y-j*21+1,f"{r[name]:.0f} ms",12)
    label(fig,24,30,f"19 pairs per length. One resident load ({data['preload_ms']:.0f} ms) before timed requests. Fresh KV every turn.",12)
    save(fig,'gateway-resident-review')


if __name__=='__main__':
    main()
