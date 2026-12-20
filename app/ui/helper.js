import {defaults,describe,localChange,shareLayout,validate,zoomFactor} from './helper_model.js';
import {routeStrip} from './helper_strip.js';
import {presets} from './helper_presets.js';
import {workflowTools,workflowRequest,workflowQuestion} from './wizard_workflow.js';
import {roadEditRequest} from './wizard_chat.js';
import {editorLab} from './editor_lab.js';
import {library as personalLibrary} from './wizard_library.js';
import {wizard} from './wizard.js';
import {wizardWelcome} from './wizard_welcome.js';
import {allowancePanel} from './wizard_allowance.js';
import {reviewCheck} from './wizard_guidance.js';
import {guidance} from './wizard_brief.js';

const storage='contour.helper.v1';
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);

export function helper(editor){
 const $=id=>document.getElementById(id);
 const strip=routeStrip(editor);
 const open=document.createElement('button');
 open.id='contourWizard';open.textContent='✦  Contour Wizard';
 open.setAttribute('aria-controls','helper');open.setAttribute('aria-expanded','false');
 document.querySelector('footer').append(open);
 const welcome=wizardWelcome(open,()=>toggle(true));
 const root=document.createElement('aside');
 root.hidden=true;root.id='helper';root.setAttribute('aria-label','Contour Wizard');
 root.innerHTML=`
  <div class="helper-head">
   <strong>✦ Contour Wizard</strong>
   <span id="labHistory" hidden>
    <button id="labUndo" title="Undo change" aria-label="Undo change">↶</button>
    <button id="labRedo" title="Redo change" aria-label="Redo change">↷</button>
   </span>
   <details id="wizardMenu">
    <summary aria-label="More options" title="More options">•••</summary>
    <div id="wizardOptions">
     <button id="labMode">Back to chat</button>
     <button id="labSample">Try the Halfway example</button>
     <button id="labOriginal">Compare with original</button>
     <button id="labReset">Start over</button>
     <button id="featureMode" hidden>Personal tools &amp; analysis</button>
     <button id="layoutMode">Quick tweaks</button>
     <button id="wizardInfo">How this works</button>
    </div>
   </details>
   <button id="helperClose" aria-label="Close Wizard" title="Close Wizard">×</button>
  </div>
  <section id="wizardAllowance" hidden aria-label="Wizard usage allowance"></section>
  <div id="featurePage" hidden></div>
  <div id="labPage" hidden></div>
  <div id="layoutPage">
  <form id="helperForm">
   <label for="helperPrompt">What would you change?</label>
   <textarea id="helperPrompt" rows="2" maxlength="240" placeholder="Give me buttons to jump 50 m at a time" required></textarea>
   <div class="helper-row"><button id="helperTry" class="primary">Try it</button>
    <button type="button" id="helperAI" hidden>Ask AI</button></div>
   <p id="helperPrivacy">Local preview · No changes to your track.</p>
  </form>
  <div id="helperNote" role="status"></div>
  <div id="helperPreview" hidden>
   <div class="helper-row"><small id="helperMode"></small><button id="helperCompare">See original</button></div>
   <ul id="helperList"></ul>
   <div class="helper-row"><button class="primary" id="helperKeep">Keep for me</button>
    <button id="helperUndo">Undo</button><button id="helperDiscard">Discard</button></div>
   <div class="helper-row share-row"><button id="helperCopy">Copy layout</button>
    <button id="helperPropose" hidden>Send for review</button></div>
   <input hidden id="helperCode" readonly aria-label="Shareable layout code">
  </div>
  <div id="helperConfirm" hidden>
   <strong>Share this layout publicly?</strong>
   <p>The team will review these options on public GitHub. Your description, track and painting stay private.</p>
   <div class="wizardCheck" id="helperCheck"></div>
   <div class="helper-row"><button id="helperSubmit" class="primary">Send for review</button>
   <button id="helperCancel">Cancel</button></div>
  </div>
  <details id="helperExamples" open><summary>Try an idea</summary>
   <div id="helperIdeas"></div>
  </details>
  <button id="helperReset" hidden>Restore Contour defaults</button>
  </div>
 `;
 document.body.append(root);
 const workflow=workflowTools(root);
 const review=reviewCheck($('helperCheck'),$('helperSubmit'));
 const quota=allowancePanel($('wizardAllowance'),editor.request);
 async function trackedRequest(action,fields){
  try{return await editor.request(action,fields)}
  finally{if(action==='create'||action==='createTool'||action==='idea'||action==='experiment')quota.refresh()}
 }
 const prompt=$('helperPrompt'),note=message=>{$('helperNote').textContent=message};
 let saved=defaults,compare=false,busy=false,config={},revision=0;
 try{saved=validate(JSON.parse(localStorage.getItem(storage)))}catch{}
 let preview=saved;
 const history=[];
 function render(){
  const current=compare?saved:preview,changed=!same(preview,saved);
  for(const [key,value] of Object.entries(current))document.body.dataset['helper'+key]=value;
  strip.apply(current);
  const items=describe(preview);
  $('helperPreview').hidden=!changed&&!items.length;
  $('helperList').replaceChildren(...(items.length?items:['Contour defaults']).map(text=>{
   const li=document.createElement('li');li.textContent=text;return li;
  }));
  $('helperMode').textContent=compare?'ORIGINAL':changed?'LIVE PREVIEW':'MY LAYOUT';
  $('helperCompare').hidden=!changed;
  $('helperCompare').textContent=compare?'See preview':'See original';
  $('helperKeep').hidden=$('helperDiscard').hidden=$('helperUndo').hidden=!changed;
  $('helperKeep').disabled=compare;
  $('helperUndo').disabled=!history.length;
  $('helperPropose').hidden=!config.submit||!items.length||compare||presets.some(item=>same(validate(item),preview));
  $('helperCopy').hidden=!items.length||compare;
  $('helperCode').hidden=true;
  $('helperPropose').disabled=$('helperAI').disabled=busy;
  $('helperSubmit').disabled=busy||!review.evidence();
  $('helperAI').hidden=!config.ai;
  $('helperReset').hidden=same(saved,defaults)||changed;
  $('helperPrivacy').textContent=config.ai?'Try it works locally. Ask AI sends your text and layout to the host and OpenAI.':'Local preview · No changes to your track.';
  open.title=changed?'Review your Contour Wizard preview':'Type an idea for Contour';
  prompt.placeholder=changed?(preview.step?'Refine it, e.g. “Make that 100 m”':'What else would you like to try?'):'Give me buttons to jump 50 m at a time';
 }
 function change(next,message=''){
  compare=false;revision++;$('helperConfirm').hidden=true;
  preview=next;render();note(message);
 }
 function apply(patch,partial=false){
  const next=validate({...preview,...validate(patch,true)});
  if(same(next,preview))return change(next,'Already in this layout.');
  history.push(preview);if(history.length>20)history.shift();
  if(same(next,saved))history.length=0;
  $('helperExamples').open=false;
  if(!partial)prompt.value='';
  change(next,partial?'I could only match part of that. Check the preview below.':'');
 }
 function local(text){
  const request=workflowRequest(text);
  if(request){
   note(workflowQuestion(request,!$('editRoad').hidden));
   workflow.offer($('helperNote'),request);
   return;
  }
  if(roadEditRequest(text)){
   if(editor.read().survey?.stage?.source?.kind==='contour-sketch/1'&&editor.editRoad){
    note('Reopen the original turns and elevation. Scenery stays on the original.');
    const button=document.createElement('button');
    button.type='button';button.textContent='Edit road';button.onclick=editor.editRoad;
    $('helperNote').append(button);
   }else note('For a new route, choose New Track → Open Free Draw or import the survey again.');
   return;
  }
  try{
   const {patch,partial}=localChange(text,preview);
   if(!Object.keys(patch).length){
    $('helperExamples').open=true;
    return note('I can change navigation, zoom, tools and the library. Pick an idea below to start.');
   }
   apply(patch,partial);
  }catch(error){note(error.message)}
 }
 function suggestion(name,fn){
  const b=document.createElement('button');b.textContent=name;b.onclick=fn;$('helperIdeas').append(b);
 }
 for(const [name,patch] of [
  ['Jump 50 m at a time',{step:50}],['Show elevation & slope',{profile:true}],
  ['Larger thumbnails',{assets:'large'}],['Fit more assets',{assets:'compact'}],
  ['Finer zoom',{zoom:'slow'}],['Bolder tools',{tools:'large',contrast:'strong'}]
 ])suggestion(name,()=>apply(patch));
 suggestion('Customize workflow bar',workflow.preview);
 for(const preset of presets)suggestion(describe(preset).join(' · '),()=>apply(preset));
 let studio,engine;
 const lab=editorLab($('labPage'),trackedRequest,refreshConnection,editor,workflow);
 const menu=$('wizardMenu');
 menu.addEventListener('click',e=>{if(e.target.closest('button'))menu.open=false});
 root.addEventListener('focusin',e=>{if(!menu.contains(e.target))menu.open=false});
 $('wizardInfo').onclick=()=>{openLab();lab.info()};
 function openLab(text){
  mode(false,true);
  lab.focus(text);
 }
 function mode(feature,personal=false){
  if(!personal)lab.leave();
  $('labMode').hidden=personal;
  $('layoutMode').hidden=!feature&&!personal;
  $('featureMode').hidden=!studio||feature;
  $('labPage').hidden=!personal;
  root.classList.toggle('personal',personal);
  $('featureMode').setAttribute('aria-pressed',String(feature));
  $('layoutMode').setAttribute('aria-pressed',String(!feature&&!personal));
  $('layoutPage').hidden=feature||personal;$('featurePage').hidden=!feature;
  studio?.show(feature&&!root.hidden);
  if(!root.hidden&&!personal)(feature?$('featurePrompt'):prompt).focus();
 }
 $('labMode').onclick=()=>openLab();
 $('featureMode').onclick=()=>mode(true);
 $('layoutMode').onclick=()=>mode(false);
 let statusRequest=0;
 async function refreshConnection(){
  const seq=++statusRequest;
  function set(next){
   config=next;render();studio?.connect(config);quota.connect(config);lab.connect(config);
  }
  set({checking:true});
  let next={};
  try{next=await editor.request('status',{})}catch{}
  if(seq===statusRequest)set(next);
 }
 function toggle(show){
  if(show){
   welcome.hide();
   refreshConnection();
   engine??=import('./feature_engine.js').then(({default:bundle})=>{
    studio=wizard($('featurePage'),{...editor,workflow,openLab,request:trackedRequest,refreshConnection,openTweaks(text){
     mode(false);
     if(text.length<=240){prompt.value=text;local(text)}
    }},bundle);studio.connect(config);
    $('labTools').onclick=()=>mode(true);
    $('labTools').hidden=$('featureMode').hidden=false;
   }).catch(()=>{}); // Standard builds can run the layout helper alone.
  }
  menu.open=false;
  if(!show)lab.leave();
  root.hidden=!show;
  if(show)openLab();
  open.setAttribute('aria-expanded',String(show));
  studio?.show(show&&!$('featurePage').hidden);
  if(!show){workflow.stop();$('helperConfirm').hidden=true;if(compare){compare=false;render()}}
  (show?!$('labPage').hidden?$('labPrompt'):$('featurePage').hidden?prompt:$('featurePrompt'):open).focus();
 }
 // Opening a tool never applies it. Avoid interrupting text input, modal
 // workflows or an active conversation. Resolve against the current profile.
 document.addEventListener('keydown',async e=>{
  if(!root.hidden||!e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.repeat||e.isComposing||
     !/^Digit[1-9]$/.test(e.code)||e.target?.isContentEditable||/INPUT|TEXTAREA|SELECT/.test(e.target?.tagName)||
     document.querySelector('dialog[open]')||!editor.read().survey)return;
  const digit=e.code.slice(-1);
  try{
   if(!personalLibrary(localStorage).shortcut(digit))return;
   e.preventDefault();toggle(true);await engine;
   if(!root.hidden&&studio?.shortcut(digit))mode(true);
  }catch{note('Open My tools to check this shortcut.')}
 });
 open.onclick=()=>root.classList.contains('pointing')?workflow.stop():toggle(root.hidden);
 $('helperClose').onclick=()=>toggle(false);
 root.onkeydown=e=>{
  e.stopPropagation();
  if(e.key==='Escape'){
   e.preventDefault();
   if(menu.open)menu.open=false;
   else if(!$('labReview').hidden)$('labCancel').click();
   else if(root.classList.contains('previewing'))lab.leave();
   else toggle(false);
  }
  if(e.key==='Enter'&&e.target===prompt&&!e.shiftKey&&!e.isComposing){
   e.preventDefault();$('helperForm').requestSubmit();
  }
 };
 $('helperForm').onsubmit=e=>{e.preventDefault();local(prompt.value.trim())};
 $('helperUndo').onclick=()=>{if(history.length)change(history.pop())};
 $('helperDiscard').onclick=()=>{history.length=0;change(saved,'Preview discarded.');$('helperExamples').open=true};
 $('helperCompare').onclick=()=>{revision++;compare=!compare;$('helperConfirm').hidden=true;render()};
 function keep(next){
  try{localStorage.setItem(storage,JSON.stringify(next))}
  catch{return note('Preferences are unavailable. This preview lasts until you close Contour.')}
  saved=next;history.length=0;change(next,'Saved on this device. Your track is unchanged.');
 }
 $('helperKeep').onclick=()=>keep(preview);
 $('helperReset').onclick=()=>keep(defaults);
 $('helperCopy').onclick=async()=>{
  const code=shareLayout(preview),start=revision;
  try{
   await navigator.clipboard.writeText(code);
   if(start===revision)note('Layout copied. A friend can paste it into Contour Wizard and choose Try it.');
  }catch{
   if(start!==revision||compare)return;
   const field=$('helperCode');
   field.value=code;field.hidden=false;field.select();
   note('Press Ctrl+C. Paste the layout into Contour Wizard to try it.');
  }
 };
 $('helperPropose').onclick=()=>{review.reset();$('helperConfirm').hidden=false;$('helperConfirm').scrollIntoView({block:'nearest'})};
 $('helperCancel').onclick=()=>{$('helperConfirm').hidden=true};
 async function online(task){
  if(busy)return;
  busy=true;render();
  try{await task()}catch(error){note(error.message)}
  finally{busy=false;render()}
 }
 $('helperAI').onclick=()=>online(async()=>{
  const text=prompt.value.trim(),start=revision;
  if(!text)return note('Describe the change first.');
  note('Trying your idea…');
  const {patch,guide}=await trackedRequest('idea',{text,settings:preview});
  if(start!==revision||text!==prompt.value.trim())return note('Your idea changed. Try again.');
  if(guide&&Object.hasOwn(guidance,guide))return note(guidance[guide][1]+' No attempt used.');
  apply(patch);
 });
 $('helperSubmit').onclick=()=>online(async()=>{
  if(compare||$('helperConfirm').hidden||!review.evidence())return;
  $('helperConfirm').hidden=true;
  note('Sending proposal…');
  const {number}=await editor.request('submit',{settings:preview,...review.evidence()});
  note(number?'Sent for review. Reference #'+number+'.':'Rehearsal complete. Nothing was published.');
 });
 render();
 return {welcome:welcome.show,refresh(){strip.refresh();studio?.refresh()},draw(view){studio?.draw(view)},
  zoom:delta=>zoomFactor(delta,(compare?saved:preview).zoom)};
}
