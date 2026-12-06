"""Create an offline scenery-only actor-list experiment from the copied cell.

This intentionally does not package or install the result. It has not been
executed by Unreal and the exported but unlisted actors may still deserialize.
"""
import math
import struct

import numpy as np

from host import LEVEL, ROOT, StageFiles, load_reader, prepare_decoder
from stage import save

SOURCE = ROOT/'out/GoldHillStreamedBakeProbe/copied-cell-probe.umap'
OUTPUT = ROOT/'out/GoldHillSceneryCellProbe'
GROUND_SECTIONS = 6


def strip_section(r):
    """Read fixed-size vertex layout and jump over a serialized section."""
    start = r.p
    if r.header_full() != ([0,1,2,4],[3]):
        raise ValueError('Unexpected procedural section')
    n = r.u32()
    v = r.p
    fields = r.header()
    if fields not in (list(range(6)), list(range(8))):
        raise ValueError('Unexpected vertex layout')
    r.raw(48)
    if r.header_full() != ([0],[1]):
        raise ValueError('Unexpected tangent layout')
    r.raw(28+16*(len(fields)-4))
    stride = r.p-v
    r.p = v+n*stride
    indices = r.u32()
    r.p += 4*indices
    bounds = struct.unpack('<6dBB',r.raw(50))
    if bounds[-2:] != (1,1):
        raise ValueError('Invalid section bounds')
    return start,r.p,bounds[:6]


def main():
    load_reader()
    prepare_decoder()
    from stagegen.build.writers import _hdr_for
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    game = StageFiles()
    pk = Package(SOURCE.read_bytes())
    actor_i, = [i for i,e in enumerate(pk.exports) if e.name.startswith('BC_StartSequenceTrigger_C')]
    mesh_i, = [i for i,e in enumerate(pk.exports) if e.outer == actor_i and e.name == 'MeshComponent']
    level_i, = [i for i,e in enumerate(pk.exports) if e.name == 'PersistentLevel']
    actor = pk.export_bytes(pk.exports[actor_i])
    mesh = pk.export_bytes(pk.exports[mesh_i])
    level = bytearray(pk.export_bytes(pk.exports[level_i]))
    r = Reader(mesh)
    present, zeros = r.header_full()
    if 124 not in present or zeros != [142]:
        raise ValueError('Unexpected mesh attachment')
    header_end = r.p
    r.i32()
    count = r.u32()
    if count <= GROUND_SECTIONS:
        raise ValueError('Expected road and vegetation sections')
    pieces = [strip_section(r) for _ in range(count)]
    bounds_start = r.p
    if r.header() != [0,1,2]:
        raise ValueError('Unexpected component bounds')
    r.raw(56)
    refs = [r.i32() for _ in range(r.u32())]
    if len(refs) != count or mesh[-16:-12] != struct.pack('<i', 864):
        raise ValueError('Unexpected material slots or actor attachment')
    keep = pieces[GROUND_SECTIONS:]
    low = np.array([p[2][:3] for p in keep]).min(axis=0)
    high = np.array([p[2][3:] for p in keep]).max(axis=0)
    centre,extent = (low+high)/2,(high-low)/2
    generated = (_hdr_for([i for i in present if i != 124],zeros)+mesh[header_end:header_end+4]+
                 struct.pack('<I',len(keep))+b''.join(mesh[a:b] for a,b,_ in keep)+
                 _hdr_for([0,1,2])+struct.pack('<7d',*centre,*extent,float(np.linalg.norm(extent)))+
                 struct.pack('<I',len(refs)-GROUND_SECTIONS)+b''.join(struct.pack('<i',x) for x in refs[GROUND_SECTIONS:])+ 
                 mesh[r.p:-16]+mesh[-12:])
    # Extract native Actor tail from a known engine Actor. The references in its
    # actor-specific fields are replaced with the procedural mesh component.
    stock = Package(game.read(LEVEL))
    template, = [e for e in stock.exports if e.name == 'Actor_UAID_18C04D89471D407902_1154779545']
    tr = Reader(stock.export_bytes(template))
    if tr.header_full() != ([57,77],[]):
        raise ValueError('Unexpected plain Actor template')
    tr.i32()
    tr.raw(4*tr.u32())
    native_tail = tr.d[tr.p:]
    actor_body = _hdr_for([57,77])+struct.pack('<iii',mesh_i+1,1,mesh_i+1)+native_tail
    # The native Level tail contains a 14-entry actor array in this build. Keep
    # only the converted actor and WorldSettings; all other entries become null.
    marker = struct.pack('<iiii',14,1793,0,3)
    at = level.find(marker)
    if at < 0 or level.find(marker,at+1) >= 0:
        raise ValueError('Unrecognized level actor array')
    entries = list(struct.unpack_from('<14i',level,at+4))
    if actor_i+1 not in entries or entries[0] != 1793:
        raise ValueError('Expected start actor and WorldSettings')
    for i,value in enumerate(entries):
        if value not in (actor_i+1,1793):
            struct.pack_into('<i',level,at+4+i*4,0)
    rewritten = rewrite_package(pk,{actor_i:actor_body,mesh_i:generated,level_i:bytes(level)})
    result = bytearray(rewritten)
    newpk = Package(rewritten)
    # Engine Actor class and default-object template, taken from installed stock.
    base = newpk.export_map_off+72*actor_i
    struct.pack_into('<Q',result,base+32,template.class_index)
    struct.pack_into('<Q',result,base+48,template.template_index)
    checked = Package(bytes(result))
    if checked.exports[actor_i].class_index != template.class_index:
        raise ValueError('Actor class did not survive readback')
    def dependencies(index):
        start,*counts = struct.unpack_from('<iIIII',checked.d,checked.dep_hdr_off+20*index)
        count = sum(counts)
        refs = struct.unpack_from(f'<{count}i',checked.d,checked.dep_entries_off+4*start) if count else ()
        return [checked.exports[ref-1].name for ref in refs if 0 < ref <= len(checked.exports)]
    OUTPUT.mkdir(parents=True,exist_ok=True)
    (OUTPUT/'scenery-cell-offline.umap').write_bytes(result)
    save(OUTPUT/'audit.json',dict(build=game.build,plain_actor_class=hex(template.class_index),
         converted_actor=pk.exports[actor_i].name,root_component=pk.exports[mesh_i].name,
         listed_actors=[actor_i+1,1793],nulled_actor_list_entries=len(entries)-2,
         foliage_sections=len(keep),removed_road_sections=GROUND_SECTIONS,local_bounds_cm=[low.tolist(),high.tolist()],
         actor_dependencies=dependencies(actor_i),level_dependencies=dependencies(level_i),
         mesh_dependencies=dependencies(mesh_i),
         caveat='Unreal lifecycle and deserialization not tested; gameplay actor exports and dependencies still exist.'))
    print(f'Offline plain-actor conversion built; {GROUND_SECTIONS} duplicate road sections removed.')
    print('Unlisted gameplay exports still exist; this is not safe to install without runtime verification.')


if __name__ == '__main__':
    main()
