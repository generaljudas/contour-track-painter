"""Report measured stock road joins from the owner's ACR installation.

Run with the interpreter in a complete Contour package. Only numeric
observations and material paths are emitted. No game files are modified.
"""
import json
import struct

import numpy as np
from scipy.spatial import cKDTree

from assets import mesh, native_mesh
from native import import_path
from project import game
from stagegen.extract.zen import Package

SAMPLES = (('GreeceS3Elatia', '0906'), ('WalesS4HafrenSouth', '0004'))


def material(path):
    return Package(game().read('acr/Content/' + path[6:] + '.uasset'))


def parameter(package, name):
    key = struct.pack('<IIBi', package.names.index(name), 0, 2, -1)
    body = package.export_bytes(package.exports[0])
    if body.count(key) != 1:
        raise ValueError('Expected one parameter ' + name)
    return body, body.index(key) + len(key)


def inputs(path):
    instance = material(path)
    result = {}
    for name in ('MasksA (T2d)', 'MasksB (T2d)', 'Normal (T2d)'):
        body, offset = parameter(instance, name)
        result[name] = import_path(instance, struct.unpack_from('<i', body, offset)[0])
    return result


def shared_soil():
    root = '/Game/Environments/GreeceS3Elatia/'
    result = {}
    for path, name in [('GravelMaterial/MI_ElatiaGravel1', 'Layer3_BaseColor'),
                       ('GravelMaterial/MI_ElatiaGravel1RoadsideParent', 'Material1Color'),
                       ('TerrainMaterial/MI_ElatiaTerrainParent', 'Material1Color')]:
        instance = material(root + path)
        data, offset = parameter(instance, name)
        result[path] = import_path(instance, struct.unpack_from('<i', data, offset)[0])
    return result


def audit(level, tile):
    prefix = f'/Game/Environments/{level}/GeneratedSplits/SM_{level}Track{tile}'
    road, terrain = [native_mesh(prefix + '_' + name + '_0') for name in ('Road', 'Terrain')]
    _, payload, lod, *_ = mesh(prefix + '_Road_0')
    channels, = struct.unpack_from('<I', payload, lod.pos_off + lod.n*12 + 2)
    centre, trim = sorted(road['sections'], key=lambda s: 'Roadside' in s['material'])
    ground, = terrain['sections']
    a, b, c = [np.unique(part['faces']) for part in (centre, trim, ground)]
    distance, nearest = cKDTree(road['vertices'][a]).query(road['vertices'][b])
    outer_distance, outside = cKDTree(terrain['vertices'][c]).query(road['vertices'][b])
    # Static mesh positions are in centimetres. Count road-side records,
    # including any duplicate vertices created by splitting texture islands.
    inner, outer = distance < .01, outer_distance < .01
    u = road['uv'][b, 0, 0]
    if not inner.any() or not outer.any():
        raise ValueError('The sampled mesh splits no longer touch.')
    trim_inputs, ground_inputs = inputs(trim['material']), inputs(ground['material'])
    if trim_inputs != ground_inputs:
        raise ValueError('The sampled materials no longer share their tile inputs.')
    return dict(level=level, split=prefix, trim=trim['material'], terrain=ground['material'],
                shared_inputs=trim_inputs, road_uv_channels=channels,
                inside_records=int(inner.sum()), outside_records=int(outer.sum()),
                inside_normal_mismatches=int(np.any(road['normals'][a[nearest[inner]]]
                                                     != road['normals'][b[inner]], axis=1).sum()),
                outside_normal_mismatches=int(np.any(terrain['normals'][c[outside[outer]]]
                                                      != road['normals'][b[outer]], axis=1).sum()),
                median_inner_u=float(np.median(u[inner])), median_outer_u=float(np.median(u[outer])),
                median_nearest_core_m_at_u_one=float(np.median(distance[abs(u-1) < .01]) / 100))


if __name__ == '__main__':
    parent = material('/Game/Environments/GreeceS3Elatia/GravelMaterial/MI_ElatiaGravel1RoadsideParent')
    switches = {}
    for name in ('IsTrim', 'ExternalBlending', 'ExternalBlendingUsesNoiseMask'):
        data, pos = parameter(parent, name)
        switches[name] = data[pos]
    print(json.dumps(dict(build=game().build, elatia_switches=switches, soil_layers=shared_soil(),
                          samples=[audit(*sample) for sample in SAMPLES]), indent=2))
