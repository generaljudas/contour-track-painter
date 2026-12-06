"""Build two short USGS class-2 survey corridors from selected public EPT nodes."""
import argparse
import base64
import hashlib
import io
import json
import math
import os
import struct
import subprocess
import tarfile
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.local' / 'lidar' / 'gravel'
OUT = ROOT / 'out' / 'LidarSources'
EPT_ROOT = 'https://s3-us-west-2.amazonaws.com/usgs-lidar-public'
ROADS = {
    'FallRiver': dict(name='Old Fall River - Willow Switchbacks', way=173464922,
                      near=(-105.6704, 40.4160), length=600., width=4.2, reverse=False, survey='CO_DRCOG_3_2020',
                      authority='https://www.nps.gov/romo/planyourvisit/old_fall_river_road.htm'),
    'WestMagnolia': dict(name='West Magnolia - Haul Road', way=17021405,
                         near=(-105.5188, 39.9487), start_offset_m=-325., length=475., width=4.8, reverse=False, survey='CO_DRCOG_1_2020',
                         authority='https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_02/MapServer/4/20804281?f=pjson')
}
NODE_BUDGET = 32 * 1024 ** 2


def load_bytes(url, path, limit, expected=None):
    if not path.exists():
        req = urllib.request.Request(url, headers={'User-Agent': 'CreatorStageSurvey/1.0'})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as response:
                    content = response.read(limit + 1)
                break
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(attempt+1)
        if len(content) > limit or expected is not None and len(content) != expected:
            raise ValueError(f'Unexpected response size for {url}')
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + '.part')
        tmp.write_bytes(content)
        os.replace(tmp, path)
    return path.read_bytes()


def prepare_decoder():
    # Upstream https://github.com/hobuinc/laz-perf at npm gitHead d0d3047e05221421fa0b02b3da4e93797edb2c52.
    # cpp/emscripten/laz-perf.cpp and js/src/test/file.test.ts describe the in-memory decoder ABI.
    url = 'https://registry.npmjs.org/laz-perf/-/laz-perf-0.0.7.tgz'
    data = load_bytes(url, CACHE / 'laz-perf-0.0.7.tgz', 1400000)
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != (
        '2xRqm/f/2UqDS5qqkjOyDb6uVIjkVw6SGmQlMoTQliVWkZhPfIbUJTubUl3mTloaWqKcjlS/urmP1CYoxelsEg=='):
        raise ValueError('Unexpected npm archive digest')
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for ext in ('js','wasm'):
            member = 'package/lib/worker/laz-perf.' + ext
            dest = CACHE / 'lazperf' / member.replace('/', '_')
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(archive.extractfile(member).read())


def get_json(url, relative):
    return json.loads(load_bytes(url, CACHE / relative, 8 * 1024 ** 2))


def mercator(lonlat):
    lon, lat = np.radians(np.asarray(lonlat)).T
    return 6378137. * np.column_stack([lon, np.arcsinh(np.tan(lat))])


def route_points(spec):
    wid = spec['way']
    url = f'https://api.openstreetmap.org/api/0.6/way/{wid}/full.json'
    body = get_json(url, f'osm-{wid}.json')['elements']
    nodes = {n['id']:(n['lon'], n['lat']) for n in body if n['type'] == 'node'}
    way, = [w for w in body if w['type'] == 'way']
    if way['tags'].get('surface') not in ('dirt','gravel','fine_gravel','compacted'):
        raise ValueError('Unexpected road surface metadata')
    points = mercator([nodes[n] for n in way['nodes']])
    if spec['reverse']:
        points = points[::-1]
    # A small local tangent plane from Web Mercator, corrected for the ellipsoidal WGS84 metric.
    latitude = math.radians(spec['near'][1])
    e2 = 6.6943799901413165e-3
    denom = 1 - e2 * math.sin(latitude) ** 2
    xy_scale = np.array([math.cos(latitude) / math.sqrt(denom),
                         math.cos(latitude) * (1-e2) / denom**1.5])
    delta = np.diff(points, axis=0) * xy_scale
    chain = np.r_[0, np.cumsum(np.linalg.norm(delta, axis=1))]
    near = mercator([spec['near']])[0]
    j = int(np.argmin(np.linalg.norm(points - near, axis=1)))
    start = np.clip(chain[j] + spec.get('start_offset_m',-spec['length']/2), 0, chain[-1] - spec['length'])
    stations = np.linspace(start, start + spec['length'], round(spec['length']/2.5)+1)
    line = np.column_stack([np.interp(stations, chain, points[:,i]) for i in (0,1)])
    # Preserve endpoints and lightly round corners created by OSM's linear segments.
    for _ in range(3):
        line[1:-1] = (line[:-2] + 2 * line[1:-1] + line[2:])/4
    return line, xy_scale, way


def read_hierarchy(center, xy_scale, ept, survey):
    lower = np.array(ept['bounds'][:3])
    width = ept['bounds'][3]-lower[0]
    selection = {}
    todo = ['0-0-0-0']
    while todo:
        key = todo.pop()
        info = get_json(f'{EPT_ROOT}/{survey}/ept-hierarchy/{key}.json', f'{survey}/hierarchy/{key}.json')
        for name, count in info.items():
            depth, i, j, k = (int(x) for x in name.split('-'))
            side = width / (2 ** depth)
            lo = lower + side * np.array([i,j,k])
            hi = lo + side
            if hi[2] < 2400 or lo[2] > 4100:
                continue
            dist = np.maximum(0, np.maximum(lo[:2]-center, center-hi[:2])) * xy_scale
            if np.min(np.sum(dist*dist, axis=1)) > 18 ** 2:
                continue
            if count == -1:
                todo.append(name)
            elif depth >= 9:
                selection[name] = count
    return selection


def get_size(name, survey):
    path = CACHE / survey / 'ept' / (name + '.laz')
    if path.exists():
        return path.stat().st_size
    req = urllib.request.Request(f'{EPT_ROOT}/{survey}/ept-data/{name}.laz', method='HEAD')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return int(r.headers['Content-Length'])
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(attempt+1)


def source_nodes(keys, survey):
    with ThreadPoolExecutor(12) as pool:
        sizes = dict(zip(keys, pool.map(lambda k: get_size(k,survey), keys)))
    total = sum(sizes.values())
    print(f'{len(sizes)} USGS nodes, {total / 1024**2:.2f} MiB before transfer', flush=True)
    if total > NODE_BUDGET:
        raise ValueError(f'Corridor exceeds {NODE_BUDGET / 1024**2:g} MiB budget')
    return sizes


def class2(name, size, expected, center, xy_scale, survey):
    path = CACHE / survey / 'ept' / (name + '.laz')
    data = load_bytes(f'{EPT_ROOT}/{survey}/ept-data/{name}.laz', path, size, expected=size)
    stride = struct.unpack_from('<H', data, 105)[0]
    fmt = data[104] & 63
    legacy = struct.unpack_from('<I', data, 107)[0]
    count = legacy or struct.unpack_from('<Q', data, 247)[0]
    if expected != count or data[:4] != b'LASF':
        raise ValueError(f'LAS and EPT records disagree at {name}')
    scale = np.array(struct.unpack_from('<3d',data,131))
    offset = np.array(struct.unpack_from('<3d',data,155))
    command = ['node','--permission','--allow-fs-read='+str(CACHE/'lazperf'),
               '--allow-fs-read='+str(ROOT/'tools/lidar_gravel_decode.cjs'),
               str(ROOT/'tools/lidar_gravel_decode.cjs')]
    decoded = subprocess.run(command, input=data, stdout=subprocess.PIPE, check=True, timeout=45).stdout
    if len(decoded) != stride*count:
        raise ValueError('Incomplete LAZ decode')
    records = np.frombuffer(decoded, dtype='u1').reshape(count,stride)
    if fmt >= 6:
        mask = (records[:,16] == 2) & ((records[:,15] & 4) == 0)
    else:
        mask = (records[:,15] & 159) == 2
    xyz = records[mask,:12].copy().view('<i4').reshape(-1,3).astype('f8')*scale + offset
    # Axes North, East, Up. Roads and cloud samples share a single origin.
    xyz[:,:2] = ((xyz[:,:2]-center[0])*xy_scale)[:,::-1]
    return xyz


class SurveyGround:
    def __init__(self, points):
        self.bins = defaultdict(list)
        for i, cell in enumerate(np.floor(points[:,:2]/4).astype('i4')):
            self.bins[tuple(cell)].append(i)
        self.points = points

    def read(self, xy):
        gx,gy = np.floor(xy/4).astype('i4')
        ids = [i for dx in (-1,0,1) for dy in (-1,0,1)
               for i in self.bins.get((gx+dx,gy+dy),())]
        p = self.points[ids]
        d = p[:,:2] - xy
        r = np.linalg.norm(d, axis=1)
        if not len(r) or min(r) > 3.5:
            raise ValueError(f'Survey hole at {xy}, nearest {min(r, default=99):.2f} m')
        close = np.argsort(r)[:16]
        near = float(r[close[0]])
        radius = max(1.3, near + 0.9)
        use = close[r[close] <= radius]
        if len(use) < 3:
            use = close[:3]
        w = 1/np.maximum(r[use], 0.12)
        A = np.column_stack([np.ones(len(use)), d[use]])
        z = p[use,2]
        # Local least squares retains terrain slope. Bound extrapolation at sparse edges.
        if len(use) >= 3:
            coeff = np.linalg.lstsq(A*w[:,None],z*w,rcond=None)[0]
            h = float(np.clip(coeff[0], np.min(z)-0.05, np.max(z)+0.05))
        else:
            h = float(np.average(z, weights=w))
        return h,near


def bench_alignment(xy, sampler, width):
    """Fit the mapped line to the continuous road bench in measured cross-sections.

    Displacements are penalized and limited in magnitude and station-to-station change.
    Evaluate slopes across a car-width and the asphalt/gravel-width shoulder transition.
    Surface heights are always resampled from measured ground after fitting the line.
    """
    def right_of(line):
        tangent=np.gradient(line,axis=0)
        return np.column_stack([-tangent[:,1],tangent[:,0]]) / np.linalg.norm(tangent,axis=1)[:,None]

    right=right_of(xy)
    probes=np.arange(-5.5,5.51,0.25)
    shifts=np.arange(-2.75,2.76,0.25)
    profile=np.array([[sampler.read(p + q*n)[0] for q in probes] for p,n in zip(xy,right)])
    # Stop a single noisy return deciding a whole cross-section's position.
    smooth=profile.copy()
    smooth[:,1:-1]=(profile[:,:-2]+2*profile[:,1:-1]+profile[:,2:])/4
    slopes=np.diff(smooth,axis=1)/np.diff(probes)
    middle=(probes[:-1]+probes[1:])/2
    cost=[]
    for shift in shifts:
        inside=np.abs(middle-shift) <= min(1.5,width/2-0.4)
        roadwide=np.abs(middle-shift) <= width/2
        # Penalise a dropoff entering the roadway. Gentle superelevation remains natural.
        peak=np.max(abs(slopes[:,inside]),axis=1)
        edges=np.percentile(abs(slopes[:,roadwide]),85,axis=1)
        cost.append(6*np.maximum(peak-0.07,0)**2
                    + 2*np.maximum(edges-0.09,0)**2 + 0.004*shift**2)
    cost=np.array(cost).T
    delta=shifts[:,None]-shifts[None,:]
    transitions=np.where(np.abs(delta)<=0.26, 1.6*delta**2, np.inf)
    best=cost[0].copy()
    parents=[]
    for row in cost[1:]:
        choices=best[:,None]+transitions
        parent=np.argmin(choices,axis=0)
        parents.append(parent)
        best=choices[parent,np.arange(len(shifts))]+row
    index=int(np.argmin(best))
    path=[index]
    for parent in reversed(parents):
        index=int(parent[index])
        path.append(index)
    shift=shifts[path[::-1]].copy()
    for _ in range(3):
        shift[1:-1]=(shift[:-2]+2*shift[1:-1]+shift[2:])/4
    fitted=xy+right*shift[:,None]
    original=np.array([[np.interp(a,probes,row) for a in (-0.85,0.85)] for row in profile])
    return fitted,right_of(fitted),shift,original


def terrain_grid(points, line, origin_z, step=6):
    """Median class-2 elevation within each sampled cell, with empty cells retained."""
    p=points.copy()
    p[:,:2]-=line[0]
    local=line-line[0]
    lo=np.floor((local.min(axis=0)-72)/step)*step
    hi=np.ceil((local.max(axis=0)+72)/step)*step
    shape=np.rint((hi-lo)/step).astype(int)
    cells=np.floor((p[:,:2]-lo)/step).astype(int)
    keep=np.all((cells>=0) & (cells<shape),axis=1)
    i=cells[keep]
    p=p[keep]
    linear=i[:,0]*shape[1]+i[:,1]
    order=np.argsort(linear)
    sorted_index=linear[order]
    starts,=np.where(np.diff(sorted_index,prepend=-1))
    grid=[[None]*int(shape[1]) for _ in range(shape[0])]
    for a,b in zip(starts,np.r_[starts[1:],len(order)]):
        if b-a < 5:
            continue
        idx=order[a:b]
        row,col=i[idx[0]]
        mid=lo+step*(np.array([row,col])+0.5)
        if np.min(np.sum((local-mid)**2,axis=1)) > 72 ** 2:
            continue
        if np.min(np.sum((p[idx,:2]-mid)**2,axis=1)) > 3.0 ** 2:
            continue
        grid[row][col]=round(float(np.median(p[idx,2])-origin_z),3)
    return dict(origin_local_xy=(lo+step/2).tolist(),step_e_local_xy=[0,step],
                step_n_local_xy=[step,0],heights_m=grid)


def build(ident, min_depth):
    cfg=ROADS[ident]
    line, scales, way=route_points(cfg)
    survey=cfg['survey']
    ept=get_json(f'{EPT_ROOT}/{survey}/ept.json',survey+'/ept.json')
    keys=read_hierarchy(line,scales,ept,survey)
    keys={k:v for k,v in keys.items() if int(k.split('-')[0]) >= min_depth}
    if not keys:
        raise ValueError(f'Road falls outside published nodes of {survey}')
    sizes=source_nodes(keys,survey)
    def read(name):
        return class2(name,sizes[name],keys[name],line,scales,survey)
    with ThreadPoolExecutor(4) as pool:
        points=np.vstack(list(pool.map(read,keys)))
    if not np.all(np.isfinite(points)):
        raise ValueError('Invalid survey points')
    xy=((line-line[0])*scales)[:,::-1]
    near=points[np.all((points[:,:2] >= xy.min(axis=0)-17) & (points[:,:2] <= xy.max(axis=0)+17),axis=1)]
    sampler=SurveyGround(near)
    xy,right,shifts,old_wheels=bench_alignment(xy,sampler,cfg['width'])
    half=cfg['width']/2
    offsets=np.array([-12,-8,-5,-3.5,-half,-1.5,-0.85,0,0.85,1.5,half,3.5,5,8,12])
    heights,nearest=np.array([[sampler.read(point + off*normal) for off in offsets]
                              for point,normal in zip(xy,right)]).transpose(2,0,1)
    center_idx=list(offsets).index(0)
    origin_z=float(heights[0,center_idx])
    heights -= origin_z
    origin_en=xy[0,::-1].copy()
    center=np.column_stack([xy-xy[0],heights[:,center_idx]])
    wheels=nearest[:,np.abs(offsets)==0.85]
    quality=dict(wheel_nearest_max_m=round(float(wheels.max()),3),
                 wheel_nearest_p95_m=round(float(np.percentile(wheels,95)),3),
                 full_coverage_nearest_max_m=round(float(nearest.max()),3),
                 grade_max_percent=round(float(100*np.max(np.abs(np.diff(center[:,2]))/np.linalg.norm(np.diff(xy,axis=0),axis=1))),2),
                 max_center_crossfall_percent=round(float(np.max(np.abs(heights[:,8]-heights[:,6]))/1.7*100),2),
                 raw_osm_wheel_crossfall_max_percent=round(float(np.max(np.abs(old_wheels[:,0]-old_wheels[:,1]))/1.7*100),2),
                 p95_center_crossfall_percent=round(float(np.percentile(np.abs(heights[:,8]-heights[:,6]),95)/1.7*100),2),
                 bench_shift_max_m=round(float(np.max(np.abs(shifts))),3),
                 bench_shift_p95_m=round(float(np.percentile(np.abs(shifts),95)),3))
    source=dict(project='USGS '+survey, url=f'{EPT_ROOT}/{survey}/ept.json',registration='public domain',
                road_way=way['id'], road_version=way['version'], road_source=f'https://www.openstreetmap.org/way/{way["id"]}',
                road_tags=way['tags'],road_license='© OpenStreetMap contributors, ODbL 1.0',authority=cfg['authority'],
                method='Class 2, withheld excluded. Local ground planes at each sample. Smooth bounded lateral fit to the surveyed road bench from the OSM guide. Assumed full road width.',
                origin_webmercator_m=(line[0]+origin_en/scales).tolist(),origin_survey_z_m=origin_z,xy_scale=scales.tolist(),
                local_axes='X north, Y east, Z up, metres', ept_minimum_depth=min_depth,
                used_ept_nodes={k:hashlib.sha256((CACHE/survey/'ept'/(k+'.laz')).read_bytes()).hexdigest() for k in sorted(keys)},
                bytes_from_ept=sum(sizes.values()),ground_points_in_local_bbox=len(near),
                terrain_grid=terrain_grid(points,xy,origin_z),
                quality=quality,acquisition='2020 ALS; lidar orthometric heights in metres, relative to first station')
    dataset=dict(id=ident,name=cfg['name'],surface='gravel',source=source,center=center.round(4).tolist(),
                 width_m=cfg['width'],offsets=offsets.tolist(),heights=heights.round(4).tolist())
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/(ident+'.json')).write_text(json.dumps(dataset,indent=2)+'\n',encoding='utf-8')
    print(ident, len(center), quality, flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('roads',nargs='+',choices=list(ROADS))
    parser.add_argument('--min-depth',type=int,default=9)
    args=parser.parse_args()
    prepare_decoder()
    for ident in args.roads:
        build(ident,args.min_depth)
