import {cornerIntent} from './road_corner.js';
import {focusedCorner,asksForBrief,resumeBrief,briefSummary,noteRequest} from './road_memory.js';
import {roadStore} from './road_store.js';
import {experimentPanel} from './wizard_trials.js';
import {imageTray} from './wizard_images.js';
import {checkActions} from './workspace_actions.js';
import {workflowTools,workflowRequest,workflowQuestion} from './wizard_workflow.js';
import {quickPlan,terrainRequest} from './road_wizard.js';
import {fileGuidance} from './survey_wizard.js';
import {conversation,roadEditRequest} from './wizard_chat.js';
import {editorLayout} from './wizard_layout.js';
import {wizard} from './wizard.js';
import {wizardWelcome} from './wizard_welcome.js';
import {guidanceFor} from './wizard_brief.js';

const $=id=>document.getElementById(id);
const greeting='What are you building? I can check the terrain around tight turns, help shape a Free Draw road or try a different planting pattern.';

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
 let pending,subject='layout',topic,lastTool,turn;
 const history=[];
 let focus,activeKey,brief,memoryWrite=Promise.resolve();
 const key=()=>JSON.stringify(editor.memoryScope?.());
 function sync(){
  const next=key();
  if(activeKey===next)return false;
  const changed=activeKey!==undefined;
  activeKey=next;focus=undefined;
  history.length=0;pending=topic=turn=brief=null;subject='layout';
  if(changed){chat.clear();chat.say?.(greeting)}
  return changed;
 }
 const confirm=(message,accept)=>{pending=accept;return message};
 async function reviewVerge(tools){
  if(tools?.pending||editor.trials?.active)return 'Apply or discard your current preview first.';
  if(editor.read?.().survey?.stage?.source?.kind!=='contour-sketch/1')
   return 'I can reshape the ground beside a Free Draw road. On a measured road I can help inspect the bend, but I can’t regenerate its surveyed ground here.';
  status('Comparing both verges with a fresh copy of this road…');
  const {report:{changed,before,after,transfer},create}=await editor.reviewVerge();
  if(!changed)return turn.reply='This road already has the current verge shape. Where do you see the ridge? A distance or a picture of the bend would help me narrow it down.';
  const step=before.max_step_m>after.max_step_m?
   'The biggest step in verge width drops from '+before.max_step_m+' m to '+after.max_step_m+' m. ':'';
  const grade=before.gap_angle>after.gap_angle?
   'Between nearby bends, the steepest estimated join drops from '+before.gap_angle+'° to '+after.gap_angle+'°. ':'';
  const caution=after.gap_angle>45?'Some banks will still be steep because the roads are close together at different heights. ':'';
  const scenery=transfer?'The copy would keep '+transfer.kept.toLocaleString()+' placements and skip '+transfer.skipped.toLocaleString()+' that no longer fit. ':'';
  turn.reply='I checked both sides. The biggest width change is on the '+before.side+' near '+before.station_m+' m. '+
   step+grade+caution+'The driving lane matches exactly. '+scenery+'Your original stays available.';
  turn.outcome='Compared verge meshes. Waiting for approval to create a copy.';
  chat.offer?.('Create smoothed copy');
  return confirm(turn.reply,async()=>{
   if(tools?.pending||editor.trials?.active)return 'Finish your current preview and check the bends again.';
   status('Fitting the terrain and checking your scenery…');
   return turn.outcome=await create();
  });
 }
 async function answer(text,images){
  const s=images.length?'':text.trim().toLowerCase().replace(/[.!?]+$/,'');
  const owner=activeKey;
  if(/\b(?:gpx|geotiff|lidar (?:files?|data|import|survey|tiles?)|(?:las|laz) (?:file|cloud)|bare earth|point cloud)\b/.test(s)&&
     /\b(?:file|download|import|load|open|help|error|guide|failed|only have|won't|can't|convert|missing|wrong|problem|export|need)\b/.test(s)&&
     !/\b(?:button|panel|feature|tool|build|generate|write a|script)\b/.test(s)){
   turn=null;
   return 'Go to **New Track → LiDAR survey → Ask about files** for a local check. '+fileGuidance(text);
  }
  const tools=await getTools();
  if(key()!==owner)return;
  const scope=editor.memoryScope?.();
  const intent=s&&editor.previewRoad&&editor.read?.().survey?.stage?.source?.kind==='contour-sketch/1'&&
   !tools?.pending&&!editor.trials?.active&&cornerIntent(text,focus);
  const sketchText=intent&&!intent.reply&&!intent.scale&&!intent.repeat&&
    (intent.ask||Object.keys(intent.goal??{}).length)&&(intent.ref&&!intent.excluded?.length&&!focusedCorner(text)?
   'Turn '+intent.ref+', '+text:text);
  if(scope&&editor.memoryRpc){
   const store=await roadStore(editor.memoryRpc,scope).catch(error=>{
    status('Could not read this road’s brief. '+error.message);
    return null;
   });
   if(key()!==owner)return;
   if(!store&&(s==='forget this road'||noteRequest(text)))throw Error('Could not read this road’s brief. Please reopen it.');
   if(s==='forget this road'){
    memoryWrite=store.clear();await memoryWrite;focus=undefined;brief=null;history.length=0;pending=topic=turn=null;
    chat.clear();return 'Wizard memory cleared for this road.';
   }
   const note=!images.length&&noteRequest(text,store?.brief?.userPreferences,focus);
   focus=images.length?undefined:focusedCorner(note?.preference??text)??(note?.reply?focus:undefined);
   if(note?.reply)return note.reply;
   const {preference,replaceNote}=note||{};
   if(preference){
    pending=null;chat.dismiss?.();
    memoryWrite=store.note(preference,replaceNote);await memoryWrite;turn=null;
    if(sketchText&&key()===owner&&chat.road){
     chat.road(sketchText,history.slice(-4),note.confirmation??'I saved that preference. Preview the road before applying any changes.');
     return;
    }
    return note.confirmation??(replaceNote===undefined?'Saved':'Updated')+' for this '+(scope.draft?'draft':'stage')+' — “'+preference+'”';
   }
   brief=store?.brief;
   if(asksForBrief(s)){
    turn=null;return briefSummary(brief);
   }
  }
  if(tools?.current!==lastTool){subject=tools?.current?'tool':'layout';lastTool=tools?.current}
  if(/^(?:start over|new chat|clear chat)[.!?]*$/i.test(text.trim())){
   editor.trials?.close();pending=topic=null;history.length=0;turn=null;chat.clear();return greeting;
  }
  if(/\b(?:new|different|another|separate|unrelated) (?:issue|problem|topic|question)\b/i.test(text)){
   pending=topic=null;history.length=0;
  }
  if(/^(?:quota|allowance|(?:check|request more|more) attempts)$|\b(?:one attempt|attempts? (?:left|remaining)|how many attempts|build (?:quota|allowance))\b/.test(s)){
   turn.request=text;
   turn.reply=/\b(?:uses?|using|used|stating|said|says)\b/.test(s)?
    'That wording is outdated. You can keep experimenting. There’s no personal counter to use up, and a build confirmation just asks whether to start making a tool.':
    'There’s no daily personal limit on chatting or building tools. Confirming a build starts generation. The shared service can still be busy or offline.';
   turn.outcome=pending?'Still waiting for confirmation.':'Answered locally.';
   return turn.reply+(pending?' Your last proposal is still waiting for a yes or no.':'');
  }
  const uploadProblem=/\b(?:can(?:not|['’]?t)|unable to) (?:submit|attach|upload|send|paste|share) (?:a |any |my )?(?:screenshots?|photos?|images?|pictures?)\b/.test(s);
  const screen=/^(?:can you|can u) see (?:my screen|my (?:current )?view|what i(?:’|')?m (?:looking at|seeing))(?: in (?:the )?(?:driver view|plan))?(?: right now)?$/.test(s);
  if(uploadProblem||screen||/^(?:can|how (?:do|can)) i (?:submit|attach|upload|send|paste|share) (?:a |some |my )?(?:screenshots?|photos?|pictures?|images?)(?: here| through here| in (?:this )?chat)?$/.test(s)){
   const config=await editor.request('status',{}).catch(()=>({}));
   turn.request=text;
   if(!(config.chat&&config.workspace===2&&config.images===1)){
    turn.reply=(screen?'I can’t watch your screen. ':'')+'This connection doesn’t support sending pictures right now. You can still describe what you see.';
   }else if(uploadProblem){
    turn.reply='Try Share view beside Attach. It takes a snapshot inside Contour. If there’s no thumbnail, wait for the view to finish loading or paste a smaller screenshot. Attach accepts PNG, JPEG and WebP up to 20 MB each. If that still fails, tell me what happens when you click the button.';
   }else if(screen){
    turn.reply='I can’t watch your screen. Choose Share view to capture the current view, check the thumbnail, then press Send. I’ll see only that moment.';
   }else{
    turn.reply='Yes. Use Attach or paste up to two pictures into the message. Share view captures Plan or Driver. Check the thumbnails before you press Send.';
   }
   turn.outcome=pending?'Still waiting for confirmation.':'Answered locally.';
   return turn.reply;
  }
  if(pending){
   const accept=pending;pending=null;
   turn.dismissed=true;
   if(/^(yes|yes please|ok|okay|sure|go ahead|do it|build it|make it|try it|send it|yes,? do it)$/.test(s)){
    delete turn.dismissed;
    turn.outcome='User confirmed. Check current tool state for results.';
    return accept();
   }
   if(/^(no|no thanks|cancel|never mind|nevermind)$/.test(s)){
    turn.outcome='User declined. Nothing was applied.';
    return 'Okay, I left things as they were.';
   }
  }
  if(s&&editor.reviewVerge&&terrainRequest(s)){
   turn.request=text;
   return reviewVerge(tools);
  }
  if(sketchText){
   turn.request=text;
   chat.road(sketchText,history.slice(-4));turn.outcome='Offered a sketch preview.';return;
  }
  if(s&&editor.previewRoad&&editor.read?.().survey?.stage?.source?.kind==='contour-sketch/1'&&
     quickPlan(text,{mode:'plan',sketchEdits:1})&&!tools?.pending&&!editor.trials?.active){
   turn.request=text;
   chat.road(text,history.slice(-4));turn.outcome='Offered a sketch preview.';return;
  }
  // Navigation is local. Only a direct request can open a modal, never
  // a planner reply, a quoted example or a generated tool.
  const launch=s.match(/^(?:can you |please )?(?:open|launch|start) (?:the )?(free draw|new sketch|edit sketch|bank in 3d|sketch tilt|camber in 3d|3d camber(?: editor)?|3d bank(?: editor)?)$/);
  if(launch&&editor.openRoadEditor){
   const target={'free draw':'new','new sketch':'new','edit sketch':'plan','bank in 3d':'tilt','sketch tilt':'tilt'}[launch[1]]||'camber';
   turn.request=text;
   turn.outcome=await editor.openRoadEditor(target);
   return turn.outcome;
  }
  if(s&&editor.trials&&!tools?.pending){
   const trial=editor.trials.command(s);
   if(trial!==undefined){
    turn.request=text;turn.outcome=trial;
    return trial;
   }
  }
  if(editor.trials?.active&&/^(?:apply|save|keep|discard|cancel|undo|redo)\b/.test(s))
   return 'An experiment is open. Choose Apply or Revert first. Saving your painting is a separate step.';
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
  if(!images.length&&text.startsWith('Contour/')){turn=null;subject='layout';return layout.tryText(text)}
  // Only confirmations and direct local management commands run before
  // planning. Broad phrase matching belongs to offline / older clients.
  status('Thinking…');
  const config=await editor.request('status',{}).catch(()=>({}));
  if(images.length&&!(config.chat&&config.workspace===2&&config.images===1))
   throw Error('This connection can’t accept images. Your attachments are still here. Try again later or remove them to send text.');
  if(config.chat&&config.workspace===2){
   if(key()!==owner)return;
   const current=tools?.current;
   const experiment=editor.experiment?.();
   const survey=editor.read?.().survey;
   const state=snapshot(tools,config);
   if(images.length)turn.images=images.length;
   const changed=()=>key()!==owner||survey!==editor.read?.().survey||current!==tools?.current||
    JSON.stringify(state)!==JSON.stringify(snapshot(tools,config));
   const contextState=brief?{...state,roadBrief:brief}:state;
   const context=workspaceContext(turn.dismissed?{...contextState,previousConfirmation:'Dismissed. No action taken.'}:contextState,history);
   turn.request=text;
   let result;
   const waiting=setTimeout(()=>status('Still working on your question. You can keep looking around.'),6500);
   try{result=await editor.request('plan',{text,context,...(images.length?{images}:{})})}
   catch(error){
    if(images.length)throw error;
    if(!/offline|unavailable|couldn.t finish planning/i.test(error.message))throw error;
    turn.failed=true;
    if(changed())return 'The active editor changed. Please ask again.';
    const answer=await local(text,s,tools);
    return answer?'I used the offline controls.\n\n'+answer:'I couldn’t reach the planner. Your editor is unchanged. Please try again.';
   }
   finally{clearTimeout(waiting)}
   if(key()!==owner)return;
   if(changed()){
    if(result.intent==='discuss'&&!result.actions?.length&&!result.proposal&&typeof result.reply==='string'){
     turn.outcome='Answered for the previous view. No action taken.';
     turn.reply=result.reply;
     return result.reply+'\n\nThis refers to the view you had open when you asked.';
    }
    turn.failed=true;turn.outcome='Editor changed. No action taken.';
    return 'The active editor changed while I was thinking. I left it as it is. Please ask again.';
   }
   return planned(result,tools,config,current,true,experiment);
  }
  const answer=await local(text,s,tools);
  if(answer!==undefined)return answer;
  if(config.coding&&config.personalTools===1&&!config.chat&&tools&&text.length<=480){
   const target=tools.current;
   return confirm('Online chat is unavailable. Send this request'+(target?' and the open tool':'')+' to build a tool?',()=>{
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
  if(roadEditRequest(text)&&!/^add (?:an? )?elevation (?:profile|chart)/i.test(text)){chat.road(text,history.slice(-4));return}
  const change=layout.tryText(text.replace(/[.!?]+$/,''));
  if(change){subject='layout';return change}
  if(topic)return workflowQuestion(topic,!$('editRoad').hidden)+' Say “show me” or “redesign it”.';
  if(/^(yes|ok|okay|no|do it|go ahead)$/.test(s))return tools?.pending?'Say “apply” to make the previewed change or “discard” to clear it.':'What would you like to do?';
 }
 function snapshot(tools,config){
  const here=editor.read?.();
  const experiment=editor.experiment?.();
  return {mode:here?.mode,imageSharing:config.images===1,experiments:experiment?{gravelWidth:experiment.width??'off',
    ...(editor.trials?{trials:editor.trials.describe(),version:experiment.version}:{})}:null,freeDraw:here?.survey?.stage?.source?.kind==='contour-sketch/1',
   ...(here?.survey&&editor.reviewVerge?{vergeReview:1,positionM:Math.round(here.station),lengthM:Math.round(here.survey.stage.length),
    widthM:here.survey.at?.(here.station)?.[3]}:{}),
   activeBrush:here?.tool,layout:layout.describe?.(),workflow:workflow.describe?.(),
   tool:tools?.describe?.()||null,personalTools:!!tools,subject};
 }
 async function planned(result,tools,config,current,modern,experiment){
  if(result.guide)return tools?tools.guide(result.guide):guidanceFor(result.guide,editor)?.[1];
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
    if(editor.trials&&(op==='autofill'||op==='gravelWidth')){
     if(tools?.pending)return 'Apply or discard the other painting preview first.';
     if(!experiment?.current())return 'The painting changed. Ask again on the current view.';
     const receipt=op==='autofill'?editor.trials.start(value,detail?Number(detail):undefined):editor.trials.start(op,value==='off'?-.5:Number(value));
     turn.actions=actions;turn.outcome=receipt;
     return reply+'\n\n'+receipt;
    }
    if(op==='gravelWidth'){
     if(!experiment)throw Error('Open an editable painting and finish the current edit first.');
     const width=value==='off'?null:Number(value);
     const label=n=>n===null?'off':n+' m per side';
     if(width===experiment.width)return 'Your extra gravel width is already '+label(width)+'.';
     const question='Change extra gravel from '+label(experiment.width)+' to '+label(width)+'? This changes the visual verge only. Your draft stays unsaved.';
     turn.outcome=question;
     chat.offer?.('Try width');
     return confirm(reply+'\n\n'+question,()=>{
      const receipt=experiment.apply(width);
      turn.outcome=receipt;
      return receipt;
     });
    }
    if(op==='locate'){
     const request={target:value==='roadBack'?'editRoad':value,back:value==='roadBack',flow:false};
     if(request.target==='editRoad'&&$('editRoad').hidden)return 'Edit sketch is available on Free Draw stages.';
     topic=request;workflow.show(request);receipt='I pointed to the control.';
    }else if(op==='workflow'){
     subject='workflow';receipt=workflow.configure(value,detail);
    }else if(op==='editRoute'){
     if(value==='verges'&&editor.reviewVerge)return reviewVerge(tools);
     chat.road(turn.request,history.slice(-4));turn.outcome='Offered the route editor.';return;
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
  const question='Build this '+(revise?'as a revision of the open tool':'for your toolbar')+'?'+(revise?' The host and OpenAI will receive the current tool too.':'');
  turn.outcome='Awaiting confirmation. '+question;
  chat.offer?.(revise?'Build revision':'Build tool',reply.includes(request)?'':request);
  return confirm(reply+'\n\n'+question,async()=>{
   if(stage!==editor.read?.().survey)return 'The active stage changed. Ask again on this stage.';
   if(current!==tools.current)return 'The open tool changed. Ask again with the tool you want to edit open.';
   status('Building and checking your tool…');subject='tool';
   return tools.build(request,revise?current:null,status);
  });
 }
 const respond=async (text,images=[])=>{
  sync();
  turn={request:'Local editor command'};
  if(/^(?:undo|redo|discard|keep it|apply|cancel|yes|no|go ahead|preview|make it|build it|do it)[.!]?$/i.test(text))turn.request=text;
  try{
   const reply=await answer(text,images);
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
 respond.flushMemory=()=>memoryWrite.catch(()=>{});
 respond.sync=sync;
 respond.dismiss=()=>{pending=null;chat.dismiss?.()};
 return respond;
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
 <button id="helperReset" type="button" title="Clear messages and images">New chat</button>
 <button id="helperClose" aria-label="Close chat">×</button></div>
 <div id="helperChat" role="log" aria-label="Conversation"></div>
 <div id="helperNote" role="status"></div>
 <div id="helperImages" hidden></div>
 <div id="helperMedia">
 <input type="file" id="helperFiles" hidden multiple accept="image/png,image/jpeg,image/webp">
 <button type="button" id="helperAttach" title="Attach or paste up to two pictures">＋ Attach</button>
 <button type="button" id="helperView" title="Preview a snapshot of the painting before sending">Share view</button>
 <button type="button" id="helperExperiments" aria-controls="wizardTrials" aria-expanded="false">Experiments</button>
 </div>
 <form id="helperForm">
 <textarea id="helperPrompt" aria-label="Message Contour Wizard" rows="1" maxlength="3000" placeholder="Ask about your stage…"></textarea>
 <button id="helperSend" aria-label="Send message" type="submit" disabled>↑</button>
 </form><small>Remember saves preferences locally. Send shares this road’s brief, chat, control settings and attached images with the host and OpenAI. Check pictures for private details.</small>`;
 document.querySelector('main').append(root);
 const workflow=workflowTools(root),layout=editorLayout(editor,workflow),chat=conversation($('helperChat'),editor);
 const prompt=$('helperPrompt'),send=$('helperSend');
 const status=text=>$('helperNote').textContent=text;
 let tools,busy=false;
 const loaded=import('./feature_engine.js').then(({default:bundle})=>{
  tools=wizard(editor,bundle);return tools;
 }).catch(()=>null);
 const answer=assistantSession(editor,layout,workflow,chat,status,()=>loaded);
 const trials=editor.trials=experimentPanel(root,editor,status,()=>busy||tools?.pending,answer.dismiss);
 chat.say(greeting);
 function toggle(show){
  if(show){welcome.hide()}else{workflow.stop();trials.close();status('')}
  root.hidden=!show;if(show)syncRoad();open.setAttribute('aria-expanded',String(show));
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
 const media=imageTray(root,editor,()=>prompt.oninput(),status);
 let introduction;
 function syncRoad(){
  if(answer.sync()){introduction=null;prompt.value='';media.clear();status('')}
  if(root.hidden||introduction)return;
  const scope=editor.memoryScope?.();
  if(!scope||!editor.memoryRpc)return;
  // A late read must never replace a conversation or a different draft's greeting.
  const token=introduction={};
  roadStore(editor.memoryRpc,scope).then(store=>{
   if(introduction!==token||JSON.stringify(editor.memoryScope?.())!==JSON.stringify(scope))return;
   const message=resumeBrief(store.brief,scope.draft?'draft':'stage');
   if(message){chat.clear();chat.say(message)}
  }).catch(()=>{if(introduction===token){introduction=null;status('Couldn’t load the saved brief. Reopen the Wizard to retry.')}});
 }
 prompt.oninput=()=>{
  prompt.style.height='auto';prompt.style.height=Math.min(132,prompt.scrollHeight)+'px';
  send.disabled=busy||media.loading||(!prompt.value.trim()&&!media.images.length);
 };
 root.onkeydown=e=>{
  e.stopPropagation();
  if(e.key==='Escape'){e.preventDefault();toggle(false)}
  if(e.key==='Enter'&&e.target===prompt&&!e.shiftKey&&!e.isComposing){
   e.preventDefault();$('helperForm').requestSubmit();
  }
 };
 $('helperReset').onclick=()=>submit('new chat');
 $('helperForm').onsubmit=e=>{e.preventDefault();submit()};
 async function submit(command){
  syncRoad();
  const owner=JSON.stringify(editor.memoryScope?.());
  const images=command?[]:media.images;
  const text=command||prompt.value.trim()||(images.length?'What do you notice in this view?':'');
  if(busy||media.loading||!text)return;
  introduction=true;
  busy=true;if(!command||command==='new chat')prompt.value='';prompt.oninput();prompt.focus();
  if(/contour-tool\/|["']source["']\s*:/.test(text)){
   chat.say('Say “import a tool” and choose the shared file.');busy=false;prompt.oninput();return;
  }
  media.lock(true);$('helperReset').disabled=true;chat.ask(text,images);
  try{
   const reply=await answer(text,images);
   if(owner!==JSON.stringify(editor.memoryScope?.()))return;
   if(root.hidden)trials.close();
   if(!command||command==='new chat')media.clear();
   if(reply)chat.say(reply,submit);
  }catch(error){
   if(owner!==JSON.stringify(editor.memoryScope?.()))return;
   if(images.length&&!prompt.value)prompt.value=text;
   chat.say(error.message||'I couldn’t complete this change. Please try again.');
  }finally{busy=false;$('helperReset').disabled=false;status('');media.lock(false)}
 };
 return {trials,syncRoad,flushMemory:answer.flushMemory,welcome:welcome.show,refresh(){syncRoad();layout.refresh();tools?.refresh();trials.refresh()},draw(view){tools?.draw(view)},zoom:layout.zoom};
}
