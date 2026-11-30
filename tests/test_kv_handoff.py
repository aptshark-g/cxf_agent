"""Wire failures must never present a partial KV file to the native restore."""
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
import socket
import sys
import ssl
from concurrent.futures import ThreadPoolExecutor
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from kv_handoff import CAPACITY, LIMIT, context, identity, ResidentPrefix, resume, send, send_image, take_image
from test_linux_worker import certificates


class Handoff(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.dest = Path(stack.enter_context(tempfile.TemporaryDirectory())) / 'prefix.bin'
        self.writer, self.reader = socket.socketpair()
        stack.callback(self.writer.close)
        stack.callback(self.reader.close)
        self.key = identity('a' * 64, [1, 256])
        self.body = b'portable state'
        self.header = dict(identity=self.key.copy(), size=len(self.body), sha256=sha256(self.body).hexdigest())

    def deliver(self, body):
        send(self.writer, self.header)
        self.writer.sendall(body)
        self.writer.shutdown(socket.SHUT_WR)
        return take_image(self.reader, self.key, self.dest)

    def test_valid(self):
        self.assertEqual(self.deliver(self.body), len(self.body))
        self.assertEqual(self.dest.read_bytes(), self.body)

    def test_truncated(self):
        with self.assertRaises(EOFError):
            self.deliver(self.body[:-1])
        self.assertFalse(self.dest.exists())

    def test_corrupt(self):
        with self.assertRaises(ValueError):
            self.deliver(b'x' * len(self.body))
        self.assertFalse(self.dest.exists())

    def test_budget(self):
        self.header['size'] = LIMIT + 1
        with self.assertRaises(ValueError):
            self.deliver(b'')
        self.assertFalse(self.dest.exists())

    def test_mismatch(self):
        for field in self.key:
            with self.subTest(field=field), ExitStack() as stack:
                left, right = socket.socketpair()
                stack.callback(left.close)
                stack.callback(right.close)
                send(left, dict(self.header, identity=dict(self.key, **{field: 'other'})))
                with self.assertRaises(ValueError):
                    take_image(right, self.key, self.dest)
                self.assertFalse(self.dest.exists())

    def test_exclusive(self):
        self.dest.write_bytes(b'previous')
        with self.assertRaises(FileExistsError):
            self.deliver(self.body)
        self.assertEqual(self.dest.read_bytes(), b'previous')

    def test_suffix_retokenizes_prefix(self):
        text = self.dest.parent / 'part.txt'
        text.write_text('a')
        args = SimpleNamespace(prefix=text, suffix=text, predict=8)
        slot = Mock()
        slot.tokens.return_value = [999, 256, 3]
        with self.assertRaisesRegex(ValueError, 'unstable prefix'):
            resume(args, slot, self.key, [1, 256], {})
        slot.action.assert_not_called()
        slot.generate.assert_not_called()

    def test_token_identity(self):
        self.assertNotEqual(identity('a'*64, [1, 256]), identity('a'*64, [256, 1]))
        for seq in ([], [1]*CAPACITY):
            with self.assertRaises(ValueError):
                identity('a'*64, seq)


class Residency(unittest.TestCase):
    def setUp(self):
        self.slot = Mock()
        self.slot.tokens.side_effect = lambda text: [1, 2, ord(text[-1])]
        self.slot.generate.side_effect = lambda full, count: dict(ids=[full[-1]], cached=2, first_ms=1)
        self.owner = ResidentPrefix(SimpleNamespace(predict=1), self.slot, 'abc', [1, 2],
                                    identity('a'*64, [1, 2]), {})
        self.fetch = self.enter_fetch()

    def enter_fetch(self):
        f = patch('kv_handoff.fetch_prefix', return_value=dict(bytes=100, receive_ms=1, import_ms=1))
        self.addCleanup(f.stop)
        return f.start()

    def test_independent_suffixes_share_one_import(self):
        a, b = [self.owner.complete(s) for s in ('X', 'Y')]
        self.assertEqual((a['ids'], b['ids']), ([88], [89]))
        self.assertEqual((a['hit'], a['transfers'], a['imports'], a['bytes']), (False, 1, 1, 100))
        self.assertEqual((b['hit'], b['transfers'], b['imports'], b['bytes']), (True, 0, 0, 0))
        self.fetch.assert_called_once()
        self.slot.image.unlink.assert_called_once()
        self.assertEqual([x.args[0] for x in self.slot.tokens.call_args_list], ['abcX', 'abcY'])

    def test_failed_transfer_stops(self):
        self.fetch.side_effect = EOFError()
        with self.assertRaises(EOFError):
            self.owner.complete('X')
        with self.assertRaises(RuntimeError):
            self.owner.complete('Y')
        self.fetch.assert_called_once()
        self.slot.generate.assert_not_called()

    def test_lost_hit_stops_without_reexecution(self):
        self.owner.complete('X')
        self.slot.generate.side_effect = lambda *args: dict(ids=[3], cached=0, first_ms=1)
        with self.assertRaisesRegex(ValueError, 'retain'):
            self.owner.complete('Y')
        with self.assertRaises(RuntimeError):
            self.owner.complete('Z')
        self.fetch.assert_called_once()
        self.assertEqual(self.slot.generate.call_count, 2)


class AuthenticatedHandoff(unittest.TestCase):
    def test_only_pinned_consumer_receives_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            pin = certificates(folder)
            image = folder / 'source'
            image.write_bytes(b'state')
            key = identity('a'*64, [42])
            manifest = dict(identity=key, size=5, sha256=sha256(image.read_bytes()).hexdigest())

            def tls_for(name, server):
                return context({k: str(folder / v) for k, v in
                                [('ca', 'ca.pem'), ('cert', name+'.pem'), ('key', name+'.key')]}, server)

            for name, match in [('controller', True), ('other', False)]:
                with self.subTest(name=name), ThreadPoolExecutor(max_workers=1) as pool:
                    server, client = socket.socketpair()
                    def publish():
                        with server, tls_for('server', True).wrap_socket(server, server_side=True) as stream:
                            send_image(stream, pin, manifest, image)
                    future = pool.submit(publish)
                    with client, tls_for(name, False).wrap_socket(client, server_hostname='worker.example.com') as stream:
                        if match:
                            send(stream, key)
                            dest = folder / 'accepted'
                            self.assertEqual(take_image(stream, key, dest), 5)
                            self.assertEqual(dest.read_bytes(), image.read_bytes())
                            future.result(timeout=5)
                        else:
                            with self.assertRaisesRegex(ValueError, 'unauthorized'):
                                future.result(timeout=5)
                            self.assertEqual(stream.recv(1), b'')


if __name__ == '__main__':
    unittest.main()
