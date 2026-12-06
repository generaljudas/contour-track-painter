"""Bake a local, metre-scaled terrain material from photo-scanned CC0 inputs."""
import hashlib
import json
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from host import LOCAL, ROOT


SOURCES = ROOT/'recipes/gold-hill-ground-materials.json'
SIZE = 4096
MATERIAL = 'MI_GoldHillGround'
MAPS = {'Diffuse':'BaseColor', 'nor_dx':'Normal', 'arm':'Packed'}
STATION = (156, 350)
REACH_M = 37


def paint(points, road, trees):
    """Find nearest points on the driven line and evaluate the three material weights."""
    station, offset, width = road.in_frame(points)
    distance = np.abs(offset)-width/2
    x, y = points.T
    variation = .6*np.sin(x*.42+y*.35) + .4*np.sin(x*.98-y*1.27)
    apron = .85 + .45*variation + .22*np.cos(station*.25)
    gravel = 1-smooth((distance-apron+0.6)/2.3)
    # An uneven verdant clearing borders the inside. Litter collects under tree groups.
    canopy = np.zeros(len(points))
    if trees is not None:
        separation = np.sqrt(((points[:,None,:]-trees)**2).sum(axis=2).min(axis=1))
        canopy = 1-smooth((separation-2)/7)
    litter = smooth(.09 + .58*canopy + .27*smooth(distance/12) + .19*variation)
    litter *= 1-gravel
    grass = 1-gravel-litter
    return np.column_stack((gravel,grass,litter)),station,distance


def smooth(t):
    t = np.clip(t,0,1)
    return t*t*(3-2*t)


class RoadFrame:
    def __init__(self,road,placement):
        station = np.asarray(road['station'])
        zone = (station>=STATION[0]-60) & (station<=STATION[1]+60)
        self.station = station[zone]
        self.width = np.asarray(road['widths'])[zone]
        self.rotation = np.asarray(placement['rotation'])
        self.origin = np.asarray(placement['origin_ue_m'])
        self.line = self.world(np.asarray(road['centre'])[zone])[:,:2]
        self.legs = np.diff(self.line,axis=0)
        self.length2 = np.einsum('ij,ij->i',self.legs,self.legs)

    def world(self,points):
        return np.asarray(points) @ self.rotation + self.origin

    def in_frame(self,xy):
        # Project against the adjacent segments of the four nearest stations.
        distances = ((xy[:,None,:]-self.line)**2).sum(axis=2)
        neighbours = np.argpartition(distances,3,axis=1)[:,:4]
        best = np.full(len(xy),np.inf)
        along = np.zeros(len(xy))
        lateral = np.zeros(len(xy))
        widths = np.zeros(len(xy))
        for nearest in neighbours.T:
            for side in (-1,0):
                i = np.clip(nearest+side,0,len(self.legs)-1)
                segment = self.legs[i]
                delta = xy-self.line[i]
                t = np.clip(np.einsum('ij,ij->i',delta,segment)/self.length2[i],0,1)
                distance = np.linalg.norm(delta-t[:,None]*segment,axis=1)
                update = distance<best
                j = i[update]
                f = t[update]
                along[update] = self.station[j]*(1-f)+self.station[j+1]*f
                widths[update] = self.width[j]*(1-f)+self.width[j+1]*f
                a,b = segment[update],delta[update]
                lateral[update] = distance[update]*np.sign(a[:,0]*b[:,1]-a[:,1]*b[:,0])
                best[update] = distance[update]
        return along,lateral,widths


def selected_faces(vertices,triangles,frame):
    nodes = vertices[triangles]
    centres = nodes.mean(axis=1)[:,:2]/100
    along,offset,width = np.concatenate(
        [np.stack(frame.in_frame(batch)) for batch in np.array_split(centres,1+len(centres)//2048)],
        axis=1)
    boundary = REACH_M+4*np.sin(along*.19)+2*np.cos(along*.48)
    return (along>=STATION[0]) & (along<STATION[1]) & (np.abs(offset)<boundary+width/2)


def load_materials():
    records = json.loads(SOURCES.read_text())
    loaded = []
    for slug in ('stony_dirt_path','sparse_grass','forrest_ground_01'):
        sources = records[slug]
        maps = {}
        for channel in MAPS:
            ref = sources['maps'][channel]
            path = LOCAL/'ground-materials'/ref['file']
            if path.exists():
                data = path.read_bytes()
            else:
                size = ref['bytes']
                if not 0<size<=2_500_000 or not ref['url'].startswith('https://dl.polyhaven.org/'):
                    raise ValueError('Unexpected texture download metadata')
                request = Request(ref['url'],headers={'User-Agent':'GoldHillStageBuilder/0.1 (CC0 materials)'})
                with urlopen(request,timeout=30) as stream:
                    data = stream.read(size+1)
                if len(data)!=size:
                    raise ValueError('Unexpected texture download size')
            if hashlib.sha256(data).hexdigest()!=ref['sha256']:
                raise ValueError('Ground texture hash differs from the pinned source: '+slug)
            if not path.exists():
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(data)
            with Image.open(path) as texture:
                array = np.asarray(texture.convert('RGB'))
            if array.shape!=(1024,1024,3):
                raise ValueError('Expected the pinned 1K maps')
            maps[channel] = array
        loaded.append((sources['scale_m'],maps))
    return loaded


def sample_texture(texture,u,v):
    """Wrapped bilinear sampling. The 1K source photos repeat at physical scale."""
    u,v = [np.mod(a,1)*texture.shape[0]-.5 for a in (u,v)]
    x = np.floor(u).astype(int)
    y = np.floor(v).astype(int)
    du,dv = (u-x)[:,None],(v-y)[:,None]
    n = texture.shape[0]
    result = ((1-du)*(1-dv)*texture[y%n,x%n]+du*(1-dv)*texture[y%n,(x+1)%n]
              +(1-du)*dv*texture[(y+1)%n,x%n]+du*dv*texture[(y+1)%n,(x+1)%n])
    return result.astype(np.float32)/255


def bake(bounds,frame,objects,out):
    material_tiles = load_materials()
    xy_trees = [o['position'] for o in objects if o['layer']=='canopy']
    trees = frame.world(xy_trees)[:,:2] if xy_trees else None
    lo,hi = np.asarray(bounds)
    xs = lo[0]+(np.arange(SIZE)+.5)/SIZE*(hi[0]-lo[0])
    ys = lo[1]+(np.arange(SIZE)+.5)/SIZE*(hi[1]-lo[1])
    # The broad composition needs metre-scale precision. The final texture still
    # samples photo detail independently at full resolution.
    grid = SIZE//8
    gx = lo[0]+(np.arange(grid)+.5)/grid*(hi[0]-lo[0])
    gy = lo[1]+(np.arange(grid)+.5)/grid*(hi[1]-lo[1])
    points = np.column_stack([a.ravel() for a in np.meshgrid(gx,gy)])
    def weight_channels(batch):
        cover,_,distance = paint(batch,frame,trees)
        edge = 1-smooth((distance-.08)/1.25)
        return np.column_stack((cover,edge))

    maps = np.concatenate([weight_channels(b) for b in np.array_split(points,128)])
    masks_4k = [Image.fromarray(w.reshape(grid,grid).astype(np.float32)).resize(
        (SIZE,SIZE),Image.Resampling.BILINEAR) for w in maps.T]
    pixels = {key:np.empty((SIZE,SIZE,3),np.uint8) for key in MAPS}
    for first in range(0,SIZE,32):
        x,y = np.meshgrid(xs,ys[first:first+32])
        xy = np.column_stack((x.ravel(),y.ravel()))
        local = [np.asarray(w.crop((0,first,SIZE,first+32))).reshape(-1,1) for w in masks_4k]
        values = {k:np.zeros((len(xy),3),np.float32) for k in MAPS}
        # Slight domain warping keeps short-range detail and breaks obvious repetition.
        u = xy[:,0]+.15*np.cos(xy[:,1]*.27)+.31*np.sin(xy[:,0]*.086)
        v = xy[:,1]+.17*np.sin(xy[:,0]*.31)+.28*np.cos(xy[:,1]*.11)
        for column,(period,maps) in enumerate(material_tiles):
            for k,texture in maps.items():
                sample = sample_texture(texture,u/period+column*.19,v/period)
                if k=='Diffuse':
                    sample **= 2.2
                values[k] += sample*local[column]
        base = values['Diffuse']
        macro = .94+.09*np.sin(xy[:,0]*.12+xy[:,1]*.054)+.07*np.cos(xy[:,1]*.29)
        # Gentle colour variation across the bank. Directional lighting stays dynamic.
        base *= macro[:,None]
        # Match the dry gravel value at the inner edge while leaving the stone
        # contrast readable. Fade within the shoulder before the vegetation.
        base *= 1+local[-1]*np.array([.52,.50,.47],dtype=np.float32)
        values['Diffuse'] = np.clip(base,0,1)**(1/2.2)
        normal = values['nor_dx']*2-1
        normal /= np.maximum(np.linalg.norm(normal,axis=1)[:,None],1e-5)
        values['nor_dx'] = .5+.5*normal
        values['arm'][:,2] = 0  # all three layers are dielectric
        for k,value in values.items():
            pixels[k][first:first+32] = np.uint8(np.clip(value,0,1).reshape(x.shape+(3,))*255+.5)
    images = {MAPS[k]:Image.fromarray(v) for k,v in pixels.items()}
    for k,image in images.items():
        image.save(out/(k+'.png'))
    return images
