"""Render E105 whole-task p95 and diagnostic phase medians from the archived samples."""
import json
from statistics import median
from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/checkpoint-transport-20261128.json').read_bytes())
    chart=Drawing(900,460)
    chart.add(Rect(0,0,900,460,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(chart,25,422,'Windows checkpoint transport',23,bold=True)
    label(chart,25,393,'Whole task p95 (seconds)  |  20 evaluation tasks per setting',15)
    rows=[r for r in data['rows'] if not r['warmup']]
    clean=[r for r in rows if r['kind']=='timing']
    modes=('off','on','reuse')
    values=[sorted(r['task_ms']/1000 for r in clean if r['mode']==mode)[18] for mode in modes]
    for i,(title,value) in enumerate(zip(('Standby off','New SSH','Reused SSH'),values)):
        y=354-30*i
        label(chart,26,y,title,14)
        chart.add(Rect(150,y-2,565*value/max(values),13,strokeColor=None,fillColor=HexColor(('#718198','#447ba1','#0e776c')[i])))
        label(chart,730,y,f'{value:.3f} s',14,bold=True)
    label(chart,25,243,'Checkpoint sync phases (milliseconds)',18,bold=True)
    label(chart,25,218,'Each value is the median of four probes. Worker startup includes SSH channel setup.',12)
    phases=[('SSH setup','ssh_ready'),('Worker startup','worker_startup'),('SQLite ledger',None),
            ('Receipt to Mac','return_est'),('Close / exit','exit')]
    for j,(name,field) in enumerate(phases):
        x=26+j*173
        label(chart,x,181,name,13,bold=True)
        for i,(mode,color) in enumerate((('on','#447ba1'),('reuse','#0e776c'))):
            vals=[r['segments_ns'] for r in rows if r['kind']=='diagnostic' and r['mode']==mode]
            ms=median(v[field] if field else sum(v[k] for k in ('db_open','db_update','commit_close')) for v in vals)/1e6
            y=143-i*39
            chart.add(Rect(x,y-2,8,12,fillColor=HexColor(color),strokeColor=None))
            label(chart,x+15,y,f'{ms:.2f} ms',16)
    label(chart,25,41,'Blue: new SSH     Green: reused SSH     |     Receipt arrival includes pipe buffering. Clock bounds are in the report.',12)
    save(chart,'checkpoint-transport')


if __name__=='__main__':
    main()
