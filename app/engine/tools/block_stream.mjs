// The parent owns these two pipes. No handles to the game or its files are
// passed to the worker. A malformed or interrupted frame ends this session.
import fs from 'node:fs';

const limit = 8 * 1024 * 1024;

function receive(buffer, allowEOF = false) {
  for (let at = 0; at < buffer.length;) {
    const read = fs.readSync(0, buffer, at, buffer.length - at);
    if (read === 0) {
      if (!at && allowEOF) return false;
      throw new Error('Short block request');
    }
    at += read;
  }
  return true;
}

function send(buffer) {
  for (let at = 0; at < buffer.length;) {
    const count = fs.writeSync(1, buffer, at, buffer.length - at);
    if (!count) throw new Error('Short block reply');
    at += count;
  }
}

export function serve(decodeBlocks) {
  const header = Buffer.alloc(12), reply = Buffer.alloc(8);
  while (receive(header, true)) {
    const id = header.readUInt32LE(0), size = header.readUInt32LE(4), expected = header.readUInt32LE(8);
    if (!id || !size || !expected || size > limit || expected > limit)
      throw new Error('Invalid request size or id');
    const input = Buffer.allocUnsafe(size), output = Buffer.allocUnsafe(expected);
    receive(input);
    let offset = 0;
    decodeBlocks(input, bytes => {
      if (offset + bytes.length > expected) throw new Error('Excess block data');
      bytes.copy(output, offset);
      offset += bytes.length;
    });
    if (offset !== expected) throw new Error('Wrong decoded size');
    reply.writeUInt32LE(id, 0);
    reply.writeUInt32LE(offset, 4);
    send(reply);
    send(output);
  }
}
