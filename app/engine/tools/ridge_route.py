"""Geometric rules for the two North Wales Ridge surveys only."""
import re

import numpy as np


def widened_gameplay(road):
    line=np.asarray(road['centre'])
    edges=np.asarray(road['mesh']['vertices']).reshape(-1,2,3)
    extended=[]
    for side,label in enumerate(('left','right')):
        outer_band=np.asarray(road['terrain'][label+'-verge']['vertices']).reshape(len(line),-1,3)
        ordered=outer_band[:,::-1] if side==0 else outer_band
        strip=np.concatenate((edges[:,side:side+1],ordered),axis=1)
        distances=np.linalg.norm(strip[:,:,:2]-line[:,None,:2],axis=2)
        if not (np.diff(distances,axis=1)>0).all():raise ValueError('Unexpected survey cross-section.')
        target=np.minimum(distances[:,0]+road['gameplay_border_extra_m'], distances[:,-1])
        row=np.arange(len(line))
        col=np.minimum((distances<=target[:,None]).sum(axis=1)-1,strip.shape[1]-2)
        w=(target-distances[row,col])/(distances[row,col+1]-distances[row,col])
        extended.append(strip[row,col]+w[:,None]*(strip[row,col+1]-strip[row,col]))
    new=np.stack(extended,axis=1)
    mesh=dict(road['mesh'],vertices=new.reshape(-1,3))
    triangles=mesh['vertices'][np.asarray(mesh['triangles'])]
    if not (np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])[:,2]>0).all():
        raise ValueError('Gameplay borders folded at a bend.')
    return {**road,'mesh':mesh}

def group_calls(rows, report, line, station, start, reverse):
    """Group mild bends on the three busy sections in original survey metres.

    Both directions share the repaired physical surface. Measure these windows
    before the approach trim, then discard cues before the new start gate.
    """
    station=np.asarray(station)
    cut=1999.6928641040176
    edits=[]
    result=[]
    pending=[]
    def flush():
        if len(pending)<2:
            result.extend(pending)
        else:
            turns=[(r,t) for r in pending for t in r.tokens if re.fullmatch(r'(?:Left|Right)[56]',t)]
            sides=[t[:-1] for _,t in turns]
            if not turns:
                token='Crest'
            elif len(set(sides))>1:
                token='KinksStarting'+sides[0]
            else:
                token=min((t for _,t in turns),key=lambda t:t[-1])
            first=pending[0]
            # Announce the sequence at its first bend. Preserve a leading blind crest.
            if first.tokens==['Crest'] and turns:
                result.append(first)
                first=turns[0][0]
            edits.append(dict(stations=[round(r.distance,1) for r in pending],cue=token))
            result.append(type(first)(first.distance,first.length,[token]))
        pending.clear()
    for r in rows:
        s=(station[-1]-r.distance if reverse else r.distance)+cut
        zone=10000<=s<=11750 or 11950<=s<=13150 or 13950<=s<=15350
        easy=any(re.fullmatch(r'(?:Left|Right)[56]',t) for t in r.tokens)
        if r.tokens==['Crest']:
            # Protect substantial crests. The geometry classifier cues 35 m before onset.
            from stagegen.pacenotes import CUE_LEAD
            h=np.interp(r.distance+CUE_LEAD+np.array([-35.,0.,35.]),station,line[:,2])
            easy=(h[1]*2-h[0]-h[2])/35.<.075
        if not zone or not easy:
            flush()
            result.append(r)
        else:
            if pending and r.distance-pending[-1].distance>145.:flush()
            pending.append(r)
    flush()
    for a,b in zip(result,result[1:]):
        a.length=min(30.,b.distance-a.distance)
    if any(a.distance >= b.distance for a,b in zip(result,result[1:])):
        raise ValueError('Overlapping Ridge pace notes.')
    for r in rows:
        if any(re.fullmatch(r'(?:Left|Right)(?:HP|[1-4])',t) for t in r.tokens):
            if r not in result:
                raise ValueError('Missing technical corner in Ridge pace notes.')
    kept = [row for row in result if row.distance >= start]
    report.update(rows=len(kept), removed_before_start=len(result)-len(kept), sequence_groups=edits)
    return kept, report
