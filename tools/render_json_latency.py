#!/usr/bin/env python3
"""Render E68 only: original attribution, mechanism controls and fresh negatives."""
import hashlib,json,subprocess,tempfile
from pathlib import Path
import reportlab
from reportlab.graphics import renderPDF,renderSVG
from reportlab.graphics.shapes import Drawing,Rect,Line,String,Circle
from reportlab.lib.colors import HexColor
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'docs/benchmarks/figures'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def text(d,x,y,s,size=12,color='#334155',anchor='start'):
    d.add(String(x,y,s,fontName='Helvetica',fontSize=size,fillColor=HexColor(color),textAnchor=anchor))
def main():
    name='json-latency-20261113.json';e=json.loads((ROOT/'docs/evidence'/name).read_text());d=Drawing(1260,1340);d.add(Rect(0,0,1260,1340,fillColor=HexColor('#ffffff'),strokeColor=None))
    text(d,40,1297,'Where did the101ms go? Separate causes, retain the tails',25,'#0f172a')
    text(d,40,1268,'E68 | Apple arm64 | strict yyjson retained | secure EOF event reuse | no model / KV change',13)
    text(d,40,1224,'A. Historical E67 pair:70.243 ->171.438ms total',18,'#0f172a')
    a=e['original_outlier'];x=60;y=1168
    for label,value,color in [('Tools',a['tool_ms_delta'],'#0e7490'),('Provider',a['provider_ms_delta'],'#7c3aed'),('Other residual',a['outside_provider_and_tools_ms_delta'],'#64748b')]:
        width=value/101.195292*1080;d.add(Rect(x,y,width,26,fillColor=HexColor(color),strokeColor=None));text(d,x+width/2,y+8,f'{label}: +{value:.3f}ms',11,'#ffffff',anchor='middle');x+=width
    text(d,60,1137,'test.run accounts for +77.727ms; file tools -1.094ms. No historical allocator/child-main/EOF probes.',12)
    text(d,60,1110,'Missing historical boundaries stay unknown; new controls identify mechanisms, not that exact OS event.',12,'#92400e')
    text(d,40,1064,'B. Same secure heap path: avoidable EOF-to-reap polling',18,'#0f172a')
    for i,arm in enumerate(['heap_poll','heap_event']):
        r=next(r for r in e['diagnostic_summary'] if (r['stage'],r['case'],r['arm'])==('reused_payload','tiny',arm));v=r['eof_wait_ms'];text(d,60,1033-i*27,f"{arm}: median {v['median']:.3f}ms [{v['min']:.3f}, {v['max']:.3f}], n={v['n']}",14,'#0e7490' if i==0 else '#0f766e')
    text(d,60,974,'Only reuse existing exit events/bounded1ms race retry; waitpid still proves actual exit. Permissions unchanged.',12)
    text(d,40,930,'C. A separate cold-executable confound (new diagnostic payload)',18,'#0f172a')
    for i,r in enumerate(e['cold_summary']):
        v=r['launch_to_main_ms'];label='first arm' if r['first_in_block'] else 'later arms';text(d,60,898-i*25,f"{r['stage']} /{label}: launch-to-main {v['median']:.3f}ms; body {r['body_ms']['median']*1000:.2f}us",13)
    text(d,60,787,'Original cold copies retained. Loader/signature/cache/IPC/scheduler within this gap are not distinguished.',12,'#92400e')
    text(d,40,745,'D. Allocation observation is not allocation cost',18,'#0f172a')
    for i,case in enumerate(['one_call','eight_calls','metadata48k']):
        def median(arm):return next(r['wall_us']['median'] for r in e['micro_summary'] if (r['stage'],r['case'],r['arm'])==('allocator_quiet',case,arm))
        text(d,60,713-i*27,f"{case}: same-frame quiet heap {median('heap_quiet'):.3f}us /pool {median('pool_quiet'):.3f}us",13)
    text(d,60,624,'Per-allocation counters/clocks inflate first controls. Keep all528 replay rows;1MiB pool is not default.',12)
    text(d,40,580,'E. New uninstrumented tasks, warmed executable inode/path',18,'#0f172a')
    bottom,height=283,242;low,high=-50,50;scale=lambda v:270+(v-low)/(high-low)*700
    for v in [-40,-20,0,20,40]:d.add(Line(scale(v),bottom,scale(v),bottom+height,strokeColor=HexColor('#e2e8f0')));text(d,scale(v),bottom-20,str(v),11,anchor='middle')
    d.add(Line(scale(0),bottom,scale(0),bottom+height,strokeColor=HexColor('#64748b')))
    for i,r in enumerate(e['fresh_summary']):
        y=bottom+height-(i+.5)*height/4;v=r['full_cli_ms_delta'];text(d,250,y-4,f"run{r['run']+1} /{r['case']}",13,anchor='end');d.add(Line(scale(v['min']),y,scale(v['max']),y,strokeColor=HexColor('#94a3b8'),strokeWidth=2));d.add(Circle(scale(v['median']),y,4,fillColor=HexColor('#0f766e'),strokeColor=None));text(d,992,y-4,f"{v['median']:+.3f}ms; slower {r['slower']}/9",13)
    text(d,40,224,'Event - poll milliseconds; dot=paired median, line=all evaluation min/max.88 tasks pass,36 evaluation pairs.',12)
    text(d,40,195,'27 pairs faster /9 regressions; worst +40.914ms retained. A~10ms wait fix does not eliminate all startup/tool tails.',12,'#92400e')
    text(d,40,165,'Each run/task has2 warmup +9 evaluation pairs; identical requests/results, new CLI and private sandbox per task.',12)
    text(d,40,135,'50-case normal/SAN JSON,181 assertions,40 CLI security cases/build and default EOF/timeout/once tests pass.',12)
    text(d,40,105,'Both libraries can handle multiple fields; yyjson DOM and simdjson On-Demand have different traversal/ownership costs.',12)
    text(d,40,75,'Optional simdjson retained; default JSON allocator unchanged. No Native inference, Windows or cold-start speed claim.',12)
    stem=OUT/'json-latency';renderSVG.drawToFile(d,str(stem.with_suffix('.svg')))
    with tempfile.TemporaryDirectory(prefix='cxf-latency-chart-') as td:
        pdf=Path(td)/'chart.pdf';renderPDF.drawToFile(d,str(pdf));subprocess.run(['/usr/bin/sips','-s','format','png',str(pdf),'--out',str(stem.with_suffix('.png'))],capture_output=True,check=True)
    (OUT/'json-latency-provenance.json').write_text(json.dumps(dict(renderer='ReportLab '+reportlab.Version,renderer_source_sha256=sha(Path(__file__)),evidence_sha256={name:sha(ROOT/'docs/evidence'/name)},figures={p.name:sha(p) for p in [stem.with_suffix('.svg'),stem.with_suffix('.png')]}),indent=2)+'\n');print('Rendered E68 json-latency.svg/png')
if __name__=='__main__':main()
