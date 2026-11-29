"""Mac/POSIX loopback acceptance with real HTTPS and independent cxf processes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import platform
import select
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from test_linux_worker import certificates

ROOT = Path(__file__).resolve().parents[1]
CLI = str(ROOT / 'cxf.sh')
SOURCES = ['tools/operation_receipt.py', 'tools/file_ownership.py', 'tools/inference_gateway.py',
           'tools/linux_worker.py', 'cxf.sh', 'tests/test_operation_receipt.py']
# Test-only injection. Both exits happen inside the worker; there is no fault switch in the CLI.
HARNESS = """
import json, os, sys
sys.path.insert(0, sys.argv.pop(1))
import operation_receipt as rpc
mode = os.environ['TEST_FAULT']
original = rpc.Worker.__call__
def observe(self, body):
    req = json.loads(body)
    with open(os.environ['TEST_WIRE'], 'a') as log:
        print(req['action'], req.get('op_id', '-'), file=log)
    result = original(self, body)
    if mode == 'drop' and req['action'] == 'create':
        os._exit(71)
    return result
rpc.Worker.__call__ = observe
if mode == 'gap':
    rpc.Owner.record = lambda *a, **kw: os._exit(72)
sys.exit(rpc.main())
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ReceiptTest(unittest.TestCase):
    results = {}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.output = self.base / 'deliverables'
        for name in ('deliverables', 'worker', 'controller', 'second', 'owner'):
            (self.base / name).mkdir(mode=0o700)
        self.pin = certificates(self.base)
        self.env = dict(os.environ, CXF_LAUNCH_STATE=str(self.base / 'owner'),
                        TEST_WIRE=str(self.base / 'wire'), PYTHONDONTWRITEBYTECODE='1')

    def credentials(self, name):
        return ['--cert', str(self.base / (name + '.pem')), '--key', str(self.base / (name + '.key')),
                '--ca', str(self.base / 'ca.pem')]

    @contextmanager
    def worker(self, fault=None, extra_allowed=()):
        launch = [CLI, 'receipt'] if fault is None else [sys.executable, '-B', '-c', HARNESS, str(ROOT / 'tools')]
        args = launch + ['serve', '--node', 'worker-a', '--root', str(self.output),
                         '--state', str(self.base / 'worker'), '--allow-client-sha256', self.pin, '--port', '0']
        for name in ('result.txt', 'second.txt', *extra_allowed):
            args.extend(['--allow-file', name])
        with subprocess.Popen(args + self.credentials('server'), env=dict(self.env, TEST_FAULT=fault or ''),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
            try:
                self.assertTrue(select.select([proc.stdout], [], [], 8)[0])
                ready = proc.stdout.readline().split()
                if ready[:2] != ['worker', 'ready']:
                    self.fail(proc.communicate(timeout=2)[1])
                self.port = ready[2]
                yield proc
            finally:
                if proc.poll() is None:
                    proc.terminate()
                proc.wait(timeout=5)

    def client(self, *args, status=0, body='', cert='controller'):
        res = subprocess.run([CLI, 'receipt', *args, '--port', self.port,
                              '--server-name', 'worker.example.com', *self.credentials(cert)],
                             env=self.env, capture_output=True, input=body, text=True, timeout=12)
        self.assertIn(res.returncode, status if isinstance(status, tuple) else (status,), res)
        return json.loads(res.stdout) if res.stdout else res.stderr

    def write(self, op='op-1', task='task-123', path='result.txt', body='交付内容\n',
              state='controller', status=0):
        return self.client('write', '--op', op, '--task', task, '--path', path,
                           '--state', str(self.base / state), body=body, status=status)

    def trace(self, op='op-1', status=0):
        return self.client('trace', '--op', op, status=status)

    def path_receipts(self, path='result.txt', after=0):
        return self.client('trace', '--path', path, '--after', str(after))

    def inspect_receipt(self, receipt, content='交付内容\n'):
        dest = self.output / 'result.txt'
        data = dest.read_bytes()
        self.assertEqual(content.encode(), data)
        self.assertEqual((receipt['task_id'], receipt['node'], receipt['op_id'], receipt['path']),
                         ('task-123', 'worker-a', 'op-1', 'result.txt'))
        self.assertEqual((receipt['controller_sha256'], receipt['decision'], receipt['policy_version']),
                         (self.pin, 'allow', 'deliverable.create/v1'))
        self.assertRegex(receipt['policy_sha256'], '^[a-f0-9]{64}$')
        self.assertEqual(receipt['status'], 'confirmed')
        st = dest.stat()
        self.assertEqual(receipt['change'], {'kind': 'created', 'before': None, 'after': {
            'bytes': len(data), 'sha256': sha(data), 'dev': st.st_dev, 'ino': st.st_ino}})
        return st.st_ino, st.st_mtime_ns

    def test_confirmed(self):
        with self.worker():
            receipt = self.write()
            identity = self.inspect_receipt(receipt)
            self.assertEqual(receipt, self.trace())
            self.assertEqual([receipt], self.path_receipts()['receipts'])
            self.assertEqual(receipt, self.write())
            hooks = list((self.base/'owner'/'.cxf-ownership').glob('*.lease'))
            self.assertEqual(len(hooks), 1)
            self.assertIn(b'\nkeep ', hooks[0].read_bytes())
        with self.worker(extra_allowed=('third.txt',)):
            self.assertEqual(receipt, self.trace())
            self.assertEqual(identity, self.inspect_receipt(receipt))
            later = self.write('op-2', path='third.txt')
            self.assertNotEqual(later['policy_sha256'], receipt['policy_sha256'])
            self.assertEqual(self.path_receipts()['receipts'], [receipt])
            with sqlite3.connect(self.base/'worker'/'operations.sqlite3') as db:
                for key, policy in db.execute('SELECT sha256,snapshot FROM policies'):
                    self.assertEqual(sha(policy), key)
                    self.assertIn('result.txt', json.loads(policy)['allow_files'])
                self.assertEqual(db.execute('SELECT count(*) FROM policies').fetchone()[0], 2)
        self.results['restarted_controller_and_worker'] = {
            'task': receipt['task_id'], 'node': receipt['node'], 'policy_version': receipt['policy_version'],
            'id_and_path_match': True, 'file_identity_checked': True, 'retention': 'keep',
            'bytes': receipt['change']['after']['bytes'], 'sha256': receipt['change']['after']['sha256']}

    def test_lost_response(self):
        with self.worker('drop') as proc:
            self.assertEqual(self.write(status=2)['status'], 'unknown')
            self.assertEqual(proc.wait(timeout=5), 71)
        dest = self.output/'result.txt'
        before = dest.stat()
        with self.worker('observe'):
            receipt = self.trace()
            self.assertEqual([receipt], self.path_receipts()['receipts'])
            self.assertEqual((before.st_ino, before.st_mtime_ns), self.inspect_receipt(receipt))
            self.assertEqual(self.write(), receipt)
            # Even if a user moves their delivery, neither replay path may recreate it.
            dest.rename(self.output/'moved.txt')
            self.assertEqual(self.write(), receipt)
            wire = (self.base/'wire').read_text().splitlines()
            self.assertEqual(wire, ['create op-1', 'id op-1', 'path -', 'id op-1', 'id op-1'])
            self.assertEqual(self.write(state='second'), receipt)  # bypass controller dedup, hit worker ledger
            self.assertFalse(dest.exists())
        self.results['committed_reply_lost'] = {'first_controller_status': 'unknown', 'recovered': 'confirmed',
            'create_frames_from_original_controller': wire.count('create op-1'), 'subsequent_queries': len(wire)-1,
            'recreated_after_move': False, 'worker_also_deduplicated': True}

    def test_uncommitted(self):
        with self.worker('gap') as proc:
            self.assertEqual(self.write(status=2)['status'], 'unknown')
            self.assertEqual(proc.wait(timeout=5), 72)
        dest = self.output/'result.txt'
        self.assertEqual(dest.read_text(), '交付内容\n')
        dest.rename(self.output/'moved.txt')
        with self.worker():
            receipt = self.trace(status=2)
            self.assertIsNone(receipt['change'])
            self.assertEqual(self.path_receipts()['receipts'], [receipt])
            self.assertEqual(self.write(status=2), receipt)
            self.assertEqual(self.write(state='second', status=2), receipt)
            self.assertFalse(dest.exists())
        self.results['published_before_final_commit'] = {'worker_receipt': receipt['status'],
            'file_was_published': True, 'recreated_after_move': False}

    def test_policy_and_races(self):
        with self.worker():
            with ThreadPoolExecutor(max_workers=4) as pool:
                replies = list(pool.map(lambda _: self.write(status=(0, 2)), range(4)))
            receipt = self.trace()
            self.assertTrue(all(r == receipt or r.get('status') in ('unknown', 'not_found') for r in replies))
            self.inspect_receipt(receipt)
            self.assertEqual([receipt], self.path_receipts()['receipts'])
            for state in ('controller', 'second'):
                self.write(task='other-task', state=state, status=1)
            self.write(op='out-of-scope', path='private.txt', status=1)
            self.write(op='traversal', path='../outside.txt', status=1)
            self.assertFalse((self.output/'private.txt').exists())
            self.assertFalse((self.base/'outside.txt').exists())
            self.assertEqual(self.trace('out-of-scope', status=2)['status'], 'not_found')
            refused = self.write('other-op', status=1)
            self.assertEqual(refused['reason'], 'destination_exists')
            self.assertEqual(self.path_receipts()['receipts'], [receipt, refused])
            (self.output/'second.txt').symlink_to(self.output/'result.txt')
            self.assertEqual(self.write('link-op', path='second.txt', status=1)['status'], 'refused')
            self.inspect_receipt(receipt)
            self.assertEqual(self.client('trace', '--op', 'op-1', cert='other', status=2)['status'], 'unknown')
            self.assertEqual(self.trace(), receipt)
        self.results['scope_and_id_conflicts'] = {'existing_file_preserved': True, 'unauthorized_peer_denied': True,
            'symlink_preserved': True, 'same_id_different_task_refused': True, 'concurrent_single_receipt': True}

    def test_path_pages(self):
        with self.worker():
            confirmed = self.write()
            for i in range(32):
                self.write(f'collision-{i}', status=1)
            first = self.path_receipts()
            tail = self.path_receipts(after=first['next_after'])
            self.assertEqual(first['receipts'][0], confirmed)
            self.assertEqual(len(first['receipts']), 32)
            self.assertEqual([r['op_id'] for r in tail['receipts']], ['collision-31'])
            self.assertIsNone(tail['next_after'])
        self.results['path_history_pages'] = {'receipts': 33, 'page_sizes': [32, 1]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReceiptTest)
    passed = unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
    if passed and args.evidence:
        with args.evidence.open('x') as out:
            json.dump({'schema_version': 1, 'kind': 'functional', 'contract': 'D-DIST',
                       'date': date.today().isoformat(), 'platform': platform.system() + ' ' + platform.machine(),
                       'transport': 'loopback TCP + mTLS',
                       'cases': ReceiptTest.results,
                       'source_sha256': {f: sha((ROOT/f).read_bytes()) for f in SOURCES}},
                      out, ensure_ascii=False, indent=2)
            out.write('\n')
    sys.exit(0 if passed else 1)
