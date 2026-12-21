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
        self.tri = np.concatenate(triangles)
        self.dz = np.concatenate(heights)
        xy = self.tri[:, :, :2]
        centre = xy.mean(axis=1)
        self.radius = np.linalg.norm(xy-centre[:, None], axis=2).max() + 1e-7
        self.tree = cKDTree(centre)

    def offsets(self, positions):
        '''Barycentric height difference, choosing the closest deck at a fold.'''
        xyz = np.asarray(positions)
        result = np.zeros(len(xyz))
        hits = self.tree.query_ball_point(xyz[:, :2], self.radius)
        sizes = np.array([len(h) for h in hits])
        if not sizes.any():
            return result
        i = np.repeat(np.arange(len(xyz)), sizes)
        j = np.concatenate(hits).astype(int)
        a, b, c = self.tri[j].transpose(1, 0, 2)
        u, v, p = b-a, c-a, xyz[i]-a

        def cross(x, y):
            return x[:, 0]*y[:, 1] - x[:, 1]*y[:, 0]

        area = cross(u, v)
        area[abs(area) < 1e-12] = np.nan
        x, y = cross(p, v)/area, cross(u, p)/area
        valid = (x >= -1e-8) & (y >= -1e-8) & (x+y <= 1+1e-8)
        gap = abs(p[:, 2]-x*u[:, 2]-y*v[:, 2])
        order = np.flatnonzero(valid)
        order = order[np.argsort(gap[order])]
        _, first = np.unique(i[order], return_index=True)
        k = order[first]
        d, e, f = self.dz[j[k]].T
        result[i[k]] = d+x[k]*(e-d)+y[k]*(f-d)
        return result


def foliage(body, ground, counts):
    off, count = find_instances(body)
    buf = bytearray(body)
    matrices = np.frombuffer(buf, '<f8', count*16, off).reshape(count, 4, 4)
    points = matrices[:, 3, :3]
    active = np.any(matrices[:, :3, :3], axis=(1, 2))
    dz = ground.offsets((points+ROOT)/100)*100
    dz[~active] = 0
    if not dz.any():
        return body
    cached = _instance_box(body, off-8, points)
    tree = _cluster_tree(body, off+128*count, count)
    require(cached is not None and tree is not None, 'foliage bounds')
    points[:, 2] += dz
    # Keep conservative culling bounds for every original mesh and cluster.
    for n in range(tree[1]):
        at = tree[0]+64*n
        first, last = struct.unpack_from('<ii', body, at+32)
        shifts = dz[first:last+1]
        for offset, delta in ((at+8, shifts.min()), (at+24, shifts.max())):
            struct.pack_into('<f', buf, offset, struct.unpack_from('<f', body, offset)[0]+delta)
    lo, hi = cached
    shift = np.array([0., 0., (dz.min()+dz.max())/2])
    growth = np.array([0., 0., np.ptp(dz)/2])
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
    counts['instances'] += int(np.count_nonzero(dz))
    return bytes(buf)


def dress(raw, ground, counts):
    pk = Package(raw)
    dec = Decode(pk)
    out = bytearray(raw)

    def write(entry, body):
        require(len(body) == entry.serial_size, 'scenery payload size')
        out[entry.data_offset:entry.data_offset+len(body)] = body

    def lift(point):
        return ground.offsets([point])[0]*100

    if len(pk.exports) == 48 and pk.exports[1].name.startswith('HISM_'):
        e = pk.exports[1]
        write(e, foliage(pk.export_bytes(e), ground, counts))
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
        elif e.name in ('BodySkeletalMesh', 'StaticMeshComponent0'):
            if len(pk.exports) == 48 and index == 1 and e.name == 'StaticMeshComponent0':
                from stagegen.build.level import TAILS
                offset = len(block)-len(TAILS[163])-72
                xyz = np.array(struct.unpack_from('<3d', block, offset))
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


def transfer(parent, directory, change, clone_paint):
    """Save only affected original cells. Every subsequent pass starts from them."""
    from contextlib import ExitStack
    from deployment import digest
    prior = parent.audit.get('camber', {}).get('scenery')
    counts = Counter()
    ground = None
    if change:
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
            result = dress(data, ground, counts)
            if result != data:
                backup.writestr(path, data)
                counts['cells'] += 1
            return result

        chunks = clone_paint(patch)
        if previous:
            raise ValueError('Original scenery does not match the installed stage.')
    return chunks, dict(sha256=digest(target), counts=dict(counts))
