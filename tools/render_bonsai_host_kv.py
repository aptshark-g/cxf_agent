"""Plot independent host-KV runs and the separately sampled loading trace for E99."""
import json
import math
from statistics import mean

from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect, Circle
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save

TEAL='#00757c'
ORANGE='#a54d17'
GRID='#dce3e7'


def main():
    d=json.loads((ROOT/'docs/evidence/bonsai-host-kv-20261126.json').read_text())
    chart=Drawing(940,410)
    chart.add(Rect(0,0,940,410,strokeColor=None,fillColor=HexColor('#ffffff')))
    label(chart,25,374,'What changes with the Bonsai host KV budget?',23,bold=True)
    label(chart,25,350,'Windows  /  RTX 3080 Laptop  /  two independent launches per budget  /  same two tool turns',13)
    label(chart,26,307,'NInfer process memory (GiB)',16,bold=True)
    label(chart,483,307,'Whole-card VRAM during load (GiB)',16,bold=True)
    for x,text,color in ((27,'Peak working set',TEAL),(218,'WDDM shared after test',ORANGE),(483,'NVML',TEAL),(601,'WDDM dedicated',ORANGE)):
        chart.add(Line(x,282,x+17,282,strokeColor=HexColor(color),strokeWidth=2))
        label(chart,x+23,278,text,12)
    y,h=95,158
    arm=next(r for r in d['rows'] if r['host_kv_mib']==1024)
    gpu_top=max(2,2*math.ceil(max(arm['nvml_peak_bytes'],arm['wddm_peak_bytes'])/2**31))
    for x,width,maximum,ticks in [(55,341,4,range(5)),(512,381,gpu_top,range(0,gpu_top+1,2))]:
        for t in ticks:
            yy=y+h*t/maximum
            chart.add(Line(x,yy,x+width,yy,strokeColor=HexColor(GRID)))
            label(chart,x-7,yy-4,str(t),11,anchor='end')
    for key,color in (('peak_ws_bytes',TEAL),('after_shared_bytes',ORANGE)):
        points=[]
        for i,budget in enumerate((0,512,1024)):
            vals=[r[key]/2**30 for r in d['rows'] if r['host_kv_mib']==budget]
            x=75+150*i;yy=y+h*mean(vals)/4
            points.extend((x,yy))
            chart.add(Circle(x,yy,3.3,fillColor=HexColor(color),strokeColor=None))
            label(chart,x,yy+8,f'{mean(vals):.2f}',11,anchor='middle')
        chart.add(PolyLine(points,strokeColor=HexColor(color),strokeWidth=2,fillColor=None))
    for i,budget in enumerate((0,512,1024)):
        label(chart,75+i*150,72,f'{budget} MiB',12,anchor='middle')
    duration=arm['load_us']
    to_x=lambda us:512+381*us/duration
    a,b=(min(ms*1000,duration) for ms in d['e98_load_gap_ms'])
    chart.add(Rect(to_x(a),y,to_x(b)-to_x(a),h,strokeColor=None,fillColor=HexColor('#e7edf3')))
    for source,color in (('nvml',TEAL),('wddm',ORANGE)):
        pts=[]
        last=None
        for start,end,value in d['observations'][str(arm['run'])]['gpu'][source]:
            if 0<=end<=duration:
                if last is not None and end-last>500000:
                    if len(pts)>=4:
                        chart.add(PolyLine(pts,strokeColor=HexColor(color),strokeWidth=1.5,fillColor=None))
                    pts=[]
                pts.extend((to_x(end),y+h*(value/2**30)/gpu_top))
                last=start
        if len(pts)>=4:
            chart.add(PolyLine(pts,strokeColor=HexColor(color),strokeWidth=1.5,fillColor=None))
    for sec in (0,20,40,60):
        if sec*1000000<duration:
            label(chart,to_x(sec*1000000),72,f'{sec} s',11,anchor='middle')
    label(chart,25,39,'Each point averages two launches. The working set and shared GPU usage can include the same pages.',12)
    label(chart,25,19,'The trace shows the first 1024 MiB load. Shading marks the interval missing in E98. NVML and WDDM use different accounting.',11)
    save(chart,'bonsai-host-kv')


if __name__=='__main__':
    main()
