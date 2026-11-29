#!/usr/bin/env python3
"""Render E66 only; old figures and evidence remain immutable."""
import hashlib,json,subprocess,tempfile
from pathlib import Path
import reportlab
from reportlab.graphics import renderPDF,renderSVG
from reportlab.graphics.shapes import Drawing,Rect,Line,String,Circle
from reportlab.lib.colors import HexColor
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'docs/benchmarks/figures'
COLORS={'legacy':'#64748b','simdjson':'#0369a1','yyjson':'#0f766e'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def text(d,x,y,s,size=12,color='#334155',anchor='start'):
    d.add(String(x,y,s,fontName='Helvetica',fontSize=size,fillColor=HexColor(color),textAnchor=anchor))
def main():
    name='json-backends-20261113.json';e=json.loads((ROOT/'docs/evidence'/name).read_text())
    d=Drawing(1240,1310);d.add(Rect(0,0,1240,1310,fillColor=HexColor('#ffffff'),strokeColor=None))
    text(d,40,1265,'JSON backends: correctness, repeated work and actual costs',25,'#0f172a')
    text(d,40,1237,'E66 | Apple arm64 / O2 | same response -> complete canonical action | no model call / default parser unchanged',12)
    text(d,40,1193,'A. Tight input / reused state: wall microseconds per response',18,'#0f172a')
    text(d,40,1167,'9 evaluation blocks x200 operations; median of block means; full validation differs from permissive legacy',12)
    cases=['text_ascii','one_call','eight_calls','metadata8k','metadata48k'];x=lambda v:245+v/30*760
    for tick in [0,5,10,15,20,25,30]:
        d.add(Line(x(tick),840,x(tick),1130,strokeColor=HexColor('#e2e8f0')));text(d,x(tick),820,str(tick),11,anchor='middle')
    for i,case in enumerate(cases):
        base=1104-i*57;text(d,228,base-4,case,13,anchor='end')
        for j,b in enumerate(COLORS):
            r=next(r for r in e['micro_summary'] if (r['case'],r['layout'],r['lifecycle'],r['backend'])==(case,'tight','steady',b));v=r['wall_us'];y=base+15-j*14
            d.add(Line(x(v['min']),y,x(v['max']),y,strokeColor=HexColor(COLORS[b]),strokeWidth=1.5));d.add(Circle(x(v['median']),y,3,fillColor=HexColor(COLORS[b]),strokeColor=None));text(d,1030,y-4,f"{b}: {v['median']:.3f}",11,COLORS[b])
    text(d,40,773,'B. Correctness and repeated argument decoding',18,'#0f172a')
    text(d,40,740,'Independent strict oracle (50 fixtures)',13)
    for i,(b,label) in enumerate([('legacy','27/50; 22 invalid admitted, one valid rejected'),('simdjson','50/50; normal + full ASan/UBSan'),('yyjson','50/50; normal + full ASan/UBSan')]):
        text(d,60,710-i*27,f'{b}: {label}',13,COLORS[b])
    text(d,650,740,'8 calls: nested argument parses',13)
    for i,b in enumerate(COLORS):
        r=next(r for r in e['diagnostics'] if (r['case'],r['layout'],r['backend_name'])==('eight_calls','tight',b))
        text(d,670,710-i*27,f"{b}: {r['argument_parses']} (+{r['detach_parses']} detach parses)",13,COLORS[b])
    text(d,40,602,'C. Memory trade-off: 48KB UTF-8 metadata / tight input',18,'#0f172a')
    text(d,40,574,'Tracked requested peak includes152B test owner; simdjson internal C++ allocations are not tracked',12)
    for i,b in enumerate(COLORS):
        a=next(r for r in e['diagnostics'] if (r['case'],r['layout'],r['backend_name'])==('metadata48k','tight',b));m=next(r for r in e['memory_summary'] if (r['case'],r['layout'],r['backend'])==('metadata48k','tight',b))
        text(d,60,542-i*28,f"{b}: tracked peak {a['tracked_peak_bytes']:,} B; after-call process heap delta {m['retained_delta_bytes']['median']:,.0f} B",13,COLORS[b])
    text(d,40,444,'DOM frees before heap snapshots; RSS includes harness/fixture/initial validation. These are different metrics.',12)
    text(d,40,398,'D. Actual CLI / real tools: paired candidate - legacy milliseconds',18,'#0f172a')
    text(d,40,372,'Two full runs; 5 evaluation pairs per task/run; identical request bodies. No stable end-to-end parser gain.',12)
    for i,r in enumerate(e['cli_summary']):
        v=r['full_cli_ms_delta'];text(d,60,340-i*24,f"run{r['run']+1} / {r['case']} / {r['backend']}: {v['median']:+.3f} [{v['min']:+.3f}, {v['max']:+.3f}] ms; slower {r['slower']}/5",12,COLORS[r['backend']])
    text(d,40,112,'All1056 main +2112 preliminary blocks, cold regressions and the +149.531ms CLI outlier are retained.',12,'#92400e')
    text(d,40,85,'Original permission/data-policy suites pass; legacy malformed metadata can still trigger an authorized write.',12,'#92400e')
    text(d,40,58,'Recommendation: qualify pure-C yyjson for protocol hardening; simdjson remains an optional large-response path.',12)
    stem=OUT/'json-backends';renderSVG.drawToFile(d,str(stem.with_suffix('.svg')))
    with tempfile.TemporaryDirectory(prefix='cxf-json-chart-') as td:
        pdf=Path(td)/'chart.pdf';renderPDF.drawToFile(d,str(pdf));subprocess.run(['/usr/bin/sips','-s','format','png',str(pdf),'--out',str(stem.with_suffix('.png'))],capture_output=True,check=True)
    provenance=dict(renderer='ReportLab '+reportlab.Version,renderer_source_sha256=sha(Path(__file__)),evidence_sha256={name:sha(ROOT/'docs/evidence'/name)},figures={p.name:sha(p) for p in [stem.with_suffix('.svg'),stem.with_suffix('.png')]})
    (OUT/'json-backends-provenance.json').write_text(json.dumps(provenance,indent=2)+'\n');print('Rendered E66 json-backends.svg/png')
if __name__=='__main__':main()
