"""Render the measured final prompt work of the E115 alpha request."""
import json
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT,label,save
from reclaim_report import metrics


def main():
    data=json.loads((ROOT/'docs/evidence/gateway-tail-reclaim-20261129.json').read_bytes())
    rows=metrics(data)
    fig=Drawing(800,245)
    fig.add(Rect(0,0,800,245,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,24,209,'Final prompt work after the other review commits',21,bold=True)
    label(fig,24,182,'Mac Metal / 2,080-token shared budget / same long draft and greedy output',13)
    for i,r in enumerate(rows):
        x,y=142,125-i*48
        label(fig,24,y+4,'Whole eviction' if i==0 else 'Tail eviction',14)
        total=r['kept']+r['evaluated']
        for field,color,name in [('kept','#0c7660','reused'),('evaluated','#536780','evaluated')]:
            count=r[field]
            if count:
                width=605*count/total
                fig.add(Rect(x,y,width,25,fillColor=HexColor(color),strokeColor=None))
                label(fig,x+width/2,y+8,f'{count:,} {name}',13,color=HexColor('#ffffff'),anchor='middle')
                x+=width
    label(fig,24,27,'Counts come from the native final prefill receipt for each of 20 measured pressure pairs per policy.',12)
    save(fig,'gateway-tail-reclaim')


if __name__=='__main__':
    main()
