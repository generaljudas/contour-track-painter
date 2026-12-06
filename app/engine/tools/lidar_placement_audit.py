"""Check original Gold Hill geometry against native bounds without building a mod."""
import json

import numpy as np

from host import CELL, FORWARD, LEVEL, ROOT, StageFiles, load_reader, prepare_decoder
from scene import fingerprint


OUTPUT = ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json'


def search_placement(points, limits):
    """Find a rigid yaw and translation with the best minimum face clearance."""
    best = None
    for yaw in range(360):
        radians = np.deg2rad(yaw)
        cosine, sine = np.cos(radians), np.sin(radians)
        rotation = np.array([[cosine, sine, 0], [-sine, cosine, 0], [0, 0, 1]])
        rotated = points @ rotation
        rotated_bounds = np.stack((rotated.min(axis=0), rotated.max(axis=0)))
        offset = limits.mean(axis=0) - rotated_bounds.mean(axis=0)
        margin = (np.diff(limits, axis=0) - np.diff(rotated_bounds, axis=0))[0] / 2
        # Vertical clearance is the same for all yaws. Among equal minimum
        # margins, prefer the angle that leaves the most horizontal room.
        score = (margin.min(), margin[:2].min(), margin[:2].max())
        if best is None or score > best[0]:
            best = score, yaw, rotation, offset, rotated_bounds+offset, margin
    _, yaw, rotation, offset, bounds, margin = best
    return dict(yaw_deg=yaw, rotation=rotation.tolist(), origin_ue_m=offset.tolist(),
                ground_bounds_ue_m=bounds.tolist(), clearance_per_axis_m=margin.tolist(),
                fits=bool(np.all(margin>=0)))


def station_plan(forward, course_length, begin=140., finish=3860.):
    """Measure the stock sequence spacing and apply it to authored timing stations."""
    from stagegen.build.level import decode_components
    from stagegen.extract.splines import read_spline_points

    line = read_spline_points(forward,'CenterSpline')[1]/100
    edges = np.diff(line,axis=0)
    lengths = np.linalg.norm(edges,axis=1)
    stations = np.r_[0,np.cumsum(lengths)]
    xy_length_sq = (edges[:,:2]**2).sum(axis=1)
    roles = {
        'BC_CompleStartTargetPoint_C_':'car_start',
        'BC_StartSequenceTrigger_C_':'start_sequence',
        'BC_EndSequenceTrigger_C_':'end_sequence',
        'BC_PostRaceCamera_C_':'post_finish_camera',
    }

    def project(point):
        delta = point[:2]-line[:-1,:2]
        along = np.divide((delta*edges[:,:2]).sum(axis=1),xy_length_sq,
                          out=np.zeros(len(delta)),where=xy_length_sq>0)
        along = np.clip(along,0,1)
        nearest = int(np.linalg.norm(delta-along[:,None]*edges[:,:2],axis=1).argmin())
        return float(stations[nearest]+along[nearest]*lengths[nearest])

    stock, sectors = {}, []
    for item in decode_components(forward):
        if not item.root or item.loc is None:
            continue
        name = forward.exports[item.owner].name
        if name.startswith('RaceSector_'):
            sectors.append(project(item.loc/100))
        for prefix, role in roles.items():
            if name.startswith(prefix):
                if role in stock:
                    raise ValueError('Multiple Forward components for '+role)
                stock[role] = project(item.loc/100)
    if len(sectors)!=4 or set(stock)!=set(roles.values()):
        raise ValueError('Missing stock sequence and timing components')
    stock['timing_begin'], stock['timing_finish'] = min(sectors), max(sectors)
    # These gates give the start marshal room on the surveyed opening straight
    # and retain braking ground beyond the complete native finish sequence.
    authored = {
        'timing_begin':begin,
        'timing_finish':finish,
        'car_start':begin + stock['car_start']-stock['timing_begin'],
        'start_sequence':begin + stock['start_sequence']-stock['timing_begin'],
        'end_sequence':finish + stock['end_sequence']-stock['timing_finish'],
        'post_finish_camera':finish + stock['post_finish_camera']-stock['timing_finish'],
    }
    if (not 0<authored['car_start']<authored['start_sequence']<begin<finish<authored['end_sequence']<course_length
            or not finish<authored['post_finish_camera']<course_length):
        raise ValueError('Proposed sequence extends outside the surveyed road')
    return dict(stock_stations_m=stock, proposed_stations_m=authored,
                proposed_timing_gates_m=np.linspace(begin,finish,4).tolist(), timed_m=finish-begin,
                metres_after_end_sequence=course_length-authored['end_sequence'])


def run():
    from deployment import GOLD_HILL_LEVEL
    from lidar_stages import FULL_OUTPUT
    from stage import save

    load_reader()
    prepare_decoder()
    from lidar_bounds import physics_brush
    from native import export_index, unique
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.zen import Package
    from stagegen.build.wp_hash import read_grid

    course = FULL_OUTPUT/GOLD_HILL_LEVEL
    road = json.loads((course/'road.json').read_text())
    survey = json.loads((course/'survey-build.json').read_text())
    if fingerprint(road) != survey['road_sha256']:
        raise ValueError('Gold Hill geometry differs from the saved survey build')
    fs = StageFiles()
    world = Package(fs.read(LEVEL))
    _, _, brush_centre, brush_half = physics_brush(world)
    physics = np.stack((brush_centre-brush_half, brush_centre+brush_half))/100
    forward = export_index(world, FORWARD)
    cell = unique((e for e in world.exports if e.outer == forward and
                   e.name.startswith('WorldPartitionRuntimeCellDataSpatialHash_')), 'Forward bounds')
    bounds = Reader(world.export_bytes(cell))
    if bounds.header() != [1,2,4,6]:
        raise ValueError('Unexpected Forward cell layout')
    bounds.f32()
    content = np.array([bounds.f64() for _ in range(6)]).reshape(2,3)/100
    grid = unique((e for e in world.exports if e.name.startswith('WorldPartitionRuntimeSpatialHash_')), 'stock spatial hash')
    grid_data = world.export_bytes(grid)
    reader = Reader(grid_data,4)
    if reader.u32()!=1 or reader.header()[:3]!=[0,2,3] or reader.fname(world.names)!='MainGrid':
        raise ValueError('Unexpected stock streaming grid')
    reader.i32()
    loading_range = reader.f32()/100
    if forward+1 not in {i for group in read_grid(grid_data)[0][-1].layer_cells for i in group}:
        raise ValueError('Forward cell is missing from the top-level grid')

    # A diagonally expanded rectangle lies within the radial loading range.
    # Keep the same 10 m reserve used by the existing native readback.
    diagonal = (loading_range-10)/np.sqrt(2)
    limits = physics.copy()
    limits[0,:2] = np.maximum(limits[0,:2], content[0,:2]-diagonal)
    limits[1,:2] = np.minimum(limits[1,:2], content[1,:2]+diagonal)
    if np.any(limits[0]>=limits[1]):
        raise ValueError('Stock physics and Forward volumes do not intersect')
    contact = np.vstack([np.asarray(m['vertices']) for m in (road['driving_mesh'], *road['terrain'].values())])
    placement = search_placement(contact,limits)
    centre = np.asarray(road['centre'])
    moved = centre @ np.asarray(placement['rotation']) + placement['origin_ue_m']
    distance = np.linalg.norm(np.diff(centre,axis=0),axis=1)
    np.testing.assert_allclose(np.linalg.norm(np.diff(moved,axis=0),axis=1),distance,atol=1e-9,rtol=0)
    course_length = float(distance.sum())
    timing = station_plan(Package(fs.read(CELL)),course_length)
    report = dict(build=fs.build, course=survey['name'], road_sha256=survey['road_sha256'],
                  surveyed_road_m=course_length, contact_vertices=len(contact),
                  stock_physics_bounds_ue_m=physics.tolist(), stock_forward_bounds_ue_m=content.tolist(),
                  stock_loading_range_m=loading_range, searched_horizontal_angles=360,
                  usable_bounds_ue_m=limits.tolist(), placement=placement, timing=timing,
                  scope='Offline rigid placement and proposed gameplay stations for the original survey.')
    save(OUTPUT,report)
    print(json.dumps(report,indent=2))
