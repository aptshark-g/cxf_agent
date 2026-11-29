"""Plot observed E101 switch latency, extra prefill and working set."""
import json
from reportlab.graphics.shapes import Drawing, Rect, Line
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    cells=json.loads((ROOT/'docs/evidence/bonsai-switch-20261126.json').read_text())['cells']
    chart=Drawing(930,280)
    chart.add(Rect(0,0,930,280,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(chart,24,242,'Bonsai 27B | Returning to a long conversation',22,bold=True)
    label(chart,24,216,'Four shared-prefix histories on one Windows GPU, 40 returns per setting, host KV budget 0 MiB',13)
    specs=[('p95_ms','First token p95','ms',1),('mean_old','Extra prefill per return','tokens',1),
           ('ws_bytes','Working set after switches','GiB',2**30)]
    for panel,(key,title,unit,scale) in enumerate(specs):
        x=24+panel*300
        label(chart,x,174,title,15,bold=True)
        maximum=max(abs(c[key]/scale) for c in cells) or 1
        for i,c in enumerate(cells):
            y=139-35*i
            v=c[key]/scale
            label(chart,x,y,f"{c['slots']} slots",12)
            chart.add(Line(x+46,y-3,x+46,y+10,strokeColor=HexColor('#7b8791')))
            bar=140*v/maximum
            chart.add(Rect(x+46+min(0,bar),y,min(140,abs(bar)),9,fillColor=HexColor('#087f8c'),strokeColor=None))
            text=f'{v:.2f}' if unit=='GiB' else f'{v:,.0f}'
            label(chart,x+196,y,text+' '+unit,11)
    label(chart,24,22,'Extra prefill compares each return with the identical contiguous continuation. Working sets average two processes.',12)
    save(chart,'bonsai-switch')


if __name__=='__main__':
    main()
