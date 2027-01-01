import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const ids=['releaseStage','releaseNotice','releaseDialog','recoverPublished','getRelease','browseReleases',
 'saveDraft','quickSave','saveAs','saveAsDraft','drafts','saveNamedDraft','draftName','build','keepPainting','workflowStatus','runBuild',
 'installBuild','findBuildIssue','buildWithoutIssues','buildAlternativeNote','reveal','draftNotice','saveAsNotice','buildLog','draftDialog','saveAsDialog','buildDialog','draftList','updateDraft',
 'buildInfo','buildHeadline','installReview','currentDraftName','currentDraftState','draftDialogCurrent','deletedDrafts','deletedDraftList',
 'draftSearch','draftScope','draftScopeLabel','draftCount','draftMore','draftBody','draftCurrent'];
const elements=new Map(ids.map(id=>[id,{value:'',open:false,disabled:false,textContent:'',hidden:false,dataset:{},
 addEventListener(){},focus(){},select(){},showModal(){this.open=true},close(){this.open=false},replaceChildren(){}}]));
globalThis.document={getElementById:id=>elements.get(id),createDocumentFragment:()=>({append(){}}),createElement:()=>({})};
const storage=new Map();globalThis.localStorage={getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)};
const code=await readFile(new URL('./ui/workflow_ui.js',import.meta.url),'utf8');
const {WorkflowUI,replacementApproval,matchingDrafts}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const lockedPlan={title:'Trial',protected_parent:{content:'a'.repeat(64),edit_count:2},stage_version:{content:'b'.repeat(64),edit_count:3}};
assert.deepEqual(replacementApproval({}),{});
globalThis.prompt=()=>null;
assert.equal(replacementApproval(lockedPlan),null);
globalThis.alert=()=>{};globalThis.prompt=()=>'b'.repeat(12);
assert.equal(replacementApproval(lockedPlan),null);
globalThis.prompt=()=>'a'.repeat(12);
assert.deepEqual(replacementApproval(lockedPlan),{replace_content:'a'.repeat(12)});
delete globalThis.alert;delete globalThis.prompt;
const {draftUpdateBody}=await import('./ui/draft_save.js');
const largeRequest={jsonrpc:'2.0',id:'save',method:'draft.replace',params:{id:'draft',expected_revision:'before',
 expected_draft_revision:'before',project:{stage:'lidar-test',added:Array.from({length:16001},(_,i)=>({id:`p-${i}`,x:i/2})),
 removed:['gone'],loading_photo:{name:'Pánuco\n\"photo\"'}}}};
assert.deepEqual(JSON.parse(await (await draftUpdateBody(largeRequest)).text()),largeRequest);
const emptyRequest={...largeRequest,params:{...largeRequest.params,project:{stage:'lidar-test',added:[],removed:[]}}};
assert.deepEqual(JSON.parse(await (await draftUpdateBody(emptyRequest)).text()),emptyRequest);
let state={doc:{stage:'lidar-test',added:[],removed:[]},name:'Sample',revision:'new',pending:false};
let calls=[];
const named={id:'draft',stage:'lidar-test',name:'taking the reigns',revision:'new',painted:5};
const ui=new WorkflowUI({current:()=>state,note(){},restore:async()=>{},
 checkpoint:async (name,replace)=>{calls.push(['checkpoint',name,replace]);return {draft:named}},
 rpc:async (method,params)=>{calls.push([method,params]);if(method==='workflow.list')return [{id:'old',status:'installed',revision:'old',draft_name:'Earlier'}];if(method==='draft.list')return [named];if(method==='workflow.start')return {id:'newjob',status:'queued'};return {}}});
ui.poll=()=>{};
await ui.stageLoaded('lidar-test');
assert.equal(elements.get('buildInfo').textContent,'Current draft: taking the reigns');
assert.equal(elements.get('currentDraftName').textContent,'taking the reigns');
assert.equal(elements.get('buildHeadline').textContent,'Earlier draft installed');
assert.match(elements.get('buildLog').textContent,/differs from your current painting/);
await ui.startBuild();
for(const status of ['queued','building','installing']){
 ui.job={status};ui.render();
 assert.equal(elements.get('buildDialog').dataset.busy,'true');
 assert.equal(elements.get('workflowStatus').dataset.busy,'true');
}
for(const status of ['ready','installed','error']){
 ui.job={status};ui.render();
 assert.equal(elements.get('buildDialog').dataset.busy,'false');
 assert.equal(elements.get('workflowStatus').dataset.busy,'false');
}
assert.equal(calls.filter(x=>x[0]==='checkpoint').length,0);
assert.equal(calls.find(x=>x[0]==='workflow.start')[1].draft_id,'draft');
state={...state,pending:true};ui.job={status:'installed',revision:'new',ground_style:'wales-fresh-v2'};ui.render();
assert.equal(elements.get('buildHeadline').textContent,'Earlier draft installed');
assert.match(elements.get('buildInfo').textContent,/unsaved changes/i);
assert.equal(elements.get('currentDraftName').textContent,'taking the reigns');
assert.equal(elements.get('currentDraftState').textContent,'Unsaved changes');
state={...state,pending:false};ui.render();
assert.equal(elements.get('buildHeadline').textContent,'Current painting is installed');
const duplicate={...named,id:'other',name:'Another name'};
ui.lastDraft=null;ui.rpc=async method=>method==='draft.list'?[duplicate,named]:[];
await ui.stageLoaded('lidar-test');
assert.equal(elements.get('currentDraftName').textContent,'Unnamed draft');
storage.set('contour.currentDraft.lidar-test',JSON.stringify({id:named.id,revision:named.revision}));
await ui.stageLoaded('lidar-test');
assert.equal(elements.get('currentDraftName').textContent,'taking the reigns');
ui.draftList=async()=>{};
await ui.updateDraft();
assert.equal(calls.at(-1)[0],'checkpoint');
assert.equal(calls.at(-1)[2].id,named.id);
// Save and Ctrl+S update the active identity; Save As is the creation path.
let savedCount=0,createdCount=0,buildCount=0,sequence=0,failSave=false,saveGate;
const stored=new Map([[named.id,named]]);
ui.checkpoint=async (name,replace)=>{
 if(saveGate)await saveGate;
 if(failSave)throw Error('REVISION_CONFLICT');
 if(replace)savedCount++;else createdCount++;
 const draft={...(replace||{}),id:replace?.id||'copy-'+(++sequence),stage:state.doc.stage,
  name:replace?.name||name,revision:'revision-'+(++sequence),painted:state.doc.added.length};
 stored.set(draft.id,draft);state={...state,revision:draft.revision,pending:false};return {draft};
};
ui.rpc=async(method,params)=>{
 if(method==='workflow.list')return [];
 if(method==='draft.list')return [...stored.values()].filter(d=>d.stage===params.stage);
 if(method==='workflow.start'){buildCount++;return {id:'job',status:'queued'}}
 return {};
};
state={...state,pending:true};
const button=elements.get('saveDraft');
assert.equal(elements.get('quickSave').disabled,button.disabled);
assert.equal(elements.get('quickSave').title,button.title);
let releaseSave;
saveGate=new Promise(resolve=>{releaseSave=resolve;});
const saving=button.onclick();
assert.equal(button.disabled,true);
assert.equal(button.dataset.busy,'true');
assert.equal(button.textContent,'Saving…');
await button.onclick();
releaseSave();await saving;saveGate=null;
assert.equal(savedCount,1);assert.equal(createdCount,0);assert.equal(ui.lastDraft.id,named.id);
assert.equal(button.disabled,false);assert.equal(button.textContent,'Save');
assert.equal(button.dataset.busy,'false');
assert.equal(elements.get('currentDraftState').textContent,'Saved');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const shortcut=shiftKey=>({ctrlKey:true,key:'s',shiftKey,preventDefault(){this.prevented=true}});
await ui.saveCurrent();assert.equal(savedCount,1);
state={...state,pending:true};
const key=shortcut(false);ui.handleSaveShortcut(key);await tick();
assert.equal(key.prevented,true);assert.equal(savedCount,2);assert.equal(createdCount,0);
const beforeCopy=structuredClone(stored.get(named.id));
elements.get('saveAs').onclick();assert.equal(elements.get('saveAsDialog').open,true);
assert.equal(elements.get('draftName').value,named.name+' copy');
elements.get('draftName').value='Wild roadside';
const copying=elements.get('saveNamedDraft').onclick();
assert.equal(button.textContent,'Save');await copying;
assert.equal(createdCount,1);assert.equal(ui.lastDraft.name,'Wild roadside');
assert.notEqual(ui.lastDraft.id,named.id);assert.deepEqual(stored.get(named.id),beforeCopy);
assert.equal(elements.get('saveAsDialog').open,false);
ui.handleSaveShortcut(shortcut(true));await tick();
assert.equal(elements.get('saveAsDialog').open,true);elements.get('saveAsDialog').close();
assert.equal(createdCount,1);
await assert.rejects(ui.saveDraft('  '),/Give this draft a name/);
assert.equal(createdCount,1);

// Save failure keeps unsaved work and the selected draft; builds save that same draft.
failSave=true;state={...state,pending:true};const selected=ui.lastDraft.id;
await assert.rejects(ui.saveCurrent(),/REVISION_CONFLICT/);
assert.equal(ui.lastDraft.id,selected);assert.equal(state.pending,true);
assert.equal(elements.get('currentDraftState').textContent,'Unsaved changes');
assert.equal(elements.get('saveDraft').disabled,false);
assert.equal(elements.get('quickSave').disabled,false);
assert.equal(elements.get('quickSave').dataset.unsaved,'true');failSave=false;
assert.equal(button.textContent,'Save');assert.equal(button.dataset.busy,'false');
await ui.startBuild();assert.equal(buildCount,1);assert.equal(createdCount,1);
assert.equal(ui.lastDraft.id,selected);

// A new route cannot overwrite the previous route's draft. Naming precedes its first build.
state={...state,doc:{...state.doc,stage:'lidar-other'},name:'Another route',revision:'unnamed',pending:true};
await ui.stageLoaded('lidar-other');assert.equal(ui.lastDraft,null);
assert.equal(elements.get('currentDraftName').textContent,'Unnamed draft');
await ui.saveCurrent();assert.equal(elements.get('saveAsDialog').open,true);
elements.get('saveAsDialog').close();assert.equal(createdCount,1);
await ui.startBuild();assert.equal(buildCount,1);assert.equal(createdCount,1);
elements.get('saveAsDialog').close();
// Cancelling a name-and-build request must not affect a later ordinary Save As.
ui.openSaveAs();elements.get('draftName').value='New painting';await ui.submitSaveAs();
assert.equal(buildCount,1);assert.equal(createdCount,2);
state={...state,revision:'unmatched'};ui.lastDraft=null;
let resume,checks=0;
ui.beforeBuild=proceed=>{checks++;resume=proceed;return false;};
await ui.startBuild();
assert.equal(elements.get('saveAsDialog').open,false);
assert.equal(buildCount,1);assert.equal(createdCount,2);
await resume();
assert.equal(elements.get('saveAsDialog').open,true);
elements.get('draftName').value='First built painting';await ui.submitSaveAs();
assert.equal(buildCount,2);assert.equal(createdCount,3);
assert.equal(checks,1);ui.beforeBuild=null;

// Duplicate content remains ambiguous without an explicitly remembered draft identity.
stored.set('duplicate',{...ui.lastDraft,id:'duplicate',name:'Other name'});
ui.lastDraft=null;storage.clear();await ui.stageLoaded('lidar-other');assert.equal(ui.lastDraft,null);
const choice=stored.get('duplicate');
storage.set('contour.currentDraft.lidar-other',JSON.stringify({id:choice.id,revision:choice.revision}));
await ui.stageLoaded('lidar-other');assert.equal(ui.lastDraft.id,choice.id);

// Repeated Save while one request is pending cannot issue another write.
const checkpoint=ui.checkpoint;let release;
ui.checkpoint=async(...args)=>{await new Promise(resolve=>{release=resolve});return checkpoint(...args)};
state={...state,pending:true};
const pendingSave=ui.saveCurrent();await ui.saveCurrent();assert.equal(elements.get('saveDraft').disabled,true);
const beforePending=savedCount;release();await pendingSave;assert.equal(savedCount,beforePending+1);

const html=await readFile(new URL('./ui/index.html',import.meta.url),'utf8');
assert.doesNotMatch(html,/currentRoute|route-choice/);
const actions=html.match(/<div class="start-actions">([\s\S]*?)<\/div>/)[1];
assert.deepEqual([...actions.matchAll(/<button id="([^"]+)"/g)].map(m=>m[1]),['startNew','startDrafts','browseAssets']);
assert.match(html,/<select id="stage" hidden/);
assert.match(html,/<button id="saveDraft"[^>]*>Save<\/button>/);
assert.match(html,/<button id="saveAs"[^>]*>Save As…<\/button>/);
assert.doesNotMatch(html,/id="buildDraftName"/);
console.log('Save, Save As, shortcuts, draft identity, build flow, conflicts and route switching passed.');

// Drafts from another route open directly, and cancellation leaves the painting intact.
const makeNode=()=>({children:[],classList:{add(){}},setAttribute(){},append(...nodes){this.children.push(...nodes)},replaceChildren(...nodes){this.children=nodes}});
document.createDocumentFragment=makeNode;document.createElement=makeNode;
for(const id of ['draftList','deletedDraftList'])Object.assign(elements.get(id),makeNode());
const target={id:'far-draft',stage:'lidar-far',route:'Other route',name:'Far painting',revision:'far',painted:1,removed:0,created_at:'2026-01-01T00:00:00Z'};
state={doc:{stage:'lidar-other',added:[],removed:[]},name:'Current',revision:'here',pending:true};
let allowed=false,restored=0;
ui.openStage=async key=>{if(!allowed)return false;state={...state,doc:{...state.doc,stage:key},pending:false};return true};
ui.restore=async id=>{assert.equal(id,target.id);assert.equal(state.doc.stage,target.stage);restored++;return {draft:target}};
let finishDraftLoad;
const slowDrafts=new Promise(resolve=>{finishDraftLoad=resolve;});
const requests=[];
ui.rpc=async(method,p)=>{requests.push([method,p]);return method==='draft.browse'?slowDrafts:[]};
delete ui.draftList;
const draftNotice=elements.get('draftNotice'),draftDialog=elements.get('draftDialog');
const openDrafts=elements.get('drafts').onclick;
const loadingDrafts=openDrafts();
await tick();
assert.equal(draftDialog.open,true);
assert.equal(draftNotice.dataset.busy,'true');
assert.equal(draftNotice.textContent,'Loading saved drafts…');
assert.equal(elements.get('draftList').children.length,0);
finishDraftLoad([target]);await loadingDrafts;
assert.deepEqual(requests,[['draft.browse',{include_official:true}]]);
assert.equal(draftNotice.dataset.busy,'false');
assert.equal(draftNotice.textContent,'');
assert.equal(elements.get('draftCount').textContent,'1 draft');
let card=elements.get('draftList').children[0].children[0];
assert.equal(card.children[0].children[0].textContent,'Far painting');
assert.match(card.children[0].children[1].textContent,/^Other route/);
assert.equal(card.children[3].hidden,true);
await card.children[2].onclick();assert.equal(restored,0);assert.equal(state.doc.stage,'lidar-other');
allowed=true;await card.children[2].onclick();assert.equal(restored,1);assert.equal(ui.lastDraft.id,target.id);
let failEarlierLoad,finishLatestLoad;
ui.rpc=()=>new Promise((resolve,reject)=>{failEarlierLoad=reject;});
const earlierLoad=openDrafts();
draftDialog.close();
ui.rpc=method=>method==='draft.browse'?new Promise(resolve=>{finishLatestLoad=resolve;}):[];
const latestLoad=openDrafts();
failEarlierLoad(Error('Earlier request failed'));await earlierLoad;
assert.equal(draftNotice.dataset.busy,'true');
assert.equal(draftNotice.textContent,'Loading saved drafts…');
finishLatestLoad([]);await latestLoad;
assert.equal(draftNotice.dataset.busy,'false');
assert.match(draftNotice.textContent,/^No saved drafts yet/);
draftDialog.close();
ui.rpc=async()=>{throw Error('Workspace unavailable');};
await openDrafts();
assert.equal(draftNotice.dataset.busy,'false');
assert.equal(draftNotice.textContent,'Could not load saved drafts. Workspace unavailable');
draftDialog.close();
const captions=[
 {name:'Éperon – Dawn',route:'Pánuco',stage:'ridge'},
 {name:'Rain',route:'Pánuco',stage:'ridge'},
 {name:'Panuco night',route:'Valley',stage:'valley'}
];
assert.deepEqual(matchingDrafts(captions,'panuco EPERON',null),[captions[0]]);
assert.deepEqual(matchingDrafts(captions,'PÁNUCO','valley'),[captions[2]]);
assert.deepEqual(matchingDrafts(captions,'Éperon, dawn!',null),[captions[0]]);
assert.deepEqual(matchingDrafts(captions,'Panuco ?', 'ridge'),captions.slice(0,2));
assert.deepEqual(matchingDrafts(captions,'missing',null),[]);
console.log('Global draft listing, name and route search, cross-route opening and cancellation passed.');

// Protected showcase drafts appear first and lead to a separate editable copy.
const official={...target,id:'official',stage:'lidar-official',name:'El Habal – La Noria',route:'El Habal – La Noria',official:true,showcase:'hafren',installed:true};
let chosenShowcase;
ui.showShowcase=async id=>{chosenShowcase=id;};
ui.rpc=async(method,p)=>{
 assert.equal(method,'draft.browse');
 assert.deepEqual(p,{include_official:true});
 return [target,official];
};
await openDrafts();
const officialCard=elements.get('draftList').children[0].children[0];
assert.equal(officialCard.className,'draft-card showcase-draft');
assert.equal(officialCard.children[0].children[0].textContent,official.name);
assert.match(officialCard.children[0].children[1].textContent,/Official showcase · Installed · Edit a copy/);
assert.match(officialCard.children[0].children[2].textContent,/separate stage/);
assert.equal(officialCard.children.length,2);
await officialCard.children[1].onclick();assert.equal(chosenShowcase,'hafren');
{
 const oldOpen=ui.openStage,requests=[];
 ui.openStage=async (...args)=>{requests.push(args);return false};
 ui.renderDraftList([{...target,drive_baseline:'original'}],target.stage);
 const card=elements.get('draftList').children[0].children[0];
 assert.equal(card.children[2].textContent,'Edit a copy');
 await card.children[2].onclick();
 assert.equal(requests[0][2].maintain,false);
 assert.equal(requests[0][2].revision,target.revision);
 const oldConfirm=globalThis.confirm;
 globalThis.confirm=()=>true;
 await card.children[1].onclick();
 assert.equal(requests[1][2].maintain,true);
 globalThis.confirm=oldConfirm;ui.openStage=oldOpen;
}
ui.renderDraftList([{...official,installed:false}],target.stage);
assert.match(elements.get('draftList').children[0].children[0].children[0].children[1].textContent,/Not installed/);
ui.renderDraftList([{...official,installed:null}],target.stage);
assert.doesNotMatch(elements.get('draftList').children[0].children[0].children[0].children[1].textContent,/Not installed|· Installed/);
draftDialog.close();

// Deletion remains visible through the move and list refresh, including failures.
globalThis.confirm=()=>true;
localStorage.removeItem=k=>storage.delete(k);
state={doc:{stage:target.stage,added:[],removed:[]},name:'Current',revision:'far',pending:false};
ui.lastDraft=target;
ui.renderDraftList([target],target.stage);
card=elements.get('draftList').children[0].children[0];
let finishDelete,finishRefresh,trashCalls=0;
ui.rpc=(method)=>{
 if(method==='draft.trash'){trashCalls++;return new Promise(resolve=>{finishDelete=resolve;});}
 if(method==='draft.browse')return new Promise(resolve=>{finishRefresh=resolve;});
 return [];
};
const deleting=card.children[4].onclick();
assert.equal(draftNotice.dataset.busy,'true');
assert.equal(draftNotice.textContent,'Deleting “Far painting”…');
assert.equal(card.children[4].textContent,'Deleting…');
assert.ok(card.children.slice(1).every(button=>button.disabled));
await card.children[4].onclick();assert.equal(trashCalls,1);
finishDelete();await tick();
assert.equal(draftNotice.textContent,'Deleting “Far painting”…');
assert.equal(draftNotice.dataset.busy,'true');
finishRefresh([]);await deleting;
assert.equal(draftNotice.dataset.busy,'false');
assert.equal(draftNotice.textContent,'“Far painting” moved to Deleted drafts.');
assert.equal(ui.lastDraft,null);
ui.renderDraftList([target],target.stage);
card=elements.get('draftList').children[0].children[0];
ui.rpc=async method=>{if(method==='draft.trash')throw Error('Disk unavailable');return [];};
await card.children[4].onclick();
assert.equal(draftNotice.dataset.busy,'false');
assert.match(draftNotice.textContent,/Could not delete “Far painting”.*Disk unavailable/);
assert.equal(card.children[4].disabled,false);
ui.rpc=async method=>{if(method==='draft.browse')throw Error('Workspace unavailable');return [];};
await card.children[4].onclick();
assert.match(draftNotice.textContent,/Draft moved to Deleted drafts, but the list could not refresh/);
assert.equal(draftNotice.dataset.busy,'false');
console.log('Draft deletion progress, completion and failure feedback passed.');

// Permanent deletion requires confirmation and targets one recovery entry.
ui.renderDeletedDrafts([target],target.stage);
let deletedCard=elements.get('deletedDraftList').children[0].children[0];
assert.match(deletedCard.children[0].children[1].textContent,/Created .* · 1 painted · 0 removed/);
let confirmedText,finishPermanent,permanentCalls=0;
globalThis.confirm=message=>{confirmedText=message;return false;};
ui.rpc=async()=>{permanentCalls++;};
await deletedCard.children[2].onclick();
assert.match(confirmedText,/cannot be undone/i);assert.equal(permanentCalls,0);
globalThis.confirm=()=>true;
ui.rpc=(method,params)=>{
 if(method==='draft.delete_trashed'){
  permanentCalls++;assert.deepEqual(params,{stage:target.stage,id:target.id});
  return new Promise(resolve=>{finishPermanent=resolve;});
 }
 return [];
};
const permanentlyDeleting=deletedCard.children[2].onclick();
assert.equal(deletedCard.children[1].disabled,true);
assert.equal(deletedCard.children[2].textContent,'Deleting…');
assert.equal(draftNotice.dataset.busy,'true');
await deletedCard.children[2].onclick();assert.equal(permanentCalls,1);
finishPermanent();await permanentlyDeleting;
assert.equal(draftNotice.textContent,'“Far painting” permanently deleted.');
assert.equal(draftNotice.dataset.busy,'false');
ui.renderDeletedDrafts([target],target.stage);
deletedCard=elements.get('deletedDraftList').children[0].children[0];
ui.rpc=async()=>{throw Error('Disk unavailable');};
await deletedCard.children[2].onclick();
assert.match(draftNotice.textContent,/Could not permanently delete .*Disk unavailable/);
assert.equal(deletedCard.children[2].disabled,false);
ui.rpc=async method=>{if(method==='draft.browse')throw Error('Workspace unavailable');return [];};
await deletedCard.children[2].onclick();
assert.match(draftNotice.textContent,/Draft permanently deleted, but the list could not refresh/);
assert.equal(deletedCard.children[2].disabled,true);
console.log('Permanent recovery deletion confirmation, progress and errors passed.');

// A slow or failed recovery request must never hold up the saved painting list.
const details=elements.get('deletedDrafts'),deletedList=elements.get('deletedDraftList');
assert.match(html,/<details id="deletedDrafts">/);
let completeOldTrash;
ui.rpc=async(method,p)=>{
 if(method==='draft.browse')return [target,{...target,name:'Newer',created_at:'2026-02-01T00:00:00Z'}];
 assert.equal(method,'draft.trashed');assert.equal(p.stage,target.stage);
 return new Promise(resolve=>{completeOldTrash=resolve;});
};
details.open=true;
await openDrafts();
assert.equal(elements.get('draftCount').textContent,'2 drafts');
assert.equal(elements.get('draftList').children[0].children[0].children[0].children[0].textContent,'Newer');
assert.equal(deletedList.textContent,'Loading deleted drafts…');
details.open=false;await details.ontoggle();
ui.rpc=async()=>{throw Error('Unreadable recovery file');};
details.open=true;await details.ontoggle();
assert.equal(deletedList.textContent,'Could not load deleted drafts. Unreadable recovery file');
assert.equal(elements.get('draftCount').textContent,'2 drafts');
let untrashed=false;
ui.rpc=async(method,p)=>{
 if(method==='draft.untrash'){assert.deepEqual(p,{stage:target.stage,id:target.id});untrashed=true;return;}
 if(method==='draft.trashed')return untrashed?[]:[target];
 assert.equal(method,'draft.browse');return [target];
};
await details.ontoggle();
completeOldTrash([]);await tick();
const recovery=deletedList.children[0].children[0];
assert.equal(recovery.children[0].children[0].textContent,target.name);
await recovery.children[1].onclick();
assert.equal(untrashed,true);
assert.equal(deletedList.children[0].children[0].textContent,'No deleted drafts.');
draftDialog.close();
console.log('Lazy recovery listing, independent failures, refresh and stale replies passed.');

for(const id of ['builtDraft','buildSummary','installDestination','installFiles','installConsent','installPlan','installError']){
 elements.set(id,makeNode());
}
ui.job={status:'ready',revision:state.revision,draft_name:'Hafren',painted:528150,bytes:1700000000,
 stage_dressing:{settings:{density:'auto'},people:120,escapes:4,tapes:44,added_marshals:3,signs:6},
 ground_style:'experimental-greece-gravel',plan:{plan_id:'sample',destination:'fixture',actions:{install:{},remove:{
  'pakchunk99-ContourPaintLidarce2016dc5ff2_88_P.ucas':{bytes:1700000000}}}}};
ui.render();
assert.equal(elements.get('installBuild').disabled,true);
ui.job.incremental_paint=true;
ui.job.incremental_edit={encoded_placements:25,reused_cells:320};
ui.render();
assert.match(elements.get('buildSummary').textContent,/120 spectators .* 4 reactions .* 44 tape spans/);
assert.match(elements.get('buildSummary').textContent,/Encoded 25 placements .* Reused 320 scenery groups/);
assert.match(elements.get('buildSummary').textContent,/Kept installed dressing and replay cameras/);
delete ui.job.incremental_edit;
assert.equal(elements.get('installBuild').disabled,false);
assert.equal(elements.get('installBuild').textContent,'Update installed stage');
const review=ui.job;
ui.job={...review,plan:{...review.plan,previous_metadata:{registration:{state:'installed'}}}};
ui.render();
assert.match(elements.get('installConsent').textContent,/Only the active build.*GitHub Releases/);
assert.doesNotMatch(elements.get('installConsent').textContent,/rolled back|kept for rollback/);
ui.job={...review,plan:{...review.plan,daily_refresh:{sha256:'reviewed'}}};
ui.render();
assert.equal(elements.get('installBuild').textContent,'Install & refresh ACR Daily');
assert.match(elements.get('installConsent').textContent,/ACR Daily/);
ui.job={...ui.job,status:'installed',receipt:{daily_notice:'ACR Daily lists this stage.'}};
ui.render();
assert.match(elements.get('buildLog').textContent,/ACR Daily lists this stage/);
assert.equal(elements.get('installBuild').disabled,true);
ui.job={...review,status:'installed',receipt:{cleanup:{builds:1,bytes:3200000000,skipped:1}}};
ui.render();
assert.match(elements.get('installConsent').textContent,/Cleared 3.20 GB.*kept older builds/);
ui.job.receipt={cleanup_error:'File in use.'};
ui.render();
assert.match(elements.get('installConsent').textContent,/Cleanup was incomplete. File in use/);
ui.job=review;
for(const incremental_paint of [false,true]){
 for(const ground_style of ['greece-gravel-v1','continuous-dirt-v1','wales-fresh-v2']){
  ui.job={...ui.job,ground_style,incremental_paint};
  ui.render();
  assert.equal(elements.get('installBuild').disabled,ground_style==='greece-gravel-v1');
  if(ground_style==='greece-gravel-v1')assert.match(elements.get('buildHeadline').textContent,/Rebuild/);
 }
}

state={...state,doc:{stage:target.stage,added:[],removed:[]},revision:target.revision,pending:false};
ui.lastDraft=target;
const issue={id:'blocked-1',asset_name:'Boxthorn',x:14,y:25,station_m:310,can_omit:true};
ui.job={id:'failed-build',stage:target.stage,draft_id:target.id,revision:target.revision,status:'error',placement_issue:issue};
ui.render();
assert.equal(elements.get('runBuild').hidden,true);
assert.equal(elements.get('findBuildIssue').hidden,false);
assert.equal(elements.get('buildWithoutIssues').hidden,false);
ui.showPlacement=placement=>assert.equal(placement,issue);
elements.get('buildDialog').showModal();
elements.get('findBuildIssue').onclick();
assert.equal(elements.get('buildDialog').open,false);
ui.rpc=async (method,params)=>{
 assert.equal(method,'workflow.start');
 assert.deepEqual(params,{stage:target.stage,draft_id:target.id,omit_from:'failed-build'});
 assert.equal(elements.get('buildHeadline').textContent,'Starting build');
 return {id:'retry',status:'queued'};
};
await elements.get('buildWithoutIssues').onclick();
assert.equal(elements.get('buildWithoutIssues').hidden,true);
assert.equal(elements.get('buildHeadline').textContent,'Getting ready');

const showcase={stage:'lidar-official',id:'collection',revision:'preset'};
const ready={id:'background',stage:showcase.stage,draft_id:showcase.id,revision:'preset',draft_name:'Ridge',
 status:'ready',painted:500,bytes:123456,writers:{world:4},ground_style:'continuous-dirt-v1',
 plan:{plan_id:'reviewed',reverse:true,actions:{install:{},remove:{}}}};
state={...state,pending:true};
const before=structuredClone(state);
ui.rpc=async(method,params)=>{
 assert.equal(method,'workflow.list');assert.equal(params.stage,showcase.stage);
 return [ready];
};
await ui.buildShowcase(showcase);
assert.equal(elements.get('installBuild').disabled,false);
assert.equal(elements.get('runBuild').hidden,true);
assert.equal(elements.get('buildHeadline').textContent,'Showcase ready to install');
ui.job={...ready,requires_rebuild:true};ui.render();
assert.equal(elements.get('installBuild').disabled,true);
ui.job={...ready,status:'installed'};ui.render();
assert.match(elements.get('buildLog').textContent,/Quick Drive.*Ridge .*Reverse/);
assert.deepEqual(state,before);
state={doc:null,pending:false};
ui.render();
assert.equal(elements.get('draftDialogCurrent').textContent,'No track open');
for(const id of ['saveDraft','saveAs','build'])assert.equal(elements.get(id).disabled,true);
for(const id of ['saveAsDraft','deletedDrafts'])assert.equal(elements.get(id).hidden,true);
ui.rpc=async(method,params)=>{
 if(method==='workflow.list')return [];
 assert.equal(method,'workflow.start');assert.deepEqual(params,{stage:showcase.stage,draft_id:showcase.id});
 return {...ready,status:'queued',plan:null};
};
await ui.buildShowcase(showcase);
assert.equal(elements.get('runBuild').hidden,true);
assert.equal(elements.get('buildHeadline').textContent,'Getting ready');
console.log('Showcase review, pending edits, reverse label and first run passed.');
elements.get('recoverPublished').onclick();
assert.equal(elements.get('releaseDialog').open,true);
elements.get('releaseStage').value='panuco';
ui.rpc=async(method,params)=>{
 assert.equal(method,'releases.download');
 assert.deepEqual(params,{key:'panuco'});
 assert.equal(elements.get('getRelease').disabled,true);
 return {path:'Panuco-Forward-R2.zip'};
};
await elements.get('getRelease').onclick();
assert.match(elements.get('releaseNotice').textContent,/Verified ZIP ready.*Panuco/);
ui.rpc=async()=>{throw Error('Offline');};
await elements.get('getRelease').onclick();
assert.equal(elements.get('releaseNotice').textContent,'Offline');
assert.equal(elements.get('getRelease').disabled,false);
