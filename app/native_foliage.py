"""Native scenery cells using the installed Elatia component layouts."""
import hashlib
import math
import struct
from functools import lru_cache

import numpy as np
from project import category, game
import forest_grass
import instance_bounds
import forest_canopy
from assets import mesh as source_mesh, native_mesh
from host import LEVEL
from stagegen.extract.zen import Package
from stagegen.extract.unversioned import Reader
from stagegen.build.foliage import find_instances, _cluster_tree, _instance_box, _box_offsets, _bsb_ok, _fbox_ok
from stagegen.build.level import TAILS
from stagegen.build.writers import _hdr_for
from stagegen.build.zen_write import rewrite_package
from stagegen.build.wp_dup import copy_cell_package, new_cell_id
from stagegen.build.rename import rename_package, level_renamer
from zen_dependency_edit import groups, replace

SOURCE="acr/Content/Levels/GreeceS3Elatia/_Generated_/02ZV87V3YTGPG2CKTMTPGWV1T.umap"
STATIC_SOURCE = "acr/Content/Levels/GreeceS3Elatia/_Generated_/08UQ4DG4UT87Z2UTMZYOW7ZUD.umap"
STATIC_COMPONENT = "StaticMeshComponent"
MESH="/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03"
ROOT=np.array([38400.,-320000.,12800.])
CAPACITY=56
BASELINE_MESHES = {
    '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn01',
    '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn02',
    MESH,
    '/Game/Foliage/GroundCover/Greece/Starwort/SM_Starwort_01',
    '/Game/Props/GreeceProps/GreLouGateB/SM_GreLouFenceModularA',
}
EXTRA_MESHES = {
    '/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01',
    '/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_001',
}

# The owner compared these materials against the original dark grass on the
# same stage. Keep the mapping specific: other meshes can use the same shader
# successfully, and the alternate instances can change the asset's coloration.
GRASS_MATERIALS = {
    '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01':
        ('/Game/Foliage/GroundCover/WildGrass/MI_WildGrass01', '/Game/Foliage/GroundCover/WildGrass/MI_WildGrass02'),
    '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01Wide':
        ('/Game/Foliage/GroundCover/WildGrass/MI_WildGrass01', '/Game/Foliage/GroundCover/WildGrass/MI_WildGrass02'),
    '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassElatia01Wide':
        ('/Game/Foliage/GroundCover/WildGrass/MI_WildGrassElatia01', '/Game/Foliage/GroundCover/WildGrass/MI_WildGrass02'),
    '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassMonteCarlo01Wide':
        ('/Game/Foliage/GroundCover/WildGrass/MI_WildGrassMonteCarlo01', '/Game/Foliage/GroundCover/WildGrass/MI_WildGrass02'),
    '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01':
        ('/Game/Foliage/GroundCover/Greece/GrassClump/MI_GrassClump01', '/Game/Foliage/GroundCover/Greece/GrassClump/MI_GrassClump02'),
    '/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_01':
        ('/Game/Foliage/GroundCover/Greece/FieldGrass/MI_FieldGrass01', '/Game/Foliage/GroundCover/Greece/FieldGrass/MI_FieldGrass02'),
    '/Game/Foliage/GroundCover/Ribwort/SM_Ribwort_01':
        ('/Game/Foliage/GroundCover/Ribwort/MI_Ribwort', '/Game/Foliage/GroundCover/Ribwort/MI_Ribwort_Var01'),
}

GANTRY_MATERIALS = {
    '/Game/Props/RallyProps/Gantries/SM_RallyGantry7m':
        ('/Engine/EngineMaterials/WorldGridMaterial', '/Game/Props/RallyProps/Gantries/MI_RallyGantryWales'),
}

GREECE_PEBBLE_MATERIALS = {
    '/Game/Props/Rocks/SM_PebblesMerge_00': ('/Game/Props/Rocks/MI_GreLouGravelScatter', '/Game/Props/Rocks/MI_GreElaGravelScatter'),
    '/Game/Props/Rocks/SM_PebblesMerge_01': ('/Game/Props/Rocks/MI_GreLouGravelScatter', '/Game/Props/Rocks/MI_GreLouGravelScatter_dark'),
    '/Game/Props/Rocks/SM_PebblesMerge_02': ('/Game/Props/Rocks/MI_GreLouGravelScatter', '/Game/Props/Rocks/MI_GreElaGravelScatter'),
}


def _material_component_payload(body, mesh_ref, material_ref):
    """Set OverrideMaterials in native slot order on the checked HISM layout."""
    reader=Reader(body);present,zeros=reader.header_full();header_end=reader.p
    expected=[2,3,4,9,10,15,26,29,30,31,36,161,174,191,220,231]
    if present!=expected or zeros!=[216]:
        raise ValueError('Unsupported native foliage component material layout.')
    refs=(material_ref,) if isinstance(material_ref,int) else tuple(material_ref)
    if mesh_ref>=0 or not refs or any(i>=0 for i in refs):
        raise ValueError('Foliage mesh and material must be imported assets.')
    needle=struct.pack('<i',mesh_ref);offset=body.find(needle,header_end)
    if offset<0 or body.count(needle)!=1:
        raise ValueError('Native foliage mesh reference is ambiguous.')
    # Field 36 is StaticMesh; field 74 is OverrideMaterials. The checked
    # layout has no serialized fields between them. Preserve the native tail.
    return (_hdr_for(present+[74],zeros)+body[header_end:offset+4]
            +struct.pack('<I'+'i'*len(refs),len(refs),*refs)+body[offset+4:])


def _apply_materials(pk,mesh_ref,slots):
    from native import add_materials, dependencies, import_path
    pk,refs=add_materials(pk,game(),slots)
    order=[refs[s] for s in slots]
    payload=_material_component_payload(pk.export_bytes(pk.exports[1]),mesh_ref,order)
    pk=dependencies(Package(rewrite_package(pk,{1:payload})),1,add=order)
    if [import_path(pk,i) for i in order]!=list(slots) or pk.export_bytes(pk.exports[1])!=payload:
        raise ValueError('Foliage material override readback failed.')
    return pk


def _grass_material(pk,mesh_path,mesh_ref,materials=GRASS_MATERIALS):
    expected,material=materials[mesh_path]
    sections=native_mesh(mesh_path)['sections']
    if len(sections)!=1 or sections[0]['material']!=expected:
        raise ValueError('The tested grass material layout changed: '+mesh_path)
    return _apply_materials(pk,mesh_ref,[material])

@lru_cache(1)
def template():
    pk=Package(game().read(SOURCE))
    if pk.exports[1].name!="HISM_SM_Boxthorn03_0" or pk.exports[1].outer!=37:
        raise ValueError("Native HISM template changed.")
    root=Reader(pk.export_bytes(pk.exports[42]))
    if root.header_full()!=([5],[]):raise ValueError("Native root component layout changed.")
    np.testing.assert_array_equal(struct.unpack("<3d",root.raw(24)),ROOT)
    stock=Package(game().read(LEVEL))
    actor=next(e for e in stock.exports if e.name=="Actor_UAID_18C04D89471D407902_1154779545")
    r=Reader(stock.export_bytes(actor))
    if r.header_full()!=([57,77],[]):raise ValueError("Native plain actor changed.")
    r.i32();r.raw(4*r.u32());tail=r.d[r.p:]
    return pk,actor,tail

# The stock mesh's default material needs a level-specific colour input.
# Use a standalone grass material for the forest floor.
FOREST_GRASS = '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01'
FOREST_MATERIAL = forest_grass.WILD
FOREST_STEMS = '/Game/Foliage/GroundCover/DryGrass09/SM_Drygrass09'


@lru_cache(8)
def overrides(greece, forest):
    selected = {**GRASS_MATERIALS, **GANTRY_MATERIALS, **(GREECE_PEBBLE_MATERIALS if greece else {})}
    if forest:
        selected[FOREST_GRASS] = (GRASS_MATERIALS[FOREST_GRASS][0], FOREST_MATERIAL)
        selected[FOREST_STEMS] = (forest_grass.STEMS, forest_grass.STEMS)
    return selected


@lru_cache(64)
def variant_template(mesh_path, greece=False, forest=False):
    source,actor,tail=template()
    if mesh_path==MESH:return source,actor,tail,-37
    from native import add_materials,import_path
    if import_path(source,-37)!=MESH:raise ValueError('Stock component mesh import changed.')
    pk,refs=add_materials(source,game(),[mesh_path]);mesh_ref=refs[mesh_path]
    component=bytearray(pk.export_bytes(pk.exports[1]));needle=struct.pack('<i',-37)
    if component.count(needle)!=1:raise ValueError('Native static mesh reference is ambiguous.')
    struct.pack_into('<i',component,component.index(needle),mesh_ref)
    pk=Package(rewrite_package(pk,{1:bytes(component)}))
    dependencies=groups(pk.d,pk.dep_hdr_off,pk.dep_entries_off,1)
    if dependencies[2].count(-37)!=1:raise ValueError('Stock mesh dependency changed.')
    dependencies[2]=[mesh_ref if x==-37 else x for x in dependencies[2]]
    pk=replace(pk,{1:dependencies})
    materials = overrides(greece, forest)
    if mesh_path in materials:
        pk=_grass_material(pk,mesh_path,mesh_ref,materials)
    elif forest and mesh_path in forest_canopy.SLOTS:
        from assets import material_slots
        slots = forest_canopy.SLOTS[mesh_path]
        if material_slots(mesh_path) != slots:
            raise ValueError('Unexpected forest canopy slots: '+mesh_path)
        pk = _apply_materials(pk,mesh_ref,slots)
    return pk,actor,tail,mesh_ref

@lru_cache(1024)
def mesh_corners(mesh_path):
    # Keep only eight corners per mesh, independent of the preview mesh LRU.
    vertices = source_mesh(mesh_path)[3]
    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    return np.array([[x,y,z] for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])])


def uses_static_mesh(mesh_path):
    return category(mesh_path) == "Structures"


@lru_cache(1)
def _static_component_template():
    from native import import_path

    stock = Package(game().read(STATIC_SOURCE))
    for export in stock.exports:
        if export.name != "StaticMeshComponent0":
            continue
        reader = Reader(stock.export_bytes(export))
        if reader.header_full() != ([4, 163, 164], []):
            continue
        ref = reader.i32()
        if ref < 0 and import_path(stock, ref).endswith("/SM_GreElaBldShedA"):
            reader.raw(48)
            if reader.d[reader.p:] == TAILS[163]:
                return export
    raise ValueError("Stock building component layout changed.")


def encode_structure(placement, fit, level, index, mesh_path, *, rock_material=None, background=False):
    """Use the same component class and mesh material slots as stock buildings."""
    from native import import_path

    source, actor, tail, mesh_ref = variant_template(mesh_path)
    static = _static_component_template()
    rotation = np.asarray(fit["rotation"])
    axes = np.asarray(placement["axes"]) @ rotation
    position = (np.asarray(placement["position"]) @ rotation + fit["origin_ue_m"]) * 100
    forward, right, up = axes
    angles = np.degrees([
        math.atan2(forward[2], np.linalg.norm(forward[:2])),
        math.atan2(forward[1], forward[0]),
        math.atan2(-right[2], up[2]),
    ])
    scale = np.full(3, float(placement["scale"]))
    if background:
        scale[2] *= placement.get("height_scale", 1.)
    no_collision = _hdr_for([28], [4]) + struct.pack("<II", source.names.index("NoCollision"), 0)
    fields = [4, 142, 163, 164, 165]
    slots = b''
    refs = []
    if rock_material:
        from native import add_materials
        source, materials = add_materials(source, game(), [rock_material])
        refs.append(materials[rock_material])
        fields.insert(1, 42)
        slots = struct.pack('<ii', 1, refs[0])
    # The far mountains are landscape silhouettes, outside the shadow range.
    zeros = [82, 87] if background else []
    ident = new_cell_id("ContourStatic/" + mesh_path, index)
    trailer = TAILS[163]
    if background:
        from desert_relief import MOUNT
        if mesh_path == MOUNT:
            from desert_foothill import painted_tail
            trailer = painted_tail(ident, native_mesh(mesh_path))
    payload = (_hdr_for(fields, zeros) + struct.pack("<i", mesh_ref) + slots + no_collision
               + struct.pack("<9d", *position, *angles, *scale) + trailer)
    saved = _cell_package(source, actor, tail, level, ident, payload, static=static, mesh_ref=mesh_ref,
                          extra_refs=refs)
    component = saved.exports[1]
    dependencies = groups(saved.d, saved.dep_hdr_off, saved.dep_entries_off, 1)
    if (component.class_index != static.class_index or component.template_index != static.template_index
            or component.name != "StaticMeshComponent0" or import_path(saved, mesh_ref) != mesh_path
            or dependencies[2] != [mesh_ref, *refs] or saved.export_bytes(component) != payload
            or (refs and import_path(saved, refs[0]) != rock_material)):
        raise ValueError("Native structure component readback failed.")
    bounds = mesh_corners(mesh_path) @ (axes * scale[:, None]) + position
    result = saved.d
    return result, dict(copy_id=ident, bounds_cm=[bounds.min(axis=0).tolist(), bounds.max(axis=0).tolist()],
                        instances=1, hidden_slots=0, bytes=len(result), position_error_cm=0,
                        actor_class="Actor", component=STATIC_COMPONENT)


def _cell_package(source, actor, tail, level, ident, component_body, *, static=None, mesh_ref=None,
                  local_material=None, component_name='StaticMeshComponent0', extra_refs=()):
    actor_tail = tail.replace(bytes.fromhex("fc9eb3d24fb5c24ebd8d41fde3e7eaf0"),
                              hashlib.md5(("contour-native/"+ident).encode()).digest())
    root = 2 if static else 43
    components = [2] if static else [2, 43]
    actor_body = _hdr_for([57, 77]) + struct.pack(f"<{2+len(components)}i", root, len(components), *components) + actor_tail
    level_body = bytearray(source.export_bytes(source.exports[9]))
    marker = struct.pack("<8i",7,48,0,41,9,38,40,39)
    at = level_body.find(marker)
    if at < 0 or level_body.count(marker) != 1:
        raise ValueError("Native actor array changed.")
    struct.pack_into("<7i", level_body, at+4, 48, 0, 0, 0, 38, 0, 0)
    names = source.names
    if static:
        if component_name not in names:
            names = [*names, component_name]
    pk = Package(rewrite_package(source, {1: bytes(component_body), 37: actor_body, 9: bytes(level_body)},
                                 names if static else None))
    raw = bytearray(pk.d)
    struct.pack_into("<Q", raw, pk.export_map_off+72*37+32, actor.class_index)
    struct.pack_into("<Q", raw, pk.export_map_off+72*37+48, actor.template_index)
    # Keep the unused source components off the live actor.
    detached = (12, 13, 42) if static else (12, 13)
    for index in detached:
        struct.pack_into("<Q", raw, pk.export_map_off+72*index+24, 8)
    if static:
        offset = pk.export_map_off+72
        struct.pack_into("<II", raw, offset+16, names.index(component_name), 0)
        struct.pack_into("<Q", raw, offset+32, static.class_index)
        struct.pack_into("<Q", raw, offset+48, static.template_index)
    pk = Package(bytes(raw))
    dep = groups(pk.d, pk.dep_hdr_off, pk.dep_entries_off, 9)
    dep[2] = [11, 48, 38]
    changes = {37: [[10], [], components, []], 9: dep,
               12: [[9], [], [], []], 13: [[9], [], [], []]}
    changes[42] = [[9 if static else 38], [], [], []]
    if static:
        changes[1] = [[38], [], [mesh_ref, *extra_refs], []]
    pk = replace(pk, changes)
    result = copy_cell_package(pk.d, "/Game/Levels/GreeceS3Elatia", SOURCE.rsplit("/", 1)[-1][:-5], ident)
    rename = level_renamer("GreeceS3Elatia", level)
    if local_material:
        saved = Package(rename_package(result, lambda n: local_material.get(n) or rename(n)))
        imports = saved.imported_package_names()
        if any(imports.count(dst) != 1 or src in imports for src,dst in local_material.items()):
            raise ValueError('Forest foliage import failed readback.')
    else:
        saved = Package(rename_package(result, rename))
    if (saved.exports[37].class_index != actor.class_index or saved.exports[1].outer != 37
            or any(saved.exports[index].outer != 8 for index in detached)
            or saved.export_bytes(saved.exports[37]) != actor_body):
        raise ValueError("Native scenery actor ownership changed.")
    return saved


def forest_detail(mesh, pavement=False, extended=False):
    """LOD scale and fade distances in metres. Keep woody plants on their own materials."""
    if pavement:
        from munster_forest import DETAIL
        if mesh in DETAIL:
            return .85, *DETAIL[mesh]
    detail = {'SM_Stones_and_Pebbles_Pack_001': ((22, 40), (70, 105)),
              'SM_DeadBranchesqjuwd01': ((25, 52), (75, 125)),
              'SM_WildGrass01': ((42, 76), (100, 170)),
              'SM_Ribwort_01': ((42, 76), (100, 170)),
              'SM_Drygrass09': ((60, 95), (120, 195))}
    if not pavement:
        detail['SM_SmallRockUlxjdbiiw'] = ((32, 60), (80, 120))
    pair = detail.get(mesh.rsplit('/', 1)[-1])
    if pair:
        return (1., *pair[1]) if extended and not pavement else (.85, *pair[0])


def desert_detail(mesh):
    """Fade small Greece details in metres without shortening the shrub canopy."""
    name = mesh.rsplit('/', 1)[-1]
    if name.startswith('SM_PebblesMerge'):
        return 1., 48, 82
    if name.startswith('SM_GreElaSmallLimestone'):
        return 1., 90, 155
    if '/GroundCover/Greece/' in mesh:
        if 'Debri' in name:
            return .9, 48, 88
        if name.startswith(('SM_HighGrass', 'SM_Starwort')):
            return 1., 110, 185
        return 1., 82, 135


TREELINE = '/Game/Environments/RallyShared/Meshes/SM_TreelineBasePlane_Centered'
GREECE_LINE = '/Game/Environments/GreeceShared/Treelines/M_Treeline_Greece_dark'
PROXY_TREE = '/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03'


def _proxy_body(body, ref, plane, *, forest=False):
    """Build 26756580 HISM field 32 precedes StaticMesh (36)."""
    rd = Reader(body)
    fields, zeros = rd.header_full()
    if game().build != '26756580' or 32 in fields or 36 not in fields or 114 not in zeros or 119 not in zeros:
        raise ValueError('Unsupported distant foliage component.')
    if plane:
        if 74 not in fields:
            raise ValueError('Missing treeline material override.')
        return body
    needle = struct.pack('<i', ref)
    at = body.find(needle, rd.p)
    if at < 0 or body.count(needle) != 1 or any(32 < f < 36 for f in fields):
        raise ValueError('Ambiguous proxy mesh reference.')
    return (_hdr_for(sorted(fields+[32]), zeros) + body[rd.p:at]
            + struct.pack('<i', 4 if forest else 3) + body[at:])


@lru_cache(160)
def _dense_template(mesh, greece, count, forest=False, distant=False, pavement=False, extended=False, proxy=False,
                    *, desert=False, welsh_line=None):
    """Rebuild a stock HISM tree with contiguous 56-instance child subtrees."""
    if proxy:
        if forest:
            from forest_skyline import MATERIALS, SPRUCE_MESHES
            line = mesh == TREELINE and welsh_line in MATERIALS
            tree = mesh in SPRUCE_MESHES and welsh_line is None and distant
            if greece or pavement or not (line or tree):
                raise ValueError('Unexpected distant Welsh asset.')
        elif not greece or mesh not in (PROXY_TREE, TREELINE) or welsh_line is not None:
            raise ValueError('Unexpected distant Elatia asset.')
    pk,actor,tail,mesh_ref=variant_template(mesh,greece,forest)
    if proxy and mesh == TREELINE:
        pk = _apply_materials(pk, mesh_ref, [welsh_line or GREECE_LINE])
    body=pk.export_bytes(pk.exports[1])
    r=Reader(body);fields,zeros=r.header_full();head=r.p
    expected=[2,3,4,9,10,15,26,29,30,31,36,161,174,191,220,231]
    if not (fields in (expected,sorted(expected+[74])) and zeros==[216]):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    transform,native=find_instances(body)
    if native != CAPACITY:
        raise ValueError('Unsupported native slot count.')
    first_node,nodes=_cluster_tree(body,transform+128*native,native)
    if not (first_node+nodes*64==len(body)):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    groups,rem=divmod(count,native)
    if not (not rem and count in instance_bounds.CAPACITIES):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    # Offsets relative to this checked stock property header. Only the two permutations,
    # built/rendered counts, matrix bulk and tree depend on population.
    sort0=head; built=sort0+4+4*native
    rendered=built+111; reorder=rendered+8
    for at in (sort0,built,rendered,reorder,transform-4):
        if not (struct.unpack_from('<I',body,at)==(native,)):
            raise ValueError('Unsupported dense foliage template or cluster layout.')
    def permutation(at):return np.frombuffer(body,'<i4',native,at+4)
    arr=permutation(sort0);rev=permutation(reorder)
    if not (arr.min()>=0 and arr.max()<native and np.array_equal(rev[arr],np.arange(native))):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    leaf_order=np.arange(count,dtype='<i4').tobytes()
    size=struct.pack('<i',count)
    indexed=size+leaf_order
    # Keep the same stock hierarchy below each child. Breadth-first order keeps
    # siblings and their instance ranges contiguous for UE's HISM traversal.
    stock=[bytearray(body[first_node+64*i:first_node+64*(i+1)]) for i in range(nodes)]
    tree=[]
    todo=[(None,0)] if groups>1 else [(0,0)]
    for group,idx in todo:
        entry=stock[idx].copy()
        if group is None:
            children=[(k,0) for k in range(groups)]
            first,last=0,count-1
        else:
            lo=struct.unpack_from('<i',entry,12)[0];hi=struct.unpack_from('<i',entry,28)[0]
            children=[(group,i) for i in range(lo,hi+1)] if lo>=0 else []
            base,limit=struct.unpack_from('<ii',entry,32)
            first,last=group*native+base,group*native+limit
        a,b=(len(todo),len(todo)+len(children)-1) if children else (-1,-1)
        struct.pack_into('<i',entry,12,a);struct.pack_into('<i',entry,28,b)
        struct.pack_into('<ii',entry,32,first,last)
        tree.append(entry);todo.extend(children)
    if not (len(tree)==nodes*groups+(groups>1)):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    between=body[transform+128*native:first_node-4]
    if not (between==struct.pack('<IIII',4,0,0,64)):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    small=('/GroundCover/' in mesh or 'PebblesMerge' in mesh or 'SmallLimestone' in mesh)
    distances = b''
    if forest or desert:
        # Only ground detail. Leave all woody ranges, LOD scales and shadows alone.
        limits = forest_detail(mesh, pavement, extended) if forest else desert_detail(mesh)
        if limits:
            if game().build != '26756580':
                raise ValueError('Unexpected ground detail layout.')
            small = True
            fields = sorted(fields+[18, 20, 21])
            scale, start, end = limits
            distances = struct.pack('<fii', scale, start*100, end*100)
    if distant and (not (forest or desert) or '/Foliage/Trees/' not in mesh or game().build != '26756580'):
        raise ValueError('Unsupported distant tree shadow layout.')
    if small or distant or proxy:
        zeros = sorted(zeros + [114, 119])
    saved_header=_hdr_for(fields,zeros)
    rebuilt=(saved_header+indexed+size+body[built+4:rendered]+size+body[rendered+4:reorder]+distances+indexed+
             body[reorder+4+4*native:transform-4]+size+body[transform:transform+128*native]*groups+
             between+struct.pack('<i',len(tree))+b''.join(tree))
    result=Package(rewrite_package(pk,{1:rebuilt}))
    actual=result.export_bytes(result.exports[1]);rd=Reader(actual)
    if not (rd.header_full()==(fields,zeros)):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    if distances:
        at = rd.p+4+count*4+111+8
        if actual[at:at+12] != distances or struct.unpack_from('<i', actual, at+12)[0] != count:
            raise ValueError('Ground detail distances failed readback.')
    if not (find_instances(actual)[1]==count and _cluster_tree(actual,find_instances(actual)[0]+128*count,count)[1]==len(tree)):
        raise ValueError('Unsupported dense foliage template or cluster layout.')
    if proxy:
        patched = _proxy_body(actual, mesh_ref, mesh == TREELINE, forest=forest)
        result = Package(rewrite_package(result, {1:patched}))
    return result,actor,tail,mesh_ref


def encode(plants,fit,level,index,mesh_path=MESH,*,greece=False,dense=False,forest=False,distant=False,pavement=False,
           extended=False,legacy_order=False,mesh_cache=False,proxy=False,desert_packing=False,
           welsh_line=None):
    if ((welsh_line is not None and not (proxy and forest))
            or (proxy and forest and (not dense or legacy_order or pavement or mesh_cache))):
        raise ValueError('Unexpected Welsh treeline settings.')
    if desert_packing and (not dense or not greece or forest or legacy_order):
        raise ValueError("Unexpected desert cluster policy.")
    sizes = instance_bounds.CAPACITIES if desert_packing or (forest and proxy) else (56, 112, 224)
    if not 1 <= len(plants) <= (sizes[-1] if dense else CAPACITY):
        raise ValueError("Invalid native batch size.")
    capacity = next(n for n in sizes if n >= len(plants))
    desert = greece and not (forest or legacy_order or proxy)
    source,actor,tail,mesh_ref = (_dense_template(mesh_path, greece, capacity, forest, distant, pavement, extended,
                                                 proxy, desert=desert, welsh_line=welsh_line) if dense
                                 else variant_template(mesh_path, greece, forest))
    body=source.export_bytes(source.exports[1]);off,count=find_instances(body)
    if count!=capacity:raise ValueError("Instance count changed.")
    matrices=np.zeros((count,4,4),dtype="<f8");matrices[:,3,3]=1
    rotation=np.asarray(fit["rotation"]);origin=np.asarray(fit["origin_ue_m"])
    for i,p in enumerate(plants):
        matrices[i,:3,:3]=np.asarray(p["axes"])@rotation*p["scale"]
        matrices[i,3,:3]=(np.asarray(p["position"])@rotation+origin)*100-ROOT
    matrices[len(plants):,3,:3]=matrices[0,3,:3]
    # Only new editor groups opt into the checked mesh cache. Include any
    # declared padding in culling boxes without changing placement footprints.
    envelope = None
    if mesh_cache and not legacy_order:
        from mesh_bounds import envelope as read_envelope
        envelope = read_envelope(mesh_path)
    corners = envelope.corners if envelope is not None else mesh_corners(mesh_path)
    transformed=corners@matrices[:,:3,:3]+matrices[:,None,3,:3]
    bounds=np.stack([transformed.min(axis=1),transformed.max(axis=1)],axis=1)
    old=np.frombuffer(body,"<f8",count*16,off).reshape(count,4,4)
    cached=_instance_box(body,off-8,old[:,3,:3])
    tree=_cluster_tree(body,off+128*count,count)
    if cached is None or tree is None:raise ValueError("Missing native culling metadata.")
    node_lo=np.array(struct.unpack_from("<3f",body,tree[0]))
    node_hi=np.array(struct.unpack_from("<3f",body,tree[0]+16))
    offset=(cached[0]+cached[1]-node_lo-node_hi)/2
    if np.linalg.norm(offset)<50:offset[:]=0
    output=bytearray(body);output[off:off+128*count]=matrices.tobytes()
    low=bounds[:,0].min(axis=0);high=bounds[:,1].max(axis=0)
    instance_bounds.write(output,tree,matrices,bounds,offset,legacy=legacy_order)
    patched=0
    for at in _box_offsets(body,off-8,cached[0],cached[1],1.):
        if _fbox_ok(body,at):
            struct.pack_into("<6d",output,at,*low,*high);patched+=1
    old_c=(cached[0]+cached[1])/2;old_e=(cached[1]-cached[0])/2
    centre=(low+high)/2;extent=(high-low)/2
    for shift in (np.zeros(3),ROOT):
        for at in _box_offsets(body,off-8,old_c+shift,old_e,2.):
            if _bsb_ok(body,at):
                struct.pack_into("<7d",output,at,*(centre+shift),*extent,float(np.linalg.norm(extent)));patched+=1
    if not patched:raise ValueError("No native component bounds rewritten.")
    cache = envelope.payload if envelope is not None else None
    if cache is not None:
        output[instance_bounds.mesh_cache(output, count)] = cache
    ident=new_cell_id("ContourElatiaNative" if mesh_path==MESH else "ContourNative/"+mesh_path,index)
    material = welsh_line or overrides(greece, forest).get(mesh_path, (None, None))[1]
    local = None
    if forest and material in forest_grass.TUNING:
        local = {material: forest_grass.destination(level, material)}
        material = local[material]
    elif forest and mesh_path in forest_canopy.SLOTS:
        local = {s: forest_canopy.destination(level, s, skyline=proxy) for s in forest_canopy.SLOTS[mesh_path]
                 if s in forest_canopy.TUNING}
    saved = _cell_package(source, actor, tail, level, ident, output, local_material=local)
    result = saved.d
    if [e.name for e in saved.exports]!=[e.name for e in source.exports]:
        # Package and streaming names can be renamed; export identities cannot.
        expected=Package(rename_package(source.d,level_renamer("GreeceS3Elatia",level)))
        if [e.name for e in saved.exports]!=[e.name for e in expected.exports]:
            raise ValueError("An export identity changed during native conversion.")
    if saved.exports[42].outer!=37:
        raise ValueError("Native foliage lost its live owner.")
    reread=saved.export_bytes(saved.exports[1]);where,n=find_instances(reread)
    actual=np.frombuffer(reread,"<f8",n*16,where).reshape(n,4,4)
    if not np.array_equal(actual,matrices):
        raise ValueError('Native transforms changed during encoding.')
    from native import import_path
    if import_path(saved,mesh_ref)!=mesh_path:raise ValueError('Native mesh import lost.')
    if proxy:
        reader = Reader(reread)
        fields, zeros = reader.header_full()
        if 114 not in zeros or 119 not in zeros:
            raise ValueError('Distant foliage shadow settings changed.')
        at = reread.index(struct.pack('<i', mesh_ref), reader.p)
        if mesh_path == TREELINE:
            count_ref, mat = struct.unpack_from('<ii', reread, at+4)
            if 74 not in fields or count_ref != 1 or import_path(saved, mat) != (welsh_line or GREECE_LINE):
                raise ValueError('Treeline material changed.')
        elif 32 not in fields or struct.unpack_from('<i', reread, at-4)[0] != (4 if forest else 3):
            raise ValueError('Distant tree lost the forced LOD.')
    actual_tree=_cluster_tree(reread,where+128*n,n)
    if actual_tree!=tree:
        raise ValueError('Native hierarchy changed during encoding.')
    instance_bounds.verify(reread,actual_tree,bounds,offset,legacy=legacy_order)
    if cache is not None and reread[instance_bounds.mesh_cache(reread, n)] != cache:
        raise ValueError("Native group did not retain its source mesh bounds.")
    world_bounds=[(low+ROOT).tolist(),(high+ROOT).tolist()]
    return result,{"copy_id":ident,"bounds_cm":world_bounds,"instances":len(plants),
                   "hidden_slots":count-len(plants),"bytes":len(result),"cluster_nodes":tree[1],
                   "position_error_cm":0,"actor_class":"Actor","component":"HierarchicalInstancedStaticMeshComponent",
                   **({'mesh_bounds_cache': envelope.source} if envelope is not None else {}),
                   **({'material_override': material} if material else {}),
                   **({'canopy_overrides': list(local.values())} if local and not material else {}),
                   "runtime":"Unverified. Source PCG exports remain detached and require runtime lifecycle validation."}
