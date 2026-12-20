"""Create a local authored gravel road from a Free Draw sketch.

The browser and import share the same geometry evaluator. The resulting
project uses Contour's existing independent-route storage and build workflow.
"""
import hashlib
import json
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
    road, _ = build_scene(sample, decorate=False)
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


def create(params):
    from imported_track import _store
    name = params.get('name', '').strip()
    if not 1 <= len(name) <= 70 or any(ord(c) < 32 for c in name):
        raise ValueError('Give the new stage a name of 1 to 70 characters.')
    key = 'lidar-' + uuid.uuid4().hex[:12]
    result = prepare(params.get('sketch'), name, key)
    return _store(key, name, 'full', result)
