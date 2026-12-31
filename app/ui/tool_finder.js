// Only navigate, focus controls or open existing review surfaces here.
// This index must never commit a save, install, delete or run a fill.
const entries=[
 ['Library','Find an asset','Ctrl F','search'],
 ['Library','Browse favourites and collections','','collection'],
 ['Library','Filter by source folder, size or in-game check','','assetFilters'],
 ['Library','Grid or list with full asset names','','assetLayout'],
 ['Library','Preview and rotate the selected asset','','bigIcon'],
 ['Library','Star or unstar the selected asset','','pinAsset'],
 ['Library','Layers and placement counts','','paintLayersTab'],
 ['Brush','Paint','1 · B','paint'],
 ['Brush','Sample with the dropper','2 · I','dropper'],
 ['Brush','Erase','3','erase'],
 ['Brush','Pan','4 · H','pan'],
 ['Brush','Radius','Ctrl wheel','ctl-radius'],
 ['Brush','Density','Alt wheel','ctl-density'],
 ['Brush','Randomness','','ctl-randomness'],
 ['Brush','Object scale','','ctl-size'],
 ['Brush','Paint seed','','seed'],
 ['Brush','Erase scope','','eraseScope'],
 ['Brush','Stage assets visibility (foliage and props)','','showEdits'],
 ['Stage','Autofill preset, vegetation and 360° background','','ecosystem'],
 ['Stage','Visit generated landmarks','','browseSites'],
 ['Stage','Desert skyline','','duneView'],
 ['Stage','Autofill landmarks','','siteMode'],
 ['Stage','Stage dressing and spectators','','dressingDensity'],
 ['Stage','Show dressing on the map','','showDressing'],
 ['Stage','Loading photo','','chooseLoadingPhoto'],
 ['Stage','Road texture width and gravel','','roadWidthEnabled'],
 ['Stage','Background for short tests and legacy stages','','farPreset'],
 ['Stage','Free Draw sketch','','editRoad'],
 ['Stage','Camber and banking','','openCamber'],
 ['View','Plan view','','planMode'],
 ['View','Driver view','','driverMode'],
 ['View','Hide or show side panels','F','focusMap'],
 ['View','Fit the whole route in Plan','Ctrl 0','fit'],
 ['View','Route position','','station'],
 ['View','WASD navigation speed','','navigationSpeed'],
 ['View','Scenery distance','','sceneDistance'],
 ['View','Road level','R','eyeLevel'],
 ['Driver','Place one object','C · P','stamp'],
 ['Driver','Select an object','V','selectObject'],
 ['Driver','Move selection','G · M','moveObject'],
 ['Driver','Duplicate selection','Ctrl D','duplicateObject'],
 ['Driver','Rotate object','[  ]','objectAngle'],
 ['Driver','Scale object','−  +','objectSize'],
 ['Project','New Track, surveys and GPX','','newTrack'],
 ['Project','Drafts and recovery','','drafts'],
 ['Project','Save current draft','Ctrl S','saveDraft'],
 ['Project','Save As a separate draft','Ctrl Shift S','saveAs'],
 ['Project','Share & Combine','','collaborate'],
 ['Project','Import painting file','','open'],
 ['Project','Export painting file','','download'],
 ['Project','Export builder scene','','exportScene'],
 ['Project','Recover published stage','','recoverPublished'],
 ['Project','Build & Install review','','build'],
 ['Project','Read recent messages and warnings','','recentNotes'],
 ['Project','Undo','Ctrl Z','undo'],
 ['Project','Redo','Ctrl Shift Z','redo'],
 ['Project','Contour Wizard and personal tools','','contourWizard'],
];
const tips=[
 ['Plan','Change brush radius','[  ]'],
 ['Plan','Place a single item with Paint','Shift click'],
 ['Plan','Pan across the map','Space drag · WASD'],
 ['Driver','Look around','Right drag'],
 ['Driver','Fly, descend and rise','WASD · Q E'],
 ['Driver','Fly faster','Hold Shift'],
 ['Driver','Add to or remove from selection','Shift click'],
 ['Driver','Rotate or scale a selection','Shift or Ctrl drag'],
 ['Driver','Nudge the selection','Arrows · Shift for 1 cm'],
 ['Driver','Cancel move or deselect','Esc'],
 ['Driver','Remove selected objects','Delete']
];

export function searchTools(query,rows){
 const terms=query.toLowerCase().trim().split(/\s+/);
 return rows.filter(row=>{
  const text=row.slice(0,3).join(' ').toLowerCase();
  return terms.every(term=>text.includes(term));
 });
}

export function toolFinder({show,search}){
 const $=id=>document.getElementById(id);
 const modal=$('toolFinder'),query=$('findToolQuery'),results=$('finderResults');
 const lookup=id=>id==='contourWizard'&&document.querySelector('footer #wizardWelcome:not([hidden]),#firstTrackGuide:not([hidden]) #wizardWelcome:not([hidden])')?
  $('wizardTry'):$(id)||document.querySelector('[data-tool="'+id+'"]');
 function available([,,,id]){
  const el=lookup(id);
  if(!el||el.disabled||el.hidden)return false;
  // These panels can be revealed by navigation. A hidden capability
  // (such as group controls while placing) cannot be revealed that way.
  for(let parent=el.parentElement;parent;parent=parent.parentElement){
   if(parent.hidden&&!['menu','assetLibraryPanel','brushPanel','stagePanel'].includes(parent.id))return false;
  }
  if(id==='fit'&&$('driverMode').classList.contains('on'))return false;
  if(id==='seed'&&!$('objectBar').hidden)return false;
  return true;
 }
 function go(id){
  modal.close();
  const el=lookup(id);
  if(id==='search')return search();
  if(el.closest('#menu')){
   if($('menu').hidden)$('projectMenu').click();
   el.focus();return;
  }
  if(el.dataset.tool||['paintLayersTab','focusMap','planMode','driverMode','ecosystem','browseSites','eyeLevel','fit','recentNotes'].includes(id)){
   if(id==='paintLayersTab')show(id);
   el.click();return;
  }
  show(el.id);
 }
 function render(){
  const hits=searchTools(query.value,entries.filter(available));
  const view=$('driverMode').classList.contains('on')?'Driver':'Plan';
  const help=searchTools(query.value,tips.filter(row=>row[0]===view));
  $('finderHint').textContent=hits.length||help.length?
   'Choose a tool to find it in the editor. Use ↑ and ↓ to move through the list.':
   'No matches in this view. Try a shorter name, or switch between Plan and Driver view.';
  let last='';
  const fragment=document.createDocumentFragment();
  for(const [group,name,key,id] of [...hits,...help]){
   const label=id?group:view+' shortcuts';
   if(label!==last){
    const title=document.createElement('h3');title.textContent=label;fragment.append(title);last=label;
   }
   const row=document.createElement(id?'button':'p');
   row.textContent=name;
   if(key){
    const shortcut=document.createElement('kbd');shortcut.textContent=key;row.append(shortcut);
   }
   if(id){row.type='button';row.onclick=()=>go(id)}
   fragment.append(row);
  }
  results.replaceChildren(fragment);results.scrollTop=0;
 }
 modal.addEventListener('keydown',event=>{
  if(event.isComposing)return;
  const buttons=[...results.querySelectorAll('button')];
  if(event.target===query&&event.key==='Enter'){
   event.preventDefault();buttons[0]?.click();
  }
  if(event.key==='ArrowDown'||event.key==='ArrowUp'){
   event.preventDefault();
   const index=buttons.indexOf(event.target),change=event.key==='ArrowDown'?1:-1;
   (buttons[index+change]||query).focus();
  }
 });
 query.oninput=render;
 function open(){
  query.value='';render();modal.showModal();query.focus();
 }
 $('findTools').onclick=open;
 return open;
}
