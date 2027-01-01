"""Align the Welsh hills and treelines using one world-space material projection."""
from functools import lru_cache

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

BACKGROUND = '/Game/Environments/WalesS3HafrenNorth/TerrainMaterial/M_HafrenNorthBGSatMapSimple'
WORLD_DIVIDE = 71.11878967285156
REACH = 2350.


class Projection:
    """The installed material rotates world coordinates by three quarters of a turn."""

    def __init__(self, fit, tones, span, offset):
        self.rotation = np.asarray(fit['rotation'])[:2, :2]
        self.origin = np.asarray(fit['origin_ue_m'])[:2] + offset
        self.tones = tones
        self.span = span
        self.offset = offset

    def uv(self, xy):
        world = xy @ self.rotation + self.origin
        return .5 + world[:, ::-1]*[1., -1.]/self.span

    def light(self, xy):
        pixels = self.uv(xy)[:, ::-1]*self.tones.shape-.5
        return map_coordinates(self.tones, pixels.T, order=1, mode='grid-wrap')

    def material(self, track, art):
        from forest_material import override
        from project import game
        target = '/Game/Stagegen/'+track.level+'/ContinuousGround/'+BACKGROUND.rsplit('/', 1)[1]
        # U_Add and V_Add are centimetres, applied before rotation.
        dx, dy = 100.*(self.span*.5+self.offset)
        values = {'UVDivideWP': (WORLD_DIVIDE, self.span/70.),
                  'U_Add': (248971.9375, dx), 'V_Add': (248938.84375, dy)}
        art.update(override(game(), BACKGROUND, target, values))
        return target


def _penalty(tone):
    """A dark woodland boundary is much less visible than a cut across a field."""
    return np.clip((tone-51.)/12., 0., 5.)**2


def fit_map(track, tones):
    """Fit the whole planted belt once. Prefer dark woodland over pale fields at the join."""
    from forest_fill import lattice
    fit = track.fit
    route = track.points[:, :2] @ np.asarray(fit['rotation'])[:2, :2]
    centre = .5*(route.min(axis=0)+route.max(axis=0)) + np.asarray(fit['origin_ue_m'])[:2]
    # Leave at least 32 m beyond the most distant trees even for the largest shift.
    span = float(np.ptp(route, axis=0).max()+2.*(REACH+500.))
    xy = lattice(track, 33., 735., np.random.default_rng(376))
    distance, road = track.index.query(xy)
    band = (distance > 210.) & (distance < 296.)
    join = xy[band]
    # Check the width of the overlap on either side. A narrow light
    # streak can be avoided by the cut below. A broad field cannot.
    across = (join-track.points[road[band], :2])/distance[band, None]
    probes = np.stack([join-42.*across, join, join+42.*across], axis=1).reshape(-1, 2)

    def cost(atlas):
        light = np.median(atlas.light(probes).reshape(-1, 3), axis=1)
        return np.sum(_penalty(light))

    shifts = np.mgrid[-6:7, -6:7].reshape(2, -1).T*78.
    choices = [Projection(fit, tones, span, delta-centre) for delta in shifts]
    return min(choices, key=cost)


@lru_cache(1)
def projection(track):
    from textured_preview import material_texture
    colour = material_texture(BACKGROUND)
    tones = gaussian_filter(colour[:, :, :3]@[.2126, .7152, .0722], 1.65)
    return fit_map(track, tones)


def partition(xy, faces, distance, light):
    """Find a short join under the canopy without cutting a field into a staircase."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import breadth_first_order, maximum_flow

    # Every triangle belongs to exactly one section. The triangles in
    # between the fixed sections can take either material at no mesh cost.
    depth = distance[faces].min(axis=1)
    near, far = depth < 175., depth >= 310.
    free = ~(near | far)
    if not free.any():
        return far
    nodes = np.zeros(len(faces), np.int32)
    nodes[far] = 1
    count = 2+free.sum()
    nodes[free] = np.arange(2, count)

    # Collapse the inner and outer regions to source and sink. Include
    # every shared edge that can be part of the boundary.
    belt = np.zeros(len(xy), bool)
    belt[faces[free]] = True
    use = belt[faces].sum(axis=1) >= 2
    edges = np.sort(faces[use][:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    owner = np.repeat(nodes[use], 3)
    key = edges[:, 0].astype(np.int64)*len(xy)+edges[:, 1]
    order = np.argsort(key)
    pairs = np.flatnonzero(np.diff(key[order]) == 0)
    left, right = order[pairs], order[pairs+1]
    a, b = owner[left], owner[right]
    u, v = edges[left].T

    # Crossing light clearings costs more than a detour through dark trees.
    # Weight by length so that dense surveys have no preference over the grid.
    length = np.linalg.norm(xy[u]-xy[v], axis=1)
    tone = .65*np.maximum(light[u], light[v])+.175*(light[u]+light[v])
    bias = ((.5*(distance[u]+distance[v])-225.)/90.)**2
    cost = 1.+bias+_penalty(tone)
    weight = np.ceil(length*cost).astype(np.int32)
    capacity = coo_matrix((weight, (a, b)), shape=(count, count)).tocsr()
    capacity = capacity+capacity.T
    residual = capacity-maximum_flow(capacity, 0, 1).flow
    residual.eliminate_zeros()
    outer = np.ones(count, bool)
    outer[breadth_first_order(residual, 0, directed=True, return_predecessors=False)] = False
    return outer[nodes]
