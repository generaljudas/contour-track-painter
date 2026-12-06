"""Small UE 5.6 procedural section codec. Layout cross-checked against acr-ref/ProcMesh.cs."""
import io
import struct
from collections import defaultdict

import numpy as np
from stagegen.build.writers import _hdr_for
from stagegen.extract.unversioned import Reader

from scene import layers

ORIGIN = np.array([-1000.,920.,505.])  # UE-aligned metres inside Hafren's physics bounds
MATERIALS = {
    'road':'/Game/Environments/WalesS4HafrenSouth/GravelMaterial/MI_WalesS4HafrenSouthGravelRoad1',
    'gravel':'/Game/Data/Gameplay/PhysicalMaterials/MI_SurfaceGravelHard',
    'soil':'/Game/Props/NatureMossy/MossyMoundsTkwwacofa/MI_MossyMoundsTkwwacofa',
    'bark':'/Game/Props/NatureMossy/MossyTreeLogRdeu3/MI_MossyTreeLogRdeu3',
    'needles':'/Game/Props/NatureMossy/MossyMoundsTkwwacofa/MI_MossyMoundsTkwwacofa',
    'heath':'/Game/Props/NatureMossy/MossyTreeQbtt7/MI_MossyTreeQbtt7',
    'slate':'/Game/Props/Nature/BoulderSnow/MI_NordicForestRockMossSnowB',
}


def make_sections(road, placements):
    batches=defaultdict(list)
    for name,m in layers(road,placements):
        mat={'shoulder':'gravel','ditch':'soil','verge':'soil','woodland':'soil','ridge':'soil'}.get(name,name)
        batches[mat].append(m)
    sections=[]
    for name,meshes in batches.items():
        verts=[]; triangles=[]
        for m in meshes:
            triangles.extend(np.asarray(m['triangles'])+len(verts))
            verts.extend(m['vertices'])
        sections.append((name,(np.asarray(verts)+ORIGIN)*100,np.asarray(triangles)))
    return sections


def _write_section_scalar(verts,triangles,road=False,road_columns=2,*,source_uv=None,source_normals=None,
                          source_tangents=None,source_colors=None):
    f=io.BytesIO()
    f.write(_hdr_for([0,1,2,4],[3]))
    f.write(struct.pack('<I',len(verts)))
    tri=verts[triangles]
    area=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    normals=np.zeros_like(verts) if source_normals is None else np.asarray(source_normals,dtype=float).copy()
    if source_normals is None:
        for col in triangles.T:
            np.add.at(normals,col,area)
    normals/=np.maximum(1e-12,np.linalg.norm(normals,axis=1))[:,None]
    vh=_hdr_for(list(range(8 if road else 6)))
    th=_hdr_for([0],[1])
    if road:
        rows=verts.reshape(-1,road_columns,3)/100
        mid=rows[:,road_columns//2] if road_columns%2 else rows.mean(axis=1)
        stations=np.r_[0,np.cumsum(np.linalg.norm(np.diff(mid[:,:2],axis=0),axis=1))]
        widths=np.linalg.norm(rows[:,-1]-rows[:,0],axis=1)
    for i,(v,n) in enumerate(zip(verts,normals)):
        if source_tangents is None:
            t=np.array([1.,0.,0.])-n*n[0]
        else:
            t=np.asarray(source_tangents[i],dtype=float).copy()
            t-=n*np.dot(n,t)
        if np.linalg.norm(t)<1e-6:
            t=np.array([0.,1.,0.])-n*n[1]
        t/=np.linalg.norm(t)
        if road:
            row=i//road_columns
            fraction=(i%road_columns)/(road_columns-1)
            if road_columns>2:
                # Survey rows have explicit wheel lines rather than uniform UV columns.
                fraction=np.linalg.norm(rows[row,i%road_columns,:2]-rows[row,0,:2])/np.linalg.norm(rows[row,-1,:2]-rows[row,0,:2])
            along=stations[row]
            across=(fraction-.5)*widths[row]
            uv=[across/2,along/3.6,fraction,along/7.2,0.5-across/5.5,along/100,0.5+across/5.5,along/100]
        elif source_uv is not None:
            uv=list(source_uv[i].ravel())
            if len(uv)!=4:
                raise ValueError('Expected two native UV channels')
        else:
            uv=list(v[:2]/350)*2
        color=(int(source_colors[i]) if source_colors is not None else (0x0a008000 if road else 0xffffffff))
        f.write(vh+struct.pack('<6d',*v,*n)+th+struct.pack(f'<3dI{len(uv)}d',*t,color,*uv))
    indices=np.ascontiguousarray(triangles[:,[0,2,1]],dtype='<u4')
    f.write(struct.pack('<I',indices.size)+indices.tobytes())
    f.write(struct.pack('<6dBB',*verts.min(axis=0),*verts.max(axis=0),1,1))
    return f.getvalue()


def write_section(verts,triangles,road=False,road_columns=2,*,source_uv=None,source_normals=None,
                  source_tangents=None,source_colors=None):
    """Use a vectorized equivalent for native foliage; retain the road codec."""
    if road or any(x is None for x in (source_uv,source_normals,source_tangents,source_colors)):
        return _write_section_scalar(verts,triangles,road,road_columns,source_uv=source_uv,
                                     source_normals=source_normals,source_tangents=source_tangents,
                                     source_colors=source_colors)
    verts=np.asarray(verts,dtype='<f8');triangles=np.asarray(triangles)
    normals=np.asarray(source_normals,dtype='<f8').copy()
    normals/=np.maximum(1e-12,np.linalg.norm(normals,axis=1))[:,None]
    tangents=np.asarray(source_tangents,dtype='<f8').copy()
    tangents-=normals*np.sum(normals*tangents,axis=1)[:,None]
    short=np.linalg.norm(tangents,axis=1)<1e-6
    tangents[short]=np.array([0.,1.,0.])-normals[short]*normals[short,1,None]
    tangents/=np.linalg.norm(tangents,axis=1)[:,None]
    uv=np.asarray(source_uv,dtype='<f8').reshape(-1,4)
    if len(uv)!=len(verts) or len(source_colors)!=len(verts):raise ValueError('Invalid native attributes')
    vh=_hdr_for(list(range(6)));th=_hdr_for([0],[1])
    dtype=np.dtype([('vh',f'V{len(vh)}'),('position','<f8',(3,)),('normal','<f8',(3,)),
                    ('th',f'V{len(th)}'),('tangent','<f8',(3,)),('color','<u4'),('uv','<f8',(4,))])
    vertices=np.empty(len(verts),dtype=dtype)
    vertices['vh']=np.void(vh);vertices['position']=verts;vertices['normal']=normals
    vertices['th']=np.void(th);vertices['tangent']=tangents;vertices['color']=source_colors;vertices['uv']=uv
    indices=np.ascontiguousarray(triangles[:,[0,2,1]],dtype='<u4')
    return b''.join((_hdr_for([0,1,2,4],[3]),struct.pack('<I',len(verts)),vertices.tobytes(),
                     struct.pack('<I',indices.size),indices.tobytes(),
                     struct.pack('<6dBB',*verts.min(axis=0),*verts.max(axis=0),1,1)))


def component(original,sections,refs,expected_parent,road_columns=2):
    r=Reader(original)
    if r.header()!=[2,3,5,124] or original[-12:-8]!=struct.pack('<i',expected_parent) or original[-8:]!=bytes(8):
        raise ValueError('Unexpected host procedural component layout')
    body_setup=r.i32()
    world=np.vstack([v for _,v,_ in sections])
    extent=(world.max(axis=0)-world.min(axis=0))/2
    centre=world.min(axis=0)+extent
    return b''.join([_hdr_for([2,3,5,7,124,133,134,135,136],[142]),
                     struct.pack('<iI',body_setup,len(sections)),
                     *(write_section(v,t,name=='road',road_columns) for name,v,t in sections),
                     _hdr_for([0,1,2]),struct.pack('<7d',*centre,*extent,np.linalg.norm(extent)),
                     struct.pack('<I',len(refs)),struct.pack(f'<{len(refs)}i',*refs),
                     struct.pack('<i4B',expected_parent,1,1,1,1),bytes(8)])


def read_component(data):
    r=Reader(data)
    present,zeros=r.header_full()
    shadow_fields=[47,52,61]
    active_shadow_fields=[i for i in shadow_fields if i in present]
    if (sorted(i for i in present if i not in shadow_fields)!=[2,3,5,7,124,133,134,135,136]
            or zeros!=[142] or active_shadow_fields not in ([],shadow_fields)):
        raise ValueError('Unexpected generated component flags')
    r.i32()
    meshes=[]
    for _ in range(r.u32()):
        if r.header_full()!=([0,1,2,4],[3]):
            raise ValueError('Expected visible render section with UE collision disabled')
        count=r.u32()
        if not count:raise ValueError('Empty visual section')
        start=r.p
        fields=r.header()
        if fields not in (list(range(6)),list(range(8))):raise ValueError('Unexpected vertex')
        vh=_hdr_for(fields);th=_hdr_for([0],[1]);uv_bytes=16*(len(fields)-4)
        stride=len(vh)+48+len(th)+28+uv_bytes
        if start+count*stride>len(data):raise ValueError('Truncated vertex data')
        dtype=np.dtype([('vh',f'V{len(vh)}'),('position','<f8',(3,)),('normal','<f8',(3,)),
                        ('th',f'V{len(th)}'),('tail',f'V{28+uv_bytes}')])
        raw=np.frombuffer(data,dtype=dtype,count=count,offset=start)
        if np.any(raw['vh']!=np.void(vh)) or np.any(raw['th']!=np.void(th)):
            raise ValueError('Unexpected vertex or tangent header')
        verts=raw['position'].copy();r.p=start+count*stride
        indices=np.frombuffer(r.raw(r.u32()*4),dtype='<u4').reshape(-1,3)
        bounds=struct.unpack('<6dBB',r.raw(50))
        if bounds[-2:]!=(1,1) or indices.max()>=len(verts):
            raise ValueError('Invalid visible section bounds or index')
        meshes.append((verts,indices))
    if r.header()!=[0,1,2]:
        raise ValueError('Missing component bounds')
    r.raw(56)
    refs=[r.i32() for _ in range(r.u32())]
    if all(i in present for i in shadow_fields) and r.raw(3)!=b'\x01\x01\x01':
        raise ValueError('Invalid generated shadow flags')
    if len(refs)!=len(meshes) or len(data)-r.p!=16:
        raise ValueError('Bad material slots or component trailer')
    return meshes,refs
