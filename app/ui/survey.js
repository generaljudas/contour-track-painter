// All edits live here until the author opens a new route. The worker keeps one immutable survey.
import {guideCurve,sectionPoints,insertHandle,deletePoint,movePoint,pullRadius,bendWarnings,inspectionAreas} from './survey_curve.js';
import {SurveyExplorer} from './survey_browser.js';
import {smoothStroke} from './survey_stroke.js';
import {toolKey} from './shortcuts.js';
const $=id=>document.getElementById(id);
const tools={create:'surveyCreate',insert:'surveyInsert',delete:'surveyDelete',pan:'surveyPan'};
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const km=m=>(m/1000).toFixed(2)+' km';
const metres=m=>m<1000?Math.round(m)+' m':km(m);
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
function endMark(c,[x,y],start){
 pin(c,x,y,start?'#24543b':'#8d4625',12);
 c.fillStyle='white';c.textAlign='center';c.font='bold 12px Segoe UI';c.fillText(start?'A':'B',x,y+4);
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
  window.contourLidarPicked=paths=>{
   if($('surveyFileHelp')?.getAttribute?.('aria-expanded')==='true')$('surveyFileHelp').click();
   return this.start(paths);
  };
  window.contourGuidePicked=path=>this.inspectGuide(path);
  $('exitSurvey').onclick=()=>this.dialog.close();
  this.dialog.oncancel=e=>{
   if(this.busy||this.match||this.drag||this.editable||this.exploring){
    e.preventDefault();
    this.escape();
   }
  };
  this.dialog.onclose=()=>{
   this.explorer?.stop();
   clearTimeout(this.explorer?.mapTimer);
   this.explorer=null;
   for(const id of ['areaSearch','areaReset','areaEnds','areaReturn','areaOpen','areaWhole','areaAccept','areaKeep','surveyBrowse'])$(id).onclick=null;
   $('areaResults').replaceChildren();
   if(this.token)this.call('close').catch(()=>{});
   this.stopCheck();this.panHeld=false;
   this.search=null;
   this.match=this.undone=this.token=this.image=this.route=this.source=this.points=this.drag=null;
   this.guide=this.curve=this.edits=this.analysis=this.report=this.ghost=this.issuePin=null;
   $('surveyRepairs').replaceChildren();
  };
  this.map.onblur=()=>{this.panHeld=false};
  this.dialog.onkeyup=e=>{
   if(e.key===' '&&this.panHeld){
    this.panHeld=false;
    if(!this.drag&&this.editable)this.render();
   }
  };
  this.dialog.onkeydown=e=>{
   if(e.target?.closest?.('.road-wizard')||e.isComposing||e.altKey||e.metaKey||this.busy)return;
   const key=e.key.toLowerCase();
   if(key==='escape'&&(this.drag||this.match||this.editable||this.exploring)){e.preventDefault();this.escape();return}
   if(this.exploring){
    if(this.drag||e.ctrlKey||e.repeat)return;
    if(toolKey(e)==='f'){e.preventDefault();this.explorer.search()}
    if(toolKey(e)==='p'){e.preventDefault();this.explorer.clear(!this.explorer.ends)}
    return;
   }
   if(!this.editable)return;
   if(key===' '&&e.target===this.map&&!e.ctrlKey&&!e.shiftKey){
    e.preventDefault();this.panHeld=true;this.map.style.cursor='grab';return;
   }
   if(e.target.isContentEditable||/^(SELECT|TEXTAREA)$/.test(e.target.tagName)||
      (e.target.tagName==='INPUT'&&!['range','checkbox'].includes(e.target.type)))return;
   if(e.ctrlKey&&(key==='y'||(e.shiftKey&&key==='z'))){e.preventDefault();this.redo();return}
   if(e.shiftKey)return;
   if(e.ctrlKey?key==='z':key==='backspace'){e.preventDefault();this.undo();return}
   if(toolKey(e)==='f'&&!e.repeat){e.preventDefault();this.findRoad();return}
   const tool={1:'create',2:'insert',3:'delete',4:'pan',c:'create',i:'insert',d:'delete',h:'pan'}[toolKey(e)];
   if(tool){e.preventDefault();this.chooseTool(tool)}
  };
  $('surveyUndo').onclick=()=>this.undo();
  $('surveyRedo').onclick=()=>this.redo();
  $('surveyClear').onclick=()=>{
   if(!this.editable||this.drag||!this.guide.length)return;
   this.record({before:this.guide,action:'clear'});
   this.tool='create';this.setGuide([]);this.render();
  };
  $('surveyFind').onclick=()=>this.findRoad();
  $('surveyGridHelp').onclick=()=>{
   if(this.busy||this.drag||this.route)return;
   if(this.match)this.cancelMatch();
   if(this.editable)this.showWizard?.('Preview a 2 m grid');
  };
  $('useMatch').onclick=()=>this.acceptMatch();
  $('nextMatch').onclick=()=>this.showMatch(this.match.index+1);
  $('resetMatch').onclick=()=>{
   if(!this.match||this.busy||this.drag)return;
   this.range(0,this.match.full.line.length-1);
   this.fitView(this.match.full.line);
  };
  $('cancelMatch').onclick=()=>this.cancelMatch();
  for(const [tool,id] of Object.entries(tools))$(id).onclick=()=>this.chooseTool(tool);
  $('surveyWidth').oninput=()=>{this.issuePin=null;this.render()};
  $('surveyRadius').oninput=()=>{
   const el=$('surveyRadius'),label=Number(el.value)?el.value+' m':'Auto';
   $('radiusReadout').textContent=label;el.setAttribute('aria-valuetext',label);
   $('dragHint').textContent=Number(el.value)?'Move points up to '+label+' along the road. Slide left for Auto.':
    'Auto softens big pulls. Set a distance for finer control.';
  };
  $('surveyBends').onclick=()=>this.inspectBend();
  $('surveyIssue').onclick=()=>{
   if(!this.editable||this.drag||!this.check?.pixel)return;
   this.tool='insert';this.markIssue(this.check.pixel);
  };
  $('surveyFit').onclick=()=>{if(!this.drag)this.fitView(this.match?.curve.line)};
  $('surveyManual').onclick=()=>this.next(true);
  $('surveyNext').onclick=()=>this.next();
  $('surveyBack').onclick=()=>{this.route=null;this.tool='insert';this.render();this.map.focus()};
  for(const id of ['surveyFrom','surveyTo'])$(id).onchange=()=>{
   this.trim(id==='surveyFrom'?'first':'last',closest(this.route.line,Number($(id).value)));
  };
  for(const id of ['surveyScale','surveyReverse','surveyGround','surveyName'])$(id).oninput=()=>this.render();
  this.events();
  new ResizeObserver(()=>{if(this.dialog.open&&this.token)this.render()}).observe(this.map);
 }
 async inspectGuide(path){
  if(!this.editable||this.drag)return;
  this.report=this.ghost=this.issuePin=null;
  await this.run('Checking the GPS track…',async()=>{
   try{
    const report=await this.call('inspect_guide',{path,width_m:this.width});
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
  if(!this.token||this.busy||this.route||this.drag||this.match)throw Error(this.route?'Choose Adjust guide to work on the GPX.':'Wait for the survey to finish opening.');
  if(this.exploring)return this.explorer.wizard();
  const {token,report,guide,source,width}=this,blocked=!!source.view_only;
  const current=()=>this.dialog.open&&!this.exploring&&!this.busy&&!this.route&&!this.drag&&!this.match&&token===this.token&&report===this.report&&guide===this.guide&&width===this.width;
  const choices=report?.choices??[];
  const state={mode:'survey',options:choices.map(c=>({length:c.length,trimmed:c.start_m!=null,warning:!!c.warning})),
   points:this.points.length,issue:this.curve.issue||'',
   counts:report?.counts,sections:choices.length,failed:!!report?.error};
  const problem=$('surveyStatus').textContent;
  const sections=choices.map(c=>(report.swapped?'Reversed fields · ':'')+'Segment '+c.segment+' · '+
    (c.start_m!=null?'trimmed from '+c.start_m+' m':'points '+c.first+'–'+c.last)+' · '+c.length+' m'+
    (c.simplified?' · reduced points':'')+(c.warning?' · needs adjustment':c.length<80?' · extend to 80 m':''));
  const count=(n,label)=>n+' '+label+(n===1?'':'s');
  function describe(){
   if(blocked)return source.view_only;
   if(report?.error)return report.error;
   if(!report)return problem||state.issue||(state.points?'I can follow the road near your marks or check your line against the ground.':
    'I can look for a road in this view, check the terrain or compare it with a GPX. The source file stays untouched.');
   const c=report.counts;
   const loaded=choices.findIndex(c=>c.points===guide);
   const parts=[(guide.length?'Original file · ':'')+count(report.total,'point')+' in '+count(c.segments,'segment')+'.'];
   if(guide.length&&!report.clean)parts.unshift(loaded>=0?'On the map · section '+(loaded+1)+' ('+choices[loaded].length+' m).':'Your edited guide is on the map. Ask “Check current line” to check it.');
   if(problem)parts.unshift(problem);
   if(report.swapped)parts.push('No original point lands here. Reversing the latitude and longitude fields puts '+report.matched+' points on this ground. Check the route before applying.');
   if(report.nearest)parts.push('The closest fix is about '+report.nearest.metres+' m '+report.nearest.direction+' of this grid.');
   if(choices.some(c=>c.simplified))parts.push('A reduced guide keeps both ends and stays within 25 cm at the original fixes.');
   if(c.duplicates)parts.push('Removed '+count(c.duplicates,'repeat point')+' within 5 cm in the preview.');
   if(c.invalid)parts.push(count(c.invalid,'invalid coordinate')+'. Check latitude and longitude.');
   if(c.outside)parts.push(count(c.outside,'point')+' outside the survey. Check the region or add adjacent tiles.');
   if(c.missing)parts.push(count(c.missing,'point')+' without ground heights. Add coverage or trace around the gap.');
   if(c.short)parts.push(count(c.short,'section')+' shorter than 40 m excluded.');
   if(c.warnings)parts.push(report.warning||choices.find(c=>c.warning)?.warning||'Some sections need adjusting.');
   if(choices.some(c=>c.start_m!=null))parts.push('Trimmed options keep the stretches with ground on both sides.');
   if(c.split)parts.push('Long stretches split to stay within 29 km and 10,000 points.');
   if(!choices.length)parts.push('No continuous section can be fitted. Export a longer covered track or trace by hand.');
   else if(report.clean&&guide===choices[0].points&&!problem)parts.push('Guide loaded. Confirm LiDAR ground and choose Review road.');
   else if(choices.some(choice=>choice.points!==guide))parts.push('Choose one section to preview in gold. Gaps stay separate.'+
     (report.available>choices.length?' Showing 20 options.':''));

   return parts.join(' ');
  }
  const propose=(kind,value)=>{
   if(!current()||blocked||kind!=='section'||!choices[value-1])throw Error('Choose one of the available GPX sections.');
   const {points,simplified}=choices[value-1];
   if(points===guide)throw Error('This section is already loaded.');
   const choice=choices[value-1];
   return this.guidePreview(points,current,choice.gap?.pixel??choice.pixel,sections[value-1]+'. '+points.length+' guide points.'+
     (simplified?' Reduced from '+simplified.original+' points. Largest deviation at a recorded fix is '+simplified.error_m+' m.':'')+
     (choices[value-1].warning?' '+choices[value-1].warning:'')+
     (guide.length?' This replaces the guide in the editor.':'')+' Check the fitted road before creating a stage.');
  };
  // These details and the local conversion capability stay out of the hosted
  // road-planner state. A file path or a raw GPS position is never needed.
  const survey={blocked,search:this.recentSearch?.comparison,browsable:!!this.explorer,advice:source.advice,coverage:source.coverage,units:source.height_unit,
   adjust:source.height_adjust,conversion:source.conversion,epsg:source.crs_epsg,
   grid:source.cloud_grid,area:!!source.area,spacing:source.resolution_m,ground:source.ground_points,returns:source.point_count,
   tiles:source.tiles?.length,problem,missingFix:report?.missing_fix,inspectedWidth:report?.width_m,width:this.width,swapped:report?.swapped,warning:report?.warning,
   confirmed:$('surveyGround').checked,follow:$('surveyFollow').checked,
   options:choices.map((c,i)=>({number:i+1,segment:c.segment,length:c.length,start:c.start_m,
    beforeGap:c.before_gap,afterGap:c.after_gap,active:guide===c.points,first:c.first??c.parentFirst,last:c.last??c.parentLast,warning:c.warning,gap:c.gap,overlap:c.overlap,simplified:c.simplified}))};
  return {state,current,propose,sections,description:describe(),survey,
   areaAction:action=>{if(current()&&action==='browse')this.explorer?.show()},
   findLabel:survey.search?.length?'Preview '+metres(survey.search.length)+' road':$('surveyFind').textContent,
   findRoad:()=>{if(this.editable&&token===this.token)this.findRoad()},
   pick:()=>{if(this.editable)this.pick('guide')},
   pickGround:()=>{if(current()&&blocked)this.pick('lidar')},
   locateMissing:()=>{if(current()&&report?.missing_fix)this.markIssue(report.missing_fix.pixel)},
   previewGround:unit=>this.previewGround(unit,current),
   previewGrid:grid=>this.previewGrid(grid,current),
   inspectLine:async(east=0,north=0)=>{
    if(!current()||blocked)throw Error('The survey changed. Check the line again.');
    const points=guide.map(p=>Array.isArray(p)?[p[0]+east/this.units[0],p[1]-north/this.units[1]]:p);
    const controls=points.filter(Array.isArray);
    if(controls.some(([x,y])=>x<0||y<0||x>source.width-1||y>source.height-1))
     throw Error('That shift takes the guide outside the ground grid. Try a smaller offset or include the neighbouring tile.');
    const result=await this.call('inspect_line',{route_pixels:controls,width_m:width});
    if(!current())throw Error('The guide changed while I checked it. Try again.');
    return {result,locate:()=>this.markIssue(result.gap?.pixel??result.pixel),
     preview:summary=>this.guidePreview(points,current,result.gap?.pixel??result.pixel,summary)};
   }};
 }
 markIssue(pixel){
  if(!pixel)return;
  this.issuePin=pixel;
  const [x,y]=pixel,dx=45/this.units[0],dy=45/this.units[1];
  this.fitView([[x-dx,y-dy],[x+dx,y+dy]],15);
 }
 guidePreview(points,current,pixel,summary){
  this.stopCheck();
  const before=this.guide,ghost=this.ghost=guideCurve(points,this.units).line;
  this.issuePin=pixel;
  this.fitView(ghost);
  return {summary,
   locate:pixel?()=>{if(current()&&this.ghost===ghost)this.markIssue(pixel)}:undefined,
   discard:()=>{if(this.ghost===ghost){this.ghost=this.issuePin=null;if(this.token){this.checkCoverage();this.draw()}}},
   apply:()=>{
    if(!current()||this.ghost!==ghost)throw Error('The survey changed. Check the guide again.');
    this.record({before,gpx:true});
    this.tool='create';this.setGuide(points);this.issuePin=pixel;this.fitView(this.points);
   }};
 }
 async previewGround(unit,current){
  if(!current())throw Error('The survey changed. Check the ground again.');
  const result=await this.call('prepare_ground',{height_unit:unit});
  const {source}=result;
  const {conversion:c,coverage:g}=source;
  const summary='Preview · EPSG:'+source.crs_epsg+' · '+source.resolution_m.map(n=>n.toFixed(2)).join(' × ')+' m grid. '+
   (c.height_units==='metres'?'Heights in metres':
    (c.height_units==='feet'?'International feet':c.height_units)+' converted to metres')+
   ' ('+(c.units_from==='metadata'?'file label':'your selection')+'). '+
   (c.band_scale!==undefined&&(c.band_scale!==1||c.band_offset)?'Band scale '+c.band_scale+', offset '+c.band_offset+'. ':'')+
   (c.masked_value!=null?'Leaving '+c.masked_value+' empty. ':'')+
   g.low+' to '+g.high+' m. '+g.missing.toLocaleString()+' empty cells. '+
   (g.missing&&c.input_epsg!==c.output_epsg?'The new grid may include empty outer edges. ':'')+
   (c.same_grid&&this.guide.length?'Your guide stays in place. ':'')+'The original file stays untouched.';
  return this.groundPlan(result,current,summary);
 }
 async previewGrid(grid,current){
  if(!current()||!this.source.cloud_grid)throw Error('Open a classified point cloud first.');
  const controls=this.guide.filter(Array.isArray),previous=this.recentSearch;
  const result=await this.call('prepare_ground',{...grid,width_m:this.width,
   ...(previous?{trace:true,...previous.request}:controls.length>=2?{route_pixels:controls}:{})});
  if(!current())throw Error('The guide changed. Try the new grid again.');
  const {source,report,line}=result;
  const {cloud_grid:g,coverage,resolution_m:spacing}=source;
  // Raw cloud grids share their outer origin. Re-map pixel centres, retaining
  // passive handles and all undo actions in the new coordinate system.
  const remap=guide=>guide?.map(point=>{
   if(!Array.isArray(point))return point;
   const p=point.map((v,i)=>(v+.5)*this.units[i]/spacing[i]-.5);
   if(p[0]<0||p[1]<0||p[0]>source.width-1||p[1]>source.height-1)
    throw Error('An edited point is too close to the edge. Keep the current grid so you can still undo your edits.');
   return p;
  });
  const guide=remap(this.guide);
  const edits=this.edits.map(e=>({...e,before:remap(e.before),removed:remap(e.removed)}));
  const match=report?.choices.find(c=>c.points.length===guide.length&&
    guide.every((p,i)=>Array.isArray(p)&&distance(p,c.points[i])<1e-6));
  const layout={guide:match?.points??guide,edits,report:report??null};
  const best=r=>r?.choices.find(c=>!c.warning&&c.length>=80)?.length;
  const earlier=best(this.report),next=best(report);
  const parts=['Preview · '+spacing[0]+' m grid from the original class 2 points.'];
  if(previous&&result.search){
   const before=previous.comparison.length,after=result.search.choices[0]?.length;
   const summary=(after?'Longest possible road here · '+metres(after):'No continuous road stood out here')+
    (before?' (currently '+metres(before)+').':' (no match on the current grid).');
   parts.push(summary);
   layout.previous=previous;
   const bounds=previous.request.bounds.map(point=>point.map((v,i)=>(v+.5)*this.units[i]/spacing[i]-.5));
   layout.search={...result.search,bounds,comparison:{length:after,before,summary}};
  }
  const old=this.source.coverage;
  const percent=c=>(100*c.missing/c.cells).toLocaleString('en-US',{maximumFractionDigits:3})+'%';
  if(old?.cells&&coverage.cells&&(old.missing||coverage.missing))
   parts.push('Empty area · '+percent(old)+' now, '+percent(coverage)+' in the preview.');
  if(report){
   parts.push(next?'Longest covered GPX section · '+next+' m'+(earlier?' (currently '+earlier+' m).':'.'):
    'No covered GPX section reaches 80 m on this grid.');
  }
  if(line)parts.push('Current line · '+line.length+' m. '+(line.warning||'Ground on both sides.'));
  if(guide.length)parts.push('The guide stays at the same map coordinates.');
  parts.push(g.measured_cells.toLocaleString()+' measured cells, '+g.estimated_cells.toLocaleString()+
   ' estimated, '+coverage.missing.toLocaleString()+' empty.');
  parts.push(g.measured_only?'Only cells containing ground returns have heights.':
   'Estimates use at least three adjacent measured cells.');
  if(spacing[0]>this.units[0])parts.push('Larger cells lose detail around banks and ditches.');
  if(!source.height_unit)parts.push('Verify the vertical units with the provider.');
  parts.push('Original files stay unchanged.');
  const plan=await this.groundPlan(result,current,parts.join(' '),layout);
  plan.gridStats={current:earlier,best:next,hasGPX:!!report,missing:report?.counts.missing,
   width:this.width,active:this.units[0],estimated:g.estimated_cells,empty:coverage.missing,
   measured:g.measured_cells,line,road:layout.search?.comparison};
  return plan;
 }
 async groundPlan({source,preview,revision},current,summary,layout){
  const image=new Image();image.src=preview;await image.decode();
  if(!current())throw Error('The survey changed. Check the ground again.');
  return {summary,groundPreview:preview,apply:async()=>{
   if(!current())throw Error('The survey changed. Preview it again.');
   let applied=false;
   await this.run('Using the reviewed ground…',async()=>{
    const next=await this.call('use_ground',{revision});
    this.setGround(next.token,source,image,layout);
    applied=true;
   });
   if(!applied)throw Error($('surveyStatus').textContent||'Preview the ground again.');
  }};
 }
 setGround(token,source,image,layout){
  this.stopCheck();
  const sameView=layout?.previous===this.recentSearch;
  const centre=layout&&this.origin?.map((p,i)=>(p+.5)*this.units[i]/source.resolution_m[i]-.5);
  this.search=null;
  this.missed=false;this.token=token;this.source=source;this.image=image;
  this.units=source.resolution_m??[1,1];
  const label=source.tiles?source.tiles.length+' tiles':source.filename||'Ground file';
  $('surveySource').textContent=label+(source.view_only?'':'  /  '+this.units[0].toFixed(2)+' m grid')+
   (source.conversion||layout?' · session copy':'');
  $('surveyGround').checked=false;
  if(layout){
   this.cursor=null;this.report=layout.report;this.edits=layout.edits;this.undone=[];
   this.setGuide(layout.guide);
  }else if(!source.conversion?.same_grid||!this.guide.length){
   this.resetGuide([]);this.report=null;
   // A different area starts with the direction and scale it previewed.
   this.reverse=$('surveyReverse').checked=false;
   this.scale=1;$('surveyScale').value=100;
   $('surveyName').value=(source.filename||'').replace(/\.[^.]*$/,'').slice(0,70);
  }
  if(centre){
   this.origin=centre;
   if(layout.search&&sameView)this.saveSearch(layout.search,{...this.searchArgs(),bounds:layout.search.bounds});
   this.render();
  }else this.fitView(this.points.length?this.points:undefined);
 }
 pick(what){
  if(window.chrome?.webview)window.chrome.webview.postMessage({type:'pick-'+what});
  else alert('Open Contour.exe to choose local files.');
 }
 call(method,args={}){return this.rpc('survey.'+method,{token:this.token,...args})}
 async run(message,fn) {
  if(this.busy)return;
  this.stopCheck();this.busy=true;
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
    if(this.match)$(this.match.area&&this.explorer.protect?'cancelMatch':'useMatch').focus();
    else if(this.editable||this.exploring)this.map.focus();
   }
  }
 }
 get exploring(){return !!this.explorer?.active}
 get editable(){
  return !this.exploring&&this.token&&!this.busy&&!this.route&&!this.match&&!this.source.view_only;
 }
 escape(){
  if(this.drag){this.cancelDrag();return}
  if(this.match){this.cancelMatch();return}
  if(this.exploring){this.explorer.escape();return}
  this.chooseTool('create');
 }
 searchArgs(){
  const {controls}=this.curve;
  const size=[this.map.clientWidth,this.map.clientHeight];
  const bounds=[-1,1].map(sign=>this.origin.map((v,i)=>v+sign*size[i]/(2*this.z*this.units[i])));
  return {width_m:this.width,bounds,...(controls.length?{route_pixels:controls,snap_m:clamp(12/this.z,14,40)}:{})};
 }
 saveSearch(result,request){
  const {origin,z,width}=this;
  this.search={origin,z,width,request,comparison:{length:result.choices[0]?.length},...result};
 }
 get recentSearch(){
  // The wizard can take space from the map. The user is still asking
  // about the last area unless they actually moved or zoomed the camera.
  const last=this.search;
  return last&&last.origin===this.origin&&last.z===this.z&&last.width===this.width?last:null;
 }
 async findRoad(){
  if(!this.editable||this.drag)return;
  if($('surveyWizard').getAttribute('aria-expanded')==='true')$('surveyWizard').click();
  this.missed=false;this.issuePin=this.ghost=null;
  await this.run('Looking for a road in the terrain…',async()=>{
   if(!this.recentSearch){
    const request=this.searchArgs();
    this.saveSearch(await this.call('suggest_road',request),request);
   }
   const {choices,message}=this.search;
   if(!choices.length){
    this.missed=true;
    throw Error(message+(this.canRegrid?' A 2 m grid may reduce gaps in these ground points.':''));
   }
   this.match={choices,origin:this.origin,z:this.z};
   this.showMatch(0);
  });
 }
 showMatch(i){
  const m=this.match;
  m.index=i%m.choices.length;
  const item=m.choices[m.index],reverse=m.reverse&&m.index===m.original;
  const choice=reverse?{...item,points:item.points.slice().reverse(),rise:-item.rise,
   elevation_m:item.elevation_m?.slice().reverse()}:item;
  m.choice=choice;
  m.full=guideCurve(choice.points,this.units);
  const replacing=m.area&&this.explorer.protect;
  $('useMatch').textContent=replacing?'Replace my guide with this line':'Use this line';
  $('cancelMatch').textContent=m.area?'Back to survey':'Cancel';
  $('matchTitle').textContent=m.number&&m.original===m.index?'Survey road '+m.number+(reverse?' · Reversed':''):m.choices.length>1?'Road '+(m.index+1)+' of '+m.choices.length:'Possible road';
  $('matchHint').textContent=(choice.offset>14?'The gold line runs up to '+Math.ceil(choice.offset)+' m from your marks. ':
   'The ground shape alone can be misleading. ')+'Check junctions and tight bends.'+
   (replacing?' Choosing this road replaces your current guide.':this.guide.length?' Your current line stays until you choose this one.':'');
  $('nextMatch').hidden=m.choices.length<2;
  const [a,b]=m.section&&m.original===m.index?m.section:[0,m.full.line.length-1];
  this.range(a,b);
  this.fitView(m.curve.line);
 }
 range(first,last){
  const m=this.match,{choice,full}=m;
  const trim=first!==0||last!==full.line.length-1;
  m.first=first;m.last=last;
  m.points=trim?sectionPoints(full,first,last):choice.points;
  m.curve=trim?guideCurve(m.points,this.units):full;
  $('resetMatch').hidden=!trim;
  $('useMatch').disabled=!!m.curve.issue||trim&&m.curve.knots.at(-1)<80;
  const heights=choice.elevation_m;
  const height=i=>heights?.[Math.round(i*(heights.length-1)/(full.line.length-1))];
  const rise=trim?height(last)-height(first):choice.rise;
  const direction=Math.abs(rise)<.5?'Level ends':Math.round(Math.abs(rise))+' m '+(rise<0?'down':'up')+' from A to B';
  const length=trim?'≈ '+metres(m.curve.knots.at(-1))+' selected · '+metres(choice.length)+' total':metres(choice.length);
  $('matchStats').textContent=length+(Number.isFinite(rise)?' · '+direction:'');
 }
 cancelMatch(){
  if(!this.match||this.busy||this.drag)return;
  if(this.match.area){this.explorer.cancelPreview();return}
  this.origin=this.match.origin;this.z=this.match.z;
  this.match=null;this.render();this.map.focus();
 }
 acceptMatch(){
  if(!this.match||this.busy||this.drag)return;
  if($('useMatch').disabled)return;
  if(this.match.area)return this.explorer.acceptPreview();
  this.commitMatch();
 }
 commitMatch(){
  this.record({before:this.guide,action:'trace',follow:$('surveyFollow').checked});
  // Review the same centreline we just showed. A second, unseen snap can
  // shift the road across a verge or erase the author's next correction.
  $('surveyFollow').checked=false;
  this.setGuide(this.match.points);
  this.match=null;this.cursor=null;this.tool='insert';
  this.render();this.map.focus();
 }
 chooseTool(tool){
  if(!this.editable||this.drag||$(tools[tool]).disabled)return;
  this.tool=tool;this.render();
 }
 resetGuide(points){
  this.match=null;this.edits=[];this.undone=[];this.tool='create';this.cursor=null;this.setGuide(points);
 }
 setGuide(guide){
  this.stopCheck();
  this.search=null;
  this.missed=false;this.ghost=this.issuePin=null;this.guide=guide;
  this.curve=guideCurve(guide,this.units);
  this.points=this.curve.points;
 }
 async start(paths){
  if(this.busy||!$('newTrackDialog').open||this.dialog.open&&!this.source?.view_only)return;
  if(this.dialog.open&&$('surveyWizard').getAttribute('aria-expanded')==='true')$('surveyWizard').click();
  this.screen=this.pixel=this.token=this.report=this.image=this.source=this.explorer=null;
  this.units=[1,1];
  this.resetGuide([]);this.reverse=false;this.scale=1;this.z=1;this.origin=[0,0];
  $('surveyStyle').value='desert';
  $('surveyScale').value=100;$('surveyGround').checked=$('surveyReverse').checked=false;
  $('surveyCredit').value='';$('surveyFollow').checked=false;$('surveyWidth').value='4.2';
  $('surveyRadius').value=0;$('surveyRadius').oninput();
  $('surveyQuality').hidden=true;
  for(const id of ['traceOptions','traceMatch','surveyAreas','surveyBrowse','reviewOptions','surveyGridHelp','surveyRedo','surveyStrip','surveyNext','surveyManual','surveyBack','surveyUndo',...Object.values(tools)])$(id).hidden=true;
  for(const id of ['surveyLength','surveyInfo','surveySource','surveyMapHint'])$(id).textContent='';
  $('surveyTitle').textContent='Opening survey…';
  $('surveyScaleBar').hidden=true;
  $('surveyFit').hidden=$('surveyWizard').hidden=true;
  if(!this.dialog.open)this.dialog.showModal();
  canvas(this.map);
  await this.run('Reading the survey and checking coverage…',async()=>{
   let reply=await this.rpc('survey.open',{paths,assist:true,browse:'auto'});
   while(reply.progress){
    const {points,total}=reply.progress;
    $('surveyTitle').textContent='Mapping the ground · '+Math.min(99,Math.floor(100*points/total))+'%';
    $('surveySource').textContent=points.toLocaleString()+' of '+total.toLocaleString()+' points';
    $('surveyStatus').textContent='Building a map for browsing. Close to cancel.';
    $('exitSurvey').disabled=false;
    if(!this.dialog.open){await this.rpc('survey.close',{token:reply.token});return}
    reply=await this.rpc('survey.overview',{token:reply.token});
   }
   const {token,source,preview}=reply;
   if(!this.dialog.open){await this.rpc('survey.close',{token});return}
   let image=null;
   if(preview){image=new Image();image.src=preview;await image.decode()}
   if(!this.dialog.open){await this.rpc('survey.close',{token});return}
   if(source.overview)this.explorer=new SurveyExplorer(this,source,image);
   this.setGround(token,source,image);
  });
  if(!this.source&&this.dialog.open){$('surveyTitle').textContent='Couldn’t open this survey';$('surveySource').textContent=''}
  if(this.source?.view_only)this.showWizard?.();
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
  if(this.match||this.drag||this.busy||!this.token||this.source.view_only)return;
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
  const s=this.exploring?this.explorer.source:this.source;
  const units=this.exploring?s.resolution_m:this.units;
  points=points||this.route?.line||[[0,0],[(s.width??2)-1,(s.height??2)-1]];
  const x=points.map(p=>p[0]),y=points.map(p=>p[1]);
  const x0=Math.min(...x),x1=Math.max(...x),y0=Math.min(...y),y1=Math.max(...y);
  this.z=Math.min(Math.max(20,this.map.clientWidth-pad*2)/Math.max(10,(x1-x0)*units[0]),
   Math.max(20,this.map.clientHeight-pad*2)/Math.max(10,(y1-y0)*units[1]));
  this.origin=[(x0+x1)/2,(y0+y1)/2];this.render();
 }
 trim(side,index){
  this[side]=side==='first'?clamp(index,0,this.last-1):clamp(index,this.first+1,this.route.line.length-1);
  this.render();
 }
 record(edit){
  this.edits.push(edit);
  this.undone=[];
  $('surveyStatus').textContent='';
 }
 redo(){
  if(!this.editable||this.drag||!this.undone.length)return;
  const {guide,edit,follow}=this.undone.pop();
  if(edit)this.edits.push(edit);
  if(follow!=null)$('surveyFollow').checked=follow;
  $('surveyStatus').textContent='';
  this.setGuide(guide);this.render();
 }
 undo(){
  if(!this.editable||this.drag||(!this.edits.length&&!this.points.length))return;
  const edit=this.edits.pop();
  this.undone.push({edit,guide:this.guide,follow:edit?.follow!=null?$('surveyFollow').checked:null});
  if(edit?.follow!=null)$('surveyFollow').checked=edit.follow;
  $('surveyStatus').textContent='';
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
  this.record({index});
  this.setGuide(guide);
  this.render();
 }
 get width(){
  return this.route?.width??clamp(Number($('surveyWidth').value)||4.2,2,12);
 }
 get canRegrid(){
  return !!(this.source?.cloud_grid&&this.source.coverage?.missing&&this.units[0]<2);
 }
 gridHint(){
  const short=this.match&&!this.points.length&&this.match.choices[0].length<400;
  $('surveyGridHelp').hidden=!!this.route||!!this.match?.area||!this.canRegrid||!(this.missed||short||this.check?.hole);
 }
 stopCheck(){
  clearTimeout(this.check?.timer);
  this.check=null;
  $('surveyIssue').hidden=true;
 }
 checkCoverage(){
  // Only inspect a settled line. Opening another tile, changing the width or
  // reshaping a bend must invalidate even a reply already on its way back.
  const {guide,curve,width,token}=this;
  if(!this.editable||this.drag||this.ghost||!this.dialog.isConnected||
     curve.issue||!(curve.knots?.at(-1)>=40)){
   this.stopCheck();return;
  }
  if(this.check?.guide===guide&&this.check.width===width)return;
  this.stopCheck();
  const check=this.check={guide,width};
  check.timer=setTimeout(async()=>{
   if(check!==this.check||this.busy||this.drag)return;
   try{
    const result=await this.call('inspect_line',{route_pixels:curve.controls,width_m:width});
    if(this.check!==check||this.token!==token||!this.editable||this.ghost||this.drag)return;
    const {gap,overlap,steep}=result;
    if(!gap&&!overlap&&!steep)return;
    check.pixel=gap?.pixel??result.pixel;
    check.hole=gap?.kind==='NoData';this.gridHint();
    const button=$('surveyIssue');
    button.textContent=(gap?'Missing ground at '+gap.at_m+' m · '+gap.side:
     steep?steep.label+' at '+steep.at_m+' m':'Possible overlap at '+overlap.at_m+' m')+' · Show on map';
    button.title=result.warning||'This line may have left the road. Zoom in and drag the bend or undo the last edit.';
    button.hidden=false;
   }catch{
    // Non-blocking guidance. Review road still runs authoritative validation.
   }
  },360);
 }
 checkBends(){
  const line=this.match?.curve.line??this.route?.line??this.curve.line;
  const first=this.route?this.first:0,last=this.route?this.last:line.length-1;
  const prev=this.analysis,width=this.width;
  if(prev&&prev.line===line&&prev.first===first&&prev.last===last&&prev.width===width){$('surveyQuality').hidden=line.length<2;return}
  const spots=bendWarnings(line,this.units,width,first,last);
  const areas=inspectionAreas(spots,line);
  this.analysis={line,first,last,width,spots,areas,next:0};
  $('surveyQuality').hidden=line.length<2;
  const button=$('surveyBends');
  button.hidden=!spots.length;
  button.textContent='Inspect bends ('+areas.length+')';
  $('bendReason').textContent=areas[0]?.reason??'';
 }
 inspectBend(){
  const a=this.analysis;
  const spot=a.areas[a.next];
  this.fitView(a.line.slice(Math.max(a.first,spot.first-14),Math.min(a.last,spot.last+14)+1));
  $('bendReason').textContent=spot.reason;
  $('surveyBends').textContent='Bend '+(a.next+1)+' of '+a.areas.length+(a.areas.length>1?' · Next':' · Zoom');
  a.next=(a.next+1)%a.areas.length;
 }
 render(){
  const {source:s,route:r,first:a,last:b}=this;
  const blocked=!!s?.view_only,matching=!!this.match,editing=!blocked&&!matching&&!r;
  $('surveyAreas').hidden=!this.exploring;
  $('surveyBrowse').hidden=!this.explorer||this.exploring||!!r||!!this.match?.area;
  if(this.exploring){
   for(const id of ['traceOptions','traceMatch','reviewOptions','surveyGridHelp','surveyRedo','surveyStrip','surveyNext',
                    'surveyManual','surveyBack','surveyUndo','surveyQuality','surveyWizard','surveyIssue',...Object.values(tools)])$(id).hidden=true;
   $('surveyFit').hidden=$('surveyWizard').hidden=false;
   this.explorer.render();return;
  }
  const n=this.curve.controls.length;
  $('surveyTitle').textContent=blocked?'Survey preview':r?'Shape your route':matching?'Check the suggested road':'Choose a road';
  $('traceOptions').hidden=!editing;
  $('traceMatch').hidden=!matching;
  $('surveyFind').textContent=!n?'Find a road':n===1?'Trace from here':n===2?'Follow road between points':'Follow my line';
  $('findHint').textContent=!n?'Search this view, or click a start and finish to guide the search.':
   n===1?'Look for a road from this point, or click where you want to finish.':
   'Preview a route along the terrain. Add a point at a fork to guide it.';
  $('dragOptions').hidden=n<2;
  $('surveyClear').hidden=!n;
  $('reviewOptions').hidden=$('surveyStrip').hidden=!r;
  $('surveyBack').hidden=!s||!r;
  $('surveyWizard').hidden=!!r||matching;
  $('surveyFit').hidden=blocked&&!this.image;
  $('surveyNext').hidden=blocked||matching;
  $('surveyManual').hidden=blocked||!r;
  const lastEdit=this.edits.at(-1);
  $('surveyUndo').hidden=!editing||(!this.points.length&&!lastEdit);
  $('surveyUndo').textContent=lastEdit?.action?'Undo '+lastEdit.action:lastEdit?.gpx?'Undo GPX':lastEdit?.removed?'Undo delete':lastEdit?.before?'Undo move':'Undo point';
  $('surveyRedo').hidden=!editing||!this.undone.length;
  $('surveyInsert').disabled=this.points.length<2||this.points.length>=10000;
  $('surveyDelete').disabled=!this.points.length;
  if($(tools[this.tool]).disabled)this.tool='create';
  for(const [tool,id] of Object.entries(tools)){
   $(id).hidden=!editing;
   $(id).setAttribute('aria-pressed',String(this.tool===tool));
  }
  $('surveyNext').textContent=r?'Autofill & preview':'Review road';
  $('surveyMapHint').textContent=matching?'Drag A or B to trim  ·  Drag elsewhere to pan  ·  Esc to go back':
   r?'Drag A or B to trim  ·  Drag to pan  ·  Scroll to zoom':
   blocked||this.tool==='pan'?'Drag to pan  ·  Scroll to zoom'+(blocked?'':'  ·  Esc to draw'):
   this.tool==='delete'?'Click a point to delete it  ·  Esc to draw':
   this.tool==='insert'?'Drag any part of the line  ·  Click to insert  ·  Esc to draw':
   n?'Drag from the orange end to continue  ·  Drag a bend to adjust  ·  Right-drag to pan':
   'Click to place points  ·  Drag to sketch  ·  Right-drag to pan  ·  Scroll to zoom';
  if(this.map.style)this.map.style.cursor=editing&&!this.panHeld&&this.tool!=='pan'?'crosshair':'grab';
  if(blocked&&!this.image)$('surveyMapHint').textContent='Open Contour Wizard for help with this ground file.';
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
  }else if(matching){
   $('surveyLength').textContent='';
   $('surveyInfo').textContent=this.match.area?'Check this line up close or go back to compare other roads.':
    'You can drag any bend after choosing the line. Undo trace restores the previous guide.';
  }else{
   const length=this.curve.knots?.at(-1)??0;
   $('surveyLength').textContent=blocked?'View only':n<2?n?'Start marked':'':'≈ '+metres(length);
   $('surveyInfo').textContent=s.view_only||this.curve.issue||(this.points.length>=10000?'10,000 point limit reached. Delete a point to add another.':
    n<2?'You can also draw by dragging the mouse.':length<80?'Aim for at least 80 m of road.':
    this.points.length+' points · Leave 16 m of ground on each side.');
   $('surveyNext').disabled=this.points.length<2||!!this.curve.issue||!$('surveyGround').checked;
  }
  this.checkCoverage();this.gridHint();
  this.draw();
 }
 // Hit-test the same pins we draw, even on a dense GPX at low zoom.
 *pins(){
  let prev=null;
  for(let i=0;i<this.points.length;i++){
   const p=this.screen(this.points[i]);
   const spacing=this.tool==='delete'?6:15;
   if(prev&&distance(p,prev)<spacing&&i!==this.points.length-1)continue;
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
  if(this.exploring){this.explorer.move(p);return}
  if(this.drag||!this.editable||this.tool==='pan'||this.panHeld)return;
  const index=p?this.nearestPin(p):-1;
  if(this.map.style)this.map.style.cursor=index<0?'crosshair':this.tool==='delete'?'pointer':
   this.tool==='create'&&index===this.points.length-1?'crosshair':'grab';
  if(index!==this.highlight)this.draw();
 }
 draw(){
  const {c,w,h}=canvas(this.map),{route:r,first:a,last:b,origin,z}=this;
  const {source:s,image}=this.exploring?this.explorer:this.explorer?.peek??this;
  const units=this.exploring?s.resolution_m:this.units;
  const dx=units[0]*z,dy=units[1]*z;
  const screen=([x,y])=>[w/2+(x-origin[0])*dx,h/2+(y-origin[1])*dy];
  this.screen=screen;
  this.pixel=([x,y])=>[origin[0]+(x-w/2)/dx,origin[1]+(y-h/2)/dy];
  if(s&&image?.naturalWidth){
   c.drawImage(image,...screen([-.5,-.5]),s.width*dx,s.height*dy);
  }else{
   c.strokeStyle='#d5ddce';c.lineWidth=1;
   const grid=10**Math.ceil(Math.log10(36/z))*z;
   const o=screen([0,0]);
   for(let i=o[0]%grid;i<w;i+=grid)path(c,[[i,0],[i,h]],'#d5ddce',1);
   for(let i=o[1]%grid;i<h;i+=grid)path(c,[[0,i],[w,i]],'#d5ddce',1);
  }
  // The survey zoom is CSS pixels per metre, including non-square grids.
  const bar=$('surveyScaleBar'),target=108/z,tick=10**Math.floor(Math.log10(target));
  const step=[5,2,1].find(n=>n*tick<=target)*tick;
  bar.hidden=w<($('surveyMapHint').offsetWidth||0)+188;
  if(!bar.hidden){
   bar.style.width=Math.round(step*z)+'px';
   const label=step>=1000?step/1000+' km':step<1?Math.round(step*100)+' cm':step+' m';
   if(bar.textContent!==label)bar.textContent=label;
  }
  if(this.exploring){this.explorer.draw(c,path,endMark);return}
  const moving=!!this.drag?.guide;
  if(!moving)this.checkBends();
  this.highlight=this.editable&&this.tool!=='pan'&&this.cursor&&!this.drag?this.nearestPin(this.cursor):-1;
  const line=(moving?this.curve.line:this.analysis.line).map(screen);
  if(this.match){
   if(!this.match.area&&this.points.length>1){
    c.setLineDash([7,5]);path(c,this.curve.line.map(screen),'#ffffffcc',2);c.setLineDash([]);
   }
   if(this.match.full&&this.match.curve!==this.match.full){
    c.setLineDash([6,5]);
    path(c,this.match.full.line.map(screen),'#ffffffcc',3);
    c.setLineDash([]);
   }
   path(c,line,'#382606',Math.max(7,this.width*z+2));
   path(c,line,'#ffd569',Math.max(4,this.width*z));
   for(const spot of this.analysis.spots)path(c,line.slice(spot.first,spot.last+1),spot.level===2?'#ff5542':'#ffcb38',4);
   endMark(c,line[0],true);endMark(c,line.at(-1),false);
   return;
  }
  if(this.drag?.stroke&&this.drag.moved){
   const pts=this.drag.stroke.map(screen);
   if(this.points.length&&!this.drag.join)pts.unshift(screen(this.points.at(-1)));
   path(c,pts,'#142e27bb',6);path(c,pts,'#55e4aa',3);pin(c,...pts.at(-1),'#24543b',4);
  }
  if(this.ghost&&!r){
   const preview=this.ghost.map(screen);
   path(c,preview,'#453011',9);path(c,preview,'#ffd569',6);
  }
  const mark=()=>{
   if(this.issuePin&&!r){
    const [x,y]=screen(this.issuePin);
    pin(c,x,y,'#db421c',8);
    c.beginPath();c.arc(x,y,14,0,Math.PI*2);
    c.strokeStyle='#5d210e';c.lineWidth=2;c.stroke();
   }
  };
  if(!line.length){mark();return}
  const selected=r?line.slice(a,b+1):line;
  if(r){
   path(c,line,'#626e6888',3);
  }
  const width=this.width*z;
  path(c,selected,'#142e27bb',Math.max(6,width+2));
  if(width>4)path(c,selected,'#fff6d5ab',width);
  path(c,selected,'#55e4aa',3);
  if(r&&s){c.setLineDash([5,6]);path(c,this.curve.line.map(screen),'#fff9',1.5);c.setLineDash([])}
  if(!moving)for(const spot of this.analysis.spots){
   path(c,line.slice(spot.first,spot.last+1),spot.level===2?'#ff5542':'#ffcb38',5);
  }
  if(!r){
   for(const [i,[x,y]] of this.pins()){
    if(x< -8||x>w+8||y< -8||y>h+8)continue;
    const end=i===this.points.length-1;
    pin(c,x,y,this.tool==='delete'?'#ab382c':end?'#a94d1f':'#203b32',!i||end?5:this.points.length>40?2.5:4);
   }
   if(this.highlight>=0)pin(c,...screen(this.points[this.highlight]),this.tool==='delete'?'#d02925':'#216a50',7);
   mark();
   return;
  }
  if(this.steep)pin(c,...line[this.steep.index],'#b44f23');
  for(const fix of r.repairs)if(a<=fix.index&&fix.index<=b)
   pin(c,...line[fix.index],this.selected.has(fix.index)?'#256144':'#b44f23');
  for(const i of [a,b])endMark(c,line[i],(i===a)!==this.reverse);
 }
 beginDrag(e){
  const p=point(e),r=this.route;
  const d=this.drag={p,origin:this.origin,pointer:e.pointerId,pan:true};
  if(e.button!==0||this.panHeld)return;
  if(this.exploring){
   const explorer=this.explorer;
   explorer.cursor=null;
   d.area=true;
   const i=explorer.marks.findIndex(q=>distance(p,this.screen(q))<=14);
   if(i>=0){d.end=i;d.original=explorer.marks[i]}
   return;
  }
  if(this.match){
   const m=this.match;
   const a=distance(p,this.screen(m.curve.line[0])),b=distance(p,this.screen(m.curve.line.at(-1)));
   if(Math.min(a,b)<17){d.segment=a<=b?'first':'last';d.saved=[m.first,m.last]}
   return;
  }
  if(r){
   const near=['first','last'].find(side=>distance(p,this.screen(r.line[this[side]]))<17);
   if(near){d.side=near;d.trim=this[near]}
   return;
  }
  if(!this.editable||this.tool==='pan')return;
  d.pan=false;
  d.index=this.nearestPin(p);
  if(this.tool==='delete')return;
  // Drawing from the last dot continues a stroke. Adjust can move either end.
  const extend=this.tool==='create'&&d.index>=0&&d.index===this.points.length-1;
  if(!extend){
   let guide=this.guide,curve=this.curve;
   if(d.index<0&&guide.length<10000){
    const hit=insertHandle(curve,this.screen,p);
    if(hit){
     d.index=hit.index;d.hit=hit;
     guide=guide.slice();guide.splice(hit.index,0,hit.item);
     curve=guideCurve(guide,this.units);
    }
   }
   if(d.index>=0){
    const pin=this.screen(curve.points[d.index]);
    const offset=distance(p,pin)>1?pin.map((v,i)=>v-p[i]):[0,0];
    Object.assign(d,{guide,curve,offset,before:this.guide,radius:Number($('surveyRadius').value)});
    return;
   }
  }
  if(this.tool!=='create')return;
  const [x,y]=this.pixel(p);
  if(x<0||y<0||x>=this.source.width||y>=this.source.height){d.pan=true;return}
  const last=this.points.at(-1);
  d.join=last&&distance(this.screen(last),p)<16;
  d.stroke=[d.join?last:this.limit(p)];
 }
 finishStroke(d){
  const stroke=smoothStroke(d.stroke,this.units,this.z);
  if(!stroke.length){this.render();return}
  if(d.join)stroke.shift();
  const next=[...this.guide,...stroke];
  const {width,height}=this.source;
  const issue=next.length>10000?'This stroke would exceed 10,000 points. Try a shorter stroke.':
   stroke.some(([x,y])=>x<0||y<0||x>width-1||y>height-1)?'Keep the stroke inside the survey.':
   guideCurve(next,this.units).issue;
  if(issue){$('surveyStatus').textContent=issue+' Your line is unchanged.';this.render();return}
  this.record({before:this.guide,action:'stroke'});
  this.setGuide(next);this.render();
 }
 cancelDrag(){
  const d=this.drag;
  if(!d)return;
  this.drag=null;this.cursor=null;
  if(d.before)this.setGuide(d.before);
  if(d.side)this[d.side]=d.trim;
  if(d.segment)this.range(...d.saved);
  if(d.end!=null)this.explorer.marks[d.end]=d.original;
  this.origin=d.origin;
  if(this.map.hasPointerCapture?.(d.pointer))this.map.releasePointerCapture(d.pointer);
  this.render();
 }
 events(){
  const map=this.map,profile=$('surveyProfile');
  map.oncontextmenu=e=>e.preventDefault();
  map.onwheel=e=>{
   e.preventDefault();if(!this.token||this.busy||this.drag||!this.pixel)return;
   this.cursor=point(e);
   const at=this.pixel(point(e)),z=clamp(this.z*Math.exp(-e.deltaY*.0015),.00001,120);
   this.origin=at.map((v,i)=>v-(v-this.origin[i])*this.z/z);this.z=z;
   if(this.exploring){this.explorer.cursor=null;this.explorer.hint()}
   this.draw();
  };
  map.onpointerdown=e=>{
   if(!this.token||this.busy||!this.screen||this.drag||e.button>2)return;
   if(e.button===1)e.preventDefault();
   this.stopCheck();this.beginDrag(e);
   map.setPointerCapture(e.pointerId);
   map.focus?.({preventScroll:true});
  };
  map.onpointerleave=()=>this.hover(null);
  map.onpointermove=e=>{
   const d=this.drag,p=point(e);
   if(!d){this.hover(p);return}
   if(d.pointer!==e.pointerId||!this.token||(!d.moved&&distance(d.p,p)<(d.stroke?5:3)))return;
   d.moved=true;
   if(d.end!=null){
    this.explorer.marks[d.end]=this.explorer.position(p);
    this.explorer.pending=null;this.draw();return;
   }
   if(d.side||d.segment){
    let best=Infinity,idx=0;
    const line=d.segment?this.match.full.line:this.route.line;
    line.forEach((q,i)=>{const delta=distance(p,this.screen(q));if(delta<best){idx=i;best=delta}});
    if(d.segment){
     const [a,b]=d.saved;
     const span=Math.ceil(80/line[1][2]);
     if(d.segment==='first')this.range(Math.max(0,Math.min(idx,b-span)),b);
     else this.range(a,Math.min(line.length-1,Math.max(idx,a+span)));
     this.draw();
    }else this.trim(d.side,idx);
    return;
   }
   if(d.guide){
    const target=this.limit(p.map((v,i)=>v+d.offset[i]));
    const radius=d.radius||pullRadius(d.curve.points[d.index],target,this.units);
    $('surveyMapHint').textContent='Blending up to '+radius+' m along the road  ·  Esc to cancel';
    this.setGuide(movePoint(d.guide,d.curve,d.index,target,radius,this.source));
   }
   else if(d.stroke){
    if(distance(this.screen(d.stroke.at(-1)),p)<1)return;
    d.stroke.push(this.limit(p));
   }else{
    const units=this.exploring?this.explorer.source.resolution_m:this.units;
    this.origin=d.origin.map((v,i)=>v-(p[i]-d.p[i])/this.z/units[i]);
    if(map.style)map.style.cursor='grabbing';
   }
   this.draw();
  };
  map.onpointerup=e=>{
   const d=this.drag;
   if(!d||d.pointer!==e.pointerId)return;
   const p=point(e);
   if(d.stroke&&distance(d.p,p)>=5){
    d.moved=true;
    if(distance(this.screen(d.stroke.at(-1)),p)>.01)d.stroke.push(this.limit(p));
   }
   this.drag=null;
   if(d.moved){
    this.cursor=p;
    if(d.stroke){this.finishStroke(d);return}
    if(d.guide)this.record({before:d.before});
    this.render();return;
   }
   if(d.area){if(d.end==null)this.explorer.select(p);return}
   this.hover(p);this.checkCoverage();
   if(d.pan||!this.editable||e.button!==0)return;
   if(this.tool==='delete'){
    if(d.index<0||this.nearestPin(p)!==d.index)return;
    const {next,undo}=deletePoint(this.guide,this.points,d.index);
    this.record(undo);
    this.setGuide(next);this.render();
   }else if(d.index<0||(d.hit&&this.tool==='insert')){
    this.addPoint(p);
   }
  };
  map.onlostpointercapture=map.onpointercancel=e=>{
   if(this.drag&&this.drag.pointer===e.pointerId)this.cancelDrag();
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
