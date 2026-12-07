import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const ids=['saveDraft','drafts','saveNamedDraft','draftName','build','keepPainting','workflowStatus','runBuild',
 'installBuild','reveal','draftNotice','buildLog','draftDialog','buildDialog','buildDraftName','draftList','updateDraft',
 'buildInfo','buildHeadline','installReview','currentDraftName','deletedDraftList'];
const elements=new Map(ids.map(id=>[id,{value:'',open:false,disabled:false,textContent:'',hidden:false,
 addEventListener(){},focus(){},showModal(){this.open=true},close(){this.open=false},replaceChildren(){}}]));
globalThis.document={getElementById:id=>elements.get(id),createDocumentFragment:()=>({append(){}}),createElement:()=>({})};
const storage=new Map();globalThis.localStorage={getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)};
const code=await readFile(new URL('./ui/workflow_ui.js',import.meta.url),'utf8');
const {WorkflowUI}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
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
assert.equal(calls.filter(x=>x[0]==='checkpoint').length,0);
assert.equal(calls.find(x=>x[0]==='workflow.start')[1].draft_id,'draft');
state={...state,pending:true};ui.job={status:'installed',revision:'new'};ui.render();
assert.equal(elements.get('buildHeadline').textContent,'Earlier draft installed');
assert.match(elements.get('buildInfo').textContent,/unsaved changes/);
assert.equal(elements.get('currentDraftName').textContent,'taking the reigns · Unsaved changes');
state={...state,pending:false};ui.render();
assert.equal(elements.get('buildHeadline').textContent,'Current painting is installed');
const duplicate={...named,id:'other',name:'Another name'};
ui.lastDraft=null;ui.rpc=async method=>method==='draft.list'?[duplicate,named]:[];
await ui.stageLoaded('lidar-test');
assert.equal(elements.get('currentDraftName').textContent,'No draft selected');
storage.set('contour.currentDraft.lidar-test',JSON.stringify({id:named.id,revision:named.revision}));
await ui.stageLoaded('lidar-test');
assert.equal(elements.get('currentDraftName').textContent,'taking the reigns');
ui.draftList=async()=>{};
await ui.updateDraft();
assert.equal(calls.at(-1)[0],'checkpoint');
assert.equal(calls.at(-1)[2].id,named.id);
console.log('Current draft, earlier installs and saved-draft builds are distinguished.');
