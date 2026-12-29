"""Reuse the pinned local decoder for the editor's read-only asset requests."""

import atexit
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import os
from pathlib import Path
import struct
import subprocess
import threading


APP = Path(__file__).resolve().parent
NODE = APP / 'runtime/node/node.exe'
SCRIPT = APP / 'engine/tools/blocks.mjs'
BLOCK = 256 * 1024
BATCH = 8 * 1024 * 1024


def available():
    # Standalone engine tools and controlled Setup reads keep their own process.
    return (os.environ.get('CONTOUR_BUNDLED_ENGINE') == '1'
            and os.environ.get('CONTOUR_SETUP_STOCK_ONLY') != '1'
            and NODE.is_file())


def _batches(data):
    """Keep both request and result sizes bounded. Never split a compressed block."""
    data = memoryview(data)
    start = pos = total = 0
    while pos < len(data):
        if pos + 9 > len(data):
            raise ValueError('Short block header.')
        packed, raw, method = struct.unpack_from('<IIB', data, pos)
        end = pos + 9 + packed
        if (not 0 < packed <= BLOCK or not 0 < raw <= BLOCK or end > len(data)
                or method not in (0, 1) or method == 0 and packed != raw):
            raise ValueError('Invalid stock block.')
        if end - start > BATCH or total + raw > BATCH:
            yield data[start:pos], total
            start, total = pos, 0
        pos, total = end, total + raw
    if total:
        yield data[start:], total


def _exchange(process, number, data, expected):
    process.stdin.write(struct.pack('<III', number, len(data), expected))
    process.stdin.write(data)
    process.stdin.flush()
    header = process.stdout.read(8)
    if header != struct.pack('<II', number, expected):
        raise RuntimeError('Unexpected reply from the packaged decoder. Check the packaged Node and WASM files.')
    reply = process.stdout.read(expected)
    if len(reply) != expected:
        raise RuntimeError('Short reply from the packaged decoder.')
    return reply


class Decoder:
    """One pipe per editor process. A failed exchange always retires its pipe."""

    def __init__(self, command, timeout=30):
        self.command = command
        self.timeout = timeout
        self._lock = threading.Lock()
        self._worker = None
        self._closed = False
        self._number = 0
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='stock-blocks')

    def _stop(self):
        process, self._worker = self._worker, None
        if process is None:
            return
        try:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
        finally:
            for stream in (process.stdin, process.stdout):
                with suppress(OSError):
                    stream.close()

    def close(self):
        with self._lock:
            self._closed = True
            self._stop()
            self._pool.shutdown()

    def read(self, data, expected):
        # Serialise just one bounded transfer. Geometry, disk reads and image
        # conversion can still run in parallel in the callers.
        with self._lock:
            if self._closed:
                raise RuntimeError('Decoder is closed.')
            if self._worker is None or self._worker.poll() is not None:
                self._stop()
                env = {k: v for k, v in os.environ.items() if k.upper() not in ('NODE_OPTIONS', 'NODE_PATH')}
                self._worker = subprocess.Popen(
                    self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self._number = (self._number % 0xffffffff) + 1
            try:
                future = self._pool.submit(_exchange, self._worker, self._number, data, expected)
                return future.result(timeout=self.timeout)
            except TimeoutError as exc:
                self._stop()
                raise TimeoutError('Timed out waiting for the packaged decoder.') from exc
            except BaseException:
                self._stop()
                raise


_decoder = Decoder((str(NODE), str(SCRIPT), '--serve'))
atexit.register(_decoder.close)


def decode_blocks(data):
    return b''.join(_decoder.read(batch, size) for batch, size in _batches(data))
