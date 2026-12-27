const $=id=>document.getElementById(id);
export class CollaborationUI {
 constructor({rpc,current,save,refresh,open,note}){
  Object.assign(this,{rpc,current,save,refresh,open,note});
  $('collaborate').onclick=()=>{
   if(this.busy)return;
   this.resetFiles();
   $('collabNotice').textContent='Choose a target draft and a source draft from the same track.';
   $('collabDialog').showModal();
  };
  $('chooseTarget').onclick=()=>$('targetFile').click();
  $('chooseSource').onclick=()=>$('sourceFile').click();
  $('targetFile').onchange=e=>this.run(()=>this.selectDraft('target',e.target.files[0]));
  $('sourceFile').onchange=e=>this.run(()=>this.selectDraft('source',e.target.files[0]));
  $('shareProject').onclick=()=>this.run(()=>this.export());
  $('chooseShared').onclick=()=>$('sharedFile').click();
  $('sharedFile').onchange=e=>this.run(()=>this.read(e.target.files[0]));
  $('openShared').onclick=()=>this.run(()=>this.openTrack());
  $('combineShared').onclick=()=>this.run(()=>this.apply());
 }
 async run(action){
  if(this.busy)return;
  this.busy=true;
  const controls=['chooseTarget','chooseSource','chooseShared','openShared','shareProject'];
  for(const id of controls)$(id).disabled=true;
  try{await action();}
  catch(error){
   $('combineShared').disabled=true;
   $('collabNotice').textContent=error.message;
   this.note(error.message);
  }finally{
   this.busy=false;
   for(const id of controls)$(id).disabled=false;
   $('shareProject').disabled=!this.current().doc;
  }
 }
 resetFiles(){
  $('shareProject').disabled=!this.current().doc;
  this.target=null;
  this.source=null;
  this.bundle=null;
  $('combineShared').disabled=true;
  $('openShared').hidden=true;
  for(const which of ['target','source']){
   $(which+'File').value='';
   $(which+'Name').textContent='No '+which+' selected';
  }
  $('sharedFile').value='';
 }
 async selectDraft(which,file){
  if(!file)return;
  this[which]=null;
  this.bundle=null;
  $(which+'Name').textContent=file.name;
  $('combineShared').disabled=true;
  $('openShared').hidden=true;
  const bundle=JSON.parse(await file.text());
  if(bundle.format!=='contour-collaboration/1')throw Error('Choose a Contour .contour.json draft file. Export one from Share & Combine.');
  await this.rpc('collaboration.inspect',{bundle});
  this[which]=bundle;
  if(!this.target||!this.source){$('collabNotice').textContent='Choose the other draft file to review the blend.';return;}
  if(this.target.baseline.stage!==this.source.baseline.stage||this.target.baseline.revision!==this.source.baseline.revision)
   throw Error('These drafts are from different tracks. Choose files exported from the same original track.');
  if(JSON.stringify(this.target.base)!==JSON.stringify(this.source.base))
   throw Error('These drafts have different starting paintings. Choose drafts based on the same track.');
  await this.open(this.target,this.target.baseline.stage,'collaboration.target');
  this.bundle=this.source;this.info=await this.rpc('collaboration.inspect',{bundle:this.source});
  await this.review();
 }
 async export(){
  const {doc}=this.current();if(!doc)throw Error('Create or open a track first.');
  const bundle=await this.rpc('collaboration.export',{project:structuredClone(doc),author:$('contributorName').value});
  const url=URL.createObjectURL(new Blob([JSON.stringify(bundle)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download=doc.stage+'-'+bundle.id.slice(0,10)+'.contour.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  $('collabNotice').textContent='Draft file exported with its road and terrain. Your painting is not automatically saved.';
 }
 async read(file){
  if(!file)return;
  this.resetFiles();
  const bundle=JSON.parse(await file.text()),info=await this.rpc('collaboration.inspect',{bundle});
  this.bundle=bundle;this.info=info;
  $('collabNotice').textContent=info.name+' · '+info.painted.toLocaleString()+' painted items'+(info.author?' · '+info.author:'');
  if(!info.existing||info.needs_join){$('openShared').hidden=false;return;}
  if(this.current().doc?.stage!==info.stage){$('openShared').hidden=false;return;}
  await this.review();
 }
 async openTrack(){
  if(!this.bundle)return;
  await this.open(this.bundle,this.info.stage);
  $('openShared').hidden=true;await this.review();
 }
 async review(){
  const {doc}=this.current();
  if(!doc||doc.stage!==this.info.stage)throw Error('Open the matching shared track first.');
  const result=await this.rpc('collaboration.preview',{bundle:this.bundle,project:structuredClone(doc)});
  if(result.already_imported){
   $('collabNotice').textContent='This source was already blended into this workspace.';
   $('combineShared').disabled=true;
   return;
  }
  const s=result.summary;
  const details=[
   s.added.toLocaleString()+' to add',
   s.matching.toLocaleString()+' already matching',
   s.different.toLocaleString()+' with the target version retained',
   s.combined.toLocaleString()+' in the blended draft'
  ];
  let text=details.join(' · ')+'.';
  if(s.kept_settings.length){
   const labels={pavement:'road surface',stage_dressing:'stage dressing',far_away:'360° background',road_texture_width_m:'road texture width',loading_photo:'loading photo',pace_note_edits:'pace notes'};
   const names=s.kept_settings.map(key=>labels[key]);
   text+=' The blend keeps the target’s '+names.join(' and ')+'.';
  }
  if(s.ignored_removals)text+=' Source-only removals skipped ('+s.ignored_removals.toLocaleString()+').';
  if(result.overlaps)text+=' Nearby placements using the same asset ('+result.overlaps.toLocaleString()+').';
  $('collabNotice').textContent=text;
  $('combineShared').disabled=s.added===0;
 }
 async apply(){
  if(!this.bundle||$('combineShared').disabled)return;
  $('combineShared').disabled=true;
  await this.save();
  const {revision}=this.current();
  const result=await this.rpc('collaboration.apply',{bundle:this.bundle,expected_revision:revision});
  await this.refresh(this.info.stage);
  $('collabNotice').textContent=result.already_imported?'This source was already blended.':'Drafts blended and saved. The previous target is in Drafts as a recovery checkpoint. Export this result or blend another source when ready.';
  this.note($('collabNotice').textContent);
 }
}
