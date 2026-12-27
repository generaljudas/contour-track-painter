"""Occasional exposed rock on the uphill side of a paved forest survey."""
import numpy as np

from forest_fill import MARK, lattice, rows
from ground_sampling import sample_heights
from habitat import noise, smooth

ROCKS = tuple('/Game/Props/Nature/ForestBoulder'+key+'/SM_ForestBoulder'+key
              for key in ('Wgprbjf', 'Wgprbiq', 'Wgosajs'))
# Radii enclosing all XY corners in metres, including an allowance for
# the off-centre pivot. Leave at least a metre clear of the full lane.
RADII = (.56, .60, .81)
PREFIX = MARK+'outcrop-'


def outcrops(track, profile, reserved):
    """Use clusters on exposed faces, avoiding timing areas and nearby bends."""
    from project import catalog

    available = catalog()
    if not all(available.get(k, {}).get('available') for k in ROCKS):
        return []
    rng = np.random.default_rng(630715)
    xy = lattice(track, 1.06, 11., rng)
    clumps = noise(xy, 6.3, 361) + .41*noise(xy, 2.8, 787)
    xy = xy[clumps > .06]
    if not len(xy):
        return []
    grade = np.empty(len(xy))
    z = sample_heights(track.ground, xy, grades=grade)
    weight = smooth((grade-.95)/.88) * smooth((clumps[clumps > .06]+.12)/.62)
    use = np.isfinite(z) & (rng.random(len(xy)) < .70*weight)
    xy, z = xy[use], z[use]
    if not len(xy):
        return []
    s, _, _, clear = profile._project(xy, sorted_candidates=True)
    rise = z - np.interp(s, track.station, track.points[:, 2])
    species = rng.integers(len(ROCKS), size=len(xy))
    scale = rng.uniform(.60, 1.53, len(xy))
    radius = np.asarray(RADII)[species]*scale
    keep = ((s > 65.) & (s < track.station[-1]-165.) & (rise > 1.1) &
            (clear >= radius+1.05) & (clear < 8.))
    if reserved is not None:
        keep &= reserved.query(xy)[0] > radius+1.6
    return rows(xy[keep], species[keep], scale[keep], rng, PREFIX, ROCKS)


def seat_rocks(plants, assets, track):
    """Sink only generated rocks into the uphill bank to hide the flat bases."""
    rocks = [p for p in plants if p['id'].startswith(PREFIX) and assets[p['mesh']]['path'] in ROCKS]
    if not rocks:
        return
    grade = np.empty(len(rocks))
    z = sample_heights(track.ground, np.array([p['position'][:2] for p in rocks]), grades=grade)
    if not np.isfinite(z).all() or not np.isfinite(grade).all():
        raise ValueError('A forest rock is outside the surveyed bank.')
    for p, rise in zip(rocks, grade, strict=True):
        # Place the centre inside the face. Sink farther on the steeper
        # cuts so the downslope half does not sit proud of the hillside.
        i = ROCKS.index(assets[p['mesh']]['path'])
        height = (.57, .51, .83)[i]
        p['position'][2] -= (.53*height+.42*RADII[i]*min(2.6, rise))*p['scale']


def bank_uv(world, faces, seam, normals):
    """Unfold steep banks into the soil UVs without moving the survey.

    For each edge rotate its tangent plane level, then fit the resulting
    XY displacements together. Weld shared vertices and pin both the lane
    margin and the survey rim, which meet other materials. A flat surface
    keeps its original mapping.
    """
    from continuous_ground import terrain_uv
    from scipy.sparse import csr_matrix
    from scipy.spatial import cKDTree

    _, first, group = np.unique(np.round(world, 3), axis=0,
                                return_index=True, return_inverse=True)
    xyz = world[first]
    group = group.ravel()
    tri = group[faces]
    pairs = np.sort(np.concatenate([tri[:, [a, b]] for a, b in ((0, 1), (1, 2), (2, 0))]), axis=1)
    pairs, count = np.unique(pairs, axis=0, return_counts=True)
    fixed = cKDTree(seam).query(xyz)[0] < .001
    fixed[pairs[count == 1]] = True
    i, j = pairs.T
    n = normals[first][i] + normals[first][j]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1.e-9)
    n[n[:, 2] < 0] *= -1
    d = xyz[j] - xyz[i]
    extra = -n[:, :2]*d[:, 2:] / (1.+n[:, 2:])
    distance = np.linalg.norm(d[:, :2], axis=1)
    weight = 1./np.maximum(distance, 40.)**2
    side = csr_matrix((weight, (i, j)), shape=(len(xyz), len(xyz)))
    matrix = side + side.T
    target = np.zeros((len(xyz), 2))
    np.add.at(target, i, -weight[:, None]*extra)
    np.add.at(target, j, weight[:, None]*extra)
    inverse = 1./np.maximum(matrix.sum(axis=1).A*1.008, 1.e-12)
    inverse[fixed] = 0.
    offset = np.zeros_like(target)
    for _ in range(42):
        offset = (matrix @ offset + target)*inverse

    # Back off at pinched switchbacks. Never flip or collapse a triangle.
    def area(xy):
        a, b = np.diff(xy[tri], axis=1).transpose(1, 0, 2)
        return a[:, 0]*b[:, 1] - a[:, 1]*b[:, 0]

    original = area(xyz[:, :2])
    for _ in range(48):
        changed = area(xyz[:, :2]+offset)
        bad = (changed*original < .52*original**2) | (abs(changed) > 3.8*abs(original)+1.e-6)
        if not bad.any():
            corrected = world.copy()
            corrected[:, :2] += offset[group]
            return terrain_uv(corrected)
        offset[np.unique(tri[bad])] *= .82
    return terrain_uv(world)
