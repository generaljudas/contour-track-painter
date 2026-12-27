# SPDX-License-Identifier: GPL-3.0-or-later
"""Narrow reader for the supported Welsh crowd, marshal and tape templates.

Only inspect the fields used for retargeting or verification. Keep the other
serialized properties and native tails with their original local actors.
"""
import struct
import numpy as np
from scipy.spatial.transform import Rotation

from native import import_path
from stagegen.build.writers import _hdr_for
from stagegen.extract.unversioned import Reader

BUILD = '26756580'
SPAWN = 'BC_CrowdSystemSpawnerBakedActor_C'
ESCAPE = 'BC_CrowdEscapeReaction_C'
SOUND = 'BC_CrowdManagedAmbientSound_C'


def require(ok, detail):
    if not ok:
        raise ValueError('Unsupported stage dressing template: ' + str(detail))


def replace_unique(block, old, new):
    before = struct.pack(f'<{len(old)}d', *old)
    after = struct.pack(f'<{len(new)}d', *new)
    require(len(before) == len(after) and block.count(before) == 1, 'ambiguous transform')
    return block.replace(before, after, 1)


def world_pose(pose, local):
    pitch, yaw, roll = pose.get('RelativeRotation') or [0., 0., 0.]
    rot = Rotation.from_euler('ZYX', [yaw, -pitch, -roll], degrees=True)
    return (np.asarray(pose['RelativeLocation']) + rot.apply(local)) / 100, rot


def _fields(r, layout, *, stop=None, insert=None):
    """Decode a known prefix. Reject any unfamiliar nonempty field within it."""
    present, zeros = r.header_full()
    begin = r.p
    values = {}
    if insert:
        index, data = insert
        require(index not in present + zeros, 'field already present')
    for i in present:
        if (insert and i > index) or (stop is not None and i > stop):
            break
        require(i in layout, f'unexpected property {i}')
        name, read = layout[i]
        values[name] = read()
        require(r.p <= len(r.d), 'truncated value')
    if insert:
        return _hdr_for(present + [index], zeros) + r.d[begin:r.p] + data + r.d[r.p:]
    for i in zeros:
        if i in layout:
            values[layout[i][0]] = 0
    return values


class Decode:
    def __init__(self, pkg):
        self.pkg = pkg

    def read(self, e, cls, *, insert=None):
        r = Reader(self.pkg.export_bytes(e))

        def count():
            n = r.u32()
            require(n <= min(len(r.d), 4096), 'invalid count')
            return n

        def array(item):
            return lambda: [item() for _ in range(count())]

        def name():
            i, number = r.u32(), r.u32()
            require((i & 0x3fffffff) < len(self.pkg.names), 'invalid name')
            return self.pkg.mapped(i, number)

        def pairs(value):
            array(name)()  # Removed keys precede the entries.
            return [(name(), value()) for _ in range(count())]

        def vector():
            return [r.f64() for _ in range(3)]

        def quat():
            return [r.f64() for _ in range(4)]

        def transform():
            return _fields(r, {0: ('Rotation', quat), 1: ('Translation', vector), 2: ('Scale', vector)})

        def outfit():
            return _fields(r, {0: ('RepresentationId', name), 1: ('Colors', lambda: pairs(r.i32))})

        def slope():
            flag = r.u32()
            require(flag in (0, 1), 'optional slope')
            return r.f32() if flag else None

        def member():
            return _fields(r, {
                0: ('Transform', transform), 1: ('RepresentationId', name),
                2: ('AdditionalMeshes', array(outfit)), 3: ('Bucket', r.i32),
                4: ('Colors', lambda: pairs(r.i32)),
                5: ('Attributes', lambda: _fields(r, {0: ('AttributesMap', lambda: pairs(name))})),
                6: ('Slope', slope),
            })

        def crowd():
            return _fields(r, {0: ('SetupTag', name), 1: ('Elements', array(member)),
                               2: ('Variation', r.f32), 3: ('Travel', r.f32)})

        def box():
            return [r.f64() for _ in range(6)] + [r.u8()]

        def oriented():
            return _fields(r, {0: ('Center', vector), 1: ('Rotation', quat), 2: ('Extent', vector)})

        stop = None
        if cls == SPAWN:
            layout = {0: ('BakedSpawnData', crowd), 1: ('SpawnerComponent', r.i32),
                      2: ('CrowdAnimation', r.i32), 3: ('CrowdRuntime', r.i32), 62: ('RootComponent', r.i32),
                      65: ('Tags', array(name)), 82: ('InstanceComponents', array(r.i32))}
            stop = 82
        elif cls == SOUND:
            layout = {0: ('Box', box), 1: ('Oriented', r.u8), 2: ('OrientedBox', oriented),
                      3: ('GroupSize', r.i32), 6: ('AudioComponent', r.i32)}
            stop = 6
        elif cls == 'SceneComponent':
            layout = {5: ('RelativeLocation', vector), 6: ('RelativeRotation', vector)}
        elif cls == 'StaticMeshComponent':
            layout = {4: ('StaticMesh', r.i32), 49: ('DrawDistance', r.f32),
                      142: ('Body', lambda: _fields(r, {31: ('Mass', r.f32), 41: ('Speed', r.f32)})),
                      159: ('AttachParent', r.i32), 163: ('RelativeLocation', vector),
                      164: ('RelativeRotation', vector)}
        elif cls == 'TapeComponent':
            layout = {1: ('InitialParticlesPositions', array(lambda: [r.f32() for _ in range(3)])),
                      2: ('AttachEndToActor', r.i32), 3: ('AttachEndToPathToComponent', r.fstring),
                      5: ('EndLocation', vector), 7: ('Tension', r.f32), 10: ('TapeLength', r.f32),
                      36: ('Size', lambda: (r.f64(), r.f64())), 37: ('AutoTile', r.u8),
                      50: ('OverrideMaterials', array(r.i32)), 167: ('AttachParent', r.i32),
                      171: ('RelativeLocation', vector)}
        elif cls == ESCAPE:
            layout = {0: ('CrowdReactionNew', r.i32), 1: ('SplineTrigger', r.i32),
                      3: ('Config', r.i32), 4: ('EnableChance', r.f64), 6: ('Animation', r.i32),
                      7: ('RespawnBox', r.i32), 8: ('MeshType', name),
                      9: ('MeshCustomizations', lambda: pairs(r.i32)),
                      42: ('BodySkeletalMesh', r.i32), 117: ('RootComponent', r.i32)}
            stop = 117
        elif cls == 'CrowdSkeletalMeshComponent':
            layout = {3: ('AnimClass', r.i32), 72: ('SkeletalMesh', r.i32), 73: ('Skin', r.i32),
                      117: ('OverrideMaterials', array(r.i32)), 238: ('RelativeLocation', vector),
                      239: ('RelativeRotation', vector)}
            stop = 239
        elif cls == 'ChildActorComponent':
            layout = {1: ('ChildActor', r.i32), 6: ('AttachParent', r.i32), 10: ('RelativeLocation', vector)}
            stop = 10
        elif cls == 'CrowdReactionNewComponent':
            layout = {0: ('SequenceDesc', lambda: _fields(r, {0: ('Sequence', r.i32)})),
                      4: ('EnableChance', r.f32)}
            stop = 4
        elif cls == 'SplineEventTrigger':
            layout = {1: ('Root', r.i32), 2: ('Locations', r.i32),
                      60: ('RootComponent', r.i32), 62: ('ParentComponent', r.i32)}
            stop = 62
        else:
            raise ValueError('Unknown dressing component ' + cls)
        return _fields(r, layout, stop=stop, insert=insert)

    def child(self, e, ref, name):
        require(0 < ref <= len(self.pkg.exports), name)
        item = self.pkg.exports[ref-1]
        require(0 <= item.outer < len(self.pkg.exports) and self.pkg.exports[item.outer] is e
                and item.name == name, name)
        return item

    def group(self, e):
        actor = self.read(e, SPAWN)
        root = self.child(e, actor['RootComponent'], 'Root')
        pose = self.read(root, 'SceneComponent')
        data = actor['BakedSpawnData']
        for person in data['Elements']:
            transform = person.pop('Transform')
            xyz, rot = world_pose(pose, transform['Translation'])
            q = transform['Rotation']
            require(abs(np.linalg.norm(q) - 1) < .002, 'invalid spectator rotation')
            facing = rot.apply(Rotation.from_quat(q).apply([0, 1, 0]))
            person.update(xyz=xyz.tolist(), yaw=float(np.degrees(np.arctan2(facing[1], facing[0]))))
        return data

    def tape(self, e):
        data = self.read(e, 'TapeComponent')

        def point(support, location):
            pose = self.read(support, 'StaticMeshComponent')
            parent = self.pkg.exports[pose['AttachParent']-1]
            require(parent.name == 'Root' or (
                parent.name == 'SceneComponent_0' and self.pkg.exports[e.outer].name.startswith('BC_NarrowTapeActor_C_')
            ), 'tape root')
            relative, _ = world_pose(pose, location)
            return world_pose(self.read(parent, 'SceneComponent'), relative * 100)[0]

        start = self.pkg.exports[data['AttachParent']-1]
        end, = [c for c in self.pkg.exports if c.outer == data['AttachEndToActor']-1
                and c.name == data['AttachEndToPathToComponent']]
        a = point(start, data['RelativeLocation'])
        b = point(end, data['EndLocation'])
        particles = np.asarray(data['InitialParticlesPositions'])
        if self.pkg.exports[e.outer].name.startswith('BC_LargeTapeActor_C_'):
            require(particles.shape == (33, 3), 'net dimensions')
            starts = np.array([[0., 0., 0.], [0., 0., -40.], [0., 0., -80.]])
            np.testing.assert_allclose(particles[::11], starts, atol=.01)
            np.testing.assert_allclose(particles[10::11], starts + (b-a)*100, atol=.01)
        else:
            np.testing.assert_allclose(particles[-1], (b-a)*100, atol=.01)
        return dict(a=a, b=b, length=float(np.linalg.norm(a-b)), nominal=data['TapeLength']/100)

    def escape(self, e):
        a = self.read(e, ESCAPE)
        body = self.child(e, a['BodySkeletalMesh'], 'BodySkeletalMesh')
        trigger = self.child(e, a['SplineTrigger'], 'SplineTrigger')
        reaction = self.child(e, a['CrowdReactionNew'], 'CrowdReactionNew')
        # Runners have a native box attached to the animated root. Never
        # add a stationary one at their initial position in the driving lane.
        box = self.child(e, a['RespawnBox'], 'CrowdCharacterRespawnBox')
        r = Reader(self.pkg.export_bytes(box))
        require(r.header_full() == ([2, 123, 124, 127, 155, 163], [154])
                and min(r.f64() for _ in range(3)) > 0
                and r.i32() == a['BodySkeletalMesh'] and r.fname(self.pkg.names) == 'root',
                'runner respawn box')
        pose = self.read(body, 'CrowdSkeletalMeshComponent')
        tr = self.read(trigger, 'ChildActorComponent')
        rc = self.read(reaction, 'CrowdReactionNewComponent')
        event = self.pkg.exports[tr['ChildActor']-1]
        require(tr['AttachParent'] == a['BodySkeletalMesh']
                and event.name.startswith('SplineTrigger_GEN_VARIABLE_SplineEventTrigger_CAT')
                and self.read(event, 'SplineEventTrigger')['ParentComponent'] == a['SplineTrigger'],
                'runner trigger')
        origin, _ = world_pose(pose, [0, 0, 0])
        point, _ = world_pose(pose, tr['RelativeLocation'])

        def asset(ref):
            return import_path(self.pkg, ref).split('/')[-1] if ref else None

        return dict(xyz=origin, trigger=point, mesh=a.get('MeshType'), skins=a.get('MeshCustomizations'),
                    chance=a.get('EnableChance'), component_chance=rc.get('EnableChance'),
                    config=asset(a.get('Config')), sequence=asset(rc['SequenceDesc']['Sequence']),
                    anim=asset(pose['AnimClass']), skeletal=asset(pose['SkeletalMesh']),
                    materials=pose['OverrideMaterials'])
