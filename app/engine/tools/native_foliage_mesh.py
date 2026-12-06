"""Read material sections and vertex attributes from selected local ACR foliage meshes."""
import struct

import numpy as np


def read_colors(data,offset,count,index_start):
    """Decode a native color stream or the empty stream used by static rocks."""
    if (data[offset:offset+2]==b'\x05\x00'
            and struct.unpack_from('<4I',data,offset+2)==(4,count,4,count)):
        return np.frombuffer(data,'<u4',count,offset+18).copy(),'native'
    if data[offset:offset+14]==b'\x05\x00'+bytes(12) and index_start==offset+22:
        return np.full(count,0xffffffff,dtype='<u4'),'default_white'
    raise ValueError('Unexpected cooked vertex-colour buffer')


def read_foliage(game,path):
    from native import import_path
    from stagegen.build.mesh_clip import find_lods
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package

    package=Package(game.read('acr/Content/'+path.removeprefix('/Game/')+'.uasset'))
    name=path.rsplit('/',1)[1]
    export, = [e for e in package.exports if e.name==name and e.public_hash]
    data=package.export_bytes(export)
    reader=Reader(data)
    present,_=reader.header_full()
    if 3 not in present:
        raise ValueError('Static mesh has no expected material slots')
    material_count=reader.u32()
    if not 1<=material_count<=32:
        raise ValueError('Unexpected static material count')
    materials=[]
    for _ in range(material_count):
        if reader.header_full()!=([0,1,2,3],[4]):
            raise ValueError('Unknown cooked static material layout')
        materials.append(import_path(package,reader.i32()))
        reader.raw(24)

    lods=find_lods(data)
    if not lods or not lods[0].index_bufs:
        raise ValueError('No readable visible mesh LOD')
    lod=lods[0]
    vertices=np.frombuffer(data,'<f4',lod.n*3,lod.pos_off).reshape(-1,3).astype(float)
    after_positions=lod.pos_off+lod.n*12
    if data[after_positions:after_positions+2]!=b'\x05\x00':
        raise ValueError('Unexpected static vertex buffer header')
    channels,count=struct.unpack_from('<II',data,after_positions+2)
    if count!=lod.n or not 1<=channels<=8:
        raise ValueError('Unexpected static UV channel count')
    tangent_header=after_positions+18
    if struct.unpack_from('<II',data,tangent_header)!=(8,lod.n):
        raise ValueError('Unexpected packed tangent buffer')
    tangent_start=tangent_header+8
    packed=np.frombuffer(data,np.int8,lod.n*8,tangent_start).reshape(-1,8)
    tangents=packed[:,:3].astype(float)/127
    normals=packed[:,4:7].astype(float)/127
    uv_header=tangent_start+8*lod.n
    if struct.unpack_from('<II',data,uv_header)!=(4,lod.n*channels):
        raise ValueError('Expected half-float UV channels')
    uv=np.frombuffer(data,'<f2',lod.n*channels*2,uv_header+8).reshape(lod.n,channels,2).astype(float)
    if not np.isfinite(uv).all() or not np.isfinite(normals).all():
        raise ValueError('Nonfinite native foliage attributes')
    if channels==1:
        uv=np.repeat(uv,2,axis=1)
    else:
        uv=uv[:,:2]
    color_header=uv_header+8+lod.n*channels*4
    colors,color_source=read_colors(data,color_header,lod.n,lod.index_bufs[0][0])
    offset,size,width=lod.index_bufs[0]
    indices=np.frombuffer(data,'<u4' if width==4 else '<u2',size//width,offset).astype(np.int64)
    # The selected native meshes expose LOD section records immediately after
    # the 05 08 array marker. Validate every index against each vertex range.
    marker=data.rfind(b'\x05\x08',0,lod.pos_off-18)
    if marker<0:
        raise ValueError('Native section array marker missing')
    section_count=struct.unpack_from('<I',data,marker+2)[0]
    if not 1<=section_count<=material_count or marker+6+40*section_count>lod.pos_off:
        raise ValueError('Unexpected native section array')
    sections=[]
    expected_first=0
    for i in range(section_count):
        material,first,triangles,low,high=struct.unpack_from('<5I',data,marker+6+40*i)
        end=first+3*triangles
        if (material>=len(materials) or first!=expected_first or end>len(indices)
                or high>=lod.n or low>high or triangles==0):
            raise ValueError('Invalid cooked material section')
        faces=indices[first:end].reshape(-1,3)
        if faces.min()<low or faces.max()>high:
            raise ValueError('Material section contains out-of-range vertices')
        sections.append(dict(material=materials[material],faces=faces))
        expected_first=end
    if expected_first!=len(indices):
        raise ValueError('Unassigned triangles in native foliage mesh')
    return dict(vertices=vertices,normals=normals,tangents=tangents,colors=colors,uv=uv,sections=sections,
                color_source=color_source)
