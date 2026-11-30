"""Draw the measured length points and the one-second task saving reference."""
import json
from math import ceil, floor
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from bonsai_length_report import summarize
from render_benchmark_figures import ROOT,label,save


def main():
    name='bonsai-lan-lengths'
    rows=summarize(json.loads((ROOT/f'docs/evidence/{name}-20261129.json').read_bytes()))
    fig=Drawing(990,650)
    fig.add(Rect(0,0,990,650,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,28,612,'Windows to Mac review: what changes with output length?',23,bold=True)
    label(fig,28,585,'Live Bonsai 27B / Mac Qwen3-1.7B CPU / paired replay of each source timeline',14)
    teal,slate,amber='#087866','#526585','#b46520'
    def panel(x,y,title,series,step,threshold=None):
        w,h=377,137
        label(fig,x-38,y+h+47,title,16,bold=True)
        for i,(legend,color,_) in enumerate(series):
            lx=x-36+i*190
            fig.add(Line(lx,y+h+23,lx+20,y+h+23,strokeColor=HexColor(color),strokeWidth=2.5))
            label(fig,lx+25,y+h+19,legend,11)
        values=[v for _,_,numbers in series for v in numbers]+[0]
        if threshold is not None:
            values.append(threshold)
        lo=floor(min(values)/step)*step
        hi=max(lo+step,ceil(max(values)/step)*step)
        def ordinate(v):
            return y+(v-lo)*h/(hi-lo)
        for i in range(round((hi-lo)/step)+1):
            v=lo+i*step
            at=ordinate(v)
            fig.add(Line(x,at,x+w,at,strokeColor=HexColor('#dee4e8')))
            label(fig,x-7,at-4,f'{v:g}',10,anchor='end')
        if threshold is not None:
            at=ordinate(threshold)
            ref=Line(x,at,x+w,at,strokeColor=HexColor(amber),strokeWidth=1.2)
            ref.strokeDashArray=[5,3]
            fig.add(ref)
        ticks=[x+12+(r['tokens']-rows[0]['tokens'])*(w-24)/(rows[-1]['tokens']-rows[0]['tokens']) for r in rows]
        for at,r in zip(ticks,rows):
            label(fig,at,y-16,f"{r['tokens']:g}",11,anchor='middle')
        for _,color,numbers in series:
            points=[(at,ordinate(n)) for at,n in zip(ticks,numbers)]
            for p,q in zip(points,points[1:]):
                fig.add(Line(*p,*q,strokeColor=HexColor(color),strokeWidth=2))
            for p in points:
                fig.add(Circle(*p,3.8,fillColor=HexColor(color),strokeColor=HexColor(color)))
        label(fig,x+w/2,y-36,'Bonsai completion tokens',11,anchor='middle')
    for i,(field,title) in enumerate((('first_ms','Request to first review token: p95 (s)'),
                                      ('task_ms','Request to review completion: p95 (s)'))):
        series=[(legend,color,[r[mode][field]/1000 for r in rows])
                for mode,legend,color in [('wait-all','Wait for full text',slate),('stable','Live prefill',teal)]]
        panel(70+480*i,350,title,series,max(1,ceil(max(max(v) for _,_,v in series)/5)))
    kv=[('Ready before end',slate,[r['early_kv'] for r in rows]),('Reused at commit',teal,[r['reused'] for r in rows])]
    panel(70,96,'Mac KV: median tokens',kv,128)
    savings=[('Wait-all p95 minus live p95',teal,[r['task_saved']/1000 for r in rows])]
    panel(550,96,'Task time saved: p95 difference (s)',savings,.5,threshold=1)
    label(fig,28,26,'Dashed line: one second. Connected points are observed bins; the crossing between bins was not measured.',12)
    save(fig,name)


if __name__=='__main__':
    main()
