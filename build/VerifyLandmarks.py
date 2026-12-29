"""Survey landmark fit, diversity and optional native readback in a disposable workspace."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np

APP = Path(__file__).resolve().parents[1]/'app'
STARTERS = ('north-wales-run','north-wales-ridge','hafren-ridge','hafren-long')


def encode(track, rows, forest):
    from ground_contact import apply_ground_contact
    from new_stage_cook import encode_cells
    import project
    instances = []
    for p,pose in zip(rows,project._locate_placements(track,rows),strict=True):
        if isinstance(pose,project.PlacementError):
            raise pose
        station,_,gap,z,axes = pose
        instances.append(dict(id=p['id'],mesh=p['asset'],scale=p['scale'],position=[p['x'],p['y'],z],
                              axes=axes,station_m=station,road_clearance_m=gap))
    scene = dict(instances=instances,assets={r['asset']:dict(path=r['asset']) for r in rows})
    apply_ground_contact(scene,track)
    groups,cells = encode_cells(instances,scene['assets'],track.fit,track,True,lambda *_:None,forest=forest,
                                line_verge=1.2 if forest else 5.5)
    if (len(groups)!=len(cells) or
            sorted(i for group in groups for i in group['placement_ids'])!=sorted(p['id'] for p in rows)):
        raise ValueError('Native readback differs from the proposed sites.')
    return len(cells)


def check(name, track, forest, seed, mode, kinds, bake):
    import landmark_assets as assets
    from landmark_sites import Survey
    import landmarks
    import project
    installed = project.catalog()
    library = {p for p in assets.available(forest,power='power' in kinds) if installed.get(p,{}).get('available',False)}
    options = landmarks.options(dict(mode=mode,seed=seed,families=kinds),forest)
    survey = Survey(track,np.empty((0,3)),seed,1.2 if forest else 5.5)
    groups,stats = landmarks.plan(survey,options,forest,library,lambda *_:None)
    previous = []
    for group in groups:
        if any(abs(group.site.station-g.site.station)<landmarks.MODES[mode][1] for g in previous):
            raise ValueError('Overlapping site intervals.')
        nearby = landmarks.models_near(previous,group.site)
        if any(p['asset'] in nearby for p in group.pieces):
            raise ValueError('Repeated building within a short drive or on a return bend.')
        for item in group.pieces:
            if survey.support(item['asset'],[item['x'],item['y']],item['angle'],item['scale']) is None:
                raise ValueError('Structure lost its ground support.')
        if group.plants:
            xy = np.asarray([(p['x'],p['y']) for p in group.plants])
            radius = np.asarray([assets.radius(p['asset'])*p['scale'] for p in group.plants])
            if not survey.clear(xy,radius).all() or not (group.distance(xy)>radius).all():
                raise ValueError('Plant footprint outside the field clearance.')
        previous.append(group)
    rows,_ = landmarks.blend([],groups,landmarks.prefix(forest,False,False,options))
    if len(rows)!=len({row['id'] for row in rows}):
        raise ValueError('Duplicate placement.')
    # Exclude generated IDs. Different seed labels must not count as different designs.
    geometry = sorted((p['asset'],*(round(p[k],4) for k in ('x','y','angle','scale'))) for p in rows)
    digest = sha256(json.dumps(geometry,allow_nan=False).encode()).hexdigest()
    result = dict(survey=name,style='forest' if forest else 'desert',mode=mode,seed=seed,
                  requested=kinds,groups=len(groups),families=stats['families'],placements=len(rows),
                  models=len(Counter(p['asset'] for g in groups for p in g.pieces)),
                  field_m2=round(sum(g.area for g in groups),1),layout=digest,
                  unavailable=stats['unavailable'])
    if 'power' in kinds:
        wires = [g.wires for g in groups if g.wires]
        result.update(spans=sum(w['spans'] for w in wires), wires=sum(w['spans']*w['conductors'] for w in wires),
                      min_gap_m=min((w['gap_m'] for w in wires),default=None),
                      lane_gap_m=min((w['lane_gap_m'] for w in wires if w['lane_gap_m'] is not None),default=None))
    if bake:
        result['cells'] = encode(track,rows,forest) if rows else 0
    print(json.dumps(result,allow_nan=False),flush=True)


def run(args):
    import imported_track
    import landmarks
    import project
    for name in args.starter:
        if name=='shelf':
            from test_replay_cameras import route
            t = route(1700,bank=.006,verge=85.)
            t.key,t.info,t.metadata = 'lidar-111111111111',{},{}
            t.fit = dict(origin_ue_m=[0,0,0],rotation=np.eye(3).tolist())
            t.level = 'ContourLidar111111111111'
        else:
            t = project.track(imported_track.create_starter(name)['stage'])
        for forest in (False,True):
            for mode in args.mode:
                kinds = ['field'] if mode=='fields' else list(landmarks.TYPES[forest])
                if mode!='fields' and args.power:
                    kinds = [*kinds, 'power'] if args.power=='mix' else ['power']
                for seed in args.seed:
                    for group in ([[k] for k in kinds] if args.by_family else [kinds]):
                        check(name,t,forest,seed,mode,group,args.encode)
        project.track.cache_clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--starter',choices=[*STARTERS,'shelf'],nargs='+',default=['hafren-ridge'])
    parser.add_argument('--seed',type=int,nargs='+',default=[1])
    parser.add_argument('--mode',choices=['quiet','varied','fields'],nargs='+',default=['varied'])
    parser.add_argument('--by-family',action='store_true',help='Request a single family in each pass')
    parser.add_argument('--power',choices=['mix','only'],help='Include connected power lines in quiet or varied layouts')
    parser.add_argument('--encode',action='store_true',help='Fit and encode only the new groups in memory')
    args = parser.parse_args()
    if not os.environ.get('CONTOUR_GAME_ROOT'):
        parser.error('Set CONTOUR_GAME_ROOT to a prepared ACR installation for read-only mesh access.')
    with tempfile.TemporaryDirectory(prefix='contour-sites-') as tmp:
        root = Path(tmp)
        os.environ.update(LOCALAPPDATA=str(root/'profile'),CONTOUR_DATA=str(root/'authoring'),
                          ACR_STAGE_LAB=str(APP/'engine'),CONTOUR_BUNDLED_ENGINE='1')
        sys.path.insert(0,str(APP))
        run(args)


if __name__=='__main__':
    main()
