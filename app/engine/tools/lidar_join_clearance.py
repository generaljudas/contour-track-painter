"""Measure native obstacle clearance along the saved Gold Hill contact strip."""
import struct

import numpy as np

from native import import_path


CHASSIS_HALF_M = np.array([2.20, 1.15, .96])
CHASSIS_CENTRE_HEIGHT_M = .84
STATION_STEP_M = .0625


def primitive_bounds(data):
    """Read conservative world-axis bounds for native UE-centimetre box, sphere and capsule records."""
    from stagegen.build.writers import SHAPE_SCHEMAS
    from stagegen.extract.unversioned import Reader

    low, high = [], []
    reader = Reader(data)
    for _ in range(reader.u32()):
        for shape in reader.header():
            if shape == 3:
                reader.i32()
                continue
            if shape == 4:
                reader.raw(16)
                reader.fstring()
                continue
            for _ in range(reader.u32()):
                fields = {key:reader.raw(SHAPE_SCHEMAS[shape][key]) for key in reader.header()}
                centre = np.frombuffer(fields[0], '<f8') / 100
                def metres(key):
                    return struct.unpack('<f',fields[key])[0] / 100
                if shape == 1:
                    extent = metres(1)
                else:
                    angles = np.deg2rad(np.frombuffer(fields[1], '<f8'))
                    sp, sy, sr = np.sin(angles)
                    cp, cy, cr = np.cos(angles)
                    axes = np.array([[cp*cy, cp*sy, sp],
                                     [sr*sp*cy-cr*sy, sr*sp*sy+cr*cy, -sr*cp],
                                     [-cr*sp*cy-sr*sy, sr*cy-cr*sp*sy, cr*cp]])
                    # Boxes store full dimensions. A capsule's shaft follows
                    # local Y; its radius extends past the shaft on both ends.
                    if shape == 0:
                        extent = np.array([metres(2),metres(3),metres(4)]) @ abs(axes) / 2
                    else:
                        extent = metres(2) + abs(axes[1]) * metres(3) / 2
                low.append(centre - extent)
                high.append(centre + extent)
    if reader.u32() or reader.p != len(data):
        raise ValueError('Unexpected native simple-shape section')
    return np.asarray(low), np.asarray(high)


def triangle_box_overlap(triangles, half):
    """Exact separating-axis test in chassis coordinates, including vertical faces."""
    triangles = triangles[np.all((triangles.min(1) <= half) & (triangles.max(1) >= -half), axis=1)]
    if not len(triangles):
        return False
    edges = np.roll(triangles, -1, axis=1) - triangles
    normal = np.cross(edges[:,0], edges[:,1])
    edge_axes = np.cross(edges[:,:,None,:], np.eye(3)[None,None,:,:]).reshape(-1,9,3)
    axes = np.concatenate((normal[:,None,:], edge_axes), axis=1)
    radius = np.abs(axes) @ half
    projection = np.einsum('ntc,nac->nta',triangles,axes)
    separated = (projection.min(1) > radius) | (projection.max(1) < -radius)
    return bool(np.any(~separated.any(1)))


def verify_clearance(centre, baked, package):
    """Test the swept route at dense stations against intact Welsh physics bodies."""
    length = np.r_[0, np.linalg.norm(np.diff(centre,axis=0),axis=1).cumsum()]
    stations = np.r_[np.arange(0, length[-1], STATION_STEP_M), length[-1]]
    def at(s):
        return np.column_stack([np.interp(s,length,col) for col in centre.T])
    centres = at(stations) + [0,0,CHASSIS_CENTRE_HEIGHT_M]
    delta = at(stations+.05) - at(stations-.05)
    yaw = np.arctan2(delta[:,1],delta[:,0])

    # A potentially intersecting obstacle must be within the chassis diagonal
    # plus the maximum reported clearance (4 m on each local axis).
    pad = np.linalg.norm(CHASSIS_HALF_M + 4.)
    minimum, maximum = centres.min(0)-pad, centres.max(0)+pad
    def nearby(lo,hi):
        return np.all((hi >= minimum) & (lo <= maximum), axis=-1)
    primitive_low, primitive_high = primitive_bounds(baked.mid)
    selected = nearby(primitive_low,primitive_high)
    shape_centres = (primitive_high[selected]+primitive_low[selected])/2
    shape_half = (primitive_high[selected]-primitive_low[selected])/2
    triangles = []
    for mesh in baked.meshes:
        if import_path(package,mesh.material_ref).rsplit('/',1)[-1].startswith('PM_Surface'):
            continue
        xyz = mesh.vertices[:,[0,2,1]]
        if nearby(xyz.min(0),xyz.max(0)):
            faces = xyz[mesh.indices.reshape(-1,3)]
            triangles.extend(faces[nearby(faces.min(1),faces.max(1))])
    faces = np.asarray(triangles,dtype=float).reshape(-1,3,3)
    lower, upper = faces.min(1), faces.max(1)
    bound = 4.
    closest_station = None
    for s,loc,angle in zip(stations,centres,yaw):
        co, si = np.cos(angle), np.sin(angle)
        axes = np.array([[co,si,0],[-si,co,0],[0,0,1]])
        abs_axes = np.abs(axes)
        # World XYZ and the car's local XY suffice for the box pair test
        # because both vertical axes coincide. Shape bounds are conservative.
        displacement = shape_centres-loc
        possible = np.all(abs(displacement) <= shape_half+CHASSIS_HALF_M@abs_axes,axis=1)
        projected = displacement[possible] @ axes.T
        radii = shape_half[possible] @ abs_axes.T + CHASSIS_HALF_M
        if np.any(np.all(abs(projected)<=radii,axis=1)):
            raise ValueError(f'Stock primitive envelope intersects chassis at {s:.2f} m')
        reach = (CHASSIS_HALF_M+bound) @ abs_axes
        select = np.all((upper>=loc-reach)&(lower<=loc+reach),axis=1)
        local_faces = (faces[select]-loc) @ axes.T
        if not len(local_faces) or not triangle_box_overlap(local_faces,CHASSIS_HALF_M+bound):
            continue
        if triangle_box_overlap(local_faces,CHASSIS_HALF_M):
            raise ValueError(f'Stock obstacle triangle intersects chassis at {s:.2f} m')
        lo, hi = 0., bound
        while hi-lo > .0005:
            mid = (lo+hi)/2
            if triangle_box_overlap(local_faces,CHASSIS_HALF_M+mid):
                hi = mid
            else:
                lo = mid
        bound, closest_station = lo, float(s)
    return dict(body_dimensions_m=(CHASSIS_HALF_M*2).tolist(),
                z_above_road_m=[CHASSIS_CENTRE_HEIGHT_M-CHASSIS_HALF_M[2],
                                CHASSIS_CENTRE_HEIGHT_M+CHASSIS_HALF_M[2]],
                shape_count=len(primitive_low), shape_envelope_hits=0,
                tested_poses=len(stations), sample_spacing_m=STATION_STEP_M,
                station_range_m=[0.,float(length[-1])],closest_obstacle_station_m=closest_station,
                minimum_hard_mesh_clearance_lower_bound_m=bound)
