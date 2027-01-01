import {TransformBar,changeTransform,stepTransform,dragTransform,nudge,samePoint,selectionPose,transformSelection} from "./driver_controls.js";
import {Driver} from "./driver.js";
import {navigationDelta} from "./navigation.js";
import {paintingTool,brushWheel} from "./shortcuts.js";
import {camberEditor} from './camber.js';
import {stageScope,roadStore} from './road_store.js';
import {mountRoadWizard} from './road_wizard.js';
import {roadEditor} from './road_editor.js';
import {applyEdit} from './wizard_paint.js';
import {helper} from "./helper.js";
import {workbench,noticeLog} from "./workbench.js";
import {assetIndex,findAssets,cardContent} from './asset_finder.js';
import {assetAdvisory} from "./asset_advisory.js";
import {matchesTestingFilter,testingDescription} from "./asset_testing.js";
import {fineDetailSize,matchesSizeFilter} from "./asset_size.js";
import {Survey,View,ink,tint} from "./map.js";
import {CollaborationUI} from "./collaboration_ui.js";
import {LandmarksUI} from "./landmarks_ui.js";
import {GreeceFillUI, applyGreeceFill, checkDraftSurface, setBackground} from "./greece_fill_ui.js";
import {bindDressing,showDressing,dressingPreview} from "./stage_dressing.js";
import {WorkflowUI} from "./workflow_ui.js";
import {startNotice,startScreen} from "./start.js";
import {draftUpdateBody} from "./draft_save.js";
import {singlePlacement} from "./placement.js";
import {fenceBounds,fenceLength,fencePlacement} from "./fence_spacing.js";
import {LayersUI} from "./layers_ui.js";
import {FirstTrackGuide, installToolTips} from "./guide.js";
let workUI,lastEditTool="paint";
const guide=new FirstTrackGuide({isDismissed:()=>rpc('guide.status',{}),dismissForever:()=>rpc('guide.dismiss',{}),onError:message=>note(message)});
installToolTips();
const $=id=>document.getElementById(id), view=new View($("map")),ctx={assets:new Map(),tool:"paint",radius:9,edits:true,removed:new Set(),cursor:null};
const settings={radius:9,density:6,randomness:65,size:100},groups=Object.keys(ink);
let savedRevision,chosen,doc,stage,gesture,space=false,history=[],future=[],serial=0,saveChain=Promise.resolve(),loadToken=0,loading=false,limit=36,raf=0,brushCount=0,pendingChanges=false,buildJob;
const note=noticeLog();
let advanced=false;
const simple=()=>document.body.classList.contains('simple');
function showWorkspace(manual,remember=true){
 if(gesture)finish(null,false);
 stopNavigation();
 if(remember)advanced=manual;
 document.body.classList.toggle('simple',!manual);
 $('simpleMode').setAttribute('aria-pressed',String(!manual));
 $('advancedMode').setAttribute('aria-pressed',String(manual));
 $(manual?'advancedVisibility':'simpleVisibility').append($('mapLayers'));
 expandCamera(false);
 if(doc){
  tool(manual?(live?'select':lastEditTool):'pan');
  if(manual)library();
  view.resize();redraw();
 }
}
$('simpleMode').onclick=()=>showWorkspace(false);
$('advancedMode').onclick=()=>showWorkspace(true);
function reviewRoad(){
 if(!doc||!stage.new_stage)return;
 if(!ctx.edits)$('showEdits').click();
 mode('driver');
 hint();redraw();
}
function finishRoute(style,manual){
 if(manual){
  const preset=style==='forest'?'forest_360':'elatia_360';
  if(doc.far_away?.preset!==preset){
   const before=snapshot();
   setBackground(doc,preset);syncFar();syncRoadWidth();record(before);
  }
  showWorkspace(true);reviewRoad();return;
 }
 if(style==='transfer'){if(simple())reviewRoad();return}
 if(style==='forest'||style==='desert'){
  greeceFillUI.start(style);
 }else greeceFillUI.choose();
}
const desk=workbench({
 chosen:()=>chosen,preview:()=>previewAsset,notice:note,refresh:refreshLibrary,expand:expandCamera,advanced:()=>{if(simple())showWorkspace(true)}
});
const layersUI=new LayersUI({
 current:()=>({placements:doc?.added,assets:ctx.assets,chosen:chosen?.path}),
 onTabChange:()=>{syncEraseScope();syncLayerHighlight();},
 select:asset=>{if(loading)return;if(gesture)finish(null,false);pick(asset);desk.section(true);tool(lastEditTool);},
 remove:removeLayerPlacements,
 note,
});
async function api(url,body){let r=await fetch(url,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:body instanceof Blob?body:JSON.stringify(body)});if(!r.ok){let t=await r.text();try{t=JSON.parse(t).error}catch{}throw Error(t)}return r}
const json=async(u,d)=>(await api(u,d)).json();
const camber=camberEditor(rpc,()=>stage?.key,{
 eligible:key=>key===doc?.stage&&!stage.official,
 async open(key){
  if(key!==doc?.stage||loading||workUI.saving)throw Error('Wait for the current road to open.');
  const source=doc,version=serial;
  const route=await rpc('camber.preview',{stage:key,revision:source.revision,pavement:source.pavement,test_window:source.test_window});
  if(source!==doc||version!==serial)throw Error('The painting changed. Reopen Camber in 3D.');
  const named=workUI.editingDraft();
  return {...route,title:named?.name||stage.name,named:!!named,edits:source.draft_camber||[],
   stage_version:{surround:source.far_away?.preset},landscape:camberLandscape,
   async saveDraft(edits,name){
    if(source!==doc||version!==serial||workUI.saving)throw Error('The painting changed. Reopen Camber in 3D.');
    const active=workUI.editingDraft();
    const saved=active?await workUI.updateDraft(active,{showProgress:true,camberEdits:edits}):
     await workUI.saveDraft(name,{camberEdits:edits,showProgress:true});
    return saved.name;
   }};
 },
 close(){camberDriver?.resetScene();if(camberDriver)camberDriver.failed=false}
});
const paintingSource=()=>doc?.added.length||workUI?.editingDraft()?.id?
 {stage:doc.stage,revision:savedRevision,id:workUI.editingDraft()?.id}:null;
const activeRoad=()=>stage?.key?stageScope(stage.key,workUI?.editingDraft()):null;
const road=roadEditor({
 draft:()=>workUI?.editingDraft(),
 painting:repair=>repair||doc?.added.length?paintingSource():null,
 rpc,refreshStageList,load:loadSketch,openCamber:camber.open,afterCreate:finishRoute,style:()=>doc?.far_away?.preset==='forest_360'?'forest':'desert',
 current:()=>stage,
 canOpen:()=>!loading&&!gesture&&!creatingTrack&&!workUI?.saving&&!workUI?.startingBuild,
 hasChanges:()=>pendingChanges,
 note
});
function paintingContext(){
 return {survey:view.survey,doc,rows:doc?.added,count:doc?.added.length,asset:chosen,serial,station:view.station,
  blocked:!doc||loading||!!gesture||view.mode!=='plan'||!ctx.edits||!!workUI?.saving||!!workUI?.startingBuild||
   !!document.querySelector('dialog[open]'),
  canPlace,occupied:(x,y)=>view.painted(ctx).query(x-.03,y-.03,x+.03,y+.03).some(i=>{
   const p=doc.added[i];
   return Math.hypot(p.x-x,p.y-y)<.03;
  })};
}
function trialReady(){
 return !!doc&&!loading&&!moving&&!transient&&(!gesture||gesture.pan)&&!stage?.official&&!workUI?.saving&&!workUI?.startingBuild&&
  !document.querySelector('dialog[open]');
}
function recordWizard(before){
 record(before);
 const original=doc,version=serial;
 const current=()=>doc===original&&serial===version&&history.at(-1)===before;
 return {current,revert(){
  if(!current()||!trialReady()||gesture)throw Error('Finish the current edit or use Undo in the editor.');
  hist(true);
 }};
}
const wizardRequest=(action,fields)=>json('/api/helper',{action,...fields});
const assistant=helper({
 memoryScope:activeRoad,memoryRpc:rpc,
 capture(){
  if(!doc||loading||!view.survey)throw Error('Open a painting and wait for the view to load.');
  if(!live)return view.canvas;
  if(!driver.ready||!driver.frame||driver.survey!==view.survey)throw Error('Wait for Driver view to load.');
  // WebGL can clear the drawing buffer after presentation. Read in the same task.
  driver.renderer.render(driver.frame);
  return driver.canvas;
 },
 experiment(){
  if(!trialReady()||gesture)return null;
  const original=doc,version=serial,rows=doc.added,count=rows.length,survey=view.survey,visible=ctx.edits;
  const [cx,cy]=live?driver.camera.eye:view.mode==='driver'?survey.at(view.station):[view.x,view.y];
  let index;
  const current=()=>trialReady()&&doc===original&&version===serial&&survey===view.survey&&rows===doc.added&&
   rows.length===count&&visible===ctx.edits;
  return {current,version,pavement:doc.pavement,width:doc.road_texture_width_m??null,rows,assets:ctx.assets,center:[cx,cy],survey,visible,
   nearby(radius){
    index??=view.painted(ctx);
    return index.query(cx-radius,cy-radius,cx+radius,cy+radius);
   },
   canPlace(asset,x,y,scale){
    return canPlace(asset,x,y,scale)&&(asset.group!=='Trees'||survey.clearance(x,y)>=radiusFor(asset)*scale);
   },
   apply(patch){
    if(!current()||gesture)throw Error('The painting changed. Preview again.');
    const before=snapshot(!!patch.added);
    if(patch.added&&selection.size)selectObject(null);
    Object.assign(doc,patch);
    syncRoadWidth();
    return recordWizard(before);
   }
  };
 },
 paintingContext,
 commitPainting(plan){
  const next=applyEdit(plan,paintingContext());
  const before=snapshot(true);
  doc.added=next;
  this.trials.applied(recordWizard(before));
  note('Wizard edit applied · Undo to revert · Save to keep the painting');
 },
 editRoad:road.open,
 async reviewVerge(){
  const original=stage,version=serial;
  const current=()=>stage===original&&version===serial&&trialReady()&&!gesture&&!pendingChanges;
  if(!current())throw Error('Finish your edit and save the painting first. I’ll use that version for the copy.');
  const report=await rpc('stage.review_verges',{stage:original.key,painting:paintingSource()});
  if(!current())throw Error('The painting changed during the check. Ask me to check it again.');
  return {report,async create(){
   if(!current())throw Error('The painting has changed. Check the bends again before making a copy.');
   stopNavigation();
   return road.repair();
  }};
 },
 async previewRoad(text,turns){
  const at=view.station;
  stopNavigation();
  if(await road.open('plan',at))showSketchWizard(text,turns);
 },
 async openRoadEditor(target){
  if(loading||gesture||creatingTrack||workUI?.saving||workUI?.startingBuild||document.querySelector('dialog[open]'))
   return 'Finish the current action before opening a road editor.';
  stopNavigation();
  if(target==='camber'){
   if($('openCamber').hidden)return 'Open a Free Draw or LiDAR draft to use Camber in 3D.';
   await camber.open(stage.key);
   return 'Camber in 3D is open. Save to keep your changes.';
  }
  if(target==='new')return await road.openNew()?'Free Draw opened. Choose Example to try a hairpin.':'Free Draw did not open.';
  if($('editRoad').hidden)return 'This road has no Free Draw sketch. Say “Open Free Draw” to start a new one.';
  if(pendingChanges)return 'Save your painting before opening its original sketch.';
  return await road.open(target)?'The sketch is open. Check the installation choice before continuing.':'The sketch did not open.';
 },
 read:()=>({survey:view.survey,station:view.station,mode:view.mode,tool:ctx.tool}),
 placements:()=>doc?.added||[],
 redraw:()=>redraw(),
 jump:value=>{
  if(!doc||!stage||loading||gesture)return;
  stopNavigation();
  jump(Math.min(stage.length,Math.max(0,value)));
 },
 request:wizardRequest
});
async function rpc(method,params,encode){
 const request={jsonrpc:'2.0',id:crypto.randomUUID(),method,params};
 const result=await json('/api/v1/rpc',encode?await encode(request):request);
 if(result.error)throw Error(result.error.message);return result.result;
}
async function checkpoint(name,replaceDraft,{showProgress=false,camberEdits}={}){
 if(stage?.official)throw Error('Use New Track → Open editable copy to save your own version.');
 if(gesture)finish(null,false);
 // Editor commands replace placement records and settings. Copy the arrays before yielding so later strokes stay unsaved.
 const copy=showProgress?{...doc,added:doc.added.slice(),removed:doc.removed.slice()}:clone(doc),version=serial;
 if(camberEdits)copy.draft_camber=camberEdits;
 if(showProgress)$('saveStatus').textContent='Saving draft…';
 const fromScope=activeRoad();
 const task=saveChain.catch(()=>{}).then(()=>rpc(replaceDraft?'draft.replace':'draft.create',replaceDraft?{project:copy,expected_revision:savedRevision,id:replaceDraft.id,expected_draft_revision:replaceDraft.revision}:{project:copy,expected_revision:savedRevision,name},showProgress?draftUpdateBody:undefined)).then(result=>{savedRevision=result.revision;return result;});
 saveChain=task.then(async result=>{
  if(!replaceDraft&&result.draft?.id&&fromScope?.stage===copy.stage){
   try{
    const source=await roadStore(rpc,fromScope);
    if(source.brief)await source.save({stage:copy.stage,draft:result.draft.id});
   }catch(e){note('Draft saved but the Wizard brief could not be copied. '+e.message)}
  }
  return result;
 });
 try{
  const result=await saveChain;
  if(camberEdits&&doc.stage===copy.stage)doc.draft_camber=camberEdits;
  if(serial===version&&doc.stage===copy.stage){pendingChanges=false;$('saveStatus').textContent='Draft saved';}
  else if(showProgress)$('saveStatus').textContent='Unsaved changes';
  return result;
 }
 catch(e){$('saveStatus').textContent='Draft save failed';throw e;}
}
async function restoreDraft(id){
 if(pendingChanges&&!confirm('Discard unsaved changes and open this draft?'))throw Error('Draft opening cancelled.');await saveChain.catch(()=>{});const result=await rpc('draft.restore',{stage:doc.stage,id,expected_revision:savedRevision});
 checkDraftSurface(stage,result.project);
 doc=result.project;savedRevision=result.revision;serial++;pendingChanges=false;history=[];future=[];refresh();syncFar();syncRoadWidth();syncLoadingPhoto();$('saveStatus').textContent='Draft opened';return result;
}
window.contourClose=async()=>{
 await Promise.all([road.flush(),assistant.flushMemory()]);
 if(!camber.canClose()||!road.canClose()){window.chrome.webview.postMessage({type:'close-cancelled'});return}
 if(gesture)finish(null,false);
 await saveChain.catch(()=>{});
 if(pendingChanges&&!confirm('Discard unsaved changes and close? Choose Cancel to keep painting or save your draft.')){
  window.chrome.webview.postMessage({type:'close-cancelled'});return;
 }
 if(greeceFillUI.dialog.open)greeceFillUI.cancel();
 pendingChanges=false;
 window.chrome.webview.postMessage({type:'close-ready'});
};

let live=false, selected=null, moving=null, boost=false, parked=null;
let stampPose={angle:0,scale:1}, transient=null, groupPose=null, copies=null, copyPose=null;
let selection=new Set();
const objectBar=new TransformBar({
 preview:(field,value,input)=>{if(editable())previewTransform(changeTransform(currentTransform(),field,value),input)},
 commit:(field,value)=>{if(editable())applyTransform(changeTransform(currentTransform(),field,value))},
 cancel:input=>previewTransform(null,input),
 step:(field,amount)=>{if(editable()){adjust(field,amount);canvas.focus()}}
});
let camberDriver;
function camberLandscape(canvas,w,h,camera){
 if(camberDriver?.failed)return null;
 try{
  camberDriver??=new Driver(document.createElement('canvas'),camber.redraw,()=>{},reason=>note('Camber landscape unavailable · '+reason));
  const frame={survey:view.survey,station:view.station,painted:state=>view.painted(state),canvas,w,h};
  camberDriver.draw(frame,{...ctx,cursor:null},null,0,null,camera);
  return camberDriver.ready?camberDriver.canvas:null;
 }catch(error){
  if(camberDriver)camberDriver.failed=true;
  note('Camber landscape unavailable · '+error.message);
  return null;
 }
}
const driver=new Driver($('perspective'),()=>{if(live)redraw()},(message,detail='')=>{
 $('sceneStatus').textContent=message;
 $('sceneStatus').title=detail || 'Local meshes with approximate lighting and materials. ACR may look different.';
},reason=>{
 if(!live)return;
 setLive(false);
 if(ctx.tool==='select'||ctx.tool==='stamp')tool(lastEditTool);
 $('mapHint').textContent='Schematic · Use the route slider to move';
 note('3D preview unavailable · '+reason);
 redraw();
});
function setLive(value){
 live=value;
 expandCamera(live&&document.querySelector('main').classList.contains('wide-camera'));
 $('viewport').classList.toggle('live',live);
 const erase=document.querySelector('[data-tool="erase"]');
 erase.setAttribute('aria-keyshortcuts',live?'3 X':'3 E');
 for(const id of ['perspective','driverHUD','selectObject','stamp'])$(id).hidden=!live;
 selectObject(null);
}
function expandCamera(wide){
 document.querySelector('main').classList.toggle('wide-camera',wide);
 const dock=$(wide?'driverHUD':'objectDock');
 if($('objectBar').parentElement!==dock)dock.append($('objectBar'));
 $('wideCamera').setAttribute('aria-pressed',String(wide));
 $('wideCamera').textContent=wide?'Show panels':'Expand';
 const focus=$('focusMap');
 focus.setAttribute('aria-pressed',String(wide));
 const label=wide?'Show side panels':'Hide side panels';
 focus.setAttribute('aria-label',label);focus.title=label+' (F)';
}
$('wideCamera').onclick=()=>{
 expandCamera($('wideCamera').getAttribute('aria-pressed')!=='true');
 canvas.focus();
};
$('focusMap').onclick=()=>$('wideCamera').click();
function placing(){
 return live&&ctx.tool==='stamp'&&chosen&&chosen.group!=='Terrain';
}
function currentTransform(){
 return moving||(selected?groupPose:placing()?stampPose:null);
}
function selectionLocked(){
 return [...selection].some(p=>p.id.startsWith('event-'));
}
function editable(){
 return live&&ctx.edits&&!loading&&!gesture&&currentTransform()&&!selectionLocked();
}
function showTransform(skip){
 const pose=transient||currentTransform();
 const revealing=$('objectBar').hidden;
 const state=live&&ctx.edits&&pose&&(selectionLocked()?'Fixed':
  moving||gesture?.transform==='move'?'Moving':selected?'Selected':'Placing');
 objectBar.show(state,selected?ctx.assets.get(selected.asset):chosen,pose,skip,selection.size||copies?.length||1);
 if(state&&revealing)desk.section(true);
}
function selectObject(p,extend=false){
 if(!extend)selection.clear();
 if(p){
  if(extend&&selection.has(p))selection.delete(p);
  else selection.add(p);
 }
 selected=[...selection].at(-1)||null;
 groupPose=selected?selectionPose([...selection]):null;
 moving=transient=null;
 if(selectionLocked())note('Selection contains a fixed event object. Shift-click it to deselect it before editing.');
 hint();
 redraw();
}
function hint(){
 showTransform();
 if(simple()){
  $('mapHint').textContent=live?'Drag to look  ·  WASD fly  ·  Q/E down/up  ·  Shift fast':
   view.mode==='plan'?'Drag to pan  ·  Scroll to zoom  ·  Ctrl+0 fit':'Scrub the route slider';
  return;
 }
 if(!live)return;
 const action=moving?'Click to move · Esc cancels':({
  select:selected?'Drag to move':'Click an object',stamp:'Click to place · Red is blocked',paint:'Drag to paint',erase:'Drag to erase',
  dropper:'Click to sample',pan:'Drag to look'
 })[ctx.tool];
 const shortcuts=currentTransform()&&ctx.edits&&!selectionLocked()?
  'Shift-click to select more  ·  Shift-drag selection to rotate  ·  Ctrl-drag to scale':
  'Right-drag to look  ·  WASD fly  ·  Q/E down/up  ·  Shift fast';
 $('mapHint').textContent=(selectionLocked()?'Fixed event object':action)+'  ·  '+shortcuts;
}
function canPlace(asset,x,y,scale){
 if(stage.test_window){
  const station=nearestStation(x,y);
  if(station<stage.test_window.from_m||station>stage.test_window.to_m)return false;
 }
 const pad=asset.group==='Terrain'?0:Math.min(30,radiusFor(asset)*scale*.8);
 return view.survey.clearance(x,y)>=pad&&view.survey.height(x,y)!==null;
}
function canStamp(p){
 const asset=ctx.assets.get(p.asset);
 if(!canPlace(asset,p.x,p.y,p.scale))return false;
 // Match the duplicate tolerance in add() without scanning a whole forest.
 return !view.painted(ctx).query(p.x-.021,p.y-.021,p.x+.021,p.y+.021).some(i=>{
  const other=doc.added[i];
  return !selection.has(other)&&samePoint(other,p);
 });
}
function changedRows(p){
 if(copies)return transformSelection(copies,copyPose,p);
 return transformSelection([...selection],groupPose,p);
}
function canEditRows(rows){
 return rows.every(p=>p.scale>=.05-1e-10&&p.scale<=10+1e-10&&canStamp(p));
}
function previewTransform(p,input){
 transient=p;
 showTransform(input);
 redraw(false);
}
function editObject(next){
 if(!editable()||!selected)return;
 const rows=next?changedRows(next):null;
 if(rows&&!canEditRows(rows)){
  note('Group edit blocked. Keep every object on measured ground, clear of the road, at 5%–1,000% scale.');
  previewTransform(null);return;
 }
 if(next&&['angle','scale','x','y'].every(k=>next[k]===groupPose[k])){previewTransform(null);return}
 const before=snapshot(true);
 const indices=[];
 const replacements=new Map([...selection].map((p,i)=>[p,rows?.[i]]));
 doc.added=next?doc.added.map((p,i)=>{
  if(!selection.has(p))return p;
  indices.push(i);return replacements.get(p);
 }):doc.added.filter(p=>!selection.has(p));
 const count=selection.size;
 if(rows){
  const spatial=view.placementIndex;
  if(spatial?.placements===before.added)for(const i of indices)spatial.transform(doc.added,i,before.added[i]);
  // Object edits leave all ground paint and its draw order unchanged.
  if(driver.paintKey?.[1]===before.added)driver.paintKey[1]=doc.added;
  selection=new Set(rows);selected=rows.at(-1);groupPose=next;
 }else{selection.clear();selected=groupPose=null}
 moving=transient=null;
 hint();
 record(before);
 note(next?'Updated '+count+' selected object'+(count===1?'':'s'):'Removed '+count+' object'+(count===1?'':'s')+' · Undo to restore');
}
function applyTransform(p){
 transient=null;
 if(!editable())return;
 if(moving)moving=p;
 else if(selected){editObject(p);return}
 else stampPose={angle:p.angle,scale:p.scale};
 showTransform();redraw(false);
}
function adjust(field,amount){
 applyTransform(stepTransform(currentTransform(),field,amount));
}
function previewObject(){
 // A move or drag replaces the original mesh only in this frame. Its saved
 // position, immutable index entry and fitted pose stay intact until commit.
 if(!ctx.edits||!currentTransform()||(!placing()&&!moving&&!transient))return null;
 const pose=transient||currentTransform();
 const follow=placing()||moving;
 const height=view.survey.height(pose.x,pose.y)??(selected&&view.survey.height(selected.x,selected.y));
 const hit=follow?(ctx.cursor&&driver.hit(...ctx.cursor)):[pose.x,pose.y,height];
 if(!hit||hit[2]==null)return null;
 const target={...pose,x:hit[0],y:hit[1]};
 if(selection.size||copies){
  const items=changedRows(target);
  return {items,hit,valid:canEditRows(items)};
 }
 const item={...target,id:'preview',asset:chosen.path};
 return {asset:chosen,item,hit,valid:canStamp(item)};
}
function duplicateObject(){
 if(!selected||!editable()||moving)return;
 const rows=[...selection],pose=groupPose;
 ctx.cursor=null;
 pick(ctx.assets.get(selected.asset));
 tool('stamp');
 copies=rows;copyPose=pose;stampPose={...pose};
 hint();canvas.focus();
}
$('moveObject').onclick=()=>{
 if(!editable()||!selected)return;
 moving=moving?null:{...groupPose};
 ctx.cursor=null;
 hint();redraw();canvas.focus();
};
$('duplicateObject').onclick=duplicateObject;
$('resetObject').onclick=()=>{
 if(editable())applyTransform({...currentTransform(),angle:0,scale:1});
 canvas.focus();
};
$('deleteObject').onclick=()=>{if(!moving)editObject(null);canvas.focus()};
$('eyeLevel').onclick=()=>{jump(view.station);canvas.focus()};
try{
 const mode=localStorage.getItem('contour.sceneryDistance');
 if(['auto','max','near'].includes(mode)){
  $('sceneDistance').value=mode;driver.distance.set(mode);
 }
}catch{}
$('sceneDistance').onchange=e=>{
 driver.distance.set(e.target.value);
 try{localStorage.setItem('contour.sceneryDistance',e.target.value)}catch{}
 canvas.focus();redraw(false);
};
$('raiseCamera').onclick=()=>{driver.camera.fly(0,0,1,6);redraw();canvas.focus()};
function fly(f,r,z,speed){
 driver.camera.fly(f,r,z,speed);
 const [x,y]=driver.camera.eye;
 const station=nearestStation(x,y);
 const height=view.survey.height(x,y)??view.survey.at(station)[2];
 driver.camera.eye[2]=Math.max(driver.camera.eye[2],height+.22);
 view.station=station;view.x=x;view.y=y;
 $('station').value=station;
 $('stationValue').textContent=(station/1000).toFixed(2)+' km';
 redraw();
}
const navigationKeys=new Set();
let navigationFrame=0,navigationTime=0,navigationSpeed=1;
try{
 const saved=Number(localStorage.getItem('contour.navigationSpeed'));
 if(saved>=.25&&saved<=4)navigationSpeed=saved;
}catch{}
function navigationBlocked(){
 const element=document.activeElement;
 return !$('menu').hidden||!!document.querySelector('dialog[open]')||element?.isContentEditable||
  /TEXTAREA|SELECT/.test(element?.tagName)||element?.tagName==='INPUT'&&!['range','checkbox','button'].includes(element.type);
}
function stopNavigation(){
 navigationKeys.clear();boost=false;cancelAnimationFrame(navigationFrame);navigationFrame=0;
}
function navigate(time){
 navigationFrame=0;
 if(!navigationKeys.size||navigationBlocked()||loading||!doc){stopNavigation();return;}
 const seconds=Math.max(0,Math.min(.05,(time-navigationTime)/1000));
 navigationTime=time;
 if(live){
  const key=k=>Number(navigationKeys.has(k));
  fly(key('w')-key('s'),key('d')-key('a'),key('e')-key('q'),seconds*navigationSpeed*(boost?38:6));
 }else if(view.mode==='driver'){
  const direction=Number(navigationKeys.has('w'))-Number(navigationKeys.has('s'));
  if(direction)jump(Math.max(0,Math.min(stage.length,view.station+direction*60*navigationSpeed*seconds)));
 }else{
  const delta=navigationDelta(navigationKeys,seconds,navigationSpeed,view.z);
  view.x+=delta.x;view.y+=delta.y;
  if(gesture&&!gesture.pan&&!gesture.single&&ctx.cursor)strokeMove(...view.world(...ctx.cursor));
  redraw();
 }
 navigationFrame=requestAnimationFrame(navigate);
}
$('navigationSpeed').value=navigationSpeed;
$('navigationSpeedOut').textContent=navigationSpeed+'x';
$('navigationSpeed').oninput=e=>{
 navigationSpeed=Number(e.target.value);
 $('navigationSpeedOut').textContent=navigationSpeed+'x';
 try{localStorage.setItem('contour.navigationSpeed',navigationSpeed);}catch{}
};
document.addEventListener('keydown',e=>{
 if(e.defaultPrevented||e.isComposing)return;
 const key=e.key.toLowerCase();
 if(live)boost=e.shiftKey;
 if(!['w','a','s','d',...(live?['q','e']:[])].includes(key)||e.ctrlKey||e.metaKey||e.altKey||navigationBlocked()||loading||!doc)return;
 e.preventDefault();navigationKeys.add(key);
 if(!navigationFrame){navigationTime=performance.now();navigationFrame=requestAnimationFrame(navigate);}
});
document.addEventListener('keyup',e=>{
 if(e.key==='Shift')boost=false;
 navigationKeys.delete(e.key.toLowerCase());
 if(!navigationKeys.size)stopNavigation();
});
document.addEventListener('focusin',()=>{if(navigationBlocked())stopNavigation();});
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopNavigation();});
function redraw(dirty=true){if(dirty)view.dirty=true;if(!raf)raf=requestAnimationFrame(()=>{raf=0;
 assistant.refresh();
 const display=assistant.trials.display(ctx);
 if(live){
  const radius=ctx.tool==='stamp'&&chosen.group==='Terrain'||ctx.tool==='paint'||ctx.tool==='erase'?settings.radius:0;
  try{
   const preview=driver.ready&&!assistant.trials.active?previewObject():null;
   objectBar.root.toggleAttribute('data-blocked',preview?.valid===false);
   driver.draw(view,display,assistant.trials.active?null:selection,radius,preview);
  }catch(error){driver.fail(error.message)}
 }else view.draw(display);
 greeceFillUI.sites.draw(view,doc,serial,live);
 drawTestWindow();assistant.draw(view);let m=10;while(m*view.z<30)m*=2;while(m*view.z>115)m/=2;$("scale").textContent=m+" m";$("scale").style.width=m*view.z+"px";$("scale").hidden=view.mode==="driver"})}
const syncDressingPreview=dressingPreview(
 ()=>({doc,stage,serial}),
 project=>rpc('dressing.preview',{stage:project.stage,project},draftUpdateBody),
 layout=>{ctx.dressing=layout;redraw()}
);
function refresh(){if(selected&&!doc.added.includes(selected)){selectObject(null);hint()}ctx.buildIssue=null;ctx.doc=doc;ctx.removed=new Set(doc.removed);$("changes").textContent=doc.added.length.toLocaleString()+" painted  ·  "+doc.removed.length.toLocaleString()+" removed";$("undo").disabled=!history.length;$("redo").disabled=!future.length;layersUI.refresh();if(resetEcosystem())library();syncDressingPreview();redraw()}
function clone(x){return JSON.parse(JSON.stringify(x))}
function snapshot(replacing=false){
 const saved={pavement:doc.pavement,stage_dressing:doc.stage_dressing,loading_photo:doc.loading_photo,added:replacing?doc.added:[...doc.added],removed:[...doc.removed],far_away:doc.far_away?{...doc.far_away}:null,road_texture_width_m:doc.road_texture_width_m??null};
 // UI state follows undo but must never enter the saved painting.
 Object.defineProperty(saved,'selection',{value:{ids:new Set([...selection].map(p=>p.id)),pose:groupPose}});
 return saved;
}
function changed(){
 serial++;pendingChanges=true;if(workUI?.saving!=='current')$('saveStatus').textContent='Unsaved changes';refresh();workUI?.render();
}
function record(before){history.push(before);if(history.length>45)history.shift();future=[];changed()}

let loadingPhotoRequest=null;
function syncLoadingPhoto(){
 const photo=doc?.loading_photo;
 const pending=!!loadingPhotoRequest&&loadingPhotoRequest.draft===doc;
 const preview=$('loadingPhotoPreview');
 $('loadingPhotoPanel').hidden=loading||!doc?.stage.startsWith('lidar-');
 $('chooseLoadingPhoto').disabled=pending;
 $('clearLoadingPhoto').disabled=pending;
 $('clearLoadingPhoto').hidden=photo===null;
 $('chooseLoadingPhoto').textContent=photo?'Change photo…':'Choose photo…';
 $('loadingPhotoStatus').textContent=pending?'Opening photo…':photo?.name||(photo===null?'No loading photo':'Shown while this stage loads in ACR.');
 preview.hidden=!photo;
 if(photo)preview.src='data:image/png;base64,'+photo.png;
 else preview.removeAttribute('src');
}
$('chooseLoadingPhoto').onclick=()=>{
 if(!doc||loading||!doc.stage.startsWith('lidar-'))return;
 const host=window.chrome?.webview;
 if(!host){note('Open Contour.exe to choose a photo.');return;}
 const request=crypto.randomUUID();
 loadingPhotoRequest={request,draft:doc};
 syncLoadingPhoto();
 host.postMessage({type:'pick-loading-photo',request});
};
window.contourLoadingPhotoPicked=async(request,path)=>{
 const context=loadingPhotoRequest;
 if(context?.request!==request)return;
 try{
  if(!path||doc!==context.draft||loading)return;
  const photo=await rpc('loading_photo.import',{path});
  if(doc!==context.draft||loading)return;
  if(gesture)finish(null,false);
  const before=snapshot();
  doc.loading_photo=photo;
  record(before);
 }catch(error){
  if(doc===context.draft)note(error.message);
 }finally{
  if(loadingPhotoRequest===context)loadingPhotoRequest=null;
  syncLoadingPhoto();
 }
};
$('clearLoadingPhoto').onclick=()=>{
 if(!doc||loading||!doc.stage.startsWith('lidar-'))return;
 if(gesture)finish(null,false);
 const before=snapshot();
 doc.loading_photo=null;
 record(before);
 syncLoadingPhoto();
};
function removeLayerPlacements(path){
 if(!doc||loading||gesture)return;
 const remaining=doc.added.filter(placement=>placement.asset!==path||(live&&placement.id.startsWith('event-')));
 const count=doc.added.length-remaining.length;
 if(!count)return;
 const before=snapshot();
 doc.added=remaining;
 record(before);
 note('Removed '+count.toLocaleString()+' · '+chosen.name+'. Use Undo to restore.');
}
function syncRoadWidth(){
 $('roadWidthPanel').hidden=!!doc?.pavement;
 const width=doc?.road_texture_width_m;
 $('roadWidthEnabled').checked=width!=null;
 $('roadWidth').disabled=width==null;
 $('roadWidth').value=width??$('roadWidth').defaultValue;
 $('roadWidthOut').textContent=width==null?'Current appearance':width+' m per side';
}
function changeRoadWidth(){
 if(!doc||loading||doc.pavement)return;
 const before=snapshot();
 doc.road_texture_width_m=$('roadWidthEnabled').checked?Number($('roadWidth').value):null;
 syncRoadWidth();record(before);
}
$('roadWidthEnabled').onchange=changeRoadWidth;
$('roadWidth').oninput=()=>{$('roadWidthOut').textContent=$('roadWidth').value+' m per side';};
$('roadWidth').onchange=changeRoadWidth;
const farPaths={elatia_a:'/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountA',elatia_b:'/Game/Props/GreeceProps/GreElaMount/SM_GreElaMountB'};
const testBackgrounds=[['','No added background'],['elatia_360','Desert Gravel'],['imperial_360','Imperial Dunes (LiDAR)']];
let surveyRequest=null;
async function prepareImperial(){
 const target=doc, token=loadToken;
 const current=()=>target===doc&&token===loadToken&&doc.far_away?.preset==='imperial_360';
 const status=$('imperialStatus');
 const timer=setTimeout(()=>{
  if(current())status.textContent='Preparing Imperial Dunes (390 MB on first use)… You can keep painting.';
 },900);
 try{
  // The workspace is fixed for this editor session. Preview and Build also
  // check the file independently in case it is moved or damaged later.
  surveyRequest??=rpc('far_away.prepare_imperial',{}).catch(e=>{surveyRequest=null;throw e});
  await surveyRequest;
  if(current())status.textContent='';
 }catch(e){
  if(current())status.textContent=e.message;
 }finally{clearTimeout(timer)}
}
bindDressing(()=>({doc,stage,loading}),value=>{
 const before=snapshot();
 doc.stage_dressing=value;
 record(before);
});
function syncFar(){
 const style=doc?.pavement?'Forest Pavement':doc?.far_away?.preset==='forest_360'?'Forest Gravel':doc?.far_away?.preset==='imperial_360'?'Imperial Dunes':'Desert Gravel v2';
 $('ecosystem').textContent=doc?.far_away?'Autofill · '+style:'Autofill';
 $('ecosystem').title='Change stage style and autofill scenery';
 greeceFillUI.render();
 showDressing(doc,stage);
 const imported=doc?.stage?.startsWith('lidar-'),f=doc?.far_away;
 const full=imported&&!stage?.test_window;
 $('legacyBackground').hidden=full;
 $('farPreset').disabled=full;
 $('landscapeHeading').textContent=full?'Preset landscape':'Background';
 const options=imported?(full?[]:testBackgrounds):[['','Current background'],['elatia_a','Greece - Elatia mountains A'],['elatia_b','Greece - Elatia mountains B']];
 $('farPreset').replaceChildren(...options.map(([value,label])=>new Option(label,value)));
 const legacy=imported&&['wales_360','loutraki_360','continuous_dunes'].includes(f?.preset);
 $('farPreset').value=legacy?'elatia_360':(f?.preset||'');
 $('farControls').hidden=imported||!f;
 const forest=imported&&f?.preset==='forest_360';
 const imperial=imported&&f?.preset==='imperial_360';
 const status=$('imperialStatus');
 status.hidden=!imperial;
 if(!imperial||status.dataset.load!==String(loadToken)){
  status.dataset.load=String(loadToken);
  status.textContent='';
 }
 $('duneViews').hidden=!imported||!f||imperial||forest;
 $('duneView').value=String(f?.variation||0);
 $('farSurroundNote').hidden=!imported||!f||imperial||forest;
 $('farDescription').textContent=imported?'Fit a distant landscape around the surveyed terrain.':'Place one distant Greece mountain model beyond the survey.';
 if(full)$('farDescription').textContent=f?'Desert Gravel v2 · Choose a ridge profile for this preset.':'Choose an Autofill preset for plants and a matching 360° landscape.';
 if(forest)$('farDescription').textContent=doc.pavement?'Forest Pavement uses Munster asphalt and mixed woodland. The build fits rails on exposed bends.':'Forest Gravel pairs Welsh gravel with mossy banks and spruce stands on the ridges.';
 if(imperial)$('farDescription').textContent='Surveyed dunes blend into the road edges. Lighting is corrected automatically when you build.';
 if(!f||imported)return;
 $('farSide').value=f.side;$('farDistance').value=f.distance_m;$('farSize').value=Math.round(f.scale*100);
 $('farStation').value=Math.round(f.station_fraction*100);$('farHeight').value=f.height_offset_m;
 $('farDistanceOut').textContent=f.distance_m+' m';$('farSizeOut').textContent=Math.round(f.scale*100)+'%';
 $('farStationOut').textContent=(f.station_fraction*(stage?.length||0)/1000).toFixed(2)+' km';$('farHeightOut').textContent=f.height_offset_m+' m';
 const src='/api/thumb?asset='+encodeURIComponent(farPaths[f.preset]);if($('farPreview').getAttribute('src')!==src)$('farPreview').src=src;
}
$('duneView').replaceChildren(...Array.from({length:8},(_,i)=>new Option(i?'View '+(i+1):'Original',i)));
$('duneView').onchange=()=>{
 if(!['elatia_360','continuous_dunes','wales_360','loutraki_360'].includes(doc?.far_away?.preset)||loading)return;
 const before=snapshot(),variation=Number($('duneView').value);
 doc.far_away=variation?{preset:'elatia_360',variation}:{preset:'elatia_360'};
 syncFar();record(before);
};
function changeFar(){
 if(!doc||loading||(doc.stage.startsWith('lidar-')&&!stage?.test_window))return;
 const before=snapshot(),preset=$('farPreset').value;
 if(doc.stage.startsWith('lidar-')){
  setBackground(doc,preset);
  syncFar();syncRoadWidth();record(before);
  if(preset==='imperial_360')prepareImperial();
  return;
 }
 doc.far_away=preset?{preset,side:$('farSide').value||'right',distance_m:Number($('farDistance').value)||600,
  scale:(Number($('farSize').value)||25)/100,station_fraction:Number($('farStation').value)/100,height_offset_m:Number($('farHeight').value)||0}:null;
 syncFar();syncRoadWidth();record(before);
}
for(const id of ['farPreset','farSide','farDistance','farSize','farStation','farHeight'])$(id).onchange=changeFar;
Object.assign($('farDistance'),{value:600});Object.assign($('farSize'),{value:25});Object.assign($('farStation'),{value:50});Object.assign($('farHeight'),{value:0});
function hist(undo){if(undo&&assistant.trials.active){assistant.trials.discard();note('Preview removed. Your painting is unchanged.');return}const a=undo?history:future,b=undo?future:history;if(!a.length||gesture)return;b.push(snapshot());const saved=a.pop();Object.assign(doc,saved);
 if(!doc.pavement)delete doc.pavement;
 if(live){
  copies=copyPose=null;
  selection=new Set(doc.added.filter(p=>saved.selection?.ids.has(p.id)));
  selected=[...selection].at(-1)||null;groupPose=saved.selection?.pose||null;moving=transient=null;
  if(selected)syncAsset(ctx.assets.get(selected.asset));
  hint();
 }
 syncFar();syncRoadWidth();syncLoadingPhoto();changed()}
function download(name,data){let url=URL.createObjectURL(new Blob([data],{type:"application/json"})),a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000)}
function assetArt(a){let shell=document.createElement("div");shell.className="art";
 const spinner=document.createElement("span");spinner.className="asset-loading";spinner.setAttribute("aria-hidden","true");
 const img=document.createElement("img");img.loading="lazy";img.alt=a.name+" preview";
 img.onload=()=>spinner.remove();
 img.onerror=()=>{spinner.remove();let msg=document.createElement("span");msg.className="preview-error";msg.textContent="Preview unavailable";img.replaceWith(msg)};
 shell.append(img,spinner);img.src="/api/thumb?asset="+encodeURIComponent(a.path);return shell}
let ecosystemAssets=null, ecosystemPending=null, ecosystemOwner, ecosystemStyle;
const ecosystemChoices={
 forest_pavement:['Forest Pavement','/Game/Foliage/Trees/Blackmaple/SM_Blackmaple01'],
 forest_gravel:['Forest Gravel','/Game/Foliage/Trees/SpruceWales/SM_SpruceWales05'],
 desert_gravel:['Desert Gravel','/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03'],
};
function currentEcosystem(){
 if(!stage?.new_stage||!doc?.stage?.startsWith('lidar-'))return null;
 if(doc.pavement)return 'forest_pavement';
 return doc.far_away?.preset==='forest_360'?'forest_gravel':'desert_gravel';
}
function resetEcosystem(){
 const style=currentEcosystem();
 if(ecosystemOwner===doc&&ecosystemStyle===style)return false;
 ecosystemOwner=doc;ecosystemStyle=style;
 ecosystemAssets=ecosystemPending=null;
 $('alphaPalette').textContent='';
 if($('collection').value!=='ecosystem')return false;
 limit=36;$('assetList').scrollTop=0;
 return true;
}
async function loadEcosystem(){
 if(ecosystemAssets||ecosystemPending)return;
 const style=ecosystemStyle,previous=chosen,request={};
 const [label,preferred]=ecosystemChoices[style]||['Wales',null];
 ecosystemPending=request;
 // A restore may replace the document with a draft of the same style.
 // Ticket identity also protects a quick switch away and back via undo.
 const current=()=>ecosystemPending===request&&ecosystemOwner===doc&&currentEcosystem()===style&&$('collection').value==='ecosystem';
 $('alphaPalette').textContent='Finding '+label+' assets…';
 try{
  const result=await rpc('asset.ecosystem',style?{style}:{});
  if(!current())return;
  ecosystemAssets=new Set(result.assets);
  $('alphaPalette').textContent=result.basis?result.basis+'.':'';
  if(style&&chosen===previous&&!selected&&!gesture&&!layersUI.active&&!ecosystemAssets.has(chosen?.path)){
   const asset=ecosystemAssets.has(preferred)?ctx.assets.get(preferred):
    [...ctx.assets.values()].find(a=>a.available!==false&&ecosystemAssets.has(a.path));
   if(asset)pick(asset);
  }
 }catch(e){
  if(!current())return;
  $('collection').value='local';
  note('Could not load '+label+' assets. Showing all installed assets. '+e.message);
 }finally{
  if(ecosystemPending===request){
   ecosystemPending=null;
   library();
  }
 }
}
let libraryResults=[],libraryRevision=0;
function chooseAsset(asset){
 pick(asset);desk.section(true);
 if(live&&ctx.tool==='select')tool('stamp');
}
function populateResults(frag,start){
 for(const row of libraryResults.slice(start,limit)){
  const a=row.asset,b=document.createElement('button'),on=chosen?.path===a.path;
  b.dataset.path=a.path;b.className='card'+(on?' selected':'');
  b.setAttribute('aria-pressed',String(on));
  cardContent(b,row,desk.pinned(a.path),assetArt(a),fineDetailSize(a.path)!==null);
  b.onclick=()=>$('assetBrowser').open?openPreview(a,true):chooseAsset(a);
  b.oncontextmenu=event=>{event.preventDefault();b.focus({preventScroll:true});openPreview(a,true)};
  b.onkeydown=event=>{
   if(event.altKey||event.ctrlKey||event.metaKey)return;
   const star=event.key==='Enter'&&event.shiftKey;
   if(!star&&event.key!==' ')return;
   event.preventDefault();event.stopPropagation();
   if(event.repeat)return;
   if(!star)return openPreview(a,true);
   const index=libraryResults.indexOf(row);
   desk.toggle(a);
   if(!b.isConnected)focusResult(index);
  };
  frag.append(b);
 }
 if(libraryResults.length>limit){
  const more=document.createElement('button');more.className='more';more.textContent='Show more assets';
  more.onclick=()=>{
   const first=limit,fragment=document.createDocumentFragment();
   limit+=48;populateResults(fragment,first);more.replaceWith(fragment);
   focusResult(first);
  };
  frag.append(more);
 }
}
function focusResult(index){
 const grid=$('assetList');
 if(index>=limit&&index<libraryResults.length){
  const start=limit;
  limit+=Math.ceil((index+1-limit)/48)*48;
  const fragment=document.createDocumentFragment();
  populateResults(fragment,start);grid.querySelector('.more')?.replaceWith(fragment);
 }
 const cards=grid.querySelectorAll('.card');
 const target=cards[Math.min(index,cards.length-1)]||$('search');
 target.focus({preventScroll:true});target.scrollIntoView({block:'nearest'});
}
function refreshLibrary(reset=true){
 if(reset){++libraryRevision;limit=36;$('assetList').scrollTop=0}
 library();
}
function library(){
 if(simple())return;
 const text=$("search").value,group=$("group").value,collection=$("collection").value;
 const kit=collection==="featured",saved=collection==='pinned',eco=collection==='ecosystem';
 resetEcosystem();
 $('alphaPalette').hidden=!eco||!stage?.new_stage;
 if(eco)loadEcosystem();
 else ecosystemPending=null;
 const size=$('sizeFilter').value,testing=$('testingFilter').value;
 const list=findAssets(assetIndex(ctx.assets),text,$('assetOrigin').value,a=>
  (!kit||a.featured)&&(!saved||desk.pinned(a.path))&&(!eco||ecosystemAssets?.has(a.path))&&
  (!group||a.group===group)&&matchesSizeFilter(a.path,size)&&matchesTestingFilter(a.path,testing));
 libraryResults=list;
 $("catalogLabel").textContent=kit?'FIELD KIT':saved?'FAVOURITES':eco?'ECOSYSTEM':'INSTALLED';
 $("assetCount").textContent=list.length.toLocaleString();
 desk.results(list.length);
 const frag=document.createDocumentFragment();
 populateResults(frag,0);
 if(!list.length){
  const empty=document.createElement('div');empty.className='empty-assets';
  const waiting=eco&&!ecosystemAssets;
  const info=document.createElement('p');
  info.textContent=waiting?'Finding '+(ecosystemChoices[ecosystemStyle]?.[0]||'Wales')+' assets…':
   saved?'No matching favourites. Star an asset in Brush or in its preview to keep it here.':
   size==='standard'?'No matches. Try All sizes to include fine details.':'No matches with these filters.';
  empty.append(info);
  if(!waiting){
   const action=document.createElement('button');
   action.textContent=collection==='local'?'Reset search and filters':'Search all installed assets';
   action.onclick=()=>{
    if(collection==='local')$('clearFilters').click();
    else{$('collection').value='local';refreshLibrary()}
    $('search').focus();
   };
   empty.append(action);
  }
  frag.append(empty);
 }
 $("assetList").replaceChildren(frag);
}
function pick(a){
 if(a!==chosen){
  stampPose={angle:0,scale:settings.size/100};
  if(live)selectObject(null);
 }
 syncAsset(a);
 if(live)hint();
}
function syncAsset(a){
 chosen=a;
 desk.syncPin(a);
 $("bigIcon").replaceChildren(...assetArt(a).children);$("bigIcon").title="Open asset preview";
 $('bigIcon').setAttribute('aria-label','Preview '+a.name);$("bigIcon").onclick=()=>openPreview(a);$("assetName").textContent=a.name;$("assetGroup").textContent=a.group.toUpperCase();$("assetPath").textContent=a.source;$("assetPath").title=a.path;
 $('assetName').title=a.name;const size=fineDetailSize(a.path);$('assetSizeNotice').hidden=size===null;$('assetSizeNotice').textContent=size===null?'':`Fine detail · about ${size} cm at original scale`;const advisory=assetAdvisory(a.path);$("assetAdvisory").textContent=advisory;$("assetAdvisory").hidden=!advisory;controls();
 for(const card of $("assetList").querySelectorAll(".card")){const selected=card.dataset.path===a.path;card.classList.toggle("selected",selected);card.setAttribute("aria-pressed",String(selected));}
 layersUI.syncSelection();syncLayerHighlight();redraw(false)}
function syncLayerHighlight(){
 const asset=layersUI.active?chosen?.path:null;
 if(ctx.highlightedAsset===asset)return;
 ctx.highlightedAsset=asset;
 redraw();
}
function syncEraseScope(){
 const erasing=ctx.tool==='erase';
 $('eraseLabel').hidden=!erasing||layersUI.active;
 $('paintLayerEraseHint').hidden=!erasing||!layersUI.active;
}
function controls(){
 let fence=chosen.group==="Fences",ground=chosen.group==="Terrain",connected=fence&&!!fenceBounds(chosen.path)&&ctx.tool==='paint';$("brushType").textContent=ctx.tool==="erase"?"Eraser":connected?"Connected fence line":(ctx.tool==="stamp"||singlePlacement(settings,ctx.tool))?"Single placement":fence?"Fence line":ground?"Material":"Scatter";
 let fields=[["radius","Radius",1,45,1," m"],["density",fence?"Fence density":ground?"Coverage":"Density",0,100,1,fence?" / 10 m":ground?"%":" / 100 m²"],["randomness","Randomness",0,100,1,"%"],["size","Object scale",20,250,5,"%"]];
 if(ctx.tool==='select'||ctx.tool==='stamp'){
  $('brushType').textContent=ctx.tool==='select'?'Object selection':'Single placement';
  fields=ctx.tool==='stamp'&&ground?[fields[0]]:[];
 }
 if(ground&&ctx.tool!=='stamp')fields.pop();if(connected)fields=fields.filter(f=>f[0]==='size');if(ctx.tool==="erase")fields=fields.slice(0,1);
 $("controls").replaceChildren();for(let [key,label,min,max,step,unit] of fields){let l=document.createElement("label");l.className="control";let row=document.createElement("div"),name=document.createElement("span"),out=document.createElement("output"),inp=document.createElement("input");name.textContent=label;inp.type="range";Object.assign(inp,{min,max,step,value:settings[key]});inp.id="ctl-"+key;inp.setAttribute("aria-label",label);out.textContent=inp.value+unit;inp.oninput=()=>{settings[key]=+inp.value;out.textContent=inp.value+unit;ctx.radius=settings.radius;$("brushType").textContent=ctx.tool==="erase"?"Eraser":connected?"Connected fence line":(ctx.tool==="stamp"||singlePlacement(settings,ctx.tool))?"Single placement":fence?"Fence line":ground?"Material":"Scatter";redraw(false)};row.append(name,out);l.append(row,inp);$("controls").append(l)}ctx.radius=settings.radius;syncEraseScope();
}
function tool(t){
 if(simple())t='pan';
 copies=copyPose=null;
 if(t!=='select'||moving)selectObject(null);
 if(t!==ctx.tool)ctx.cursor=null;
 if(t==="paint"||t==="erase")lastEditTool=t;ctx.tool=t;hint();for(const b of document.querySelectorAll("[data-tool]")){
  b.classList.toggle("on",b.dataset.tool===t);
  b.setAttribute('aria-pressed',String(b.dataset.tool===t));
 }$("map").style.cursor=t==="pan"?"grab":t==="dropper"?"copy":"crosshair";controls();redraw(false)}
function mode(m){
 if(!doc||loading||view.mode===m)return;
 if(gesture)finish(null,false);
 stopNavigation();
 if(live)parked={survey:view.survey,x:view.x,y:view.y,eye:driver.camera.eye,yaw:driver.camera.yaw,pitch:driver.camera.pitch};
 view.mode=m;ctx.cursor=null;
 $('planMode').classList.toggle('on',m==='plan');
 $('driverMode').classList.toggle('on',m==='driver');
 $('planMode').setAttribute('aria-pressed',String(m==='plan'));
 $('driverMode').setAttribute('aria-pressed',String(m==='driver'));
 setLive(m==='driver'&&stage.new_stage);
 if(live){
  view.station=nearestStation(view.x,view.y);
  try{
   const resume=parked?.survey===view.survey&&parked.x===view.x&&parked.y===view.y;
   driver.open(view,ctx);
   if(resume)Object.assign(driver.camera,{eye:parked.eye,yaw:parked.yaw,pitch:parked.pitch});
   else jump(view.station);
   tool('select');
  }
  catch(error){driver.fail(error.message)}
 }else{
  if(ctx.tool==='select'||ctx.tool==='stamp')tool(lastEditTool);
  $('mapHint').textContent=m==='plan'?'Drag to paint · Scroll to zoom · Space-drag to pan · [ ] brush size · Ctrl+0 fit':'Driver schematic · Scrub the route slider';
 }
 if(simple())hint();
 canvas.focus();redraw();
}
function jump(v){view.jump(+v);if(live)driver.camera.reset(view.survey,+v);$("station").value=v;$("stationValue").textContent=(v/1000).toFixed(2)+" km";redraw()}
function showBuildPlacement(issue){
 const placement=doc?.added.find(item=>item.id===issue.id&&item.x===issue.x&&item.y===issue.y);
 if(!placement){note('This item has already moved or been removed.');return;}
 mode('plan');jump(issue.station_m);
 view.x=issue.x;view.y=issue.y;view.z=Math.min(6,Math.max(2.4,view.w/135));
 ctx.buildIssue=issue;redraw();$("map").focus();
 note(issue.asset_name+' · '+(issue.station_m/1000).toFixed(2)+' km');
}
let originals=new Map();
async function load(key,imported=null,drive=null,discardConfirmed=false){
 if(loading)return false;
 stopNavigation();loading=true;syncLoadingPhoto();greeceFillUI.render();
 const token=++loadToken,home=!doc;
 if(home){
  $('startScreen').inert=document.querySelector('.head-actions').inert=true;
  const name=Array.from($('stage').options).find(option=>option.value===key)?.text;
  startNotice(name?'Opening “'+name+'”…':'Opening the track…',true);
 }
 try{
  if(gesture)finish(null,false);
  await saveChain.catch(()=>{});
  if(pendingChanges&&!discardConfirmed&&!confirm('Discard unsaved changes and leave this painting?')){
   $('stage').value=stage.key;return false;
  }
  $('loading').hidden=false;$('loading').textContent='Reading the survey…';
  const copying=drive&&!drive.maintain;
  if(copying){
   $('loading').textContent='Opening an editable copy…';
   const copy=await rpc('draft.copy_original',{stage:key,id:drive.id,expected_revision:drive.revision});
   key=copy.stage;drive=null;
   await refreshStageList();
  }
  const [s,b,current]=await Promise.all([
   json('/api/stage?key='+key),api('/api/terrain?key='+key).then(r=>r.arrayBuffer()),
   json('/api/project-state?key='+key),ensureCatalog()
  ]);
  if(token!==loadToken)return false;
  const survey=new Survey(s,b);
  let d=current;
  if(drive){
   $('loading').textContent='Opening the original for maintenance…';
   const draft=(await rpc('draft.list',{stage:key,limit:200})).find(row=>row.id===drive.id);
   if(!draft)throw Error('The original draft is missing. Check the workspace before continuing.');
   if(draft.revision!==drive.revision)throw Error('The original changed. Reopen Drafts before continuing.');
   d=draft.revision===current.revision?{...current,draft}:
    await rpc('draft.restore',{stage:key,id:drive.id,expected_revision:current.revision});
   s.name=d.draft.name;
  }
  checkDraftSurface(s,imported||d.project);
  greeceFillUI.configure(s);
  if(home){
   const assets=[...ctx.assets.values()];
   const first=s.new_stage&&ctx.assets.get('/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03');
   pick(first||assets.find(a=>a.available!==false&&matchesSizeFilter(a.path,$('sizeFilter').value))||assets.find(a=>a.available!==false));
   tool('paint');
   document.body.classList.remove('at-start');
   guide.place();
   view.resize();
  }
  if(view.mode==='driver'){
   view.mode='plan';setLive(false);tool(lastEditTool);
   $('planMode').classList.add('on');$('driverMode').classList.remove('on');
   $('planMode').setAttribute('aria-pressed','true');$('driverMode').setAttribute('aria-pressed','false');
   $('mapHint').textContent='Drag to paint · Scroll to zoom · Space-drag to pan · [ ] brush size · Ctrl+0 fit';
  }
  parked=null;stampPose={angle:0,scale:settings.size/100};driver.resetScene();
  stage=s;view.survey=survey;savedRevision=d.revision;doc=imported||d.project;ctx.doc=doc;
  pendingChanges=false;
  showWorkspace(advanced||!!s.test_window||!!(guide.enabled&&guide.step===2),false);
  syncPalette();history=[];future=[];gesture=null;serial++;
  $('stage').value=key;
  road.stageLoaded(s);
  try{localStorage.setItem('contour.lastStage',key)}catch{}
  $('station').max=s.length;$('total').textContent=(s.length/1000).toFixed(2)+' km';
  view.z=Math.min(6,Math.max(2.4,view.w/135));
  jump(s.test_window?(s.test_window.from_m+s.test_window.to_m)/2:Math.min(740,s.length*.3));
  $('saveStatus').textContent='Track open';
  note(simple()?'Drag to explore the route. Choose Advanced for manual scenery tools.':
   s.plants.length.toLocaleString()+' baseline placements · surveyed ground in green');
  refresh();syncFar();syncRoadWidth();
  if(s.test_window)note('20-yard painting test - dashed markers show your painting area. Approach and runoff stay clear.');
  window.chrome?.webview?.postMessage({type:'stage-title',name:s.name || key});
  if(imported)changed();
  await workUI.stageLoaded(key);
  if(!pendingChanges)$('saveStatus').textContent=workUI.editingDraft()?'Saved':'Manual save';
  if(drive){
   workUI.lastDraft=d.draft;workUI.rememberDraft();workUI.render();
   note('Maintaining the original · Review the build before replacing the installed stage.');
  }else if(copying){
   note('Editing your copy. Saving or installing it leaves the original unchanged.');
  }
  guideReady.then(assistant.welcome);
  return true;
 }catch(e){
  if(stage){$('stage').value=stage.key;workUI.render();}
  else startNotice('Could not open this track. '+e.message+' Choose another track or open Drafts.');
  note(e.message);throw e;
 }finally{
  if(home)$('startScreen').inert=document.querySelector('.head-actions').inert=false;
  $('loading').hidden=true;
  loading=false;syncLoadingPhoto();greeceFillUI.render();
  if(simple()&&stage?.key===key&&doc?.added.length&&stage.new_stage)mode('driver');
 }
}
function rand(x,y,s,k){let a=Math.imul(x|0,1597334677)^Math.imul(y|0,3812015801)^Math.imul(s|0,958282819)^Math.imul(k,1013904223);a=Math.imul(a^(a>>>16),0x45d9f3b);a=Math.imul(a^(a>>>16),0x45d9f3b);return ((a^(a>>>16))>>>0)/4294967296}
function radiusFor(a){if(a.bounds)return Math.max(.2,Math.min(35,Math.max(a.bounds[1][0]-a.bounds[0][0],a.bounds[1][1]-a.bounds[0][1])/2));return {Bushes:1.8,Trees:2.8,Grass:.35,Fences:.94,Spectators:.42,Rocks:.7,Structures:4,Props:1,Terrain:1}[a.group]}ctx.radiusFor=radiusFor;
function add(x,y,angle,scale,radius){
 const pointKey=[Math.round(x*50),Math.round(y*50),Math.round(angle*100)].join(",");
 if(gesture.occupied.has(pointKey)||!canPlace(chosen,x,y,scale))return false;
 gesture.occupied.add(pointKey);doc.added.push({id:gesture.id+"-"+(++gesture.seq),asset:chosen.path,x,y,angle,scale,radius});gesture.count++;return true
}
function dab(x,y){
 const r=settings.radius;
 if(ctx.tool==="erase"){
  const scope=$("eraseScope").value,old=doc.added.length;
  const selectedOnly=layersUI.active||scope==="asset";
  doc.added=doc.added.filter(p=>(live&&p.id.startsWith('event-'))||(selectedOnly&&p.asset!==chosen.path)||Math.hypot(x-p.x,y-p.y)>r);gesture.count+=old-doc.added.length;
  if(!layersUI.active&&scope!=="added"&&ctx.edits)for(let i of view.survey.plants.query(x-r,y-r,x+r,y+r)){let p=stage.plants[i];if((scope==="all"||p[1]===chosen.path)&&!ctx.removed.has(p[0])&&Math.hypot(p[2]-x,p[3]-y)<=r){doc.removed.push(p[0]);ctx.removed.add(p[0]);gesture.count++}}return
 }
 let d=settings.density;if(!d)return;const rnd=settings.randomness/100,seed=gesture.seed,ground=chosen.group==="Terrain";
 if(ground&&d===100&&rnd===0){add(x,y,0,1,r);return}
 const spacing=ground?Math.max(.9,r/2.7):Math.sqrt(100/d);
 for(let i=Math.floor((x-r)/spacing)-1;i<=Math.ceil((x+r)/spacing);i++)for(let j=Math.floor((y-r)/spacing)-1;j<=Math.ceil((y+r)/spacing);j++){
  let key=i+","+j;if(gesture.cells.has(key))continue;
  const xx=(i+.5+(rand(i,j,seed,1)-.5)*rnd*.94)*spacing,yy=(j+.5+(rand(i,j,seed,2)-.5)*rnd*.94)*spacing;
  if(Math.hypot(xx-x,yy-y)>r)continue;gesture.cells.add(key);
  if(ground&&rand(i,j,seed,3)*100>=d)continue;
  const angle=rand(i,j,seed,4)*Math.PI*2*rnd,scale=settings.size/100*(1+(rand(i,j,seed,5)-.5)*rnd*.35);
  add(xx,yy,angle,scale,ground?spacing*(.73+rnd*rand(i,j,seed,7)*.32):r)
 }
}
function fencePoint(x,y,a){let k=gesture.fences++;const scale=settings.size/100;if(fenceBounds(chosen.path)){const p=fencePlacement(chosen.path,scale,x,y,a,gesture.joint);gesture.joint=add(p.x,p.y,p.angle,scale,settings.radius)?p.end:null;return}let r=settings.randomness/100,offset=(rand(k,1,gesture.seed,3)-.5)*r*settings.radius;let ang=a+(rand(k,1,gesture.seed,4)-.5)*r*.22,randomScale=scale*(1+r*(rand(k,1,gesture.seed,7)-.5)*.15);add(x-Math.sin(a)*offset,y+Math.cos(a)*offset,ang-Math.PI/2,randomScale,settings.radius)}
function strokeMove(x,y){
 if(!gesture.last){gesture.last=[x,y];if(chosen.group!=="Fences"||ctx.tool==="erase")dab(x,y);redraw();return}
 let [a,b]=gesture.last,dx=x-a,dy=y-b,len=Math.hypot(dx,dy);if(!len)return;
 const fence=chosen.group==="Fences"&&ctx.tool!=="erase",connected=fence&&!!fenceBounds(chosen.path),step=connected?fenceLength(chosen.path,settings.size/100):fence?10/Math.max(.1,settings.density):Math.max(.6,settings.radius*.30);
 if(fence&&!connected&&!settings.density){gesture.last=[x,y];return}
 let dist=gesture.next??(fence?0:step);for(;dist<=len;dist+=step){const xx=a+dx*dist/len,yy=b+dy*dist/len;if(fence)fencePoint(xx,yy,Math.atan2(dy,dx));else dab(xx,yy)}
 gesture.next=dist-len;gesture.last=[x,y];redraw()
}
const canvas=$("map");
function beginTransform(e,xy,field){
 gesture={transform:field,start:xy,pointer:e.pointerId,base:currentTransform()};
 if(field==='move'){
  // Project the ground pivot so grabbing a treetop or rail doesn't snap
  // its base to the distant ground under the pointer when the drag starts.
  const {x,y}=gesture.base,z=view.survey.height(x,y);
  gesture.pivot=(z!=null&&driver.camera.project([x,y,z],view.w,view.h))||xy;
 }
 ctx.cursor=xy;
}
function dragObject(xy){
 const g=gesture;
 const dx=xy[0]-g.start[0],dy=xy[1]-g.start[1];
 if(!g.dragged&&Math.hypot(dx,dy)<4)return;
 g.dragged=true;
 if(g.transform==='move'){
  const hit=driver.hit(g.pivot[0]+dx,g.pivot[1]+dy);
  g.offGround=!hit;
  if(hit)previewTransform({...g.base,x:hit[0],y:hit[1]});
 }else previewTransform(dragTransform(g.base,g.transform,dx,dy));
}
function endTransform(cancel){
 const g=gesture, next=transient;
 gesture=transient=null;
 if(canvas.hasPointerCapture(g.pointer))canvas.releasePointerCapture(g.pointer);
 if(!cancel&&!g.dragged&&g.toggle){selectObject(g.toggle,true);return}
 if(cancel||!next||g.offGround){
  if(!cancel&&g.offGround)note('Move cancelled. Aim at surveyed ground.');
  hint();redraw(false);return;
 }
 applyTransform(next);
}

function sampleAsset(xy){
 if(view.mode!=="plan"){note("Switch to Plan view to sample scenery.");return}
 let best=null,score=Infinity;
 const consider=(path,x,y,scale=1,painted=false)=>{const asset=ctx.assets.get(path);if(!asset)return;
  const [px,py]=view.pixel(x,y),distance=Math.hypot(px-xy[0],py-xy[1]);
  const reach=Math.max(10,Math.min(30,radiusFor(asset)*scale*view.z));
  if(distance>reach)return;
  const candidate=distance/reach-(painted?.05:0);
  if(candidate<score){score=candidate;best=asset}
 };
 const [x,y]=view.world(...xy),reach=30/view.z;
 if(ctx.edits)for(const i of view.painted(ctx).query(x-reach,y-reach,x+reach,y+reach)){const item=doc.added[i];consider(item.asset,item.x,item.y,item.scale,true);}
 if(ctx.edits)for(const i of view.survey.plants.query(x-reach,y-reach,x+reach,y+reach)){const item=stage.plants[i];if(!ctx.removed.has(item[0]))consider(item[1],item[2],item[3]);}
 if(!best){note("No visible asset under the dropper. Click nearer its center.");return}
 pick(best);desk.section(true);tool(lastEditTool);note("Selected "+best.name+" for "+(lastEditTool==="erase"?"erasing.":"painting."));
}
function coords(e){let r=canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
canvas.onpointerdown=e=>{
 if(!doc||loading||gesture)return;if(e.button!==0&&e.button!==1&&e.button!==2)return;canvas.focus();canvas.setPointerCapture(e.pointerId);
 const xy=coords(e),pan=simple()||ctx.tool==='pan'||space||e.button!==0;
 const release=()=>canvas.releasePointerCapture(e.pointerId);
 if(!pan&&assistant.trials.active){note('Apply or revert the Wizard preview before editing. Right-drag to look around.');release();return}
 if(!pan&&!ctx.edits&&!(ctx.tool==='paint'&&chosen.group==='Terrain')){
  note('Enable Stage assets to inspect or edit scenery.');release();return;
 }
 if(live&&!pan){
  if(!driver.ready){note('Waiting for the road survey.');release();return}
  if(e.shiftKey&&!e.ctrlKey&&ctx.tool==='select'&&!moving){
   const p=driver.pick(...xy);
   if(p){
    if(selection.has(p)&&editable()){
     beginTransform(e,xy,'angle');gesture.toggle=p;return;
    }
    selectObject(p,true);
   }
   release();return;
  }
  if((e.shiftKey||e.ctrlKey)&&editable()){
   beginTransform(e,xy,e.ctrlKey?'scale':'angle');return;
  }
  if(moving){
   const point=driver.hit(...xy);
   if(point)editObject({...moving,x:point[0],y:point[1]});
   else note('Click surveyed ground beside the road.');
   release();return;
  }
  if(ctx.tool==='select'||ctx.tool==='dropper'){
   const p=driver.pick(...xy);
   if(p){
    if(ctx.tool==='dropper'||!selection.has(p))pick(ctx.assets.get(p.asset));
    if(ctx.tool==='dropper')tool(lastEditTool);
    else{
     if(!selection.has(p))selectObject(p);
     if(editable()){beginTransform(e,xy,'move');return}
    }
   }else{selectObject(null);note('Click a visible painted object to select it.')}
   release();return;
  }
 }
 if(ctx.tool==='dropper'&&!pan){sampleAsset(xy);release();return}
 if(pan||(!live&&view.mode==='driver')){gesture={pan:true,driver:view.mode==='driver',last:xy};return}
 const point=live?driver.hit(...xy):view.world(...xy);
 if(!point){note('Aim at surveyed ground beside the road.');release();return}
 if(placing()&&copies){
  const rows=changedRows({...stampPose,x:point[0],y:point[1]});
  if(!canEditRows(rows)){note('Group placement blocked. Choose an open spot for every object.');release();return}
  const before=snapshot(),id='paint-'+crypto.randomUUID();
  const added=rows.map((p,i)=>({...p,id:id+'-'+i}));
  doc.added.push(...added);
  if(!$('keepPlacing').checked){
   tool('select');selection=new Set(added);selected=added.at(-1);groupPose=selectionPose(added);hint();
  }
  record(before);note('Placed '+added.length+' objects');release();return;
 }
 const pose=placing()?stampPose:{angle:0,scale:settings.size/100};
 if(ctx.tool==='stamp'&&!canStamp({...pose,asset:chosen.path,x:point[0],y:point[1]})){
  note('Placement blocked. Choose an open spot on surveyed ground clear of the road.');
  release();return;
 }
 const before=snapshot();
 gesture={id:'paint-'+crypto.randomUUID(),seq:0,seed:((Number($('seed').value)||0)^Math.imul(doc.added.length,7919)),occupied:new Set(),cells:new Set(),count:0,before,fences:0};
 if(ctx.tool!=='stamp'&&ctx.tool!=='erase'){
  for(const p of doc.added)if(p.asset===chosen.path)gesture.occupied.add([Math.round(p.x*50),Math.round(p.y*50),Math.round(p.angle*100)].join(','));
 }
 if(ctx.tool==='stamp'||(ctx.tool==='paint'&&(e.shiftKey||(!fenceBounds(chosen.path)&&singlePlacement(settings,ctx.tool))))){
  add(point[0],point[1],pose.angle,pose.scale,settings.radius);
  if(placing()&&gesture.count&&!$('keepPlacing').checked)gesture.placed=doc.added.at(-1);
  if(live)ctx.cursor=null;
  gesture.single=true;redraw();
 }else strokeMove(...point);
};
canvas.onpointermove=e=>{
 const xy=coords(e);
 if(gesture?.transform){dragObject(xy);return}
 ctx.cursor=xy;
 if(!gesture){if(!live||moving||['stamp','paint','erase'].includes(ctx.tool))redraw(false);return}
 if(gesture.pan){
  const [a,b]=gesture.last;
  if(live){driver.camera.turn(xy[0]-a,xy[1]-b);ctx.cursor=null}
  else if(gesture.driver)jump(Math.min(stage.length,Math.max(0,view.station+(xy[0]-a)*.65)));
  else{view.x-=(xy[0]-a)/view.z;view.y-=(xy[1]-b)/view.z}
  gesture.last=xy;redraw();
 }else if(!gesture.single){
  const point=live?driver.hit(...xy):view.world(...xy);
  if(!point){gesture.last=gesture.joint=gesture.next=null;return}
  if(live&&gesture.last&&Math.hypot(point[0]-gesture.last[0],point[1]-gesture.last[1])>20)
   gesture.last=gesture.joint=gesture.next=null;
  strokeMove(...point);
 }
};
function finish(e,cancel=false){
 if(!gesture)return;
 if(gesture.transform){endTransform(cancel);return}
 let g=gesture;
 if(!g.pan){if(cancel){Object.assign(doc,g.before);refresh()}else{if(!g.single&&chosen.group==="Fences"&&ctx.tool==="paint"&&!g.fences&&(settings.density||fenceBounds(chosen.path))&&g.last)fencePoint(...g.last,0);
 if(g.count){record(g.before);note((ctx.tool==="erase"?"Removed ":"Painted ")+g.count+" · "+chosen.name)}else note("No placements changed. Try a denser brush or move onto surveyed ground beside the road.")}}gesture=null;
 if(!cancel&&g.placed){tool('select');selectObject(g.placed)}
 if(e&&canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
}
canvas.onpointerup=e=>finish(e);canvas.onpointercancel=e=>finish(e,true);canvas.onpointerleave=()=>{if(!placing()&&!moving){ctx.cursor=null;redraw(false)}};canvas.oncontextmenu=e=>e.preventDefault();
function zoom(delta,xy=[view.w/2,view.h/2]){if(view.mode!=="plan")return;let a=view.world(...xy);view.z=Math.min(24,Math.max(.025,view.z*delta));let b=view.world(...xy);view.x+=a[0]-b[0];view.y+=a[1]-b[1];redraw()}
canvas.onwheel=e=>{
 e.preventDefault();
 const field=brushWheel(e,ctx.tool);
 if(field){
  const slider=$('ctl-'+field);
  if(slider&&!gesture&&!loading){
   slider.stepUp(-Math.sign(e.deltaY));
   slider.dispatchEvent(new Event('input'));
  }
  return;
 }
 if(live){
  if(editable()&&(e.shiftKey||e.ctrlKey)){
   adjust(e.ctrlKey?'scale':'angle',-Math.sign(e.deltaY||e.deltaX)*(e.altKey?1:5));
   return;
  }
  fly(-Math.sign(e.deltaY),0,0,1.4*navigationSpeed);return;
 }
 if(view.mode==="driver"){jump(Math.max(0,Math.min(stage.length,view.station+Math.sign(e.deltaY)*8)));return}
 zoom(assistant.zoom(e.deltaY),coords(e));
};
$("plus").onclick=()=>zoom(1.3);$("minus").onclick=()=>zoom(1/1.3);$("fit").onclick=()=>{mode("plan");view.fit();redraw()};$("station").oninput=e=>jump(+e.target.value);$("undo").onclick=()=>hist(true);$("redo").onclick=()=>hist(false);
$("routeStart").onclick=()=>{if(stage)jump(0)};$("routeFinish").onclick=()=>{if(stage)jump(stage.length)};
$("stage").onchange=e=>load(e.target.value,null,originals.get(e.target.value)).catch(()=>{});$("planMode").onclick=()=>mode("plan");$("driverMode").onclick=()=>mode("driver");
$('showEdits').onchange=e=>{
 ctx.edits=e.target.checked;
 if(!ctx.edits)selectObject(null);
 else {hint();redraw()}
};
for(let b of document.querySelectorAll("[data-tool]"))b.onclick=()=>{
 if(simple()&&b.dataset.tool!=='pan')showWorkspace(true);
 if(['paint','erase','stamp'].includes(b.dataset.tool))desk.section(true);
 tool(b.dataset.tool);
};
for(let id of ["search","group","collection","assetOrigin"])$(id).oninput=()=>refreshLibrary();
$('testingFilter').onchange=()=>{
 const filter=$('testingFilter').value;
 $('testingHint').textContent=testingDescription(filter);
 if(filter!=='all'&&$('collection').value!=='pinned')$('collection').value='local';
 refreshLibrary();
};
$('sizeFilter').onchange=()=>{
 if($('sizeFilter').value==='details'&&$('collection').value!=='pinned')$('collection').value='local';
 refreshLibrary();
};
document.onkeydown=e=>{
 const k=e.key.toLowerCase();
 if(e.defaultPrevented||e.isComposing)return;
 const command=(e.ctrlKey||e.metaKey)&&!e.altKey;
 const dialog=document.querySelector('dialog[open]');
 // Respect all modal editors, including dynamically created dialogs. A Save As
 // prompt still owns Ctrl+S even when a draft/build review is underneath it.
 if(dialog){
  if(command&&k==='f'&&$('assetBrowser').open&&!$('previewDialog').open){
   e.preventDefault();$('search').focus();$('search').select();
  }
  if(command&&k==='f'&&$('draftDialog').open&&!$('saveAsDialog').open){
   e.preventDefault();$('draftSearch').focus();$('draftSearch').select();
  }
  if(command&&k==='s'){
   e.preventDefault();
   if($('saveAsDialog').open&&!e.repeat)workUI?.handleSaveShortcut(e);
  }
  return;
 }
 if(doc&&!gesture&&!loading&&
    (command&&!e.shiftKey&&(k==='k'||k==='f')||k==='?'&&!e.altKey&&!command&&!navigationBlocked())){
  e.preventDefault();showProjectMenu(false);
  if(!e.repeat)(k==='f'?desk.search:desk.finder)();
  return;
 }
 if(command&&k==='s'&&(e.repeat||loading||!doc)){e.preventDefault();return}
 if(workUI?.handleSaveShortcut(e)){showProjectMenu(false);return}
 if(!doc||navigationBlocked())return;
 if(k===' '&&e.target.closest?.('button,summary,a,input,[role="button"]'))return;
 if(!gesture&&!loading&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&k==='f'){
  e.preventDefault();if(!e.repeat&&!simple()) $('focusMap').click();return;
 }
 const nextTool=paintingTool(e,live);
 if(nextTool){
  e.preventDefault();
  if(!gesture&&!loading&&!e.repeat){
   if(simple()&&nextTool!=='pan')showWorkspace(true);
   if(['paint','erase','stamp'].includes(nextTool)&&$('brushPanel').hidden)desk.section(true);
   tool(nextTool);
  }
  return;
 }
 if(e.target.tagName==='INPUT'||e.target.isContentEditable)return;
 if(!live&&!gesture&&view.mode==='plan'){
  if((e.ctrlKey||e.metaKey)&&k==='0'){e.preventDefault();$('fit').click();return}
  if(!e.ctrlKey&&!e.metaKey&&!e.altKey&&['BracketLeft','BracketRight'].includes(e.code)&&['paint','erase'].includes(ctx.tool)){
   const slider=$('ctl-radius');
   if(slider){
    e.preventDefault();slider.stepUp(e.code==='BracketLeft'?-1:1);
    slider.dispatchEvent(new Event('input'));
   }
   return;
  }
 }
 if((e.ctrlKey||e.metaKey)&&['z','y'].includes(k)){e.preventDefault();hist(k==='z'&&!e.shiftKey);return}
 if(live&&(e.ctrlKey||e.metaKey)&&k==='d'){
  e.preventDefault();if(!e.repeat)duplicateObject();return;
 }
 if(live&&!e.ctrlKey&&!e.metaKey&&!e.altKey){
  if(k==='e')return;
  if(k==='escape'&&!gesture){if(moving)$('moveObject').click();else if(placing())tool('select');else selectObject(null);return}
  if(!gesture){
   if(k==='delete'){e.preventDefault();if(!moving)editObject(null);return}
   if(editable()){
    if((k==='g'||k==='m')&&selected&&!e.repeat){$('moveObject').click();return}
    if(selected&&!moving&&k.startsWith('arrow')){
     e.preventDefault();editObject(nudge(groupPose,driver.camera.yaw,k,e.shiftKey));return;
    }
    const code=e.code;
    if(['BracketLeft','BracketRight','Minus','Equal','NumpadAdd','NumpadSubtract'].includes(code)){
     e.preventDefault();
     const sign=['BracketLeft','Minus','NumpadSubtract'].includes(code)?-1:1;
     adjust(code.startsWith('Bracket')?'angle':'scale',sign*(e.shiftKey?1:5));
     return;
    }
   }
   if(k==='r')jump(view.station);
  }
 }
 if(live&&gesture&&k!=='escape')return;
 if(k===' '&&!e.ctrlKey&&!e.metaKey&&!e.altKey){space=true;e.preventDefault();}
 if(k==='escape'&&gesture)finish(null,true);
};
document.onkeyup=e=>{if(e.code==="Space")space=false};window.onblur=()=>{stopNavigation();space=false;if(gesture)finish(null,true)};window.onbeforeunload=e=>{if(pendingChanges&&!installingAppUpdate){e.preventDefault();e.returnValue=""}};
const projectButton=$('projectMenu'),projectPanel=$('menu');
function showProjectMenu(open){
 projectPanel.hidden=!open;
 projectButton.setAttribute('aria-expanded',String(open));
}
projectButton.onclick=()=>showProjectMenu(projectPanel.hidden);
projectButton.parentElement.addEventListener('keydown',e=>{
 // Let Space activate the focused button without starting a map pan.
 if(e.key===' '){e.stopPropagation();return}
 if(e.key==='Escape'&&!projectPanel.hidden){
  e.preventDefault();e.stopPropagation();
  showProjectMenu(false);projectButton.focus();
 }else if(['ArrowUp','ArrowDown'].includes(e.key)){
  e.preventDefault();e.stopPropagation();
  showProjectMenu(true);
  const items=[...projectPanel.querySelectorAll('button:enabled')].filter(b=>b.getClientRects().length);
  if(!items.length)return;
  const index=items.indexOf(e.target);
  const next=e.key==='ArrowDown'?(index+1)%items.length:Math.max(index,0)-1;
  items.at(next).focus();
 }
});
projectPanel.addEventListener('click',e=>{
 if(!projectPanel.hidden&&e.target.closest('button')){
  showProjectMenu(false);
  projectButton.focus();
 }
},true);
function dismissProjectMenu(e){
 if(!projectPanel.hidden&&!projectButton.parentElement.contains(e.target))showProjectMenu(false);
}
document.addEventListener('click',dismissProjectMenu,true);
document.addEventListener('focusin',dismissProjectMenu);

$("download").onclick=()=>download(doc.stage+".trackpaint.json",JSON.stringify(doc));$("open").onclick=()=>$("file").click();$("file").onchange=async e=>{try{let f=e.target.files[0];if(!f)return;let d=JSON.parse(await f.text());await json("/api/validate",d);await load(d.stage,d);note("Opened "+f.name)}catch(e){if(!doc)startNotice('Could not import this painting. '+e.message);note(e.message)}finally{$("file").value=""}};
$("exportScene").onclick=async()=>{try{let r=await api("/api/scene",doc);download(doc.stage+".scene.json",await r.text());note("Builder scene exported")}catch(e){note(e.message)}};
new ResizeObserver(()=>{view.resize();redraw()}).observe($("viewport"));
async function refreshStageList(){
 const rows=await rpc('stage.browse',{}),previous=$('stage').value;
 originals=new Map(rows.filter(row=>row.drive).map(row=>[row.id,row.drive]));
 $('stage').replaceChildren(...rows.map(row=>new Option(row.drive?row.name+' · Edit a copy':row.name,row.id)));
 if(rows.some(row=>row.id===previous))$('stage').value=previous;
 return rows;
}
let catalogRequest;
async function ensureCatalog(){
 if(ctx.assets.size)return;
 catalogRequest??=json('/api/catalog').then(all=>{
  if(!all.some(a=>a.available!==false))throw Error('No assets were found. Check your ACR installation in setup.');
  ctx.assets=new Map(all.map(a=>[a.path,a]));
  for(const group of ['',...groups])$('group').add(new Option(group||'All types',group));
 }).finally(()=>{catalogRequest=null;});
 await catalogRequest;
}
$('startNew').onclick=()=>$('newTrack').click();
$('startDrafts').onclick=()=>$('drafts').click();
$('browseAssets').onclick=async()=>{
 const dialog=$('assetBrowser'),notice=$('browserNotice');
 notice.textContent='Reading the local asset catalog…';
 dialog.showModal();
 try{
  await ensureCatalog();
  if(!dialog.open)return;
  dialog.append($('assetLibraryPanel'));desk.options(true);
  notice.textContent='Choose an asset to preview it. Press Shift+Enter on a result to star it.';
  library();
  $('search').focus();
 }catch(error){notice.textContent='Could not open the asset library. '+error.message;}
};
$('assetBrowser').addEventListener('close',()=>{
 $('paintLayersPanel').before($('assetLibraryPanel'));desk.options(false);
});
workUI=new WorkflowUI({rpc,scopeChanged:assistant.syncRoad,checkpoint,restore:restoreDraft,openStage:load,beforeBuild:resume=>greeceFillUI.checkBuild(resume),showShowcase:async id=>{
 if(loading||creatingTrack)return;
 if(pendingChanges&&!confirm('Discard unsaved changes and edit a showcase copy?'))return;
 creatingTrack=true;
 const before=serial;
 try{
  $('draftNotice').textContent='Preparing your editable copy…';
  const result=await rpc('showcase.open',{id,editable:true});
  await refreshStageList();
  if(await load(result.stage,null,null,serial===before)){
   $('draftDialog').close();note('Editing your copy. The showcase stays unchanged.');
  }
 }finally{creatingTrack=false;}
},current:()=>({doc,name:stage?.name||'Track painting',revision:savedRevision,pending:pendingChanges}),note,guide,showPlacement:showBuildPlacement});
function visitLandmark(group,action){
 if(!doc||loading||workUI.saving)return;
 stopNavigation();
 if(gesture)finish(null,false);
 const {x,y,station,reach}=group;
 selectObject(null);
 if(action==='Plan'){
  mode('plan');jump(station);
  view.x=x;view.y=y;
  view.z=Math.min(9,Math.max(.8,Math.min(view.w,view.h)/(Math.max(15,reach)*2.8)));
 }else{
  mode('driver');
  if(!live)return;
  jump(Math.max(0,station-Math.max(9,Math.min(38,reach))));
  const [ex,ey,ez]=driver.camera.eye;
  const ground=view.survey.height(x,y)??ez-1.55;
  driver.camera.yaw=Math.atan2(y-ey,x-ex);
  driver.camera.pitch=Math.atan2(ground+(group.kind==='power'?5:1)-ez,Math.hypot(x-ex,y-ey));
  tool('select');
  if(action==='Select'){
   selection=new Set(group.rows);selected=group.rows.at(-1);
   groupPose=selectionPose(group.rows);syncAsset(ctx.assets.get(selected.asset));hint();
  }
 }
 redraw();canvas.focus();
}
const fillState=()=>({doc,serial,loading:loading||workUI.saving,testWindow:stage?.test_window});
const greeceFillUI=new GreeceFillUI({
 rpc,current:fillState,note,
 sites:new LandmarksUI({current:fillState,station:nearestStation,visit:visitLandmark,note,redraw}),
 finishStroke:()=>{stopNavigation();if(gesture)finish(null,false);},
 simple,
 onReady:reviewRoad,
 apply:(placements,forest,preset,pavement,sketch)=>{
  const before=snapshot(true);
  applyGreeceFill(doc,placements,forest,preset,pavement,sketch);
  syncFar();syncRoadWidth();
  record(before);
 },
});
workUI.render();
const guideReady=guide.start();
startScreen({list:refreshStageList,rpc,showDrafts:row=>workUI.openDrafts(row),open:(key,drive)=>load(key,null,drive),requested:new URLSearchParams(location.search).get('stage')});


let previewAsset,previewTimer,previewRequest=0;
const previewCaptions={
 textured:'Source mesh and colour textures with simplified lighting.',
 partial:'Grey parts show geometry only. Some colour textures could not be read.',
 shape:'Shape only. The local mesh is readable, but its colours could not be previewed.',
 swatch:'Base colour sample. The painted surface may vary in ACR.',
 reference:'Sample from a referenced colour texture. The material can blend other layers in ACR.',
 'no-swatch':'No supported colour sample. This symbol only identifies a catalog material.',
 'edge-on':'No visible face from this angle. Rotate the preview or change the view.',
 'no-mesh':'No readable mesh. Check the source asset and its support before painting.'
};
// Freeze the order while previewing. Removing a favourite immediately
// updates the library but must not skip or repeat the next preview.
let previewRows=[],previewPosition=-1,fromResults=false,previewRevision;
function openPreview(a,fromCard=false){
 previewRows=libraryResults;previewRevision=libraryRevision;
 previewPosition=previewRows.findIndex(row=>row.asset.path===a.path);
 fromResults=fromCard;
 $('previewAngle').value=0;$('previewElevation').value='standard';
 showPreview(a);
 if(!$('previewDialog').open)$('previewDialog').showModal();
}
function showPreview(a,defer=false){
 clearTimeout(previewTimer);
 previewAsset=a;desk.syncPreview(a);
 $('previewTitle').textContent=a.name;
 $('previewPath').textContent=a.path;
 $('previewStep').hidden=previewPosition<0||previewRows.length<2;
 $('previewPrevious').disabled=previewPosition<=0;
 $('previewNext').disabled=previewPosition>=previewRows.length-1;
 $('previewIndex').textContent=(previewPosition+1).toLocaleString()+' of '+previewRows.length.toLocaleString();
 $('usePreview').hidden=!doc||$('assetBrowser').open;
 $('previewAngle').parentElement.hidden=a.group==='Terrain';
 $('assetPreview').alt=a.name+' preview';
 if(defer){
  ++previewRequest;loadingPreview();
  previewTimer=setTimeout(updatePreview,110);
 }else updatePreview();
}
function stepPreview(delta,defer=false){
 const next=previewPosition+delta;
 if(!previewAsset||previewPosition<0||!previewRows[next])return;
 const button=document.activeElement;
 previewPosition=next;
 showPreview(previewRows[next].asset,defer);
 if(button?.disabled)$(delta===1?'previewPrevious':'previewNext').focus({preventScroll:true});
}
$('previewPrevious').onclick=()=>stepPreview(-1);
$('previewNext').onclick=()=>stepPreview(1);
$('previewDialog').addEventListener('keydown',event=>{
 if(event.ctrlKey||event.shiftKey||event.metaKey||event.altKey||
    event.target.closest('input,select')||!['ArrowLeft','ArrowRight'].includes(event.key))return;
 event.preventDefault();stepPreview(event.key==='ArrowRight'?1:-1,event.repeat);
});
$('usePreview').onclick=()=>{
 if(!previewAsset||!doc||loading||gesture||$('assetBrowser').open||$('usePreview').disabled)return;
 chooseAsset(previewAsset);$('previewDialog').close();
};
function loadingPreview(){
 $('assetPreview').hidden=$('previewNote').hidden=true;
 $('previewNotice').hidden=false;$('previewNotice').textContent='Loading preview…';
 $('usePreview').disabled=true;
}
async function updatePreview(){
 if(!previewAsset)return;
 const ticket=++previewRequest,picture=$('assetPreview'),message=$('previewNotice'),asset=previewAsset;
 const note=$('previewNote'),current=()=>ticket===previewRequest&&asset===previewAsset;
 loadingPreview();
 try{
  const detail=await json('/api/thumb?detail=1&asset='+encodeURIComponent(asset.path)+'&angle='+$('previewAngle').value+
   '&elevation='+encodeURIComponent($('previewElevation').value));
  if(!current())return;
  picture.src='data:image/png;base64,'+detail.png;
  await picture.decode();
  if(!current())return;
  $('previewAngle').parentElement.hidden=asset.group==='Terrain'||detail.mode==='no-mesh';
  note.textContent=previewCaptions[detail.mode]||'Local preview. Check its appearance in ACR.';
  if(detail.preview_only)note.textContent+=' Preview only. This asset failed the native mesh check.';
  picture.hidden=false;message.hidden=true;note.hidden=false;
  $('usePreview').disabled=!!detail.preview_only||detail.mode==='no-mesh';
 }catch{
  if(!current())return;
  message.textContent=(asset.group==='Terrain'?'Material swatch unavailable. ':'Preview unavailable. ')+
   'The local catalog still lists this asset. Check its appearance in ACR. '+asset.path;
 }
}
$('previewElevation').onchange=()=>{clearTimeout(previewTimer);updatePreview()};
$('previewAngle').oninput=()=>{
 ++previewRequest;clearTimeout(previewTimer);previewTimer=setTimeout(updatePreview,160);
};
$('previewDialog').addEventListener('close',()=>{
 if($('previewDialog').open)return;
 ++previewRequest;clearTimeout(previewTimer);
 // The close event runs later. A new search owns its own focus and page.
 const focused=document.activeElement;
 if(fromResults&&previewRevision===libraryRevision&&
    (focused===document.body||focused===$('assetBrowser')||focused?.closest('.card,#previewDialog'))){
  const current=libraryResults.findIndex(row=>row.asset.path===previewAsset?.path);
  focusResult(current>=0?current:previewPosition);
 }
 previewAsset=null;previewRows=[];previewPosition=-1;fromResults=false;
});

function syncPalette(){
 const imported=!!stage?.new_stage;
 $('alphaPalette').hidden=!imported;
 const previous=$('group').value;
 const validGroups=groups;
 $('group').replaceChildren(...['',...validGroups].map(group=>new Option(group||'All types',group)));
 $('group').value=validGroups.includes(previous)?previous:'';
 if(imported){
  $('collection').value='ecosystem';
 }
 document.querySelector('.far-panel').hidden=false;
 library();
}
function nearestStation(x,y){
 let closest=Infinity,station=0;
 for(let i=1;i<stage.road.length;i++){
  const a=stage.road[i-1],b=stage.road[i],dx=b[0]-a[0],dy=b[1]-a[1];
  const t=Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy||1)));
  const distance=(x-a[0]-t*dx)**2+(y-a[1]-t*dy)**2;
  if(distance<closest){closest=distance;station=a[4]+t*(b[4]-a[4]);}
 }
 return station;
}
function drawTestWindow(){
 if(!stage?.test_window||view.mode!=='plan'||!view.survey||!view.w)return;
 const c=view.ctx; c.save(); c.setTransform(view.dpr,0,0,view.dpr,0,0);
 c.strokeStyle='#bd622b';c.lineWidth=2;c.setLineDash([7,5]);
 for(const station of [stage.test_window.from_m,stage.test_window.to_m]){
  const p=view.survey.at(station),a=view.survey.at(Math.max(0,station-1)),b=view.survey.at(Math.min(stage.length,station+1));
  const dx=b[0]-a[0],dy=b[1]-a[1],length=Math.hypot(dx,dy)||1;
  c.beginPath();c.moveTo(...view.pixel(p[0]-dy/length*22,p[1]+dx/length*22));
  c.lineTo(...view.pixel(p[0]+dy/length*22,p[1]-dx/length*22));c.stroke();
 }
 c.setLineDash([]);c.fillStyle='#fff8e9';c.fillRect(14,61,153,24);c.fillStyle='#8d4c28';c.font='12px Segoe UI';c.fillText('20-yard painting test area',22,77);c.restore();
}

import {SurveyReview} from './survey.js';
const surveyReview=new SurveyReview({
 rpc,afterCreate:finishRoute,
 canLeave:()=>!loading&&(!pendingChanges||confirm('Discard unsaved changes and open the new route?')),
 open:async result=>{
  await refreshStageList();
  const pending=pendingChanges;
  pendingChanges=false;
  try{if(!await load(result.stage))throw Error('Finish opening the current painting first.')}
  catch(e){pendingChanges=pending;throw e;}
  $('newTrackDialog').close();
  note('Route ready.');
 }
});
const showSketchWizard=mountRoadWizard($('sketchWizard'),$('roadEditor'),road.wizard,wizardRequest);
mountRoadWizard($('cbWizard'),$('camber'),camber.wizard,wizardRequest,camber.pause);
surveyReview.showWizard=mountRoadWizard($('surveyWizard'),$('surveyDialog'),()=>surveyReview.wizard(),wizardRequest);
let creatingTrack=false;
mountRoadWizard($('surveyFileHelp'),$('newTrackDialog'),()=>({
 state:{mode:'survey',points:0,options:[]},survey:{preflight:true,options:[]},sections:[],
 description:'Tell me what files you have or what went wrong. I can check a local terrain file first, then compare a GPX with it.',
 current:()=>$('newTrackDialog').open&&!$('surveyStart').hidden&&!creatingTrack,
 pickGround:()=>{if(!creatingTrack&&!$('surveyStart').hidden)surveyReview.pick('lidar')}
}),wizardRequest);
function showNewTrackNotice(message){
 const notice=$('newTrackNotice');
 notice.textContent=message;
 notice.hidden=!message;
}
function setCreatingTrack(busy){
 creatingTrack=busy;
 $('newTrackNotice').dataset.busy=String(busy);
 $('trackSources').disabled=busy;
 $('openSurvey').disabled=busy;
 $('createSample').disabled=busy;
 $('openFreeDraw').disabled=$('importSketch').disabled=$('sketchName').disabled=busy;
 for(const id of ['showcaseChoice','driveShowcase','editShowcase'])$(id).disabled=busy||!$('showcaseChoice').value;
 $('newTrackDialog').querySelector('.close').disabled=busy;
}
async function openShowcase(editable){
 if(creatingTrack||!$('showcaseChoice').value)return;
 if(editable&&pendingChanges&&!confirm('Discard unsaved changes and open an editable copy?'))return;
 setCreatingTrack(true);
 showNewTrackNotice('Checking the survey and opening the full painting…');
 try{
  const result=await rpc('showcase.open',{id:$('showcaseChoice').value,editable});
  if(editable){
   await refreshStageList();
   if(!await load(result.stage,null,null,true))throw Error('Finish opening the current painting first.');
   note('Independent copy opened. Save your changes before building.');
  }else{
   await workUI.buildShowcase(result.draft);
  }
  $('newTrackDialog').close();
 }catch(e){showNewTrackNotice(e.message);}
 finally{setCreatingTrack(false);}
}
$('driveShowcase').onclick=()=>openShowcase(false);
$('editShowcase').onclick=()=>openShowcase(true);
function chooseTrackSource(input){
 if($('surveyFileHelp').getAttribute('aria-expanded')==='true')$('surveyFileHelp').click();
 input.checked=true;
 for(const panel of $('newTrackDialog').querySelectorAll('.track-detail section'))
  panel.hidden=panel.id!==input.getAttribute('aria-controls');
 showNewTrackNotice('');
}
$('trackSources').onchange=e=>chooseTrackSource(e.target);
$('newTrack').onclick=async()=>{
 stopNavigation();if(gesture)finish(null,false);
 guide.event('new-track');
 const source=$('trackSources').querySelector(guide.enabled&&guide.step===2?'[value="practice"]':':checked');
 chooseTrackSource(source);
 $('newTrackDialog').showModal();
 source.focus({preventScroll:true});
 $('showcaseError').hidden=true;
 road.listSketches().catch(error=>showNewTrackNotice(error.message));
 try{
  const options=await rpc('showcase.list',{});
  const choice=$('showcaseChoice'),previous=choice.value;
  choice.replaceChildren(...options.map(row=>new Option(
   row.title+' ('+(row.reverse?'Reverse':'Forward')+') · '+row.distance_km.toFixed(2)+' km',row.id)));
  if(options.some(row=>row.id===previous))choice.value=previous;
  setCreatingTrack(creatingTrack);
 }catch(e){
  $('showcaseChoice').replaceChildren();setCreatingTrack(creatingTrack);
  $('showcaseError').textContent='Showcases unavailable. '+e.message;
  $('showcaseError').hidden=false;
 }
};
$('createSample').onclick=async()=>{
 if(creatingTrack)return;
 if(pendingChanges&&!confirm('Discard the unsaved changes in your current painting and open the Practice Area?'))return;
 setCreatingTrack(true);
 showNewTrackNotice('Preparing the Practice Area…');
 try{
  const result=await rpc('stage.create_sample',{});
  await refreshStageList();pendingChanges=false;await load(result.stage);$('newTrackDialog').close();
  note('The Practice Area is ready. Paint along the whole section, then Save and Build & Install.');
  guide.event('sample-ready');
 }catch(e){showNewTrackNotice(e.message);}
 finally{setCreatingTrack(false);}
};
$('newTrackDialog').addEventListener('cancel',e=>{if(creatingTrack)e.preventDefault();});

// Both sketch entry points confirm leaving a changed painting before creation.
function loadSketch(key){
 return load(key,null,null,true);
}
$('importSketch').onclick=()=>{if(!creatingTrack)$('sketchFile').click();};
$('sketchFile').onchange=async e=>{
 const file=e.target.files[0];
 e.target.value='';
 if(!file||creatingTrack||!$('newTrackDialog').open)return;
 if(file.size>2000000){showNewTrackNotice('Open a Free Draw sketch below 2 MB.');return;}
 if(loading||pendingChanges&&!confirm('Discard unsaved changes and open the new Free Draw stage?'))return;
 const name=$('sketchName').value.trim()||file.name.replace(/\.json$/i,'').slice(0,70);
 setCreatingTrack(true);
 showNewTrackNotice('Preparing the drawn road, start and finish…');
 try{
  const result=await rpc('stage.create_sketch',{name,sketch:await file.text()});
  await refreshStageList();
  if(!await loadSketch(result.stage))throw Error('Finish opening the current painting first.');
  $('newTrackDialog').close();
  note('Free Draw road ready. Choose an ecosystem or paint manually.');
  greeceFillUI.choose();
 }catch(error){showNewTrackNotice(error.message);}
 finally{setCreatingTrack(false);}
};

new CollaborationUI({rpc,current:()=>({doc,revision:savedRevision}),save:async()=>{if(pendingChanges)await checkpoint('Before combining shared work');},
 refresh:async key=>{pendingChanges=false;await load(key);},
 open:async(bundle,key,method='collaboration.open')=>{
  if(method==='collaboration.target'&&pendingChanges)await checkpoint('Recovery before blending drafts');
  else if(pendingChanges&&!confirm('Discard unsaved painting and open the selected track?'))throw Error('Opening cancelled.');
  await rpc(method,{bundle,expected_revision:doc?.stage===key?savedRevision:undefined});
  pendingChanges=false;await refreshStageList();await load(key);
 },note});
let installingAppUpdate=false, appUpdateVersion='';
const desktop=window.chrome?.webview;
const appUpdateButton=$('appUpdate'),appUpdateDialog=$('appUpdateDialog');
const appUpdateStatus=$('appUpdateStatus'),appUpdateName=$('appUpdateName');
const appUpdateSave=$('appUpdateSave'),appUpdateDiscard=$('appUpdateDiscard'),appUpdateCancel=$('appUpdateCancel');
function lockAppUpdate(locked){
 installingAppUpdate=locked;
 for(const control of [appUpdateSave,appUpdateDiscard,appUpdateCancel,appUpdateName])control.disabled=locked;
}
function deferAppUpdate(message){
 lockAppUpdate(false);
 appUpdateDialog.close();
 appUpdateButton.disabled=false;
 appUpdateButton.textContent='Restart to update';
 if(message)note(message);
}
async function reviewAppUpdate(){
 if(loading||creatingTrack||loadingPhotoRequest||workUI.saving||workUI.startingBuild||document.querySelector('dialog[open]')){
  deferAppUpdate('Finish the current action, then restart to update.');return;
 }
 if(gesture)finish(null,false);
 stopNavigation();
 appUpdateStatus.textContent='Getting ready to restart…';
 appUpdateSave.hidden=appUpdateDiscard.hidden=$('appUpdateNameRow').hidden=true;
 lockAppUpdate(true);
 appUpdateDialog.showModal();
 try{
  await saveChain.catch(()=>{});
  if(await rpc('workflow.active',{})){
   deferAppUpdate('Wait for the stage build or installation to finish, then restart to update.');return;
  }
  if(!pendingChanges){desktop.postMessage({type:'update-install'});return;}
  const naming=!workUI.editingDraft();
  appUpdateStatus.textContent='Save your edits before restarting for Contour '+appUpdateVersion+'?';
  appUpdateSave.hidden=appUpdateDiscard.hidden=false;
  $('appUpdateNameRow').hidden=!naming;
  appUpdateName.value=naming?(stage?.name||'Track painting').slice(0,120):'';
  lockAppUpdate(false);
  if(naming){appUpdateName.focus();appUpdateName.select();}
  else appUpdateSave.focus();
 }catch(error){deferAppUpdate(error.message);}
}
appUpdateButton.onclick=()=>{
 appUpdateButton.disabled=true;
 desktop.postMessage({type:'update-prepare'});
};
appUpdateDialog.addEventListener('cancel',event=>{
 event.preventDefault();
 if(!installingAppUpdate)deferAppUpdate();
});
appUpdateCancel.onclick=()=>deferAppUpdate();
appUpdateDiscard.onclick=()=>{
 lockAppUpdate(true);desktop.postMessage({type:'update-install'});
};
appUpdateSave.onclick=async()=>{
 lockAppUpdate(true);
 try{
  const saved=workUI.editingDraft()?await workUI.updateDraft():await workUI.saveDraft(appUpdateName.value);
  if(!saved||pendingChanges)throw Error('The draft still has unsaved changes.');
  desktop.postMessage({type:'update-install'});
 }catch(error){appUpdateStatus.textContent=error.message;lockAppUpdate(false);}
};
appUpdateName.addEventListener('keydown',event=>{if(event.key==='Enter')appUpdateSave.click();});
desktop?.addEventListener('message',event=>{
 const {type,state,detail}=event.data;
 if(type!=='desktop-update')return;
 if(state==='available'){
  appUpdateVersion=detail;
  appUpdateButton.hidden=false;
  appUpdateButton.title='Update to Contour '+detail+' and restart';
 }else if(state==='downloading'){
  appUpdateButton.textContent=detail?'Downloading '+detail:'Downloading…';
 }else if(state==='verifying'){
  appUpdateButton.textContent='Verifying update…';
 }else if(state==='ready'){
  appUpdateVersion=detail;
  appUpdateButton.textContent='Restart to update';
  reviewAppUpdate();
 }else if(state==='deferred'){
  deferAppUpdate(detail);
 }else if(state==='error'){
  deferAppUpdate(detail);
  appUpdateButton.textContent='Retry update';
 }
});
desktop?.postMessage({type:'update-check'});
