"""Measure spatial structure from a local read-only census. Publish aggregates only."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import re

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent


def table(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def quant(values, p=50, digits=2):
    return round(float(np.percentile(values,p)),digits) if len(values) else ''


def column(components, key, dtype=None):
    return np.array([r[key] for r in components], dtype=dtype)


def numeric(components, key):
    return np.array([float(r[key]) if r.get(key) not in ('',None,'written') else 0.
                     for r in components])


def census(folder, name, reference, shapes):
    """Validate counts, transforms and the independent finest-detail index count."""
    data = json.loads((folder / (name+'.json')).read_bytes())
    with np.load(folder / (name+'.npz'), allow_pickle=False) as arrays:
        route, xyz, scale = [arrays[k].astype(float) for k in ('route','pts','scale')]
    groups = data['components']
    ids = np.repeat(np.arange(len(groups),dtype=np.int32),column(groups,'live',int))
    distance = np.r_[0., np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
    if (len(ids)!=int(reference['live']) or len(groups)!=int(reference['groups'])
            or xyz.shape!=(len(ids),3) or scale.shape!=(len(ids),5)
            or any(not np.isfinite(a).all() for a in (xyz,scale,route))
            or abs(distance[-1]-float(reference['km'])*1000)>1.):
        raise ValueError('Census drift for '+name)
    data.update(route=route, distance=distance, xyz=xyz, scales=scale, ids=ids)
    geometry = np.array([shapes[g['asset']] for g in groups])
    data['height'] = geometry[ids,2]*scale[:,2]
    # Use local Z size with the actual Z-axis length as a size class.
    data['tall'] = (column(groups,'role')=='TreeFolder')[ids] & (data['height']>=6.)
    data['end'] = numeric(groups,'end_cm')*.01
    data['xy_index'] = cKDTree(xyz[:,:2])
    data['road'] = cKDTree(route[:,:2])
    data['offset'] = data['road'].query(xyz[:,:2],workers=2)[0]
    return data


def reach(d, meshes, results):
    """Separate lifetime, group count and geometric detail from engine visibility."""
    key, groups, ids = d['world'], d['components'], d['ids']
    route, s, xy = d['route'], d['distance'], d['xyz'][:,:2]
    canopy, offset = d['tall'], d['offset']
    high = canopy & (d['height']>=15)
    last = np.array([int(meshes[r['asset']]['last']) for r in groups])
    first = np.array([int(meshes[r['asset']]['detail0']) for r in groups])
    unlimited = d['end']<=0
    for near, far in ((0,40),(40,100),(100,360),(360,1000),(1000,np.inf)):
        mask = (offset>=near) & (offset<far)
        count = np.bincount(ids[mask],minlength=len(groups))
        wood = np.bincount(ids[mask & canopy],minlength=len(groups))
        results['bands'].append(dict(key=key,from_m=near,origins=int(count.sum()),
            tall=int(wood.sum()),over15=int((high & mask).sum()),groups=int((count>0).sum()),
            cheap_tall=int(wood[last<=12].sum()),limited=int(count[~unlimited].sum()),
            tall_first=int(wood@first),tall_last=int(wood@last)))
    stations = np.arange(50,s[-1],100)
    centres = route[np.searchsorted(s, stations),:2]
    stats = defaultdict(list)
    for centre in centres:
        rows = np.array(d['xy_index'].query_ball_point(centre,360),dtype=np.int32)
        delta = xy[rows]-centre
        radii = np.linalg.norm(delta,axis=1)
        which = ids[rows]
        allowed = unlimited[which] | (radii<=d['end'][which])
        for radius in (100,360):
            inside = radii<=radius
            valid = inside & allowed
            count = np.bincount(which[valid],minlength=len(groups))
            values = dict(raw=int(inside.sum()),raw_groups=len(np.unique(which[inside])),
                          remaining=int(valid.sum()),groups=int((count>0).sum()),
                          tall=int(canopy[rows[valid]].sum()),tall_raw=int(canopy[rows[inside]].sum()),
                          detail0=int(count@first),last=int(count@last))
            for k,v in values.items():
                stats[k,radius].append(v)
        # Occupied directions, irrespective of hills, crowns, occlusion or vertical angle.
        for a,b in ((40,100),(100,360)):
            take = (radii>a) & (radii<=b) & allowed & canopy[rows]
            sector = np.floor(np.arctan2(delta[take,1],delta[take,0])*18/np.pi).astype(int)%36
            stats['sectors',b].append(len(np.unique(sector)))
    for radius in (100,360):
        row = dict(key=key,radius_m=radius,stations=len(stations))
        for (k,r), values in stats.items():
            if r==radius:
                row[k+'_p50']=quant(values)
                row[k+'_p95']=quant(values,95)
        results['views'].append(row)


def connected(points, gap):
    """Number of points per connected component with the stated link radius."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if not len(points):
        return np.zeros(0,dtype=int)
    pairs = cKDTree(points).query_pairs(gap,output_type='ndarray')
    edges = coo_matrix((np.ones(len(pairs)),pairs.T),shape=(len(points),)*2)
    return np.bincount(connected_components(edges,directed=False)[1])


def cover(d, result):
    groups, xy = d['components'],d['xyz'][:,:2]
    names = column(groups,'asset')
    grass = np.array([bool(re.search('grass',n,re.I)) for n in names])[d['ids']]
    woody = (column(groups,'role')=='TreeFolder')[d['ids']]
    tall = cKDTree(xy[d['tall']])
    targets = ['SM_FieldGrass_01','SM_FieldGrass_02','SM_WildGrassElatia01Wide',
               'SM_WildGrass05','SM_WildGrassMonteCarlo01Wide','SM_GrassClump_01']
    for name in targets:
        mask = (names==name)[d['ids']]
        if mask.sum()<1000:
            continue
        positions, scales = xy[mask], d['scales'][mask,2]
        near = d['offset'][mask]
        row = dict(key=d['world'],asset=name,instances=len(positions),
                   offset10=quant(near,10),offset50=quant(near),offset90=quant(near,90),
                   scale10=quant(scales,10),scale50=quant(scales),scale90=quant(scales,90),
                   height50=quant(d['height'][mask]))
        for shift in (0,5):
            tile,counts = np.unique(np.floor((positions+shift)/10),axis=0,return_counts=True)
            core = tile[counts>=12]
            sizes = connected(core,1.415)
            centres = (core+.5)*10-shift
            row['max_tiles_'+str(shift)]=int(sizes.max(initial=0))
            if shift:
                continue
            free = tall.query(centres)[0]>=10
            row.update(occupied=len(tile),core=len(core),density50=quant(counts[counts>=12]),
                       clusters10=int((sizes>=10).sum()),open_tiles=int(free.sum()))
            if not len(core):
                continue
            # Tile centres on the integer grid. Include all eight neighbours in the outer ring.
            inside = cKDTree(core)
            for label, kind in [('other_grass',grass & ~mask),('woody',woody)]:
                point_tiles = np.floor(xy[kind]/10)
                idx, howmany = np.unique(point_tiles,axis=0,return_counts=True)
                dist = inside.query(idx,p=np.inf)[0]
                row[label+'_per_tile']=round(float(howmany[dist==0].sum()/len(core)),2)
                border = np.unique(np.vstack([core+[i,j] for i in (-1,0,1) for j in (-1,0,1)]),axis=0)
                row[label+'_border']=round(float(howmany[dist==1].sum()/(len(border)-len(core))),2)
        result['fields'].append(row)


FAMILIES = {
    'farm': (r'Bld(Shed|Shack|Apiary|Warehouse|Farm|Barn)|ElaShed[AB]$',40),
    'dwelling': (r'Bld(House|Residential|Cabin|Chalet)|SisCabin\w$',40),
    'solar': (r'ModularSolarPlant$',12),
    'hay': (r'RoundHayBale|StrawsStack',20),
    'timber': (r'WoodLog[A-K]$',15),
    'power': (r'Pylon',90),
    'light': (r'LightPole|LampPost|LightTower|StreetLight|Str?eetLamp',60),
    'portable': (r'PortableLight',20),
    'mast': (r'PowerMast',90),
    'tower': (r'RadioTower',100),
    'cabinet': (r'Electric(al)?Box|TransformerKiosk',30),
}


def landmarks(d,result):
    if d.get('frame') != 'world-v2':
        raise ValueError('Require world-space mesh pivots after resolving attachments.')
    roots = [r for r in d['roots'] if r[1]]
    cable = d['types'].get('BC_BakedStaticCableActor_C',0)
    result['inventory'].append(dict(key=d['world'],resolved=len(roots),
                                mesh_names=len({r[1] for r in roots}),baked_cable_actors=cable))
    tall = cKDTree(d['xyz'][d['tall'],:2])
    foliage = column(d['components'],'role')[d['ids']]
    small = cKDTree(d['xyz'][(foliage=='TreeFolder') & ~d['tall'],:2])
    for family,(regex,connect) in FAMILIES.items():
        selected = [r for r in roots if re.search(regex, r[1].split('/')[-1], re.I)]
        if not selected:
            continue
        if any(len(row)!=12 or not np.isfinite(np.asarray(row[3:],dtype=float)).all() for row in selected):
            raise ValueError('Missing or invalid world transform for '+family)
        coords = np.array([r[3:6] for r in selected])
        xy = coords[:,:2]
        angles = np.array([r[7] for r in selected])
        offset, station = d['road'].query(xy)
        serial = d['distance'][station]
        k = len(selected)
        nearest, idx = cKDTree(xy).query(xy,k=min(k,3))
        groups = connected(xy,connect)
        names = Counter(r[1].split('/')[-1] for r in selected)
        mode,count = names.most_common(1)[0]
        a,b = [tall.query_ball_point(xy,r,return_length=True) for r in (8,24)]
        c,e = [small.query_ball_point(xy,r,return_length=True) for r in (8,24)]
        row = dict(key=d['world'],family=family,total=k,within40=int((offset<=40).sum()),
                   within150=int((offset<=150).sum()),bins100=len(set(np.floor(serial[offset<=150]/100))),
                   offset10=quant(offset,10),offset50=quant(offset),offset90=quant(offset,90),
                   types=len(names),most_common=mode,common_count=count,links_m=connect,
                   islands=len(groups),largest=int(groups.max()),singletons=int((groups==1).sum()),
                   tall_8=round(float(a.mean()),2),tall_ring8=round(float((b-a).mean()/8),2),
                   low_8=round(float(c.mean()),2),low_ring8=round(float((e-c).mean()/8),2),
                   scale50=quant([abs(r[9]) for r in selected]),
                   pitch90=quant([abs((r[6]+90)%180-90) for r in selected],90),
                   roll90=quant([abs((r[8]+90)%180-90) for r in selected],90))
        if k>=2:
            # A duplicate pivot can precede the query point. Remove the query's own index.
            if np.any(idx[:,0]!=np.arange(k)):
                for i in np.flatnonzero(idx[:,0]!=np.arange(k)):
                    other = idx[i,idx[i]!=i][:idx.shape[1]-1]
                    idx[i,1:] = other
                    nearest[i,1:] = np.linalg.norm(xy[i]-xy[other],axis=1)
            neighbours = idx[:,1]
            diff = np.abs((angles[neighbours]-angles+90)%180-90)
            row.update(nn10=quant(nearest[:,1],10),nn50=quant(nearest[:,1]),
                       nn90=quant(nearest[:,1],90),axis50=quant(diff),
                       aligned=int((diff<10).sum()))
        if k>=3:
            direction = xy[idx[:,1:3]]-xy[:,None]
            dot = np.sum(direction[:,0]*direction[:,1],axis=1)/np.maximum(1e-8,nearest[:,1]*nearest[:,2])
            angle = np.degrees(np.arccos(np.clip(dot,-1,1)))
            usable = (nearest[:,1]>1) & (nearest[:,2]<=connect)
            row.update(double=int(usable.sum()),straight=int(((angle>=150)&usable).sum()))
        result['sites'].append(row)


def run(source, output, keys):
    reference = table(HERE.parent/'worlds.csv')
    meshes = {row['asset']:row for row in table(HERE.parent/'mesh-buffers.csv')}
    shapes = json.loads((source/'dimensions.json').read_bytes())
    if any(int(shapes[k][3])!=int(v['detail0']) for k,v in meshes.items()):
        raise ValueError('A mesh changed relative to the reference.')
    output.mkdir(parents=True)
    results=defaultdict(list)
    for world in reference:
        name = world['key']
        if keys and name not in keys:
            continue
        data = census(source,name,world,shapes)
        reach(data,meshes,results)
        cover(data,results)
        if world['source']=='ACR':
            landmarks(data,results)
        print(name,len(data['ids']),int(data['tall'].sum()),flush=True)
        del data
    for label,rows in results.items():
        fields = dict.fromkeys(key for row in rows for key in row)
        with (output/(label+'.csv')).open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
            w.writeheader()
            w.writerows(rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--world',nargs='+')
    args=parser.parse_args()
    run(args.source,args.output,args.world)
