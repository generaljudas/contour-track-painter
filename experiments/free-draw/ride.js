'use strict';
const held=new Set();
const drive=$('drive');
let travel={s:0,speed:0,velocity:0};
let previousRoute;
let grab=null, frame=0, clock=0, halfSpan=1;
const bankHelp=$('dragHelp').textContent;
let tool='camber';

function setTool(field) {
  if (grab) return;
  tool=field;
  const grade=tool==='elevation';
  $('bankMode').setAttribute('aria-pressed',String(!grade));
  $('gradeMode').setAttribute('aria-pressed',String(grade));
  $('sideEditor').hidden=!grade;
  chart=null;hover=null;
  drive.classList.toggle('grade',grade);
  drive.setAttribute('aria-label',grade?'Drag up to climb or down to descend':bankHelp);
  drive.focus({preventScroll:true});
  drawRide();
}
function enterRide(field) {
  if (!route.length || action) return;
  const fraction=Number($('seek').value)/1000;
  const restart=fraction===1 && previousRoute!==route;
  travel={s:restart?0:fraction*route.length,speed:0,velocity:0};
  message='';
  document.querySelector('main').hidden=true;
  $('ride').hidden=false;
  setTool(field);
}
function leaveRide() {
  stopRide();
  finishGrab();
  $('ride').hidden=true;
  document.querySelector('main').hidden=false;
  previousRoute=route;
  $('seek').value=route.length?travel.s/route.length*1000:0;
  fitView();paint();
}
function stopRide() {
  held.clear();
  travel.speed=travel.velocity=clock=0;
  cancelAnimationFrame(frame);frame=0;
  if (!$('ride').hidden && route.length) drawRide();
}
function seekRide(s) {
  stopRide();chart=null;hover=null;profileStart=null;travel.s=s;drawRide();
}
$('enterRide').onclick=()=>enterRide('camber');
$('enterElevation').onclick=()=>enterRide('elevation');
$('bankMode').onclick=()=>setTool('camber');
$('gradeMode').onclick=()=>setTool('elevation');
$('exitRide').onclick=leaveRide;
$('startRide').onclick=()=>seekRide(0);
$('rideSeek').oninput=e=>seekRide(Number(e.target.value));
$('stopRide').onclick=stopRide;
$('rideUndo').onclick=()=>{stopRide();historyStep(past,future);};
$('rideRedo').onclick=()=>{stopRide();historyStep(future,past);};
$('level').onclick=()=>{
  const pass=Banking.stroke(route,tool);
  pass.add(travel.s,0);
  edit({...doc,[tool]:pass.finish(doc[tool])});
};

function setMini(visible) {
  $('mini').hidden=!visible;
  $('toggleMini').setAttribute('aria-pressed',String(visible));
}
$('toggleMini').onclick=()=>{setMini($('mini').hidden);drawRide()};
function drawMini(p) {
  if ($('mini').hidden) return;
  const {ctx,w,h}=surface('mini');
  const line=route.line;
  let l=Infinity,r=-Infinity,top=Infinity,bottom=-Infinity;
  for (const q of line) {
    l=Math.min(l,q.x);r=Math.max(r,q.x);
    top=Math.min(top,q.y);bottom=Math.max(bottom,q.y);
  }
  const k=Math.min((w-32)/Math.max(r-l,1),(h-32)/Math.max(bottom-top,1));
  const map=q=>[w/2+(q.x-(l+r)/2)*k,h/2+(q.y-(top+bottom)/2)*k];
  const path=[];
  for (let i=0;i<line.length;i+=Math.ceil(line.length/700)) path.push(map(line[i]));
  path.push(map(line.at(-1)));
  stroke(ctx,path,'#ecedda',2);
  dot(ctx,...path[0],3,'#fff');
  ctx.translate(...map(p));ctx.rotate(p.heading);
  const arrow=[[-7,-6],[9,0],[-7,6],[-4,0],[-7,-6]];
  stroke(ctx,arrow,'#173e32',4);stroke(ctx,arrow,'#ffc340',1,true);
}
function drawRide() {
  if ($('ride').hidden || !route.length || !drive.clientWidth) return;
  syncHeights(true);
  travel.s=clamp(travel.s,0,route.length);
  const grade=tool==='elevation';
  let scene=route;
  if (grab && grade) {
    const keys=grab.sideView?grab.keys:grab.pass.finish(doc.elevation);
    const elevation=FreeDraw.profile(keys);
    scene={...route,doc:{...doc,elevation:keys},curves:{...route.curves,elevation}};
  }
  const bank=grab && !grade?grab.pass.preview:route.curves.camber;
  // Look down the last few metres of fresh road, with the pen at the end
  // of the gold guide. The readouts and map track the pen itself.
  const tracing=grab?.pen && grab.axis;
  const eye=tracing?Math.max(0,travel.s-12):travel.s;
  const view=driveView(drive,scene,eye,bank,!!grab,grade);
  const p=tracing?Banking.sample(scene,travel.s):view.at;
  halfSpan=view.halfSpan;
  drawMini(p);
  const degrees=Math.atan(Math.abs(p.camber)/100)*180/Math.PI;
  if (grade) drawRelief(scene,p);
  const tilt=degrees<.05?'Level':degrees.toFixed(1)+'° '+(p.camber>0?'left':'right');
  const incline=Math.abs(p.grade)<.05?'Flat':Math.abs(p.grade).toFixed(1)+'% '+(p.grade>0?'uphill':'downhill');
  $('heightLabel').textContent=grade?signed(p.z)+' m height':incline;
  $('tiltLabel').textContent=grade?incline:tilt;
  $('metres').textContent=Math.round(p.s)+' m';
  $('total').textContent=Math.round(route.length)+' m';
  $('rideSeek').max=route.length;
  $('rideSeek').value=p.s;
  $('rideUndo').disabled=!past.length || !!grab;
  $('rideRedo').disabled=!future.length || !!grab;
  $('speed').textContent=travel.velocity?Math.max(1,Math.round(Math.abs(travel.velocity)*3.6)):0;
  $('direction').textContent=tracing?'Drawing':
    travel.velocity<0?'Reverse':travel.velocity>0?'Forward':
    travel.s===route.length?'Finish':travel.s===0?'Start':'Stopped';
  const help=grade?'Drag up to climb or down to descend · Hold as you travel':bankHelp;
  $('dragHelp').textContent=grab?'Release to finish this pass · Esc to cancel':message||help;
}

function tick(time) {
  frame=0;
  if ($('ride').hidden) return;
  const dt=clock?clamp((time-clock)/1000,0,.08):0;
  clock=time;
  const prev=travel.s;
  travel=Banking.advance(travel,held,dt,route.length);
  if (grab && !grab.sideView && prev!==travel.s) {
    grab.moved=true;
    grab.pass.add(travel.s,grab.value);
  }
  drawRide();
  if (travel.speed || held.has('KeyW') || held.has('KeyS')) frame=requestAnimationFrame(tick);
  else clock=0;
}
window.addEventListener('keydown',e=>{
  if ($('ride').hidden || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.type==='number') return;
  if (e.code==='KeyE' || e.code==='KeyB') {
    if (!e.repeat) setTool(e.code==='KeyE'?'elevation':'camber');
    return;
  }
  if (e.code==='Escape') {
    if (grab) {stopRide();finishGrab(true);}
    else leaveRide();
    return;
  }
  if (e.code==='Space') {
    e.preventDefault();stopRide();return;
  }
  if (!['KeyW','KeyS','ShiftLeft','ShiftRight'].includes(e.code)) return;
  e.preventDefault();
  if (grab?.sideView || e.repeat || held.has(e.code)) return;
  hover=null;
  profileStart=null;
  held.add(e.code);
  if (e.code==='KeyW' || e.code==='KeyS')
    travel.speed=Banking.adjust(travel.speed,(e.code==='KeyW'?1:-1)*5/3.6);
  if (!frame) frame=requestAnimationFrame(tick);
});
window.addEventListener('keyup',e=>held.delete(e.code));
window.addEventListener('blur',()=>{
  if (!$('ride').hidden) {stopRide();finishGrab();}
});
document.addEventListener('visibilitychange',()=>{
  if (document.hidden && !$('ride').hidden) {stopRide();finishGrab();}
});

drive.onpointerdown=e=>{
  if (grab || e.button!==0) return;
  drive.focus({preventScroll:true});
  drive.setPointerCapture(e.pointerId);
  const p=Banking.sample(route,travel.s);
  const start=tool==='elevation'?p.grade:p.camber;
  grab={x:e.clientX,y:e.clientY,id:e.pointerId,side:e.offsetX<drive.clientWidth/2?-1:1,
    halfSpan,start,value:start,pass:Banking.stroke(route,tool)};
  action={type:'ride'};
  grab.pass.add(travel.s,start);
  drawRide();
};
drive.onpointermove=e=>{
  if (!grab || grab.sideView || e.pointerId!==grab.id) return;
  const dy=e.clientY-grab.y;
  const next=tool==='elevation'?Banking.incline(grab,dy):Banking.tilt(grab,e.clientX-grab.x,dy);
  if (next===grab.value) return;
  grab.value=next;
  grab.pass.add(travel.s,next);
  drawRide();
};
function finishGrab(cancel=false) {
  if (!grab) return;
  const old=grab;
  grab=null;action=null;
  const canvas=old.sideView?relief:drive;
  if (canvas.hasPointerCapture(old.id)) canvas.releasePointerCapture(old.id);
  if (cancel && old.sideView) travel.s=old.camera;
  if (!cancel && old.sideView && old.lifting && !old.axis) travel.s=old.s;
  if (!cancel && old.lifting && old.axis) {
    // Leave room for another pull if the edited point hit the graph edge.
    const y=old.axes.y(old.z+old.delta);
    if (y<20 || y>old.axes.h-34) chart=null;
  }
  if (!cancel && (old.axis || old.moved))
    edit({...doc,[tool]:old.sideView?old.keys:old.pass.finish(doc[tool])});
  else drawRide();
}
drive.onpointerup=e=>{if (!grab?.sideView && grab?.id===e.pointerId) finishGrab();};
drive.onpointercancel=e=>{if (!grab?.sideView && grab?.id===e.pointerId) finishGrab(true);};
drive.onlostpointercapture=drive.onpointerup;
new ResizeObserver(drawRide).observe(drive);
