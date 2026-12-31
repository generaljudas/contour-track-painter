import {checkRoadPlan} from './workspace_actions.js';

const newStages=['Surprise me with a wild stage','Draw a fast 3 km stage','Draw a technical downhill stage'];
const rollers='Try two gentle rollers over the next 200 m';
const examples={
 sketch:['Open the next 4 bends by 30%',rollers,'Bank the turns up to 5°','Raise it 2 m over 100 m','Add a 200 m straight','Add a 24 m right hairpin','Make the road 6 m wide','Set grade to -5%','Bank right 4° over 80 m'],
 installed:['Bank right 4° over 80 m','Bank left 3°','Set bank width to 10 m','Smooth width by 40 m']
};
function group(mode){return mode==='installed'||mode==='survey'?mode:'sketch'}
const action=(value,n,span)=>({op:'roadEdit',value,detail:String(n)+(span===undefined?'':','+span)});

function bendRequest(text,turns){
 const s=text.toLowerCase().trim().replace(/[.!]+$/,'');
 const prior=turns.findLast(turn=>turn.actions?.length);
 const correction=s.match(/^(?:ok[, ]+)?(?:proceed,? but )?(?:make it |try |use )?(\d+(?:\.\d+)?)\s*([x×%])?(?: inst+ead)?$/);
 const pending=prior?.actions?.[0];
 if(correction&&pending?.value==='openBends'&&prior.outcome==='Proposed only.'){
  return action('openBends',multiplier(correction),pending.detail.split(',')[1]);
 }
 const match=s.match(/^(?:(?:please |can you |could you )*(?:open(?: up)?|widen|make|scale) )?(?:the )?next (a few|few|several|one|two|three|four|five|six|\d+) (?:bends?|turns?|corners?)(.*)$/);
 if(!match)return;
 const tail=match[2];
 const simple=tail.match(/^(?: wider)?(?: by| to)?\s*(\d+(?:\.\d+)?)\s*([x×%])$/);
 const scale=tail.match(/^\s*,?[^?]*\bwider\b[^?]*\bby (\d+(?:\.\d+)?)\s*([x×])\s*,?\s*(?:but )?keeping the same road width$/);
 if(!simple&&!scale&&!(tail===' wider'||!tail&&/\b(?:open|widen)\b/.test(s)))return;
 if(/\b(?:not|never|don['’]?t|except|without|instead)\b/.test(s))return;
 const count=({one:1,two:2,three:3,four:4,five:5,six:6,'a few':3,few:3,several:4})[match[1]]??match[1];
 return action('openBends',simple||scale?multiplier(simple||scale):1.3,count);
 function multiplier(m){return m[2]==='%'?(100+Number(m[1]))/100:m[1]}
}

export function terrainRequest(text){
 const s=text.trim().toLowerCase().replace(/[.!?]+$/,'');
 return /^(?:(?:can|could|would|will) you |please |help me |i (?:need|want) you to )*(?:fix|repair|smooth(?: out)?|remove|get rid of|sort out|check)\b/.test(s)&&
  /\b(?:kinks?|ridges?|folds?|creases?|spikes?|harsh corners?|terrain|verges?)\b/.test(s)&&
  !/\b(?:not|don['’]?t|never|without|except|only|line|lane|pacenotes?|camber|install|save|and then)\b/.test(s);
}

export function quickPlan(text,state){
 const one=localRoadAction(text,state.mode,state);
 if(one)return one;
 if(state.sketchEdits!==1)return;
 const parts=text.split(/\s*(?:,?\s+and(?: then)?\s+|,\s*(?:then\s+)?|\s+then\s+)\s*/i);
 if(parts.length<2||parts.length>6)return;
 const edits=parts.map(s=>localRoadAction(s,state.mode,state));
 if(edits.every(Boolean))return edits;
}

// The common requests also work without a planner. Match whole requests so
// an explanation, negation or multi-step request cannot silently turn into an edit.
export function localRoadAction(text,mode,state={}){
 const s=text.toLowerCase().trim().replace(/[.!?]+$/,'').replace(/\s+/g,' ')
  .replace(/^(?:can you |could you |would you )?(?:please )?/,'').replace(/(?<=\d|\s)met(?:er|re)s?\b/g,'m')
  .replace(/(?<=\d|\s)degrees?\b/g,'°').replace(/\bpercent\b/g,'%');
 let m;
 if(state.sketchEdits===1){
  if((m=s.match(/^(?:bank|camber) (?:all |the |these |my )*(?:turns|corners|bends)(?: inward)?(?: (?:by|to|up to) (\d+(?:\.\d+)?)\s*°?)?$/)))
   return action('bankTurns',m[1]??5);
  if((m=s.match(/^(raise|lift|lower|drop) (?:it|this|the road|here) (?:by )?(\d+(?:\.\d+)?)\s*m (?:over|for) (\d+(?:\.\d+)?)\s*m$/)))
   return action('lift',Number(m[2])*(/lower|drop/.test(m[1])?-1:1),m[3]);
 }
 if((m=s.match(/^(?:make (?:it|this|the road|the bank) )?(\d+(?:\.\d+)?)\s*m (wider|narrower)$/))&&Number.isFinite(state.width)&&!state.variableWidth){
  const delta=Number(m[1])*(m[2]==='wider'?1:-1);
  return action(mode==='installed'?'bankWidth':'roadWidth',Number((state.width+delta).toFixed(3)));
 }
 if((m=s.match(/^make (?:it|this) (\d+(?:\.\d+)?)\s*m wide$/)))return action(mode==='installed'?'bankWidth':'roadWidth',m[1]);
 if(mode!=='installed'&&/^(?:level|flatten) (?:here|the banking|the camber)$/.test(s))return action('bank',0);

 if((m=s.match(/^(?:use |preview |choose )?section (\d+)$/)))return action('section',m[1]);
 if((m=s.match(/^(?:add|draw|append|start with|make) (?:a )?(\d+(?:\.\d+)?)\s*m straight$/))||
    (m=s.match(/^(?:extend|lengthen)(?: the road)? by (\d+(?:\.\d+)?)\s*m$/)))return action('straight',m[1]);
 if((m=s.match(/^(?:add|append|draw) (?:a )?(\d+(?:\.\d+)?)\s*m (left|right) hairpin$/)))return action(m[2]+'Hairpin',m[1]);
 if((m=s.match(/^(?:add|append|draw) (?:a )?(left|right) hairpin(?: with)? (?:a )?(?:radius (?:of )?)?(\d+(?:\.\d+)?)\s*m(?: radius)?$/)))return action(m[1]+'Hairpin',m[2]);
 if((m=s.match(/^(?:make (?:the |this )?(road|bank) |(?:set )?(?:(?:the )?(road|bank) )?width (?:to )?)(\d+(?:\.\d+)?)\s*m(?: wide)?$/))){
  const target=m[1]||m[2]||(mode==='installed'?'bank':'road');
  return action(target+'Width',m[3]);
 }
 if((m=s.match(/^(?:set )?(?:the )?(?:grade|slope) (?:to )?(-?\d+(?:\.\d+)?)\s*%$/)))return action('grade',m[1]);
 if((m=s.match(/^(?:smooth (?:the )?width by|set (?:width )?smoothing to) (\d+)\s*m$/)))return action('smoothing',m[1]);
 if((m=s.match(/^(?:set )?(?:bank|tilt|camber)(?: (?:this|here|the road|this turn|this corner|it))? (left|right) (?:by |to )?(\d+(?:\.\d+)?)(?:\s*°)?(?: (?:over|for) (\d+(?:\.\d+)?)\s*m)?$/)))
  return action('bank',m[1]==='left'?-Number(m[2]):Number(m[2]),m[3]);
 if((m=s.match(/^(?:set )?(?:bank|tilt|camber)(?: (?:this|here|the road|this turn|this corner|it))? (?:by |to )?(\d+(?:\.\d+)?)\s*° (?:to the )?(left|right)(?: (?:over|for) (\d+(?:\.\d+)?)\s*m)?$/)))
  return action('bank',m[2]==='left'?-Number(m[1]):Number(m[1]),m[3]);
}

// Keep whole-stage requests useful even when the sponsor cannot be reached.
// Always preview, and never turn a question or a local adjustment into a replacement.
function stageRequest(text,state){
 if(state.stageGenerator!==1||group(state.mode)!=='sketch')return;
 const s=text.toLowerCase().trim().replace(/^(?:(?:could|can|would) you |please )+/,'');
 if(state.points&&!newStages.includes(text)&&
   (!/\b(?:new (?:[\w.]+ ){0,5}(?:stage|track|road|route|course)|replace (?:the |my |this )?(?:stage|track|road|route|course)|from scratch|surprise me|start over)\b/.test(s)||
    /\b(?:next|section|segment|stretch|keep|preserve|only|without|don['’]?t|not)\b/.test(s)))return;
 if(!/^(?:draw|build|design|make|give|create|generate|surprise|sketch|i want|i'd like)\b/.test(s)||
   !/\b(?:track|road|stage|route|course|surprise me)\b/.test(s)||
   /^(?:make|give) (?:the|this|my|that) (?:road|stage|track|route|course)\b/.test(s)||
   /\b(?:do not|don['’]?t|never|without|no)\s+(?:make|draw|generate|replace|change|build|create|add|turns|hairpins)\b/.test(s))return;
 const distance=s.match(/(\d+(?:\.\d+)?)\s*(km|kilomet(?:er|re)s?|miles?|mi|m|met(?:er|re)s?)\b(?!\s+wide)/);
 const metres=distance?Math.round(Number(distance[1])*(distance[2][0]==='k'?1000:distance[2].startsWith('mi')?1609.344:1)):
  /\bshort\b/.test(s)?1500:/\blong\b/.test(s)?7200:4200;
 const style=/wild|turn after turn|twist|crazy|surprise|unpredict|hairpin|switchback|technical|tight|blind|winding|chaos/.test(s)?'wild':
  /fast|quick|speed|sweep/.test(s)?'fast':'flowing';
 const terrain=/flat/.test(s)?'flat':/downhill|descent/.test(s)?'descent':/uphill|climb/.test(s)?'climb':'rolling';
 const width=s.match(/(\d+(?:\.\d+)?)\s*(?:m|met(?:er|re)s?)\s+wide\b/)?.[1]??5.5;
 return action('stage',[metres,style,terrain,width].join(','));
}

function stagePreview(box,samples,blind,comparison){
 const canvas=document.createElement('canvas');
 canvas.width=480;canvas.height=260;canvas.className='rw-map';
 canvas.setAttribute('aria-label','Stage layout and elevation profile');
 const ctx=canvas.getContext('2d');
 const extent=i=>{
  const values=samples.map(p=>p[i]);
  const low=Math.min(...values);
  return [low,Math.max(1,Math.max(...values)-low)];
 };
 const [l,w]=extent(0),[t,h]=extent(1),[z,d]=extent(2);
 const k=Math.min(428/w,(comparison?220:150)/h);
 const xy=([x,y])=>[240+(x-l-w/2)*k,(comparison?130:99)+(y-t-h/2)*k];
 const path=(points,color,size)=>{
  ctx.beginPath();for(const p of points)ctx.lineTo(...p);
  ctx.lineCap=ctx.lineJoin='round';ctx.lineWidth=size;ctx.strokeStyle=color;ctx.stroke();
 };
 if(comparison){
  canvas.setAttribute('aria-label','Original bends in gold and proposed bends in blue');
  path(comparison[0].map(xy),'#ffca66',6);
  path(comparison[1].map(xy),'#70d9ff',3);
  box.append(canvas);
  return;
 }
 path(samples.map(xy),'#fff6d1',5);
 for(const [p,color] of [[samples[0],'#74eeb3'],[samples.at(-1),'#ffc44c']]){
  ctx.fillStyle=color;ctx.beginPath();ctx.arc(...xy(p),8,0,2*Math.PI);ctx.fill();
 }
 path(samples.map((p,i)=>[18+444*i/(samples.length-1),242-(p[2]-z)/d*36]),'#ffca66',3);
 const label=document.createElement('label'),toggle=document.createElement('input');
 toggle.type='checkbox';toggle.checked=canvas.hidden=blind;
 label.append(toggle,' Start in 3D with the map hidden');
 toggle.onchange=()=>{canvas.hidden=toggle.checked;label.scrollIntoView({block:'nearest'})};
 box.append(canvas,label);
 return toggle;
}

export function proposal(snapshot,operation){
 const steps=checkRoadPlan(snapshot.state,Array.isArray(operation)?operation:[operation]);
 if(!snapshot.current())throw Error('The editor changed. Ask again here.');
 const plan=steps.length>1?snapshot.combine(steps):snapshot.propose(...steps[0]);
 return {...plan,apply(blind=false){
  if(!snapshot.current())throw Error('The editor changed. Ask again here.');
  plan.apply(blind);
 }};
}

export async function roadReply(request,snapshot,text,turns){
 const {state}=snapshot;
 if(state.sketchEdits===1&&terrainRequest(text))
  return {reply:'The inside verge now narrows gradually through tight turns. When you create the stage, Contour fits the ground to the sketch and keeps your driving line. To compare an older stage with the new terrain, ask “fix the kinks” from its painting.'};
 if(state.roadMath===1&&text.toLowerCase().replace(/[.!]$/,'')===rollers.toLowerCase()){
  if(state.station+200>state.length)return {reply:'Move back until there are at least 200 m left.'};
  return {operation:action('design',JSON.stringify({from:'here',to:state.station+200,
   rise:'u pi * 4 * sin a *',trials:[1,.7,.4],score:'grade 8 - 0 max a -'}))};
 }
 const operation=(state.bendRefit===1&&bendRequest(text,turns))||quickPlan(text,state);
 if(operation)return {operation};
 if(/^(?:help|what can you do|what can i ask)[.!?]*$/i.test(text))
  return {reply:state.mode==='survey'?snapshot.description:'Try one of these requests with your own numbers.\n\n'+examples[group(state.mode)].join('\n')};

 const fallback=stageRequest(text,state);
 if(fallback&&newStages.includes(text))
  return {operation:fallback};
 const config=await request('status',{}).catch(()=>({}));
 if(fallback&&(!config.chat||config.workspace!==2||config.roadEditor!==1||config.stageGenerator!==1))return {operation:fallback};
 if(!config.chat||config.workspace!==2||config.roadEditor!==1)
  return {reply:state.mode==='survey'?snapshot.description:'I couldn’t reach the road planner. Try sending again. The local road commands above still work.'};
 if(!snapshot.current())throw Error('The editor changed. Ask again here.');
 const recent=turns.slice(-6);
 const encode=()=>JSON.stringify({state:{roadEditor:state},turns:recent});
 while(recent.length>1&&encode().length>62000)recent.shift();
 const context='Contour workspace v2\n'+encode();
 let result;
 try{result=await request('plan',{text,context})}
 catch(error){
  if(fallback&&/offline|unavailable|timed out|couldn.t finish planning/i.test(error.message))return {operation:fallback};
  throw error;
 }
 if(!snapshot.current())throw Error('The editor changed while I was thinking. Ask again here.');
 if(!result.reply||result.proposal||!Array.isArray(result.actions))throw Error('I couldn’t verify that reply. Try a road command.');
 if(result.intent==='discuss'&&!result.actions.length)return {reply:result.reply};
 if(result.intent!=='preview')throw Error('I couldn’t verify that road preview.');
 if(state.points&&!fallback&&result.actions.some(a=>a.value==='stage'))
  return {reply:'I kept your sketch. To replace the whole road, ask for a new stage explicitly. To adjust this section, try “Open the next 4 bends by 30%”.'};
 checkRoadPlan(state,result.actions);
 return {reply:result.reply,operation:result.actions.length===1?result.actions[0]:result.actions};
}

// One bounded revision of an invalid mathematical design. The correction
// cannot switch to a different action, bypass validation or apply a preview.
export async function designPreview(request,snapshot,text,turns,answer){
 if(answer.operation?.value!=='design')return answer;
 try{return {...answer,plan:proposal(snapshot,answer.operation)}}
 catch(error){
  if(!snapshot.current()||text.toLowerCase().replace(/[.!]$/,'')===rollers.toLowerCase())throw error;
  const failed={request:text,actions:[answer.operation],failed:true,outcome:error.message.slice(0,300)};
  const revised=await roadReply(request,snapshot,text,[...turns,failed]);
  if(!revised.operation)return revised;
  if(revised.operation.value!=='design')throw error;
  return {...revised,plan:proposal(snapshot,revised.operation)};
 }
}

function designCharts(box,plan){
 for(const key of plan.graphs){
  const [index,title]=({rise:[2,'Height (m)'],width:[3,'Driving width (m)'],camber:[4,'Camber (%)']})[key];
  const values=plan.comparison.flat().map(p=>p[index]);
  const lo=Math.min(...values),hi=Math.max(...values);
  const label=document.createElement('div');
  label.textContent=title+' · '+lo.toFixed(2)+' to '+hi.toFixed(2);
  const canvas=document.createElement('canvas');
  canvas.width=480;canvas.height=100;canvas.className='rw-map';
  canvas.setAttribute('aria-label',label.textContent+' · original gold, proposed blue');
  const ctx=canvas.getContext('2d');
  plan.comparison.forEach((line,j)=>{
   ctx.beginPath();
   line.forEach((p,i)=>ctx.lineTo(10+460*i/(line.length-1),90-80*(p[index]-lo)/(hi-lo||1)));
   ctx.lineWidth=j?3:6;ctx.strokeStyle=j?'#70d9ff':'#ffca66';ctx.stroke();
  });
  box.append(label,canvas);
 }
 const details=document.createElement('details'),title=document.createElement('summary');
 title.textContent='Compare trials';details.append(title);
 for(const t of plan.trials){
  const row=document.createElement('div');
  row.textContent='a = '+t.a+' · '+(t.error||'score '+Number(t.score.toPrecision(4))+' · '+
   Math.round(t.length)+' m · peak grade '+t.grade.toFixed(1)+'% · '+t.turns+' turn runs');
  details.append(row);
 }
 box.append(details);
}

export function mountRoadWizard(button,dialog,read,request,pause){
 const panel=document.createElement('div');
 panel.className='road-wizard';panel.hidden=true;panel.id=button.id+'Panel';
 panel.setAttribute('role','region');panel.setAttribute('aria-label','Contour Wizard');
 panel.innerHTML='<div class="rw-title"><strong>✦ Contour Wizard</strong><button type="button" aria-label="Close Wizard">×</button></div>'+
  '<div class="rw-log" role="log"></div><form><textarea rows="2" maxlength="2000" aria-label="Ask Contour Wizard" placeholder="Ask about this road…"></textarea>'+
  '<button class="primary">Send</button></form><div class="rw-privacy">Quick edits run here. Other questions share chat, editor settings and sampled road measurements with the Wizard host and OpenAI. No files or GPS points are attached.</div>';
 dialog.append(panel);
 button.setAttribute('aria-controls',panel.id);button.setAttribute('aria-expanded','false');
 const log=panel.querySelector('.rw-log'),form=panel.querySelector('form'),input=panel.querySelector('textarea');
 const send=form.querySelector('button'),turns=[];
 let pending,serial=0;
 function say(text,role=''){
  const p=document.createElement('div');p.className=role;p.textContent=text;log.append(p);
  log.scrollTop=log.scrollHeight;
  return p;
 }
 function option(parent,label,click,primary=false){
  const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=click;
  if(primary)b.className='primary';
  parent.append(b);
 }
 function discard(){
  pending?.plan.discard?.();pending?.box.remove();pending=null;
 }
 function close(){
  serial++;discard();panel.hidden=true;button.setAttribute('aria-expanded','false');
  send.disabled=false;input.value='';turns.length=0;log.replaceChildren();
 }
 function intro(){
  const snapshot=read(),{state,description,sections,pick}=snapshot;
  const mode=group(state.mode);
  if(mode==='survey'){
   say(description);
   const actions=say('','rw-options');
   option(actions,'Choose GPX…',pick);
   sections.forEach((label,i)=>option(actions,(i+1)+'. '+label,()=>ask('Preview section '+(i+1))));
  }else{
   const label=mode==='installed'?(state.draft?'Draft road':'Installed road'):state.mode==='plan'?'Free Draw':'3D sketch';
   say(label+' · '+state.station+' m of '+state.length+' m','rw-caption');
   say(mode==='installed'?'Change a selected turn or add one at your current position. Save to keep your changes.':
    state.length?'How should this section feel? Try a small crest here, more support through the turns, or a longer finish.':'Describe a whole stage. Tell me the distance, terrain or how you want it to feel. You can shuffle the layout before you commit.');
   const actions=say('','rw-options');
   const prompts=mode==='sketch'&&!state.points?
    [...newStages,'Add a 200 m straight']:examples[mode];
   for(const label of prompts)option(actions,label,()=>ask(label));
  }
 }
 function show(text,history=[]){
  close();pause?.();panel.hidden=false;button.setAttribute('aria-expanded','true');
  try{intro()}catch(error){say(error.message)}
  log.scrollTop=0;input.focus({preventScroll:true});
  if(typeof text==='string'&&text){
   turns.push(...history.slice(-4));
   ask(text);
  }
 }
 async function ask(text,shuffle,hideRoute){
  if(!text||send.disabled||panel.hidden)return;
  if(/^new chat[.!]?$/i.test(text)){show();return}
  if(!shuffle){say(text,'rw-mine');input.value=''}
  send.disabled=true;
  const turn=++serial;
  const wait=say('Checking…','rw-caption');
  try{
   const active=read();
   const snapshot={...active,current:()=>serial===turn&&!panel.hidden&&active.current()};
   if(snapshot.state.mode==='survey'&&/^(?:(?:can|could) you )?(?:please )?(?:check|fix|repair|help(?: me)? with|inspect|open|load)(?: my| the| this)? gpx(?: file)?[.!?]*$/i.test(text)){
    wait.remove();intro();return;
   }
   const answer=shuffle?{operation:shuffle}:await roadReply(request,snapshot,text,turns);
   if(serial!==turn)return;
   const {reply,operation,plan:design}=await designPreview(request,snapshot,text,turns,answer);
   if(serial!==turn)return;
   wait.remove();
   if(reply)say(reply);
   const record={request:text,reply:reply?.slice(0,1600)};
   turns.push(record);if(turns.length>6)turns.shift();
   if(!operation)return;
   if(pending)pending.record.outcome='Superseded before applying.';
   discard();
   const plan=design??proposal(active,operation);
   record.actions=Array.isArray(operation)?operation:[operation];record.outcome='Proposed only.';
   if(plan.trials)record.measurements=plan.summary;
   const box=say(plan.summary,'rw-plan');
   pending={box,plan,record};
   if(plan.comparison)stagePreview(box,plan.comparison.flat(),false,plan.comparison);
   if(plan.graphs)designCharts(box,plan);
   const blind=plan.samples&&stagePreview(box,plan.samples,hideRoute??/surprise|blind|unpredict|don['’]?t want to know|no spoilers/i.test(text));
   const buttons=document.createElement('div');box.append(buttons);
   option(buttons,plan.samples&&active.state.points?'Replace whole sketch':'Apply',()=>{
    try{
     if(send.disabled||pending?.plan!==plan)return;
     plan.apply(!!blind?.checked);record.outcome='Applied as an unsaved edit.';discard();
     say(blind?.checked?'Ready at the start. Hold W to ride. Map reveals the route. Undo restores your previous sketch.':'Applied. You can undo this in the editor.');
    }catch(error){discard();say(error.message)}
   },true);
   if(plan.samples)option(buttons,'Shuffle',()=>{record.outcome='Shuffled.';ask(text,operation,blind.checked)});
   option(buttons,'Discard',()=>{discard();record.outcome='Discarded.';say('Discarded. The road is unchanged.')});
  }catch(error){
   if(serial===turn){
    wait.remove();
    say(error.message==='Unsupported workspace operation.'?
     'For wider bends use a multiplier above 1 up to 2 and 1–12 bends. Use 0.5–10 km for a generated stage. Straights can extend to 29 km, hairpin radius 8–100 m, road width 3–12 m, grade ±50%, banking ±16°, turn banking 1–12°, a rise or dip up to 20 m over 20–500 m, bank width 6–18 m and smoothing 0–100 m.':error.message);
   }
  }finally{if(serial===turn){send.disabled=false;log.scrollTop=log.scrollHeight}}
 }
 button.onclick=()=>panel.hidden?show():close();
 dialog.addEventListener('roadchange',()=>{if(!panel.hidden)show()});
 panel.querySelector('.rw-title button').onclick=close;
 form.onsubmit=e=>{e.preventDefault();ask(input.value.trim())};
 panel.onkeydown=e=>{
  e.stopPropagation();
  if(e.key==='Escape'){e.preventDefault();close();button.focus()}
  if(e.target===input&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();form.requestSubmit()}
 };
 dialog.addEventListener('close',close);
 return show;
}
