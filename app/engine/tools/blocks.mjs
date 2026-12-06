// Only the two memory operations required by the pinned Kraken WebAssembly module
// are imported. The package's JavaScript loader is never evaluated.
import fs from 'node:fs';
import { createHash } from 'node:crypto';
const binary = fs.readFileSync(new URL('../.local/research/ooz.wasm', import.meta.url));
if (createHash('sha256').update(binary).digest('hex') !== 'be3ceea0fc7b4a9ea24715781ea55de9645964a8f2347a1b06c0c859a2eb4bcd')
  throw new Error('Unexpected decoder bytes');
const { instance } = await WebAssembly.instantiate(binary, {a: {
  a: () => 0,
  b: (dst, src, size) => new Uint8Array(instance.exports.c.buffer).copyWithin(dst, src, src + size)
}});
const {c: memory, d: initialize, e: allocate, g: decode} = instance.exports;
initialize();
const limit = 256 * 1024;
const src = allocate(limit + 64), dst = allocate(limit + 64);
if (!src || !dst) throw new Error('Decoder allocation failed');
const input = fs.readFileSync(0);
for (let at = 0; at < input.length;) {
  const packed = input.readUInt32LE(at), raw = input.readUInt32LE(at+4), method = input[at+8];
  at += 9;
  if (packed > limit || raw > limit || !raw || at + packed > input.length) throw new Error('Invalid block');
  if (method === 0 && packed === raw) {
    process.stdout.write(input.subarray(at, at + raw));
  } else if (method === 1) {
    const heap = new Uint8Array(memory.buffer);
    heap.set(input.subarray(at, at+packed), src);
    if (decode(src, packed, dst, raw) !== raw) throw new Error('Kraken block decode failed');
    process.stdout.write(Buffer.from(heap.subarray(dst, dst+raw)));
  } else throw new Error('Unsupported block');
  at += packed;
}
