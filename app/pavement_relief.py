"""Deterministic wheel-track relief on the paved copy of a survey (metres)."""
import numpy as np


# Amplify only the generated roughness. Survey elevation, camber and the
# road's visual wear mask are independent of this displacement in metres.
RELIEF_GAIN = 1.30


def _bend(s, xy):
    def look(distance):
        return np.column_stack([np.interp(s+distance, s, axis) for axis in xy.T])

    a, b = xy-look(-12.), look(12.)-xy
    return np.arctan2(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0], (a*b).sum(axis=1))


def _defects(s, turn):
    """Isolated shallow potholes in loaded wheel paths and occasional straight repairs."""
    rng = np.random.default_rng(85371)
    wear = np.zeros((len(s), 7))
    dip = np.zeros_like(wear)
    # Pick sites by distance, independent of survey sampling density.
    grid = np.arange(45., s[-1]-45., .5)
    if not len(grid):
        return wear, dip
    angle = np.interp(grid, s, turn)
    last = -np.inf
    for start in np.arange(0, len(grid), 280):
        local = angle[start:start+280]
        if len(local) < 80 or rng.random() < .16:
            continue
        weight = .08+np.minimum(1., 2.4*abs(local))**2
        i = start+rng.choice(len(local), p=weight/weight.sum())
        at = grid[i]
        if at < last+30.:
            continue
        last = at
        right = angle[i] > 0 if abs(angle[i]) > .12 else rng.random() > .5
        tyre = 4 if right else 2
        # Fade across adjacent columns without moving the centre or seams.
        cross = np.zeros(7)
        cross[tyre] = 1.
        cross[tyre+(1 if right else -1)] = rng.uniform(.13, .56)
        reach = rng.uniform(1.45, 2.05)
        k = slice(*np.searchsorted(s, [at-reach, at+reach]))
        shape = np.cos((s[k]-at)*(.5*np.pi/reach))**2
        wear[k] = shape[:, None]*cross
        dip[k] = rng.uniform(.011, .018)*wear[k]
    return wear, dip


def apply(road):
    """Return a new paved road. Never offset a survey twice on repeated builds."""
    if road.get('forest_pavement_contact'):
        return road
    mesh = road['driving_mesh']
    s = np.asarray(road['station'], dtype=float)
    xyz = np.array(mesh['vertices'], dtype=float)
    if (s.ndim != 1 or len(s) < 2 or not np.isfinite(s).all() or (np.diff(s) <= 0).any()
            or xyz.shape != (len(s)*7, 3) or not np.isfinite(xyz).all()):
        raise ValueError('Expected seven survey vertices per increasing pavement station.')
    s = s-s[0]
    lane = xyz.reshape(-1, 7, 3)
    turn = _bend(s, lane[:, 3, :2])
    wear, dip = _defects(s, turn)
    # Several non-repeating scales. Nearby wheels share longer undulations,
    # but load and short chatter vary independently on either side of the car.
    end = np.clip((np.minimum(s, s[-1]-s)-8.)/22., 0., 1.)
    end *= end*(3.-2.*end)
    heave = .0026*np.sin(.81*s+.6*np.sin(.13*s))+.0021*np.cos(1.34*s)
    bend = np.tanh(3.*turn)
    for sign in (-1, 1):
        ripple = (.0016*np.sin(2.25*s+sign*1.3+.7*np.sin(.36*s))
                  + .0011*np.sin(1.82*s+sign*.5+.5*np.sin(.64*s)))
        ripple *= .77+.24*np.cos(.19*s)+.69*abs(bend)+.28*sign*bend
        for step, gain in ((1, 1.), (2, .76)):
            j = 3+step*sign
            lane[:, j, 2] += RELIEF_GAIN*(end*(gain*(heave+ripple)-dip[:, j]))
    return dict(road, driving_mesh=dict(mesh, vertices=xyz.tolist()),
                pavement_wear=wear.tolist(), forest_pavement_contact=True)
