"""Keep longitudinal gravel UVs small in the visual Forward overlay only."""
from hashlib import sha256
import struct

import numpy as np


VERSION = 2
# 16 repeats of the fine layer = 8 of the tyre layer = 57.6 metres.
# Pick the closest common origin for each driving-lane face.
PERIOD = 16


def local_section(section, *, metres_per_tile=3.6, shift_last=True, period=PERIOD, coarse_shift=None):
    """Split only render vertices shared across different whole-tile offsets.

    A per-vertex modulo would interpolate backwards over a seam. All three
    corners of a face instead lose the same integral number of repeats.
    Preserve index order, winding, bounds, tangents, masks and all four U's.
    Asphalt uses the fourth V as a lateral distance instead of a repeating
    layer. Leave it untouched when shift_last is False.
    """
    from cook import arrays
    from elatia_road_shoulder import attrs

    if type(period) is not int or period < 2 or period % 2:
        raise ValueError('The road texture period must cover whole repeats of both layers.')
    records = attrs(section)
    uv = records['uv']
    if uv.shape[1] != 8 or not np.isfinite(uv).all():
        raise ValueError('Expected four finite gravel texture coordinates.')
    _, faces, (start, stride, _) = arrays(section)
    if not faces.size or faces.max() >= len(records) or stride != records.dtype.itemsize:
        raise ValueError('Invalid gravel mesh layout.')
    # Group by distance rather than triangle order. The verge and lane may
    # have different triangulations. Even different groups agree modulo one.
    fine = uv[:, 1]
    groups = np.floor(fine[faces].min(axis=1)/period + .5 + 1.e-10).astype(np.int64)
    if not groups.any() and coarse_shift is None:
        return section, 0
    # One render vertex per (origin, original vertex). Keep a shared fan
    # inside each run. No changes to the original road or collision cache.
    keys = groups[:, None]*len(records) + faces.astype(np.int64)
    unique, inverse = np.unique(keys, return_inverse=True)
    group, source = np.divmod(unique, len(records))
    local = records[source]
    metres = group*period*metres_per_tile
    coarse = np.rint(metres/100) if coarse_shift is None else coarse_shift(metres)
    last = coarse if shift_last else np.zeros_like(coarse)
    shifts = np.column_stack((group*period, group*(period//2), coarse, last))
    local['uv'][:, 1::2] -= shifts
    indices = inverse.reshape(faces.shape).astype('<u4')
    raw = b''.join((section[:start-4], struct.pack('<I', len(local)), local.tobytes(),
                    struct.pack('<I', indices.size), indices.tobytes(), section[-50:]))
    # Read back what the game receives, including both sides of each seam.
    actual = attrs(raw)
    triangles = arrays(raw)[1]
    if not (np.array_equal(source[triangles], faces)
            and np.array_equal(group[triangles], np.broadcast_to(groups[:, None], faces.shape))
            and np.array_equal(actual['uv'][:, ::2], uv[source, ::2])
            and np.allclose(actual['uv'][:, 1::2]+shifts, uv[source, 1::2], atol=1.e-10, rtol=0)):
        raise ValueError('Gravel texture phase or triangle order changed.')
    for field in ('position', 'normal', 'tangent', 'color'):
        if not np.array_equal(actual[field], records[field][source]):
            raise ValueError('Gravel geometry or shading changed.')
    return raw, len(local)-len(np.unique(faces))


def apply(raw, report):
    """Run after width and shoulder generation, before the horizon snapshots."""
    from cook import component
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    # The shoulder can have the same material as the lane. Select by the
    # road writer's section contract, never by shared material references.
    if sha256(parts[0]).hexdigest() != report['road_section_sha256']:
        raise ValueError('Cannot identify the original driving lane.')
    part, splits = local_section(parts[0])
    if part == parts[0]:
        return raw
    parts[0] = part
    changed = [dict(section=0, split_vertices=splits)]
    body = (head + struct.pack('<I', len(parts)) + b''.join(parts) + border
            + box.astype('<f8').tobytes() + struct.pack(f'<I{len(refs)}i', len(refs), *refs) + tail)
    result = rewrite_package(pk, {index: body})
    saved = Package(result)
    _, _, readback, _, bounds, materials, _ = component(saved, True)
    if (readback != parts or materials != refs or not np.array_equal(bounds, box)
            or any(pk.export_bytes(e) != saved.export_bytes(saved.exports[i])
                   for i, e in enumerate(pk.exports) if i != index)):
        raise ValueError('Gravel readback failed or changed a gameplay export.')
    report['gravel_uv'] = dict(version=VERSION, sections=changed, repeats=PERIOD,
                               original_road_sha256=report['road_section_sha256'])
    report['road_section_sha256'] = sha256(parts[0]).hexdigest()
    return result
