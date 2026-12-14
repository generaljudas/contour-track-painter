"""Clean long-course geometry cues against their real bend spans and the stock pacing reference."""
import dataclasses
import re

import numpy as np
from stagegen.build.writers import NoteOut
from stagegen.geometry import arclength, curvature, grade, smooth
from stagegen.pacenotes import CORNER_K, CUE_LEAD, generate


@dataclasses.dataclass
class Feature:
    first: int
    last: int
    side: int
    severity: int
    tokens: list


def runs(values):
    breaks=np.r_[0,np.flatnonzero(np.diff(values))+1,len(values)]
    return zip(breaks[:-1],breaks[1:]-1)


def long_notes(line,station,finish,stock,*,start=0.):
    xy=arclength(line)
    k=curvature(line,xy,window=9)
    classified=np.where(abs(k)>CORNER_K,np.sign(k),0)
    features=[]
    raw=generate(line)
    turns=iter(n for n in raw if n.text!='Crest')
    for a,b in runs(classified):
        side=classified[a]
        if not side or xy[b]-xy[a]<8: continue
        note=next(turns)
        tokens=note.text.split()
        hand='Right' if side>0 else 'Left'
        token,=[t for t in tokens if re.fullmatch(hand+'(HP|[1-6])',t)]
        severity=0 if token.endswith('HP') else int(token[-1])
        if abs(note.s-max(0,xy[a]-CUE_LEAD))>.0001:raise ValueError('Classifier corner span and cue differ')
        features.append(Feature(a,b,int(side),severity,tokens))
    if next(turns,None) is not None:raise ValueError('Unmatched corner cue')
    crest_mask=np.gradient(smooth(grade(line,xy,9),9),xy)<-.0025
    crests=iter(n for n in raw if n.text=='Crest')
    for a,b in runs(crest_mask):
        if not crest_mask[a]:continue
        i=(a+b)//2
        note=next(crests)
        if abs(note.s-max(0,xy[i]-CUE_LEAD))>.0001:raise ValueError('Classifier crest span and cue differ')
        features.append(Feature(i,i,0,0,['Crest']))
    if next(crests,None) is not None:raise ValueError('Unmatched crest cue')
    # An instantaneous crest at the onset of a longer corner can be spoken
    # first. The corner then still has a measured span in which to announce it.
    features.sort(key=lambda f:(f.first,0 if not f.side else 1))
    # The shortest consecutive instruction spacing in the actual stock host is a
    # pacing reference. Do not impose it as grounds to discard a real bend.
    spacing=float(np.min(np.diff([r.distance for r in stock])))
    if not 0<spacing<100:raise ValueError('Unexpected stock pace-note station ordering')
    merged=[]; folds=[]
    for feature in features:
        prev=merged[-1] if merged else None
        if (prev and feature.side and prev.side==feature.side and min(prev.severity,feature.severity)>=3
                and abs(prev.severity-feature.severity)<=1 and xy[feature.first]-xy[prev.last]<=spacing
                and np.min(feature.side*k[prev.last:feature.first+1])>=-CORNER_K):
            # Same continuous turn with a short sub-threshold patch. Retain the
            # stricter original cue (earliest if tied), never concatenate audio tokens.
            winner=feature if feature.severity<prev.severity else prev
            folds.append(dict(first_m=float(station[prev.first]),joined_m=float(station[feature.first]),
                              kept=list(winner.tokens),neutral_m=float(xy[feature.first]-xy[prev.last])))
            prev.last=feature.last; prev.severity=winner.severity; prev.tokens=winner.tokens
        else:
            merged.append(dataclasses.replace(feature))
    rows=[]
    for feature in merged:
        if station[feature.last]<start or station[feature.first]>=finish: continue
        onset=max(start,float(station[feature.first]))
        desired=max(start,float(np.interp(max(0.,xy[feature.first]-CUE_LEAD),xy,station)))
        # At the start, two early turns can both clamp to zero. Move the later
        # cue towards its own onset, up to the spacing demonstrated by the host.
        # If genuine opposite turns are closer, keep both and honour actual onset.
        trigger=min(onset,max(desired,rows[-1].distance+spacing)) if rows else desired
        if rows and trigger<=rows[-1].distance:
            trigger=min(float(station[feature.last]),rows[-1].distance+spacing)
            if trigger<=rows[-1].distance:raise ValueError('No distinct measured station for coincident pace notes')
        rows.append(NoteOut(trigger,min(30.,finish-trigger),list(feature.tokens)))
    for current,following in zip(rows,rows[1:]):
        current.length=min(current.length,following.distance-current.distance)
    old=[np.interp(n.s,xy,station) for n in raw if np.interp(n.s,xy,station)<finish]
    def min_gap(s): return float(np.min(np.diff(s))) if len(s)>1 else None
    return rows,dict(original_rows=len(old),rows=len(rows),original_shortest_gap_m=min_gap(old),
                     shortest_gap_m=min_gap([n.distance for n in rows]),stock_min_spacing_m=spacing,
                     same_hand_folds=folds,crests=sum(n.tokens==['Crest'] for n in rows),
                     features_after_flying_finish=sum(station[f.first]>=finish for f in merged))
