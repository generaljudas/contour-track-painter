// Shared by the planner and the desktop. A response describes a reversible
// preview. It cannot invoke a selector, run code, persist or approve anything.
import {choices} from './helper_model.js';

export const corners=['top-left','top-right','bottom-left','bottom-right','original'];
export const toolIds=['paint','dropper','erase','pan','stamp','select'];
export const shortcuts=['newTrack','paint','saveDraft','build','driverMode','drafts','collaborate'];
export const examples=['Roadside Rows','Nearby Cleanup','Hillside Groves','Corner Scout','Slope Changes'];
const navigation=['editRoad','roadBack',...shortcuts];
export const roadOperations={
 plan:['design','repairEdges','openBends','openRemaining','stage','straight','leftHairpin','rightHairpin','roadWidth','grade','bank','lift','bankTurns'],
 installed:['bank','bankWidth','smoothing'],survey:['section']
};
export const vocabulary={
 roadEdit:[...new Set(Object.values(roadOperations).flat())],
 roadSwitch:corners,
 toolbar:['top-left','top-right','bottom-left','bottom-right','original'],
 before:toolIds,after:toolIds,
 halfway:['show','hide'],profile:['show','hide'],
 ...choices,
 step:'whole metres 1 to 1000 or 0 to remove',
 startLabel:'short plain label',finishLabel:'short plain label',
 workflow:['top','bottom','remove'],locate:navigation,
 autofill:['scatter','thin'],gravelWidth:'off or 0 to 12 metres per side in steps of 0.5',example:examples,adjust:'exact ID of one numeric control of the open tool',editRoute:['open','verges']
};
const single=['roadEdit','autofill','gravelWidth','workflow','locate','example','adjust','editRoute'];
export function checkActions(actions){
 if(!Array.isArray(actions)||actions.length>12)throw Error('Invalid workspace actions.');
 const keys=new Set();
 return actions.map(item=>{
  const {op,value,detail}=item||{};
  const bad=()=>{throw Error('Unsupported workspace operation.')};
  if(!Object.hasOwn(vocabulary,op)||typeof value!=='string'||typeof detail!=='string'||
     value.length>40||detail.length>(op==='roadEdit'&&value==='design'?2400:120)||single.includes(op)&&actions.length!==1)bad();
  const key=op==='before'||op==='after'?'move:'+value:op;
  if(keys.has(key))bad();
  keys.add(key);
  if(Array.isArray(vocabulary[op])&&!vocabulary[op].includes(value))bad();
  if(op==='roadEdit'){
   const parts=detail.split(',');
   if(value==='design'){
    const spec=JSON.parse(detail);
    const fields=['right','forward','rise','width','camber'];
    if(!spec||typeof spec!=='object'||!fields.some(k=>Object.hasOwn(spec,k))||
       Object.keys(spec).some(k=>![...fields,'from','to','trials','score'].includes(k))||
       !(spec.from==='here'||Number.isFinite(spec.from))||!(spec.to==='finish'||Number.isFinite(spec.to)))bad();
    for(const k of [...fields,'score'])if(Object.hasOwn(spec,k)&&
      (typeof spec[k]!=='string'||!spec[k].trim()||spec[k].length>400))bad();
    if('trials' in spec&&(!Array.isArray(spec.trials)||!spec.trials.length||spec.trials.length>6||
       spec.trials.some(n=>!Number.isFinite(n)||Math.abs(n)>1000)))bad();
    return {op,value,detail};
   }
   if(value==='repairEdges'){
    if(detail!=='')bad();
    return {op,value,detail};
   }
   if(value==='openRemaining'){
    if(!numeric(detail)||Number(detail)<=1||Number(detail)>2)bad();
    return {op,value,detail};
   }
   if(value==='openBends'){
    const [factor,count]=parts.map(Number);
    if(parts.length!==2||!parts.every(numeric)||factor<=1||factor>2||
       !Number.isInteger(count)||count<1||count>12)bad();
    return {op,value,detail};
   }
   if(value==='stage'){
    const [length,style,terrain,width]=parts;
    if(parts.length!==4||!numeric(length)||Number(length)<500||Number(length)>10000||
       !['wild','flowing','fast'].includes(style)||!['flat','rolling','climb','descent'].includes(terrain)||
       !numeric(width)||Number(width)<3||Number(width)>12)bad();
    return {op,value,detail};
   }
   if(parts.length>(['bank','lift'].includes(value)?2:1)||!parts.every(numeric))bad();
   const [n,span]=parts.map(Number);
   const [lo,hi]={straight:[1,29000],leftHairpin:[8,100],rightHairpin:[8,100],
    lift:[-20,20],bankTurns:[1,12],roadWidth:[3,12],grade:[-50,50],bank:[-16,16],bankWidth:[6,18],smoothing:[0,100],section:[1,20]}[value];
   if(n<lo||n>hi||value==='lift'&&(!n||!(span>=20))||(['section','smoothing'].includes(value)&&!Number.isInteger(n))||
      (span!==undefined&&(span<1||span>500)))bad();
  }else if(op==='before'||op==='after'){
   if(!toolIds.includes(detail)||detail===value)bad();
  }else if(op==='workflow'&&value!=='remove'){
   const list=detail.split(',');
   if(list.some(id=>!shortcuts.includes(id))||new Set(list).size!==list.length)bad();
  }else if(op==='autofill'&&detail){
   const n=Number(detail);
   if(!/^\d{1,2}$/.test(detail)||(value==='scatter'?n<1||n>8:n<5||n>75||n%5))bad();
  }else if(op==='adjust'){
   if(!/^[\w-]{1,30}$/.test(value)||!numeric(detail))bad();
  }else if(op==='example'&&value==='Roadside Rows'&&detail){
   if(!/^\d+$/.test(detail)||Number(detail)<1||Number(detail)>80)bad();
  }else if(detail)bad();
  if(op==='gravelWidth'&&value!=='off'&&(!numeric(value)||Number(value)<0||Number(value)>12||!Number.isInteger(Number(value)*2)))bad();
  if(op==='step'&&(!/^\d+$/.test(value)||Number(value)>1000))bad();
  if(op.endsWith('Label')&&(!value.trim()||value.length>26||/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/.test(value)))bad();
  return {op,value,detail};
 });
}
function numeric(text){return /^-?\d+(?:\.\d+)?$/.test(text)&&Number.isFinite(Number(text))}

// Only a capable sketch editor can prepare a sequence. Keep checkActions
// strict for painting, installed camber, surveys and legacy clients.
export function checkRoadPlan(state,actions){
 if(!Array.isArray(actions)||!actions.length||actions.length>6)throw Error('Choose up to six sketch edits.');
 const steps=actions.map(action=>checkRoadAction(state.mode,action));
 if(steps.some(([op])=>op==='repairEdges')&&(state.edgeRepair!==1||steps.length!==1))
  throw Error('Preview tight edge repairs separately in Free Draw.');
 if(steps.some(([op])=>op==='design')&&(state.roadMath!==1||steps.length!==1))
  throw Error('Preview the road design separately in Free Draw.');
 if(steps.some(([op])=>op==='openBends'||op==='openRemaining')&&(state.bendRefit!==1||steps.length!==1))
  throw Error('Preview bend changes separately in Free Draw.');
 if(steps.some(([op])=>op==='stage')&&(state.stageGenerator!==1||steps.length!==1))
  throw Error('Generate a new stage separately.');
 if(steps.length>1||steps.some(([op])=>['lift','bankTurns'].includes(op))){
  if(state.sketchEdits!==1||!['plan','camber','elevation'].includes(state.mode))
   throw Error('Open Free Draw to combine sketch edits.');
  const profiles=steps.map(([op])=>op).filter(op=>!['straight','leftHairpin','rightHairpin'].includes(op));
  if(new Set(profiles).size!==profiles.length||profiles.includes('bank')&&profiles.includes('bankTurns'))
   throw Error('Choose a single setting for each profile.');
  if(profiles.includes('lift')&&profiles.indexOf('grade')>profiles.indexOf('lift'))
   throw Error('Set the full grade before adding a local rise or dip.');
 }
 return steps;
}

// Project a whole batch before touching the DOM so undo is one step.
export function projectLayout(current,operations){
 const layout={...current.layout},buttons={...current.buttons,order:[...current.buttons.order]};
 for(const {op,value,detail} of checkActions(operations)){
  if(single.includes(op))throw Error('Choose a single workflow or tool action.');
  if(op==='before'||op==='after'){
   const order=buttons.order.filter(id=>id!==value);
   order.splice(order.indexOf(detail)+Number(op==='after'),0,value);
   buttons.order=order;
  }else if(op==='halfway')buttons.halfway=value==='show';
  else if(op==='profile')layout.profile=value==='show';
  else if(op==='step')layout.step=Number(value);
  else if(op==='startLabel'||op==='finishLabel')buttons[op.slice(0,-5)]=value;
  else if(op==='roadSwitch'||op==='toolbar')buttons[op]=value;
  else layout[op]=value;
 }
 return {layout,buttons};
}

export function checkRoadAction(mode,action){
 const [checked]=checkActions([action]);
 const group=['plan','camber','elevation'].includes(mode)?'plan':mode;
 if(checked.op!=='roadEdit'||!Object.hasOwn(roadOperations,group)||!roadOperations[group].includes(checked.value))
  throw Error('That action is unavailable in this editor.');
 if(checked.value==='repairEdges')return ['repairEdges'];
 if(checked.value==='design')return ['design',JSON.parse(checked.detail)];
 if(checked.value==='stage'){
  const [length,style,terrain,width]=checked.detail.split(',');
  return ['stage',Number(length),style,terrain,Number(width)];
 }
 return [checked.value,...checked.detail.split(',').map(Number)];
}
