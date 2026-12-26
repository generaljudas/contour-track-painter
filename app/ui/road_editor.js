export function roadEditor({rpc,current,openCamber,canOpen,hasChanges,refreshStageList,load,note,afterCreate}){
 const $=id=>document.getElementById(id);
 const dialog=$('roadEditor'),slot=$('roadFrame'),create=$('roadCreate'),name=$('roadName'),back=$('roadBack');
 const tell=text=>{$('roadNotice').textContent=text};
 let frame,drawing,busy=false,source,created;
 function stageLoaded(stage){
  const sketch=stage.source?.kind==='contour-sketch/1';
  $('openCamber').hidden=!sketch&&!stage.key.startsWith('lidar-');
  $('editRoad').hidden=!sketch;
 }
 function canClose(){
  if(!dialog.open)return true;
  if(busy){tell('Wait for the new road to finish.');return false}
  return !!created||!drawing?.changed()||confirm('Discard your road edits and return to the original painting?');
 }
 function dismiss(){
  dialog.close();
  slot.replaceChildren();
  frame=drawing=source=created=null;
  slot.inert=name.disabled=false;
 }
 back.onclick=()=>{if(canClose())dismiss()};
 dialog.oncancel=e=>{e.preventDefault();back.click()};
 async function open(){
  const stage=current();
  if(!canOpen()||dialog.open||stage?.source?.kind!=='contour-sketch/1')return;
  if(hasChanges()){
   alert('Save your painting first. Then choose Edit sketch to work on a separate copy.');
   return;
  }
  source=stage;
  name.value=stage.name.slice(0,63)+' – edit';
  create.disabled=true;
  create.textContent='Create new stage';
  tell('Opening the original drawing…');
  dialog.showModal();
  const page=frame=document.createElement('iframe');
  page.title='Free Draw road editor';
  try{
   const ready=new Promise(resolve=>{page.onload=resolve});
   page.src='/api/free-draw/index.html';
   slot.replaceChildren(page);
   const [sketch]=await Promise.all([rpc('stage.get_sketch',{stage:stage.key}),ready]);
   if(frame!==page)return;
   const editor=page.contentWindow.contourDrawing;
   if(!editor)throw Error('Free Draw could not load. Check the Contour installation.');
   editor.open(sketch);
   drawing=editor;
   page.dataset.ready='';
   create.disabled=false;
   tell('Sketch edits create a new stage. Camber in 3D edits the installed road.');
  }catch(error){
   if(frame!==page)return;
   slot.replaceChildren();
   tell(error.message);
  }
 }
 $('editRoad').onclick=open;
 // Keep the drawing mounted under the modal, including its undo history.
 $('roadCamber').onclick=()=>{
  if(dialog.open&&!busy&&current()===source)return openCamber(source.key);
 };
 create.onclick=async()=>{
  if(busy||!drawing)return;
  if(current()!==source||hasChanges()||!canOpen())return tell('Return to your painting and save any changes first.');
  const title=name.value.trim();
  if(!title||title===source.name){name.focus();return tell('Choose a different name for this road.')}
  const sketch=created?null:drawing.serialize();
  if(!created&&!sketch)return tell('Finish the current edit and check the elevation values.');
  busy=true;$('roadCamber').disabled=slot.inert=name.disabled=back.disabled=create.disabled=true;
  try{
   if(!created){
    tell('Preparing the new road, start and finish…');
    created=(await rpc('stage.create_sketch',{name:title,sketch})).stage;
   }
   await refreshStageList();
   if(current()!==source||hasChanges()||!await load(created))throw Error('Could not switch roads.');
   dismiss();
   note('New road ready. The original painting is unchanged.');
   afterCreate?.();
  }catch(error){
   if(created)create.textContent='Open new stage';
   tell((created?'Stage created. Try opening it again. ':'')+error.message);
  }finally{
   busy=$('roadCamber').disabled=back.disabled=create.disabled=false;
   slot.inert=name.disabled=!!created;
  }
 };
 return {open,canClose,stageLoaded};
}
