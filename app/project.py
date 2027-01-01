"""Read-only adapters for surveyed Elatia-style stages and the installed art catalog."""
import hashlib
import io
import json
import math
import os
import re
import struct
import sys
import shutil
from itertools import batched
from application import configure, install_decoder
configure()
from functools import lru_cache
from pathlib import Path

for command, relative in (("node","node/bin"),("git","native/git/cmd")):
    if not shutil.which(command):
        bundled=Path(sys.base_prefix).parent/relative
        if (bundled/(command+".exe")).is_file():
            os.environ["PATH"]=str(bundled)+os.pathsep+os.environ.get("PATH","")

import numpy as np
from scipy.spatial import cKDTree

APP = Path(__file__).resolve().parent
lab_setting = os.environ.get("ACR_STAGE_LAB")
if not lab_setting:
    raise RuntimeError("Set ACR_STAGE_LAB to the prepared authoring checkout. See docs/development.md; standalone dependencies are not packaged yet.")
LAB = Path(lab_setting)
TOOLS = LAB / "tools"
sys.path.insert(0, str(TOOLS))
from host import discover, StageFiles, REMIX
sys.path.insert(0, str(REMIX))
from stagegen.extract.iostore import GameFS
install_decoder()
from scene import Ground, fingerprint

STAGES = {
    "elatia": ("Switzerland Trail", "Elatia Study", "SwitzerlandTrailShrubland", "CreatorSwitzerlandShrubland"),
    "ajo": ("Ajo Mountain Drive", "Elatia Style", "AjoMountainDrive", "CreatorAjoElatia"),
}
from imported_track import is_imported, refresh as refresh_stages
if os.environ.get('CONTOUR_BUNDLED_ENGINE') == '1':
    STAGES = {}
refresh_stages(STAGES)
COLORS = {"Bushes":"#698947","Trees":"#2f6248","Grass":"#b6a35d","Terrain":"#bc9d77","Fences":"#9b7960",
          "Spectators":"#d67a49","Rocks":"#919995","Structures":"#a9846c","Props":"#749096"}
FEATURED = ["SM_Boxthorn02","SM_Boxthorn01","SM_Boxthorn03","SM_Olivetree01","SM_Blackpine01","SM_FieldGrass_01",
            "SM_GreLouFenceModularA","SM_spectator_01_Generated","MI_ElatiaGravel1RoadsideParent",
            "MI_ElatiaTerrainParent","SM_Stones_and_Pebbles_Pack_001","SM_Starwort_01","SM_GreElaBldShackA",
            "SM_GrassClump_01","MI_GreElaGravelScatter","SM_SpruceSweden07"]
LABELS = dict(zip(FEATURED, ["Green boxthorn","Upright boxthorn","Low boxthorn","Olive tree","Black pine","Field grass",
    "Timber fence","Spectator 01","Roadside gravel","Elatia soil","Loose stones","Starwort","Rural shack",
    "Grass clump","Gravel scatter","Norway spruce"]))

def read(path):
    return json.loads(path.read_bytes())

@lru_cache(1)
def game():
    # Stock resources only. Overlay resolution is handled explicitly by the cooker.
    build,paks=discover()
    g=StageFiles.__new__(StageFiles)
    g.build,g.paks,g.max_read_bytes=build,paks,192*1024**2
    g.fs=GameFS(str(paks),include_mods=False)
    g.index=g.fs.index
    if LAB == APP / 'engine':
        import stock_reader
        if stock_reader.available():
            g.block_decoder = stock_reader.decode_blocks
    return g

def category(path):
    s=path.lower(); name=s.rsplit("/",1)[-1]
    if name.startswith(("mi_","m_")): return "Terrain"
    if "spectator" in s or "/crowd/" in s: return "Spectators"
    if any(t in name for t in ("fence","guardrail","barrier","railing")): return "Fences"
    if any(t in s for t in ("boxthorn","bush","shrub","hedge","juniper")): return "Bushes"
    if "/trees/" in s: return "Trees"
    if any(t in s for t in ("groundcover","grass","flower","fern")): return "Grass"
    if any(t in s for t in ("rock","stone","boulder","gravelmound")): return "Rocks"
    if any(t in s for t in ("building","house","shack","church","barn")): return "Structures"
    return "Props"

def label(name):
    s=re.sub(r"^(SM|MI|M)_","",name).replace("_"," ")
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])"," ",s).strip()

def asset_available(asset):
    path = asset["path"]
    if path.startswith("/Game/Data/Crowd/") and "/Weights/" in path and path.endswith("_Weights"):
        return False
    name=(asset['name']+' '+asset['source']).casefold()
    return not any(word in name for word in ('caliper','alsace','bollene'))

@lru_cache(1)
def catalog():
    evidence_file=LAB/".local/reference-context/elatia-catalog.json"
    evidence={e["path"]:e for e in read(evidence_file)["assets"]} if evidence_file.is_file() else {}
    rows=[]
    for f in game().index:
        if not f.startswith("acr/Content/") or not f.endswith(".uasset"): continue
        path="/Game/"+f[12:-7]; name=path.rsplit("/",1)[-1]; low=path.lower()
        material=name.startswith(("MI_","M_")) and any(k in low for k in ("terrain","ground","gravel","road","rock","field","sand","dirt","asphalt","soil"))
        # These two verified ground-cover meshes have no SM_ prefix.
        fern = path in ("/Game/Foliage/GroundCover/Fern/Fern_01", "/Game/Foliage/GroundCover/Fern/Fern_02")
        if not (name.startswith("SM_") or fern or material): continue
        e=evidence.get(path,{})
        row=dict(path=path,name=LABELS.get(name,label(name)),group=category(path),featured=name in FEATURED and "/DestructibleTrees/" not in path,
                 bounds=e.get("bounds_m"),source=name,rank=FEATURED.index(name) if name in FEATURED else 100)
        row['available']=asset_available(row)
        rows.append(row)
    return {a["path"]:a for a in sorted(rows,key=lambda x:(not x["featured"],x["rank"],x["name"],x["path"]))}

class Track:
    def __init__(self,key):
        if is_imported(key):
            from imported_track import load
            load(self, key)
            return
        self.key=key
        name,style,folder,self.level=STAGES[key]
        self.folder=LAB/"out"/folder
        self.road=read(self.folder/"road.json")
        self.hash=fingerprint(self.road)
        if key=="elatia":
            scene=LAB/".local/iteration/elatia-light-remaining/authoring/scene.json"
        else:
            scene_setting=os.environ.get("ACR_AJO_GREEN_SCENE")
            if not scene_setting:
                raise RuntimeError("Set ACR_AJO_GREEN_SCENE to the matching Ajo authoring scene before opening this legacy stage.")
            scene=Path(scene_setting)
        self.scenery=read(scene if scene.is_file() else self.folder/"scene.json")
        if self.scenery["road_sha256"]!=self.hash: raise ValueError("Survey and scenery revisions differ.")
        instances=list(self.scenery["instances"])
        if key=="ajo" and scene.is_file():
            extra=self.folder/"edge-prototype/bushes.json"
            if extra.exists(): instances.extend(read(extra)["instances"])
        self.instances={p["id"]:p for p in instances}
        if len(instances)!=len(self.instances): raise ValueError("Duplicate baseline placement IDs.")
        self.revision=hashlib.sha256((self.hash+fingerprint(instances)).encode()).hexdigest()
        self.ground=Ground(self.road)
        self.points=np.asarray(self.road["centre"])
        self.index=cKDTree(self.points[:,:2])
        self.fit=read(self.folder/"placement.json")["placement"]
        self.station=np.asarray(self.road["station"])
        self.width=np.asarray(self.road["widths"])
        self.paths={k:v["path"] for k,v in self.scenery["assets"].items()}
        self.info=dict(key=key,name=name,style=style,revision=self.revision,length=float(self.station[-1]),
            road=np.round(np.column_stack((self.points,self.width,self.station)),3).tolist(),
            plants=[[p["id"],self.paths[p["mesh"]],round(p["position"][0],3),round(p["position"][1],3),
                     round(p["scale"],3),round(math.atan2(p["axes"][0][1],p["axes"][0][0]),4)] for p in instances])
        verts=[];faces=[];n=0
        for surface in self.road["terrain"].values():
            v=np.asarray(surface["vertices"],dtype="<f4")
            f=np.asarray(surface["triangles"],dtype="<u4")+n
            verts.append(v);faces.append(f);n+=len(v)
        fs=np.concatenate(faces);vs=np.concatenate(verts)
        self.geometry=struct.pack("<II",len(vs),len(fs))+vs.tobytes()+fs.tobytes()

    def anchor(self,x,y):
        q=np.array([x,y]);_,nearest=self.index.query(q,k=8)
        i=np.unique(np.clip(np.r_[nearest,nearest-1],0,len(self.points)-2))
        starts=self.points[i,:2];d=self.points[i+1,:2]-starts
        t=np.clip(np.sum((q-starts)*d,axis=1)/np.sum(d*d,axis=1),0,1)
        delta=q-(starts+t[:,None]*d);dist=np.linalg.norm(delta,axis=1);j=dist.argmin()
        h=i[j];u=t[j];s=self.station[h]+u*(self.station[h+1]-self.station[h])
        width=self.width[i]+t*(self.width[i+1]-self.width[i])
        offset=float(np.sign(np.dot(delta[j],self.road["road_right"][h]))*dist[j])
        hit=self.ground.sample(x,y)
        return float(s),offset,float(np.min(dist-width/2)),hit

    def _road_projections(self, points):
        """Batch the same segment search used by Track.anchor."""
        xy = np.asarray(points, dtype=float)
        _, nearest = self.index.query(xy, k=8)
        # Scalar anchor uses sorted unique indices. Repeated candidates have
        # identical distance and width, so sorting suffices to preserve ties.
        segments = np.sort(np.clip(np.concatenate((nearest, nearest-1), axis=1),
                                   0, len(self.points)-2), axis=1)
        a = self.points[segments, :2]
        v = self.points[segments+1, :2]-a
        fraction = np.clip(np.sum((xy[:, None]-a)*v, axis=2)/np.sum(v*v, axis=2), 0., 1.)
        delta = xy[:, None]-(a+fraction[:, :, None]*v)
        distances = np.linalg.norm(delta, axis=2)
        row = np.arange(len(xy))
        column = distances.argmin(axis=1)
        best = segments[row, column]
        along = fraction[row, column]
        station = self.station[best]+along*(self.station[best+1]-self.station[best])
        width = self.width[segments]+fraction*(self.width[segments+1]-self.width[segments])
        normal = np.asarray(self.road['road_right'])[best]
        closest_delta = delta[row, column]
        terms = closest_delta*normal
        dot = np.sum(terms, axis=1)
        # Match the scalar dot product near zero, where rounding could flip a sign.
        scale = np.abs(terms).sum(axis=1)
        uncertain = np.flatnonzero((scale > 0.) & (np.abs(dot) <= np.finfo(float).eps*scale))
        for index in uncertain:
            dot[index] = np.dot(closest_delta[index], normal[index])
        offset = np.sign(dot)*distances[row, column]
        clearance = (distances-width*.5).min(axis=1)
        return np.column_stack((station, offset, clearance))

# Set only inside the isolated build worker. The editor keeps independent
# survey identities and all earlier road revisions remain loadable.
_build_route = None


def bind_sketch_build(author, destination):
    from copy import copy
    global _build_route
    source = track(author)
    route = copy(source)
    route.author_key = author
    route.key = destination
    route.level = 'ContourLidar'+destination[6:]
    route.info = dict(source.info, key=destination)
    route.metadata = dict(source.metadata, key=destination, level=route.level)
    route.scenery = dict(source.scenery, stage=destination)
    track.cache_clear()
    _build_route = route


@lru_cache(8)
def track(key):
    if _build_route is not None and key == _build_route.key:
        return _build_route
    if key not in STAGES:refresh_stages(STAGES)
    if key not in STAGES: raise ValueError("Unknown stage.")
    return Track(key)

def blank(key):
    route = track(key)
    doc = dict(format="elatia-painter/1",stage=key,revision=route.revision,added=[],removed=[])
    if is_imported(key):
        from horizon import GREECE_PRESET
        doc['far_away'] = {'preset': GREECE_PRESET}
        if route.info.get('supports_dressing'):
            from stage_dressing import defaults
            doc['stage_dressing'] = defaults()
        if 'default_road_texture_width_m' in route.metadata:
            doc['road_texture_width_m'] = route.metadata['default_road_texture_width_m']
    return doc

def validate_pavement(doc):
    """Keep the optional surface flag out of older and gravel paintings."""
    if 'pavement' not in doc:
        return
    from application import require_forest_pavement
    require_forest_pavement()
    from horizon import FOREST_PRESET
    if (doc['pavement'] is not True or not is_imported(doc.get('stage'))
            or doc.get('far_away') != {'preset': FOREST_PRESET}
            or type(doc.get('road_texture_width_m')) not in (int, float)
            or doc['road_texture_width_m'] != 0):
        raise ValueError('Forest Pavement requires a full forest route with zero extra gravel width.')


def validate(doc):
    if not isinstance(doc,dict) or doc.get("format")!="elatia-painter/1":raise ValueError("This file is not a recognized Contour painting.")
    from far_away import validate_config
    validate_config(doc.get('far_away'))
    from road_appearance import validate_width
    validate_width(doc.get('road_texture_width_m'))
    validate_pavement(doc)
    t=track(doc["stage"])
    if 'draft_camber' in doc:
        from camber import draft_gates
        from camber_geometry import profile
        gates = draft_gates(t, doc)
        profile(t.station, doc['draft_camber'], gates)
    if doc.get('pavement') and (t.info.get('test_window') or doc.get('test_window')):
        raise ValueError('Forest Pavement requires a full route.')
    if 'pace_note_edits' in doc:
        from pace_note_edits import for_project
        for_project(doc, t)
    if doc.get('stage_dressing') is not None:
        from stage_dressing import validate as validate_dressing
        validate_dressing(doc['stage_dressing'])
        if not is_imported(t.key) or not t.info.get('supports_dressing') or doc.get('test_window'):
            raise ValueError('Stage dressing requires a full LiDAR route with standard timing.')
    if 'loading_photo' in doc:
        from loading_photo import validate as validate_photo
        if not is_imported(t.key):
            raise ValueError('Loading photos require a LiDAR track.')
        validate_photo(doc['loading_photo'])
    from horizon import PRESETS as SURROUNDS
    if is_imported(t.key) and doc.get('far_away') and doc['far_away']['preset'] not in SURROUNDS:
        raise ValueError('Far away scenery is not available in the LiDAR alpha yet.')
    if not is_imported(t.key) and (doc.get('far_away') or {}).get('preset') in SURROUNDS:
        raise ValueError('360° backgrounds currently require an imported LiDAR track.')
    if doc.get("revision")!=t.revision:raise ValueError("This project uses a different baseline scene.")
    add,remove=doc["added"],doc["removed"]
    if not isinstance(add,list) or not isinstance(remove,list):raise ValueError("Project is malformed.")
    if len(set(remove))!=len(remove) or any(i not in t.instances for i in remove):raise ValueError("Unknown or duplicate baseline IDs.")
    ids=set()
    for p in add:
        if p["asset"] not in catalog() or not isinstance(p["id"],str) or not 1<=len(p["id"])<=100 or p["id"] in ids or p["id"] in t.instances:
            raise ValueError("Invalid asset or duplicate placement.")
        ids.add(p["id"])
        for k,lo,hi in [("x",-100000,100000),("y",-100000,100000),("angle",-10000,10000),("scale",.05,10),("radius",.1,120)]:
            if not isinstance(p[k],(int,float)) or not lo<=p[k]<=hi: raise ValueError("Invalid placement "+k)
        window=t.info.get('test_window')
        if window:
            station=t.anchor(p['x'],p['y'])[0]
            if not window['from_m'] <= station <= window['to_m']:
                raise ValueError('Paint inside the highlighted 20-yard test area.')
    return t

class PlacementError(ValueError):
    def __init__(self, issue):
        super().__init__(issue)
        self.issue = issue

    def __str__(self):
        issue = self.issue
        reason = ('is inside the driving lane' if issue['reason'] == 'road'
                  else 'has no surveyed ground under it')
        return f"{issue['asset_name']} {reason} at {issue['station_m'] / 1000:.2f} km."


def locate_placements(stage, placements):
    return _locate_placements(track(stage), placements)


def _locate_placements(t, placements):
    from landmark_assets import LIFT, generated, seated
    from grass_alignment import SLOPE_ALIGNED_MESHES, axes as grass_axes
    from fence_orientation import X_AXIS_FENCES
    from hafren_dressing import poses
    library = catalog()
    dressing = poses(t)
    for batch in batched(placements, 4096):
        fitted = [dressing.get(p['id']) for p in batch]
        overrides = [
            record if record and all(p[k] == record['placement'][k]
                                     for k in ('asset', 'x', 'y', 'angle', 'scale')) else None
            for p, record in zip(batch, fitted, strict=True)
        ]
        pending = [(p['x'], p['y']) for p, record in zip(batch, overrides, strict=True) if not record]
        if isinstance(t, Track) and len(pending) >= 16:
            projections = t._road_projections(pending)
            located = ((float(s), float(offset), float(clear), t.ground.sample(x, y))
                       for (s, offset, clear), (x, y) in zip(projections, pending, strict=True))
        else:
            located = (t.anchor(x, y) for x, y in pending)
        for p, fitted in zip(batch, overrides, strict=True):
            if fitted:
                yield fitted['station_m'], fitted['right_m'], 0., fitted['position'][2], fitted['axes']
                continue
            asset = library[p["asset"]]
            x, y = p["x"], p["y"]
            s, offset, clear, hit = next(located)
            if not hit or clear < 0:
                yield PlacementError(dict(id=p['id'], asset_name=asset['name'], x=x, y=y,
                                          station_m=s, reason='road' if clear < 0 else 'ground',
                                          can_omit=is_imported(t.key) and not p['id'].startswith('event-')))
                continue
            if asset["group"] == "Terrain":
                yield s, offset, clear, hit[0], None
                continue
            if p['asset'] in LIFT and generated(p):
                z,axes = seated(t.ground,p,hit[0])
                yield s, offset, clear, z, axes
                continue
            # The fence glyph is long along local Y; these stock meshes are long along X.
            a=p["angle"] + (math.pi/2 if p["asset"] in X_AXIS_FENCES else 0);c,b=math.cos(a),math.sin(a)
            axes=grass_axes(t.ground,x,y,hit[0],a) if p["asset"] in SLOPE_ALIGNED_MESHES else [[c,b,0],[-b,c,0],[0,0,1]]
            yield s, offset, clear, hit[0], axes


def scene_export(doc, *, locate=None, omit_unplaceable=False):
    t=validate(doc); removed=set(doc["removed"]);sc=t.scenery
    assets=dict(sc["assets"]); items=[p for i,p in t.instances.items() if i not in removed]
    terrain=[]; omitted=[]
    locations = locate(doc["stage"], doc["added"]) if locate else _locate_placements(t, doc["added"])
    for p, location in zip(doc["added"], locations, strict=True):
        if isinstance(location, PlacementError):
            if not omit_unplaceable or not location.issue['can_omit']:
                raise location
            omitted.append(p['id'])
            continue
        s, offset, clear, height, axes = location
        asset=catalog()[p["asset"]]
        if asset["group"]=="Terrain":
            terrain.append(dict(p,station_m=s));continue
        key=asset["source"]
        if key in assets and assets[key]["path"]!=p["asset"]: key=p["asset"]
        assets.setdefault(key,dict(path=p["asset"]))
        items.append(dict(id=p["id"],mesh=key,section=int(s//200),layer=asset["group"].lower(),station_m=s,
            offset_m=offset,road_clearance_m=clear,position=[p["x"],p["y"],height],axes=axes,scale=p["scale"]))
    result = dict(sc,assets=assets,instances=items,terrain_paint=terrain,far_away=doc.get('far_away'),
                  road_texture_width_m=doc.get('road_texture_width_m'))
    if doc.get('pavement'):
        result['pavement'] = True
    if omitted:
        result['omitted_placement_ids'] = omitted
    return result

