import {navigationDelta} from "./navigation.js";
import {Survey,View,ink,tint} from "./map.js";
import {CollaborationUI} from "./collaboration_ui.js";
import {WorkflowUI} from "./workflow_ui.js";
import {singlePlacement} from "./placement.js";
import {FirstTrackGuide, installToolTips} from "./guide.js";
let workUI,lastEditTool="paint";
const guide=new FirstTrackGuide({isDismissed:()=>rpc('guide.status',{}),dismissForever:()=>rpc('guide.dismiss',{}),onError:message=>note(message)});
installToolTips();
const $=id=>document.getElementById(id), view=new View($("map")),ctx={assets:new Map(),tool:"paint",radius:9,base:true,edits:true,contour:true,removed:new Set(),cursor:null};
const settings={radius:9,density:6,randomness:65,size:100},groups=Object.keys(ink);
let savedRevision,chosen,doc,stage,gesture,space=false,history=[],future=[],serial=0,saveChain=Promise.resolve(),loadToken=0,loading=false,limit=36,raf=0,brushCount=0,pendingChanges=false,buildJob;
const note=t=>{$("status").textContent=t};
async function api(url,body){let r=await fetch(url,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});if(!r.ok){let t=await r.text();try{t=JSON.parse(t).error}catch{}throw Error(t)}return r}
const json=async(u,d)=>(await api(u,d)).json();
async function rpc(method,params){const result=await json('/api/v1/rpc',{jsonrpc:'2.0',id:crypto.randomUUID(),method,params});if(result.error)throw Error(result.error.message);return result.result;}
async function checkpoint(name,replaceDraft){
 if(gesture)finish(null,false);const copy=clone(doc),version=serial;
 const task=saveChain.catch(()=>{}).then(()=>rpc(replaceDraft?'draft.replace':'draft.create',replaceDraft?{project:copy,expected_revision:savedRevision,id:replaceDraft.id,expected_draft_revision:replaceDraft.revision}:{project:copy,expected_revision:savedRevision,name})).then(result=>{savedRevision=result.revision;return result;});
 saveChain=task;
 try{const result=await task;if(serial===version&&doc.stage===copy.stage){pendingChanges=false;$('saveStatus').textContent='Draft saved';}return result;}
 catch(e){$('saveStatus').textContent='Draft save failed';throw e;}
}
async function restoreDraft(id){
 if(pendingChanges&&!confirm('Discard unsaved changes and open this draft?'))throw Error('Draft opening cancelled.');await saveChain.catch(()=>{});const result=await rpc('draft.restore',{stage:doc.stage,id,expected_revision:savedRevision});
 doc=result.project;savedRevision=result.revision;serial++;pendingChanges=false;history=[];future=[];refresh();syncFar();syncRoadWidth();$('saveStatus').textContent='Draft opened';return result;
}
window.contourClose=async()=>{
 if(gesture)finish(null,false);
 await saveChain.catch(()=>{});
 if(pendingChanges&&!confirm('Discard unsaved changes and close? Choose Cancel to keep painting or save your draft.')){
  window.chrome.webview.postMessage({type:'close-cancelled'});return;
 }
 pendingChanges=false;
 window.chrome.webview.postMessage({type:'close-ready'});
};

const navigationKeys=new Set();
let navigationFrame=0,navigationTime=0,navigationSpeed=1;
try{
 const saved=Number(localStorage.getItem('contour.navigationSpeed'));
 if(saved>=.25&&saved<=4)navigationSpeed=saved;
}catch{}
function navigationBlocked(){
 const element=document.activeElement;
 return !!document.querySelector('dialog[open]')||element?.isContentEditable||
  /TEXTAREA|SELECT/.test(element?.tagName)||element?.tagName==='INPUT'&&!['range','checkbox','button'].includes(element.type);
}
function stopNavigation(){
 navigationKeys.clear();cancelAnimationFrame(navigationFrame);navigationFrame=0;
}
function navigate(time){
 navigationFrame=0;
 if(!navigationKeys.size||navigationBlocked()||loading||!doc){stopNavigation();return;}
 const seconds=Math.max(0,Math.min(.05,(time-navigationTime)/1000));
 navigationTime=time;
 if(view.mode==='driver'){
  const direction=Number(navigationKeys.has('w'))-Number(navigationKeys.has('s'));
  if(direction)jump(Math.max(0,Math.min(stage.length,view.station+direction*60*navigationSpeed*seconds)));
 }else{
  const delta=navigationDelta(navigationKeys,seconds,navigationSpeed,view.z);
  view.x+=delta.x;view.y+=delta.y;
  if(gesture&&!gesture.pan&&!gesture.single&&ctx.cursor)strokeMove(...view.world(...ctx.cursor));
  redraw();
 }
 navigationFrame=requestAnimationFrame(navigate);
}
$('navigationSpeed').value=navigationSpeed;
$('navigationSpeedOut').textContent=navigationSpeed+'x';
$('navigationSpeed').oninput=e=>{
 navigationSpeed=Number(e.target.value);
 $('navigationSpeedOut').textContent=navigationSpeed+'x';
 try{localStorage.setItem('contour.navigationSpeed',navigationSpeed);}catch{}
};
document.addEventListener('keydown',e=>{
 const key=e.key.toLowerCase();
 if(!['w','a','s','d'].includes(key)||e.ctrlKey||e.metaKey||e.altKey||navigationBlocked()||loading||!doc)return;
 e.preventDefault();navigationKeys.add(key);
 if(!navigationFrame){navigationTime=performance.now();navigationFrame=requestAnimationFrame(navigate);}
});
document.addEventListener('keyup',e=>{
 navigationKeys.delete(e.key.toLowerCase());
 if(!navigationKeys.size)stopNavigation();
});
document.addEventListener('focusin',()=>{if(navigationBlocked())stopNavigation();});
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopNavigation();});
function redraw(dirty=true){if(dirty)view.dirty=true;if(!raf)raf=requestAnimationFrame(()=>{raf=0;view.draw(ctx);drawTestWindow();let m=10;while(m*view.z<30)m*=2;while(m*view.z>115)m/=2;$("scale").textContent=m+" m";$("scale").style.width=m*view.z+"px";$("scale").hidden=view.mode==="driver"})}
function refresh(){ctx.doc=doc;ctx.removed=new Set(doc.removed);$("changes").textContent=doc.added.length+" painted  ·  "+doc.removed.length+" removed";$("undo").disabled=!history.length;$("redo").disabled=!future.length;redraw()}
function clone(x){return JSON.parse(JSON.stringify(x))}
function snapshot(){return {added:[...doc.added],removed:[...doc.removed],far_away:doc.far_away?{...doc.far_away}:null,road_texture_width_m:doc.road_texture_width_m??null}}
function changed(){
 serial++;pendingChanges=true;$('saveStatus').textContent='Unsaved changes';refresh();workUI?.render();
}
function record(before){history.push(before);if(history.length>45)history.shift();future=[];changed()}
function syncRoadWidth(){
 const width=doc?.road_texture_width_m;
 $('roadWidthEnabled').checked=width!=null;
 $('roadWidth').disabled=width==null;
 $('roadWidth').value=width??2;
 $('roadWidthOut').textContent=width==null?'Current appearance':width+' m per side';
}
function changeRoadWidth(){
 if(!doc||loading)return;
 const before=snapshot();
 doc.road_texture_width_m=$('roadWidthEnabled').checked?Number($('roadWidth').value):null;
 syncRoadWidth();record(before);
}
$('roadWidthEnabled').onchange=changeRoadWidth;
$('roadWidth').oninput=()=>{$('roadWidthOut').textContent=$('roadWidth').value+' m per side';};
$('roadWidth').onchange=changeRoadWidth;
const farPaths={elatia_a:'/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountA',elatia_b:'/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountB'};
const surroundOptions=[['','No added background'],['wales_360','Wales · rolling hills'],['elatia_360','Elatia · dry mountains'],['loutraki_360','Loutraki · rugged mountains']];
function syncFar(){
 const imported=doc?.stage?.startsWith('lidar-'),f=doc?.far_away;
 const options=imported?surroundOptions:[['','Current background'],['elatia_a','Greece - Elatia mountains A'],['elatia_b','Greece - Elatia mountains B']];
 $('farPreset').replaceChildren(...options.map(([value,label])=>new Option(label,value)));
 $('farPreset').value=f?.preset||'';$('farControls').hidden=imported||!f;
 $('farSurroundNote').hidden=!imported;
 $('farDescription').textContent=imported?'Surround your track with distant scenery from ACR.':'Place one distant Greece mountain model beyond the survey.';
 if(!f||imported)return;
 $('farSide').value=f.side;$('farDistance').value=f.distance_m;$('farSize').value=Math.round(f.scale*100);
 $('farStation').value=Math.round(f.station_fraction*100);$('farHeight').value=f.height_offset_m;
 $('farDistanceOut').textContent=f.distance_m+' m';$('farSizeOut').textContent=Math.round(f.scale*100)+'%';
 $('farStationOut').textContent=(f.station_fraction*(stage?.length||0)/1000).toFixed(2)+' km';$('farHeightOut').textContent=f.height_offset_m+' m';
 const src='/api/thumb?asset='+encodeURIComponent(farPaths[f.preset]);if($('farPreview').getAttribute('src')!==src)$('farPreview').src=src;
}
function changeFar(){
 if(!doc||loading)return;const before=snapshot(),preset=$('farPreset').value;
 if(doc.stage.startsWith('lidar-')){doc.far_away=preset?{preset}:null;syncFar();record(before);return;}
 doc.far_away=preset?{preset,side:$('farSide').value||'right',distance_m:Number($('farDistance').value)||600,
  scale:(Number($('farSize').value)||25)/100,station_fraction:Number($('farStation').value)/100,height_offset_m:Number($('farHeight').value)||0}:null;
 syncFar();syncRoadWidth();record(before);
}
for(const id of ['farPreset','farSide','farDistance','farSize','farStation','farHeight'])$(id).onchange=changeFar;
Object.assign($('farDistance'),{value:600});Object.assign($('farSize'),{value:25});Object.assign($('farStation'),{value:50});Object.assign($('farHeight'),{value:0});
function hist(undo){const a=undo?history:future,b=undo?future:history;if(!a.length||gesture)return;b.push(snapshot());Object.assign(doc,a.pop());syncFar();syncRoadWidth();changed()}
function download(name,data){let url=URL.createObjectURL(new Blob([data],{type:"application/json"})),a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000)}
function assetArt(a){let shell=document.createElement("div");shell.className="art";
 const spinner=document.createElement("span");spinner.className="asset-loading";spinner.setAttribute("aria-hidden","true");
 const img=document.createElement("img");img.loading="lazy";img.alt=a.name+" textured asset";
 img.onload=()=>spinner.remove();
 img.onerror=()=>{spinner.remove();let msg=document.createElement("span");msg.className="preview-error";msg.textContent="Preview unavailable";img.replaceWith(msg)};
 shell.append(img,spinner);img.src="/api/thumb?asset="+encodeURIComponent(a.path);return shell}
let ecosystemAssets=null, ecosystemPending=null;
async function loadEcosystem(){
 if(ecosystemAssets||ecosystemPending)return ecosystemPending;
 $('alphaPalette').textContent='Finding assets used by the Wales stage…';
 ecosystemPending=rpc('asset.ecosystem',{}).then(result=>{
  ecosystemAssets=new Set(result.assets);
  $('alphaPalette').textContent='Assets referenced by Wales, plus the two tested plants. Other assets may need testing.';
 }).catch(e=>{$('collection').value='local';$('alphaPalette').textContent='Could not load the Wales filter: '+e.message;})
 .finally(()=>{ecosystemPending=null;library()});
 return ecosystemPending;
}
function library(){
 const text=$("search").value.toLowerCase(),group=$("group").value,collection=$("collection").value,kit=collection==="featured";
 if(collection==='ecosystem'&&!ecosystemAssets)loadEcosystem();
 const list=[...ctx.assets.values()].filter(a=>(collection!=='ecosystem'||(ecosystemAssets&&ecosystemAssets.has(a.path)))&&(!kit||a.featured)&&(!group||a.group===group)&&(!text||(a.name+" "+a.path).toLowerCase().includes(text)));
 $("catalogLabel").textContent=kit?"FIELD KIT":collection==='ecosystem'?"THIS ECOSYSTEM":"INSTALLED ASSETS";$("assetCount").textContent=list.length.toLocaleString();
 let frag=document.createDocumentFragment();for(const a of list.slice(0,limit)){let b=document.createElement("button");b.className="card"+(chosen?.path===a.path?" selected":"");b.setAttribute("aria-pressed",String(chosen?.path===a.path));b.append(assetArt(a));let title=document.createElement("strong");title.textContent=a.name;b.append(title);b.onclick=()=>pick(a);frag.append(b)}
 if(list.length>limit){let b=document.createElement("button");b.className="more";b.textContent="Show more assets";b.onclick=()=>{limit+=48;library()};frag.append(b)}
 if(!list.length){let b=document.createElement("button");b.className="more";b.textContent=collection==='ecosystem'&&!ecosystemAssets?'Finding Wales assets…':kit?"Search all installed assets":"No matching assets";b.onclick=()=>{$("collection").value="local";library()};frag.append(b)}
 $("assetList").replaceChildren(frag)
}
function pick(a){chosen=a;
 $("bigIcon").replaceChildren(...assetArt(a).children);$("bigIcon").title="Open textured asset preview";$("bigIcon").onclick=()=>openPreview(a);$("assetName").textContent=a.name;$("assetGroup").textContent=a.group.toUpperCase();$("assetPath").textContent=a.source;$("assetPath").title=a.path;controls();library();redraw(false)}
function controls(){
 let fence=chosen.group==="Fences",ground=chosen.group==="Terrain";$("brushType").textContent=ctx.tool==="erase"?"Eraser":singlePlacement(settings,ctx.tool)?"Single placement":fence?"Fence line":ground?"Material":"Scatter";
 let fields=[["radius","Radius",1,45,1," m"],["density",fence?"Fence density":ground?"Coverage":"Density",0,100,1,fence?" / 10 m":ground?"%":" / 100 m²"],["randomness","Randomness",0,100,1,"%"],["size","Object scale",20,250,5,"%"]];
 if(ground)fields.pop();if(ctx.tool==="erase")fields=fields.slice(0,1);
 $("controls").replaceChildren();for(let [key,label,min,max,step,unit] of fields){let l=document.createElement("label");l.className="control";let row=document.createElement("div"),name=document.createElement("span"),out=document.createElement("output"),inp=document.createElement("input");name.textContent=label;inp.type="range";Object.assign(inp,{min,max,step,value:settings[key]});inp.id="ctl-"+key;inp.setAttribute("aria-label",label);out.textContent=inp.value+unit;inp.oninput=()=>{settings[key]=+inp.value;out.textContent=inp.value+unit;ctx.radius=settings.radius;$("brushType").textContent=ctx.tool==="erase"?"Eraser":singlePlacement(settings,ctx.tool)?"Single placement":fence?"Fence line":ground?"Material":"Scatter";redraw(false)};row.append(name,out);l.append(row,inp);$("controls").append(l)}ctx.radius=settings.radius;$("eraseLabel").hidden=ctx.tool!=="erase"
}
function tool(t){if(t==="paint"||t==="erase")lastEditTool=t;ctx.tool=t;for(const b of document.querySelectorAll("[data-tool]"))b.classList.toggle("on",b.dataset.tool===t);$("map").style.cursor=t==="pan"?"grab":t==="dropper"?"copy":"crosshair";controls();redraw(false)}
function mode(m){stopNavigation();view.mode=m;ctx.cursor=null;$("planMode").classList.toggle("on",m==="plan");$("driverMode").classList.toggle("on",m==="driver");$("mapHint").textContent=m==="driver"?"Scrub route position for a driver-height schematic":"Drag to paint · Radius 1 + density 1: click to place one · Space-drag to pan";redraw()}
function jump(v){view.jump(+v);$("station").value=v;$("stationValue").textContent=(v/1000).toFixed(2)+" km";redraw()}
async function load(key,imported=null){
 if(loading)return;stopNavigation();loading=true;const token=++loadToken;
 try{if(gesture)finish(null,false);await saveChain.catch(()=>{});if(pendingChanges&&!confirm('Discard unsaved changes and leave this painting?')){$('stage').value=stage.key;return;}pendingChanges=false;$("loading").hidden=false;$("loading").textContent="Reading the survey…";
 let [s,b,d]=await Promise.all([json("/api/stage?key="+key),api("/api/terrain?key="+key).then(r=>r.arrayBuffer()),json("/api/project-state?key="+key)]);
 if(token!==loadToken)return;stage=s;view.survey=new Survey(s,b);savedRevision=d.revision;doc=imported||d.project;ctx.doc=doc;syncPalette();history=[];future=[];gesture=null;serial++;$("stage").value=key;$("station").max=s.length;$("total").textContent=(s.length/1000).toFixed(2)+" km";view.z=Math.min(6,Math.max(2.4,view.w/135));jump(s.test_window?(s.test_window.from_m+s.test_window.to_m)/2:Math.min(740,s.length*.3));$("saveStatus").textContent="Saved";note(s.plants.length.toLocaleString()+" baseline placements · surveyed ground in green");refresh();syncFar();syncRoadWidth();if(s.test_window)note('20-yard painting test - dashed markers show your painting area. Approach and runoff stay clear.');window.chrome?.webview?.postMessage({type:'stage-title',name:$("stage").selectedOptions[0]?.textContent || key});if(imported)changed();$("loading").hidden=true;workUI?.stageLoaded(key).catch(e=>note(e.message))
 }catch(e){$("loading").textContent=e.message;note(e.message);if(stage){$("stage").value=stage.key;$("loading").hidden=true}throw e}finally{loading=false}
}
function rand(x,y,s,k){let a=Math.imul(x|0,1597334677)^Math.imul(y|0,3812015801)^Math.imul(s|0,958282819)^Math.imul(k,1013904223);a=Math.imul(a^(a>>>16),0x45d9f3b);a=Math.imul(a^(a>>>16),0x45d9f3b);return ((a^(a>>>16))>>>0)/4294967296}
function radiusFor(a){if(a.bounds)return Math.max(.2,Math.min(35,Math.max(a.bounds[1][0]-a.bounds[0][0],a.bounds[1][1]-a.bounds[0][1])/2));return {Bushes:1.8,Trees:2.8,Grass:.35,Fences:.94,Spectators:.42,Rocks:.7,Structures:4,Props:1,Terrain:1}[a.group]}ctx.radiusFor=radiusFor;
function add(x,y,angle,scale,radius){
 if(stage.test_window){const station=nearestStation(x,y);if(station<stage.test_window.from_m||station>stage.test_window.to_m)return false;}
 const pointKey=[Math.round(x*50),Math.round(y*50),Math.round(angle*100)].join(",");if(gesture.occupied.has(pointKey))return false;const c=view.survey.clearance(x,y),pad=chosen.group==="Terrain"?0:Math.min(30,radiusFor(chosen)*scale*.8);if(c<pad||view.survey.height(x,y)===null)return false;
 gesture.occupied.add(pointKey);doc.added.push({id:gesture.id+"-"+(++gesture.seq),asset:chosen.path,x,y,angle,scale,radius});gesture.count++;return true
}
function dab(x,y){
 const r=settings.radius;
 if(ctx.tool==="erase"){
  const scope=$("eraseScope").value,old=doc.added.length;doc.added=doc.added.filter(p=>(scope==="asset"&&p.asset!==chosen.path)||Math.hypot(x-p.x,y-p.y)>r);gesture.count+=old-doc.added.length;
  if(scope!=="added"&&ctx.base)for(let i of view.survey.plants.query(x-r,y-r,x+r,y+r)){let p=stage.plants[i];if((scope==="all"||p[1]===chosen.path)&&!ctx.removed.has(p[0])&&Math.hypot(p[2]-x,p[3]-y)<=r){doc.removed.push(p[0]);ctx.removed.add(p[0]);gesture.count++}}return
 }
 let d=settings.density;if(!d)return;const rnd=settings.randomness/100,seed=gesture.seed,ground=chosen.group==="Terrain";
 if(ground&&d===100&&rnd===0){add(x,y,0,1,r);return}
 const spacing=ground?Math.max(.9,r/2.7):Math.sqrt(100/d);
 for(let i=Math.floor((x-r)/spacing)-1;i<=Math.ceil((x+r)/spacing);i++)for(let j=Math.floor((y-r)/spacing)-1;j<=Math.ceil((y+r)/spacing);j++){
  let key=i+","+j;if(gesture.cells.has(key))continue;
  const xx=(i+.5+(rand(i,j,seed,1)-.5)*rnd*.94)*spacing,yy=(j+.5+(rand(i,j,seed,2)-.5)*rnd*.94)*spacing;
  if(Math.hypot(xx-x,yy-y)>r)continue;gesture.cells.add(key);
  if(ground&&rand(i,j,seed,3)*100>=d)continue;
  const angle=rand(i,j,seed,4)*Math.PI*2*rnd,scale=settings.size/100*(1+(rand(i,j,seed,5)-.5)*rnd*.35);
  add(xx,yy,angle,scale,ground?spacing*(.73+rnd*rand(i,j,seed,7)*.32):r)
 }
}
function fencePoint(x,y,a){let k=gesture.fences++,r=settings.randomness/100,offset=(rand(k,1,gesture.seed,3)-.5)*r*settings.radius;let ang=a+(rand(k,1,gesture.seed,4)-.5)*r*.22,scale=settings.size/100*(1+r*(rand(k,1,gesture.seed,7)-.5)*.15);add(x-Math.sin(a)*offset,y+Math.cos(a)*offset,ang-Math.PI/2,scale,settings.radius)}
function strokeMove(x,y){
 if(!gesture.last){gesture.last=[x,y];if(chosen.group!=="Fences"||ctx.tool==="erase")dab(x,y);redraw();return}
 let [a,b]=gesture.last,dx=x-a,dy=y-b,len=Math.hypot(dx,dy);if(!len)return;
 const fence=chosen.group==="Fences"&&ctx.tool!=="erase",step=fence?10/Math.max(.1,settings.density):Math.max(.6,settings.radius*.30);
 if(fence&&!settings.density){gesture.last=[x,y];return}
 let dist=gesture.next??(fence?0:step);for(;dist<=len;dist+=step){const xx=a+dx*dist/len,yy=b+dy*dist/len;if(fence)fencePoint(xx,yy,Math.atan2(dy,dx));else dab(xx,yy)}
 gesture.next=dist-len;gesture.last=[x,y];redraw()
}
const canvas=$("map");
function sampleAsset(xy){
 if(view.mode!=="plan"){note("Switch to Plan view to sample scenery.");return}
 let best=null,score=Infinity;
 const consider=(path,x,y,scale=1,painted=false)=>{const asset=ctx.assets.get(path);if(!asset)return;
  const [px,py]=view.pixel(x,y),distance=Math.hypot(px-xy[0],py-xy[1]);
  const reach=Math.max(10,Math.min(30,radiusFor(asset)*scale*view.z));
  if(distance>reach)return;
  const candidate=distance/reach-(painted?.05:0);
  if(candidate<score){score=candidate;best=asset}
 };
 if(ctx.edits)for(const item of doc.added)consider(item.asset,item.x,item.y,item.scale,true);
 if(ctx.base)for(const item of stage.plants)if(!ctx.removed.has(item[0]))consider(item[1],item[2],item[3]);
 if(!best){note("No visible asset under the dropper. Click nearer its center.");return}
 pick(best);tool(lastEditTool);note("Selected "+best.name+" for "+(lastEditTool==="erase"?"erasing.":"painting."));
}
function coords(e){let r=canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
canvas.onpointerdown=e=>{
 if(!doc||loading||gesture)return;if(e.button!==0&&e.button!==1&&e.button!==2)return;canvas.focus();canvas.setPointerCapture(e.pointerId);
 let xy=coords(e),pan=ctx.tool==="pan"||space||e.button!==0;if(ctx.tool==="dropper"&&!pan){sampleAsset(xy);canvas.releasePointerCapture(e.pointerId);return}if(view.mode==="driver"){gesture={pan:true,driver:true,last:xy};return}
 if(pan){gesture={pan:true,last:xy};return}
 const before=snapshot();gesture={id:"paint-"+crypto.randomUUID(),seq:0,seed:((Number($("seed").value)||0)^Math.imul(doc.added.length,7919)),occupied:new Set(doc.added.filter(p=>p.asset===chosen.path).map(p=>[Math.round(p.x*50),Math.round(p.y*50),Math.round(p.angle*100)].join(","))),cells:new Set(),count:0,before,fences:0};if(ctx.tool==="paint"&&(e.shiftKey||singlePlacement(settings,ctx.tool))){let [x,y]=view.world(...xy);add(x,y,0,settings.size/100,settings.radius);gesture.single=true;redraw()}else if(!gesture.single)strokeMove(...view.world(...xy))
};
canvas.onpointermove=e=>{let xy=coords(e);ctx.cursor=xy;if(!gesture){redraw(false);return}if(gesture.pan){let [a,b]=gesture.last;if(gesture.driver)jump(Math.min(stage.length,Math.max(0,view.station+(xy[0]-a)*.65)));else{view.x-=(xy[0]-a)/view.z;view.y+=(xy[1]-b)/view.z}gesture.last=xy;redraw()}else if(!gesture.single)strokeMove(...view.world(...xy))};
function finish(e,cancel=false){if(!gesture)return;let g=gesture;if(!g.pan){if(cancel){Object.assign(doc,g.before);refresh()}else{if(!g.single&&chosen.group==="Fences"&&ctx.tool==="paint"&&!g.fences&&settings.density&&g.last)fencePoint(...g.last,0);
 if(g.count){record(g.before);note((ctx.tool==="erase"?"Removed ":"Painted ")+g.count+" · "+chosen.name)}else note("No placements changed. Try a denser brush or move onto surveyed ground beside the road.")}}gesture=null;if(e&&canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId)}
canvas.onpointerup=e=>finish(e);canvas.onpointercancel=e=>finish(e,true);canvas.onpointerleave=()=>{ctx.cursor=null;redraw(false)};canvas.oncontextmenu=e=>e.preventDefault();
function zoom(delta,xy=[view.w/2,view.h/2]){if(view.mode!=="plan")return;let a=view.world(...xy);view.z=Math.min(24,Math.max(.025,view.z*delta));let b=view.world(...xy);view.x+=a[0]-b[0];view.y+=a[1]-b[1];redraw()}
canvas.onwheel=e=>{e.preventDefault();if(view.mode==="driver"){jump(Math.max(0,Math.min(stage.length,view.station+Math.sign(e.deltaY)*8)));return}zoom(Math.exp(-Math.sign(e.deltaY)*.16),coords(e))};
$("plus").onclick=()=>zoom(1.3);$("minus").onclick=()=>zoom(1/1.3);$("fit").onclick=()=>{mode("plan");view.fit();redraw()};$("station").oninput=e=>jump(+e.target.value);$("undo").onclick=()=>hist(true);$("redo").onclick=()=>hist(false);
$("stage").onchange=e=>load(e.target.value).catch(()=>{});$("planMode").onclick=()=>mode("plan");$("driverMode").onclick=()=>mode("driver");
for(let [id,key] of [["showPlants","base"],["showEdits","edits"],["showContour","contour"]])$(id).onchange=e=>{ctx[key]=e.target.checked;redraw()};
for(let b of document.querySelectorAll("[data-tool]"))b.onclick=()=>tool(b.dataset.tool);
for(let id of ["search","group","collection"])$(id).oninput=()=>{limit=36;$("assetList").scrollTop=0;library()};
document.onkeydown=e=>{const k=e.key.toLowerCase();if($('newTrackDialog').open||$('collabDialog').open||$('previewDialog').open)return;if(workUI?.handleSaveShortcut(e))return;if(/INPUT|SELECT|TEXTAREA/.test(e.target.tagName)||$('buildDialog').open||$('draftDialog').open||$('saveAsDialog').open)return;if((e.ctrlKey||e.metaKey)&&['z','y'].includes(k)){e.preventDefault();hist(k==='z'&&!e.shiftKey);return;}if(k===' '){space=true;e.preventDefault();}if(k==='b')tool('paint');if(k==='e')tool('erase');if(k==='h')tool('pan');if(k==='i')tool('dropper');if(k==='escape'&&gesture)finish(null,true);};
document.onkeyup=e=>{if(e.code==="Space")space=false};window.onblur=()=>{stopNavigation();space=false;if(gesture)finish(null,true)};window.onbeforeunload=e=>{if(pendingChanges){e.preventDefault();e.returnValue=""}};
$("projectMenu").onclick=e=>{e.stopPropagation();$("menu").hidden=!$("menu").hidden;$("projectMenu").setAttribute("aria-expanded",String(!$("menu").hidden))};document.addEventListener("click",()=>{$("menu").hidden=true;$("projectMenu").setAttribute("aria-expanded","false")});
$("save").onclick=()=>workUI.saveCurrent().catch(e=>note(e.message));$('saveAsMenu').onclick=()=>workUI.openSaveAs();$("download").onclick=()=>download(doc.stage+".trackpaint.json",JSON.stringify(doc));$("open").onclick=()=>$("file").click();$("file").onchange=async e=>{try{let f=e.target.files[0];if(!f)return;let d=JSON.parse(await f.text());await json("/api/validate",d);await load(d.stage,d);note("Opened "+f.name)}catch(e){note(e.message)}finally{$("file").value=""}};
$("exportScene").onclick=async()=>{try{let r=await api("/api/scene",doc);download(doc.stage+".scene.json",await r.text());note("Builder scene exported")}catch(e){note(e.message)}};
new ResizeObserver(()=>{view.resize();redraw()}).observe($("viewport"));
async function refreshStageList(){
 const rows=await rpc('stage.list',{}),previous=$('stage').value;
 $('stage').replaceChildren(...rows.map(row=>new Option(row.name+' - '+row.style,row.id)));
 if(rows.some(row=>row.id===previous))$('stage').value=previous;
 return rows;
}
async function init(){const all=await json("/api/catalog");ctx.assets=new Map(all.map(a=>[a.path,a]));for(const g of ["",...groups])$("group").add(new Option(g||"All types",g));pick(all[0]);tool("paint");const rows=await refreshStageList();const requested=new URLSearchParams(location.search).get('stage');if(rows.length){await load(rows.some(row=>row.id===requested)?requested:rows[0].id)}else{$('loading').hidden=false;$('loading').textContent='Welcome to Contour. Choose New Track to import your LiDAR, or Share & Combine to open a shared project.';$('saveStatus').textContent='No track open';note('Your projects and manual drafts are stored in your chosen workspace.')}}
workUI=new WorkflowUI({rpc,checkpoint,restore:restoreDraft,current:()=>({doc,name:stage?.name||'Track painting',revision:savedRevision,pending:pendingChanges}),note,guide});
init().then(()=>guide.start()).catch(e=>{$("loading").hidden=false;$("loading").textContent=e.message;note(e.message)});


let previewAsset,previewTimer;
function openPreview(a){previewAsset=a;$("previewTitle").textContent=a.name;$("previewAngle").value=0;$("previewDialog").showModal();updatePreview();}
function updatePreview(){if(!previewAsset)return;$("assetPreview").src="/api/thumb?asset="+encodeURIComponent(previewAsset.path)+"&angle="+$("previewAngle").value;}
$("previewAngle").oninput=()=>{clearTimeout(previewTimer);previewTimer=setTimeout(updatePreview,160)};

function syncPalette(){
 const imported=!!stage?.new_stage;
 $('alphaPalette').hidden=!imported;
 const previous=$('group').value;
 const validGroups=groups;
 $('group').replaceChildren(...['',...validGroups].map(group=>new Option(group||'All types',group)));
 $('group').value=validGroups.includes(previous)?previous:'';
 if(imported){
  $('collection').value='ecosystem';
  if(!chosen||!ecosystemAssets||!ecosystemAssets.has(chosen.path)){
   const first=ctx.assets.get('/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03');
   if(first)pick(first);
  }
 }
 document.querySelector('.far-panel').hidden=false;
 library();
}
function nearestStation(x,y){
 let closest=Infinity,station=0;
 for(let i=1;i<stage.road.length;i++){
  const a=stage.road[i-1],b=stage.road[i],dx=b[0]-a[0],dy=b[1]-a[1];
  const t=Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy||1)));
  const distance=(x-a[0]-t*dx)**2+(y-a[1]-t*dy)**2;
  if(distance<closest){closest=distance;station=a[4]+t*(b[4]-a[4]);}
 }
 return station;
}
function drawTestWindow(){
 if(!stage?.test_window||view.mode!=='plan'||!view.survey||!view.w)return;
 const c=view.ctx; c.save(); c.setTransform(view.dpr,0,0,view.dpr,0,0);
 c.strokeStyle='#bd622b';c.lineWidth=2;c.setLineDash([7,5]);
 for(const station of [stage.test_window.from_m,stage.test_window.to_m]){
  const p=view.survey.at(station),a=view.survey.at(Math.max(0,station-1)),b=view.survey.at(Math.min(stage.length,station+1));
  const dx=b[0]-a[0],dy=b[1]-a[1],length=Math.hypot(dx,dy)||1;
  c.beginPath();c.moveTo(...view.pixel(p[0]-dy/length*22,p[1]+dx/length*22));
  c.lineTo(...view.pixel(p[0]+dy/length*22,p[1]-dx/length*22));c.stroke();
 }
 c.setLineDash([]);c.fillStyle='#fff8e9';c.fillRect(14,61,153,24);c.fillStyle='#8d4c28';c.font='12px Segoe UI';c.fillText('20-yard painting test area',22,77);c.restore();
}

let lidarSource=null,lidarPath=null,lidarImage=null,routePixels=[],creatingTrack=false,inspectingLidar=false;
function newTrackMode(){return document.querySelector('input[name="newTrackMode"]:checked').value;}
function routeLength(points=routePixels){
 if(!lidarSource)return 0;
 const [sx,sy]=lidarSource.resolution_m;
 return points.slice(1).reduce((length,p,i)=>length+Math.hypot((p[0]-points[i][0])*sx,(p[1]-points[i][1])*sy),0);
}
function updateRoute(){
 const length=routeLength(),minimum=newTrackMode()==='test'?98.288:80;
 $('routeLength').textContent=routePixels.length?length.toFixed(1)+' metres - '+routePixels.length+' route points':'No road points yet';
 $('routeRequirement').textContent=length>=minimum?'Route is long enough.':('Select at least '+minimum.toFixed(1)+' metres.');
 $('routeRequirement').classList.toggle('route-ready',length>=minimum);
 $('undoRoute').disabled=!routePixels.length||creatingTrack;
 $('clearRoute').disabled=!routePixels.length||creatingTrack;
 $('createTrack').disabled=creatingTrack||inspectingLidar||!lidarSource||routePixels.length<2||length<minimum||!$('lidarConfirmed').checked||!$('newTrackName').value.trim();
 $('sourceStep').classList.toggle('active',!lidarSource);
 $('routeStep').classList.toggle('active',!!lidarSource&&length<minimum);
 $('paintStep').classList.toggle('active',!!lidarSource&&length>=minimum);
 drawLidarRoute();
}
function drawLidarRoute(){
 if(!lidarSource||!lidarImage)return;
 const canvas=$('lidarRouteCanvas'),c=canvas.getContext('2d');
 canvas.width=lidarSource.preview_width;canvas.height=lidarSource.preview_height;
 const point=p=>[p[0]/(lidarSource.width-1)*(canvas.width-1),p[1]/(lidarSource.height-1)*(canvas.height-1)];
 c.fillStyle='#d4d9cd';c.fillRect(0,0,canvas.width,canvas.height);c.drawImage(lidarImage,0,0,canvas.width,canvas.height);
 c.lineJoin='round';c.lineCap='round';
 function path(points,color,width){if(points.length<2)return;c.strokeStyle=color;c.lineWidth=width;c.beginPath();points.forEach((p,i)=>i?c.lineTo(...point(p)):c.moveTo(...point(p)));c.stroke();}
 path(routePixels,'#fff8e6',6);path(routePixels,'#285d43',3);
 if(newTrackMode()==='test'&&routePixels.length>=2){
  const selected=[];let accumulated=0;const [sx,sy]=lidarSource.resolution_m;
  for(let i=1;i<routePixels.length;i++){
   const a=routePixels[i-1],b=routePixels[i],length=Math.hypot((b[0]-a[0])*sx,(b[1]-a[1])*sy);
   if(accumulated<=58.288&&accumulated+length>=40){
    const lo=Math.max(0,(40-accumulated)/length),hi=Math.min(1,(58.288-accumulated)/length);
    selected.push([a[0]+(b[0]-a[0])*lo,a[1]+(b[1]-a[1])*lo],[a[0]+(b[0]-a[0])*hi,a[1]+(b[1]-a[1])*hi]);
   }
   accumulated+=length;
  }
  path(selected,'#f4a35e',6);
 }
 for(const [i,p] of routePixels.entries()){
  const [x,y]=point(p);c.fillStyle=i?'#285d43':'#f4a35e';c.beginPath();c.arc(x,y,5,0,Math.PI*2);c.fill();c.strokeStyle='#fff8e6';c.lineWidth=2;c.stroke();
  c.font='bold 11px Segoe UI';c.fillStyle='#fff';c.strokeStyle='#183c2a';c.lineWidth=3;c.strokeText(String(i+1),x+7,y-6);c.fillText(String(i+1),x+7,y-6);
 }
}
$('newTrack').onclick=async()=>{
 stopNavigation();if(gesture)finish(null,false);$('newTrackDialog').showModal();guide.event('new-track');updateRoute();
 try{
  const rows=await rpc('stage.starters',{}),select=$('starterChoice');
  select.replaceChildren(...rows.map(row=>{const o=document.createElement('option');o.value=row.id;o.textContent=row.name+' — '+(row.length_m/1000).toFixed(2)+' km';return o;}));
  $('createStarter').disabled=!rows.length;
 }catch(e){$('createStarter').disabled=true;$('newTrackNotice').textContent='Starter tracks unavailable: '+e.message;}
};
$('createStarter').onclick=async()=>{
 if(creatingTrack||inspectingLidar||!$('starterChoice').value)return;
 if(pendingChanges&&!confirm('Discard the unsaved changes in your current painting and open a starter track?'))return;
 creatingTrack=true;updateRoute();$('createStarter').disabled=true;$('createSample').disabled=true;$('chooseLidar').disabled=true;$('newTrackDialog').querySelector('.close').disabled=true;
 $('newTrackNotice').textContent='Preparing your starter track...';
 try{
  const result=await rpc('stage.create_starter',{id:$('starterChoice').value});
  await refreshStageList();pendingChanges=false;await load(result.stage);$('newTrackDialog').close();
  note(result.info.name+' is ready to paint. Save, then Build & Install.');
 }catch(e){$('newTrackNotice').textContent=e.message;}
 finally{creatingTrack=false;$('createStarter').disabled=false;$('createSample').disabled=false;$('chooseLidar').disabled=false;$('newTrackDialog').querySelector('.close').disabled=false;updateRoute();}
};
$('createSample').onclick=async()=>{
 if(creatingTrack||inspectingLidar)return;
 if(pendingChanges&&!confirm('Discard the unsaved changes in your current painting and create the sample?'))return;
 creatingTrack=true;updateRoute();$('createSample').disabled=true;$('chooseLidar').disabled=true;$('newTrackDialog').querySelector('.close').disabled=true;
 $('newTrackNotice').textContent='Preparing the included Gold Hill Road sample...';
 try{
  const result=await rpc('stage.create_sample',{});
  await refreshStageList();pendingChanges=false;await load(result.stage);$('newTrackDialog').close();
  note('Gold Hill Road sample is ready. Paint along the whole section, then Save and Build & Install.');
  guide.event('sample-ready');
 }catch(e){$('newTrackNotice').textContent=e.message;}
 finally{creatingTrack=false;$('createSample').disabled=false;$('chooseLidar').disabled=false;$('newTrackDialog').querySelector('.close').disabled=false;updateRoute();}
};
$('chooseLidar').onclick=()=>{
 if(!window.chrome?.webview){$('newTrackNotice').textContent='Open Contour as the local desktop app to choose your LiDAR file.';return;}
 window.chrome.webview.postMessage({type:'pick-lidar'});
};
window.contourLidarPicked=async path=>{
 if(!path||creatingTrack||inspectingLidar)return;
 inspectingLidar=true;$('chooseLidar').disabled=true;$('newTrackNotice').textContent='Reading and checking your terrain...';
 try{
  const source=await rpc('source.inspect',{path});
  const image=new Image();image.src=source.preview_png;await image.decode();
  lidarSource=source;lidarPath=path;lidarImage=image;routePixels=[];
  $('lidarFilename').textContent=source.filename;$('newTrackOptions').hidden=false;
  $('newTrackName').value=source.filename.replace(/\.tiff?$/i,'').replace(/[_-]+/g,' ');
  $('lidarConfirmed').checked=false;
  $('newTrackNotice').textContent=source.width.toLocaleString()+' x '+source.height.toLocaleString()+' elevation samples - '+source.resolution_m.join(' x ')+' metre resolution. Darker areas are lower ground.';
 }catch(e){$('newTrackNotice').textContent=e.message;}
 finally{inspectingLidar=false;$('chooseLidar').disabled=false;updateRoute();}
};
$('lidarRouteCanvas').onclick=e=>{
 if(!lidarSource||creatingTrack)return;
 const box=e.target.getBoundingClientRect();
 const p=[Math.max(0,Math.min(lidarSource.width-1,(e.clientX-box.left)/box.width*(lidarSource.width-1))),Math.max(0,Math.min(lidarSource.height-1,(e.clientY-box.top)/box.height*(lidarSource.height-1)))];
 if(routePixels.length&&routeLength([routePixels.at(-1),p])<.1)return;
 routePixels.push(p);updateRoute();
};
$('undoRoute').onclick=()=>{routePixels.pop();updateRoute();};
$('clearRoute').onclick=()=>{routePixels=[];updateRoute();};
for(const input of document.querySelectorAll('input[name="newTrackMode"],#lidarConfirmed,#newTrackName'))input.addEventListener('input',updateRoute);
$('newTrackDialog').addEventListener('cancel',e=>{if(creatingTrack)e.preventDefault();});
$('createTrack').onclick=async()=>{
 if($('createTrack').disabled)return;
 if(pendingChanges&&!confirm('Discard the unsaved changes in your current painting and create this track?'))return;
 creatingTrack=true;updateRoute();$('chooseLidar').disabled=true;$('newTrackDialog').querySelector('.close').disabled=true;
 $('newTrackNotice').textContent='Creating your surveyed ground and road...';
 try{
  const result=await rpc('stage.create',{path:lidarPath,name:$('newTrackName').value.trim(),route_pixels:routePixels,mode:newTrackMode(),width_m:Number($('newRoadWidth').value),lidar_confirmed:$('lidarConfirmed').checked});
  await refreshStageList();pendingChanges=false;
  await load(result.stage);$('newTrackDialog').close();
  const camber=result.info?.max_wheel_camber_degrees;
  const warning=Number.isFinite(camber)&&camber>=12?' The ground across this route reaches '+Math.round(camber)+'°; check that the marked line follows the road before building.':'';
  note((newTrackMode()==='test'?'Your 20-yard test area is ready. Paint between the dashed markers, then Save and Build & Install.':'Your LiDAR track is ready. Paint, Save, then Build & Install.')+warning);
 }catch(e){$('newTrackNotice').textContent=e.message;}
 finally{creatingTrack=false;$('chooseLidar').disabled=false;$('newTrackDialog').querySelector('.close').disabled=false;updateRoute();}
};

new CollaborationUI({rpc,current:()=>({doc,revision:savedRevision}),save:async()=>{if(pendingChanges)await checkpoint('Before combining shared work');},
 refresh:async key=>{pendingChanges=false;await load(key);},
 open:async(bundle,key,method='collaboration.open')=>{
  if(method==='collaboration.target'&&pendingChanges)await checkpoint('Recovery before blending drafts');
  else if(pendingChanges&&!confirm('Discard unsaved painting and open the selected track?'))throw Error('Opening cancelled.');
  await rpc(method,{bundle,expected_revision:doc?.stage===key?savedRevision:undefined});
  pendingChanges=false;await refreshStageList();await load(key);
 },note});
