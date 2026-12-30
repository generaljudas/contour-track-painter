export const ink={Bushes:"#608448",Trees:"#365c40",Grass:"#a99e64",Terrain:"#c4a67d",Fences:"#98673e",Spectators:"#c46d46",Rocks:"#8b9288",Structures:"#926e5b",Props:"#68848a"};
import {fenceCenter,fenceLength} from './fence_spacing.js';
import {PlacementIndex,PlanTiles} from './plan_cache.js';
import {drawPower} from './power_view.js';
import {SmallMarkers} from './small_markers.js';
export function tint(asset){if(asset.group!=="Terrain")return ink[asset.group];let h=0;for(const c of asset.path)h=(h*31+c.charCodeAt(0))>>>0;return ["#c5a47e","#aa976f","#b3a58b","#a7aa78","#bba594","#c5b379"][h%6]}
// Direction follows increasing survey station, the same order used by Driver view and the forward cook.
export function routeDirection(survey, station){
 const length=survey.stage.length, a=survey.at(Math.max(0,station-2)), b=survey.at(Math.min(length,station+2));
 const dx=b[0]-a[0],dy=b[1]-a[1],size=Math.hypot(dx,dy);
 return size>1e-9?[dx/size,dy/size]:null;
}
export function driverRight(dx,dy,x,y){return y*dx-x*dy}
class Grid{
 constructor(size){this.size=size;this.bins=new Map()}
 insert(i,x0,y0,x1=x0,y1=y0){for(let x=Math.floor(x0/this.size);x<=Math.floor(x1/this.size);x++)for(let y=Math.floor(y0/this.size);y<=Math.floor(y1/this.size);y++){const k=x+","+y;let a=this.bins.get(k);if(!a)this.bins.set(k,a=[]);a.push(i)}}
 query(x0,y0,x1,y1){const ids=new Set();for(let x=Math.floor(x0/this.size);x<=Math.floor(x1/this.size);x++)for(let y=Math.floor(y0/this.size);y<=Math.floor(y1/this.size);y++){const a=this.bins.get(x+","+y);if(a)for(const i of a)ids.add(i)}return ids}
 at(x,y){return this.bins.get(Math.floor(x/this.size)+","+Math.floor(y/this.size))??[]}
}
export class Survey{
 constructor(stage,binary){
  this.stage=stage;this.road=stage.road;const n=new Uint32Array(binary,0,2);this.v=new Float32Array(binary,8,n[0]*3);this.f=new Uint32Array(binary,8+n[0]*12,n[1]*3);this.tris=new Grid(32);this.plants=new Grid(32);this.segments=new Grid(32);this.shades=[];
  const v=this.v,f=this.f;
  for(let i=0;i<f.length;i+=3){let a=3*f[i],b=3*f[i+1],c=3*f[i+2];this.tris.insert(i,Math.min(v[a],v[b],v[c]),Math.min(v[a+1],v[b+1],v[c+1]),Math.max(v[a],v[b],v[c]),Math.max(v[a+1],v[b+1],v[c+1]));
   const dx=v[b]-v[a],dy=v[b+1]-v[a+1],dz=v[b+2]-v[a+2],ex=v[c]-v[a],ey=v[c+1]-v[a+1],ez=v[c+2]-v[a+2];let nz=dx*ey-dy*ex;let slope=nz?((dy*ez-dz*ey)*.48+(dz*ex-dx*ez)*.65)/nz:0;
   let shade=Math.max(-27,Math.min(28,Math.round(slope*48)));this.shades.push("rgb("+[176+shade,183+shade,142+shade].join(",")+")");
  }
  stage.plants.forEach((p,i)=>this.plants.insert(i,p[2],p[3]));this.road.forEach((p,i)=>{let q=this.road[i+1];if(q)this.segments.insert(i,Math.min(p[0],q[0])-12,Math.min(p[1],q[1])-12,Math.max(p[0],q[0])+12,Math.max(p[1],q[1])+12)});
 }
 height(x,y){const v=this.v,f=this.f;for(const i of this.tris.at(x,y)){let a=3*f[i],b=3*f[i+1],c=3*f[i+2],dx=v[b]-v[a],dy=v[b+1]-v[a+1],ex=v[c]-v[a],ey=v[c+1]-v[a+1],den=dx*ey-dy*ex;if(Math.abs(den)<1e-9)continue;let xx=x-v[a],yy=y-v[a+1],u=(xx*ey-yy*ex)/den,w=(dx*yy-dy*xx)/den;if(u>=-1e-5&&w>=-1e-5&&u+w<=1.00001)return v[a+2]+u*(v[b+2]-v[a+2])+w*(v[c+2]-v[a+2]);}return null}
 clearance(x,y){let near=Infinity;for(const i of this.segments.query(x,y,x,y)){let a=this.road[i],b=this.road[i+1],dx=b[0]-a[0],dy=b[1]-a[1],t=Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)));near=Math.min(near,Math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)-(a[3]+t*(b[3]-a[3]))/2)}return near}
 at(s){let lo=0,hi=this.road.length-1;while(lo+1<hi){let m=(lo+hi)>>1;if(this.road[m][4]<=s)lo=m;else hi=m}const a=this.road[lo],b=this.road[hi],t=Math.min(1,Math.max(0,(s-a[4])/(b[4]-a[4])));return a.map((v,i)=>v+t*(b[i]-v))}
}
let foliageShape;
function foliageGlyph(){
 if(!foliageShape){
  foliageShape=new Path2D();
  foliageShape.moveTo(1,0);
  for(let i=1;i<12;i++){const theta=i*Math.PI/6,r=i%2?.8:1;foliageShape.lineTo(r*Math.cos(theta),r*Math.sin(theta))}
  foliageShape.closePath();
 }
 return foliageShape;
}
function glyph(c,g,x,y,r,angle,color,edited,highlighted=false){
 c.save();c.translate(x,y);c.rotate(angle);
 c.fillStyle=highlighted?"#006d9c":color;
 c.strokeStyle=highlighted?"#ecfaff":edited?"#f2e6b0":"#415542";
 c.lineWidth=edited?1.25:.5;
 if(g==="Terrain"){c.globalAlpha=.76;c.beginPath();c.arc(0,0,r,0,7);c.fill()}
 else if(g==="Fences"){if(!highlighted)c.fillStyle="#77583b";c.fillRect(-Math.max(.7,r*.15),-r,Math.max(1.3,r*.3),2*r);c.fillRect(-r*.3,-r,r*.6,Math.max(1,r*.22))}
 else if(g==="Spectators"){c.beginPath();c.arc(0,0,r,0,7);c.fill();c.fillStyle="#4e4941";c.beginPath();c.arc(0,-r*.28,r*.42,0,7);c.fill()}
 else if(g==="Structures"||g==="Props"){c.fillRect(-r,-r*.65,2*r,1.3*r);c.strokeRect(-r,-r*.65,2*r,1.3*r)}
 else{c.scale(r,r);const shape=foliageGlyph();c.fill(shape);if(r>=2.8){c.lineWidth=(edited?1.25:.5)/r;c.stroke(shape)}if(r>4){c.fillStyle="#ffffff27";c.beginPath();c.ellipse(-.18,-.28,.48,.33,0,0,7);c.fill()}}
 c.restore()
}
export class View{
 constructor(canvas){this.canvas=canvas;this.ctx=canvas.getContext("2d");this.z=4;this.x=0;this.y=0;this.mode="plan";this.station=740;this.buffer=document.createElement("canvas");this.dirty=true;this.planTiles=new PlanTiles()}
 painted(s){
  if(this.placementIndex?.placements!==s.doc.added || this.placementIndex.count>s.doc.added.length){
   const sizes=new Map();
   this.placementIndex=new PlacementIndex(s.doc.added,p=>{
    const asset=s.assets.get(p.asset);
    if(!asset)return 0;
    if(asset.group==='Terrain')return p.radius;
    if(!sizes.has(p.asset))sizes.set(p.asset,Math.max(fenceLength(p.asset,1)??0,s.radiusFor(asset)*1.25));
    return sizes.get(p.asset)*p.scale;
   });
  }else this.placementIndex.extend();
  return this.placementIndex;
 }
 world(x,y){return [this.x+(x-this.w/2)/this.z,this.y+(y-this.h/2)/this.z]}
 pixel(x,y){return [(x-this.x)*this.z+this.w/2,(y-this.y)*this.z+this.h/2]}
 jump(s){this.station=s;let p=this.survey.at(s);this.x=p[0];this.y=p[1];this.dirty=true}
 fit(){let r=this.survey.road,x=r.map(p=>p[0]),y=r.map(p=>p[1]);let a=Math.min(...x),b=Math.max(...x),c=Math.min(...y),d=Math.max(...y);this.x=(a+b)/2;this.y=(c+d)/2;this.z=Math.min(this.w/(b-a+70),this.h/(d-c+70));this.dirty=true}
 resize(){let b=this.canvas.getBoundingClientRect();this.w=b.width;this.h=b.height;this.dpr=Math.min(devicePixelRatio||1,2);for(const n of [this.canvas,this.buffer]){n.width=Math.round(this.w*this.dpr);n.height=Math.round(this.h*this.dpr)}this.dirty=true}
 draw(s){
  if(!this.survey||!this.w)return;
  if(this.dirty){let c=this.buffer.getContext("2d");c.setTransform(this.dpr,0,0,this.dpr,0,0);if(this.mode==="driver")this.driver(c,s);else this.plan(c,s);this.dirty=false}
  const c=this.ctx;c.setTransform(1,0,0,1,0,0);c.drawImage(this.buffer,0,0);c.setTransform(this.dpr,0,0,this.dpr,0,0);
  if(this.mode==='plan'&&s.buildIssue){
   const [x,y]=this.pixel(s.buildIssue.x,s.buildIssue.y);
   c.save();c.beginPath();c.arc(x,y,16,0,2*Math.PI);
   c.strokeStyle='#fffef9';c.lineWidth=6;c.stroke();
   c.strokeStyle='#a53d20';c.lineWidth=3;c.stroke();
   c.fillStyle='#a53d20';c.fillRect(x-2,y-2,4,4);c.restore();
  }
  if(this.mode==="plan"&&s.cursor&&s.tool!=="pan"&&s.tool!=="dropper"){const [x,y]=s.cursor,r=s.radius*this.z;c.beginPath();c.arc(x,y,r,0,7);c.fillStyle=s.tool==="erase"?"#ce704329":"#355f422b";c.fill();c.lineWidth=1.5;c.setLineDash([5,3]);c.strokeStyle=s.tool==="erase"?"#a54925":"#203d2c";c.stroke();c.setLineDash([]);c.fillRect(x-2,y-2,4,4)}
 }
 plan(c,s){
  const index=this.painted(s);
  this.planTiles.draw(c,this,s,(painter,x,y,size)=>this.planTile(painter,s,index,x,y,size));
  this.routeOverlay(c);
  if(s.edits)drawPower(this,c,s.doc.added);
  if(s.edits&&s.dressing)this.dressingOverlay(c,s.dressing);
 }
 dressingOverlay(c,layout){
  const size=Math.max(1.3,Math.min(6,this.z*.38));
  const visible=([x,y],margin)=>x>=-margin&&x<=this.w+margin&&y>=-margin&&y<=this.h+margin;
  c.save();
  c.lineCap='round';
  c.beginPath();
  for(const [a,b] of layout.tape){
   const start=this.pixel(...a),end=this.pixel(...b);
   if(!visible(start,this.z*7))continue;
   c.moveTo(...start);c.lineTo(...end);
  }
  c.lineWidth=3.5;c.strokeStyle='#fffdf2';c.stroke();
  c.lineWidth=1.8;c.strokeStyle='#c53934';c.stroke();
  for(const {placement:p,axes} of layout.course||[]){
   if(p.id.startsWith('course-guardrail-')){
    c.beginPath();
    c.moveTo(...this.pixel(p.x,p.y));
    c.lineTo(...this.pixel(p.x+4*p.scale*axes[0][0],p.y+4*p.scale*axes[0][1]));
    c.strokeStyle='#243336';c.lineWidth=3;c.stroke();
    c.strokeStyle='#eef3ed';c.lineWidth=1.4;c.stroke();
    continue;
   }
   if(!p.asset.endsWith('/SM_RallyGantry7m'))continue;
   c.beginPath();
   for(const side of [-1,1]){
    const reach=4*p.scale*side;
    c.lineTo(...this.pixel(p.x+reach*axes[0][0],p.y+reach*axes[0][1]));
   }
   c.strokeStyle='#fffdf2';c.lineWidth=5;c.stroke();
   c.strokeStyle='#222';c.lineWidth=3;c.stroke();
  }
  c.lineWidth=1;c.strokeStyle='#fffdf2';
  for(const [key,colour] of [['people','#1669ae'],['runners','#943fa0'],['marshals','#d66114'],['signs','#866207']]){
   c.fillStyle=colour;
   const points=key==='signs' ? [...layout.signs,...(layout.course||[])
    .filter(item=>item.placement.asset.includes('/Signs/')).map(item=>item.position)] : layout[key];
   for(const point of points){
    const [x,y]=this.pixel(...point);
    if(!visible([x,y],size+2))continue;
    c.beginPath();
    if(key==='marshals')c.rect(x-size,y-size,2*size,2*size);
    else if(key==='signs'){
     const r=size*1.4;
     c.moveTo(x-r,y);c.lineTo(x,y-r);c.lineTo(x+r,y);c.lineTo(x,y+r);c.closePath();
    }else c.arc(x,y,size,0,Math.PI*2);
    c.fill();if(size>=2)c.stroke();
   }
  }
  c.restore();
 }
 planTile(c,s,index,x0,y0,size){
  const W=size,H=size,z=this.z,su=this.survey,x1=x0+W/z,y1=y0+H/z,P=(x,y)=>[(x-x0)*z,(y-y0)*z];
  c.fillStyle="#e2e5d5";c.fillRect(0,0,W,H);let grid=10;while(grid*z<35)grid*=2;c.strokeStyle="#bfc8b480";c.lineWidth=.6;c.beginPath();for(let x=Math.ceil(x0/grid)*grid;x<x1;x+=grid){let px=P(x,0)[0];c.moveTo(px,0);c.lineTo(px,H)}for(let y=Math.ceil(y0/grid)*grid;y<y1;y+=grid){let py=P(0,y)[1];c.moveTo(0,py);c.lineTo(W,py)}c.stroke();
  const v=su.v,f=su.f,low=z<.38;
  if(!low){const ids=su.tris.query(x0,y0,x1,y1),segments=[];for(let i of ids){let a=3*f[i],b=3*f[i+1],d=3*f[i+2];let pp=[P(v[a],v[a+1]),P(v[b],v[b+1]),P(v[d],v[d+1])];c.fillStyle=su.shades[i/3];c.strokeStyle=c.fillStyle;c.lineWidth=.65;c.beginPath();c.moveTo(...pp[0]);c.lineTo(...pp[1]);c.lineTo(...pp[2]);c.closePath();c.fill();c.stroke();
   if(z>.7){const zz=[v[a+2],v[b+2],v[d+2]],step=z>2?2:5;for(let h=Math.ceil(Math.min(...zz)/step)*step;h<=Math.max(...zz);h+=step){let edges=[];for(let k=0;k<3;k++){let l=(k+1)%3;if((zz[k]<h)===(zz[l]<h))continue;let t=(h-zz[k])/(zz[l]-zz[k]);edges.push([pp[k][0]+t*(pp[l][0]-pp[k][0]),pp[k][1]+t*(pp[l][1]-pp[k][1])])}if(edges.length===2)segments.push(edges)}}}
   c.strokeStyle="#65765079";c.lineWidth=.7;c.beginPath();for(let [a,b] of segments){c.moveTo(...a);c.lineTo(...b)}c.stroke()
  }
  const pad=(index?.margin??0)+4/z;
  const visible=index?index.query(x0-pad,y0-pad,x1+pad,y1+pad):[];
  for(const i of visible){const o=s.doc.added[i],a=s.assets.get(o.asset);if(a?.group==="Terrain")glyph(c,a.group,...P(o.x,o.y),o.radius*z,0,tint(a),true,o.asset===s.highlightedAsset)}
  const road=su.road,roadPad=(s.doc.road_texture_width_m??0)+2/z;
  const ri=su.segments.query(x0-roadPad,y0-roadPad,x1+roadPad,y1+roadPad);
  c.lineCap="round";for(const [color,extra] of [["#a19478",1.8],[s.doc.pavement?"#535d63":"#ede2c7",0]]){c.strokeStyle=color;for(let i of ri){let a=road[i],b=road[i+1];c.lineWidth=Math.max(low?1.7:1,((a[3]+2*(s.doc?.road_texture_width_m??0))*z)+extra);c.beginPath();c.moveTo(...P(a[0],a[1]));c.lineTo(...P(b[0],b[1]));c.stroke()}}
  const item=(asset,x,y,sz,ang,ed,highlighted=false)=>{let a=s.assets.get(asset);if(!a)return;if(ed)[x,y]=fenceCenter(asset,sz,x,y,ang);let r=(ed&&fenceLength(asset,sz)!==null?fenceLength(asset,sz)/2:s.radiusFor(a)*sz)*z;glyph(c,a.group,...P(x,y),Math.max(highlighted?2.4:1.2,r),ang,tint(a),ed,highlighted)};
  if(s.edits&&!low){
   if(su.plantMargin===undefined){
    su.plantMargin=0;
    for(const p of su.stage.plants){const a=s.assets.get(p[1]);if(a)su.plantMargin=Math.max(su.plantMargin,1.25*s.radiusFor(a)*p[4])}
   }
   const pad=su.plantMargin+3/z;
   for(const i of su.plants.query(x0-pad,y0-pad,x1+pad,y1+pad)){const p=su.stage.plants[i];if(!s.removed.has(p[0]))item(p[1],p[2],p[3],p[4],p[5],false)}
  }
  if(s.edits){
   if(low&&visible.length>=512){
    this.smallMarkers??=new SmallMarkers();
    if(this.smallMarkers.draw(c,s,visible,x0,y0,z,size,ink))return;
   }
   // Draw the selected objects last so nearby painted objects cannot hide them.
   const highlighted=s.highlightedAsset?[]:null;
   for(const i of visible){
    const o=s.doc.added[i];
    const asset=s.assets.get(o.asset);
    if(!asset||asset.group==="Terrain")continue;
    if(o.asset===s.highlightedAsset)highlighted.push(o);
    else item(o.asset,o.x,o.y,o.scale,o.angle,true);
   }
   if(highlighted)for(const o of highlighted)item(o.asset,o.x,o.y,o.scale,o.angle,true,true);
  }
 }
 routeOverlay(c){
  const W=this.w,H=this.h,z=this.z,su=this.survey,P=(x,y)=>this.pixel(x,y);
  // Keep labels and the station marker attached to the live viewport.
  c.save();c.lineJoin="round";c.lineCap="round";
  const spacing=Math.max(5,110/z);
  for(let station=0;station<su.stage.length;station+=spacing){
    const p=su.at(station),[x,y]=P(p[0],p[1]);if(x<12||x>W-12||y<12||y>H-12)continue;
    const d=routeDirection(su,station);if(!d)continue;const [dx,dy]=d;
    c.beginPath();c.moveTo(x+dx*8,y+dy*8);c.lineTo(x-dx*6-dy*5,y-dy*6+dx*5);c.lineTo(x-dx*3,y-dy*3);c.lineTo(x-dx*6+dy*5,y-dy*6-dx*5);c.closePath();
    c.fillStyle="#205d43";c.strokeStyle="#fffbed";c.lineWidth=2;c.stroke();c.fill();
  }
  for(const [station,label,color] of [[0,"START SIDE","#205d43"],[su.stage.length,"FINISH SIDE","#8a4d24"]]){
   const p=su.at(station),[x,y]=P(p[0],p[1]);if(x<0||x>W||y<0||y>H)continue;
   c.font="bold 11px Segoe UI, sans-serif";const width=c.measureText(label).width+16;
   const lx=Math.max(4,Math.min(W-width-4,x+9)),ly=Math.max(18,Math.min(H-5,y-9));
   c.fillStyle="#fffbed";c.fillRect(lx,ly-15,width,20);c.fillStyle=color;c.fillText(label,lx+8,ly);
   c.beginPath();c.arc(x,y,5,0,Math.PI*2);c.fillStyle=color;c.fill();c.strokeStyle="#fffbed";c.lineWidth=2;c.stroke();
  }
  c.restore();
  let p=su.at(this.station),[px,py]=P(...p);c.beginPath();c.arc(px,py,5,0,7);c.fillStyle="#cb733f";c.fill();c.strokeStyle="#fff6e5";c.lineWidth=2;c.stroke();
  if(z>.5){c.font="10px Consolas, monospace";c.fillStyle="#334836";let lbl=(this.station/1000).toFixed(2)+" km";c.fillStyle="#f7f6e6e8";c.fillRect(px+8,py-9,c.measureText(lbl).width+8,16);c.fillStyle="#42553d";c.fillText(lbl,px+12,py+3)}
 }
 driver(c,s){
  const W=this.w,H=this.h,su=this.survey,me=su.at(this.station),next=su.at(Math.min(su.stage.length,this.station+8)),prev=su.at(Math.max(0,this.station-8));let dx=next[0]-prev[0],dy=next[1]-prev[1],l=Math.hypot(dx,dy)||1;dx/=l;dy/=l;
  const sky=c.createLinearGradient(0,0,0,H*.58);sky.addColorStop(0,"#a8c5ca");sky.addColorStop(1,"#e6e9cf");c.fillStyle=sky;c.fillRect(0,0,W,H);c.fillStyle="#c6c4a6";c.fillRect(0,H*.48,W,H);
  const proj=(x,y,z)=>{let a=x-me[0],b=y-me[1],d=a*dx+b*dy;if(d<.8||d>340)return null;let f=W*.87/d;return [W/2+driverRight(dx,dy,a,b)*f,H*.48-(z-me[2]-1.55)*f,d,f]};
  let draws=[];const v=su.v,f=su.f;
  const surface=(pts,color)=>{
   if(!pts.every(Boolean)||pts.every(p=>p[0]<-1)||pts.every(p=>p[0]>W+1)||pts.every(p=>p[1]<-1)||pts.every(p=>p[1]>H+1))return;
   draws.push([pts.reduce((n,p)=>n+p[2],0)/pts.length,pts,color]);
  };
  for(let i of su.tris.query(me[0]-260,me[1]-260,me[0]+260,me[1]+260)){let pts=[0,1,2].map(k=>{const j=3*f[i+k];return proj(v[j],v[j+1],v[j+2])});surface(pts,su.shades[i/3])}
  for(const i of su.segments.query(me[0]-275,me[1]-275,me[0]+275,me[1]+275)){let a=su.road[i],b=su.road[i+1],dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy),nx=dy/len,ny=-dx/len;let pts=[[a,1],[a,-1],[b,-1],[b,1]].map(([p,k])=>proj(p[0]+k*nx*p[3]/2,p[1]+k*ny*p[3]/2,p[2]+.02));surface(pts,"#e7d6b7")}
  su.plantHeights??=new WeakMap();
  const obj=(placement,a,x,y,scale,radius)=>{
   if(!a)return;
   const xx=x-me[0],yy=y-me[1],depth=xx*dx+yy*dy;
   const reach=radius&&a.group==="Terrain"?radius:s.radiusFor(a)*scale;
   if(depth<.8||depth>340||Math.abs(driverRight(dx,dy,xx,yy))>depth/.87/2+Math.max(reach,depth/(W*.87)))return;
   let z=su.plantHeights.get(placement);
   if(z===undefined){z=su.height(x,y);su.plantHeights.set(placement,z)}
   if(z===null)return;
   const p=proj(x,y,z),r=Math.max(1,reach*p[3]),h=r*(a.group==="Terrain"?.12:a.group==="Trees"?2.9:a.group==="Spectators"?4:1.1);
   if(p[1]<-1||p[1]-h>H+1)return;
   draws.push([p[2],null,tint(a),p,r,h]);
  };
  if(s.edits)for(const i of su.plants.query(me[0]-160,me[1]-160,me[0]+160,me[1]+160)){let q=su.stage.plants[i];if(!s.removed.has(q[0]))obj(q,s.assets.get(q[1]),q[2],q[3],q[4])}
  for(const i of this.painted(s).query(me[0]-260,me[1]-260,me[0]+260,me[1]+260)){const o=s.doc.added[i];if((s.edits||s.assets.get(o.asset)?.group==="Terrain")&&Math.hypot(o.x-me[0],o.y-me[1])<260)obj(o,s.assets.get(o.asset),o.x,o.y,o.scale,o.radius)}
  for(const [,pts,color,p,r,h] of draws.sort((x,y)=>y[0]-x[0])){c.fillStyle=color;c.beginPath();if(pts){c.moveTo(pts[0][0],pts[0][1]);for(let i=1;i<pts.length;i++)c.lineTo(pts[i][0],pts[i][1]);c.closePath();c.fill();c.strokeStyle=color;c.lineWidth=.8;c.stroke()}else{c.ellipse(p[0],p[1]-h/2,r,Math.max(.5,h/2),0,0,7);c.fill()}}
 }
}

