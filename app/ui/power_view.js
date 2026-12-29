import {parsePacket} from './driver_math.js';
import {InstanceBatch} from './driver_distance.js';

// Mirror power_lines.PATTERN. A copied, renamed or erased post must not join two spans.
export const powerID=/^((?:welsh-forest-v2-(?:munster-)?|greece-soft-fill-v2-[is]-)site1-([qv])([0-9a-f]{8})-(power)-[0-9a-f]{16}-)([0-4])$/;
const cache=new WeakMap();

export function supports(rows){
 // Painting only appends. Moves, replacements, erasures and history use a new array.
 let entry=cache.get(rows);
 if(!entry||entry.length>rows.length){
  entry={length:0,posts:[]};
  cache.set(rows,entry);
 }
 for(;entry.length<rows.length;entry.length++){
  const p=rows[entry.length];
  if(p.id?.includes('-power-')&&powerID.test(p.id))entry.posts.push(p);
 }
 return entry.posts;
}

function spans(posts){
 const byID=new Map(posts.map(p=>[p.id,p]));
 const pairs=[];
 for(const p of posts){
  const n=Number(p.id.at(-1));
  const q=n&&byID.get(p.id.slice(0,-1)+(n-1));
  if(q)pairs.push([q,p]);
 }
 return pairs;
}

export const spanCount=posts=>spans(posts).length;

export function drawPower(view,ctx,rows){
 const posts=supports(rows);
 if(!posts.length)return;
 ctx.save();
 ctx.beginPath();
 ctx.lineCap='round';
 for(const [a,b] of spans(posts)){
  ctx.moveTo(...view.pixel(a.x,a.y));
  ctx.lineTo(...view.pixel(b.x,b.y));
 }
 ctx.lineWidth=4;ctx.strokeStyle='#fff6d5';ctx.stroke();
 ctx.lineWidth=1.8;ctx.strokeStyle='#563674';ctx.stroke();
 const size=Math.max(2.4,Math.min(5.5,view.z*.5));
 ctx.lineWidth=1.4;ctx.strokeStyle='#fff6d5';ctx.fillStyle='#563674';
 for(const p of posts){
  const [x,y]=view.pixel(p.x,p.y);
  ctx.beginPath();ctx.arc(x,y,size,0,Math.PI*2);ctx.fill();ctx.stroke();
 }
 ctx.restore();
}

export class PowerDriver{
 constructor(renderer,redraw){
  this.renderer=renderer;
  this.redraw=redraw;
  this.meshes=[];
 }
 dispose(){
  this.controller?.abort();
  this.controller=null;
  this.source=this.key=this.error=null;
  for(const {geo} of this.meshes)geo.dispose();
  this.meshes=[];
 }
 async prepare(key){
  this.dispose();
  this.key=key;
  const controller=this.controller=new AbortController();
  try{
   const response=await fetch('/api/driver/power',{method:'POST',headers:{'Content-Type':'application/json'},
    body:key,signal:controller.signal});
   if(!response.ok)throw Error((await response.json()).error);
   const data=parsePacket(await response.arrayBuffer());
   if(controller.signal.aborted)return;
   if(data.info.issues.length)this.error=data.info.issues.join('\n');
   for(const {a,b,ids,vertices,count} of data.info.sections){
    const geo=this.renderer.geometry(data.floats(vertices*8),data.indices(count),0,[{count}]);
    this.meshes.push({geo,a,b,ids});
    geo.reference=true;
    geo.tint=[.125,.10,.105];
    const batch=new InstanceBatch();
    batch.add({x:0,y:0,scale:1},[0,1,0,0,0,1,0,0,0,1],0,false);
    batch.upload(geo);
   }
  }catch(error){
   if(!controller.signal.aborted)this.error=error.message;
  }finally{
   if(!controller.signal.aborted){
    this.controller=null;
    this.redraw();
   }
  }
 }
 draw(doc,x,y,range,moving=null){
  const posts=supports(doc.added);
  if(!posts.length){
   if(this.key)this.dispose();
   return [];
  }
  const {stage,revision,road_texture_width_m:width}=doc;
  const previous=this.source;
  if(previous?.posts!==posts||previous.length!==posts.length||previous.stage!==stage||
    previous.revision!==revision||previous.width!==width){
   const key=JSON.stringify({format:'elatia-painter/1',stage,revision,road_texture_width_m:width,added:posts,removed:[]});
   if(key!==this.key)this.prepare(key);
   this.source={posts,length:posts.length,stage,revision,width};
  }
  // Cull a span as a pair. Never show one end of a wire dangling in midair.
  const near=([px,py])=>(x-px)**2+(y-py)**2<=range*range;
  const hidden=moving?.size?new Set([...moving].map(p=>p.id)):null;
  return this.meshes.filter(({a,b,ids})=>near(a)&&near(b)&&!ids.some(id=>hidden?.has(id))).map(m=>m.geo);
 }
}
