import assert from 'node:assert/strict';
import {once} from 'node:events';
import {DatabaseSync} from 'node:sqlite';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {pilot} from '../helper/server.mjs';
import {loadReference} from '../helper/reference.mjs';
import {assistantSession} from './ui/helper.js';
import {checkActions} from './ui/workspace_actions.js';

const folder=mkdtempSync(join(tmpdir(),'wizard-source-'));
let reference;
try{
 const output=join(folder,'source.json');
 execFileSync(process.execPath,[fileURLToPath(new URL('../helper/build-reference.mjs',import.meta.url)),output]);
 reference=loadReference(output);
}finally{rmSync(folder,{recursive:true,force:true})}
assert.ok(reference.read('app/engine/tools/procmesh.py',65).text.includes('along/3.6'));
assert.ok(reference.read('docs/driver-view.md'));
const autofill=reference.initial('Autofill plants');
assert.ok(autofill.some(hit=>hit.path==='app/greece_soft_fill.py'&&hit.text.includes('generate_for_catalog')));
assert.ok(autofill.some(hit=>hit.path==='app/habitat.py'&&hit.text.includes('def intensity')));
assert.ok(reference.search('assistantSession').length);
const docs=reference.initial('cant you see documentation of the app to understand how it works and answer the question?');
assert.equal(docs[0].path,'docs/getting-started.md');
assert.ok(!docs.some(hit=>hit.path==='helper/workspace.mjs'));
for(const path of ['../.env','.local/helper/pilot.sqlite','C:/private.txt','.git/config','app/Contour.ico'])
 assert.equal(reference.read(path),null);

const image='data:image/jpeg;base64,/9j/'+ 'A'.repeat(350000);
const discussion={decision:'allow',intent:'discuss',reply:'Here is what the source shows.',proposal:'',actions:[],revise:false,escalate:false};
const db=new DatabaseSync(':memory:');
const requests=[];
const server=pilot({HELPER_ACCESS:'sponsored',HELPER_CODE:'enabled',OPENAI_API_KEY:'fixture',HELPER_BUDGET_CENTS:'500'},db,{
 reference,workspaceFetch:async(_,options)=>{
  const body=JSON.parse(options.body);
  requests.push(body);
  const lookups=requests.length===1?['app/ui/driver.js:383','../../.env']:[];
  return Response.json({status:'completed',usage:{input_tokens:1000,output_tokens:100},
   output:[{content:[{type:'output_text',text:JSON.stringify({...discussion,reply:'See app/engine/tools/procmesh.py at line 75.',lookups})}]}]});
 }
});
server.listen(0,'127.0.0.1');
await once(server,'listening');
const chat={action:'plan',text:'Why is the gravel stretched?',context:'Contour workspace v2\n'+JSON.stringify({state:{imageSharing:true},turns:[]})};
const post=data=>fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
 method:'POST',headers:{'content-type':'application/json',authorization:'Bearer ctw1_'+'a'.repeat(64)},body:JSON.stringify(data)
});
try{
 for(const images of [['https://example.org/'],[image,image,image],['data:image/jpeg;base64,text'],[image.repeat(4)]]){
  assert.equal((await post({...chat,images})).status,400);
 }
 assert.equal((await post({...chat,images:[image],context:'old'})).status,400);
 assert.equal(requests.length,0);
 const result=await post({...chat,images:[image,image]});
 assert.equal(result.status,200);
 assert.ok((await result.json()).reply.endsWith(reference.revision.slice(0,10)));
 assert.equal(requests.length,2);
 for(const {store,input,instructions} of requests){
  assert.equal(store,false);
  assert.match(instructions,/no daily personal/i);
  const [message,first,second]=input[0].content;
  assert.equal(first.type,'input_image');
  assert.equal(first.image_url,image);
  assert.deepEqual(first,second);
  const {sources}=JSON.parse(message.text);
  assert.equal(sources.revision,reference.revision);
  assert.ok(sources.excerpts.some(hit=>hit.text.includes('along/3.6')));
  assert.ok(!sources.excerpts.some(hit=>hit.path.includes('..')));
 }
 assert.match(requests[1].input[0].content[0].text,/driver\.js/);
 assert.equal(db.prepare("SELECT count(*) n FROM usage WHERE action='model'").get().n,2);
 assert.doesNotMatch(JSON.stringify(db.prepare('SELECT * FROM usage').all()),/jpeg|stretched/);
}finally{await new Promise(resolve=>server.close(resolve));db.close()}

let mode='plan',built=0,config={chat:true,coding:true,workspace:2,images:1,personalTools:1};
const plans=[],survey={};
const tools={current:null,manage(){},build(){built++;return 'Ready'}};
const editor={
 read:()=>({survey,mode}),
 request:async(action,data)=>{
  if(action==='status')return config;
  assert.equal(action,'plan');
  plans.push(data);
  if(data.text==='Explain this view')mode='driver';
  if(data.text==='Build a new tool')return {...discussion,intent:'build',proposal:'Measure and plot the slope.'};
  return discussion;
 }
};
const ask=assistantSession(editor,{}, {},{clear(){}},()=>{},()=>tools);
const attach=await ask('can i submit photos through here?');
assert.match(attach,/Yes.*Share view/);
const problem=await ask('i cant submit screenshots sadly');
assert.match(problem,/no thumbnail/);
assert.notEqual(problem,attach);
assert.match(await ask('can you see what im looking at in the driver view right now?'),/can’t watch/);
assert.equal(plans.length,0);
assert.match(await ask('Explain this view'),/source shows/);
assert.doesNotMatch(await ask('Build a new tool'),/attempt|quota|Measure and plot/);
assert.match(await ask('what do you mean one attempt?'),/no daily personal/);
assert.match(await ask('"This uses one attempt" you are directly stating one attempt being used up, what are you talking about?'),/wording is outdated/);
assert.equal(built,0);
assert.equal(await ask('yes'),'Ready');
assert.equal(built,1);
await ask('Show me the Autofill issue',[image]);
assert.match(plans.at(-1).context,/Build this for your toolbar/);
assert.deepEqual(plans.at(-1).images,[image]);
await ask('What did you see?');
assert.doesNotMatch(JSON.stringify(plans.at(-1)),/base64/);
await ask('new chat',[image]);
await ask('Where am I?');
assert.deepEqual(JSON.parse(plans.at(-1).context.split('\n')[1]).turns,[]);
config={chat:true,workspace:2};
assert.match(await ask('Can I attach a screenshot?'),/doesn’t support/);
const count=plans.length;
await assert.rejects(ask('yes',[image]),/can’t accept images/);
assert.equal(plans.length,count);
for(const value of ['-1','13','3.7','NaN','']){
 assert.throws(()=>checkActions([{op:'gravelWidth',value,detail:''}]));
}
console.log('Wizard reference, image routing, confirmation history and discussion across view changes passed.');
