"""Render measured E98 samples by phase, preserving the original sampling timestamps."""
import json

from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/bonsai-window-memory-20261126.json').read_text())
    chart=Drawing(920,390)
    chart.add(Rect(0,0,920,390,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(chart,23,354,'Bonsai 2 27B on Windows',24,bold=True)
    label(chart,24,328,'One engine process on RTX 3080 Laptop GPU. Each panel starts at the first sample of its phase.',13)
    series=[('working_set_bytes','Process working set','#006b75'),('device_used_bytes','Whole-card VRAM','#bb5910')]
    for i,(_,name,color) in enumerate(series):
        x=25+215*i
        chart.add(Line(x,304,x+23,304,strokeColor=HexColor(color),strokeWidth=3))
        label(chart,x+30,300,name,13)
    for i,(phase,title) in enumerate([('load','Model loading'),('turn1','Edit request'),('turn2','Test request')]):
        rows=[r for r in data['rows'] if r['phase']==phase]
        x,y=48+300*i,91
        width,height=235,153
        first,last=rows[0]['elapsed_ms'],rows[-1]['elapsed_ms']
        duration=max(last-first,1)
        label(chart,x,265,title,17,bold=True)
        for val in range(0,17,4):
            yy=y+val*height/16
            chart.add(Line(x,yy,x+width,yy,strokeColor=HexColor('#d6dde0')))
            label(chart,x-8,yy-4,str(val),10,anchor='end')
        for key,_,color in series:
            points=[]
            previous=first
            for r in rows:
                if r['elapsed_ms']-previous>500:
                    if len(points)>=4:
                        chart.add(PolyLine(points,strokeColor=HexColor(color),strokeWidth=2,fillColor=None))
                    points=[]
                points.extend([x+width*(r['elapsed_ms']-first)/duration,y+height*r[key]/2**30/16])
                previous=r['elapsed_ms']
            if len(points)>=4:
                chart.add(PolyLine(points,strokeColor=HexColor(color),strokeWidth=2,fillColor=None))
        label(chart,x,71,'0 s',11)
        label(chart,x+width,71,f'{duration/1000:.2f} s',11,anchor='end')
    label(chart,23,39,'GiB on the vertical axes. Working set and whole-card VRAM are separate counters.',12)
    label(chart,23,19,'Gaps over 0.5 s are left blank. The longest gap during loading was 5.83 s.',11)
    save(chart,'bonsai-window-memory')


if __name__=='__main__':
    main()
