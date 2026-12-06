# SPDX-License-Identifier: GPL-3.0-or-later
# Packaged field layouts from the reproducible Workshop cooker; no private USMAP input.
"""Host-specific forward streaming, visibility and wall edits for original LiDAR courses."""
import struct
from collections import Counter
from functools import lru_cache

import numpy as np
from stagegen.build import writers as W
from stagegen.build.level import decode_components, patched_payload
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package

from host import CELL, FORWARD, LEVEL, RESEARCH
from native import export_index, pose, unique
from lidar_bounds import apply_bounds
from procmesh import ORIGIN
from stagegen.extract.splines import read_spline_points


def property_map(build):
    if build != '26756580':
        raise ValueError('Unsupported ACR property layout')
    ref = ('', (4,), 1)
    flag = lambda name: (name, (1,), 1)
    hidden,visible = flag('bHidden'),flag('bVisible')
    return {
        'StaticMeshActor': {0:ref, 11:hidden},
        'DecalActor': {0:ref, 8:hidden},
        'WorldPartitionHLOD': {1:flag(''), 2:('',(9,'Guid'),1), 11:hidden},
        'BC_MyhTurbineA_C': {1:ref, 2:ref, 3:ref, 14:hidden},
        'SceneComponent': {13:visible},
        'InstancedStaticMeshComponent': {192:visible},
        'CrowdSkeletalMeshComponent': {
            3:ref, 72:ref, 73:ref, 117:('',(8,(4,)),1),
            234:('AttachParent',(4,),1), 238:('RelativeLocation',(9,'Vector'),1),
            239:('RelativeRotation',(9,'Rotator'),1)
        },
        'ProceduralMeshComponent': {
            47:flag('CastShadow'), 52:flag('bCastDynamicShadow'), 61:flag('bCastShadowAsTwoSided')
        }
    }


def class_fields(schema, cls):
    return schema[cls]


def skip_value(r,t):
    fixed={0:1,1:1,2:4,3:4,4:4,5:8,7:8,18:8,19:4,20:2,21:8,22:2,23:1,14:4}
    if t[0] in fixed: r.raw(fixed[t[0]])
    elif t[0]==9 and t[1] in ('Guid','Vector','Rotator'): r.raw(16 if t[1]=='Guid' else 24)
    elif t[0]==26: skip_value(r,t[1])
    elif t[0]==8:
        for _ in range(r.u32()): skip_value(r,t[1])
    else: raise ValueError(f'Unsupported property before visibility flag: {t}')


def bool_slot(data,fields,field,value):
    r=Reader(data)
    present,zeros=r.header_full()
    begin=r.p
    slot=unique((k for k,(n,t,dim) in fields.items() if n==field and t==(1,) and dim==1),field)
    if not value and slot not in present:
        return W._hdr_for(present,[*zeros,slot])+data[begin:]
    for f in present:
        if f>=slot: break
        _,t,dim=fields[f]
        for _ in range(dim): skip_value(r,t)
    tail=r.p+int(slot in present)
    return (W._hdr_for(sorted(set(present)|{slot}) if value else [p for p in present if p!=slot],
                       [k for k in zeros if k!=slot] if value else [*zeros,slot])
            +data[begin:r.p]+(b'\x01' if value else b'')+data[tail:])


REVERSE=('DataLayer_B42F85194792839167406C971316902E','DataLayer_C2CDF8EA4FD154BD45E63F93ACB7BD69')


def cell_layers(pk,data,layers=None):
    r=Reader(data)
    present,zeros=r.header_full()
    raw={}
    original=[]
    sizes={0:4,1:1,2:1,4:1,5:1,6:1,7:16,8:16,9:16,10:16,11:4}
    for f in present:
        start=r.p
        if f!=3: r.raw(sizes[f])
        else:
            for attr in r.header():
                if attr==0: r.u8()
                elif attr==1: original=[r.fname(pk.names) for _ in range(r.u32())]
                else: raise ValueError('Unexpected data layer field')
        raw[f]=data[start:r.p]
    if layers is None: return original
    raw[3]=W._hdr_for([1])+struct.pack('<I',len(layers))+b''.join(struct.pack('<II',pk.names.index(x),0) for x in layers)
    return W._hdr_for(sorted(raw),[f for f in zeros if f!=3])+b''.join(raw[f] for f in sorted(raw))+data[r.p:]


def main_world(fs,road,*,stock_layer_eligibility=False):
    pk=Package(fs.read(LEVEL))
    schema=property_map(fs.build)
    persistent=export_index(pk,'PersistentLevel')
    forward=pk.exports[export_index(pk,FORWARD)]
    terrain_cls=pk.exports[export_index(pk,'SM_WalesS4HafrenSouthTerrain0100')].class_index
    imports=pk.imported_package_names()
    payload={}
    counts=Counter()
    fields={}
    for i,e in enumerate(pk.exports):
        data=pk.export_bytes(e)
        if not stock_layer_eligibility and e.class_index==forward.class_index and e.name!=FORWARD:
            if 0 not in Reader(data).header(): continue
            old=cell_layers(pk,data)
            layers=[s for s in old if s in REVERSE] or [REVERSE[1]]
            if layers!=old: payload[i]=cell_layers(pk,data,layers)
            counts['reverse_only_cells']+=1
        if e.outer!=persistent: continue
        cls=None
        if e.name.startswith(('HLODTrack_','HLODTrees_')): cls='WorldPartitionHLOD'
        elif e.name.startswith(('StaticMeshActor_','SM_WalesS4HafrenSouthTerrain')):
            # The same display-name prefix is used by derived actors. Direct instances
            # have the same class as the four persistent terrain mesh actors.
            if e.class_index==terrain_cls: cls='StaticMeshActor'
            elif e.class_index>>62==2 and imports[(e.class_index>>32)&0x3fffffff].endswith('/BC_MyhTurbineA'):
                cls='BC_MyhTurbineA_C'
            else: raise ValueError(f'Unknown persistent static mesh actor class for {e.name}')
        elif e.name.startswith('DecalActor_'): cls='DecalActor'
        if cls:
            if cls not in fields: fields[cls]=class_fields(schema,cls)
            payload[i]=bool_slot(data,fields[cls],'bHidden',True)
            counts[cls]+=1
    # The treeline BP owns instanced components with large foliage arrays.
    # All are scene components; hiding each is sufficient without parsing BP arrays.
    bp=unique((i for i,e in enumerate(pk.exports) if e.outer==persistent and e.name.startswith('BP_TreelinesContainer_C_')),'treeline BP')
    for i,e in enumerate(pk.exports):
        if e.outer!=bp: continue
        if e.name=='DefaultSceneRoot': cls='SceneComponent'
        elif e.name.startswith('ISM_Var') and e.class_index==0x524f0817712f7018: cls='InstancedStaticMeshComponent'
        else: continue
        payload[i]=bool_slot(pk.export_bytes(e),class_fields(schema,cls),'bVisible',False)
        counts['treeline_components']+=1
    if counts['treeline_components']!=6: raise ValueError('Unexpected persistent treeline component layout')
    comp=unique((c for c in decode_components(pk) if c.root and pk.exports[c.owner].name.startswith('BC_PlayerStartsManager_C_')),'player starts')
    host_line=read_spline_points(Package(fs.read(CELL)),'CenterSpline')[1]
    nearest=np.argmin(np.linalg.norm(host_line-comp.loc,axis=1))
    delta=host_line[min(len(host_line)-1,nearest+1)]-host_line[max(0,nearest-1)]
    loc,rot=pose(road,6,0.8)
    rot[1]+=comp.rot[1]-np.degrees(np.arctan2(delta[1],delta[0]))
    payload[comp.export]=patched_payload(pk,comp,loc,rot)
    apply_bounds(pk,road,payload)
    return rewrite_package(pk,payload),dict(counts)


def reset_walls(cell,road):
    """Rigidly place existing query-only wall bodies around the new corridor, away from the road."""
    if 'finish_runout_m' in road:
        from lidar_walls import place_walls
        return place_walls(cell,road)
    pk=Package(cell)
    centre=(np.asarray(road['centre'])+ORIGIN)*100
    borders=(np.asarray(road['mesh']['vertices']).reshape(-1,2,3)+ORIGIN)*100
    span=borders[:,1]-borders[:,0]
    # Same contour as native.route_cell. Terrain can extend beyond this reset perimeter.
    loop=np.vstack((borders[:,0]-1.5*span,(borders[:,1]+1.5*span)[::-1],borders[:1,0]-1.5*span[:1]))
    station=np.r_[0,np.cumsum(np.linalg.norm(np.diff(loop[:,:2],axis=0),axis=1))]
    ds=np.diff(centre[:,:2],axis=0)
    lengths2=np.sum(ds*ds,axis=1)
    halfwidths=np.maximum(np.linalg.norm(borders[:-1,1,:2]-borders[:-1,0,:2],axis=1),
                          np.linalg.norm(borders[1:,1,:2]-borders[1:,0,:2],axis=1))/2
    def point(s):
        return np.asarray([np.interp(s,station,axis) for axis in loop.T])
    def clearance(points):
        result=float('inf')
        for xy in points[:,:2]:
            diff=xy-centre[:-1,:2]
            remaining=diff-np.clip(np.sum(diff*ds,axis=1)/lengths2,0,1)[:,None]*ds
            result=min(result,float(np.min(np.linalg.norm(remaining,axis=1)-halfwidths)))
        return result
    t=np.linspace(0,1,9)[:,None]
    # Stock wall upper/lower edges extend 9/1 m from its spline; stretch that
    # existing collision vertically to catch a vehicle leaving a sloping verge.
    roof,floor=1500,3000
    height_scale=(roof+floor)/1000
    payload={}
    along=0.
    placed=0
    minclear=float('inf')
    for i,e in enumerate(pk.exports):
        if not e.name.startswith('SplineMeshComponent_'): continue
        d=pk.export_bytes(e)
        r=Reader(d)
        if r.header_full()!=([0,3,5,16,130,154,189],[]) or d[-21]!=1:
            raise ValueError(f'Unsupported native reset wall {e.name}')
        start=r.p
        loc,rot,scale=[0,0,-100000],[0,0,0],[1,1,1]
        if along<station[-1]:
            vals={}
            for f in r.header():
                size=24 if f in (0,1,6,8) else 16 if f in (2,5,7,9) else 4
                raw=r.raw(size)
                if size==24: vals[f]=np.frombuffer(raw,'<f8')
            a,b,ta,tb=(vals.get(f,np.zeros(3)) for f in (0,6,1,8))
            diff=b[:2]-a[:2]
            length=np.linalg.norm(diff)
            if not 1<length<20000: raise ValueError(f'Unexpected stock wall length {length} cm')
            p,q=point(along),point(along+length)
            along+=length
            chord=q[:2]-p[:2]
            angle=np.arctan2(chord[1],chord[0])-np.arctan2(diff[1],diff[0])
            cs,sn=np.cos(angle),np.sin(angle)
            R=np.array([[cs,-sn],[sn,cs]])
            curve=(2*t**3-3*t*t+1)*a+(t**3-2*t*t+t)*ta+(-2*t**3+3*t*t)*b+(t**3-t*t)*tb
            curve[:,:2]=(curve[:,:2]-a[:2])@R.T+p[:2]
            free=clearance(curve)
            if free>=350 and np.linalg.norm(chord)>.8*length:
                loc=[*(p[:2]-R@a[:2]),(p[2]+q[2])/2-floor-height_scale*(a[2]-100)]
                rot=[0,np.degrees(angle),0]
                scale=[1,1,height_scale]
                minclear=min(minclear,free/100)
                placed+=1
        payload[i]=(W._hdr_for([0,3,5,16,130,154,175,176,177,189])+d[start:-21]
                    +struct.pack('<9d',*loc,*rot,*scale)+d[-21:])
    if not payload: raise ValueError('No reset walls found')
    if along<station[-1] or not placed: raise ValueError('Insufficient stock wall bodies for the new corridor')
    return rewrite_package(pk,payload),dict(placed=placed,sunk=len(payload)-placed,min_sampled_clearance_m=minclear)
