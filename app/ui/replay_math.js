// Distance, camera and car coordinates all use the archived Forward centre spline.
import {clamp,hitSurface} from './driver_math.js';

export const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
export const unit=v=>{const length=Math.hypot(...v);return length>1e-9?v.map(x=>x/length):[1,0,0]};
export const shift=(point,axis,length)=>point.map((x,i)=>x+axis[i]*length);
export const delta=(a,b)=>a.map((x,i)=>x-b[i]);

export function atShot(shots,metres){
 let lo=0,hi=shots.length-1;
 while(lo<hi){
  const mid=(lo+hi)>>>1;
  if(metres<shots[mid].end_m)hi=mid;
  else lo=mid+1;
 }
 return shots[lo];
}

export function focal(shot,metres){
 const keys=shot.keys_m,lens=shot.lens_mm;
 let i=1;
 while(i<4&&keys[i]<metres)i++;
 const t=clamp((metres-keys[i-1])/(keys[i]-keys[i-1]),0,1);
 return lens[i-1]+(lens[i]-lens[i-1])*t;
}

export function viewCamera(eye,target,lens,sensor,aspect){
 const forward=unit(delta(target,eye));
 const right=unit([-forward[1],forward[0],0]),up=cross(forward,right);
 const tx=sensor/(2*lens);
 return {eye,forward,right,up,tx,ty:tx/aspect};
}

export function centre(path,metres){
 let lo=0,hi=path.length/4-1;
 while(lo+1<hi){
  const mid=(lo+hi)>>>1;
  if(path[mid*4]<=metres)lo=mid;
  else hi=mid;
 }
 const i=lo*4,j=hi*4;
 const t=clamp((metres-path[i])/Math.max(path[j]-path[i],1e-7),0,1);
 return [1,2,3].map(k=>path[i+k]+(path[j+k]-path[i+k])*t);
}

export function carPose(path,metres,offset=0,surface=null) {
 const at=centre(path,metres);
 const heading=unit(delta(centre(path,metres+1.28),centre(path,metres-1.28)));
 let across=unit([-heading[1],heading[0],0]);
 let point=shift(at,across,offset),forward=heading;
 if(surface){
  // Match bank and grade at the wheel contacts. Use a short vertical
  // interval so the other branch of an overpass cannot steal the contact.
  const contact=(x,y)=>{
   const p=shift(shift(point,forward,x),across,y);
   return hitSurface(surface,[p[0],p[1],p[2]+.65],[0,0,-1],1.3)||p;
  };
  const fl=contact(1.24,-.76),fr=contact(1.24,.76),rl=contact(-1.24,-.76),rr=contact(-1.24,.76);
  const middle=(a,b)=>a.map((v,i)=>(v+b[i])*.5);
  point=middle(middle(fl,fr),middle(rl,rr));
  forward=unit(delta(middle(fl,fr),middle(rl,rr)));
  across=unit(delta(middle(fr,rr),middle(fl,rl)));
 }
 const up=unit(cross(forward,across)),right=cross(up,forward);
 return {point,forward,right,up,metres};
}

export function poseFor(info,path,shot,metres,offset=0,mesh=null,aspect=16/9){
 const car=carPose(path,metres,offset,mesh);
 const lens=focal(shot,metres);
 const target=shift(car.point,[0,0,1],info.target_height_m);
 return {car,lens,camera:viewCamera(shot.eye_m,target,lens,info.sensor_width_mm,aspect)};
}

export function visible(camera,x,y,z,radius){
 const dx=x-camera.eye[0],dy=y-camera.eye[1],dz=z-camera.eye[2];
 const project=v=>dx*v[0]+dy*v[1]+dz*v[2];
 const depth=project(camera.forward);
 return depth>=-radius && Math.abs(project(camera.right))<=camera.tx*depth+radius*1.6 &&
  Math.abs(project(camera.up))<=camera.ty*depth+radius*1.6;
}

export function warnings(info){
 const marks=[];
 for(const shot of info.shots){
  const ranges=shot.review_m||[];
  for(const [a,b] of ranges)marks.push({number:shot.number,start:a,end:b,
   at:clamp((a+b)*.5,shot.start_m,shot.end_m-.0001),kind:'Scenery'});
  if(shot.terrain&&!ranges.length)marks.push({number:shot.number,at:shot.pass_m,kind:'Terrain'});
 }
 return marks.sort((a,b)=>a.at-b.at);
}

export function savedCues(info,pairs){
 const kept=new Map();
 if(Array.isArray(pairs))for(const p of pairs){
  if(!Array.isArray(p)||p.length!==2)continue;
  const [n,at]=p,s=info.shots[n-1];
  if(s?.number===n&&Number.isFinite(at)&&at>=s.start_m&&at<=s.end_m)kept.set(n,at);
 }
 return kept;
}

export function cues(info,shots,stars,label,suggest){
 const {id,plan_id,name,stage,painting_revision,length_m,timing_m,approximate_timing}=info;
 return {format:'contour-replay-cues/1',id,plan_id,name,stage,painting_revision,length_m,timing_m,approximate_timing,
  distance:'metres from approach',coverage:info.coverage.state,site_check:info.site_check,
  shots:shots.map(s=>({...s,label:label(s),starred:stars.has(s.number),
   cue_m:stars.get(s.number)??suggest(s)??s.pass_m}))};
}
