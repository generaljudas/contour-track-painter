"""Cook the photo-scanned atlas and rebind only the visual banks of an ACR stage."""
import hashlib
import io
import struct

import numpy as np
from PIL import Image

from goldhill_bend_native import MAT_SOURCE, MATERIAL_SETS, asset_file, with_dependencies
from goldhill_ground import MATERIAL, SIZE, bake, selected_faces
from native import add_materials, import_path
from procmesh import read_component
from stagegen.build.rename import rename_package
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package


FORMATS = {'BaseColor':('PF_DXT1','DXT1',128,8), 'Normal':('PF_BC5','BC5',148,16),
           'Packed':('PF_DXT5','DXT5',128,16)}
TEMPLATES = next(iter(MATERIAL_SETS.values()))


def texture_asset(template,new_name,image,channel):
    """Fill a checked native 4K texture layout with a newly baked mip chain."""
    fmt,dds_format,dds_header,block_bytes = FORMATS[channel]
    source = Package(template)
    if len(source.exports)!=1 or fmt not in source.names:
        raise ValueError('Unexpected native texture template')
    short = new_name.rsplit('/',1)[1]
    rename = {source.name:new_name,source.exports[0].name:short}
    package = Package(rename_package(template,lambda s:rename.get(s,s)))
    old = package.export_bytes(package.exports[0])
    body = bytearray(old)
    tag = fmt.encode()+b'\0'
    at = old.index(tag)+len(tag)
    if old.count(tag)!=1 or struct.unpack_from('<2I',old,at)!=(0,13):
        raise ValueError('Unexpected cooked texture header')
    # The six large mips live in IoStore bulk, with the seven smallest inline.
    # Both size and byte offsets are validated against the original map table.
    offset = at+8
    map_start = package.imported_hashes_off-13*32
    if struct.unpack_from('<Q',package.d,map_start-8)[0]!=13*32:
        raise ValueError('Unexpected 4K texture bulk table')
    bulk = bytearray()
    for lod in range(13):
        side = SIZE>>lod
        pixels = image if lod==0 else image.resize((side,side),Image.Resampling.BOX)
        buffer = io.BytesIO()
        pixels.save(buffer,format='DDS',pixel_format=dds_format)
        encoded = buffer.getvalue()
        data = encoded[dds_header:]
        size = ((side+3)//4)**2*block_bytes
        entry = struct.unpack_from('<QQQI',package.d,map_start+32*lod)
        same_format = encoded[:4]==b'DDS ' and len(data)==size
        if not same_format or entry[1]!=(1<<64)-1 or entry[2]!=size:
            raise ValueError('Unexpected compressed mip')
        dimension_offset = offset+4+(size if lod>=6 else 0)
        if struct.unpack_from('<I',body,offset)[0]!=lod or struct.unpack_from('<3I',body,dimension_offset)!=(side,side,1):
            raise ValueError('Invalid texture dimensions at mip '+str(lod))
        if lod<6:
            if entry[0]!=len(bulk) or entry[3]!=0x10501:
                raise ValueError('Invalid streamed bulk offset')
            bulk.extend(data)
        else:
            if entry[3]!=0x48:
                raise ValueError('Invalid inline bulk flag')
            body[offset+4:dimension_offset] = data
        offset = dimension_offset+12
        if lod in (0,6):
            # Decode the written bytes as a DDS and confirm the compressor emitted
            # the requested dimensions and quantization.
            restored = Image.open(io.BytesIO(encoded)).convert('RGB')
            a = np.asarray(pixels,dtype=np.int16)
            b = np.asarray(restored,dtype=np.int16)
            compared = 2 if dds_format=='BC5' else 3
            if np.mean(np.abs(a[:,:,:compared]-b[:,:,:compared]))>14:
                raise ValueError('Unexpected compression artefacts in '+channel)
    if len(body)-offset!=12 or body[offset:]!=bytes(12):
        raise ValueError('Unexpected texture trailer')
    cooked = rewrite_package(package,{0:bytes(body)})
    reopened = Package(cooked)
    if reopened.name!=new_name or reopened.export_bytes(reopened.exports[0])!=bytes(body):
        raise ValueError('Texture readback mismatch')
    return cooked, bytes(bulk)


def materials(game,images,art_path,material=MATERIAL):
    result = {}
    paths = []
    for original,channel in zip(TEMPLATES,FORMATS,strict=True):
        template = asset_file(original)
        new_name = art_path('T_GoldHillGround_'+channel)
        pk,bulk = texture_asset(game.read(template),new_name,images[channel],channel)
        paths.append(new_name)
        result[asset_file(new_name)] = (template,pk)
        result[asset_file(new_name).replace('.uasset','.ubulk')] = (template.replace('.uasset','.ubulk'),bulk)
    base_textures = ['/Game/Props/Rocks/Stones_and_Pebbles_Pack_'+s for s in ('BaseColor','Normal','L')]
    source = Package(game.read(asset_file(MAT_SOURCE)))
    template_body = source.export_bytes(source.exports[0])
    for channel in ('BaseColor','Normal','Occlusion','Roughness','Metallic'):
        parameter = source.names.index('Simple_Use_'+channel+'_Texture')
        enabled = struct.pack('<IIBiB',parameter,0,2,-1,1)
        if template_body.count(enabled)!=1:
            raise ValueError('Expected a compiled texture input for '+channel)
    names = dict(zip([MAT_SOURCE,*base_textures],[art_path(material),*paths],strict=True))
    shorts = {a.rsplit('/',1)[1]:b.rsplit('/',1)[1] for a,b in names.items()}
    mat = Package(rename_package(source.d,lambda s:names.get(s,shorts.get(s,s))))
    data = bytearray(mat.d)
    for i,ref in enumerate(source.imports):
        if ref>>62!=2:
            continue
        path = import_path(source,-i-1)
        if path in base_textures:
            cooked = Package(result[asset_file(names[path])][1])
            struct.pack_into('<Q',data,mat.imported_hashes_off+8*(ref&0xffffffff),cooked.exports[0].public_hash)
    cooked = Package(bytes(data))
    if set(cooked.imported_package_names())!=set(paths)|{'/Game/Materials/General/Masters/M_Simple'}:
        raise ValueError('Atlas PBR references did not round trip')
    result[asset_file(cooked.name)] = (asset_file(MAT_SOURCE),cooked.d)
    return result


def rebuild_sections(body,start,end,sections,refs,new_refs):
    tail = body[end:]
    table = len(tail)-16-4*len(refs)
    if len(sections)!=len(new_refs) or struct.unpack_from('<I',tail,table-4)[0]!=len(refs):
        raise ValueError('Invalid procedural material count')
    return (body[:start-4]+struct.pack('<I',len(sections))+b''.join(sections)+
            tail[:table-4]+struct.pack(f'<I{len(new_refs)}i',len(new_refs),*new_refs)+tail[-16:])


def slice_section(body,mesh):
    verts,faces = mesh
    r = Reader(body)
    r.header_full()
    n = r.u32()
    start = r.p
    fields = r.header()
    r.raw(48)
    r.header_full()
    r.raw(28+16*(len(fields)-4))
    stride = r.p-start
    finish = start+n*stride+4+12*len(faces)+50
    if n!=len(verts) or finish>len(body):
        raise ValueError('Invalid native section boundary')
    return start,stride,finish


def subset(body,vertices,faces,layout,bounds=None,*,tile_m=None):
    start,stride,_ = layout
    ids,indices = np.unique(faces,return_inverse=True)
    if not len(ids):
        raise ValueError('Empty ground section')
    verts = vertices[ids]
    raw = np.frombuffer(body,np.uint8,count=len(vertices)*stride,offset=start).reshape(-1,stride)[ids]
    if tile_m is not None:
        uv = verts[:,:2]/(100*tile_m)
        raw[:,-32:] = np.column_stack((uv,uv)).astype('<f8').view('u1')
    elif bounds is not None:
        lo,hi = bounds
        uv = (verts[:,:2]/100-lo)/(hi-lo)
        if np.min(uv)<0 or np.max(uv)>1:
            raise ValueError('Atlas UVs exceed their bound')
        raw[:,-32:] = np.column_stack((uv,uv)).astype('<f8').view('u1')
    return (body[:start-4]+struct.pack('<I',len(verts))+raw.tobytes()+
            struct.pack('<I',indices.size)+indices.astype('<u4').tobytes()+
            struct.pack('<6dBB',*verts.min(axis=0),*verts.max(axis=0),1,1))


def update_ground(old,game,frame,objects,folder,art_path,prior_art_path):
    from types import SimpleNamespace

    pk = Package(old)
    index, = [i for i,e in enumerate(pk.exports) if e.name=='MeshComponent'
              and pk.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    body = pk.export_bytes(pk.exports[index])
    meshes,refs = read_component(body)
    fixed = Reader(body)
    fixed.header_full()
    fixed.i32()
    n = fixed.u32()
    offset = fixed.p
    start = offset
    sections,layouts = [],[]
    for mesh in meshes:
        layout = slice_section(body[offset:],mesh)
        sections.append(body[offset:offset+layout[2]])
        layouts.append(layout)
        offset += layout[2]
    art_slots = [i for i,r in enumerate(refs) if import_path(pk,r) in
                 [prior_art_path(name) for name in MATERIAL_SETS]]
    if n!=len(meshes) or len(art_slots)!=2:
        raise ValueError('Unexpected shoulder and forest-floor sections')
    masks = {i:selected_faces(*meshes[i],frame) for i in art_slots}
    new_triangles = np.vstack([meshes[i][0][meshes[i][1][mask]].reshape(-1,3) for i,mask in masks.items()])
    bounds = (np.floor(new_triangles[:,:2].min(axis=0)/100)-.5,
              np.ceil(new_triangles[:,:2].max(axis=0)/100)+.5)
    images = bake(bounds,frame,objects,folder)
    assets = materials(game,images,art_path)
    resolver = SimpleNamespace(read=lambda path:assets[path][1])
    pk,imports = add_materials(pk,resolver,[art_path(MATERIAL)])
    ref = imports[art_path(MATERIAL)]
    pk = with_dependencies(pk,{index:[ref]})
    expected = []
    for i,mask in masks.items():
        verts,tri = meshes[i]
        old_section = sections[i]
        sections[i] = subset(old_section,verts,tri[~mask],layouts[i])
        sections.append(subset(old_section,verts,tri[mask],layouts[i],bounds))
        expected.append((i,verts[tri[~mask]],verts[tri[mask]]))
    refs_after = refs+[ref]*len(masks)
    new = rebuild_sections(body,start,offset,sections,refs,refs_after)
    data = rewrite_package(pk,{index:new})
    result = Package(data)
    cooked = result.export_bytes(result.exports[index])
    after,read_refs = read_component(cooked)
    if cooked[start:start+len(sections[0])]!=sections[0] or not np.array_equal(after[0][0],meshes[0][0]):
        raise ValueError('Road bytes changed during material bake')
    for j,(i,outside,inside) in enumerate(expected):
        np.testing.assert_array_equal(after[i][0][after[i][1]],outside)
        np.testing.assert_array_equal(after[n+j][0][after[n+j][1]],inside)
    for i,e in enumerate(result.exports):
        if i!=index and result.export_bytes(e)!=pk.export_bytes(pk.exports[i]):
            raise ValueError('A nonvisual export changed')
    if read_refs!=refs_after or any(import_path(result,v)!=art_path(MATERIAL) for v in read_refs[n:]):
        raise ValueError('Atlas binding readback failed')
    return data,assets,dict(atlas_resolution=[SIZE,SIZE], bounds_world_m=[v.tolist() for v in bounds],
                           ground_triangles=len(new_triangles)//3,
                           road_section_sha256=hashlib.sha256(sections[0]).hexdigest(),
                           visual_only=True)
