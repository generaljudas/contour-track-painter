"""Survey tests shared by fields, clearings and individual rigid structures."""
from dataclasses import dataclass
from functools import cached_property
from hashlib import blake2b
import math

import numpy as np
from scipy.spatial import cKDTree

from ground_sampling import sample_heights
from habitat import rim_index
import landmark_assets as pieces


@dataclass(frozen=True)
class Site:
    xy: np.ndarray
    station: float
    side: int
    yaw: float
    offset: float
    grade: float
    depth: float
    key: int


def route_key(track, seed):
    """Use the surveyed road, independent of the stage ID, title, workstation or clock."""
    points = np.asarray(track.points,dtype=float)
    relative = points-points[:1]
    mm = np.rint(1000*np.column_stack((relative,track.width))).astype('<i8')
    h = blake2b(digest_size=8,person=b'ContourSites01')
    h.update(seed.to_bytes(4,'little'))
    h.update(mm.tobytes())
    return int.from_bytes(h.digest(),'little')


def road_index(track):
    # Each interval is covered by a disc around its midpoint. Half a metre beyond
    # maximum half-width is a lower-bound distance to *every* road segment, including
    # another arm of a hairpin or a long segment with no nearby station sample.
    points = np.asarray(track.points)[:,:2]
    d = np.diff(points,axis=0)
    steps = np.maximum(1,np.ceil(np.linalg.norm(d,axis=1)).astype(int))
    row = np.repeat(np.arange(len(steps)),steps)
    within = np.arange(len(row))-(np.cumsum(steps)-steps)[row]
    mid = points[row]+d[row]*((within+.5)/steps[row])[:,None]
    return cKDTree(mid),float(np.max(track.width))/2+.5


class Survey:
    def __init__(self, track, manual, seed, verge):
        self.track = track
        self.key = route_key(track,seed)
        self.verge = verge
        self.road,self.edge = road_index(track)
        self.rim,_ = rim_index(track)
        self.manual = manual
        self.hands = cKDTree(manual[:,:2]) if len(manual) else None
        self.length = float(track.station[-1])
        runoff = min(120.,self.length-3016.) if self.length>=3041. else 25.
        runoff = track.road.get('showcase_runout_m',track.road.get('authored_runout_m',runoff))
        # Leave room for the start, flying finish, warning signs, stop and runoff.
        self.start = 125.
        self.end = self.length-float(track.road.get('event_timing_runout_m',runoff))-150.
        protected = (track.station<=self.start) | (track.station>=self.end)
        self.gates = cKDTree(track.points[protected,:2])

    @cached_property
    def lane(self):
        from power_lines import lane_surface
        return lane_surface(self.track)

    def clear(self, xy, pad, *, hard=False, reserve=True):
        gap = max(6. if hard else 3.5,self.verge+.35)
        keep = (self.road.query(xy)[0]>=self.edge+gap+pad)
        keep &= self.gates.query(xy)[0] >= 28.+pad
        # Subdivided boundary edges are at most 2.1 m long.
        keep &= self.rim.query(xy)[0] >= 1.06+pad
        if reserve and self.hands is not None and keep.any():
            reach = np.broadcast_to(pad,len(xy))
            ids = np.flatnonzero(keep)
            lengths = self.manual[:,2]
            nearby = self.hands.query_ball_point(xy[ids],r=lengths.max()+reach[ids]+1.)
            for i,j in zip(ids,nearby):
                if j and np.any(np.linalg.norm(self.manual[j,:2]-xy[i],axis=1)<lengths[j]+reach[i]+1.):
                    keep[i] = False
        return keep

    def sites(self):
        if self.end-self.start<70.:
            return []
        rng = np.random.default_rng(self.key)
        s = np.arange(self.start+28.,self.end-28.,9.)
        s += rng.uniform(-3.5,3.5,len(s))
        stations = np.repeat(s,2)
        right = np.asarray(self.track.road['road_right'])[:,:2]

        def interp(values):
            return np.column_stack([np.interp(stations,self.track.station,q) for q in values.T])

        xy = interp(self.track.points[:,:2])
        normal = interp(right)
        normal /= np.maximum(.001,np.linalg.norm(normal,axis=1))[:,None]
        sides = np.tile([-1,1],len(s))
        normal *= sides[:,None]
        # A near shelf for narrow ribbons and progressively deeper sites for full surveys.
        offsets = np.array([9.5,11.6,13.8,18.,25.,35.,52.,72.])
        distance = offsets[None,:]+rng.uniform(-.85,.85,(len(stations),len(offsets)))
        q = xy[:,None,:]+normal[:,None,:]*distance[:,:,None]
        flat = q.reshape(-1,2)
        g = np.empty(len(flat))
        z = sample_heights(self.track.ground,flat,grades=g)
        # Manual items veto the actual footprint later. Removing a single candidate
        # here would also shift every random ranking downstream of a brush stroke.
        viable = (np.isfinite(z)&(g<.34)&self.clear(flat,.2,reserve=False)).reshape(distance.shape)
        # Deeper sites must be on a connected bank. A gap can be a void, cliff or return bend.
        linked = np.logical_and.accumulate((np.isfinite(z)&(g<.85)).reshape(distance.shape),axis=1)
        viable &= linked
        depth = np.max(np.where(viable,distance,0.),axis=1)
        ids,k = np.nonzero(viable)
        keys = rng.integers(0,2**63-1,size=distance.shape,dtype=np.int64)
        # Local X points towards the road. Local Y follows it.
        heading = np.arctan2(-normal[:,1],-normal[:,0])
        slopes = g.reshape(distance.shape)
        return [Site(q[i,j],float(stations[i]),int(sides[i]),float(heading[i]),float(distance[i,j]),
                     float(slopes[i,j]),float(depth[i]),int(keys[i,j])) for i,j in zip(ids,k)]

    def support(self, path, xy, yaw, scale=1.):
        """Check the pivot, edges, corners and interior before reserving any space."""
        lo,hi = pieces.bounds(path)
        lo,hi = lo[:2]*scale,hi[:2]*scale
        axes = pieces.local_xy(yaw)
        # Cover the interior at spacings up to 1.2 m. The maximum gap to a
        # sample on either axis is half the grid spacing, including diagonals.
        x,y = [np.linspace(a,b,1+max(2,math.ceil((b-a)/1.2))) for a,b in zip(lo,hi)]
        local = np.vstack(([0.,0.],np.stack(np.meshgrid(x,y),axis=-1).reshape(-1,2)))
        pad = math.hypot(x[1]-x[0],y[1]-y[0])*.5+.12
        q = xy+local@axes
        if not self.clear(q,pad,hard=True).all():
            return None
        grades = np.empty(len(q))
        z = sample_heights(self.track.ground,q,grades=grades)
        if not np.isfinite(z).all() or not np.isfinite(grades).all():
            return None
        if path in pieces.LIFT:
            tilted = np.asarray(pieces.seated(self.track.ground,
                dict(asset=path,x=xy[0],y=xy[1],scale=scale,angle=yaw),z[0])[1])
            # The same yaw and tangent are used when exporting the scene.
            dz = (z-z[0])+(q-xy)@tilted[2,:2]/tilted[2,2]
            grade,above,below = (.16,.075,.06) if path in pieces.LOGS else (.18,.08,.06)
        else:
            dz = z-z[0]
            if path in pieces.POLES:
                # The upright post has a narrow base. The crossarm can overhang uneven ground.
                grade,above,below = .32,.38,.38
            elif path==pieces.PANEL:
                grade,above,below = .16,.34,.34
            elif path in (pieces.STORE,pieces.BARN,pieces.HUT):
                grade,above,below = .12,.14,.14
            elif path==pieces.LAMP:
                grade,above,below = .18,.09,.16
            else:
                # Foundations extend below the pivot. Keep entrances near grade.
                grade,above,below = .155,.23,.4
        if grades.max()>grade or dz.max()>above or dz.min() < -below:
            return None
        return float(z[0])
