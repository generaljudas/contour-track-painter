// Angles live in the draft in radians. Scale is uniform and stored as a factor.
// Never round an untouched field, including hand-painted and generated values.
import {clamp} from './driver_math.js';

const round=v=>Math.round(v*100)/100;
const wrap=deg=>deg>=0&&deg<360?deg:((deg%360)+360)%360;
export function readTransform(p) {
 return {angle:round(wrap(p.angle*180/Math.PI))%360,scale:round(p.scale*100)};
}

export function changeTransform(p,field,value) {
 if(!Number.isFinite(value))return p;
 if(field==='angle')return {...p,angle:wrap(value)*Math.PI/180};
 if(field==='scale')return {...p,scale:clamp(value,5,1000)/100};
 return p;
}

export function stepTransform(p,field,amount) {
 return changeTransform(p,field,round(readTransform(p)[field]+amount));
}

export function dragTransform(p,field,dx,dy) {
 // Half a degree per horizontal pixel. The exponential zoom feels the same
 // on a 10% shrub and a 300% building and is reversible across the origin.
 return field==='angle' ? stepTransform(p,field,dx*.5) :
        changeTransform(p,'scale',Math.round(p.scale*100*2**(-dy/130)));
}

export function nudge(p,yaw,key,fine) {
 const forward=Number(key==='arrowup')-Number(key==='arrowdown');
 const side=Number(key==='arrowright')-Number(key==='arrowleft');
 const step=fine ? .01 : .1, c=Math.cos(yaw), s=Math.sin(yaw);
 return {...p,x:p.x+step*(c*forward-s*side),y:p.y+step*(s*forward+c*side)};
}

export function samePoint(a,b) {
 const delta=a.angle-b.angle;
 return a.asset===b.asset && Math.round(a.x*50)===Math.round(b.x*50) &&
  Math.round(a.y*50)===Math.round(b.y*50) &&
  Math.abs(Math.atan2(Math.sin(delta),Math.cos(delta)))<.005;
}

export function selectionPose(rows) {
 if(!rows.length)return null;
 if(rows.length===1)return rows[0];
 return {x:rows.reduce((s,p)=>s+p.x,0)/rows.length,
  y:rows.reduce((s,p)=>s+p.y,0)/rows.length,angle:0,scale:1};
}

// Rotate and scale about the common ground pivot. Keep each member's
// original size, yaw, asset and identity relative to the group.
export function transformSelection(rows,base,target) {
 if(rows.length===1)return [{...rows[0],x:target.x,y:target.y,angle:target.angle,scale:target.scale}];
 const angle=target.angle-base.angle,scale=target.scale/base.scale;
 const c=Math.cos(angle),s=Math.sin(angle);
 return rows.map(p=>{
  const x=(p.x-base.x)*scale,y=(p.y-base.y)*scale;
  return {...p,x:target.x+c*x-s*y,y:target.y+s*x+c*y,
   angle:p.angle+angle,scale:p.scale*scale};
 });
}

// A pointer gesture previews the mesh independently of the immutable draft.
// Only its last value is applied, so one drag always takes a single Undo.
export class TransformBar {
 constructor({preview,commit,cancel,step}) {
  const get=id=>document.getElementById(id);
  this.root=get('objectBar');
  this.label=get('objectLabel');
  this.state=get('objectState');
  this.move=get('moveObject');
  this.actions=get('objectActions');
  this.stamp=get('repeatLabel');
  this.remove=get('deleteObject');
  this.inputs=[];
  for(const input of this.root.querySelectorAll('[data-field]')){
   this.inputs.push(input);
   const field=input.dataset.field;
   const numeric=input.type==='number';
   const value=()=>input.valueAsNumber;
   const valid=()=>Number.isFinite(value()) && (field!=='scale'||value()>=5&&value()<=1000);
   input.oninput=()=>{
    if(valid())preview(field,value(),input);
    else cancel(input);
   };
   input.onchange=()=>{
    if(valid())commit(field,value());
    else cancel();
   };
   input.onkeydown=e=>{
    if(e.key==='Escape'){
     e.preventDefault();e.stopPropagation();
     cancel();
     input.blur();
    }else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){
     // Commit a valid typed value before the document save handler runs.
     input.blur();
    }else if(e.key==='Enter'){
     e.preventDefault();
     input.blur();
    }
   };
   if(numeric){
    input.onfocus=()=>input.select();
    input.onblur=()=>{if(!valid())cancel()};
   }else{
    input.onpointercancel=()=>cancel();
    input.onpointerup=()=>{if(document.activeElement===input)input.blur()};
   }
  }
  for(const button of this.root.querySelectorAll('[data-step]')){
   button.onclick=e=>step(button.dataset.axis,Number(button.dataset.step)*(e.shiftKey?1:5));
  }
 }
 show(state,asset,p,skip,count=1) {
  this.root.hidden=!state;
  if(!state)return;
  const stamp=state==='Placing', locked=state==='Fixed', moving=state==='Moving';
  this.root.dataset.mode=state;
  this.state.textContent=state;
  this.label.textContent=count>1?count+' objects':asset.name;
  this.label.title=count>1?'Rotation and scale apply around the centre of the selection.':asset.path;
  this.actions.hidden=stamp;
  this.remove.hidden=stamp;
  this.stamp.hidden=!stamp;
  this.move.textContent=moving?'Cancel move':'Move';
  this.move.classList.toggle('on',moving);
  for(const el of this.root.querySelectorAll('button,input')){
   el.disabled=locked||(moving&&['duplicateObject','deleteObject'].includes(el.id));
  }
  const values=readTransform(p);
  for(const input of this.inputs){
   if(input===skip || (input.type==='number'&&document.activeElement===input&&skip))continue;
   input.value=values[input.dataset.field];
  }
 }
}
