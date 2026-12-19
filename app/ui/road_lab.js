import {sampleRoad,readIdea,shareTool,previewTools,checkTool,starters} from './road_rules.js';
import {communityTools} from './road_tools.js';

const markup=`
 <form id="labForm">
  <label for="labIdea">What should your tool find?</label>
  <textarea id="labIdea" maxlength="640" rows="2" placeholder="Plant trees on downhill bends, or paste a shared tool"></textarea>
  <div class="lab-actions">
   <button type="submit">Try locally</button>
   <button type="button" id="labAI" hidden>Invent with AI</button>
  </div>
  <p id="labPrivacy" hidden>Only the description goes to the host and OpenAI.</p>
 </form>
 <label class="lab-picker">Remix <select id="labTools"></select></label>
 <div id="labPreview" hidden>
  <div class="lab-card">
   <div class="lab-head"><strong id="labTitle"></strong><span id="labCount"></span></div>
   <canvas id="labProfile" aria-label="Elevation profile with matching road points"></canvas>
   <div class="lab-details">
    <button id="labPrev" aria-label="Previous match">‹</button>
    <span id="labPoint"></span>
    <button id="labNext" aria-label="Next match">›</button>
    <button id="labAll">Fit all</button>
   </div>
   <div id="labMetrics" hidden></div>
  </div>
  <label class="lab-slider">Threshold <input id="labLimit" type="range" min="0" max="100"><output id="labLevel"></output></label>
  <label class="lab-slider">Spacing <input id="labSpacing" type="range" min="20" max="500"><output id="labGap"></output></label>
  <div class="lab-actions">
   <select id="labEffect" aria-label="Action"><option value="mark">Mark only</option><option value="tree">Olive trees</option><option value="stones">Rocks</option></select>
   <select id="labSide" aria-label="Placement side"><option value="outside">Outside bend</option><option value="left">Driver left</option><option value="right">Driver right</option></select>
  </div>
  <details id="labEdit">
   <summary>Edit the rule</summary>
   <label>Tool name<input id="labName" maxlength="40"></label>
   <label>Score<textarea id="labRule" maxlength="240" rows="2" spellcheck="false"></textarea></label>
   <p>Positive scores win. Try abs(turn) - limit. Right turns are positive in degrees. Grade and crest use percent. Height, width, m and length use metres.</p>
   <button id="labRun">Test rule</button>
  </details>
  <div class="lab-actions">
   <button id="labUse" hidden>Add to painting</button>
   <button id="labSave">Keep</button>
   <button id="labCopy">Copy</button>
   <button id="labSend" hidden>Submit tool</button>
  </div>
  <textarea id="labShare" aria-label="Shared tool code" rows="3" readonly hidden></textarea>
 </div>
 <div id="labNotice" role="status"></div>
`;

export function roadLab(panel,editor,request){
 panel.innerHTML=markup;
 const get=id=>panel.querySelector('#lab'+id);
 const tell=message=>{get('Notice').textContent=message};
 const tools=[...starters,...communityTools];
 const picker=get('Tools');
 const builds=get('Preview');
 let current=null,survey=null,samples=[],spots=[],index=-1,busy=false,version=0;
 function options(){
  picker.replaceChildren(new Option('Choose a starting tool',''));
  tools.forEach((t,i)=>picker.add(new Option(t.title,i)));
 }
 options();
 function safe(fn){
  try{fn()}catch(error){tell(error.message)}
 }
 function chart(){
  const canvas=get('Profile'),c=canvas.getContext('2d');
  const w=canvas.width=600,h=canvas.height=122;
  const low=Math.min(...samples.map(p=>p.height)),high=Math.max(...samples.map(p=>p.height));
  const x=p=>10+p.m/p.length*(w-20),y=p=>h-14-(p.height-low)/Math.max(high-low,1)*(h-32);
  c.beginPath();
  samples.forEach(p=>c.lineTo(x(p),y(p)));
  c.lineWidth=3;c.strokeStyle='#9bce9b';c.stroke();
  c.lineTo(w-10,h);c.lineTo(10,h);c.fillStyle='#416b52';c.fill();
  spots.forEach((p,i)=>{
   c.beginPath();c.arc(x(p),y(p),i===index?10:5,0,2*Math.PI);
   c.fillStyle=i===index?'#fff':'#ffbf44';c.fill();
  });
 }
 function point(i,focus){
  index=i;
  const p=spots[i];
  get('Point').textContent=p?(i+1)+' / '+spots.length+'    ·    '+(p.m/1000).toFixed(3)+' km':
   spots.length?'Select a match':'No matches';
  get('Metrics').hidden=!p;
  if(p)get('Metrics').textContent=Math.abs(Math.round(p.turn))+'° '+(p.turn>0?'right':'left')+
   ' · '+p.grade.toFixed(1)+'% grade · Map '+(p.s/1000).toFixed(3)+' km';
  chart();
  editor.show(survey,spots,i,focus);
 }
 function showTool(value,fit=true){
  const tool=checkTool(value);
  const live=editor.survey();
  const rows=survey===live?samples:sampleRoad(live);
  const hits=previewTools(tool,rows,live);
  const old=spots[index];
  survey=live;samples=rows;current=tool;spots=hits;version++;
  builds.hidden=false;
  get('Share').hidden=true;
  get('Title').textContent=tool.title;
  get('Count').textContent=hits.length===64?'Top 64':hits.length+' found';
  get('Limit').value=get('Level').textContent=tool.limit;
  get('Spacing').value=tool.spacing;
  get('Gap').textContent=tool.spacing+' m';
  get('Effect').value=tool.effect;
  for(const id of ['Limit','Spacing','Effect'])get(id).disabled=false;
  get('Side').value=tool.side;
  get('Side').disabled=tool.effect==='mark';
  get('Use').hidden=tool.effect==='mark';
  get('Name').value=tool.title;
  get('Rule').value=tool.rule;
  get('Prev').disabled=get('Next').disabled=get('Use').disabled=!spots.length;
  get('Send').disabled=busy||!spots.length;
  get('Save').disabled=get('Copy').disabled=false;
  const retained=old&&!fit?spots.findIndex(p=>p.s===old.s):-1;
  point(retained,fit?'all':'keep');
  tell(!hits.length?'No matches. Try changing the threshold.':tool.effect==='mark'?
   'Preview only. Pick a gold marker on the map or elevation profile to zoom in.':
   'Proposed locations. Adding checks ground and clearance. Undo as one edit, then save manually.');
 }
 function navigate(i){
  if(spots.length)safe(()=>point(i,'one'));
 }
 get('Next').onclick=()=>navigate((index+1)%spots.length);
 get('Prev').onclick=()=>navigate(index<=0?spots.length-1:index-1);
 get('All').onclick=()=>safe(()=>point(-1,'all'));
 get('Profile').onclick=e=>{
  if(!spots.length)return;
  const pos=(e.offsetX/get('Profile').clientWidth*600-10)/580*samples[0].length;
  navigate(spots.reduce((k,p,i)=>Math.abs(p.m-pos)<Math.abs(spots[k].m-pos)?i:k,0));
 };
 function remix(){
  safe(()=>showTool({...current,limit:+get('Limit').value,spacing:+get('Spacing').value,
   effect:get('Effect').value,side:get('Side').value},false));
 }
 function pending(){
  version++;
  get('Share').hidden=true;
  for(const id of ['Use','Save','Copy','Send','Limit','Spacing','Effect','Side'])get(id).disabled=true;
  tell('Test the edited rule before using it.');
 }
 get('Name').oninput=get('Rule').oninput=pending;
 for(const id of ['Limit','Spacing','Effect','Side'])get(id).oninput=remix;
 picker.onchange=()=>{if(picker.value!=='')safe(()=>showTool(tools[+picker.value]))};
 get('Form').onsubmit=e=>{
  e.preventDefault();
  safe(()=>{
   const text=get('Idea').value.trim();
   showTool(readIdea(text));picker.value='';
   if(text.startsWith('Contour/1 '))get('Idea').value='';
  });
 };
 get('Run').onclick=()=>safe(()=>showTool({...current,rule:get('Rule').value,title:get('Name').value}));
 get('Copy').onclick=async()=>{
  const tool=current,code=shareTool(tool);
  try{
   await navigator.clipboard.writeText(code);
   if(current===tool)tell('Tool copied. Paste in Discord. Friends paste it above and choose Try locally.');
  }catch{
   if(current!==tool)return;
   const field=get('Share');
   field.value=code;field.hidden=false;field.select();
   tell('Copy the selected line. Friends paste it above and choose Try locally.');
  }
 };
 get('Save').onclick=()=>safe(()=>{
  if(tools.length>=starters.length+communityTools.length+20)throw Error('Session shelf full.');
  if(tools.some(t=>JSON.stringify(t)===JSON.stringify(current)))throw Error('This version is already on the shelf.');
  tools.push(current);options();picker.value=tools.length-1;
  tell('Kept for this session. Find it under Remix.');
 });
 get('Use').onclick=()=>safe(()=>{
  const result=editor.apply(survey,current,spots);
  tell('Added '+result.added+' · Skipped '+result.skipped+' blocked or duplicate spots. Save manually.');
 });
 async function task(fn){
  if(busy)return;
  busy=true;get('AI').disabled=get('Send').disabled=true;
  try{await fn()}catch(error){tell(error.message)}
  finally{
   busy=false;get('AI').disabled=false;get('Send').disabled=!spots.length||get('Limit').disabled;
  }
 }
 get('AI').onclick=()=>task(async()=>{
  const text=get('Idea').value.trim();
  if(!text||text.length>240||text.startsWith('Contour/'))throw Error('Use a description of 1–240 characters for AI. Paste shared tools with Try locally.');
  const start=version;
  tell('Writing and testing a road rule…');
  const {tool}=await request('invent',{text});
  if(start!==version||text!==get('Idea').value.trim())throw Error('Your preview changed. Try again.');
  showTool(tool);picker.value='';
 });
 get('Send').onclick=()=>task(async()=>{
  const tool=current;
  if(!tool||!spots.length||editor.survey()!==survey)return;
  if(!confirm('Propose this tool in a public draft PR? Review every field. Your description and road stay private from GitHub.\n\n'+JSON.stringify(tool,null,2)))return;
  tell('Checking tool and preparing the proposal…');
  const {number}=await request('propose',{tool});
  tell(number?'Public draft PR #'+number+' · '+tool.title:'Rehearsal complete. Nothing published.');
 });
 function leave(){
  version++;editor.clear();
 }
 return {
  pick(view,[x,y]){
   if(view.survey!==survey||panel.hidden)return false;
   let best=-1,near=15;
   spots.forEach((p,i)=>{
    const [px,py]=view.pixel(p.x,p.y);
    const distance=Math.hypot(px-x,py-y);
    if(distance<near){near=distance;best=i}
   });
   if(best<0)return false;
   navigate(best);return true;
  },
  enter(){
   if(!current)safe(()=>showTool(starters[0]));
   else safe(()=>showTool(current));
  },
  leave,
  reset(){
   leave();
   builds.hidden=true;current=null;survey=null;spots=[];samples=[];index=-1;
   picker.value='';
   tell('Choose a tool to preview this road.');
  },
  connect(config){
   get('AI').hidden=get('Privacy').hidden=!config.ai;
   get('Send').hidden=!config.submit;
  }
 };
}

export function drawLab(view,overlay){
 if(!overlay||overlay.survey!==view.survey||view.mode!=='plan')return;
 const c=view.ctx;
 c.save();c.setTransform(view.dpr,0,0,view.dpr,0,0);
 c.textAlign='center';c.textBaseline='middle';c.font='bold 11px "Segoe UI"';
 const dense=overlay.spots.length>24&&view.z<1;
 function marker(p,i,active){
  const [x,y]=view.pixel(p.x,p.y),r=active?14:dense?5:10;
  if(x<-20||x>view.w+20||y<-20||y>view.h+20)return;
  c.lineWidth=active?3:1.8;
  c.fillStyle=active?'#233e31':'#ffc54a';c.strokeStyle=active?'#ffc54a':'#233e31';
  c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fill();c.stroke();
  if(!dense||active){
   c.fillStyle=active?'#fff':'#162d23';c.fillText(String(i+1),x,y);
  }
 }
 overlay.spots.forEach((p,i)=>{if(i!==overlay.index)marker(p,i,false)});
 if(overlay.index>=0)marker(overlay.spots[overlay.index],overlay.index,true);
 c.restore();
}
