"""Experimental distant scenery placement using stock Greece mountain meshes."""
import math
import numpy as np
from horizon import PRESETS as SURROUNDS

PRESETS={
 'elatia_a':{'label':'Greece - Elatia mountains A','asset':'/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountA'},
 'elatia_b':{'label':'Greece - Elatia mountains B','asset':'/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountB'},
}

def validate_config(value):
    if value is None:return
    if isinstance(value,dict) and value.get('preset') in SURROUNDS:
        if set(value) <= {'preset', 'variation', 'lighting'}:
            if value.get('lighting', 'default') not in ('default', 'dynamic', 'soft'):
                raise ValueError('Unknown dune lighting mode.')
            if 'variation' in value and (value['preset'] != 'elatia_360'
                    or type(value['variation']) is not int or not 0 <= value['variation'] <= 7):
                raise ValueError('Choose one of the eight dune views.')
            return
        raise ValueError('Unknown 360° background setting.')
    if not isinstance(value,dict) or value.get('preset') not in PRESETS:raise ValueError('Unknown far-away scenery preset.')
    if value.get('side') not in ('left','right'):raise ValueError('Far-away scenery side must be left or right.')
    for field,lo,hi in [('distance_m',400,2500),('scale',.1,1),('station_fraction',0,1),('height_offset_m',-300,300)]:
        x=value.get(field)
        if not isinstance(x,(float,int)) or not math.isfinite(x) or not lo<=x<=hi:raise ValueError('Invalid far-away '+field)

def placement(t,value):
    validate_config(value)
    if value['preset'] in SURROUNDS:
        raise ValueError('360° backgrounds currently require an imported LiDAR track.')
    from assets import native_mesh
    p=PRESETS[value['preset']]['asset'];mesh=native_mesh(p);verts=mesh['vertices']/100
    low=verts.min(axis=0);high=verts.max(axis=0);centre=(low+high)/2
    station=float(t.station[-1])*value['station_fraction'];centres=np.asarray(t.road['centre']);rights=np.asarray(t.road['road_right'])
    road=np.array([np.interp(station,t.station,centres[:,i]) for i in range(3)])
    right=np.array([np.interp(station,t.station,rights[:,i]) for i in range(2)]);right/=np.linalg.norm(right)
    direction=right*(1 if value['side']=='right' else -1);tangent=np.array([direction[1],-direction[0]])
    axes=np.array([[tangent[0],tangent[1],0],[-tangent[1],tangent[0],0],[0,0,1]])
    anchor=road.copy();anchor[:2]+=direction*value['distance_m'];anchor[2]+=value['height_offset_m']
    # Anchor the bottom-centre of the actual mesh; its origin may lie kilometres away.
    centre[2]=low[2];position=anchor-centre@axes*value['scale']
    item=dict(id='contour-far-away',mesh=p,axes=axes.tolist(),position=position.tolist(),scale=value['scale'],station_m=station)
    return p,item
