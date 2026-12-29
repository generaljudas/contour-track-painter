import {routePath,strip} from './replay_map.js';
import {Survey} from './map.js';
import {ReplayDriver,readPacket} from './replay_driver.js';
import {atShot,cues,focal,savedCues,warnings} from './replay_math.js';
import {clamp,parsePacket} from './driver_math.js';

const $=id=>document.getElementById('film'+id);
const pad=n=>String(n).padStart(2,'0');
const metres=n=>n.toLocaleString('en-US',{maximumFractionDigits:0})+' m';
const km=n=>(n/1000).toFixed(2)+' km';
const svg=path=>'<svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" fill="none"><path d="'+path+'"/></svg>';
const play=svg('M6 4L20 12 6 20Z'),pause=svg('M8 5V19M16 5V19');
const prev=svg('M6 5V19M18 5L8 12 18 19Z'),next=svg('M18 5V19M6 5L16 12 6 19Z');
const loop=svg('M5 7H20L17 4M20 7V14M19 17H4L7 20M4 17V10');
const star=svg('M12 2.6L15 8.7 21.6 9.7 16.8 14.3 18 21 12 17.8 6 21 7.2 14.3 2.4 9.7 9 8.7Z');
const camera=svg('M3 8H15V20H3ZM15 12L21 8V20L15 16M6 4H12');
const expand=svg('M8 4H4V8M16 4H20V8M20 16V20H16M4 16V20H8');
const retry=svg('M20 11A8 8 0 1 0 18 17M20 5V11H14');
const blink=svg('M12 5C6 5 3 10 2 12C3 14 6 19 12 19C18 19 21 14 22 12C21 10 18 5 12 5ZM9.5 12A2.5 2.5 0 1 0 14.5 12A2.5 2.5 0 1 0 9.5 12');
const icons={power:'Power line',field:'Field',hay:'Hay bales',solar:'Solar panels',house:'House',cabin:'Cabin',farm:'Farm',timber:'Timber'};
const tool=(id,label,image,extra='')=>'<button type="button" class="filmIcon" id="film'+id+'" aria-label="'+label+'" title="'+label+'" '+extra+'>'+image+'</button>';
let current,driver,dialog;

function mount(){
 if(dialog)return;
 dialog=document.createElement('dialog');
 dialog.id='filmReview';
 dialog.setAttribute('aria-labelledby','filmTitle');
 dialog.innerHTML=`
  <div class="filmHead">
   <div class="filmLogo">${camera}</div>
   <div class="filmName"><strong id="filmTitle">Replay cameras</strong><span id="filmDraft"></span></div>
   <div id="filmSource">Built draft</div>
   <button id="filmKeys" title="Controls and preview limits" aria-label="Controls and preview limits" aria-expanded="false">?</button>
   <button id="filmDone" type="button">Done</button>
  </div>
  <section id="filmHelp" hidden>
   <strong>Review the built draft</strong>
   <p>Shots use the archived camera positions and lens keys. The car, speed, lighting and materials are approximations. Verify tracking and focus in a fresh ACR replay.</p>
   <p>Distances include the approach. Amber marks flag possible obstructions. Mint marks suggest where a landmark could enter the frame. Check for intervening trees and terrain.</p>
   <div><kbd>Space</kbd> Play or pause &nbsp; <kbd>↑ ↓</kbd> Change shot &nbsp; <kbd>← →</kbd> Move 2 m &nbsp; <kbd>Shift</kbd> Fine steps &nbsp; <kbd>S</kbd> Star &nbsp; <kbd>F</kbd> Expand &nbsp; <kbd>Esc</kbd> Close</div>
  </section>
  <div class="filmBoard">
   <div class="filmPlayer">
    <div id="filmStage">
     <div id="filmFrame">
      <canvas id="filmCanvas" aria-label="Approximate 3D view from this replay camera"></canvas>
      <canvas id="filmMap" hidden aria-label="Plan of the road, car and camera"></canvas>
      <div id="filmLegend"><span id="filmNumber"></span><span id="filmLens"></span></div>
      <span id="filmLoading" role="status"></span>
     </div>
     <div id="filmMessage" role="status"><strong id="filmMessageTitle"></strong><span id="filmMessageText"></span>
      <button id="filmRetry" hidden>${retry} Try again</button></div>
    </div>
    <div class="filmControls">
     <div class="filmDetails">
      <strong id="filmTag">Opening camera track…</strong><span id="filmSpan"></span>
      <button id="filmCheck" type="button" hidden></button>
      <button id="filmSite" type="button" hidden>Landmark</button>
      <button id="filmPass" title="Jump to the camera's middle zoom key">Pass</button>
      ${tool('Pin','Star this shot (S)',star,'aria-pressed="false"')}
     </div>
     <div class="filmTrack">
      <canvas id="filmRisk" aria-hidden="true"></canvas>
      <input type="range" id="filmStrip" min="0" max="1" step="0.01" value="0" aria-label="Position within this shot">
     </div>
     <div class="filmTransport">
      <div class="filmGroup">
       ${tool('Prev','Previous shot (↑)',prev)}
       ${tool('Play','Play (Space)',play)}
       ${tool('Next','Next shot (↓)',next)}
       ${tool('Loop','Repeat this shot',loop,'aria-pressed="false"')}
      </div>
      <select id="filmSpeed" aria-label="Preview speed" title="Constant preview speed">
       <option value="30">30 km/h</option><option value="60">60 km/h</option>
       <option value="90" selected>90 km/h</option><option value="120">120 km/h</option>
      </select>
      <label class="filmAt" title="Jump anywhere on the route, in metres"><input id="filmDistance" type="number" step="0.01" min="0" aria-label="Route distance in metres"><span>m</span></label>
      <span class="filmGrow"></span>
      <select id="filmLane" title="Reference driving line" aria-label="Reference driving line">
       <option value="-0.55">Left</option><option value="0" selected>Centre</option><option value="0.55">Right</option>
      </select>
      ${tool('Car','Reference car (C)',blink,'aria-pressed="true"')}
      ${tool('Wide','Expand monitor (F)',expand,'aria-pressed="false"')}
     </div>
     <div class="filmBottom">
      <span id="filmMode">Framing preview</span>
      <button id="filmActors" type="button" aria-pressed="true">Crowd</button>
      <button id="filmPlan" type="button" aria-pressed="false">Map</button>
     </div>
    </div>
   </div>
   <div class="filmShelf">
    <div class="filmBrowser">
     <div class="filmHeading"><strong>Shot list</strong><span id="filmCount"></span>
      <button id="filmCopy" type="button" title="Copy the filtered list as replay cues">Copy list</button></div>
     <div class="filmSummary" id="filmSummary"></div>
     <div class="filmPath"><canvas id="filmRoute" aria-label="Route map. Click to jump to a location."></canvas>
      <span id="filmRouteLength"></span></div>
     <div class="filmFilters">
      <select id="filmFilter" aria-label="Filter shot list"></select>
      <input id="filmFind" type="search" placeholder="Find" aria-label="Find a shot number or name">
     </div>
     <button id="filmScout" type="button" hidden aria-pressed="false" title="Narrow the suggestions by checking the survey and painted scenery">Check sight lines</button>
    </div>
    <div id="filmList" aria-label="Replay shots" tabindex="-1"></div>
   </div>
  </div>
  <div id="filmCopied" role="status" hidden></div>
  <div id="filmText" hidden><strong>Copy the selected cues</strong>
   <textarea id="filmClipboard" readonly aria-label="Replay cues"></textarea><button id="filmHide">Close</button></div>
 `;
 document.body.append(dialog);
 dialog.addEventListener('close',()=>{
  // A queued close can arrive after the user has reopened the review.
  if(dialog.open)return;
  current?.dispose();current=null;
 });
 dialog.addEventListener('cancel',event=>{
  if(!$('Text').hidden||!$('Help').hidden){
   event.preventDefault();$('Text').hidden=true;$('Help').hidden=true;$('Keys').setAttribute('aria-expanded','false');
  }
 });
 dialog.addEventListener('keydown',event=>current?.key(event));
 $('Done').onclick=()=>dialog.close();
 $('Keys').onclick=()=>{
  $('Help').hidden=!$('Help').hidden;$('Keys').setAttribute('aria-expanded',String(!$('Help').hidden));
 };
 $('Hide').onclick=()=>{$('Text').hidden=true;$('Copy').focus()};
 const observer=new ResizeObserver(()=>current?.redraw());
 for(const id of ['Stage','Route','Risk'])observer.observe($(id));
 document.addEventListener('visibilitychange',()=>{if(document.hidden)current?.stop()});
}

function title(info,shot){
 if(shot.number===1)return 'Start approach';
 if(shot.number===info.shots.length)return 'Finish runoff';
 const [start,end]=info.timing_m||[];
 if(start>=shot.start_m&&start<shot.end_m)return 'Start line';
 if(end>=shot.start_m&&end<shot.end_m)return 'Flying finish';
 const site=icons[shot.sites?.[0]?.kind];
 if(site)return site;
 if(shot.sweep_deg>=32&&Math.abs(shot.turn_deg)<shot.sweep_deg*.52)return 'Linked bends';
 if(shot.sweep_deg>=24){
  const side=shot.turn_deg>0?'right':'left';
  if(shot.sweep_deg>118)return 'Tight '+side;
  return side==='left'?'Left bend':'Right bend';
 }
 return shot.rise_m>5?'Climb':shot.rise_m< -5?'Descent':'Open section';
}
const check=s=>!!(s.events||s.terrain);
const heading=shot=>shot.offset_m==null?'':(shot.offset_m<0?'Left':'Right')+' bank';


function url(action,job,extra={}){
 return '/api/driver/replay-'+action+'?'+new URLSearchParams({id:job.id,plan:job.plan.plan_id,...extra});
}

async function matchingSurvey(info,active,signal){
 if(active?.stage.key===info.stage&&active.stage.revision===info.revision)return active;
 const key=encodeURIComponent(info.stage);
 const [a,b]=await Promise.all(['stage','terrain'].map(endpoint=>fetch('/api/'+endpoint+'?key='+key,{signal})));
 if(!a.ok||!b.ok)throw Error('Reopen the original survey to see this build in 3D.');
 const data=await a.json();
 if(data.revision!==info.revision)throw Error('The current survey differs from this build.');
 return new Survey(data,await b.arrayBuffer());
}

class Review {
 constructor(job,survey,rpc){
  this.rpc=rpc;
  this.job=job;
  this.survey=survey;
  this.abort=new AbortController();
  this.keyName='contour.replay.shots.'+job.id+'.'+job.plan.plan_id;
  this.starred=new Map();
  this.cache=new Map();
  this.ticket=0;
  this.pressed={Car:true,Actors:true,Wide:false,Plan:false,Loop:false};
  this.items=new Map();
 }
 active(){return current===this&&dialog.open&&!this.abort.signal.aborted}
 dispose(){
  this.abort.abort();
  this.stop();
  clearTimeout(this.toastTimer);
  clearTimeout(this.switchTimer);
  clearTimeout(this.prefetch);
  cancelAnimationFrame(this.raf);
  this.cache.clear();
  driver?.resetScene();
  $('List').replaceChildren();
  $('Clipboard').value='';
  this.info=this.path=this.shot=this.survey=this.filtered=this.routeAt=this.mapAt=null;
  this.checked=this.possible=this.prev=this.next=null;
  this.items.clear();
 }
 bind(){
  $('Prev').onclick=()=>this.change(-1);
  $('Next').onclick=()=>this.change(1);
  $('Pin').onclick=()=>this.star();
  $('Play').onclick=()=>this.play();
  $('Pass').onclick=()=>this.seek(this.shot.pass_m);
  $('Check').onclick=()=>this.visit();
  $('Site').onclick=()=>this.landmark();
  $('Filter').onchange=()=>this.buildList();
  $('Find').oninput=()=>this.buildList();
  $('Find').onkeydown=e=>{
   if(e.key==='Enter'&&this.filtered?.length){
    e.preventDefault();this.select(this.filtered[0]);$('Strip').focus();
   }
  };
  $('Strip').oninput=()=>this.seek(Number($('Strip').value),this.shot);
  $('Distance').onfocus=()=>this.stop();
  $('Distance').onchange=()=>{
   const n=$('Distance').valueAsNumber;
   this.seek(Number.isFinite(n)?clamp(n,0,this.info.length_m):this.at);
   $('Distance').value=this.at.toFixed(2);
  };
  $('Distance').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('Distance').blur();$('Strip').focus()}};
  $('Lane').onchange=()=>this.redraw();
  $('Copy').onclick=()=>this.copy();
  $('Scout').onclick=()=>this.scout();
  $('Scout').disabled=false;$('Scout').hidden=true;$('Scout').textContent='Check sight lines';
  $('Scout').setAttribute('aria-pressed','false');
  $('Retry').onclick=()=>this.retry();
  $('Map').onclick=e=>this.mapAt&&this.seek(this.mapAt(e.offsetX,e.offsetY));
  $('Route').onclick=e=>this.routeAt&&this.seek(this.routeAt(e.offsetX,e.offsetY));
  for(const id of Object.keys(this.pressed)){
   $(id).onclick=()=>this.toggle(id);
   $(id).setAttribute('aria-pressed',String(this.pressed[id]));
  }
  $('Text').hidden=$('Help').hidden=$('Copied').hidden=$('Site').hidden=$('Check').hidden=true;
  $('Keys').setAttribute('aria-expanded','false');
  $('Strip').value=0;$('Lane').value='0';$('Find').value='';
  $('Filter').replaceChildren();$('List').replaceChildren();
  $('Summary').textContent='';$('Count').textContent='';$('RouteLength').textContent='';
  for(const id of ['Tag','Span','Mode','Lens','Number','Loading'])$(id).textContent='';
  $('Plan').disabled=false;$('Car').disabled=$('Actors').disabled=$('Lane').disabled=false;
  $('Draft').textContent=this.job.draft_name;
  $('Source').textContent=this.job.status==='installed'?'Installed build':'Built draft';
  dialog.dataset.wide='false';dialog.dataset.ready='false';
  $('Map').hidden=true;$('Canvas').hidden=false;
  $('Play').innerHTML=play;
 }
 async open(){
  this.bind();
  if(!dialog.open)dialog.showModal();
  this.message('Checking camera track','Reading the archived lens keys and camera positions…');
  try{
   const packet=await readPacket(url('line',this.job),this.abort.signal);
   if(!this.active())return;
   const info=packet.info;
   if(info.plan_id!==this.job.plan.plan_id||info.id!==this.job.id)throw Error('The build has changed. Reopen Build & Install.');
   this.path=packet.floats(4*info.points);
   this.info=info;
   this.possible=info.shots.map(s=>s.sites||[]);
   this.marks=warnings(info);
   try{this.starred=savedCues(info,JSON.parse(localStorage.getItem(this.keyName)||'[]'))}catch{}
   const measured=info.coverage.state==='measured';
   $('Summary').textContent=measured?
    (this.marks.length?this.marks.length+(this.marks.length===1?' place':' places')+' to check':'No flagged centre views'):
    info.coverage.state==='retained'?'Kept cameras · car view unmeasured':'Car view unmeasured';
   $('Summary').title=measured?
    'The scene check flagged a centre, majority or terrain obstruction. Verify the actual playback.':
    'This build has no current mesh coverage check. The stored positions and lens keys are available.';
   $('Summary').dataset.risk=String(!!this.marks.length);
   $('RouteLength').textContent=km(info.length_m);
   $('Distance').max=info.length_m;
   this.buildList();
   dialog.dataset.ready='true';
   this.select(info.shots[0]);
   await this.openDriver();
  }catch(e){
   if(this.active())this.fail('Camera review unavailable',e);
  }
 }
 async openDriver(){
  try{
   const survey=await matchingSurvey(this.info,this.survey,this.abort.signal);
   if(!this.active())return;
   driver??=new ReplayDriver($('Canvas'),()=>current?.redraw(),()=>{},error=>current?.fallback(error));
   driver.open({survey,station:0},{doc:this.info.surface});
   this.started=true;
   if(!this.pressed.Plan)this.showShot();
  }catch(error){this.fallback(error.message)}
 }
 fallback(reason){
  if(!this.active()||!this.info)return;
  this.fallbackReason=reason;
  this.toggle('Plan',true);
  $('Plan').disabled=true;
  this.toast('Map only · '+reason,6500);
 }
 message(title,text,retry=false){
  $('MessageTitle').textContent=title;$('MessageText').textContent=text;
  $('Message').hidden=!title;$('Retry').hidden=!retry||!!this.fallbackReason;
 }
 fail(summary,error){
  this.stop();
  this.message(summary,error.message||String(error),true);
 }
 retry(){
  if(!this.shot){this.info=null;this.open();return}
  if(this.fallbackReason){dialog.close();return}
  this.stop();this.cache.delete(this.shot.number);
  this.showShot();
 }
 toast(text,delay=2000){
  $('Copied').textContent=text;$('Copied').hidden=false;
  clearTimeout(this.toastTimer);
  this.toastTimer=setTimeout(()=>{$('Copied').hidden=true},delay);
 }
 toggle(id,value=!this.pressed[id]){
  this.pressed[id]=value;
  $(id).setAttribute('aria-pressed',String(value));
  if(id==='Wide')dialog.dataset.wide=String(value);
  if(id==='Plan'){
   $('Map').hidden=!value;$('Canvas').hidden=value;
   $('Car').disabled=$('Actors').disabled=$('Lane').disabled=value;
   if(value){
    this.ticket++;
    clearTimeout(this.switchTimer);clearTimeout(this.prefetch);
    this.pending=false;this.message('','');
   }else if(this.started)this.showShot();
   else this.message('Opening 3D','Reading the original survey…');
  }
  this.redraw();
 }
 star(){
  if(!this.shot)return;
  const n=this.shot.number;
  if(this.starred.has(n))this.starred.delete(n);
  else {
   this.starred.set(n,this.at);
   this.toast('Starred camera '+pad(n)+' at '+this.at.toFixed(2)+' m');
  }
  try{
   if(this.starred.size)localStorage.setItem(this.keyName,JSON.stringify([...this.starred]));
   else localStorage.removeItem(this.keyName);
  }catch{this.toast('Stars will last until this window closes.')}
  this.buildList();this.labels();
 }
 buildList(){
  if(!this.info)return;
  const all=this.info.shots;
  const types={
   all:['All shots',()=>true],
   checks:['To check',check],
   stars:['Starred',s=>this.starred.has(s.number)],
   bends:['Bends',s=>s.sweep_deg>=45],
   sites:['Landmarks',s=>s.sites?.length],
   straights:['Open',s=>s.sweep_deg<24],
  };
  const key=$('Filter').value||'all';
  $('Scout').hidden=key!=='sites'||!this.possible.some(s=>s.length);
  $('Filter').replaceChildren(...Object.entries(types).map(([k,[label,predicate]])=>
   new Option(label+' ('+all.filter(predicate).length+')',k)));
  $('Filter').value=key;
  const term=$('Find').value.toLowerCase().trim().replace(/^#/,'');
  const match=s=>!term||(/^\d+$/.test(term)?s.number===+term:
   [title(this.info,s),heading(s),...(s.sites||[]).map(cue=>icons[cue.kind])].join(' ').toLowerCase().includes(term));
  const shots=this.filtered=all.filter(s=>types[key][1](s)&&match(s));
  $('Count').textContent=shots.length===all.length?all.length:shots.length+' / '+all.length;
  $('Copy').disabled=!shots.length;
  $('Copy').textContent=key==='stars'?'Copy stars':'Copy list';
  const list=document.createDocumentFragment();
  this.items.clear();
  for(const s of shots){
   const item=document.createElement('button');
   item.type='button';item.className='filmRow';
   item.dataset.shot=s.number;item.dataset.risk=String(check(s));
   const cue=this.suggest(s);
   const label=key==='sites'&&cue?icons[cue.kind]:title(this.info,s);
   const detail=key==='sites'&&cue?km(cue.at_m)+'  ·  '+cue.side:key==='stars'?
    this.starred.get(s.number).toFixed(2)+' m':[km(s.start_m),metres(s.end_m-s.start_m)].join('  ·  ');
   item.title=label+' · '+detail+(s.sites?.length?' · Possible framing of '+s.sites.map(c=>icons[c.kind]).join(', '):'');
   item.setAttribute('aria-label','Shot '+s.number+', '+label+', '+detail+(check(s)?', check view':'')+(this.starred.has(s.number)?', starred':''));
   item.innerHTML='<span class="filmIdx">'+pad(s.number)+'</span><span class="filmName"><strong>'+label+'</strong><small>'+detail+'</small></span>'+
    (check(s)?'<span class="filmFlag">!</span>':'')+(this.starred.has(s.number)?'<span class="filmGold">'+star+'</span>':'');
   item.onclick=()=>this.select(s);
   this.items.set(s.number,item);
   list.append(item);
  }
  if(!shots.length){
   const empty=document.createElement('div');empty.className='filmEmpty';
   empty.textContent=key==='stars'&&!term?'Star a shot to keep it here for this build.':key==='checks'&&!term&&this.info.coverage.state!=='measured'?'No visibility report for this build.':'No matching shots.';
   const back=document.createElement('button');
   back.type='button';back.textContent='Show all';back.onclick=()=>{$('Filter').value='all';$('Find').value='';this.buildList()};
   empty.append(back);list.append(empty);
  }
  $('List').replaceChildren(list);
  this.neighbours();
  this.activeRow();
 }
 neighbours(){
  if(!this.shot)return;
  const n=this.shot.number;
  this.prev=this.filtered.findLast(s=>s.number<n);this.next=this.filtered.find(s=>s.number>n);
  $('Prev').disabled=!this.prev;$('Next').disabled=!this.next;
 }
 activeRow(){
  if(!this.shot)return;
  for(const [i,row] of this.items)row.setAttribute('aria-current',String(i===this.shot.number));
  const active=this.items.get(this.shot.number);
  if(active)active.scrollIntoView({block:'nearest',inline:'nearest'});
 }
 async scout(){
  this.stop();
  const button=$('Scout');
  if(button.disabled)return;
  const refine=this.info.site_check!=='sightlines';
  try{
   if(refine&&!this.checked){
    button.disabled=true;button.textContent='Checking…';
    const info=await this.rpc('replay.review',{id:this.info.id,check_sites:true});
    if(!this.active())return;
    if(info.plan_id!==this.info.plan_id||info.shots.length!==this.info.shots.length)
     throw Error('The build has changed. Reopen Build & Install.');
    this.checked=info.shots.map(s=>s.sites);
   }
   const rows=refine?this.checked:this.possible;
   this.info.shots.forEach((shot,i)=>{shot.sites=rows[i]});
   this.info.site_check=refine?'sightlines':'projection';
   button.setAttribute('aria-pressed',String(refine));
   this.buildList();this.labels();this.redraw();
   if(refine)this.toast(rows.filter(r=>r.length).length+' shots after checking terrain and scenery',3200);
  }catch(error){
   if(this.active())this.toast(error.message,6000);
  }finally{
   if(this.active()){
    button.disabled=false;
    button.textContent=this.info.site_check==='sightlines'?'Sight lines checked · Undo':'Check sight lines';
   }
  }
 }
 async copy(){
  const rows=this.filtered;
  if(!rows.length)return;
  const data=cues(this.info,rows,this.starred,s=>title(this.info,s),s=>this.suggest(s)?.at_m);
  const text=JSON.stringify(data,null,2);
  try{
   await navigator.clipboard.writeText(text);
   if(this.active())this.toast('Copied '+rows.length+(rows.length===1?' shot':' shots')+' for this build');
  }catch{
   if(!this.active())return;
   $('Text').hidden=false;$('Clipboard').value=text;$('Clipboard').select();
  }
 }


 labels(){
  const s=this.shot;
  $('Pin').setAttribute('aria-pressed',String(this.starred.has(s.number)));
  $('Tag').textContent=title(this.info,s);
  $('Span').textContent=[metres(s.start_m)+' – '+metres(s.end_m),heading(s)].filter(Boolean).join(' · ');
  $('Number').textContent='CAM '+pad(s.number)+' / '+pad(this.info.shots.length);
  $('Check').hidden=!this.marks.length;
  if(this.marks.length){
   const local=this.marks.filter(q=>q.number===s.number);
   $('Check').textContent=local.length?'Check view · '+local.length:'Next check';
   $('Check').title=local.length?'Visit the marked distances in this shot':'Go to the next possible obstruction';
  }
  const site=this.suggest(s);
  $('Site').hidden=!site;
  if(site)$('Site').title='Suggested framing · '+s.sites.map(c=>icons[c.kind]+' at '+c.at_m.toFixed(2)+' m').join(', ');
  this.neighbours();
  $('Strip').min=s.start_m;$('Strip').max=s.end_m;
  this.activeRow();
 }
 visit(){
  const marks=this.marks;
  if(!marks.length)return;
  const nearby=marks.filter(m=>m.number===this.shot.number);
  const a=nearby.find(m=>Math.abs(m.at-this.at)<.02);
  const mark=a?marks[(marks.indexOf(a)+1)%marks.length]:nearby[0]||marks.find(m=>m.at>this.at)||marks[0];
  this.seek(mark.at,this.info.shots[mark.number-1]);
  this.toast(mark.kind+' check · '+mark.at.toFixed(2)+' m');
 }
 change(delta){
  if(!this.shot)return;
  const s=delta<0?this.prev:this.next;
  if(s)this.select(s);
 }
 suggest(s){
  const search=$('Find').value.toLowerCase().trim();
  return s.sites?.find(c=>icons[c.kind].toLowerCase().includes(search))||s.sites?.[0];
 }
 landmark(){
  const s=this.shot;
  const i=s.sites.findIndex(c=>Math.abs(c.at_m-this.at)<.02);
  const cue=i<0?this.suggest(s):s.sites[(i+1)%s.sites.length];
  this.seek(cue.at_m,s);
  this.toast(icons[cue.kind]+' · look '+cue.side+' · '+metres(cue.distance_m)+' from the camera');
 }
 select(s){
  const key=$('Filter').value;
  const saved=this.starred.get(s.number);
  const check=this.marks.find(m=>m.number===s.number);
  const at=key==='stars'?saved:key==='checks'?check?.at:this.suggest(s)?.at_m;
  this.seek(at??saved??(s.pass_m-Math.min(19,(s.pass_m-s.start_m)*.46)),s);
 }
 seek(at,shot=null,playing=false){
  if(!this.info)return;
  if(!playing)this.stop();
  this.at=clamp(at,0,this.info.length_m);
  shot??=atShot(this.info.shots,this.at);
  if(this.shot!==shot){
   this.shot=shot;
   this.labels();
   if(this.started&&!this.pressed.Plan)this.showShot();
  }
  this.redraw();
 }
 stop(){
  this.playing=false;this.last=null;
  $('Play').innerHTML=play;
  $('Play').title='Play (Space)';$('Play').setAttribute('aria-label','Play (Space)');
 }
 play(){
  if(!this.shot)return;
  if(this.playing){this.stop();return}
  if(this.at>=this.info.length_m-.01)this.seek(this.pressed.Loop?this.shot.start_m:0);
  this.last=null;
  this.playing=true;
  $('Play').innerHTML=pause;$('Play').title='Pause (Space)';$('Play').setAttribute('aria-label','Pause (Space)');
  this.redraw();
 }
 async packet(n){
  if(this.cache.has(n))return this.cache.get(n);
  const request=fetch(url('scene',this.job,{shot:n}),{signal:this.abort.signal}).then(async response=>{
   if(!response.ok)throw Error((await response.json()).error||'Scene not available');
   return response.arrayBuffer();
  });
  this.cache.set(n,request);
  for(const k of this.cache.keys())if(Math.abs(n-k)>2)this.cache.delete(k);
  try{return await request}
  catch(e){if(this.cache.get(n)===request)this.cache.delete(n);throw e}
 }
 showShot(){
  const shot=this.shot;
  const ticket=++this.ticket;
  this.pending=true;this.loaded=false;this.last=null;
  clearTimeout(this.switchTimer);clearTimeout(this.prefetch);
  if(driver.shot===shot){this.pending=false;this.redraw();return}
  this.message('Camera '+pad(shot.number),'Loading the built scenery…');
  // Coalesce quick keyboard or list jumps before crossing the desktop bridge.
  if(!this.playing&&!this.cache.has(shot.number)){
   this.switchTimer=setTimeout(()=>this.fetchShot(shot,ticket),85);
  }else return this.fetchShot(shot,ticket);
 }
 async fetchShot(shot,ticket){
  if(!this.active()||this.ticket!==ticket||this.pressed.Plan)return;
  try{
   const bytes=await this.packet(shot.number);
   if(!this.active()||this.ticket!==ticket||this.pressed.Plan)return;
   driver.use(parsePacket(bytes),shot,this.info.plan_id);
   this.pending=false;this.redraw();
   if(shot.number<this.info.shots.length)this.prefetch=setTimeout(()=>{
    if(this.active()&&!this.pressed.Plan)this.packet(shot.number+1).catch(()=>{});
   },420);
  }catch(e){if(this.active()&&this.ticket===ticket&&!this.pressed.Plan)this.fail('Could not read this shot',e)}
 }
 key(event){
  if(!this.shot||event.defaultPrevented||event.isComposing||event.altKey||event.ctrlKey||event.metaKey)return;
  const k=event.key.toLowerCase();
  if(k==='escape'||event.target.matches('select,textarea,input:not([type=range])'))return;
  if(!event.target.closest('#filmReview'))return;
  const step=event.shiftKey ? .25 : 2;
  const commands={
   ' ':()=>this.play(),arrowup:()=>this.change(-1),arrowdown:()=>this.change(1),
   arrowleft:()=>this.seek(this.at-step),arrowright:()=>this.seek(this.at+step),
   home:()=>this.seek(this.shot.start_m),end:()=>this.seek(this.shot.end_m,this.shot),
   s:()=>this.star(),f:()=>this.toggle('Wide'),c:()=>!this.pressed.Plan&&this.toggle('Car')
  };
  if(!Object.hasOwn(commands,k))return;
  event.preventDefault();event.stopPropagation();
  if(!event.repeat||k.startsWith('arrow'))commands[k]();
 }
 redraw(){
  if(!this.raf&&this.active())this.raf=requestAnimationFrame(time=>{
   this.raf=null;
   try{this.draw(time)}catch(e){
    if(this.pressed.Plan)this.fail('Could not display the map',e);
    else this.fallback(e.message||String(e));
   }
  });
 }
 draw(time){
  if(!this.active()||!this.shot)return;
  const info=this.info;
  if(this.playing&&this.loaded&&!this.pending&&this.last!=null){
   const speed=Number($('Speed').value)/3.6;
   let at=this.at+Math.min(.15,(time-this.last)/1000)*speed;
   if(this.pressed.Loop&&at>=this.shot.end_m)at=this.shot.start_m+(at-this.shot.end_m)%(this.shot.end_m-this.shot.start_m);
   if(at>=info.length_m)this.stop();
   const shot=atShot(info.shots,at);
   if(shot!==this.shot)this.seek(at,shot,true);
   else this.at=clamp(at,0,info.length_m);
  }
  const s=this.shot;
  $('Strip').value=this.at;
  $('Strip').setAttribute('aria-valuetext',this.at.toFixed(2)+' metres from approach');
  const percent=100*(this.at-s.start_m)/(s.end_m-s.start_m);
  $('Strip').style.setProperty('--progress',clamp(percent,0,100)+'%');
  if(document.activeElement!==$('Distance'))$('Distance').value=this.at.toFixed(2);
  $('Lens').textContent=focal(s,this.at).toFixed(1)+' mm';
  const area=$('Stage'),frame=$('Frame');
  const w=Math.min(area.clientWidth,area.clientHeight*16/9);
  frame.style.width=w+'px';frame.style.height=w*9/16+'px';
  this.routeAt=routePath($('Route'),info,this.path,s,this.at);
  strip($('Risk'),info,s);
  if(this.pressed.Plan){
   this.mapAt=routePath($('Map'),info,this.path,s,this.at,true);
   $('Mode').textContent=this.fallbackReason?'Camera map · 3D unavailable':'Camera map · approximate framing';
   $('Mode').title=this.fallbackReason||'Click the road to move the car';
   $('Loading').textContent='';
   this.loaded=true;
  }else if(driver?.ready&&driver.shot===s&&!this.pending){
   const width=Math.max(16,Math.min(1600,Math.round(w*(devicePixelRatio||1)/16)*16));
   const canvas=$('Canvas');
   if(canvas.width!==width||canvas.height!==width*9/16){canvas.width=width;canvas.height=width*9/16}
   const status=driver.paintFrame(info,this.path,this.at,Number($('Lane').value),this.pressed.Car,this.pressed.Actors);
   this.loaded=!status.pending;
   this.message('','');
   const warning=status.warnings.length;
   $('Mode').textContent='Framing preview'+(warning?' · '+warning+(warning===1?' warning':' warnings'):' · '+status.visible.toLocaleString()+' objects');
   $('Mode').title=status.warnings.join('\n')||'Approximation of the archived camera and scene. Check the actual ACR replay.';
   $('Loading').textContent=this.loaded?'':'Loading · '+status.pending;
  }
  this.last=this.loaded&&!this.pending?time:null;
  if(this.playing&&this.last!==null)this.redraw();
 }
}

export async function reviewCameras(job,activeSurvey,rpc){
 mount();
 if(dialog.open)return;
 current?.dispose();
 current=new Review(job,activeSurvey,rpc);
 await current.open();
}
