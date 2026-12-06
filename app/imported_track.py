"""Persistent LiDAR project registry and adapter for independent Contour stages."""
import hashlib
import json
import os
import re
import shutil
import struct
import uuid
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

KEY = re.compile(r'lidar-[0-9a-f]{12}')


def root():
    return Path(os.environ.get('CONTOUR_DATA', str(Path(__file__).parent/'local'))).resolve()/'tracks'


def is_imported(key):
    return isinstance(key, str) and KEY.fullmatch(key) is not None


def refresh(stages):
    for key in list(stages):
        if is_imported(key):stages.pop(key)
    for file in root().glob('lidar-*/stage.json'):
        if not is_imported(file.parent.name):
            continue
        try:
            metadata = json.loads(file.read_bytes())
            key=file.parent.name
            if (not isinstance(metadata,dict) or metadata.get('format')!='contour-lidar-stage/1' or metadata.get('key')!=key
                    or metadata.get('level')!='ContourLidar'+key[6:]
                    or not isinstance(metadata.get('name'),str) or not 1<=len(metadata['name'])<=70
                    or metadata.get('mode') not in ('test','full')
                    or not isinstance(metadata.get('source'),dict)
                    or not (file.parent/'road.json').is_file()):
                continue
        except (ValueError,TypeError,OSError):
            # A damaged project must not prevent the other tracks opening.
            continue
        stages[metadata['key']] = (metadata['name'], 'LiDAR gravel alpha', str(file.parent), metadata['level'])
    return stages


def create(params):
    from lidar_import import prepare
    from painter import packed, write_atomic
    from project import STAGES, track
    name = params.get('name', '').strip()
    if not 1 <= len(name) <= 70 or any(ord(c) < 32 for c in name):
        raise ValueError('Give the track a name of 1 to 70 characters.')
    mode = params.get('mode', 'test')
    if mode not in ('test', 'full'):
        raise ValueError('Choose a short test or a full route.')
    key = 'lidar-'+uuid.uuid4().hex[:12]
    result = prepare(params['path'], params['route_pixels'], key, name,
                     width_m=params.get('width_m', 6),
                     test_length_m=18.288 if mode == 'test' else None,
                     padding_m=40, lidar_confirmed=params.get('lidar_confirmed') is True)
    if result['road']['station'][-1] < 80:
        raise ValueError('This alpha needs at least 80 metres of surveyed road for the start and finish setup.')
    return _store(key, name, mode, result)


def create_sample():
    """Create an independent paintable project from the bundled survey excerpt."""
    import project  # Configure the bundled engine before importing its scene tools.
    from lidar_scene import build_scene
    sample_path = Path(__file__).resolve().parent/'sample-data'/'gold-hill-road.json'
    raw = sample_path.read_bytes()
    sample = json.loads(raw)
    key = 'lidar-'+uuid.uuid4().hex[:12]
    sample['id'] = key
    road, _ = build_scene(sample, decorate=False)
    if road['station'][-1] < 98.288:
        raise ValueError('The bundled sample does not contain the expected approach and runoff.')
    window = dict(from_m=40., to_m=58.288, length_m=18.288,
                  approach_m=40., runout_m=float(road['station'][-1]-58.288))
    source = {**sample['source'], 'sha256':hashlib.sha256(raw).hexdigest(),
              'source_type':'bundled LiDAR-derived road sample', 'test_window':window}
    sample['source'] = source
    return _store(key, sample['name'], 'test',
                  dict(sample=sample, road=road, source_metadata=source, test_window=window))


def _store(key, name, mode, result):
    from painter import packed, write_atomic
    from project import STAGES, track
    directory = root()/key
    directory.mkdir(parents=True, exist_ok=False)
    try:
        metadata = dict(format='contour-lidar-stage/1', key=key, name=name,
                        level='ContourLidar'+key[6:], mode=mode,
                        test_window=result.get('test_window'),
                        source=result['source_metadata'], environment='elatia-gravel-alpha')
        for filename, data in [('road.json', result['road']), ('sample.json', result['sample']),
                               ('stage.json', metadata)]:
            write_atomic(directory/filename, packed(data))
        refresh(STAGES)
        info = track(key).info
        return dict(stage=key, info=info)
    except Exception:
        STAGES.pop(key, None)
        if directory.parent == root() and directory.name == key:
            shutil.rmtree(directory)
        raise


def load(instance, key):
    from project import Ground, fingerprint, read
    from lidar_native import fit_world
    instance.key = key
    instance.folder = root()/key
    metadata = read(instance.folder/'stage.json')
    instance.metadata = metadata
    instance.level = metadata['level']
    instance.road = read(instance.folder/'road.json')
    instance.hash = fingerprint(instance.road)
    instance.instances = {}
    instance.paths = {}
    original_revision = hashlib.sha256((instance.hash+fingerprint(metadata)).encode()).hexdigest()
    instance.revision = metadata.get('collaboration_revision', original_revision)
    if not isinstance(instance.revision, str) or not re.fullmatch('[0-9a-f]{64}', instance.revision):
        raise ValueError('The portable project baseline revision is invalid.')
    instance.scenery = dict(format='creator-scene/1', stage=key, road_sha256=instance.hash,
                            assets={}, instances=[])
    instance.ground = Ground(instance.road)
    instance.points = np.asarray(instance.road['centre'])
    instance.index = cKDTree(instance.points[:, :2])
    origin = fit_world(instance.road, [])[2]
    instance.fit = dict(origin_ue_m=np.asarray(origin).tolist(), rotation=np.eye(3).tolist())
    instance.station = np.asarray(instance.road['station'])
    instance.width = np.asarray(instance.road['widths'])
    mesh = np.asarray(instance.road['driving_mesh']['vertices'], dtype=float)
    columns = instance.road['driving_columns']
    rows = mesh.reshape(-1, columns, 3)
    left, right = rows[:, 2], rows[:, 4]
    separation = np.linalg.norm(right[:, :2] - left[:, :2], axis=1)
    if np.any(separation <= 0):
        raise ValueError('The imported road has invalid wheel-track spacing.')
    peak_camber = float(np.degrees(np.arctan(np.max(np.abs(right[:, 2]-left[:, 2])/separation))))
    allowed = ['/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03',
               '/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01']
    instance.info = dict(key=key, name=metadata['name'], style='LiDAR gravel alpha',
                         revision=instance.revision, length=float(instance.station[-1]),
                         road=np.round(np.column_stack((instance.points, instance.width, instance.station)), 3).tolist(),
                         plants=[], new_stage=True, available_assets=allowed,
                         test_window=metadata.get('test_window'), source=metadata['source'],
                         environment='elatia-gravel-alpha', max_wheel_camber_degrees=peak_camber)
    verts, faces, n = [], [], 0
    for surface in instance.road['terrain'].values():
        v = np.asarray(surface['vertices'], dtype='<f4')
        f = np.asarray(surface['triangles'], dtype='<u4')+n
        verts.append(v); faces.append(f); n += len(v)
    vs, fs = np.concatenate(verts), np.concatenate(faces)
    instance.geometry = struct.pack('<II', len(vs), len(fs))+vs.tobytes()+fs.tobytes()
