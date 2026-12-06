"""Extend the road shader over existing terrain, without changing its surface."""
import math
import hashlib
import struct
import numpy as np
from scipy.spatial import cKDTree
from elatia_road_shoulder import attrs
from native import import_path
from stagegen.extract.zen import Package
from stagegen.extract.unversioned import Reader
from stagegen.build.writers import _hdr_for
from stagegen.build.zen_write import rewrite_package


def validate_width(value):
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 12):
        raise ValueError('Road texture extension must be between 0 and 12 metres per side.')


def apply(data, track, width, terrain_materials, protected_sections=()):
    from cook import component, arrays
    validate_width(width)
    package = Package(data)
    index, head, parts, border, box, refs, tail = component(package, True)
    road = attrs(parts[0])
    if len(road) % 7 or road['uv'].shape[1] != 8:
        raise ValueError('Road texture width requires the supported seven-column road layout.')
    rows = road.reshape(-1, 7)
    centres = rows['position'][:, 3, :2]
    tree = cKDTree(centres)

    def frame(points):
        nearest = tree.query(points[:, :2])[1]
        candidates = np.stack((np.maximum(0, nearest-1), np.minimum(len(centres)-2, nearest)), axis=1)
        start = centres[candidates]
        delta = centres[candidates+1] - start
        length2 = np.sum(delta*delta, axis=2)
        fraction = np.clip(np.sum((points[:, None, :2]-start)*delta, axis=2) / np.maximum(length2, 1e-12), 0, 1)
        projected = start + fraction[:, :, None]*delta
        best = np.argmin(np.sum((points[:, None, :2]-projected)**2, axis=2), axis=1)
        segment = candidates[np.arange(len(points)), best]
        fraction = fraction[np.arange(len(points)), best]
        centre = projected[np.arange(len(points)), best]
        tangent = centres[segment+1]-centres[segment]
        normal = tangent[:, [1, 0]] * [-1, 1]
        normal /= np.maximum(1e-12, np.linalg.norm(normal, axis=1))[:, None]
        signed = np.sum((points[:, :2]-centre)*normal, axis=1)
        edge = np.where(signed < 0, 0, 6)
        neighbor = np.where(signed < 0, 1, 5)
        def interpolate(field, column):
            a = rows[field][segment, column]
            b = rows[field][segment+1, column]
            return a + fraction[:, None]*(b-a)
        edge_xyz = interpolate('position', edge)
        inner_xyz = interpolate('position', neighbor)
        edge_uv = interpolate('uv', edge)
        inner_uv = interpolate('uv', neighbor)
        across = edge_xyz-inner_xyz
        ratio = np.sum((points-edge_xyz)*across, axis=1)/np.maximum(1e-12,np.sum(across*across,axis=1))
        uv = edge_uv + ratio[:, None]*(edge_uv-inner_uv)
        half = np.abs(np.sum((edge_xyz[:, :2]-centre)*normal,axis=1))
        colors = rows['color'][segment+(fraction>=.5),edge]
        return (np.abs(signed)-half)/100, uv, colors

    def section(vertices, faces, flags):
        positions = vertices['position']
        return (_hdr_for([0,1,2,4],[3])+struct.pack('<I',len(vertices))+vertices.tobytes()+
                struct.pack('<I',faces.size)+np.asarray(faces,dtype='<u4').tobytes()+
                struct.pack('<6d',*positions.min(axis=0),*positions.max(axis=0))+flags)

    def clip(vertices, distances, inside):
        result = []
        for i, end in enumerate(vertices):
            start = vertices[i-1]
            da, db = distances[i-1]-width, distances[i]-width
            a, b = (da <= 0, db <= 0) if inside else (da >= 0, db >= 0)
            if a != b and da != 0 and db != 0:
                fraction = da/(da-db)
                point = start.copy()
                for field in ('position','normal','tangent','uv'):
                    point[field] = start[field]+fraction*(end[field]-start[field])
                result.append(point)
            if b:
                result.append(end.copy())
        return [result[0:1]+result[i:i+2] for i in range(1,len(result)-1)]

    def area(vertices, faces):
        points = vertices['position'][faces]
        return np.linalg.norm(np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0]),axis=1).sum()/2

    output, materials = [parts[0]], [refs[0]]
    total_before, total_after = 0., 0.
    for part, ref in zip(parts[1:], refs[1:]):
        if import_path(package,ref) not in terrain_materials or hashlib.sha256(part).hexdigest() in protected_sections:
            output.append(part);materials.append(ref);continue
        vertices = attrs(part)
        _, faces, _ = arrays(part)
        distances, _, _ = frame(vertices['position'])
        inside = distances[faces] <= width
        whole_inside, whole_outside = inside.all(axis=1), (~inside).all(axis=1)
        crossing = faces[~(whole_inside|whole_outside)]
        total_before += area(vertices,faces)
        for selected, road_side in ((whole_inside,True),(whole_outside,False)):
            used, inverse = np.unique(faces[selected], return_inverse=True)
            records = vertices[used].copy()
            triangles = inverse.reshape(-1,3).astype('<u4')
            extra = [triangle for face in crossing for triangle in clip(vertices[face],distances[face],road_side)]
            if extra:
                extra = np.array(extra,dtype=vertices.dtype).reshape(-1)
                triangles = np.vstack((triangles,np.arange(len(extra),dtype='<u4').reshape(-1,3)+len(records)))
                records = np.concatenate((records,extra))
            if not len(triangles):
                continue
            total_after += area(records,triangles)
            if road_side:
                target = np.zeros(len(records),dtype=road.dtype)
                for field in ('vh','th','position','normal','tangent','color'):
                    target[field] = road[field][0] if field in ('vh','th') else records[field]
                target['uv'] = frame(records['position'])[1]
                target['color'] = frame(records['position'])[2]
                records = target
            output.append(section(records,triangles,part[-2:]))
            # Restore the outer ground shader when narrowing an existing wide verge.
            materials.append(refs[0] if road_side else terrain_materials[import_path(package,ref)])
    if not np.isclose(total_before,total_after,rtol=1e-9,atol=.1):
        raise ValueError('Road appearance edit changed terrain surface area.')
    body = head+struct.pack('<I',len(output))+b''.join(output)+border+box.astype('<f8').tobytes()+struct.pack('<I',len(materials))+struct.pack('<'+'i'*len(materials),*materials)+tail
    result = rewrite_package(package,{index:body})
    saved = Package(result)
    _,_,readback,_,_,_,_ = component(saved,True)
    if readback != output or readback[0] != parts[0]:
        raise ValueError('Road appearance readback failed.')
    if any(package.export_bytes(e)!=saved.export_bytes(saved.exports[i]) for i,e in enumerate(package.exports) if i!=index):
        raise ValueError('Road appearance changed a gameplay export.')
    return result,dict(extra_width_per_side_m=width,driving_section_unchanged=True,
                       terrain_area_before_cm2=float(total_before),terrain_area_after_cm2=float(total_after))
