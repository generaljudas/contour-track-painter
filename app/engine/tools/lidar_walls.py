"""Lay out cooked query-only wall bodies on both sides of a long surveyed stage."""
import struct
import sys
from collections import defaultdict

import numpy as np
from stagegen.build import writers as W
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package

from procmesh import ORIGIN
from host import LOCAL


WALL=[0,3,5,16,130,154,189]
MOVED=[0,3,5,16,130,154,175,176,177,189]


def course_perimeters(road):
    """Boundary of the union of buffered road segments. Adjacent hairpins share open space."""
    from PIL import Image, ImageDraw
    sys.path.insert(0,str(LOCAL/'remixer-python'))
    from scipy.spatial import cKDTree
    centre=np.asarray(road['centre'])+ORIGIN
    edges=np.asarray(road['mesh']['vertices']).reshape(-1,2,3)
    radius=np.linalg.norm(edges[:,1,:2]-edges[:,0,:2],axis=1)/2+12
    lo=np.floor(centre[:,:2].min(axis=0)-max(radius)-3)
    hi=np.ceil(centre[:,:2].max(axis=0)+max(radius)+3)
    nx,ny=np.asarray(hi-lo,int)
    # One metre per pixel, used only to trace a horizontal reset boundary.
    img=Image.new('1',(int(nx),int(ny)))
    draw=ImageDraw.Draw(img)
    px=np.rint(centre[:,:2]-lo).astype(int)
    for i,((x,y),rad) in enumerate(zip(px,np.ceil(radius).astype(int))):
        draw.ellipse((x-rad,y-rad,x+rad,y+rad),fill=1)
        if i: draw.line((tuple(px[i-1]),(x,y)),fill=1,width=int(2*min(rad,np.ceil(radius[i-1]))))
    filled=np.asarray(img)
    links=defaultdict(list)
    for dy,dx,start,end in [(-1,0,(0,0),(1,0)),(0,1,(1,0),(1,1)),(1,0,(1,1),(0,1)),(0,-1,(0,1),(0,0))]:
        ys,xs=np.where(filled & ~np.roll(filled,(-dy,-dx),axis=(0,1)))
        for x,y in zip(xs.tolist(),ys.tolist()):
            links[(x+start[0],y+start[1])].append((x+end[0],y+end[1]))
    rings=[]
    tree=cKDTree(centre[:,:2])
    while links:
        first=next(iter(links));cur=first;ring=[first]
        while True:
            options=links[cur]
            if len(options)>1:
                v=np.subtract(cur,ring[-2] if len(ring)>1 else (cur[0]-1,cur[1]))
                options.sort(key=lambda p:v[0]*(p[1]-cur[1])-v[1]*(p[0]-cur[0]))
            nxt=options.pop()
            if not options: del links[cur]
            ring.append(nxt);cur=nxt
            if cur==first:break
        if len(ring)<42:continue   # omit sub-40 m micro-islands within folded switchbacks
        xy=np.asarray(ring)+lo-.5
        s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
        t=np.linspace(0,s[-1],round(s[-1]/2),endpoint=False)
        smooth=np.column_stack([np.interp(t,s,col) for col in xy.T])
        smooth=sum(np.roll(smooth,i,axis=0) for i in (-2,-1,0,1,2))/5.
        _,nearest=tree.query(smooth)
        # Project onto neighbouring surveyed segments to obtain the local road elevation.
        idx=np.clip(nearest[:,None]+[-1,0],0,len(centre)-2)
        a=centre[idx]
        d=centre[idx+1]-a
        u=np.clip(np.sum((smooth[:,None,:]-a[:,:,:2])*d[:,:,:2],axis=2)/np.sum(d[:,:,:2]**2,axis=2),0,1)
        p=a+d*u[:,:,None]
        best=np.argmin(np.linalg.norm(p[:,:,:2]-smooth[:,None,:],axis=2),axis=1)
        z=p[np.arange(len(best)),best,2]
        area=np.sum(smooth[:,0]*np.roll(smooth[:,1],-1)-smooth[:,1]*np.roll(smooth[:,0],-1))/2
        loop=np.c_[smooth,z]*100
        rings.append((area,np.vstack((loop,loop[:1]))))
    rings.sort(key=lambda pair:pair[0],reverse=True)
    if not rings or sum(area>0 for area,_ in rings)!=1:raise ValueError('Survey corridor reset envelope is disconnected')
    return [loop for _,loop in rings]


def stock_wall(d):
    r=Reader(d)
    if r.header_full()!=(WALL,[]) or d[-21]!=1: raise ValueError('Unsupported cooked reset wall layout')
    start=r.p
    v={}
    for field in r.header():
        size=24 if field in (0,1,6,8) else 16 if field in (2,5,7,9) else 4
        raw=r.raw(size)
        if size==24: v[field]=np.frombuffer(raw,'<f8')
    a,b,ta,tb=(v.get(f,np.zeros(3)) for f in (0,6,1,8))
    t=np.linspace(0,1,17)[:,None]
    return start,(2*t**3-3*t*t+1)*a+(t**3-2*t*t+t)*ta+(-2*t**3+3*t*t)*b+(t**3-t*t)*tb


def transformed(curve,values):
    loc,yaw,scale=values[:3],np.radians(values[4]),values[6:]
    cs,sn=np.cos(yaw),np.sin(yaw)
    result=curve*scale
    result[:,:2]=result[:,:2]@np.array([[cs,sn],[-sn,cs]])
    return result+loc


def adaptive_wall_points(line,station):
    """Choose long chords on straights and retain shorter chords in switchbacks."""
    breaks=[0]
    while breaks[-1]<len(line)-1:
        start=breaks[-1]
        limit=min(np.searchsorted(station,station[start]+4700,side='right')-1,len(line)-1)
        stop=start+1
        for end in range(start+2,limit+1):
            chord=line[end]-line[start]
            relative=line[start+1:end]-line[start]
            t=np.clip((relative[:,:2]@chord[:2])/max(float(chord[:2]@chord[:2]),1.),0,1)
            residual=relative-t[:,None]*chord
            if np.max(np.linalg.norm(residual[:,:2],axis=1))>255 or np.max(abs(residual[:,2]))>180:
                break
            stop=end
        breaks.append(stop)
    return line[breaks],np.diff(station[breaks])


def place_walls(cell,road):
    pk=Package(cell)
    centre=(np.asarray(road['centre'])+ORIGIN)*100
    edges=(np.asarray(road['mesh']['vertices']).reshape(-1,2,3)+ORIGIN)*100
    spans=edges[:,1]-edges[:,0]
    sides=road['reset_loops_cm']
    cum=[np.r_[0,np.cumsum(np.linalg.norm(np.diff(line[:,:2],axis=0),axis=1))] for line in sides]
    ds=np.diff(centre[:,:2],axis=0)
    den=np.sum(ds*ds,axis=1)
    widths=np.linalg.norm(spans[:,:2],axis=1)/2
    envelope=np.maximum(widths[:-1],widths[1:])
    def road_clearance(curve):
        # Screen nearby centre segments using their full bounds including the road width.
        lo,hi=curve[:,:2].min(axis=0)-3500,curve[:,:2].max(axis=0)+3500
        near=np.all((np.minimum(centre[:-1,:2],centre[1:,:2])<=hi)&
                    (np.maximum(centre[:-1,:2],centre[1:,:2])>=lo),axis=1)
        if not np.any(near): return float('inf')
        diff=curve[:,None,:2]-centre[:-1,:2][near]
        t=np.clip(np.sum(diff*ds[near],axis=2)/den[near],0,1)
        return float((np.linalg.norm(diff-t[:,:,None]*ds[near],axis=2)-envelope[near]).min())
    candidates=[]
    for i,e in enumerate(pk.exports):
        if not e.name.startswith('SplineMeshComponent_'): continue
        d=pk.export_bytes(e)
        start,curve=stock_wall(d)
        vec=curve[-1,:2]-curve[0,:2]
        length=np.linalg.norm(vec)
        if length<1: raise ValueError('Unexpected zero-length reset wall')
        # Prefer a flat, straight source body of similar chord length.
        width=np.max(np.abs((curve[:,0]-curve[0,0])*vec[1]-(curve[:,1]-curve[0,1])*vec[0]))/length
        candidates.append((i,d,start,curve,length,width/length,np.arctan2(vec[1],vec[0])))
    if len(candidates)<4: raise ValueError('Missing cooked wall bodies')
    nlens=np.array([v[4] for v in candidates])
    bend=np.array([v[5] for v in candidates])
    available=np.ones(len(candidates),dtype=bool)
    # Sixteen metre spacing leaves reserve wall bodies for sharply curving ground.
    step=max(1600.,sum(s[-1] for s in cum)/(len(candidates)-len(cum)))
    payload={}; targets={}; uncovered=0.; missed=0; min_clear=float('inf')
    max_scale=0.;min_scale=float('inf'); max_gap=0.
    for line,station in zip(sides,cum):
        if road.get('adaptive_reset_walls'):
            points,arcs=adaptive_wall_points(np.asarray(line),station)
        else:
            breaks=np.linspace(0,station[-1],int(np.ceil(station[-1]/step))+1)
            points=np.column_stack([np.interp(breaks,station,axis) for axis in line.T])
            arcs=np.diff(breaks)
        for p,q,arc in zip(points,points[1:],arcs):
            vec=q[:2]-p[:2]
            target=np.linalg.norm(vec)
            if target<1:
                uncovered+=arc; missed+=1; max_gap=max(max_gap,arc); continue
            order=np.argsort(np.where(available,np.abs(np.log(nlens/target))+bend*7,np.inf),kind='stable')
            placed=False
            for j in order:
                if not available[j]: break
                i,d,start,curve,length,_,initial_yaw=candidates[j]
                xy_scale=target/length
                yaw=np.arctan2(vec[1],vec[0])-initial_yaw
                c,s=np.cos(yaw),np.sin(yaw)
                off=p[:2]-xy_scale*np.array([[c,-s],[s,c]])@curve[0,:2]
                # Native wall rises 9 m and extends 1 m below its spline. Enlarge
                # vertically to cover sloping banks, independently of its horizontal length.
                # Each body carries its own baked vertical profile. Choose a translation
                # satisfying every sample, so the complete new verge is inside the wall.
                reference=np.linspace(p[2],q[2],len(curve))
                low=np.max(reference+250-4.5*(curve[:,2]+900))
                high=np.min(reference-300-4.5*(curve[:,2]-100))
                if low>high: continue
                translate_z=(low+high)/2
                values=[*off,translate_z,0,np.degrees(yaw),0,xy_scale,xy_scale,4.5]
                moved=transformed(curve,values)
                clear=road_clearance(moved)-10*xy_scale  # native wall's 20 cm width also scales
                if clear<350: continue
                available[j]=False
                targets[i]=(p[:2],q[:2],clear)
                min_clear=min(min_clear,clear)
                min_scale=min(min_scale,xy_scale);max_scale=max(max_scale,xy_scale)
                payload[i]=W._hdr_for(MOVED)+d[start:-21]+struct.pack('<9d',*values)+d[-21:]
                placed=True
                break
            if not placed:
                uncovered+=arc;missed+=1;max_gap=max(max_gap,arc)
    if not targets: raise ValueError('Long stage has no usable reset perimeter')
    for j in np.flatnonzero(available):
        i,d,start,*_=candidates[j]
        payload[i]=W._hdr_for(MOVED)+d[start:-21]+struct.pack('<9d',0,0,-100000,0,0,0,1,1,1)+d[-21:]
    data=rewrite_package(pk,payload)
    cooked=Package(data)
    residual=0.
    for i,d,start,curve,*_ in candidates:
        rd=cooked.export_bytes(cooked.exports[i])
        if Reader(rd).header_full()!=(MOVED,[]): raise ValueError('Missing serialized reset wall transform')
        values=struct.unpack_from('<9d',rd,len(rd)-93)
        if i not in targets:
            if values[2]!=-100000: raise ValueError('Unused wall near surveyed route')
            continue
        a,b,clear=targets[i]
        shape=transformed(curve,values)
        residual=max(residual,float(np.linalg.norm(shape[0,:2]-a)),float(np.linalg.norm(shape[-1,:2]-b)))
        if abs(road_clearance(shape)-10*values[6]-clear)>.01: raise ValueError('Cooked wall clearance changed')
    if residual>.01: raise ValueError('Long-stage wall endpoints differ after round trip')
    return data,dict(placed=len(targets),sunk=len(candidates)-len(targets),min_sampled_clearance_m=min_clear/100,
                     side_perimeter_m=sum(float(s[-1]) for s in cum)/100,closed_rings=len(sides),
                     skipped_side_spans=missed,uncovered_side_m=uncovered/100,max_skipped_span_m=max_gap/100,
                     horizontal_scale=[min_scale,max_scale],max_endpoint_error_m=residual/100)
