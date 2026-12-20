import {files,normalized,applyEdits,fingerprint} from './editor_patch.js';
import {conversation} from './wizard_chat.js';
import {reviewCheck} from './wizard_guidance.js';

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
export function editorLab(root,request,refresh){
 root.innerHTML=`
  <section id="labIntro">
   <small>MY VERSION &nbsp; / &nbsp; EXPERIMENT</small>
   <strong>Make Contour work your way</strong>
   <p>Try a different editor on a practice road. Your painting and the installed app stay as they are.</p>
   <button id="labSample">Try a sample · Add a Halfway button</button>
  </section>
  <div id="labChat" role="log" aria-label="Editor conversation"></div>
  <section id="labLive" hidden>
   <small id="labNumber"></small><strong id="labTitle"></strong>
   <div class="helper-row"><button id="labOpen">Open my version</button><button id="labOriginal">Compare original</button></div>
   <div class="helper-row"><button id="labUndo">Undo change</button><button id="labRedo">Redo</button></div>
   <button id="labPropose">Propose for everyone</button>
   <div id="labReview" hidden>
    <strong>Send this version to the team?</strong>
    <p>The editor changes, title and test answers can become public after review. Check for personal details. Your chat and painting stay out of the proposal.</p>
    <details><summary>Inspect the changes</summary><pre id="labDiff"></pre></details>
    <div id="labEvidence" class="wizardCheck"></div>
    <div class="helper-row"><button id="labSubmit" class="primary">Send proposal</button><button id="labCancel">Cancel</button></div>
   </div>
   <p id="labReceipt"></p>
  </section>
  <p id="labStatus" role="status"></p>
  <form id="labForm">
   <label for="labPrompt" id="labLabel">Tell me your idea</label>
   <textarea id="labPrompt" maxlength="3000" rows="3" required placeholder="When I paint, show a live count of each asset beside its name."></textarea>
   <div class="helper-row"><button id="labSend" type="submit" class="primary">Send</button>
    <button id="labRetry" type="button">Reconnect</button><button id="labReset" type="button">Start over</button></div>
  </form>
  <button id="labResume" hidden>Resume my build</button>
  <section id="labPlan" hidden><label for="labBrief">Change to try</label>
   <textarea id="labBrief" maxlength="1000" rows="3"></textarea>
   <button id="labBuild" class="primary">Build my version · 1 attempt</button>
  </section>
  <details id="labPrivacy"><summary>Practice road · How this works</summary>
   <p>Change the editor layout or behavior. Saving, game assets, building a stage and installing are unavailable here. Each preview starts fresh.</p>
   <p>Chat and changes go to the sponsor and OpenAI. The host keeps generated versions for 7 days and retains proposals for review. This device remembers your last versions. Avoid private information.</p>
  </details>`;
 const get=id=>root.querySelector('#lab'+id);
 const prompt=get('Prompt'),brief=get('Brief'),chat=conversation(get('Chat'),{});
 const check=reviewCheck(get('Evidence'),get('Submit'));
 let pending=null,versions=[],index=-1,busy=false,online=false,checking=false,opened=null,source;
 const native=window.chrome?.webview;
 const say=text=>{get('Status').textContent=text};
 const current=()=>versions[index];
 try{
  const stored=JSON.parse(localStorage.getItem(storage));
  if(typeof stored?.pending==='string')pending=stored.pending;
  if(stored&&Array.isArray(stored.versions)&&stored.versions.length<=21&&Number.isInteger(stored.index)&&
     stored.index>=0&&stored.index<stored.versions.length&&stored.versions.every(v=>v?.version&&typeof v.version.title==='string')){
   versions=stored.versions;index=stored.index;
  }
 }catch{}
 function save(){
  try{
   if(versions.length||pending)localStorage.setItem(storage,JSON.stringify({versions,index,pending}));
   else localStorage.removeItem(storage);
  }catch{say('Local storage is full. This version lasts until you close Contour.')}
 }
 function controls(){
  const item=current();
  get('Intro').hidden=!!item||chat.active;
  prompt.placeholder=item?'What worked? What still feels awkward?':chat.active?'Add a detail or ask a question…':'When I paint, show a live count of each asset beside its name.';
  get('Live').hidden=!item;
  if(item){
   get('Number').textContent='VERSION '+(index+1)+' OF '+versions.length;
   get('Title').textContent=item.version.title;
   get('Receipt').textContent=item.reference?'Sent to the team · '+item.reference:'';
  }
  get('Label').textContent=item?'What should change next?':chat.active?'Your reply':'Tell me your idea';
  get('Retry').hidden=online||checking;
  get('Send').disabled=busy||!online||!!pending;
  get('Resume').hidden=!pending||busy;
  get('Resume').disabled=!online;
  get('Retry').disabled=get('Sample').disabled=get('Open').disabled=get('Original').disabled=busy;
  get('Reset').hidden=!item&&!chat.active&&!prompt.value&&!pending;
  get('Reset').disabled=prompt.disabled=brief.disabled=busy;
  get('Undo').disabled=busy||!!pending||index<=0;
  get('Redo').disabled=busy||!!pending||index+1>=versions.length;
  get('Plan').hidden=!!pending||!brief.value;
  get('Build').disabled=busy||!online||!brief.value.trim()||!!prompt.value.trim();
  get('Propose').hidden=!!item?.reference||!get('Review').hidden;
  get('Propose').disabled=busy||!online||!item||opened!==item.digest;
  get('Submit').disabled=busy||!online||!check.evidence();
  get('Build').textContent=item?'Build revision · 1 attempt':'Build my version · 1 attempt';
  if(!online&&!busy&&!checking&&!get('Status').textContent)say('Connect to an updated Wizard host to chat, build or propose. Local previews still work.');
 }
 function closeReview(){get('Review').hidden=true;check.reset()}
 function cleanBrief(){brief.value='';chat.remember('');closeReview()}
 async function work(fn){
  if(busy)return;
  busy=true;controls();
  try{await fn()}catch(error){say(error.message)}
  finally{busy=false;controls()}
 }
 async function original(){return source??=await readBase()}
 async function launch(item,example=false){
  if(!native)throw Error('Open Contour for Windows to try an editor version.');
  const {base,sources}=await original();
  let changes={};
  if(item){
   if(item.version.base!==base||await fingerprint(item.version)!==item.digest)
    throw Error('This version does not match the installed editor. Start over after updating.');
   changes=applyEdits(sources,item.version.edits);
  }else if(example)changes=applyEdits(sources,sample);
  closeReview();opened=null;
  say('Opening a fresh practice window…');
  await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>finish(false),22000);
   const onMessage=e=>{
    if(e.data==='experiment-opened'||e.data==='experiment-unavailable')finish(e.data==='experiment-opened');
   };
   function finish(ok){
    clearTimeout(timer);native.removeEventListener('message',onMessage);
    if(ok)resolve();else reject(Error('This version could not open. Undo the change or try a revision.'));
   }
   native.addEventListener('message',onMessage);
   native.postMessage({type:'experiment-open',files:changes});
  });
  opened=item?.digest??null;
  say(item?'Try it in the practice window. Come back to refine it or propose it.':example?
   'Look for Halfway next to Finish side. Click it to jump to the middle of the road.':'Original practice editor open. Choose Open my version to return.');
 }
 function select(i){
  index=i;opened=null;cleanBrief();save();
 }
 get('Open').onclick=()=>work(()=>launch(current()));
 get('Original').onclick=()=>work(()=>launch(null));
 get('Sample').onclick=()=>work(()=>launch(null,true));
 for(const [name,step] of [['Undo',-1],['Redo',1]])get(name).onclick=()=>work(async()=>{
  select(index+step);chat.say('Now editing version '+(index+1)+' · '+current().version.title);
  await launch(current());
 });
 get('Reset').onclick=()=>{
  if(versions.length&&!confirm('Remove your experiment history from this device? Sent proposals stay with the team.'))return;
  native?.postMessage({type:'experiment-close'});
  pending=null;versions=[];select(-1);chat.clear();prompt.value='';say('');controls();
 };
 get('Retry').onclick=refresh;
 prompt.oninput=()=>{closeReview();controls()};
 brief.oninput=()=>{get('Build').disabled=!brief.value.trim()||!!prompt.value.trim()||!online||busy};
 prompt.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();get('Form').requestSubmit()}};
 get('Form').onsubmit=e=>{
  e.preventDefault();
  const text=prompt.value.trim();
  if(!online||!text)return;
  work(async()=>{
   say('Thinking through the change…');
   const result=await request('design',{text,context:chat.context(current()?.version.title)});
   if(typeof result.reply!=='string'||typeof result.proposal!=='string')throw Error('Try describing one change to the editor.');
   prompt.value='';chat.ask(text);chat.say(result.reply);
   brief.value=result.proposal;chat.remember(brief.value);say('');
   get('Plan').hidden=!brief.value;
   if(brief.value)get('Plan').scrollIntoView({block:'nearest'});
  }).then(()=>prompt.focus({preventScroll:true}));
 };
 get('Build').onclick=()=>work(async()=>{
  const {base}=await original();
  say('Checking the idea…');
  const job=await request('experiment',{text:brief.value.trim(),parent:current()?.id??null,base});
  if(!job.id)throw Error('This needs a different approach. Tell me what you want to achieve in the editor. No build used.');
  pending=job.id;save();await receive();
 });
 get('Resume').onclick=()=>work(receive);
 async function receive(){
  const {base}=await original();
  say('Editing and checking your copy. You can keep painting.');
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
   versions.push({id,version:result.version,digest:result.digest});
   if(versions.length>21)versions.shift();
   chat.say('Version ready · '+result.version.title);
   select(versions.length-1);
   await launch(current());
   return;
  }
  throw Error('Still waiting. Resume this build without using another attempt.');
 }
 get('Propose').onclick=()=>{
  check.reset();
  get('Diff').textContent=current().version.edits.map(edit=>edit.file+'\n− '+edit.find+'\n+ '+edit.replace).join('\n\n');
  get('Review').hidden=false;controls();
  get('Review').scrollIntoView({block:'nearest'});
 };
 get('Cancel').onclick=()=>{closeReview();controls()};
 get('Submit').onclick=()=>work(async()=>{
  const item=current(),evidence=check.evidence();
  if(!item||opened!==item.digest||!evidence||!online)return;
  const result=await request('propose',{id:item.id,digest:item.digest,...evidence});
  if(!result.reference)throw Error('Unable to confirm the proposal. Try again.');
  item.reference=result.reference;save();closeReview();say('The team can review this version now.');
 });
 return {
  connect(config){checking=!!config.checking;online=!!config.experimental;if(!busy&&get('Status').textContent.startsWith('Connect to'))say('');controls()},
  focus(text){if(text&&!prompt.value)prompt.value=text;controls();prompt.focus()}
 };
}
