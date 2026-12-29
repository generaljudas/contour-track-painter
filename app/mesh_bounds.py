"""Validate the local static mesh's saved box and sphere for a generated HISM."""

import struct
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

# All values are centimetres. Allow 10 micrometres for the float vertex stream.
# The exported hull still includes the raw vertices with no tolerance.
_EPSILON = .001


@dataclass(frozen=True)
class Envelope:
    corners: np.ndarray
    payload: bytes | None
    source: str


SOCKET_CLASS = 7800580028108262897


def socket_refs(package):
    """Mesh-owned socket references in a package with a single static mesh."""
    return {i + 1 for i, entry in enumerate(package.exports)
            if entry.class_index == SOCKET_CLASS and entry.name.startswith('StaticMeshSocket_')
            and 0 <= entry.outer < len(package.exports)
            and package.exports[entry.outer].class_index == 4646833120287279055}


def _saved(data, position, sockets, fields, materials):
    """Check the section table, socket list and box layout against the local package."""
    if position > len(data) or position < 236:
        return None
    # A mesh may have streamed sections or incidental tags before the position
    # stream. Only a table whose declared length reaches the stream can qualify.
    tables = []
    for n in range(1, 129):
        table = position - 96 - 40 * n
        if table < 100:
            break
        if data[table:table+2] == b'\x05\x08' and struct.unpack_from('<I', data, table + 2)[0] == n:
            tables.append(table)
    if len(tables) != 1:
        return None
    table, = tables
    end = table - 4 * len(sockets)
    if end < 100:
        return None
    count, = struct.unpack_from('<I', data, end - 8)
    lods, = struct.unpack_from('<I', data, table - 4)
    if count != len(sockets) or not 1 <= lods <= 32:
        return None
    if sockets and set(struct.unpack_from(f'<{count}I', data, end - 4)) != sockets:
        return None
    if data[end - 38:end - 24] != b'\x05\x00' + struct.pack('<3I', 1, 1, 0):
        return None
    if fields not in ((26,), (26, 28), (26, 31, 32), (26, 28, 31, 32)):
        return None
    # Four zero bytes precede the cooked block. Some meshes store a separate
    # flag and material list after the box. Require every reference to resolve.
    stop = end - 42
    if data[stop:end - 38] != bytes(4):
        return None
    starts = []
    if 31 in fields:
        for n in range(1, 65):
            at = stop - 5 - 4*n
            if at < 58:
                break
            if data[at:at+5] == b'\x01' + struct.pack('<I', n):
                refs = struct.unpack_from(f'<{n}i', data, at + 5)
                if all(ref in materials for ref in refs):
                    starts.append(at)
    else:
        starts.append(stop)
    if len(starts) != 1:
        return None
    stop, = starts
    if 28 in fields:
        if stop < 62 or data[stop-4:stop] != struct.pack('<I', 1):
            return None
        stop -= 4
    # The nested unversioned header has exactly origin, extent and radius.
    if data[stop-58:stop-56] == b'\x00\x07':
        return data[stop-56:stop]
    return None


def inspect(data, position, vertices, sockets=frozenset(), fields=(26,), materials=frozenset()):
    """Keep the measured LOD envelope on any unsupported or inconsistent layout."""
    low, high = vertices.min(axis=0), vertices.max(axis=0)

    def result(source, payload=None):
        corners = np.array([[x, y, z] for x in (low[0], high[0])
                            for y in (low[1], high[1]) for z in (low[2], high[2])])
        return Envelope(corners, payload, source)

    payload = _saved(data, position, sockets, fields, materials)
    if payload is None:
        return result('template-layout')
    values = np.frombuffer(payload, '<f8')
    centre, extent, radius = values[:3], values[3:6], values[6]
    if (not np.isfinite(values).all() or np.max(np.abs(values)) > np.finfo(np.float32).max
            or np.min(extent) < 0 or radius <= 0 or radius + _EPSILON < np.max(extent)
            or radius > np.linalg.norm(extent) + _EPSILON):
        return result('template-shape')
    box_min, box_max = centre - extent, centre + extent
    if (np.any(low < box_min - _EPSILON) or np.any(high > box_max + _EPSILON)
            or np.linalg.norm(vertices - centre, axis=1).max() > radius + _EPSILON):
        return result('template-coverage')
    # Padded meshes may have a larger declared box or sphere than LOD 0.
    # Preserve the source's seven doubles exactly, including the sphere.
    low, high = np.minimum(low, box_min), np.maximum(high, box_max)
    return result('mesh', payload)


@lru_cache(1024)
def envelope(path):
    from assets import mesh
    from stagegen.extract.unversioned import Reader

    package, data, lod, vertices, _ = mesh(path)
    materials = set()
    try:
        props, zeros = Reader(data).header_full()
        fields = tuple(i for i in props if i >= 26)
        if any(i >= 26 for i in zeros):
            fields = ()
        if 31 in fields:
            from native import import_path
            for i, obj in enumerate(package.imports):
                if obj >> 62 == 2:
                    name = import_path(package, -1-i).rsplit('/', 1)[-1]
                    if name.startswith('MI_') or name == 'WorldGridMaterial':
                        materials.add(-1-i)
    except (IndexError, ValueError, struct.error):
        fields = ()
    return inspect(data, lod.pos_off, vertices, socket_refs(package), fields, materials)
