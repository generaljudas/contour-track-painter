"""Resize only the private ACR physics brush and Forward cell's content bounds."""
import struct

import numpy as np
from stagegen.extract.unversioned import Reader

from host import FORWARD
from native import export_index, unique


def physics_brush(pk):
    owner=unique((i for i,e in enumerate(pk.exports) if e.name.startswith('PhysicsWorldBounds_')),'physics bounds actor')
    brush=unique((i for i,e in enumerate(pk.exports) if e.outer==owner and e.name=='BrushComponent0'),'bounds brush')
    d=pk.export_bytes(pk.exports[brush])
    r=Reader(d)
    if r.header()!=[0,1,73,118]: raise ValueError('Unexpected physics BrushComponent layout')
    model,body=r.i32()-1,r.i32()-1
    r.u8()
    loc_at=r.p
    loc=np.frombuffer(r.raw(24),'<f8').copy()
    if r.raw(8)!=bytes(8) or len(d)!=r.p: raise ValueError('Unexpected physics brush trailer')
    if (pk.exports[model].name,pk.exports[body].name)!=('Model_1','BodySetup_0'):
        raise ValueError('Unexpected physics brush partners')
    bsp=pk.export_bytes(pk.exports[model])
    # The UModel begins with its native FBoxSphereBounds after the 8-byte header.
    origin=np.frombuffer(bsp,'<f8',count=3,offset=8)
    half=np.frombuffer(bsp,'<f8',count=3,offset=32).copy()
    radius=struct.unpack_from('<d',bsp,56)[0]
    if np.any(origin!=0) or np.any(half<=0) or not np.isclose(np.linalg.norm(half),radius,rtol=1e-7):
        raise ValueError('Could not read BSP model bounds')
    return (brush,model,body),loc_at,loc,half


def extent_edits(d,old_half,new_half):
    edits=[]
    for axis in range(3):
        for sign in (-1,1):
            for fmt in ('<f','<d'):
                old=struct.pack(fmt,sign*old_half[axis])
                new=struct.pack(fmt,sign*new_half[axis])
                p=d.find(old)
                while p>=0:
                    edits.append((p,len(old),new))
                    p=d.find(old,p+len(old))
    edits.sort()
    result=bytearray(d)
    end=0
    for start,size,new in edits:
        if start<end: raise ValueError('Ambiguous physics volume scalar')
        end=start+size
        result[start:end]=new
    return result,len(edits)


def apply_bounds(pk,road,payload):
    if 'native_bounds_m' not in road: return
    box=np.asarray(road['native_bounds_m'])
    (brush,model,body),loc_at,_,half=physics_brush(pk)
    centre=box.mean(axis=0)*100
    new_half=(box[1]-box[0])*50
    d=bytearray(pk.export_bytes(pk.exports[brush]))
    struct.pack_into('<3d',d,loc_at,*centre)
    payload[brush]=d
    for i in (model,body):
        d,hits=extent_edits(pk.export_bytes(pk.exports[i]),half,new_half)
        if hits<12: raise ValueError('Expected convex brush extent copies in '+pk.exports[i].name)
        if i==model: struct.pack_into('<d',d,56,np.linalg.norm(new_half))
        payload[i]=d
    forward=export_index(pk,FORWARD)
    cell_data=pk.export_bytes(pk.exports[forward])
    if Reader(cell_data).header_full()!=([0,3,9,11],[]):
        raise ValueError('Forward cell no longer has the verified non-spatial host layout')
    index=unique((i for i,e in enumerate(pk.exports) if e.outer==forward and e.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_')),'forward cell data')
    d=bytearray(pk.export_bytes(pk.exports[index]))
    r=Reader(d)
    if r.header()!=[1,2,4,6]: raise ValueError('Unsupported Forward cell metadata layout')
    extent=r.f32()/100
    at=r.p
    bounds=np.array(struct.unpack('<6d',r.raw(48))).reshape(2,3)/100
    if r.u8()!=1 or r.fname(pk.names)!='MainGrid': raise ValueError('Unexpected Forward content box')
    # Keep the same grid, level, registration and 11.2 km-wide top-level cell.
    # Only its source content bounds change. The Forward data layer stays active.
    if np.abs(box[:,:2]).max()>=extent: raise ValueError('Expanded course exceeds the live top-level grid cell')
    bounds[0]=np.minimum(bounds[0],box[0])
    bounds[1]=np.maximum(bounds[1],box[1])
    struct.pack_into('<6d',d,at,*(bounds*100).ravel())
    payload[index]=d


def verify_bounds(stock,pk,road):
    (brush,model,body),_,loc,half=physics_brush(pk)
    box=np.array([loc-half,loc+half])/100
    if 'native_bounds_m' in road:
        np.testing.assert_allclose(box,road['native_bounds_m'],rtol=0,atol=1e-7)
        _,_,_,original=physics_brush(stock)
        for i in (model,body):
            old=stock.export_bytes(stock.exports[i])
            new=pk.export_bytes(pk.exports[i])
            expected,n=extent_edits(old,original,half)
            if i==model: struct.pack_into('<d',expected,56,np.linalg.norm(half))
            if n<12 or new!=expected: raise ValueError('Cooked convex/BSP volume mismatch')
    return box
