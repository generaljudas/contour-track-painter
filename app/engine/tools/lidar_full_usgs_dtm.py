"""Small native-resolution window reader for the USGS 2020 Colorado 1 m lidar terrain product."""
import hashlib
import io
import math
import time
import urllib.error
import urllib.request
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, TiffImagePlugin
import lidar_gravel as survey


BASE='https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/CO_DRCOG_2020_B20/TIFF/'
CACHE=survey.CACHE/'usgs-1m'


def utm13(mercator):
    """Transverse Mercator on GRS80, UTM zone 13. NAD83/WGS84 geographic offset assumed zero."""
    R=6378137.
    e2=0.00669438002290
    ep=e2/(1-e2)
    lon=mercator[...,0]/R
    lat=np.arctan(np.sinh(mercator[...,1]/R))
    sin,cos,tan=np.sin(lat),np.cos(lat),np.tan(lat)
    n=R/np.sqrt(1-e2*sin**2)
    t=tan**2
    c=ep*cos**2
    a=cos*(lon-math.radians(-105.))
    mer=R*((1-e2/4-3*e2**2/64-5*e2**3/256)*lat-(3*e2/8+3*e2**2/32+45*e2**3/1024)*np.sin(2*lat)
           +(15*e2**2/256+45*e2**3/1024)*np.sin(4*lat)-35*e2**3/3072*np.sin(6*lat))
    x=.9996*n*(a+(1-t+c)*a**3/6+(5-18*t+t**2+72*c-58*ep)*a**5/120)+500000
    y=.9996*(mer+n*tan*(a**2/2+(5-t+9*c+4*c**2)*a**4/24+(61-58*t+t**2+600*c-330*ep)*a**6/720))
    return np.stack((x,y),axis=-1)


def partial(key,start,size):
    name=f'USGS_1M_13_{key}_CO_DRCOG_2020_B20.tif'
    path=CACHE/key/f'{start}-{size}.bin'
    if not path.exists():
        request=urllib.request.Request(BASE+name,headers={'Range':f'bytes={start}-{start+size-1}'})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request,timeout=25) as response:
                    expect=f'bytes {start}-{start+size-1}/'
                    if response.status!=206 or not response.headers.get('Content-Range','').startswith(expect):
                        raise ValueError('USGS TIFF range request was not honored')
                    data=response.read(size+1)
                break
            except (urllib.error.URLError,ConnectionError,TimeoutError):
                if attempt==2:
                    raise
                time.sleep(attempt+1)
        if len(data)!=size:
            raise ValueError('Truncated USGS TIFF range')
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    if path.stat().st_size!=size:
        raise ValueError('Cached USGS TIFF range has the wrong length')
    return path.read_bytes()


def header(key):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(partial(key,0,16384))) as im:
            tags=dict(im.tag_v2)
    if (tags[259],tags[317],tags[322],tags[323],tags[33550][:2])!=(5,3,512,512,(1.,1.)) or 26913 not in tags[34735]:
        raise ValueError('Unexpected USGS TIFF projection or layout')
    return tags


def block(key,offset,size):
    data=partial(key,offset,size)
    directory=TiffImagePlugin.ImageFileDirectory_v2()
    for tag,val in {256:512,257:512,258:(32,),259:5,262:1,273:(0,),277:1,278:512,279:(size,),317:3,339:(3,)}.items():
        directory[tag]=val
    # Pillow relocates strip offsets relative to the end of the emitted IFD.
    blob=b'II*\x00\x08\x00\x00\x00'+directory.tobytes(8)+data
    with Image.open(io.BytesIO(blob)) as im:
        arr=np.asarray(im).astype('f4')
    return arr,hashlib.sha256(data).hexdigest()


class Corridor:
    def __init__(self,line,scales,*,margin_m=24):
        self.origin=line[0]
        self.scales=scales
        xy=utm13(line)
        # The margin includes lateral fitting, the verge and bilinear neighbours.
        route=np.vstack([xy+[i,j] for i in (-margin_m,0,margin_m) for j in (-margin_m,0,margin_m)])
        self.tags={}
        self.ranges={}
        self.arrays={}
        self.hashes={}
        for a,b in set(zip(np.floor_divide(route[:,0],10000).astype(int),np.ceil(route[:,1]/10000).astype(int))):
            key=f'x{a}y{b}'
            tags=self.tags[key]=header(key)
            inside=(np.floor_divide(route[:,0],10000)==a)&(np.ceil(route[:,1]/10000)==b)
            e,n=tags[33922][3:5]
            col=np.floor((route[inside,0]-e)/512).astype(int)
            row=np.floor((n-route[inside,1])/512).astype(int)
            for i in set(row*((tags[256]+511)//512)+col):
                self.ranges[key,int(i)]=(tags[324][i],tags[325][i])

    def records(self):
        return [dict(url=BASE+f'USGS_1M_13_{key}_CO_DRCOG_2020_B20.tif',offset=offset,size=size,
                     sha256=self.hashes[key,i]) for (key,i),(offset,size) in sorted(self.ranges.items())]

    def price(self):
        return sum(size for (key,i),(offset,size) in self.ranges.items() if not (CACHE/key/f'{offset}-{size}.bin').exists())

    def read(self):
        def load(entry):
            (key,i),(offset,size)=entry
            arr,digest=block(key,offset,size)
            return (key,i),arr,digest
        with ThreadPoolExecutor(4) as pool:
            for k,arr,digest in pool.map(load,self.ranges.items()):
                self.arrays[k]=arr
                self.hashes[k]=digest

    def heights(self,local_xy):
        flat=local_xy.reshape(-1,2)
        proj=utm13(self.origin+flat[:,::-1]/self.scales)
        ix=np.floor_divide(proj[:,0],10000).astype(int)
        iy=np.ceil(proj[:,1]/10000).astype(int)
        result=np.empty(len(flat))
        for a,b in set(zip(ix,iy)):
            key=f'x{a}y{b}'
            tags=self.tags[key]
            use=(ix==a)&(iy==b)
            e,n=tags[33922][3:5]
            u=proj[use,0]-e-.5
            v=n-proj[use,1]-.5
            col=np.floor(u).astype(int)
            row=np.floor(v).astype(int)
            u-=col
            v-=row
            z=np.zeros_like(u)
            for dc,dr,w in ((0,0,(1-u)*(1-v)),(1,0,u*(1-v)),(0,1,(1-u)*v),(1,1,u*v)):
                c=col+dc
                r=row+dr
                indices=(r//512)*((tags[256]+511)//512)+c//512
                for i in np.unique(indices):
                    mask=indices==i
                    vals=self.arrays[key,int(i)][r[mask]%512,c[mask]%512]
                    if np.any(~np.isfinite(vals)) or np.any(vals<2000) or np.any(vals>4000):
                        raise ValueError('Missing USGS native-resolution terrain support in the corridor')
                    z[mask]+=vals*w[mask]
            result[use]=z
        return result.reshape(local_xy.shape[:-1])
