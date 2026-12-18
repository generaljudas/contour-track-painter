'use strict';

// Live side profile for the forward view. Keep the axes steady during
// a drag, even when the new crest becomes the highest point in view.
const relief=$('relief');
const profileHint=$('profileHint').textContent;
let chart, hover, drawing=true;
function selectProfileTool(draw) {
  if (grab) return;
  drawing=draw;
  hover=null;
  $('drawLine').setAttribute('aria-pressed',String(draw));
  $('sculpt').setAttribute('aria-pressed',String(!draw));
  $('brushTools').hidden=draw;
  relief.style.cursor=draw?'crosshair':'ew-resize';
  drawRide();
}
$('drawLine').onclick=()=>selectProfileTool(true);
$('sculpt').onclick=()=>selectProfileTool(false);
function profileAxes(scene,p,w,h) {
  const span=Math.min(Number($('profileSpan').value)||scene.length,scene.length);
  const start=clamp(p.s-span*.4,0,scene.length-span);
  const base=s=>scene.curves.elevation(s/scene.length)*scene.length/1000;
  const samples=Array.from({length:301},(_,i)=>base(start+span*i/300));
  const min=Math.min(...samples),max=Math.max(...samples);
  const range=Math.max(10,span*.085,(max-min)*1.45);
  const top=(max+min+range)/2;
  const x=s=>65+(w-100)*(s-start)/span;
  const y=z=>14+(h-42)*(top-z)/range;
  const station=px=>clamp(start+(px-65)*span/(w-100),start,start+span);
  const z=py=>top-(py-14)*range/(h-42);
  return {x,y,station,z,start,span,top,range,w,h};
}
function brushRadius() {
  return Number($('brushWidth').value)/2;
}
function drawRelief(scene,p) {
  const {ctx,w,h}=surface('relief');
  if (w<110 || h<50) return;
  const drag=grab?.sideView?grab:null;
  // A click or drag sets the camera position without scrolling the chart
  // out from under the pointer. Resume tracking when travel restarts.
  if (!chart || chart.w!==w || chart.h!==h || travel.velocity ||
      p.s<chart.start-1e-6 || p.s>chart.start+chart.span+1e-6 || (grab && !drag))
    chart=profileAxes(scene,p,w,h);
  const {x,y,top,range,start,span}=chart;
  const end=start+span, floor=h-28;
  const z=s=>scene.curves.elevation(s/scene.length)*scene.length/1000;
  const brush=drag?.lifting?drag.s:hover;
  const hint=$('profileHint');
  hint.textContent=message||(drawing?profileHint:'Drag the green line up or down. Click to move the camera.');
  if (drag?.pen && drag.axis)
    hint.textContent=Math.round(p.s)+' m along  ·  '+p.z.toFixed(1)+' m elevation  ·  Esc to cancel';
  if (drag?.lifting) hint.textContent='Release to keep this change. Esc cancels it.';
  else if (grab && !drag) hint.textContent='Drawing the grade in 3D. Release to finish or press Esc to cancel.';
  ctx.fillStyle='#526c5e';
  ctx.textAlign='right';
  const rows=h<140?3:4;
  for (let i=0;i<=rows;i++) {
    const v=top-i*range/rows;
    stroke(ctx,[[x(start),y(v)],[x(end),y(v)]],'#d8ded3');
    ctx.fillText(v.toFixed(range<30?1:0)+' m',55,y(v)+4);
  }
  const cols=clamp(Math.floor((w-100)/100),2,10);
  ctx.textAlign='center';
  for (let i=0;i<=cols;i++) {
    const s=start+i*span/cols;
    stroke(ctx,[[x(s),14],[x(s),floor]],'#d8ded3');
    ctx.fillText(Math.round(s)+' m',x(s),h-8);
  }
  ctx.save();
  ctx.beginPath();ctx.rect(x(start)-1,4,w-98,floor-3);ctx.clip();
  if (brush!=null) {
    const r=brushRadius();
    ctx.fillStyle='#ffc34033';
    ctx.fillRect(x(brush-r),4,x(brush+r)-x(brush-r),floor-4);
  }
  function curve(elevation) {
    const n=Math.min(1800,Math.ceil(w));
    const points=[];
    for (let i=0;i<=n;i++) {
      const s=start+i*span/n;
      points.push([x(s),y(elevation(s/scene.length)*scene.length/1000)]);
    }
    return points;
  }
  const line=curve(scene.curves.elevation);
  stroke(ctx,[[x(start),floor],...line,[x(end),floor]],'#50957430',1,true);
  if (drag?.lifting || drag?.pen && drag.axis) {
    ctx.setLineDash([6,5]);
    stroke(ctx,curve(route.curves.elevation),'#77644f',1.8);
    ctx.setLineDash([]);
  }
  stroke(ctx,line,'#155e45',3.5);
  stroke(ctx,[[x(p.s),4],[x(p.s),floor]],'#af6619',1.8);
  ctx.restore();
  dot(ctx,x(p.s),clamp(y(p.z),9,floor),7,'#ffc340');
  ctx.fillStyle='#874c0a';
  const camX=x(p.s);
  if (!drag?.pen) ctx.fillText('Camera',camX>w-100?camX-29:camX+29,y(p.z)<38?floor-7:16);
  if (brush==null) return;
  const pointY=clamp(y(z(brush)),9,floor);
  dot(ctx,x(brush),pointY,7,'#fff8d5');
  const label=Math.round(brush)+' m along  ·  '+z(brush).toFixed(1)+' m elevation'+
    (drag?.lifting?'  ('+signed(drag.delta)+' m)':'');
  const width=ctx.measureText(label).width+18;
  const lx=clamp(x(brush)-width/2,64,w-width-5), ly=pointY<45?pointY+14:pointY-38;
  ctx.fillStyle='#123c31';
  ctx.beginPath();ctx.roundRect(lx,ly,width,23,5);ctx.fill();
  ctx.fillStyle='#fffef5';ctx.fillText(label,lx+width/2,ly+16);
}
function pickProfile(e) {
  const s=chart.station(e.offsetX);
  const z=route.curves.elevation(s/route.length)*route.length/1000;
  return {s,z,near:Math.abs(e.offsetY-chart.y(z))<16};
}
relief.onpointerdown=e=>{
  if (!chart || grab || action || e.button!==0 || !route.length) return;
  if (pendingHeights()) {
    heights.requestSubmit();
    return;
  }
  const {s,z,near}=pickProfile(e);
  stopRide();
  message='';hover=null;
  grab={sideView:true,lifting:!drawing && near,axis:false,id:e.pointerId,s,z,delta:0,
    x:e.offsetX,y:e.offsetY,keys:doc.elevation,axes:chart,radius:brushRadius(),camera:travel.s};
  if (!grab.lifting) travel.s=s;
  if (drawing) {
    grab.pen=FreeDraw.drawElevation(route,chart.span);
    grab.pen.add(s,penHeight(chart,e.offsetY));
  }
  action={type:'ride'};
  relief.setPointerCapture(e.pointerId);
  drawRide();
};
function penHeight(axes,y) {
  const limit=doc.heightLength?10000:5*route.length;
  return clamp(axes.z(clamp(y,14,axes.h-28)),-limit,limit);
}
function traceProfile(e) {
  const {axes,pen}=grab;
  travel.s=axes.station(e.offsetX);
  // A click places the camera. Start painting only on a deliberate stroke.
  if (!grab.axis && Math.hypot(e.offsetX-grab.x,e.offsetY-grab.y)<3) return;
  grab.axis=true;
  pen.add(travel.s,penHeight(axes,e.offsetY));
  grab.keys=pen.finish();
}
relief.onpointermove=e=>{
  if (!chart || !route.length || $('sideEditor').hidden) return;
  if (!grab) {
    if (drawing) return;
    const {s,near}=pickProfile(e);
    hover=near?s:null;
    relief.style.cursor=near?'ns-resize':'ew-resize';
    drawRelief(route,Banking.sample(route,travel.s));
    return;
  }
  if (!grab.sideView || e.pointerId!==grab.id) return;
  const {axes,s,z,radius}=grab;
  if (grab.pen) traceProfile(e);
  else if (grab.lifting) {
    const dy=e.offsetY-grab.y;
    if (Math.abs(dy)>=2) grab.axis=true;
    const position=clamp(axes.y(z)+dy,9,axes.h-28);
    grab.delta=grab.axis && dy?axes.z(position)-z:0;
    grab.keys=FreeDraw.lift(doc.elevation,route,s,radius,grab.delta);
  } else travel.s=axes.station(e.offsetX);
  drawRide();
};
relief.onpointerleave=()=>{
  hover=null;
  if (!grab && route.length && !$('sideEditor').hidden) drawRelief(route,Banking.sample(route,travel.s));
};
relief.onpointerup=e=>{
  if (!grab?.sideView || grab.id!==e.pointerId) return;
  if (grab.pen) traceProfile(e);
  finishGrab();
};
relief.onpointercancel=e=>{if (grab?.sideView && grab.id===e.pointerId) finishGrab(true);};
relief.onlostpointercapture=relief.onpointercancel;
$('profileSpan').onchange=()=>{chart=null;hover=null;drawRide();};
$('brushWidth').onchange=()=>{hover=null;drawRide();};
