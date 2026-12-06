"""Repeatable offline driver-height contact sheets with simple diffuse shading."""
from collections import Counter
import json
import math
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scene import layers, scatter

COLORS={'road':(157,137,112),'shoulder':(147,131,106),'ditch':(110,111,75),'verge':(126,133,89),
        'woodland':(116,127,84),'ridge':(109,123,85),'bark':(100,79,58),'needles':(57,88,66),
        'heath':(95,119,72),'slate':(118,119,111),'backdrop':(126,133,89)}
W,H=360,200
STATIONS=(12,58,98,151)


def camera(road,s):
    line=np.asarray(road['centre'])
    def at(d):
        return np.array([np.interp(d,road['station'],v) for v in line.T])
    eye=at(s)+[0,0,1.25]
    forward=at(s+9)+[0,0,1.1]-eye
    forward/=np.linalg.norm(forward)
    right=np.cross([0,0,1],forward)
    right/=np.linalg.norm(right)
    up=np.cross(forward,right)
    return eye,np.array([right,up,forward]).T


def triangles(road,objects):
    pts=[]; colors=[]
    for name,m in layers(road,objects):
        t=np.asarray(m['vertices'])[m['triangles']]
        pts.append(t)
        color = (77,77,74) if name=='road' and road['surface']=='asphalt' else COLORS[name]
        colors.extend([color]*len(t))
    return np.concatenate(pts),np.asarray(colors)


def view(geometry,road,s,overcast):
    pts,colors=geometry
    eye,axes=camera(road,s)
    cam=(pts-eye)@axes
    norm=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
    norm/=np.maximum(1e-8,np.linalg.norm(norm,axis=1))[:,None]
    sun=np.array([-.42,-.55,.72])
    lit=(0.83+0.16*np.maximum(0,norm@sun)) if overcast else (0.58+0.49*np.maximum(0,norm@sun))
    rgb=np.uint8(np.clip(colors*lit[:,None],0,255))
    sky=(181,192,192) if overcast else (171,198,212)
    focal=W/(2*math.tan(math.radians(72)/2))
    records=np.column_stack((cam.reshape(-1,9),rgb)).astype('<f4')
    raw=subprocess.run(['node',str(Path(__file__).with_name('raster.mjs')),*map(str,(W,H,focal,*sky))],
                       input=records.tobytes(),stdout=subprocess.PIPE,check=True).stdout
    return Image.frombytes('RGB',(W,H),raw)


def review(road,env,placements,out,stations=STATIONS):
    out.mkdir(parents=True,exist_ok=True)
    alt={**env,'seed':env['seed']+1}
    variants=[('Bare road',[]),(f'Seed {env["seed"]}',placements),
              (f'Seed {alt["seed"]}',scatter(road,alt,placements))]
    scenes=[triangles(road,v) for _,v in variants]
    for overcast in (False,True):
        label='overcast' if overcast else 'sun'
        panel=Image.new('RGB',(len(stations)*W,3*(H+26)+30),'#f2efe9')
        draw=ImageDraw.Draw(panel)
        font=ImageFont.load_default(size=15)
        draw.text((9,6),f'Driver eye 1.25 m    /    Horizontal FOV 72°    /    {label}    /    Offline geometry preview',fill='#263a39',font=font)
        for r,((name,objects),geometry) in enumerate(zip(variants,scenes)):
            top=30+r*(H+26)
            for col,s in enumerate(stations):
                panel.paste(view(geometry,road,s,overcast),(col*W,top+26))
                draw.text((col*W+9,top+5),f'{name}   ·   {s} m',fill='#263a39',font=font)
        panel.save(out/f'driver-{label}.jpg',quality=92)
    report={'camera_height_m':1.25,'stations_m':stations,'fov_deg':72,
            'rows':[{ 'name':name,'counts':dict(Counter(p['layer'] for p in v))} for name,v in variants]}
    (out/'views.json').write_text(json.dumps(report,indent=2))
    print(out/'driver-sun.jpg')
