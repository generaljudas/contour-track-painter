import {files,normalized,applyEdits,fingerprint} from './editor_patch.js';
import {conversation,roadEditRequest} from './wizard_chat.js';
import {workflowRequest} from './wizard_workflow.js';

const storage='contour.editorLab.1';
const sample=[
 {file:'index.html',find:'<button id="routeFinish"',replace:'<button id="halfway">Halfway</button><button id="routeFinish"'},
 {file:'app.js',find:'$("routeFinish").onclick=',replace:'$("halfway").onclick=()=>{if(stage)jump(stage.length/2)};\n$("routeFinish").onclick='}
];
async function readBase(){
 const sources={};
 for(const file of files){
  const response=await fetch('/'+file);
  if(!response.ok)throw Error('Reopen a complete Contour installation to try this.');
  sources[file]=normalized(await response.text());
 }
 return {sources,base:await fingerprint(sources)};
}
export function editorLab(root,request,refresh,editor,workflow){
 root.innerHTML=`
  <section id="labLive" hidden>
   <button id="labOpen">View changes</button>
   <button id="labBack" hidden>← Back to painting</button>
   <button id="labPropose" hidden>Suggest for everyone</button>
  </section>
  <div id="labThread">
   <div id="labIntro">
    <strong>What would you change?</strong>
    <p>Chat here to try editor changes on a practice road. For tools you can keep and use on this painting, choose Personal tools.</p>
    <button id="labTools" class="primary" hidden>Personal tools on this painting →</button>
   </div>
   <div id="labChat" role="log" aria-label="Conversation"></div>
   <div id="labPlan" hidden>
    <details><summary>Suggested change</summary><textarea id="labBrief" aria-label="Suggested change" maxlength="1000" rows="4"></textarea></details>
    <button id="labBuild">Try it</button>
   </div>
   <div id="labReview" hidden>
    <label for="labRequest"><strong>What would you like us to change?</strong></label>
    <textarea id="labRequest" rows="4" maxlength="1000" placeholder="Put Edit sketch and Back to painting in the same spot so I can switch between them easily."></textarea>
    <p>The Contour team gets this message and the change you tried. Only the change may become public.</p>
    <label class="labTried"><input type="checkbox" id="labTried"> I’ve tried this change</label>
    <div class="helper-row"><button id="labSubmit" class="primary">Send request</button><button id="labCancel">Cancel</button></div>
   </div>
   <p id="labReceipt"></p>
   <p id="labStatus" role="status"></p>
   <button id="labRetry" hidden>Reconnect</button>
   <button id="labResume" hidden>Resume changes</button>
  </div>
  <form id="labForm">
   <textarea id="labPrompt" aria-label="Message Contour Wizard" maxlength="3000" rows="2" required placeholder="Ask for a change…"></textarea>
   <button id="labSend" type="submit" aria-label="Send" title="Send (Enter)">↑</button>
  </form>`;
 const get=id=>document.getElementById('lab'+id);
 const prompt=get('Prompt'),brief=get('Brief'),chat=conversation(get('Chat'),editor);
 const panel=root.closest('#helper'),thread=get('Thread');
 const bottom=()=>{thread.scrollTop=thread.scrollHeight};
 let cancelLaunch,topic,previewing=false,visit=0;
 function leave(){
  visit++;
  cancelLaunch?.();
  if(previewing)native?.postMessage({type:'experiment-close'});
  previewing=false;opened=null;
  panel.classList.remove('previewing');
  closeReview();controls();
 }
 const message=get('Request'),tried=get('Tried');
 let pendingGoal='',acceptsRequests=false;
 let pending=null,versions=[],index=-1,busy=false,online=false,checking=false,opened=null,source;
 const native=window.chrome?.webview;
 const say=text=>{get('Status').textContent=text};
 const current=()=>versions[index];
 try{
  const stored=JSON.parse(localStorage.getItem(storage));
  if(typeof stored?.pending==='string'){
   pending=stored.pending;
   if(typeof stored.pendingGoal==='string')pendingGoal=stored.pendingGoal;
  }
  if(stored&&Array.isArray(stored.versions)&&stored.versions.length<=21&&Number.isInteger(stored.index)&&
     stored.index>=-1&&stored.index<stored.versions.length&&stored.versions.every(v=>v?.version&&typeof v.version.title==='string')){
   versions=stored.versions;index=stored.index;
  }
 }catch{}
 if(current())chat.say('Your last change was “'+current().version.title+'”. You can preview it again or ask for a revision.');
 function save(){
  try{
   if(versions.length||pending)localStorage.setItem(storage,JSON.stringify({versions,index,pending,pendingGoal:pending?pendingGoal:undefined}));
   else localStorage.removeItem(storage);
  }catch{say('Local storage is full. This version lasts until you close Contour.')}
 }
 function controls(){
  const item=current();
  get('Intro').hidden=!!item||previewing||chat.active;
  prompt.placeholder=brief.value?'Say “yes” to try it, or ask for changes…':item?'Ask for a change…':chat.active?'Reply…':'Message Contour Wizard…';
  get('Live').hidden=!item&&!previewing;
  get('Open').hidden=!item||item.digest===opened;
  get('Open').title=item?.version.title||'';
  get('Back').hidden=!previewing;
  get('History').hidden=!versions.length;
  get('Original').hidden=!item;
  get('Sample').hidden=!!item;
  get('Receipt').textContent=item?.reference?'Request sent to the Contour team.':'';
  get('Retry').hidden=online||checking;
  get('Send').disabled=busy||!!pending||!prompt.value.trim();
  get('Resume').hidden=!pending||busy;
  get('Resume').disabled=!online;
  get('Retry').disabled=get('Sample').disabled=get('Open').disabled=get('Original').disabled=busy;
  get('Reset').hidden=!versions.length&&!chat.active&&!prompt.value&&!pending;
  get('Reset').disabled=prompt.disabled=brief.disabled=busy;
  get('Undo').disabled=busy||!!pending||index<0;
  get('Redo').disabled=busy||!!pending||index+1>=versions.length;
  const reviewing=!get('Review').hidden;
  get('Form').hidden=reviewing;
  get('Plan').hidden=reviewing||busy||!!pending||!brief.value;
  get('Build').disabled=busy||!online||!brief.value.trim()||!!prompt.value.trim();
  get('Propose').hidden=!item||opened!==item.digest||!!item.reference||!get('Review').hidden;
  get('Propose').disabled=busy||!online||!item||opened!==item.digest;
  message.disabled=tried.disabled=get('Cancel').disabled=busy;
  get('Submit').disabled=!reviewing||!acceptsRequests||get('Propose').disabled||!!item?.reference||!tried.checked||!message.value.trim();
  get('Build').textContent=item?'Try this revision':'Try it';
  if(!online&&!busy&&!checking&&!get('Status').textContent)say('The Wizard is offline. You can still try the examples in the ••• menu.');
 }
 function closeReview(){get('Review').hidden=true;tried.checked=false;message.value=''}
 function cleanBrief(){brief.value='';chat.remember('');closeReview()}
 async function work(fn){
  if(busy)return;
  busy=true;controls();bottom();
  try{await fn()}catch(error){say(error.message)}
  finally{busy=false;controls();bottom()}
 }
 async function original(){return source??=await readBase()}
 async function launch(item,example=false,started=visit){
  if(!native)throw Error('Open Contour for Windows to try an editor version.');
  const {base,sources}=await original();
  let changes={};
  if(item){
   if(item.version.base!==base||await fingerprint(item.version)!==item.digest)
    throw Error('This version does not match the installed editor. Start over after updating.');
   changes=applyEdits(sources,item.version.edits);
  }else if(example)changes=applyEdits(sources,sample);
  if(root.hidden||panel.hidden||started!==visit)return;
  if(document.body.classList.contains('at-start')||document.querySelector('dialog[open]')){
   say('Your change is ready. Choose View changes when you’re back in the editor.');
   return;
  }
  closeReview();
  say('Updating the preview…');
  await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>leave(),22000);
   const onMessage=e=>{
    if(e.data==='experiment-opened'||e.data==='experiment-unavailable')finish(e.data==='experiment-opened');
   };
   function finish(ok){
    cancelLaunch=null;clearTimeout(timer);native.removeEventListener('message',onMessage);
    if(ok)resolve();else reject(Error('This version could not open. Undo the change or try a revision.'));
   }
   cancelLaunch=()=>{native.postMessage({type:'experiment-close'});finish(false)};
   native.addEventListener('message',onMessage);
   native.postMessage({type:'experiment-open',files:changes});
  });
  opened=item?.digest??null;previewing=true;
  panel.classList.add('previewing');
  say(item?'':example?'Try Halfway beside Finish side.':'Showing the original practice editor.');
  prompt.focus({preventScroll:true});
 }
 function select(i){
  index=i;cleanBrief();save();
 }
 get('Open').onclick=()=>work(()=>launch(current()));
 get('Original').onclick=()=>work(()=>launch(null));
 get('Sample').onclick=()=>work(()=>launch(null,true));
 for(const [name,step] of [['Undo',-1],['Redo',1]])get(name).onclick=()=>work(async()=>{
  const target=index+step;
  if(target<0){leave();select(-1);chat.say('Back to your painting. Redo restores the first change.');return}
  await launch(versions[target]);
  if(opened!==versions[target].digest)return;
  select(target);chat.say('Showing '+current().version.title+'.');
 });
 get('Back').onclick=()=>{leave();say('');prompt.focus()};
 get('Reset').onclick=()=>{
  if(versions.length&&!confirm('Remove your experiment history from this device? Sent requests stay with the team.'))return;
  leave();topic=null;
  pending=null;versions=[];select(-1);chat.clear();prompt.value='';say('');controls();
 };
 get('Retry').onclick=refresh;
 prompt.oninput=()=>{closeReview();controls()};
 brief.oninput=()=>{get('Build').disabled=!brief.value.trim()||!!prompt.value.trim()||!online||busy};
 prompt.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();get('Form').requestSubmit()}};
 get('Form').onsubmit=e=>{
  e.preventDefault();
  const text=prompt.value.trim();
  if(!text||busy||pending)return;
  const words=text.toLowerCase().replace(/[.!?]+$/,'');
  const action={
   'undo':'Undo','undo that':'Undo','undo change':'Undo','redo':'Redo','redo that':'Redo',
   'suggest for everyone':'Propose','send request':'Propose','propose for everyone':'Propose',
   'send it to the team':'Propose','send this to the team':'Propose','share this with the team':'Propose',
   'back to painting':'Back','show my version':'Open','view changes':'Open','compare with original':'Original'
  }[words];
  if(typeof action==='string'){
   const button=get(action);
   if(button.disabled||button.hidden)return say('That action isn’t available here.');
   prompt.value='';chat.ask(text);button.click();return;
  }
  if(online&&brief.value.trim()&&/^(yes|yes please|go ahead|try it|do it|build it|make it|sounds good)$/.test(words)){
   prompt.value='';chat.ask(text);controls();get('Build').click();return;
  }
  if(!previewing){
   if(topic&&/^(show me|show me where|guide me|walk me through it)$/.test(words)){
    prompt.value='';chat.ask(text);chat.say(workflow.reply(text,topic));controls();bottom();return;
   }
   const help=workflowRequest(text);
   topic=help;
   if(help&&(/^(where|how do i|how can i|show me|help me find)\b/i.test(text)||/\b(confusing|intuitive|opposite ends|hard to find|all over the place)\b/i.test(text))){
    prompt.value='';cleanBrief();chat.ask(text);
    chat.say('I can point to the controls or help redesign them. Say “show me” for a quick tour, or tell me what you’d like to change.');controls();bottom();return;
   }
   if(roadEditRequest(text)&&/^(where|how|can i|why)\b/i.test(text)){
    prompt.value='';cleanBrief();chat.ask(text);chat.road();controls();bottom();return;
   }
  }
  if(!online)return say(checking?'Connecting… Send again in a moment.':'The Wizard is offline. Reconnect to send your message.');
  work(async()=>{
   const context=chat.context(current()?.version.title);
   cleanBrief();prompt.value='';
   // Show the outgoing message immediately. Keep rejected text out of future requests.
   const outgoing=document.createElement('div');
   outgoing.className='mine';outgoing.textContent=text;get('Chat').append(outgoing);
   get('Intro').hidden=true;say('Thinking…');bottom();
   let result;
   try{
    result=await request('design',{text,context});
    if(typeof result.reply!=='string'||typeof result.proposal!=='string')throw Error('Try describing one change to the editor.');
   }catch(error){prompt.value=text;throw error}
   finally{outgoing.remove()}
   chat.ask(text);chat.say(result.reply);
   brief.value=result.proposal;chat.remember(brief.value);say('');
   get('Plan').hidden=!brief.value;
   get('Plan').querySelector('details').open=false;
  }).then(()=>{if(!root.hidden&&!panel.hidden)prompt.focus({preventScroll:true})});
 };
 get('Build').onclick=()=>work(async()=>{
  if(!online||!brief.value.trim()||prompt.value.trim())return;
  const started=visit;
  const {base}=await original();
  say('Checking the idea…');bottom();
  const job=await request('experiment',{text:brief.value.trim(),parent:current()?.id??null,base});
  if(!job.id)throw Error('This needs a different approach. Tell me what you want to achieve in the editor. No build used.');
  pending=job.id;pendingGoal=brief.value.trim();save();await receive(started);
 });
 get('Resume').onclick=()=>work(receive);
 async function receive(started=visit){
  const {base}=await original();
  say('Preparing your change…');bottom();
  for(let i=0;i<90;i++){
   await new Promise(resolve=>setTimeout(resolve,2000));
   let result;
   try{result=await request('experimentResult',{id:pending})}
   catch(error){
    if(/expired|could not apply/i.test(error.message)){pending=null;save()}
    throw error;
   }
   if(result.pending)continue;
   const id=pending;pending=null;save();
   if(result.version?.base!==base||await fingerprint(result.version)!==result.digest)throw Error('Could not verify this version.');
   applyEdits(source.sources,result.version.edits);
   versions=versions.slice(0,index+1);
   // Keep the approved plan separate from the verified editor and from chat history.
   versions.push({id,version:result.version,digest:result.digest,goal:pendingGoal});
   if(versions.length>21)versions.shift();
   chat.say('Ready to try · '+result.version.title);
   select(versions.length-1);
   await launch(current(),false,started);
   if(started!==visit)say('Your change is ready. Choose View changes to try it.');
   return;
  }
  throw Error('Still waiting. Resume this build without using another attempt.');
 }
 message.oninput=tried.onchange=controls;
 get('Propose').onclick=()=>{
  const item=current();
  if(!item||get('Propose').hidden||get('Propose').disabled)return;
  if(!acceptsRequests){say('The team needs to update the Wizard before it can receive requests. Please try again later.');bottom();return}
  message.value=typeof item.goal==='string'?item.goal:'';
  tried.checked=false;
  get('Review').hidden=false;say('');controls();
  bottom();message.focus();
 };
 get('Cancel').onclick=()=>{closeReview();say('');controls();prompt.focus()};
 get('Submit').onclick=()=>{
  controls();
  if(get('Submit').disabled)return;
  const item=current(),data={id:item.id,digest:item.digest,tested:tried.checked,message:message.value.trim()};
  work(async()=>{
   say('Sending your request…');
   const result=await request('propose',data);
   if(!result.reference)throw Error('Couldn’t confirm your request. Please try again.');
   item.reference=result.reference;save();closeReview();say('');
  }).then(()=>{if(!root.hidden&&!panel.hidden&&get('Review').hidden)prompt.focus()});
 };
 return {
  leave,
  info(){
   chat.say('Changes run here on a practice road. Each preview starts fresh. Return to your painting at any time. Saving, building and installing are only available in the regular editor. Chat and changes go to the sponsor and OpenAI. Generated versions stay on the host for seven days. Sent requests stay with the team for review. Avoid private details.');
   controls();bottom();
  },
  connect(config){
   checking=!!config.checking;online=!!config.experimental;acceptsRequests=!!config.editorRequests;
   if(!busy&&/^(The Wizard is offline|Connecting…)/.test(get('Status').textContent))say('');
   controls();
  },
  focus(text){if(text&&!prompt.value)prompt.value=text;controls();prompt.focus()}
 };
}
