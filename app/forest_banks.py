"""Forest Gravel cuts and drop-offs. Distances start at the nearest lane edge."""
import numpy as np

from forest_fill import COVER, TREES
from ground_sampling import sample_heights
from habitat import noise, smooth

STONE = '/Game/Props/Nature/SmallRockUlxjdbiiw/SM_SmallRockUlxjdbiiw'

WILLOW, GRASS, RIBWORT, STEMS, PEBBLES = (
    (TREES + COVER).index(name) for name in
    ('Willow_04a', 'WildGrass01', 'Ribwort_01', 'Drygrass09', 'Stones_and_Pebbles_Pack_001')
)


def profile(track):
    """Signed strength per survey row, left and right. Ignore the cambered road.

    Look across metres of supporting ground, not the normal of one triangle.
    A shallow ledge can sit in front of a steep face. Detect the latter
    separately, without moving the gravel boundary on the ledge.
    """
    centre = np.asarray(track.points)[:, :2]
    right = np.asarray(track.road['road_right'])[:, :2]
    right = right / np.maximum(1.e-9, np.linalg.norm(right, axis=1)[:, None])
    offsets = np.asarray(track.width)[:, None]/2 + np.array([1.2, 3.8, 6.6, 9.3, 12.])
    xy = (centre[:, None, None, :] + right[:, None, None, :] *
          np.array([-1., 1.])[None, :, None, None]*offsets[:, None, :, None])
    z = sample_heights(track.ground, xy.reshape(-1, 2)).reshape(xy.shape[:-1])
    slopes = np.nan_to_num((z[:, :, 2:]-z[:, :, :-2])/np.array([5.4, 5.5, 5.4]))
    # Short fluctuations in the along-road direction should not draw stripes.
    s = np.asarray(track.station)
    result = []
    for i in range(3):
        grade = slopes[:, :, i].clip(-1.25, 1.25)
        for j in range(2):
            y = grade[:, j]
            grade[:, j] = .5*y + .25*(np.interp(s-3., s, y) + np.interp(s+3., s, y))
        # A distant 1-in-3 hillside beyond a flat shoulder is ordinary
        # woodland. Reserve upper-bank changes for sustained grades over 40%.
        start = .26 if i == 0 else .40
        result.append(np.sign(grade)*smooth((abs(grade)-start)/.25))
    return np.stack(result, axis=2)


def roadside(track):
    """The final gravel UVs measure plan distance, without the elevation gain."""
    edge = profile(track)[:, :, 0]
    if not edge.any():
        return None
    step = np.linalg.norm(np.diff(track.points[:, :2], axis=0), axis=1)
    return np.r_[0., step.cumsum()], edge


def transition(phase, distance, scale, station, side, banks):
    """Expose grit below a cut and bring soil forward on the falling verge."""
    marks, edge = banks
    weight = np.where(side > 0, np.interp(station, marks, edge[:, 1]),
                      np.interp(station, marks, edge[:, 0]))
    # Retain the existing width variation. The caller still pins the far
    # edge to soil, even on an unusually narrow strip of measured ground.
    drift = .46*(scale-2.30)
    cut = (distance-.66)/(3.77+drift)
    drop = distance/(1.63+drift)
    bank = np.clip(np.where(weight > 0., cut, drop), 0., 1.)
    return phase + abs(weight)*(bank-phase)


class Banks:
    """Adapt existing proposals without changing the level woodland's random stream."""

    def __init__(self, track):
        self.station = np.asarray(track.station)
        self.strength = profile(track)
        self.active = bool(self.strength.any())
        self.rng = np.random.default_rng(476563)

    def at(self, st, side, clear):
        i = np.searchsorted(self.station, st).clip(1, len(self.station)-1)
        t = (st-self.station[i-1])/(self.station[i]-self.station[i-1])
        row = self.strength[i-1, (side > 0).astype(int)]
        end = self.strength[i, (side > 0).astype(int)]
        a, b, c = (row+t[:, None]*(end-row)).T
        # Continue a woodland opening up to the crest, but spare level
        # approaches to an isolated upper slope.
        b *= smooth((clear-1.)/4.)
        c *= smooth((clear-4.)/4.)
        value = np.where(abs(b) > abs(a), b, a)
        value = np.where(abs(c) > abs(value), c, value)
        return value*smooth((18.-clear)/6.)

    def refine(self, rows, xy, st, side, clear, species, layer, assets):
        intensity = self.at(st, side, clear)
        ix = np.flatnonzero(intensity)
        if not len(ix):
            return rows
        q, d, kind = xy[ix], clear[ix], species[ix]
        up = intensity[ix] > 0
        w = abs(intensity[ix])
        patch = noise(q, 7., 272) + .46*noise(q, 2.8, 594)
        # Small shifting openings, so the ridge can alternate between
        # overhanging trees, young stands and exposed high grass.
        if layer in ('canopy', 'scrub'):
            opening = smooth(.54 + noise(q, 23., 234) + .32*patch)
            foot = smooth((d-np.where(up, 4.4, 3.7)+.54*patch)/2.9)
            if layer == 'canopy':
                keep = (.22+.60*opening)*np.where(up, .82, 1.)*foot
            else:
                keep = np.where(kind == WILLOW, .35+.62*opening, .10+.45*opening)*foot
        elif layer == 'litter':
            keep = np.where(kind == PEBBLES, np.where(up, 1., .54), smooth((d-2.8)/3.5))
        else:
            edge = d + .48*patch
            foot = smooth((edge-np.where(up, .86, .16))/2.)
            high = smooth((d+1.1*patch-3.25)/2.18)*smooth((d-3.68)/.74)
            keep = np.where(up, .072+.47*foot, .23+.44*foot) - .08*high
            keep = np.where(kind == STEMS, .34*high, keep)
            # Ribwort sits at the toe. The tall grass above it comes in
            # broader mats, set back from the driving edge on both sides.
            wild = kind == GRASS
            ribwort = wild & (self.rng.random(len(ix)) < w*.46*(1.-high))
            scale = (1. - .14*w*(1.-high) +
                     w*high*np.clip(1.74+.48*patch, 1., 1.95))
            for j in np.flatnonzero(wild):
                p = rows[ix[j]]
                if ribwort[j]:
                    p['asset'] = assets[RIBWORT]
                else:
                    p['scale'] *= float(scale[j])
        drop = np.zeros(len(rows), dtype=bool)
        drop[ix] = self.rng.random(len(ix)) < w*(1.-keep)
        return [p for p, discard in zip(rows, drop) if not discard]

    def fit_crests(self, track, road, tufts, reserved):
        """Choose ground for broad grass at a convex break before saving any rows."""
        from scipy.spatial import cKDTree

        if not tufts:
            return
        xy = np.asarray([(p['x'], p['y']) for p in tufts])
        # Sample opposing points across the tuft. A sloping plane gives
        # zero even on a steep cut. A sharp crest leaves the roots suspended.
        angle = np.arange(8)*np.pi/4.
        ring = 1.2*np.column_stack((np.cos(angle), np.sin(angle)))

        def relief(q):
            grade = np.empty(len(q))
            z = sample_heights(track.ground, q, grades=grade)
            around = sample_heights(track.ground, (q[:, None]+ring).reshape(-1, 2)).reshape(-1, 8)
            return z[:, None]-.5*(around[:, :4]+around[:, 4:]), grade

        bend, _ = relief(xy)
        ids = np.flatnonzero(np.max(bend, axis=1) > .20)
        if not len(ids):
            return
        # Try one footprint away. Recheck against every nearby turn and
        # stay on the same face, outside the five-metre gate protection.
        src, hand, _, clear = road._project(xy[ids], sorted_candidates=True)
        q = (xy[ids, None]+ring).reshape(-1, 2)
        st, side, _, d = road._project(q, sorted_candidates=True)
        safe = (d > 5.) & (d < 15.) & (abs(st-np.repeat(src, 8)) < 4.)
        safe &= np.repeat(self.at(src, hand, clear) > 0., 8)
        safe &= (side == np.repeat(hand, 8)) & (self.at(st, side, d) > 0.)
        safe &= cKDTree(xy).query(q)[0] > .5
        if reserved is not None:
            safe &= reserved.query(q)[0] >= 1.6
        support, grade = relief(q)
        score = np.max(abs(support), axis=1)
        valid = safe & np.isfinite(score) & (grade < 3.75)
        scores = np.where(valid, score, np.inf).reshape(-1, 8)
        best = np.argmin(scores, axis=1)
        use = np.flatnonzero(scores.min(axis=1) < .5*bend[ids].max(axis=1))
        # Two adjacent clumps may favour the same patch of ground.
        if len(use):
            chosen = q[8*use+best[use]]
            neighbours = cKDTree(chosen).query_ball_point(chosen, .5)
            for j, (x, y) in enumerate(chosen):
                if min(neighbours[j]) == j:
                    tufts[ids[use[j]]].update(x=float(x), y=float(y))

    def supplement(self, track, road, assets, reserved, finish, progress):
        """Patchy fragments at the uphill toe. Tufts above the old grade limit."""
        from forest_fill import MARK, lattice, rows
        from project import catalog

        result = []
        checked = False
        # The lattice searches survey points, while projection measures from
        # the lane edge between them. Allow half a sample interval along the
        # road and retain the existing search radii wherever they suffice.
        half_width = road.width.max()/2
        half_gap_sq = road.segment_length_sq.max()/4
        toe = 4.1
        for stones, step, radius, outer in ((True, .53, 7.5, toe), (False, .85, 17., 15.)):
            reach = max(radius, np.sqrt((half_width+outer)**2 + half_gap_sq))
            name = 'scree' if stones else 'slope'
            xy = lattice(track, step, reach, self.rng)
            for part, start in enumerate(range(0, len(xy), 32000)):
                progress('Fitting loose stones at the foot of the cuts.' if stones else
                         'Blending grass clumps into the steeper banks.')
                q = xy[start:start+32000]
                st, side, _, d = road._project(q, sorted_candidates=True)
                relief = self.at(st, side, d)
                clear = (st >= 45.) & (st <= self.station[-1]-32.)
                clear &= (abs(st-finish) >= 14.) & (abs(st-finish+100) >= 6.)
                if stones:
                    mask = (relief > 0) & (d > .65) & (d < toe) & clear
                else:
                    mask = (abs(relief) > 0) & (d > toe) & (d < outer) & (clear | (d > 5.))
                if reserved is not None:
                    mask &= reserved.query(q)[0] >= (.65 if stones else 1.6)
                q, d, w = q[mask], d[mask], abs(relief[mask])
                grade = np.empty(len(q))
                z = sample_heights(track.ground, q, grades=grade)
                if stones:
                    pocket = smooth(.43 + noise(q, 5.7, 543) + .43*noise(q, 1.5, 88))
                    reach_side = noise(q, 24., 621)
                    extent = 2.98 + 1.26*reach_side
                    chance = pocket*smooth((extent-d)/1.37)*smooth((1.-grade)/.41)
                    sizes = self.rng.uniform(1.18, 2.88, len(q))
                    palette = [STONE]
                    kind = np.zeros(len(q), dtype=int)
                else:
                    tuft = smooth(.57 + noise(q, 5.8, 46) - .4*noise(q, 2., 714))
                    # Fill gaps where the ordinary grass tapers out. Keep some
                    # growth between clumps so successive grades cannot draw
                    # parallel stripes across a long face.
                    # The same plan area can cover several times as much
                    # hillside. Add short grass on exposed slopes only where
                    # its footprint can be seated against the actual surface.
                    high = smooth((grade-1.08)/1.05)
                    steep = smooth((grade-.50)/.48)*smooth((3.75-grade)/.81)
                    wild = steep*(.13+.28*tuft)*(1.+.97*high)
                    dry = (.047+.14*tuft)*smooth((d-4.2)/2.5)*smooth((1.48-grade)/.59)
                    chance = wild + dry
                    stems = self.rng.random(len(q))*chance < dry
                    kind = np.where(stems, STEMS, GRASS)
                    sizes = np.where(stems, self.rng.uniform(.8, 1.16, len(q)),
                                     self.rng.uniform(2.86, 4.45, len(q))*(1.-.13*high))
                    palette = assets
                keep = np.isfinite(z) & (self.rng.random(len(q)) < w*chance)
                if keep.any():
                    if stones and not checked:
                        if not catalog().get(STONE, {}).get('available'):
                            raise ValueError('Missing installed Welsh scenery: '+STONE)
                        checked = True
                    result.extend(rows(q[keep], kind[keep], sizes[keep], self.rng,
                                       MARK+name+str(part)+'-', palette))
        self.fit_crests(track, road, [r for r in result if r['asset'] == assets[GRASS]], reserved)
        return result
