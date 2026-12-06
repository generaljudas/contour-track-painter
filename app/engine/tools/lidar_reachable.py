"""Read back the controlled Gold Hill contact-strip entrance against clean Hafren."""
import json

import numpy as np

from host import CELL,ROOT
from lidar_audit import cross2
from lidar_terrain import inside_loop
from triangle_index import TriangleIndex


RECIPE=ROOT/'recipes/gold-hill-stock-join.json'


def native_road_samples(xy,bf,pk):
    from native import import_path
    low,high=xy.min(0),xy.max(0)
    subsets=[]
    gravel=[]
    for m in bf.meshes:
        mat=import_path(pk,m.material_ref).rsplit('/',1)[-1]
        if not mat.startswith('PM_Surface'):continue
        xyz=m.vertices[:,[0,2,1]]
        if np.any(xyz[:,:2].min(0)>high) or np.any(xyz[:,:2].max(0)<low):continue
        tri=xyz[m.indices.reshape(-1,3)]
        use=(tri[:,:,:2].min(1)<=high).all(1)&(tri[:,:,:2].max(1)>=low).all(1)
        if use.any():
            subsets.append(tri[use])
            gravel.append(np.full(int(use.sum()),mat in ('PM_SurfaceGravelFine','PM_SurfaceGravelHard')))
    triangles=np.concatenate(subsets)
    gravel=np.concatenate(gravel)
    bins=TriangleIndex(triangles[:,:,:2].min(1)-1e-7,triangles[:,:,:2].max(1)+1e-7,6.)
    heights=[]
    on_gravel=[]
    for point in xy:
        ix=bins.at(*point)
        tri=triangles[ix]
        a,b=tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]
        den=cross2(a[:,:2],b[:,:2])
        ok=abs(den)>1.e-8
        diff=point-tri[:,0,:2]
        u=np.divide(cross2(diff,b[:,:2]),den,where=ok,out=np.zeros_like(den))
        v=np.divide(cross2(a[:,:2],diff),den,where=ok,out=np.zeros_like(den))
        hit=ok&(u>=-1e-6)&(v>=-1e-6)&(u+v<=1.000001)
        if not hit.any():raise ValueError('No stock surface beneath approach or surveyed wheel path')
        z=tri[:,0,2]+u*a[:,2]+v*b[:,2]
        highest=float(z[hit].max())
        heights.append(highest)
        on_gravel.append(np.any(gravel[ix]&hit&(z>=highest-.01)))
    return np.asarray(heights),np.asarray(on_gravel)


def leading_edge(placed,host_xy,stock_heights,relative_stations):
    # The approaching car can touch the strip's slanted leading edge before its
    # centre reaches station zero. Include both shoulders and both verges.
    tri=np.concatenate([v.astype('<f4').astype(float)[ix] for v,ix in placed.values()])
    a,b=tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]
    area=cross2(a[:,:2],b[:,:2])
    good=np.abs(area)>1.e-8
    height=stock_heights.copy()
    for i,xy in enumerate(host_xy.reshape(-1,2)):
        delta=xy-tri[:,0,:2]
        u=np.divide(cross2(delta,b[:,:2]),area,where=good,out=np.zeros_like(area))
        v=np.divide(cross2(a[:,:2],delta),area,where=good,out=np.zeros_like(area))
        inside=good&(u>=-1.e-7)&(v>=-1.e-7)&(u+v<=1.0000001)
        z=tri[:,0,2]+u*a[:,2]+v*b[:,2]
        if inside.any():height[i]=max(height[i],z[inside].max())
    increase=(height-stock_heights).reshape(-1,3)
    touched=np.where(increase.max(axis=1)>.001)[0]
    return dict(max_approach_height_increase_m=float(increase.max()),
                first_height_increase_station_from_join_m=float(relative_stations[touched[0]]) if len(touched) else None)


def joined_placement(meshes,length,source_hash,box,bf,pk,game):
    from stagegen.extract.zen import Package
    from stagegen.extract.splines import read_spline_points
    from lidar_join_clearance import verify_clearance
    recipe=json.loads(RECIPE.read_text())
    if game.build!=recipe['host_steam_build'] or source_hash!=recipe['source_road_sha256']:
        raise ValueError('Reviewed stock build or survey changed')
    if recipe['source_begin_m']!=0 or abs(length-recipe['source_end_m'])>.001:
        raise ValueError('Surveyed strip no longer has the reviewed station range')
    rot=np.asarray(recipe['local_to_ue_xy'])
    offset=np.asarray(recipe['translation_xyz_ue_m'])
    np.testing.assert_allclose(rot@rot.T,np.eye(2),atol=1.e-12)
    if abs(np.linalg.det(rot)-1)>1.e-12:raise ValueError('Expected a rigid rotation')
    placed={}
    for name,(rows,tri) in meshes.items():
        points=rows.reshape(-1,3).copy()
        points[:,:2]=points[:,:2]@rot
        placed[name]=(points+offset,tri)
    all_points=np.vstack([v for v,_ in placed.values()])
    bounds=np.stack((all_points.min(0),all_points.max(0)))
    if np.any(bounds[0]<box[0]) or np.any(bounds[1]>box[1]):raise ValueError('Strip outside stock physics')
    # Use coordinates at the same precision as the native contact payload.
    rows=placed['road'][0].astype('<f4').astype(float).reshape(-1,7,3)
    obstacles=verify_clearance(rows[:,3],bf,pk)
    stations=np.r_[0,np.cumsum(np.linalg.norm(np.diff(rows[:,3],axis=0),axis=1))]
    s=np.r_[np.arange(0,stations[-1],.5),stations[-1]]
    def at(grid,cols):
        return np.stack([np.stack([np.interp(s,stations,grid[:,j,k]) for k in range(3)],axis=1)
                         for j in cols],axis=1)
    wheel=at(rows,[2,3,4])
    fwd=Package(game.read(CELL))
    host=read_spline_points(fwd,'CenterSpline')[1]/100
    contour=read_spline_points(fwd,'ContourSpline')[1][:,:2]/100
    in_bounds=inside_loop(wheel[:,:,:2].reshape(-1,2),contour).reshape(wheel.shape[:2])
    if not in_bounds.all():raise ValueError('Measured wheel line leaves the original contour')
    h=np.r_[0,np.cumsum(np.linalg.norm(np.diff(host,axis=0),axis=1))]
    s0=recipe['stock_station_m']
    lead=np.arange(s0-30,s0+.01,.5)
    centre=np.column_stack([np.interp(lead,h,host[:,k]) for k in range(3)])
    normal=np.gradient(centre[:,:2],axis=0)[:,::-1]*[-1,1]
    normal/=np.linalg.norm(normal,axis=1)[:,None]
    host_xy=centre[:,None,:2]+normal[:,None,:]*np.array([-.85,0,.85])[None,:,None]
    xy=np.vstack((host_xy.reshape(-1,2),wheel[:,:,:2].reshape(-1,2)))
    z,gravel=native_road_samples(xy,bf,pk)
    n=host_xy.shape[0]*3
    delta=wheel[:,:,2]-z[n:].reshape(wheel.shape[:2])
    on_approach=gravel[:n].reshape(host_xy.shape[:2])
    if not on_approach.all() or not gravel[n:n+3].all():
        raise ValueError('Clean host approach and three wheel positions must hit original gravel')
    if np.min(delta)<-.025 or np.max(abs(delta[0]))>.15:
        raise ValueError('Donor contact intersects the surveyed wheel path or entrance step is too high')
    lead_edge=leading_edge(placed,host_xy,z[:n],lead-s0)
    if lead_edge['max_approach_height_increase_m']>.15:
        raise ValueError('Survey verge or leading edge blocks the approach')
    k=s<=30
    stats=dict(approach_checked=True,checked_driveable_prefix_m=float(s[-1]),
               placement_relative_to_stock_collision='joined',start_world_ue_m=offset.tolist(),
               local_to_ue_xy=rot.tolist(),stock_reference_station_m=s0,native_strip_bounds_m=bounds.tolist(),
               original_physics_brush_m=box.tolist(),stock_approach_m=float(lead[-1]-lead[0]),
               approach_gravel_wheel_checks=int(on_approach.size),survey_wheel_checks=int(delta.size),
               join_delta_m=delta[0].tolist(),first_30m_clearance_range_m=[float(delta[k].min()),float(delta[k].max())],
               full_strip_effect_on_entry=lead_edge,
               donor_clearance_range_m=[float(delta.min()),float(delta.max())],end_delta_m=delta[-1].tolist(),
               all_sampled_wheels_inside_stock_contour=True,stock_obstacle_check=obstacles,
               limitations='First 30–50 m only for a driving trial. Stop and reset before the elevated open end. In-game contact, visual clipping and reset have yet to be observed.')
    return placed,stats


def verify_saved_join():
    """Replay the saved join against installed stock packages without building a mod."""
    from functools import lru_cache
    from host import BAKED,LEVEL,StageFiles,load_reader,prepare_decoder
    from stage import save
    load_reader()
    prepare_decoder()
    from stagegen.build.writers import read_baked_full
    from stagegen.extract.zen import Package
    from lidar_bounds import physics_brush
    from lidar_collision_control import COURSE,strip_rows
    if not all((COURSE/file).is_file() for file in ('road.json','survey-build.json')):
        raise FileNotFoundError('Expected the Gold Hill survey build and reviewed road in '
                                'out/LidarFullStages/CreatorRallyGravelB. See README.md.')
    game=StageFiles()
    game.read=lru_cache(maxsize=3)(game.read)
    stock=Package(game.read(BAKED))
    _,_,centre,extent=physics_brush(Package(game.read(LEVEL)))
    bounds=np.stack((centre-extent,centre+extent))/100
    meshes,length,source_hash=strip_rows()
    _,stats=joined_placement(meshes,length,source_hash,bounds,read_baked_full(stock),stock,game)
    evidence=dict(build=game.build,source_road_sha256=source_hash,recipe=str(RECIPE.relative_to(ROOT)),**stats)
    path=ROOT/'out/LidarLoadDiagnosis/stock-join-verification.json'
    save(path,evidence)
    print(f"{stats['stock_obstacle_check']['tested_poses']} chassis poses, "
          f"{stats['survey_wheel_checks']} wheel checks. Evidence: {path}")
