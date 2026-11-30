"""Plot E122 paired tail latency and completed token positions before the Windows terminal."""
import json
from reportlab.graphics.shapes import Drawing,Rect
from reportlab.lib.colors import HexColor
from impact_pair_report import summarize
from render_benchmark_figures import ROOT,label,save


def main():
    d=json.loads((ROOT/'docs/evidence/impact-pairs-20261129.json').read_bytes())
    groups=sorted(summarize(d),key=lambda g:(g['width'],g['mode']=='adaptive'))
    fig=Drawing(980,356)
    fig.add(Rect(0,0,980,356,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,24,316,'Windows diagnosis to Mac summary',23,bold=True)
    label(fig,24,288,'20 matched outputs per concurrency level / one archived inventory regression',14)
    for x,key,title in [(170,'first','First Mac token p95 (s)'),(435,'task','Completion p95 (s)'),(695,'correct_min','Correct tasks/min')]:
        label(fig,x,238,title,14,bold=True)
        scale=max(g[key] for g in groups) or 1
        for i,g in enumerate(groups):
            y=198-i*42
            if x==170:
                mode='stream' if g['mode']=='adaptive' else 'wait-all'
                label(fig,24,y,f"{g['width']} session(s) / {mode}",12)
            value=g[key]
            w=150*value/scale
            fig.add(Rect(x,y-2,w,15,fillColor=HexColor('#147767' if g['mode']=='adaptive' else '#586c86'),strokeColor=None))
            label(fig,x+w+5,y,f'{value:.1f}' if key=='correct_min' else f'{value/1000:.3f}',12)
    label(fig,24,25,'Timing starts at the Windows request and ends at the local reviewer; archived Flash planning and tool execution excluded.',12)
    save(fig,'impact-pairs')


if __name__=='__main__':
    main()
