#!/usr/bin/env python3
"""A direct diagnostic read must not be subtracted from a segment's duration."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from bench_segment_cloud import segment_costs
def timing(kind,n):return '[timing] '+json.dumps({'kind':kind,'total_ns':n})+'\n'
event='[segment-event] {"state":0}\n'
trace=timing('tool',5000000)+timing('provider',10)+'=== call 2 ===\n'+timing('tool',100)+event+timing('segment',120)
assert segment_costs(trace)=={'segment_tools_ms':.0001,'segment_coord_ms':.00002,'segment_total_ms':.00012}
trace=timing('tool',10000)+timing('tool',100)+event+timing('segment',120)+timing('tool',200)+event+timing('segment',250)
assert segment_costs(trace)['segment_coord_ms']==.00007
try:segment_costs(event+timing('segment',120));raise AssertionError('must reject incomplete timing')
except ValueError:pass
print('segment metrics: 3 span attribution checks passed')
