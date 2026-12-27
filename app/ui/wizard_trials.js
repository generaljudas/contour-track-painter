import {isGreeceFill} from './greece_fill_ui.js';
import {slope} from './wizard_paint.js';

// One stable draw per placement. Comparing strengths never compounds a change.
function draw(id,seed){
 let hash=seed;
 for(let i=0;i<id.length;i++)hash=Math.imul(hash^id.charCodeAt(i),16777619);
 hash=Math.imul(hash^(hash>>>16),0x7feb352d);
 hash=Math.imul(hash^(hash>>>15),0x846ca68b);
 return ((hash^(hash>>>16))>>>0)/4294967296;
}
function occupancy(){
 const cells=new Map();
 return (x,y,insert=false)=>{
  const a=Math.floor(x*10),b=Math.floor(y*10);
  if(insert){
   const key=a+','+b;
   if(!cells.has(key))cells.set(key,[]);
   cells.get(key).push([x,y]);
   return;
  }
  for(let i=a-1;i<=a+1;i++)for(let j=b-1;j<=b+1;j++)
   if(cells.get(i+','+j)?.some(([u,v])=>Math.hypot(x-u,y-v)<.03))return true;
  return false;
 };
}
const choices={
 scatter:{title:'Soften Autofill rows',min:1,max:8,step:1,initial:4,unit:' m'},
 thin:{title:'Thin Autofill',min:5,max:75,step:5,initial:30,unit:'%'},
 gravelWidth:{title:'Extra gravel per side',min:-.5,max:12,step:.5,initial:3,unit:' m'}
};
const label=(kind,value)=>value<0?'Off':value+choices[kind].unit;
export function candidate(base,{kind,value,radius,seed}){
 const spec=Object.hasOwn(choices,kind)&&choices[kind];
 if(!spec||!Number.isFinite(value)||value<spec.min||value>spec.max||!Number.isInteger(value/spec.step))
  throw Error('Choose a setting in the experiment panel.');
 if(kind==='gravelWidth'){
  if(base.pavement)throw Error('Choose a gravel ecosystem to change the gravel width.');
  const width=value<0?null:value;
  if(width===base.width)throw Error('That’s the current width. Choose another value.');
  return {patch:{road_texture_width_m:width},summary:'Visual verge only · '+label(kind,base.width??-.5)+' → '+label(kind,value)+' per side'};
 }
 if(!base.visible)throw Error('Enable Painted edits to see the plants first.');
 if(![60,150,300].includes(radius))throw Error('Choose a distance in the experiment panel.');
 const {rows,assets,center:[cx,cy],survey}=base;
 const nearby=base.nearby(radius+1),occupied=occupancy(),changes=new Map();
 if(kind==='scatter')for(const i of nearby)occupied(rows[i].x,rows[i].y,true);
 let found=0;
 for(const i of nearby){
  const p=rows[i],distance=Math.hypot(p.x-cx,p.y-cy);
  if(distance>=radius||!isGreeceFill(p.id))continue;
  const asset=assets.get(p.asset);
  if(!asset||asset.available===false||!['Bushes','Trees','Grass'].includes(asset.group))continue;
  found++;
  // Fade the outer fifth of the circle so the test doesn't draw a new hard edge.
  const fade=Math.min(1,5*(1-distance/radius)),u=draw(p.id,seed);
  if(kind==='thin'){
   if(u<fade*value/100)changes.set(i,null);
   continue;
  }
  const angle=u*2*Math.PI,step=Math.sqrt(draw(p.id,seed+349))*value*fade;
  const x=p.x+step*Math.cos(angle),y=p.y+step*Math.sin(angle);
  if(!Number.isFinite(x+y)||Math.max(Math.abs(x),Math.abs(y))>100000||occupied(x,y)||
     !base.canPlace(asset,x,y,p.scale)||slope(survey,x,y)>=45)continue;
  occupied(x,y,true);
  changes.set(i,{...p,x,y});
 }
 if(!found)throw Error('No editable Greece Style Fill plants in this area. Move closer to the fill or add it using Autofill. Hand-painted plants stay in place.');
 if(!changes.size)throw Error('No suitable plants changed. Try another pattern or a larger area.');
 const added=kind==='thin'?rows.filter((p,i)=>!changes.has(i)):rows.slice();
 if(kind==='scatter')for(const [i,p] of changes)added[i]=p;
 return {patch:{added},summary:(kind==='thin'?'Removing ':'Moving ')+changes.size.toLocaleString()+' of '+found.toLocaleString()+' Autofill plants · '+radius+' m radius'};
}

export function experiments(editor,update=()=>{}){
 let active,undo,revision=0;
 function render(){
  revision++;update(active,!!undo);editor.redraw();
 }
 function refresh(){
  if(active&&!active.base.current()){
   active=null;
   if(undo&&!undo.current())undo=null;
   render();return 'The painting changed. Preview again.';
  }
  if(undo&&!undo.current()){undo=null;render()}
 }
 function start(kind,value,changes={}){
  refresh();
  const base=active?.base||editor.experiment();
  if(!base)throw Error('Open an editable painting and finish any edit first.');
  if(!Object.hasOwn(choices,kind))throw Error('Choose an experiment.');
  const initial=kind==='gravelWidth'&&base.width===3?4:choices[kind].initial;
  const options={kind,value:value??initial,radius:active?.options.radius??150,seed:active?.options.seed??1,...changes};
  const result=candidate(base,options);
  active={base,options,...result,after:true};
  render();
  return result.summary+'. Compare Before and After in Plan or Driver. Apply keeps this in your unsaved painting. Revert drops the preview.';
 }
 function discard(){
  if(active){active=null;render()}
  return 'Preview removed. Your painting is unchanged.';
 }
 function action(name){
  const expired=refresh();
  if(expired)return expired;
  if(!active){
   if(name!=='undo'||!undo)return 'There’s no current experiment to revert.';
   const last=undo;
   last.revert();undo=null;render();
   return 'Reverted the Wizard edit. Save manually to keep this version.';
  }
  const {base,after,patch,options:{kind,value,seed}}=active;
  if(name==='undo')return discard();
  if(name==='apply'){
   if(!after)return 'Choose After to check the change before applying it.';
   const last=base.apply(patch);
   active=null;undo=last;render();
   return 'Applied as one edit. Revert here or use Undo. Save manually or use Save As for a separate draft.';
  }
  if(name==='before'||name==='after'){
   active.after=name==='after';render();
   return active.after?'Showing the experiment.':'Showing the original painting.';
  }
  if(name==='shuffle'&&kind!=='gravelWidth')return start(kind,value,{seed:seed+1});
  if(name==='more'||name==='less'){
   const delta=choices[kind].step*(name==='more'?1:-1);
   let next=value+delta;
   if(kind==='gravelWidth'&&next===(base.width??-.5))next+=delta;
   return start(kind,next);
  }
  return 'Choose a setting in the experiment panel.';
 }
 function command(s){
  if(/^(?:revert|undo)(?: the| my| that| this| last| wizard| change| edit| it| experiment| preview)*$/.test(s)&&(active||undo||s.startsWith('revert')))return action('undo');
  if(active){
   if(/^(?:discard|cancel|drop|remove)(?: the)?(?: it| preview| experiment)?$/.test(s))return discard();
   if(/^(?:apply|keep)(?: it| this| the change| preview| the experiment)?$/.test(s))return action('apply');
   if(/^(?:no|no thanks|never mind|nevermind)$/.test(s))return discard();
   if(/^(?:yes|okay|ok|go ahead|do it)$/.test(s))return 'Choose Apply to keep the preview or Revert to remove it.';
   const match=s.match(/^(?:show (?:me )?(?:the )?)?(before|after|original|more|less|stronger|weaker|shuffle|try another|another pattern)$/);
   const setting=s.match(/^(?:try |make it |set it to )?(\d+(?:\.\d+)?)\s*(m|metres?|meters?|%)$/);
   if(setting&&(setting[2]==='%')===(active.options.kind==='thin'))return start(active.options.kind,Number(setting[1]));
   if(match)return action(({original:'before',stronger:'more',weaker:'less','try another':'shuffle','another pattern':'shuffle'})[match[1]]||match[1]);
  }
  if(/^(?:please )?(?:thin (?:out )?|soften |scatter |shuffle )(?:the |my )?autofill(?: rows| plants| pattern)?$/.test(s))
   return start(s.includes('thin')?'thin':'scatter');
  const side=s.match(/^(?:try|preview|test) (\d+(?:\.\d+)?)\s*(?:m|metres?|meters?) (?:of )?(?:extra )?gravel(?: on each side| per side)?$/);
  if(side)return start('gravelWidth',Number(side[1]));
  const width=s.match(/^(?:try|preview|test|set) (?:the )?(?:extra )?(?:gravel|verge)(?: width)?(?: at| to)? (off|\d+(?:\.\d+)?)\s*(?:m|metres?|meters?)?(?: per side)?$/);
  if(width)return start('gravelWidth',width[1]==='off'?-.5:Number(width[1]));
 }
 return {repaint:()=>update(active,!!undo),start,action,refresh,command,discard,
  applied(last){active=null;undo=last;render()},
  get active(){return !!active},
  describe:()=>({revision,canRevert:!!undo,...(active?{...active.options,after:active.after,summary:active.summary}:{})}),
  display(ctx){return active?.after?{...ctx,doc:{...ctx.doc,...active.patch}}:ctx}
 };
}

export function experimentPanel(root,editor,status,blocked,onInteract){
 const panel=document.createElement('section');
 panel.id='wizardTrials';panel.hidden=true;panel.setAttribute('aria-label','Experiments');
 root.querySelector('#helperNote').after(panel);
 panel.innerHTML=`<div><select aria-label="Experiment" id="trialKind">
  <option value="scatter">Soften Autofill rows</option><option value="thin">Thin Autofill</option>
  <option value="gravelWidth">Extra gravel per side</option></select>
  <button id="trialStart">Try</button><button id="trialClose" aria-label="Close experiments">×</button></div>
  <div id="trialSettings"><select id="trialArea" aria-label="Radius around starting view">
   <option value="60">60 m</option><option value="150" selected>150 m</option><option value="300">300 m</option></select>
   <input type="range" aria-label="Amount" id="trialAmount"><output for="trialAmount"></output>
   <button id="trialShuffle">Shuffle</button></div>
  <p id="trialInfo" role="status"></p>
  <div id="trialReview"><button id="trialBefore">Before</button><button id="trialAfter">After</button>
  <button id="trialApply">Apply</button><button id="trialRevert">Revert</button></div>
  <button id="trialUndo">Revert last Wizard edit</button>`;
 const get=id=>panel.querySelector('#trial'+id),open=root.querySelector('#helperExperiments');
 const kind=get('Kind'),amount=get('Amount'),area=get('Area'),info=get('Info'),output=panel.querySelector('output');
 let expanded=false;
 function show(active,last){
  panel.hidden=!expanded&&!active&&!last;
  open.setAttribute('aria-expanded',String(!panel.hidden));
  get('Review').hidden=!active;get('Undo').hidden=!!active||!last;
  get('Start').hidden=!!active;get('Settings').hidden=!active;
  if(!active){
   info.textContent=last?'Last Wizard edit applied. Save manually to keep it.':
    kind.value==='gravelWidth'?'Test the visual verge along the route. The driving texture stays the same.':
    'Centre Plan or Driver on existing Greece Style Fill. Try a local change without editing your draft.';
   return;
  }
  const options=active.options,spec=choices[options.kind];
  kind.value=options.kind;
  area.hidden=get('Shuffle').hidden=options.kind==='gravelWidth';
  area.value=String(options.radius);
  Object.assign(amount,{min:spec.min,max:spec.max,step:spec.step,value:options.value});
  output.value=label(options.kind,options.value);
  get('Before').setAttribute('aria-pressed',String(!active.after));
  get('After').setAttribute('aria-pressed',String(active.after));
  get('Apply').disabled=!active.after;
  info.textContent=active.summary+' · Preview only';
 }
 const trials=experiments(editor,show);
 const perform=callback=>{
  if(blocked()){trials.repaint();return status('Finish the other preview or request first.')}
  onInteract();status('');
  try{callback()}catch(error){trials.repaint();status(error.message)}
 };
 function close(){
  expanded=false;trials.discard();panel.hidden=true;open.setAttribute('aria-expanded','false');
 }
 open.onclick=()=>{
  if(!panel.hidden){status('');return close()}
  expanded=true;trials.repaint();
 };
 get('Close').onclick=()=>{status('');close()};
 get('Start').onclick=()=>perform(()=>trials.start(kind.value));
 kind.onchange=()=>trials.active?perform(()=>trials.start(kind.value)):trials.repaint();
 amount.oninput=()=>{output.value=label(kind.value,amount.valueAsNumber)};
 amount.onchange=area.onchange=()=>perform(()=>trials.start(kind.value,amount.valueAsNumber,{radius:Number(area.value)}));
 for(const op of ['Before','After','Apply','Revert','Undo','Shuffle'])
  get(op).onclick=()=>perform(()=>{
   const name=op==='Revert'?'undo':op.toLowerCase();
   const result=trials.action(name);
   if(name==='undo'||name==='apply')status(result);
  });
 return Object.assign(trials,{close});
}
