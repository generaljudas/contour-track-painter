"""Compose one wooded bend on the driven survey in local right-handed XYZ metres."""
import hashlib
import json
import math
import random

import numpy as np

from host import ROOT
from scene import Ground, fingerprint


RECIPE = ROOT/'recipes/gold-hill-pine-bend.json'
COURSE = ROOT/'out/LidarFullStages/CreatorRallyGravelB'
OUTPUT = ROOT/'out/GoldHillPineBend'
LEVEL_NAME = 'CreatorGoldHillPineBend'


def asset_catalog(game, recipe):
    from stagegen.build.hlod import mesh_world_bounds
    from stagegen.extract.zen import Package

    catalog = {}
    for entry in recipe['palette']:
        name = entry['mesh']
        path, = [p for p in game.index if p.endswith('/'+name+'.uasset')]
        pk = Package(game.read(path))
        exp, = [e for e in pk.exports if e.name == name and e.public_hash]
        bounds = mesh_world_bounds(pk.export_bytes(exp))
        if bounds is None:
            raise ValueError('No cooked geometry for '+name)
        lo, hi = np.asarray(bounds)/100
        materials = [n for n in pk.imported_package_names() if '/MI_' in n]
        if not materials or not np.all(hi > lo):
            raise ValueError('Expected a textured mesh with finite bounds: '+name)
        catalog[name] = dict(path=pk.name, minimum_m=lo.tolist(), maximum_m=hi.tolist(),
                             materials=materials, export_hash=exp.public_hash)
    return catalog


def compose(road, recipe, catalog):
    ground = Ground(road)
    centre = np.asarray(road['centre'])
    station = np.asarray(road['station'])
    widths = np.asarray(road['widths'])
    right = np.asarray(road['road_right'])
    legs = np.diff(centre[:,:2],axis=0)
    length2 = (legs**2).sum(axis=1)
    start, finish = recipe['station_m']
    gap_start, gap_end = recipe['opening_inside_left_m']
    patches = np.asarray(recipe['canopy_patches'])
    placed, stems = [], []
    for spec in recipe['palette']:
        name, layer = spec['mesh'], spec['layer']
        bounds = catalog[name]
        extent = np.maximum(np.abs(bounds['minimum_m'][:2]), np.abs(bounds['maximum_m'][:2]))
        radius = float(np.linalg.norm(extent))
        for index in range(spec['count']):
            ident = f'{name}/{index:04}'
            seed = hashlib.sha256(f"{recipe['seed']}/{ident}".encode()).digest()
            rng = random.Random(int.from_bytes(seed[:8],'big'))
            for attempt in range(100):
                s = rng.uniform(start,finish)
                side = rng.choice((-1,1))
                if layer in ('canopy','sapling','deadwood','shrub'):
                    patch = rng.choice(patches)
                    s = rng.gauss(patch[0],8)
                    lateral = rng.gauss(patch[1],4.5)
                    side = 1 if lateral>0 else -1
                    offset = abs(lateral)
                    if side<0 and gap_start<s<gap_end and offset<22 and layer in ('canopy','sapling'):
                        continue
                elif layer in ('stone','debris','litter'):
                    offset = rng.triangular(2.5,11,4.2)
                else:
                    # Grass pools follow the light. The forest interior has smaller herb patches.
                    offset = rng.triangular(2.2,15,4.8) if layer!='herb' else rng.triangular(3,18,7)
                    cover = .57+.21*math.sin(s*.127+side*2)+.18*math.cos(s*.24+offset*.7)
                    if rng.random()>cover:
                        continue
                if not start<=s<=finish or not 2<=offset<=30:
                    continue
                c = np.array([np.interp(s,station,v) for v in centre.T])
                n = np.array([np.interp(s,station,v) for v in right.T]); n /= np.linalg.norm(n)
                xy = c[:2]+side*offset*n
                t = np.clip(((xy-centre[:-1,:2])*legs).sum(1)/length2,0,1)
                distances = np.linalg.norm(centre[:-1,:2]+t[:,None]*legs-xy,axis=1)
                clearance = (distances-(widths[:-1]+t*np.diff(widths))/2).min()
                scale = rng.uniform(*spec['scale'])
                crown = scale*radius
                if clearance < crown + (.98 if layer in ('canopy','deadwood','stone','sapling','shrub') else .18):
                    continue
                if layer in ('canopy','sapling') and any(np.linalg.norm(xy-q)<max(1.1,.50*(r+crown)) for q,r in stems):
                    continue
                hit = ground.sample(*xy)
                if not hit or hit[1]>(.88 if layer!='canopy' else .58):
                    continue
                gradient = []
                for axis in np.eye(2):
                    h1 = ground.sample(*(xy+axis*.15)); h0 = ground.sample(*(xy-axis*.15))
                    if h1 and h0: gradient.append((h1[0]-h0[0])/.3)
                if len(gradient)!=2: continue
                tilt = np.array(gradient) * (0 if layer in ('canopy','sapling','shrub') else 1.)
                yaw = rng.uniform(-math.pi,math.pi)
                forward = np.array([math.cos(yaw),math.sin(yaw),tilt @ [math.cos(yaw),math.sin(yaw)]])
                forward /= np.linalg.norm(forward)
                normal = np.array([-tilt[0],-tilt[1],1]); normal /= np.linalg.norm(normal)
                lateral_axis = np.cross(normal,forward)
                # Upright trunks meet their surveyed pivot. Surface litter follows the bank.
                penetration = .035 if layer in ('stone','deadwood') else .008
                pos = [*xy,hit[0]-penetration]
                placed.append(dict(id=ident,mesh=name,layer=layer,station_m=round(s,3),
                                   offset_m=round(side*offset,3),position=list(pos),scale=scale,
                                   axes=np.vstack([forward,lateral_axis,normal]).tolist(),
                                   road_clearance_m=float(clearance-crown)))
                if layer in ('canopy','sapling'): stems.append((xy,crown))
                break
            else:
                raise ValueError('Could not ground '+ident)
    return placed


def source_scene():
    road = json.loads((COURSE/'road.json').read_text())
    record = json.loads((COURSE/'survey-build.json').read_text())
    original = json.loads((COURSE/'scene.json').read_text())['instances']
    if fingerprint(road)!=record['road_sha256'] or fingerprint(original)!=record['placements_sha256']:
        raise ValueError('Survey source differs from the driven revision')
    return road, original
