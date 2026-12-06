"""Cook route-wide ground detail in metre-scaled tiles, preserving survey triangles."""
from types import SimpleNamespace

import numpy as np
from PIL import Image

from goldhill_bend_native import MATERIAL_SETS, with_dependencies
from goldhill_ground import MAPS, SIZE, load_materials
from goldhill_ground_native import materials, rebuild_sections, slice_section, subset
from native import add_materials, import_path
from procmesh import read_component
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package


def dress_ground(data, game, old_art, new_art):
    pk = Package(data)
    index, = [i for i, export in enumerate(pk.exports) if export.name == 'MeshComponent'
              and pk.exports[export.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body = pk.export_bytes(pk.exports[index])
    meshes, refs = read_component(body)
    r = Reader(body)
    r.header_full()
    r.i32()
    if r.u32() != len(meshes):
        raise ValueError('Unexpected procedural section count')
    end = r.p
    sections, layouts = [], []
    for mesh in meshes:
        layout = slice_section(body[end:], mesh)
        sections.append(body[end:end+layout[2]])
        layouts.append(layout)
        end += layout[2]

    paths = [import_path(pk, ref) for ref in refs]
    source_assets = load_materials()
    cooked, bindings = {}, {}
    coverage = {}
    for index_source, old_name, tag in zip((0, 2), MATERIAL_SETS, ('Shoulder', 'ForestFloor'), strict=True):
        slot, = [i for i, path in enumerate(paths) if path == old_art(old_name)]
        period, source = source_assets[index_source]
        images = {}
        for key, pixels in source.items():
            if key == 'arm':
                pixels = pixels.copy()
                pixels[:, :, 2] = 0
            images[MAPS[key]] = Image.fromarray(pixels).resize((SIZE, SIZE), Image.Resampling.BICUBIC)
        path_for = lambda short: new_art(tag+'_'+short)
        material = 'MI_GoldHillGroundDetail'
        cooked.update(materials(game, images, path_for, material))
        bindings[slot] = path_for(material)
        verts, faces = meshes[slot]
        sections[slot] = subset(sections[slot], verts, faces, layouts[slot], tile_m=period)
        coverage[tag] = dict(triangles=len(faces), tile_m=period, source_resolution=1024)

    resolver = SimpleNamespace(read=lambda path: cooked[path][1])
    pk, imports = add_materials(pk, resolver, list(bindings.values()))
    pk = with_dependencies(pk, {index:list(imports.values())})
    after_refs = [imports[bindings[i]] if i in bindings else ref for i, ref in enumerate(refs)]
    changed = rebuild_sections(body,r.p,end,sections,refs,after_refs)
    final = rewrite_package(pk,{index:changed})
    checked = Package(final)
    rebound, checked_refs = read_component(checked.export_bytes(checked.exports[index]))
    if checked_refs != after_refs:
        raise ValueError('Ground material did not round trip')
    for i, ((before_verts, before_faces), (verts, faces)) in enumerate(zip(meshes, rebound, strict=True)):
        np.testing.assert_array_equal(verts[faces], before_verts[before_faces])
        if i in bindings and import_path(checked, checked_refs[i]) != bindings[i]:
            raise ValueError('Reopened ground material is missing')
    if changed[r.p:r.p+len(sections[0])] != sections[0] or 0 in bindings:
        raise ValueError('Scenery rebind changed the serialized road section')
    return final, cooked, coverage

