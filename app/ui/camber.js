import {profileAt,widthAt,resizeWidths,manualAngle,movingPass,nearest,roadView,mapView} from './camber_view.js';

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
 const width=e.widths?' · variable width':e.width?' · '+e.width+' m wide':'';
 if(e.samples)return 'Pass · '+Math.round(e.at-e.length/2)+'–'+Math.round(e.at+e.length/2)+' m'+width;
 return Math.round(e.at)+' m · '+angleLabel(e.degrees)+' · '+e.length+' m'+width;
}

// The camera may stop anywhere inside a bank. Its position is independent
// of the exact (often fractional) centre saved with the turn or pass.
function bankAt(edits,at){
 let index=-1,best=Infinity;
 edits.forEach((e,i)=>{
  const distance=Math.abs(at-e.at);
  if(distance<e.length/2&&distance<best){index=i;best=distance}
 });
 return index;
}

// Spread each change over 16 m on either side, including the small
// increments of a slow drag. Integrate the kernel over the sample cells
// so spacing, speed and the number of input events don't set the taper.
const radius=16;
const ease=t=>t*t*(3-2*t);
function widthFilter(reach){
 if(!reach)return [1];
 const weights=[];
 let prior=.5;
 for(let k=0;k<reach+.5;k++){
  const next=ease(Math.min(1,.5+(k+.5)/(2*reach)));
  weights.push((next-prior)*(k===0?2:1));
  prior=next;
 }
 return weights;
}

// Sample each bank on its own grid, including every position crossed
// between frames. Never mutate the saved edit or a previous undo step.
export function widthStroke(edits,from,onChange){
 const preview=edits.slice(),changed=new Set(),grids=new Map();
 let previous;
 return {
  preview,changed,
  add(at,width){
   const lo=Math.min(from,at),hi=Math.max(from,at);
   edits.forEach((e,i)=>{
    const start=e.at-e.length/2;
    if(start+e.length<=lo||start>=hi)return;
    if(!grids.has(i)){
     const count=Math.max(2,Math.ceil(e.length/2));
     const values=e.widths?.slice()??Array(count+1).fill(e.width??0);
     const spacing=e.length/(values.length-1);
     // Limit work for externally authored, sub-25 cm sample grids.
     const reach=Math.min(64,radius/spacing);
     grids.set(i,{values,raw:[],spacing,reach,filter:widthFilter(reach),different:new Set(),first:values.length,last:-1});
    }
    const grid=grids.get(i),{values,different,spacing,reach,raw}=grid,n=values.length-1;
    const index=s=>clamp(Math.round((s-start)*n/e.length),0,n);
    const first=index(lo),last=index(hi);
    let touched=false;
    const base=j=>e.widths?.[j]??e.width??0;
    function put(j,target){
     const value=Math.round(target*1000)/1000;
     if(values[j]===value)return;
     values[j]=value;touched=true;
     if(value===base(j))different.delete(j);
     else different.add(j);
    }
    for(let j=first;j<=last;j++){
     const s=start+j*e.length/n;
     const t=from===at?1:clamp((s-from)/(at-from),0,1);
     raw[j]=previous===undefined?width:previous+(width-previous)*t;
    }
    // Always filter raw targets, never a previous preview. Mirror the
    // slope at the ends to retain the chosen entry and release widths.
    grid.first=Math.min(first,grid.first);grid.last=Math.max(last,grid.last);
    const span=grid.last-grid.first;
    const get=j=>{
     if(j<grid.first)return 2*raw[grid.first]-raw[2*grid.first-j];
     if(j>grid.last)return 2*raw[grid.last]-raw[2*grid.last-j];
     return raw[j];
    };
    // On a short flick, keep the release width and let the outer taper
    // carry more of the change. Bring in the full filter as we travel.
    const end=raw[index(at)],mix=ease(Math.min(1,span/reach));
    const weights=span>=reach?grid.filter:widthFilter(span);
    const margin=weights.length-1;
    for(let j=Math.max(grid.first,first-margin);j<=Math.min(grid.last,last+margin);j++){
     let target=raw[j]*weights[0];
     for(let k=1;k<=margin;k++)target+=weights[k]*(get(j-k)+get(j+k));
     put(j,end+mix*(target-end));
    }
    // Ease both ends into the original bank over the same distance.
    for(const [edge,step] of [[grid.first,-1],[grid.last,1]]){
     for(let k=1;k*spacing<radius;k++){
      const j=edge+k*step;
      if(j<0||j>n)break;
      const t=k*spacing/radius;
      put(j,values[edge]+(base(j)-values[edge])*ease(t));
     }
    }
    if(!touched)return;
    if(!different.size){preview[i]=e;changed.delete(i)}
    else{
     const next={...e,widths:values};
     delete next.width;
     preview[i]=next;changed.add(i);
    }
    onChange?.(i,preview[i],changed.has(i));
   });
   from=at;previous=width;
  },
  finish(){
   // A uniform stroke can still be read as a single width by older editors.
   for(const i of changed){
    const {widths,...edit}=preview[i];
    if(widths.every(w=>w===0))preview[i]=edit;
    else if(widths[0]>=6&&widths.every(w=>w===widths[0]))preview[i]={...edit,width:widths[0]};
   }
   return preview;
  }
 };
}

export function camberEditor(rpc,current){
 const $=s=>document.getElementById('cb'+s);
 const dialog=document.getElementById('camber'),scene=$('Scene'),map=$('Map'),review=$('Review');
 let road,at=100,zoom=1,selection=-1,draft=[],past=[],future=[],busy=false,drag,handles=[],path=[];
 let cruise,paintWidth=false,sliderPointer=null;
 let frame=0,clock=null,job,rideWidth=null;
 // Keep the brush setting for gaps separate from the live readouts.
 const moving=()=>rideWidth!==null;
 const length=()=>Number($('Length').value),degrees=()=>Number($('Angle').value);
 // Reserve the first slider stop for the legacy shoulder profile.
 const original=5.9;
 const width=()=>Number($('Width').value);
 const widthLabel=()=>width()===original?'Original':width()+' m';
 function withWidth(edit){
  const next={...edit};
  delete next.widths;
  if(width()===original)delete next.width;
  else next.width=width();
  return next;
 }
 let initial,defaults;
 const centre=()=>draft[selection]?.at??at;
 function proposed(){
  const edit=draft[selection];
  if(!edit)return withWidth({at,length:length(),degrees:degrees()});
  const next={...edit};
  // A slider can round a value loaded from an earlier editor. Preserve
  // everything the user hasn't changed, including recorded pass samples.
  if(!edit.samples){
   if(length()!==initial.length){
    next.length=length();
    if(edit.widths)next.widths=resizeWidths(edit,next.length);
   }
   if(degrees()!==initial.degrees)next.degrees=degrees();
  }
  if(width()===initial.width)return next;
  if(!next.widths)return withWidth(next);
  const stroke=widthStroke([next],at);
  stroke.add(at,width()===original?0:width());
  return stroke.finish()[0];
 }
 const selectedPass=()=>draft[selection]?.samples?draft[selection]:null;
 function pending(){
  if(moving()||paintWidth)return false;
  if(selection<0)return degrees()!==0;
  return width()!==initial.width||(!selectedPass()&&(length()!==initial.length||degrees()!==initial.degrees));
 }
 const dirty=()=>road&&(!!drag?.preview||!!drag?.stroke?.changed.size||pending()||!same(draft,road.edits));
 function tell(message,error=false){$('Notice').textContent=message;$('Notice').dataset.error=String(error)}
 function canClose(){
  if(!dialog.open)return true;
  finishDrag();stop();
  if(busy||review.open)return false;
  return !dirty()||confirm('Discard unsaved camber changes?');
 }
 function clear(){
  if(selection>=0){
   $('Width').value=defaults.width;$('Length').value=defaults.length;
  }
  selection=-1;$('Angle').value=0;
 }
 function select(i){
  if(i<0||paintWidth){clear();return}
  if(selection<0)defaults={width:width(),length:length()};
  const e=draft[i];selection=i;
  const local=widthAt(at,e);
  $('Width').value=local?Math.max(6,Math.round(local*10)/10):original;
  $('Angle').value=e.degrees??0;if(!e.samples)$('Length').value=e.length;
  initial={width:width(),length:length(),degrees:degrees()};
 }
 function update(next,i=-1){
  past.push(draft);future=[];draft=next;select(i);list();draw();
 }
 function cancel(){
  select(selection>=0?selection:bankAt(draft,at));list();draw();
 }
 function edits(){
  if(drag?.stroke)return drag.stroke.preview;
  if(drag?.pass)return drag.preview?[...draft,drag.preview]:draft;
  if(!pending())return draft;
  if(selection<0)return [...draft,proposed()];
  return draft.map((e,i)=>i===selection?proposed():e);
 }
 function issue(){
  if(!pending()||selectedPass()||drag?.pass)return '';
  const turn=proposed(),start=turn.at-turn.length/2,end=turn.at+turn.length/2;
  if(!turn.degrees)return 'Choose an angle or use Remove to delete this turn.';
  if(start<5||end>road.length-5)return 'Keep the section 5 m inside the start and finish.';
  const all=edits();
  for(let j=nearest(road.stations,start);j<=nearest(road.stations,end);j++){
   if(Math.abs(manualAngle(road.stations[j],all))>16.000001)return 'Overlapping changes exceed 16°. Reduce the angle or section length.';
  }
  return '';
 }
 function apply(){
  if(!pending())return true;
  const error=issue();
  if(error){tell(error,true);return false}
  const next=edits();
  if(selection>=0)update(next,selection);
  else{
   const added=next.at(-1);
   next.sort((a,b)=>a.at-b.at);
   update(next,next.indexOf(added));
  }
  return true;
 }
 function choose(i){
  stop();
  if(pending()&&!confirm('Discard the pending adjustment and select another turn?'))return;
  paintWidth=false;
  at=draft[i].at;select(i);
  list();draw();
 }
 function list(){
  const list=$('List');
  $('Count').textContent=draft.length+(draft.length===1?' edit':' edits');
  while(list.children.length>draft.length)list.lastChild.remove();
  draft.forEach((e,i)=>{
   let button=list.children[i];
   if(!button){
    button=document.createElement('button');
    button.onclick=()=>choose(i);list.append(button);
   }
   const label=describeEdit(e);
   if(button.textContent!==label)button.textContent=label;
   button.classList.toggle('selected',selection===i);
   button.classList.toggle('resizing',false);
  });
  const selected=list.children[selection];
  if(selected){
   const offset=selected.getBoundingClientRect().top-list.getBoundingClientRect().top;
   if(offset<0||offset+selected.offsetHeight>list.clientHeight)list.scrollTop+=offset;
  }
 }
 function draw(){
  if(!road||!dialog.open)return;
  const i=nearest(road.stations,at),all=edits();
  const stroke=drag?.stroke,recording=!!drag?.pass,pass=selectedPass();
  const painting=!!stroke||paintWidth&&!recording;
  const here=profileAt(at,all);
  if(moving()&&!stroke){
   const bank=bankAt(draft,at);
   const local=here.width||(bank<0?0:widthAt(at,draft[bank]));
   $('Width').value=bank<0?rideWidth:local?Math.max(6,Math.round(local*10)/10):original;
  }
  if(recording)$('Angle').value=drag.value;
  else if(moving()?sliderPointer?.control!=='Angle':pass||paintWidth){
   $('Angle').value=Math.round(here.angle*10)/10;
  }
  handles=roadView(scene,road,at,all,zoom,painting&&width()!==original?width():0);
  path=mapView(map,road,i,all,selection);
  $('Travel').value=at;
  if(document.activeElement!==$('At'))$('At').value=Math.round(at);
  $('Distance').textContent=(at/1000).toFixed(3)+' km';
  $('Slope').textContent='Added here · '+angleLabel(here.angle);
  if(here.width>=6)$('Slope').textContent+=' · '+here.width.toFixed(1)+' m';
  $('AngleOut').textContent=angleLabel(degrees());
  $('LengthOut').textContent=length()+' m';
  $('PaintWidth').setAttribute('aria-pressed',String(paintWidth));
  $('PaintWidth').disabled=!!drag;
  $('WidthOut').textContent=widthLabel();
  $('WidthMin').textContent=painting?'6 m':'Original';
  $('Width').setAttribute('aria-valuetext',widthLabel());
  $('Width').disabled=!!drag?.pass;
  $('Angle').disabled=!!stroke||!moving()&&(!!pass||paintWidth);
  $('Length').disabled=moving()||!!pass||painting;
  $('Brush').hidden=!painting;
  $('Brush').textContent=painting?'Width · '+widthLabel()+(bankAt(draft,at)<0?' · gap':''):'';
  $('Range').classList.toggle('recording',recording||!!stroke);
  $('Range').textContent=stroke?stroke.changed.size+(stroke.changed.size===1?' bank':' banks')+' changed · release to keep':
   recording?'Recording · '+angleLabel(drag.value)+' · release to keep':
   moving()?'Drag either slider to paint as you cruise. Release to follow the road.':
   paintWidth?'Hold on the road to apply this width. Drag left to narrow or right to widen.':
   pass?describeEdit(all[selection])+' · Cruise to adjust the angle.':
   Math.round(centre()-length()/2)+' – '+Math.round(centre()+length()/2)+' m from start';
  $('Mode').textContent=painting?'Paint width':recording?'Live pass':moving()?'Cruising':pass?'Pass '+(selection+1):selection<0?'New turn':'Turn '+(selection+1);
  $('MouseTip').textContent=recording||stroke?'Release to keep · Esc to cancel':paintWidth?'Hold + drag to resize banks':clock!==null?'Hold + drag to bank':
   pass?'Use Bank width to edit this pass':'Cruise to paint · drag handles here';
  $('New').hidden=paintWidth;
  $('New').disabled=selection<0&&!pending();
  $('Remove').hidden=selection<0;
  $('Apply').hidden=recording||painting;
  $('Cancel').hidden=painting;
  $('Apply').textContent=selection<0?'Add turn':pass?'Update width':'Update turn';
  const error=issue();
  $('Apply').disabled=!pending()||!!error;
  $('Cancel').disabled=!pending()&&(selection>=0||bankAt(draft,at)<0);
  $('Undo').disabled=!past.length||pending();
  $('Redo').disabled=!future.length||pending();
  const unsaved=dirty(),installed=!unsaved&&same(draft,road.installed);
  $('Save').disabled=busy||!unsaved||!!error;
  $('Build').disabled=busy||!!error||(!road.repair&&installed);
  $('State').textContent=unsaved?'Unsaved':installed?'Installed':'Saved';
  tell(error||(painting?'Drag to vary width. The ends blend into the bank over 16 m. Undo reverses the whole stroke.':
   draft[selection]?.widths?'Variable width. Adjust the width here or use Paint width while cruising.':
   recording?'Drag sideways or lift an edge. Added camber is limited to 16° in either direction.':
   road.repair?'Build & Install to fit scenery to your existing camber.':
   'Bank width includes both sides. The blend narrows where the terrain pinches. Save before leaving.'),!!error);
 }
 function travel(s){
  if(!road||busy)return;
  stop();
  if(selection>=0&&!apply()){draw();return}
  at=clamp(Math.round(s),0,Math.floor(road.length));
  if(!pending()){
   const i=bankAt(draft,at);
   if(selection!==i||draft[i]?.widths){select(i);list()}
  }
  draw();
 }
 function lock(value){
  if(value)stop();
  busy=value;$('Road').disabled=value;$('Close').disabled=value;
  dialog.querySelector('.cb-body').inert=value||!road;
  $('Save').disabled=$('Build').disabled=true;
 }
 async function load(key){
  lock(true);road=null;draft=[];paintWidth=false;clear();list();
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
   $('Width').value=10;zoom=1;select(bankAt(draft,at));list();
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
    if(road){select(bankAt(draft,at));list()}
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
 $('Length').oninput=()=>{stop();draw()};
 $('Angle').oninput=()=>{
  if(!moving()){draw();return}
  if(drag?.pass){drag.value=degrees();samplePass()}
  else if(!drag){
   beginAngle(sliderPointer?.id);
   if(!sliderPointer)finishDrag();
  }
 };
 $('PaintWidth').onclick=()=>{
  if(drag||!apply())return;
  const target=width();
  paintWidth=!paintWidth;
  if(paintWidth){
   clear();
   $('Width').value=target===original?10:target;
  }else if(!frame)select(bankAt(draft,at));
  list();draw();
 };
 function beginWidth(e,slider){
  const stroke=widthStroke(draft,at,(i,edit,changed)=>{
   const button=$('List').children[i];
   button.textContent=describeEdit(edit);
   button.classList.toggle('resizing',changed);
  });
  drag={id:e.pointerId,x:e.clientX,start:width(),previousWidth:rideWidth??width(),slider,stroke};
  if(!slider)scene.setPointerCapture(e.pointerId);
  sampleWidth();draw();
 }
 function sampleWidth(){
  if(width()===original)$('Width').value=6;
  if(moving())rideWidth=width();
  drag.stroke.add(at,width());
 }
 function beginAngle(id){
  drag={id,slider:true,value:degrees()};
  beginPass();draw();
 }
 for(const control of ['Angle','Width'])$(control).onpointerdown=e=>{
  if(drag||e.button!==0)return;
  sliderPointer={id:e.pointerId,control};
  if(moving()&&control==='Width')beginWidth(e,true);
 };
 $('Width').oninput=()=>{
  if(drag?.stroke)sampleWidth();
  else if(paintWidth&&width()===original)$('Width').value=6;
  if(!frame)draw();
 };
 // Let the browser capture the native range thumb. A release can land
 // outside the slider, including beyond the edge of the stage window.
 for(const type of ['pointerup','pointercancel'])window.addEventListener(type,e=>{
  if(e.pointerId===sliderPointer?.id)sliderPointer=null;
  if(drag?.slider&&drag.id===e.pointerId)finishDrag(type==='pointercancel');
 },true);
 $('Start').onclick=()=>travel(0);
 $('Stop').onclick=stop;
 $('At').onfocus=stop;
 dialog.addEventListener('pointerdown',e=>{
  if(e.target!==scene&&e.target!==$('Width')&&e.target!==$('Angle')&&!e.target.closest('.cb-views'))stop();
 },true);
 $('Travel').oninput=e=>travel(+e.target.value);
 $('At').onchange=e=>{travel(+e.target.value);e.target.value=at};
 $('At').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
 $('Next').onclick=e=>travel(at+(e.shiftKey?100:10));$('Back').onclick=e=>travel(at-(e.shiftKey?100:10));
 $('Low').onclick=()=>{zoom=.77;draw()};$('High').onclick=()=>{zoom=2.7;draw()};
 $('Apply').onclick=apply;$('Cancel').onclick=cancel;
 $('New').onclick=()=>{if(apply()){clear();list();draw()}};
 $('Remove').onclick=()=>{
  const next=draft.filter((_,i)=>i!==selection);
  update(next,bankAt(next,at));
 };
 function history(from,to){
  if(from.length&&!pending()){to.push(draft);draft=from.pop();select(bankAt(draft,at));list();draw()}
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
  drag.preview=drag.pass.edit();
 }
 function beginPass(){
  clear();list();
  const target=rideWidth??width();
  drag.pass=movingPass(Banking,road.length,draft,target===original?0:target);
  samplePass();
 }
 function finishDrag(cancel=false){
  if(!drag)return;
  const old=drag;drag=null;
  if(!old.slider&&scene.hasPointerCapture(old.id))scene.releasePointerCapture(old.id);
  if(old.stroke){
   if(cancel){
    $('Width').value=old.start;
    if(moving())rideWidth=old.previousWidth;
   }
   const i=moving()?-1:bankAt(draft,at);
   if(!cancel&&old.stroke.changed.size)update(old.stroke.finish(),i);
   else{select(i);list();draw()}
   return;
  }
  if(cancel&&!old.pass)$('Angle').value=old.start;
  if(!cancel&&old.preview){
   // Reversing an existing bank can require more than 16° of correction.
   // Keep each saved pass within the file limit and undo the gesture once.
   const {samples}=old.preview;
   const count=Math.ceil(samples.reduce((n,v)=>Math.max(n,Math.abs(v)),0)/16);
   if(draft.length+count>256){
    draw();tell('This pass would exceed 256 edits. Remove an edit and try again.',true);return;
   }
   const layers=Array.from({length:count},()=>({...old.preview,samples:samples.map(v=>v/count)}));
   const next=[...draft,...layers].sort((a,b)=>a.at-b.at);
   update(next);
  }else draw();
 }
 scene.onpointerdown=e=>{
  if(drag||e.button!==0||!road||busy)return;
  if(paintWidth){beginWidth(e,false);return}
  const j=handle(e);
  if(!frame&&j<0&&pending())return;
  if(selectedPass())return;
  const sign=(j<0?e.offsetX>scene.clientWidth/2:j===1)?1:-1;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,start:degrees(),value:degrees(),sign,handle:j>=0};
  scene.setPointerCapture(e.pointerId);
  if(frame)beginPass();
  draw();
 };
 scene.onpointermove=e=>{
  scene.style.cursor=paintWidth?'ew-resize':drag?'grabbing':!selectedPass()&&handle(e)>=0?'ns-resize':frame?'grab':'default';
  if(!drag||drag.slider||e.pointerId!==drag.id)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(drag.stroke){
   $('Width').value=Math.round(clamp(drag.start+dx/22,6,18)*10)/10;
   sampleWidth();if(!frame)draw();return;
  }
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
  if(moving()){
   finishDrag();
   $('Width').value=rideWidth;rideWidth=null;
   if(road){select(bankAt(draft,at));list();draw()}
  }
 }
 function tick(time){
  frame=0;
  if(!road||!dialog.open||busy||review.open||document.hidden){stop();return}
  const next=cruise.advance(at,clock===null?0:(time-clock)/1000,road.length);
  clock=time;
  at=next.s;
  if(drag?.pass)samplePass();
  if(drag?.stroke)sampleWidth();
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
  if(drag&&!drag.pass&&!drag.stroke){
   if(selection>=0&&pending())return;
   beginPass();
  }else if(!moving()&&!drag){
   const target=width(),angle=degrees();
   // A slider drag started at rest joins the same undo step as the ride.
   if(sliderPointer?.control==='Width'&&selection>=0)$('Width').value=initial.width;
   if(sliderPointer?.control==='Angle')$('Angle').value=selection<0?0:initial.degrees;
   if(!apply()){$('Width').value=target;$('Angle').value=angle;return}
   if(selection>=0){clear();list()}
   rideWidth=width();
   if(sliderPointer?.control==='Width'){
    $('Width').value=target;
    beginWidth({pointerId:sliderPointer.id},true);
   }else if(sliderPointer?.control==='Angle'){
    $('Angle').value=angle;beginAngle(sliderPointer.id);
   }
  }
  rideWidth??=width();
  if(e.shiftKey)cruise.syncShift();
  cruise.press(e.code);
  if(!frame)frame=requestAnimationFrame(tick);
 },true);
 window.addEventListener('keyup',e=>cruise?.release(e.code,e.shiftKey),true);
 function pause(){sliderPointer=null;if(dialog.open){stop();finishDrag()}}
 window.addEventListener('blur',pause);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
 new ResizeObserver(draw).observe(scene);
 return {canClose};
}
