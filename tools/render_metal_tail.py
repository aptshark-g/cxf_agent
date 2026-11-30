"""Plot all 59 transitions for the paired task with the largest measured sync increase."""
import json
from reportlab.graphics.shapes import Circle, Drawing, Group, Line, PolyLine, Rect
from reportlab.lib.colors import HexColor
from metal_tail_report import MODES, comparisons, split_sync
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/metal-tail-20261130.json').read_bytes())
    sample=max((r for r in comparisons(data) if r['run']=='probe'),key=lambda r:r['sync_delta_ms'])
    row=next(r for r in data['rows'] if r['sample_id']==sample['sample_id'])
    full=Drawing(1010,690)
    fig=Group()
    fig.translate(0,242)
    fig.add(Rect(0,0,1010,448,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(fig,30,404,'GPU execution inside each token synchronization',22,bold=True)
    label(fig,30,377,f"Largest paired sync increase: {row['sample_id']}  /  147 Windows tokens, two sessions, diagnostic build",14)
    curves={mode:[split_sync(t)['gpu']/1e6 for t in row['probe'][mode]['timeline']] for mode in MODES}
    top=(int(max(max(line) for line in curves.values())/5)+1)*5
    for i in range(5):
        y=88+i*59
        fig.add(Line(77,y,953,y,strokeColor=HexColor('#dde4e8')))
        label(fig,65,y-3,f'{i*top/4:g}',11,anchor='end')
    label(fig,31,337,'ms',12)
    for idx,mode in enumerate(MODES):
        color=HexColor(('#455e85','#b05222')[idx])
        x=622+idx*166
        fig.add(Line(x,348,x+26,348,strokeColor=color,strokeWidth=2))
        label(fig,x+32,344,mode,13)
        points=[]
        for i,v in enumerate(curves[mode]):
            points.extend([77+i*876/58,88+v*236/top])
        fig.add(PolyLine(points,strokeColor=color,strokeWidth=1.7))
    for i in (1,10,20,30,40,50,59):
        label(fig,77+(i-1)*876/58,68,str(i),11,anchor='middle')
    label(fig,480,43,'Single-token decode transition after emission',13,anchor='middle')
    label(fig,30,15,'GPU time is the union of observed command-buffer execution intersected with explicit synchronization.',11)
    full.add(fig)
    full.add(Rect(0,0,1010,242,fillColor=HexColor('#ffffff'),strokeColor=None))
    known,stream=(row['probe'][m]['timeline'] for m in MODES)
    idx=max(range(len(known)),key=lambda i:split_sync(stream[i])['sync']-split_sync(known[i])['sync'])
    pair=(known[idx],stream[idx])
    label(full,30,219,f"Transition {idx+1} to {idx+2}: largest sync increase within this pair",17,bold=True)
    label(full,30,197,'Each lane is one command. Thin orange: submitted to GPU start. Teal: GPU execution. Dot: host wait returned.',12)
    end=max(t['interval_ns'] for t in pair)
    def axis(v): return 205+v*740/end
    for group,(mode,t) in enumerate(zip(MODES,pair)):
        for j,c in enumerate(t['commands']):
            y=171-69*group-j*15
            label(full,38,y-2,f'{mode}  /  buffer {j+1}',11)
            full.add(Line(axis(c[2]),y+2,axis(c[4]),y+2,strokeColor=HexColor('#d58529'),strokeWidth=2))
            full.add(Rect(axis(c[4]),y-1,max(.6,axis(c[5])-axis(c[4])),6,fillColor=HexColor('#197e73'),strokeColor=None))
            for cb,_,_,stop in t['waits']:
                if cb==c[0]:
                    full.add(Circle(axis(stop),y+2,2.8,fillColor=HexColor('#273a51'),strokeColor=None))
    for ms in range(0,int(end/1e6)+1,2):
        label(full,axis(ms*1e6),45,str(ms),10,anchor='middle')
    label(full,550,22,'ms since the preceding token was emitted',12,anchor='middle')
    save(full,'metal-tail')


if __name__=='__main__':
    main()
