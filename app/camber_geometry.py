"""Local cross-slope changes in the installed Forward cell and baked tyre surface."""
import math
import struct

import numpy as np
from scipy.spatial import cKDTree


def profile(stations, edits, gates):
    """Positive angles lower the right edge. Ramp from zero with a cubic ease."""
    if not isinstance(edits, list) or len(edits) > 256:
        raise ValueError('Use up to 256 camber edits.')
    angle = np.zeros(len(stations))
    for edit in edits:
        if (not isinstance(edit, dict) or set(edit) != {'at', 'length', 'degrees'}
                or any(type(x) not in (float, int) or not math.isfinite(x) for x in edit.values())):
            raise ValueError('Invalid camber edit.')
        at, length, degrees = edit['at'], edit['length'], edit['degrees']
        if not 40 <= length <= 500 or not 0 < abs(degrees) <= 8:
            raise ValueError('Choose a length of 40–500 m and up to 8° of added camber.')
        # Distances in the editor start at the green light.
        start = gates[0] + at - length / 2
        end = start + length
        if start < gates[0] + 5 or end > min(gates[-1], stations[-1]) - 5:
            raise ValueError('Keep the highlighted section at least 5 m inside both timing lines.')
        t = np.clip(np.minimum(stations-start, end-stations) / (length/3), 0, 1)
        angle += degrees * t*t*(3-2*t)
    if np.max(np.abs(angle)) > 8.000001:
        raise ValueError('Overlapping edits add more than 8°. Reduce the angle or shorten the section.')
    return angle


def sections(raw):
    from stagegen.extract.zen import Package
    from cook import component
    return component(Package(raw), True)[2]


def corridor(raw):
    """Recover the *installed* seven-column lane, shoulders and inner verge."""
    from cook import arrays
    parts = sections(raw)
    lane = arrays(parts[0])[0].reshape(-1, 7, 3)
    n = len(lane)
    shoulder = arrays(parts[1])[0].reshape(2, n, 2, 3)
    verge = arrays(parts[2])[0][:12*n].reshape(2, n, 6, 3)
    for a, b in ((lane[:, 0], shoulder[0, :, 1]), (lane[:, -1], shoulder[1, :, 0]),
                 (shoulder[0, :, 0], verge[0, :, -1]), (shoulder[1, :, 1], verge[1, :, 0])):
        if not np.array_equal(a, b):
            raise ValueError('This road has an unsupported shoulder layout.')
    rows = np.concatenate((verge[0, :, -3:], lane, verge[1, :, :3]), axis=1) / 100
    stations = np.r_[0., np.cumsum(np.linalg.norm(np.diff(rows[:, 6], axis=0), axis=1))]
    if not np.all(np.diff(stations) > 0):
        raise ValueError('Expected a continuous road.')
    return rows, stations


def displacements(rows, angles):
    """Preserve crown and centre height. Fade over shoulder and two verge intervals."""
    delta = rows[:, :, :2] - rows[:, 6:7, :2]
    # Project onto the actual local right vector. On the driving mesh the
    # height increment is strictly linear in lateral position, never a new
    # fitted plane or a smoothing pass on the measured heights.
    across = delta[:, 9] - delta[:, 3]
    width = np.linalg.norm(across, axis=1)
    if np.any(width < 1):
        raise ValueError('Invalid lane width.')
    right = across / width[:, None]
    arm = np.einsum('ijk,ik->ij', delta, right)
    for outer, edge in ((slice(0, 3), 3), (slice(10, 13), 9)):
        dist = arm[:, outer] - arm[:, edge:edge+1]
        span = np.max(abs(dist), axis=1, keepdims=True)
        t = np.clip(np.abs(dist) / np.maximum(span, 1e-8), 0, 1)
        arm[:, outer] = arm[:, edge:edge+1] * (1 - t*t*(3 - 2*t))
    return -arm * np.tan(np.radians(angles[:, None]))


def verify_relief(before, after, angles):
    """Remove only the added tilt. Every measured lane height must be recoverable."""
    if (not np.array_equal(before[:, :, :2], after[:, :, :2])
            or not np.array_equal(before[:, 6], after[:, 6])
            or not np.array_equal(before[angles == 0], after[angles == 0])):
        raise ValueError('The road alignment or an unedited sample changed.')
    across = before[:, 9, :2] - before[:, 3, :2]
    right = across / np.linalg.norm(across, axis=1)[:, None]
    lane = before[:, 3:10]
    offsets = ((lane[:, :, :2] - before[:, 6:7, :2])*right[:, None, :]).sum(axis=2)
    restored = after[:, 3:10, 2] + offsets*np.tan(np.radians(angles[:, None]))
    error = float(np.abs(restored - lane[:, :, 2]).max())
    if error > 1e-9:
        raise ValueError('The camber edit changed the measured bumps or crown.')
    return error


class Surface:
    def __init__(self, rows, dz):
        mask = dz != 0
        if not mask.any():
            raise ValueError('The edits do not change any road samples.')
        self.points = rows[mask]
        self.heights = self.points[:, 2] + dz[mask]
        self.tree = cKDTree(self.points)

    def find(self, xyz, tolerance):
        # Query only points in the affected area, including duplicates at cell joins.
        low = self.tree.mins - tolerance
        high = self.tree.maxes + tolerance
        candidates = np.flatnonzero(np.all((xyz >= low) & (xyz <= high), axis=1))
        d, indices = self.tree.query(xyz[candidates], distance_upper_bound=tolerance)
        ok = np.isfinite(d)
        return candidates[ok], indices[ok]

    def check(self, covered):
        if not covered.all():
            raise ValueError(f'{int((~covered).sum())} edited vertices are missing from a surface. Build stopped.')


def visual(raw, change):
    from cook import arrays, component
    from elatia_road_shoulder import attrs
    from stagegen.extract.zen import Package
    pk = Package(raw)
    index, head, parts, _, box, _, _ = component(pk, True)
    out = bytearray(raw)
    offset = pk.exports[index].data_offset + len(head) + 4
    covered = np.zeros(len(change.points), bool)
    count = 0
    for part in parts:
        xyz, faces, _ = arrays(part)
        ids, ix = change.find(xyz/100, 1e-6)
        if len(ids):
            buf = bytearray(part)
            rec = attrs(buf)
            v = rec['position']
            v[ids, 2] = change.heights[ix]*100
            covered[ix] = True
            count += len(ids)
            # Accumulate the change in area normals on the affected triangle fan.
            # Preserve the original smoothing and UVs on the section boundaries.
            active = np.zeros(len(v), bool)
            active[ids] = True
            touched = active[faces].any(axis=1)
            active[faces[touched].ravel()] = True
            fan = faces[active[faces].any(axis=1)]

            def normals(points):
                a, b, c = points[fan].transpose(1, 0, 2)
                area = np.cross(c-a, b-a)
                total = np.zeros_like(points)
                for col in fan.T:
                    np.add.at(total, col, area)
                return unit(total[active])

            def unit(values):
                return values / np.maximum(1e-12, np.linalg.norm(values, axis=1)[:, None])

            normal = unit(rec['normal'][active] + normals(v) - normals(xyz))
            tangent = rec['tangent'][active]
            rec['normal'][active] = normal
            rec['tangent'][active] = unit(tangent - normal*(normal*tangent).sum(axis=1)[:, None])
            struct.pack_into('<6d', buf, len(buf)-50, *v.min(axis=0), *v.max(axis=0))
            out[offset:offset+len(part)] = buf
            if np.any(abs(v[ids]-box[:3]) > box[3:6]+1e-5):
                raise ValueError('The camber extends beyond the original world bounds.')
        offset += len(part)
    change.check(covered)
    result = bytes(out)
    for old, new in zip(parts, sections(result), strict=True):
        source = arrays(old)[0]
        actual = arrays(new)[0]
        ids, ix = change.find(source/100, 1e-6)
        expected = source.copy()
        expected[ids, 2] = change.heights[ix]*100
        if not np.array_equal(expected, actual):
            raise ValueError('Road surface readback failed.')
    return result, count


def collision(raw, change):
    from stagegen.build import writers as W
    from stagegen.extract.zen import Package
    pk = Package(raw)
    bf = W.read_baked_full(pk)
    original = pk.export_bytes(pk.exports[0])
    if W.baked_payload_full(bf, bf.meshes) != original:
        raise ValueError('Unsupported collision format. The original cannot be reproduced exactly.')
    covered = np.zeros(len(change.points), bool)
    count = 0
    # The engine stores X, height, Y in metres as float32. Split collision
    # strips duplicate some samples, so match every occurrence.
    for mesh in bf.meshes:
        v = mesh.vertices
        ids, ix = change.find(v[:, [0, 2, 1]], .001)
        if len(ids):
            if not np.array_equal(v[ids], change.points[ix][:, [0, 2, 1]].astype('<f4')):
                raise ValueError('Ambiguous collision sample near this turn.')
            v[ids, 1] = change.heights[ix].astype('<f4')
            covered[ix] = True
            count += len(ids)
    change.check(covered)
    payload = W.baked_payload_full(bf, bf.meshes)
    at = pk.exports[0].data_offset
    result = raw[:at] + payload + raw[at+len(original):]
    after = Package(result)
    W.check_baked(after)
    for a, b in zip(bf.meshes, W.read_baked_full(after).meshes, strict=True):
        if not np.array_equal(a.vertices, b.vertices) or not np.array_equal(a.indices, b.indices):
            raise ValueError('Collision readback failed.')
    return result, count
