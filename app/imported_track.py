"""Persistent LiDAR project registry and adapter for independent Contour stages."""
import hashlib
import gzip
import io
import json
import os
import re
import shutil
import struct
import sys
import uuid
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

KEY = re.compile(r'lidar-[0-9a-f]{12}')


def root():
    return Path(os.environ.get('CONTOUR_DATA', str(Path(__file__).parent/'local'))).resolve()/'tracks'


def is_imported(key):
    return isinstance(key, str) and KEY.fullmatch(key) is not None


def validate_survey_scale(value):
    if type(value) not in (int, float) or not 0 < value <= sys.float_info.max:
        raise ValueError('Survey scale must be a positive, finite uniform multiplier.')
    return float(value)


def refresh(stages):
    # The bridge can list recovery drafts while another request scans the
    # registry. Keep known routes available until their removal is confirmed.
    stale = {key for key in list(stages) if is_imported(key)}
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
        style = 'Free Draw gravel' if metadata['source'].get('kind') == 'contour-sketch/1' else 'LiDAR gravel alpha'
        stages[metadata['key']] = (metadata['name'], style, str(file.parent), metadata['level'])
        stale.discard(key)
    for key in stale:
        stages.pop(key, None)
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
    scale = validate_survey_scale(params.get('survey_scale', 1))
    key = 'lidar-'+uuid.uuid4().hex[:12]
    result = prepare(params['path'], params['route_pixels'], key, name,
                     width_m=params.get('width_m', 6),
                     test_length_m=18.288 if mode == 'test' else None,
                     padding_m=40, lidar_confirmed=params.get('lidar_confirmed') is True)
    if result['road']['station'][-1] < 80:
        raise ValueError('This alpha needs at least 80 metres of surveyed road for the start and finish setup.')
    if scale != 1:
        derivation = {'xyz_scale': scale}
        result['source_metadata']['simulation_derivation'] = derivation
        result['sample']['source']['simulation_derivation'] = derivation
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
    source = {**sample['source'], 'sha256':hashlib.sha256(raw).hexdigest(),
              'source_type':'bundled LiDAR-derived road sample'}
    sample['source'] = source
    return _store(key, sample['name'], 'full',
                  dict(sample=sample, road=road, source_metadata=source, test_window=None))


def starter_catalog():
    """List prepared survey roads without creating or changing a project."""
    folder = Path(__file__).resolve().parent/'sample-data'/'starter-roads'
    catalog = json.loads((folder/'manifest.json').read_bytes())
    if catalog.get('format') != 'contour-starter-catalog/1' or not isinstance(catalog.get('tracks'), list):
        raise ValueError('The starter-track catalog is invalid.')
    return catalog['tracks']


def read_starter(identity):
    """Create a fresh editable project from a bundled, hash-checked survey road."""
    if not isinstance(identity, str) or not re.fullmatch(r'[a-z0-9-]{1,60}', identity):
        raise ValueError('Choose an included starter track.')
    matches = [entry for entry in starter_catalog() if entry.get('id') == identity]
    if len(matches) != 1:
        raise ValueError('Choose an included starter track.')
    entry = matches[0]
    if entry.get('file') != identity+'.json.gz' or not re.fullmatch(r'[0-9a-f]{64}', entry.get('sha256', '')):
        raise ValueError('The starter-track catalog entry is invalid.')
    file = Path(__file__).resolve().parent/'sample-data'/'starter-roads'/entry['file']
    raw = file.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry['sha256']:
        raise ValueError('The starter-track file changed. Restore the complete Contour package.')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        data = stream.read(64*1024*1024+1)
    if len(data) != entry.get('uncompressed_bytes') or len(data) > 64*1024*1024:
        raise ValueError('The starter-track file has an unexpected size.')
    bundle = json.loads(data)
    metadata, sample, road = bundle['metadata'], bundle['sample'], bundle['road']
    if (bundle.get('format') != 'contour-starter-road/1' or metadata.get('name') != entry.get('name')
            or metadata.get('mode') != 'full' or metadata.get('test_window') is not None
            or abs(road['station'][-1]-entry['length_m']) > .01):
        raise ValueError('The starter-track road data is invalid.')
    return entry, metadata, sample, road


def create_starter(identity):
    entry, metadata, sample, road = read_starter(identity)
    key = 'lidar-'+uuid.uuid4().hex[:12]
    sample['id'] = key
    result = _store(key, entry['name'], 'full', dict(sample=sample, road=road,
                    source_metadata=metadata['source'], test_window=None))
    return result


def _store(key, name, mode, result, *, initialize=None):
    from painter import packed, write_atomic
    from project import STAGES, track
    directory = root()/key
    directory.mkdir(parents=True, exist_ok=False)
    try:
        metadata = dict(format='contour-lidar-stage/1', key=key, name=name,
                        level='ContourLidar'+key[6:], mode=mode,
                        test_window=result.get('test_window'),
                        default_road_texture_width_m=5.5,
                        ground_style='wales-fresh-v2', source=result['source_metadata'], environment='elatia-gravel-alpha')
        for filename, data in [('road.json', result['road']), ('sample.json', result['sample']),
                               ('stage.json', metadata)]:
            write_atomic(directory/filename, packed(data))
        refresh(STAGES)
        info = track(key).info
        response = dict(stage=key, info=info)
        if initialize:
            response.update(initialize(key))
        return response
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
    # Keep the saved revision so the locked draft can be upgraded atomically.
    from showcases import refresh_official_road
    refresh_official_road(instance)
    if metadata['source'].get('kind') == 'contour-sketch/1':
        from horizon import SKETCH_HILLS_VERSION, fit_sketch_hills
        if instance.road.get('sketch_hills', 0) < SKETCH_HILLS_VERSION:
            # Older sketches froze the banks before adjacent legs were fitted.
            # Only derive heights. Preserve every XY, face, placement and the
            # original sharing baseline. Preview and cook use the same mesh.
            instance.source_road = instance.road
            terrain = {k: dict(m) for k, m in instance.road['terrain'].items()}
            instance.road = dict(instance.road, terrain=terrain)
            fit_sketch_hills(instance.road)
            instance.hash = fingerprint(instance.road)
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
    from showcases import RETIRED_REVERSE_KEY, identify, retired_survey
    showcase = identify(instance)
    style = 'Free Draw gravel' if metadata['source'].get('kind') == 'contour-sketch/1' else 'LiDAR gravel alpha'
    instance.info = dict(key=key, name=metadata['name'], style=style,
                         revision=instance.revision, length=float(instance.station[-1]),
                         road=np.round(np.column_stack((instance.points, instance.width, instance.station)), 3).tolist(),
                         plants=[], new_stage=True,
                         supports_dressing=not metadata.get('test_window') and (
                             bool(showcase) or retired_survey(instance) or 'event_timing_start_m' not in instance.road),
                         showcase=showcase['id'] if showcase else None,
                         official=key == RETIRED_REVERSE_KEY or bool(showcase and key == showcase['key']),
                         test_window=metadata.get('test_window'), source=metadata['source'],
                         environment='elatia-gravel-alpha', max_wheel_camber_degrees=peak_camber)
    verts, faces, n = [], [], 0
    for surface in instance.road['terrain'].values():
        v = np.asarray(surface['vertices'], dtype='<f4')
        f = np.asarray(surface['triangles'], dtype='<u4')+n
        verts.append(v); faces.append(f); n += len(v)
    vs, fs = np.concatenate(verts), np.concatenate(faces)
    instance.geometry = struct.pack('<II', len(vs), len(fs))+vs.tobytes()+fs.tobytes()
