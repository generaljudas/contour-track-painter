"""Local cross-slope changes in the installed Forward cell and baked tyre surface."""
import math
import struct

import numpy as np

import camber_verge
from scipy.spatial import cKDTree


def _valid_widths(values):
    return (isinstance(values, list) and 3 <= len(values) <= 50001 and
            all(type(w) in (float, int) and 0 <= w <= 18 for w in values))


def _width_profile(stations, start, length, width):
    if isinstance(width, list):
        if not _valid_widths(width) or length/(len(width)-1) > 2.001:
            raise ValueError('Invalid bank width samples or spacing.')
        # Zero retains the original shoulder. The transition to a painted
        # width uses the same legacy blend as overlapping older turns.
        return np.interp(stations, np.linspace(start, start+length, len(width)), width)
    return width


def profile(stations, edits, gates, *, widths=False):
    """Positive angles lower the right edge. Ramp from zero with a cubic ease."""
    if not isinstance(edits, list) or len(edits) > 256:
        raise ValueError('Use up to 256 camber edits.')
    angle = np.zeros(len(stations))
    passes = np.zeros(len(stations))
    weight = np.zeros(len(stations))
    width_sum = np.zeros(len(stations))
    for edit in edits:
        width = 0
        # The editor filters width samples while painting. Keep the brush
        # distance in the draft and audit without filtering a second time.
        if isinstance(edit, dict) and 'smoothing' in edit:
            edit = edit.copy()
            radius = edit.pop('smoothing')
            if type(radius) is not int or not 0 <= radius <= 100:
                raise ValueError('Choose a whole width smoothing distance from 0 to 100 m.')
        if isinstance(edit, dict) and 'widths' in edit:
            edit = edit.copy()
            width = edit.pop('widths')
            if not isinstance(width, list) or 'width' in edit:
                raise ValueError('Provide either width or width samples.')
            # The original painted profile lets the slider reduce smoothing
            # after reopening. Only the previewed widths drive the build.
            if 'source_widths' in edit:
                source = edit.pop('source_widths')
                if not _valid_widths(source) or len(source) != len(width):
                    raise ValueError('Invalid source width samples.')
        elif isinstance(edit, dict) and 'width' in edit:
            edit = edit.copy()
            width = edit.pop('width')
            if type(width) not in (float, int) or not 6 <= width <= 18:
                raise ValueError('Select a bank width of 6–18 m.')
        if isinstance(edit, dict) and 'samples' in edit:
            if set(edit) != {'at', 'length', 'samples'} or not isinstance(edit['samples'], list):
                raise ValueError('Invalid camber pass.')
            at, length, values = edit['at'], edit['length'], edit['samples']
            if (not 3 <= len(values) <= 50001 or
                    any(type(x) not in (float, int) or not math.isfinite(x) for x in [at, length, *values]) or
                    not 0 < length <= gates[-1]-gates[0] or values[0] != 0 or values[-1] != 0 or
                    max(map(abs, values)) > 16 or length/(len(values)-1) > 2.001):
                raise ValueError('Invalid camber samples or transitions.')
            start = gates[0] + at - length/2
            if start < gates[0]+5-1e-6 or start+length > min(gates[-1], stations[-1])-5+1e-6:
                raise ValueError('The camber pass crosses a timing line.')
            part = np.interp(stations, np.linspace(start, start+length, len(values)), values,
                                left=0., right=0.)
            passes += part
            weight += abs(part)
            width_sum += _width_profile(stations, start, length, width) * abs(part)
            continue
        if (not isinstance(edit, dict) or set(edit) != {'at', 'length', 'degrees'}
                or any(type(x) not in (float, int) or not math.isfinite(x) for x in edit.values())):
            raise ValueError('Invalid camber edit.')
        at, length, degrees = edit['at'], edit['length'], edit['degrees']
        if not 40 <= length <= 500 or not 0 < abs(degrees) <= 16:
            raise ValueError('Choose a length of 40–500 m and up to 16° of added camber.')
        # Distances in the editor start at the green light.
        start = gates[0] + at - length / 2
        end = start + length
        if start < gates[0] + 5 or end > min(gates[-1], stations[-1]) - 5:
            raise ValueError('Keep the highlighted section at least 5 m inside both timing lines.')
        t = np.clip(np.minimum(stations-start, end-stations) / (length/3), 0, 1)
        part = degrees * t*t*(3-2*t)
        angle += part
        weight += abs(part)
        width_sum += _width_profile(stations, start, length, width) * abs(part)
    if np.max(np.abs(angle)) > 16.000001:
        raise ValueError('Overlapping edits add more than 16°. Reduce the angle or shorten the section.')
    # Hand-painted passes layer over the manually placed turns. Saturate only
    # the added tilt, never the measured road heights.
    result = np.clip(angle + passes, -16., 16.)
    if widths:
        return result, np.divide(width_sum, weight, out=np.zeros_like(weight), where=weight > 0)
    return result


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
    rows = np.concatenate((verge[0], lane, verge[1]), axis=1) / 100
    stations = np.r_[0., np.cumsum(np.linalg.norm(np.diff(rows[:, 9], axis=0), axis=1))]
    if not np.all(np.diff(stations) > 0):
        raise ValueError('Expected a continuous road.')
    return rows, stations


def displacements(rows, angles, widths=None, *, fit_verges=True):
    """Tilt the measured surface, then ease the offset back to the outer seam."""
    mid = rows.shape[1] // 2
    delta = rows[:, :, :2] - rows[:, mid:mid+1, :2]
    across = delta[:, mid+3] - delta[:, mid-3]
    lane = np.linalg.norm(across, axis=1)
    if np.any(lane < 1):
        raise ValueError('Invalid lane width.')
    arm = np.einsum('ijk,ik->ij', delta, across/lane[:, None])
    if widths is None:
        widths = np.zeros(len(rows))
    for side in (-1, 1):
        columns = np.arange(mid + side*4, mid + side*(mid+1), side)
        distance = abs(arm[:, columns])
        edge = abs(arm[:, mid + side*3:mid + side*3+1])
        # Earlier drafts used three verge samples and held the lane edge
        # offset through the shoulder. Reproduce that profile on reopen.
        def fade(start, end):
            t = np.clip((distance-start)/np.maximum(end-start, 1e-8), 0, 1)
            return 1-t*t*(3-2*t)

        legacy = edge * fade(edge, distance[:, 2:3])
        radius = np.maximum(edge, widths[:, None]/2)
        seam = distance[:, -1:]
        # Tight hairpins can pinch one verge to avoid intersecting the next
        # bend. Keep at least a third of the available verge for the blend.
        radius = np.minimum(radius, edge + (seam-edge)*2/3)
        wide = distance * fade(radius, seam)
        mix = np.minimum(widths[:, None]/6, 1)
        arm[:, columns] = side * ((1-mix)*legacy + mix*wide)
        arm[:, columns[-1]] = 0
    dz = -arm * np.tan(np.radians(angles[:, None]))
    if fit_verges:
        camber_verge.fit(rows, dz)
    return dz


def verify_relief(before, after, angles):
    """Remove only the added tilt. Every measured lane height must be recoverable."""
    mid = before.shape[1] // 2
    if (not np.array_equal(before[:, :, :2], after[:, :, :2])
            or not np.array_equal(before[:, mid], after[:, mid])
            or not np.array_equal(before[angles == 0], after[angles == 0])):
        raise ValueError('The road alignment or an unedited sample changed.')
    across = before[:, mid+3, :2] - before[:, mid-3, :2]
    right = across / np.linalg.norm(across, axis=1)[:, None]
    lane = before[:, mid-3:mid+4]
    offsets = ((lane[:, :, :2] - before[:, mid:mid+1, :2])*right[:, None, :]).sum(axis=2)
    restored = after[:, mid-3:mid+4, 2] + offsets*np.tan(np.radians(angles[:, None]))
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
        self.splits, self.notches = camber_verge.rim(rows, dz)
        self.caps = []
        self.bridged = 0

    def inspect_fill(self, world, paint, stations):
        from cook import arrays
        # Extra surveyed ground can already provide contact beyond the strip.
        if len(arrays(sections(world)[2])[0]) == 12*stations:
            for part in sections(paint)[4:]:
                xyz, faces, _ = arrays(part)
                self.caps.extend(camber_verge.caps(xyz/100, faces, self.notches))

    def for_paint(self):
        from copy import copy
        if not self.splits:
            return self
        result = copy(self)
        extra = np.asarray(self.splits)
        result.points = np.vstack((self.points, extra[:, :3]))
        result.heights = np.r_[self.heights, extra[:, 2]+extra[:, 3]]
        result.tree = cKDTree(result.points)
        return result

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


def expanded_bounds(box, heights):
    """Grow the procedural component vertically, retaining the original centre."""
    if not np.isfinite(heights).all() or not np.isfinite(box).all() or np.any(box[3:6] <= 0):
        raise ValueError('Invalid camber surface or component bounds.')
    result = box.copy()
    half_z = np.max(np.abs(heights - box[2]))
    if half_z > box[5]:
        result[5] = half_z
        result[6] = max(box[6], np.linalg.norm(result[3:6]))
    return result


def check_physics(raw, change):
    """The mesh box may grow. The actual physics volume stays fixed."""
    from lidar_bounds import physics_brush
    from stagegen.extract.zen import Package
    _, _, centre, half = physics_brush(Package(raw))
    points = change.points.copy()
    points[:, 2] = change.heights
    if not np.isfinite(points).all() or np.any(np.abs(points*100-centre) > half):
        raise ValueError('A camber edit leaves the playable physics volume. Reduce its angle.')


def _shading_groups(records, active):
    """A gravel UV split is still one smoothing fan during camber edits."""
    # Include the opposite side of a UV seam even when the edit stops one
    # row short. Never combine hard edges or different transverse channels.
    key = np.column_stack((records['position'], records['normal'], records['uv'][:, ::2]))
    _, group = np.unique(key, axis=0, return_inverse=True)
    group = group.ravel()
    active |= np.isin(group, group[active])
    return group


def _match_gravel_frames(inner, outer, banked_inner, banked_outer):
    """Continue the lane's shading across an originally smooth gravel join."""
    # Adjacent sections see different triangle fans. As in continuous_ground,
    # the inner surface owns the frame at the join. A tile split may change
    # the longitudinal UV by whole repeats but must not break the lighting.
    if inner['uv'].shape[1] != 8 or outer['uv'].shape[1] != 8:
        return
    distance, nearest = cKDTree(inner['position']).query(outer['position'], distance_upper_bound=1e-8)
    dst = np.flatnonzero(distance == 0)
    src = nearest[dst]
    same = (banked_inner['position'][src] == banked_outer['position'][dst]).all(axis=1)
    same &= inner['color'][src] == outer['color'][dst]
    delta = inner['uv'][src] - outer['uv'][dst]
    # The right side of the lane ends at 1. Both shoulder masks start at 0.
    right = (inner['uv'][src, 0] == 1) & (outer['uv'][dst, 0] == 0)
    delta[right, 0] = 0
    delta[:, 1::2] -= np.rint(delta[:, 1::2])
    same &= (np.abs(delta) < 1e-10).all(axis=1)
    for field in ('normal', 'tangent'):
        same &= (np.abs(inner[field][src] - outer[field][dst]) < 1e-10).all(axis=1)
    for field in ('normal', 'tangent'):
        banked_outer[field][dst[same]] = banked_inner[field][src[same]]


def visual_tolerance(paint):
    # Survey rim XY coordinates are welded on a 10 micrometre grid.
    # Even an unsplit rim is rounded in horizon._rim. The road itself
    # keeps its original precision and the stricter physics tolerance.
    return 1e-5 if paint else 1e-6


def visual(raw, change, *, paint=False):
    from cook import arrays, component
    from elatia_road_shoulder import attrs
    from stagegen.extract.zen import Package
    pk = Package(raw)
    index, head, parts, border, box, _, _ = component(pk, True)
    required = len(change.points)
    if paint:
        change = change.for_paint()
    tolerance = visual_tolerance(paint)
    updated = expanded_bounds(box, change.heights*100)
    out = bytearray(raw)
    offset = pk.exports[index].data_offset + len(head) + 4
    covered = np.zeros(len(change.points), bool)
    count = 0
    gravel = []
    for section, part in enumerate(parts):
        xyz, faces, _ = arrays(part)
        ids, ix = change.find(xyz/100, tolerance)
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
            group = None
            if paint and rec['uv'].shape[1] == 8:
                group = _shading_groups(rec, active)
            fan = faces[active[faces].any(axis=1)]

            def normals(points):
                a, b, c = points[fan].transpose(1, 0, 2)
                area = np.cross(c-a, b-a)
                total = np.zeros_like(points)
                for col in fan.T:
                    np.add.at(total, col if group is None else group[col], area)
                return unit(total[active if group is None else group[active]])

            def unit(values):
                return values / np.maximum(1e-12, np.linalg.norm(values, axis=1)[:, None])

            normal = unit(rec['normal'][active] + normals(v) - normals(xyz))
            tangent = rec['tangent'][active]
            rec['normal'][active] = normal
            rec['tangent'][active] = unit(tangent - normal*(normal*tangent).sum(axis=1)[:, None])
            struct.pack_into('<6d', buf, len(buf)-50, *v.min(axis=0), *v.max(axis=0))
            out[offset:offset+len(part)] = buf
            if np.any(abs(v[ids]-updated[:3]) > updated[3:6]+1e-5):
                raise ValueError('Edited vertices exceed the updated mesh bounds.')
        if paint and section < 3:
            # A narrow survey can join the lane directly to the outer fade.
            original = attrs(part)
            fitted = attrs(memoryview(out)[offset:offset+len(part)])
            for source, banked in reversed(gravel):
                _match_gravel_frames(source, original, banked, fitted)
            gravel.append((original, fitted))
        offset += len(part)
    change.check(covered[:required])
    if paint and change.caps and not covered.all():
        raise ValueError('The subdivided dune edge is incomplete.')
    if not np.array_equal(updated, box):
        struct.pack_into('<7d', out, offset+len(border), *updated)
    result = bytes(out)
    _, _, patched, _, actual_box, _, _ = component(Package(result), True)
    if not np.array_equal(actual_box, updated):
        raise ValueError('Edited mesh bounds failed readback.')
    for old, new in zip(parts, patched, strict=True):
        source = arrays(old)[0]
        actual = arrays(new)[0]
        ids, ix = change.find(source/100, tolerance)
        expected = source.copy()
        expected[ids, 2] = change.heights[ix]*100
        if np.any(abs(actual-actual_box[:3]) > actual_box[3:6]+1e-5):
            raise ValueError('A mesh section lies outside the component bounds.')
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
            added = camber_verge.bridge(mesh, change.caps)
            if added:
                mesh.indices = np.concatenate((mesh.indices, np.asarray(added, dtype='<u4').ravel()))
                change.bridged += len(added)
            v[ids, 1] = change.heights[ix].astype('<f4')
            covered[ix] = True
            count += len(ids)
    change.check(covered)
    payload = W.baked_payload_full(bf, bf.meshes)
    at = pk.exports[0].data_offset
    if change.bridged:
        from stagegen.build.zen_write import rewrite_package
        result = rewrite_package(pk, {0: payload})
    else:
        result = raw[:at] + payload + raw[at+len(original):]
    after = Package(result)
    W.check_baked(after)
    for a, b in zip(bf.meshes, W.read_baked_full(after).meshes, strict=True):
        if not np.array_equal(a.vertices, b.vertices) or not np.array_equal(a.indices, b.indices):
            raise ValueError('Collision readback failed.')
    return result, count
