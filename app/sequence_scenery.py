"""Keep ACR's gameplay sequences without spawning scenery from the donor road."""
import struct

from dressing_native import require
from lidar_startup import SEQUENCES, trigger_links
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.zen import Package


PROPS = ('BC_GantryWales_C_', 'BC_Marshal_C_')
CROWDS = ('BC_CrowdSystemSpawnerBakedActor_C_', 'BC_CrowdManagedAmbientSound_C_')


def actor_slots(pk):
    """Locate the native ULevel actor list by its complete set of local references."""
    level, = [i for i, e in enumerate(pk.exports) if e.name == 'PersistentLevel']
    refs = {i+1 for i, e in enumerate(pk.exports) if e.outer == level and e.name != 'Model_0'}
    settings, = [ref for ref in refs if pk.exports[ref-1].name == 'WorldSettings']
    data = pk.export_bytes(pk.exports[level])
    size = len(refs) + 1
    marker = struct.pack('<3i', size, settings, 0)
    require(data.count(marker) == 1, 'sequence level actor list')
    at = data.index(marker) + 4
    return level, at, struct.unpack_from(f'<{size}i', data, at), refs


def omit_reactions(pk, actors):
    """Leave a linked marshal or board set intact when a runner cannot fit."""
    from dressing_native import Decode, ESCAPE
    level, at, slots, refs = actor_slots(pk)
    require(sorted(slots) == [0, *sorted(refs)], 'unexpected reaction template')
    decoder = Decode(pk)
    discard = set()
    for e in actors:
        decoder.escape(e)  # Check both directions of the parent/child link.
        trigger = decoder.child(e, decoder.read(e, ESCAPE)['SplineTrigger'], 'SplineTrigger')
        discard.update([pk.exports.index(e)+1, decoder.read(trigger, 'ChildActorComponent')['ChildActor']])
    require(discard <= refs and len(discard) == 2*len(actors), 'unlinked runner event')
    data = bytearray(pk.export_bytes(pk.exports[level]))
    for ref in discard:
        struct.pack_into('<i', data, at + slots.index(ref)*4, 0)
    return level, data


def boards_only(pk):
    """Keep six distance boards when their viewing bank has no safe sites."""
    level, at, slots, refs = actor_slots(pk)
    require(sorted(slots) == [0, *sorted(refs)], 'unexpected distance board template')
    keep = {ref for ref in refs if pk.exports[ref-1].name.startswith(('StaticMeshActor', 'WorldSettings'))}
    require(len(keep) == 7, 'incomplete distance boards')
    data = bytearray(pk.export_bytes(pk.exports[level]))
    for i, ref in enumerate(slots):
        if ref not in keep:
            struct.pack_into('<i', data, at + i*4, 0)
    return level, data


def scenery(pk, refs, fitted):
    prefixes = PROPS if fitted else PROPS + CROWDS
    return {ref for ref in refs if pk.exports[ref-1].name.startswith(prefixes)}


def verify_sequence(pk, cell, fitted):
    """Check the active actors, including attached triggers, in the resulting level."""
    _, _, slots, refs = actor_slots(pk)
    keep = refs - scenery(pk, refs, fitted)
    active = [ref for ref in slots if ref]
    require(sorted(active) == sorted(keep), 'unexpected active sequence scenery')
    for role, _ in SEQUENCES[cell]:
        require(sum(pk.exports[i-1].name.startswith(role + '_') for i in active) == 1,
                'missing timing official')
    links = trigger_links(pk)
    expected = ['ComeCloser', 'Start'] if 'Start' in SEQUENCES[cell][0][0] else ['ComeCloser']
    require(sorted(link[1] for link in links) == expected, 'timing trigger links')


def strip_donor_scenery(pk, cell, *, fitted):
    """Null only the unused actor slots. Preserve export numbers and sequence links."""
    level, at, slots, refs = actor_slots(pk)
    require(sorted(slots) == [0, *sorted(refs)], 'unexpected sequence template')
    discarded = scenery(pk, refs, fitted)
    data = bytearray(pk.export_bytes(pk.exports[level]))
    for i, ref in enumerate(slots):
        if ref in discarded:
            struct.pack_into('<i', data, at + i*4, 0)
    raw = rewrite_package(pk, {level: bytes(data)})
    result = Package(raw)
    verify_sequence(result, cell, fitted)
    require(trigger_links(pk) == trigger_links(result), 'changed sequence links')
    require(all(result.export_bytes(result.exports[i]) == pk.export_bytes(e)
                for i, e in enumerate(pk.exports) if i != level), 'changed sequence export')
    return raw
