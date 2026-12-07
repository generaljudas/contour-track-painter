const $=id=>document.getElementById(id);
const sizes=n=>n<1e6?(n/1000).toFixed(1)+' KB':n<1e9?(n/1e6).toFixed(1)+' MB':(n/1e9).toFixed(2)+' GB';
const active=j=>j&&['queued','building','installing'].includes(j.status);
export class WorkflowUI {
 constructor({rpc,checkpoint,restore,current,note}){
  Object.assign(this,{rpc,checkpoint,restore,current,note,pollToken:0,job:null});
  $('saveDraft').onclick=()=>this.openDrafts();
  $('drafts').onclick=()=>this.openDrafts();
  $('saveNamedDraft').onclick=()=>this.saveDraft($('draftName').value).then(()=>{$('draftName').value='';}).catch(e=>this.fail(e));
  $('updateDraft').onclick=()=>this.updateDraft().catch(e=>this.fail(e));
  $('draftName').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.ctrlKey&&!e.metaKey){e.preventDefault();$('saveNamedDraft').click();}});
  $('build').onclick=()=>this.openBuild().catch(e=>this.fail(e));
  $('keepPainting').onclick=()=>$('buildDialog').close();
  $('workflowStatus').onclick=()=>this.openBuild().catch(e=>this.fail(e));
  $('runBuild').onclick=()=>this.startBuild().catch(e=>this.fail(e));
  $('installBuild').onclick=()=>this.install().catch(e=>this.fail(e));
  $('reveal').onclick=()=>this.rpc('workflow.reveal',{id:this.job.id}).catch(e=>this.fail(e));
 }
 fail(e){this.note(e.message);$('draftNotice').textContent=e.message;$('buildLog').textContent=e.message;}
 openDrafts(){
  if(!$('draftDialog').open)$('draftDialog').showModal();
  $('draftName').focus();
  this.render();this.draftList().catch(e=>this.fail(e));
 }
 async openBuild(){
  const stage=this.current().doc?.stage;
  if(stage)await this.stageLoaded(stage);
  $('buildDialog').showModal();
 }
 async saveDraft(name){
  $('saveDraft').disabled=true;$('saveNamedDraft').disabled=true;
  try{
   const state=this.current();if(!state.doc)throw Error('Wait for the stage to open.');
   const result=await this.checkpoint(name?.trim()||state.name+' — '+new Date().toLocaleString());
   this.lastDraft=result.draft;this.rememberDraft();
   this.render();
   this.note('Draft saved: '+result.draft.name+' · '+result.draft.painted.toLocaleString()+' painted items.');
   $('draftNotice').textContent='Saved. Your installed track has not changed.';
   if($('draftDialog').open)await this.draftList();
   return result.draft;
  }finally{$('saveDraft').disabled=false;$('saveNamedDraft').disabled=false;}
 }
 async updateDraft(target=null){
  const state=this.current(),draft=target||this.lastDraft;
  if(!state.doc||!draft||draft.stage!==state.doc.stage)throw Error('Choose a named draft to update.');
  $('updateDraft').disabled=true;
  try{const result=await this.checkpoint(null,draft);this.lastDraft=result.draft;this.rememberDraft();this.render();
   this.note('Updated '+result.draft.name+'. The previous version is in Deleted drafts.');
   $('draftNotice').textContent='Current draft updated. Its previous version can be restored from Deleted drafts.';
   await this.draftList();return result.draft;
  }finally{$('updateDraft').disabled=false;}
 }
 async draftList(){
  const key=this.current().doc?.stage;if(!key)return;
  const [rows,deleted]=await Promise.all([this.rpc('draft.list',{stage:key}),this.rpc('draft.trashed',{stage:key})]);if(key!==this.current().doc?.stage)return;
  const frag=document.createDocumentFragment();
  for(const row of rows){
   const item=document.createElement('article'),copy=document.createElement('div'),name=document.createElement('strong'),meta=document.createElement('small'),open=document.createElement('button'),rename=document.createElement('button'),remove=document.createElement('button'),overwrite=document.createElement('button');
   item.className='draft-card';name.textContent=row.name;
   meta.textContent=new Date(row.created_at).toLocaleString()+' · '+row.painted.toLocaleString()+' painted · '+row.removed+' removed';
   copy.append(name,meta);open.textContent='Open draft';
   open.onclick=async()=>{open.disabled=true;try{
    const result=await this.restore(row.id);this.lastDraft=result.draft;this.rememberDraft();this.render();
    $('draftDialog').close();this.note('Opened '+row.name+'. Your previous painting is saved as a recovery draft.');
   }catch(e){this.fail(e);}finally{open.disabled=false;}};
   rename.textContent='Rename';
   rename.onclick=async()=>{const value=prompt('Draft name',row.name);if(value===null)return;rename.disabled=true;try{
    await this.rpc('draft.rename',{stage:key,id:row.id,name:value});if(this.lastDraft?.id===row.id)this.lastDraft.name=value;await this.draftList();this.render();this.note('Draft renamed.');
   }catch(e){this.fail(e);}finally{rename.disabled=false;}};
   remove.textContent='Delete';remove.onclick=async()=>{if(!confirm('Move “'+row.name+'” to Deleted drafts? Your current painting and installed track will not change.'))return;remove.disabled=true;try{
    await this.rpc('draft.trash',{stage:key,id:row.id});if(this.lastDraft?.id===row.id){this.lastDraft=null;try{localStorage.removeItem('contour.currentDraft.'+key);}catch{}}await this.draftList();this.render();this.note('Draft moved to Deleted drafts.');
   }catch(e){this.fail(e);}finally{remove.disabled=false;}};
   overwrite.textContent='Overwrite';overwrite.onclick=async()=>{if(!confirm('Overwrite “'+row.name+'” with the painting currently on screen? Its previous version will be recoverable in Deleted drafts.'))return;overwrite.disabled=true;try{await this.updateDraft(row);}catch(e){this.fail(e);}finally{overwrite.disabled=false;}};
   item.append(copy,rename,open,overwrite,remove);frag.append(item);
  }
  if(!rows.length){const p=document.createElement('p');p.textContent='No named drafts yet. Click Save Draft to keep your first version.';frag.append(p);}
  $('draftList').replaceChildren(frag);
  const trash=document.createDocumentFragment();
  for(const row of deleted){const item=document.createElement('article'),copy=document.createElement('div'),name=document.createElement('strong'),restore=document.createElement('button');
   item.className='draft-card';name.textContent=row.name;copy.append(name);restore.textContent='Restore';restore.onclick=async()=>{restore.disabled=true;try{await this.rpc('draft.untrash',{stage:key,id:row.id});await this.draftList();this.note('Draft restored.');}catch(e){this.fail(e);}finally{restore.disabled=false;}};item.append(copy,restore);trash.append(item);
  }
  if(!deleted.length){const p=document.createElement('p');p.textContent='No deleted drafts.';trash.append(p);}
  $('deletedDraftList').replaceChildren(trash);
 }
 rememberDraft(){try{localStorage.setItem('contour.currentDraft.'+this.lastDraft.stage,JSON.stringify({id:this.lastDraft.id,revision:this.lastDraft.revision}));}catch{}}
 async stageLoaded(key){
  if(this.key!==key){$('buildDraftName').value='';this.lastDraft=null;}
  this.key=key;const token=++this.pollToken;
  const [jobs,drafts]=await Promise.all([this.rpc('workflow.list',{stage:key,limit:1}),this.rpc('draft.list',{stage:key})]);if(this.key!==key||token!==this.pollToken)return;
  const state=this.current();
  if(!state.pending&&this.lastDraft?.revision!==state.revision){
   let remembered;try{remembered=JSON.parse(localStorage.getItem('contour.currentDraft.'+key));}catch{}
   const matches=drafts.filter(d=>d.revision===state.revision);
   this.lastDraft=matches.find(d=>d.id===remembered?.id&&d.revision===remembered?.revision)||(matches.length===1?matches[0]:null);
  }
  this.job=jobs[0]||null;this.render();if(active(this.job))this.poll(this.job.id);
 }
 async startBuild(){
  this.startingBuild=true;$('runBuild').disabled=true;
  try{
   const state=this.current(),requested=$('buildDraftName').value.trim();
   const saved=this.lastDraft;
   const draft=!requested&&!state.pending&&saved?.stage===state.doc?.stage&&saved?.revision===state.revision?saved:await this.saveDraft(requested);
   this.job=await this.rpc('workflow.start',{stage:draft.stage,draft_id:draft.id});
   this.render();this.poll(this.job.id);
  }finally{this.startingBuild=false;this.render();}
 }
 async install(){
  const job=this.job;if(!job||job.status!=='ready')return;
  $('installBuild').disabled=true;
  try{
   this.job=await this.rpc('workflow.install',{id:job.id,approval:job.plan.plan_id});
   this.render();this.poll(this.job.id);
  }finally{this.render();}
 }
 async poll(id){
  const token=++this.pollToken;
  try{for(;;){
   const job=await this.rpc('workflow.status',{id});if(token!==this.pollToken)return;
   this.job=job;this.render();
   if(!active(job)){
    this.note(job.status==='ready'?'Your saved draft is built. Click Build & Install to review and install it.':job.message);
    break;
   }
   await new Promise(r=>setTimeout(r,1000));
  }}catch(e){this.fail(e);}
 }
 render(){
  const {doc,name,revision,pending}=this.current(),job=this.job,busy=active(job);
  const currentDraft=!pending&&this.lastDraft?.stage===doc?.stage&&this.lastDraft?.revision===revision?this.lastDraft:null;
  const editingDraft=this.lastDraft?.stage===doc?.stage&&this.lastDraft?.revision===revision?this.lastDraft:null;
  $('currentDraftName').textContent=editingDraft?editingDraft.name+(pending?' · Unsaved changes':''):pending?'Unsaved painting':'No draft selected';
  $('updateDraft').hidden=!editingDraft;$('updateDraft').textContent=editingDraft?'Update “'+editingDraft.name+'”':'Update current draft';
  const matches=!!job&&!pending&&!!revision&&job.revision===revision;
  $('buildInfo').textContent=doc?(currentDraft?'Current draft: '+currentDraft.name:pending?'Current painting has unsaved changes.':'Current painting: '+name):'';
  $('runBuild').disabled=!!busy||!!this.startingBuild||!doc||(!doc.stage.startsWith('lidar-')&&!doc.added.length&&!doc.removed.length&&!doc.far_away&&doc.road_texture_width_m==null);
  $('runBuild').textContent=currentDraft?'Build current draft':'Save draft & build';
  $('buildHeadline').textContent=job?.status==='installed'?(matches?'Current painting is installed':'Earlier draft installed'):job?.status==='ready'?(matches?'Current draft ready to install':'Earlier draft ready to install'):({queued:'Getting ready',building:'Building your track',installing:'Installing your track',error:'Build needs attention'})[job?.status]||'Ready to build';
  $('buildLog').textContent=job?.status==='ready'?(matches?'The current painting is built and ready to install.':'The built draft below differs from the current painting. Build the current draft to install it.'):job?.status==='installed'?(matches?'The installed painting matches your current saved draft.':'The installed draft below differs from your current painting. Build the current draft to install it.'):job?.status==='error'?(job.message||'The build could not be completed.'):busy?(job.message||'Please wait…'):'Save your painting and build a driveable track.';
  if(job?.status==='ready'&&job.scenery_audited){
   $('buildLog').textContent=job.baseline_native.toLocaleString()+' original scenery objects converted to shared meshes.';
  }
  $('workflowStatus').hidden=!job;
  $('workflowStatus').textContent=job?({ready:matches?'Current draft ready':'Earlier build ready',installed:matches?'Current painting installed':'Earlier draft installed',error:'Build needs attention',installing:'Installing draft…',building:'Building saved draft…',queued:'Build queued…'}[job.status]||job.status):'';
  $('installReview').hidden=!job?.plan;
  if(!job?.plan)return;
  const plan=job.plan;
  $('builtDraft').textContent=job.draft_name;
  $('buildSummary').textContent=job.painted.toLocaleString()+' painted items  ·  '+sizes(job.bytes);
  $('installDestination').textContent='Track files: '+(plan.physical_destination||plan.destination)+'\nGame folder: '+plan.destination;
  const frag=document.createDocumentFragment();
  for(const [action,files] of Object.entries(plan.actions))for(const [file,record] of Object.entries(files)){
   const tr=document.createElement('tr');for(const text of [action==='remove'?'Replace':'Install',file,sizes(record.bytes)]){const td=document.createElement('td');td.textContent=text;tr.append(td);}frag.append(tr);
  }
  $('installFiles').replaceChildren(frag);
  $('installConsent').textContent=job.status==='installed'?(matches?'This installed build matches your current saved painting.':'This is an earlier installed build. Your current painting is unchanged.'):'Close ACR first. Installing applies the built draft shown above; the previous build is kept for rollback.';
  if(doc?.stage.startsWith('lidar-')&&job.status!=='installed')$('installConsent').textContent='Close ACR first. '+(plan.menu_tables_changed?'This registers your track in the Wales menu and preserves the other stages.':'This updates your painting and reuses the installed road data.')+' The install can be rolled back.';
  $('installPlan').textContent='Plan '+plan.plan_id+' · '+(plan.menu_tables_changed?plan.menu_tables_changed+' menu tables update to register this track.':'No menu tables change.')+' Clicking Install approves the file changes listed above.';
  $('installError').hidden=!job.install_error;$('installError').textContent=job.install_error||'';
  $('installBuild').disabled=job.status!=='ready';$('installBuild').textContent=job.status==='installed'?'Installed':'Install this draft';
 }
}
