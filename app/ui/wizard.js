import {checkFeature,checkResult,sample} from './feature_contract.js';
import {ideaGuide,reviewCheck} from './wizard_guidance.js';
import {workflowRequest,workflowQuestion} from './wizard_workflow.js';
import {conversation,localPlan,roadEditRequest} from './wizard_chat.js';
import {drawEdit,previewEdit,unchanged} from './wizard_paint.js';
import {library,toolApi,exportTool,importTool} from './wizard_library.js';

const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function fingerprint(feature){
 const bytes=new TextEncoder().encode(JSON.stringify(feature));
 const hash=await crypto.subtle.digest('SHA-256',bytes);
 return [...new Uint8Array(hash)].map(x=>x.toString(16).padStart(2,'0')).join('');
}

// Only plain text, fixed elements and trusted event handlers reach the editor.
function render(item,act){
 if(typeof item==='string')return document.createTextNode(item);
 const {tag,props:p,children}=item;
 const el=document.createElement(tag==='row'?'div':tag==='plot'?'canvas':tag);
 if(tag==='plot'){
  const a=p.points,low=Math.min(...a),span=Math.max(...a)-low||1;
  el.width=600;el.height=132;
  const c=el.getContext('2d');
  c.beginPath();a.forEach((n,i)=>c.lineTo(i*600/Math.max(1,a.length-1),123-114*(n-low)/span));
  c.strokeStyle='#ffca56';c.lineWidth=4;c.stroke();return el;
 }
 if(tag==='row')el.className='featureRow';
 if(tag==='input'){
  el.type=p.range?'range':'number';
  for(const k of ['min','max','step','value'])el[k]=p[k];
  el.setAttribute('aria-label',p.id);
  el.onchange=()=>{if(el.checkValidity()&&Number.isFinite(el.valueAsNumber))act({id:p.id,value:el.valueAsNumber})};
  return el;
 }
 if(tag==='button'){
  el.type='button';el.onclick=()=>act({id:p.id,value:null});
 }
 el.append(...children.map(child=>render(child,act)));
 return el;
}

export function wizard(root,editor,engine){
 root.innerHTML=`
  <p id="featureIntro">Choose a scenery asset in Plan. Try a tool below or ask for one like “Place the selected tree every 15 m along the next bend.” Review the map before applying.</p>
  <div id="featureConnection" role="status"><span></span><button id="featureRetry">Retry</button></div>
  <section id="featureLibrary" hidden><strong>My tools</strong><div id="featureSaved"></div></section>
  <details id="featureImport">
   <summary>Try a shared tool</summary>
   <p>Review the code first. A tool can read local samples, mark the map, navigate and propose painting edits. Apply is always separate.</p>
   <textarea id="featurePackage" maxlength="65536" aria-label="Shared tool code" placeholder="Paste a Contour tool here"></textarea>
   <button id="featureLoad">Try locally</button>
  </details>
  <section id="featureHelp">
   <div><strong>Help wanted</strong><small id="featureContext"></small></div>
   <div id="featureOptions"></div>
  </section>
  <div id="featureChat" role="log" aria-label="Idea conversation"></div>
  <div id="featureChoices" hidden></div>
  <div role="status" id="featureStatus"></div>
  <div id="featureGuide" role="status" hidden></div>
  <form id="featureForm">
   <label for="featurePrompt" id="featureQuestion">What would make this easier?</label>
   <textarea id="featurePrompt" rows="2" maxlength="480" required placeholder="Find long straights where I could put a camera. Let me jump to each one."></textarea>
   <div class="helper-row"><button type="submit" class="primary" id="featureSendChat">Send</button>
    <button type="button" id="featureClear" hidden>Start over</button></div>
   <p id="featurePrivacy"></p>
  </form>
  <section id="featurePlan" hidden>
   <label for="featureBrief">Build brief</label>
   <textarea id="featureBrief" rows="3" maxlength="480"></textarea>
   <button type="button" class="primary" id="featureMake">Build my idea</button>
  </section>
  <div id="featureLive" hidden>
   <div class="helper-row"><strong id="featureName"></strong><button id="featureBack">Undo change</button><button id="featureRedo">Redo</button></div>
   <div id="featureOutput"></div>
   <section id="featurePainting" hidden>
    <strong>Review painting edit</strong>
    <p id="featureSummary" role="status"></p>
    <div class="helper-row"><button class="primary" id="featureApply">Apply</button><button id="featureDiscard">Discard</button></div>
    <small>One undo step. Save the painting manually.</small>
   </section>
   <button id="featureSettings" hidden>Remember these settings</button>
   <button id="featureKeep">Keep for me</button>
   <button id="featureShare">Send for review</button>
   <div id="featureReview" hidden>
    <strong>Share this version publicly?</strong>
    <p>The team will see the generated code on GitHub. Your track stays local. Check the code for personal details before sharing.</p>
    <details><summary>View what will be shared</summary><pre id="featureSource"></pre></details>
    <div class="wizardCheck" id="featureCheck"></div>
    <div class="helper-row"><button class="primary" id="featureSend">Yes, send it</button><button id="featureCancel">Cancel</button></div>
   </div>
  </div>
  <button id="featurePersonal" hidden>Change the editor in chat</button>
  <div id="featureExamples"><small>TRY A FINISHED IDEA</small><div id="featureGallery"></div></div>
  <details><summary>Preview engine credits</summary><pre id="featureLicense"></pre></details>`;
 const get=name=>root.querySelector('#feature'+name);
 const note=text=>{get('Status').textContent=text};
 const prompt=get('Prompt'),output=get('Output');
 const chat=conversation(get('Chat'),editor),brief=get('Brief');
 const choices=get('Choices');
 let repairEntry=null;
 let lastIdea='';
 get('Personal').onclick=()=>editor.openLab(prompt.value.trim()||brief.value.trim()||lastIdea);
 let workflowTopic;
 function clearChoices(){choices.hidden=true;choices.replaceChildren();workflowTopic=null}
 function resetChat(){repairEntry=null;lastIdea='';clearChoices();editor.workflow?.cancel();chat.clear();brief.value='';prompt.value='';guide.clear()}
 const guide=ideaGuide(root,editor),review=reviewCheck(get('Check'),get('Send'));
 let active=false,config={},busy=false,job=0,worker,timeout,timer,survey,road,station,paintCount;
 let current=null,marks=[],ready=false,running=false;
 const history=[],future=[];
 let shelf,saved=[],painting=null,lastSerial,lastAsset;
 function discard(){
  painting=null;get('Painting').hidden=true;
 }
 get('Discard').onclick=()=>{discard();editor.redraw();note('Preview discarded.')};
 get('Apply').onclick=()=>{
  if(!active||!painting||busy||running||!ready)return;
  const plan=painting;
  discard();
  try{
   editor.commitPainting(plan);
   note('Applied to this painting. Undo to revert or save your draft to keep it.');
   run();
  }catch(error){note(error.message);editor.redraw()}
 };
 function reviewPainting(edit,event,context){
  try{
   if(!editor.paintingContext)throw Error('Open the desktop editor to preview painting changes.');
   if(context.blocked)throw Error('Switch to Plan, show painted objects and finish other edits before previewing.');
   if(!unchanged(context,editor.paintingContext()))throw Error('The painting changed. Preview again.');
   painting=previewEdit(context,edit,event);
   const {kind,points,skipped}=painting;
   const verb=kind==='place'?'Add':'Remove';
   const label=verb+' '+points.length+' × '+context.asset.name;
   get('Summary').textContent=label+' on '+context.survey.stage.name+'. '+(kind==='place'?'Green +':'Red ×')+' in Plan.'+
    (skipped?' Skipped '+skipped+' unavailable or protected spots.':'');
   get('Apply').textContent='Apply · '+verb+' '+points.length;
   get('Painting').hidden=false;
   get('Painting').scrollIntoView({block:'nearest'});
   note('');
  }catch(error){note(error.message);get('Status').scrollIntoView({block:'nearest'})}
 }
 function openSaved(entry){
  resetChat();
  note('Saved on this device.');
  select({feature:entry.feature,state:{...entry.settings},saved:true,entry});
 }
 // Save only explicit numeric control values that match the tool's state.
 // Arbitrary runtime state, coordinates and the road sample stay out of the shelf.
 function settings(){
  return Object.fromEntries([...output.querySelectorAll('input')].flatMap(input=>{
   const key=input.getAttribute('aria-label'),value=input.valueAsNumber;
   return current?.state?.[key]===value?[[key,value]]:[];
  }));
 }
 get('Settings').onclick=()=>{
  if(!current?.saved||!ready||busy)return;
  try{
   const values=settings();
   shelf.change(current.entry,'settings',values);
   current.entry.settings=values;
   refreshLibrary();note('Saved numeric controls on this device.');
  }catch(error){note(error.message)}
 };
 function refreshLibrary(){
  const list=get('Saved');
  list.replaceChildren();
  let rows;
  try{
   shelf=library(window.localStorage);
   rows=shelf.list();
   saved=rows.filter(r=>!r.broken).map(r=>r.feature);
  }catch{
   shelf=null;saved=[];list.textContent='My tools could not be read. Saved data was left in place.';return;
  }
  const incompatible=rows.filter(r=>r.api!==toolApi).length;
  list.textContent=rows.length? (rows.length-incompatible)+' compatible with tool API '+toolApi+
    (incompatible?' · '+incompatible+' unavailable':''):'';
  for(const entry of rows){
   const {feature}=entry;
   if(entry.broken){
    const warning=document.createElement('p');
    warning.textContent='A damaged tool was skipped. Its data is preserved.';
    list.append(warning);continue;
   }
   const box=document.createElement('div'),row=document.createElement('div');
   const manage=document.createElement('details'),summary=document.createElement('summary');
   row.className='helper-row';
   function button(parent,text,action){
    const b=document.createElement('button');b.textContent=text;b.type='button';
    b.onclick=()=>{try{action()}catch(error){note(error.message)}};
    parent.append(b);return b;
   }
   const compatible=entry.api===toolApi;
   const open=button(row,feature.title+(entry.shortcut?' · Alt + '+entry.shortcut:''),()=>openSaved(entry));
   open.disabled=!compatible||!entry.enabled;
   summary.textContent=!compatible?'Needs repair':entry.enabled?'Manage':'Disabled';
   manage.append(summary);
   const info=document.createElement('p');
   const collision=saved.filter(t=>t.title.toLowerCase()===feature.title.toLowerCase()).length>1;
   info.textContent=(collision?'Another tool has this name. Review both before choosing one. ':'')+
    'API '+entry.api+' · '+entry.history.length+' previous versions. '+entry.goal;
   manage.append(info);
   function change(action){
    shelf.change(entry,action);refreshLibrary();controls();note('My tools updated.');
   }
   if(compatible){
    const label=document.createElement('label'),binding=document.createElement('select');
    label.textContent='Shortcut ';
    binding.add(new Option('None',''));
    for(let i=1;i<=9;i++)binding.add(new Option('Alt + '+i,String(i)));
    binding.value=entry.shortcut||'';
    binding.onchange=()=>{
     try{
      shelf.change(entry,'shortcut',binding.value);refreshLibrary();controls();note('Shortcut updated.');
     }catch(error){binding.value=entry.shortcut||'';info.textContent=error.message}
    };
    label.append(binding);manage.append(label);
    button(manage,entry.enabled?'Disable':'Enable',()=>change('toggle'));
   }
   if(entry.history.length)button(manage,'Revert',()=>change('revert'));
   button(manage,'Refine or repair',()=>{
    if(config.personalTools!==1)return note('Reconnect to an updated sponsor to repair saved tools.');
    resetChat();repairEntry=entry;
    brief.value=('Adapt this tool to the current personal tools API. Preserve its purpose and controls. '+entry.goal).slice(0,480);
    chat.remember(brief.value);
    chat.say('Review the brief for '+feature.title+'. Building sends this brief and saved code to the host and OpenAI. Try the new version before replacing the old one.');
    note('');controls();brief.focus();
   });
   const remove=button(manage,'Remove',()=>{
    if(remove.textContent==='Confirm removal')change('remove');
    else remove.textContent='Confirm removal';
   });
   remove.onblur=()=>remove.textContent='Remove';
   {
    const code=document.createElement('textarea');
    code.hidden=true;code.readOnly=true;code.setAttribute('aria-label','Portable tool code');
    button(manage,compatible?'Show code to share':'Inspect source',()=>{
     code.value=compatible?exportTool(feature):feature.source;
     code.hidden=false;code.select();
     note('Check the source for personal details before copying. This excludes settings, briefs and road data.');
    });
    manage.append(code);
   }
   box.append(row,manage);list.append(box);
  }
 }
 refreshLibrary();
 get('Load').onclick=()=>{
  try{
   const feature=importTool(get('Package').value);
   resetChat();get('Import').open=false;
   note('Shared tool running locally. Check the result before keeping it.');
   select({feature,state:{},imported:true});
  }catch{note('Invalid or incompatible shared tool. Check the complete code and version.')}
 };
 get('Retry').onclick=()=>editor.refreshConnection();
 get('Keep').onclick=()=>{
  if(!ready||busy||!current||!shelf)return;
  try{
   shelf.keep(current.feature,current.goal,current.replace,settings());
   if(current.replace){
    repairEntry=shelf.list().find(row=>row.id===current.replace.id);
    current.replace=repairEntry;
   }
   refreshLibrary();controls();
   note('Saved in My tools on this device. The tool will reopen with fresh road data.');
  }catch(error){note(error.message)}
 };
 get('License').textContent=engine.license;
 function controls(){
  get('Live').hidden=!current;
  get('Apply').disabled=busy||running||!ready;
  get('Personal').hidden=!!repairEntry||!config.experimental||busy||!choices.hidden;
  get('Connection').querySelector('span').textContent=config.checking?'Checking availability…':config.coding?
   config.personalTools===1?'Sponsored by Contour · Personal tools online':'Older host · Generate analysis only':'AI is offline. Try saved tools, examples or Quick tweaks.';
  get('Retry').hidden=!!config.coding||!!config.checking;
  get('Library').hidden=!get('Saved').textContent||!!current||busy||!!repairEntry;
  get('Import').hidden=!!current||busy||chat.active;
  get('Settings').hidden=!current?.saved||!ready||!Object.keys(settings()).length;
  get('Keep').hidden=!shelf||!current||!!current.saved;
  const kept=current&&saved.some(item=>shelf?.same(item,current.feature))&&
   !(current.replace?.api!==toolApi&&current.replace&&shelf?.same(current.replace.feature,current.feature));
  get('Keep').disabled=busy||!ready||!!kept;
  get('Keep').textContent=kept?'✓ Saved in My tools':current?.replace?'Replace saved version':'Keep for me';
  get('SendChat').disabled=busy||!config.coding;
  get('Plan').hidden=!brief.value||!!current?.saved;
  brief.disabled=busy;
  get('Make').disabled=busy||!config.coding||!!current?.saved||!!prompt.value.trim();
  get('SendChat').hidden=prompt.hidden=get('Question').hidden=get('Privacy').hidden=!!current?.saved||(!busy&&!config.coding);
  get('Clear').textContent=current?.saved?'Back to My tools':'Start over';
  get('Make').textContent=busy?'Working…':current?.id?'Update my idea':current?'Make my version':'Build my idea';
  get('Clear').hidden=!current&&!busy&&!chat.active;
  get('Back').hidden=!history.length||busy;
  get('Redo').hidden=!future.length||busy;
  get('Share').hidden=!!repairEntry||!!current?.imported||!current?.id||!config.submit||!!current?.sent;
  get('Share').disabled=busy||!ready;
  get('Send').disabled=busy||!ready||!review.evidence();
  get('Help').hidden=!!current||busy||chat.active||!config.coding;
  get('Question').textContent=chat.active?'Your reply':current?'What would you change?':'What would make this easier?';
  guide.refresh();
  get('Examples').hidden=!!current||busy||chat.active;
  prompt.disabled=busy||!config.coding;
  prompt.maxLength=config.chat?3000:480;
  prompt.placeholder=chat.active?'Add a detail or ask a question…':current?'What would you change about this version?':'Find long straights where I could put a camera. Let me jump to each one.';
  get('Privacy').textContent=config.coding?
   (config.chat?'Chat and the brief go to the host and OpenAI. ':'Local planning. ')+
   'Build sends the brief and prior code. Keeping a tool stores its brief locally.':
   'No build attempts are used while offline.';
  if(current)get('Name').textContent=current.feature.title;
 }
 function stop(){
  if(painting)editor.redraw();
  discard();clearTimeout(timeout);clearTimeout(timer);
  worker?.terminate();worker=null;running=false;
 }
 function fail(message){
  stop();ready=false;marks=[];output.inert=true;
  get('Review').hidden=true;note(message);controls();editor.redraw();
 }
 function run(event=null){
  if(!active||!current||running)return;
  stop();
  const here=editor.read();
  if(!here.survey)return fail('Open a road to try this feature.');
  try{
   if(survey!==here.survey){
    survey=here.survey;road=sample(survey);
    for(const version of [...history,current,...future])version.state={...version.entry?.settings};
   }
   const context=editor.paintingContext?.();
   lastSerial=context?.serial;lastAsset=context?.asset;
   station=here.station;
   const placements=editor.placements();
   paintCount=placements.length;
   const objects=placements.slice(-500).map(({x,y,angle,scale,asset,id})=>({
    x,y,angle,scale,selectedAsset:!!context&&asset===context.asset?.path&&typeof id==='string'&&!id.startsWith('event-')
   }));
   const input={road,station,objects,painted:paintCount,length:survey.stage.length,state:current.state,event};
   const url=URL.createObjectURL(new Blob([engine.worker],{type:'text/javascript'}));
   try{worker=new Worker(url)}finally{URL.revokeObjectURL(url)}
   const instance=worker;
   running=true;output.inert=true;ready=false;controls();
   timeout=setTimeout(()=>fail('This feature took too long. Try a simpler revision.'),3000);
   worker.onerror=e=>{e.preventDefault();if(worker===instance)fail('Unable to run the preview.')};
   worker.onmessage=({data})=>{
    if(worker!==instance)return;
    stop();
    if(survey!==editor.read().survey)return run();
    try{
     if(data.error)throw Error(data.error);
     const result=checkResult(data.panel,input.length,event);
     const scroll=output.scrollTop;
     output.replaceChildren(render(result.view,run));output.scrollTop=scroll;
     current.state=result.state;
     marks=result.marks.map(p=>({label:p.label,point:survey.at(p.m)}));
     ready=true;output.inert=false;controls();
     if(result.edit)reviewPainting(result.edit,event,context);
     if(event&&event.value===null&&result.jump!=null)editor.jump(result.jump);
     editor.redraw();
    }catch(error){fail(error.message)}
   };
   worker.postMessage({feature:current.feature,input});
  }catch(error){fail(error.message)}
 }
 function select(next,fromHistory=false){
  guide.clear();
  stop();marks=[];ready=false;
  if(!fromHistory){
   future.length=0;
   if(current&&next)history.push(current);
   if(history.length>20)history.shift();
   if(!next)history.length=0;
  }
  current=next;
  get('Review').hidden=true;output.replaceChildren();
  controls();editor.redraw();run();
 }
 for(const feature of engine.gallery){
  const b=document.createElement('button');b.textContent=feature.title+'  →';
  if(feature.title==='Corner Scout')b.dataset.scout='';
  if(feature.title==='Slope Changes')b.dataset.slopes='';
  b.onclick=()=>{resetChat();note('Example from the team');select({feature:checkFeature(feature),state:{}})};
  get('Gallery').append(b);
 }
 function restore(from,to,message){
  if(busy||!current||!from.length)return;
  to.push(current);note(message);select(from.pop(),true);
  brief.value='';chat.remember('');chat.say(message+' Now editing '+current.feature.title+'.');controls();
 }
 get('Back').onclick=()=>restore(history,future,'Change undone.');
 get('Redo').onclick=()=>restore(future,history,'Change restored.');
 get('Clear').onclick=()=>{
  job++;busy=false;resetChat();note('');select(null);prompt.focus();
 };
 prompt.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();get('Form').requestSubmit()}};
 get('Form').onsubmit=e=>{e.preventDefault();sendMessage(prompt.value.trim())};
 async function sendMessage(text,discuss=false){
  if(busy||!config.coding||current?.saved||!text)return;
  const seq=++job;
  if(!discuss)lastIdea=text;
  if(!config.chat&&text.length>480)return note('The host is in local planning mode. Use up to 480 characters.');
  const context=chat.context(current?.feature.title);
  prompt.value='';guide.clear();note('');chat.ask(text);
  if(!discuss&&editor.workflow){
   const answer=workflowTopic&&editor.workflow.reply(text,workflowTopic);
   if(answer){chat.say(answer);controls();return}
   const request=workflowRequest(text);
   if(request){
    clearChoices();workflowTopic=request;
    brief.value='';chat.remember('');
    chat.say(workflowQuestion(request,editor.read().survey?.stage?.source?.kind==='contour-sketch/1'));
    choices.hidden=false;
    editor.workflow.offer(choices,request,config.chat?()=>{
     if(prompt.value.trim())return note('Send your reply first or clear the text box.');
     sendMessage('Discuss my original workflow feedback and suggest improvements beyond the workflow bar. Ask me one design question.',true);
    }:null);
    if(config.experimental){
     const button=document.createElement('button');
     button.textContent='Try an editor change in chat';
     button.onclick=()=>editor.openLab(text);
     choices.append(button);
    }
    controls();choices.scrollIntoView({block:'nearest'});prompt.focus({preventScroll:true});return;
   }
  }
  clearChoices();
  if(!discuss&&roadEditRequest(text)){
   brief.value='';chat.remember('');chat.road();controls();prompt.focus();return;
  }
  busy=true;controls();note('Thinking about your idea…');
  try{
   const result=config.chat?await editor.request('plan',{text,context}):localPlan(text,brief.value);
   if(seq!==job)return;
   note('');
   if(result.guide){
    brief.value='';chat.remember(text);guide.show(result.guide,text);return;
   }
   if(typeof result.reply!=='string'||typeof result.proposal!=='string'||result.proposal.length>480)throw Error('Please try describing your idea again.');
   brief.value=result.proposal;
   chat.remember(brief.value||text);
   chat.say(result.reply);
  }catch(error){
   if(seq===job){note(error.message);prompt.value=text}
  }finally{
   if(seq===job){busy=false;controls();if(active)prompt.focus()}
  }
 };
 prompt.addEventListener('input',()=>{get('Make').disabled=busy||!!prompt.value.trim()||!config.coding});
 brief.oninput=()=>chat.remember(brief.value);
 get('Make').onclick=async()=>{
  if(busy||!config.coding||current?.saved||prompt.value.trim())return;
  const text=brief.value.trim();
  if(!text)return note('Describe what to build first.');
  if(roadEditRequest(text)){brief.value='';chat.road();controls();return}
  const seq=++job,start=Date.now();
  discard();editor.redraw();busy=true;guide.clear();get('Review').hidden=true;controls();note('Checking what the Wizard can build…');
  try{
   const previous=repairEntry&&!current?repairEntry.feature:(current?.imported?current.feature:null);
   if(previous&&config.personalTools!==1)throw Error('Reconnect to an updated sponsor to revise this tool.');
   const parent=current?.id||(current&&!previous?'example-'+await fingerprint(current.feature):null);
   if(seq!==job)return;
   const result=config.personalTools===1?
    await editor.request('createTool',{text,parent,previous}):await editor.request('create',{text,parent});
   if(seq!==job)return;
   if(result.guide){note('');guide.show(result.guide,text);return}
   const {id}=result;
   if(!id)throw Error('No preview was started.');
   note('Codex is writing your feature…');
   while(seq===job&&Date.now()-start<190000){
    await sleep(1100);
    if(seq!==job)return;
    const result=await editor.request('result',{id});
    if(seq!==job)return;
    if(result.pending){note('Writing and testing your idea · '+Math.round((Date.now()-start)/1000)+' s');continue}
    const feature=checkFeature(result.feature);
    if(await fingerprint(feature)!==result.digest)throw Error('The preview changed. Try again.');
    if(seq!==job)return;
    brief.value='';note('');chat.remember(text);
    chat.say(feature.title+' is ready below. Try it and tell me what to change.');
    select({id,digest:result.digest,feature,state:{},goal:text,replace:repairEntry});
    get('Live').scrollIntoView({block:'nearest'});return;
   }
   if(seq===job)note('The build took too long. Try a smaller request.');
  }catch(error){if(seq===job)note(error.message)}
  finally{if(seq===job){busy=false;controls()}}
 };
 get('Share').onclick=()=>{
  review.reset();
  get('Source').textContent=JSON.stringify(current.feature,null,2);
  get('Review').hidden=false;get('Review').scrollIntoView({block:'nearest'});
 };
 get('Cancel').onclick=()=>{get('Review').hidden=true};
 get('Send').onclick=async()=>{
  if(!ready||busy||get('Review').hidden||!current?.id||current.sent||!review.evidence())return;
  const target=current,seq=++job;
  busy=true;controls();get('Review').hidden=true;note('Sending this version for review…');
  try{
   const result=await editor.request('review',{id:target.id,digest:target.digest,...review.evidence()});
   target.sent=true;
   if(seq===job)note(result.number?'Sent to the team for review. Reference #'+result.number+'.':'Demo only. Nothing was published.');
  }catch(error){if(seq===job)note(error.message)}
  finally{if(seq===job){busy=false;controls()}}
 };
 return {
  shortcut(digit){
   if(busy||repairEntry||chat.active||prompt.value||current&&!current.saved)return false;
   const entry=shelf?.shortcut(digit);
   if(!entry)return false;
   openSaved(entry);return true;
  },
  connect(options){config=options;controls()},
  show(on){
   active=on;get('Review').hidden=true;
   stop();marks=[];editor.redraw();
   if(on)run();
  },
  refresh(){
   if(active)guide.refresh();
   if(!active||!current||running)return;
   const here=editor.read();
   if(!here.survey)return;
   if(here.survey!==survey){clearTimeout(timer);run();return}
   const context=editor.paintingContext?.();
   if(painting&&!unchanged(painting.ctx,context)){
    discard();note('The painting or view changed. Preview again.');
   }
   if(ready&&(here.station!==station||context?.serial!==lastSerial||context?.asset!==lastAsset||editor.placements().length!==paintCount)){
    clearTimeout(timer);timer=setTimeout(()=>run(),90);
   }
  },
  draw(view){
   if(!active||survey!==view.survey||view.mode!=='plan')return;
   drawEdit(view,painting);
   if(!marks.length)return;
   const c=view.ctx;
   c.save();c.setTransform(view.dpr,0,0,view.dpr,0,0);
   c.font='600 12px "Segoe UI"';c.textBaseline='middle';c.textAlign='left';
   const labels=[];
   for(const {point,label} of marks){
    const [x,y]=view.pixel(point[0],point[1]);
    if(x<0||x>view.w||y<0||y>view.h)continue;
    const w=25+c.measureText(label).width,left=Math.min(x-8,view.w-w);
    const offset=[0,-25,25,-50,50,-75,75].find(d=>y+d>=11&&y+d<view.h-11&&
     labels.every(p=>Math.abs(y+d-p.y)>23||left>p.right||left+w<p.left));
    if(offset!=null){
     const v=y+offset;
     labels.push({left,right:left+w,y:v});
     c.strokeStyle='#194636';c.lineWidth=1.5;c.beginPath();c.moveTo(x,y);c.lineTo(left+8,v);c.stroke();
     c.fillStyle='#194636';c.beginPath();c.roundRect(left,v-11,w,22,11);c.fill();
     c.fillStyle='#ffca54';c.fillText(label,left+10,v);
    }
    c.fillStyle='#ffca54';c.beginPath();c.arc(x,y,4,0,Math.PI*2);c.fill();
   }
   c.restore();
  }
 };
}
