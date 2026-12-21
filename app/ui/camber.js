import {angleAt,manualAngle,movingPass,nearest,roadView,mapView} from './camber_view.js';

const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const angleLabel=a=>a===0?'0°':Math.abs(a).toFixed(1)+'° '+(a>0?'right':'left');

// Share Free Draw's speed integrator and keep fractional metres between frames.
export function camberCruise(banking){
 const held=new Set();
 let speed=0;
 return {
  press(code){
   if(held.has(code))return;
   held.add(code);
   if(code==='KeyW'||code==='KeyS')speed=banking.adjust(speed,(code==='KeyW'?1:-1)*5/3.6);
  },
  syncShift(){
   if(!held.has('ShiftRight'))held.add('ShiftLeft');
  },
  release(code,shiftKey){
   held.delete(code);
   if(shiftKey===false&&code.startsWith('Shift')){
    held.delete('ShiftLeft');held.delete('ShiftRight');
   }
  },
  stop(){held.clear();speed=0},
  advance(s,dt,length){
   const next=banking.advance({s,speed},held,clamp(dt,0,.08),length);
   speed=next.speed;
   return {...next,boost:held.has('ShiftLeft')||held.has('ShiftRight')};
  }
 };
}

function describeEdit(e){
 const width=e.width?' · '+e.width+' m wide':'';
 if(e.samples)return 'Pass · '+Math.round(e.at-e.length/2)+'–'+Math.round(e.at+e.length/2)+' m'+width;
 return Math.round(e.at)+' m · '+angleLabel(e.degrees)+' · '+e.length+' m'+width;
}

export function camberEditor(rpc,current){
 const $=s=>document.getElementById('cb'+s);
 const dialog=document.getElementById('camber'),scene=$('Scene'),map=$('Map'),review=$('Review');
 let road,at=100,zoom=1,selection=-1,draft=[],past=[],future=[],busy=false,drag,handles=[],path=[];
 let cruise;
 let frame=0,clock=null,job;
 const length=()=>Number($('Length').value),degrees=()=>Number($('Angle').value);
 const width=()=>Number($('Width').value);
 function withWidth(edit){
  const next={...edit};
  if(width()===5)delete next.width;
  else next.width=width();
  return next;
 }
 const proposed=()=>withWidth({at,length:length(),degrees:degrees()});
 const selectedPass=()=>draft[selection]?.samples?draft[selection]:null;
 function pending(){
  if(selection<0)return degrees()!==0;
  const edit=draft[selection];
  if((edit.width??5)!==width())return true;
  return !edit.samples&&(edit.at!==at||edit.length!==length()||edit.degrees!==degrees());
 }
 const dirty=()=>road&&(!!drag?.preview||pending()||!same(draft,road.edits));
 function tell(message,error=false){$('Notice').textContent=message;$('Notice').dataset.error=String(error)}
 function canClose(){
  if(!dialog.open)return true;
  finishDrag();stop();
  if(busy||review.open)return false;
  return !dirty()||confirm('Discard unsaved camber changes?');
 }
 function clear(){
  selection=-1;$('Angle').value=0;
 }
 function update(next){
  past.push(draft);future=[];draft=next;clear();list();draw();
 }
 function cancel(){
  if(selection>=0)at=draft[selection].at;
  clear();list();draw();
 }
 function edits(){
  if(drag?.pass)return drag.preview?[...draft,drag.preview]:draft;
  if(selectedPass())return draft.map((e,i)=>i===selection?withWidth(e):e);
  const all=draft.slice();
  if(selection>=0)all.splice(selection,1);
  if(degrees())all.push(proposed());
  return all;
 }
 function issue(){
  if(selectedPass()||drag?.pass)return '';
  if(!degrees())return selection>=0?'Choose an angle or use Remove to delete this turn.':'';
  if(at-length()/2<5||at+length()/2>road.length-5)return 'Keep the section 5 m inside the start and finish.';
  const all=edits();
  for(let j=nearest(road.stations,at-length()/2);j<=nearest(road.stations,at+length()/2);j++){
   if(Math.abs(manualAngle(road.stations[j],all))>16.000001)return 'Overlapping changes exceed 16°. Reduce the angle or section length.';
  }
  return '';
 }
 function apply(){
  if(!pending())return true;
  const error=issue();
  if(error){tell(error,true);return false}
  const next=edits().sort((a,b)=>a.at-b.at);
  update(next);
  return true;
 }
 function choose(i){
  stop();
  if(pending()&&!confirm('Discard the pending adjustment and select another turn?'))return;
  const e=draft[i];selection=i;at=e.at;
  $('Width').value=e.width??5;
  $('Angle').value=e.degrees??0;if(!e.samples)$('Length').value=e.length;
  list();draw();
 }
 function list(){
  $('List').replaceChildren();
  $('Count').textContent=draft.length+(draft.length===1?' edit':' edits');
  draft.forEach((e,i)=>{
   const button=document.createElement('button');
   button.textContent=describeEdit(e);
   button.classList.toggle('selected',selection===i);
   button.onclick=()=>choose(i);$('List').append(button);
  });
 }
 function draw(){
  if(!road||!dialog.open)return;
  const i=nearest(road.stations,at),all=edits();
  handles=roadView(scene,road,at,all,zoom);
  path=mapView(map,road,i,all);
  $('Travel').value=at;
  if(document.activeElement!==$('At'))$('At').value=Math.round(at);
  $('Distance').textContent=(at/1000).toFixed(3)+' km';
  const a=angleAt(at,all);
  $('Slope').textContent='Added here · '+angleLabel(a);
  $('AngleOut').textContent=angleLabel(degrees());
  $('LengthOut').textContent=length()+' m';
  $('WidthOut').textContent=width()===5?'Original':width()+' m';
  $('Width').disabled=!!drag?.pass;
  const recording=!!drag?.pass,pass=selectedPass();
  $('Manual').hidden=recording||!!pass;
  $('Range').classList.toggle('recording',recording);
  $('Range').textContent=recording?'Recording · '+angleLabel(drag.value)+' · release to keep':
   pass?describeEdit(pass)+' · Remove to redraw this pass.':
   Math.round(at-length()/2)+' – '+Math.round(at+length()/2)+' m from start';
  $('Mode').textContent=recording?'Live pass':pass?'Pass '+(selection+1):selection<0?'New turn':'Turn '+(selection+1);
  $('MouseTip').textContent=recording?'Release to keep · Esc to cancel':clock!==null?'Hold + drag to bank':'Cruise to paint · drag handles here';
  $('New').disabled=selection<0&&!pending();
  $('Remove').hidden=selection<0;
  $('Apply').hidden=recording;
  $('Apply').textContent=pass?'Update width':selection<0?'Add turn':'Update turn';
  const error=issue();
  $('Apply').disabled=!pending()||!!error;
  $('Cancel').disabled=selection<0&&!pending();
  $('Undo').disabled=!past.length||pending();
  $('Redo').disabled=!future.length||pending();
  $('Save').disabled=busy||!dirty()||!!error;
  $('Build').disabled=busy||!!error||(!road.repair&&!dirty()&&same(draft,road.installed));
  $('State').textContent=dirty()?'Unsaved':same(draft,road.installed)?'Installed':'Saved';
  tell(error||(recording?'Drag sideways or lift an edge. Added camber is limited to 16° in either direction.':
   road.repair?'Build & Install to fit scenery to your existing camber.':
   'Bank width includes both sides. The blend narrows where the terrain pinches. Save before leaving.'),!!error);
 }
 function travel(s){
  if(!road||busy)return;
  stop();
  if(selection>=0&&!pending()){clear();list()}
  at=clamp(Math.round(s),0,Math.floor(road.length));
  draw();
 }
 function lock(value){
  if(value)stop();
  busy=value;$('Road').disabled=value;$('Close').disabled=value;
  dialog.querySelector('.cb-body').inert=value||!road;
  $('Save').disabled=$('Build').disabled=true;
 }
 async function load(key){
  lock(true);road=null;draft=[];clear();list();
  $('Picker').hidden=false;
  $('Choices').inert=true;
  tell('Reading the installed road and saved camber…');
  try{
   road=await rpc('camber.open',{stage:key});
   draft=road.edits;past=[];future=[];
   $('Picker').hidden=true;
   $('Travel').max=$('At').max=Math.floor(road.length);
   at=Math.min(150,Math.floor(road.length/2));
   $('Length').value=Math.min(80,Math.floor((road.length-10)/2)*2);
   $('Width').value=10;zoom=1;list();
  }catch(e){tell(e.message,true)}
  finally{$('Choices').inert=false;lock(false);draw()}
 }
 async function open(key){
  if(dialog.open)return;
  cruise??=camberCruise(Banking);
  dialog.showModal();lock(true);road=null;draft=[];clear();list();
  $('State').textContent='';$('Picker').hidden=false;$('Choices').replaceChildren();
  $('Road').replaceChildren(new Option('Choose an installed stage…',''));
  tell('Checking installed stages…');
  try{
   const roads=await rpc('camber.list',{});
   for(const r of roads){
    const distance=(r.length/1000).toFixed(2)+' km';
    $('Road').add(new Option(r.title+' · '+distance,r.stage));
    const b=document.createElement('button'),s=document.createElement('span');
    b.textContent=r.title;s.textContent=distance;b.append(s);
    b.onclick=()=>{$('Road').value=r.stage;load(r.stage)};
    $('Choices').append(b);
   }
   if(key&&roads.some(r=>r.stage===key)){
    $('Road').value=key;await load(key);
   }else{
    lock(false);
    tell(roads.length?'Choose the installed stage above. Use the route map or type a distance to find a corner.':'No supported Forward stages with continuous dirt were found in this workspace.');
    $('Road').focus();
   }
  }catch(e){lock(false);tell(e.message,true)}
 }
 async function save(){
  stop();
  finishDrag();
  if(!road||busy||!apply())return false;
  if(same(road.edits,draft))return true;
  lock(true);
  try{
   const saved=await rpc('camber.save',{stage:road.stage,parent:road.parent,revision:road.revision,edits:draft});
   road.revision=saved.revision;road.edits=draft;
   lock(false);draw();tell(road.title+' saved · '+$('Count').textContent+'. Build & Install when you’re ready to drive.');return true;
  }catch(e){lock(false);draw();tell(e.message,true);return false}
 }
 async function monitor(action){
  lock(true);$('Return').disabled=true;$('Install').hidden=true;
  $('Plan').replaceChildren();$('Progress').textContent=road.title;
  $('ReviewTitle').textContent=action==='build'?'Building camber':'Installing camber';
  if(!review.open)review.showModal();
  try{
   job=action==='build'?await rpc('camber.build',{stage:road.stage,parent:road.parent,revision:road.revision}):
    await rpc('workflow.install',{id:job.id,approval:job.plan.plan_id});
   while(['queued','building','installing'].includes(job.status)){
    $('Progress').textContent=job.message;
    await new Promise(r=>setTimeout(r,1300));
    job=await rpc('workflow.status',{id:job.id});
   }
   if(job.status==='ready'){
    $('ReviewTitle').textContent='Review · '+road.title;
    $('Progress').textContent=job.install_error||'Close ACR before installing. Only this stage’s road and painting archives will be replaced. The originals are backed up.';
    const p=job.plan,pre=document.createElement('pre');
    pre.textContent=[p.physical_destination||p.destination,'Plan '+p.plan_id,...(draft.length?draft.map(describeEdit):['Restore the original camber']),
     '', 'Remove',...Object.keys(p.actions.remove),'','Install',...Object.keys(p.actions.install)].join('\n');
    $('Plan').append(pre);$('Install').hidden=false;
   }else if(job.status==='installed'){
    $('ReviewTitle').textContent='Installed · '+road.title;
    $('Progress').textContent=job.receipt?.stage_management_error||'Ready for offline driving. The original painting drafts are unchanged.';
    const position=at;
    await load(road.stage);at=position;
   }else throw Error(job.message);
  }catch(e){$('ReviewTitle').textContent='Camber update stopped';$('Progress').textContent=e.message}
  finally{lock(false);$('Return').disabled=false;draw()}
 }
 document.getElementById('startCamber').onclick=()=>open();
 document.getElementById('openCamber').onclick=()=>open(current());
 $('Road').onchange=()=>{
  if(!$('Road').value||!canClose()){$('Road').value=road?.stage||'';return}
  load($('Road').value);
 };
 $('Close').onclick=()=>{if(canClose()){stop();dialog.close();road=null;drag=null}};
 dialog.oncancel=e=>{e.preventDefault();$('Close').click()};
 review.oncancel=e=>{e.stopPropagation();if(busy)e.preventDefault()};
 $('Return').onclick=()=>review.close();
 $('Save').onclick=save;
 $('Build').onclick=async()=>{if(await save())await monitor('build')};
 $('Install').onclick=()=>monitor('install');
 $('Width').oninput=$('Angle').oninput=$('Length').oninput=()=>{stop();draw()};
 $('Start').onclick=()=>travel(0);
 $('Stop').onclick=stop;
 $('At').onfocus=stop;
 dialog.addEventListener('pointerdown',e=>{
  if(e.target!==scene&&!e.target.closest('.cb-views'))stop();
 },true);
 $('Travel').oninput=e=>travel(+e.target.value);
 $('At').onchange=e=>{travel(+e.target.value);e.target.value=at};
 $('At').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
 $('Next').onclick=e=>travel(at+(e.shiftKey?100:10));$('Back').onclick=e=>travel(at-(e.shiftKey?100:10));
 $('Low').onclick=()=>{zoom=.77;draw()};$('High').onclick=()=>{zoom=2.7;draw()};
 $('Apply').onclick=apply;$('Cancel').onclick=cancel;
 $('New').onclick=()=>{if(apply()){clear();list();draw()}};
 $('Remove').onclick=()=>update(draft.filter((_,i)=>i!==selection));
 function history(from,to){
  if(from.length&&!pending()){to.push(draft);draft=from.pop();clear();list();draw()}
 }
 $('Undo').onclick=()=>history(past,future);$('Redo').onclick=()=>history(future,past);
 map.onpointerdown=e=>{
  let best=Infinity,index=0;
  path.forEach(([x,y],i)=>{const d=Math.hypot(x-e.offsetX,y-e.offsetY);if(d<best){best=d;index=i}});
  travel(road.stations[index]);
 };
 const handle=e=>handles.findIndex(p=>Math.hypot(e.offsetX-p[0],e.offsetY-p[1])<23);
 function samplePass(){
  drag.pass.add(at,drag.value);
  const stroke=drag.pass.edit();
  drag.preview=stroke?withWidth(stroke):null;
 }
 function beginPass(){
  if(selection>=0){
   drag.value-=drag.start;
   drag.start=0;
  }
  clear();list();
  drag.pass=movingPass(Banking,road.length);
  samplePass();
 }
 function finishDrag(cancel=false){
  if(!drag)return;
  const old=drag;drag=null;
  if(scene.hasPointerCapture(old.id))scene.releasePointerCapture(old.id);
  if(cancel&&!old.pass)$('Angle').value=old.start;
  if(!cancel&&old.preview){
   update([...draft,old.preview].sort((a,b)=>a.at-b.at));
  }else draw();
 }
 scene.onpointerdown=e=>{
  if(drag||e.button!==0||!road||busy)return;
  const j=handle(e);
  if(!frame&&j<0&&pending())return;
  if(selectedPass()){
   if(!apply())return;
   clear();list();
  }
  const sign=(j<0?e.offsetX>scene.clientWidth/2:j===1)?1:-1;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,start:degrees(),value:degrees(),sign,handle:j>=0};
  scene.setPointerCapture(e.pointerId);
  if(frame)beginPass();
  draw();
 };
 scene.onpointermove=e=>{
  scene.style.cursor=drag?'grabbing':handle(e)>=0?'ns-resize':frame?'grab':'default';
  if(!drag||e.pointerId!==drag.id)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(!drag.axis&&Math.hypot(dx,dy)>=2)drag.axis=Math.abs(dx)>Math.abs(dy)?'x':'y';
  if(!drag.axis)return;
  const delta=drag.axis==='x'?dx/14:drag.sign*dy/11;
  drag.value=Math.round(clamp(drag.start+delta,-16,16)*10)/10;
  if(drag.pass)samplePass();
  else if(drag.handle)$('Angle').value=drag.value;
  draw();
 };
 scene.onpointerup=e=>{if(e.pointerId===drag?.id)finishDrag()};
 scene.onpointercancel=e=>{if(e.pointerId===drag?.id)finishDrag(true)};
 scene.onlostpointercapture=scene.onpointerup;
 scene.onwheel=e=>{e.preventDefault();zoom=clamp(zoom*Math.exp(e.deltaY*.001),.74,3.5);draw()};
 function stop(){
  cancelAnimationFrame(frame);frame=0;clock=null;cruise?.stop();
  $('Pace').textContent='Stopped';$('Stop').disabled=true;
  if(!drag?.pass)$('MouseTip').textContent='Cruise to paint · drag handles here';
 }
 function tick(time){
  frame=0;
  if(!road||!dialog.open||busy||review.open||document.hidden){stop();return}
  const next=cruise.advance(at,clock===null?0:(time-clock)/1000,road.length);
  clock=time;
  at=next.s;
  if(drag?.pass)samplePass();
  draw();
  if(!next.speed){stop();finishDrag();return}
  $('Pace').textContent=Math.max(1,Math.round(Math.abs(next.velocity)*3.6))+' km/h · '+
   (next.velocity<0?'Reverse':'Forward')+(next.boost?' · 5×':'');
  $('Stop').disabled=false;
  frame=requestAnimationFrame(tick);
 }
 // The stage-picker button loses focus when its panel hides. Receive
 // navigation even when the browser has returned focus to the document.
 window.addEventListener('keydown',e=>{
  if(!dialog.open||!road||busy||review.open||e.isComposing)return;
  const k=e.key.toLowerCase();
  if(e.ctrlKey&&['s','z','y'].includes(k)){
   e.preventDefault();e.stopPropagation();stop();
   finishDrag();
   if(k==='s')save();else $(k==='y'||e.shiftKey?'Redo':'Undo').click();
   return;
  }
  if(e.altKey||e.metaKey||e.ctrlKey||e.target===$('At'))return;
  if(drag&&e.code==='Escape'){
   e.preventDefault();e.stopPropagation();finishDrag(true);stop();return;
  }
  if(e.code==='Space'){
   e.preventDefault();e.stopPropagation();stop();return;
  }
  if(e.code==='ShiftLeft'||e.code==='ShiftRight'){
   if(!e.repeat)cruise.press(e.code);
   return;
  }
  if(e.code!=='KeyW'&&e.code!=='KeyS')return;
  e.preventDefault();e.stopPropagation();
  if(e.repeat)return;
  // Leave pending turns at their chosen station when cruising away.
  if(drag&&!drag.pass){
   if(selection>=0&&pending())return;
   beginPass();
  }else if(!frame&&!drag){
   if(!apply())return;
   if(selection>=0){clear();list()}
  }
  if(e.shiftKey)cruise.syncShift();
  cruise.press(e.code);
  if(!frame)frame=requestAnimationFrame(tick);
 },true);
 window.addEventListener('keyup',e=>cruise?.release(e.code,e.shiftKey),true);
 function pause(){if(dialog.open){stop();finishDrag()}}
 window.addEventListener('blur',pause);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
 new ResizeObserver(draw).observe(scene);
 return {canClose};
}
