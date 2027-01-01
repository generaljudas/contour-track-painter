// Work in original survey pixels. The overview image may be much smaller.
import {guideCurve} from './survey_curve.js';
const $=id=>document.getElementById(id);
const clamp=(n,a,b)=>Math.max(a,Math.min(n,b));
const extent=s=>[s.width,s.height];
const metres=m=>m<1000?Math.round(m)+' m':(m/1000).toFixed(2)+' km';
const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

function sideLength(s){
 const [x,y]=s.resolution_m;
 return Math.min(2100,Math.floor(Math.sqrt(s.area_limit*x*y)));
}

// Endpoints need room for switchbacks beyond the straight chord. At survey
// edges shift a window inward instead of cutting off a marked endpoint.
export function areaBox(s,centre,marks=[]){
 const box=[[],[]],side=sideLength(s);
 extent(s).forEach((n,i)=>{
  const values=marks.length?marks.map(p=>p[i]):[centre[i]];
  const lo=Math.min(...values),hi=Math.max(...values),unit=s.resolution_m[i];
  const size=Math.min(n,Math.max(2,Math.floor(side/unit),Math.ceil(hi-lo+1000/unit)));
  const start=clamp(Math.floor((lo+hi-size+1)/2),0,n-size);
  box[0].push(start);box[1].push(start+size);
 });
 return box;
}

export function areaSize(s,box){
 const [w,h]=box[0].map((x,i)=>box[1][i]-x);
 const [dx,dy]=s.resolution_m;
 return {label:metres(w*dx)+' × '+metres(h*dy),
  large:w*h>s.area_limit||w*h*dx*dy>17_000_000};
}

// Limit both work per request and candidate enumeration on very large scans.
export function visibleBoxes(s,view){
 const side=sideLength(s);
 const axes=extent(s).map((n,i)=>{
  const lo=clamp(view[0][i],0,n),hi=clamp(view[1][i],0,n);
  if(lo>=hi)return [];
  const length=(hi-lo)*s.resolution_m[i];
  const count=1+Math.max(0,Math.ceil((length-side)/(.95*side)));
  const mid=(count-1)/2,step=count>1?(length-side)/(count-1):0;
  const points=[];
  for(let j=Math.max(0,Math.ceil(mid-12));j<=Math.min(count-1,mid+12);j++)
   points.push({x:(lo+hi)/2+(j-mid)*step/s.resolution_m[i],d:(j-mid)**2});
  return points;
 });
 return axes[0].flatMap(x=>axes[1].map(y=>({box:areaBox(s,[x.x,y.x]),d:x.d+y.d})))
  .sort((a,b)=>a.d-b.d).map(q=>q.box);
}

// Include a margin for small camera moves. A cached image can serve the next
// view if it still covers it at a useful resolution.
export function detailBox(s,view){
 const box=[[],[]];
 for(const [i,n] of extent(s).entries()){
  const lo=clamp(view[0][i]+.5,0,n),hi=clamp(view[1][i]+.5,0,n);
  if(hi-lo<1)return null;
  const side=Math.min(n,Math.max(256,Math.ceil((hi-lo)*1.25)));
  const from=clamp(Math.floor((lo+hi-side)/2),0,n-side);
  box[0].push(from);box[1].push(from+side);
 }
 return box;
}

// A small pan often rediscovers a road through a shifted search box.
// Ignore a repeated stretch while keeping branches and extensions.
function repeated(roads,line,units){
 const checkpoints=Array.from({length:11},(_,i)=>line[Math.round((line.length-1)*i/10)]);
 return roads.some(road=>{
  if(road.line.length<line.length*.88)return false;
  let misses=0;
  for(const [x,y] of checkpoints){
   if(!road.line.some(p=>((p[0]-x)*units[0])**2+((p[1]-y)*units[1])**2<9**2)&&++misses>1)return false;
  }
  return true;
 });
}

export class SurveyExplorer {
 constructor(owner,source,image){
  Object.assign(this,{owner,source,image,active:true,marks:[],roads:[],checked:new Set(),ends:false});
  this.width=owner.width;
  $('areaSearch').onclick=()=>this.search();
  $('areaReset').onclick=()=>this.clear();
  $('areaEnds').onclick=()=>this.clear(!this.ends);
  $('areaReturn').onclick=()=>this.resume();
  $('areaOpen').onclick=()=>this.open(this.box);
  $('areaWhole').onclick=()=>this.open(null);
  $('areaAccept').onclick=()=>this.pending?.();
  $('areaKeep').onclick=()=>{this.pending=null;this.render()};
  $('surveyBrowse').onclick=()=>this.show();
 }
 dismissChat(){
  if($('surveyWizard').getAttribute('aria-expanded')==='true')$('surveyWizard').click();
 }
 wizard(){
  const o=this.owner,{token}=o;
  const current=()=>o.dialog.open&&!o.busy&&!o.drag&&o.token===token&&o.explorer===this&&this.active;
  const roads=this.roads.map(({choices,index,id})=>{
   const {length,rise}=choices[index];
   return {id,length,rise};
  });
  const coarse=Math.max(...this.source.resolution_m)>2;
  const explorer={roads,marks:this.marks.length,coarse,full:this.source.full_grid,searching:this.searching};
  return {state:{mode:'survey',points:this.marks.length,options:[]},current,
   survey:{explorer,options:[]},sections:[],
   description:coarse?'Choose a section of this broad survey to draw on.':
    roads.length?'Ask which road is longest or drops the most, or say “show road 1”.':
     'I can look for possible roads, help you pick a start and finish, or open an area to draw on.',
   areaAction:(action,reverse)=>{
    if(!current())return;
    this.dismissChat();
    if(action==='search'&&!this.searching)return this.search();
    if(action==='ends')return this.clear(true);
    if(action==='open'&&!$('areaOpen').disabled)return this.open(this.box);
    const road=this.roads.find(r=>r.id===action);
    if(road)return this.open(road.box,reverse?{...road,reverse:true}:road);
   }};
 }
 get centre(){
  const {focus}=this.source;
  if(focus&&this.owner.origin.every((v,i)=>Math.abs(v-(extent(this.source)[i]-1)/2)<.01))return focus;
  return extent(this.source).map((n,i)=>clamp(this.owner.origin[i],0,n-1));
 }
 get box(){return areaBox(this.source,this.selection||this.centre,this.marks)}
 get detailed(){return !!this.owner.source?.area}
 get view(){
  const {map,pixel}=this.owner;
  return [pixel([0,0]),pixel([map.clientWidth,map.clientHeight])];
 }
 get searching(){return !!this.job}
 stop(){
  this.job=null;this.current=null;
 }
 clear(ends=false){
  this.stop();
  this.ends=ends;this.marks=[];this.selection=this.pending=this.cursor=null;
  this.message='';$('surveyStatus').textContent='';
  this.render();this.owner.map.focus();
 }
 escape(){
  if(this.searching){this.stop();this.message='Search stopped. Your results are still here.';this.render()}
  else if(this.pending){this.pending=null;this.render()}
  else if(this.selection||this.ends)this.clear();
  else if(this.detailed)this.resume();
 }
 show(){
  const o=this.owner;
  if(this.active||o.busy||o.drag||o.route)return;
  if($('surveyWizard').getAttribute('aria-expanded')==='true')$('surveyWizard').click();
  if(o.match)o.cancelMatch();
  if(this.active)return;
  o.stopCheck();
  if(this.width!==o.width){
   this.width=o.width;this.roads=[];this.checked.clear();this.rendered=null;
   this.message='Search again to check roads at the new width.';
  }
  this.detail={origin:o.origin,z:o.z,info:$('surveySource').textContent,status:$('surveyStatus').textContent};
  this.active=true;this.pending=null;
  Object.assign(o,this.camera);
  $('surveyStatus').textContent='';
  o.render();o.map.focus();
 }
 resume(){
  if(!this.detailed)return;
  this.dismissChat();this.stop();this.active=false;
  const o=this.owner,{origin,z,info,status}=this.detail;
  Object.assign(o,{origin,z});
  $('surveySource').textContent=info;$('surveyStatus').textContent=status;
  o.render();o.map.focus();
 }
 get protect(){
  const o=this.owner;
  return this.detailed&&(o.points.length||o.edits.length||o.undone.length||o.report);
 }
 cancelPreview(){
  const o=this.owner;
  o.match=null;this.peek=null;
  o.units=o.source.resolution_m;
  Object.assign(o,this.camera);
  this.active=true;
  o.render();o.map.focus();
 }
 async acceptPreview(){
  const o=this.owner,peek=this.peek,m=o.match;
  await o.run('Opening this road for editing…',async()=>{
   const {token}=await o.call('use_ground',{revision:peek.revision});
   const {origin,z}=o;
   this.peek=null;
   o.setGround(token,peek.source,peek.image);
   o.setGuide(peek.marks);
   Object.assign(o,{origin,z,match:m});
   o.commitMatch();
  });
 }
 async preview(box,road,marks,camera){
  const o=this.owner;
  const result=await o.call('preview_area',{bounds:box,trace:!road,width_m:o.width,
   ...(marks.length?{route_pixels:marks,snap_m:clamp(12/camera.z,14,40)}:{})});
  if(!result.preview){
   this.message='';
   throw Error(result.message);
  }
  const image=new Image();
  image.src=result.preview;await image.decode();
  this.peek={image,source:result.source,revision:result.revision,marks};
  this.active=false;this.camera=camera;this.hover=this.cursor=null;
  o.units=result.source.resolution_m;
  const choices=road?.choices??result.choices;
  o.match={choices,area:true,number:road?.id,original:road?.index,reverse:road?.reverse,section:road?.section};
  o.showMatch(road?.index??0);
 }
 async open(box,road=null,trace=false){
  const o=this.owner;
  if(!this.active||o.busy||o.drag)return;
  this.dismissChat();this.stop();
  const marks=(road&&!road.section)||!box?[]:this.marks.map(p=>p.map((v,i)=>v-box[0][i]));
  const load=async()=>{
   this.pending=null;
   const camera={origin:o.origin,z:o.z};
   await o.run(trace?'Following the survey at full detail…':'Loading measured ground…',async()=>{
    if(road||trace)return this.preview(box,road,marks,camera);
    const {token,source,preview}=await o.call('open_area',box?{bounds:box}:{whole:true});
    const image=new Image();
    image.src=preview;await image.decode();
    this.active=false;this.camera=camera;this.hover=this.cursor=null;
    o.setGround(token,source,image);
    if(marks.length){
     o.setGuide(marks);
     o.tool=marks.length>1?'insert':'create';
    }
   });
  };
  if(!road&&!trace&&this.protect){
   this.pending=load;this.render();$('areaAccept').focus();return;
  }
  await load();
 }
 async search(){
  const o=this.owner;
  if(o.busy||o.drag||!this.active)return;
  this.dismissChat();
  if(this.searching){this.escape();return}
  if($('areaSearch').disabled)return;
  if(this.marks.length===2){
   const [a,b]=this.marks.map(q=>this.nearest(o.screen(q),true));
   if(a&&b&&a.road===b.road&&this.marks.every((q,i)=>distance(o.screen(q),[a,b][i].point)<.5)){
    // The user chose two places on an existing line. Keep that line exactly
    // between those places, including the original branch at a junction.
    const road=a.road,guide=road.choices[road.index].points;
    const full=guideCurve(guide,this.source.resolution_m).line;
    const where=this.marks.map(mark=>{
     const local=mark.map((v,i)=>v-road.box[0][i]);
     return full.reduce((k,p,i)=>distance(p,local)<distance(full[k],local)?i:k,0);
    });
    const [i,j]=where;
    if(Math.abs(full[i][2]-full[j][2])<80){
     this.message='Move the marks farther apart to keep at least 80 m of road.';this.render();return;
    }
    const end=full.length-1;
    return this.open(road.box,{...road,reverse:i>j,section:i>j?[end-i,end-j]:[i,j]});
   }
  }
  if(this.ends||this.selection)return this.open(this.box,null,true);
  const pending=visibleBoxes(this.source,this.view).filter(b=>!this.checked.has(String(b)));
  const boxes=pending.slice(0,6);
  if(!boxes.length){
   this.message='Pan or zoom to explore another area, or click a spot on the map.';
   this.render();return;
  }
  const job=this.job={};
  this.pending=null;
  $('surveyStatus').textContent='';
  const before=this.roads.length;
  try{
   for(const [i,box] of boxes.entries()){
    this.current=box;
    this.message='Checking area '+(i+1)+' of '+boxes.length+'…';
    this.render();
    const {choices}=await o.call('search_area',{bounds:box,width_m:o.width});
    if(this.job!==job||!o.dialog.open||o.explorer!==this)return;
    this.checked.add(String(box));
    for(const [index,c] of choices.entries()){
     const curve=guideCurve(c.points,this.source.resolution_m);
     const line=curve.line.filter((_,i,a)=>i%4===0||i===a.length-1).map(([x,y])=>[x+box[0][0],y+box[0][1]]);
     if(!repeated(this.roads,line,this.source.resolution_m))this.roads.push({box,line,choices,index,id:this.roads.length+1});
    }
   }
   this.message=(before===this.roads.length?'No new road stood out. ':this.roads.length+' possible '+(this.roads.length===1?'road. ':'roads. '))+
    (pending.length>boxes.length?'Keep searching or choose a line.':'Zoom or pan to explore elsewhere.');
  }catch(error){
   if(this.job===job)this.message=error.message;
  }finally{
   if(this.job===job){this.stop();this.render()}
  }
 }
 select(p){
  const {pixel,screen}=this.owner;
  const q=pixel(p);
  if(q.some((x,i)=>x<0||x>=extent(this.source)[i]))return;
  const v=this.position(p);
  this.cursor=null;
  this.pending=null;
  if(this.ends){
   if(this.marks.length===2)this.marks=[];
   if(!this.marks.length||distance(screen(this.marks[0]),p)>3)this.marks.push(v);
  }else{
   const road=this.nearest(p)?.road;
   if(road){this.open(road.box,road);return}
   this.selection=v;
  }
  this.stop();this.message='';$('surveyStatus').textContent='';this.render();
 }
 nearest(p,snap=false){
  // The same visible hit target works even when a mouse pixel spans many
  // metres. Snap only to a surveyed line already shown, never an unseen one.
  let best=snap?Math.min(11,220*this.owner.z):12,found=null;
  for(const road of this.roads){
   if(!snap&&road.label&&distance(p,road.label)<14)return {road};
   const line=road.line.map(this.owner.screen);
   for(let i=1;i<line.length;i++){
    const [x,y]=line[i-1],u=line[i][0]-x,v=line[i][1]-y;
    const t=clamp(((p[0]-x)*u+(p[1]-y)*v)/(u*u+v*v||1),0,1);
    const point=[x+u*t,y+v*t],d=distance(p,point);
    if(d<best){found={road,point};best=d}
   }
  }
  return found;
 }
 position(p){
  const screen=this.ends&&this.nearest(p,true)?.point||p;
  return this.owner.pixel(screen).map((v,i)=>clamp(v,0,extent(this.source)[i]-1));
 }
 move(p){
  const o=this.owner;
  if(!this.ends||o.drag||o.busy)return;
  const nearby=p&&this.nearest(p,true);
  if(!nearby&&!this.cursor)return;
  this.cursor=nearby;
  if(nearby)$('surveyMapHint').textContent='Mark '+(this.marks.length===1?'B':'A')+' on road '+nearby.road.id;
  else this.hint();
  o.draw();
 }
 hint(){
  const n=this.marks.length;
  $('surveyMapHint').textContent=this.ends?(n===2?'Drag A or B to adjust  ·  Esc to clear':n?'Click to set B  ·  Scroll to zoom':'Click to set A  ·  Scroll to zoom'):
   'Click to choose an area  ·  Drag to pan  ·  Scroll to zoom';
 }
 results(){
  const list=$('areaResults');
  if(this.rendered===this.roads.length)return;
  this.rendered=this.roads.length;
  list.replaceChildren();
  for(const road of this.roads){
   const c=road.choices[road.index];
   const item=document.createElement('button'),number=document.createElement('b');
   number.textContent=road.id;
   item.append(number,metres(c.length)+'  ·  '+(c.rise>0?'+':'')+Math.round(c.rise)+' m elevation');
   item.title='Preview this road in detail';
   item.onmouseenter=item.onfocus=()=>{this.hover=road;this.owner.draw()};
   item.onmouseleave=item.onblur=()=>{this.hover=null;this.owner.draw()};
   item.onclick=()=>this.open(road.box,road);
   list.append(item);
  }
 }
 render(){
  const o=this.owner,s=this.source,n=this.marks.length,chosen=this.ends||this.selection;
  const size=areaSize(s,this.box),coarse=Math.max(...s.resolution_m)>2;
  const hasGuide=this.protect;
  $('surveyTitle').textContent='Explore the survey';
  $('surveySource').textContent=s.filename+'  /  '+metres(s.width*s.resolution_m[0])+' × '+metres(s.height*s.resolution_m[1]);
  $('areaSearch').textContent=this.searching?'Stop searching':this.ends?(n===2?'Follow road from A to B':n?'Trace from A':'Mark a start on the map'):
   chosen?'Find roads here':this.checked.size?'Find more roads in view':'Find roads in view';
  $('areaSearch').disabled=!this.searching&&(!!this.pending||size.large||this.ends&&!n);
  $('areaSearch').hidden=coarse;
  $('areaEnds').setAttribute('aria-pressed',String(this.ends));
  $('areaEnds').textContent=this.ends?'Explore freely':'Pick start and finish';
  $('areaReset').hidden=!this.selection&&!n;
  $('areaReset').textContent=n?'Clear marks':'Clear area selection';
  $('areaHint').textContent=coarse?'This grid is too coarse for road detection. Choose an area to draw.':
   size.large?'These marks cover too much ground. Move them closer together.':
   this.ends?n===2?'Drag either end to move it, or click elsewhere to start over.':n?'Click a finish, or trace a road from A.':this.roads.length?'Click near a gold line to snap A to it, or click anywhere on the terrain.':'Click where you want the road to start.':
   chosen?'Search the outlined area or open it to place points yourself.':
   'Try up to six areas at a time. Click a spot to focus the search or pick a numbered line to see it up close.';
  $('areaProgress').textContent=this.message||'';
  $('areaOpen').textContent=n?'Open area with marks':'Open area to draw';
  $('areaOpen').disabled=size.large||!!this.pending;
  $('areaWhole').hidden=!s.full_grid;
  $('areaWhole').disabled=!!this.pending;
  $('areaReturn').hidden=!this.detailed;
  $('areaReturn').textContent=hasGuide?'Return to my line':'Return to area';
  $('areaReplace').hidden=!this.pending;
  this.hint();
  $('surveyLength').textContent=this.ends&&n===2?metres(Math.hypot(...this.marks[0].map((v,i)=>(v-this.marks[1][i])*s.resolution_m[i])))+' apart':size.label;
  $('surveyInfo').textContent=chosen?'Only this box opens at full detail.':'Click to move the box. Open it to draw, follow a GPX or adjust a line.';
  if(o.map.style)o.map.style.cursor=this.ends?'crosshair':'grab';
  this.results();
  o.draw();
 }
 mapDetail(c){
  const o=this.owner,s=this.source;
  if(!o.map.isConnected)return;
  const level=Math.max(...extent(s))/1900;
  const box=level>1.2&&level*o.z*Math.max(...s.resolution_m)>.9&&detailBox(s,this.view);
  const width=b=>Math.max(...b[1].map((x,i)=>x-b[0][i]));
  const prior=this.patch;
  if(box&&prior?.image){
   const [a,b]=prior.box.map(p=>o.screen(p.map(v=>v-.5)));
   const args=[a[0],a[1],b[0]-a[0],b[1]-a[1]];
   // Replace the coarse patch completely. A native hole must be transparent.
   c.clearRect(...args);c.drawImage(prior.image,...args);
  }
  const key=box&&String(box);
  if(this.mapKey===key)return;
  clearTimeout(this.mapTimer);
  this.mapKey=key;
  if(!box||s.cloud&&width(box)>1900)return;
  if(prior?.image&&width(prior.box)<=Math.max(1900,width(box)*1.4)&&
     this.view.every((pt,j)=>pt.every((p,i)=>j?Math.min(p+.5,extent(s)[i])<=prior.box[1][i]:
      Math.max(p+.5,0)>=prior.box[0][i])))return;
  // Let the user finish moving the map, then load one sharper local
  // hillshade. Ignore replies after a pan, a source change or a new search.
  const {token}=o;
  const current=()=>o.explorer===this&&this.active&&o.dialog.open&&this.mapKey===key&&o.token===token;
  this.mapTimer=setTimeout(async()=>{
   if(!current())return;
   if(o.busy||o.drag||this.searching||this.loading){this.mapKey=null;return}
   this.loading=true;
   try{
    const result=await o.call('map_detail',{bounds:box});
    if(!current()||!result.preview)return;
    const image=new Image();image.src=result.preview;await image.decode();
    if(current())this.patch={image,box};
   }catch{
    // Navigation is still possible on the overview. Explicit area requests
    // report any input change or unsupported ground without losing the guide.
   }finally{
    this.loading=false;
    if(o.explorer===this&&this.active&&o.dialog.open&&!o.busy)o.draw();
   }
  },260);
 }
 draw(c,path,endMark){
  this.mapDetail(c);
  const {screen}=this.owner,box=this.current||this.box;
  const [a,b]=box.map(p=>screen(p.map(x=>x-.5)));
  const rect=[a[0],a[1],b[0]-a[0],b[1]-a[1]];
  c.fillStyle='#ffdb5820';c.fillRect(...rect);
  c.strokeStyle='#19372f';c.lineWidth=4;c.strokeRect(...rect);
  c.strokeStyle=this.selection||this.ends||this.current?'#ffda63':'white';c.lineWidth=2;c.strokeRect(...rect);
  const labels=[];
  for(const road of this.roads){
   const pts=road.line.map(screen),active=this.hover===road;
   path(c,pts,'#35280e',active?9:6);
   path(c,pts,active?'white':'#ffd761',active?6:3);
   const places=[.5,.33,.67,.2,.8].map(f=>pts[Math.round((pts.length-1)*f)]);
   const p=road.label=(places.find(v=>labels.every(q=>distance(q,v)>=25))||places[0]).slice();
   const mid=p.slice();
   while(labels.some(q=>distance(q,p)<25))p[1]-=25;
   if(p[1]!==mid[1])path(c,[mid,p],'#493309',1.5);
   labels.push(p);
  }
  const {area,resolution_m:units}=this.owner.source;
  if(area&&this.owner.points.length>1){
   const current=this.owner.curve.line.map(p=>screen(area[0].map((v,i)=>v+(p[i]+.5)*units[i]/this.source.resolution_m[i]-.5)));
   path(c,current,'#102c22',6);path(c,current,'#64efb4',3);
  }
  for(const road of this.roads){
   const p=road.label,active=this.hover===road;
   c.beginPath();c.arc(...p,12,0,Math.PI*2);c.fillStyle=active?'white':'#ffe097';c.fill();
   c.lineWidth=2;c.strokeStyle='#493309';c.stroke();c.fillStyle='#35280e';
   c.font='bold 12px Segoe UI';c.textAlign='center';c.fillText(road.id,p[0],p[1]+4);
  }
  if(this.cursor){
   c.beginPath();c.arc(...this.cursor.point,7,0,Math.PI*2);
   c.fillStyle=this.marks.length===1?'#8d4625':'#24543b';c.fill();
   c.lineWidth=2;c.strokeStyle='white';c.stroke();
  }
  const pins=this.marks.map(screen);
  if(pins.length===2){
   c.setLineDash([6,5]);path(c,pins,'#192e2b',4);path(c,pins,'white',2);c.setLineDash([]);
  }
  pins.forEach((p,i)=>endMark(c,p,!i));
 }
}
