"""Render E100 using only archived NInfer measurements."""
import json
from statistics import mean
from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import HexColor
from render_benchmark_figures import ROOT, label, save


def main():
    data=json.loads((ROOT/'docs/evidence/bonsai-host-states-20261126.json').read_text())
    chart=Drawing(920,365)
    chart.add(Rect(0,0,920,365,strokeColor=None,fillColor=HexColor('#ffffff')))
    label(chart,24,329,'Bonsai 27B host checkpoint slots',23,bold=True)
    label(chart,25,305,'Windows / RTX 3080 Laptop / 0 MiB host KV / same two tool turns',13)
    label(chart,25,260,'Engine memory in GiB',16,bold=True)
    colors=['#00757c','#ac5923']
    for i,name in enumerate(('Peak working set','Shared GPU after test')):
        x=25+166*i
        chart.add(Rect(x,230,12,10,fillColor=HexColor(colors[i]),strokeColor=None))
        label(chart,x+17,230,name,12)
    for n in range(4):
        x=110+105*n
        chart.add(Line(x,58,x,212,strokeColor=HexColor('#dce3e7')))
        label(chart,x,46,str(n),10,anchor='middle')
    for i,slots in enumerate((8,4,0)):
        y=192-51*i
        label(chart,25,y-4,f'{slots} slots',13)
        rows=[r for r in data['rows'] if r['slots']==slots]
        for j,k in enumerate(('peak_ws_bytes','shared_bytes')):
            v=mean(r[k] for r in rows)/2**30
            chart.add(Rect(110,y-j*16,v*105,10,fillColor=HexColor(colors[j]),strokeColor=None))
            label(chart,115+v*105,y-j*16,f'{v:.3f}',11)
    audit=data['weight_inspection']
    label(chart,482,260,'Zero-slot working set after the test',16,bold=True)
    for i,(kind,name) in enumerate((('image','Executable images and libraries'),('private','Private allocations'),('mapped','Mapped allocations'),('other','Other'))):
        value=audit['resident_by_type_bytes'].get(kind,0)/2**20
        label(chart,482,224-i*32,name,13)
        label(chart,885,224-i*32,f'{value:,.1f} MiB',13,anchor='end')
    scanned=sum(audit['scanned_by_type_bytes'].values())/2**20
    label(chart,482,77,f'{scanned:,.1f} MiB checked against known tensor literals.',12)
    label(chart,25,17,'Left values average two independent starts per setting. The right panel comes from a separate run after both receipts.',11)
    save(chart,'bonsai-host-states')


if __name__=='__main__':
    main()
