import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {once} from 'node:events';
import {createHash,randomBytes} from 'node:crypto';
import {pilot} from '../helper/server.mjs';
import {classify} from '../helper/scope.mjs';
import {localPlan,roadEditRequest} from './ui/wizard_chat.js';

for(const text of ['i want to add more turns and length to the stage','back to the drawing board','make the road longer','edit the elevation','extend my stage'])assert.ok(roadEditRequest(text));
for(const text of ['find more turns','count hairpins','add a jump button','mark corners','add bumps and dips','change layout'])assert.ok(!roadEditRequest(text));
assert.match(localPlan('also use red','Show progress').proposal,/Show progress.*red/s);
const context='Original goal '+ 'x'.repeat(15000)+' Current tool: Scout';
const answer={decision:'smaller',reply:'Start with one marker?',proposal:'Mark the sharpest bend.'};
const result=await classify('yes',{mode:'feature',chat:true,context},'fixture',async(url,request)=>{
 const body=JSON.parse(request.body);
 assert.equal(body.store,false);
 assert.equal(JSON.parse(body.input).context,context);
 assert.ok(body.max_output_tokens>=1000);
 return {ok:true,json:async()=>({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify(answer)}]}]})};
});
assert.deepEqual(result,answer);
const db=new DatabaseSync(':memory:');
const token=randomBytes(32).toString('hex');
const member=createHash('sha256').update(token).digest('hex');
const config={HELPER_CODE:'enabled',HELPER_INVITES:member,HELPER_BUDGET_CENTS:'1000',OPENAI_API_KEY:'fixture'};
let builds=0;
const server=pilot(config,db,{
 classify:async(text,options)=>{
  if(!options.chat)return 'core';
  assert.equal(options.context,context);
  return text==='unrelated'?{...answer,decision:'off_topic'}:answer;
 },
 generate:async()=>{builds++}
});
server.listen(0,'127.0.0.1');
await once(server,'listening');
async function post(data){
 const r=await fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
  method:'POST',headers:{authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(data)
 });
 return {status:r.status,body:await r.json()};
}
try{
 const chat={action:'plan',text:'yes',context};
 assert.equal((await post({...chat,context:'x'.repeat(32001)})).status,400);
 assert.deepEqual((await post(chat)).body,{reply:answer.reply,proposal:answer.proposal});
 assert.ok(!(await post({...chat,text:'unrelated'})).body.reply);
 assert.equal((await post({action:'quota'})).body.remaining,20);
 assert.deepEqual((await post({action:'create',text:answer.proposal,parent:null})).body,{guide:'core'});
 assert.equal(builds,0);
 for(let i=0;i<20;i++)db.prepare("INSERT INTO usage VALUES (?, 'code', ?, NULL)").run(member,Date.now());
 assert.equal((await post({action:'quota'})).body.remaining,0);
 assert.equal((await post(chat)).body.reply,answer.reply);
 assert.equal((await post({action:'create',text:'yes',parent:null})).status,429);
 assert.equal(db.prepare("SELECT count(*) n FROM usage WHERE action='plan'").get().n,3);
}finally{await new Promise(resolve=>server.close(resolve));db.close()}
console.log('Chat context, moderation, independent limits and build admission passed.');
