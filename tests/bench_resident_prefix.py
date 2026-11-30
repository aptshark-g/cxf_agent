"""E126 receiver. Run with a prepared LAN publisher on the inference node."""
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from kv_handoff import canonical_request, digest, engine, identity, ResidentPrefix

UNIT = 'Warehouse record: each carton contains twelve cups.\n'
SUFFIXES = (
    'How many cups are in two cartons? Answer with a number:',
    'List the object stored in each carton:',
    'Translate the word carton into French:',
    'Double the quantity in one carton. Total:',
    'Write the number of cups in three cartons:',
    'Name the container used to hold the cups:',
    'Subtract one cup from a full carton. Remaining:',
    'Count the cups in four cartons:',
    'Identify the unit used for each item:',
    'Finish this phrase: each carton contains twelve',
    'Add the contents of five cartons. Total cups:',
)
MODES = ('resident', 'retransfer', 'cold')


def run(args):
    tls = json.loads(args.tls.read_text())
    model_hash = digest(args.model)
    text = UNIT * (args.length // 10)
    with tempfile.TemporaryDirectory(prefix='cxf-e126-') as tmp, engine(args, Path(tmp)) as slot:
        prefix = slot.tokens(text)
        if len(prefix) != args.length:
            raise ValueError('wrong actual prefix length')
        key = identity(model_hash, prefix)
        for block in range(-1, 3):
            shift = max(0, block)
            for mode in MODES[shift:] + MODES[:shift]:
                slot.action('erase')
                owner = ResidentPrefix(args, slot, text, prefix, key, tls)
                for index, suffix in enumerate(SUFFIXES[:2] if block == -1 else SUFFIXES):
                    if mode == 'resident':
                        row = owner.complete(suffix)
                    elif mode == 'retransfer':
                        slot.action('erase')
                        row = ResidentPrefix(args, slot, text, prefix, key, tls).complete(suffix)
                    else:
                        slot.action('erase')
                        start = time.perf_counter()
                        full = canonical_request(slot, text, suffix, prefix, args.predict)
                        before = time.perf_counter()
                        result = slot.generate(full, args.predict)
                        row = dict(bytes=0, imports=0, transfers=0, hit=False, cached=result['cached'],
                                   ids=result['ids'], first_ms=(before-start)*1000+result['first_ms'],
                                   task_ms=(time.perf_counter()-start)*1000)
                    print(json.dumps(dict(prefix_tokens=len(prefix), mode=mode, block=block,
                                          session=index, **row)), flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--server', required=True, type=Path)
    ap.add_argument('--model', required=True, type=Path)
    ap.add_argument('--tls', required=True, type=Path)
    ap.add_argument('--host', required=True)
    ap.add_argument('--port', required=True, type=int)
    ap.add_argument('--length', required=True, choices=[80, 320], type=int)
    ap.add_argument('--output', required=True, type=Path)
    ap.add_argument('--engine-log', type=argparse.FileType('w'))
    ap.set_defaults(predict=8, device='gpu')
    args = ap.parse_args()
    with args.output.open('x', encoding='utf8') as out, redirect_stdout(out):
        run(args)
