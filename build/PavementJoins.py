"""Measure pavement UV gradients and both edge strips in four stock mesh splits."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import struct
import tempfile

import numpy as np
from scipy.spatial import cKDTree


SAMPLES = (
    ('MonteCarloS1Bollene', 'BolleneTrack0214'),
    ('MonteCarloS2Sisteron', 'MonteCarloS2SisteronTrack0102'),
    ('AlsaceS2Munster', 'AlsaceS2MunsterTrack0201'),
    ('AlsaceS4Saverne', 'AlsaceS4SaverneTrack0115'),
)


def gradients(points, uv, faces):
    """Return per-triangle UV rates per metre and the smaller singular value of each UV pair."""
    xyz = np.diff(points[faces], axis=1)
    delta = np.diff(uv[faces], axis=1)
    if not np.isfinite(xyz).all() or not np.isfinite(delta).all():
        raise ValueError('Nonfinite road sample')
    valid = np.linalg.svd(xyz, compute_uv=False)[:, 1] > 1e-6
    if not valid.any():
        raise ValueError('No usable triangles')
    jacobian = np.linalg.pinv(xyz[valid]) @ delta[valid]
    pairs = jacobian.reshape(len(jacobian), 3, -1, 2).transpose(0, 2, 1, 3)
    return np.linalg.norm(jacobian, axis=1), np.linalg.svd(pairs, compute_uv=False)[:, :, 1]


def join(points, uv, normals, source, target):
    """Measure distances from the outer part to the inboard part, including UV splits."""
    a, b = np.unique(source), np.unique(target)
    distance, near = cKDTree(points[b]).query(points[a])
    seam = distance < .0001
    if not seam.any() or seam.all():
        raise ValueError('No distinct strip with a shared seam')
    return dict(matched=int(seam.sum()), p90_distance_m=round(float(np.percentile(distance, 90)), 4),
                median_join_u=round(float(np.median(uv[a[seam], 0])), 5),
                normal_mismatches=int(np.any(normals[a[seam]] != normals[b[near[seam]]], axis=1).sum()))


def audit(world, tile):
    from assets import mesh, native_mesh

    path = f'/Game/Environments/{world}/GeneratedSplits/SM_{tile}_Road_0'
    data = native_mesh(path)
    outer, inner, lane = (part['faces'] for part in data['sections'])
    points = data['vertices'] / 100
    # The preview reader retains only UV0 and UV1. Read every channel of the same validated LOD.
    _, raw, lod, _, _ = mesh(path)
    start = lod.pos_off + lod.n * 12
    channels, n = struct.unpack_from('<II', raw, start + 2)
    offset = start + 26 + 8*n
    size, count = struct.unpack_from('<II', raw, offset)
    if n != len(points) or count != channels*n or size not in (4, 8) or channels < 2:
        raise ValueError('Unexpected UV stream')
    uv = np.frombuffer(raw, '<f'+str(size//2), count*2, offset+8).reshape(n, -1).astype(float)
    np.testing.assert_array_equal(uv[:, :4], data['uv'].reshape(n, 4))
    rates, minor = gradients(points, uv, lane)
    return dict(tile=tile, channels=channels, lane_triangles=len(lane), sampled=len(rates),
                median_rates_per_m=np.median(rates, axis=0).round(4).tolist(),
                rank_deficient_by_channel=(minor < 1e-6).sum(axis=0).tolist(),
                lane_uv1_u_range=np.ptp(uv[np.unique(lane), 2]).round(4).item(),
                inner=join(points, uv, data['normals'], inner, lane),
                outer=join(points, uv, data['normals'], outer, inner))


def width_sample(points, u, outer, inner, lane):
    """Approximate span of a split's visible lane and its change over roughly 10 m."""
    side_a, side_b = (lane[abs(u[lane] - k) < .002] for k in (0, 1))
    if min(len(side_a), len(side_b)) < 100:
        raise ValueError('insufficient edge records')
    span, _ = cKDTree(points[side_b]).query(points[side_a])
    good = (span > 2.25) & (span < 10.)
    if good.mean() < .95:
        raise ValueError('implausible edge separation')
    edge = points[side_a[good]]
    width = span[good]
    distance, indices = cKDTree(edge).query(edge, k=min(80, len(edge)))
    row, col = np.nonzero(abs(distance - 10.) < .55)
    if len(row) < 30:
        raise ValueError('insufficient intervals')

    def strip(a, b):
        gap, _ = cKDTree(points[b]).query(points[a])
        if (gap < .0001).sum() < 50:
            raise ValueError('disconnected strip')
        return round(float(np.percentile(gap, 90)), 4)

    change = abs(width[row] - width[indices[row, col]])
    return dict(records=len(width), width_m=np.percentile(width, [5, 50, 95]).round(4).tolist(),
                change_m=np.percentile(change, [5, 50, 95]).round(4).tolist(),
                inner_p90_m=strip(inner, lane), outer_p90_m=strip(outer, inner))


def widths(game, world):
    from assets import native_mesh

    prefix = f'acr/Content/Environments/{world}/GeneratedSplits/'
    candidates = sorted(p for p in game.index if p.startswith(prefix) and p.endswith('_Road_0.uasset'))
    samples = []
    skipped = Counter()
    for path in candidates:
        try:
            data = native_mesh('/Game/' + path.removeprefix('acr/Content/').removesuffix('.uasset'))
        except ValueError:
            skipped['unsupported mesh layout'] += 1
            continue
        if len(data['sections']) != 3:
            skipped['other section count'] += 1
            continue
        parts = [np.unique(section['faces']) for section in data['sections']]
        try:
            samples.append(width_sample(data['vertices']/100, data['uv'][:, 0, 0], *parts))
        except ValueError as error:
            skipped[str(error)] += 1
    if not samples:
        raise ValueError(f'No measurable splits for {world}')
    medians = {k: np.median([s[k] for s in samples], axis=0).round(4).tolist()
               for k in ('width_m', 'change_m', 'inner_p90_m', 'outer_p90_m')}
    return dict(candidates=len(candidates), included=len(samples), skipped=skipped,
                records=sum(s['records'] for s in samples), split_medians=medians)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game', type=Path, help='ACR Steam installation folder')
    parser.add_argument('--widths', action='store_true', help='Survey all supported three-section road splits')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='contour-joins-') as scratch:
        for name in list(os.environ):
            if name.startswith(('ACR_', 'CONTOUR_')):
                del os.environ[name]
        os.environ.update(LOCALAPPDATA=scratch, CONTOUR_DATA=scratch,
                          CONTOUR_GAME_ROOT=str(args.game.resolve(strict=True)))
        import project
        from host import prepare_decoder
        prepare_decoder()
        game = project.game()
        if game.build != '26756580' or game.paks.resolve() != (args.game/'acr/Content/Paks').resolve():
            raise ValueError('Expected the supported stock installation')
        report = {world: widths(game, world) if args.widths else audit(world, tile) for world, tile in SAMPLES}
        print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
