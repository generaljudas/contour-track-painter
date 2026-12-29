"""Compare landmark proposals on a clean survey. Only measure() needs a local ACR install."""
from copy import copy
from hashlib import sha256
import json
import math
from types import SimpleNamespace

import numpy as np

import landmark_assets as assets
import landmarks
import power_lines
from landmark_sites import Survey, route_key

FORMAT = 'contour-landmark-footprints/1'
STYLES = ('desert','forest','imperial','pavement')


def fingerprint(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def measure(*, power=False):
    """Local pivot-relative extents in metres, without vertices, materials or donor layouts."""
    from project import catalog, game
    installed = catalog()
    shapes = {}
    for path in sorted(assets.available(False,power=power)|assets.available(True,power=power)):
        if installed.get(path,{}).get('available',False):
            shapes[path] = [a.tolist() for a in assets.bounds(path)]
    result = dict(format=FORMAT,build=str(game().build),boxes=shapes)
    if power:
        result['sockets'] = {p:{n:v.tolist() for n,v in power_lines.local_sockets(p).items()}
                             for p in sorted(shapes.keys() & power_lines.POLES)}
    result['sha256'] = fingerprint(result)
    validate(result)
    return result


def validate(profile):
    if (not isinstance(profile,dict) or set(profile)-{'sockets'}!={'format','build','boxes','sha256'}
            or profile['format']!=FORMAT or not isinstance(profile['build'],str) or not profile['build']
            or not isinstance(profile['boxes'],dict) or not profile['boxes']
            or not profile['boxes'].keys()<=assets.available(False,power=True)|assets.available(True,power=True)):
        raise ValueError('Expected a measured Contour landmark profile.')
    if profile['sha256']!=fingerprint({k:v for k,v in profile.items() if k!='sha256'}):
        raise ValueError('Footprint data changed. Measure the local catalog again.')
    sockets = profile.get('sockets',{})
    if not isinstance(sockets,dict) or sockets.keys() != profile['boxes'].keys() & power_lines.POLES:
        raise ValueError('Expected socket positions for each power-line model.')
    for path,rows in sockets.items():
        power_lines.checked_sockets(path,rows)
    boxes = {}
    for key,values in profile['boxes'].items():
        box = np.asarray(values)
        if (box.dtype.kind not in 'fiu' or box.shape!=(2,3) or not np.isfinite(box).all()
                or np.max(abs(box.astype(float)))>200 or not (box[1]>box[0]).all()):
            raise ValueError('Invalid mesh dimensions for '+key)
        boxes[key] = box.astype(float)
    return boxes


def track_from_road(road):
    """A numeric track only. Loading this module cannot open an editor or a game catalog."""
    from scene import Ground
    if not isinstance(road,dict) or not all(k in road for k in
            ('centre','widths','station','road_right','terrain','driving_mesh')):
        raise ValueError('Expected a complete surveyed road.')
    xyz = np.asarray(road['centre'],dtype=float)
    width = np.asarray(road['widths'],dtype=float)
    station = np.asarray(road['station'],dtype=float)
    right = np.asarray(road['road_right'],dtype=float)
    if (station.ndim!=1 or len(station)<5 or xyz.shape!=(len(station),3)
            or right.shape not in ((len(station),2),(len(station),3))
            or width.shape!=station.shape or np.any((width<2)|(width>18))
            or not all(np.isfinite(a).all() for a in (xyz,width,station,right))
            or np.any(np.diff(station)<=0) or np.any(np.linalg.norm(np.diff(xyz[:,:2],axis=0),axis=1)>100.)
            or np.any(np.linalg.norm(right[:,:2],axis=1)<.5)
            or station[0]!=0 or station[-1]>100_000):
        raise ValueError('Invalid centreline, station or width samples.')
    terrain = road['terrain']
    if not isinstance(terrain,dict) or not terrain:
        raise ValueError('Landmarks require surveyed ground.')
    for section in [road['driving_mesh'],*terrain.values()]:
        if not isinstance(section,dict):
            raise ValueError('Expected a survey mesh.')
        xyz_mesh = np.asarray(section.get('vertices'),dtype=float)
        tri = np.asarray(section.get('triangles'))
        if (xyz_mesh.ndim!=2 or xyz_mesh.shape[1]!=3 or tri.ndim!=2 or tri.shape[1]!=3
                or tri.dtype.kind not in 'iu' or not len(tri) or not np.isfinite(xyz_mesh).all()
                or np.any(tri<0) or np.any(tri>=len(xyz_mesh))):
            raise ValueError('Invalid survey mesh.')
    return SimpleNamespace(road=road,points=xyz,width=width,station=station,ground=Ground(road))


class Study:
    """A reusable road index and measured catalog for many clean-painting proposals."""
    def __init__(self, road, profile, style, *, verge=None):
        if style not in STYLES:
            raise ValueError('Choose a supported survey style.')
        self.style = style
        self.forest = style in ('forest','pavement')
        if verge is None:
            verge = 0. if style=='pavement' else 1.2 if self.forest else 5.5
        if (type(verge) not in (float,int) or not math.isfinite(verge) or not 0<=verge<=12
                or (style=='pavement' and verge!=0)):
            raise ValueError('Invalid road extension for this landscape.')
        self.boxes = validate(profile)
        self.sockets = {p:power_lines.checked_sockets(p,s) for p,s in profile.get('sockets',{}).items()}
        self.library = assets.available(self.forest,power=True)&self.boxes.keys()
        track = track_from_road(road)
        self.survey = Survey(track,np.empty((0,3)),0,verge)
        self.survey_hash = fingerprint(road)
        self.profile_hash = profile['sha256']
        self.build = profile['build']

    def proposal(self, options):
        """Return a compact report. No vegetation pass, placement file or draft."""
        spec = landmarks.options(options,self.forest)
        if spec is None:
            raise ValueError('Choose a landmark mode and seed.')
        survey = copy(self.survey)
        survey.key = route_key(survey.track,spec['seed'])
        prefix = landmarks.prefix(self.forest,self.style=='pavement',self.style=='imperial',spec)
        requested = assets.available(self.forest,power='power' in spec['families'])
        if 'power' in spec['families']:
            if not self.sockets:
                raise ValueError('Measure this profile with --power to include support sockets.')
            # The driving surface and its index do not depend on the seed.
            survey.lane = self.survey.lane
        with assets.measured(self.boxes), power_lines.measured(self.sockets):
            groups,report = landmarks.plan(survey,spec,self.forest,self.library,lambda *_:None)
            rows,notes = landmarks.blend([],groups,prefix)
        for group,note in zip(groups,notes,strict=True):
            del note['cleared'],note['pinned']
            note.update(grade=group.site.grade,offset_m=group.site.offset,
                        models=[r['asset'].rsplit('/',1)[-1] for r in group.pieces])
        return dict(report,style=self.style,road_texture_width_m=survey.verge,
                    settings=spec,sites=notes,added=len(rows),
                    placement_digest=landmarks.placement_digest(rows),survey=self.survey_hash,
                    measured_build=self.build,profile=self.profile_hash,
                    missing=sorted(requested-self.library))
