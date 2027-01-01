'use strict';
const $ = id => document.getElementById(id);
const {blank,example,fields,build} = FreeDraw;
const clamp = (n,l,h) => Math.max(l,Math.min(h,n));
const signed = n => (n>0?'+':'')+n.toFixed(1);
let doc=example(), route=build(doc), saved=JSON.stringify(doc), layer='elevation';
let view, graph, action, message='';
const past=[], future=[];
let profileStart=null, spaceHeld=false, selectedPoint=-1;
let inserting=false, pen=false;
const normalTip=$('tip').textContent;
function insertMode(on,usePen=false){
  pen=usePen;
  $('pen').setAttribute('aria-pressed',String(pen));
  inserting=on;
  $('insert').setAttribute('aria-pressed',String(on));
  $('tip').textContent=pen?
    'Click for a corner · Drag for a curve · Alt-drag a dot to redraw or a handle to split · Shift snaps · Ctrl-click dot for auto · Esc exits':
    on?'Click the road between two points · Esc to cancel':normalTip;
  message='';
  panCursor();
  paint();
}
$('pen').onclick=()=>{if(!action)insertMode(false,!pen)};
$('insert').onclick=()=>{if(!action)insertMode(!inserting)};
function panCursor(){
  $('map').style.cursor=action?.type==='pan'?'grabbing':spaceHeld?'grab':inserting?'crosshair':'';
}
function releaseSpace(){spaceHeld=false;panCursor();}
window.addEventListener('keyup',e=>{if(e.code==='Space')releaseSpace();});
window.addEventListener('blur',releaseSpace);

function elevationWindow(length,station) {
  const span=Math.min(Number($('profileSpan').value)||length,length);
  const start=clamp(profileStart??(station-span*.4),0,length-span);
  return {start,span};
}

function visibleHeights(scene,start,span) {
  const end=start+span;
  const heightAt=s=>scene.curves.elevation(s/scene.length)*scene.length/1000;
  let low=Math.min(heightAt(start),heightAt(end)), high=Math.max(heightAt(start),heightAt(end));
  // Include narrow peaks even when they lie between display samples.
  for (const [t,height] of scene.doc.elevation) {
    const station=t*scene.length;
    if (station<start || station>end) continue;
    const z=height*scene.length/1000;
    low=Math.min(low,z); high=Math.max(high,z);
  }
  for (let i=1;i<100;i++) {
    const z=heightAt(start+span*i/100);
    low=Math.min(low,z); high=Math.max(high,z);
  }
  const range=Math.max(.1,span*.012,(high-low)*1.45);
  const top=(high+low+range)/2;
  return {top,range};
}

function remember(before) {
  if (JSON.stringify(before)===JSON.stringify(doc)) return;
  past.push(before);
  if (past.length>80) past.shift();
  future.length=0;
}
function change(next) {
  try {
    const result=build(next);
    doc=result.doc; route=result; message='';
    window.contourDrawing?.onGeometry?.();
    return true;
  } catch(e) {
    message=e.message;
    return false;
  }
}
function edit(next,fit=false) {
  if (!$('ride').hidden && fit) leaveRide();
  const before=doc;
  if (change(next)) {
    selectedPoint=-1;
    remember(before);
    if (fit) {fitView();profileStart=null;}
  }
  paint();
}
function historyStep(from,to) {
  if (!from.length || action) return;
  to.push(doc);
  change(from.pop());
  if (!$('ride').hidden) {chart=null;hover=null;}
  selectedPoint=-1;
  paint();
}
$('undo').onclick=()=>historyStep(past,future);
$('redo').onclick=()=>historyStep(future,past);
$('new').onclick=()=>{
  window.contourDrawing?.reset?.();
  edit(blank(),true);
};
$('demo').onclick=()=>edit(example(),true);
$('reset').onclick=()=>{
  const next={...doc,[layer]:blank()[layer]};
  if (layer==='elevation') {delete next.heightLength;delete next.keepGrade;}
  edit(next);
};
$('apply').onclick=()=>{
  if ($('grade').reportValidity() && $('grade').value!=='')
    edit(FreeDraw.fullSlope(doc,Number($('grade').value)));
};

// One pair of fields follows the profile between Plan and Elevation in 3D.
// An untouched field keeps its exact height, even when displayed rounded.
const heights=$('heightControls'), ends=[$('startHeight'),$('finishHeight')];
let shownProfile;
const endpointZ=i=>route.line.at(i===0?0:-1).z;
function endValues() {
  return ends.map((input,i)=>input.value===input.defaultValue
    ? endpointZ(i) : input.valueAsNumber);
}
function pendingHeights() {
  return shownProfile===route && route.length && ends.some(el=>el.value!==el.defaultValue || el.validity.badInput);
}
function describeHeights() {
  const output=$('heightChange');
  if (!route.length) {output.textContent='Draw at least two points';return;}
  const [a,b]=endValues();
  const delta=b-a, grade=100*delta/route.length;
  const metres=Number(delta.toFixed(3));
  output.textContent=ends.every(el=>el.validity.valid)
    ? (metres>0?'+':'')+metres+' m · '+signed(grade)+'% average grade'
    : 'Enter two heights from −10,000 to 10,000 m';
  $('heightHint').textContent=pendingHeights()?'Enter to apply · Esc to cancel':'Keeps your hills and dips';
}
function syncHeights(inRide=false) {
  heights.hidden=inRide?tool!=='elevation':layer!=='elevation';
  if (heights.hidden) return;
  const anchor=inRide?$('transport'):$('graph');
  if (heights.nextElementSibling!==anchor) anchor.before(heights);
  if (shownProfile===route) return;
  shownProfile=route;
  $('setHeights').disabled=!route.length;
  ends.forEach((el,i)=>{
    el.disabled=!route.length;
    el.defaultValue=el.value=route.length?String(+endpointZ(i).toFixed(3)):'';
  });
  describeHeights();
}
heights.oninput=describeHeights;
heights.onfocusin=()=>{if (!$('ride').hidden) stopRide();};
for (const input of ends) input.onfocus=()=>input.select();
heights.onkeydown=e=>{
  if (e.key==='Escape') {
    e.stopPropagation();shownProfile=null;syncHeights(!$('ride').hidden);
    e.target.blur();
  }
};
heights.onsubmit=e=>{
  e.preventDefault();
  if (!route.length || action) return;
  if (!$('ride').hidden) {stopRide();chart=null;hover=null;}
  edit(FreeDraw.setHeights(doc,route.length,...endValues()));
  if (message) $('heightChange').textContent=message;
};
for (const [side,turn] of [['left',-1],['right',1]]) {
  $(side).onclick=()=>{
    if ($('radius').reportValidity() && $('radius').value!=='')
      edit({...doc,path:[...doc.path,{turn,radius:Number($('radius').value)}]});
  };
}
$('fit').onclick=()=>{fitView(); paint();};
$('seek').oninput=()=>{profileStart=null;paint();};

function surface(id) {
  const c=$(id), w=c.clientWidth,h=c.clientHeight,r=devicePixelRatio;
  const ctx=c.getContext('2d');
  c.width=Math.round(w*r); c.height=Math.round(h*r);
  ctx.scale(r,r);
  ctx.font='12px Consolas, monospace';
  ctx.lineJoin=ctx.lineCap='round';
  return {ctx,w,h};
}
function stroke(ctx,points,color,width=1,fill=false) {
  if (!points.length) return;
  ctx.beginPath(); ctx.moveTo(...points[0]);
  for (let i=1;i<points.length;i++) ctx.lineTo(...points[i]);
  if (fill) {ctx.fillStyle=color;ctx.fill();}
  else {ctx.lineWidth=width;ctx.strokeStyle=color;ctx.stroke();}
}
function dot(ctx,x,y,r,fill='#fffef4',border='#174f43') {
  ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);
  ctx.fillStyle=fill;ctx.fill();ctx.strokeStyle=border;ctx.lineWidth=2;ctx.stroke();
}
function fitView() {
  if (!$('ride').hidden) return;
  const {line}=route;
  const xs=line.map(p=>p.x), ys=line.map(p=>p.y);
  const l=line.length?Math.min(...xs):0, r=line.length?Math.max(...xs):500;
  const t=line.length?Math.min(...ys):0, b=line.length?Math.max(...ys):240;
  const w=$('map').clientWidth, h=$('map').clientHeight;
  const k=Math.min((w-96)/Math.max(80,r-l),Math.max(50,h-115)/Math.max(60,b-t));
  view={x:w/2-(l+r)*k/2,y:h/2-10-(t+b)*k/2,k};
}
function xy(p,d=0) {
  return [view.x+(p.x-Math.sin(p.heading)*d)*view.k,view.y+(p.y+Math.cos(p.heading)*d)*view.k];
}
function penHandles(){
  const i=selectedPoint;
  if(!pen||i<0||!route.arms[i]||doc.path[i].turn)return [];
  const [x,y]=xy(route.handles[i]);
  return route.arms[i].flatMap((v,side)=>{
    if(!v||(!side&&!i)||(side&&doc.path[i+1]?.turn))return [];
    return [{side,u:x+v[0]*view.k,v:y+v[1]*view.k}];
  });
}
function drawMap(at) {
  const {ctx,w,h}=surface('map'), {line,handles}=route;
  const unit=[1,2,5,10,20,50,100,200,500,1000,2000,5000].find(n=>n*view.k>=50)||10000;
  const step=unit*view.k;
  for (let x=view.x%step;x<w;x+=step) stroke(ctx,[[x,0],[x,h]],'#d9d6c5');
  for (let y=view.y%step;y<h;y+=step) stroke(ctx,[[0,y],[w,y]],'#d9d6c5');
  ctx.fillStyle='#425847';
  ctx.fillText(unit+' m',16,22);
  stroke(ctx,[[16,26],[16,30],[16+step,30],[16+step,26]],'#425847',1.5);
  if (!line.length) {
    ctx.textAlign='center';ctx.font='600 20px Segoe UI';
    ctx.fillText('Draw your first turns',w/2,h/2);
    return;
  }
  const centre=line.map(p=>xy(p));
  stroke(ctx,centre,'#c4985628',Math.max(13,view.k*28));
  for (let i=0;i<line.length;i+=Math.max(1,Math.round(4/view.k))) {
    const p=line[i];
    for (const side of [-1,1]) {
      const bank=side<0?p.left:p.right;
      stroke(ctx,[xy(p,side*(p.width/2+1)),xy(p,side*(p.width/2+2+Math.abs(bank)*.19))],
        bank>0?'#b3774388':'#6c938788',1.4);
    }
  }
  const edges=[...line.map(p=>xy(p,p.width/2)),...line.map(p=>xy(p,-p.width/2)).reverse()];
  stroke(ctx,edges,'#225747',1,true);
  stroke(ctx,centre,'#225747',3);
  ctx.setLineDash([6,6]);stroke(ctx,centre,'#fff8d8',1.3);ctx.setLineDash([]);
  line.forEach((p,i)=>{
    if (p.issue) stroke(ctx,[centre[i-1]||centre[i],centre[i]],'#ba432c',6);
  });
  const problem=line.findIndex(p=>p.issue);
  if(problem>=0){
    const [x,y]=centre[problem];
    ctx.beginPath();ctx.arc(x,y,16,0,Math.PI*2);
    ctx.strokeStyle='white';ctx.lineWidth=6;ctx.stroke();
    ctx.strokeStyle='#b13717';ctx.lineWidth=3;ctx.stroke();
  }
  handles.forEach((p,i)=>{
    const [x,y]=xy(p);
    if (selectedPoint===i) dot(ctx,x,y,9,'#ffcf68');
    if (doc.path[i].turn) {
      dot(ctx,x,y,5,'#ffcf68');
      ctx.fillStyle='#804617';ctx.fillText('R'+doc.path[i].radius,x+7,y+19);
    } else dot(ctx,x,y,4);
  });
  for (const [p,label] of [[line[0],'START'],[line.at(-1),'END']]) {
    if (p===line[0] && label==='END') continue;
    const [x,y]=xy(p), by=y>34?y-30:y+10;
    ctx.fillStyle='#123c31';ctx.fillRect(x-23,by,46,18);
    ctx.textAlign='center';ctx.fillStyle='white';ctx.fillText(label,x,by+13);
    dot(ctx,x,y,5,'#ffc340');
  }
  ctx.save();
  const [x,y]=xy(at);
  ctx.translate(x,y);ctx.rotate(at.heading);
  stroke(ctx,[[-9,-8],[12,0],[-9,8],[-6,0],[-9,-8]],'#123c31',4);
  stroke(ctx,[[-9,-8],[12,0],[-9,8],[-6,0]],'#ffc340',1,true);
  ctx.restore();
  if(pen&&route.handles[selectedPoint]&&!doc.path[selectedPoint].turn){
    const anchor=xy(route.handles[selectedPoint]);
    for(const {u,v} of penHandles()){
      stroke(ctx,[anchor,[u,v]],'white',4);
      stroke(ctx,[anchor,[u,v]],'#075ea0',2);
      dot(ctx,u,v,5,'white','#075ea0');
    }
    const [x,y]=anchor;
    ctx.fillStyle='white';ctx.fillRect(x-6,y-6,12,12);
    ctx.fillStyle='#075ea0';ctx.fillRect(x-4,y-4,8,8);
  }
}

const hints={elevation:'Height in metres. Set a steady descent, then add crests and dips.'};
function drawGraph(at) {
  const {ctx,w,h}=surface('graph');
  let [,unit,min,max]=fields[layer];
  const a=doc[layer], scale=layer==='elevation'?route.length/1000:1;
  let lo=min,hi=max;
  let begin=0,end=1;
  if (layer==='elevation') {
    if (doc.heightLength && scale) {max=10000/scale;min=-max;}
    const low=Math.min(...a.map(p=>p[1])), high=Math.max(...a.map(p=>p[1]));
    const margin=Math.max(30,(high-low)*.15,80-(high-low)/2);
    lo=Math.max(min,low-margin);
    hi=Math.min(max,high+margin);
    if (scale && Number($('profileSpan').value)) {
      const {start,span}=elevationWindow(route.length,at.s);
      begin=start/route.length;
      end=(start+span)/route.length;
      const {top,range}=visibleHeights(route,start,span);
      hi=Math.min(max,top/scale);
      lo=Math.max(min,(top-range)/scale);
    }
  }
  if (action?.type==='graph') ({lo,hi,begin,end}=action.graph);
  const x=t=>66+(t-begin)/(end-begin)*(w-98), y=v=>13+(hi-v)/(hi-lo)*(h-42);
  // Dense 3D passes can have thousands of samples. Draw and hit-test
  // the same subset of handles, retaining every sample in the curve.
  const handles=[];
  for (let i=0;i<a.length-1;i++) {
    if (a[i][0]<begin || a[i][0]>end) continue;
    if (handles.length && x(a[i][0])-x(a[handles.at(-1)][0])<14) continue;
    if (i && x(1)-x(a[i][0])<14) continue;
    handles.push(i);
  }
  if (end>=1) handles.push(a.length-1);
  graph={x,y,lo,hi,begin,end,handles,t:px=>begin+(end-begin)*clamp((px-66)/(w-98),0,1),
         value:py=>clamp(hi-(py-13)*(hi-lo)/(h-42),lo,hi)};
  ctx.fillStyle='#506859';ctx.textAlign='right';
  const divisions=h<104?2:4;
  for (let i=0;i<=divisions;i++) {
    const v=lo+(hi-lo)*i/divisions;
    stroke(ctx,[[x(begin),y(v)],[x(end),y(v)]],'#d8ddcf');
    const decimals=layer==='width'||(layer==='elevation' && (hi-lo)*scale<10)?1:0;
    ctx.fillText((v*scale).toFixed(layer==='elevation' && (hi-lo)*scale<1?2:decimals)+unit,60,y(v)+4);
  }
  const ticks=Math.max(2,Math.floor(w/130));
  for (let i=0;i<=ticks;i++) {
    const t=begin+(end-begin)*i/ticks;
    stroke(ctx,[[x(t),y(lo)],[x(t),y(hi)]],'#d8ddcf');
    ctx.textAlign='center';ctx.fillText((t*route.length).toFixed((end-begin)*route.length<10?1:0)+' m',x(t),h-9);
  }
  if (!route.length) return;
  if (lo<0 && hi>0) stroke(ctx,[[x(begin),y(0)],[x(end),y(0)]],'#849d8a');
  const points=Array.from({length:501},(_,i)=>{
    const t=begin+(end-begin)*i/500;
    return [x(t),y(route.curves[layer](t))];
  });
  stroke(ctx,[[x(begin),y(lo)],...points,[x(end),y(lo)]],'#63947740',1,true);
  stroke(ctx,points,'#21614d',2.5);
  for (const i of handles) dot(ctx,x(a[i][0]),y(a[i][1]),5);
  if (at.t<begin || at.t>end) return;
  stroke(ctx,[[x(at.t),y(lo)],[x(at.t),y(hi)]],'#b96828',1.5);
  dot(ctx,x(at.t),y(at[layer]),5,'#ffc340');
}
function paint() {
  const {line,length,warning}=route;
  $('saved').textContent=saved===JSON.stringify(doc)?'Free Draw · Sketch ready':'Unsaved changes';
  if (!$('ride').hidden) {
    if (!length) leaveRide();
    else drawRide();
    return;
  }
  $('enterRide').disabled=$('enterElevation').disabled=!length;
  const at=length?Banking.sample(route,length*Number($('seek').value)/1000):
    line[0]||{t:0,s:0,width:5.5,camber:0,left:0,right:0,z:0,grade:0};
  $('gradeBox').hidden=layer!=='elevation';
  syncHeights();
  $('hint').textContent=hints[layer]+' Click to add points, drag to shape, right-click to remove.'+
    (layer==='elevation'?' Scroll to zoom.':'');
  $('undo').disabled=!past.length;$('redo').disabled=!future.length;
  $('left').disabled=$('right').disabled=$('seek').disabled=!length;
  $('station').textContent=Math.round(at.s)+' m';
  const steep=route.peak>30?'Peak grade '+route.peak.toFixed(1)+'%. Check for abrupt height changes.':'';
  $('status').textContent=message||warning||steep||(length && length<80?'Draw at least 80 m for a geometry check.':'');
  $('stats').textContent=(length/1000).toFixed(2)+' km in plan · '+signed(length?line.at(-1).z-line[0].z:0)+' m overall';
  const tilt=Math.atan(Math.abs(at.camber)/100)*180/Math.PI;
  const rows=[['Height',at.z,'m'],['Grade',at.grade,'%'],['Left',at.left,'%'],['Right',at.right,'%'],
    ['Tilt',tilt,tilt<.05?'°':at.camber>0?'° L':'° R'],['Width',at.width,'m']];
  $('values').replaceChildren(...rows.map(([name,v,u])=>{
    const span=document.createElement('span'), b=document.createElement('b');
    span.textContent=name;b.textContent=(name==='Width'||name==='Tilt'?v.toFixed(1):signed(v))+u;
    span.append(b);return span;
  }));
  drawMap(at);drawGraph(at);
}

function removePoint(index){
  const path=doc.path.filter((_,i)=>i!==index);
  const inserted=route.inserted?.filter(i=>i!==index).map(i=>i>index?i-1:i);
  const bezier=doc.bezier?.filter((_,i)=>i!==index);
  edit(bezier?{...doc,path,inserted,bezier}:{...doc,path,inserted});
}
function withHandles(base,index,entry){
  const bezier=base.path.map((_,i)=>i===index?entry:base.bezier?.[i]??null);
  return {...base,bezier};
}
function startPen(e,index,x,y,nearest){
  const before=doc;
  const handle=penHandles().find(h=>Math.hypot(x-h.u,y-h.v)<8 &&
    Math.hypot(x-h.u,y-h.v)<nearest);
  if(handle)index=selectedPoint;
  else if(index>=0){
    if(doc.path[index].turn)return false;
    if(e.ctrlKey||e.metaKey){
      if(doc.bezier?.[index])edit(withHandles(doc,index,null));
      selectedPoint=index;paint();return true;
    }
    if(!e.altKey)return false;
  }else{
    index=doc.path.length;
    const path=[...doc.path,[(x-view.x)/view.k,(y-view.y)/view.k]];
    if(!change(withHandles({...doc,path},index,[null,null,false]))){paint();return true;}
    $('seek').value=1000;
  }
  selectedPoint=index;
  const entry=doc.bezier?.[index]??[...route.arms[index],false];
  action={type:'tangent',before,base:doc,index,entry,side:handle?.side??1,
    redraw:!handle,x,y};
  paint();return true;
}
function dragPen(e,x,y){
  const {base,index,entry,side,redraw}=action;
  if(!action.moved&&Math.hypot(x-action.x,y-action.y)<3)return;
  action.moved=true;
  const [u,v]=xy(route.handles[index]);
  const length=Math.hypot(x-u,y-v)/view.k;
  let angle=Math.atan2(y-v,x-u);
  if(e.shiftKey)angle=Math.round(angle/(Math.PI/4))*Math.PI/4;
  const next=entry.slice();
  next[side]=length*view.k<3?null:[length*Math.cos(angle),length*Math.sin(angle)];
  next[2]=!redraw&&(e.altKey||entry[2]);
  if(!next[2]){
    const opposite=entry[1-side];
    const size=!redraw&&opposite?Math.hypot(...opposite):length;
    next[1-side]=next[side]&&[-size*Math.cos(angle),-size*Math.sin(angle)];
  }
  change(withHandles(base,index,next));
  paint();
}
function mapInput(e, first) {
  const {offsetX:x,offsetY:y}=e;
  if (first) {
    let index=-1,nearest=10;
    route.handles.forEach((p,i)=>{
      const [u,v]=xy(p),distance=Math.hypot(u-x,v-y);
      if(distance<nearest){index=i;nearest=distance}
    });
    if (e.shiftKey || e.button===1 || (spaceHeld && e.button===0)) {
      action={type:'pan', x,y,view};panCursor();
      return;
    }
    if (e.button===2) {
      if(inserting){insertMode(false);return}
      if (index!==-1) removePoint(index);
      return;
    }
    if(inserting){
      try{
        const point=FreeDraw.insertPoint(route,(x-view.x)/view.k,(y-view.y)/view.k,12/view.k);
        const before=doc;
        if(change(point.doc)){
          remember(before);
          selectedPoint=point.index;
          $('seek').value=Math.round(1000*route.handles[point.index].t);
          insertMode(false);
        }
      }catch(error){message=error.message}
      paint();return;
    }
    if(pen&&startPen(e,index,x,y,nearest))return;
    selectedPoint=index;
    action={type:'map', before:doc,index};
    if (index>=0 && doc.path[index].turn) {
      const entry=route.handles[index-1], exit=route.handles[index];
      const diameter=2*doc.path[index].radius;
      action.arc={entry,dx:(exit.x-entry.x)/diameter,dy:(exit.y-entry.y)/diameter};
      $('radius').value=doc.path[index].radius;
      $('seek').value=Math.round(500*(entry.t+exit.t));
      paint();return;
    }
    if (index>=0) {paint();return;}
  }
  if(action.type==='tangent')return dragPen(e,x,y);
  if (action.type==='pan') {
    view={...view,x:action.view.x+x-action.x,y:action.view.y+y-action.y};
    paint(); return;
  }
  const p=[(x-view.x)/view.k,(y-view.y)/view.k], path=doc.path.slice();
  if (action.arc) {
    const {entry,dx,dy}=action.arc;
    const radius=clamp(Math.round(((p[0]-entry.x)*dx+(p[1]-entry.y)*dy)/2),8,100);
    path[action.index]={...path[action.index],radius};
    $('radius').value=radius;
  } else if (action.index>=0) path[action.index]=p;
  else {
    const last=route.line.at(-1);
    if (!first && last && Math.hypot(last.x-p[0],last.y-p[1])<Math.max(7,20/view.k)) return;
    path.push(p);
  }
  if (change({...doc,path})) {
    const point=route.handles.at(action.index);
    $('seek').value=action.arc?Math.round(500*(route.handles[action.index-1].t+point.t)):Math.round(1000*point.t);
  }
  paint();
}
function graphInput(e,first) {
  if (!route.length) return;
  const {offsetX:x,offsetY:y}=e;
  const keys=doc[layer].slice();
  if (first) {
    const index=graph.handles.find(i=>Math.hypot(x-graph.x(keys[i][0]),y-graph.y(keys[i][1]))<11)??-1;
    if (e.button===2) {
      if (index>0 && index<keys.length-1) edit({...doc,[layer]:keys.filter((_,i)=>i!==index)});
      return;
    }
    selectedPoint=-1;
    action={type:'graph',before:doc,index,graph};
    if (layer==='elevation') profileStart=graph.begin*route.length;
    if (index>=0) {
      $('seek').value=Math.round(1000*keys[index][0]);paint();return;
    }
  }
  const {index}=action;
  let t=graph.t(x);
  const value=graph.value(y);
  if (index>=0) {
    if (index===0) t=0;
    else if (index===keys.length-1) t=1;
    else {
      const gap=Math.min(.00001,(keys[index+1][0]-keys[index-1][0])/2);
      t=clamp(t,keys[index-1][0]+gap,keys[index+1][0]-gap);
    }
    keys[index]=[t,value];
  } else {
    // A stroke replaces only the interval traversed, with sparse editable knots.
    const last=action.last;
    const span=graph.end-graph.begin, snap=Math.max(.01*span,1e-6);
    if (last!=null && Math.abs(t-last)<Math.max(.018*span,1e-6) && t>snap && t<1-snap) return;
    if (t<snap) t=0;
    if (t>1-snap) t=1;
    const a=Math.min(t,last??t), b=Math.max(t,last??t);
    const keep=keys.filter(([u])=>u!==t && (u===0 || u===1 || u===last ||
      ((u<a || u>b) && Math.abs(u-t)>Math.max(.009*span,1e-6))));
    keep.push([t,value]);
    keys.splice(0,keys.length,...keep.sort((a,b)=>a[0]-b[0]));
    action.last=t;
  }
  change({...doc,[layer]:keys});
  $('seek').value=Math.round(1000*t);
  paint();
}
for (const [id,input] of [['map',mapInput],['graph',graphInput]]) {
  const canvas=$(id);
  canvas.oncontextmenu=e=>e.preventDefault();
  canvas.onpointerdown=e=>{
    if (action) return;
    canvas.focus({preventScroll:true});
    input(e,true);
    if (action) canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove=e=>{
    if (action && canvas.hasPointerCapture(e.pointerId)) input(e,false);
  };
  canvas.onlostpointercapture=()=>{
    if (action?.before) remember(action.before);
    action=null;panCursor();paint();
  };
}
$('map').onwheel=e=>{
  e.preventDefault();
  const {offsetX:x,offsetY:y}=e;
  const k=clamp(view.k*Math.exp(-e.deltaY*.0015),.01,15);
  view={k,x:x-(x-view.x)*k/view.k,y:y-(y-view.y)*k/view.k};
  paint();
};
$('load').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const file=e.target.files[0];
  if (!file) return;
  e.target.value='';
  try {
    if (file.size>2000000) throw Error('Open a sketch under 2 MB.');
    const next=JSON.parse(await file.text());
    build(next);
    if(window.parent===window)saved=JSON.stringify(next);
    else window.contourDrawing?.detach?.();
    edit(next,true);
  } catch (err) {
    message='Could not open sketch. '+err.message;
    paint();
  }
};
function serializeSketch(){
  if (action) return;
  if (pendingHeights()) {
    if (heights.hidden) {
      if ($('ride').hidden) {layer='elevation';paint();}
      else setTool('elevation');
    }
    heights.requestSubmit();
    if (pendingHeights()) return;
  }
  return JSON.stringify(doc);
}
// The parent receives a summary and a single-use proposal, never the mutable
// sketch. Keep creation, undo and geometry validation on the same edit path.
function wizardSketch(){
  const position=()=>$('ride').hidden?route.length*Number($('seek').value)/1000:travel.s;
  const ready=()=>!action&&!grab&&!pendingHeights()&&!frame;
  if(!ready())throw Error('Stop cruising and finish the current drag or height edit first.');
  const before=route,station=position(),mode=$('ride').hidden?'plan':tool;
  const current=()=>ready()&&route===before&&position()===station&&mode===($('ride').hidden?'plan':tool);
  const {length,line}=route;
  const sample=length?Banking.sample(route,station):null;
  const state={mode,edgeRepair:1,tightEdges:line.some(p=>p.issue==='Tight inside edge'),stageGenerator:1,bendRefit:1,sketchEdits:1,length:Math.round(length),station:Math.round(station),points:doc.path.length,
    variableWidth:doc.width.some(p=>p[1]!==doc.width[0][1]),
    width:sample?.width,bank:sample?-Math.atan(sample.camber/100)*180/Math.PI:0,
    grade:sample?.grade,warning:route.warning,
    peakGrade:route.peak,relief:line.length?Math.max(...line.map(p=>p.z))-Math.min(...line.map(p=>p.z)):0,
    widthRange:[Math.min(...doc.width.map(p=>p[1])),Math.max(...doc.width.map(p=>p[1]))]};
  if(length)Object.assign(state,{roadMath:1,survey:RoadMath.inspect(route,station)});
  function propose(kind,value,span,terrain,width,drive={}){
    if(kind==='repairEdges'){
      const {checked,sites,shift,points,remaining,from,to}=FreeDraw.repairEdges(route);
      const where=sites.slice(0,5).map(s=>s+' m').join(', ')+(sites.length>5?' and '+(sites.length-5)+' more':'');
      const plan=finish(checked,false,[
        (remaining?'Partial repair. Some tight edges remain.':'All tight inside edges cleared in preview.')+
        ' Adjust '+points+' point'+(points===1?'':'s')+' by up to '+shift.toFixed(2)+' m near '+where+'.',
        'Width settings unchanged. Gold is the original, blue is the repair.'
      ]);
      const samples=r=>r.line.filter(p=>p.s>=r.handles[from].s&&p.s<=r.handles[to].s).map(p=>[p.x,p.y,p.z]);
      return {...plan,comparison:[samples(route),samples(checked)]};
    }
    if(kind==='design'){
      const {checked,lo,hi,finish:end,stats,before:original,trials}=RoadMath.solve(route,station,value);
      const plan=finish(checked,false,[]);
      const sample=(r,to)=>Array.from({length:301},(_,i)=>{
        const p=Banking.sample(r,lo+(to-lo)*i/300);
        return [p.x,p.y,p.z,p.width,p.camber];
      });
      const comparison=[sample(route,hi),sample(checked,end)];
      const radius=k=>k<.0001?'straight':Math.round(1/k)+' m';
      const changes=RoadMath.bendChanges(route,checked,station,lo,hi);
      const summary=changes+'Section '+Math.round(lo)+'–'+Math.round(hi)+' m\n'+
        'Tightest sampled radius '+radius(original.peak)+' → '+radius(stats.peak)+
        ' · peak grade '+original.grade.toFixed(1)+' → '+stats.grade.toFixed(1)+'%\n'+
        'Width '+stats.minWidth.toFixed(1)+'–'+stats.maxWidth.toFixed(1)+' m · gold original, blue proposed.'+plan.summary;
      return {...plan,summary,comparison,trials,graphs:['rise','width','camber'].filter(k=>k in value)};
    }
    if(kind==='openBends'||kind==='openRemaining'){
      const all=kind==='openRemaining';
      const {checked,count,from,to,last,factor}=FreeDraw.previewBends(route,station,value,all?undefined:span);
      const plan=finish(checked,all,[]);
      const samples=r=>r.line.filter(p=>p.s>=r.handles[from].s&&p.s<=r.handles[to].s).map(p=>[p.x,p.y,p.z]);
      const summary=(all?'Stretch all turns and straights to the finish. The finish moves.':
        'Open '+count+' bend'+(count===1?'':'s')+'.')+' From '+Math.round(route.handles[from].s)+
        ' m · target radius ×'+Number(factor.toFixed(3))+(factor<value?' (reduced to avoid a conflict)':'')+
        '. Width settings retained.\nGold shows the original, blue shows the proposed line. '+plan.summary;
      return {...plan,summary,comparison:[samples(route),samples(checked)],apply(){
        plan.apply();
        if(!all){
          const next=route.handles[last-1];
          if(mode==='plan'){
            $('seek').value=1000*next.t;
            paint();
          }else{
            seekRide(next.s);
          }
        }
      }};
    }
    if(kind==='stage'){
      const {road,hairpins,clearOfHairpins}=generateStage(FreeDraw,value,span,terrain,width,Math.random,drive);
      if(drive.noHairpins&&!clearOfHairpins)throw Error('That layout still has a hairpin. Try another layout.');
      return stagePlan(width);
      function stagePlan(width){
        const {line}=road;
        const samples=line.filter((p,i)=>i%4===0||p===line.at(-1)).map(p=>[p.x,p.y,p.z]);
        const describe=style=>({wild:'technical',breather:'room to breathe',gentle:'gentle',nervous:'quick linked turns'})[style]??style;
        const labels=drive.sequence?.length===3?['Opening','middle','finish']:['First half','second half'];
        const heights=samples.map(p=>p[2]);
        const relief=Math.round(Math.max(...heights)-Math.min(...heights));
        const summary=(road.length/1000).toFixed(2)+' km · '+width+' m wide · '+relief+' m of relief\n'+
          RoadMath.inspect(road,0).totalBends+' measured turns'+(hairpins?' including '+hairpins+' hairpin'+(hairpins===1?'':'s'):'')+
          '. '+(drive.noHairpins?'No generated hairpins. ':'')+
          (drive.sequence?drive.sequence.map((style,i)=>labels[i]+' – '+describe(style)).join(', ')+'. ':'')+
          (drive.pass?'Climb then descent, crest near '+Math.round(road.length/2)+' m.':
          'Banked corners and a '+(terrain==='flat'?'flat road':terrain==='rolling'?'rolling profile':terrain)+'.')+
          (doc.path.length?' Replaces this sketch, including all profiles. Undo restores it.':'');
        return {summary,samples,clearOfHairpins,withWidth(next){
          if(!current())throw Error('The sketch changed. Ask again here.');
          if(!Number.isFinite(next)||next<3||next>12)throw Error('Choose a width from 3 to 12 m.');
          return stagePlan(next);
        },apply(blind){
          if(!current())throw Error('The sketch or position changed. Ask again here.');
          edit({...road.doc,width:FreeDraw.constant(width)},true);
          $('seek').value=0;
          if(blind){setMini(false);enterRide('camber')}
          else paint();
        }};
      }
    }
    return combine([[kind,value,span]]);
  }
  function step(route,[kind,value,span]){
    const {doc,length,line}=route;
    let next,summary,fit=false;
    if(kind==='straight'){
      const last=line.at(-1)??{x:0,y:0},heading=last.heading||0;
      const path=doc.path.length?doc.path:[[0,0]];
      next={...doc,path:[...path,[last.x+value*Math.cos(heading),last.y+value*Math.sin(heading)]]};
      summary='Add a '+value+' m straight at the finish.';fit=true;
    }else{
      if(!length)throw Error('Start with a straight or draw at least two points.');
      if(kind==='leftHairpin'||kind==='rightHairpin'){
        const turn=kind==='rightHairpin'?1:-1;
        next={...doc,path:[...doc.path,{turn,radius:value}]};
        summary='Append a '+value+' m radius '+(turn===1?'right':'left')+' hairpin.';fit=true;
      }else if(kind==='roadWidth'){
        next={...doc,width:FreeDraw.constant(value)};
        summary='Replace the whole width profile with a '+value+' m driving lane.';
      }else if(kind==='grade'){
        next=FreeDraw.fullSlope(doc,value);
        summary='Replace every hill and dip with a constant '+value+'% grade.';
      }else if(kind==='lift'){
        next={...doc,elevation:FreeDraw.lift(doc.elevation,route,station,span/2,value)};
        summary=(value>0?'Raise':'Lower')+' the road by '+Math.abs(value)+' m at '+Math.round(station)+' m, easing out over '+span/2+' m each way.';
      }else if(kind==='bankTurns'){
        next={...doc,camber:FreeDraw.bankTurns(route,value)};
        summary='Replace the banking profile with inward tilt up to '+value+'° through the turns.';
      }else if(kind==='bank'){
        const half=(span??80)/2,from=Math.max(0,station-half),to=Math.min(length,station+half);
        const pass=Banking.stroke(route);
        const slope=-100*Math.tan(value*Math.PI/180);
        pass.add(from,slope);pass.add(to,slope);
        next={...doc,camber:pass.finish(doc.camber)};
        summary='Set '+(value?Math.abs(value)+'° '+(value>0?'right':'left'):'level')+' from '+
          Math.round(from)+' to '+Math.round(to)+' m with eased ends.';
      }else throw Error('Choose a sketch edit.');
    }
    const checked=build(next);
    if(checked.warning&&checked.warning!==route.warning)throw Error(checked.warning+'. Try a gentler change.');
    return {checked,summary,fit};
  }
  function combine(steps){
    let checked=route,fit=false;
    const summary=[];
    for(const args of steps){
      const change=step(checked,args);
      checked=change.checked;
      fit||=change.fit;
      summary.push(change.summary);
    }
    return finish(checked,fit,summary);
  }
  function finish(checked,fit,summary){
    if(JSON.stringify(doc)===JSON.stringify(checked.doc))throw Error('The sketch already has those settings.');
    if(checked.peak>50&&checked.peak>route.peak+.01)
      throw Error('That would make the slope steeper than 50%. Try a smaller rise or a longer approach.');
    return {summary:summary.join('\n')+'\nRoad length '+Math.round(checked.length)+' m · peak grade '+checked.peak.toFixed(1)+'%.'+
      (checked.warning?' Stage creation blocked. '+checked.warning+'. Use Show on map to find it.':''),
      apply(){
        if(!current())throw Error('The sketch or position changed. Ask again here.');
        edit(checked.doc,fit);
      }};
  }
  // This plan stays in the editor. Only measurements go into the conversation.
  function fitCorner(index,goal){
    if(!current())throw Error('The sketch changed. Ask again here.');
    const result=RoadMath.fitCorner(route,index,goal);
    if(!result)return;
    const {checked,bend,after,lo,hi,was,now,reach,lift}=result;
    const plan=finish(checked,false,[]);
    const points=r=>Array.from({length:201},(_,i)=>{
      const s=lo+(hi-lo)*i/200,p=Banking.sample(r,s);
      return [p.x,p.y,p.z,p.width,p.camber,1000*Math.abs(RoadMath.curvature(r,s))];
    });
    const graphs=[],summary=['Turn '+(index+1)+' · '+(bend[2]>0?'right':'left')+' · '+Math.round(lo)+'–'+Math.round(hi)+' m'];
    const part=goal.part==='entry'?'Entry':goal.part==='exit'?'Exit':'Apex';
    if(goal.apexShift)summary.push('Tightest point '+bend[4]+' → '+after[4]+' m from the start');
    if(goal.percent||goal.apexShift){
      graphs.push('curve');
      summary.push('Minimum sampled radius '+bend[3]+' → '+after[3]+' m');
      let offset=0;
      for(let s=lo;s<=hi;s+=.5){
        const a=Banking.sample(route,s),b=Banking.sample(checked,s);
        offset=Math.max(offset,Math.hypot(a.x-b.x,a.y-b.y));
      }
      const shift=offset<1?(100*offset).toFixed(1)+' cm':offset.toFixed(2)+' m';
      summary.push('Largest centerline movement '+shift);
    }
    if(goal.relief){
      graphs.push('rise');
      const z=Banking.sample(route,now.s).z;
      summary.push(part+' height at '+Math.round(now.s)+' m · '+z.toFixed(2)+' → '+now.z.toFixed(2)+' m');
      const a=Banking.sample(checked,now.s-reach/2).grade,b=Banking.sample(checked,now.s+reach/2).grade;
      const shape=a>0&&b<0?'Crest':a<0&&b>0?'Dip':'Slope';
      summary.push(shape+' · approach '+a.toFixed(1)+'%, departure '+b.toFixed(1)+'%');
    }
    if(goal.camber!==undefined){
      const tilt=v=>Math.abs(v)<.05?'level':Math.abs(v).toFixed(1)+'% '+(v*bend[2]<0?'inward':'outward');
      graphs.push('camber');
      summary.push(part+' camber '+tilt(was.camber)+' → '+tilt(now.camber));
    }
    if(goal.width!==undefined||goal.widthDelta){
      graphs.push('width');
      summary.push(part+' width '+was.width.toFixed(2)+' → '+now.width.toFixed(2)+' m');
    }
    summary.push('Other bend radii and stage length held. Gold is the original, blue is the preview.');
    return {...plan,summary:summary.join('\n'),comparison:[points(route),points(checked)],graphs,
      radius:after[3],changedBend:after,bounds:[lo,hi],
      lift,heightAfter:now.z,widthBefore:was.width,widthAfter:now.width,bankBefore:-Math.sign(bend[2])*was.camber};
  }
  return {state,current,propose,combine,fitCorner,
    cornerSurface:([start,end,angle,,apex],part)=>{
      const s=part==='entry'?(3*start+end)/4:part==='exit'?(start+3*end)/4:apex;
      const p=Banking.sample(route,s);
      return {width:p.width,camber:-Math.sign(angle)*p.camber,z:p.z};
    },
    anchor:([start,end,angle,,apex])=>({
      side:angle>0?'right':'left',apex,count:route.handles.length,
      first:Math.max(0,route.handles.findIndex(p=>p.s>=start)-2),
      last:Math.min(route.handles.length-1,route.handles.findLastIndex(p=>p.s<=end)+2)
    }),
    shapeSection:(from,to,goal,pin)=>RoadMath.shapeSection(route,from,to,goal,pin),
    // Numbered corners use the full local survey. Keep the planner payload bounded.
    allBends:()=>RoadMath.inspect(route,station,true).bends,
    tune:(indexes,percent,full)=>RoadMath.fitBends(route,station,indexes,percent,full)};
}

// The desktop editor embeds the same drawing surface. Its parent owns the
// route name, confirmation and creation of the independent stage.
if (window.parent!==window) {
  document.querySelector('header em').hidden=true;
  $('saved').nextElementSibling.textContent='Creating a stage keeps your original road intact';
  $('exportSketch').hidden=false;
  $('save').title='Save sketch to this workspace (Ctrl+S). Save As with Ctrl+Shift+S.';
  // Existing stages have separate controls for the installed road.
  $('enterRide').title='Tilt the road in this sketch only';
  window.contourDrawing={
    wizard:wizardSketch,
    hasTightEdges:()=>route.line.some(p=>p.issue==='Tight inside edge'),
    blocker:()=>route.warning||(route.length<80?'Draw at least 80 m of road.':''),
    showIssue(){
      const p=route.line.find(point=>point.issue);
      if(!p||action)return;
      if(!$('ride').hidden)leaveRide();
      const map=$('map'),k=clamp(Math.min(map.clientWidth,map.clientHeight)/85,1,12);
      view={k,x:map.clientWidth/2-p.x*k,y:map.clientHeight/2-p.y*k};
      $('seek').value=Math.round(1000*p.t);
      map.focus({preventScroll:true});
      insertMode(false);
    },
    setStyle(style){
      drive.dataset.style=style;
      if (!$('ride').hidden && route.length) drawRide();
    },
    open(sketch,mode,at){
      if(sketch)$('enterRide').textContent=$('bankMode').textContent=$('bankShortcut').textContent='Sketch tilt';
      if(!change(sketch===undefined?blank():sketch))throw Error(message);
      past.length=future.length=0;
      selectedPoint=-1;
      saved=JSON.stringify(doc);
      profileStart=null;
      // Painting stations include the 40 m approach and use 3D distance.
      // The sketch cursor uses horizontal distance from the timing line.
      if(Number.isFinite(at)&&route.length){
        let distance=40,position=0;
        for(let i=1;i<route.line.length&&at>distance;i++){
          const a=route.line[i-1],b=route.line[i],gap=Math.hypot(b.s-a.s,b.z-a.z);
          position=a.s+(b.s-a.s)*Math.min(1,(at-distance)/gap);
          distance+=gap;
        }
        $('seek').value=1000*position/route.length;
      }
      fitView();paint();
      if(mode==='tilt')enterRide('camber');
    },
    changed:()=>!!action||pendingHeights()||JSON.stringify(doc)!==saved,
    focus:()=>$('map').focus({preventScroll:true}),
    markSaved(data){saved=data;paint();},
    serialize:serializeSketch
  };
}
$('exportSketch').onclick=()=>{
  const data=serializeSketch();
  if(!data)return;
  const a=document.createElement('a');
  a.download='Contour-sketch.json';
  a.href=URL.createObjectURL(new Blob([data],{type:'application/json'}));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  if(window.parent===window)saved=data;
  paint();
  $('saved').textContent=window.parent===window?'Download requested · Check your downloads':'Export requested · Check your workspace exports folder';
};
$('save').onclick=()=>window.contourDrawing?.save?window.contourDrawing.save(false):$('exportSketch').click();
if(window.parent===window)window.onbeforeunload=e=>{
  if (pendingHeights() || JSON.stringify(doc)!==saved) {e.preventDefault();e.returnValue=true;}
};
window.onkeydown=e=>{
  if (e.isComposing || e.altKey) return;
  const key=e.key.toLowerCase(), ctrl=e.ctrlKey||e.metaKey;
  const field=e.target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
  if ($('ride').hidden && !field) {
    if (!ctrl && key==='p' && !action && !e.repeat) {e.preventDefault();insertMode(false,!pen);return;}
    if (key==='escape' && pen && !action) {e.preventDefault();insertMode(false);return;}
    if (!ctrl && key==='2' && !action) {e.preventDefault();insertMode(true);return;}
    if (key==='escape' && inserting) {e.preventDefault();insertMode(false);return;}
    if (!ctrl && e.code==='Space') {
      e.preventDefault();spaceHeld=true;panCursor();return;
    }
    if (ctrl && key==='0') {
      e.preventDefault();if (!action) $('fit').click();return;
    }
    if (key==='escape') {
      e.preventDefault();
      if (action?.before) change(action.before);
      if (action?.type==='pan') view=action.view;
      action=null;selectedPoint=-1;releaseSpace();paint();return;
    }
    if (!ctrl && key==='delete' && !action && selectedPoint>=0) {
      e.preventDefault();
      removePoint(selectedPoint);
      return;
    }
  }
  if (!ctrl) return;
  if (!['z','y','s'].includes(key)) return;
  if (key!=='s' && field && e.target.type!=='range') return;
  e.preventDefault();
  if (!$('ride').hidden) {
    stopRide();
    if (key==='s') finishGrab();
  }
  if (action || (key==='s' && e.repeat)) return;
  if (key==='s' && window.contourDrawing?.save) return window.contourDrawing.save(e.shiftKey);
  $(key==='s'?'save':key==='y'||e.shiftKey?'redo':'undo').click();
};
new ResizeObserver(()=>{fitView();paint();}).observe($('map'));
fitView();paint();
