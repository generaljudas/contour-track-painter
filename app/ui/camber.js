import {profileAt,widthAt,resizeWidths,manualAngle,movingPass,nearest,roadView,mapView,sectionAt,crossSlope,tilt} from './camber_view.js';
import {replacementApproval} from './workflow_ui.js';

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

// Smooth in metres along the road. A bank boundary inside an overlap
// must not restart the filter or shorten the blend at the cursor.
const defaultSmoothing=40;
// Only the resulting widths affect installed geometry.
const roadShape=edits=>edits.map(({smoothing,source_widths,...shape})=>shape);
const radiusOf=edit=>edit?.smoothing??defaultSmoothing;
function withSmoothing(edit,radius){
 if(radiusOf(edit)===radius)return edit;
 const next={...edit,smoothing:radius};
 if(radius===defaultSmoothing)delete next.smoothing;
 return next;
}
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

function filteredWidth(get,weights,j){
 let value=get(j)*weights[0];
 for(let k=1;k<weights.length;k++)value+=weights[k]*(get(j-k)+get(j+k));
 return value;
}

// Always work from the same samples, including after save and reopen.
// A new width stroke establishes a new source. Keep the joins fixed.
export function smoothBank(edit,radius){
 const next=withSmoothing(edit,radius);
 if(!edit.widths)return next;
 const source=edit.source_widths??edit.widths;
 const n=source.length-1;
 // Extend the end values so distances longer than a short pass still
 // soften its peaks without reading from the next bank.
 const reach=Math.min(100,radius*n/edit.length);
 const weights=widthFilter(reach);
 const get=j=>source[clamp(j,0,n)];
 const taper=Math.min(n/2,reach);
 const widths=radius?source.map((w,j)=>{
  if(!j||j===n||weights.length===1)return w;
  const edge=j<n/2?source[0]:source[n];
  const mix=ease(Math.min(1,j/taper,(n-j)/taper));
  return Math.round((edge+mix*(filteredWidth(get,weights,j)-edge))*1000)/1000;
 }):source;
 const result={...next,widths};
 if(radius)result.source_widths=source;
 else delete result.source_widths;
 return result;
}

function bankRuns(edits){
 const runs=[];
 const banks=edits.map((e,i)=>({e,i,start:e.at-e.length/2,end:e.at+e.length/2,radius:radiusOf(e)}));
 // Keep the continuous blend across banks with the same setting. A
 // longer brush must not extend into a bank set to a shorter reach or Off.
 for(const bank of banks.sort((a,b)=>a.radius-b.radius||a.start-b.start)){
  let run=runs.at(-1);
  if(!run||bank.radius!==run.radius||bank.start>run.end+1e-6){
   run={start:bank.start,end:bank.end,radius:bank.radius,banks:[]};
   runs.push(run);
  }
  run.end=Math.max(run.end,bank.end);
  run.banks.push(bank);
 }
 for(const run of runs){
  const length=run.end-run.start;
  run.count=Math.max(2,Math.ceil(length/2));
  run.spacing=length/run.count;
  run.joinsStart=runs.some(other=>Math.abs(other.end-run.start)<1e-6);
  run.joinsEnd=runs.some(other=>Math.abs(other.start-run.end)<1e-6);
  run.weights=widthFilter(Math.min(run.count,run.radius/run.spacing));
  run.raw=[];run.first=run.count;run.last=0;
 }
 return runs;
}

// Keep one raw stroke across connected turns, then resample each bank on
// its own saved grid. Leave gaps, saved edits and earlier undo steps alone.
export function widthStroke(edits,from,onChange){
 const preview=edits.slice(),changed=new Set(),runs=bankRuns(edits);
 let previous;
 return {
  preview,changed,
  add(at,width){
   const lo=Math.min(from,at),hi=Math.max(from,at);
   for(const run of runs){
    if(run.end<=lo||run.start>=hi)continue;
    const {start,spacing,count,raw,weights,radius}=run;
    const index=s=>clamp(Math.round((s-start)/spacing),0,count);
    const first=index(lo),last=index(hi);
    for(let j=first;j<=last;j++){
     const s=start+j*spacing;
     const t=from===at?1:clamp((s-from)/(at-from),0,1);
     raw[j]=previous===undefined?width:previous+(width-previous)*t;
    }
    // Different filters can give two answers at a shared endpoint.
    // Pin the crossing sample on both sides, even on a skipped frame.
    if(run.joinsStart&&lo<=start)run.left=raw[0];
    if(run.joinsEnd&&hi>=run.end)run.right=raw[count];
    run.first=Math.min(first,run.first);run.last=Math.max(last,run.last);
    // Extend the target at each end, keeping the full filter active even
    // when the slider just moved. Only recompute the affected neighbourhood.
    const get=j=>raw[clamp(j,run.first,run.last)];
    const cache=new Map();
    function smooth(j){
     if(cache.has(j))return cache.get(j);
     let value=filteredWidth(get,weights,j);
     const reach=Math.min(count/2,Math.max(1,radius/spacing));
     if(run.left!==undefined&&j<reach)value=run.left+(value-run.left)*ease(j/reach);
     if(run.right!==undefined&&count-j<reach)value=run.right+(value-run.right)*ease((count-j)/reach);
     cache.set(j,value);
     return value;
    }
    for(const bank of run.banks){
     if(bank.end<lo-radius-2||bank.start>hi+radius+2)continue;
     const {e,i}=bank;
     const n=e.widths?e.widths.length-1:Math.max(2,Math.ceil(e.length/2));
     const step=e.length/n;
     const begin=Math.max(0,Math.floor((lo-radius-2-bank.start)/step));
     const end=Math.min(n,Math.ceil((hi+radius+2-bank.start)/step));
     const base=j=>e.widths?.[j]??e.width??0;
     let touched=false;
     for(let j=begin;j<=end;j++){
      const s=bank.start+j*step,x=clamp((s-start)/spacing,0,count);
      const distance=Math.max(run.first-x,x-run.last,0)*spacing;
      if(radius?distance>=radius:distance>step/2+1e-6)continue;
      const a=Math.min(count-1,Math.floor(x));
      const target=smooth(a)+(smooth(a+1)-smooth(a))*(x-a);
      const mix=radius?ease(distance/radius):0;
      const value=Math.round((target+mix*(base(j)-target))*1000)/1000;
      if(value===(bank.values?.[j]??base(j)))continue;
      if(!bank.values){
       bank.values=e.widths?.slice()??Array(n+1).fill(e.width??0);
       bank.different=new Set();
      }
      bank.values[j]=value;touched=true;
      if(value===base(j))bank.different.delete(j);
      else bank.different.add(j);
     }
     if(!touched)continue;
     if(!bank.different.size){preview[i]=e;changed.delete(i)}
     else{
      const next={...e,widths:bank.values};
      delete next.width;delete next.source_widths;
      preview[i]=next;changed.add(i);
     }
     onChange?.(i,preview[i],changed.has(i));
    }
   }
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

export function camberEditor(rpc,current,author){
 const $=s=>document.getElementById('cb'+s);
 const pickerHint=$('PickerHint').textContent;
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
 // A turn or pass owns its brush distance. Pin a slider drag to the
 // starting bank so cruising across a boundary cannot edit its neighbour.
 let newSmoothing=defaultSmoothing,smoothingDrag;
 const smoothingIndex=(bank=bankAt(draft,at))=>moving()||paintWidth?bank:selection;
 function showSmoothing(bank){
  const i=smoothingDrag?.index??smoothingIndex(bank);
  const edit=draft[i],radius=edit?radiusOf(edit):newSmoothing;
  const text=radius?radius+' m each way':'Off';
  $('Smoothing').value=radius;
  $('SmoothingOut').textContent=text;
  $('Smoothing').setAttribute('aria-valuetext',text);
  $('Smoothing').disabled=!!drag||!edit&&(moving()||paintWidth)&&!smoothingDrag;
  $('SmoothingHint').textContent=edit?(edit.samples?'Pass ':'Turn ')+(i+1)+
   (edit.widths?' · live preview · Off restores painted width':' · applies when painting width'):
   moving()||paintWidth?'Move onto a bank to set its smoothing':'For this new turn or pass';
 }
 $('Smoothing').onpointerdown=e=>{
  if(e.button===0&&!drag)smoothingDrag={id:e.pointerId,index:smoothingIndex(),before:draft,future,newSmoothing};
 };
 $('Smoothing').oninput=()=>{
  if(!road||busy||drag)return;
  const i=smoothingDrag?.index??smoothingIndex(),radius=Number($('Smoothing').value);
  if(i<0)newSmoothing=radius;
  else if(radius!==radiusOf(draft[i])){
   if(!smoothingDrag||draft===smoothingDrag.before)past.push(draft);
   future=[];
   draft=draft.with(i,smoothBank(draft[i],radius));
   syncSmoothedWidth(i);
  }
  draw();
 };
 function finishSmoothing(cancel=false){
  if(!smoothingDrag)return;
  const {before,index,future:redo,newSmoothing:prior}=smoothingDrag;
  smoothingDrag=null;
  if(cancel&&index<0)newSmoothing=prior;
  if(past.at(-1)===before&&(cancel||same(draft[index],before[index]))){
   draft=past.pop();future=redo;syncSmoothedWidth(index);
  }
  draw();
 }
 function withWidth(edit){
  const next={...edit};
  delete next.widths;delete next.source_widths;
  if(width()===original)delete next.width;
  else next.width=width();
  return next;
 }
 let initial,defaults;
 const centre=()=>draft[selection]?.at??at;
 function proposed(){
  const edit=draft[selection];
  if(!edit)return withSmoothing(withWidth({at,length:length(),degrees:degrees()}),newSmoothing);
  const next={...edit};
  // A slider can round a value loaded from an earlier editor. Preserve
  // everything the user hasn't changed, including recorded pass samples.
  if(!edit.samples){
   if(length()!==initial.length){
    next.length=length();
    if(edit.widths){
     next.widths=resizeWidths(edit,next.length);
     delete next.source_widths;
    }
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
 // Draft arrays are replaced on commit. Avoid comparing all samples on
 // every animation frame while cruising.
 let checkedDraft,matchesInstallation;
 function installedShape(){
  if(drag||pending())return false;
  if(checkedDraft!==draft){
   checkedDraft=draft;
   matchesInstallation=same(roadShape(draft),roadShape(road.installed));
  }
  return matchesInstallation;
 }
 const dirty=()=>road&&(!!drag?.preview||!!drag?.stroke?.changed.size||pending()||!same(draft,road.edits));
 function tell(message,error=false){$('Notice').textContent=message;$('Notice').dataset.error=String(error)}
 function canClose(){
  if(!dialog.open)return true;
  finishSmoothing();finishDrag();stop();
  if(busy||review.open)return false;
  return !dirty()||confirm('Discard unsaved camber changes?');
 }
 function clear(){
  if(selection>=0){
   $('Width').value=defaults.width;$('Length').value=defaults.length;
  }
  selection=-1;$('Angle').value=0;
 }
 function setLocalWidth(edit){
  const local=widthAt(at,edit);
  $('Width').value=local?Math.max(6,Math.round(local*10)/10):original;
 }
 function syncSmoothedWidth(i){
  // Keep a pending manual width adjustment intact. Updating the readout
  // must never create another dab at the camera position.
  if(i<0||i!==selection||moving()||paintWidth||width()!==initial.width)return;
  setLocalWidth(draft[i]);
  initial.width=width();
 }
 function select(i){
  if(i<0||paintWidth){clear();return}
  if(selection<0)defaults={width:width(),length:length()};
  newSmoothing=defaultSmoothing;
  const e=draft[i];selection=i;
  setLocalWidth(e);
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
  return turnIssue(proposed(),edits());
 }
 function turnIssue(turn,all){
  const start=turn.at-turn.length/2,end=turn.at+turn.length/2;
  if(!turn.degrees)return 'Choose an angle or use Remove to delete this turn.';
  if(start<5||end>Math.min(road.length,road.stations.at(-1))-5)return 'Keep the section 5 m inside the start and finish.';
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
  const bank=bankAt(draft,at);
  const local=here.width||(bank<0?0:widthAt(at,all[bank]));
  if(moving()&&!stroke){
   $('Width').value=bank<0?rideWidth:local?Math.max(6,Math.round(local*10)/10):original;
  }
  if(recording)$('Angle').value=drag.value;
  else if(moving()?sliderPointer?.control!=='Angle':pass||paintWidth){
   $('Angle').value=Math.round(here.angle*10)/10;
  }
  const guide=(stroke||smoothingDrag)&&local?local:width();
  handles=roadView(scene,road,at,all,zoom,painting&&width()!==original?guide:0);
  path=mapView(map,road,i,all,selection);
  $('Travel').value=at;
  if(document.activeElement!==$('At'))$('At').value=Math.round(at);
  $('Distance').textContent=(at/1000).toFixed(3)+' km';
  $('Slope').textContent='Added here · '+angleLabel(here.angle);
  if(here.width>=6)$('Slope').textContent+=' · '+here.width.toFixed(1)+' m';
  const section=sectionAt(road.rows,road.stations,at);
  const slope=row=>angleLabel(Math.round(crossSlope(row)*10)/10);
  $('NetSlope').textContent='Road tilt · '+slope(section)+' → '+slope(tilt(section,here.angle));
  $('AngleOut').textContent=angleLabel(degrees());
  $('LengthOut').textContent=length()+' m';
  $('PaintWidth').setAttribute('aria-pressed',String(paintWidth));
  $('PaintWidth').disabled=!!drag;
  $('WidthOut').textContent=widthLabel();
  $('WidthMin').textContent=painting?'6 m':'Original';
  $('Width').setAttribute('aria-valuetext',widthLabel());
  $('Width').disabled=!!drag?.pass;
  showSmoothing(bank);
  $('Angle').disabled=!!stroke||!moving()&&(!!pass||paintWidth);
  $('Length').disabled=moving()||!!pass||painting;
  $('Brush').hidden=!painting;
  $('Brush').textContent=painting?'Target · '+widthLabel()+(bank<0?' · gap':''):'';
  $('Range').classList.toggle('recording',recording||!!stroke);
  $('Range').textContent=stroke?stroke.changed.size+(stroke.changed.size===1?' bank':' banks')+' changed · release to keep':
   recording?'Recording · '+angleLabel(drag.value)+' · release to keep':
   moving()?'Drag angle or width to paint as you cruise. Release to follow the road.':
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
  const unsaved=dirty(),installed=!road.saveDraft&&installedShape();
  $('Save').disabled=busy||!unsaved||!!error;
  $('Build').disabled=!!road.saveDraft||busy||!!error||(!road.repair&&installed);
  $('State').textContent=unsaved?'Unsaved':road.saveDraft?'Draft':installed?'Installed':'Saved';
  $('State').title=road.stage_version?.content?'Installed build '+road.stage_version.content.slice(0,12)+' · Plan '+road.plan_id:'';
  tell(error||(painting?'The yellow line shows the blended width while painting. Undo reverses the whole stroke.':
   draft[selection]?.widths?'Drag Width smoothing to preview this segment. Undo reverses one drag. Save to keep it.':
   recording?'Drag sideways or lift an edge. Added camber is limited to 16° in either direction.':
   road.repair?'Build & Install to refresh the gravel edges and fit scenery to your camber.':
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
  busy=value;$('Name').disabled=value;$('Road').disabled=value;$('Close').disabled=value;
  dialog.querySelector('.cb-body').inert=value||!road;
  $('Save').disabled=$('Build').disabled=true;
 }
 async function load(key,verifyPlan,fromDraft=false){
  lock(true);road=null;draft=[];paintWidth=false;newSmoothing=defaultSmoothing;clear();list();
  $('Picker').hidden=false;
  $('Choices').inert=true;
  $('Build').hidden=fromDraft;
  $('Save').textContent=fromDraft?'Save draft':'Save';
  $('Name').hidden=true;
  tell(fromDraft?'Reading the draft road…':'Reading the installed road and saved camber…');
  try{
   road=fromDraft?await author.open(key):await rpc('camber.open',{stage:key,...(verifyPlan?{verify_plan:verifyPlan}:{})});
   if(fromDraft){
    $('Name').hidden=road.named;
    $('Name').value=road.title;
    $('Road').replaceChildren(new Option('Draft · '+road.title,'draft'),new Option('Installed stages…','installed'));
    $('Road').value='draft';
   }
   draft=road.edits;past=[];future=[];
   $('Picker').hidden=true;
   $('Travel').max=$('At').max=Math.floor(road.length);
   at=Math.min(150,Math.floor(road.length/2));
   if(draft.length&&bankAt(draft,at)<0)at=draft[0].at;
   $('Length').value=Math.min(80,Math.floor((road.length-10)/2)*2);
   $('Width').value=10;zoom=1;select(bankAt(draft,at));list();
  }catch(e){
   if(verifyPlan)throw e;
   if(fromDraft){
    $('PickerTitle').textContent='Cannot open draft camber';
    $('PickerHint').textContent=e.message;
    $('Road').replaceChildren(new Option('Draft','draft'),new Option('Installed stages…','installed'));
   }
   tell(e.message,true);
  }finally{
   $('Choices').inert=false;lock(false);draw();
   dialog.dispatchEvent?.(new Event('roadchange'));
  }
 }
 async function open(key){
  if(dialog.open)return;
  cruise??=camberCruise(Banking);
  dialog.showModal();lock(true);road=null;draft=[];clear();list();
  $('Build').hidden=false;$('Name').hidden=true;$('Save').textContent='Save';
  $('PickerTitle').textContent='Choose an installed stage';
  $('PickerHint').textContent=pickerHint;
  $('State').textContent='';$('Picker').hidden=false;$('Choices').replaceChildren();
  $('Road').replaceChildren(new Option('Choose an installed stage…',''));
  if(key&&author&&author.eligible(key))return load(key,null,true);
  tell('Checking installed stages…');
  try{
   const roads=await rpc('camber.list',key?{stage:key}:{});
   for(const r of roads){
    const distance=(r.length/1000).toFixed(2)+' km';
    $('Road').add(new Option(r.title+' · Forward · '+distance,r.stage));
    const b=document.createElement('button'),s=document.createElement('span');
    b.textContent=r.title;s.textContent=distance;b.append(s);
    b.onclick=()=>{$('Road').value=r.stage;load(r.stage)};
    $('Choices').append(b);
   }
   const match=key&&(roads.find(r=>r.stage===key)||roads.find(r=>r.matches_draft));
   if(match){
    $('Road').value=match.stage;await load(match.stage);
   }else{
    lock(false);
    tell(roads.length?'Choose a stage to edit its installed road.':'No installed roads are available to edit here.');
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
   if(road.saveDraft){
    road.title=await road.saveDraft(draft,$('Name').value);
    road.named=true;road.edits=draft;$('Name').hidden=true;
    $('Road').replaceChildren(new Option('Draft · '+road.title,'draft'),new Option('Installed stages…','installed'));
    lock(false);draw();tell('Saved camber and painting to '+road.title+'.');return true;
   }
   const saved=await rpc('camber.save',{stage:road.stage,parent:road.parent,revision:road.revision,edits:draft});
   road.revision=saved.revision;road.edits=draft;
   lock(false);draw();
   const next=installedShape()&&!road.repair?'No rebuild needed.':'Build & Install when you’re ready to drive.';
   tell(road.title+' saved · '+$('Count').textContent+'. '+next);return true;
  }catch(e){lock(false);draw();tell(e.message,true);return false}
 }
 async function monitor(action){
  const approval=action==='install'?replacementApproval(job.plan):{};
  if(!approval)return;
  lock(true);$('Return').disabled=true;$('Install').hidden=true;
  $('Plan').replaceChildren();$('Progress').textContent=road.title;
  $('ReviewTitle').textContent=action==='build'?'Building camber':'Installing camber';
  if(!review.open)review.showModal();
  try{
   job=action==='build'?await rpc('camber.build',{stage:road.stage,parent:road.parent,revision:road.revision}):
    await rpc('workflow.install',{id:job.id,approval:job.plan.plan_id,...approval});
   while(['queued','building','installing'].includes(job.status)){
    $('Progress').textContent=job.message;
    await new Promise(r=>setTimeout(r,1300));
    job=await rpc('workflow.status',{id:job.id});
   }
   if(job.status==='ready'){
    $('ReviewTitle').textContent='Review · '+road.title+' · Forward';
    $('Progress').textContent=job.install_error||'Close ACR before installing. This changes the installed road and adjusts the scenery to fit it. Your painting draft stays separate.';
    const p=job.plan,pre=document.createElement('pre');
    pre.textContent=[p.physical_destination||p.destination,'Plan '+p.plan_id,...(draft.length?draft.map(describeEdit):['Restore the original camber']),
     ...(p.protected_parent?['Protected drive · Current '+p.protected_parent.content.slice(0,12)]:[]),
     ...(p.stage_version?['Build '+p.stage_version.content.slice(0,12)+' · Camber '+p.stage_version.camber.slice(0,12)]:[]),
     '', 'Remove',...Object.keys(p.actions.remove),'','Install',...Object.keys(p.actions.install)].join('\n');
    $('Plan').append(pre);$('Install').hidden=false;
   }else if(job.status==='installed'){
    const {stage,title}=road,position=at,expected=draft;
    $('ReviewTitle').textContent='Checking installed camber · '+title;
    $('Progress').textContent='Reading the road and tyre surface from the game folder…';
    try{
     if(job.receipt?.stage_management_error)throw Error(job.receipt.stage_management_error);
     if(!job.receipt?.plan_id||job.receipt.plan_id!==job.plan?.plan_id)throw Error('The installation receipt does not match the reviewed build.');
     await load(stage,job.receipt.plan_id);
     if(!same(road.installed,expected))throw Error('The installed edits differ from the reviewed camber.');
     at=position;select(bankAt(draft,at));list();
     $('ReviewTitle').textContent='Installed · '+title+' · Forward';
     $('Progress').textContent='Verified the road and tyre surface. In Free Practice, choose '+title+' → Forward. '+
      (expected.length?expected.length+(expected.length===1?' edit':' edits')+' installed. First change near '+Math.round(Math.min(...expected.map(e=>e.at)))+' m from the start.':'Original camber restored.');
    }catch(e){
     $('ReviewTitle').textContent='Could not confirm the installed camber';
     $('Progress').textContent=e.message;
    }
   }else throw Error(job.message);
  }catch(e){$('ReviewTitle').textContent='Camber update stopped';$('Progress').textContent=e.message}
  finally{lock(false);$('Return').disabled=false;draw()}
 }
 document.getElementById('openCamber').onclick=()=>open(current());
 $('Road').onchange=()=>{
  if(!$('Road').value||!canClose()){$('Road').value=road?.saveDraft?'draft':road?.stage||'';return}
  if($('Road').value==='installed'){
   closeEditor();return open();
  }
  load($('Road').value);
 };
 function closeEditor(){
  stop();dialog.close();
  if(road?.saveDraft)author.close();
  road=null;drag=null;
 }
 $('Close').onclick=()=>{if(canClose())closeEditor()};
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
  if(smoothingDrag&&e.pointerId===smoothingDrag.id)finishSmoothing(type==='pointercancel');
  if(e.pointerId===sliderPointer?.id)sliderPointer=null;
  if(drag?.slider&&drag.id===e.pointerId)finishDrag(type==='pointercancel');
 },true);
 $('Start').onclick=()=>travel(0);
 $('Stop').onclick=stop;
 $('At').onfocus=stop;
 dialog.addEventListener('pointerdown',e=>{
  if(e.target!==scene&&e.target!==$('Width')&&e.target!==$('Angle')&&e.target!==$('Smoothing')&&!e.target.closest('.cb-views'))stop();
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
  const edit=drag.pass.edit();
  drag.preview=edit&&withSmoothing(edit,drag.smoothing);
 }
 function beginPass(){
  const bank=draft[bankAt(draft,at)];
  drag.smoothing=bank?radiusOf(bank):newSmoothing;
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
   newSmoothing=defaultSmoothing;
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
  if(!dialog.open||!road||busy||review.open||e.isComposing||e.target?.closest?.('.road-wizard'))return;
  const k=e.key.toLowerCase();
  if(e.ctrlKey&&['s','z','y'].includes(k)){
   e.preventDefault();e.stopPropagation();finishSmoothing();stop();
   finishDrag();
   if(k==='s')save();else $(k==='y'||e.shiftKey?'Redo':'Undo').click();
   return;
  }
  if(e.altKey||e.metaKey||e.ctrlKey||e.target===$('At')||e.target===$('Name'))return;
  if(smoothingDrag&&e.code==='Escape'){
   e.preventDefault();e.stopPropagation();finishSmoothing(true);return;
  }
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
 function pause(){finishSmoothing();sliderPointer=null;if(dialog.open){stop();finishDrag()}}
 window.addEventListener('blur',pause);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
 new ResizeObserver(draw).observe(scene);
 function wizard(){
  if(!road)throw Error('Open a Forward gravel road first.');
  const ready=()=>dialog.open&&!busy&&!review.open&&!drag&&!smoothingDrag&&!moving()&&!paintWidth&&!pending();
  if(!ready())throw Error('Stop cruising, turn off Paint width and finish or cancel the current adjustment first.');
  const before=road,edits=draft,index=selection,station=at,selected=draft[index];
  const settings=()=>[width(),length(),newSmoothing].join(',');
  const initialSettings=settings();
  const current=()=>settings()===initialSettings&&road===before&&draft===edits&&index===selection&&at===station&&ready();
  const state={mode:'installed',draft:!!road.saveDraft,station:Math.round(at),length:Math.round(road.length),
   selection:selected?.samples?'pass':selected?'turn':'new',centre:selected?.at,
   angle:selected?.degrees,span:selected?.length??length(),width:selected?.width,variableWidth:!!selected?.widths};
  function propose(kind,value,span){
   let next,summary;
   if(kind==='bank'){
    if(selectedPass())throw Error('This is a recorded pass. Select a fixed turn or choose + New turn to layer an angle.');
    if(!value)throw Error('Use Remove on the selected turn to clear its added angle.');
    if(!selected&&draft.length>=256)throw Error('This draft already has 256 edits.');
    const size=span??selected?.length??length();
    if(size<40||size>500)throw Error('Use a section of 40 to 500 m.');
    if(selected?.widths&&size!==selected.length)throw Error('Resize the variable-width turn with Section length first.');
    next=selected?{...selected,length:size,degrees:value}:withSmoothing(withWidth({at,length:size,degrees:value}),newSmoothing);
    const error=turnIssue(next,[...draft.filter((_,i)=>i!==index),next]);
    if(error)throw Error(error);
    summary=(selected?'Change the selected turn':'Add a turn')+' at '+Math.round(next.at)+' m to '+
     angleLabel(value)+' added camber over '+size+' m.'+
     (!selected?' Bank width '+widthLabel()+'.':'')+' Other edits still contribute.';
   }else{
    if(!selected)throw Error('Select the bank or pass to adjust first.');
    if(kind==='bankWidth'){
     next={...selected,width:value};delete next.widths;delete next.source_widths;
     summary='Set the entire selected '+(selected.samples?'pass':'turn')+' to '+value+' m bank width.'+
      (selected.widths?' This replaces painted width samples.':'');
    }else if(kind==='smoothing'){
     if(!selected.widths)throw Error('Select a bank with painted width samples to smooth it.');
     next=smoothBank(selected,value);
     summary='Smooth the selected width profile over '+value+' m each way.';
    }else throw Error('Choose a camber edit.');
   }
   if(same(next,selected))throw Error('This bank already has that setting.');
   return {summary,apply(){
    if(!current())throw Error('The road changed. Ask again at the current position.');
    const result=selected?draft.with(index,next):[...draft,next].sort((a,b)=>a.at-b.at);
    update(result,result.indexOf(next));
   }};
  }
  return {state,current,propose};
 }
 let refreshFrame;
 return {open,canClose,wizard,pause:stop,redraw(){
  if(!refreshFrame&&road?.saveDraft&&dialog.open)refreshFrame=requestAnimationFrame(()=>{refreshFrame=null;if(road?.saveDraft)draw()});
 }};
}
