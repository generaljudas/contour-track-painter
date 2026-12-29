"""Write and check the Forward replay actor for ACR's Hafren South layout.

All geometry outside the camera actor is immutable. Component fields below
are the unversioned layout on Steam build 26756580, in UE centimetres.
"""
import math
import struct

import numpy as np

from stagegen.build.writers import _hdr_for
from stagegen.build.zen_append import NewExport, append_exports
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.splines import read_spline_curve
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package
from zen_dependency_edit import groups

from replay_cameras import TARGET_HEIGHT, VERSION, plan


# StartSplineDist, TrackingSettings, DefaultFocalLength, ZoomSettings,
# FocusSettings, CurrentFocalLength, CurrentFocusDistance, FieldOfView,
# bConstrainAspectRatio, AttachParent, RelativeLocation/Rotation, CreationMethod.
CAMERA = [0, 1, 2, 3, 16, 18, 20, 30, 42, 57, 61, 62, 97]
TRACKING = [0, 6, 9, 11, 12]
ZOOM = [0, 1, 2, 3, 4]
SENSOR_WIDTH_MM = 23.76


def _require(condition):
    if not condition:
        raise ValueError('Unexpected ACR replay camera layout or readback. The stage was not packaged.')


def _actor(pk):
    owner, = (i for i, e in enumerate(pk.exports) if e.name.startswith('BC_ReplayCamerasActor_C_'))
    raw = pk.export_bytes(pk.exports[owner])
    r = Reader(raw)
    _require(r.header_full() == ([0, 58, 78, 79], []))
    root = r.i32() - 1
    _require(r.i32() == root + 1 and pk.exports[root].name == 'DefaultSceneRoot'
             and pk.exports[root].outer == owner)
    at = r.p
    cameras = [r.i32() - 1 for _ in range(r.u32())]
    end = r.p
    _require(cameras and len(set(cameras)) == len(cameras) and r.u32() == 1 and r.i32() == root + 1)
    _require(all(pk.exports[i].outer == owner and pk.exports[i].name.startswith('TvCamera')
                 and pk.exports[i].class_index == 0x5FB5C63320DBCB7D for i in cameras))
    deps = groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, owner)
    _require(set(cameras) <= {v - 1 for v in deps[2]})
    return owner, root, cameras, raw[:at], raw[end:]


def _root(pk, index, xyz=None):
    raw = pk.export_bytes(pk.exports[index])
    r = Reader(raw)
    # No parent, rotation or scale. The first TV camera sits on this root.
    _require(r.header_full() == ([5, 33, 41], [32]))
    if xyz is None:
        return np.array(struct.unpack('<3d', r.raw(24)))
    return raw[:r.p] + struct.pack('<3d', *xyz) + raw[r.p+24:]


def _tracking_focus(pk, first, root):
    """Keep ACR's tracking-focus mode and level-local soft target reference."""
    r = Reader(pk.export_bytes(pk.exports[first]))
    _require(r.header_full() == ([v for v in CAMERA if v != 61], []))
    r.f32()
    _require(r.header_full() == ([0, 9, 11, 12], []) and r.u8() == 1)
    r.raw(3 * 24)
    r.f32()
    for _ in range(r.u32()):
        _require(r.header_full() == (ZOOM, []))
        r.raw(20)
    at = r.p
    _require(r.header_full() == ([0, 2], []) and r.u8() == 2 and r.header_full() == ([0], []))
    _require(r.fname(pk.names) == pk.name.split('/_Generated_/')[0]
             and r.fname(pk.names) == pk.name.split('/_Generated_/')[0].split('/')[-1]
             and r.fstring().startswith('PersistentLevel.ReplayDebugCar_'))
    focus = r.d[at:r.p]
    r.raw(12)
    _require(r.u8() == 0 and r.i32() == root + 1)
    r.raw(24)
    _require(r.u8() == 3 and r.d[r.p:] == bytes(8))
    return focus


def _spline_stations(pk, track, origin):
    """Match the ten Hermite substeps used by the cooked reparameterization table."""
    curve = read_spline_curve(pk, 'CenterSpline')
    points = curve.positions / 100
    _require(points.shape == track.points.shape and np.allclose(points, track.points + origin, atol=1e-6, rtol=0))
    a, b = points[:-1], points[1:]
    left = curve.leave_tangents[:-1] / 100
    right = curve.arrive_tangents[1:] / 100
    length = np.zeros(len(a))
    prev = a
    for i in range(1, 11):
        t = i / 10
        p = (a + (b - a) * (3*t*t - 2*t**3) + left * t*(1-t)**2 + right * t*t*(t-1))
        length += np.linalg.norm(p - prev, axis=1)
        prev = p
    return np.r_[0., np.cumsum(length)] * 100


def _angles(v):
    x, y, z = v
    return math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x)), 0.


def _lenses(shot):
    # Hold about 13 m across frame, opening up as the car passes the camera.
    return np.clip(shot.distances * SENSOR_WIDTH_MM / 13., 12., 155.)


def camera_details(shots, track, origin, package):
    """Survey-local eyes and the exact float32 cuts and zoom keys used in the archive."""
    stations = _spline_stations(package, track, origin)
    return [dict(eye_m=shot.eye.tolist(), offset_m=float(shot.offset),
                 height_m=float(shot.eye[2]-shot.ground_z),
                 keys_m=(np.interp(shot.knots, track.station, stations).astype('<f4').astype(float)/100).tolist(),
                 lens_mm=_lenses(shot).astype('<f4').tolist(),
                 terrain=int(shot.blocked_rays), footprint=int(shot.scenery_rays)) for shot in shots]


def _component(shot, cuts, relative, root, focus):
    start = _angles(shot.targets[0] - shot.eye)
    end = _angles(shot.targets[-1] - shot.eye)
    distances = shot.distances
    lens = _lenses(shot)
    fov = math.degrees(2 * math.atan(SENSOR_WIDTH_MM / (2 * lens[0])))
    body = bytearray(_hdr_for(CAMERA))
    body.extend(struct.pack('<f', cuts[0]))
    # Continuous car tracking. Do not inherit the old spline clamps or static views.
    body.extend(_hdr_for(TRACKING))
    body.extend(struct.pack('<Bf9d', 1, 50., 0., 0., TARGET_HEIGHT * 100, *start, *end))
    body.extend(struct.pack('<fI', lens[0], len(cuts) - 1))
    for i in range(len(cuts) - 1):
        body.extend(_hdr_for(ZOOM))
        body.extend(struct.pack('<5f', cuts[i], cuts[i+1], lens[i], lens[i+1], 1.))
    body.extend(focus)
    body.extend(struct.pack('<3fBi6dB8x', lens[0], distances[0]*100, fov, 0, root+1, *relative, *start, 3))
    return bytes(body)


def camera_views(pk, origin):
    """Read a verified Contour Forward override in survey metres, including added cuts."""
    _, root, cameras, _, _ = _actor(pk)
    root_cm = _root(pk, root)
    views = []
    for index in cameras:
        raw = pk.export_bytes(pk.exports[index])
        reader = Reader(raw)
        _require(reader.header_full() == (CAMERA, []))
        start = reader.f32() / 100
        # Fixed tail after the variable zoom and focus settings, as in _verify.
        constrained, parent, x, y, z, _, _, _, method, end = struct.unpack_from('<Bi6dBQ', raw, -62)
        _require(not constrained and parent == root + 1 and method == 3 and not end)
        eye = (root_cm + [x, y, z]) / 100 - origin
        _require(np.isfinite(eye).all() and (start > views[-1][0] if views else start == 0))
        views.append((start, eye))
    return views


def camera_track(pk, origin):
    """Read the actual automatic replay's five station and lens keys per active shot."""
    views = camera_views(pk, origin)
    _, _, cameras, _, _ = _actor(pk)
    result = []
    for index, (start, eye) in zip(cameras, views, strict=True):
        reader = Reader(pk.export_bytes(pk.exports[index]))
        _require(reader.header_full() == (CAMERA, []))
        at = reader.f32()
        _require(at/100 == start and (not result or result[-1]['keys_m'][-1] == start))
        _require(reader.header_full() == (TRACKING, []) and reader.u8() == 1 and reader.f32() == 50.)
        _require(struct.unpack('<9d', reader.raw(72))[:3] == (0., 0., 100*TARGET_HEIGHT))
        lens = reader.f32()
        _require(12 <= lens <= 155 and reader.u32() == 4)
        distances, lenses = [start], [lens]
        for _ in range(4):
            _require(reader.header_full() == (ZOOM, []))
            a, b, x, y, speed = struct.unpack('<5f', reader.raw(20))
            _require(a == at and a < b < math.inf and x == lens and 12 <= y <= 155 and speed == 1.)
            distances.append(b/100)
            lenses.append(y)
            at, lens = b, y
        result.append(dict(eye_m=eye.tolist(), keys_m=distances, lens_mm=lenses))
    return result


def _verify(before, raw, shots, cuts, origin, focus):
    pk = Package(raw)
    owner, root, cameras, _, _ = _actor(pk)
    _require(len(cameras) == len(shots) and pk.name == before.name
             and pk.imported_package_names() == before.imported_package_names())
    for i, e in enumerate(before.exports):
        if i not in (owner, root) and e.outer != owner:
            _require(before.export_bytes(e) == pk.export_bytes(pk.exports[i]))
    root_cm = _root(pk, root)
    for index, shot, knots in zip(cameras, shots, cuts, strict=True):
        _require(groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, index) == [[owner+1], [], [root+1], []])
        r = Reader(pk.export_bytes(pk.exports[index]))
        _require(r.header_full() == (CAMERA, []) and r.f32() == knots[0])
        _require(r.header_full() == (TRACKING, []) and r.u8() == 1 and r.f32() > 0)
        tracking = struct.unpack('<9d', r.raw(72))
        _require(tracking[2] == 100 * TARGET_HEIGHT and tracking[6:] == _angles(shot.targets[-1] - shot.eye))
        lens = previous = r.f32()
        expected = _lenses(shot).astype('<f4')
        _require(lens == expected[0] and r.u32() == len(knots) - 1)
        for i, (a, b) in enumerate(zip(knots, knots[1:]), 1):
            _require(r.header_full() == (ZOOM, []) and r.f32() == a and r.f32() == b and b > a)
            _require(r.f32() == previous)
            previous = r.f32()
            _require(previous == expected[i] and 12 <= previous <= 155 and r.f32() == 1.)
        _require(r.raw(len(focus)) == focus and r.f32() == lens and r.f32() > 0 and 0 < r.f32() < 180)
        _require(r.u8() == 0 and r.i32() == root + 1)
        location = (root_cm + np.array(struct.unpack('<3d', r.raw(24)))) / 100 - origin
        _require(np.allclose(location, shot.eye, rtol=0, atol=1e-6)
                 and location[2] > shot.ground_z + 2. and location[2] > shot.targets[2, 2])
        _require(struct.unpack('<3d', r.raw(24)) == tracking[3:6] == _angles(shot.targets[0] - shot.eye))
        _require(r.u8() == 3 and r.d[r.p:] == bytes(8))


def apply(raw, track, placements, build, progress, *, timing=None, shots=None, rail_boxes=None):
    """Update only the replay actor in the painting's final Forward override."""
    if build != '26756580':
        raise ValueError('Unsupported ACR replay camera layout.')
    progress('Placing replay cameras and checking sight lines along the surveyed road.')
    pk = Package(raw)
    owner, root, original, head, tail = _actor(pk)
    _require(len(original) == 37 and {i for i, e in enumerate(pk.exports) if e.outer == owner} == {root, *original})
    focus = _tracking_focus(pk, original[0], root)
    origin = np.asarray(track.fit['origin_ue_m'])
    spline_cm = _spline_stations(pk, track, origin)
    if shots is None:
        shots = plan(track, placements, timing=timing, **({'rail_boxes': rail_boxes} if rail_boxes else {}))
    _require(shots and shots[0].start == 0 and shots[-1].end == track.station[-1]
             and all(a.end == b.start for a, b in zip(shots, shots[1:])))
    cuts = [np.interp(s.knots, track.station, spline_cm).astype('<f4') for s in shots]
    root_cm = (shots[0].eye + origin) * 100
    bodies = [_component(s, k, (s.eye + origin)*100 - root_cm, root, focus)
              for s, k in zip(shots, cuts, strict=True)]
    # Keep the existing export indices stable. On a short route, register only
    # the needed views and give unregistered components the safe final pose.
    payload = {root: _root(pk, root, root_cm)}
    for i, index in enumerate(original):
        payload[index] = bodies[min(i, len(bodies)-1)]
    added = [NewExport(original[0], f'TvCamera{i}', bodies[i]) for i in range(len(original), len(bodies))]
    new_refs = list(range(len(pk.exports), len(pk.exports)+len(added)))
    refs = original[:len(bodies)] + new_refs
    payload[owner] = head + struct.pack(f'<I{len(refs)}i', len(refs), *(i+1 for i in refs)) + tail
    result = rewrite_package(pk, payload)
    if added:
        result = append_exports(result, added, referenced_by={owner: new_refs})
    _verify(pk, result, shots, cuts, origin, focus)
    lengths = np.diff([float(k[0]) for k in cuts] + [float(cuts[-1][-1])]) / 100
    report = dict(version=VERSION, cameras=len(shots), spline_length_m=float(spline_cm[-1]/100),
                  min_height_m=min(float(s.eye[2] - s.ground_z) for s in shots),
                  max_offset_m=max(abs(float(s.offset)) for s in shots),
                  min_shot_m=float(lengths.min()), median_shot_m=float(np.median(lengths)),
                  max_shot_m=float(lengths.max()),
                  terrain_obstructions=sum(s.blocked_rays for s in shots),
                  possible_scenery_obstructions=sum(s.scenery_rays for s in shots),
                  game_test='pending')
    progress(f'Checked {len(shots)} automatic replay cameras from approach through runoff.')
    return result, report
