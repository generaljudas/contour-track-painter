import {checkRoadAction} from './workspace_actions.js';

const examples={
 sketch:['Add a 200 m straight','Add a 24 m right hairpin','Make the road 6 m wide','Set grade to -5%','Bank right 4° over 80 m'],
 installed:['Bank right 4° over 80 m','Bank left 3°','Set bank width to 10 m','Smooth width by 40 m']
};
function group(mode){return mode==='installed'||mode==='survey'?mode:'sketch'}
const action=(value,n,span)=>({op:'roadEdit',value,detail:String(n)+(span===undefined?'':','+span)});

// The common requests also work without a planner. Match whole requests so
// an explanation, negation or multi-step request cannot silently turn into an edit.
export function localRoadAction(text,mode,state={}){
 const s=text.toLowerCase().trim().replace(/[.!?]+$/,'').replace(/\s+/g,' ')
  .replace(/^(?:can you |could you |would you )?(?:please )?/,'').replace(/(?<=\d|\s)met(?:er|re)s?\b/g,'m')
  .replace(/(?<=\d|\s)degrees?\b/g,'°').replace(/\bpercent\b/g,'%');
 let m;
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

export function proposal(snapshot,operation){
 const args=checkRoadAction(snapshot.state.mode,operation);
 if(!snapshot.current())throw Error('The editor changed. Ask again here.');
 const plan=snapshot.propose(...args);
 return {...plan,apply(){
  if(!snapshot.current())throw Error('The editor changed. Ask again here.');
  plan.apply();
 }};
}

export async function roadReply(request,snapshot,text,turns){
 const {state}=snapshot;
 const operation=localRoadAction(text,state.mode,state);
 if(operation)return {operation};
 if(/^(?:help|what can you do|what can i ask)[.!?]*$/i.test(text))
  return {reply:state.mode==='survey'?snapshot.description:'Try one of these requests with your own numbers.\n\n'+examples[group(state.mode)].join('\n')};

 const config=await request('status',{}).catch(()=>({}));
 if(!config.chat||config.workspace!==2||config.roadEditor!==1)
  return {reply:state.mode==='survey'?snapshot.description:'This connection supports the local road commands. Try one of the examples above with your own numbers.'};
 if(!snapshot.current())throw Error('The editor changed. Ask again here.');
 const context='Contour workspace v2\n'+JSON.stringify({state:{roadEditor:state},turns:turns.slice(-6)});
 const result=await request('plan',{text,context});
 if(!snapshot.current())throw Error('The editor changed while I was thinking. Ask again here.');
 if(!result.reply||result.proposal||!Array.isArray(result.actions))throw Error('I couldn’t verify that reply. Try a road command.');
 if(result.intent==='discuss'&&!result.actions.length)return {reply:result.reply};
 if(result.intent!=='preview'||result.actions.length!==1)throw Error('I can only propose one road change at a time here.');
 checkRoadAction(state.mode,result.actions[0]);
 return {reply:result.reply,operation:result.actions[0]};
}

export function mountRoadWizard(button,dialog,read,request,pause){
 const panel=document.createElement('div');
 panel.className='road-wizard';panel.hidden=true;panel.id=button.id+'Panel';
 panel.setAttribute('role','region');panel.setAttribute('aria-label','Contour Wizard');
 panel.innerHTML='<div class="rw-title"><strong>✦ Contour Wizard</strong><button type="button" aria-label="Close Wizard">×</button></div>'+
  '<div class="rw-log" role="log"></div><form><textarea rows="2" maxlength="2000" aria-label="Ask Contour Wizard" placeholder="Ask about this road…"></textarea>'+
  '<button class="primary">Send</button></form><div class="rw-privacy">Quick edits run here. Other questions share chat and editor settings with the Wizard host and OpenAI. No files or GPS points are attached.</div>';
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
   const label=mode==='installed'?'Installed road':state.mode==='plan'?'Free Draw':'3D sketch';
   say(label+' · '+state.station+' m of '+state.length+' m','rw-caption');
   say(mode==='installed'?'Change a selected turn or add one at your current position. Save camber separately.':
    state.length?'Extend the road, change its profile or bank it here. You can undo each change.':'Start a road with a straight, then add a hairpin. Try a different distance in your message.');
   const actions=say('','rw-options');
   for(const label of examples[mode])option(actions,label,()=>ask(label));
  }
 }
 function show(){
  close();pause?.();panel.hidden=false;button.setAttribute('aria-expanded','true');
  try{intro()}catch(error){say(error.message)}
  log.scrollTop=0;input.focus({preventScroll:true});
 }
 async function ask(text){
  if(!text||send.disabled||panel.hidden)return;
  if(/^new chat[.!]?$/i.test(text)){show();return}
  discard();say(text,'rw-mine');input.value='';send.disabled=true;
  const turn=++serial;
  const wait=say('Checking…','rw-caption');
  try{
   const active=read();
   const snapshot={...active,current:()=>serial===turn&&active.current()};
   if(snapshot.state.mode==='survey'&&/^(?:(?:can|could) you )?(?:please )?(?:check|fix|repair|help(?: me)? with|inspect|open|load)(?: my| the| this)? gpx(?: file)?[.!?]*$/i.test(text)){
    wait.remove();intro();return;
   }
   const {reply,operation}=await roadReply(request,snapshot,text,turns);
   if(serial!==turn)return;
   wait.remove();
   if(reply)say(reply);
   const record={request:text,reply:reply?.slice(0,1600)};
   turns.push(record);if(turns.length>6)turns.shift();
   if(!operation)return;
   const plan=proposal(snapshot,operation);
   record.actions=[operation];record.outcome='Proposed only.';
   const box=say(plan.summary,'rw-plan');
   pending={box,plan};
   const buttons=document.createElement('div');box.append(buttons);
   option(buttons,'Apply',()=>{
    try{
     plan.apply();record.outcome='Applied as an unsaved edit.';discard();
     say('Applied. You can undo this in the editor.');
    }catch(error){discard();say(error.message)}
   },true);
   option(buttons,'Discard',()=>{discard();record.outcome='Discarded.';say('Discarded. The road is unchanged.')});
  }catch(error){
   if(serial===turn){
    wait.remove();
    say(error.message==='Unsupported workspace operation.'?
     'Check the example and range. Straights can extend to 29 km, hairpin radius 8–100 m, road width 3–12 m, grade ±50%, banking ±16°, bank width 6–18 m and smoothing 0–100 m.':error.message);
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
