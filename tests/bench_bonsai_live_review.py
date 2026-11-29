"""Drive real TUI commands against a saved Windows service. Keep live and matched replay as a pair."""
import argparse
import builtins
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from launch_tui import Launcher
from lan_review_session import remote_python
from windows_summary import wire


def main(args):
    out=args.out.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    sources=[ROOT/'tools'/name for name in ('launch_tui.py','lan_review.py','lan_review_sink.py','bonsai_stream.py',
             'lan_review_session.py','window_review.py','resident_checkpoint.py','native_review_process.py','draftctl.c')]
    sources.extend((ROOT/'src/llama.c',Path(__file__).resolve()))
    (out/'timed-sources.json').write_bytes(wire({str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in sources}))
    cfg=json.loads((args.state/'windows.json').read_bytes())
    profiles={n:cfg['profiles'][n] for n in ('win-27b','tool-1.7b')}
    (out/'windows.json').write_bytes(wire(dict(default='win-27b',profiles=profiles)))
    app=Launcher(out)
    def result(session):
        files=list(session.root.glob('*.result.json'))
        unseen=[p for p in files if p.stem.split('.')[0] not in seen]
        if len(unseen)!=1:
            raise RuntimeError('expected exactly one new confirmed TUI result')
        row=json.loads(unseen[0].read_bytes())
        seen.add(row['op'])
        return row
    seen=set()
    def commands():
        for pair in range(args.pairs+1):
            yield '/review tool-1.7b'
            session=app.workers['win-27b'].review_window
            if session is None: raise RuntimeError('no review session')
            live=result(session)
            yield '/review-replay '+live['op']
            replay=result(session)
            assert live['body_sha256']==replay['body_sha256'] and live['input_sha256']==replay['input_sha256']
            assert live['ids']==replay['ids'] and live['versions']==replay['versions']
            assert live['lease_failures']==replay['lease_failures']==0
            with (out/'pairs.jsonl').open('ab') as f:
                f.write(wire(dict(pair=pair,live=live,replay=replay))+b'\n')
            if pair==1:
                example=live
            print('verified pair',pair,flush=True)
        yield '/review-replay '+example['op']+' 256'
        extended=result(session)
        assert extended['ids'][:len(example['ids'])]==example['ids']
        (out/'long.json').write_bytes(wire(extended))
        (out/'binary.sha256').write_text(sha256(session.binary.read_bytes()).hexdigest())
        ident=(session.root/'deployment.txt').read_text()
        code="from pathlib import Path\nimport json\np=Path.home()/'.cxf'/"+repr(ident)+"\n"
        # The source journals contain only the explicitly supplied warehouse prompt's generated body.
        journals=json.loads(remote_python(profiles['win-27b']['ssh_host'],code+
             "print(json.dumps({f.stem:[json.loads(x) for x in f.read_bytes().splitlines()] for f in p.glob('*.jsonl')}))"))
        assert set(journals)==seen
        for op,rows in journals.items():
            mac=[json.loads(x) for x in (session.root/(op+'.jsonl')).read_bytes().splitlines()]
            assert [(e['version'],e['text']) for e in rows]==[(e['version'],e['text']) for e in mac if e['event']=='received']
        (session.root/'windows-views.json').write_bytes(wire(journals))
        (out/'verified.json').write_bytes(wire(dict(views=len(journals),pairs=args.pairs,folder=session.root.name)))
        yield '/quit'
    seq=commands()
    try:
        with patch.object(builtins,'input',lambda _:next(seq)):
            app.run()
    finally:
        for w in app.workers.values():
            w.close()

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--state',type=Path,default=ROOT/'.cxf-launcher')
    ap.add_argument('--pairs',type=int,default=20)
    main(ap.parse_args())
