#!/usr/bin/env python3
"""Render E65 only; preserve every historical figure and its provenance."""
import hashlib,json,subprocess,tempfile
from pathlib import Path
import reportlab
from reportlab.graphics import renderPDF,renderSVG
from reportlab.graphics.shapes import Drawing,Rect,Line,String,Circle
from reportlab.lib.colors import HexColor
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'docs/benchmarks/figures'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def text(d,x,y,s,size=13,color='#334155',anchor='start'):
    d.add(String(x,y,s,fontName='Helvetica',fontSize=size,fillColor=HexColor(color),textAnchor=anchor))
def axis(d,bottom,height,low,high,ticks):
    x=lambda v:260+(v-low)/(high-low)*720
    for v in ticks:
        d.add(Line(x(v),bottom,x(v),bottom+height,strokeColor=HexColor('#e2e8f0')));text(d,x(v),bottom-20,str(v),11,anchor='middle')
    d.add(Line(x(0),bottom,x(0),bottom+height,strokeColor=HexColor('#64748b')))
    return x
def main():
    name='serial-segment-20261102.json';e=json.loads((ROOT/'docs/evidence'/name).read_text())
    d=Drawing(1200,1240);d.add(Rect(0,0,1200,1240,fillColor=HexColor('#ffffff'),strokeColor=None))
    text(d,45,1191,'Bounded serial segments: recovery and measured costs',26,'#0f172a')
    text(d,45,1161,'E65 | Apple arm64 / macOS | explicit --segments | existing file and network restrictions retained',13)
    text(d,45,1114,'A. Same local work: added wall time per segment',19,'#0f172a')
    text(d,45,1087,'153 block records; 15 evaluation pairs per cell x100 operations; fresh ledger reset included',12)
    bottom,height=697,355;x=axis(d,bottom,height,-50,70,[-40,-20,0,20,40,60])
    for i,r in enumerate(e['overhead_summary']):
        y=bottom+height-(i+.5)*height/9;v=r['extra_us'];color='#0e7490'
        text(d,244,y-4,f"{r['case']} /{r['steps']} step(s)",13,anchor='end')
        d.add(Line(x(v['min']),y,x(v['max']),y,strokeColor=HexColor('#94a3b8'),strokeWidth=2))
        d.add(Circle(x(v['median']),y,4,fillColor=HexColor(color),strokeColor=None))
        text(d,1000,y-4,f"{v['median']:+.2f} us",13,color)
    text(d,980,653,'On - direct callback (microseconds); dot=median, line=all observed min/max',12,anchor='end')
    text(d,45,611,'B. Real-cloud full tasks: descriptive paired observations',19,'#0f172a')
    text(d,45,584,'deepseek-v4-flash-0731 | 12 tasks /97 upstream API rounds | strict on6/6, off0/6',13)
    bottom,height=309,240;x=axis(d,bottom,height,-12,0,[-12,-10,-8,-6,-4,-2,0])
    for i,r in enumerate(e['pairs']):
        y=bottom+height-(i+.5)*height/6;v=r['task_ms_delta']/1000;color='#0f766e'
        text(d,244,y-4,f"{r['case']} /rep{r['rep']}",13,anchor='end')
        d.add(Line(x(0),y,x(v),y,strokeColor=HexColor(color),strokeWidth=2));d.add(Circle(x(v),y,4,fillColor=HexColor(color),strokeColor=None))
        text(d,1000,y-4,f"{v:+.3f} s",13,color)
    text(d,980,266,'On - off (seconds); different strategies, API counts and pass outcomes',12,anchor='end')
    text(d,45,215,'Cloud results are finite capability observations, not a causal scheduler-speed or general accuracy claim.',13,'#92400e')
    text(d,45,185,'Five off failures miss final LF; one retries append9 times and never tests. All failures and cost regressions remain.',12)
    text(d,45,155,'Confirmed-prefix replay blocked; dependent suffix notrun; lost delivery queried; unknown effects stop safely.',12)
    text(d,45,125,'138 normal/SAN assertions +13 normal/SAN CLI cases. Ledger4,144B metadata; result bodies not retained.',12)
    text(d,45,95,'Scoped cloud coordination0.023-1.103ms/task includes trace/scheduling; original invalid residuals retained separately.',12)
    text(d,45,65,'No local model, KV change, process-crash durability, arbitrary script-PC recovery or Windows acceptance.',12)
    stem=OUT/'serial-segment';renderSVG.drawToFile(d,str(stem.with_suffix('.svg')))
    with tempfile.TemporaryDirectory(prefix='cxf-segment-chart-') as td:
        pdf=Path(td)/'chart.pdf';renderPDF.drawToFile(d,str(pdf));subprocess.run(['/usr/bin/sips','-s','format','png',str(pdf),'--out',str(stem.with_suffix('.png'))],capture_output=True,check=True)
    provenance={'renderer':'ReportLab '+reportlab.Version,'renderer_source_sha256':sha(Path(__file__)),'evidence_sha256':{name:sha(ROOT/'docs/evidence'/name)},'figures':{p.name:sha(p) for p in [stem.with_suffix('.svg'),stem.with_suffix('.png')]}}
    (OUT/'serial-segment-provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    print('Rendered E65 serial-segment.svg/png with frozen evidence provenance')
if __name__=='__main__':main()
