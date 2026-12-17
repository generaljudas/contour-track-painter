"""Add local, query-only ACR respawn volumes to baked crowd spawners."""
import struct

import numpy as np

from dressing_native import Decode, SPAWN, require, world_pose
from stagegen.build.writers import _hdr_for
from stagegen.build.zen_append import NewExport, append_exports
from stagegen.build.zen_write import SUMMARY, rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package
from zen_dependency_edit import groups, replace


# Script objects in build 26756580. Use the base component on a scene root.
# The character subclass expects a skeletal mesh and moves with a runner.
BOX = 0x684F147147738F5B  # /Script/acr/RespawnBoxComponent
DEFAULT = 0x6572DB3E359BA42F  # /Script/acr/Default__RespawnBoxComponent
FIELDS = [0, 23, 121, 125, 161]  # extent, overlaps, parent, location, creation method
EXTENT = (26., 26., 85.)  # centimetres, matching a standing character


def _imports(pk):
    extra = [key for key in (BOX, DEFAULT) if key not in pk.imports]
    data = struct.pack(f'<{len(extra)}Q', *extra)
    at = pk.export_map_off
    header = list(struct.unpack_from(SUMMARY, pk.d))
    header[1] += len(data)
    for i in range(8, 15):
        if header[i] >= at:
            header[i] += len(data)
    return Package(struct.pack(SUMMARY, *header) + pk.d[60:at] + data + pk.d[at:])


def _box(root, xyz):
    centre = np.asarray(xyz) + [0., 0., EXTENT[2]]
    return _hdr_for(FIELDS) + struct.pack('<3dBi3dB8x', *EXTENT, 1, root, *centre, 3)


def add_boxes(raw):
    """Attach one instance component per baked transform, in the same cell."""
    pk = _imports(Package(raw))
    dec = Decode(pk)
    adds, actors, refs, dependencies = [], {}, {}, {}
    for i, e in enumerate(pk.exports):
        if not e.name.startswith(SPAWN + '_'):
            continue
        actor = dec.read(e, SPAWN)
        root = actor['RootComponent']
        dec.child(e, root, 'Root')
        require('InstanceComponents' not in actor, 'pre-existing crowd collision')
        refs[i] = []
        for j, member in enumerate(actor['BakedSpawnData']['Elements']):
            index = len(pk.exports) + len(adds)
            refs[i].append(index)
            payload = _box(root, member['Transform']['Translation'])
            adds.append(NewExport(root-1, f'SpectatorContact_{j}', payload))
            dependencies[index] = [[i+1], [], [root], []]
        values = [len(refs[i]), *(v+1 for v in refs[i])]
        actors[i] = dec.read(e, SPAWN, insert=(82, struct.pack(f'<{len(values)}i', *values)))
    # Reuse the root's owner and creation order. The new component has a
    # native class/default pair, no Blueprint template or public export.
    out = bytearray(append_exports(rewrite_package(pk, actors), adds, referenced_by=refs))
    offset = Package(out).export_map_off
    for index in dependencies:
        entry = offset + index * 72
        struct.pack_into('<Q', out, entry+32, BOX)
        struct.pack_into('<Q', out, entry+48, DEFAULT)
        struct.pack_into('<I', out, entry+64, 0)
    result = replace(Package(bytes(out)), dependencies)
    verify_boxes(result)
    return result.d


def verify_boxes(pk):
    dec = Decode(pk)
    count = 0
    for i, e in enumerate(pk.exports):
        if not e.name.startswith(SPAWN + '_'):
            continue
        actor = dec.read(e, SPAWN)
        root = actor['RootComponent']
        pose = dec.read(dec.child(e, root, 'Root'), 'SceneComponent')
        refs = actor['InstanceComponents']
        deps = groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, i)
        require(set(refs) <= set(deps[2]), 'contact component references')
        for j, (ref, person) in enumerate(zip(refs, dec.group(e)['Elements'], strict=True)):
            box = dec.child(e, ref, f'SpectatorContact_{j}')
            require((box.class_index, box.template_index) == (BOX, DEFAULT)
                    and groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, ref-1) == [[i+1], [], [root], []],
                    'contact component class or attachment')
            r = Reader(pk.export_bytes(box))
            require(r.header_full() == (FIELDS, []) and tuple(r.f64() for _ in range(3)) == EXTENT
                    and r.u8() == 1 and r.i32() == root, 'contact box')
            centre, _ = world_pose(pose, [r.f64() for _ in range(3)])
            require(r.u8() == 3 and r.d[r.p:] == bytes(8), 'contact instance')
            require(np.linalg.norm(centre - person['xyz'] - [0, 0, .85]) < .02, 'contact position')
            count += 1
    require(count == sum(e.class_index == BOX for e in pk.exports), 'orphan contact box')
    return count


def verify_contacts(summary, read_cell):
    """Count only active actors in the finished painting archive."""
    from dressing_native import ESCAPE
    from sequence_scenery import actor_slots
    standing = moving = 0
    for row in summary['cells']:
        pk = Package(read_cell(row['copy_id']))
        dec = Decode(pk)
        active = set(actor_slots(pk)[2])
        if row.get('signs_only'):
            names = [pk.exports[ref-1].name for ref in active if ref]
            require(len(names) == 7 and 'WorldSettings' in names
                    and sum(name.startswith('StaticMeshActor') for name in names) == 6
                    and not any(e.class_index == BOX for e in pk.exports), 'distance boards only')
            continue
        omitted = []
        for i, e in enumerate(pk.exports):
            if e.name.startswith(SPAWN + '_'):
                require(i+1 in active, 'inactive spectator group')
            if e.name.startswith(ESCAPE + '_'):
                dec.escape(e)
                trigger = dec.child(e, dec.read(e, ESCAPE)['SplineTrigger'], 'SplineTrigger')
                child = dec.read(trigger, 'ChildActorComponent')['ChildActor']
                require((i+1 in active) == (child in active), 'detached escape event')
                if i+1 in active:
                    moving += 1
                else:
                    omitted.append(i)
        require(omitted == row.get('inactive_runners', []), 'unexpected active runners')
        standing += verify_boxes(pk)
    require(standing == summary['spectator_boxes'] == summary['people'], 'standing contact count')
    require(moving == summary['runner_boxes'] == summary['escapes'], 'moving contact count')
