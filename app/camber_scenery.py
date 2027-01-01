'''Move ground anchors by the vertical change of their original road triangle.'''
import struct
from collections import Counter
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from scipy.spatial import cKDTree

from camber_geometry import sections
from cook import arrays
from dressing_native import Decode, SPAWN, replace_unique, world_pose, require
from native_foliage import ROOT, find_instances, _cluster_tree, _instance_box, _box_offsets, _bsb_ok, _fbox_ok
from stagegen.extract.zen import Package


def ground_cover(path, *, forest=False):
    if forest and path.rsplit('/', 1)[-1] in ('SM_WildGrass01', 'SM_Drygrass09', 'SM_Ribwort_01',
                                             'SM_DeadBranchesqjuwd01'):
        return True
    from ground_contact import SUPPORTED_MESHES
    from grass_alignment import SLOPE_ALIGNED_MESHES
    return path in SLOPE_ALIGNED_MESHES or (path in SUPPORTED_MESHES and 'grass' in path.lower())


def gravel_cells(records, *, verge=False):
    """Keep the same active-slot order used for incremental erasing."""
    from greece_soft_fill import PREFIX
    from gravel_marks import PEBBLES
    from ground_contact import VERGE
    stones = (*PEBBLES, '/Game/Props/Rocks/SM_PebblesMerge_01')
    if verge:
        stones = (*stones, *VERGE)
    result = {}
    for record in records:
        if record.get('mesh') not in stones:
            continue
        # A single component can hold both manual and generated patches.
        flags = [p.startswith((PREFIX, 'dune-edge-v2-', 'gravel-stone-'))
                 for p in record['placement_ids']]
        if any(flags):
            result[record['copy_id']] = flags
    return result


def slope_cells(records):
    """Only generated bank tufts can rotate onto a steep Welsh cut."""
    from forest_fill import MARK
    from native_foliage import FOREST_GRASS

    result = {}
    for record in records:
        if record.get('mesh') == FOREST_GRASS:
            flags = [p.startswith(MARK+'slope') for p in record['placement_ids']]
            if any(flags):
                result[record['copy_id']] = flags
    return result


def slope_inventory(audit, prior):
    """Retain the tuft slots when a camber-only build omits the placement list."""
    if 'records' in audit:
        return slope_cells(audit['records'])
    # These indices are relative to active slots, like the original painting.
    # Legacy camber snapshots predate the separate high-bank grass pass.
    result = {}
    for key, (count, slots) in (prior or {}).get('slope_slots', {}).items():
        if (type(count) is not int or not 0 < count <= 65535
                or any(type(i) is not int or not 0 <= i < count for i in slots)
                or slots != sorted(set(slots))):
            raise ValueError('Invalid bank grass slot inventory.')
        flags = np.zeros(count, dtype=bool)
        flags[slots] = True
        result[key] = flags.tolist()
    return result


def seat_cells(forward, records, outputs, progress, *, forest=False, desert=False):
    """Fit new unbanked paintings after overlay generation and dune placement."""
    ids = {r['copy_id'] for r in records if ground_cover(r.get('mesh', ''), forest=forest)}
    from desert_relief import wall_cells
    slopes = slope_cells(records) if forest else {}
    stones = gravel_cells(records, verge=True) if desert else {}
    walls = wall_cells(records) if desert else {}
    ids.update(stones)
    ids.update(walls)
    counts = Counter()
    if ids:
        progress('Checking grass and gravel on the finished road, verges and surrounding terrain.')
        ground = Ground.visible(forward, forward)
        for i, (path, raw, shaders, suffix) in enumerate(outputs):
            cell = path.rsplit('/', 1)[-1].removesuffix('.umap')
            if cell in ids:
                fitted = dress(raw, ground, counts, roots=True, forest=forest,
                               stones=stones.get(cell), wall=walls.get(cell), slope=slopes.get(cell))
                outputs[i] = (path, fitted, shaders, suffix)
                ids.remove(cell)
        if ids or counts['unresolved']:
            raise ValueError('Some grass patches could not be seated on the finished terrain.')
    return dict(counts=dict(counts), contact_version=2)


class Ground:
    def __init__(self, raw, change):
        triangles, heights = [], []
        for part in sections(raw)[:3]:
            xyz, faces, _ = arrays(part)
            xyz = xyz / 100
            ids, ix = change.find(xyz, 1e-6)
            dz = np.zeros(len(xyz))
            dz[ids] = change.heights[ix] - xyz[ids, 2]
            active = faces[(dz[faces] != 0).any(axis=1)]
            triangles.append(xyz[active])
            heights.append(dz[active])
        self._index(np.concatenate(triangles), np.concatenate(heights))

    @classmethod
    def visible(cls, original, fitted):
        """Use the actual painted triangles, including seam splits and filled notches."""
        triangles, shifts = [], []
        parts = sections(original)
        final = parts if original is fitted else sections(fitted)
        # Keep the actual shoulder under both decorative caps. Roots, props
        # and feet follow that shoulder when the bank changes.
        from desert_cuttings import MATERIAL as CUT
        from gravel_banks import MATERIAL as GRAVEL
        if any(name.encode('ascii') in original for name in (GRAVEL, CUT)):
            from cook import component
            from native import import_path
            pk = Package(original)
            refs = component(pk, True)[5]
            for cap in (GRAVEL, CUT):
                if import_path(pk, refs[len(parts)-1]) == cap:
                    parts, final = parts[:-1], final[:-1]
        for before, after in zip(parts, final, strict=True):
            xyz, faces, _ = arrays(before)
            new, topology, _ = arrays(after) if after != before else (xyz, faces, None)
            if not np.array_equal(faces, topology) or not np.array_equal(xyz[:, :2], new[:, :2]):
                raise ValueError('The bank changed the horizontal ground footprint.')
            heights = (new[:, 2] - xyz[:, 2])/100
            triangles.append(xyz[faces]/100)
            shifts.append(heights[faces])
        result = cls.__new__(cls)
        result._index(np.concatenate(triangles), np.concatenate(shifts), whole_route=True)
        return result

    def _index(self, triangles, heights, whole_route=False):
        self.whole_route = whole_route
        self.tri = triangles
        self.dz = heights
        xy = triangles[:, :, :2]
        centre = xy.mean(axis=1)
        radius = np.linalg.norm(xy-centre[:, None], axis=2).max(axis=1) + 1e-7
        active = (heights != 0).any(axis=1)
        self.tree = cKDTree(centre[active])
        self.radius = radius[active].max(initial=0.)
        # One long triangle should not enlarge the search for every root.
        self.buckets = []
        groups = np.ceil(np.log2(np.maximum(1., radius)))
        for group in np.unique(groups):
            indices = np.flatnonzero(groups == group)
            self.buckets.append((cKDTree(centre[indices]), radius[indices].max(), indices))

    def offsets(self, positions, *, gaps=None, normals=None):
        '''Barycentric height difference, choosing the closest deck at a fold.'''
        xyz = np.asarray(positions)
        result = np.zeros(len(xyz))
        if gaps is not None:
            gaps.fill(np.nan)
        if normals is not None:
            normals.fill(0.)
        if not len(xyz):
            return result
        points = cKDTree(xyz[:, :2])
        pairs = []
        for tree, radius, indices in self.buckets:
            hits = points.sparse_distance_matrix(tree, radius, output_type='coo_matrix')
            if hits.nnz:
                pairs.append((hits.row, indices[hits.col]))
        if not pairs:
            return result
        i, j = (np.concatenate(col) for col in zip(*pairs))
        a, b, c = self.tri[j].transpose(1, 0, 2)
        u, v, p = b-a, c-a, xyz[i]-a

        def cross(x, y):
            return x[:, 0]*y[:, 1] - x[:, 1]*y[:, 0]

        area = cross(u, v)
        area[abs(area) < 1e-12] = np.nan
        x, y = cross(p, v)/area, cross(u, p)/area
        valid = (x >= -1e-8) & (y >= -1e-8) & (x+y <= 1+1e-8)
        gap = p[:, 2]-x*u[:, 2]-y*v[:, 2]
        order = np.flatnonzero(valid)
        order = order[np.lexsort((j[order], abs(gap[order])))]
        _, first = np.unique(i[order], return_index=True)
        k = order[first]
        d, e, f = self.dz[j[k]].T
        result[i[k]] = d+x[k]*(e-d)+y[k]*(f-d)
        if normals is not None:
            ab, ac = u[k], v[k]
            ab[:, 2] += e-d
            ac[:, 2] += f-d
            up = np.cross(ab, ac)
            normals[i[k]] = up*(np.sign(up[:, 2])/np.linalg.norm(up, axis=1))[:, None]
        if gaps is not None:
            gaps[i[k]] = gap[k]-result[i[k]]
        return result


def fit_roots(ground, shape, matrices, positions, active, shifts, counts, *, steep=None):
    """Keep each grass pivot at the authored XY and fit its rigid footprint."""
    scale = np.linalg.norm(matrices[:, 0, :3], axis=1)
    reach = shape.radius * scale
    if ground.whole_route:
        near = np.flatnonzero(active)
    else:
        distance, _ = ground.tree.query(positions[:, :2], distance_upper_bound=ground.radius + reach.max())
        near = np.flatnonzero(active & (distance <= ground.radius + reach))
    for start in range(0, len(near), 512):
        ix = near[start:start+512]
        pos = positions[ix]
        axis = matrices[ix, :3, :3].copy()
        roots = shape.roots @ axis + pos[:, None, :]
        gaps = np.empty(roots.shape[:2])
        delta = ground.offsets(roots.reshape(-1, 3), gaps=gaps.ravel()).reshape(gaps.shape)
        touched = (shifts[ix] != 0) | (delta != 0).any(axis=1)
        if ground.whole_route:
            touched[:] = True
        if not touched.any():
            continue
        pivot = np.empty(len(ix))
        ground.offsets(pos, gaps=pivot)
        height = shape.height * scale[ix]
        original = np.nan_to_num(pivot + shifts[ix], nan=0.)
        supported = np.isfinite(gaps)
        top = np.where(supported, gaps, -np.inf).max(axis=1) + shifts[ix]
        # Keep already grounded patches, including normal mesh-specific embed.
        adjust = touched & ((top > .025) | (original < -.22*height) | (original > .02)
                            | ~supported.all(axis=1))
        counts['grass_patches'] += int(touched.sum())
        counts['roots_checked'] += int(supported[touched].sum())
        counts['roots_outside_corridor'] += int((~supported[touched]).sum())
        if not adjust.any():
            continue
        work = np.flatnonzero(adjust)
        selection = ix[work]
        # Estimate the local slope from the actual support points. Ignore
        # missing samples instead of fitting a plane through a zero height.
        valid = supported[work]
        surface = roots[work].copy()
        surface[:, :, 2] -= np.nan_to_num(gaps[work])
        centre = (surface*valid[:, :, None]).sum(axis=1)/np.maximum(1, valid.sum(axis=1))[:, None]
        rel = (surface-centre[:, None, :])*valid[:, :, None]
        slopes = np.einsum('nij,nj->ni', np.linalg.pinv(rel[:, :, :2]), rel[:, :, 2])
        # The ordinary root limit can shrink each patch to a speck on
        # a cut steeper than 55 degrees. Only the upslope grass generated
        # for these faces may follow the tangent up to 75 degrees.
        angle = 55 if steep is None else np.where(steep[selection], 75, 55)
        slopes /= np.maximum(1., np.linalg.norm(slopes, axis=1)/np.tan(np.deg2rad(angle)))[:, None]
        heading = axis[work, 0, :2]
        front = np.column_stack((heading, (slopes*heading).sum(axis=1)))
        up = np.column_stack((-slopes, np.ones(len(work))))
        front /= np.linalg.norm(front, axis=1)[:, None]
        up /= np.linalg.norm(up, axis=1)[:, None]
        tilted = np.stack((front, np.cross(up, front), up), axis=1)*scale[selection, None, None]
        base = shifts[selection] - original[work]
        # Resolve sharp kinks locally. Only a patch that still projects above
        # the ground after tilting can take a smaller uniform scale.
        pending = np.arange(len(work))
        for iteration in range(21):
            ids = selection[pending]
            pose = tilted[pending]*(.75**iteration)
            samples = shape.roots @ pose + positions[ids, None, :]
            gap = np.empty(samples.shape[:2])
            ground.offsets(samples.reshape(-1, 3), gaps=gap.ravel())
            peak = np.where(np.isfinite(gap), gap, -np.inf).max(axis=1) + base[pending]
            # At a sharp crease the remaining patch may itself be short.
            # Bound the seating depth by the final height, even after a resize.
            final_height = height[work[pending]]*(.75**iteration)
            embed = np.minimum(np.clip(peak-.012, .002, .019), .2*final_height)
            if steep is not None:
                # On a convex bank a broad tuft can straddle two different
                # slopes. Seat it a little deeper before shrinking it. Keep
                # the pivot and median root depth bounded by its final size.
                crest = steep[ids] & (peak-embed > .029) & np.isfinite(gap).all(axis=1)
                if crest.any():
                    limit = np.minimum(.14, .14*final_height[crest])
                    middle = np.median(gap[crest], axis=1) + base[pending[crest]]
                    limit = np.minimum(limit, middle+.22*final_height[crest])
                    embed[crest] = np.maximum(embed[crest], np.minimum(limit, peak[crest]-.012))
            good = (peak-embed <= .029) & np.isfinite(gap).all(axis=1)
            if iteration == 20:
                counts['unresolved'] += int((~good).sum())
            matrices[ids[good], :3, :3] = pose[good]
            shifts[ids[good]] = (base[pending]-embed)[good]
            counts['reseated'] += int(good.sum())
            if iteration:
                counts['resized'] += int(good.sum())
                counts['scale_step_'+str(iteration)] += int(good.sum())
            pending = pending[~good]
            if not len(pending):
                break


def foliage(body, ground, counts, shape=None, mesh=None, *, stones=None, slope=None):
    off, count = find_instances(body)
    buf = bytearray(body)
    matrices = np.frombuffer(buf, '<f8', count*16, off).reshape(count, 4, 4)
    points = matrices[:, 3, :3]
    active = np.any(matrices[:, :3, :3], axis=(1, 2))
    positions = (points+ROOT)/100
    dz = ground.offsets(positions)
    dz[~active] = 0
    changes = np.zeros((count, 3))
    if (stones is not None or shape is not None) and count:
        prior = matrices[:, :3, :3].copy()
        if stones is not None:
            from gravel_marks import seat_stones
            from ground_contact import VERGE, stone_contacts
            mask = active.copy()
            mask[active] = np.fromiter(stones, bool, count=int(active.sum()))
            fitted = Counter() if mesh in VERGE else counts
            seat_stones(ground, stone_contacts(mesh), matrices, positions, mask, dz, fitted)
            if fitted is not counts:
                for name, total in fitted.items():
                    counts['verge_'+name] += total
        else:
            steep = None
            if slope is not None:
                steep = active.copy()
                steep[active] = np.fromiter(slope, bool, count=int(active.sum()))
            fit_roots(ground, shape, matrices, positions, active, dz, counts, steep=steep)
        if not np.array_equal(prior, matrices[:, :3, :3]):
            from native_foliage import mesh_corners
            from instance_bounds import mesh_cache
            from mesh_bounds import envelope
            shape_bounds = envelope(mesh)
            corners = (shape_bounds.corners if shape_bounds.payload == body[mesh_cache(body, count)]
                       else mesh_corners(mesh))
            changes = np.max(np.abs(corners @ (matrices[:, :3, :3]-prior)), axis=1)
    dz *= 100
    if not dz.any() and not changes.any():
        return body
    cached = _instance_box(body, off-8, points)
    tree = _cluster_tree(body, off+128*count, count)
    require(cached is not None and tree is not None, 'foliage bounds')
    points[:, 2] += dz
    low = -changes
    high = changes.copy()
    low[:, 2] += dz
    high[:, 2] += dz
    from instance_bounds import move
    move(buf, tree, matrices, low, high, mesh, cached)
    lo, hi = cached
    shift = (low.min(axis=0)+high.max(axis=0))/2
    growth = (high.max(axis=0)-low.min(axis=0))/2
    patched = 0
    for at in _box_offsets(body, off-8, lo, hi, 1.):
        if _fbox_ok(body, at):
            struct.pack_into('<6d', buf, at, *(lo+shift-growth), *(hi+shift+growth))
            patched += 1
    extent = (hi-lo)/2
    for origin in (np.zeros(3), ROOT):
        centre = (lo+hi)/2 + origin
        for at in _box_offsets(body, off-8, centre, extent, 2.):
            if _bsb_ok(body, at):
                struct.pack_into('<7d', buf, at, *(centre+shift), *(extent+growth), np.linalg.norm(extent+growth))
                patched += 1
    require(patched, 'foliage culling bounds')
    counts['instances'] += int(np.count_nonzero((dz != 0) | changes.any(axis=1)))
    return bytes(buf)


def dress(raw, ground, counts, *, roots=False, forest=False, stones=None, wall=None, slope=None):
    pk = Package(raw)
    dec = Decode(pk)
    out = bytearray(raw)

    def write(entry, body):
        require(len(body) == entry.serial_size, 'scenery payload size')
        out[entry.data_offset:entry.data_offset+len(body)] = body

    def lift(point):
        return ground.offsets([point])[0]*100

    if len(pk.exports) >= 48 and pk.exports[1].name.startswith('HISM_'):
        from native_foliage import groups
        from native import import_path
        from desert_cells import active_components
        flags = iter(stones) if stones is not None else None
        tufts = iter(slope) if slope is not None else None
        for i in active_components(pk):
            e = pk.exports[i]
            refs = groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, i)[2]
            paths = [import_path(pk, r) for r in refs if r < 0 and pk.imports[-r-1] >> 62 == 2]
            meshes = [p for p in paths if p.rsplit('/',1)[-1].startswith(('SM_', 'Fern_'))]
            mesh = meshes[0] if len(meshes)==1 else None
            shape = None
            if roots and mesh and ground_cover(mesh, forest=forest):
                from ground_contact import footprint
                shape = footprint(mesh)
            if flags is not None:
                from ground_contact import VERGE
                require(mesh and (mesh in VERGE or mesh.rsplit('/', 1)[-1].startswith('SM_PebblesMerge_')),
                        'gravel scatter mesh')
            if tufts is not None:
                from native_foliage import FOREST_GRASS
                require(mesh == FOREST_GRASS and shape is not None, 'Welsh slope grass')
            write(e, foliage(pk.export_bytes(e), ground, counts, shape, mesh, stones=flags, slope=tufts))
        require(tufts is None or next(tufts, None) is None, 'Welsh slope grass inventory')
        require(flags is None or next(flags, None) is None, 'gravel placement inventory')
        return bytes(out)

    tape = any(e.name == 'Tape' for e in pk.exports)
    supports = {}
    if tape:
        root_entry = pk.exports[12]
        require(root_entry.name == 'Root', 'tape anchor')
        root = dec.read(root_entry, 'SceneComponent')
        anchor = np.asarray(root['RelativeLocation'])
        base_shift = lift(anchor/100)
        if base_shift:
            write(root_entry, replace_unique(pk.export_bytes(root_entry), anchor, anchor+[0, 0, base_shift]))
    contacts = False
    for index, e in enumerate(pk.exports):
        block = pk.export_bytes(e)
        if e.name.startswith(SPAWN+'_'):
            actor = dec.read(e, SPAWN)
            root = actor['RootComponent']
            pose = dec.read(dec.child(e, root, 'Root'), 'SceneComponent')
            refs = actor.get('InstanceComponents', [])
            for j, member in enumerate(actor['BakedSpawnData']['Elements']):
                tr = member['Transform']
                pos, rot = world_pose(pose, tr['Translation'])
                dz = lift(pos)
                if dz:
                    local = tr['Translation'] + rot.inv().apply([0., 0., dz])
                    block = replace_unique(block, tr['Rotation']+tr['Translation'], [*tr['Rotation'], *local])
                    if refs:
                        from spectator_contact import _box
                        box = dec.child(e, refs[j], f'SpectatorContact_{j}')
                        write(box, _box(root, local))
                        contacts = True
                    counts['spectators'] += 1
            write(e, block)
        elif index == 1 and len(pk.exports) == 48 and e.name == 'NewDecalComponent':
            from gravel_marks import projection
            _, xyz = projection(pk, e)
            dz = lift(xyz/100)
            if dz:
                write(e, replace_unique(block, xyz, xyz+[0, 0, dz]))
                counts['projections'] += 1
        elif e.name in ('BodySkeletalMesh', 'StaticMeshComponent0'):
            if len(pk.exports) == 48 and index == 1 and e.name == 'StaticMeshComponent0':
                from stagegen.extract.unversioned import Reader
                from stagegen.build.level import TAILS
                # Route-resident background pieces are outside the banked
                # road. Their LODs can carry variable-length vertex paint.
                if Reader(block).header_full() == ([4, 142, 163, 164, 165], [82, 87]):
                    return raw
                offset = len(block)-len(TAILS[163])-72
                xyz = np.array(struct.unpack_from('<3d', block, offset))
                if wall:
                    from desert_relief import settle_wall
                    from replay_scenery import _static
                    pos, axes = _static(pk, index, np.zeros(3))
                    dz = settle_wall(wall, ground, pos, axes)*100
                    counts['rock_faces_checked'] += 1
                    counts['rock_faces_lowered'] += int(dz < 0.)
                else:
                    dz = lift(xyz/100)
                if dz:
                    write(e, replace_unique(block, xyz, xyz+[0, 0, dz]))
                    counts['structures'] += 1
                return bytes(out)
            # The sequence gantry is attached at the protected timing gate.
            if pk.exports[e.outer].name.startswith('BC_GantryWales_C_'):
                continue
            cls = 'StaticMeshComponent' if e.name == 'StaticMeshComponent0' else 'CrowdSkeletalMeshComponent'
            pose = dec.read(e, cls)
            if 'RelativeLocation' not in pose:
                continue
            xyz = np.asarray(pose['RelativeLocation'])
            if tape:
                require(pose['AttachParent'] == 13, 'tape parent')
                pos, rot = world_pose(root, xyz)
                dz = lift(pos)
                supports[index+1] = dz
                delta = rot.inv().apply([0., 0., dz-base_shift])
            elif pose.get('AttachParent'):
                continue
            else:
                dz = lift(xyz/100)
                delta = [0, 0, dz]
            if np.any(delta):
                write(e, replace_unique(block, xyz, xyz+delta))
            if dz:
                counts['posts' if tape else 'actors'] += 1

    if tape:
        for e in pk.exports:
            if e.name != 'Tape':
                continue
            data = dec.read(e, 'TapeComponent')
            end, = [i+1 for i, entry in enumerate(pk.exports) if entry.outer == data['AttachEndToActor']-1
                    and entry.name == data['AttachEndToPathToComponent']]
            delta = supports[end]-supports[data['AttachParent']]
            if delta:
                curve = np.array(data['InitialParticlesPositions'], dtype='<f4')
                new = curve.copy()
                new[:, 2] += np.linspace(0, delta, len(new))
                block = pk.export_bytes(e)
                old = struct.pack('<f', data['TapeLength'])
                require(block.count(curve.tobytes()) == block.count(old) == 1, 'tape span')
                block = block.replace(curve.tobytes(), new.tobytes())
                write(e, block.replace(old, struct.pack('<f', np.linalg.norm(new[-1]))))
                counts['spans'] += 1
        after = Decode(Package(bytes(out)))
        for e in after.pkg.exports:
            if e.name == 'Tape':
                after.tape(e)
    if contacts:
        from spectator_contact import verify_boxes
        verify_boxes(Package(bytes(out)))
    return bytes(out)


def transfer(parent, directory, change, clone_paint, *, visible=None):
    """Save only affected original cells. Every subsequent pass starts from them."""
    from contextlib import ExitStack
    from deployment import digest
    from horizon import FOREST_PRESET
    forest = (parent.audit.get('horizon') or {}).get('preset') == FOREST_PRESET
    stones, walls, slopes = {}, {}, {}
    prior = parent.audit.get('camber', {}).get('scenery')
    if forest:
        slopes = slope_inventory(parent.audit, prior)
    if visible is not None and 'rock_faces_m' in (parent.audit.get('horizon') or {}):
        from desert_relief import wall_cells
        walls = wall_cells(parent.audit['course_cells'])
    if visible is not None and 'road_stones' in (parent.audit.get('horizon') or {}):
        stones = gravel_cells([*parent.audit['records'], *parent.audit['course_cells']],
                              verge=bool(parent.audit['horizon'].get('verge_contact')))
    counts = Counter()
    ground = None
    if visible is not None:
        ground = Ground.visible(*visible)
    elif change:
        _, raw = parent.original('world', parent.forward, parent.archive('world'))
        ground = Ground(raw, change)
    target = directory/'original-scenery.zip'
    with ExitStack() as stack:
        previous = {}
        if prior:
            source = parent.source/target.name
            if digest(source) != prior['sha256']:
                raise ValueError('The original scenery backup changed.')
            archive = stack.enter_context(ZipFile(source))
            previous = {item.filename: item for item in archive.infolist()}
        backup = stack.enter_context(ZipFile(target, 'x', ZIP_DEFLATED, compresslevel=1))

        def patch(path, data):
            if path in previous:
                data = archive.read(previous.pop(path))
            if ground is None or '/_Generated_/' not in path or not path.endswith('.umap'):
                return data
            key = path.rsplit('/', 1)[-1][:-5]
            result = dress(data, ground, counts, roots=visible is not None, forest=forest,
                           stones=stones.get(key), wall=walls.get(key),
                           slope=slopes.get(key) if visible is not None else None)
            if result != data:
                backup.writestr(path, data)
                counts['cells'] += 1
            return result

        chunks = clone_paint(patch)
        if counts['unresolved']:
            raise ValueError('Some grass patches could not be seated on the finished terrain.')
        if previous:
            raise ValueError('Original scenery does not match the installed stage.')
    report = dict(sha256=digest(target), counts=dict(counts), contact_version=2 if visible else 1)
    if slopes:
        report['slope_slots'] = {key: [len(flags), np.flatnonzero(flags).tolist()]
                                 for key, flags in slopes.items()}
    return chunks, report
