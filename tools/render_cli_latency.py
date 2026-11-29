#!/usr/bin/env python3
"""Render E69 numeric controls, including identical-binary tails."""
import hashlib,json,subprocess,tempfile
from pathlib import Path
import reportlab
from reportlab.graphics import renderPDF,renderSVG
from reportlab.graphics.shapes import Drawing,Rect,Line,String,Circle
from reportlab.lib.colors import HexColor
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'docs/benchmarks/figures'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def text(d,x,y,s,size=12,color='#334155',anchor='start'):d.add(String(x,y,s,fontName='Helvetica',fontSize=size,fillColor=HexColor(color),textAnchor=anchor))
def main():
 name='cli-latency-20261113.json';e=json.loads((ROOT/'docs/evidence'/name).read_text());d=Drawing(1260,1120);d.add(Rect(0,0,1260,1120,fillColor=HexColor('#ffffff'),strokeColor=None))
 text(d,40,1078,'Remaining tails: measure provider, process and tool separately',24,'#0f172a');text(d,40,1048,'E69 | strict yyjson unchanged | secure exit events retained | synthetic loopback, no model',13)
 text(d,40,1001,'A. Historical +40.914ms is distributed across stages',18,'#0f172a');x=60;y=958;a=e['original_outlier']
 for label,key,color in [('Provider','provider_ms_delta','#7c3aed'),('Tools','tool_ms_delta','#0e7490'),('Popen','popen_call_ms_delta','#475569'),('Other','outside_provider_tools_popen_ms_delta','#64748b')]:
  v=a[key];width=v/a['full_cli_ms_delta']*1100;d.add(Rect(x,y,width,25,fillColor=HexColor(color),strokeColor=None));text(d,x+width/2,y+8,f'{label} +{v:.3f}',11,'#ffffff','middle');x+=width
 text(d,60,923,'Popen return is not the child main boundary. Missing historical HTTP/loader/scheduling probes stay unknown.',12,'#92400e')
 text(d,40,877,'B. Same-load diagnostics: address lookup vs actual send',18,'#0f172a')
 for i,stage in enumerate(['baseline','candidate']):
  r=next(r for r in e['diagnostic_summary'] if (r['stage'],r['case'],r['fixture'],r['arm'])==(stage,'scan','process','event'))
  text(d,60,843-i*29,f"{stage}: two-request lookup/convert {r['resolver_ms']['median']:.4f}ms; socket connect {r['socket_connect_ms']['median']:.4f}ms; send {r['send_ms']['median']:.4f}ms",13)
 text(d,60,774,'Candidate converts already-allowed numeric IPv4 directly; localhost still resolves and checks every address.',12)
 text(d,60,746,'144 diagnostics +72 preliminary +8 smoke retained. Receive wait includes server/OS handoff; no allocator observer.',12)
 text(d,40,697,'C. Fresh uninstrumented tasks: candidate - previous event',18,'#0f172a')
 values=[r['full_cli_ms_delta'] for r in e['candidate_summary']+e['aa_summary']];lo=min(-5,min(v['min'] for v in values));hi=max(5,max(v['max'] for v in values));scale=lambda v:285+(v-lo)/(hi-lo)*685
 y0=398;height=245
 for frac in range(5):
  v=lo+(hi-lo)*frac/4;xx=scale(v);d.add(Line(xx,y0,xx,y0+height,strokeColor=HexColor('#e2e8f0')));text(d,xx,y0-20,f'{v:.1f}',10,anchor='middle')
 d.add(Line(scale(0),y0,scale(0),y0+height,strokeColor=HexColor('#64748b')))
 for i,r in enumerate(e['candidate_summary']):
  yy=y0+height-(i+.5)*height/4;aa=next(a for a in e['aa_summary'] if (a['run'],a['case'])==(r['run'],r['case']));v=r['full_cli_ms_delta'];q=aa['full_cli_ms_delta']
  text(d,265,yy,f"run{r['run']+1} / {r['case']}",13,anchor='end')
  for offset,z,color in [(8,v,'#0f766e'),(-8,q,'#94a3b8')]:d.add(Line(scale(z['min']),yy+offset,scale(z['max']),yy+offset,strokeColor=HexColor(color),strokeWidth=2));d.add(Circle(scale(z['median']),yy+offset,3,fillColor=HexColor(color),strokeColor=None))
  text(d,990,yy+4,f"new {v['median']:+.3f}ms",12,'#0f766e');text(d,990,yy-13,f"A/A {q['median']:+.3f}ms",12,'#64748b')
 text(d,40,348,'Green: candidate vs old event. Gray: two runs of the exact same old event binary. Dots=median, lines=all min/max.',12)
 text(d,40,318,f"176 tasks pass;36 evaluation comparisons each. Candidate slower {e['candidate_regressions']}/36; A/A slower {e['aa_regressions']}/36.",13)
 text(d,40,288,'A small lookup saving does not explain or eliminate all historical40.914ms tails. All negatives/warmup rows retained.',12,'#92400e')
 text(d,40,245,'D. Safety and measurement limits',18,'#0f172a')
 text(d,60,214,'Normal/full SAN:50 JSON cases,181 assertions and40 actual CLI safety cases each; full default regression passes.',12)
 text(d,60,185,'Candidate rejected for default; frozen opt-in build only. Default HTTP and all security limits remain at E68.',12)
 text(d,60,156,'MONOTONIC lifecycle/HTTP/fixture and RAW tool clocks stay separate. Nested spans/CPU cannot be added as stages.',12)
 text(d,60,127,'Warm executable inode per task; each CLI and sandbox temp is new. No cold-start, real-cloud, Native or Windows claim.',12)
 text(d,60,98,'Source/binary hashes and numeric evidence archived; API addresses, keys, configs and private traces excluded.',12)
 stem=OUT/'cli-latency';renderSVG.drawToFile(d,str(stem.with_suffix('.svg')))
 with tempfile.TemporaryDirectory(prefix='cxf-cli-chart-') as td:
  pdf=Path(td)/'chart.pdf';renderPDF.drawToFile(d,str(pdf));subprocess.run(['/usr/bin/sips','-s','format','png',str(pdf),'--out',str(stem.with_suffix('.png'))],capture_output=True,check=True)
 (OUT/'cli-latency-provenance.json').write_text(json.dumps(dict(renderer='ReportLab '+reportlab.Version,renderer_source_sha256=sha(Path(__file__)),evidence_sha256={name:sha(ROOT/'docs/evidence'/name)},figures={p.name:sha(p) for p in [stem.with_suffix('.svg'),stem.with_suffix('.png')]}),indent=2)+'\n');print('Rendered E69 cli-latency.svg/png')
if __name__=='__main__':main()
