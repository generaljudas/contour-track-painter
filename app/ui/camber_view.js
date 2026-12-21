const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
const rad=Math.PI/180;

export function manualAngle(s,edits){
 let a=0;
 for(const e of edits){
  if(e.samples)continue;
  const t=clamp(1.5-3*Math.abs(s-e.at)/e.length,0,1);
  a+=e.degrees*t*t*(3-2*t);
 }
 return a;
}
export function angleAt(s,edits){
 let a=manualAngle(s,edits);
 for(const e of edits){
  if(!e.samples||Math.abs(s-e.at)>=e.length/2)continue;
  const k=(.5+(s-e.at)/e.length)*(e.samples.length-1);
  const i=clamp(Math.floor(k),0,e.samples.length-2);
  a+=e.samples[i]+(e.samples[i+1]-e.samples[i])*(k-i);
 }
 return clamp(a,-8,8);
}

// Use the sketch editor's two-metre stroke sampler. Store one reversible
// pass, including its eased ends, independently of the manual turn length.
export function movingPass(banking,length){
 const stroke=banking.stroke({length,curves:{camber:()=>0}});
 const spacing=length/Math.ceil(length/2);
 return {
  add(s,value){stroke.add(s,clamp(value,-8,8))},
  edit(){
   const keys=stroke.finish([]).filter(([t])=>t*length>=5&&(1-t)*length>=5);
   if(keys.length<3)return null;
   const start=keys[0][0]*length,span=(keys.length-1)*spacing;
   const samples=keys.map(([,a],i)=>{
    // Near timing gates the normal run-in or run-out can be truncated.
    const t=clamp(Math.min(i,keys.length-1-i)*spacing/16,0,1);
    const weight=start<5+spacing||start+span>length-5-spacing?t*t*(3-2*t):1;
    return Math.round(a*weight*10000)/10000;
   });
   samples[0]=samples[samples.length-1]=0;
   return samples.some(Boolean)?{at:start+span/2,length:span,samples}:null;
  }
 };
}
export function nearest(stations,s){
 let a=0,b=stations.length-1;
 while(a+1<b){
  const m=(a+b)>>1;
  if(stations[m]<s)a=m;else b=m;
 }
 return s-stations[a]<=stations[b]-s?a:b;
}
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
export function tilt(row,angle){
 if(!angle)return row;
 const slope=Math.tan(angle*rad);
 const width=dist(row[9],row[3]);
 const right=[0,1].map(k=>(row[9][k]-row[3][k])/width);
 const arms=row.map(p=>right[0]*(p[0]-row[6][0])+right[1]*(p[1]-row[6][1]));
 return row.map(([x,y,z],j)=>{
  const edge=clamp(j,3,9);
  const arm=arms[edge];
  const span=Math.max(1e-8,...(j<6?[0,1,2]:[10,11,12]).map(k=>Math.abs(arms[k]-arm)));
  const t=j===edge?0:clamp(Math.abs(arms[j]-arm)/span,0,1);
  return [x,y,z-slope*arm*(1-t*t*(3-2*t))];
 });
}

function context(canvas){
 const w=canvas.clientWidth,h=canvas.clientHeight,r=window.devicePixelRatio||1;
 if(canvas.width!==Math.round(w*r)||canvas.height!==Math.round(h*r)){
  canvas.width=Math.round(w*r);canvas.height=Math.round(h*r);
 }
 const c=canvas.getContext('2d');
 c.setTransform(r,0,0,r,0,0);
 c.clearRect(0,0,w,h);
 return {c,w,h};
}

function line(c,points,color,width=1,fill=false){
 c.beginPath();
 for(const p of points)c.lineTo(p[0],p[1]);
 if(fill){c.closePath();c.fillStyle=color;c.fill()}
 c.strokeStyle=color;c.lineWidth=width;c.stroke();
}
function circle(c,p,r,color){
 c.beginPath();c.arc(p[0],p[1],r,0,Math.PI*2);c.fillStyle=color;c.fill();
}

const maps=new WeakMap();
export function mapView(canvas,{rows,stations},i,edits){
 const {c,w,h}=context(canvas);
 let cache=maps.get(canvas);
 if(!cache||cache.rows!==rows||cache.w!==w||cache.h!==h){
  const x=rows.map(row=>row[6][0]),y=rows.map(row=>row[6][1]);
  const left=Math.min(...x),top=Math.min(...y),dx=Math.max(...x)-left,dy=Math.max(...y)-top;
  const k=Math.min((w-28)/dx,(h-28)/dy);
  const path=x.map((v,i)=>[(v-left-dx/2)*k+w/2,(y[i]-top-dy/2)*k+h/2]);
  cache={rows,w,h,path};
  maps.set(canvas,cache);
 }
 const {path}=cache;
 // On long stages draw the route once, then only move the cursor.
 const key=edits.map(e=>nearest(stations,e.at-e.length/2)+"/"+nearest(stations,e.at+e.length/2)).join(",");
 if(cache.key!==key||cache.image.width!==canvas.width||cache.image.height!==canvas.height){
  const image=document.createElement('canvas');
  image.width=canvas.width;image.height=canvas.height;
  const ctx=image.getContext('2d');
  ctx.setTransform(c.getTransform());
  ctx.lineCap=ctx.lineJoin='round';
  line(ctx,path,'#3e6152',2);
  for(const e of edits){
   const a=nearest(stations,e.at-e.length/2),b=nearest(stations,e.at+e.length/2);
   line(ctx,path.slice(a,b+1),'#d77327',5);
  }
  circle(ctx,path[0],4,'#468664');circle(ctx,path.at(-1),4,'#6a5750');
  cache.image=image;cache.key=key;
 }
 c.drawImage(cache.image,0,0,w,h);
 circle(c,path[i],8,'#203b32');circle(c,path[i],5,'#ffd666');
 return path;
}

// Interpolate the camera and handle position only. The mesh and exported
// edit remain on the exact installed survey samples.
export function sectionAt(rows,stations,s){
 const i=nearest(stations,s);
 const j=clamp(s<stations[i]?i-1:i,0,rows.length-2);
 const t=clamp((s-stations[j])/(stations[j+1]-stations[j]),0,1);
 return rows[j].map((p,k)=>p.map((v,d)=>v+(rows[j+1][k][d]-v)*t));
}

export function roadView(canvas,{rows,stations},at,edits,zoom){
 const {c,w,h}=context(canvas),section=sectionAt(rows,stations,at),o=section[6];
 const a=sectionAt(rows,stations,at-4)[6],b=sectionAt(rows,stations,at+4)[6];
 const dx=(b[0]-a[0])/dist(a,b),dy=(b[1]-a[1])/dist(a,b);
 const grade=(b[2]-a[2])/dist(a,b);
 const back=8*zoom,height=3.9*zoom, pitch=Math.atan(height/back*.68-grade);
 const cos=Math.cos(pitch),sin=Math.sin(pitch),f=Math.min(w*.92,h*1.08);
 function project([x,y,z]){
  const lateral=(y-o[1])*dx-(x-o[0])*dy;
  const ahead=(x-o[0])*dx+(y-o[1])*dy+back;
  const drop=o[2]+height-grade*back-z;
  const depth=ahead*cos+drop*sin;
  const k=f/Math.max(.2,depth);
  return [w/2+lateral*k,h*.5+(drop*cos-ahead*sin)*k,depth];
 }
 const sky=c.createLinearGradient(0,0,0,h);
 sky.addColorStop(0,'#c4d8d6');sky.addColorStop(.32,'#edf0df');sky.addColorStop(.55,'#bec8ab');sky.addColorStop(1,'#9ea987');
 c.fillStyle=sky;c.fillRect(0,0,w,h);
 const faces=[],ribbons=[];
 let previous;
 const here=tilt(section,angleAt(at,edits)).map(project);
 const start=nearest(stations,at-back-15),end=nearest(stations,at+140*zoom);
 for(let j=start;j<=end;j++){
  const angle=angleAt(stations[j],edits);
  const v=tilt(rows[j],angle).map(project);
  if(previous){
   for(let k=0;k<12;k++){
    const quad=[previous[k],previous[k+1],v[k+1],v[k]];
    if(quad.every(p=>p[2]<.2))continue;
    const depth=quad.reduce((s,p)=>s+p[2],0)/4;
    const lane=k>=3&&k<9;
    const color=lane?(Math.abs(angle)>.001?'#dbad6e':'#c3ad8e'):k===2||k===9?'#b59f7d':k===1||k===10?'#a69873':'#919b75';
    faces.push({depth,quad,color});
   }
   if(previous[6][2]>.4&&v[6][2]>.4){
    for(const k of [3,6,9])if(k!==6||Math.floor(stations[j]/5)%2===0)
     ribbons.push([previous[k],v[k],k===6?'#fff7dc88':Math.abs(angle)>.001?'#f8d073':'#68594099']);
   }
  }
  previous=v;
 }
 faces.sort((a,b)=>b.depth-a.depth);
 for(const q of faces){
  c.globalAlpha=clamp(1.12-q.depth/(150*zoom),.08,1);
  line(c,q.quad,q.color,1,true);
 }
 c.globalAlpha=1;
 for(const [p,q,color] of ribbons)line(c,[p,q],color,1.4);
 const handles=[here[3],here[9]];
 c.setLineDash([5,4]);line(c,section.slice(3,10).map(project),'#fff',2);c.setLineDash([]);
 line(c,here.slice(3,10),'#443d2a',6);line(c,here.slice(3,10),'#ffda50',3);
 for(const p of handles){
  circle(c,p,13,'#243d34');circle(c,p,10,'#ffdb4e');
  line(c,[[p[0]-4,p[1]-2],[p[0],p[1]-6],[p[0]+4,p[1]-2]],'#203b32',1.6);
  line(c,[[p[0]-4,p[1]+2],[p[0],p[1]+6],[p[0]+4,p[1]+2]],'#203b32',1.6);
 }
 circle(c,here[6],4,'#273f34');
 return handles;
}
