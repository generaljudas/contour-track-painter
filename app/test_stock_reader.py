"""Exercise the editor pipe protocol with synthetic bytes and the system Node runtime."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import application
import stock_reader as reader


def frame(body, method=0, raw=None):
    return struct.pack('<IIB', len(body), len(body) if raw is None else raw, method) + body


STREAM = reader.SCRIPT.with_name('block_stream.mjs').as_uri()
ECHO = [shutil.which('node') or 'node', '--input-type=module', '-e',
        f'import {{serve}} from "{STREAM}"; serve((input,emit)=>{{'
        'emit(input.subarray(0, 1));emit(input.subarray(1));});']


class StockReaderTests(unittest.TestCase):
    def decoder(self, command=None, timeout=5):
        process = reader.Decoder(command or ECHO, timeout=timeout)
        self.addCleanup(process.close)
        return process

    def test_request_and_reply_limits_apply_to_separate_blocks(self):
        small = frame(b'abc')
        compressed = frame(b'ab', 1, 14)
        with patch.object(reader, 'BATCH', 26):
            batches = list(reader._batches(small + compressed * 3))
        self.assertEqual([(bytes(data), size) for data, size in batches],
                         [(small + compressed, 17), (compressed, 14), (compressed, 14)])
        self.assertEqual(list(reader._batches(b'')), [])
        bad = [small[:-1], small + b'z', frame(b'a', 0, 4), frame(b'ab', 2),
               frame(b'', 1, 10), frame(b'bad', 1, 0), frame(b'a', 1, reader.BLOCK + 1)]
        for payload in bad:
            with self.subTest(length=len(payload)), self.assertRaises(ValueError):
                list(reader._batches(payload))

    def test_reuse_and_concurrent_reply_ownership(self):
        client = self.decoder()
        self.assertEqual(client.read(b'hello', 5), b'hello')
        handle = client._worker
        # Include a message larger than the operating system pipe buffer.
        inputs = [bytes([k]) * ((k + 1) * 17000) for k in range(16)]
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(lambda blob: client.read(blob, len(blob)), inputs)), inputs)
        self.assertIs(client._worker, handle)
        self.assertIsNone(handle.poll())
        client.close()
        self.assertIsNotNone(handle.poll())
        with self.assertRaisesRegex(RuntimeError, 'closed'):
            client.read(b'a', 1)

    def test_wrong_length_on_either_side_ends_frame_and_next_read_recovers(self):
        client = self.decoder()
        for length in (1, 9):
            with self.assertRaisesRegex(RuntimeError, 'Unexpected reply'):
                client.read(b'test', length)
            self.assertIsNone(client._worker)
            self.assertEqual(client.read(b'ok', 2), b'ok')

    def test_eof_malformed_and_truncated_worker_requests(self):
        for data, ok in ((b'', True), (b'x', False), (struct.pack('<III', 0, 1, 1), False),
                         (struct.pack('<III', 1, 2, 2) + b'a', False),
                         (struct.pack('<III', 1, reader.BATCH + 1, 2), False),
                         (struct.pack('<III', 1, 2, reader.BATCH + 1), False)):
            run = subprocess.run(ECHO, input=data, capture_output=True, timeout=10,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.assertEqual(run.returncode == 0, ok)
            self.assertEqual(run.stdout, b'')

    def test_stalled_or_corrupt_peer_cannot_reuse_a_pipe(self):
        for command, error in [
            ('import time; time.sleep(10)', TimeoutError),
            ('import sys,struct; sys.stdin.buffer.read(13); '
             'sys.stdout.buffer.write(struct.pack("<II", 7, 1)+b"x")', RuntimeError),
            ('import sys,struct; sys.stdin.buffer.read(13); '
             'sys.stdout.buffer.write(struct.pack("<II", 1, 1))', RuntimeError),
        ]:
            timeout = .2 if error is TimeoutError else 5
            client = self.decoder([sys.executable, '-B', '-c', command], timeout)
            with self.assertRaises(error):
                client.read(b'x', 1)
            self.assertIsNone(client._worker)
            client.command, client.timeout = ECHO, 5
            self.assertEqual(client.read(b'next', 4), b'next')

    def test_setup_and_explicit_timeouts_keep_isolated_decoder(self):
        with patch.dict(os.environ, {'CONTOUR_SETUP_STOCK_ONLY': '1', 'CONTOUR_BUNDLED_ENGINE': '1'}), \
                patch.object(reader, 'NODE', Path(sys.executable)), \
                patch.object(reader, 'decode_blocks', return_value=b'x') as shared, \
                patch.object(application.subprocess, 'run', return_value=SimpleNamespace(stdout=b'y')) as single:
            self.assertFalse(reader.available())
            self.assertEqual(application.portable_decoder(b'a', 1), b'y')
            os.environ['CONTOUR_SETUP_STOCK_ONLY'] = '0'
            self.assertTrue(reader.available())
            self.assertEqual(application.portable_decoder(b'a', 1, timeout=5), b'y')
            self.assertEqual(single.call_args.kwargs['timeout'], 5)
            self.assertEqual(application.portable_decoder(b'a', 1), b'x')
            shared.assert_called_once_with(frame(b'a', 1))
            os.environ['CONTOUR_BUNDLED_ENGINE'] = '0'
            self.assertFalse(reader.available())

    def test_stage_reader_keeps_prefix_and_container_limits(self):
        import project
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        file = folder / 'fake.ucas'
        file.write_bytes(b'1234abcd')
        blocks = [SimpleNamespace(offset=i, csize=4, usize=4, method=0) for i in (0, 4)]
        archive = SimpleNamespace(ucas=file, offlen=[(2, 5)], methods=['None'], block_size=4,
                                  flags=0, partition_count=1, blocks=blocks)
        stock = project.StageFiles.__new__(project.StageFiles)
        stock.index = {'test': (archive, 0)}
        stock.max_read_bytes = 5
        seen = []
        stock.block_decoder = lambda data: seen.append(bytes(data)) or b'1234abcd'
        self.assertEqual(stock.read('test'), b'34abc')
        self.assertEqual(stock.read_prefix('test', 2), b'34')
        self.assertEqual(seen, [frame(b'1234') + frame(b'abcd'), frame(b'1234')])
        with self.assertRaises(ValueError):
            stock.read_prefix('test', 0)
        archive.flags = 2
        with self.assertRaises(ValueError):
            stock.read('test')
        archive.flags, archive.partition_count = 0, 2
        with self.assertRaises(ValueError):
            stock.read('test')
        archive.partition_count, stock.max_read_bytes = 1, 4
        with self.assertRaises(ValueError):
            stock.read('test')
        self.assertEqual(len(seen), 2)
