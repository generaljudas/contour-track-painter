const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
const rad=Math.PI/180;

function interpolate(values,t){
 const k=clamp(t,0,1)*(values.length-1);
 const i=Math.min(Math.floor(k),values.length-2);
 return values[i]+(values[i+1]-values[i])*(k-i);
}
export function widthAt(s,e){
 return e.widths?interpolate(e.widths,.5+(s-e.at)/e.length):e.width??0;
}
export function resizeWidths(e,length){
 const count=Math.max(2,Math.ceil(length/2));
 return Array.from({length:count+1},(_,i)=>interpolate(e.widths,i/count));
}

function contribution(s,e){
 if(Math.abs(s-e.at)>=e.length/2)return 0;
 if(!e.samples){
  const t=clamp(1.5-3*Math.abs(s-e.at)/e.length,0,1);
  return e.degrees*t*t*(3-2*t);
 }
 return interpolate(e.samples,.5+(s-e.at)/e.length);
}
export function manualAngle(s,edits){
 return edits.reduce((a,e)=>e.samples?a:a+contribution(s,e),0);
}
function combined(s,edits){
 let angle=0,weight=0,width=0;
 for(const e of edits){
  const part=contribution(s,e);
  angle+=part;
  if(part)width+=widthAt(s,e)*Math.abs(part);
  weight+=Math.abs(part);
 }
 return {angle,width:weight?width/weight:0,weight};
}
export function profileAt(s,edits){
 const {angle,width}=combined(s,edits);
 return {angle:clamp(angle,-16,16),width};
}
export function angleAt(s,edits){return profileAt(s,edits).angle}

// Use the sketch editor's two-metre stroke sampler. Store one reversible
// pass, including its eased ends, independently of the manual turn length.
export function movingPass(banking,length,underlying=[],defaultWidth=0){
 // The brush sets the desired angle. Store only the difference from the
 // existing banks, so picking up their current angle doesn't double it.
 const cache=new Map();
 function base(t){
  if(!cache.has(t))cache.set(t,combined(t*length,underlying));
  return cache.get(t);
 }
 const stroke=banking.stroke({length,curves:{camber:t=>base(t).angle}});
 const spacing=length/Math.ceil(length/2);
 return {
  add(s,value){stroke.add(s,clamp(value,-16,16))},
  edit(){
   const keys=stroke.finish([]).filter(([t])=>t*length>=5&&(1-t)*length>=5);
   if(keys.length<3)return null;
   const start=keys[0][0]*length,span=(keys.length-1)*spacing;
   const samples=keys.map(([position,a],i)=>{
    // Near timing gates the normal run-in or run-out can be truncated.
    const t=clamp(Math.min(i,keys.length-1-i)*spacing/16,0,1);
    const weight=start<5+spacing||start+span>length-5-spacing?t*t*(3-2*t):1;
    const delta=a-base(position).angle;
    return Math.round(delta*weight*10000)/10000;
   });
   samples[0]=samples[samples.length-1]=0;
   if(!samples.some(Boolean))return null;
   const edit={at:start+span/2,length:span,samples};
   const widths=keys.map(([t])=>{
    const {weight,width}=base(t);
    return weight?clamp(width,0,18):defaultWidth;
   });
   if(!widths.every(w=>w===widths[0])||widths[0]>0&&widths[0]<6)edit.widths=widths;
   else if(widths[0])edit.width=widths[0];
   return edit;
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
// The brush adds a gradient to an already banked road. Measure across the
// lane edges so changing the shoulder width cannot change the reading.
export function crossSlope(row){
 const mid=Math.floor(row.length/2),left=row[mid-3],right=row[mid+3];
 return Math.atan2(left[2]-right[2],dist(left,right))/rad;
}
export function tilt(row,angle,width=0){
 if(!angle)return row;
 const slope=Math.tan(angle*rad),mid=Math.floor(row.length/2);
 const left=row[mid-3],right=row[mid+3],lane=dist(right,left);
 const arms=row.map(p=>((p[0]-row[mid][0])*(right[0]-left[0])+(p[1]-row[mid][1])*(right[1]-left[1]))/lane);
 return row.map(([x,y,z],j)=>{
  if(Math.abs(j-mid)<=3)return [x,y,z-slope*arms[j]];
  const side=Math.sign(j-mid),d=Math.abs(arms[j]);
  const edge=Math.abs(arms[mid+3*side]),seam=Math.abs(arms[mid+mid*side]);
  // Approximate the build's triangle fit for interactive scrubbing. A
  // squeezed verge follows the lane instead of drawing a vertical wall.
  if(mid===9&&seam-edge<1.5){
   return [x,y,z-slope*side*edge*clamp(1-(d-edge)/3,0,1)];
  }
  function fade(start,end){
   const t=clamp((d-start)/Math.max(end-start,1e-8),0,1);
   return 1-t*t*(3-2*t);
  }
  const legacy=edge*fade(edge,Math.abs(arms[mid+6*side]));
  const radius=Math.min(Math.max(edge,width/2),edge+(seam-edge)*2/3);
  const mix=Math.min(width/6,1);
  const amount=side*((1-mix)*legacy+mix*d*fade(radius,seam));
  return [x,y,j===0||j===row.length-1?z:z-slope*amount];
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
export function mapView(canvas,{rows,stations},i,edits,selection=-1){
 const {c,w,h}=context(canvas);
 let cache=maps.get(canvas);
 if(!cache||cache.rows!==rows||cache.w!==w||cache.h!==h){
  const x=rows.map(row=>row[Math.floor(row.length/2)][0]),y=rows.map(row=>row[Math.floor(row.length/2)][1]);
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
 const selected=edits[selection];
 if(selected){
  const a=nearest(stations,selected.at-selected.length/2),b=nearest(stations,selected.at+selected.length/2);
  line(c,path.slice(a,b+1),'#006c68',7);
 }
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

// Follow the tilted cross-section right up to the requested brush edges.
// Interpolate between vertices so the guide moves even on a sparse verge.
export function widthGuide(row,width){
 const mid=Math.floor(row.length/2),origin=row[mid];
 function side(step){
  const points=[];
  for(let j=mid+step;row[j];j+=step){
   const p=row[j-step],q=row[j],d=dist(origin,q);
   if(d>=width/2){
    const start=dist(origin,p),t=(width/2-start)/(d-start);
    points.push(p.map((v,k)=>v+t*(q[k]-v)));
    break;
   }
   points.push(q);
  }
  return points;
 }
 return [...side(-1).reverse(),origin,...side(1)];
}

// Split both verges on the tilted surface before projection. Each row
// owns its fractional edge, even if it crosses several columns in a frame.
export function bankRow(row,width){
 const mid=Math.floor(row.length/2),origin=row[mid];
 const outside=row.slice(),extensions=[];
 const guide=width>0?widthGuide(row,width):null;
 for(const step of [-1,1]){
  const lane=mid+3*step,edge=guide&&(step===-1?guide[0]:guide.at(-1));
  const extension=[row[lane]];
  if(edge&&dist(origin,edge)>dist(origin,row[lane])){
   for(let k=lane+step;row[k]&&dist(origin,row[k])<width/2;k+=step){
    extension.push(row[k]);outside[k]=edge;
   }
   extension.push(edge);
   outside[lane]=edge;
  }
  extensions.push(extension);
 }
 return {outside,extensions};
}

// A pass can have a full bank width right up to its last non-zero
// angle. Ease the coloured shoulder into the lane at that boundary
// instead of dropping the entire highlight in a single survey row.
// The tilt, width readout and editing guide still use the exact profile.
const highlightTaper=18;
export function bankHighlight(stations,profiles,j,lane){
 const width=profiles[j].width;
 if(!width&&profiles[j-1]?.width&&profiles[j+1]?.width){
  return (profiles[j-1].width+profiles[j+1].width)/2;
 }
 if(width<=lane)return width;
 let edge=width;
 for(const step of [-1,1]){
  for(let k=j+step;profiles[k];k+=step){
   const t=Math.abs(stations[k]-stations[j])/highlightTaper;
   if(t>=1)break;
   if(profiles[k].width>lane)continue;
   // A single level sample inside a pass is not a bank boundary.
   if(profiles[k+step]?.width>lane)continue;
   edge=Math.min(edge,lane+(width-lane)*t*t*(3-2*t));
   break;
  }
 }
 return edge;
}

export function roadView(canvas,{rows,stations,stage_version,landscape},at,edits,zoom,brushWidth=0){
 const {c,w,h}=context(canvas),section=sectionAt(rows,stations,at),mid=Math.floor(section.length/2),o=section[mid];
 const a=sectionAt(rows,stations,at-4)[mid],b=sectionAt(rows,stations,at+4)[mid];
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
 const forest=stage_version?.surround==='forest_360';
 const backdrop=landscape?.(canvas,w,h,{
  eye:[o[0]-dx*back,o[1]-dy*back,o[2]+height-grade*back],
  forward:[dx*cos,dy*cos,-sin],right:[-dy,dx,0],up:[dx*sin,dy*sin,cos],tx:w/(2*f),ty:h/(2*f)
 });
 if(backdrop)c.drawImage(backdrop,0,0,w,h);
 else{
  const sky=c.createLinearGradient(0,0,0,h);
  sky.addColorStop(0,'#91bcd0');sky.addColorStop(.32,forest?'#edf0df':'#ffebc9');
  c.fillStyle=sky;c.fillRect(0,0,w,h);
  const colors=forest?['#91acb4','#698d8c','#446959','#5c7548']:['#d4b399','#c49372','#d8a372','#e6b982'];
  for(let i=0;i<colors.length;i++){
   const ridge=[[0,h]];
   for(let x=0;x<w+4;x+=4){
    const a=Math.atan2(dy,dx)+Math.atan((x-w/2)/f)+i*3;
    const relief=.04*Math.sin(8*a)+.018*Math.sin(17*a)+.009*Math.sin(33*a);
    const trees=forest&&i>=2 ? .04*Math.pow(Math.abs(Math.cos(256*a)),4):0;
    ridge.push([x,h*(.19+.06*i+relief*(forest?1.5:1)-trees)-f*(pitch-.31)]);
   }
   line(c,[...ridge,[w,h]],colors[i],1,true);
  }
 }
 const shoulders=forest?['#898567','#768052','#5c7548']:['#cbac83','#d7b181','#e6b982'];
 const faces=[],ribbons=[];
 function face(points,color){
  if(points.every(p=>p[2]<.2))return;
  const depth=points.reduce((s,p)=>s+p[2],0)/points.length;
  faces.push({depth,points,color});
 }
 let previous;
 const current=profileAt(at,edits);
 const tilted=tilt(section,current.angle,current.width);
 const start=nearest(stations,at-back-15),end=nearest(stations,at+140*zoom);
 const profiles=[];
 const lo=Math.max(0,nearest(stations,stations[start]-highlightTaper)-2);
 const hi=Math.min(rows.length-1,nearest(stations,stations[end]+highlightTaper)+2);
 for(let j=lo;j<=hi;j++)profiles[j]=profileAt(stations[j],edits);
 for(let j=start;j<=end;j++){
  const {angle,width}=profiles[j];
  const row=tilt(rows[j],angle,width),v=row.map(project);
  const laneWidth=dist(row[mid-3],row[mid+3]);
  const highlight=bankHighlight(stations,profiles,j,laneWidth);
  const {outside,extensions}=bankRow(row,highlight);
  const verge=outside.map((p,k)=>p===row[k]?v[k]:project(p));
  const banks=extensions.map(side=>side.map(project));
  if(previous){
   const color=Math.abs(angle)>.001||highlight>0?'#dbad6e':forest?'#696a61':'#ac896a';
   for(let k=0;k<v.length-1;k++){
    const lane=k>=mid-3&&k<mid+3;
    const a=lane?previous.v:previous.verge,b=lane?v:verge;
    if(!lane&&previous.outside[k]===previous.outside[k+1]&&outside[k]===outside[k+1])continue;
    face([a[k],a[k+1],b[k+1],b[k]],lane?color:k===mid-4||k===mid+3?shoulders[0]:k===mid-5||k===mid+4?shoulders[1]:shoulders[2]);
   }
   for(let side=0;side<2;side++){
    const a=previous.banks[side],b=banks[side];
    if(a.length+b.length>2)face([...a,...b.slice().reverse()],color);
   }
   if(previous.v[mid][2]>.4&&v[mid][2]>.4){
    for(const k of [mid-3,mid,mid+3])if(k!==mid||Math.floor(stations[j]/5)%2===0)
     ribbons.push([previous.v[k],v[k],k===mid?'#fff7dc88':Math.abs(angle)>.001?'#f8d073':'#68594099']);
   }
  }
  previous={v,verge,banks,outside};
 }
 faces.sort((a,b)=>b.depth-a.depth);
 for(const q of faces){
  c.globalAlpha=backdrop?clamp(1.1-q.depth/(70*zoom),0,1):clamp(1.12-q.depth/(150*zoom),.08,1);
  if(backdrop&&q.color!=='#dbad6e')c.globalAlpha*=shoulders.includes(q.color) ? .16 : .35;
  line(c,q.points,q.color,1,true);
 }
 c.globalAlpha=1;
 for(const [p,q,color] of ribbons)line(c,[p,q],color,1.4);
 if(brushWidth){
  const guide=widthGuide(tilted,brushWidth).map(project);
  line(c,guide,'#203b32',7);line(c,guide,'#ffda50',3);
  for(const p of [guide[0],guide.at(-1)]){
   circle(c,p,12,'#203b32');circle(c,p,9,'#ffda50');
   line(c,[[p[0]-5,p[1]],[p[0]+5,p[1]]],'#203b32',2);
  }
  return [];
 }
 const here=tilted.map(project);
 const handles=[here[mid-3],here[mid+3]];
 c.setLineDash([5,4]);line(c,section.slice(mid-3,mid+4).map(project),'#fff',2);c.setLineDash([]);
 line(c,here.slice(mid-3,mid+4),'#443d2a',6);line(c,here.slice(mid-3,mid+4),'#ffda50',3);
 for(const p of handles){
  circle(c,p,13,'#243d34');circle(c,p,10,'#ffdb4e');
  line(c,[[p[0]-4,p[1]-2],[p[0],p[1]-6],[p[0]+4,p[1]-2]],'#203b32',1.6);
  line(c,[[p[0]-4,p[1]+2],[p[0],p[1]+6],[p[0]+4,p[1]+2]],'#203b32',1.6);
 }
 circle(c,here[mid],4,'#273f34');
 return handles;
}
