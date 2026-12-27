import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {once} from 'node:events';
import {createHash,randomBytes} from 'node:crypto';
import {brief,guidance,guidanceFor,ideas,opportunities} from './ui/wizard_brief.js';
import {defaults} from './ui/helper_model.js';
import {localDecision,decisions} from '../helper/scope.mjs';
import {guardrails} from '../helper/guardrails.mjs';
import {pilot} from '../helper/server.mjs';

for(const key of Object.keys(brief)){
 assert.ok(decisions.includes(key));
 if(key!=='allow'){
  assert.ok(guidance[key]);
  for(const idea of guidance[key].slice(2))assert.ok(ideas[idea]);
 }
}
for(const [,text] of Object.values(ideas))assert.equal(localDecision(text),null);
assert.equal(opportunities({mode:'driver'},0)[1],'straights');
assert.equal(opportunities({mode:'plan',tool:'paint'},2)[1],'scenery');
assert.equal(opportunities({mode:'plan',tool:'paint'},0)[1],'grades');
assert.equal(localDecision('Add a pavement marker for my route'),null);
assert.equal(localDecision('Find sudden dips on the road'),null);
assert.equal(localDecision('Add bumps and dips to the stage'),'roughness');
assert.equal(localDecision(ideas.grades[1],{mode:'feature'}),'slopes');
assert.equal(localDecision('Please add some pavement patches in the gravel stage'),'pavement');
const editorFor=stage=>({read:()=>({survey:{stage}})});
const gravelGuide=guidanceFor('pavement',editorFor({forest_pavement_available:false}));
assert.match(gravelGuide[1],/gravel stages/);
assert.doesNotMatch(gravelGuide.join(' '),/pavement|asphalt|munster/i);
assert.equal(gravelGuide[2],'section');
for(const stage of [{},{forest_pavement_available:true}]){
 assert.match(guidanceFor('pavement',editorFor(stage))[1],/Choose Forest Pavement/);
}

const db=new DatabaseSync(':memory:');
const token=randomBytes(32).toString('hex');
const member=createHash('sha256').update(token).digest('hex');
let screens=0,generations=0;
const config={OPENAI_API_KEY:'fixture',HELPER_INVITES:member,HELPER_BUDGET_CENTS:'100',HELPER_CODE:'enabled'};
const server=pilot(config,db,{
 classify:async text=>{screens++;return text==='too much'?'smaller':'advanced'},
 generate:async()=>{generations++;throw Error('Must not generate')},
 suggest:async()=>{generations++;throw Error('Must not generate')}
});
server.listen(0,'127.0.0.1');
await once(server,'listening');
async function post(data){
 const response=await fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
  method:'POST',headers:{authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(data)
 });
 assert.equal(response.status,200);
 return response.json();
}
try{
 const request={action:'create',parent:null,text:'add bumps and dips'};
 assert.deepEqual(await post(request),{guide:'roughness'});
 assert.deepEqual(await post({action:'idea',settings:defaults,text:'add pavement patches'}),{guide:'pavement'});
 assert.equal(screens,0);
 assert.deepEqual(await post({...request,text:'too much'}),{guide:'smaller'});
 assert.deepEqual(await post({...request,text:'multiple steps',trusted:true}),{guide:'advanced'});
 assert.equal(screens,2);
 assert.equal(generations,0);
 assert.equal((await post({action:'quota'})).unlimited,true);
 assert.equal(db.prepare('SELECT count(*) AS n FROM guard_strikes').get().n,0);
 assert.equal(db.prepare("SELECT count(*) AS n FROM usage WHERE action='screen'").get().n,2);
}finally{await new Promise(resolve=>server.close(resolve))}

let time=Date.now();
const guard=guardrails(config,db,{classify:async text=>text},()=>true,()=>time);
const screen=(decision,mode='feature')=>guard.screen(member,decision,{mode});
db.prepare('INSERT INTO guard_trusted VALUES (?)').run(member);
assert.equal(await screen('advanced'),null);
assert.deepEqual(await screen('advanced','layout'),{guide:'advanced'});
for(const code of ['environment','pavement','roughness','core','smaller','clarify','example','feature','tweaks']){
 assert.deepEqual(await screen(code),{guide:code});
}
db.prepare('DELETE FROM guard_trusted WHERE member=?').run(member);
assert.deepEqual(await screen('advanced'),{guide:'advanced'});
for(let i=0;i<40;i++){
 time+=61000;
 assert.equal(guard.begin('other','192.0.2.10'),null);
 guard.end('other');
}
assert.equal(guard.begin('other','192.0.2.10'),null);
guard.end('other');
time+=86400001;
assert.equal(guard.begin('other','192.0.2.10'),null);
db.close();
console.log('Wizard brief, contextual ideas, no-generation guidance, review limits and owner trust passed.');
