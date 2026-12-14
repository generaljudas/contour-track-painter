"""Regenerate the shared visual hillside from its original 1 m Welsh DTM crop."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates, distance_transform_edt
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
import showcases
from dune_surround import _exterior, _rim, _smoothstep


def derive(source, raster):
    road = source['road']
    points = np.array(road['centre'])
    station = np.array(road['station'])
    rim, edges = _rim(road)
    *_, xy, distance, original = _exterior(SimpleNamespace(points=points), rim, edges, True)
    with Image.open(raster) as im:
        ground = np.asarray(im, dtype=float)
        _, _, _, x0, y0, _ = im.tag_v2[33922]
        sx, sy, _ = im.tag_v2[33550]
        good = np.isfinite(ground) & (ground != float(im.tag_v2[42113]))
    # Smooth noise below the surrounding mesh spacing. Fade out where
    # coverage ends and near the end of the untrimmed Forward landscape.
    weights = gaussian_filter(good.astype(float), 4.)
    field = gaussian_filter(np.where(good, ground, 0.), 4.) / np.maximum(weights, 1e-8)
    coverage = distance_transform_edt(np.pad(good, 1))[1:-1, 1:-1]
    forward = np.asarray(road['survey_forward'])
    basis = np.stack((forward, [-forward[1], forward[0]]))
    world = xy/1.25 @ basis + np.asarray(source['sample']['source']['source_origin_xy'])
    pixels = [(y0-world[:, 1])/sy-.5, (world[:, 0]-x0)/sx-.5]
    z = (map_coordinates(field, pixels, order=1, mode='constant')-road['survey_origin'][2])*1.25
    border = map_coordinates(coverage, pixels, order=1, mode='constant')
    _, idx = cKDTree(points[:, :2]).query(xy)
    along = station[idx]
    if road.get('course_geometry_order') == 'reverse':
        along = station[-1]-along
    blend = (_smoothstep(distance/19.)*_smoothstep(border/45.)*(1-_smoothstep((distance-430.)/360.))
             *(1-_smoothstep((along-(station[-1]-2400.))/1350.)))
    h = original + blend*(z-original)
    indices = np.flatnonzero(blend > 0)
    print('Measured', int((blend > .99).sum()), 'blended', len(indices),
          'median change', np.median(np.abs(h-original)[blend > .99]))
    return dict(xy_sha256=hashlib.sha256(np.round(xy, 6).astype('<f8').tobytes()).hexdigest(),
                indices=indices.tolist(), z=h[indices].tolist())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raster', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    rows = [row for row in showcases.catalog() if row['id'].startswith('north-wales')]
    results = []
    for row in rows:
        source = showcases._read(row['survey'])
        if hashlib.sha256(args.raster.read_bytes()).hexdigest() != source['source']['raster_sha256']:
            raise ValueError('Expected the original North Wales survey crop.')
        results.append(derive(source, args.raster))
    a, b = results
    if a['xy_sha256'] != b['xy_sha256'] or a['indices'] != b['indices']:
        raise ValueError('The two directions require different sampling grids.')
    np.testing.assert_allclose(a['z'], b['z'], rtol=0, atol=1.e-7)
    data = json.dumps(a, separators=(',', ':'), allow_nan=False).encode()
    payload = gzip.compress(data, mtime=0)
    with args.output.open('xb') as f:
        f.write(payload)
    print(json.dumps(dict(file=args.output.name, bytes=len(data), sha256=hashlib.sha256(payload).hexdigest())))


if __name__ == '__main__':
    main()
