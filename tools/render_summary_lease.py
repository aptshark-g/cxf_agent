"""Render the paired E104 Mac-to-Windows whole-task timings from public evidence."""
import json
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/summary-lease-20261128.json').read_bytes())
    chart=Drawing(810,310)
    chart.add(Rect(0,0,810,310,fillColor=HexColor('#ffffff'),strokeColor=None))
    label(chart,28,274,'Whole task latency with a Windows standby',21,bold=True)
    label(chart,28,250,'Mac to Windows LAN  |  20 matched tasks per setting  |  warm-up excluded',13)
    timing=[r for r in data['rows'] if r['phase']=='evaluation']
    ceiling=1+int(max(r['task_ms'] for r in timing)/1000)
    def position(seconds):
        return 146+610*seconds/ceiling
    for second in range(ceiling+1):
        x=position(second)
        chart.add(Line(x,76,x,216,strokeColor=HexColor('#e0e5e9')))
        label(chart,x,54,str(second),11,anchor='middle')
    for y,mode,color in [(176,'off','#50677a'),(110,'on','#17756b')]:
        values=sorted(r['task_ms']/1000 for r in timing if r['mode']==mode)
        label(chart,27,y,'Standby '+mode,15,bold=True)
        for i,value in enumerate(values):
            chart.add(Circle(position(value),y+((i%3)-1)*6,3,fillColor=HexColor(color),strokeColor=None))
        x=position(values[18])
        chart.add(Line(x,y-13,x,y+13,strokeColor=HexColor(color),strokeWidth=2))
        label(chart,x,y+20,f'p95 {values[18]:.3f} s',12,anchor='middle')
    label(chart,146,22,'Elapsed seconds from prompt submission to the confirmed final receipt',12)
    save(chart,'summary-lease')


if __name__=='__main__':
    main()
