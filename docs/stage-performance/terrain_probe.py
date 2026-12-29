"""Compare ordered height and slope results on the four packaged starter surveys."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np


def run(app):
    sys.path.insert(0, str(app))
    import project
    from ground_sampling import sample_heights
    from imported_track import read_starter

    random = np.random.default_rng(774)
    for name in ('hafren-long', 'hafren-ridge', 'north-wales-ridge', 'north-wales-run'):
        ground = project.Ground(read_starter(name)[3])
        triangles = ground.surfaces[:, :, :2]
        faces = triangles[random.integers(len(triangles), size=8192)]
        xy = np.concatenate((faces[:, 0], faces.mean(1), (faces[:, 1] + faces[:, 2]) / 2,
                             faces[:, 0] + random.uniform(-5., 5., (len(faces), 2))))
        grades, gradients = np.empty(len(xy)), np.empty_like(xy)
        start = time.perf_counter()
        heights = sample_heights(ground, xy, grades=grades, gradients=gradients)
        elapsed = time.perf_counter() - start
        digest = hashlib.sha256(heights.tobytes() + grades.tobytes() + gradients.tobytes()).hexdigest()
        print(json.dumps({'survey': name, 'samples': len(xy), 'hits': int(np.isfinite(heights).sum()),
                              'seconds': round(elapsed, 5), 'sha256': digest}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=Path(__file__).resolve().parents[2] / 'app')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='contour-terrain-') as scratch:
        for name in list(os.environ):
            if name.startswith(('CONTOUR_', 'ACR_')):
                del os.environ[name]
        os.environ.update(LOCALAPPDATA=scratch, CONTOUR_DATA=scratch,
                          CONTOUR_GAME_ROOT=str(Path(scratch) / 'no-game'))
        run(args.app.resolve())


if __name__ == '__main__':
    main()
