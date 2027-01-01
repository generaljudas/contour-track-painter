import {localRoadStore,roadStore,sketchScope,stageScope} from './road_store.js';

export function roadEditor({rpc,current,draft,openCamber,canOpen,hasChanges,refreshStageList,load,note,afterCreate,painting,style}){
 const $=id=>document.getElementById(id);
 const dialog=$('roadEditor'),slot=$('roadFrame'),create=$('roadCreate'),name=$('roadName'),back=$('roadBack');
 const tell=text=>{$('roadNotice').textContent=text};
 let frame,drawing,busy=false,source,created,fresh,saved,transfer,carry,result;
 const leave=$('leaveRoad'),preset=$('roadStyle'),manual=$('roadManual');
 let savedStyle,originalStyle,manualSetup,memory,editSource,update;
 const target=$('roadTarget');
 const updating=()=>update&&target.value==='update';
 function targetNotice(){
  tell(updating()?'Keeps your earlier draft. After building, review the update to “'+update.title+'”.':
   'Creates a separate stage. Your existing installation stays unchanged.');
 }
 target.onchange=targetNotice;
 async function storeBrief(scope){
  try{await memory.save(scope);return true}
  catch(error){note('Road saved but Wizard memory could not be saved. '+error.message);return false}
 }
 const dirty=()=>drawing&&(drawing.changed()||preset.value!==savedStyle);
 function controls(){
  const keeping=!!transfer&&carry.checked;
  target.disabled=busy||!!created;
  preset.disabled=busy||!!created||keeping;
  preset.title=keeping?'Uncheck Keep compatible scenery to choose another style.':'';
  manual.hidden=keeping||!!created;
  const issue=!created&&drawing?.blocker?.();
  const locate=$('roadLocate');
  $('roadBlock').hidden=!issue;
  if(issue){
   locate.hidden=!issue.includes(' near ');
   $('roadRepair').hidden=!drawing.hasTightEdges?.();
   $('roadRepair').disabled=busy;
   $('roadProblem').textContent='Stage creation blocked · '+issue+
    (locate.hidden?'':'. '+(issue.startsWith('Tight')?'Preview a repair or drag nearby points.':'Separate the overlapping roads.'));
   locate.onclick=()=>drawing.showIssue();
  }
  if(drawing&&!busy&&!created)create.disabled=!!issue;
  manual.disabled=create.disabled;
  if(!created)create.textContent=keeping?(updating()?'Open revision':'Open stage'):'Autofill & preview';
 }
 preset.onchange=()=>drawing?.setStyle(preset.value);
 async function listSketches(){
  const rows=await rpc('sketch.list',{});
  $('savedSketch').replaceChildren(...rows.map(row=>new Option(row.name+' · '+new Date(row.modified*1000).toLocaleString(),row.id)));
  $('savedSketches').hidden=!rows.length;
 }
 async function save(asCopy){
  if(!drawing||busy||created)return;
  const sketch=drawing.serialize();
  if(!sketch)return tell('Finish the current edit first.');
  let title=name.value.trim();
  if(asCopy||!title){
   title=prompt('Name this sketch',asCopy&&title?title.slice(0,63)+' – copy':title);
   if(title===null)return;
   title=title.trim();
  }
  if(!title||title.length>70)return tell('Use a sketch name of 1 to 70 characters.');
  busy=true;carry.disabled=slot.inert=create.disabled=back.disabled=name.disabled=true;controls();
  try{
   const update=saved&&!asCopy?{id:saved.id,expected_revision:saved.revision}:{};
   saved=await rpc('sketch.save',{...update,name:title,sketch,style:preset.value,...(editSource?{edit_source:editSource,separate:!!update&&!updating()}:{}),...(transfer&&carry.checked?{painting:transfer}:{})});
   name.value=title;savedStyle=preset.value;
   drawing.markSaved(sketch);
   const stored=await storeBrief(sketchScope(saved));
   tell(stored?'Sketch saved. Resume from Free Draw or create your stage now.':'Sketch saved. Wizard memory could not be saved.');
  }catch(error){tell(error.message);}
  finally{
   busy=carry.disabled=slot.inert=create.disabled=back.disabled=name.disabled=false;controls();
   drawing?.focus?.();
  }
 }
 dialog.onkeydown=e=>{
  if(e.isComposing)return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){
   e.preventDefault();if(!e.repeat)save(e.shiftKey);
  }
  if(e.code==='Space'&&[back,create].includes(e.target))e.preventDefault();
  if(e.key==='Escape'){
   e.preventDefault();drawing?.focus?.();
  }
 };
 function stageLoaded(stage){
  const sketch=stage.source?.kind==='contour-sketch/1';
  $('openCamber').hidden=!sketch&&!stage.key.startsWith('lidar-');
  $('editRoad').hidden=!sketch;
 }
 function canClose(){
  if(!dialog.open)return true;
  if(busy){tell('Wait for the current operation to finish.');return false}
  return !!created||!dirty()||confirm(fresh?'Discard this sketch?':'Discard your road edits and return to the original painting?');
 }
 function dismiss(){
  dialog.close();
  if(!created&&$('newTrackDialog').open&&saved)listSketches().catch(error=>note(error.message));
  slot.replaceChildren();
  frame=drawing=source=created=null;
  slot.inert=name.disabled=false;
 }
 back.onclick=()=>{
  if(busy)return;
  if(!created&&drawing&&(dirty()||saved)){
   $('leaveRoadMessage').textContent=dirty()?
    'You have unsaved road edits. Continue to a new stage, or keep editing and press Ctrl+S to save a sketch.':
    'Your sketch is saved in New Track → Free Draw. Continue to create a separate stage or leave the painting unchanged.';
   if(updating())$('leaveRoadMessage').textContent='Continue to a revision of “'+update.title+'” or keep editing. Ctrl+S saves a sketch. Installation still needs review.';
   $('roadContinue').textContent=create.textContent;
   $('roadContinue').disabled=create.disabled;
   if(create.disabled)$('leaveRoadMessage').textContent='Stage creation blocked. '+drawing.blocker()+
    ' Keep editing to resolve this or press Ctrl+S in Free Draw to save the sketch.';
   $('roadDiscard').textContent=dirty()?'Discard changes':'Leave sketch';
   leave.showModal();return;
  }
  dismiss();
 };
 $('roadKeep').onclick=()=>{leave.close();drawing?.focus?.()};
 $('roadDiscard').onclick=()=>{leave.close();dismiss()};
 $('roadContinue').onclick=()=>{leave.close();create.click()};
 dialog.oncancel=e=>{e.preventDefault();back.click()};
 async function show(isNew,mode,resume,at){
  const fromMenu=$('newTrackDialog').open;
  const stage=current();
  if(!canOpen()||dialog.open||(!isNew&&stage?.source?.kind!=='contour-sketch/1'))return;
  if(!isNew&&hasChanges()){
   alert('Save your painting first. Then choose Edit sketch to revise the road.');
   return;
  }
  source=stage;fresh=isNew;saved=resume;result=null;
  editSource=fresh?resume?.edit_source||resume?.painting?.stage:stage.key;
  update=null;$('roadTargetLabel').hidden=true;
  const scope=resume?sketchScope(resume):fresh?null:stageScope(stage.key,draft?.());
  memory=localRoadStore(rpc);
  transfer=resume?.painting||(!fresh&&painting?.(mode==='repair'));
  carry=$('roadCarry');
  $('roadCarryLabel').hidden=!transfer;
  carry.checked=!!transfer;carry.disabled=false;
  dialog.setAttribute('aria-label',fresh?'Free Draw':'Edit sketch in Free Draw');
  back.textContent=fromMenu?'Back to New Track':fresh?'Back to painting':'Return to original';
  $('roadCamber').hidden=fresh;
  name.value=fresh?(fromMenu?$('sketchName').value:''):stage.name.slice(0,63)+' – edit';
  if(resume)name.value=resume.name;
  name.placeholder='Name your road';
  create.disabled=true;
  originalStyle=resume?.style||(!fresh&&style?.()==='forest'?'forest':'desert');
  savedStyle=preset.value=originalStyle;
  carry.onchange=()=>{
   if(carry.checked){preset.value=originalStyle;drawing?.setStyle(originalStyle)}
   controls();
  };
  controls();
  tell(fresh?'Opening Free Draw…':'Opening the original drawing…');
  dialog.showModal();
  const page=frame=document.createElement('iframe');
  page.title='Free Draw road editor';
  try{
   const ready=new Promise(resolve=>{page.onload=resolve});
   page.src='/api/free-draw/index.html';
   slot.replaceChildren(page);
   const [sketch,brief,option]=await Promise.all([fresh?resume?.sketch:rpc('stage.get_sketch',{stage:stage.key}),
    roadStore(rpc,scope).catch(error=>{note('Could not load Wizard memory. '+error.message);return localRoadStore(rpc)}),
    mode!=='repair'&&/^lidar-[0-9a-f]{12}$/.test(editSource)?rpc('stage.sketch_target',{stage:editSource}):null,ready]);
   if(frame!==page)return;
   const editor=page.contentWindow.contourDrawing;
   if(!editor)throw Error('Free Draw could not load. Check the Contour installation.');
   update=option;
   if(update){
    $('roadUpdate').textContent='Update “'+update.title+'”';
    $('roadTargetLabel').hidden=false;
    target.value=resume?.separate?'copy':'update';
   }
   memory=brief;editor.open(sketch,mode,at);
   drawing=editor;editor.setStyle(preset.value);
   editor.onGeometry=()=>{if(drawing===editor)controls()};
   editor.save=save;
   editor.detach=()=>{
    saved=null;memory=localRoadStore(rpc);
    editSource=update=null;$('roadTargetLabel').hidden=true;
    transfer=null;carry.checked=false;$('roadCarryLabel').hidden=true;controls();
    queueMicrotask(()=>{if(drawing===editor)dialog.dispatchEvent(new Event('roadchange'))});
   };
   editor.reset=()=>{
    editor.detach();
    name.value='';
    tell('New sketch. Name your road before creating a stage.');
   };
   page.dataset.ready='';
   create.disabled=false;controls();
   if(mode!=='tilt')editor.focus?.();
   if(update||!fresh)targetNotice();
   else tell('Save a sketch here or continue to a new stage (80 m minimum).');
   return true;
  }catch(error){
   if(frame!==page)return;
   slot.replaceChildren();
   tell(error.message);
  }
 }
 const open=(mode,at)=>show(false,mode,undefined,at);
 async function repair(){
  if(!await open('repair'))return 'I couldn’t open a copy. The original is unchanged.';
  name.value=source.name.slice(0,57)+' – smoothed';
  return await continueToPainting(true)||'Check the message in Free Draw before continuing.';
 }
 const openNew=()=>show(true);
 $('editRoad').onclick=()=>open();
 $('openFreeDraw').onclick=openNew;
 $('resumeSketch').onclick=async()=>{
  const button=$('resumeSketch');
  button.disabled=true;
  try{
   const entry=await rpc('sketch.get',{id:$('savedSketch').value});
   if($('newTrackDialog').open)await show(true,undefined,entry);
  }catch(error){alert(error.message);}
  finally{button.disabled=false;}
 };
 // Keep the drawing mounted under the modal, including its undo history.
 $('roadCamber').onclick=()=>{
  if(dialog.open&&!fresh&&!busy&&current()===source)return openCamber(source.key);
 };
 create.onclick=()=>continueToPainting(false);
 manual.onclick=()=>continueToPainting(false,true);
 async function continueToPainting(repair,manualChoice=false){
  if(busy||!drawing)return;
  if(current()!==source||(!fresh&&hasChanges())||!canOpen())return tell('Return to your painting and save any changes first.');
  if(!created&&drawing.blocker?.()){controls();return tell(drawing.blocker())}
  const title=name.value.trim();
  if(!title||(!fresh&&!updating()&&title===source?.name)){name.focus();return tell(title?'Choose a different name for this road.':'Enter a name for your new stage.')}
  const sketch=created?null:drawing.serialize();
  if(!created&&!sketch)return tell('Finish the current edit and check the elevation values.');
  if(fresh&&hasChanges()&&!confirm('Discard unsaved changes and open the new Free Draw stage?'))return;
  if(!created)manualSetup=manualChoice;
  busy=true;carry.disabled=$('roadCamber').disabled=slot.inert=name.disabled=back.disabled=create.disabled=true;controls();
  try{
   if(!created){
    tell(transfer&&carry.checked?'Checking scenery against the new road…':'Preparing the new road, start and finish…');
    const params={name:title,sketch};
    if(repair)params.preserve_lane=source.key;
    else if(updating()){params.update=update;params.edit_source=editSource}
    if(transfer&&carry.checked)params.painting=transfer;
    result=await rpc('stage.create_sketch',params);
    created=result.stage;
    await storeBrief({stage:created});
    if(result.draft?.id)await storeBrief({stage:created,draft:result.draft.id});
   }
   await refreshStageList();
   if(current()!==source||(!fresh&&hasChanges())||!await load(created))throw Error('Could not switch roads.');
   dismiss();
   if($('newTrackDialog').open)$('newTrackDialog').close();
   const label=updating()?'Revision for “'+update.title+'”':'New stage';
   note(label+' ready. Save and build to review installation.');
   if(result?.transfer){
    const {kept,skipped}=result.transfer;
    note(label+' · '+kept.toLocaleString()+' placements kept · '+skipped.toLocaleString()+' outside the usable ground or on the road. Review and save your draft.');
   }
   if(!repair)afterCreate?.(result?.transfer?'transfer':preset.value,manualSetup);
   if(repair)return 'I opened the smoothed copy. The original and its installation are unchanged. '+
    (result?.transfer?'Kept '+result.transfer.kept+' placements and skipped '+result.transfer.skipped+' outside usable ground or on the lane. ':'')+
    'Check the bends in Driver view and save your draft when ready.';
  }catch(error){
   if(created)create.textContent='Open new stage';
   tell((created?'Stage created. Try opening it again. ':'')+error.message);
  }finally{
   busy=$('roadCamber').disabled=back.disabled=create.disabled=false;
   carry.disabled=slot.inert=name.disabled=!!created;controls();
  }
 };
 function wizard(){
  if(!drawing||busy||created)throw Error('Wait for an editable sketch to open.');
  const active=drawing,snapshot=active.wizard();
  return {...snapshot,memory,current:()=>dialog.open&&!busy&&!created&&drawing===active&&snapshot.current()};
 }
 return {open,openNew,repair,canClose,stageLoaded,wizard,listSketches,flush:()=>memory?.flush()};
}
