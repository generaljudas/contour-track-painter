export function roadEditor({rpc,current,openCamber,canOpen,hasChanges,refreshStageList,load,note,afterCreate}){
 const $=id=>document.getElementById(id);
 const dialog=$('roadEditor'),slot=$('roadFrame'),create=$('roadCreate'),name=$('roadName'),back=$('roadBack');
 const tell=text=>{$('roadNotice').textContent=text};
 let frame,drawing,busy=false,source,created,fresh;
 function stageLoaded(stage){
  const sketch=stage.source?.kind==='contour-sketch/1';
  $('openCamber').hidden=!sketch&&!stage.key.startsWith('lidar-');
  $('editRoad').hidden=!sketch;
 }
 function canClose(){
  if(!dialog.open)return true;
  if(busy){tell('Wait for the new road to finish.');return false}
  return !!created||!drawing?.changed()||confirm(fresh?'Discard this sketch?':'Discard your road edits and return to the original painting?');
 }
 function dismiss(){
  dialog.close();
  slot.replaceChildren();
  frame=drawing=source=created=null;
  slot.inert=name.disabled=false;
 }
 back.onclick=()=>{if(canClose())dismiss()};
 dialog.oncancel=e=>{e.preventDefault();back.click()};
 async function show(isNew,mode){
  const fromMenu=$('newTrackDialog').open;
  const stage=current();
  if(!canOpen()||dialog.open||(!isNew&&stage?.source?.kind!=='contour-sketch/1'))return;
  if(!isNew&&hasChanges()){
   alert('Save your painting first. Then choose Edit sketch to work on a separate copy.');
   return;
  }
  source=stage;fresh=isNew;
  dialog.setAttribute('aria-label',fresh?'Free Draw':'Edit sketch in Free Draw');
  back.textContent=fromMenu?'Back to New Track':'Back to painting';
  $('roadCamber').hidden=fresh;
  name.value=fresh?(fromMenu?$('sketchName').value:''):stage.name.slice(0,63)+' – edit';
  name.placeholder='Name your road';
  create.disabled=true;
  create.textContent='Create new stage';
  tell(fresh?'Opening Free Draw…':'Opening the original drawing…');
  dialog.showModal();
  const page=frame=document.createElement('iframe');
  page.title='Free Draw road editor';
  try{
   const ready=new Promise(resolve=>{page.onload=resolve});
   page.src='/api/free-draw/index.html';
   slot.replaceChildren(page);
   const [sketch]=await Promise.all([fresh?undefined:rpc('stage.get_sketch',{stage:stage.key}),ready]);
   if(frame!==page)return;
   const editor=page.contentWindow.contourDrawing;
   if(!editor)throw Error('Free Draw could not load. Check the Contour installation.');
   editor.open(sketch,mode);
   drawing=editor;
   page.dataset.ready='';
   create.disabled=false;
   tell(fresh?'Name the road to create a stage. Minimum length 80 m.':
    'Sketch edits create a new stage. Camber in 3D edits the installed road.');
   return true;
  }catch(error){
   if(frame!==page)return;
   slot.replaceChildren();
   tell(error.message);
  }
 }
 const open=mode=>show(false,mode);
 const openNew=()=>show(true);
 $('editRoad').onclick=()=>open();
 $('openFreeDraw').onclick=openNew;
 // Keep the drawing mounted under the modal, including its undo history.
 $('roadCamber').onclick=()=>{
  if(dialog.open&&!fresh&&!busy&&current()===source)return openCamber(source.key);
 };
 create.onclick=async()=>{
  if(busy||!drawing)return;
  if(current()!==source||(!fresh&&hasChanges())||!canOpen())return tell('Return to your painting and save any changes first.');
  const title=name.value.trim();
  if(!title||title===source?.name){name.focus();return tell(title?'Choose a different name for this road.':'Enter a name for your new stage.')}
  const sketch=created?null:drawing.serialize();
  if(!created&&!sketch)return tell('Finish the current edit and check the elevation values.');
  if(fresh&&hasChanges()&&!confirm('Discard unsaved changes and open the new Free Draw stage?'))return;
  busy=true;$('roadCamber').disabled=slot.inert=name.disabled=back.disabled=create.disabled=true;
  try{
   if(!created){
    tell('Preparing the new road, start and finish…');
    created=(await rpc('stage.create_sketch',{name:title,sketch})).stage;
   }
   await refreshStageList();
   if(current()!==source||(!fresh&&hasChanges())||!await load(created))throw Error('Could not switch roads.');
   dismiss();
   if($('newTrackDialog').open)$('newTrackDialog').close();
   note(fresh?'Free Draw road ready. Choose an ecosystem or paint manually.':'New road ready. The original painting is unchanged.');
   afterCreate?.();
  }catch(error){
   if(created)create.textContent='Open new stage';
   tell((created?'Stage created. Try opening it again. ':'')+error.message);
  }finally{
   busy=$('roadCamber').disabled=back.disabled=create.disabled=false;
   slot.inert=name.disabled=!!created;
  }
 };
 function wizard(){
  if(!drawing||busy||created)throw Error('Wait for an editable sketch to open.');
  const active=drawing,snapshot=active.wizard();
  return {...snapshot,current:()=>dialog.open&&!busy&&!created&&drawing===active&&snapshot.current()};
 }
 return {open,openNew,canClose,stageLoaded,wizard};
}
