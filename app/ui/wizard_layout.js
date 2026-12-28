import {defaults,describe,localChange,shareLayout,validate,zoomFactor} from './helper_model.js';
import {corners,projectLayout,toolIds as tools} from './workspace_actions.js';
import {routeStrip} from './helper_strip.js';

const key='contour.helper.v1',controlsKey='contour.controls.v1';

const clean={order:tools,roadSwitch:'original',toolbar:'original',halfway:false,start:'Start side',finish:'Finish side'};
function validLabel(s){return typeof s==='string'&&s.trim()&&s.length<=26&&!/[\u0000-\u001f]/.test(s)}
function controls(value){
 const {order,halfway,start,finish}=value;
 if(!Array.isArray(order)||order.length!==tools.length||!tools.every(t=>order.includes(t))||
    typeof halfway!=='boolean'||!validLabel(start)||!validLabel(finish))return clean;
 const corner=k=>corners.includes(value[k])?value[k]:'original';
 return {order,halfway,start,finish,roadSwitch:corner('roadSwitch'),toolbar:corner('toolbar')};
}

// Only move existing buttons. Keep their click handlers, visibility and shortcuts.
export function nativeChange(text,current){
 const halfway=text.match(/^(?:please |can you |could you )?(add|make|give me|show|hide|remove|create|put) (?:a |me a |the )?(?:jump to )?(?:half[ -]?way|midpoint|middle)(?: (?:button|shortcut))?(?: (?:next to|by|beside|near|on|at) (?:the )?(?:route slider|finish(?: side)?|start(?: side)?|slider))?$/i);
 if(halfway)return {...current,halfway:!/^hide|remove$/i.test(halfway[1])};
 const rename=text.match(/(?:rename|change|call|make|label) (?:the )?["“]?(start|finish)(?: side)?["”]?(?: button)? (?:(?:to|say|read|as) )?["“]?([^"”]+)["”]?$/i);
 if(rename&&/^(?:please |can you |could you )?(?:rename|change|call|make|label)/i.test(text)&&validLabel(rename[2])&&
   (/\b(?:rename|label|call|say|read|to)\b/i.test(text)))return {...current,[rename[1].toLowerCase()]:rename[2].trim()};
 const move=text.toLowerCase().replaceAll('eraser','erase').match(/^(?:please |can you |could you )?(?:move|place|put) (?:the )?(\w+)(?: tool| button)? (before|after) (?:the )?(\w+)(?: tool| button)?$/);
 if(move&&move[1]!==move[3]&&tools.includes(move[1])&&tools.includes(move[3])){
  const order=current.order.filter(t=>t!==move[1]);
  order.splice(order.indexOf(move[3])+Number(move[2]==='after'),0,move[1]);
  return {...current,order};
 }
}

export function editorLayout(editor,workflow){
 const strip=routeStrip(editor);
 const toolbar=document.querySelector('.viewport .tools');
 const halfway=document.createElement('button');
 halfway.id='routeHalfway';halfway.textContent='Halfway';
 halfway.onclick=()=>{const {survey}=editor.read();if(survey)editor.jump(survey.stage.length/2)};
 const finish=document.getElementById('routeFinish');
 finish.before(halfway);
 let layout=defaults,buttons=clean;
 try{layout=validate(JSON.parse(localStorage.getItem(key)))}catch{}
 try{buttons=controls(JSON.parse(localStorage.getItem(controlsKey)))}catch{}
 let saved={layout,buttons};
 const history=[],future=[];
 function render(){
  for(const [key,value] of Object.entries(layout))document.body.dataset['helper'+key]=value;
  strip.apply(layout);
  toolbar.dataset.corner=buttons.toolbar;
  workflow.positionRoad(buttons.roadSwitch);
  halfway.hidden=!buttons.halfway;
  document.getElementById('routeStart').textContent=buttons.start;
  finish.textContent=buttons.finish;
  for(const id of buttons.order)toolbar.insertBefore(toolbar.querySelector('[data-tool="'+id+'"]'),toolbar.querySelector('b'));
 }
 function restore(value){({layout,buttons}=value);render()}
 function change(next,message){
  future.length=0;history.push({layout,buttons});if(history.length>20)history.shift();
  restore(next);return message+'\n\nSay “keep it” to save the layout or “undo” to go back.';
 }
 function tryText(text){
  if(/^(?:why|how|what|where|when|does|is|are|can i|would it|could i)\b/i.test(text))return;
  const next=nativeChange(text,buttons);
  if(next)return change({layout,buttons:next},next.order!==buttons.order?'I reordered the toolbar.':'I updated the controls by the route slider.');
  if(/^reset (?:my |the )?(?:editor |contour )?layout$/i.test(text))return change({layout:defaults,buttons:clean},'I restored the default controls.');
  // Avoid interpreting a new analysis, a placement interval or a jump to a
  // particular bend as an instruction to change navigation settings.
  if(!text.startsWith('Contour/')&&(/\b(find|identify|locate|place|scatter|mark|detect|count|build|trees?|corners?|bends?|steepest|sharpest|measure|grade changes|slope changes|slope limit|pavement|asphalt|physics|bumps|potholes|puddles|weather|jumps? to)\b/i.test(text)||
    !/\b(buttons?|jumps?|skip|steps?|increments?|forward|backwards?|zoom|wheel|elevation|profile|grade|slope|thumbnails?|contrast|labels?|font|toolbar|tiles?|tools?|library|assets?|names?)\b/i.test(text)&&!/^make that /i.test(text)))return;
  const {patch,partial}=localChange(text,layout);
  if(!Object.keys(patch).length||partial&&!text.startsWith('Contour/'))return;
  const updated=validate({...layout,...patch});
  const detail=describe(updated);
  if(patch.profile===true&&Object.keys(patch).length===1)return change({layout:updated,buttons},'I added the elevation profile below the map. Click the chart to move along the road.');
  return change({layout:updated,buttons},detail.length?'Active in your editor\n'+detail.join(' · ')+'.':'I restored the default settings.');
 }
 render();
 return {
  describe(){
   const {halfway,order,roadSwitch,toolbar}=buttons;
   return {settings:layout,halfway,order,roadSwitch,toolbar};
  },
  preview(operations){
   const next=projectLayout({layout,buttons},operations);
   const paired=operations.find(a=>a.op==='roadSwitch');
   if(paired&&paired.value!=='original'&&document.getElementById('editRoad').hidden)
    throw Error('Edit sketch is available on a Free Draw stage. Open one to try the paired buttons.');
   if(JSON.stringify(next)===JSON.stringify({layout,buttons}))return 'Those controls are already in that position.';
   const location=paired?.value.replace('-',' ');
   const message=paired&&location!=='original'?'Edit sketch and Return to original now share the '+location+' corner.':'I updated the editor.';
   return change(next,message);
  },
  tryText,refresh:strip.refresh,zoom:delta=>zoomFactor(delta,layout.zoom),
  share:()=>shareLayout(layout),
  keep(){
   localStorage.setItem(key,JSON.stringify(layout));localStorage.setItem(controlsKey,JSON.stringify(buttons));
   saved={layout,buttons};history.length=future.length=0;return 'Saved this editor layout on this device.';
  },
  undo(){if(!history.length)return 'No more layout changes to undo.';future.push({layout,buttons});restore(history.pop());return 'I undid the last layout change.'},
  redo(){if(!future.length)return 'No more layout changes to redo.';history.push({layout,buttons});restore(future.pop());return 'I restored the layout change.'},
  discard(){restore(saved);history.length=future.length=0;return 'I restored your saved layout.'}
 };
}
