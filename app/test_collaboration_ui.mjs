import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {CollaborationUI} from './ui/collaboration_ui.js';

const html = await readFile(new URL('./ui/index.html',import.meta.url),'utf8');
const elements = new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,{}]));
const el = id => elements.get(id);
globalThis.document = {getElementById:el};
el('collabDialog').showModal = ()=>{};

const doc = {stage:'lidar-sample',added:[],removed:[]};
const bundle = {format:'contour-collaboration/1',baseline:{stage:doc.stage,revision:'road'},base:doc};
const file = name => ({name,size:100,text:async()=>JSON.stringify(bundle)});
// File.size is independent of contents in this fixture; exercise both selectors
// without allocating a 64 MiB JSON string just to check the old client cap.
const largeFile = name => ({...file(name),size:65*1024*1024});
const calls = [];
let summary = {added:2,matching:1,different:5000,combined:5003,kept_settings:['far_away'],ignored_removals:0};
new CollaborationUI({
 current:()=>({doc,revision:'saved-target'}), save:async()=>{}, refresh:async()=>{}, open:async()=>{}, note(){},
 rpc:async(method,params)=>{
  calls.push({method,params});
  if(method==='collaboration.inspect')return {stage:doc.stage,existing:true,name:'Shared stage',painted:5003};
  if(method==='collaboration.preview')return {summary,overlaps:0};
  assert.equal(method,'collaboration.apply');
  return {already_imported:false};
 }
});
const pick = (id,selected) => el(id).onchange({target:{files:[selected]}});
el('collaborate').onclick();
await pick('targetFile',largeFile('target.contour.json'));
await pick('sourceFile',file('source.contour.json'));
assert.match(el('collabNotice').textContent,/2 to add/);
assert.ok(el('collabNotice').textContent.includes((5000).toLocaleString()));
assert.match(el('collabNotice').textContent,/target version/);
assert.match(el('collabNotice').textContent,/360° background/);
assert.equal(el('combineShared').disabled,false);
assert.equal(calls.some(call=>call.method==='collaboration.apply'),false);

await Promise.all([el('combineShared').onclick(),el('combineShared').onclick()]);
const applied = calls.filter(call=>call.method==='collaboration.apply');
assert.equal(applied.length,1);
assert.deepEqual(applied[0].params,{bundle,expected_revision:'saved-target'});

el('collaborate').onclick();
await pick('targetFile',file('target.contour.json'));
await pick('sourceFile',file('source.contour.json'));
await pick('sourceFile',{...file('broken.json'),text:async()=>'invalid'});
assert.equal(el('combineShared').disabled,true);
summary = {...summary,added:0,combined:5001};
await pick('sharedFile',largeFile('existing.contour.json'));
assert.match(el('collabNotice').textContent,/0 to add/);
assert.equal(el('combineShared').disabled,true);
console.log('Bulk blend review, one-click apply, stale file selection and zero additions passed.');
