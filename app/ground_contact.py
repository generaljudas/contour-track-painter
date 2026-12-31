"""Ground approved native LiDAR scenery by fitting its existing mesh footprint."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from ground_sampling import sample_heights


VERSION = 2
ROAD_EDGE_M = 10.
BATCH_SIZE = 4096
ROOT_LIMIT = 12

DRY_STRAW = '/Game/Foliage/GroundCover/Greece/DryStrawGrass/SM_DryStrawGrass_01'
FIELD_GRASS = '/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_02'
HIGH_GRASS = '/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01'
TALL_MESHES = frozenset({DRY_STRAW, FIELD_GRASS, HIGH_GRASS})
SUPPORTED_MESHES = TALL_MESHES | {
    '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01',
    '/Game/Foliage/GroundCover/DryGrass05/SM_Drygrass05',
    '/Game/Foliage/GroundCover/Greece/PlantDebri/SM_PlantDebri_01',
    '/Game/Foliage/GroundCover/Greece/PlantDebri/SM_PlantDebri_02',
    '/Game/Props/Rocks/SM_PebblesMerge_00',
    '/Game/Props/Rocks/SM_PebblesMerge_01',
    '/Game/Props/Rocks/SM_PebblesMerge_02',
}


@dataclass(frozen=True)
class Footprint:
    roots: np.ndarray
    plane: np.ndarray | None
    height: float
    radius: float


def _pieces(path):
    """Weld split vertices and measure the lowest point of each loose piece."""
    from assets import mesh

    _, _, _, source, faces = mesh(path)
    vertices, inverse = np.unique(np.round(source / 100, 5), axis=0, return_inverse=True)
    a, b, c = inverse[faces].T
    graph = coo_matrix((np.ones(len(faces) * 3, dtype=bool),
                        (np.r_[a, b, c], np.r_[b, c, a])),
                       shape=(len(vertices), len(vertices))).tocsr()
    count, pieces = connected_components(graph, directed=False)
    bottom = np.full(count, np.inf)
    np.minimum.at(bottom, pieces, vertices[:, 2])
    return source, vertices, pieces, bottom[pieces]


LIMESTONE = frozenset('/Game/Props/GreeceProps/GreElaSmallStones/SM_GreElaSmallLimestone'+suffix
                      for suffix in 'ABCDEF')
LITTER = frozenset(f'/Game/Foliage/GroundCover/Greece/{family}/SM_{family}_{i:02d}'
                   for family, count in [('PlantDebri', 2), ('BranchDebri', 4)]
                   for i in range(1, count+1))
VERGE = LIMESTONE | LITTER


@lru_cache(maxsize=3+len(VERGE))
def stone_contacts(path):
    """Test one actual low vertex on every stone, even in the largest clusters."""
    _, vertices, pieces, bottom = _pieces(path)
    low = np.flatnonzero(vertices[:, 2] == bottom)
    _, first = np.unique(pieces[low], return_index=True)
    contacts = vertices[low[first]]
    if path in LITTER:
        # A long, flat twig can have only one lowest point. Check the full
        # footprint of the card too, allowing 1.25 local mm of relief.
        base = vertices.copy()
        base[:, 2] = -.00125
        contacts = np.vstack((contacts, base))
    return contacts


@lru_cache(maxsize=len(SUPPORTED_MESHES))
def footprint(path):
    """Select spread-out bottom vertices from the mesh's connected pieces."""
    source, vertices, _, bottom = _pieces(path)
    roots = vertices[vertices[:, 2] <= bottom + .006]
    height = float(np.ptp(vertices[:, 2]))
    if path in TALL_MESHES:
        # Upright seating requires every root and preserves the XY footprint.
        return Footprint(roots, None, height, float(np.linalg.norm(source[:, :2] / 100, axis=1).max()))
    xy = roots[:, :2]
    selected = [int(np.argmin(np.sum((xy - xy.mean(axis=0))**2, axis=1)))]
    nearest = np.full(len(xy), np.inf)
    while len(selected) < min(ROOT_LIMIT, len(xy)):
        np.minimum(nearest, np.sum((xy - xy[selected[-1]])**2, axis=1), out=nearest)
        pick = int(np.argmax(nearest))
        if nearest[pick] < .0001:
            break
        selected.append(pick)
    roots = roots[selected]
    design = np.column_stack((np.ones(len(roots)), roots[:, :2]))
    if np.linalg.matrix_rank(design) != 3:
        return None
    # A 3D radius bounds lateral reach even after rotation. Use the original
    # vertices for the bound so weld rounding never shrinks it.
    return Footprint(roots, np.linalg.pinv(design), height,
                     float(np.linalg.norm(source / 100, axis=1).max()))


def _root_gaps(ground, roots, position, axes, scale):
    points = position[:, None, :] + scale[:, None, None] * np.einsum('kj,nji->nki', roots, axes)
    heights = sample_heights(ground, points[:, :, :2].reshape(-1, 2)).reshape(points.shape[:2])
    return points[:, :, 2] - heights, heights


def _fit_batch(ground, plants, shape, *, upright):
    position = np.asarray([p['position'] for p in plants])
    axes = np.asarray([p['axes'] for p in plants])
    scale = np.asarray([p['scale'] for p in plants])
    clearance = np.asarray([p['road_clearance_m'] for p in plants])
    safe = (clearance > shape.radius * scale) & (axes[:, 2] == [0, 0, 1]).all(axis=1)
    safe &= (axes[:, :2, 2] == 0).all(axis=1)
    indices = np.flatnonzero(safe)
    gaps, heights = _root_gaps(ground, shape.roots, position[indices], axes[indices], scale[indices])
    supported = np.isfinite(gaps).all(axis=1)
    before_max = np.max(gaps, axis=1)
    large_before = int(np.count_nonzero(supported & (before_max > .05)))
    checked = int(np.count_nonzero(supported))
    if upright:
        candidates = np.flatnonzero(supported & (before_max > 0.))
        drop = before_max[candidates] + .004
        for index, amount in zip(indices[candidates], drop, strict=True):
            plants[index]['position'][2] -= float(amount)
        return checked, len(candidates), large_before, 0, drop

    candidates = np.flatnonzero(supported & (before_max >= .015))
    if not len(candidates):
        return checked, 0, large_before, large_before, np.empty(0)

    selected = indices[candidates]
    support = heights[candidates]
    slopes = ((support - support[:, :1]) @ shape.plane.T)[:, 1:] / scale[selected, None]
    gradient = np.einsum('ni,nij->nj', slopes, axes[selected, :2, :2])
    maximum_gradient = np.tan(np.deg2rad(42.))
    gradient /= np.maximum(1., np.linalg.norm(gradient, axis=1) / maximum_gradient)[:, None]
    heading = axes[selected, 0, :2]
    forward = np.column_stack((heading, np.sum(gradient * heading, axis=1)))
    normal = np.column_stack((-gradient, np.ones(len(selected))))
    forward /= np.linalg.norm(forward, axis=1)[:, None]
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    rotated = np.stack((forward, np.cross(normal, forward), normal), axis=1)

    after, _ = _root_gaps(ground, shape.roots, position[selected], rotated, scale[selected])
    mesh_height = shape.height * scale[selected]
    # A small, height-bounded lowering is enough once the footprint follows the slope.
    drop = np.clip(np.quantile(after, .75, axis=1) - .004, 0, np.minimum(.06, mesh_height * .25))
    after -= drop[:, None]
    after_max = np.maximum(0., np.max(after, axis=1))
    burial_limit = np.minimum(np.median(gaps[candidates], axis=1) - .025, -.02 - .25 * mesh_height)
    improved = (np.isfinite(after_max) & (before_max[candidates] - after_max >= .005)
                & (np.median(after, axis=1) >= burial_limit))
    chosen = np.flatnonzero(improved)
    for i in chosen:
        plant = plants[selected[i]]
        plant['axes'] = rotated[i].tolist()
        plant['position'][2] -= float(drop[i])
    large_after = (large_before - int(np.count_nonzero(before_max[candidates[chosen]] > .05))
                   + int(np.count_nonzero(after_max[chosen] > .05)))
    return checked, len(chosen), large_before, large_after, drop[chosen]


def apply_ground_contact(scene, track, progress=lambda _: None):
    """Fit temporary cooked poses and report coverage, skips and improvement."""
    mesh_paths = {key: asset['path'] for key, asset in scene['assets'].items()
                  if asset['path'] in SUPPORTED_MESHES}
    groups = defaultdict(list)
    if mesh_paths:
        for plant in scene['instances']:
            path = mesh_paths.get(plant['mesh'])
            if path is not None and 0 <= plant['road_clearance_m'] <= ROAD_EDGE_M:
                groups[path].append(plant)

    by_mesh = {}
    for path, plants in sorted(groups.items()):
        progress(f'Fitting {len(plants):,} roadside patches of {path.rsplit("/", 1)[-1]}.')
        shape = footprint(path)
        checked, adjusted, large_before, large_after = 0, 0, 0, 0
        max_lowering, lowered_over_6cm = 0., 0
        if shape is not None:
            # Bound the number of ground probes even for tall meshes with
            # more roots than the low-patch fit uses.
            batch_size = max(1, BATCH_SIZE * ROOT_LIMIT // max(ROOT_LIMIT, len(shape.roots)))
            for start in range(0, len(plants), batch_size):
                count, fitted, before, after, drop = _fit_batch(
                    track.ground, plants[start:start+batch_size], shape, upright=path in TALL_MESHES)
                checked += count
                adjusted += fitted
                large_before += before
                large_after += after
                max_lowering = max(max_lowering, float(drop.max(initial=0.)))
                lowered_over_6cm += int(np.count_nonzero(drop > .06))
        by_mesh[path] = dict(candidates=len(plants), checked=checked, adjusted=adjusted,
                             footprint_available=shape is not None,
                             max_lowering_m=max_lowering, lowered_over_6cm=lowered_over_6cm,
                             gaps_over_5cm_before_after=[large_before, large_after])
    return dict(version=VERSION, corridor_m=ROAD_EDGE_M, by_mesh=by_mesh,
                checked=sum(row['checked'] for row in by_mesh.values()),
                adjusted=sum(row['adjusted'] for row in by_mesh.values()))
