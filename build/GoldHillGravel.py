"""Prepare a reversible, paint-only gravel seam trial on the short Gold Hill copy."""
import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
import sys
import uuid

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
import project  # Configure the bundled stage engine before importing its readers.
import camber
from cook import arrays, component
from elatia_road_shoulder import attrs
from gravel_uv import local_section
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.zen import Package

STAGE = 'lidar-8c25e502748d'
VERSION = 'gold-hill-edge-2'
# Synthetic tests only. Never add the long-distance stress offset to a drive.
OFFSET = np.array([2000., 1000., 72., 72.])


def require(ok, message):
    if not ok:
        raise ValueError(message)


def advance(section, offset):
    data = bytearray(section)
    attrs(data)['uv'][:, 1::2] += offset
    return bytes(data)


def half(values):
    return values.astype('<f2').astype('<f8')


def seam(lane, shoulder):
    """Match actual shared edges and compare both endpoints in triangle order."""
    left, right = attrs(lane), attrs(shoulder)
    distance, _ = cKDTree(left['position']).query(right['position'])
    # Repeated lane vertices at UV splits share a position but may use
    # different tile origins. Use the triangle that owns the edge.
    def point(x):
        return tuple(x.round(5))

    pairs = {}
    for section, records, sign in ((lane, left, 0), (shoulder, right, 1)):
        for face in arrays(section)[1]:
            for i, j in zip(face, np.roll(face, -1)):
                a, b = point(records['position'][i]), point(records['position'][j])
                key, edge = ((a, b), [i, j]) if a < b else ((b, a), [j, i])
                pairs.setdefault(key, [[], []])[sign].append(edge)
    joins = [(a[0], b[0]) for a, b in pairs.values() if len(a) == len(b) == 1]
    require(joins, 'No shared lane edges.')
    require(len(joins) == 2*(len(np.unique(left['position'], axis=0))//7-1),
            'Unexpected lane edge count.')
    a, b = np.array(joins).transpose(1, 0, 2)
    require(set(b.ravel()) == set(np.flatnonzero(distance < 1.e-4)), 'Incomplete seam.')
    for name in ('position', 'normal', 'tangent', 'color'):
        require(np.allclose(left[name][a], right[name][b], atol=1.e-6, rtol=0),
                'Different edge ' + name)
    delta = half(left['uv'][a]) - half(right['uv'][b])
    # A common integer shift at BOTH ends is invisible along the whole edge.
    error = abs(delta - np.rint(delta.mean(axis=1, keepdims=True)))
    return dict(edges=len(joins), max_repeat_error=float(error.max()))


def local_strip(section):
    """Keep the low-frequency layers in their original frame near the start."""
    raw, splits = local_section(section)
    old = attrs(section)['uv']
    # For example, 0.3 has finer half steps than 0.3 - 1. Keep both
    # low-frequency channels unshifted when the whole trial is near zero.
    if np.max(abs(old[:, 5::2])) < 2.:
        buf = bytearray(raw)
        attrs(buf)['uv'][arrays(buf)[1], 5::2] = old[arrays(section)[1], 5::2]
        raw = bytes(buf)
    return raw, splits


def trial(lane, shoulder, trim, offset):
    """Use the lane's tile origins along the join. Keep the outer strip fixed."""
    base = [advance(part, offset) for part in (lane, shoulder, trim)]
    before = seam(local_section(base[0])[0], base[1])
    road, splits = local_strip(base[0])
    source = attrs(base[1])
    distance, _ = cKDTree(attrs(base[0])['position']).query(source['position'])
    inner = distance < 1.e-4
    trim_distance, _ = cKDTree(attrs(base[2])['position']).query(source['position'])
    require(not np.any(inner & (trim_distance < 1.e-4)), 'No space between the lane and trim.')
    # Pick each face's origin BEFORE rounding. Round only the off-lane end
    # in the old coordinate space, so its effective V still meets the old
    # shoulder and fade. No extra full-detail band is carried across them.
    packed, shoulder_splits = local_strip(base[1])
    data = bytearray(packed)
    local = attrs(data)
    original_faces, faces = arrays(base[1])[1], arrays(data)[1]
    ids = np.full(len(local), -1, dtype=int)
    ids[faces] = original_faces
    require((ids >= 0).all() and np.array_equal(ids[faces], original_faces), 'Invalid strip fan.')
    orig = source['uv'][ids, 1::2]
    values = local['uv'][:, 1::2]
    shift = np.rint(orig - values)
    outer = ~inner[ids]
    shifted = outer[:, None] & (shift != 0)
    values[shifted] = half(orig[shifted]) - shift[shifted]
    require(np.array_equal(half(values[outer]) + shift[outer], half(orig[outer])),
            'The simulated outer texture changed.')
    fixed = bytes(data)
    after = seam(road, fixed)
    require(after['max_repeat_error'] == 0, 'Lane and shoulder sampling diverged.')
    # The outer end must still meet the adjacent trim with the same
    # longitudinal phase, even at duplicated shoulder vertices.
    dist, closest = cKDTree(attrs(base[2])['position']).query(local['position'])
    joint = dist < 1.e-4
    diff = half(values[joint]) - half(attrs(base[2])['uv'][closest[joint], 1::2])
    require(joint.any() and np.array_equal(diff, np.rint(diff)), 'Disconnected trim.')
    for src, dst in ((lane, road), (shoulder, fixed), (trim, base[2])):
        old, new = (attrs(s)[arrays(s)[1]] for s in (src, dst))
        for field in ('position', 'normal', 'tangent', 'color'):
            require(np.array_equal(old[field], new[field]), 'Changed ' + field)
        require(np.array_equal(old['uv'][..., ::2], new['uv'][..., ::2]), 'Width or fade changed.')
    return [road, fixed, base[2]], dict(before=before, after=after, shift=offset.tolist(),
                                        lane_splits=splits, shoulder_splits=shoulder_splits,
                                        fixed_outer_vertices=int(outer.sum()))


def natural_bands(lane, shoulder, trim):
    """Use the original shoulder strip. Give the entire verge a continuous mask."""
    from continuous_ground import _section

    a, b, c = map(attrs, (lane, shoulder, trim))
    distance, _ = cKDTree(a['position'][:, :2]).query(b['position'][:, :2])
    faces = arrays(shoulder)[1]
    strip = (distance[faces] < .001).any(axis=1)
    outside = np.unique(faces[strip])
    rim = outside[distance[outside] > .001]
    require(len(rim) == 2*(len(a)//7) and np.allclose(distance[rim], 90., atol=.001),
            'Expected the original 90 cm shoulders on both sides.')

    # The previous face test assigned entire verge triangles to solid gravel
    # whenever all three corners had zero blend. It could jump by a whole
    # survey column. Change the material on those triangles without moving them.
    verge = np.concatenate((c, b))
    boundary = np.vstack((arrays(trim)[1], faces[~strip]+len(c)))
    uv = verge['uv']
    uv[len(c):, 0] = 0.
    # Group by the unwrapped survey station and side. A duplicated corner
    # must have the same mask even across a split between original sections.
    rows = {}
    for i in np.unique(boundary):
        rows.setdefault((uv[i, 1], uv[i, 2] < .5), []).append(i)
    require(len(rows) == len(rim), 'Unexpected verge rows.')
    for indices in rows.values():
        # U1 encodes the lateral position, with 0 and 1 at the lane edges.
        column = np.round(abs(uv[indices, 2] - .5), 6)
        positions = np.unique(column)
        require(len(positions) >= 3, 'Incomplete natural blend.')
        groups = [np.array(indices)[column == pos] for pos in positions]
        uv[groups[0], 0] = 0.
        # Ease into the authored ramp over two equal-spaced survey cells.
        # Its middle, outer fade and soil boundary retain their original mask.
        require(abs(positions[1] - (positions[0]+positions[2])/2) < 1.e-5,
                'Uneven verge samples.')
        uv[groups[1], 0] = uv[groups[2][0], 0]*.25
        ramp = [uv[g[0], 0] for g in groups]
        require(ramp[2] > 0 and np.all(np.diff(ramp) >= 0) and max(ramp) <= 1,
                'Invalid roadside ramp.')
    # Match the trim material at U=0 modulo a repeat at the outer rim.
    # Leave every lateral lane coordinate and tyre track untouched.
    gravel = b.copy()
    gravel['uv'][rim, 0] = np.rint(gravel['uv'][rim, 0])
    solid = _section(gravel, faces[strip])
    fade = _section(verge, boundary)
    require(np.all(np.ptp(attrs(fade)['uv'][arrays(fade)[1], 0], axis=1) > 0),
            'Flat mask triangle in the Gold Hill fade.')
    return solid, fade, int((~strip).sum())


def patch(raw, ground):
    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    require(len(parts) == 4 and refs[0] == refs[1] != refs[2] and
            sha256(parts[0]).hexdigest() == ground['road_section_sha256'] and
            ground['transition']['triangles'] == dict(road=len(arrays(parts[1])[1]),
                                                      trim=len(arrays(parts[2])[1])),
            'Expected the original Gold Hill lane, shoulder, trim and dunes.')
    solid, fade, moved = natural_bands(*parts[:3])
    parts[:3], evidence = trial(parts[0], solid, fade, np.zeros(4))
    for part in parts[:3]:
        coords = half(attrs(part)['uv'][:, 1::2])[arrays(part)[1]]
        require(np.all(np.ptp(coords, axis=1) > 0), 'Collapsed longitudinal texture detail.')
    body = (head + struct.pack('<I', len(parts)) + b''.join(parts) + border
            + box.astype('<f8').tobytes() + struct.pack(f'<I{len(refs)}i', len(refs), *refs) + tail)
    out = rewrite_package(pk, {index: body})
    saved = Package(out)
    _, _, found, _, bounds, materials, _ = component(saved, True)
    require(found == parts and refs == materials and np.array_equal(box, bounds) and
            len(pk.exports) == len(saved.exports) and
            all(pk.export_bytes(e) == saved.export_bytes(saved.exports[i])
                for i, e in enumerate(pk.exports) if i != index), 'Changed unrelated data.')
    ground['road_section_sha256'] = sha256(parts[0]).hexdigest()
    ground['transition'].update(driving_section_unchanged=False, driving_geometry_unchanged=True)
    ground['transition']['triangles'] = dict(road=len(arrays(solid)[1]), trim=len(arrays(fade)[1]))
    ground['gravel_uv'] = dict(version=VERSION, sections=[dict(section=i) for i in range(3)],
                               restored_verge_faces=moved, shoulder_m=.9, **evidence)
    return out


def original(parent):
    """Rebuild a rejected trial only from the verified pre-trial painting."""
    from new_stage_install import _container, EXTENSIONS
    from painter import read
    from deployment import digest
    from scene import fingerprint

    previous = parent.audit.get('trial_parent')
    if previous is None:
        return parent.audit, parent.archive('paint')
    require(parent.audit['ground_style']['gravel_uv']['version'] == 'gold-hill-edge-1',
            'Expected the first edge trial.')
    plan = read(parent.source/'install-plan.json')
    prior = Path(plan['previous_metadata']['registration']['source']).resolve()
    require(prior.parent == parent.source.parent, 'Unexpected source directory.')
    old = read(prior/'install-plan.json')
    require(old['plan_id'] == previous['plan'] == fingerprint(
        {k:v for k,v in old.items() if k != 'plan_id'})[:16]
        and old['stage'] == STAGE and digest(prior/'audit.json') == old['audit_sha256'],
        'Original Gold Hill audit changed.')
    audit = read(prior/'audit.json')
    stem = next(s for s,r in audit['container_roles'].items() if r == 'paint')
    folder = parent.source/'backup'
    for ext in EXTENSIONS:
        name = stem+ext
        require(digest(folder/name) == plan['actions']['remove'][name]['sha256']
                == audit['file_hashes'][name], 'Original Gold Hill painting changed.')
    return audit, _container(folder/(stem+'.utoc'))


def prepare(expected):
    import new_stage_install as installer
    from build_modes import next_stem
    from deployment import digest
    from painter import DATA, packed
    from stage_version import verify_active

    parent = camber.Installed(STAGE)
    origin = verify_active(STAGE)
    require(parent.plan_id == origin['plan_id'] == expected and origin['menu_provider']
            and parent.audit['game_build'] == project.game().build
            and abs(parent.gates[-1] - parent.gates[0] - 69.155) < .001
            and 'camber' not in parent.audit and not parent.draft()['edits'],
            'Expected the managed 69 m Gold Hill trial and no pending bank edits.')
    parent.verify_install(expected)
    old = parent.archive('paint')
    prior = parent.audit
    baseline, source = original(parent)
    require('gravel_uv' not in baseline['ground_style'] and baseline['revision'] == prior['revision']
            and baseline['project_sha256'] == prior['project_sha256'], 'Unexpected baseline.')
    ground = copy.deepcopy(baseline['ground_style'])
    raw = source.read(parent.forward)
    fixed = patch(raw, ground)
    directory = DATA/'builds'/(STAGE+'-'+uuid.uuid4().hex)
    directory.mkdir()
    shutil.copyfile(parent.source/'project.trackpaint.json', directory/'project.trackpaint.json')
    world, paint, new = parent.stems['world'], parent.stems['paint'], next_stem(STAGE)
    for ext in installer.EXTENSIONS:
        shutil.copyfile(parent.mods/(world+ext), directory/(world+ext))
    chunks = camber.clone(old, directory/new, parent.mods/(paint+'.pak'),
                          prior['container_chunks'][paint], {parent.forward: fixed})
    require([path for path, value in chunks.items()
             if value != prior['container_chunks'][paint][path]] == [parent.forward],
            'Unexpected changed packages in the painting.')
    files = {stem+ext: digest(directory/(stem+ext))
             for stem in (world, new) for ext in installer.EXTENSIONS}
    audit = {key:prior[key] for key in (
        'stage', 'new_stage', 'level', 'revision', 'project_sha256', 'game_build',
        'representation', 'timing_gates_m', 'painted_instances', 'road_appearance',
        'horizon', 'title', 'reverse', 'replay_cameras', 'ground_contact') if key in prior}
    audit.update(container_roles={world:'world', new:'paint'},
                 container_chunks={world:prior['container_chunks'][world], new:chunks},
                 ground_style=ground, writers=dict(prior['writers'], gravel_uv=VERSION),
                 road_appearance=[ground['transition']],
                 providers=[], menu_tables_changed=0, files=list(files), file_hashes=files,
                 trial_parent=dict(plan=expected, content=origin['version']['content']))
    (directory/'audit.json').write_bytes(packed(audit))
    plan = installer.prepare(directory)
    for action, stem in [('remove', paint), ('install', new)]:
        require(set(plan['actions'][action]) == {stem+ext for ext in installer.EXTENSIONS},
                'This experiment only replaces the Gold Hill painting.')
    return dict(file=str(directory/'install-plan.json'), stage=STAGE, plan_id=plan['plan_id'],
                destination=plan['destination'], actions=plan['actions'], menu=plan['menu_tables_changed'],
                content=plan['stage_version']['content'], checks=ground['gravel_uv'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent-plan', required=True)
    print(json.dumps(prepare(parser.parse_args().parent_plan), indent=2))
