"""Short groups of visual tyre impressions on the local gravel road."""
import math
import struct
from functools import lru_cache

import numpy as np

DECALS = '/Game/Environments/RallyShared/DecalMaterialInstances/'
MARK = DECALS+'MI_DirtDecals_GreeceGravelTiremarks_Elatia'
OUTCROP = DECALS+'MI_DirtDecal_EmergingRocks_00'


# Tiny non-colliding pale stones sit *inside* the gravel, in addition to
# the editable outer verge. Never move user objects or widen the lane.
PEBBLES = ('/Game/Props/Rocks/SM_PebblesMerge_02', '/Game/Props/Rocks/SM_PebblesMerge_00')


def road_stones(xyz, triangles, u, length):
    """Thin the fine scatter near wheel paths. Anchor to actual 3D lane triangles."""
    from habitat import noise
    a, b, c = xyz[triangles].transpose(1, 0, 2)
    normal = np.cross(b-a, c-a)
    weights = np.abs(normal[:, 2])
    if (not np.isfinite(weights).all() or weights.sum() <= 0.
            or not np.isfinite(u).all() or u.min() < -1.e-6 or u.max() > 1.+1.e-6):
        raise ValueError('Expected a finite gravel ribbon.')
    rng = np.random.default_rng(551232)
    # Sample by area so that extended outside bends never get bead-like rows.
    count = int(23.5*length)
    face = rng.choice(len(weights), size=count, p=weights/weights.sum())
    s, t = rng.random((2, count))
    r = np.sqrt(s)
    bary = np.stack([1.-r, r*(1.-t), r*t], axis=1)
    pos = np.einsum('ij,ijk->ik', bary, xyz[triangles[face]])
    fraction = np.abs(2*np.sum(u[triangles[face]]*bary, axis=1)-1.)
    shoulder = np.clip((fraction-.36)/.52, 0., 1.)
    patch = noise(pos[:, :2], 3.3, 126) + .65*noise(pos[:, :2], .68, 314)
    keep = rng.random(count) < (.18+.62*shoulder)*np.clip(1.+1.35*patch, .04, 2.2)
    pos = pos[keep]
    up = normal[face[keep]]
    up *= np.sign(up[:, 2:3])/np.linalg.norm(up, axis=1)[:, None]
    angle = rng.uniform(-math.pi, math.pi, len(up))
    along = np.column_stack([np.cos(angle), np.sin(angle), np.zeros(len(up))])
    axes = stone_axes(along, up)
    scale = rng.triangular(.68, 1.08, 1.75, len(up))
    # Occasional coarser pieces at the outside of the wheel paths.
    larger = (fraction[keep] > .68) & (rng.random(len(up)) < .14)
    scale[larger] = rng.uniform(.98, 1.27, larger.sum())
    return pos, axes, scale, larger.astype(int)


def stone_axes(along, up):
    forward = along.copy()
    forward[:, 2] = -np.sum(up[:, :2]*forward[:, :2], axis=1)/up[:, 2]
    forward /= np.linalg.norm(forward, axis=1)[:, None]
    return np.stack([forward, np.cross(up, forward), up], axis=1)


def seat_stones(ground, roots, matrices, positions, mask, shifts, counts):
    """Check one low vertex per stone, keeping the anchor on the fitted ground."""
    indices = np.flatnonzero(mask)
    if not len(indices):
        return
    normal = np.empty((len(indices), 3))
    gap = np.empty(len(indices))
    ground.offsets(positions[indices], gaps=gap, normals=normal)
    inside = np.isfinite(gap) & (normal[:, 2] > .5)
    ids = indices[inside]
    counts['banked_stone_groups'] += int((np.abs(shifts[ids]) > 1.e-9).sum())
    shifts[ids] = -gap[inside]
    scale = np.linalg.norm(matrices[ids, 0, :3], axis=1)
    axes = stone_axes(matrices[ids, 0, :3], normal[inside])
    matrices[ids, :3, :3] = axes*scale[:, None, None]
    counts['stone_groups'] += len(ids)
    counts['unsupported_stones'] += int((~inside).sum())
    # A long scatter can bridge two slopes even when the centre sits exactly
    # on a face. Tighten only those groups that leave a loose stone in the air.
    for step in range(19):
        if not len(ids):
            break
        contact = roots @ matrices[ids, :3, :3] + positions[ids, None, :]
        contact[:, :, 2] += shifts[ids, None]
        gaps = np.empty(contact.shape[:2])
        ground.offsets(contact.reshape(-1, 3), gaps=gaps.ravel())
        miss = (~np.isfinite(gaps) | (gaps > .004)).any(axis=1)
        if step == 0 and miss.any():
            # Fit a plane at the anchor to the actual contacts when the
            # cluster would bridge a crease between two faces.
            affected = ids[miss]
            offsets = roots @ matrices[affected, :3, :3]
            heights = offsets[:, :, 2] - gaps[miss]
            grade = np.einsum('ijk,ik->ij', np.linalg.pinv(offsets[:, :, :2]), heights)
            up = np.column_stack((-grade, np.ones(len(grade))))
            up /= np.linalg.norm(up, axis=1)[:, None]
            use = up[:, 2] > .52
            changed = affected[use]
            if len(changed):
                previous = np.linalg.norm(matrices[changed, 0, :3], axis=1)
                fitted = stone_axes(matrices[changed, 0, :3], up[use])
                matrices[changed, :3, :3] = fitted*previous[:, None, None]
            ids = affected
            counts['stone_groups_refitted'] += len(ids)
            continue
        ids = ids[miss]
        if step == 1:
            counts['stone_groups_narrowed'] += len(ids)
        if step == 6:
            # On a seam the patch can now fit a single face. A plane fitted
            # to its original footprint may point up into the air here.
            tilt = normal[np.searchsorted(indices, ids)]
            size = np.linalg.norm(matrices[ids, 0, :3], axis=1)
            matrices[ids, :3, :3] = stone_axes(matrices[ids, 0, :3], tilt)*size[:, None, None]
            continue
        if step == 18:
            counts['unsupported_stones'] += len(ids)
            break
        matrices[ids, :3, :3] *= .72


def scatter(forward, track, gates, fit, start, progress, *, fresh):
    from cook import arrays, component
    from elatia_road_shoulder import attrs
    from native_foliage import find_instances
    from new_stage_cook import encode_cells
    from stagegen.extract.zen import Package

    lane = component(Package(forward), True)[2][0]
    world, faces, _ = arrays(lane)
    # The bank-only painting path still has the unshifted shoulder fraction.
    lateral = attrs(lane)['uv'][:, 0 if fresh else 2]
    xyz = world/100.-np.asarray(fit['origin_ue_m'])
    pos, axes, scale, species = road_stones(xyz, faces, lateral, gates[-1]-gates[0])
    plants = [dict(id='gravel-stone-'+str(i), mesh=species[i], position=p, axes=axes[i], scale=scale[i])
              for i, p in enumerate(pos)]
    cells, outputs = encode_cells(plants, [dict(path=mesh) for mesh in PEBBLES], fit, track, True,
                                  progress, index_start=start)
    for record, (_, data) in zip(cells, outputs, strict=True):
        pk = Package(data)
        body = pk.export_bytes(pk.exports[1])
        offset, _ = find_instances(body)
        profile = struct.pack('<II', pk.names.index('NoCollision'), 0)
        if body[offset-97:offset-89] != profile:
            raise ValueError('Expected non-colliding gravel scatter.')
        record['road_stones'] = True
    return cells, outputs


def groups_on_road(track, gates):
    """Find approaches to bends, especially after a descent, with quiet gaps."""
    station = np.asarray(track.station)
    width = np.asarray(track.width)
    road = np.asarray(track.points)

    def at(s):
        return np.stack([np.interp(s, station, axis) for axis in road.T], axis=-1)

    start, end = gates[0]+45., gates[-1]-45.
    sample = np.arange(start, end, 4.)
    if not len(sample):
        return
    a, b = at(sample)-at(sample-16), at(sample+16)-at(sample)
    change = np.arctan2(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0], (a[:, :2]*b[:, :2]).sum(axis=1))
    braking = np.tanh(abs(change)*2.3)+np.clip(-a[:, 2]*.09, -.14, .34)
    rng = np.random.default_rng(75408)
    score = braking+rng.uniform(-.2, .2, len(sample))
    centres = []
    for i in np.argsort(-score):
        if score[i] < .28 or len(centres) >= math.ceil((end-start)/325.):
            break
        if all(abs(sample[i]-p) > 128. for p in centres):
            centres.append(sample[i])

    for peak in sorted(centres):
        # Bring the short projections closer together on a tight turn. Ease
        # the two ends of the group out over the underlying gravel.
        load = float(np.clip((abs(np.interp(peak, sample, change))-.18)/.41, 0., 1.))
        s = peak-rng.uniform(14., 25.)+3.*load
        shift = rng.uniform(-.14, .14)
        amount = int(rng.integers(3, 6))
        if load > .55:
            amount += 1
        for slot in range(amount):
            w = float(np.interp(s, station, width))
            # Shorten the patch until its full footprint follows the curve.
            # This also excludes folded hairpins and sharp vertical crests.
            length = rng.uniform(10.8, 14.2)-.8*load
            while length >= 5.:
                probe = s+np.linspace(-.5, .5, 9)*length
                points = at(probe)
                chord = points[-1]-points[0]
                span = np.linalg.norm(chord[:2])
                if span < .78*length:
                    length *= .76
                    continue
                side = np.array([-chord[1], chord[0], 0.])/span
                centre = (points[0]+points[-1])*.5
                offset = (points-centre) @ side
                drift = (offset.min()+offset.max())*.5+shift
                space = (np.interp(probe, station, width)*.5-abs(offset-drift)).min()
                z_error = abs(points[:, 2]-np.linspace(points[0, 2], points[-1, 2], len(probe)))
                if space > min(.38*w, 1.65) and z_error.max() < .23:
                    spread = min(w*rng.uniform(.74, .91), 2*space-.22, 4.75)
                    if spread >= 2.5:
                        # In the installed material the first two decal colour
                        # channels bend the tracks and adjust their prominence.
                        # Measure normal deviation from the chord in track widths.
                        arc = -float(np.mean(offset[3:6]))/spread
                        curve = 1.+10.*math.tanh(2.6*arc)
                        force = .86 + .15*math.sin(slot*math.pi/(amount-1))
                        yield dict(station=float(s), position=centre+side*drift,
                                   material=MARK, curve=curve, force=force, priority=2+slot,
                                   length=float(np.linalg.norm(chord)), width=spread,
                                   heading=math.atan2(chord[1], chord[0]), grade=math.atan2(chord[2], span))
                    break
                length *= .76
            s += max(5., length)*(rng.uniform(.77, .93)-.19*load)


@lru_cache(2)
def _source(material):
    """Resolve just the installed material and component class for this build."""
    from native import add_materials, import_path
    from native_foliage import template
    from project import game
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader

    fs = game()
    if fs.build != '26756580':
        raise ValueError('Unsupported gravel decal layout.')
    cell = Package(fs.read('acr/Content/Levels/GreeceS3Elatia/_Generated_/18WI96FP6G8NG4UZRR6DNDSMM.umap'))
    for e in cell.exports:
        if e.name == 'NewDecalComponent' and e.class_index == 0x6acba4f2688fccc9:
            body = cell.export_bytes(e)
            rd = Reader(body)
            if (rd.header_full() == ([0, 15, 16, 17], []) and import_path(cell, rd.i32()) == MARK
                    and len(body)-rd.p == 80 and body[-8:] == bytes(8)
                    and e.template_index == 0x7c59153890a9c03d):
                source, actor, tail = template()
                saved, refs = add_materials(source, fs, [material])
                return saved, actor, tail, e, refs[material]
    raise ValueError('Cannot resolve the Elatia tyre mark material.')


def projection(payload, component):
    """Validate either Contour gravel layout before lifting or skipping it."""
    from native import import_path
    from stagegen.extract.unversioned import Reader

    body = payload.export_bytes(component)
    reader = Reader(body)
    layout = reader.header_full()
    if (component.name != 'NewDecalComponent' or component.class_index != 0x6acba4f2688fccc9
            or component.template_index != 0x7c59153890a9c03d
            or layout not in (([0, 15, 16, 17], []), ([0, 1, 9, 15, 16, 17], []))
            or len(body)-reader.p != (84 if len(layout[0]) == 4 else 104)
            or body[-8:] != bytes(8)):
        raise ValueError('Unrecognized gravel projection layout.')
    material = import_path(payload, reader.i32())
    if material not in (MARK, OUTCROP):
        raise ValueError('Unrecognized gravel material.')
    return material, np.array(struct.unpack_from('<3d', body, len(body)-80))


def encode(track, gates, fit, start, *, extra=()):
    from itertools import chain
    from native import import_path
    from native_foliage import _cell_package
    from stagegen.build.wp_dup import new_cell_id
    from stagegen.build.writers import _hdr_for
    from zen_dependency_edit import groups

    prefix = 'acr/Content/Levels/'+track.level+'/_Generated_/'
    for i, mark in enumerate(chain(groups_on_road(track, gates), extra)):
        material = mark['material']
        source, actor, tail, component, ref = _source(material)
        position = (mark['position']+fit['origin_ue_m'])*100.
        # X projects down onto the gravel. Y follows the road including grade.
        angles = np.degrees([mark['grade']-math.pi/2, mark['heading'], -math.pi/2])
        scale = (.46, mark['length']/5.12, mark['width']/5.12)
        payload = (_hdr_for([0, 1, 9, 15, 16, 17])
                   +struct.pack('<ii4f9d', ref, mark['priority'], mark['curve'], mark['force'], 1., 1.,
                                *position, *angles, *scale)+bytes(8))
        ident = new_cell_id('ContourGravelMarks', start+i)
        pk = _cell_package(source, actor, tail, track.level, ident, payload, static=component,
                           mesh_ref=ref, component_name='NewDecalComponent')
        saved = pk.exports[1]
        if (saved.class_index != component.class_index or saved.template_index != component.template_index
                or saved.name != 'NewDecalComponent' or pk.export_bytes(saved) != payload
                or import_path(pk, ref) != material or ref not in groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, 1)[2]):
            raise ValueError('Gravel tyre mark failed readback.')
        extent = math.hypot(mark['length'], mark['width'])*50+65.
        row = dict(copy_id=ident, bounds_cm=[(position-extent).tolist(), (position+extent).tolist()],
                   instances=1, hidden_slots=0, bytes=len(pk.d), actor_class='Actor', mesh=material,
                   component='DecalComponent', placement_ids=['gravel-mark-'+str(i)],
                   station_m=round(mark['station'], 2))
        yield row, (prefix+ident+'.umap', pk.d)
