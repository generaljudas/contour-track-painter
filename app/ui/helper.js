import {checkActions} from './workspace_actions.js';
import {workflowTools,workflowRequest,workflowQuestion} from './wizard_workflow.js';
import {conversation,roadEditRequest} from './wizard_chat.js';
import {editorLayout} from './wizard_layout.js';
import {wizard} from './wizard.js';
import {wizardWelcome} from './wizard_welcome.js';
import {guidance} from './wizard_brief.js';

const $=id=>document.getElementById(id);
const greeting='What would make this stage easier to work on? Try “Find the sharpest bends” or “Add a halfway button”.';

export function exampleFor(text){
 const named=['Hillside Groves','Roadside Rows','Nearby Cleanup','Corner Scout','Slope Changes'];
 const title=named.find(name=>text.replace(/^(?:open|try|show|use) /,'')===name.toLowerCase());
 if(title)return title;
 if(/\b(why|how|what|where|never|not|don.t|except|unless|only|left|right|alternate|avoid|ignore|but|between|first|last|limit|filter|with|after|before|random|skip|custom|at least|maximum)\b/.test(text))return;
 if(/\b(?:place|paint|line|add|put|plant|preview|space)\b/.test(text)&&/\b(trees?|assets?|scenery|shrubs?|bushes|rocks?|roadside|selected|both sides)\b/.test(text)&&/\b(rows?|both sides|every \d+ ?m(?:eters?|etres?)?)\b/.test(text)&&
    !/\b(one side|around|inside|outside|corners?|bends?|offset|from|for \d+|rocks? and|trees? and)\b/.test(text))return 'Roadside Rows';
 if(/\b(?:scatter|plant|preview|add)\b.*\b(?:groves?|clusters?|clumps?)\b/.test(text))return 'Hillside Groves';
 if(/\b(?:remove|clean up|clear)\b.*\b(?:nearby|around here|near me)\b/.test(text))return 'Nearby Cleanup';
 if(/\d/.test(text))return;
 if(/\b(?:find|show|locate|mark|jump to)\b.*\b(?:sharp|sharpest|tight|tightest) (?:corners?|bends?|turns?|curves?)\b/.test(text))return 'Corner Scout';
 if(/\b(?:find|show|locate|mark|jump to)\b.*\b(?:(?:slope|grade) changes|changes in (?:slope|grade))\b/.test(text))return 'Slope Changes';
}

function quota(info){
 if(info.suspended)return 'Access is suspended. Contact the Contour team.';
 if(info.request?.status==='pending')return 'The team has your request. Your reference is '+info.request.reference+'.';
 return info.remaining+' of '+info.limit+' attempts left.'+(info.canRequest?' Say “request more attempts” to ask the team.':'');
}

// Keep structured intent and trusted action receipts, never local display
// text (which may contain a road, an asset name, a path or a tool result).
function workspaceContext(state,history){
 const turns=history.slice();
 const encode=()=>JSON.stringify({state,turns});
 while(turns.length>1&&encode().length>62000)turns.splice(turns.length>2?1:0,1);
 return 'Contour workspace v2\n'+encode();
}

function pairedRequest(s){
 const both=/\b(edit(?:ing)? (?:the )?(?:road|sketch)|(?:road|sketch) editor|free draw)\b/.test(s)&&
  /\b(back|return|painting|both|same (?:spot|place|position|corner))\b/.test(s);
 return both&&/\b(re[ -]?organi[sz]e|rearrange|move|align|pair|put|same|opposite|far apart|closer)\b/.test(s);
}
function requestedCorner(s){
 const match=[...s.matchAll(/\b(top|bottom)[ -](right|left)\b/g)][0];
 return match?match[1]+'-'+match[2]:'top-right';
}
export function assistantSession(editor,layout,workflow,chat,status,getTools){
 let pending,subject='layout',topic,intake,lastTool,turn;
 const history=[];
 const confirm=(message,accept)=>{pending=accept;return message};
 async function answer(text){
  const s=text.trim().toLowerCase().replace(/[.!?]+$/,'');
  const tools=await getTools();
  if(tools?.current!==lastTool){subject=tools?.current?'tool':'layout';lastTool=tools?.current}
  if(/^(?:start over|new chat|clear chat)$/.test(s)){
   pending=intake=topic=null;history.length=0;turn=null;chat.clear();return greeting;
  }
  if(pending){
   const accept=pending;pending=null;
   if(/^(yes|yes please|ok|okay|sure|go ahead|do it|build it|make it|try it|send it|yes,? do it)$/.test(s))return accept();
   if(/^(no|no thanks|cancel|never mind|nevermind)$/.test(s))return 'Okay, I left things as they were.';
  }
  if(intake){
   turn=null;
   if(s==='cancel'){intake=null;return 'Request cancelled.'}
   if(!intake.nickname){
    if(text.length>40)return 'Use up to 40 characters for your name or nickname.';
    intake.nickname=text;return 'What have you made, and what do you want to try next?';
   }
   if(text.length>480)return 'Please shorten that to 480 characters.';
   const fields={...intake,note:text};intake=null;
   return confirm('Send your nickname and this note to the Contour team for review?',async()=>quota(await editor.request('requestAllowance',fields)));
  }
  if(/^(?:quota|allowance|(?:how many|check|request|ask for|more|i need).*(?:attempts|builds))/.test(s)){
   turn=null;
   const info=await editor.request('quota',{});
   if(info.canRequest&&/request|ask for|more/.test(s)){intake={};return 'What nickname should the team see? Say “cancel” to stop.'}
   return quota(info);
  }
  if(/^(copy|share) (my |the )?layout$/.test(s)){
   await navigator.clipboard.writeText(layout.share());return 'I copied the display and navigation settings. Paste them into another Contour chat.';
  }
  if(tools){
   if(/^(apply|apply it|apply changes|apply the changes|apply preview)$/.test(s))return tools.apply();
   if(/^(preview|preview it|preview again|show preview)$/.test(s))return tools.preview();
   if(tools.pending&&/^(discard|discard preview|cancel)$/.test(s))return tools.discard();
   if(tools.pending&&/^(yes|okay|ok|do it|go ahead)$/.test(s))return 'Say “apply” to make the previewed change or “discard” to clear it.';
   const managed=await tools.manage(s,confirm);
   if(managed!==undefined){subject='tool';return managed}
  }
  if(/^(?:please )?(?:keep|save|remember)(?: it| that| this| this tool| this layout| my layout| the tool| the layout| these settings| my settings| for me)?$/.test(s)){
   if(s==='save')return 'To save your painting, use Save in Contour. Say “keep it” to remember a tool or layout.';
   if(s.includes('layout'))return layout.keep();
   if(subject==='workflow'){workflow.keep();return 'I saved your workflow bar on this device.'}
   if(subject==='tool'||s.includes('tool'))return tools?.keep()||'Open a tool first.';
   return layout.keep();
  }
  if(/^(undo|undo that|undo change|discard|discard preview|cancel|redo)$/.test(s)){
   if(subject==='workflow')return workflow.reply(s,topic)||'There’s no workflow change to undo.';
   const target=subject==='tool'?tools:layout;
   if(/^undo/.test(s))return target.undo();
   if(s==='redo')return target.redo?.()||'There’s no layout change to redo.';
   return target.discard();
  }
  if(text.startsWith('Contour/')){turn=null;subject='layout';return layout.tryText(text)}
  // Only confirmations and direct local management commands run before
  // planning. Broad phrase matching belongs to offline / older clients.
  status('Thinking…');
  const config=await editor.request('status',{}).catch(()=>({}));
  if(config.chat&&config.workspace===2){
   const current=tools?.current;
   const survey=editor.read?.().survey;
   const state=snapshot(tools);
   const changed=()=>survey!==editor.read?.().survey||current!==tools?.current||JSON.stringify(state)!==JSON.stringify(snapshot(tools));
   const context=workspaceContext(state,history);
   turn.request=text;
   let result;
   try{result=await editor.request('plan',{text,context})}
   catch(error){
    if(!/offline|unavailable|couldn.t finish planning/i.test(error.message))throw error;
    turn.failed=true;
    if(changed())return 'The active editor changed. Please ask again.';
    const answer=await local(text,s,tools);
    return answer?'I used the offline controls.\n\n'+answer:'I couldn’t reach the planner. Your editor is unchanged. Please try again.';
   }
   if(changed()){
    turn.failed=true;return 'The active editor changed while I was thinking. I left it as it is. Please ask again.';
   }
   return planned(result,tools,config,current,true);
  }
  const answer=await local(text,s,tools);
  if(answer!==undefined)return answer;
  if(config.coding&&config.personalTools===1&&!config.chat&&tools&&text.length<=480){
   const target=tools.current;
   return confirm('Online chat is unavailable. Send this request'+(target?' and the open tool':'')+' for one build attempt?',()=>{
    if(target!==tools.current)return 'The open tool changed. Ask again.';
    status('Building and checking your tool…');return tools.build(text,target);
   });
  }
  if(!config.chat)return 'I can’t reach online chat right now. You can still ask for local changes like “larger thumbnails” or “find sharp bends”.';
  const current=tools?.current;
  const context='Contour workspace v1\n'+[current&&'Current tool: '+current.feature.title,...history.map(t=>JSON.stringify(t))].filter(Boolean).join('\n').slice(-31970);
  turn.request=text;
  const result=await editor.request('plan',{text,context});
  return planned(result,tools,config,current,false);
 }
 async function local(text,s,tools){
  if(/^(help|what can (?:you|u) do|what can i do|how does this work)$/.test(s))return 'I can change controls in this editor, mark places on your road and preview scenery using your selected asset. Try “show elevation”, “place a row on both sides every 15 m” or ask for a new tool. Say “keep it” to save a tool or layout here. You always decide whether to apply a painting edit and save the draft.';
  if(tools){
   const adjustment=subject==='tool'&&await tools.adjust(s);
   if(adjustment){subject='tool';return adjustment}
   const title=exampleFor(s);
   if(title){subject='tool';return tools.openExample(title,s)}
  }
  if(/^(?:show|add|create|give me|make|try) (?:a |the |my )?workflow bar$/.test(s)){
   subject='workflow';workflow.preview();return 'I added a workflow bar. Try “move Save before Paint” or “move it to the bottom”.';
  }
  if(topic||subject==='workflow'||/workflow bar/.test(s)){
   const response=workflow.reply(s,topic||{target:'newTrack',flow:true});
   if(response){subject='workflow';return response}
  }
  if(pairedRequest(s)&&layout.preview){
   subject='layout';topic=null;
   return layout.preview([{op:'roadSwitch',value:requestedCorner(s),detail:''}]);
  }
  topic=workflowRequest(text);
  if(topic&&/\b(where (?:is|can|do|are)|show me where|locate|point out|can.t find|cannot find)\b/.test(s)&&!(topic.target==='editRoad'&&$('editRoad').hidden)){
   workflow.show(topic);return 'I highlighted the control in Contour.';
  }
  if(roadEditRequest(text)&&!/^add (?:an? )?elevation (?:profile|chart)/i.test(text)){chat.road();return}
  const change=layout.tryText(text.replace(/[.!?]+$/,''));
  if(change){subject='layout';return change}
  if(topic)return workflowQuestion(topic,!$('editRoad').hidden)+' Say “show me” or “redesign it”.';
  if(/^(yes|ok|okay|no|do it|go ahead)$/.test(s))return tools?.pending?'Say “apply” to make the previewed change or “discard” to clear it.':'What would you like to do?';
 }
 function snapshot(tools){
  const here=editor.read?.();
  return {mode:here?.mode,freeDraw:here?.survey?.stage?.source?.kind==='contour-sketch/1',
   activeBrush:here?.tool,layout:layout.describe?.(),workflow:workflow.describe?.(),
   tool:tools?.describe?.()||null,personalTools:!!tools,subject};
 }
 async function planned(result,tools,config,current,modern){
  if(result.guide)return tools?tools.guide(result.guide):guidance[result.guide]?.[1];
  const {reply,proposal}=result;
  if(typeof reply!=='string'||typeof proposal!=='string'||proposal.length>(modern?2000:480))throw Error('Please try describing your idea again.');
  Object.assign(turn,{reply,proposal});
  if(modern){
   const actions=checkActions(result.actions);
   if(actions.length){
    if(proposal||!['preview','locate'].includes(result.intent)||
       (result.intent==='locate')!==(actions[0].op==='locate'))throw Error('I couldn’t verify that plan. No change was made.');
    const {op,value,detail}=actions[0];
    let receipt;
    if(op==='locate'){
     const request={target:value==='roadBack'?'editRoad':value,back:value==='roadBack',flow:false};
     if(request.target==='editRoad'&&$('editRoad').hidden)return 'Edit sketch is available on Free Draw stages.';
     topic=request;workflow.show(request);receipt='I pointed to the control.';
    }else if(op==='workflow'){
     subject='workflow';receipt=workflow.configure(value,detail);
    }else if(op==='editRoute'){
     chat.road();turn.outcome='Offered the route editor.';return;
    }else if(op==='example'||op==='adjust'){
     if(!tools)throw Error('This installation cannot run personal tools.');
     subject='tool';
     receipt=op==='example'?await tools.openExample(value,detail?'every '+detail+' m':''):
      await tools.adjust('',{id:value,value:Number(detail)});
     if(!receipt)throw Error('That control is no longer available. Please try again.');
    }else{
     subject='layout';receipt=layout.preview(actions);
    }
    turn.actions=actions;
    turn.outcome=op==='example'||op==='adjust'?'Tool opened or adjusted. Check current tool state.':receipt;
    const hint=receipt.indexOf('\n\nSay “keep it”');
    return reply+'\n\n'+(hint<0?receipt:'Preview ready.'+receipt.slice(hint+1));
   }
  }
  // Hosts may suggest a local preview in the same limited vocabulary as
  // typed requests. Never feed model text back into the command dispatcher.
  if(!modern&&!proposal&&typeof result.preview==='string'&&result.preview.length<=120){
   const preview=result.preview.trim();
   const local=layout.tryText(preview);
   if(local){subject='layout';return local}
   const title=exampleFor(preview.toLowerCase());
   if(tools&&title){subject='tool';return tools.openExample(title,preview)}
  }
  if(!proposal)return reply;
  if(!tools||!config.coding||config.personalTools!==1)return reply+'\nBuilding new tools isn’t available right now.';
  const request=proposal.trim();
  if(!request)return reply;
  const revise=modern?result.revise:!!current;
  if(revise&&!current)return 'Open the tool you want to revise and ask me again.';
  const stage=editor.read?.().survey;
  return confirm(reply+'\n\n'+(reply.includes(request)?'':request+'\n\n')+'Build this '+(revise?'as a revision of '+current.feature.title:'for your toolbar')+'? This uses one attempt.'+(revise?' The host and OpenAI will receive the current tool too.':''),async()=>{
   if(stage!==editor.read?.().survey)return 'The active stage changed. Ask again on this stage.';
   if(current!==tools.current)return 'The open tool changed. Ask again with the tool you want to edit open.';
   status('Building and checking your tool…');subject='tool';
   return tools.build(request,revise?current:null,status);
  });
 }
 return async text=>{
  turn={request:'Local editor command'};
  if(/^(?:undo|redo|discard|keep it|apply|cancel|yes|no|go ahead|preview|make it|build it|do it)[.!]?$/i.test(text))turn.request=text;
  try{
   const reply=await answer(text);
   if(turn&&!turn.outcome)turn.outcome=turn.proposal?'Awaiting build confirmation.':
    turn.reply?'Discussed.':'Handled locally. Current focus: '+subject+'.';
   return reply;
  }catch(error){
   if(turn){turn.failed=true;turn.outcome='Could not complete the requested action.'}
   throw error;
  }finally{
   if(turn){
    history.push(turn);
    if(history.length>100)history.splice(1,1);
   }
  }
 };
}

export function helper(editor){
 const open=document.createElement('button');
 open.id='contourWizard';open.textContent='✦  Contour Wizard';
 open.setAttribute('aria-controls','helper');open.setAttribute('aria-expanded','false');
 document.querySelector('footer').append(open);
 const welcome=wizardWelcome(open,()=>toggle(true));
 const root=document.createElement('aside');
 root.hidden=true;root.id='helper';root.setAttribute('aria-label','Contour Wizard');
 root.innerHTML=`<div class="helper-head"><strong>✦ Contour Wizard</strong>
 <button id="helperClose" aria-label="Close chat">×</button></div>
 <div id="helperChat" role="log" aria-label="Conversation"></div>
 <div id="helperNote" role="status"></div>
 <form id="helperForm">
 <textarea id="helperPrompt" aria-label="Message Contour Wizard" rows="1" maxlength="3000" required placeholder="Ask for a change…"></textarea>
 <button id="helperSend" aria-label="Send message" type="submit" disabled>↑</button>
 </form><small>Chat and control settings go to the host and OpenAI. Your road stays here.</small>`;
 document.querySelector('main').append(root);
 const workflow=workflowTools(root),layout=editorLayout(editor,workflow),chat=conversation($('helperChat'),editor);
 const prompt=$('helperPrompt'),send=$('helperSend');
 const status=text=>$('helperNote').textContent=text;
 let tools,busy=false;
 const loaded=import('./feature_engine.js').then(({default:bundle})=>{
  tools=wizard(editor,bundle);return tools;
 }).catch(()=>null);
 const answer=assistantSession(editor,layout,workflow,chat,status,()=>loaded);
 chat.say(greeting);
 function toggle(show){
  if(show)welcome.hide();else workflow.stop();
  root.hidden=!show;open.setAttribute('aria-expanded',String(show));
  (show?prompt:open).focus({preventScroll:true});
 }
 open.onclick=()=>root.classList.contains('pointing')?workflow.stop():toggle(root.hidden);
 $('helperClose').onclick=()=>toggle(false);
 document.addEventListener('keydown',e=>{
  if(!e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.repeat||e.isComposing||
     !/^Digit[1-9]$/.test(e.code)||e.target?.isContentEditable||/INPUT|TEXTAREA|SELECT/.test(e.target?.tagName)||
     document.querySelector('dialog[open]')||!editor.read().survey||busy)return;
  if(tools?.shortcut(e.code.slice(-1)))e.preventDefault();
 });
 prompt.oninput=()=>{
  prompt.style.height='auto';prompt.style.height=Math.min(132,prompt.scrollHeight)+'px';
  send.disabled=busy||!prompt.value.trim();
 };
 root.onkeydown=e=>{
  e.stopPropagation();
  if(e.key==='Escape'){e.preventDefault();toggle(false)}
  if(e.key==='Enter'&&e.target===prompt&&!e.shiftKey&&!e.isComposing){
   e.preventDefault();$('helperForm').requestSubmit();
  }
 };
 $('helperForm').onsubmit=async e=>{
  e.preventDefault();
  const text=prompt.value.trim();
  if(busy||!text)return;
  busy=true;prompt.value='';prompt.oninput();prompt.focus();
  if(/contour-tool\/|["']source["']\s*:/.test(text)){
   chat.say('Say “import a tool” and choose the shared file.');busy=false;prompt.oninput();return;
  }
  chat.ask(text);
  try{const reply=await answer(text);if(reply)chat.say(reply)}
  catch(error){chat.say(error.message||'I couldn’t complete this change. Please try again.')}
  finally{busy=false;status('');prompt.oninput()}
 };
 return {welcome:welcome.show,refresh(){layout.refresh();tools?.refresh()},draw(view){tools?.draw(view)},zoom:layout.zoom};
}
