import assert from 'node:assert/strict';
import {once} from 'node:events';
import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {applyEdits,fingerprint} from './ui/editor_patch.js';
import {sources,generateEditor,checkSyntax} from '../helper/editor.mjs';
import {publishEditor} from '../helper/review-editor.mjs';
import {pilot} from '../helper/server.mjs';

const original=sources(),base=await fingerprint(original);
const rename={file:'index.html',find:'>Finish side</button>',replace:'>Finish line</button>'};
const move={file:'navigation.js',find:'600*speed',replace:'480*speed'};
const one={title:'Rename finish',edits:[rename]};
assert.throws(()=>applyEdits(original,[{...move,file:'../bridge.py'}]));
assert.throws(()=>applyEdits(original,[{...move,find:'x'}]));
assert.throws(()=>applyEdits(original,[rename,rename]));
assert.throws(()=>checkSyntax({'app.js':'this is not valid JS'}));
assert.deepEqual(await generateEditor('Rename the finish',original,'fixture',async(url,options)=>{
 const body=JSON.parse(options.body);
 assert.equal(body.store,false);
 assert.deepEqual(JSON.parse(body.input).files,original);
 return {ok:true,json:async()=>({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify(one)}]}]})};
}),one);

const token='ctw1_'+'a'.repeat(64),other='ctw1_'+'b'.repeat(64);
const member=createHash('sha256').update(token).digest('hex');
const db=new DatabaseSync(':memory:');
// Upgrade a pre-existing inbox in place, including reviews from released clients.
db.exec("CREATE TABLE editor_inbox(id TEXT PRIMARY KEY,member TEXT,created INTEGER,benefit TEXT,version TEXT,digest TEXT UNIQUE,pr INTEGER);"+
 "INSERT INTO editor_inbox VALUES('old','fixture',0,'workflow','{}','existing',23);");
const config={HELPER_ACCESS:'sponsored',HELPER_CODE:'enabled',HELPER_EDITOR:'enabled',OPENAI_API_KEY:'fixture',HELPER_BUDGET_CENTS:'1000'};
let calls=0;
const providers={
 classify:async(text,context)=>{
  assert.equal(context.mode,'editor');
  if(context.chat)return {decision:'allow',reply:'Rename Finish side?',proposal:'Rename Finish side to Finish line.'};
  return text==='install it'?'core':'allow';
 },
 generateEditor:async(text,current)=>{
  calls++;
  if(text==='refine'){
   assert.ok(current['index.html'].includes(rename.replace));
   return {title:'Slow down navigation',edits:[move]};
  }
  return one;
 }
};
let server;
async function start(){
 server=pilot(config,db,providers);
 server.listen(0,'127.0.0.1');
 await once(server,'listening');
}
async function post(data,key=token,status=200){
 const response=await fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
  method:'POST',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body:JSON.stringify(data)
 });
 const result=await response.json();
 assert.equal(response.status,status,JSON.stringify(result).slice(0,120));
 return result;
}
await start();
try{
 const existing=db.prepare("SELECT * FROM editor_inbox WHERE id='old'").get();
 assert.equal(existing.pr,23);
 assert.equal(existing.request_text,null);
 assert.equal((await post({action:'status'})).experimental,true);
 assert.equal((await post({action:'status'})).editorRequests,true);
 await post({action:'design',text:'How do I cook a pizza?',context:''},token,422);
 const design=await post({action:'design',text:'Rename the finish',context:''});
 assert.ok(design.proposal);
 const create={action:'experiment',text:design.proposal,base,parent:null};
 await post({...create,base:'unknown'},other,409);
 assert.deepEqual(await post({...create,text:'install it'}),{guide:'core'});
 assert.equal(calls,0);
 const {id}=await post(create);
 const poll={action:'experimentResult',id};
 await post(poll,other,410);
 const first=await post(poll);
 assert.equal(first.digest,await fingerprint(first.version));
 assert.deepEqual(first.version.edits,[rename]);
 await post({...create,parent:id},other,410);
 await new Promise(resolve=>server.close(resolve));
 await start();
 assert.deepEqual(await post(poll),first);
 const next=await post({...create,parent:id,text:'refine'});
 const second=await post({...poll,id:next.id});
 assert.equal(calls,2);
 assert.deepEqual(second.version.edits,[rename,move]);
 assert.equal((await post({action:'quota'})).unlimited,true);
 const propose={action:'propose',id:next.id,digest:second.digest,message:'Please slow the arrows down.\nI keep going too far.',tested:true};
 for(const message of ['',null,{},'   ','a'.repeat(1001),'try\x1b[0m','hi\u202e'])await post({...propose,message},token,409);
 await post({...propose,benefit:'workflow'},token,409);
 await post({...propose,digest:first.digest},token,409);
 await post({...propose,version:one},token,409);
 await post({...propose,tested:false},token,409);
 await post(propose,other,410);
 const receipt=await post(propose);
 assert.equal((await post(propose)).reference,receipt.reference);
 await post({...propose,message:'A different request'},token,409);
 const row=db.prepare('SELECT * FROM editor_inbox WHERE id=?').get(receipt.reference);
 assert.equal(row.request_text,propose.message);
 assert.equal(row.benefit,null);
 assert.equal(row.member,member);
 assert.equal(row.id,receipt.reference);
 assert.deepEqual(JSON.parse(row.version),second.version);
 const changed=applyEdits(original,second.version.edits);
 let published=false;
 assert.equal(await publishEditor(row,'fixture',async(url,options)=>{
  assert.doesNotMatch(JSON.stringify(options),/slow the arrows|going too far/);
  const body=options.body&&JSON.parse(options.body);
  let out={sha:'placeholder'};
  if(url.endsWith('/commits/main'))out={sha:'head',commit:{tree:{sha:'base'}}};
  if(url.includes('/contents/app/ui/'))out={content:Buffer.from(original[url.split('/').pop().split('?')[0]]).toString('base64')};
  if(url.endsWith('/git/trees')){
   assert.equal(body.base_tree,'base');
   assert.equal(body.tree.length,2);
   for(const item of body.tree)assert.equal(item.content,changed[item.path.slice(7)]);
  }
  if(url.endsWith('/git/refs'))assert.equal(body.ref,'refs/heads/feature/editor-'+row.id);
  if(url.endsWith('/pulls')){
   assert.ok(body.draft&&body.base==='main'&&!body.body.includes(member));
   published=true;out={number:123};
  }
  return {ok:true,json:async()=>out};
 }),123);
 assert.ok(published);
 // Older installations still send a benefit. Both kinds of request survive a restart.
 const legacy={action:'propose',id,digest:first.digest,benefit:'workflow',tested:true};
 const oldReceipt=await post(legacy);
 await new Promise(resolve=>server.close(resolve));
 await start();
 assert.equal((await post(legacy)).reference,oldReceipt.reference);
 assert.equal((await post(propose)).reference,receipt.reference);
 assert.equal(db.prepare('SELECT benefit FROM editor_inbox WHERE id=?').get(oldReceipt.reference).benefit,'workflow');
 await assert.rejects(publishEditor(row,'fixture',async url=>({ok:true,json:async()=>url.endsWith('/commits/main')?{sha:'stale'}:{content:''}})),/changed/);
 db.prepare("INSERT INTO guard_suspensions VALUES (?,?,?,?)").run(member,Date.now(),0,'owner');
 await post(propose,token,403);
 db.prepare('DELETE FROM guard_suspensions').run();
 db.prepare('UPDATE editor_versions SET created=0').run();
 await post(poll,token,410);
 assert.equal(db.prepare('SELECT count(*) n FROM editor_inbox').get().n,3);
}finally{await new Promise(resolve=>server.close(resolve));db.close()}
console.log('Editor source, revision ownership, persistence, guardrails, exact proposals and simulated draft PR passed.');
