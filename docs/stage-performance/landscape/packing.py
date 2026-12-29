"""Same-instance trial using the native 56/112/224 capacities and a horizontal box test."""
import argparse
import csv
from pathlib import Path
import json
import numpy as np

from measure import HERE, column, table, quant


def trial(xy, source, side, cap):
    """Partition one contiguous type per cell. Split on the local longer axis, preserve every row."""
    if side==0:
        return np.arange(len(xy)), np.r_[0,np.cumsum(column(source,'live',int))[:-1]], column(source,'slots',int)
    signatures = [(g['asset'], g['end_cm'],g['dynamic'],g['cast'],g['wpo_cm']) for g in source]
    codes = {k:i for i,k in enumerate(dict.fromkeys(signatures))}
    kind = np.repeat([codes[k] for k in signatures],column(source,'live',int))
    cells = np.floor(xy/side).astype(int)
    i = np.lexsort((cells[:,1],cells[:,0],kind))
    start = np.r_[0,np.flatnonzero((np.diff(cells[i],axis=0)!=0).any(axis=1)|(np.diff(kind[i])!=0))+1]
    joined = []
    counts = []
    def split(ids):
        if len(ids)<=cap:
            joined.append(ids)
            counts.append(len(ids))
            return
        axis = np.ptp(xy[ids],axis=0).argmax()
        order = ids[np.argsort(xy[ids,axis],kind='stable')]
        cut = max(1,((len(ids)+cap-1)//cap)//2)*cap
        split(order[:cut])
        split(order[cut:])
    for ids in np.split(i,start[1:]):
        split(ids)
    indices = np.concatenate(joined)
    if not np.all(np.bincount(indices,minlength=len(xy))==1):
        raise ValueError('A placement was lost or used twice.')
    return indices, np.r_[0,np.cumsum(counts)[:-1]], np.minimum(224,56*2**np.ceil(
        np.log2(np.maximum(1,np.array(counts)/56)))).astype(int)


def stress(key,data,groups,side,cap):
    xy = data['pts'][:,:2].astype(float)
    route = data['route'].astype(float)
    s = np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
    order,begins,slots = trial(xy,groups,side,cap)
    q = xy[order]
    live = np.diff(np.r_[begins,len(q)])
    if (slots<live).any() or live.min()<1:
        raise ValueError('Invalid component size.')
    low = np.minimum.reduceat(q,begins,axis=0)
    high = np.maximum.reduceat(q,begins,axis=0)
    centres,half = (low+high)*.5,(high-low)*.5
    touched, rows, padded = [],[],[]
    for eye in route[np.searchsorted(s,np.arange(50,s[-1],100)),:2]:
        dist = np.maximum(0,np.abs(centres-eye)-half)
        mask = (dist**2).sum(axis=1)<=100**2
        touched.append(mask.sum())
        rows.append(live[mask].sum())
        padded.append(slots[mask].sum())
    return dict(key=key,tile_m=side,capacity=cap,origins=len(q),slots=slots.sum(),groups=len(begins),
                span95_m=quant((high-low).max(axis=1),95),groups50=quant(touched),groups95=quant(touched,95),
                potential50=quant(rows),potential95=quant(rows,95),slots50=quant(padded),slots95=quant(padded,95))


def run(source, out):
    rows = []
    for ref in table(HERE.parent/'worlds.csv'):
        key = ref['key']
        if ref['source']=='ACR':
            continue
        groups = json.loads((source/(key+'.json')).read_bytes())['components']
        with np.load(source/(key+'.npz'),allow_pickle=False) as data:
            for side,capacity in [(0,0),(50,56),(50,224),(80,224),(128,224)]:
                row = stress(key,data,groups,side,capacity)
                if row['origins']!=int(ref['live']):
                    raise ValueError('Unexpected input for '+key)
                print(key,side,capacity,row['groups'],row['groups50'],row['potential50'],flush=True)
                rows.append(row)
    with out.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    run(args.source,args.output)
