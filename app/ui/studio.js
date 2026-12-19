import {sampleRoad} from './road_rules.js';
import {checkSource,measurements,validatePanel} from './studio_contract.js';
import {examples,rain} from './studio_examples.js';

export function studio(root,editor,request){
 root.innerHTML=`
  <div class="ws-row"><select id="csGallery" aria-label="Choose a panel"></select>
    <button id="csFit">Fit road</button></div>
  <div id="csPreview" hidden>
   <div class="cs-card">
    <small>LIVE PREVIEW</small>
    <h3 id="csTitle"></h3>
    <canvas id="csPlot" width="600" height="112" aria-hidden="true"></canvas>
    <div id="csStats"></div>
    <p id="csSummary"></p>
   </div>
   <div id="csSliders"></div>
   <div id="csMarkers"></div>
  </div>
  <button id="csRain" hidden>+ Add a rain penalty slider</button>
  <div id="csPrompt" hidden>
   <label for="csIdea">What would you change?</label>
   <input id="csIdea" maxlength="240" placeholder="Add a rain penalty slider">
   <button id="csGenerate">Remix with AI</button>
   <p>Sends your request and the code below to the host and OpenAI. Leave out private details.</p>
  </div>
  <details id="csEdit">
   <summary>Remix the code</summary>
   <p>Change the calculation or paste a friend's panel. Run locally to see the result.</p>
   <textarea rows="9" id="csSource" maxlength="5200" spellcheck="false" aria-label="Panel JavaScript"></textarea>
   <div class="ws-row"><button id="csRun">Run locally</button><button id="csUndo">Restore</button></div>
  </details>
  <div id="csStatus" role="status"></div>
  <div class="ws-row"><button id="csKeep">Keep in session</button><button id="csSubmit" hidden>Submit draft PR</button></div>
  <p>Read-only road sample · Changes last until restart.</p>
  <details><summary>Engine credits</summary><pre id="csCredits"></pre></details>`;
 const get=id=>root.querySelector('#cs'+id);
 const say=text=>{get('Status').textContent=text};
 const source=get('Source'),gallery=get('Gallery');
 let engine,survey,spots=[],active=false,revision=0,worker,timeout,debounce;
 let good='',previous='',values=[],ready=false,pending=false,edited=false;
 const entries=examples.slice();
 function add(entry){
  gallery.add(new Option(entry.title,String(gallery.length)));
 }
 function enabled(){
  const clean=ready&&good===source.value;
  get('Rain').hidden=!clean||good!==examples[0].source;
  get('Submit').disabled=!clean||pending;
  get('Keep').disabled=!clean||entries.some(t=>t.source===good)||entries.length>=64;
  get('Generate').disabled=pending;
  get('Undo').disabled=!(good&&source.value!==good||previous);
  get('Fit').disabled=!ready;
 }
 function stop(){
  revision++;
  clearTimeout(timeout);clearTimeout(debounce);
  worker?.terminate();worker=null;
 }
 function clear(){
  stop();ready=false;spots=[];editor.clear();
  get('Preview').hidden=true;enabled();
 }
 function fail(error){
  clear();say(error.message);get('Edit').open=true;
 }
 function focus(i){
  try{
   editor.show(survey,spots,i,i<0?'all':'one');
   [...get('Markers').children].forEach((b,n)=>b.setAttribute('aria-pressed',i===n));
  }catch(error){fail(error)}
 }
 function draw(panel,update){
  get('Title').textContent=panel.title;
  get('Summary').textContent=panel.summary;
  const canvas=get('Plot'),c=canvas.getContext('2d'),a=panel.plot;
  canvas.hidden=a.length<2;
  c.clearRect(0,0,600,112);
  const low=Math.min(...a),range=Math.max(...a)-low||1;
  if(a.length>1){
   c.beginPath();
   a.forEach((v,i)=>c.lineTo(i*600/(a.length-1),102-92*(v-low)/range));
   c.strokeStyle='#ffce65';c.lineWidth=3;c.stroke();
   c.lineTo(600,112);c.lineTo(0,112);c.closePath();c.fillStyle='#ffce6526';c.fill();
  }
  get('Stats').replaceChildren(...panel.stats.map(stat=>{
   const d=document.createElement('div'),v=document.createElement('strong');
   v.textContent=stat.value;d.append(stat.name,v);return d;
  }));
  const sliders=get('Sliders'),schema=JSON.stringify(panel.sliders);
  if(!update||sliders.dataset.schema!==schema){
   sliders.dataset.schema=schema;
   sliders.replaceChildren(...panel.sliders.map((s,i)=>{
    const label=document.createElement('label'),control=document.createElement('input');
    const value=document.createElement('output');
    Object.assign(control,{type:'range',min:s.min,max:s.max,step:s.step,value:values[i]??s.initial});
    value.textContent=control.value;
    control.oninput=()=>{
     values=[...sliders.querySelectorAll('input')].map(el=>el.valueAsNumber);
     value.textContent=control.value;
     stop();ready=false;enabled();
     debounce=setTimeout(()=>run(true),75);
    };
    label.append(s.name,control,value);return label;
   }));
  }
  get('Markers').replaceChildren(...panel.stops.map((s,i)=>{
   const b=document.createElement('button');
   b.textContent=(i+1)+' · '+s.name;b.title=Math.round(s.m)+' m from start';
   b.onclick=()=>focus(i);return b;
  }));
 }
 function run(update=false){
  stop();
  const rev=revision,code=source.value;
  ready=false;enabled();
  if(!update)values=[];
  try{
   checkSource(code);
   survey=editor.survey();
   const samples=sampleRoad(survey),input={...measurements(samples),values};
   const url=URL.createObjectURL(new Blob([engine.worker],{type:'text/javascript'}));
   try{worker=new Worker(url)}finally{URL.revokeObjectURL(url)}
   timeout=setTimeout(()=>fail(Error('Preview timed out.')),3000);
   worker.onerror=e=>{
    e.preventDefault();
    if(rev===revision)fail(Error('Preview worker unavailable.'));
   };
   worker.onmessage=({data})=>{
    if(revision!==rev||!active)return;
    stop();
    try{
     if(data.error)throw Error(data.error);
     const panel=validatePanel(data.panel,input.length);
     spots=panel.stops.map(p=>{
      const s=Math.min(survey.stage.length,samples[0].s+p.m),[x,y]=survey.at(s);
      return {s,x,y};
     });
     editor.show(survey,spots,-1,update?'keep':'all');
     draw(panel,update);
     if(code!==good){previous=good;good=code}
     edited=false;ready=true;get('Preview').hidden=false;enabled();say('');
    }catch(error){fail(error)}
   };
   worker.postMessage({source:code,input});
  }catch(error){fail(error)}
 }
 gallery.onchange=()=>{edited=false;source.value=entries[gallery.selectedIndex].source;run()};
 get('Rain').onclick=()=>{source.value=rain;run()};
 get('Fit').onclick=()=>focus(-1);
 source.oninput=()=>{edited=true;clear();say('Run to preview your edits.')};
 get('Run').onclick=()=>run();
 get('Undo').onclick=()=>{source.value=source.value===good?previous:good;run()};
 get('Keep').onclick=()=>{
  const item={title:get('Title').textContent+' · local',source:good};
  entries.push(item);add(item);gallery.selectedIndex=entries.length-1;enabled();
  say('Kept in the panel menu for this session.');
 };
 async function send(action,data){
  pending=true;enabled();
  const rev=revision;
  try{
   const result=await request(action,data);
   if(!active)return;
   if(action==='submitPanel'){
    say(result.number?'Public draft PR #'+result.number:'Rehearsal complete. Nothing published.');
   }else if(rev===revision&&data.text===get('Idea').value.trim()){
    source.value=checkSource(result.source);run();
   }else say('Preview changed. Try the remix again.');
  }catch(error){if(active)say(error.message)}
  finally{pending=false;enabled()}
 }
 get('Generate').onclick=()=>{
  const text=get('Idea').value.trim();
  if(!text)return say('Describe a change first.');
  say('Writing a new panel…');send('code',{text,source:source.value});
 };
 get('Submit').onclick=()=>{
  if(!ready||source.value!==good)return;
  get('Edit').open=true;
  if(!confirm('Publish this entire panel source in a public Contour draft PR? Check for private information before sharing.\n\n'+good))return;
  say('Checking panel…');send('submitPanel',{source:good});
 };
 return {
  init(bundle){
   engine=bundle;entries.push(...engine.gallery);entries.forEach(add);
   get('Credits').textContent=engine.license;
   source.value=entries[0].source;
  },
  connect(config){
   get('Prompt').hidden=!(config.studio&&config.ai);
   get('Submit').hidden=!(config.studio&&config.submit);
  },
  enter(){active=true;if(!edited)run()},
  leave(){active=false;clear()},
  reset(){clear();survey=null;say('Select a panel to preview the new road.')},
  pick(view,[x,y]){
   if(!active||!ready||view.survey!==survey)return false;
   let index=-1,near=15;
   spots.forEach((p,i)=>{
    const [u,v]=view.pixel(p.x,p.y),d=Math.hypot(x-u,y-v);
    if(d<near){index=i;near=d}
   });
   if(index<0)return false;
   focus(index);return true;
  }
 };
}
