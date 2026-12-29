"""Compose grounded, editable site groups. A failed composition reserves nothing."""
from dataclasses import dataclass, field
import math

import numpy as np
from scipy.ndimage import distance_transform_edt, label
from scipy.spatial import cKDTree

from ground_sampling import sample_heights
from habitat import noise, smooth
import landmark_assets as assets
from landmark_sites import Site, Survey


def placement(path, q, yaw, scale=1.):
    return dict(asset=path,x=float(q[0]),y=float(q[1]),angle=float(yaw),scale=float(scale),radius=1.)


@dataclass
class Box:
    centre: np.ndarray
    axes: np.ndarray
    half: np.ndarray

    @classmethod
    def of(cls, item):
        lo,hi = assets.bounds(item['asset'])
        lo,hi = lo[:2]*item['scale'],hi[:2]*item['scale']
        axes = assets.local_xy(item['angle'])
        origin = np.array([item['x'],item['y']])
        return cls(origin+(lo+hi)@axes*.5,axes,(hi-lo)*.5)

    def distance(self, q):
        d = abs((q-self.centre)@self.axes.T)-self.half
        return np.linalg.norm(np.maximum(d,0.),axis=1)+np.minimum(d.max(axis=1),0.)

    def intersects(self, other, gap):
        directions = np.vstack((self.axes,other.axes)).T
        reach = self.half@abs(self.axes@directions)+other.half@abs(other.axes@directions)
        return np.all(abs((self.centre-other.centre)@directions)<reach+gap)


@dataclass
class Group:
    site: Site
    kind: str
    pieces: list = field(default_factory=list)
    boxes: list = field(default_factory=list)
    plants: list = field(default_factory=list)
    patch: object = None
    area: float = 0.
    access: object = None
    line: object = None
    wires: dict | None = None

    def put(self, survey, asset, xy, angle, *, gap=.38, level=None, scale=1.):
        item = placement(asset,xy,angle,scale)
        box = Box.of(item)
        if any(box.intersects(other,gap) for other in self.boxes):
            return None
        z = survey.support(asset,xy,angle,scale)
        if z is None or (level is not None and abs(z-level)>.14):
            return None
        self.pieces.append(item)
        self.boxes.append(box)
        return z

    def distance(self, q):
        return np.minimum.reduce([box.distance(q) for box in self.boxes]) if self.boxes else np.full(len(q),np.inf)

    def extent(self):
        radii = [np.linalg.norm(b.centre-self.site.xy)+np.linalg.norm(b.half) for b in self.boxes]
        for tree in (self.patch,self.access,self.line):
            if tree is not None:
                radii.append(np.linalg.norm(tree.data-self.site.xy,axis=1).max())
        return float(max(radii,default=0.))


def entrance(survey, site):
    """A break in the vegetation towards the road. Never modify ground or cut a road."""
    start = survey.edge+max(3.,survey.verge)
    n = max(2,math.ceil(site.offset-start))
    q = site.xy+np.linspace(0,max(0.,site.offset-start),n)[:,None]*assets.local_xy(site.yaw)[0]
    g = np.empty(len(q))
    heights = sample_heights(survey.track.ground,q,grades=g)
    if (np.isfinite(heights).all() and np.max(g)<.48
            and np.max(abs(np.diff(heights)))<.55):
        return cKDTree(q)


def buildings(survey, site, kind, library, forest, rng):
    if kind=='house':
        choices = [assets.HOUSE] if forest else [assets.RESIDENCE]
    elif kind=='cabin':
        choices = [assets.CABIN,assets.HUT]
    else:
        choices = [assets.APIARY,assets.SHED,assets.FARM,assets.OUTBUILDING]
    rng.shuffle(choices)
    if kind=='farm':
        choices.extend((assets.BARN,assets.STORE))
    access = entrance(survey,site)
    if access is None:
        return None
    for asset in choices:
        if asset not in library:
            continue
        group = Group(site,kind,access=access)
        turn = math.pi/2 if asset==assets.FARM else 0.
        yaw = site.yaw+turn+rng.uniform(-.18,.18)
        if group.put(survey,asset,site.xy,yaw) is None:
            continue
        # Some yards have a small store or one freestanding pole. There is no
        # cable span, dynamic light or electricity simulation in this writer.
        extra = assets.LAMP if forest else assets.STORE
        if asset!=extra and extra in library and rng.random()<.57:
            box = group.boxes[0]
            for sign in rng.permutation([-1,1]):
                corner = np.array([box.half[0]+1.5, sign*(box.half[1]+(1.9 if forest else 4.3))])
                q = box.centre+corner@box.axes
                if group.put(survey,extra,q,site.yaw+rng.uniform(-.1,.1),gap=.8) is not None:
                    break
        return group


def solar(survey, site, rng):
    # One long axis runs along local Y. The panel width was measured at 5.00 m.
    group = Group(site,'solar',access=entrance(survey,site))
    yaw = site.yaw+rng.uniform(-.13,.13)
    along = assets.local_xy(yaw)[1]
    centre = group.put(survey,assets.PANEL,site.xy,yaw)
    if centre is None:
        return None
    limit = int(rng.integers(4,10))
    spacing = rng.uniform(5.025,5.08)
    last = {-1:centre,1:centre}
    for step in range(1,limit):
        for sign in rng.permutation([-1,1]):
            if sign not in last or len(group.pieces)>=limit:
                continue
            q = site.xy+along*spacing*sign*step
            z = group.put(survey,assets.PANEL,q,yaw,gap=.013,level=last[sign])
            if z is None:
                del last[sign]
            else:
                last[sign] = z
    if len(group.pieces)>=3:
        return group


def timber(survey, site, library, rng):
    """A ground row of separate logs with end pivots, no unsupported stacked layers."""
    group = Group(site,'timber')
    yaw = site.yaw+math.pi/2+rng.uniform(-.14,.14)
    along,across = assets.local_xy(yaw)
    logs = sorted(library.intersection(assets.LOGS))
    n = int(rng.integers(3,7))
    pitch = rng.uniform(.69,.79)
    for j in range(n):
        asset = rng.choice(logs).item()
        lo,hi = assets.bounds(asset)
        q = site.xy+across*pitch*(j-(n-1)/2)
        q = q+along*(rng.uniform(-.34,.34)-(lo[0]+hi[0])/2)
        group.put(survey,asset,q,yaw+rng.uniform(-.012,.012),gap=.035)
    if len(group.pieces)<2:
        return None
    if assets.STUMP in library:
        for _ in range(int(rng.integers(1,4))):
            q = site.xy+along*rng.choice([-1.,1.])*rng.uniform(3.6,7.)+across*rng.uniform(-1.8,1.8)
            group.put(survey,assets.STUMP,q,rng.uniform(-math.pi,math.pi),scale=rng.uniform(.9,1.28))
    group.access = entrance(survey,site)
    return group


def growing_area(survey: Survey, site, rng):
    """Retain the connected part of an irregular opening supported by this bank."""
    broad = site.depth>=24. and site.offset>16.
    width = min(site.depth*.63,rng.uniform(12.,29.)) if broad else rng.uniform(4.1,7.1)
    length = rng.uniform(25.,65.) if broad else rng.uniform(14.,36.)
    axes = assets.local_xy(site.yaw+rng.uniform(-.31,.31))
    step = 1.3 if broad else .85
    i,j = np.ceil(np.array([width,length])*1.25/step).astype(int)
    grid = np.mgrid[-i:i+1,-j:j+1].reshape(2,-1).T*step
    q = site.xy+grid@axes
    seed = int(rng.integers(1,1_000_000))
    bend = .19*noise(q,length*.51,seed)
    d = np.hypot(grid[:,0]/width+bend,grid[:,1]/length)
    shape = d < .97+.18*noise(q,11.,seed+11)+.08*noise(q,3.1,seed+9)
    g = np.empty(len(q))
    heights = sample_heights(survey.track.ground,q,grades=g)
    fit = shape & np.isfinite(heights) & (g<.32) & survey.clear(q,.42)
    regions,_ = label(fit.reshape(2*i+1,2*j+1))
    core = regions[i,j]
    if not core:
        return None
    area = regions==core
    chosen = area.ravel()
    span = np.ptp(grid[chosen],axis=0)+step
    size = int(chosen.sum())*step**2
    if size<64. or span[0]<3.3 or span[1]<13.:
        return None
    depth = distance_transform_edt(area)[area]*step
    if depth.max()<1.65:
        return None
    return q[chosen],depth,size,step


def hay(survey, group, asset, points, depth, rng):
    best = np.flatnonzero(depth>2.1)
    if not len(best):
        return False
    target = int(min(rng.integers(2,6),1+group.area//370))
    for index in rng.permutation(best)[:45]:
        p = points[index]
        if any(np.linalg.norm(p-box.centre)<20. for box in group.boxes):
            continue
        group.put(survey,asset,p,group.site.yaw+rng.uniform(-.32,.32))
        if len(group.pieces)>=target:
            break
    return bool(group.pieces)


def wide_support(survey, path, q, angles, scales, z):
    """Check the tilted grass patch against the survey, including its off-centre corners."""
    from grass_alignment import axes
    lo,hi = assets.bounds(path)
    samples = np.array([[x,y,0.] for x in np.linspace(lo[0],hi[0],4) for y in np.linspace(lo[1],hi[1],4)])
    poses = np.array([axes(survey.track.ground,x,y,h,a) for (x,y),h,a in zip(q,z,angles)])
    cloud = (samples@poses)*scales[:,None,None]+np.column_stack((q,z))[:,None,:]
    terrain = sample_heights(survey.track.ground,cloud[:,:,:2].reshape(-1,2)).reshape(len(q),-1)
    residual = cloud[:,:,2]-terrain
    return (residual.max(axis=1)<.056)&(residual.min(axis=1)>-.16)


def plant_field(survey, group, forest, library, points, depth, step, rng):
    wide = assets.WIDE if forest else assets.WIDE_GRASS
    ordinary = assets.WILD if forest else assets.FIELD_GRASS
    # The open interior has a single dominant swath. Other tufts and retained
    # understory meet it across a soft edge. Use a different scale for each mesh.
    harvest = group.kind=='hay'
    broad = wide in library and depth.max()>6. and not harvest
    border = smooth((depth-.3)/4.)
    strength = .92+.16*noise(points,5.8,int(group.site.key%8191))
    choice = rng.random(len(points))
    main = (choice<border*.91) & (depth>4.) if broad else np.zeros(len(points),bool)
    paths = np.full(len(points),ordinary,dtype=object)
    paths[main] = wide
    rate = (.32 if forest else .30)*strength*(.68+.32*border)
    rate[main] = .17*strength[main]
    if not forest:
        short = (choice>.66+.27*border) & ~main
        if harvest:
            short[:] = True
        if assets.CLUMP in library:
            paths[short] = assets.CLUMP
        if assets.STRAW in library:
            paths[short & (rng.random(len(points))<.54)] = assets.STRAW
    for path in sorted(set(paths)):
        if path not in library:
            continue
        picked = np.flatnonzero((paths==path)&(rng.random(len(paths))<rate*step**2))
        if not len(picked):
            continue
        # Keep the submitted budget bounded on a broad shelf.
        ids = rng.permutation(picked)[:430 if path==wide else 1200]
        q = points[ids]+rng.uniform(-.48,.48,(len(ids),2))*step
        scale = rng.triangular(*((1.09,1.46,1.87) if path==wide else
                                (3.64,4.61,5.54) if path==assets.FIELD_GRASS else
                                (.88,1.17,1.45) if harvest else (1.05,1.46,1.96)),size=len(q))
        angles = rng.uniform(-math.pi,math.pi,len(q))
        reach = assets.radius(path)*scale
        keep = survey.clear(q,reach) & (group.distance(q)>reach+.25)
        g = np.empty(len(q))
        z = sample_heights(survey.track.ground,q,grades=g)
        keep &= np.isfinite(z)&(g<(.26 if path==wide else .28))
        if path==wide and keep.any():
            keep[keep] = wide_support(survey,path,q[keep],angles[keep],scale[keep],z[keep])
        group.plants.extend(placement(path,p,a,s) for p,a,s in zip(q[keep],angles[keep],scale[keep]))


def field_site(survey, site, kind, library, forest, rng):
    patch = growing_area(survey,site,rng)
    if patch is None:
        return None
    points,depth,size,step = patch
    group = Group(site,kind,patch=cKDTree(points),area=size,access=entrance(survey,site))
    if kind=='hay':
        if size<180. or not hay(survey,group,assets.HAY if forest else assets.BALE,points,depth,rng):
            return None
    plant_field(survey,group,forest,library,points,depth,step,rng)
    if len(group.plants)<max(10.,size*.058):
        return None
    return group


def compose(survey, site, kind, library, forest):
    rng = np.random.default_rng(site.key)
    if kind in ('field','hay'):
        return field_site(survey,site,kind,library,forest,rng)
    if kind=='power':
        from power_layout import compose as power
        return power(survey,site,library,forest,rng)
    if kind=='timber':
        return timber(survey,site,library,rng)
    if kind=='solar':
        return solar(survey,site,rng)
    return buildings(survey,site,kind,library,forest,rng)
