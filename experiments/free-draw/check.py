"""Exercise a sketch in Contour's real corridor and 360 degree terrain builders."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent


def sketch(path):
    data = ''
    if path:
        if path.stat().st_size > 1_000_000:
            raise ValueError('Use a sketch under 1 MB.')
        data = path.read_text(encoding='utf-8')
        json.loads(data)
    # Evaluate only the checked-in geometry code. Recipes are data on stdin.
    result = subprocess.run(['node', '-e', """
        const g = require('./geometry.js');
        const text = require('node:fs').readFileSync(0,'utf8');
        const {line, warning, length} = g.build(text ? JSON.parse(text) : g.example());
        if (length<80 || warning) throw Error(warning || 'Draw at least 80 m.');
        const offsets = Array.from({length:129}, (_,i) => (i-64)/4);
        process.stdout.write(JSON.stringify({
            center:line.map(p => [p.x,p.y,p.z]), widths:line.map(p => p.width),
            offsets, heights:line.map(p => offsets.map(d => g.height(p,d))),
            camber:line.map(p => p.camber)
        }));
    """], cwd=HERE, input=data, text=True, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout)


def check(data):
    import project  # Configures the vendored engine before importing lidar_scene.
    from lidar_scene import build_scene
    from dune_surround import prepare_terrain

    camber = np.array(data.pop('camber'))
    road, _ = build_scene(dict(data, surface='gravel', source={'kind': 'contour-sketch/1'}),
                          decorate=False)
    points = np.asarray(road['centre'])
    rows = np.array(road['driving_mesh']['vertices']).reshape(-1, 7, 3)
    z = np.asarray(data['center'])[:, 2]
    np.testing.assert_allclose(points[:, 2], z-z[0], atol=1e-8, rtol=0)
    # scene.mesh rounds each vertex coordinate to six decimals.
    width = np.linalg.norm(rows[:, -1, :2]-rows[:, 0, :2], axis=1)
    np.testing.assert_allclose(width, data['widths'], atol=2e-6, rtol=0)
    np.testing.assert_allclose(rows[:, 4, 2]-rows[:, 2, 2], camber*1.7/100, atol=2e-6, rtol=0)
    track = SimpleNamespace(road=road, points=points)
    _, _, normals, report = prepare_terrain(track)(0)
    if (report['coverage_degrees'] != 360 or report['open_survey_edges']
            or report['collision'] or not np.isfinite(normals).all()):
        raise ValueError('Invalid surround')
    return dict(samples=len(points), distance_3d_m=round(road['station'][-1], 2),
                height_change_m=round(float(points[-1, 2]), 2),
                road_faces=len(road['driving_mesh']['triangles']), dunes=report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path, nargs='?', help='Saved sketch, defaults to the demo')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='contour-draw-') as scratch:
        root = Path(scratch)
        for name in list(os.environ):
            if name.startswith(('ACR_', 'CONTOUR_')):
                del os.environ[name]
        os.environ.update(LOCALAPPDATA=str(root/'profile'), CONTOUR_DATA=str(root/'work'),
                          CONTOUR_GAME_ROOT=str(root/'no-game'))
        sys.path.insert(0, str(HERE.parents[1]/'app'))
        print(json.dumps(check(sketch(args.file)), indent=2))
