import assert from 'node:assert/strict';
import {createHash,randomBytes} from 'node:crypto';
import {once} from 'node:events';
import {DatabaseSync} from 'node:sqlite';
import {defaults} from './ui/helper_model.js';
import {allowancePanel} from './ui/wizard_allowance.js';
import {pilot} from '../helper/server.mjs';
import {allowance,requestAllowance,reviewAllowance,recordProgress} from '../helper/allowance.mjs';
import {guardrails,suspend,release} from '../helper/guardrails.mjs';

// The quota stays on the host. Only show the panel for actionable status.
const elements=new Map();
const panel={querySelector(selector){
 if(!elements.has(selector))elements.set(selector,{hidden:true});
 return elements.get(selector);
}};
let info={limit:20,remaining:20,canRequest:false};
const ui=allowancePanel(panel,async()=>info);
ui.connect({coding:true});
await ui.refresh();
assert.equal(panel.hidden,true);
assert.doesNotMatch(panel.innerHTML,/allowanceCount|builds left/);
info={...info,remaining:1};
await ui.refresh();
assert.equal(panel.hidden,true);
info={...info,remaining:0,canRequest:true};
await ui.refresh();
assert.equal(panel.hidden,false);
assert.equal(panel.querySelector('#allowanceAsk').hidden,false);
info={...info,canRequest:false,request:{status:'pending',reference:'example'}};
await ui.refresh();
assert.equal(panel.querySelector('#allowanceCopy').hidden,false);
assert.match(panel.querySelector('#allowanceStatus').textContent,/example/);
info={limit:20,remaining:20,suspended:true};
await ui.refresh();
assert.equal(panel.hidden,false);
assert.match(panel.querySelector('#allowanceStatus').textContent,/suspended/);
info={limit:30,remaining:10,expires:Date.now()+60000};
await ui.refresh();
assert.match(panel.querySelector('#allowanceStatus').textContent,/approved/);
assert.equal(panel.hidden,false);

const tokens=[randomBytes(32).toString('hex'),randomBytes(32).toString('hex')];
const member=tokens.map(token=>createHash('sha256').update(token).digest('hex'));
const db=new DatabaseSync(':memory:');
let calls=0;
const config={
 OPENAI_API_KEY:'fixture',HELPER_BUDGET_CENTS:'100',HELPER_CODE:'enabled',HELPER_INVITES:member.join(',')
};
const providers={classify:async()=>{calls++;return 'allow'},suggest:async()=>({step:100})};
let server=pilot(config,db,providers);
async function start(){server.listen(0,'127.0.0.1');await once(server,'listening')}
async function close(){await new Promise(resolve=>server.close(resolve))}
const api=async(data,index=0)=>{
 const response=await fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
  method:'POST',headers:{'content-type':'application/json',authorization:'Bearer '+tokens[index]},
  body:JSON.stringify(data)
 });
 return {status:response.status,body:await response.json()};
};
const request={action:'requestAllowance',nickname:'Rally helper',note:'I built a camera finder. Screenshot: https://example.org/preview'};
await start();
try{
 assert.equal((await api({action:'quota'})).body.remaining,20);
 assert.equal((await api(request)).status,422);
 const time=Date.now()-120000;
 for(let i=0;i<20;i++)db.prepare('INSERT INTO usage VALUES (?,?,?,NULL)').run(member[0],'idea',time);
 recordProgress(db,member[0],'Corner Scout',time);
 recordProgress(db,member[0],'Camera Finder',time+1);
 const idea={action:'idea',text:'Change the jump distance to 100 m',settings:defaults};
 assert.equal((await api(idea)).status,429);
 assert.equal(calls,0);
 assert.equal((await api({action:'quota'})).body.canRequest,true);
 const sent=await api(request);
 const reference=sent.body.request.reference;
 assert.equal(sent.status,200);
 assert.equal(sent.body.request.status,'pending');
 assert.equal(sent.body.remaining,0);
 assert.equal((await api({...request,note:'Second request'})).body.request.reference,reference);
 assert.equal((await api(request,1)).status,422);
 assert.equal((await api({action:'quota'},1)).body.request,null);
 assert.equal(calls,0);
 const row=db.prepare('SELECT * FROM allowance_requests WHERE id=?').get(reference);
 assert.equal(row.successful,2);assert.equal(row.latest,'Camera Finder');assert.equal(row.note,request.note);
 assert.throws(()=>reviewAllowance(db,reference,20,1));
 assert.throws(()=>reviewAllowance(db,reference,101,1));
 assert.throws(()=>reviewAllowance(db,reference,40,0));
 await close();server=pilot(config,db,providers);await start();
 assert.equal((await api({action:'quota'})).body.request.reference,reference);
 const grant=reviewAllowance(db,reference,40,7);
 assert.equal(grant.member,member[0]);
 assert.throws(()=>reviewAllowance(db,reference,60,7));
 const status=(await api({action:'quota'})).body;
 assert.equal(status.limit,40);assert.equal(status.remaining,20);assert.equal(status.request.status,'approved');
 assert.equal((await api({action:'quota'},1)).body.limit,20);
 assert.equal((await api(idea)).status,200);
 assert.equal(calls,1);
 assert.equal((await api({action:'quota'})).body.remaining,19);
 suspend(db,member[0],0,'owner');
 assert.equal((await api(idea)).status,403);
 assert.equal((await api(request)).status,422);
 release(db,member[0]);
 assert.equal(allowance(db,member[0],grant.expires+1).limit,20);
}finally{await close();db.close()}

// Check that the allowance increase does not bypass burst or network limits.
const ledger=new DatabaseSync(':memory:');
let now=Date.now();
const guard=guardrails({},ledger,{},()=>true,()=>now);
for(let i=0;i<20;i++)ledger.prepare('INSERT INTO usage VALUES (?,?,?,NULL)').run('owner','idea',now-120000);
const req=requestAllowance(ledger,'owner','Tester','Progress',now).request.reference;
reviewAllowance(ledger,req,60,1,now);
for(let i=0;i<4;i++){assert.equal(guard.begin('owner','192.0.2.1'),null);guard.end('owner')}
assert.equal(guard.begin('owner','192.0.2.1').status,429);
for(let i=0;i<26;i++){assert.equal(guard.begin('guest'+i,'192.0.2.1'),null);guard.end('guest'+i)}
assert.equal(guard.begin('another','192.0.2.1').status,429);
assert.ok(allowance(ledger,'owner',now).remaining>0);
for(let i=0;i<20;i++)ledger.prepare('INSERT INTO usage VALUES (?,?,?,NULL)').run('declined','idea',now);
const declineId=requestAllowance(ledger,'declined','Tester','Progress',now).request.reference;
reviewAllowance(ledger,declineId,null,1,now);
assert.throws(()=>requestAllowance(ledger,'declined','Tester','Again',now));
assert.equal(allowance(ledger,'declined',now).request.status,'declined');
ledger.close();
console.log('Wizard extra-attempt requests, evidence, owner approval, expiry, restart and abuse limits passed.');
