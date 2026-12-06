"""Authoring and scatter operate in local metres. There are no ACR package dependencies here."""
import hashlib
import json
import math
import random
from pathlib import Path

import numpy as np
from triangle_index import TriangleIndex

FRAME = 'local metres, X forward at start, Y right, Z up'
LAYERS = ('canopy', 'understory', 'stone')
SECTION = 25
SURFACES = {'fine_gravel': 'PM_SurfaceGravelFine', 'hard_gravel': 'PM_SurfaceGravelHard'}


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def check_recipe(recipe):
    if recipe['version'] != 1 or recipe['frame'] != FRAME:
        raise ValueError('Expected recipe v1 and local XYZ metres')
    road = recipe['road']
    pts = np.asarray(road['knots'], float)
    if pts.ndim != 2 or pts.shape[1] != 3 or not 3 <= len(pts) <= 50 or not np.isfinite(pts).all():
        raise ValueError('Expected 3 to 50 finite XYZ knots')
    if np.any(np.diff(pts[:, 0]) < 4) or not 100 <= np.ptp(pts[:, 0]) <= 280 or np.any(pts[0] != 0):
        raise ValueError('The short experiment starts at the origin and advances in X by at least 4 m per knot')
    if not 3 <= road['width_m'] <= 10 or road['surface'] not in SURFACES:
        raise ValueError('Unsupported width or surface')
    env = recipe['environment']
    if set(env) != {'seed','palette','density','exclusions','locked_sections','overrides'}:
        raise ValueError('Unknown or missing environment parameter')
    if type(env['seed']) is not int or env['palette'] != 'upland_conifers' or set(env['density']) != set(LAYERS):
        raise ValueError('Unsupported seed, palette or layer')
    if not all(isinstance(x, (int,float)) and 0 <= x <= 1 for x in env['density'].values()):
        raise ValueError('Layer densities must be between zero and one')
    for zone in env['exclusions']:
        if set(zone) != {'from_m','to_m','side','within_m'} or zone['side'] not in ('left','right','both') or not 0 <= zone['from_m'] < zone['to_m'] or not 0 < zone['within_m'] <= 60:
            raise ValueError('Invalid exclusion region')
    if not isinstance(env['locked_sections'],list) or any(type(i) is not int or i < 0 for i in env['locked_sections']):
        raise ValueError('Invalid locked section')
    for override in env['overrides'].values():
        if not isinstance(override,dict) or set(override) - {'hidden','scale'} or type(override.get('hidden',False)) is not bool or not 0.3 <= override.get('scale',1) <= 2:
            raise ValueError('Overrides support hidden and scale (0.3 to 2)')


def mesh(vertices, triangles):
    return dict(vertices=np.round(vertices, 6).tolist(), triangles=np.asarray(triangles, int).tolist())


def ribbon(left, right):
    vertices = np.stack((left,right), axis=1).reshape(-1,3)
    faces = []
    for i in range(0,len(vertices)-2,2):
        faces.extend([[i,i+2,i+1],[i+1,i+2,i+3]])
    return mesh(vertices,faces)


def build_road(recipe):
    check_recipe(recipe)
    pts = np.asarray(recipe['road']['knots'],float)
    # Hermite interpolation in longitudinal X, with incoming/outgoing slopes in m/m.
    slopes = np.gradient(pts[:,1:],pts[:,0],axis=0)
    rows = []
    for a,b,ma,mb in zip(pts,pts[1:],slopes,slopes[1:]):
        dx = b[0]-a[0]
        for t in np.arange(math.ceil(dx/2))/math.ceil(dx/2):
            yz = (2*t**3-3*t**2+1)*a[1:] + (t**3-2*t**2+t)*dx*ma + (-2*t**3+3*t**2)*b[1:] + (t**3-t**2)*dx*mb
            rows.append([a[0]+dx*t,*yz])
    line=np.vstack([rows,pts[-1]])
    tangent=np.gradient(line[:,:2],axis=0)
    normal=tangent[:,[1,0]]*[-1,1]
    normal/=np.linalg.norm(normal,axis=1)[:,None]
    normal=np.c_[normal,np.zeros(len(normal))]
    half=recipe['road']['width_m']/2
    left,right=line-normal*half,line+normal*half
    travel=np.r_[0,np.cumsum(np.linalg.norm(np.diff(line,axis=0),axis=1))]
    road=ribbon(left,right)
    terrain={}
    for side,edge,sign in [('left',left,-1),('right',right,1)]:
        previous=edge
        for band,width in [('shoulder',0.9),('ditch',2.5),('verge',6),('woodland',23),('ridge',58)]:
            # Confine normal offsets to the immediate road edge. Outer terrain follows
            # parallel longitudinal strips, preventing folds near the inside of a bend.
            outer=edge.copy()
            outer[:,1]+=sign*width
            wave=np.sin(line[:,0]/36+sign)+0.4*np.cos(line[:,0]/14-sign)
            lift={'shoulder':-0.09,'ditch':-0.48,'verge':0.28+wave*0.22,
                  'woodland':1.7+sign*1.1+wave*1.25,'ridge':5+sign*1.5+wave*2.6}[band]
            outer[:,2]+=lift
            terrain[f'{side}-{band}']=ribbon(previous,outer) if sign>0 else ribbon(outer,previous)
            previous=outer
    for surface in [road,*terrain.values()]:
        v=np.asarray(surface['vertices'])[surface['triangles']]
        if np.any(np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])[:,2]<=0):
            raise ValueError('Route folds its cross section. Widen the bend or reduce the width.')
    return dict(version=1,frame=FRAME,centre=np.round(line,6).tolist(),station=np.round(travel,6).tolist(),
                width=2*half,surface=recipe['road']['surface'],mesh=road,terrain=terrain)


class Ground:
    def __init__(self,road):
        self.line=np.asarray(road['centre'])
        self.station=np.asarray(road['station'])
        self.surfaces=np.vstack([np.asarray(m['vertices'])[m['triangles']] for m in road['terrain'].values()])
        self.low=self.surfaces[:,:,:2].min(axis=1)
        self.high=self.surfaces[:,:,:2].max(axis=1)
        self.index=TriangleIndex(self.low,self.high)

    def sample(self,x,y):
        for tri in self.surfaces[self.index.at(x,y)]:
            ab,ac=tri[1]-tri[0],tri[2]-tri[0]
            if abs(ab[0]*ac[1]-ab[1]*ac[0])<1e-12:
                continue
            w=np.linalg.solve(np.stack([ab[:2],ac[:2]],axis=1),np.array([x,y])-tri[0,:2])
            if min(w)>=-1e-8 and sum(w)<=1+1e-8:
                normal=np.cross(ab,ac)
                return float(tri[0,2]+w@[ab[2],ac[2]]),float(np.linalg.norm(normal[:2])/abs(normal[2]))
        return None


def scatter(road,env,previous=(),section=None,layer=None):
    gr=Ground(road)
    half_widths=np.asarray(road.get('widths',np.full(len(gr.line),road['width'])))/2
    normals=np.asarray(road['road_right']) if 'road_right' in road else None
    delta=np.diff(gr.line[:,:2],axis=0)
    lengths2=(delta*delta).sum(axis=1)
    width_delta=np.diff(half_widths)
    locked=set(env['locked_sections'])
    def selected(sec,kind):
        return sec not in locked and (section is None or sec==section) and (layer is None or kind==layer)
    result={p['id']:p for p in previous if not selected(p['section'],p['layer'])}
    for sec in range(math.ceil(gr.station[-1]/SECTION)):
        for kind,slots in zip(LAYERS,(30,42,14)):
            if not selected(sec,kind):
                continue
            for slot in range(slots):
                key=f'{sec:02d}/{kind}/{slot:02d}'
                rng=random.Random(f'{env["seed"]}/{key}')
                s=(sec+rng.random())*SECTION
                side=rng.choice([-1,1])
                if s>=gr.station[-1]-1 or s<1:
                    continue
                x,y,_=[np.interp(s,gr.station,v) for v in gr.line.T]
                patch=0.55+0.26*math.sin(s/17+side*2+env['seed']%9)+0.15*math.cos(s/9-side)
                if rng.random()>env['density'][kind]*(patch if kind!='stone' else 1.1-patch/2):
                    continue
                offset=rng.uniform(6.8,30) if kind=='canopy' else rng.uniform(3.8,20 if kind=='understory' else 9)
                if any(z['from_m']<=s<=z['to_m'] and offset<=z['within_m'] and z['side'] in ('both','right' if side>0 else 'left') for z in env['exclusions']):
                    continue
                direction=np.array([0.,1.])
                if normals is not None:
                    direction=np.array([np.interp(s,gr.station,v) for v in normals.T])
                    direction/=np.linalg.norm(direction)
                xy=np.array([x,y])+side*(offset+np.interp(s,gr.station,half_widths))*direction
                hit=gr.sample(*xy)
                if not hit or hit[1] > (0.52 if kind=='canopy' else 0.85):
                    continue
                change=env['overrides'].get(key,{})
                if change.get('hidden'):
                    continue
                scale=round(rng.uniform(0.62,1.34)*change.get('scale',1),4)
                t=np.clip(((xy-gr.line[:-1,:2])*delta).sum(axis=1)/lengths2,0,1)
                distance=np.linalg.norm(xy-(gr.line[:-1,:2]+t[:,None]*delta),axis=1)
                widths=half_widths[:-1]+t*width_delta
                radius={'canopy':1.8,'understory':0.85,'stone':0.85}[kind]*scale
                if np.min(distance-widths)<1+radius:
                    continue
                result[key]=dict(id=key,section=sec,layer=kind,position=np.round([*xy,hit[0]],6).tolist(),
                                 yaw=round(rng.uniform(0,2*math.pi),5),scale=scale)
    return [result[k] for k in sorted(result)]


def conic(rings,sides,phase=0):
    verts=[]
    for r,z in rings:
        for i in range(sides):
            a=phase+2*math.pi*i/sides
            verts.append([r*math.cos(a),r*math.sin(a),z])
    faces=[]
    for j in range(len(rings)-1):
        for i in range(sides):
            a=j*sides+i; b=j*sides+(i+1)%sides
            faces.extend([[a,b,b+sides],[a,b+sides,a+sides]])
    return mesh(verts,faces)


PALETTE={
    'canopy': [('bark',conic([(0.23,-0.22),(0.15,4)],7)),
               ('needles',conic([(0.04,1.5),(1.8,2),(0.08,5.3),(1.35,4.2),(0.06,7),(0.87,6.0),(0.025,9)],9))],
    'understory':[('heath',conic([(0.38,-0.18),(0.85,0.36),(0.6,0.8),(0.04,1.12)],7,0.4))],
    'stone':[('slate',conic([(0.49,-0.25),(0.83,0.16),(0.53,0.57),(0.03,0.64)],6,0.7))]
}


def layers(road,instances):
    result=[('road',road['mesh'])]
    result.extend((k.split('-')[1],v) for k,v in road['terrain'].items())
    for p in instances:
        c,s=math.cos(p['yaw']),math.sin(p['yaw'])
        rot=np.array([[c,s,0],[-s,c,0],[0,0,1]])
        for mat,m in PALETTE[p['layer']]:
            verts=np.asarray(m['vertices'])@rot*p['scale']+p['position']
            result.append((mat,mesh(verts,m['triangles'])))
    result.extend(road.get('visual_terrain',{}).items())
    return result
