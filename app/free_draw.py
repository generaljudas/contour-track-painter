"""Create a local authored gravel road from a Free Draw sketch.

The browser and import share the same geometry evaluator. The resulting
project uses Contour's existing independent-route storage and build workflow.
"""
import hashlib
import json
import re
import subprocess
import uuid
from pathlib import Path

import numpy as np

MAX_SKETCH_BYTES = 2_000_000
APP = Path(__file__).resolve().parent


def geometry_folder():
    packaged = APP / 'free-draw'
    return packaged if packaged.is_dir() else APP.parent / 'experiments/free-draw'


def saved_sketch(key):
    """Read a drawing from the registered route, never from a client-supplied path."""
    from imported_track import is_imported, root
    if not is_imported(key):
        raise ValueError('Choose a Free Draw stage.')
    folder = root()/key
    metadata = json.loads((folder/'stage.json').read_bytes())
    source = metadata.get('source', {})
    if metadata.get('key') != key or source.get('kind') != 'contour-sketch/1':
        raise ValueError('This road has no Free Draw control points.')
    sample = json.loads((folder/'sample.json').read_bytes())
    sketch = sample.get('sketch')
    # Early authored stages stored the original beside the sampled centreline.
    if sketch is None:
        original = folder/'Contour-sketch.json'
        if original.is_file() and original.stat().st_size <= MAX_SKETCH_BYTES:
            data = original.read_bytes()
            if hashlib.sha256(data).hexdigest() == source.get('sha256'):
                sketch = json.loads(data)
    if not isinstance(sketch, dict) or sketch.get('format') != 'contour-sketch/1':
        raise ValueError('Original drawing unavailable. Open your saved sketch in New Track → Open Free Draw.')
    return sketch


def _sketch_file(identity):
    from painter import DATA
    if not isinstance(identity, str) or not re.fullmatch('[0-9a-f]{32}', identity):
        raise ValueError('Invalid sketch ID.')
    return DATA/'sketches'/(identity+'.json')


def read_drawing(identity):
    path = _sketch_file(identity)
    raw = path.read_bytes()
    entry = json.loads(raw)
    if entry['id'] != identity or entry['sketch']['format'] != 'contour-sketch/1':
        raise ValueError('Invalid saved sketch.')
    return dict(entry, revision=hashlib.sha256(raw).hexdigest())


def drawings():
    from painter import DATA
    rows = []
    for file in (DATA/'sketches').glob('*.json'):
        if not re.fullmatch('[0-9a-f]{32}', file.stem):
            continue
        try:
            entry = read_drawing(file.stem)
            rows.append(dict(id=file.stem, name=entry['name'], modified=file.stat().st_mtime))
        except (ValueError, TypeError, KeyError, OSError):
            continue
    return sorted(rows, key=lambda item: item['modified'], reverse=True)


def save_drawing(params):
    # Unfinished roads may be short or contain a bend that needs repairing.
    # Only promotion to a playable road requires full geometry checks.
    from painter import packed, write_atomic
    from project_store import locked
    name = params['name'].strip()
    text = params['sketch']
    if not 1 <= len(name) <= 70 or any(ord(c) < 32 for c in name):
        raise ValueError('Give this sketch a name of 1 to 70 characters.')
    if not isinstance(text, str) or len(text.encode()) > MAX_SKETCH_BYTES:
        raise ValueError('Keep sketches below 2 MB.')
    sketch = json.loads(text)
    if (not isinstance(sketch, dict) or sketch.get('format') != 'contour-sketch/1'
            or not isinstance(sketch.get('path'), list)):
        raise ValueError('Expected a Free Draw sketch.')
    identity = params.get('id', uuid.uuid4().hex)
    path = _sketch_file(identity)
    entry = dict(id=identity, name=name, sketch=sketch)
    if 'style' in params:
        if params['style'] not in ('forest', 'desert'):
            raise ValueError('Invalid sketch style.')
        entry['style'] = params['style']
    if params.get('painting'):
        from imported_track import is_imported
        ref = params['painting']
        if (not is_imported(ref['stage']) or not re.fullmatch('[0-9a-f]{64}', ref['revision'])
                or ('id' in ref and not re.fullmatch('[0-9a-f]{32}', ref['id']))):
            raise ValueError('Invalid source painting.')
        entry['painting'] = {k: ref[k] for k in ('stage', 'revision', 'id') if k in ref}
    if 'edit_source' in params:
        from imported_track import is_imported
        if not is_imported(params['edit_source']):
            raise ValueError('Invalid sketch source.')
        entry['edit_source'] = params['edit_source']
        if params.get('separate') is True:
            entry['separate'] = True
    data = packed(entry)
    with locked('__sketches__'):
        if 'id' in params:
            if not path.exists() or read_drawing(identity)['revision'] != params.get('expected_revision'):
                raise ValueError('This sketch changed. Use Save As to keep both versions.')
            write_atomic(path.with_suffix('.previous.json'), path.read_bytes())
        elif path.exists():
            raise ValueError('Sketch already exists. Try saving again.')
        write_atomic(path, data)
    return dict(name=name, id=identity, revision=hashlib.sha256(data).hexdigest())


def evaluate(sketch):
    if not isinstance(sketch, str):
        raise ValueError('Open a Free Draw JSON sketch.')
    raw = sketch.encode('utf-8')
    if not 0 < len(raw) <= MAX_SKETCH_BYTES:
        raise ValueError('Open a Free Draw sketch below 2 MB.')
    try:
        recipe = json.loads(sketch)
    except ValueError as exc:
        raise ValueError('Open a valid Free Draw JSON sketch.') from exc
    script = """
const g = require('./geometry.js');
try {
  const doc = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
  const road = g.build(doc);
  if (road.warning || road.length < 80)
    throw Error(road.warning || 'Draw at least 80 m of road.');
  const offsets = Array.from({length:129},(_,i)=>(i-64)/4);
  process.stdout.write(JSON.stringify({
    center:road.line.map(p=>[p.x,p.y,p.z]),
    widths:road.line.map(p=>p.width),
    offsets,
    heights:road.line.map(p=>offsets.map(d=>g.height(p,d))),
    camber:road.line.map(p=>p.camber)
  }));
} catch (error) {
  process.stdout.write(JSON.stringify({error:error.message}));
}
"""
    result = subprocess.run(
        ['node', '-e', script], cwd=geometry_folder(), input=raw,
        capture_output=True, check=True, timeout=120,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    sample = json.loads(result.stdout)
    if 'error' in sample:
        raise ValueError(sample['error'])
    return recipe, raw, sample


def extend_corridor(sample):
    """Add start space and a braking runout beyond the authored road.

    The 40 m approach and 25 m short-stage runoff use 3D distance. Longer
    stages have room for a 120 m runout. Endpoint tangents keep the original
    centreline and cross-sections intact.
    """
    centre = np.asarray(sample['center'], dtype=float)
    heights = np.asarray(sample['heights'], dtype=float)
    widths = np.asarray(sample['widths'], dtype=float)
    first = centre[1] - centre[0]
    first /= np.linalg.norm(first)
    last = centre[-1] - centre[-2]
    horizontal = np.linalg.norm(last[:2])
    last_xy = last[:2] / horizontal
    grade = last[2] / horizontal
    authored_length = float(np.linalg.norm(np.diff(centre, axis=0), axis=1).sum())
    runoff = 120 if authored_length + 65 >= 3041 else 25
    before = centre[0] - np.linspace(40, 0, 41)[:-1, None] * first
    u = np.linspace(0, 1, runoff+1)
    unit = np.column_stack([u[:, None]*last_xy, grade*(u-u**2/2)])
    extension = unit * (runoff / np.linalg.norm(np.diff(unit, axis=0), axis=1).sum())
    after = centre[-1] + extension[1:]
    return dict(
        center=np.vstack([before, centre, after]).tolist(),
        heights=np.vstack([heights[0]+(before[:, 2]-centre[0, 2])[:, None],
                           heights, heights[-1]+extension[1:, 2, None]]).tolist(),
        widths=np.r_[np.repeat(widths[0], len(before)), widths,
                     np.repeat(widths[-1], len(after))].tolist(),
        offsets=sample['offsets']), len(before), len(before)+len(centre)-1, runoff


def prepare(sketch, name, key):
    from lidar_scene import build_scene
    recipe, raw, original = evaluate(sketch)
    sample, first, last, runoff = extend_corridor(original)
    provenance = dict(kind='contour-sketch/1', source_type='Free Draw authored road',
                      sha256=hashlib.sha256(raw).hexdigest(), authored_start_index=first,
                      authored_end_index=last, extension=dict(approach_3d_m=40, runout_3d_m=runoff))
    sample.update(id=key, name=name, surface='gravel', source=provenance, sketch=recipe)
    from horizon import fit_sketch_hills
    road, _ = build_scene(sample, decorate=False)
    fit_sketch_hills(road)
    # The standard native short-course writer uses 25 m. Long-course
    # perimeter generation uses the explicit authored runoff instead.
    if runoff != 25:
        road['authored_runout_m'] = runoff
    centres = np.asarray(road['centre'])
    original_centres = np.asarray(original['center'])
    authored = centres[first:last+1]
    if not np.allclose(authored[:, 2]-authored[0, 2],
                       original_centres[:, 2]-original_centres[0, 2], atol=1e-8, rtol=0):
        raise ValueError('The prepared road changed the sketch elevations.')
    return dict(sample=sample, road=road, source_metadata=provenance, test_window=None)


def usable_ground(track, points):
    # Match Track.anchor's eight nearest samples and both incident segments.
    from ground_sampling import sample_heights
    _, nearest = track.index.query(points, k=8)
    i = np.clip(np.column_stack((nearest, nearest-1)), 0, len(track.points)-2)
    starts = track.points[i, :2]
    delta = track.points[i+1, :2] - starts
    q = points[:, None, :] - starts
    fraction = np.clip((q*delta).sum(axis=2) / (delta*delta).sum(axis=2), 0, 1)
    width = track.width[i] + fraction * (track.width[i+1] - track.width[i])
    distance = np.linalg.norm(q - fraction[:, :, None]*delta, axis=2)
    return (distance >= width/2).all(axis=1) & np.isfinite(sample_heights(track.ground, points))


def matching_painting(request, key):
    import drafts
    import project_store
    if request.get('stage') != key:
        raise ValueError('Reopen the original painting before copying it.')
    saved = drafts.get(key, request['id']) if request.get('id') else project_store.get(key)
    if saved['revision'] != request['revision']:
        raise ValueError('Source painting changed. Reopen the painting or turn off scenery transfer.')
    return saved['project']


def transfer_scenery(previous, original, key, name, *, same_lane=False):
    """Reproject paint from the old road frame into the revised drawing."""
    import project
    from drafts import seed_copy
    new = project.track(key)
    def basis(road):
        x, y = road['survey_forward']
        return np.array([[x, y], [-y, x]])
    target = basis(new.road)
    transform = basis(original.road) @ target.T
    shift = (np.array(original.road['survey_origin'][:2]) - new.road['survey_origin'][:2]) @ target.T
    angle = float(np.arctan2(transform[0, 1], transform[0, 0]))
    doc = project.blank(key)
    for field in ('far_away', 'road_texture_width_m', 'stage_dressing', 'pavement', 'loading_photo'):
        if field in previous:
            doc[field] = previous[field]
    if same_lane and 'pace_note_edits' in previous:
        doc['pace_note_edits'] = previous['pace_note_edits']
    for start in range(0, len(previous['added']), 8192):
        items = previous['added'][start:start+8192]
        points = np.array([[item['x'], item['y']] for item in items]) @ transform + shift
        for i in np.flatnonzero(usable_ground(new, points)):
            x, y = points[i]
            item = items[i]
            doc['added'].append(dict(item, x=float(x), y=float(y), angle=item['angle']+angle))
    kept = len(doc['added'])
    return dict(draft=seed_copy(key, name, doc),
                transfer=dict(kept=kept, skipped=len(previous['added'])-kept))


def check_lane(before, after):
    if any(before.get(field) != after[field]
           for field in ('centre', 'station', 'driving_mesh', 'widths')):
        raise ValueError('This drawing would also change the driving lane. Use Edit sketch to review it separately.')


def review_verges(key, painting=None):
    """Compare actual meshes in memory. Never register or save a preview."""
    import project
    sketch = saved_sketch(key)
    before = project.track(key).road
    after = prepare(json.dumps(sketch, separators=(',', ':'), ensure_ascii=False), 'Review', key)['road']
    check_lane(before, after)

    def measurements(road):
        xy = np.asarray(road['centre'])[:, :2]
        from scipy.spatial import Delaunay
        jumps, rims = [], []
        for side, edge in [('left', 0), ('right', -1)]:
            mesh = road['terrain'][side+'-verge']
            vertices = np.asarray(mesh['vertices'])
            rim = vertices.reshape(len(xy), 6, 3)[:, edge, :2]
            jumps.append(abs(np.diff(np.linalg.norm(rim-xy, axis=1))))
            rims.append(vertices.reshape(len(xy), 6, 3)[:, edge])
        # The terrain stretches from one rim to the next. Measure nearby
        # opposing edges separately from changes along a single verge.
        points = np.vstack(rims)
        triangles = Delaunay(points[:, :2]).simplices
        a, b = triangles.ravel(), np.roll(triangles, 1, axis=1).ravel()
        delta = points[a]-points[b]
        distance = np.linalg.norm(delta[:, :2], axis=1)
        s = np.tile(road['station'], 2)
        nearby = (distance > .01) & (distance < 30.) & (abs(s[a]-s[b]) > 30.)
        grade = np.max(abs(delta[nearby, 2])/distance[nearby], initial=0.)
        jumps = np.asarray(jumps)
        side, i = np.unravel_index(jumps.argmax(), jumps.shape)
        return dict(max_step_m=round(float(jumps.max()), 2),
                    side=('left', 'right')[side], station_m=round(road['station'][i]),
                    gap_angle=round(float(np.degrees(np.arctan(grade))), 1))

    report = dict(changed=before['terrain'] != after['terrain'] or not before.get('sketch_hills'),
                  before=measurements(before), after=measurements(after))
    if painting and report['changed']:
        from types import SimpleNamespace
        from scipy.spatial import cKDTree
        items = matching_painting(painting, key)['added']
        points = np.asarray(after['centre'])
        candidate = SimpleNamespace(ground=project.Ground(after), points=points,
                                    index=cKDTree(points[:, :2]), width=np.asarray(after['widths']))
        kept = 0
        for start in range(0, len(items), 8192):
            xy = np.array([[item['x'], item['y']] for item in items[start:start+8192]])
            kept += int(usable_ground(candidate, xy).sum())
        report['transfer'] = dict(kept=kept, skipped=len(items)-kept)
    return report


def create(params):
    from imported_track import _store
    name = params.get('name', '').strip()
    if not 1 <= len(name) <= 70 or any(ord(c) < 32 for c in name):
        raise ValueError('Give the new stage a name of 1 to 70 characters.')
    key = 'lidar-' + uuid.uuid4().hex[:12]
    update = params.get('update')
    if update is not None:
        from stage_protection import update_option
        if (not isinstance(update, dict) or not update.get('stage')
                or update_option(params.get('edit_source')) != update or 'preserve_lane' in params):
            raise ValueError('The installed stage changed. Reopen Edit sketch before updating.')
    result = prepare(params.get('sketch'), name, key)
    if 'preserve_lane' in params:
        import project
        source = params['preserve_lane']
        if saved_sketch(source) != result['sample']['sketch']:
            raise ValueError('The drawing changed. Review the road again.')
        check_lane(project.track(source).road, result['road'])
    if 'painting' in params:
        import project
        request = params['painting']
        source = project.track(request['stage'])
        if source.info.get('source', {}).get('kind') != 'contour-sketch/1':
            raise ValueError('Only a Free Draw painting can follow a sketch.')
        painting = matching_painting(request, params.get('preserve_lane', source.key))
        if update and source.key != params['edit_source']:
            raise ValueError('Choose the painting from this sketch.')

    if not update and 'painting' not in params:
        return _store(key, name, 'full', result)

    def initialize(k):
        from painter import DATA, packed, write_atomic
        link = DATA/'track-links'/(k+'.json')
        if update:
            write_atomic(link, packed(dict(author=k, target=update['stage'])))
        try:
            if 'painting' in params:
                return transfer_scenery(painting, source, k, name, same_lane='preserve_lane' in params)
            return {}
        except Exception:
            if update:
                link.unlink(missing_ok=True)
            raise
    return _store(key, name, 'full', result, initialize=initialize)
