"""E106 p95 comparison. Each panel has its own scale and starts at zero."""
import json
from reportlab.graphics.shapes import Drawing,Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT,label,save


def main():
    d=json.loads((ROOT/'docs/evidence/resident-checkpoint-20261129.json').read_bytes())
    chart=Drawing(820,382)
    chart.add(Rect(0,0,820,382,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(chart,24,346,'Checkpoint worker residency on a two-host LAN',21,bold=True)
    label(chart,24,318,'20 measured tasks per arm. Windows dials back to the Mac on both resident paths.',13)
    modes=('reuse','tunnel','direct')
    for y,field,title,divisor in ((283,'task_ms','Whole task p95 (s)',1000),(146,'sync_ms','Checkpoint p95 (ms)',1)):
        label(chart,24,y,title,15,bold=True)
        values=[sorted(r[field]/divisor for r in d['rows'] if not r['warmup'] and r['mode']==m)[18] for m in modes]
        for i,(name,value) in enumerate(zip(('SSH / new worker','Tunnel / resident','Direct / resident'),values)):
            row=y-30-29*i
            label(chart,24,row,name,13)
            chart.add(Rect(174,row-2,490*value/max(values),12,strokeColor=None,fillColor=HexColor(('#637489','#408294','#147557')[i])))
            label(chart,683,row,f'{value:.3f}',13,bold=True)
    label(chart,24,20,'Task timing starts at a ready window. Receipt lookup and final model generation use the existing transport.',12)
    save(chart,'resident-checkpoint')


if __name__=='__main__':
    main()
