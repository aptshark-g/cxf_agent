#!/usr/bin/env python3
"""E70 startup evidence figure; cold penalties and negative pairs stay visible."""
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
 name='launch-stages-20261113.json';e=json.loads((ROOT/'docs/evidence'/name).read_text());d=Drawing(1260,1330);d.add(Rect(0,0,1260,1330,fillColor=HexColor('#ffffff'),strokeColor=None))
 text(d,40,1287,'Before main: sandbox cost, cold launches and what remains unknown',23,'#0f172a');text(d,40,1256,'E70 | same security semantics | experimental grouping only | no model / kernel trace / cache purge',13)
 text(d,40,1210,'A. Repeatable warm cost: applying the same sandbox policy',18,'#0f172a')
 for i,stage in enumerate(['original','grouped']):
  r=next(r for r in e['diagnostic_summary'] if (r['stage'],r['mode'])==(stage,'staged'));w=r['apply_ms']['median'];c=r['apply_cpu_ms']['median'];y=1172-i*34
  text(d,60,y,stage,13);d.add(Rect(160,y-3,w*55,18,fillColor=HexColor('#0e7490' if i==0 else '#0f766e'),strokeColor=None));text(d,740,y,f'apply {w:.3f}ms / CPU {c:.3f}ms',13)
 text(d,60,1078,'72 original sensitive-name patterns ->6 bounded equivalent groups; no deleted deny/allow, grants or logging changes.',12)
 text(d,60,1048,'This trusted same-profile launcher exposes application time; it does not time inside Apple sandbox-exec itself.',12,'#92400e')
 text(d,40,1003,'B. Cold executable intervention: signature verification is not a complete explanation',18,'#0f172a')
 for i,mode in enumerate(['copy','verified','resigned']):
  a=next(x for x in e['cold_summary'] if (x['mode'],x['repeat'])==(mode,0));b=next(x for x in e['cold_summary'] if (x['mode'],x['repeat'])==(mode,1));text(d,60,970-i*27,f"{mode}: first main {a['launch_to_main_ms']['median']:.3f}ms / repeated {b['launch_to_main_ms']['median']:.3f}ms",13)
 text(d,60,871,'Same-code copies; no cache purge. Verify/re-sign did not remove~300ms cold cost; AMFI/VM/loader/OS remain mixed.',12,'#92400e')
 text(d,40,826,'C. Same-load chain controls',18,'#0f172a')
 for i,mode in enumerate(['plain','exec','inner_direct','inner_shell']):
  r=next(x for x in e['diagnostic_summary'] if (x['stage'],x['mode'])==('original',mode));metric='inner_launch_ms' if mode.startswith('inner') else 'launch_to_main_ms';text(d,60,794-i*25,f"{mode}: {metric} {r[metric]['median']:.3f}ms",13)
 text(d,60,680,'Plain and explicit exec already share the reaped PID. Constructor->main~0.03ms is not total dyld loading.',12)
 text(d,60,652,'DYLD statistics requested/visible but not emitted. Short runnable counters do not yield exact run-queue delay.',12)
 text(d,40,606,'D. Fresh short tasks: grouped - original (milliseconds)',18,'#0f172a')
 summaries=[r for r in e['pair_summary'] if r['case']!='cpp'];values=[x['full_cli_ms_delta'] for x in summaries];lo=min(-15,min(x['min'] for x in values));hi=max(15,max(x['max'] for x in values));scale=lambda v:285+(v-lo)/(hi-lo)*670
 bottom=335;height=215
 for frac in range(5):
  v=lo+(hi-lo)*frac/4;xx=scale(v);d.add(Line(xx,bottom,xx,bottom+height,strokeColor=HexColor('#e2e8f0')));text(d,xx,bottom-20,f'{v:.1f}',10,anchor='middle')
 d.add(Line(scale(0),bottom,scale(0),bottom+height,strokeColor=HexColor('#64748b')))
 for i,r in enumerate(summaries):
  yy=bottom+height-(i+.5)*height/len(summaries);v=r['full_cli_ms_delta'];text(d,265,yy-4,f"run{r['run']+1} / {r['case']}",13,anchor='end');d.add(Line(scale(v['min']),yy,scale(v['max']),yy,strokeColor=HexColor('#94a3b8'),strokeWidth=2));d.add(Circle(scale(v['median']),yy,4,fillColor=HexColor('#0f766e'),strokeColor=None));text(d,980,yy-4,f"{v['median']:+.3f}ms",13)
 text(d,40,279,'E. New fixed-target C++: negative acceptance gate',18,'#0f172a')
 for i,r in enumerate([r for r in e['pair_summary'] if r['case']=='cpp']):
  v=r['full_cli_ms_delta'];text(d,60,249-i*25,f"run{r['run']+1}: {v['median']:+.3f}ms [{v['min']:+.3f}, {v['max']:+.3f}], same compiler/SDK/target and result",13,'#92400e')
 text(d,40,183,f"198 tasks pass;54 evaluation comparisons, {e['regressions']} regressions. Same-binary A/A controls archived.",12)
 text(d,40,155,'Grouping stays experimental; default runtime unchanged. Historical E57 and current C++ negatives retained.',12,'#92400e')
 text(d,40,127,'561 normal/full SAN C checks each;460-path differential;15 OS suites each for normal/SAN grouping and fixed launcher.',12)
 text(d,40,99,'Original45.989ms not reconstructed exactly. No signing/dyld/scheduler-only claim.132 stages,42 cold controls separate.',12)
 stem=OUT/'launch-stages';renderSVG.drawToFile(d,str(stem.with_suffix('.svg')))
 with tempfile.TemporaryDirectory(prefix='cxf-launch-chart-') as td:
  pdf=Path(td)/'chart.pdf';renderPDF.drawToFile(d,str(pdf));subprocess.run(['/usr/bin/sips','-s','format','png',str(pdf),'--out',str(stem.with_suffix('.png'))],capture_output=True,check=True)
 (OUT/'launch-stages-provenance.json').write_text(json.dumps(dict(renderer='ReportLab '+reportlab.Version,renderer_source_sha256=sha(Path(__file__)),evidence_sha256={name:sha(ROOT/'docs/evidence'/name)},figures={p.name:sha(p) for p in [stem.with_suffix('.svg'),stem.with_suffix('.png')]}),indent=2)+'\n');print('Rendered E70 launch-stages.svg/png')
if __name__=='__main__':main()
