import assert from 'node:assert/strict';
import {createHash,randomBytes} from 'node:crypto';
import {once} from 'node:events';
import {DatabaseSync} from 'node:sqlite';
import {setTimeout as wait} from 'node:timers/promises';
import {execute} from './engine.mjs';
import {digest,verifyFeature,gallery} from '../features.mjs';
import {checkFeature,checkResult} from '../../app/ui/feature_contract.js';
import {generate} from '../codex.mjs';
import {publishFeature} from '../providers.mjs';
import {pilot} from '../server.mjs';
import {spent} from '../reasoning.mjs';

const list=gallery(),scout=list.find(x=>x.title==='Corner Scout');
for(const item of list)await verifyFeature(item);
const road=Array.from({length:240},(_,i)=>({
 m:i*10,x:i*10,y:0,z:80,grade:0,width:6,turn:10*Math.sin(i/9)
}));
const input={road,length:2390,objects:[],painted:0,event:null,station:0,state:{}};
const click={id:'preview',value:null};
for(const name of ['Roadside Rows','Hillside Groves','Nearby Cleanup']){
 const tool=list.find(x=>x.title===name);
 const data={...input,objects:[{x:0,y:0,selectedAsset:true},{x:1,y:0,selectedAsset:false}]};
 assert.equal((await execute(tool,data)).edit,undefined);
 const result=await execute(tool,{...data,event:click});
 if(name==='Nearby Cleanup')assert.deepEqual(result.edit,{version:1,kind:'remove',items:[0]});
 else assert.ok(result.edit.kind==='place'&&result.edit.items.length>0);
}
const initial=await execute(scout,input);
const slopes=list.find(x=>x.title==='Slope Changes');
assert.equal((await execute(slopes,input)).marks.length,0);
const climb={...input,road:road.map((p,i)=>({...p,grade:i<80?0:4}))};
assert.equal((await execute(slopes,climb)).marks[0].m,800);
assert.equal((await execute(slopes,{...climb,event:{id:'go0',value:null}})).jump,800);
assert.equal(initial.marks.length,5);
const next=await execute(scout,{...input,event:{id:'check_14',value:null},state:initial.state});
assert.notDeepEqual(next.state,initial.state);
const feature={title:'Visit counter',source:`
if(event)state.n=(state.n||0)+1;
return {view:h('div',null,'Visits '+(state.n||0),h('button',{id:'count'},'Count')),state};
`};
const plain=await execute(feature,input);
assert.equal(plain.view.children[0],'Visits 0');
const revise={title:'Double visits',source:feature.source.replace('+1','+2')};
assert.equal((await execute(revise,{...input,event:{id:'count',value:null}})).state.n,2);
const isolated=`for(const key of ['require','document','window','process','fetch','postMessage','console','WebAssembly'])
 if(key in globalThis)throw Error(key);
 globalThis.exposed=true;`;
await execute({...feature,source:isolated+feature.source},input);
await execute({...feature,source:'if(globalThis.exposed)throw Error();'+feature.source},input);
for(const source of ['while(true){}','return null','return {view:h("script",null,"code")}',
 'return {view:"preview",jump:50}','return {view:"a".repeat(50000)}','return {view:"ok",marks:[{m:-1,label:"X"}]}']){
 await assert.rejects(execute({...feature,source},input));
}
assert.throws(()=>checkFeature({title:'../../outside',source:'return 1'}));
assert.throws(()=>checkResult({view:{tag:'button',props:{id:'bad id'},children:[]}},100));
await assert.rejects(verifyFeature({...feature,source:'for(;;){}'}));

const answer=data=>({ok:true,json:async()=>data});
const generated=await generate('double it',feature,'fixture',async(url,req)=>{
 const payload=JSON.parse(req.body);
 assert.equal(url,'https://api.openai.com/v1/responses');
 assert.equal(payload.model,'gpt-6.2-sol');
 assert.equal(payload.reasoning.effort,'medium');
 assert.equal(payload.store,false);
 assert.equal(payload.text.format.strict,true);
 assert.deepEqual(JSON.parse(payload.input),{request:'double it',previous:feature});
 return answer({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify(revise)}]}]});
});
assert.deepEqual(generated,revise);
const calls=[];
const fakeGithub=async(url,req)=>{
 assert.ok(url.startsWith('https://api.github.com/repos/generaljudas/contour-track-painter/'));
 calls.push({url,method:req.method,data:req.body&&JSON.parse(req.body)});
 return answer([{object:{sha:'base'}},{},{},{number:85}][calls.length-1]);
};
const tokens=[0,1].map(()=>randomBytes(32).toString('hex'));
const db=new DatabaseSync(':memory:');
const server=pilot({
 HELPER_CODE:'enabled',HELPER_BUDGET_CENTS:'48',OPENAI_API_KEY:'fixture',
 HELPER_PUBLISH:'drafts',HELPER_GITHUB_TOKEN:'fixture',
 HELPER_INVITES:tokens.map(s=>createHash('sha256').update(s).digest('hex')).join(',')
},db,{
 classify:async()=> 'allow',
 generate:async(text,prior,key,fetcher,personal)=>{
  if(text==='repair')assert.equal(personal,true);
  if(text==='counter'){assert.deepEqual(prior,scout);return feature}
  assert.deepEqual(prior,feature);return revise;
 },
 publishFeature:(item,key,benefit)=>publishFeature(item,key,benefit,fakeGithub)
});
server.listen(0,'127.0.0.1');
await once(server,'listening');
try{
 const api=(data,index=0)=>fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
  method:'POST',headers:{'Content-Type':'application/json',authorization:'Bearer '+tokens[index]},body:JSON.stringify(data)
 });
 async function build(text,parent,index=0){
  const payload=text==='repair'?{action:'createTool',text,previous:feature,parent:null}:{action:'create',text,parent};
  const {id}=await (await api(payload,index)).json();
  assert.ok(id);
  assert.equal((await api({action:'result',id},1-index)).status,410);
  for(let i=0;i<80;i++){
   const result=await (await api({action:'result',id},index)).json();
   if(!result.pending)return {...result,id};
   await wait(80);
  }
  throw Error('Test build timed out');
 }
 assert.equal((await api({action:'createTool',text:'repair',previous:{},parent:null},1)).status,400);
 const repaired=await build('repair',null,1);
 assert.deepEqual(repaired.feature,revise);
 const first=await build('counter','example-'+digest(scout));
 assert.deepEqual(first.feature,feature);
 const second=await build('double',first.id);
 assert.deepEqual(second.feature,revise);
 assert.equal((await api({action:'create',text:'again',parent:null})).status,429);
 const review={action:'review',id:second.id,digest:second.digest,tested:true,benefit:'analysis'};
 assert.equal((await api({...review,tested:false})).status,422);
 assert.equal((await api({...review,benefit:'untrusted text'})).status,422);
 assert.equal((await api(review,1)).status,410);
 assert.equal((await api({...review,digest:first.digest})).status,409);
 assert.equal((await api({...review,source:'replacement'})).status,409);
 assert.equal(calls.length,0);
 assert.deepEqual(await (await api(review)).json(),{number:85});
 assert.deepEqual(await (await api(review)).json(),{number:85});
 assert.equal(calls.length,4);
 assert.equal(calls[1].data.ref,'refs/heads/'+calls[2].data.branch);
 assert.match(calls[2].data.branch,/^feature\/idea-/);
 assert.ok(calls[2].url.endsWith('/contents/helper/features/'+digest(revise)+'.json'));
 assert.deepEqual(JSON.parse(Buffer.from(calls[2].data.content,'base64')),revise);
 assert.equal(calls[3].data.head,calls[2].data.branch);
 assert.match(calls[3].data.body,/Checking the route/);
 assert.equal(calls[3].data.base,'main');assert.equal(calls[3].data.draft,true);
}finally{server.close();db.close()}
console.log('Wizard isolation, sample feature, revision, ownership, budget and exact-version review passed.');

// An invalid first version must fail in the actual sandbox. One confirmed
// build covers both attempts. A full sponsor ledger must not consume a build.
for(const budget of [200,1]){
 const ledger=new DatabaseSync(':memory:'),tiers=[];
 const service=pilot({
  HELPER_CODE:'enabled',HELPER_BUDGET_CENTS:String(budget),OPENAI_API_KEY:'fixture',
  HELPER_INVITES:createHash('sha256').update(tokens[0]).digest('hex')
 },ledger,{
  classify:async()=>'allow',
  generationFetch:async(url,req)=>{
   const payload=JSON.parse(req.body);
   tiers.push(payload.model);
   assert.equal(JSON.parse(payload.input).request.length,1200);
   const item=tiers.length===1?{...feature,source:'return {view:h("iframe",null)}'}:revise;
   return Response.json({status:'completed',usage:{input_tokens:100,output_tokens:120},
    output:[{content:[{type:'output_text',text:JSON.stringify(item)}]}]});
  }
 });
 service.listen(0,'127.0.0.1');
 await once(service,'listening');
 try{
  const api=data=>fetch('http://127.0.0.1:'+service.address().port+'/api/helper',{
   method:'POST',headers:{'Content-Type':'application/json',authorization:'Bearer '+tokens[0]},body:JSON.stringify(data)
  });
  const {id}=await (await api({action:'createTool',text:'Make a visit counter'.padEnd(1200),parent:null,previous:null})).json();
  assert.ok(id);
  let result;
  for(let i=0;i<80;i++){
   const response=await api({action:'result',id});
   result=await response.json();
   if(!result.pending){assert.equal(response.status,budget===1?429:200);break}
   await wait(80);
  }
  assert.deepEqual(tiers,budget===1?[]:['gpt-6.2-sol','gpt-6.3-astra']);
  assert.equal(ledger.prepare("SELECT count(*) AS n FROM usage WHERE action='code'").get().n,budget===1?0:1);
  assert.equal(spent(ledger),budget===1?1:3);
  if(budget>1)assert.deepEqual(result.feature,revise);
 }finally{service.close();ledger.close()}
}
console.log('Astra recovery after sandbox rejection and single-attempt accounting passed.');
