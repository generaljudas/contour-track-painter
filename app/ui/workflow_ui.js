const $=id=>document.getElementById(id);
const sizes=n=>n<1e6?(n/1000).toFixed(1)+' KB':n<1e9?(n/1e6).toFixed(1)+' MB':(n/1e9).toFixed(2)+' GB';
const active=j=>j&&['queued','building','installing'].includes(j.status);
const draftPageSize=24;

function draftTerms(s){
 return s.normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)||[];
}

export function matchingDrafts(rows,query,stage){
 const words=draftTerms(query);
 return rows.filter(row=>{
  if(stage&&row.stage!==stage)return false;
  if(!words.length)return true;
  const text=draftTerms([row.name,row.route].join(' ')).join(' ');
  return words.every(word=>text.includes(word));
 });
}
export function replacementApproval(plan){
 const before=plan.protected_parent;
 if(!before)return {};
 const current=before.content.slice(0,12),next=plan.stage_version;
 const code=prompt('Replace '+plan.title+'?\nCurrent '+current+' · '+before.edit_count+' camber edits\nNew '+next.content.slice(0,12)+' · '+next.edit_count+' camber edits\n\nType the current build ID to replace this protected drive. Cancel keeps the installed build.');
 if(code===null)return null;
 if(code.trim()!==current){alert('Build ID did not match. Nothing was installed.');return null;}
 return {replace_content:current};
}
export class WorkflowUI {
 constructor({rpc,scopeChanged,checkpoint,restore,openStage,showShowcase,current,note,guide,showPlacement,beforeBuild}){
  Object.assign(this,{rpc,scopeChanged,checkpoint,restore,openStage,showShowcase,current,note,guide,showPlacement,beforeBuild,pollToken:0,draftListToken:0,deletedToken:0,job:null});
  $('saveDraft').onclick=()=>this.saveCurrent().catch(e=>this.fail(e));
  $('quickSave').onclick=()=>$('saveDraft').click();
  $('saveAs').onclick=()=>this.openSaveAs();
  $('drafts').onclick=()=>this.openDrafts();
  $('draftSearch').oninput=()=>this.filterDrafts();
  $('draftScope').onchange=()=>this.filterDrafts();
  $('draftMore').onclick=()=>this.showMoreDrafts();
  $('draftDialog').addEventListener('keydown',event=>{
   if(event.target!==$('draftSearch')||event.key!=='ArrowDown'||event.isComposing||event.altKey||event.ctrlKey||event.metaKey)return;
   const first=$('draftList').querySelector('.draft-card [data-open-draft]');
   if(first){event.preventDefault();first.focus();}
  });
  $('deletedDrafts').ontoggle=()=>this.loadDeletedDrafts();
  $('saveAsDraft').onclick=()=>this.openSaveAs();
  $('saveNamedDraft').onclick=()=>this.submitSaveAs().catch(e=>this.fail(e));
  $('updateDraft').onclick=()=>this.saveCurrent().catch(e=>this.fail(e));
  $('draftName').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.ctrlKey&&!e.metaKey){e.preventDefault();$('saveNamedDraft').click();}});
  $('build').onclick=()=>this.openBuild().catch(e=>this.fail(e));
  $('keepPainting').onclick=()=>$('buildDialog').close();
  $('buildDialog').addEventListener('close',()=>{
   if(!this.showcaseStage)return;
   this.showcaseStage=null;
   this.pollToken++;this.job=null;this.render();
   const stage=this.current().doc?.stage;
   if(stage)this.stageLoaded(stage).catch(e=>this.fail(e));
  });
  $('workflowStatus').onclick=()=>this.openBuild().catch(e=>this.fail(e));
  $('runBuild').onclick=()=>this.startBuild().catch(e=>this.fail(e));
  $('findBuildIssue').onclick=()=>{
   const issue=this.currentPlacementIssue();
   if(!issue)return;
   $('buildDialog').close();this.showPlacement(issue);
  };
  $('buildWithoutIssues').onclick=()=>this.startBuild(this.job.id).catch(e=>this.fail(e));
  $('installBuild').onclick=()=>this.install().catch(e=>this.fail(e));
  $('reveal').onclick=()=>this.rpc('workflow.reveal',{id:this.job.id}).catch(e=>this.fail(e));
  $('recoverPublished').onclick=()=>$('releaseDialog').showModal();
  const notice=$('releaseNotice'),stage=$('releaseStage'),download=$('getRelease');
  const report=(text,error=false)=>{notice.textContent=text;notice.dataset.error=String(error);};
  stage.onchange=()=>report('');
  $('browseReleases').onclick=()=>this.rpc('releases.open',{}).catch(e=>report(e.message,true));
  download.onclick=async()=>{
   if(download.disabled)return;
   download.disabled=stage.disabled=true;
   report('Downloading and verifying the ZIP. Keep Contour open until it finishes.');
   try{
    const result=await this.rpc('releases.download',{key:stage.value});
    report('Verified ZIP ready at '+result.path);
   }catch(e){report(e.message,true);}
   finally{download.disabled=stage.disabled=false;}
  };
 }
 fail(e){this.note(e.message);$('draftNotice').textContent=e.message;$('saveAsNotice').textContent=e.message;$('buildLog').textContent=e.message;}
 editingDraft(){
  const {doc,revision}=this.current();
  return this.lastDraft?.stage===doc?.stage&&this.lastDraft?.revision===revision?this.lastDraft:null;
 }
 openSaveAs({build=false}={}){
  if(this.saving||!this.current().doc)return;
  this.buildAfterSave=build;
  const draft=this.editingDraft();
  $('draftName').value=(draft?draft.name+' copy':this.current().name).slice(0,120);
  $('saveAsNotice').textContent=build?'Name your first draft, then it will be saved and built.':'Save As creates another draft for this track. All its drafts update the same installation.';
  if(!$('saveAsDialog').open)$('saveAsDialog').showModal();
  $('draftName').focus();$('draftName').select();
 }
 async submitSaveAs(){
  if(this.saving)return;
  const build=this.buildAfterSave;
  await this.saveDraft($('draftName').value);
  this.buildAfterSave=false;$('saveAsDialog').close();
  if(build)await this.startBuild(null,true);
 }
 async saveCurrent(){
  if(this.saving)return;
  const draft=this.editingDraft();
  if(!draft){this.openSaveAs();return;}
  if(!this.current().pending){this.note('Already saved: '+draft.name);return draft;}
  return this.updateDraft(null,{showProgress:true});
 }
 handleSaveShortcut(event){
  if(!(event.ctrlKey||event.metaKey)||event.key.toLowerCase()!=='s')return false;
  event.preventDefault();
  if($('saveAsDialog').open){if(!event.shiftKey)this.submitSaveAs().catch(e=>this.fail(e));}
  else if(event.shiftKey)this.openSaveAs();
  else this.saveCurrent().catch(e=>this.fail(e));
  return true;
 }
 openDrafts(route=null){
  this.draftRoute=route;
  if($('draftHeading'))$('draftHeading').textContent=route?'Drafts · '+route.name:'Drafts';
  if(!$('draftDialog').open){
   if(!this.deletingDraft){
    this.savedRows=null;
    $('draftList').replaceChildren();$('deletedDraftList').replaceChildren();
    $('draftSearch').value='';$('draftScope').value='all';
    $('draftCount').textContent='';$('draftMore').hidden=true;$('draftBody').scrollTop=0;
   }
   $('draftDialog').showModal();
  }
  this.render();if(this.deletingDraft)return;
  return this.draftList().catch(e=>this.fail(e));
 }
 async buildShowcase(draft){
  // Keep the editor and its unsaved painting in memory, separate from this job.
  const [last]=await this.rpc('workflow.list',{stage:draft.stage,limit:1});
  const resume=last?.draft_id===draft.id&&last.revision===draft.revision&&
   (active(last)||(last.status==='ready'&&!last.requires_rebuild&&last.writers));
  this.job=resume?last:await this.rpc('workflow.start',{stage:draft.stage,draft_id:draft.id});
  this.showcaseStage=draft.stage;
  this.render();
  $('buildDialog').showModal();
  if(active(this.job))this.poll(this.job.id);
 }
 async openBuild(){
  if(this.showcaseStage&&this.job?.stage===this.showcaseStage){
   $('buildDialog').showModal();return;
  }
  const stage=this.current().doc?.stage;
  if(stage)await this.stageLoaded(stage);
  $('buildDialog').showModal();this.guide?.event('build-open');
 }
 async saveDraft(name,options){
  name=name?.trim();if(!name)throw Error('Give this draft a name.');
  if(this.saving)return;
  this.saving=true;this.render();
  try{
   const state=this.current();if(!state.doc)throw Error('Wait for the LiDAR route to open.');
   const result=await this.checkpoint(name, null, options);
   this.lastDraft=result.draft;this.rememberDraft();
   this.render();
   this.note('Draft saved: '+result.draft.name+' · '+result.draft.painted.toLocaleString()+' painted items.');
   this.guide?.event('saved');
   if($('draftDialog').open)await this.draftList('Saved. Your installed track has not changed.');
   return result.draft;
  }finally{this.saving=false;this.render();}
 }
 async updateDraft(target=null,{showProgress=false,camberEdits}={}){
  const state=this.current(),draft=target||this.editingDraft();
  if(!state.doc||!draft||draft.stage!==state.doc.stage)throw Error('Choose a named draft to update.');
  if(this.saving)return;
  this.saving=showProgress?'current':true;this.render();
  try{const result=await this.checkpoint(null,draft,{showProgress,camberEdits});this.lastDraft=result.draft;this.rememberDraft();this.render();
   this.note('Saved '+result.draft.name+'. The previous version is in Deleted drafts.');this.guide?.event('saved');
   if($('draftDialog').open)await this.draftList('Current draft updated. Its previous version can be restored from Deleted drafts.');
   return result.draft;
  }finally{this.saving=false;this.render();}
 }
 async draftList(completedMessage='',loadingMessage='Loading saved drafts…'){
  const key=this.current().doc?.stage,token=++this.draftListToken,notice=$('draftNotice');
  this.loadDeletedDrafts();
  notice.dataset.busy='true';
  notice.textContent=loadingMessage;
  try{
   const rows=await this.rpc('draft.browse',{include_official:true});
   if(token!==this.draftListToken)return;
   if(key!==this.current().doc?.stage)return this.draftList(completedMessage,loadingMessage);
   rows.sort((a,b)=>Number(!!b.drive_baseline)-Number(!!a.drive_baseline)||Number(!!b.official)-Number(!!a.official)||b.created_at.localeCompare(a.created_at));
   this.savedRows=rows;
   this.filterDrafts({scroll:!completedMessage});
   notice.textContent=completedMessage||(rows.length===0?(key?'No saved drafts yet. Choose Save As to name your painting.':'No saved drafts yet. Choose New Track to get started.'):'');
  }catch(e){
   if(token===this.draftListToken)throw Error('Could not load saved drafts. '+e.message,{cause:e});
  }finally{
   if(token===this.draftListToken)notice.dataset.busy='false';
  }
 }
 filterDrafts({scroll=true}={}){
  if(!this.savedRows)return;
  const key=this.current().doc?.stage;
  const only=this.draftRoute?.id||($('draftScope').value==='current'?key:null);
  const query=$('draftSearch').value.trim();
  this.filteredRows=matchingDrafts(this.savedRows,query,only);
  const requested=scroll?draftPageSize:this.shownDrafts||draftPageSize;
  this.shownDrafts=Math.min(requested,this.filteredRows.length);
  this.renderDraftList(this.filteredRows.slice(0,this.shownDrafts),key);
  if(!this.shownDrafts&&this.savedRows.length){
   const message=document.createElement('p');
   message.className='draft-empty';
   if(!only)message.textContent='No drafts match. Try a different draft or route name.';
   else if(query)message.textContent='No saved drafts on this route match. Try All routes or change your search.';
   else message.textContent='No saved drafts for this route yet. Choose Save As to name your painting.';
   $('draftList').replaceChildren(message);
  }
  this.countDrafts();
  if(scroll)$('draftBody').scrollTop=0;
 }
 countDrafts(){
  const n=this.filteredRows.length,shown=this.shownDrafts;
  const total=this.draftRoute?this.savedRows.filter(r=>r.stage===this.draftRoute.id).length:this.savedRows.length;
  $('draftMore').hidden=shown>=n;
  if(total===0){
   $('draftCount').textContent='';
   return;
  }
  const noun=n===1?' draft':' drafts';
  $('draftCount').textContent=shown<n?'Showing '+shown.toLocaleString()+' of '+n.toLocaleString()+noun:
   n===total?n.toLocaleString()+noun:n.toLocaleString()+' of '+total.toLocaleString()+' drafts';
 }
 showMoreDrafts(){
  const before=this.shownDrafts,after=Math.min(before+draftPageSize,this.filteredRows.length);
  this.renderDraftList(this.filteredRows.slice(before,after),this.current().doc?.stage,true);
  this.shownDrafts=after;
  this.countDrafts();
  $('draftList').children[before]?.querySelector('[data-open-draft]')?.focus();
 }
 renderDraftList(rows,key,append=false){
  const frag=document.createDocumentFragment();
  for(const row of rows){
   const item=document.createElement('article'),copy=document.createElement('div'),name=document.createElement('strong'),meta=document.createElement('small'),open=document.createElement('button'),rename=document.createElement('button'),remove=document.createElement('button'),overwrite=document.createElement('button');
   item.className='draft-card';name.textContent=row.name;
   open.setAttribute('data-open-draft','');
   if(row.official){
    item.className='draft-card showcase-draft';
    meta.textContent='Official showcase · '+(row.installed===true?'Installed · ':row.installed===false?'Not installed · ':'')+'Edit a copy';
    const detail=document.createElement('small');detail.textContent='Your changes and installation belong to a separate stage.';
    copy.append(name,meta,detail);open.textContent='Edit';open.className='primary';
    open.setAttribute('aria-label','Edit a copy of “'+row.name+'”');
    open.onclick=async()=>{open.disabled=true;try{await this.showShowcase(row.showcase);}catch(e){this.fail(e);}finally{open.disabled=false;}};
    item.append(copy,open);frag.append(item);continue;
   }
   meta.textContent=row.route+' · '+new Date(row.created_at).toLocaleString()+' · '+row.painted.toLocaleString()+' painted · '+row.removed+' removed';
   if(row.installation){
    const link=row.installation;
    const exact=link.author===row.stage&&link.draft===row.id;
    const status=link.installed===null?'Installation unknown':!link.installed?'Not installed':
     exact&&link.revision===row.revision?'Installed draft':exact?'Changed since installation':'Shares install target';
    meta.textContent+=' · '+row.stage.slice(-6)+' · '+status+(link.installed?' · '+link.title:'');
   }
   copy.append(name,meta);open.textContent='Open draft';open.className='primary';
   open.setAttribute('aria-label','Open draft “'+row.name+'”');
   const current=this.editingDraft();
   if(current?.stage===row.stage&&current.id===row.id){
    item.classList.add('draft-is-current');
    const label=document.createElement('small');
    label.textContent='Current draft';
    copy.append(label);
   }
   open.onclick=async()=>{open.disabled=true;try{
    if(row.stage!==this.current().doc?.stage){if(!await this.openStage(row.stage))return;}
    const result=await this.restore(row.id);this.lastDraft=result.draft;this.rememberDraft();this.render();
    $('draftDialog').close();this.note('Opened '+row.name+'. Your previous painting is saved as a recovery draft.');
   }catch(e){this.fail(e);}finally{open.disabled=false;}};
   rename.textContent='Rename';
   rename.onclick=async()=>{const value=prompt('Draft name',row.name);if(value===null)return;rename.disabled=true;try{
    await this.rpc('draft.rename',{stage:row.stage,id:row.id,name:value});if(this.lastDraft?.stage===row.stage&&this.lastDraft?.id===row.id)this.lastDraft.name=value;await this.draftList();this.render();this.note('Draft renamed.');
   }catch(e){this.fail(e);}finally{rename.disabled=false;}};
   remove.textContent='Delete';remove.onclick=async()=>{if(this.deletingDraft||!confirm('Move “'+row.name+'” to Deleted drafts? Your current painting and installed track will not change.'))return;
    this.deletingDraft=true;this.draftListToken++;const notice=$('draftNotice'),buttons=[rename,open,overwrite,remove];
    buttons.forEach(button=>button.disabled=true);remove.textContent='Deleting…';
    const progress='Deleting “'+row.name+'”…';notice.dataset.busy='true';notice.textContent=progress;
    let moved=false;
    try{
     await this.rpc('draft.trash',{stage:row.stage,id:row.id});moved=true;
     if(this.lastDraft?.stage===row.stage&&this.lastDraft?.id===row.id){this.lastDraft=null;try{localStorage.removeItem('contour.currentDraft.'+row.stage);}catch{}}
     const completed='“'+row.name+'” moved to Deleted drafts.';
     await this.draftList(completed,progress);this.render();this.note(completed);
    }catch(e){this.fail(Error(moved?'Draft moved to Deleted drafts, but the list could not refresh. '+e.message:'Could not delete “'+row.name+'”. '+e.message));}
    finally{this.deletingDraft=false;notice.dataset.busy='false';buttons.forEach(button=>button.disabled=false);remove.textContent='Delete';}
   };
   overwrite.textContent='Overwrite';overwrite.hidden=row.stage!==key;overwrite.onclick=async()=>{if(!confirm('Overwrite “'+row.name+'” with the painting currently on screen? Its previous version will be recoverable in Deleted drafts.'))return;overwrite.disabled=true;try{await this.updateDraft(row);}catch(e){this.fail(e);}finally{overwrite.disabled=false;}};
   if(row.drive_baseline){
    meta.textContent='Protected original · Maintain original updates the existing installation. Edit a copy creates a separate stage.';
    const maintain=document.createElement('button');
    maintain.textContent='Maintain original';
    maintain.title='Edit this working draft to update the existing installation';
    const start=async original=>{
     if(original&&!confirm('Edit the original working draft? Saving updates it. Installation still requires a separate review.'))return;
     open.disabled=maintain.disabled=true;
     $('draftNotice').textContent=original?'Opening original…':'Preparing your editable copy…';
     try{
      if(await this.openStage(row.stage,null,{id:row.id,revision:row.revision,baseline:row.drive_baseline,maintain:original}))
       $('draftDialog').close();
      else $('draftNotice').textContent='Opening cancelled.';
     }catch(e){this.fail(e);}
     finally{open.disabled=maintain.disabled=false;}
    };
    open.textContent='Edit a copy';maintain.className='primary';
    open.setAttribute('aria-label','Edit a copy of “'+row.name+'”');
    open.onclick=()=>start(false);
    maintain.onclick=()=>start(true);
    item.append(copy,maintain,open);
   }else item.append(copy,rename,open,overwrite,remove);
   frag.append(item);
  }
  if(append)$('draftList').append(frag);
  else $('draftList').replaceChildren(frag);
 }
 async loadDeletedDrafts(){
  const token=++this.deletedToken,key=this.current().doc?.stage,list=$('deletedDraftList');
  if(!$('deletedDrafts').open||!$('draftDialog').open)return;
  list.textContent='Loading deleted drafts…';
  let deleted;
  try{
   deleted=key?await this.rpc('draft.trashed',{stage:key}):[];
  }catch(e){
   if(token===this.deletedToken&&key===this.current().doc?.stage)list.textContent='Could not load deleted drafts. '+e.message;
   return;
  }
  if(token!==this.deletedToken||key!==this.current().doc?.stage)return;
  this.renderDeletedDrafts(deleted,key);
 }
 renderDeletedDrafts(deleted,key){
  const trash=document.createDocumentFragment();
  for(const row of deleted){const item=document.createElement('article'),copy=document.createElement('div'),name=document.createElement('strong'),meta=document.createElement('small'),restore=document.createElement('button'),remove=document.createElement('button');
   item.className='draft-card';name.textContent=row.name;
   meta.textContent='Created '+new Date(row.created_at).toLocaleString()+' · '+row.painted.toLocaleString()+' painted · '+row.removed+' removed';
   copy.append(name,meta);restore.textContent='Restore';restore.onclick=async()=>{if(this.deletingDraft)return;restore.disabled=true;try{await this.rpc('draft.untrash',{stage:key,id:row.id});await this.draftList();this.note('Draft restored.');}catch(e){this.fail(e);}finally{restore.disabled=false;}};
   remove.textContent='Delete permanently';remove.onclick=async()=>{
    if(this.deletingDraft||!confirm('Permanently delete “'+row.name+'” created '+new Date(row.created_at).toLocaleString()+'? This cannot be undone. Your current painting and installed track will not change.'))return;
    this.deletingDraft=true;this.draftListToken++;restore.disabled=true;remove.disabled=true;remove.textContent='Deleting…';
    const notice=$('draftNotice'),progress='Permanently deleting “'+row.name+'”…';notice.dataset.busy='true';notice.textContent=progress;
    let removed=false;
    try{
     await this.rpc('draft.delete_trashed',{stage:key,id:row.id});removed=true;
     const completed='“'+row.name+'” permanently deleted.';
     await this.draftList(completed,progress);this.note(completed);
    }catch(e){this.fail(Error(removed?'Draft permanently deleted, but the list could not refresh. '+e.message:'Could not permanently delete “'+row.name+'”. '+e.message));}
    finally{this.deletingDraft=false;notice.dataset.busy='false';if(!removed){restore.disabled=false;remove.disabled=false;remove.textContent='Delete permanently';}}
   };
   item.append(copy,restore,remove);trash.append(item);
  }
  if(!deleted.length){const p=document.createElement('p');p.textContent='No deleted drafts.';trash.append(p);}
  $('deletedDraftList').replaceChildren(trash);
 }
 rememberDraft(){try{localStorage.setItem('contour.currentDraft.'+this.lastDraft.stage,JSON.stringify({id:this.lastDraft.id,revision:this.lastDraft.revision}));}catch{}}
 async stageLoaded(key){
  if(this.key!==key)this.lastDraft=null;
  this.key=key;const token=++this.pollToken;
  const [jobs,drafts]=await Promise.all([this.rpc('workflow.list',{stage:key,limit:1}),this.rpc('draft.list',{stage:key})]);if(this.key!==key||token!==this.pollToken)return;
  const state=this.current();
  if(!state.pending&&this.lastDraft?.revision!==state.revision){
   let remembered;try{remembered=JSON.parse(localStorage.getItem('contour.currentDraft.'+key));}catch{}
   const matches=drafts.filter(d=>d.revision===state.revision);
   this.lastDraft=matches.find(d=>d.id===remembered?.id&&d.revision===remembered?.revision)||(matches.length===1?matches[0]:null);
  }
  this.job=(jobs[0]?.camber||jobs[0]?.superseded)?null:jobs[0]||null;this.render();if(active(this.job))this.poll(this.job.id);
 }
 currentPlacementIssue(){
  const {doc,revision}=this.current(),job=this.job;
  return job?.status==='error'&&job.stage===doc?.stage&&job.revision===revision
   &&job.draft_id===this.editingDraft()?.id?job.placement_issue:null;
 }
 async startBuild(omitFrom=null,reviewed=false){
  if(this.startingBuild||this.saving)return;
  const state=this.current(),saved=this.editingDraft();
  if(omitFrom&&(!saved||state.pending||!this.currentPlacementIssue()?.can_omit))return;
  if(!omitFrom&&!reviewed&&this.beforeBuild){
   const resume=()=>this.startBuild(null,true).catch(e=>this.fail(e));
   if(!this.beforeBuild(resume))return;
  }
  if(!saved){this.openSaveAs({build:true});return;}
  this.startingBuild=true;this.render();
  try{
   const draft=state.pending?await this.updateDraft():saved;
   const params={stage:draft.stage,draft_id:draft.id};
   if(omitFrom)params.omit_from=omitFrom;
   this.job=await this.rpc('workflow.start',params);
   this.render();this.poll(this.job.id);
  }finally{this.startingBuild=false;this.render();}
 }
 async install(){
  const job=this.job;if(!job||job.status!=='ready')return;
  const approval=replacementApproval(job.plan);if(!approval)return;
  $('installBuild').disabled=true;
  try{
   this.job=await this.rpc('workflow.install',{id:job.id,approval:job.plan.plan_id,...approval});
   this.render();this.poll(this.job.id);
  }finally{this.render();}
 }
 async poll(id){
  const token=++this.pollToken;
  try{for(;;){
   const job=await this.rpc('workflow.status',{id});if(token!==this.pollToken)return;
   this.job=job;this.render();if(job.status==='ready')this.guide?.event('build-ready');if(job.status==='installed')this.guide?.event('installed');
   if(!active(job)){
    this.note(job.status==='ready'?'Your saved draft is built. Click Build & Install to review and install it.':job.message);
    break;
   }
   await new Promise(r=>setTimeout(r,1000));
  }}catch(e){this.fail(e);}
 }
 render(){
  this.scopeChanged?.();
  const {doc,name,revision,pending}=this.current(),job=this.job,busy=active(job);
  const showing=!!this.showcaseStage&&job?.stage===this.showcaseStage;
  $('keepPainting').textContent=showing?'Close':'Keep painting';
  const issue=this.currentPlacementIssue(), blocked=!!issue&&!pending;
  $('buildDialog').dataset.busy=String(!!busy||!!this.startingBuild);
  $('buildDialog').dataset.error=String(job?.status==='error'&&!this.startingBuild);
  $('workflowStatus').dataset.busy=String(!!busy);
  const currentDraft=!pending&&this.lastDraft?.stage===doc?.stage&&this.lastDraft?.revision===revision?this.lastDraft:null;
  const editingDraft=this.editingDraft();
  $('currentDraftName').textContent=editingDraft?editingDraft.name:'Unnamed draft';
  $('currentDraftName').title=editingDraft?.name||'Save to name this draft';
  $('currentDraftState').textContent=pending?'Unsaved changes':editingDraft?'Saved':'Save to name this draft';
  $('currentDraftState').dataset.unsaved=String(!!pending);
  $('draftDialogCurrent').textContent=!doc?'No track open':editingDraft?editingDraft.name:'Unnamed painting';
  if(pending)$('draftDialogCurrent').textContent+=' · Unsaved changes';
  $('draftScopeLabel').hidden=$('draftCurrent').hidden=!doc;
  if(this.draftRoute)$('draftSearch').placeholder='Drafts for '+this.draftRoute.name;
  else $('draftSearch').placeholder='Draft or route name';
  $('saveAsDraft').hidden=$('deletedDrafts').hidden=!doc;
  $('build').disabled=!doc;
  $('updateDraft').hidden=!editingDraft;$('updateDraft').textContent='Save current draft';
  $('updateDraft').disabled=!!this.saving;
  for(const id of ['saveDraft','quickSave','saveAs','saveAsDraft','saveNamedDraft'])$(id).disabled=!!this.saving||!doc;
  const savingCurrent=this.saving==='current';
  $('saveDraft').dataset.busy=String(savingCurrent);
  $('saveDraft').textContent=savingCurrent?'Saving…':'Save';
  $('saveDraft').title=savingCurrent?'Saving the current draft':editingDraft?'Update “'+editingDraft.name+'” (Ctrl+S)':'Name your first draft (Ctrl+S)';
  $('quickSave').textContent=savingCurrent?'Saving…':editingDraft?'Save':'Save…';
  $('quickSave').title=$('saveDraft').title;
  $('quickSave').dataset.unsaved=String(!!pending);
  const previousGround=doc?.stage.startsWith('lidar-')&&job&&['ready','installed'].includes(job.status)&&
   (job.ground_style==='greece-gravel-v1'||(!job.incremental_paint&&!['wales-fresh-v2','continuous-dirt-v1'].includes(job.ground_style)));
  const matches=!!job&&!previousGround&&!job.requires_rebuild&&(showing||(!pending&&!!revision&&job.revision===revision));
  $('buildInfo').textContent=doc?(editingDraft?'Current draft: '+editingDraft.name+(pending?' · Unsaved changes':''):'Current painting: unnamed draft · Save As will name it before building.') :'';
  $('runBuild').disabled=!!busy||!!this.startingBuild||!!this.saving||!doc||(!doc.stage.startsWith('lidar-')&&!doc.added.length&&!doc.removed.length&&!doc.far_away&&doc.road_texture_width_m==null);
  $('runBuild').hidden=blocked||showing;
  $('findBuildIssue').hidden=!issue||!!this.startingBuild;
  $('buildWithoutIssues').hidden=!blocked||!issue?.can_omit;
  $('buildWithoutIssues').disabled=!!this.startingBuild||!!this.saving;
  $('buildAlternativeNote').hidden=$('buildWithoutIssues').hidden||!!this.startingBuild;
  $('runBuild').textContent=currentDraft?'Build current draft':editingDraft?'Save & build current draft':'Name draft & build';
  $('buildHeadline').textContent=job?.status==='installed'?(matches?'Current painting is installed':'Earlier draft installed'):job?.status==='ready'?(matches?'Current draft ready to install':'Earlier draft ready to install'):({queued:'Getting ready',building:'Building your track',installing:'Installing your track',error:'Build needs attention'})[job?.status]||'Ready to build';
  $('buildLog').textContent=job?.status==='ready'?(matches?'The current painting is built and ready to install.':'The built draft below differs from the current painting. Build the current draft to install it.'):job?.status==='installed'?(matches?'The installed painting matches your current saved draft.':'The installed draft below differs from your current painting. Build the current draft to install it.'):job?.status==='error'?(job.message||'The build could not be completed.'):busy?(job.message||'Please wait…'):'Save your painting and build a driveable track.';
  if(job?.status==='ready'&&job.scenery_audited){
   $('buildLog').textContent=job.baseline_native.toLocaleString()+' original scenery objects converted to shared meshes.';
  }
  if(this.startingBuild&&!busy){
   $('buildHeadline').textContent='Starting build';
   $('buildLog').textContent=pending?'Saving your changes before building…':'Opening the saved draft…';
  }
  $('workflowStatus').hidden=!job;
  $('workflowStatus').textContent=job?({ready:matches?'Current draft ready':'Earlier build ready',installed:matches?'Current painting installed':'Earlier draft installed',error:'Build needs attention',installing:'Installing draft…',building:'Building saved draft…',queued:'Build queued…'}[job.status]||job.status):'';
  if(showing){
   if(job.status==='ready')$('buildHeadline').textContent='Showcase ready to install';
   $('buildInfo').textContent='Showcase · '+job.draft_name;
   if(job.status==='ready')$('buildLog').textContent='Review the files below and close ACR before installing.';
   if(job.status==='installed'){
    $('buildHeadline').textContent='Showcase installed';
    $('buildLog').textContent='Open Quick Drive and choose Local stages → '+job.draft_name+(job.plan.reverse?' (Reverse)':' (Forward)')+'.';
   }
  }
  $('installReview').hidden=!job?.plan;
  if(!job?.plan)return;
  const plan=job.plan;
  $('builtDraft').textContent=job.draft_name;
  if(job.status==='ready'&&plan.previous_metadata){
   const prior=plan.previous_metadata.registration;
   $('builtDraft').textContent+=prior?.state==='installed'?' · Updates “'+prior.title+'”':' · Adds a new stage';
  }
  const omitted=job.omitted_placements||0;
  $('buildSummary').textContent=(job.painted-omitted).toLocaleString()+' painted items  ·  '+sizes(job.bytes)
   +(omitted?'  ·  '+omitted.toLocaleString()+' skipped in this build':'')
   +(plan.loading_photo?.action==='set'?'  ·  Loading photo '+plan.loading_photo.name:'')
   +(plan.loading_photo?.action==='clear'?'  ·  Removes loading photo':'');
  if(!showing&&job.status==='ready'&&job.stage?.startsWith('lidar-')&&job.painted===omitted)
   $('buildSummary').textContent+=' · No painted scenery in this build. Choose Ecosystem and rebuild to fill the route.';
  const dressing=job.stage_dressing;
  if(job.incremental_edit){
   const edit=job.incremental_edit;
   $('buildSummary').textContent+=' · Encoded '+edit.encoded_placements.toLocaleString()
    +' placements · Reused '+edit.reused_cells.toLocaleString()+' scenery groups';
  }
  if(dressing?.settings){
   if(job.incremental_paint)$('buildSummary').textContent+=' · Kept installed dressing and replay cameras';
   const counts=[[dressing.people,'spectators'],[dressing.escapes,'reactions'],[dressing.tapes,'tape spans'],
    [dressing.added_marshals,'extra marshals'],[dressing.signs,'signs']];
   const details=counts.filter(([n])=>n).map(([n,label])=>n.toLocaleString()+' '+label);
   $('buildSummary').textContent+=' · '+(details.join(' · ')||'No suitable space for stage dressing');
   const skipped=Object.values(dressing.skipped||{}).reduce((sum,n)=>sum+n,0);
   if(skipped&&details.length)$('buildSummary').textContent+=' · '+skipped+' sites skipped for clearance';
  }
  $('installDestination').textContent='Track files: '+(plan.physical_destination||plan.destination)+'\nGame folder: '+plan.destination;
  const frag=document.createDocumentFragment();
  for(const [action,files] of Object.entries(plan.actions))for(const [file,record] of Object.entries(files)){
   const tr=document.createElement('tr');for(const text of [action==='remove'?'Replace':'Install',file,sizes(record.bytes)]){const td=document.createElement('td');td.textContent=text;tr.append(td);}frag.append(tr);
  }
  $('installFiles').replaceChildren(frag);
  $('installConsent').textContent=job.status==='installed'?(matches?'This installed build matches your current saved painting.':'This is an earlier installed build. Your current painting is unchanged.'):'Close ACR first. Installing applies the built draft shown above; the previous build is kept for rollback.';
  if((plan.kind==='contour-lidar-stage/1'||doc?.stage.startsWith('lidar-'))&&job.status!=='installed')
   $('installConsent').textContent='Close ACR first. This applies the stage and menu changes in this build.';
  if(showing&&job.status==='installed')$('installConsent').textContent='Your editor draft is unchanged.';
  if(omitted)$('installConsent').textContent+=' Skipped items are still in your saved draft.';
  $('installPlan').textContent='Plan '+plan.plan_id+' · '+(plan.menu_tables_changed?plan.menu_tables_changed+' menu tables update.':'No menu tables change.')+' Clicking Install approves the file changes listed above.';
  const v=plan.stage_version;
  if(plan.protected_parent)$('installPlan').textContent+=' Protected drive '+plan.title+' · Current '+plan.protected_parent.content.slice(0,12)+' · Replacement requires the current ID.';
  if(v)$('installPlan').textContent+=' '+v.route.stage+' · '+(v.route.reverse?'Reverse':'Forward')+' · Build '+v.content.slice(0,12)+' · '+(v.camber?v.edit_count+' camber edits · '+v.camber.slice(0,12):'No camber profile');
  if(plan.replaced_camber_count&&job.status!=='installed')
   $('installConsent').textContent+=' The draft replaces all '+plan.replaced_camber_count+' previously installed camber edits.';
  if(v?.writers?.forest_pavement)$('installPlan').textContent+=' · Forest Pavement';
  else if(['hafren-gravel-v1','hafren-gravel-v2','hafren-gravel-v3','hafren-gravel-v4'].includes(v?.inputs?.surface_profile))$('installPlan').textContent+=' · Forest Gravel';
  else if(v?.inputs?.surface_trial==='gravel-study-12')$('installPlan').textContent+=' · Elatia Blend 1.0';
  if(previousGround){
   $('buildHeadline').textContent='Rebuild to update the ground';
   $('buildLog').textContent='Build the saved draft again to apply the new ground materials. Your scenery and road width stay the same.';
  }
  if(job.requires_rebuild){
   $('buildHeadline').textContent='Rebuild this draft';
   $('buildLog').textContent='This build used an earlier version of Contour. Build the saved draft again before installing.';
  }
  $('installError').hidden=!job.install_error;$('installError').textContent=job.install_error||'';
  $('installBuild').disabled=previousGround||!!job.requires_rebuild||job.status!=='ready';$('installBuild').textContent=job.status==='installed'?'Installed':Object.keys(plan.actions.remove).some(name=>name.includes('ContourPaintLidar'))?'Update installed stage':'Install this draft';
  if(plan.protected_parent&&job.status==='ready'){
   if(!matches||job.draft_id!==this.editingDraft()?.id){
    $('installBuild').disabled=true;
    $('installConsent').textContent='Choose Maintain original in Drafts and build its latest save before installing.';
   }else $('installConsent').textContent='Close ACR. Review the replacement and type the current build ID to install.';
  }
  if(job.status==='ready'&&plan.previous_metadata?.registration?.state==='installed'&&!$('installBuild').disabled)
   $('installConsent').textContent+=' Only the active build is kept. Recover published versions from GitHub Releases under Project, or rebuild a saved draft.';
  if(job.status==='ready'&&plan.daily_refresh){
   if(plan.daily_refresh.sha256){
    $('installConsent').textContent+=' Contour will ask ACR Daily to refresh its lists after installation. Keep the game closed until it finishes.';
    if(!$('installBuild').disabled)$('installBuild').textContent='Install & refresh ACR Daily';
   }else $('installConsent').textContent+=' Open ACR Daily after installation to refresh its stage list.';
  }
  if(job.status==='installed'){
   if(job.receipt?.daily_notice)$('buildLog').textContent+=' '+job.receipt.daily_notice;
   const cleanup=job.receipt?.cleanup;
   if(cleanup?.bytes)$('installConsent').textContent+=' Cleared '+sizes(cleanup.bytes)+' from older builds and temporary backups.';
   if(cleanup?.skipped)$('installConsent').textContent+=' Contour kept older builds it could not verify.';
   if(job.receipt?.cleanup_error)$('installConsent').textContent+=' Cleanup was incomplete. '+job.receipt.cleanup_error;
  }
 }
}
