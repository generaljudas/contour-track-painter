// Exercise the real conversation controller with a local host and a fake desktop bridge.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {setTimeout as wait} from 'node:timers/promises';
import {editorLab} from './ui/editor_lab.js';
import {fingerprint} from './ui/editor_patch.js';

const elements=new Map(),classes=new Set(),messages=[],requests=[];
function element(){
 return {
  children:[],value:'',textContent:'',classList:{add:key=>classes.add(key),remove:key=>classes.delete(key)},
  get childElementCount(){return this.children.length},
  append(...nodes){this.children.push(...nodes)},
  replaceChildren(){this.children=[]},add(){},focus(){},remove(){},
  querySelector:()=>element(),closest:()=>panel,
  click(){if(!this.disabled)this.onclick()}
 };
}
const panel=element();
function get(id){
 if(!elements.has(id))elements.set(id,element());
 return elements.get(id);
}
globalThis.document={
 getElementById:get,createElement:element,createTextNode:text=>text,
 body:{classList:{contains:()=>false}},querySelector:()=>null
};
globalThis.Option=class{};
globalThis.localStorage={getItem(){},setItem(){}};
globalThis.fetch=async path=>new Response(readFileSync(new URL('./ui'+path,import.meta.url)));
const bridge=new EventTarget();
globalThis.window={chrome:{webview:bridge}};
bridge.postMessage=message=>{
 messages.push(message.type);
 if(message.type==='experiment-open'){
  assert.match(message.files['index.html'],/Finish line/);
  bridge.dispatchEvent(new MessageEvent('message',{data:'experiment-opened'}));
 }
};
let base,submitted;
async function request(action,data){
 requests.push(action);
 if(action==='propose'){
  assert.deepEqual(Object.keys(data).sort(),['digest','id','message','tested']);
  const retry=!!submitted;
  submitted=data;
  if(!retry)throw Error('Try later.');
  return {reference:'private-receipt'};
 }
 if(action==='design')return {reply:'Try this wording?',proposal:data.text};
 if(action==='experiment'){base=data.base;return {id:'one'}}
 assert.equal(action,'experimentResult');
 const version={base,title:'Clear finish',edits:[{file:'index.html',find:'>Finish side</button>',replace:'>Finish line</button>'}]};
 return {version,digest:await fingerprint(version)};
}
const root=element(),lab=editorLab(root,request,()=>{},{},{});
get('labReview').hidden=true;
lab.connect({experimental:true,editorRequests:true});
assert.doesNotMatch(root.innerHTML,/Inspect the changes|labDiff|labEvidence|<pre>/);
const prompt=get('labPrompt');
async function send(text){
 prompt.value=text;prompt.oninput();
 get('labForm').onsubmit({preventDefault(){}});
 for(let i=0;prompt.disabled&&i<200;i++)await wait(25);
 assert.equal(prompt.disabled,false);
}
await send('Rename Finish side to Finish line');
assert.deepEqual(requests,['design']);
assert.equal(get('labPlan').hidden,false);
await send('yes');
assert.deepEqual(requests,['design','experiment','experimentResult']);
assert.ok(classes.has('previewing'));
assert.equal(get('labPropose').hidden,false);
lab.connect({experimental:true});
get('labPropose').click();
assert.equal(get('labReview').hidden,true);
assert.match(get('labStatus').textContent,/update the Wizard/);
lab.connect({experimental:true,editorRequests:true});
await send('suggest for everyone');
assert.equal(get('labForm').hidden,true);
assert.equal(get('labRequest').value,'Rename Finish side to Finish line');
assert.equal(get('labSubmit').disabled,true);
get('labCancel').click();
assert.equal(get('labForm').hidden,false);
assert.equal(submitted,undefined);
await send('undo');
assert.ok(!classes.has('previewing'));
assert.equal(get('labRedo').disabled,false);
await send('redo');
get('labPropose').click();
const message=get('labRequest'),tried=get('labTried'),submit=get('labSubmit');
message.value='  ';tried.checked=true;tried.onchange();
assert.equal(submit.disabled,true);
message.value='Please make the finish easier to spot.';message.oninput();
assert.equal(submit.disabled,false);
submit.click();submit.click();await wait(0);
assert.equal(submitted.message,message.value);
assert.equal(submitted.id,'one');
assert.equal(submitted.tested,true);
assert.equal(get('labReview').hidden,false);
assert.equal(get('labStatus').textContent,'Try later.');
submit.click();await wait(0);
assert.equal(get('labReview').hidden,true);
assert.equal(get('labPropose').hidden,true);
assert.equal(get('labReceipt').textContent,'Request sent to the Contour team.');
assert.equal(requests.filter(x=>x==='propose').length,2);
assert.ok(classes.has('previewing'));
lab.leave();
assert.ok(!classes.has('previewing'));
assert.equal(get('labPropose').hidden,true);
assert.deepEqual(messages,['experiment-open','experiment-close','experiment-open','experiment-close']);
await send('Change the finish label again');
const delayed=send('try it');
lab.leave();root.hidden=true;
await delayed;
assert.equal(messages.length,4,'Leaving chat must not reopen a preview');
assert.equal(get('labOpen').hidden,false);
console.log('Wizard chat, explicit approval, embedded preview, undo, redo and delayed completion passed.');
