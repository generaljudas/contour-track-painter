"""Build continuous multi-kilometre gravel courses from USGS ALS, with a transfer preflight."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
import lidar_gravel as survey
import lidar_full_usgs_dtm as dtm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.local' / 'remixer-python'))
from scipy.spatial import cKDTree

COURSES = {
    'FallRiverAscent': dict(name='Old Fall River Ascent', way=173464922, near=(-105.67,40.416),
        start=475, length=4100, width=4.2, survey='CO_DRCOG_3_2020', level=10,
        authority='https://www.nps.gov/romo/planyourvisit/old_fall_river_road.htm'),
    'GoldHillDivide': dict(name='Gold Hill Divide', way=944673384, near=(-105.48,40.051),
        start=3850, length=4100, width=5.8, survey='CO_DRCOG_3_2020', level=9,
        authority='https://assets.bouldercounty.gov/wp-content/uploads/2019/04/boulder-county-non-paved-road-spreadsheet.pdf'),
}
OUT = ROOT / 'out' / 'LidarFullSources'
FALL_PRIOR_NODES=set('''9-318-347-254 9-319-347-254 10-637-695-508 10-637-695-509
10-638-694-508 10-638-695-508 10-638-695-509 10-639-694-508 10-639-695-508 10-639-695-509
11-1274-1390-1017 11-1274-1391-1017 11-1275-1390-1017 11-1275-1391-1017 11-1276-1390-1017
11-1276-1391-1018 11-1277-1389-1017 11-1277-1391-1018 11-1278-1389-1017 11-1278-1390-1018
11-1278-1391-1018 11-1279-1389-1017'''.split())
PINS = {
    'FallRiverAscent': ('a2370b991b5dc2c36e419b1154f2b71dbd2ce66066fc502317a2c685cfed9e40',
        '57f8554eaa785b4ecf2d9bb6dbf73e6fdf954439afef6210f060243f576ed77d',
        '968bf9eba85f30d5ee3426443ba6fe6ebcdf00ca154439e07fc77478567ee2be'),
    'GoldHillDivide': ('d90d596533730616464db9d4e4114a1876078c368c86487cdba6650ef6895164',
        'd279adaa287fb9bd6faca8fd8384024c27a3d24b9de2595376255155f5541978',
        'f14cefaaf3961170013a10c181ff2d249d649a4108b12f3e833f78ff5c3f2419'),
}


def mapped_line(cfg):
    url = f'https://api.openstreetmap.org/api/0.6/way/{cfg["way"]}/full.json'
    elements = survey.get_json(url, f'osm-{cfg["way"]}.json')['elements']
    way, = [e for e in elements if e['type'] == 'way']
    nodes = {e['id']: (e['lon'], e['lat']) for e in elements if e['type'] == 'node'}
    ll = np.array([nodes[n] for n in way['nodes']])
    if hashlib.sha256(ll.astype('<f8').tobytes()).hexdigest()!=PINS[next(k for k,v in COURSES.items() if cfg['way']==v['way'])][0]:
        raise ValueError('OSM geometry changed since this route was reviewed')
    if way['tags']['surface'] not in ('compacted', 'dirt', 'fine_gravel', 'gravel', 'unpaved'):
        raise ValueError('Unexpected road surface')
    lat = math.radians(cfg['near'][1])
    e2 = 6.6943799901413165e-3
    d = 1 - e2 * math.sin(lat)**2
    scales = np.array([math.cos(lat)/math.sqrt(d), math.cos(lat)*(1-e2)/d**1.5])
    xy = survey.mercator(ll)
    chain = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy,axis=0)*scales,axis=1))]
    end = cfg['start'] + cfg['length']
    if end > chain[-1] or cfg['start'] < 0 or len(set(way['nodes'])) != len(way['nodes']):
        raise ValueError('Requested course is outside or repeats the mapped road')
    stations = np.linspace(cfg['start'],end,round(cfg['length']/2.5)+1)
    line = np.column_stack([np.interp(stations,chain,x) for x in xy.T])
    for _ in range(3):
        line[1:-1] = (line[:-2]+2*line[1:-1]+line[2:])/4
    return line,scales,way


def select(cfg,line,scales):
    name = cfg['survey']
    ept = survey.get_json(f'{survey.EPT_ROOT}/{name}/ept.json',f'{name}/ept.json')
    lower = np.array(ept['bounds'][:3])
    width = ept['bounds'][3]-lower[0]
    chosen = {}
    carried = FALL_PRIOR_NODES if cfg['way']==173464922 else set()
    branches = ['0-0-0-0']
    while branches:
        key = branches.pop()
        entries = survey.get_json(f'{survey.EPT_ROOT}/{name}/ept-hierarchy/{key}.json', f'{name}/hierarchy/{key}.json')
        for node,n in entries.items():
            depth,i,j,k = map(int,node.split('-'))
            side = width/(2**depth)
            lo = lower + side*np.array([i,j,k])
            hi = lo + side
            if hi[2] < 2200 or lo[2] > 3500:
                continue
            gap = np.maximum(0,np.maximum(lo[:2]-line,line-hi[:2]))*scales
            if np.min(np.sum(gap*gap,axis=1)) > 14**2:
                continue
            if n == -1 and depth <= cfg['level'] + 2:
                branches.append(node)
            elif n > 0 and (depth == cfg['level'] or node in carried):
                chosen[node] = n
    if not chosen:
        raise ValueError(f'No EPT nodes cover {name}')
    return chosen


def price(cfg,keys):
    name = cfg['survey']
    sizepath = survey.CACHE/name/'object-sizes.json'
    known = json.loads(sizepath.read_text()) if sizepath.exists() else {}
    unknown = sorted(set(keys)-set(known))
    with ThreadPoolExecutor(12) as pool:
        known.update(zip(unknown,pool.map(lambda k: survey.get_size(k,name),unknown)))
    sizepath.write_text(json.dumps(known),encoding='utf-8')
    sizes = {n:known[n] for n in sorted(keys)}
    extra = sum(s for n,s in sizes.items() if not (survey.CACHE/name/'ept'/(n+'.laz')).exists())
    return sizes,extra


def plan(ident):
    cfg = COURSES[ident]
    line,scales,way = mapped_line(cfg)
    keys = select(cfg,line,scales)
    sizes,extra=price(cfg,keys)
    print(f'{ident}: {len(sizes)} nodes; {sum(sizes.values()):,} stored bytes; {extra:,} uncached bytes',flush=True)
    return cfg,line,scales,way,keys,sizes,extra


def load_ground(data):
    cfg,line,scales,_,keys,sizes,_ = data
    xy = ((line-line[0])*scales)[:,::-1]
    tree = cKDTree(xy)
    def decode(name):
        pts = survey.class2(name,sizes[name],keys[name],line,scales,cfg['survey'])
        keep = tree.query(pts[:,:2],distance_upper_bound=77)[0] < 77
        return pts[keep]
    with ThreadPoolExecutor(4) as pool:
        points = np.concatenate(list(pool.map(decode,sorted(keys))))
    if len(points)<len(line) or not np.all(np.isfinite(points)):
        raise ValueError('Incomplete class-2 point data')
    return xy,points


def query(tree,points,coords):
    """Fit local weighted ground planes. Return heights and actual nearest-point support."""
    flat = coords.reshape(-1,2)
    height = np.empty(len(flat))
    support = np.empty(len(flat))
    for start in range(0,len(flat),8192):
        q = flat[start:start+8192]
        dist,idx = tree.query(q,k=12,workers=2)
        samples = points[idx]
        delta = samples[:,:,:2]-q[:,None,:]
        design = np.concatenate([np.ones_like(delta[:,:,:1]),delta],axis=2)
        radius = np.maximum(1.3,dist[:,0]+0.9)
        weights = 1/np.maximum(dist,0.12)**2
        weights[:,3:] *= dist[:,3:] <= radius[:,None]
        mat = design.transpose((0,2,1)) @ (weights[:,:,None]*design)
        mat[:,1,1] += .002
        mat[:,2,2] += .002
        rhs = design.transpose((0,2,1)) @ (weights*(samples[:,:,2]-samples[:,0,2,None]))[:,:,None]
        pred = samples[:,0,2]+np.linalg.solve(mat,rhs)[:,0,0]
        mask = weights>0
        lo=np.min(np.where(mask,samples[:,:,2],np.inf),axis=1)
        hi=np.max(np.where(mask,samples[:,:,2],-np.inf),axis=1)
        height[start:start+len(q)] = np.clip(pred,lo-.05,hi+.05)
        support[start:start+len(q)] = dist[:,0]
    return height.reshape(coords.shape[:-1]),support.reshape(coords.shape[:-1])


def right_of(line):
    v = np.gradient(line,axis=0)
    return np.column_stack([-v[:,1],v[:,0]])/np.linalg.norm(v,axis=1)[:,None]


def align(xy,tree,points,width,model=None,protect_edges=False):
    normal = right_of(xy)
    shifts = np.arange(-4.,4.01,.25)
    offsets = np.arange(-8.,8.01,.25)
    targets=xy[:,None]+offsets[None,:,None]*normal[:,None]
    profile = model.heights(targets) if model else query(tree,points,targets)[0]
    smooth = profile.copy()
    smooth[:,1:-1] = (profile[:,:-2]+2*profile[:,1:-1]+profile[:,2:])/4
    slopes = np.abs(np.diff(smooth,axis=1)/.25)
    middle = (offsets[1:]+offsets[:-1])/2
    cost = []
    for shift in shifts:
        reach = np.abs(middle-shift)
        peak = np.max(slopes[:,reach<=1.5],axis=1)
        edges = np.percentile(slopes[:,reach<=width/2],85,axis=1)
        score=6*np.maximum(peak-.07,0)**2 + 2*np.maximum(edges-.09,0)**2 + .003*shift**2
        if protect_edges:
            left=smooth[:,np.argmin(abs(offsets-(shift-width/2)))]
            right=smooth[:,np.argmin(abs(offsets-(shift+width/2)))]
            mid=smooth[:,np.argmin(abs(offsets-shift))]
            # A percentile of local slopes can hide a drop at the last few centimetres.
            # The bilateral edge residual encourages a small retreat toward the road shelf.
            score+=2*(np.maximum(np.maximum(abs(left-mid),abs(right-mid))-.16,0))**2
        cost.append(score)
    cost = np.array(cost).T
    diff = shifts[None,:]-shifts[:,None]
    transitions = np.where(np.abs(diff)<=.26,1.6*diff**2,np.inf)
    best = cost[0]
    parents = []
    for row in cost[1:]:
        candidate=best[:,None]+transitions
        parent=np.argmin(candidate,axis=0)
        parents.append(parent)
        best=candidate[parent,np.arange(len(shifts))]+row
    state = int(np.argmin(best))
    ids = [state]
    for parent in reversed(parents):
        state = parent[state]
        ids.append(state)
    shift=shifts[ids[::-1]].copy()
    for _ in range(3):
        shift[1:-1]=(shift[:-2]+2*shift[1:-1]+shift[2:])/4
    raw_wheels = np.array([[np.interp(o,offsets,r) for o in (-.85,.85)] for r in profile])
    return xy+normal*shift[:,None],shift,raw_wheels


def refine(data):
    cfg,line,scales,way,keys,_,_=data
    xy,pts=load_ground(data)
    tree=cKDTree(pts[:,:2])
    road,_,_=align(xy,tree,pts,cfg['width'])
    off=np.array([-cfg['width']/2,-.85,0,.85,cfg['width']/2])
    h,near=query(tree,pts,road[:,None]+off[None,:,None]*right_of(road)[:,None])
    suspect=(near[:,[1,3]].max(axis=1)>1.24)|(near.max(axis=1)>1.7)|(np.abs(h[:,1]-h[:,3])>1.7*.13)
    line_bad=line[suspect]
    name=cfg['survey']
    ept=survey.get_json(f'{survey.EPT_ROOT}/{name}/ept.json',name+'/ept.json')
    lo=np.array(ept['bounds'][:3])
    width=ept['bounds'][3]-lo[0]
    chosen=dict(keys)
    if np.any(suspect):
        for node,count in select(dict(cfg,level=11),line_bad,scales).items():
            depth,i,j,k=map(int,node.split('-'))
            step=width/(2**depth)
            lower=lo+step*np.array([i,j,k])
            gap=np.maximum(0,np.maximum(lower[:2]-line_bad,line_bad-lower[:2]-step))*scales
            if depth==11 and np.min(np.sum(gap*gap,axis=1))<=7**2:
                chosen[node]=count
    sizes,extra=price(cfg,chosen)
    print(cfg['name'],'refinement',len(chosen)-len(keys),'nodes, uncached bytes',extra,flush=True)
    return cfg,line,scales,way,chosen,sizes,extra


def reject_isolated(xy,points,cog):
    # Roadside cliffs are real. Reject only point spikes contradicted by BOTH a compact
    # local group at another height and the publisher's native bare-earth terrain surface.
    within=cKDTree(xy).query(points[:,:2],distance_upper_bound=14)[0]<14
    ids=np.flatnonzero(within)
    dtm_z=cog.heights(points[ids,:2])
    residual=points[ids,2]-dtm_z
    ids=ids[np.abs(residual)>1.]
    tree=cKDTree(points[:,:2])
    dist,near=tree.query(points[ids,:2],k=13)
    samples=points[near[:,1:],2]
    med=np.median(samples,axis=1)
    close=(dist[:,1:]<=1.05)&(abs(samples-med[:,None])<.35)
    isolated=(close.sum(axis=1)>=6)&(abs(points[ids,2]-med)>1.)
    keep=np.ones(len(points),bool)
    keep[ids[isolated]]=False
    return points[keep],int((~keep).sum())


def bench_widths(offsets,heights,nominal):
    wheels=heights[:,np.isclose(abs(offsets),.85)]
    bank=(wheels[:,1]-wheels[:,0])/1.7
    z0=wheels.mean(axis=1)
    widths=np.full(len(heights),nominal)
    for half in np.arange(nominal/2,1.39,-.05):
        left,right=heights[:,np.isclose(abs(offsets),half)].T
        safe=((abs(left-(z0-bank*half))<=.24)&(abs(right-(z0+bank*half))<=.24)
              &(abs(right-left)<=.16*half*2))
        widths[~safe]=np.minimum(widths[~safe],round(2*half-.1,2))
    if widths.min()<2.8:
        ids=np.flatnonzero(widths<2.8)
        raise ValueError(f'Real road bench narrows below minimum surveyed width at {ids.tolist()}')
    # No abrupt width steps as a car approaches or exits a narrow bench.
    for axis in (widths,widths[::-1]):
        for i in range(1,len(axis)):
            axis[i]=min(axis[i],axis[i-1]+.1)
    return widths


def centre_narrow_benches(xy,tree,points):
    # When an estimated lane is very asymmetric, shift a short continuous span
    # toward its wider side before measuring bilateral width at the new centre.
    prof=np.arange(-3.,3.01,.1)
    n=right_of(xy)
    h,_=query(tree,points,xy[:,None]+n[:,None]*prof[None,:,None])
    wheels,_=query(tree,points,xy[:,None]+n[:,None]*np.array([-.85,.85])[None,:,None])
    z0=wheels.mean(axis=1)
    slope=np.diff(wheels,axis=1).ravel()/1.7
    inside=abs(h-(z0[:,None]+slope[:,None]*prof))<=.20
    left=np.cumprod(inside[:,:30][:,::-1],axis=1).sum(axis=1)/10
    right=np.cumprod(inside[:,31:],axis=1).sum(axis=1)/10
    fragile=((abs(h[:,16]-(z0-slope*1.4))>.24)|(abs(h[:,44]-(z0+slope*1.4))>.24)
             |(abs(h[:,44]-h[:,16])>.16*2.8))
    shift=np.where(fragile,np.clip((right-left)*.5,-.6,.6),0.)
    # Give a localized correction a smooth approach and departure, without
    # moving unrelated sections. Resolve nearby opposite shifts independently.
    def spread(amplitude):
        result=amplitude.copy()
        for delta in range(1,7):
            w=(1+math.cos(math.pi*delta/7))/2
            result[delta:]=np.maximum(result[delta:],w*amplitude[:-delta])
            result[:-delta]=np.maximum(result[:-delta],w*amplitude[delta:])
        return result
    shift=spread(np.maximum(shift,0))-spread(np.maximum(-shift,0))
    return xy+n*shift[:,None]


def complete_dtm_verge(grid,xy,origin_z,cog):
    """Fill absent grid cells adjacent to this DTM road using the same native survey."""
    heights=np.asarray(grid['heights_m'],dtype=float)
    row,col=np.where(~np.isfinite(heights))
    local=(np.asarray(grid['origin_local_xy'])+row[:,None]*grid['step_n_local_xy']
           +col[:,None]*grid['step_e_local_xy'])
    near=cKDTree(xy-xy[0]).query(local,distance_upper_bound=24)[0]<=24
    values=cog.heights(local[near]+xy[0])-origin_z
    for i,j,z in zip(row[near],col[near],values):
        grid['heights_m'][i][j]=round(float(z),3)
    return int(near.sum())


def build(ident,data,cog):
    cfg,line,scales,way,keys,sizes,_ = data
    original,points=load_ground(data)
    cog.read()
    use_dtm=ident=='GoldHillDivide'
    isolated=0
    if not use_dtm:
        points,isolated=reject_isolated(original,points,cog)
    tree=cKDTree(points[:,:2])
    xy,shifts,raw_wheels=align(original,tree,points,cfg['width'],cog if use_dtm else None,protect_edges=not use_dtm)
    if not use_dtm:
        xy=centre_narrow_benches(xy,tree,points)
        shifts=np.linalg.norm(xy-original,axis=1)
    half=cfg['width']/2
    offsets=np.array([-12,-8,-5,-3.5,-half,-1.5,-.85,0,.85,1.5,half,3.5,5,8,12])
    if not use_dtm:
        edge=np.round(np.arange(1.4,half+.01,.05),2)
        offsets=np.unique(np.r_[offsets,edge,-edge])
    targets=xy[:,None]+right_of(xy)[:,None]*offsets[None,:,None]
    point_heights,near=query(tree,points,targets)
    raster_heights=cog.heights(targets)
    heights=raster_heights.copy() if use_dtm else point_heights.copy()
    center_idx=list(offsets).index(0)
    origin=float(heights[0,center_idx])
    heights-=origin
    center=np.column_stack([xy-xy[0],heights[:,center_idx]])
    wheel_mask=np.isclose(np.abs(offsets),.85)
    wheel=near[:,wheel_mask]
    cross=np.abs(np.diff(heights[:,wheel_mask],axis=1)).ravel()/1.7*100
    widths=np.full(len(xy),cfg['width']) if use_dtm else bench_widths(offsets,heights,cfg['width'])
    edges=np.array([np.interp([-w/2,w/2],offsets,h) for w,h in zip(widths,heights)])
    max_edge=round(float(np.max(abs(np.diff(edges,axis=1)).ravel()/widths)*100),2)
    print(ident,'width range',widths.min(),widths.max(),'edge bank %',max_edge,'isolated returns removed',isolated,flush=True)
    if max_edge>16:
        raise ValueError('Crossfall exceeds the full-width road bench limit')
    dist=np.linalg.norm(np.diff(xy,axis=0),axis=1)
    grade=np.abs(np.diff(center[:,2]))/dist*100
    nearest_road=near[:,np.abs(offsets)<=half]
    q=dict(wheel_nearest_max_m=round(float(wheel.max()),3),wheel_nearest_p95_m=round(float(np.percentile(wheel,95)),3),
           full_coverage_nearest_max_m=round(float(near.max()),3),road_nearest_max_m=round(float(nearest_road.max()),3),
           grade_max_percent=round(float(grade.max()),2),max_center_crossfall_percent=round(float(cross.max()),2),
           raw_osm_wheel_crossfall_max_percent=round(float(np.max(np.abs(np.diff(raw_wheels,axis=1)))/1.7*100),2),
           p95_center_crossfall_percent=round(float(np.percentile(cross,95)),2),
           bench_shift_max_m=round(float(abs(shifts).max()),3),bench_shift_p95_m=round(float(np.percentile(abs(shifts),95)),3))
    station=np.r_[0,np.cumsum(dist)]
    print(ident,'length',round(station[-1],2),'quality',q,flush=True)
    print(ident,'worst chainages (m)',dict(wheel=round(station[np.argmax(wheel)//2]),road=round(station[np.argmax(nearest_road)//nearest_road.shape[1]]),
        crossfall=round(station[np.argmax(cross)]),grade=round(station[np.argmax(grade)])),flush=True)
    if station[-1] < 3041 or (not use_dtm and (q['wheel_nearest_p95_m'] > 1. or wheel.max()>1.5 or nearest_road.max()>2.0 or near.max()>4.)):
        raise ValueError('Insufficient direct ground support; see metrics above')
    if grade.max()>20 or cross.max()>20:
        raise ValueError('Excessive single-station profile slope in surveyed road')
    under=(near[:,wheel_mask]<=1.)
    dif=(point_heights-raster_heights)[:,wheel_mask][under]
    check=dict(nearby_point_radius_m=1.,checked_wheel_positions=int(under.sum()),wheel_positions=int(under.size),
               median_signed_difference_m=round(float(np.median(dif)),3),
               median_abs_difference_m=round(float(np.median(abs(dif))),3),
               p95_abs_difference_m=round(float(np.percentile(abs(dif),95)),3),
               max_abs_difference_m=round(float(np.max(abs(dif))),3))
    print(ident,'Class 2 minus published USGS 1 m DTM',check,flush=True)
    if check['p95_abs_difference_m']>.25 or under.mean()<.7:
        raise ValueError('Direct point and DTM crosscheck failed')
    name=cfg['survey']
    source=dict(project='USGS '+name,url=f'{survey.EPT_ROOT}/{name}/ept.json',registration='public domain',
        road_way=way['id'],road_version=way['version'],road_source=f'https://www.openstreetmap.org/way/{way["id"]}',
        road_tags=way['tags'],road_license='© OpenStreetMap contributors, ODbL 1.0',authority=cfg['authority'],
        method='Non-withheld ASPRS class 2 points only. Local ground-plane fits on 2.5 m stations. Mapped road guide adjusted laterally to follow the measured road bench. Full road width estimated.',
        origin_webmercator_m=(line[0]+xy[0,::-1]/scales).tolist(),origin_survey_z_m=origin,xy_scale=scales.tolist(),
        acquisition='2020 USGS ALS; relative orthometric heights in metres above first station',
        local_axes='X north, Y east, Z up, metres',road_guide_start_m=cfg['start'],road_guide_end_m=cfg['start']+cfg['length'],
        used_ept_nodes={k:hashlib.sha256((survey.CACHE/name/'ept'/(k+'.laz')).read_bytes()).hexdigest() for k in sorted(keys)},
        bytes_from_ept=sum(sizes.values()),ground_points_in_local_bbox=len(points),
        class2_vs_1m_dtm=check,dtm_blocks=cog.records(),
        quality=q,terrain_grid=survey.terrain_grid(points,xy,origin))
    actual=tuple(hashlib.sha256(json.dumps(source[k],sort_keys=True,separators=(',',':')).encode()).hexdigest()
                 for k in ('used_ept_nodes','dtm_blocks'))
    if actual!=PINS[ident][1:]:
        raise ValueError('Survey inputs changed since this route was reviewed')
    if not use_dtm:
        source.update(isolated_discordant_returns_excluded=isolated,
            width_basis='Local width bounded by the bilateral measured road bench, using 0.24 m vertical residual from the wheel plane and 16% full-width crossfall. Width transitions limited to 0.10 m per station.',
            max_edge_to_edge_crossfall_percent=max_edge,width_min_max=[round(widths.min(),2),round(widths.max(),2)])
    if use_dtm:
        filled=complete_dtm_verge(source['terrain_grid'],xy,origin,cog)
        source.update(survey='USGS 1 m Colorado DRCOG 2020 lidar DTM',raster_resolution_m=1.,
            source_url=dtm.BASE,source_type='Airborne LiDAR derived bare-earth raster',
            method='Bilinear interpolation from four valid native 1 m lidar bare-earth cells, all cross-sections. OSM lateral alignment fitted to that road bench. Full road width estimated. Class-2 EPT ground was independently used for cross-checks and exterior terrain.',
            cell_support=dict(fine_section_samples=int(heights.size),samples_with_four_valid_native_cells=int(heights.size),
                              maximum_distance_to_nearest_native_cell_center_m=round(math.sqrt(.5),3)),
            raster_crs='EPSG:26913 NAD83 / UTM zone 13N. NAD83 and WGS84 geographic coordinates treated as coincident.',
            raster_nodata=float(-999999),exterior_dtm_cells_added=filled,
            exterior_dtm_method='Fill missing 6 m exterior cell centres within 24 m of the road by bilinear sampling of four native 1 m USGS lidar DTM cells.')
    result=dict(id=ident,name=cfg['name'],surface='gravel',source=source,center=center.round(4).tolist(),
                width_m=cfg['width'],offsets=offsets.tolist(),heights=heights.round(4).tolist())
    if not use_dtm:
        result['widths']=widths.round(4).tolist()
    OUT.mkdir(parents=True,exist_ok=True)
    dest=OUT/(ident+'.json')
    tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,separators=(',',':'))+'\n',encoding='utf-8')
    tmp.replace(dest)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('courses',nargs='+',choices=COURSES)
    parser.add_argument('--fetch-max-bytes',type=int,help='Allow the displayed total uncached bytes and build the courses')
    args=parser.parse_args()
    plans=[plan(ident) for ident in args.courses]
    print('Combined uncached bytes:',sum(p[-1] for p in plans))
    if args.fetch_max_bytes is not None:
        budget=args.fetch_max_bytes-sum(p[-1] for p in plans)
        if budget<0:
            raise SystemExit('Required transfer exceeds supplied byte budget')
        survey.prepare_decoder()
        refined=[refine(p) for p in plans]
        rasters=[dtm.Corridor(p[1],p[2]) for p in plans]
        raster_bytes=sum(r.price() for r in rasters)
        print('Uncached USGS 1 m DTM block bytes',raster_bytes,flush=True)
        if sum(p[-1] for p in refined)+raster_bytes>budget:
            raise SystemExit('Point refinement and DTM blocks exceed remaining byte budget')
        for ident,data,cog in zip(args.courses,refined,rasters):
            build(ident,data,cog)
