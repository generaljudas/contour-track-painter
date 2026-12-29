"""Read-only Steam probe. Generate synthetic Contour cells entirely in a temporary workspace."""
from collections import Counter
from pathlib import Path
import argparse
import json
import os
import struct
import sys
import tempfile

import numpy as np

APP = Path(__file__).resolve().parents[1]/'app'
LEVEL = 'ContourLidar000000000001'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plants(n):
    rng=np.random.default_rng(13*n)
    angle=rng.random(n)*2*np.pi
    xyz=(rng.random((n,3))-.5)*[90,85,28]
    if n>1:
        xyz[-1]=[235,-130,35]
    return [dict(id=str(i),position=p.tolist(),
                 axes=[[np.cos(a),np.sin(a),0],[-np.sin(a),np.cos(a),0],[0,0,1]],scale=float(z))
            for i,(a,p,z) in enumerate(zip(angle,xyz,.35+rng.random(n)*1.9))]


def inspect(raw, corners, expected, stats, *, identity=True, old=False):
    """Read each property, follow the serialized order and compare transformed corners directly."""
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.build.foliage import find_instances, _cluster_tree
    pk=Package(raw)
    body=pk.export_bytes(pk.exports[1])
    reader=Reader(body)
    fields,_=reader.header_full()
    require(fields[:6]==[2,3,4,9,10,15], 'Missing instance properties')
    n=reader.u32()
    order=struct.unpack('<%di'%n,reader.raw(n*4))
    require(reader.u32()==n,'Built instance count')
    component=np.frombuffer(reader.raw(48),'<f8').reshape(2,3)
    require(reader.u8()==1 and reader.header()==[0,1,2],'Cached box')
    cache=bytes(reader.raw(56))
    require(reader.u32()==n,'Rendered instance count')
    reader.raw(4)
    for i in fields[6:]:
        if i==26:
            break
        require(i in (18,20,21),'Unknown distance field')
        reader.raw(4)
    require(reader.u32()==n,'Reorder count')
    inverse=struct.unpack('<%di'%n,reader.raw(n*4))
    require(sorted(order)==list(range(n)) and all(inverse[slot]==i for i,slot in enumerate(order)),'Broken map')
    if identity:
        require(order==tuple(range(n)),'Unexpected permutation')
    off,size=find_instances(body)
    require(n==size,'Matrix count')
    mats=np.frombuffer(body,'<f8',16*n,off).reshape(n,4,4)
    alive=np.any(mats[:,:3,:3],axis=(1,2))
    require(alive.sum()==expected,'Active placement count')
    cloud=np.array([corners@m[:3,:3]+m[3,:3] for m in mats])
    require(np.all(cloud>=component[0]-1e-7) and np.all(cloud<=component[1]+1e-7),
            'A transformed corner escaped the component')
    start,total=_cluster_tree(body,off+128*n,n)
    reached=Counter()
    misses=0
    for j in range(total):
        pos=start+j*64
        first,last=struct.unpack_from('<ii',body,pos+32)
        lo=np.array(struct.unpack_from('<3f',body,pos))
        hi=np.array(struct.unpack_from('<3f',body,pos+16))
        rows=list(order[first:last+1])
        affected=cloud[rows]
        outside=np.any((affected<lo)|(affected>hi),axis=(1,2))
        if not old:
            require(not outside.any(),f'Corner escaped node {j} by {max((lo-affected).max(),(affected-hi).max())} cm')
        if struct.unpack_from('<i',body,pos+12)[0]==-1:
            reached.update(rows)
            if old:
                misses+=int(np.sum(alive[rows] & np.any((affected<lo-.1)|(affected>hi+.1),axis=(1,2))))
        if not old:
            stats['nodes']+=1
            stats['corner_checks']+=8*len(rows)
    require(reached==Counter(range(n)),'Leaf coverage')
    if old:
        stats['prior_leaf_misses']+=misses
    else:
        stats['packages_checked']+=1
    return mats,cache


class Bank:
    def offsets(self, xyz):
        return .03*np.sin(np.asarray(xyz)[:,0])+.018


def check_cache(args, options, poses, stats):
    """Check source bounds through a delete and a camber copy, with a forced root rotation."""
    from unittest.mock import patch

    from camber_scenery import dress, foliage
    from incremental_paint import patch_cell
    from mesh_bounds import envelope
    from native_foliage import encode
    from stagegen.extract.zen import Package

    n, mesh = len(args[0]), args[-1]
    shape = envelope(mesh)
    require(shape.payload is not None, 'Unrecognised sample mesh')
    raw, rec = encode(*args, mesh_cache=True, **options)
    rec.update(mesh=mesh, placement_ids=[str(i) for i in range(n)])
    remove, _ = patch_cell(raw, rec, [str(n//2)])
    checks = Counter()
    for sample, expected in ((raw, n), (remove, n-1), (dress(remove, Bank(), Counter()), n-1)):
        actual, saved = inspect(sample, shape.corners, expected, checks)
        require(saved == shape.payload, 'Changed source cache after edit')
        if sample is raw:
            require(np.array_equal(poses, actual), 'Changed poses for mesh cache')

    def rotate(ground, shape, matrices, positions, active, dz, counts):
        matrices[active, :3, :3] = matrices[active, :3, :3] @ np.array([[1,0,0],[0,0,-1],[0,1,0]])

    pk = Package(raw)
    entry = pk.exports[1]
    with patch('camber_scenery.fit_roots', rotate):
        body = foliage(pk.export_bytes(entry), Bank(), Counter(), object(), mesh)
    changed = bytearray(raw)
    changed[entry.data_offset:entry.data_offset+len(body)] = body
    _, saved = inspect(bytes(changed), shape.corners, n, checks)
    require(saved == shape.payload, 'Changed source cache on root rotation')
    stats['cache_cases'] += 1
    stats['cache_corner_checks'] += checks['corner_checks']


def probe(root,pak):
    import project
    import native_foliage as nf
    from camber_scenery import dress
    from incremental_paint import patch_cell
    from stagegen.build import container_header as headers
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn, container_header_chunk_id, write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    from new_stage_cook import _shader_maps
    require(project.game().build=='26756580','This probe expects ACR build 26756580')
    cases=[
        ('SM_Boxthorn03',False,{}),('SM_FieldGrass_02',False,dict(greece=True)),
        ('SM_WoodLogF',False,{}),('SM_HighGrass_01',False,dict(greece=True)),
        ('SM_SpruceWales02',True,dict(forest=True,distant=True)),
        ('SM_WildGrass01',True,dict(forest=True)),('SM_Boxthorn03',True,dict(greece=True))]
    fit=dict(origin_ue_m=[-4912.74,4155.9,503.24],rotation=np.eye(3))
    stats=Counter()
    payload={}
    for name,dense,opts in cases:
        path,=[p for p in project.catalog() if p.endswith('/'+name) and 'Destructible' not in p]
        corners=nf.mesh_corners(path)
        for n in ((1,17,56,57,112,113,224) if dense else (1,17,56)):
            args=plants(n),fit,LEVEL,len(payload),path
            raw,rec=nf.encode(*args,dense=dense,**opts)
            prior,_=nf.encode(*args,dense=dense,legacy_order=True,**opts)
            require(len(raw)==len(prior),'Unexpected package resize')
            payload['acr/Content/Levels/'+LEVEL+'/_Generated_/'+rec['copy_id']+'.umap']=(raw,corners,n)
            frozen,template=inspect(prior,corners,n,stats,identity=dense,old=True)
            actual,cache=inspect(raw,corners,n,stats)
            require(template==cache,'Changed the independent mesh cache')
            require(np.array_equal(frozen,actual),'Matrix order changed')
            check_cache(args, {'dense': dense, **opts}, actual, stats)
            rec.update(mesh=path,placement_ids=[str(i) for i in range(n)])
            delete=[str(n//2)]
            patch,updated=patch_cell(raw,rec,delete)
            live,_=inspect(patch,corners,n-1,stats)
            require(len(updated['placement_ids'])==n-1 and not live[n//2,:3,:3].any(),'Stale deletion map')
            for variant,sample,expected,aligned in (('new',raw,n,True),('edited',patch,n-1,True),
                                                    ('prior',prior,n,dense)):
                moved=dress(sample,Bank(),Counter())
                try:
                    inspect(moved,corners,expected,stats,identity=aligned)
                except ValueError as error:
                    error.add_note(f'{name} with {n} active instances, {variant} after camber')
                    raise
            stats['cases']+=1

    require(len(payload)==stats['cases']==33,'Missing test case')
    require(stats['prior_leaf_misses']>0,'The legacy control did not expose the mismatch')
    if pak:
        suffix,maps=_shader_maps(project.game(),nf.SOURCE)
        stem='ContourBoundProbe'
        cid=name_hash(stem)
        entries={}
        chunks=[]
        for path,(raw,_,_) in payload.items():
            pk=Package(raw)
            pid=headers.package_id(pk.name)
            entries[pid]=headers.StoreEntry([headers.package_id(q) for q in pk.imported_package_names()],maps)
            chunks.append(ChunkIn(struct.pack('<Q',pid)+suffix,raw,path))
        chunks.append(ChunkIn(container_header_chunk_id(cid),headers.build(headers.ContainerHeader(cid,entries))))
        write_container(str(root/stem),cid,chunks,pak.read_bytes())
        archive=Container(str(root/(stem+'.utoc')))
        require(set(archive.files)==set(payload),'Archived file list')
        for path,(raw,corners,n) in payload.items():
            check=archive.read(path)
            require(check==raw,'Archived payload changed')
            inspect(check,corners,n,stats)
            stats['archive_reads']+=1
    return stats


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game',type=Path,required=True,help='ACR installation directory (read-only)')
    parser.add_argument('--empty-pak',type=Path,help='Also round-trip an archive using this empty mod template')
    args=parser.parse_args()
    sys.path.insert(0,str(APP))
    with tempfile.TemporaryDirectory(prefix='ContourBoundProbe-') as tmp:
        root=Path(tmp)
        os.environ.update(LOCALAPPDATA=str(root/'profile'),CONTOUR_DATA=str(root/'data'),
                          CONTOUR_GAME_ROOT=str(args.game.resolve()),ACR_STAGE_LAB=str(APP/'engine'),
                          CONTOUR_BUNDLED_ENGINE='1')
        print(json.dumps(probe(root,args.empty_pak),indent=2,sort_keys=True))


if __name__=='__main__':
    main()
