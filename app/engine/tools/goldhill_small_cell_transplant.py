"""Transplant baked foliage into a small native scenery cell, workspace only."""
import struct

from host import ROOT, StageFiles, load_reader, prepare_decoder
from stage import save

OUTPUT = ROOT/'out/GoldHillSmallCellTransplant'
SCENERY = ROOT/'out/GoldHillSceneryCellProbe/scenery-cell-offline.umap'
TEMPLATE = 'acr/Content/Levels/CreatorGoldHillForestTest/_Generated_/ATOSV3YI4UW334006ZRI2A6K4.umap'
WORLD = 'pakchunk99-CreatorGoldHillFullForestProbe_21_P.utoc'
ARCHIVE = None


def copy_imports(target,source,refs):
    from stagegen.build.zen_write import SUMMARY, _name_batch, _name_batch_end
    from stagegen.extract.zen import Package, read_name_batch
    packages,p = read_name_batch(target.d,target.imported_pkg_names_off)
    nums = target.d[p:p+4*len(packages)]
    ip_end = p+len(nums)
    _,hv = _name_batch_end(target.d,target.imported_pkg_names_off)
    hashes = bytearray(target.d[target.imported_hashes_off:target.import_map_off])
    objects = bytearray(target.d[target.import_map_off:target.export_map_off])
    source_packages = source.imported_package_names()
    source_hashes = source.d[source.imported_hashes_off:source.import_map_off]
    mapped = {}
    for ref in dict.fromkeys(refs):
        if ref >= 0:
            raise ValueError('Expected imported object reference')
        obj = source.imports[-ref-1]
        if obj >> 62 != 2:
            raise ValueError('Expected a package import')
        package_index,hash_index = (obj >> 32)&0x3fffffff,obj&0xffffffff
        package = source_packages[package_index]
        if package not in packages:
            packages.append(package)
            nums += bytes(4)
        new_package_index = packages.index(package)
        hash_value = source_hashes[8*hash_index:8*hash_index+8]
        if len(hash_value)!=8:
            raise ValueError('Invalid source imported hash')
        new_hash_index = len(hashes)//8
        hashes.extend(hash_value)
        mapped[ref] = -len(objects)//8-1
        objects.extend(struct.pack('<Q',(2<<62)|(new_package_index<<32)|new_hash_index))
    fresh = _name_batch(packages,hv)+nums
    dh = len(hashes)-(target.import_map_off-target.imported_hashes_off)
    di = len(objects)-(target.export_map_off-target.import_map_off)
    dn = len(fresh)-(ip_end-target.imported_pkg_names_off)
    summary = list(struct.unpack_from(SUMMARY,target.d))
    summary[1] += dh+di+dn
    summary[7] += dh
    for k in range(8,15):
        if summary[k]>0:
            summary[k] += dh+di+(dn if summary[k]>=ip_end else 0)
    new = Package(struct.pack(SUMMARY,*summary)+target.d[60:target.imported_hashes_off]+hashes+objects+
                  target.d[target.export_map_off:target.imported_pkg_names_off]+fresh+target.d[ip_end:])
    return new,mapped


def main():
    load_reader()
    prepare_decoder()
    from goldhill_scenery_cell_probe import strip_section
    from native import import_path
    from stagegen.build.wp_dup import copy_cell_package, new_cell_id
    from stagegen.build.writers import _hdr_for
    from stagegen.build.zen_append import NewExport, append_exports
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.iostore import Container
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package
    from zen_dependency_edit import groups,replace

    game = StageFiles()
    archive = Container(str(ARCHIVE if ARCHIVE is not None else game.paks/'~mods'/WORLD))
    src_id = TEMPLATE.rsplit('/',1)[1].removesuffix('.umap')
    new_id = new_cell_id(src_id,700)
    cell = Package(copy_cell_package(archive.read(TEMPLATE),'/Game/Levels/CreatorGoldHillForestTest',src_id,new_id))
    source = Package(SCENERY.read_bytes())
    actor,component,level,pcg = 9,10,1,7
    if (len(cell.exports)!=13 or cell.exports[component].outer!=actor or
        not cell.exports[pcg].name.startswith('PCGPartitionActor')):
        raise ValueError('Native template layout changed')
    source_actor, = [i for i,e in enumerate(source.exports) if e.name.startswith('BC_StartSequenceTrigger_C')]
    source_mesh, = [i for i,e in enumerate(source.exports) if e.outer==source_actor and e.name=='MeshComponent']
    source_body, = [i for i,e in enumerate(source.exports) if e.outer==source_mesh and e.name.startswith('BodySetup')]
    mesh_bytes = bytearray(source.export_bytes(source.exports[source_mesh]))
    reader = Reader(mesh_bytes)
    present,zeros = reader.header_full()
    if 124 in present or zeros != [142]:
        raise ValueError('Expected root-only procedural component')
    bodyref_pos = reader.p
    if reader.i32()!=source_body+1:
        raise ValueError('Unexpected source body setup')
    sections = reader.u32()
    for _ in range(sections):
        strip_section(reader)
    if reader.header()!=[0,1,2]:
        raise ValueError('Unexpected source bounds')
    reader.raw(56)
    if reader.u32()!=sections:
        raise ValueError('Unexpected material count')
    refs_pos = reader.p
    source_refs = [reader.i32() for _ in range(sections)]
    # Template archetype dependencies from the original procedural component.
    old_groups = groups(source.d,source.dep_hdr_off,source.dep_entries_off,source_mesh)
    archetypes = old_groups[1]
    if len(archetypes)!=2 or any(x>=0 for x in archetypes):
        raise ValueError('Unexpected procedural archetype imports')
    cell,mapping = copy_imports(cell,source,source_refs+archetypes)
    body_index = len(cell.exports)
    copied_body = source.export_bytes(source.exports[source_body])
    cell = Package(append_exports(cell.d,[NewExport(component,'BodySetup_0',copied_body,component)],
                                  referenced_by={component:[body_index]}))
    struct.pack_into('<i',mesh_bytes,bodyref_pos,body_index+1)
    for i,ref in enumerate(source_refs):
        struct.pack_into('<i',mesh_bytes,refs_pos+4*i,mapping[ref])
    actor_bytes = bytearray(source.export_bytes(source.exports[source_actor]))
    r = Reader(actor_bytes)
    if r.header_full()!=([57,77],[]):
        raise ValueError('Unexpected plain actor data')
    struct.pack_into('<iii',actor_bytes,r.p,component+1,1,component+1)
    level_bytes = bytearray(cell.export_bytes(cell.exports[level]))
    marker = struct.pack('<6i',5,13,0,0,10,8)
    at = level_bytes.find(marker)
    if at<0 or level_bytes.find(marker,at+1)>=0:
        raise ValueError('Unexpected native level actor array')
    struct.pack_into('<i',level_bytes,at+20,0)
    raw = bytearray(rewrite_package(cell,{actor:bytes(actor_bytes),component:bytes(mesh_bytes),
                                         level:bytes(level_bytes)}))
    temporary = Package(raw)
    for dst,template in [(actor,source.exports[source_actor]),(component,source.exports[source_mesh]),
                         (body_index,source.exports[source_body])]:
        offset = temporary.export_map_off+72*dst
        struct.pack_into('<Q',raw,offset+32,template.class_index)
        archetype = template.template_index
        if dst in (component,body_index):
            source_ref = next(ref for ref in archetypes if source.imports[-ref-1]==archetype)
            archetype = temporary.imports[-mapping[source_ref]-1]
        struct.pack_into('<Q',raw,offset+48,archetype)
    temporary = Package(bytes(raw))
    level_groups = groups(temporary.d,temporary.dep_hdr_off,temporary.dep_entries_off,level)
    level_groups[2] = [v for v in level_groups[2] if v!=pcg+1]
    updated = replace(temporary,{actor:[[level+1],[],[component+1],[]],
                      component:[[actor+1],[mapping[x] for x in archetypes],
                                 [body_index+1]+list(dict.fromkeys(mapping[x] for x in source_refs)),[]],
                      body_index:[[component+1],[mapping[archetypes[1]]],[],[]],level:level_groups})
    if any(e.name.startswith(('BC_StartSequenceTrigger_C','BC_EndSequenceTrigger_C','RaceSector','RespawnPlanes'))
           for e in updated.exports):
        raise ValueError('Gameplay exports unexpectedly present')
    for old,new in zip(source_refs,[mapping[x] for x in source_refs]):
        if import_path(source,old)!=import_path(updated,new):
            raise ValueError('Material import did not resolve to original native asset')
    OUTPUT.mkdir(parents=True,exist_ok=True)
    (OUTPUT/'small-cell-offline.umap').write_bytes(updated.d)
    save(OUTPUT/'audit.json',dict(build=game.build,template=TEMPLATE,copy_id=new_id,
         exports=len(updated.exports),actor=actor,component=component,body_setup=body_index,
         source_materials=[import_path(source,x) for x in source_refs],
         pcg_actor_removed_from_level_list=True,gameplay_trigger_exports=0,
         caveat='Offline structure only; PCG exports remain, archetypes reference the stock trigger blueprint, and rendering is unverified.'))
    print(f'Built a {len(updated.exports)}-export scenery-cell prototype with no rally-trigger exports.')
    print('Offline only: lifecycle, spatial streaming, visibility and performance remain unverified.')


if __name__ == '__main__':
    main()
