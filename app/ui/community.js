import {defaults} from './community_defaults.js';
import {describe,localIdea,settings,readPin} from './community_model.js';
import {roadLab} from './road_lab.js';
import {studio} from './studio.js';

export function workshop({request,visit,clearPin,editor}){
 const $=id=>document.getElementById(id);
 const root=document.createElement('aside');
 root.id='workshop';
 root.hidden=true;
 root.setAttribute('aria-label','Community workshop');
 root.innerHTML=`
  <div class="ws-head"><div><small>COMMUNITY</small><h2>Workshop</h2></div>
   <button id="wsClose" aria-label="Close workshop">×</button></div>
  <div class="ws-tabs"><button id="wsInvent" aria-pressed="false">Invent</button>
   <button id="wsEditor" aria-pressed="true">Editor</button>
   <button id="wsStage" aria-pressed="false">Stage pins</button>
   <button id="wsStudio" aria-pressed="false" hidden>Studio</button></div>
  <div id="wsDev" hidden></div>
  <div id="wsLab" hidden></div>
  <div id="wsApp">
   <form id="wsIdea">
    <label for="wsPrompt">What would make painting easier?</label>
    <div class="ws-row"><input id="wsPrompt" maxlength="240" placeholder="Make the tools bigger" required>
    <button type="submit">Try</button></div>
   </form>
   <div class="ws-options">
    <button data-change="tools:large">Larger tools</button>
    <button data-change="contrast:strong">High contrast</button>
    <button data-change="assets:large">Big thumbnails</button>
    <button data-change="assets:compact">More assets</button>
    <button data-change="labels:large">Larger labels</button>
    <button data-change="zoom:slow">Finer zoom</button>
    <button data-change="zoom:fast">Faster zoom</button>
   </div>
   <p id="wsChanges"></p>
   <div class="ws-row"><button id="wsCompare">See original</button>
   <button id="wsReset">Reset</button></div>
   <div id="wsOnline" hidden>
    <button id="wsAI" hidden>Send description to AI</button>
    <button id="wsSubmit" hidden>Submit public draft PR</button>
    <p id="wsDisclosure"></p>
   </div>
   <p id="wsLocal">Local preview · Resets when Contour restarts.</p>
  </div>
  <div id="wsPins" hidden>
   <label for="wsCode">El Habal · Editable copy</label>
   <input id="wsCode" placeholder="EH1 3042 R tree" maxlength="36">
   <div class="ws-row"><button id="wsLocate">Go to pin</button>
   <button id="wsAdd">Add to painting</button></div>
   <p>Use a Discord pin or type the example above. The map ruler includes 40 m before the start. Undo is available. Save manually.</p>
   <button id="wsRefresh" hidden>Load Discord pins</button>
   <div id="wsList"></div>
  </div>
  <div id="wsStatus" role="status"></div>
 `;
 document.body.append(root);
 const lab=roadLab($('wsLab'),editor,request);
 const dev=studio($('wsDev'),editor,request);
 let loadingStudio;
 const open=document.createElement('button');
 open.textContent='Community workshop…';
 $('menu').append(open);
 const status=t=>{$('wsStatus').textContent=t};
 let current={...defaults},compare=false,busy=false;
 function render(){
  for(const [k,v] of Object.entries(compare?defaults:current))document.body.dataset['ws'+k]=v;
  const changed=describe(current);
  $('wsChanges').textContent=compare?'Original settings':changed||'Original settings';
  $('wsCompare').textContent=compare?'See preview':'See original';
  $('wsCompare').disabled=$('wsReset').disabled=!changed;
  $('wsSubmit').disabled=busy||compare||!changed;
  $('wsAI').disabled=$('wsRefresh').disabled=busy;
  root.querySelectorAll('[data-change]').forEach(b=>{
   const [k,v]=b.dataset.change.split(':');
   b.setAttribute('aria-pressed',String(!compare&&current[k]===v));
  });
 }
 function apply(delta){
  current=settings({...current,...delta});
  compare=false;
  render();
  status('Preview active. Try the controls in the editor.');
 }
 root.onkeydown=e=>{
  e.stopPropagation();
  if(e.key==='Escape') $('wsClose').click();
 };
 function tab(pin,invent=false,code=false){
  lab.leave();dev.leave();
  root.classList.toggle('ws-lab',invent||code);
  $('wsDev').hidden=!code;
  $('wsStudio').setAttribute('aria-pressed',code);
  $('wsLab').hidden=!invent;
  $('wsInvent').setAttribute('aria-pressed',invent);
  root.classList.toggle('ws-stage',pin);
  clearPin();
  $('wsPins').hidden=!pin;
  $('wsApp').hidden=pin||invent||code;
  $('wsEditor').setAttribute('aria-pressed',!pin&&!invent&&!code);
  $('wsStage').setAttribute('aria-pressed',pin);
  status('');
  if(invent)lab.enter();
  if(code)dev.enter();
 }
 $('wsStudio').onclick=()=>tab(false,false,true);
 $('wsInvent').onclick=()=>tab(false,true);
 $('wsStage').onclick=()=>tab(true);
 $('wsEditor').onclick=()=>tab(false);
 $('wsClose').onclick=()=>{
  lab.leave();dev.leave();
  clearPin();
  if(compare){compare=false;render()}
  root.hidden=true;
  $('projectMenu').focus();
 };
 open.onclick=()=>{
  root.hidden=false;
  loadingStudio??=import('./studio_engine.js').then(({default:engine})=>{
   dev.init(engine);$('wsStudio').hidden=false;
  }).catch(()=>{}); // Optional build. Regular desktop works without the engine.
  if(!$('wsDev').hidden){dev.enter();$('csGallery').focus();return}
  if(!$('wsLab').hidden){lab.enter();$('labIdea').focus();return}
  ($('wsPins').hidden?$('wsPrompt'):$('wsCode')).focus();
 };
 $('wsCompare').onclick=()=>{compare=!compare;render();status('')};
 $('wsReset').onclick=()=>{apply(defaults);status('Restored the original settings.')};
 $('wsIdea').onsubmit=e=>{
  e.preventDefault();
  const delta=localIdea($('wsPrompt').value);
  if(Object.keys(delta).length)apply(delta);
  else status('Try changing tool size, asset size, labels, contrast or zoom speed.');
 };
 root.querySelectorAll('[data-change]').forEach(b=>b.onclick=()=>{
  const [key,value]=b.dataset.change.split(':');
  apply({[key]:current[key]===value?defaults[key]:value});
 });
 const code=$('wsCode');
 function checkPin(){
  try{$('wsAdd').disabled=!readPin(code.value).asset}
  catch{$('wsAdd').disabled=true}
 }
 checkPin();
 code.oninput=()=>{clearPin();checkPin();status('')};
 for(const id of ['wsLocate','wsAdd']) $(id).onclick=()=>{
  try{status(visit(readPin(code.value),id==='wsAdd'))}catch(e){status(e.message)}
 };
 async function run(action){
  if(busy)return;
  busy=true;render();status('Working…');
  try{await action()}catch(e){status(e.message)}
  finally{busy=false;render()}
 }
 $('wsAI').onclick=()=>run(async()=>{
  const text=$('wsPrompt').value.trim();
  if(!text)throw Error('Describe a change first.');
  const start=current;
  const {patch}=await request('idea',{text});
  if(current!==start||text!==$('wsPrompt').value.trim())throw Error('Preview changed. Try again.');
  apply(settings(patch,true));
 });
 $('wsSubmit').onclick=()=>{
  const change=describe(current);
  if(!change||compare||!confirm('Create a public Contour draft pull request for '+change+'? Only settings will be published.'))return;
  const preview=current;
  run(async()=>{
   const result=await request('submit',{settings:preview});
   status(result.number?'Public draft PR #'+result.number+' · '+change:'Rehearsal only. No PR created. '+change);
  });
 };
 $('wsRefresh').onclick=()=>run(async()=>{
  const {pins}=await request('pins',{});
  $('wsList').replaceChildren(...pins.map(value=>{
   readPin(value);
   const b=document.createElement('button');
   b.textContent=value;
   b.onclick=()=>{code.value=value;checkPin();$('wsLocate').click()};
   return b;
  }));
  status(pins.length?'Select a pin to inspect it.':'No pins yet.');
 });
 render();
 request('status',{}).then(config=>{
  lab.connect(config);
  dev.connect(config);
  $('wsOnline').hidden=!(config.ai||config.submit);
  $('wsAI').hidden=!config.ai;
  $('wsSubmit').hidden=!config.submit;
  $('wsRefresh').hidden=!config.pins;
  $('wsDisclosure').textContent=[
   config.ai?'AI sends only the description to the host and OpenAI.':'',
   config.submit?'A public PR shares settings only.':''
  ].join(' ');
 }).catch(()=>{}); // Missing service leaves the local tools available.
 return {
  reset(){lab.reset();dev.reset()},
  pick(view,xy){return $('wsDev').hidden?lab.pick(view,xy):dev.pick(view,xy)}
 };
}
