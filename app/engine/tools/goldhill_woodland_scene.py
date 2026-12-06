"""Deterministic, distance-aware woodland along the surveyed Gold Hill road."""
from collections import defaultdict
import math
import random

import numpy as np

from host import ROOT
from scene import Ground
from triangle_index import TriangleIndex


RECIPE = ROOT/'recipes/gold-hill-woodland.json'
SECTION = 20
# spacing along the road, lateral row spacing, first and last distances beyond the gravel edge
BANDS = {
    'canopy': (6.2,7.,5.8,44.),
    'sapling': (4.2,4.,3.,25.),
    'shrub': (2.,2.25,2.2,16.),
    'low_shrub': (1.6,1.4,1.4,8.),
    'grass': (.83,.88,1.1,5.9),
    'flower': (20.,8.,2.,4.),
    'birch': (30.,8.,4.,16.),
    'larch': (46.,12.,9.,24.),
    'accent_tree': (32.,11.,6.,20.),
    'stone': (49.,8.,2.8,8.),
    'deadwood': (52.,7.,6.,13.),
    'brush': (24.,10.,1.9,5.),
}
LARGE = frozenset(('canopy','sapling','birch','larch','accent_tree'))
FOREST = LARGE | {'shrub','low_shrub'}


def habitat(station,edge,side,clearing,layer):
    stand = .55+.22*math.sin(station/23+side*1.5)+.18*math.cos(station/57+side)
    pockets = .55+.25*math.cos(station/7+edge*.8+side)+.16*math.sin(station/16-edge*.67)
    if layer in LARGE:
        return 0 if clearing and edge<18 else stand
    if layer in FOREST:
        return (.29 if clearing else .83)*pockets+.09*stand
    if layer=='grass':
        return (.70 if clearing else .48)+.32*pockets
    return .85


def habitat_density(recipe,station,edge,side,layer,exposure):
    """Use the same landscape pattern across seeds, with editable local accents."""
    cfg = recipe.get('habitats')
    clearing = any(a<station<b and side==d for a,b,d in recipe['clearings'])
    base = habitat(station,edge,side,clearing,layer)
    if cfg is None:
        return base
    # North-facing draws retain more canopy. Open shoulders carry a thicker herb layer.
    open_ground = np.clip(.42+.28*exposure+.31*math.sin(station/86+side*.83),0.,1.)
    if clearing and edge<18:
        open_ground = 1.
    if layer in LARGE:
        density = 1.45-.87*open_ground
    elif layer=='low_shrub':
        density = .42+1.15*open_ground
    elif layer=='grass':
        density = .68+.54*open_ground
    elif layer=='shrub':
        density = 1.23-.47*open_ground
    else:
        density = 1.
    for patch in cfg['patches']:
        if patch['from_m']<=station<patch['to_m'] and patch['side'] in (side,0):
            density *= patch['density'].get(layer,1.)
    return min(1.,base*density)


def north_in_road_frame(survey_forward):
    """Project survey north into the road frame.

    The survey input uses X north and Y east. Its first segment defines the
    road's local X axis, and a quarter-turn defines local Y.
    """
    north, east = survey_forward
    return np.asarray((north,-east),dtype=float)


def compose(road,recipe,catalog,*,section_scope=None):
    ground = Ground(road)
    station = ground.station
    line = ground.line
    start,end = recipe['station_m']
    near_route = (station>=start-50)&(station<=end+50)
    narrow_line = line[near_route,:2]
    legs = np.diff(narrow_line,axis=0)
    length2 = (legs*legs).sum(1)
    road_right = np.asarray(road['road_right'])
    widths = np.asarray(road['widths'])
    narrow_width = widths[near_route]
    half_width_change = np.diff(narrow_width)/2
    use_habitats = 'habitats' in recipe
    if use_habitats:
        # Include any road limb close enough to reject a plant, even across a hairpin.
        reach = 4+narrow_width.max()/2+max(np.linalg.norm(
            np.max(np.abs([catalog[p['mesh']]['minimum_m'][:2],catalog[p['mesh']]['maximum_m'][:2]]),axis=0)
            )*p['scale'][1] for p in recipe['palette'])
        near_segments = TriangleIndex(np.minimum(narrow_line[:-1],narrow_line[1:])-reach,
                                      np.maximum(narrow_line[:-1],narrow_line[1:])+reach)
        # Project survey north into the road's rotated, local XY frame.
        north = north_in_road_frame(road['survey_forward'])
        exposure = {}
        for k,s in enumerate(np.arange(0,station[-1],SECTION)):
            location = np.array([np.interp(s+SECTION/2,station,v) for v in line[:,:2].T])
            right = np.array([np.interp(s+SECTION/2,station,v) for v in road_right.T])
            for side in (-1,1):
                bank = location+side*right*13
                a,b = ground.sample(*(bank-2*north)),ground.sample(*(bank+2*north))
                exposure[k,side] = float(np.clip((b[0]-a[0])/2,-1,1)) if a and b else 0.
    def mesh_radius(spec):
        bounds = catalog[spec['mesh']]
        extent = np.max(np.abs([bounds['minimum_m'][:2],bounds['maximum_m'][:2]]),axis=0)
        return float(np.linalg.norm(extent))

    # Any pair rejected by spacing fits into one bin width. Neighbour bins
    # suffice even on sections with many kilometres of distant trees.
    radii = {spec['mesh']:mesh_radius(spec) for spec in recipe['palette']}
    cell_size = max(1.2, .94*max((radii[p['mesh']]*p['scale'][1] for p in recipe['palette']
                                  if p['layer'] in LARGE),default=0.))+.01
    stems = defaultdict(list)
    items = []
    for spec in recipe['palette']:
        name = spec['mesh']
        layer = spec['layer']
        if section_scope is not None and layer!=section_scope[1]:
            continue
        longitudinal,lateral,first,last = recipe.get('bands',{}).get(layer,BANDS[layer])
        radius = radii[name]
        candidates = []
        sections = (section_scope[0],) if section_scope else range(math.floor(start/SECTION),math.ceil(end/SECTION))
        for section in sections:
            for side in (-1,1):
                for row,base_edge in enumerate(np.arange(first,last,lateral)):
                    for slot,base_station in enumerate(np.arange(0,SECTION,longitudinal)):
                        ident = f'{section}/{name}/{side}/{row}/{slot}'
                        rng = random.Random(f"{recipe['seed']}/{ident}")
                        end_of_slot = min(longitudinal*.99,SECTION-base_station) if use_habitats else longitudinal*.99
                        s = section*SECTION+base_station+rng.uniform(0,end_of_slot)
                        edge = base_edge+rng.uniform(0,lateral*.92)
                        if not start<=s<end:
                            continue
                        probability = habitat_density(recipe,s,edge,side,layer,
                                                      exposure[section,side] if use_habitats else 0.)
                        if 'tree_transition_m' in recipe and layer in FOREST:
                            low,high = recipe['tree_transition_m']
                            elevation = np.interp(s,station,line[:,2])+recipe['elevation_origin_m']
                            cover = np.clip((high-elevation)/(high-low),0.,1.)
                            probability *= cover if layer in LARGE else .45+.55*cover
                        if rng.random()>probability:
                            continue
                        if layer in ('shrub','low_shrub','grass'):
                            # Taper the placement offsets with the varying shoulder instead of planting a ruler-straight verge.
                            edge += .35*math.sin(s*.26+side)+.16*math.cos(s*.71+side)
                        c = np.array([np.interp(s,station,v) for v in line[:,:2].T])
                        n = np.array([np.interp(s,station,v) for v in road_right.T])
                        n /= np.linalg.norm(n)
                        xy = c+side*n*(edge+np.interp(s,station,widths)/2)
                        segment = near_segments.at(*xy) if use_habitats else slice(None)
                        starts,delta = narrow_line[:-1][segment],legs[segment]
                        t = np.clip(((xy-starts)*delta).sum(1)/length2[segment],0,1)
                        distances = (np.linalg.norm(starts+t[:,None]*delta-xy,axis=1)-
                                     (narrow_width[:-1][segment]/2+t*half_width_change[segment]))
                        clearance = float(distances.min(initial=reach-1)) if use_habitats else distances.min()
                        scale = rng.uniform(*spec['scale'])
                        footprint = radius*scale
                        if clearance-footprint<(.72 if layer in LARGE else .30):
                            continue
                        if layer in LARGE:
                            i,j = np.floor(xy/cell_size).astype(int)
                            adjacent = (q for di in (-1,0,1) for dj in (-1,0,1)
                                        for q in stems.get((i+di,j+dj),()))
                            if any(np.linalg.norm(xy-p)<max(1.2,.47*(r+footprint)) for p,r in adjacent):
                                continue
                        hit = ground.sample(*xy)
                        if hit is None or hit[1]>(.85 if layer in LARGE else 1.12):
                            continue
                        if layer in LARGE:
                            stems[i,j].append((xy,footprint))
                        yaw = rng.uniform(-math.pi,math.pi)
                        cs,sn = math.cos(yaw),math.sin(yaw)
                        axis = [[cs,sn,0],[-sn,cs,0],[0,0,1]]
                        sink = .04 if layer in ('stone','deadwood') else .015
                        candidates.append(dict(id=ident,section=section,mesh=name,layer=layer,
                                          station_m=s,road_clearance_m=float(clearance-footprint),
                                          offset_m=side*(edge+np.interp(s,station,widths)/2),
                                          position=[*xy,hit[0]-sink],axes=axis,scale=scale))
        limit = spec.get('cap',len(candidates))
        if len(candidates)>limit:
            keep = np.linspace(0,len(candidates)-1,limit,dtype=int)
            candidates = [candidates[i] for i in keep]
        if layer=='shrub' and not use_habitats:
            # Keep a sample of the same full-height shrub near the driver in
            # ordinary mesh actors to expose any instancing-only visibility bug.
            front = [q for q in candidates if q['station_m']<320 and abs(q['offset_m'])<8]
            for i in np.linspace(0,len(front)-1,min(40,len(front)),dtype=int):
                front[i]['force_static'] = True
        if spec.get('witnesses') and section_scope is None:
            # Two encodings of the same asset near repeatable camera poses.
            for s in recipe['habitats']['witness_station_m']:
                nearby = [p for p in candidates if abs(p['station_m']-s)<18 and abs(p['offset_m'])<16]
                nearby.sort(key=lambda p: (abs(p['station_m']-s)+.45*abs(p['offset_m']),p['id']))
                for plant,control in zip(nearby[:2*spec['witnesses']:2],nearby[1:2*spec['witnesses']:2]):
                    plant.update(force_static=True,witness_station_m=s)
                    control.update(witness_station_m=s)
        items.extend(candidates)
    return items


def regenerate_section(road,recipe,catalog,previous,section,layer,seed):
    """Replace ground cover within one section and keep the nearby native comparison anchors."""
    if layer not in ('grass','low_shrub','shrub') or type(seed) is not int or 'habitats' not in recipe:
        raise ValueError('Scoped repaint supports grass and shrubs with a saved integer seed')
    if not math.floor(recipe['station_m'][0]/SECTION)<=section<math.ceil(recipe['station_m'][1]/SECTION):
        raise ValueError('Section outside the recipe range')
    def replace(p):
        return p['section']==section and p['layer']==layer and 'witness_station_m' not in p
    kept = [p for p in previous if not replace(p)]
    preserved = {p['id'] for p in kept}
    fresh = compose(road,{**recipe,'seed':seed},catalog,section_scope=(section,layer))
    return kept+[p for p in fresh if p['id'] not in preserved]
