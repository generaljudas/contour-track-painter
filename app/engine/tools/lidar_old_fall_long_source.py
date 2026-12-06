"""Prepare a continuous 10 km-plus Old Fall River survey corridor."""
import argparse
import hashlib

import numpy as np

from host import ROOT
from lidar_full_gravel import COURSES, align, load_ground, mapped_line, price, query, right_of, select
from lidar_full_gravel import survey
from lidar_full_usgs_dtm import BASE, Corridor
from stage import save

# Keep the same pinned OSM way and source as the shorter Old Fall River study.
CONFIG = dict(COURSES['FallRiverAscent'],name='Old Fall River - Long Ascent',length=10950)
OUTPUT = ROOT/'out/OldFallRiverLong'
SOURCE = OUTPUT/'survey.json'
RADIUS = 100


def grid(cog,line,origin_z):
    from scipy.spatial import cKDTree

    step = 6
    xy_origin = np.floor((line.min(0)-RADIUS)/step)*step
    spans = np.ceil((line.max(0)+RADIUS-xy_origin)/step).astype(int)+1
    n,e = np.indices(spans)
    points = np.column_stack((n.ravel(),e.ravel()))*step+xy_origin
    nearby = cKDTree(line).query(points,workers=2)[0]<RADIUS
    values = np.empty(len(points),dtype=object)
    values.fill(None)
    values[nearby] = np.round(cog.heights(points[nearby])-origin_z,3)
    return dict(origin_local_xy=xy_origin.tolist(),step_e_local_xy=[0,step],
                step_n_local_xy=[step,0],heights_m=values.reshape(spans).tolist())


def widths_from_bench(offsets,heights,nominal):
    wheels = heights[:,np.searchsorted(offsets,[-.85,.85])]
    cross = np.diff(wheels,axis=1)[:,0]/1.7
    broad = np.abs(heights-(wheels.mean(axis=1)[:,None]+cross[:,None]*offsets))
    radius = np.full(len(heights),nominal/2)
    for width in np.arange(nominal/2,1.34,-.10):
        a,b = (np.argmin(abs(offsets-x)) for x in (-width,width))
        good = (broad[:,[a,b]].max(axis=1)<=.29)&(abs(heights[:,b]-heights[:,a])<=.2*2*width)
        radius[~good] = np.minimum(radius[~good],max(1.35,width-.10))
    # Preserve every restrictive row and smooth the return to the wider bench.
    for direction in (radius,radius[::-1]):
        for i in range(1,len(direction)):
            direction[i] = min(direction[i],direction[i-1]+.085)
    return 2*radius


def build(fetch_max_bytes):
    cfg = CONFIG
    line,scales,way = mapped_line(cfg)
    cog = Corridor(line,scales,margin_m=RADIUS+8)
    nodes = select(cfg,line,scales)
    sizes,point_bytes = price(cfg,nodes)
    terrain_bytes = cog.price()
    plan = dict(guide_way=way['id'],guide_way_version=way['version'],guide_start_m=cfg['start'],
                guide_length_m=cfg['length'],dtm_blocks=len(cog.ranges),dtm_uncached_bytes=terrain_bytes,
                class2_nodes=len(sizes),class2_uncached_bytes=point_bytes)
    save(OUTPUT/'source-preflight.json',plan)
    print(f'{len(cog.ranges)} DTM blocks and {len(nodes)} EPT nodes, {terrain_bytes+point_bytes:,} uncached bytes',flush=True)
    if fetch_max_bytes is None:
        return
    if terrain_bytes+point_bytes>fetch_max_bytes:
        raise ValueError('Survey exceeds the supplied download budget')
    survey.prepare_decoder()
    cog.read()
    mapped,points = load_ground((cfg,line,scales,way,nodes,sizes,point_bytes))
    from scipy.spatial import cKDTree
    tree = cKDTree(points[:,:2])
    xy,shifts,_ = align(mapped,tree,points,cfg['width'],cog)
    offsets = np.unique(np.round(np.r_[[-12.,-8.,-5.,-3.5,-.85,0,.85,3.5,5.,8.,12.],
                                        np.arange(-2.1,2.1001,.1)],3))
    targets = xy[:,None]+offsets[None,:,None]*right_of(xy)[:,None]
    heights = cog.heights(targets)
    widths = widths_from_bench(offsets,heights,cfg['width'])
    centre_z = heights[:,np.searchsorted(offsets,0)]
    length_xy = np.linalg.norm(np.diff(xy,axis=0),axis=1)
    grade = np.diff(centre_z)/length_xy
    three_d = np.r_[0.,np.cumsum(np.hypot(length_xy,np.diff(centre_z)))]
    wheels = targets[:,np.searchsorted(offsets,[-.85,.85])]
    check_points,support = query(tree,points,wheels)
    dtm_wheels = heights[:,np.searchsorted(offsets,[-.85,.85])]
    close = support<=1.
    residuals = abs(check_points[close]-dtm_wheels[close])
    cross = np.diff(dtm_wheels,axis=1)[:,0]/1.7
    quality = dict(length_m=float(three_d[-1]),max_sample_grade_percent=float(max(abs(grade))*100),
                   p95_grade_percent=float(np.percentile(np.abs(grade),95)*100),
                   p95_wheel_crossfall_percent=float(np.percentile(np.abs(cross),95)*100),
                   width_range_m=[float(widths.min()),float(widths.max())],
                   median_guide_shift_m=float(np.median(np.abs(shifts))),
                   class2_wheel_checks=int(close.sum()),fraction_wheels_checked=float(close.mean()),
                   p95_class2_dtm_difference_m=float(np.percentile(residuals,95)) if len(residuals) else None,
                   steepest_segment_station_m=float(three_d[np.argmax(abs(grade))]),
                   steepest_wheel_crossfall_station_m=float(three_d[np.argmax(abs(cross))]))
    save(OUTPUT/'survey-quality.json',quality)
    print(quality,flush=True)
    if three_d[-1]<10500 or np.percentile(abs(grade),95)>.21 or np.max(abs(grade))>.36:
        raise ValueError('Inspect the steepest road interval in survey-quality.json')
    if not len(residuals) or np.percentile(residuals,95)>.48 or close.mean()<.35:
        raise ValueError('Insufficient direct class-2 support for the published DTM')
    altitude = float(centre_z[0])
    origin = xy[0]
    source = dict(project='USGS CO_DRCOG_3_2020',source_type='Native airborne LiDAR bare-earth DTM',
                  raster_resolution_m=1,road_way=way['id'],road_version=way['version'],
                  road_source=f'https://www.openstreetmap.org/way/{way["id"]}',
                  road_license='© OpenStreetMap contributors, ODbL 1.0',
                  authority=cfg['authority'],origin_survey_z_m=altitude,
                  origin_webmercator_m=(line[0]+origin[::-1]/scales).tolist(),
                  local_axes='North, East, Up, metres',xy_scale=scales.tolist(),
                  quality=quality,dtm_blocks=cog.records(),source_url=BASE,
                  used_ept_nodes={n:hashlib.sha256((survey.CACHE/cfg['survey']/'ept'/(n+'.laz')).read_bytes()).hexdigest()
                                  for n in sorted(nodes)},terrain_grid=grid(cog,xy,altitude))
    source['terrain_grid']['origin_local_xy'] = (np.asarray(source['terrain_grid']['origin_local_xy'])-origin).tolist()
    sample = dict(id='OldFallRiverLong',name=cfg['name'],surface='gravel',
                  source=source,center=np.column_stack((xy-origin,centre_z-altitude)).round(4).tolist(),
                  widths=widths.round(4).tolist(),width_m=cfg['width'],offsets=offsets.tolist(),
                  heights=(heights-altitude).round(4).tolist())
    save(SOURCE,sample)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--fetch-max-bytes',type=int)
    args = cli.parse_args()
    build(args.fetch_max_bytes)
