import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';

const source=await readFile(new URL('./ui/app.js',import.meta.url),'utf8');
const start=source.indexOf('const getImperial=');
const end=source.indexOf('bindDressing(',start);
assert(start>=0 && end>start);

function editor(rpc){
 const button={},history=[],messages=[];
 const state={
  doc:{stage:'lidar-0123456789ab',added:[{id:'manual'}],far_away:{preset:'elatia_360',variation:6}},
  serial:1,loadToken:1,loading:false,live:false,
  document:{createElement:()=>button},$:()=>({after(){}}),
  snapshot:()=>structuredClone(state.doc),record:value=>history.push(value),
  note:message=>messages.push(message),syncFar(){},rpc,
 };
 vm.runInNewContext(source.slice(start,end),state);
 return {state,history,messages,apply:button.onclick,button};
}
const app=editor(async method=>assert.equal(method,'far_away.prepare_imperial'));
const prior=structuredClone(app.state.doc);
await app.apply();
assert.equal(app.state.doc.far_away.preset,'imperial_360');
assert.deepEqual(app.state.doc.added,prior.added);
assert.deepEqual(app.history,[prior]);
await app.apply();
assert.equal(app.history.length,1);
for(const interruption of ['loadToken','serial','failed']){
 const pending=editor(async()=>{
  if(interruption==='failed')throw Error('Survey unavailable');
  pending.state[interruption]++;
 });
 await pending.apply();
 assert.deepEqual(pending.state.doc,prior);
 assert.equal(pending.history.length,0);
 assert.equal(pending.button.disabled,false);
}
console.log('Imperial selection, undo snapshot, repeated verification, failure and stale requests passed.');
