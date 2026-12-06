"""Append a surveyed collision strip to the known working private Hafren world."""
import argparse
import dataclasses
import json
import struct
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from deployment import digest
from host import BAKED, CELL, LEVEL, ROOT, StageFiles, load_reader, prepare_decoder
from lidar_host_control import LEVEL_NAME, OUTPUT as CONTROL, STEM as CONTROL_STEM
from lidar_stages import FULL_OUTPUT
from scene import fingerprint
from stage import lock_slot, save


OUTPUT=ROOT/'out/LidarGoldHillCollisionOnly'
STEM='pakchunk99-CreatorGoldHillCollisionOnly_9_P'
COURSE=FULL_OUTPUT/'CreatorRallyGravelB'
REACHABLE_OUTPUT=ROOT/'out/LidarGoldHillReachableCollision'
REACHABLE_STEM='pakchunk99-CreatorGoldHillReachableCollision_9_P'


def strip_rows():
    road=json.loads((COURSE/'road.json').read_text())
    expected=json.loads((COURSE/'survey-build.json').read_text())
    if fingerprint(road)!=expected['road_sha256']:
        raise ValueError('Gold Hill geometry differs from the documented survey build')
    stations=np.asarray(road['station'])
    end=int(np.argmin(abs(stations-180)))
    count=end+1
    meshes={}
    for name,m in [('road',road['driving_mesh']),*road['terrain'].items()]:
        if name=='survey-verge':continue  # The exterior raster is outside the contact experiment.
        columns=len(m['vertices'])//len(stations)
        v=np.asarray(m['vertices']).reshape(len(stations),columns,3)[:count]
        i=np.asarray(m['triangles'])
        meshes[name]=(v,i[np.all(i<count*columns,axis=1)])
    if set(meshes)!={'road','left-shoulder','left-verge','right-shoulder','right-verge'}:
        raise ValueError('Expected a seven-column Gold Hill road and four contact bands')
    return meshes,float(stations[end]),expected['road_sha256']


def simple_bounds(data):
    from stagegen.build.writers import SHAPE_SCHEMAS
    from stagegen.extract.unversioned import Reader
    lo,hi=[],[]
    r=Reader(data)
    for _ in range(r.u32()):
        for f in r.header():
            if f==3:
                r.i32()
                continue
            if f==4:
                r.raw(16)
                r.fstring()
                continue
            for _ in range(r.u32()):
                values={k:r.raw(SHAPE_SCHEMAS[f][k]) for k in r.header()}
                centre=np.frombuffer(values[0],'<f8')/100
                dims=({0:(2,3,4),1:(1,),2:(2,3)})[f]
                # Sum full dimensions, including axial capsule length. This bounds
                # every rotated primitive even if its authored dimensions are full lengths.
                radius=sum(abs(struct.unpack('<f',values[k])[0]) for k in dims)/100
                lo.append(centre-radius)
                hi.append(centre+radius)
    if r.u32()!=0 or r.p!=len(data):raise ValueError('Unexpected simple-shape trailer')
    return np.asarray(lo),np.asarray(hi)


def nearby_obstacles(bf,anchor):
    lo,hi=simple_bounds(bf.mid)
    def near(lo,hi):
        return np.all((lo[:,:2]<=anchor[:2]+260)&(hi[:,:2]>=anchor[:2]-260),axis=1)
    take=near(lo,hi)
    bounds=[(lo[take],hi[take])]
    for m in bf.meshes:
        v=m.vertices[:,[0,2,1]]
        if not near(v.min(axis=0)[None,:],v.max(axis=0)[None,:])[0]:continue
        tris=v[m.indices.reshape(-1,3)]
        lo,hi=tris.min(axis=1),tris.max(axis=1)
        take=near(lo,hi)
        bounds.append((lo[take],hi[take]))
    return tuple(np.concatenate(a) for a in zip(*bounds))


def ground_below(point,pk,bf):
    from lidar_audit import cross2
    from native import import_path
    highest=-np.inf
    for m in bf.meshes:
        if 'PM_Surface' not in import_path(pk,m.material_ref):
            continue
        v=m.vertices[:,[0,2,1]]
        if np.any(point[:2]<v[:,:2].min(0)) or np.any(point[:2]>v[:,:2].max(0)):
            continue
        tri=v[m.indices.reshape(-1,3)]
        ab,ac=tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]
        d=point[:2]-tri[:,0,:2]
        area=cross2(ab[:,:2],ac[:,:2])
        good=np.abs(area)>1e-7
        u=np.divide(cross2(d,ac[:,:2]),area,where=good,out=np.zeros_like(area))
        w=np.divide(cross2(ab[:,:2],d),area,where=good,out=np.zeros_like(area))
        inside=good&(u>=0)&(w>=0)&(u+w<=1)
        z=tri[:,0,2]+u*ab[:,2]+w*ac[:,2]
        hit=z[inside&(z<=point[2])]
        if len(hit):highest=max(highest,float(hit.max()))
    return None if not np.isfinite(highest) else float(point[2]-highest)


def search_anchor(strips,stock_line,j,box,bf):
    anchor=stock_line[j]
    tangent=stock_line[j+1,:2]-stock_line[j-1,:2]
    tangent/=np.linalg.norm(tangent)
    side=tangent[::-1]*[-1,1]
    donor_lo,donor_hi=nearby_obstacles(bf,anchor)
    best=None
    for sign in (-1,1):
        for angle in (20,45,70,90,120,160):
            rad=np.deg2rad(angle*sign)
            x=tangent*np.cos(rad)+side*np.sin(rad)
            rot=np.stack((x,x[::-1]*[-1,1]))
            origin=anchor.copy()
            origin[:2]+=side*sign*20
            xy=strips[:,:,:2]@rot+origin[:2]
            if np.max(abs(xy-anchor[:2]))>=250:raise ValueError('Placement left the investigated stock region')
            rows=np.concatenate([xy,strips[:,:,2:]],axis=2)
            # Conservative upper bound for every donor triangle or primitive whose
            # plan bounds could touch any part of each consecutive two-row slab.
            bands=np.concatenate([rows[:-1],rows[1:]],axis=1)
            lo,hi=bands.min(1),bands.max(1)
            above=-np.inf
            for low,high in zip(lo,hi):
                intersects=np.all((donor_lo[:,:2]<=high[:2]+.02)&(donor_hi[:,:2]>=low[:2]-.02),axis=1)
                if np.any(intersects):
                    above=max(above,float(donor_hi[intersects,2].max()-low[2]))
            if not np.isfinite(above):continue
            # Keep the collision strip clear of the stock route in plan as well.
            cl=xy[:,0]  # left road edge, since the road is the first mesh
            seg=np.diff(stock_line[:,:2],axis=0)
            delta=cl[:,None,:]-stock_line[None,:-1,:2]
            t=np.clip(np.sum(delta*seg,axis=2)/np.sum(seg*seg,axis=1),0,1)
            road_distance=np.min(np.linalg.norm(delta-t[:,:,None]*seg,axis=2))
            if road_distance<13:continue
            origin[2]=above+.5
            bounds=np.stack((lo.min(0),hi.max(0)))
            bounds[:,2]+=origin[2]
            if np.any(bounds[0]<box[0]+1) or np.any(bounds[1]>box[1]-1):continue
            score=np.linalg.norm(origin-anchor)
            if best is None or score<best[0]:
                best=(score,rot,origin.copy(),bounds,float(road_distance),anchor)
    return best


def place(meshes,stock_line,box,bf):
    # Test stock road knots in its opening kilometre. Choose the smallest surveyed-start
    # separation among the tested positions that leave all five strips collision-free.
    stations=np.r_[0,np.cumsum(np.linalg.norm(np.diff(stock_line,axis=0),axis=1))]
    strips=np.concatenate([v for v,_ in meshes.values()],axis=1)
    candidates=[]
    for s in (120,180,250,310,365,430,500,550,625,700,800,900):
        j=np.argmin(np.abs(stations-s))
        choice=search_anchor(strips,stock_line,j,box,bf)
        if choice is not None:candidates.append((choice,stations[j]))
    if not candidates:raise ValueError('No separated placement inside the original physics brush')
    (_,rot,origin,bounds,road_distance,anchor),station=min(candidates,key=lambda pair:pair[0][0])
    result={}
    for name,(v,i) in meshes.items():
        xyz=v.reshape(-1,3).copy()
        xyz[:,:2]=xyz[:,:2]@rot
        result[name]=(xyz+origin,i)
    return result,dict(start_world_ue_m=origin.tolist(),stock_reference_ue_m=anchor.tolist(),
                       start_distance_from_stock_reference_m=float(np.linalg.norm(origin-anchor)),
                       stock_reference_station_m=float(station),placement_relative_to_stock_collision='above',
                       minimum_donor_vertical_clearance_m_before_float_rounding=.5,
                       native_strip_bounds_m=bounds.tolist(),original_physics_brush_m=box.tolist(),
                       nearest_stock_line_to_sampled_left_road_edge_m=road_distance,
                       plan_rotation_deg=float(np.degrees(np.arctan2(rot[0,1],rot[0,0]))))


def append_bodies(pk,bf,extra):
    from stagegen.build import writers as w
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.unversioned import Reader
    data=pk.export_bytes(pk.exports[0])
    mid=data.index(bf.mid)
    if data.find(bf.mid,mid+1)!=-1:raise ValueError('Ambiguous stock collision-section boundary')
    generated=w.baked_payload_full(bf,extra)
    chunks=generated[len(bf.top)+4:generated.index(bf.mid)]
    start=mid+len(bf.mid)
    r=Reader(data,start)
    additions=[]
    for _ in range(r.u32()):
        key=r.i32()
        r.raw(6)
        if r.u32()!=0:raise ValueError('Unsupported sparse map')
        size_at=r.p
        count=r.u32()
        for _ in range(count):
            for f in r.header():
                if f not in (0,1):raise ValueError('Unexpected stride')
                r.u32()
        if pk.names[key]=='None':
            additions.append((size_at,r.p,count))
    if len(additions)!=1:raise ValueError('Missing always-active collision group')
    at,end,count=additions[0]
    total=len(bf.meshes)
    # Keep all stock mesh serialization, every old stride in its original order,
    # and all simple shapes. Only the two counts and the new group entry are inserted.
    span=w._hdr_for([0,1])+struct.pack('<ii',total,len(extra))
    result=(bf.top+struct.pack('<I',total+len(extra))+data[len(bf.top)+4:mid]+chunks+
            data[mid:at]+struct.pack('<I',count+1)+data[at+4:end]+span+data[end:])
    return rewrite_package(pk,{0:result})


def verify_strides(original,updated,stock_bf,modified_bf,count):
    from stagegen.build.writers import _read_list
    from stagegen.extract.unversioned import Reader
    def groups(pk,bf):
        data=pk.export_bytes(pk.exports[0])
        return _read_list(Reader(data,data.index(bf.mid)+len(bf.mid)))
    old=groups(original,stock_bf)
    new=groups(updated,modified_bf)
    expected=[(k,z,h,r+([(len(stock_bf.meshes),count)] if original.names[k]=='None' else []))
              for k,z,h,r in old]
    if new!=expected:
        raise ValueError('Stock actor/layer strides changed outside the single additional range')
    return {original.names[k]:len(r) for k,_,_,r in old}


def build(*,reachable=False):
    load_reader()
    prepare_decoder()
    from lidar_bounds import physics_brush
    from lidar_native import pack_world
    from native import import_path
    from stagegen.build import writers as w
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    output,stem=(REACHABLE_OUTPUT,REACHABLE_STEM) if reachable else (OUTPUT,STEM)
    game=StageFiles()
    game.read=lru_cache(maxsize=200)(game.read)
    previous=json.loads((CONTROL/'host-audit.json').read_text())
    if game.build!=previous['build']:raise ValueError('Clean control build changed')
    for n,r in previous['files'].items():
        if digest(CONTROL/n)!=r['sha256']:raise ValueError('Clean host control differs: '+n)
    old=Package(game.read(BAKED))
    bf=w.read_baked_full(old)
    mats={import_path(old,m.material_ref).rsplit('/',1)[-1]:m.material_ref for m in bf.meshes}
    _,_,loc,half=physics_brush(Package(game.read(LEVEL)))
    box=np.stack((loc-half,loc+half))/100
    surveyed,length,source_hash=strip_rows()
    if reachable:
        from lidar_reachable import joined_placement
        placed,position=joined_placement(surveyed,length,source_hash,box,bf,old,game)
    else:
        placed,position=place(surveyed,read_spline_points(Package(game.read(CELL)),'CenterSpline')[1]/100,box,bf)
    extra=[]
    template=bf.meshes[10]
    if old.names[template.group]!='None':raise ValueError('Non-default collision template')
    for key,(xyz,tri) in placed.items():
        mat='PM_SurfaceGravelFine' if key=='road' else ('PM_SurfaceGravelHard' if 'shoulder' in key else 'PM_SurfaceGrassWales')
        extra.append(dataclasses.replace(template,vertices=xyz[:,[0,2,1]].astype('<f4'),
                      indices=tri[:,[0,2,1]].astype('<u4').ravel(),material_ref=mats[mat]))
    updated=append_bodies(old,bf,extra)
    base=Container(str(CONTROL/(CONTROL_STEM+'.utoc')))
    with tempfile.TemporaryDirectory(prefix='build-',dir=output) as tmp:
        files,new=pack_world(game,LEVEL_NAME,{BAKED:updated},Path(tmp)/stem)
        if set(base.files)!=set(new.files):raise ValueError('Archive inventory differs')
        changed=[p for p in new.files if base.read(p)!=new.read(p)]
        if changed!=[files[BAKED]]:raise ValueError('Unexpected payload change: '+str(changed))
        stock=Package(base.read(files[BAKED]))
        result=Package(new.read(files[BAKED]))
        rb=w.read_baked_full(result)
        stock_strides=verify_strides(stock,result,bf,rb,len(extra))
        verify=w.check_baked(result)
        stock_bytes=stock.export_bytes(stock.exports[0])
        new_bytes=result.export_bytes(result.exports[0])
        prefix=stock_bytes[len(bf.top)+4:stock_bytes.index(bf.mid)]
        if not new_bytes[len(bf.top)+4:].startswith(prefix) or rb.mid!=bf.mid or rb.rest!=bf.rest:
            raise ValueError('Stock mesh bytes, simple shapes, or final index lists changed')
        if len(rb.meshes)!=len(bf.meshes)+len(extra):raise ValueError('New mesh count differs')
        for source,decoded in zip(extra,rb.meshes[len(bf.meshes):],strict=True):
            if not (np.array_equal(source.vertices,decoded.vertices) and np.array_equal(source.indices,decoded.indices)
                    and source.material_ref==decoded.material_ref and decoded.group==template.group):
                raise ValueError('Unexpected sampled road, triangle, group or surface in cooked physics')
        first_centre=rb.meshes[len(bf.meshes)].vertices[3,[0,2,1]]
        position['surveyed_start_above_stock_surface_at_same_xy_m']=ground_below(first_centre,old,bf)
        hashes={p.name:dict(sha256=digest(p),bytes=p.stat().st_size) for p in Path(tmp).glob(stem+'.*')}
        report=dict(level=LEVEL_NAME,build=game.build,changed_package=changed[0],identical_named_payloads=len(new.files)-1,
                    clean_stock_meshes=len(bf.meshes),identical_stock_mesh_prefix_bytes=len(prefix),
                    identical_simple_shape_section_bytes=len(rb.mid),simple_shape_count=len(simple_bounds(rb.mid)[0]),
                    original_mesh_ranges_preserved=stock_strides,
                    added_meshes=len(extra),new_triangles=sum(len(m.indices)//3 for m in extra),surveyed_length_m=length,
                    survey_road_sha256=source_hash,placement=position,strict_parser=verify,files=hashes,
                    game_test='pending',purpose='Free Practice startup with additional native contact only; stock visible world, driving line, gates and spawn.')
        for name in hashes:(Path(tmp)/name).replace(output/name)
        save(output/'collision-only-audit.json',report)
        print(json.dumps({k:v for k,v in report.items() if k not in ('files','survey_road_sha256')},indent=2))
        return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reachable',action='store_true',help='use a vetted surface join in a separate comparison')
    args=parser.parse_args()
    lock_slot(REACHABLE_OUTPUT if args.reachable else OUTPUT)
    build(reachable=args.reachable)
