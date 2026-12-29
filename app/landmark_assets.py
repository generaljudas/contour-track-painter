"""Supported single-mesh landmark pieces. Survey, footprint and pose units are metres."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
import math
import re

import numpy as np

from greece_soft_fill import WIDE_GRASS, STRAW, CLUMP
from ground_contact import FIELD_GRASS
from power_lines import DRY, WOODS, POLES

GREEK = '/Game/Props/GreeceBuildings/'
CABIN = '/Game/Props/AlsaceBuildings/FraSouBldCabinD/SM_FraSouBldCabinD'
HUT = '/Game/Props/MonteCarloBuildings/MonSisBldCabinA/SM_MonSisBldCabinA'
HOUSE = '/Game/Props/MonteCarloBuildings/MonSisBldResidentialL/SM_MonSisBldResidentialL'
RESIDENCE = GREEK+'GreLouBldResidentialB/SM_GreLouBldResidentialB'
APIARY = GREEK+'GreTarBldApiaryBuildingC/SM_GreTarBldApiaryBuildingC'
SHED = GREEK+'GreLouBldShedA/SM_GreLouBldShedA'
FARM = GREEK+'GreLouBldShedB/SM_GreLouBldShedB'
STORE = '/Game/Props/GreeceProps/GreElaShedA/SM_GreElaShedA'
BARN = '/Game/Props/GreeceProps/GreElaShedB/SM_GreElaShedB'
OUTBUILDING = GREEK+'GreTarBldApiaryBuildingB/SM_GreTarBldApiaryBuildingB'
YARDS = frozenset({STORE,BARN,SHED,FARM,OUTBUILDING,APIARY})
BUILDINGS = frozenset({CABIN,HUT,HOUSE,RESIDENCE,*YARDS})
PANEL = '/Game/Props/GreeceProps/GreElaModularSolarPlant/SM_GreElaModularSolarPlant'
LAMP = '/Game/Props/AlsaceProps/LightPoleD/SM_LightPoleD'
BALE = '/Game/Props/Misc/RoundHayBaleRlCay/SM_RoundHayBaleRlCay'
HAY = '/Game/Props/WalesProps/WalHafHaybaleA/SM_WalHafHaybaleA1'
LOGS = tuple('/Game/Props/Nature/WoodLog/SM_WoodLog'+letter for letter in 'GHIJK')
STUMP = '/Game/Props/Nature/TreeStumpRcrwm/SM_TreeStumpRcrwm'
WILD = '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01'
WIDE = '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01Wide'
COVER = frozenset({WILD,WIDE,WIDE_GRASS,CLUMP,FIELD_GRASS,STRAW})
TIMBER = frozenset((*LOGS,STUMP))
HARD = frozenset({*BUILDINGS,PANEL,LAMP,BALE,HAY,*TIMBER,*POLES})
# Generated logs have an end pivot near the axis. Set them slightly into their support
# plane. Other placements of these same meshes keep their historical authoring pose.
LIFT = {**{log: .186 for log in LOGS[:3]}, **{log: .203 for log in LOGS[3:]},
        STUMP: -.012, BALE: -.008, HAY: -.027}
TAG = '-site1-'
PREFIX = re.compile(r'^(?:welsh-forest-v2-(?:munster-)?|greece-soft-fill-v2-[is]-)site1-')


def generated(row):
    key = row.get('id')
    return isinstance(key,str) and TAG in key and bool(PREFIX.match(key))


def available(forest, *, power=False):
    extra = (WOODS if forest else DRY) if power else ()
    if forest:
        return {WILD,WIDE,CABIN,HUT,HOUSE,LAMP,HAY,*TIMBER,*extra}
    return {CLUMP,FIELD_GRASS,STRAW,WIDE_GRASS,RESIDENCE,*YARDS,PANEL,BALE,*extra}


_offline = ContextVar('landmark_footprints',default=None)


@contextmanager
def measured(shapes):
    """Use previously validated survey dimensions on this task only. Never fall back to the game."""
    data = {path:(pair,float(np.linalg.norm(np.maximum(abs(pair[0][:2]),abs(pair[1][:2])))))
            for path,pair in shapes.items()}
    marker = _offline.set(data)
    try:
        yield
    finally:
        _offline.reset(marker)


def bounds(path):
    data = _offline.get()
    return data[path][0] if data is not None else _native_bounds(path)


@lru_cache(512)
def _native_bounds(path):
    from native_foliage import mesh_corners
    xyz = mesh_corners(path)/100.
    if not np.isfinite(xyz).all():
        raise ValueError('No reliable footprint for '+path)
    return xyz.min(axis=0), xyz.max(axis=0)


def radius(path):
    data = _offline.get()
    return data[path][1] if data is not None else _native_radius(path)


@lru_cache(512)
def _native_radius(path):
    low,high = bounds(path)
    return float(np.linalg.norm(np.maximum(abs(low[:2]),abs(high[:2]))))


def manual_discs(rows, catalog):
    """Protect off-centre pivots and scaled meshes without changing the author's rows."""
    result = []
    for row in rows:
        path = row['asset']
        if path not in catalog:
            raise ValueError('Cannot check a hand-placed asset. Reopen the draft before using landmarks.')
        if catalog[path]['group']=='Terrain':
            reach = row['radius']
        else:
            reach = radius(path)*row['scale']
        result.append((row['x'],row['y'],max(1.,reach)))
    return np.asarray(result,dtype=float).reshape(-1,3)


def seated(ground, row, height):
    """Same rigid pose in preview and cook. Called for tagged timber and bales only."""
    from grass_alignment import axes
    a = axes(ground,row['x'],row['y'],height,row['angle'])
    return height+LIFT[row['asset']]*row['scale']/max(.5,a[2][2]), a


def local_xy(angle):
    c,s = math.cos(angle),math.sin(angle)
    return np.array([[c,s],[-s,c]])


def obstacles(item):
    """Cover actual rigid footprints with small discs for cameras, tape and the crowd."""
    lo,hi = bounds(item['asset'])
    lo,hi = lo[:2]*item['scale'],hi[:2]*item['scale']
    nx,ny = np.maximum(1,np.ceil((hi-lo)/2.75).astype(int))
    step = (hi-lo)/[nx,ny]
    midpoint = lo+(.5+np.indices((nx,ny)).reshape(2,-1).T)*step
    xy = midpoint@local_xy(item['angle'])+[item['x'],item['y']]
    reach = float(np.linalg.norm(step)*.5+.25)
    return [(float(x),float(y),reach) for x,y in xy]
