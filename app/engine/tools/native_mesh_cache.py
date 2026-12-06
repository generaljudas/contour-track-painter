"""Content-addressed, build-aware cache for decoded native foliage meshes."""
import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np
from host import LOCAL,PIN,ROOT
from native_foliage_mesh import read_foliage

CACHE=LOCAL/'cache/native-mesh'

def read_cached(game,path):
    asset='acr/Content/'+path.removeprefix('/Game/')+'.uasset'
    raw=game.read(asset)
    decoder=(ROOT/'tools/native_foliage_mesh.py').read_bytes()
    key=hashlib.sha256(raw+hashlib.sha256(decoder).digest()+game.build.encode()+PIN.encode()+np.__version__.encode()).hexdigest()
    target=CACHE/(key+'.npz')
    if target.exists():
        with np.load(target,allow_pickle=False) as z:
            meta=json.loads(str(z['meta'].item()))
            if meta['path']!=path or meta['build']!=game.build:raise ValueError('Invalid mesh-cache identity')
            return dict(vertices=z['vertices'].copy(),normals=z['normals'].copy(),tangents=z['tangents'].copy(),
                        colors=z['colors'].copy(),uv=z['uv'].copy(),color_source=meta['color_source'],
                        sections=[dict(material=m,faces=z[f'faces_{i}'].copy()) for i,m in enumerate(meta['materials'])])
    class LocalSource:
        def read(self,name):
            return raw if name==asset else game.read(name)
    mesh=read_foliage(LocalSource(),path)
    meta=dict(path=path,build=game.build,color_source=mesh['color_source'],
              materials=[s['material'] for s in mesh['sections']])
    payload={k:mesh[k] for k in ('vertices','normals','tangents','colors','uv')}
    payload.update({f'faces_{i}':s['faces'] for i,s in enumerate(mesh['sections'])})
    payload['meta']=np.array(json.dumps(meta,separators=(',',':')))
    CACHE.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CACHE,delete=False,suffix='.npz') as handle:
        temp=Path(handle.name)
        try:np.savez(handle,**payload)
        except BaseException:
            temp.unlink(missing_ok=True);raise
    os.replace(temp,target)
    return mesh
