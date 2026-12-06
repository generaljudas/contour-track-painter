"""Put an independently surveyed route in charge of the original-stage Forward cell."""
import numpy as np

from host import CELL
from lidar_walls import place_walls
from native import bind_visual_sections, spline_payloads
from procmesh import ORIGIN
from stagegen.build.level import decode_components, patched_payload
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.splines import read_spline_points
from stagegen.extract.zen import Package


SEQUENCES = {
    'BC_CompleStartTargetPoint_C_': 'car_start',
    'BC_StartSequenceTrigger_C_': 'start_sequence',
    'BC_EndSequenceTrigger_C_': 'end_sequence',
    'BC_PostRaceCamera_C_': 'post_finish_camera',
}
SECTORS = ('timing_begin', 'split_one', 'split_two', 'timing_finish')


class Route:
    """Metres in UE XYZ, 3D station, horizontal projection and signed UE right."""
    def __init__(self, points):
        self.points = np.asarray(points)
        self.edges = np.diff(self.points, axis=0)
        self.horizontal = np.linalg.norm(self.edges[:, :2], axis=1)
        if np.any(self.horizontal <= 0):
            raise ValueError('Coincident centreline XY coordinates')
        self.lengths = np.linalg.norm(self.edges, axis=1)
        self.station = np.r_[0., np.cumsum(self.lengths)]

    def project(self, point):
        delta = point[:2] - self.points[:-1, :2]
        t = np.clip(np.sum(delta * self.edges[:, :2], axis=1) / self.horizontal**2, 0, 1)
        nearest = self.points[:-1] + t[:, None] * self.edges
        i = np.argmin(np.linalg.norm(nearest[:, :2] - point[:2], axis=1))
        station = self.station[i] + t[i] * self.lengths[i]
        _, forward = self.at(station)
        right = np.array([-forward[1], forward[0]])
        offset = point - nearest[i]
        return float(station), float(offset[:2] @ right), float(offset[2]), forward

    def at(self, station):
        if not 0 <= station <= self.station[-1]:
            raise ValueError(f'Station {station} lies outside surveyed ground')
        i = int(np.clip(np.searchsorted(self.station, station, side='right') - 1, 0, len(self.edges)-1))
        t = (station - self.station[i]) / self.lengths[i]
        return self.points[i] + self.edges[i]*t, self.edges[i, :2]/self.horizontal[i]


def roles(pk, route):
    sequence = {}
    sectors = []
    for c in decode_components(pk):
        if not c.root or c.loc is None:
            continue
        name = pk.exports[c.owner].name
        if name.startswith('RaceSector_'):
            sectors.append(c)
        for prefix, role in SEQUENCES.items():
            if name.startswith(prefix):
                if role in sequence:
                    raise ValueError('Ambiguous actor for '+role)
                sequence[role] = c
    if len(sectors) != 4 or set(sequence) != set(SEQUENCES.values()):
        raise ValueError('Missing expected Forward actors')
    sectors.sort(key=lambda c: route.project(c.loc / 100)[0])
    sequence.update(zip(SECTORS, sectors))
    return sequence


def angle(forward):
    return np.degrees(np.arctan2(forward[1], forward[0]))


def actor_layout(stock, road, plan):
    """Use the tested importer convention for signed offsets and yaw on a replacement road."""
    host = Route(read_spline_points(stock, 'CenterSpline')[1] / 100)
    new = Route(np.asarray(road['centre']) + ORIGIN)
    np.testing.assert_allclose(road['station'], new.station, atol=1e-6, rtol=0)
    source = roles(stock, host)
    timing = plan['timing']
    stations = dict(timing['proposed_stations_m'])
    stations.update(zip(SECTORS, timing['proposed_timing_gates_m'], strict=True))
    target = {}
    for role, comp in source.items():
        host_s, offset, up, old_forward = host.project(comp.loc / 100)
        centre, forward = new.at(stations[role])
        right = np.array([-forward[1], forward[0]])
        pos = centre + [*(right * offset), up]
        rot = None if comp.rot is None else comp.rot.copy()
        if rot is not None:
            rot[1] = (rot[1] + angle(forward) - angle(old_forward) + 180) % 360 - 180
        target[role] = dict(export=comp.export, stock_station_m=host_s, station_m=stations[role],
                            right_m=offset, above_centre_m=up, ue_position_m=pos.tolist(),
                            component=stock.exports[comp.export].name,
                            native_scale_override=None if comp.scale is None else comp.scale.tolist(),
                            ue_rotation_deg=None if rot is None else rot.tolist())
    return target


def tyre_contacts(road, layout, cooked_baked=None):
    """Intersect four representative tyre XYs against road triangles using a vertical ray."""
    spawn = layout['car_start']
    centre = np.array(spawn['ue_position_m'])
    _, forward = Route(np.asarray(road['centre']) + ORIGIN).at(spawn['station_m'])
    # Test both plausible orientations. The actor is quarter-turned on the stock road.
    # The active car's actual wheelbase and tyre coordinates require live telemetry.
    yaw = np.deg2rad(spawn['ue_rotation_deg'][1]+90)
    forward_actor = np.array([np.cos(yaw), np.sin(yaw)])
    vertices = np.asarray(road['driving_mesh']['vertices']) + ORIGIN
    indices = np.asarray(road['driving_mesh']['triangles'])
    triangles = vertices[indices]
    if cooked_baked is not None:
        from stagegen.build import writers
        from native import import_path
        from lidar_native import PHYS, PHYS_ROAD
        matches = [m for m in writers.read_baked_full(cooked_baked).meshes
                   if len(m.vertices)==len(vertices)
                   and np.allclose(m.vertices[:, [0,2,1]], vertices, atol=.0002, rtol=0)
                   and np.array_equal(m.indices.reshape(-1,3), indices[:,[0,2,1]])]
        if len(matches)!=1 or import_path(cooked_baked, matches[0].material_ref)!=PHYS+PHYS_ROAD[road['surface']]:
            raise ValueError('Authored gravel contact was not found in cooked BakedData')
        triangles = matches[0].vertices[:, [0,2,1]][matches[0].indices.reshape(-1,3)].astype(float)
    rows = []
    for basis, heading in [('road',forward), ('spawn_yaw_plus_90',forward_actor)]:
        right = np.array([-heading[1], heading[0]])
        for axle in (-1.35, 1.35):
            for side in (-.85, .85):
                xy = centre[:2] + axle*heading + side*right
                near = triangles[np.all((triangles[:,:,:2].min(axis=1) <= xy) &
                                        (xy <= triangles[:,:,:2].max(axis=1)), axis=1)]
                a = near[:,0]
                b = near[:,1]-a
                c = near[:,2]-a
                det = b[:,0]*c[:,1]-b[:,1]*c[:,0]
                q = xy-a[:,:2]
                if np.any(abs(det)<1e-10):
                    raise ValueError('Degenerate road contact near spawn')
                u = (q[:,0]*c[:,1]-q[:,1]*c[:,0])/det
                v = (b[:,0]*q[:,1]-b[:,1]*q[:,0])/det
                inside = (u>=-1e-8)&(v>=-1e-8)&(u+v<=1+1e-8)
                z = (a[:,2]+u*b[:,2]+v*c[:,2])[inside]
                if not len(z) or np.ptp(z)>.005 or abs(centre[2]-z[0])>1:
                    raise ValueError('Spawn tyre misses continuous surveyed contact')
                rows.append(dict(basis=basis, longitudinal_m=axle, right_m=side,
                                 ground_ue_m=[*xy.tolist(), float(z[0])],
                                 spawn_pivot_above_contact_m=float(centre[2]-z[0])))
    return rows


def verify_gameplay(stock, cooked, road, plan, baked=None):
    layout = actor_layout(stock, road, plan)
    original = {c.export:c for c in decode_components(stock) if c.root and c.loc is not None}
    actual = {c.export:c for c in decode_components(cooked) if c.root and c.loc is not None}
    for role, profile in layout.items():
        c = actual[profile['export']]
        base = original[c.export]
        if (base.scale is None)!=(c.scale is None):
            raise ValueError('Unexpected component scale override on '+role)
        if c.scale is not None:
            np.testing.assert_array_equal(c.scale, base.scale)
        # Positions/angles are the only fields this adapter changes. Round-trip
        # them back to the stock values to check the BodyInstance, template
        # defaults, shape dimensions, references and trailing bytes unchanged.
        base_rot = np.zeros(3) if base.rot is None else base.rot
        restored = patched_payload(cooked,c,base.loc,base_rot)
        if restored != patched_payload(stock,base,base.loc,base_rot):
            raise ValueError('Changed non-pose fields on '+role)
        np.testing.assert_allclose(c.loc / 100, profile['ue_position_m'], atol=1e-7, rtol=0)
        if profile['ue_rotation_deg'] is None:
            if c.rot is not None:
                raise ValueError('Unexpected rotation on '+role)
        else:
            np.testing.assert_allclose(c.rot, profile['ue_rotation_deg'], atol=1e-7, rtol=0)
    centre = (np.asarray(road['centre']) + ORIGIN)*100
    edges = (np.asarray(road['mesh']['vertices']).reshape(-1,2,3)+ORIGIN)*100
    for name, expected in [('CenterSpline',centre), ('IdealSpline',centre), ('LeftBorderSpline',edges[:,0]),
                           ('RightBorderSpline',edges[:,1]), ('ContourSpline',road['reset_loops_cm'][0])]:
        np.testing.assert_allclose(read_spline_points(cooked,name)[1], expected, atol=1e-5, rtol=0)
    return dict(roles=layout, centre_vertices=len(centre), surveyed_length_m=float(road['station'][-1]),
                timed_length_m=layout['timing_finish']['station_m']-layout['timing_begin']['station_m'],
                after_stop_m=float(road['station'][-1]-layout['end_sequence']['station_m']),
                signed_lateral_axis='UE right = (-dy,dx)', tyre_contacts=tyre_contacts(road,layout,baked),
                tyre_contact_source='cooked BakedData' if baked is not None else 'surveyed road mesh')


def build_gameplay(game, road, sections, palette, plan, *, forward_template=None):
    """Use a clean stock or identity-renamed stock Forward cell and the surveyed road in adapter metres."""
    stock = Package(game.read(CELL))
    template = stock if forward_template is None else forward_template
    pk, payload, visible = bind_visual_sections(template, game, sections, palette, road['driving_columns'])
    spline_payloads(pk,road,payload)
    layout = actor_layout(stock,road,plan)
    components = {c.export:c for c in decode_components(pk) if c.root and c.loc is not None}
    for role, profile in layout.items():
        i = profile['export']
        c = components[i]
        if pk.exports[i].name != stock.exports[i].name or pk.exports[c.owner].name != stock.exports[stock.exports[i].outer].name:
            raise ValueError('Gameplay template no longer matches host '+role)
        rot = profile['ue_rotation_deg']
        payload[i] = patched_payload(pk,c,np.array(profile['ue_position_m'])*100,
                                     np.zeros(3) if rot is None else np.array(rot))
    cell, walls = place_walls(rewrite_package(pk,payload),road)
    report = verify_gameplay(stock,Package(cell),road,plan)
    if walls['uncovered_side_m'] > .01 or walls['min_sampled_clearance_m'] < 3.5:
        raise ValueError('Surveyed reset wall coverage or clearance failed')
    report['reset_walls'] = walls
    return cell, visible, list(plan['timing']['proposed_timing_gates_m']), report
