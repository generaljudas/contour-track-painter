// All edits live here until the author opens a new route. The worker keeps one immutable survey.
import {guideCurve,insertHandle,deletePoint,movePoint,bendWarnings} from './survey_curve.js';
import {toolKey} from './shortcuts.js';
const $=id=>document.getElementById(id);
const tools={create:'surveyCreate',insert:'surveyInsert',delete:'surveyDelete'};
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const km=m=>(m/1000).toFixed(2)+' km';
const point=(e)=>[e.offsetX,e.offsetY];
const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

export function closest(line,metres) {
 let a=0,b=line.length-1;
 while(a+1<b){
  const mid=(a+b)>>1;
  if(line[mid][2]<metres)a=mid;else b=mid;
 }
 return Math.abs(line[a][2]-metres)<Math.abs(line[b][2]-metres)?a:b;
}

export function timing(length) {
 const runoff=length<3041?25:Math.min(120,length-3016);
 return {runoff,timed:Math.max(0,length-40-runoff)};
}

export function steepest(line,z,a,b) {
 let score=1,spot=null;
 for(let i=a;i<=b;i++){
  const bank=line[i][4];
  if(bank/12>score){score=bank/12;spot={index:i,label:bank.toFixed(1)+'° cross slope'}}
  if(i===a)continue;
  const d=line[i][2]-line[i-1][2],rise=line[i][3]-line[i-1][3];
  const grade=100*Math.abs(z[i]-z[i-1])/Math.sqrt(Math.max(.0001,d*d-rise*rise));
  if(grade/30>score){score=grade/30;spot={index:i,label:grade.toFixed(1)+'% grade'}}
 }
 return spot;
}

function canvas(el) {
 const w=el.clientWidth,h=el.clientHeight,d=devicePixelRatio||1;
 if(el.width!==Math.round(w*d)||el.height!==Math.round(h*d)){
  el.width=Math.round(w*d); el.height=Math.round(h*d);
 }
 const c=el.getContext('2d');
 c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);
 return {c,w,h};
}
function path(c,points,color,width) {
 c.beginPath();for(const p of points)c.lineTo(...p);
 c.strokeStyle=color;c.lineWidth=width;c.lineJoin='round';c.lineCap='round';c.stroke();
}
function pin(c,x,y,color,r=6) {
 c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=color;c.fill();
 c.strokeStyle='white';c.lineWidth=2;c.stroke();
}
function graph(el,line,first,last,after=null) {
 const {c,w,h}=canvas(el),z=line.map(p=>p[3]),min=Math.min(...z),span=Math.max(.1,Math.max(...z)-min);
 const pos=(value,i)=>[10+(w-20)*line[i][2]/line.at(-1)[2],h-12-(h-24)*(value-min)/span];
 const pts=z.map(pos);
 if(after){
  path(c,pts,'#b9794b',2);path(c,after.map(pos),'#24583f',2);return;
 }
 const x=pts[first][0],end=pts[last][0];
 c.fillStyle='#24583f12';c.fillRect(x,6,end-x,h-12);
 path(c,pts,'#9fae9d',1.5);path(c,pts.slice(first,last+1),'#315c48',2);
 for(const i of [first,last]){
  path(c,[[pts[i][0],6],[pts[i][0],h-6]],'#315c48',2);
  pin(c,...pts[i],'#df7840',7);
 }
}

export class SurveyReview {
 constructor({rpc,open,canLeave,afterCreate}) {
  Object.assign(this,{rpc,open,canLeave,afterCreate,dialog:$('surveyDialog'),map:$('surveyMap')});
  $('openSurvey').onclick=()=>this.pick('lidar');
  $('readGuide').onclick=()=>this.pick('guide');
  window.contourLidarPicked=paths=>this.start(paths);
  window.contourGuidePicked=path=>this.inspectGuide(path);
  $('exitSurvey').onclick=()=>this.dialog.close();
  this.dialog.oncancel=e=>{
   if(this.busy||this.editable){
    e.preventDefault();
    this.chooseTool('create');
   }
  };
  this.dialog.onclose=()=>{
   if(this.token)this.call('close').catch(()=>{});
   this.token=this.image=this.route=this.source=this.points=this.drag=null;
   this.guide=this.curve=this.edits=this.analysis=this.report=this.ghost=null;
   $('surveyRepairs').replaceChildren();
  };
  this.dialog.onkeydown=e=>{
   if(e.target?.closest?.('.road-wizard')||!this.editable||e.isComposing||e.altKey||e.metaKey||e.shiftKey)return;
   const key=e.key.toLowerCase();
   if(key==='escape'){e.preventDefault();this.chooseTool('create');return}
   if(e.target.isContentEditable||/^(SELECT|TEXTAREA)$/.test(e.target.tagName)||
      (e.target.tagName==='INPUT'&&!['range','checkbox'].includes(e.target.type)))return;
   if(e.ctrlKey?key==='z':key==='backspace'){e.preventDefault();this.undo();return}
   const tool={1:'create',2:'insert',3:'delete',c:'create',i:'insert',d:'delete'}[toolKey(e)];
   if(tool){e.preventDefault();this.chooseTool(tool)}
  };
  $('surveyUndo').onclick=()=>this.undo();
  for(const [tool,id] of Object.entries(tools))$(id).onclick=()=>this.chooseTool(tool);
  $('surveyWidth').oninput=()=>this.render();
  $('surveyRadius').oninput=()=>{$('radiusReadout').textContent=$('surveyRadius').value+' m'};
  $('surveyBends').onclick=()=>this.inspectBend();
  $('surveyFit').onclick=()=>this.fitView();
  $('surveyManual').onclick=()=>this.next(true);
  $('surveyNext').onclick=()=>this.next();
  $('surveyBack').onclick=()=>{this.route=null;this.render();this.map.focus()};
  for(const id of ['surveyFrom','surveyTo'])$(id).onchange=()=>{
   this.trim(id==='surveyFrom'?'first':'last',closest(this.route.line,Number($(id).value)));
  };
  for(const id of ['surveyScale','surveyReverse','surveyGround','surveyName'])$(id).oninput=()=>this.render();
  this.events();
  new ResizeObserver(()=>{if(this.dialog.open&&this.token)this.render()}).observe(this.map);
 }
 async inspectGuide(path){
  if(!this.editable||this.drag)return;
  this.report=this.ghost=null;
  await this.run('Checking the GPS track…',async()=>{
   try{
    const report=await this.call('inspect_guide',{path});
    this.report=report;
    if(report.clean&&!this.guide.length){
     this.resetGuide(report.choices[0].points);this.fitView(this.points);
    }
   }catch(error){
    this.report={error:error.message,choices:[]};throw error;
   }
  });
  if(this.editable&&this.report&&(!this.report.clean||this.report.choices[0].points!==this.guide||$('surveyWizard').getAttribute('aria-expanded')==='true'))
   this.showWizard?.();
 }
 wizard(){
  if(!this.editable||this.drag)throw Error(this.route?'Choose Adjust guide to work on the GPX.':'Open an editable terrain survey first.');
  const {token,report,guide}=this;
  const current=()=>this.dialog.open&&this.editable&&!this.drag&&token===this.token&&report===this.report&&guide===this.guide;
  const choices=report?.choices??[];
  const state={mode:'survey',options:choices.map(c=>({length:c.length,trimmed:c.start_m!=null,warning:!!c.warning})),
   points:this.points.length,issue:this.curve.issue||'',
   counts:report?.counts,sections:choices.length,failed:!!report?.error};
  const problem=$('surveyStatus').textContent;
  const sections=choices.map(c=>'Segment '+c.segment+' · '+
    (c.start_m!=null?'trimmed from '+c.start_m+' m':'points '+c.first+'–'+c.last)+' · '+c.length+' m'+
    (c.warning?' · needs adjustment':c.length<80?' · extend to 80 m':''));
  const count=(n,label)=>n+' '+label+(n===1?'':'s');
  function describe(){
   if(report?.error)return report.error;
   if(!report)return problem||state.issue||'Choose a GPX to check it against this survey. The original file stays untouched.';
   const c=report.counts;
   const parts=[count(report.total,'point')+' in '+count(c.segments,'segment')+'.'];
   if(problem)parts.unshift(problem);
   if(c.duplicates)parts.push('Removed '+count(c.duplicates,'repeat point')+' within 5 cm in the preview.');
   if(c.invalid)parts.push(count(c.invalid,'invalid coordinate')+'. Check latitude and longitude.');
   if(c.outside)parts.push(count(c.outside,'point')+' outside the survey. Check the region or add adjacent tiles.');
   if(c.missing)parts.push(count(c.missing,'point')+' without ground heights. Add coverage or trace around the gap.');
   if(c.short)parts.push(count(c.short,'section')+' shorter than 40 m excluded.');
   if(c.warnings)parts.push(choices.find(c=>c.warning)?.warning||'Some sections need adjusting.');
   if(choices.some(c=>c.start_m!=null))parts.push('Trimmed options keep the stretches with ground on both sides.');
   if(c.split)parts.push('Long stretches split to stay within 29 km and 10,000 points.');
   if(!choices.length)parts.push('No continuous section can be fitted. Export a longer covered track or trace by hand.');
   else if(report.clean&&guide===choices[0].points&&!problem)parts.push('Guide loaded. Confirm LiDAR ground and choose Review road.');
   else if(choices.some(choice=>choice.points!==guide))parts.push('Choose one section to preview in gold. Gaps stay separate.'+
     (report.available>choices.length?' Showing 20 options.':''));

   return parts.join(' ');
  }
  const propose=(kind,value)=>{
   if(kind!=='section'||!choices[value-1])throw Error('Choose one of the available GPX sections.');
   const {points}=choices[value-1];
   if(points===guide)throw Error('This section is already loaded.');
   const ghost=this.ghost=guideCurve(points,this.units).line;
   this.fitView(ghost);
   return {summary:sections[value-1]+'. '+points.length+' guide points.'+
     (choices[value-1].warning?' '+choices[value-1].warning:'')+
     (guide.length?' This replaces the guide in the editor.':'')+' Check the fitted road before creating a stage.',
    discard:()=>{if(this.ghost===ghost){this.ghost=null;if(this.token)this.draw()}},
    apply:()=>{
     if(!current())throw Error('The survey changed. Check the guide again.');
     this.ghost=null;this.edits.push({before:guide,gpx:true});
     this.tool='create';this.setGuide(points);this.fitView(this.points);
    }};
  };
  return {state,current,propose,sections,description:describe(),pick:()=>this.pick('guide')};
 }
 pick(what){
  if(window.chrome?.webview)window.chrome.webview.postMessage({type:'pick-'+what});
  else alert('Open Contour.exe to choose local files.');
 }
 call(method,args={}){return this.rpc('survey.'+method,{token:this.token,...args})}
 async run(message,fn) {
  if(this.busy)return;
  this.busy=true;
  $('surveyStatus').textContent=message;
  this.dialog.setAttribute('aria-busy','true');
  this.dialog.querySelector('.surveyBody').inert=true;
  $('exitSurvey').disabled=true;
  try{await fn();$('surveyStatus').textContent=''}
  catch(e){$('surveyStatus').textContent=e.message}
  finally{
   this.busy=false;this.dialog.setAttribute('aria-busy','false');
   this.dialog.querySelector('.surveyBody').inert=false;
   $('exitSurvey').disabled=false;
   if(this.dialog.open&&this.token){
    this.render();
    if(this.editable)this.map.focus();
   }
  }
 }
 get editable(){
  return this.token&&!this.busy&&!this.route&&!this.source.view_only;
 }
 chooseTool(tool){
  if(!this.editable||this.drag||$(tools[tool]).disabled)return;
  this.tool=tool;this.render();
 }
 resetGuide(points){
  this.edits=[];this.tool='create';this.cursor=null;this.setGuide(points);
 }
 setGuide(guide){
  this.ghost=null;this.guide=guide;
  this.curve=guideCurve(guide,this.units);
  this.points=this.curve.points;
 }
 start(paths){
  if(this.dialog.open||!$('newTrackDialog').open)return;
  this.screen=this.pixel=null;
  this.resetGuide([]);this.reverse=false;this.scale=1;this.z=1;this.origin=[0,0];
  $('surveyStyle').value='desert';
  $('surveyScale').value=100;$('surveyGround').checked=$('surveyReverse').checked=false;
  $('surveyCredit').value='';$('surveyFollow').checked=true;$('surveyWidth').value='4.2';
  $('surveyRadius').value=30;$('surveyRadius').oninput();
  $('surveyQuality').hidden=true;
  for(const id of ['traceOptions','reviewOptions','surveyStrip','surveyNext','surveyManual','surveyBack','surveyUndo',...Object.values(tools)])$(id).hidden=true;
  for(const id of ['surveyLength','surveyInfo','surveySource','surveyMapHint'])$(id).textContent='';
  $('surveyTitle').textContent='Opening survey…';
  this.dialog.showModal();canvas(this.map);
  this.run('Reading the survey and checking coverage…',async()=>{
   const {token,source,preview}=await this.rpc('survey.open',{paths});
   this.token=token;this.source=source;
   this.units=source.resolution_m;
   const label=source.tiles?source.tiles.length+' tiles':source.filename;
   $('surveySource').textContent=label+(source.view_only?'':'  /  '+source.resolution_m[0].toFixed(2)+' m grid');
   $('surveyName').value=source.filename.replace(/\.[^.]*$/,'').slice(0,70);
   this.image=new Image();this.image.src=preview;await this.image.decode();
   this.fitView();
  });
 }
 review(route){
  if($('surveyWizard').getAttribute('aria-expanded')==='true')$('surveyWizard').click();
  this.tool='create';this.cursor=null;
  this.route=route;this.first=0;this.last=route.line.length-1;
  this.selected=new Set();
  $('surveyRepairs').replaceChildren();
  for(const fix of route.repairs){
   const box=document.createElement('details');
   box.dataset.index=fix.index;
   box.innerHTML='<summary></summary><canvas></canvas><p></p><label class="surveyCheck"><input type="checkbox">Smooth this dip</label>';
   box.querySelector('summary').textContent='Sharp dip at '+km(route.line[fix.index][2]);
   box.querySelector('p').textContent='Raise the low point '+fix.lift_m.toFixed(2)+' m before scaling. Peak grade falls from '+fix.before_pct.toFixed(1)+'% to '+fix.after_pct.toFixed(1)+'%.';
   box.ontoggle=()=>{
    if(!box.open||!box.isConnected)return;
    const line=route.line.slice(fix.first,fix.last+1).map(p=>[p[0],p[1],p[2]-route.line[fix.first][2],p[3]]);
    graph(box.querySelector('canvas'),line,0,line.length-1,fix.profile);
    this.fitView(line,80);
   };
   box.querySelector('input').onchange=e=>{
    if(e.target.checked)this.selected.add(fix.index);else this.selected.delete(fix.index);
    this.render();
   };
   $('surveyRepairs').append(box);
  }
  $('surveyStrip').hidden=false;
  this.fitView(route.line);
 }
 async next(manual=false){
  const style=$('surveyStyle').value;
  if(!this.route){
   await this.run('Checking the road and measuring slopes…',async()=>{
    this.review(await this.call('fit',{route_pixels:this.curve.controls,width_m:Number($('surveyWidth').value),
     credit:$('surveyCredit').value,follow:$('surveyFollow').checked,lidar_confirmed:$('surveyGround').checked}));
   });
   if(!this.route&&this.report&&this.editable)this.showWizard?.();
   return;
  }
  if(!this.canLeave())return;
  await this.run('Preparing your new route…',async()=>{
   const result=await this.call('create',{version:this.route.version,name:$('surveyName').value,
    first:this.first,last:this.last,scale:this.scale,reverse:this.reverse,repairs:[...this.selected]});
   this.token=null;
   try{await this.open(result);this.dialog.close();this.afterCreate?.(style,manual)}
   catch(e){$('surveyManual').hidden=$('surveyNext').hidden=true;$('surveyBack').hidden=true;throw e}
  });
 }
 fitView(points,pad=60){
  const s=this.source;
  points=points||this.route?.line||[[0,0],[s.width-1,s.height-1]];
  const x=points.map(p=>p[0]),y=points.map(p=>p[1]);
  const x0=Math.min(...x),x1=Math.max(...x),y0=Math.min(...y),y1=Math.max(...y);
  this.z=Math.min(Math.max(20,this.map.clientWidth-pad*2)/Math.max(10,(x1-x0)*this.units[0]),
   Math.max(20,this.map.clientHeight-pad*2)/Math.max(10,(y1-y0)*this.units[1]));
  this.origin=[(x0+x1)/2,(y0+y1)/2];this.render();
 }
 trim(side,index){
  this[side]=side==='first'?clamp(index,0,this.last-1):clamp(index,this.first+1,this.route.line.length-1);
  this.render();
 }
 undo(){
  if(!this.editable||this.drag||(!this.edits.length&&!this.points.length))return;
  const edit=this.edits.pop();
  if(edit?.before)this.setGuide(edit.before);
  else{
   const guide=this.guide.slice();
   if(edit?.removed)guide.splice(edit.index,edit.removed.length-1,...edit.removed);
   else guide.splice(edit?.index??guide.length-1,1);
   this.setGuide(guide);
  }
  this.render();
 }
 addPoint(p){
  let index=this.points.length;
  if(index>=10000)return;
  let item;
  if(this.tool==='insert'){
   const hit=insertHandle(this.curve,this.screen,p);
   if(!hit)return;
   index=hit.index;item=hit.item;p=this.screen(hit.point);
  }
  const [x,y]=this.pixel(p);
  if(x<0||y<0||x>=this.source.width||y>=this.source.height)return;
  const guide=this.guide.slice();
  guide.splice(index,0,item??this.limit(p));
  this.edits.push({index});
  this.setGuide(guide);
  this.render();
 }
 get width(){
  return this.route?.width??clamp(Number($('surveyWidth').value)||4.2,2,12);
 }
 checkBends(){
  const line=this.route?.line??this.curve.line;
  const first=this.route?this.first:0,last=this.route?this.last:line.length-1;
  const prev=this.analysis,width=this.width;
  if(prev&&prev.line===line&&prev.first===first&&prev.last===last&&prev.width===width)return;
  const spots=bendWarnings(line,this.units,width,first,last);
  this.analysis={line,first,last,width,spots,next:0};
  $('surveyQuality').hidden=line.length<2;
  const button=$('surveyBends');
  button.hidden=!spots.length;
  button.textContent='Inspect bends ('+spots.length+')';
  $('bendReason').textContent=spots[0]?.reason??'';
 }
 inspectBend(){
  const a=this.analysis;
  const spot=a.spots[a.next];
  this.fitView(a.line.slice(Math.max(a.first,spot.index-18),Math.min(a.last,spot.index+18)+1));
  $('bendReason').textContent=spot.reason;
  $('surveyBends').textContent='Bend '+(a.next+1)+' of '+a.spots.length+(a.spots.length>1?' · Next':' · Zoom');
  a.next=(a.next+1)%a.spots.length;
 }
 render(){
  const {source:s,route:r,first:a,last:b}=this;
  const blocked=!!s?.view_only;
  $('surveyTitle').textContent=blocked?'Survey preview':r?'Shape your route':'Choose a road';
  $('traceOptions').hidden=!!r||blocked;
  $('reviewOptions').hidden=$('surveyStrip').hidden=!r;
  $('surveyBack').hidden=!s||!r;
  $('surveyWizard').hidden=blocked||!!r;
  $('surveyNext').hidden=blocked;
  $('surveyManual').hidden=blocked||!r;
  const lastEdit=this.edits.at(-1);
  $('surveyUndo').hidden=!!r||blocked||(!this.points.length&&!lastEdit);
  $('surveyUndo').textContent=lastEdit?.gpx?'Undo GPX':lastEdit?.removed?'Undo delete':lastEdit?.before?'Undo move':'Undo point';
  $('surveyInsert').disabled=this.points.length<2||this.points.length>=10000;
  $('surveyDelete').disabled=!this.points.length;
  if($(tools[this.tool]).disabled)this.tool='create';
  for(const [tool,id] of Object.entries(tools)){
   $(id).hidden=!!r||blocked;
   $(id).setAttribute('aria-pressed',String(this.tool===tool));
  }
  $('surveyNext').textContent=r?'Autofill & preview':'Review road';
  $('surveyMapHint').textContent=this.tool==='delete'?'Click a red point to delete it  ·  Esc to create':
   this.tool==='insert'?'Click the curve to insert  ·  Drag to reshape  ·  Esc to create':
   'Scroll to zoom  ·  Drag to pan'+(r?'  ·  Drag A or B to trim':'');
  if(r){
   this.scale=Number($('surveyScale').value)/100;this.reverse=$('surveyReverse').checked;
   const line=r.line;
   $('surveyFrom').value=Math.round(line[a][2]);$('surveyTo').value=Math.round(line[b][2]);
   $('scaleReadout').textContent=Math.round(this.scale*100)+'%';
   $('roadReadout').textContent=(r.width*this.scale).toFixed(2)+' m driving width. Length, width and elevation scale together.';
   const elevations=line.map(p=>p[3]);
   let length=line[b][2]-line[a][2];
   for(const [j,fix] of r.repairs.entries()){
    const box=$('surveyRepairs').children[j];
    box.hidden=fix.first<a||fix.last>b;
    if(box.hidden){
     this.selected.delete(fix.index);box.querySelector('input').checked=false;
    }
    if(this.selected.has(fix.index)){
     for(let i=fix.first;i<=fix.last;i++)elevations[i]=fix.profile[i-fix.first];
     for(let i=fix.first;i<=fix.last+1;i++){
      const d=line[i][2]-line[i-1][2],dz=line[i][3]-line[i-1][3];
      const z=fix.profile[i-fix.first]??line[i][3],prev=fix.profile[i-fix.first-1]??line[i-1][3];
      length+=Math.sqrt(Math.max(0,d*d-dz*dz)+(z-prev)**2)-d;
     }
    }
   }
   const warning=$('surveyWarning');
   this.steep=steepest(line,elevations,a,b);
   warning.hidden=!this.steep;
   if(this.steep){
    const {index,label}=this.steep;
    warning.textContent='Inspect '+label+' near '+km(line[index][2]);
    warning.onclick=()=>this.fitView(line.slice(Math.max(0,index-45),index+46));
   }
   length*=this.scale;
   const {timed,runoff}=timing(length);
   $('surveyLength').textContent=timed<1000?Math.round(timed)+' m timed':km(timed)+' timed';
   $('surveyInfo').textContent=length<80?'Keep at least 80 m of road.':Math.round(length)+' m total includes 40 m approach and '+Math.round(runoff)+' m runoff.';
   $('surveyManual').disabled=$('surveyNext').disabled=length<80||!$('surveyName').value.trim();
   graph($('surveyProfile'),line.map((p,i)=>[p[0],p[1],p[2],elevations[i]]),a,b);
  }else{
   $('surveyLength').textContent=blocked?'View only':this.points.length+' points';
   $('surveyInfo').textContent=s.view_only||this.curve.issue||(this.points.length>=10000?'10,000 point limit reached. Delete a point to add another.':
    this.points.length<2?'Choose at least two points.':'Leave 16 m of ground on each side. Check the fitted line before painting.');
   $('surveyNext').disabled=this.points.length<2||!!this.curve.issue||!$('surveyGround').checked;
  }
  this.draw();
 }
 // Hit-test the same pins we draw, even on a dense GPX at low zoom.
 *pins(){
  let prev=null;
  for(let i=0;i<this.points.length;i++){
   const p=this.screen(this.points[i]);
   if(prev&&distance(p,prev)<5&&i!==this.points.length-1)continue;
   prev=p;
   yield [i,p];
  }
 }
 nearestPin(p){
  let best=9,index=-1;
  for(const [i,q] of this.pins()){
   const d=distance(p,q);
   if(d<best){best=d;index=i}
  }
  return index;
 }
 hover(p){
  this.cursor=p;
  if(this.tool==='delete'&&this.editable&&(p?this.nearestPin(p):-1)!==this.highlight)this.draw();
 }
 draw(){
  const {c,w,h}=canvas(this.map),{source:s,route:r,first:a,last:b,origin,z,units}=this;
  const dx=units[0]*z,dy=units[1]*z;
  const screen=([x,y])=>[w/2+(x-origin[0])*dx,h/2+(y-origin[1])*dy];
  this.screen=screen;
  this.pixel=([x,y])=>[origin[0]+(x-w/2)/dx,origin[1]+(y-h/2)/dy];
  if(s&&this.image?.naturalWidth){
   c.drawImage(this.image,...screen([-.5,-.5]),s.width*dx,s.height*dy);
  }else{
   c.strokeStyle='#d5ddce';c.lineWidth=1;
   const grid=10**Math.ceil(Math.log10(36/z))*z;
   const o=screen([0,0]);
   for(let i=o[0]%grid;i<w;i+=grid)path(c,[[i,0],[i,h]],'#d5ddce',1);
   for(let i=o[1]%grid;i<h;i+=grid)path(c,[[0,i],[w,i]],'#d5ddce',1);
  }
  this.checkBends();
  this.highlight=this.tool==='delete'&&this.cursor&&!this.drag?this.nearestPin(this.cursor):-1;
  const line=this.analysis.line.map(screen);
  if(this.ghost&&!r){
   const preview=this.ghost.map(screen);
   path(c,preview,'#453011',9);path(c,preview,'#ffd569',6);
  }
  if(!line.length)return;
  const selected=r?line.slice(a,b+1):line;
  if(r){
   path(c,line,'#626e6888',3);
  }
  const width=this.width*z;
  path(c,selected,'#142e27bb',Math.max(6,width+2));
  if(width>4)path(c,selected,'#fff6d5ab',width);
  path(c,selected,'#55e4aa',3);
  if(r&&s){c.setLineDash([5,6]);path(c,this.curve.line.map(screen),'#fff9',1.5);c.setLineDash([])}
  for(const spot of this.analysis.spots){
   path(c,line.slice(spot.first,spot.last+1),spot.level===2?'#ff5542':'#ffcb38',5);
  }
  if(!r){
   for(const [,[x,y]] of this.pins()){
    if(x>=-6&&x<=w+6&&y>=-6&&y<=h+6)pin(c,x,y,'#203b32',4);
   }
   if(this.highlight>=0)pin(c,...screen(this.points[this.highlight]),'#d02925',7);
   return;
  }
  if(this.steep)pin(c,...line[this.steep.index],'#b44f23');
  for(const fix of r.repairs)if(a<=fix.index&&fix.index<=b)
   pin(c,...line[fix.index],this.selected.has(fix.index)?'#256144':'#b44f23');
  for(const i of [a,b]){
   const [x,y]=line[i],start=(i===a)!==this.reverse;
   pin(c,x,y,start?'#24543b':'#8d4625',12);
   c.fillStyle='white';c.textAlign='center';c.font='bold 12px Segoe UI';c.fillText(start?'A':'B',x,y+4);
  }
 }
 events(){
  const map=this.map,profile=$('surveyProfile');
  map.onwheel=e=>{
   e.preventDefault();if(!this.token||this.busy||!this.pixel)return;
   this.cursor=point(e);
   const at=this.pixel(point(e)),z=clamp(this.z*Math.exp(-e.deltaY*.0015),.00001,120);
   this.origin=at.map((v,i)=>v-(v-this.origin[i])*this.z/z);this.z=z;this.draw();
  };
  map.onpointerdown=e=>{
   if(!this.token||this.busy||!this.screen||this.drag)return;
   const p=point(e),r=this.route;
   this.drag={p,origin:this.origin,pointer:e.pointerId};
   if(r){
    const near=['first','last'].find(side=>distance(p,this.screen(r.line[this[side]]))<17);
    if(near)this.drag.side=near;
   }else if(this.editable){
    this.drag.index=this.nearestPin(p);
    if(this.tool!=='delete'&&this.drag.index>=0)Object.assign(this.drag,{guide:this.guide,curve:this.curve,radius:Number($('surveyRadius').value)});
   }
   map.setPointerCapture(e.pointerId);
  };
  map.onpointerleave=()=>this.hover(null);
  map.onpointermove=e=>{
   const d=this.drag,p=point(e);
   if(!d){this.hover(p);return}
   if(d.pointer!==e.pointerId||!this.token||(!d.moved&&distance(d.p,p)<3))return;
   d.moved=true;
   if(d.side){
    let best=Infinity,idx=0;
    this.route.line.forEach((q,i)=>{const delta=distance(p,this.screen(q));if(delta<best){idx=i;best=delta}});
    this.trim(d.side,idx);return;
   }
   if(d.guide)this.setGuide(movePoint(d.guide,d.curve,d.index,this.limit(p),d.radius,this.source));
   else this.origin=d.origin.map((v,i)=>v-(p[i]-d.p[i])/this.z/this.units[i]);
   this.draw();
  };
  map.onpointerup=e=>{
   const d=this.drag;
   if(!d||d.pointer!==e.pointerId)return;
   this.drag=null;
   if(d.guide&&d.moved){
    this.cursor=point(e);
    this.edits.push({before:d.guide});
    this.render();return;
   }
   this.hover(point(e));
   if(d.moved||!this.editable||e.button!==0)return;
   if(this.tool==='delete'){
    if(d.index<0||this.nearestPin(point(e))!==d.index)return;
    const {next,undo}=deletePoint(this.guide,this.points,d.index);
    this.edits.push(undo);
    this.setGuide(next);this.render();
   }else if(d.index<0){
    this.addPoint(point(e));
   }
  };
  map.onpointercancel=e=>{
   if(this.drag?.pointer!==e.pointerId)return;
   if(this.drag?.guide){this.setGuide(this.drag.guide);this.render()}
   this.drag=null;
  };
  const adjust=e=>{
   const line=this.route.line;
   const metres=(e.offsetX-10)/(profile.clientWidth-20)*line.at(-1)[2];
   this.handle??=Math.abs(metres-line[this.first][2])<Math.abs(metres-line[this.last][2])?'first':'last';
   this.trim(this.handle,closest(line,metres));
  };
  profile.onpointerdown=e=>{profile.setPointerCapture(e.pointerId);this.handle=null;adjust(e)};
  profile.onpointermove=e=>{if(profile.hasPointerCapture(e.pointerId))adjust(e)};
 }
 limit(p){
  const [x,y]=this.pixel(p);
  return [clamp(x,0,this.source.width-1),clamp(y,0,this.source.height-1)];
 }
}
