import assert from 'node:assert/strict';
import {once} from 'node:events';
import {createHash,randomBytes} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {compileRule,checkTool,localTool,shareTool,readIdea,sampleRoad,previewTools,starters} from './ui/road_rules.js';
import {communityTools} from './ui/road_tools.js';
import {invent,propose} from '../community/providers.mjs';
import {pilot} from '../community/server.mjs';

for(const tool of [...starters,...communityTools])assert.deepEqual(checkTool(tool),tool);
for(const source of ['','Math.sin(1)','turn = 3','constructor','fetch(1)','1 + 2; 3',
 'turn.__proto__','aa','({})','1 2','(',')','abs(x)','abs()','height + 4 *','1+'.repeat(33)+'1',
 '1000001','0.0.0','while(1){}','grade[0]','m => 2','sin(1,2)']){
 assert.throws(()=>compileRule(source),undefined,source);
}
assert.throws(()=>checkTool({...starters[0],rule:'1 / grade'}));
assert.throws(()=>checkTool({...starters[0],spacing:1}));
assert.throws(()=>checkTool({...starters[0],title:'<script>'}));
assert.throws(()=>checkTool({...starters[0],effect:'delete'}));
assert.throws(()=>checkTool({...starters[0],path:'../other'}));
assert.throws(()=>localTool('change the install directory'));
const score=compileRule('(grade < 0 && turn >= 12) * (abs(grade) + 2 * turn - limit)');
assert.equal(score({grade:-10,turn:20,limit:2}),48);
assert.equal(score({grade:10,turn:20,limit:2}),0);
assert.equal(compileRule('cos(0) + sin(0) + 9 % 5 - 4 / 2')({}),3);
assert.equal(compileRule('4 - 2 - 1')({}),1);
assert.throws(()=>compileRule('1 / (m - 844)')({m:844}));
const test=localTool('Add stones on uphill bends every 60 m');
assert.deepEqual(readIdea(shareTool(test)),test);
assert.throws(()=>readIdea('Contour/1 '+JSON.stringify({...test,rule:'fetch(0)'})));
assert.throws(()=>readIdea('Contour/1 {"title":"broken"}'));
assert.equal(test.effect,'stones');
assert.equal(test.spacing,60);
const road={stage:{length:300},at:m=>{
 m=Math.max(0,Math.min(300,m));
 return [Math.min(100,m),Math.max(m-100,0),m/10,6,m];
}};
const rows=sampleRoad(road);
const hits=previewTools(test,rows,road);
assert.equal(hits.length,1);
assert.equal(hits[0].s,100);
assert.equal(hits[0].right,false);
assert.ok(hits[0].x>100&&hits[0].y<0);
assert.equal(previewTools(localTool('downhill bends'),rows,road).length,0);
const long={stage:{length:500000},at:m=>[m,0,0,6,m]};
const bounded=sampleRoad(long);
assert.ok(bounded.length<=6001);
assert.equal(previewTools(localTool('trees every 20 m'),bounded,long).length,64);
const fake=value=>({ok:true,json:async()=>value});
const rule={...test,title:'Fixture turn detector',rule:'(turn > 10) * (abs(grade) + 1)'};
const generate=value=>async(url,r)=>{
 assert.equal(url,'https://api.openai.com/v1/responses');
 const payload=JSON.parse(r.body);
 assert.equal(payload.input,'example request');
 assert.equal(payload.store,false);
 assert.equal(payload.max_output_tokens,320);
 assert.equal(payload.text.format.strict,true);
 return fake({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify(value)}]}]});
};
assert.deepEqual(await invent('example request','fixture',generate(rule)),rule);
await assert.rejects(()=>invent('example request','fixture',generate({...rule,rule:'eval(code)'})));
const previous=readFileSync(new URL('./ui/road_tools.js',import.meta.url));
const changes=[];
assert.equal(await propose(rule,'fixture',async(url,r)=>{
 assert.ok(url.startsWith('https://api.github.com/repos/generaljudas/contour-track-painter/'));
 changes.push({url,body:r.body&&JSON.parse(r.body)});
 return fake([{object:{sha:'mainsha'}},{sha:'oldsha',content:previous.toString('base64')},{},{},{number:27}][changes.length-1]);
}),27);
assert.ok(changes[3].url.endsWith('/contents/app/ui/road_tools.js'));
assert.equal(Buffer.from(changes[3].body.content,'base64').toString(),
 'export const communityTools = '+JSON.stringify([...communityTools,rule])+';\n');
assert.equal(changes[4].body.draft,true);
assert.equal(changes[4].body.base,'main');
assert.equal(changes[4].body.head,changes[3].body.branch);
assert.equal(changes[2].body.sha,'mainsha');
assert.equal(changes[2].body.ref,'refs/heads/'+changes[3].body.branch);
await assert.rejects(()=>propose(rule,'fixture',async(url,r)=>{
 assert.equal(r.method,'GET');
 return fake({object:{sha:'changed'},content:''});
}),/match public main/);
const token=randomBytes(32).toString('hex');
const db=new DatabaseSync(':memory:');
const server=pilot({WORKSHOP_INVITES:createHash('sha256').update(token).digest('hex'),
 WORKSHOP_BUDGET_CENTS:'2',OPENAI_API_KEY:'fixture',WORKSHOP_GITHUB_TOKEN:'fixture',WORKSHOP_PUBLISH:'drafts'},
 db,{invent:async()=>rule,propose:async tool=>{assert.deepEqual(tool,rule);return 27}});
server.listen(0,'127.0.0.1');
await once(server,'listening');
try{
 const post=body=>fetch('http://127.0.0.1:'+server.address().port+'/api/community',{
  method:'POST',body:JSON.stringify(body),headers:{'Content-Type':'application/json',Authorization:'Bearer '+token}
 });
 const response=await (await post({action:'invent',text:'fixture'})).json();
 assert.deepEqual(response.tool,rule);
 assert.equal((await post({action:'idea',text:'fixture'})).status,429);
 assert.equal((await post({action:'propose',tool:{...rule,rule:'globalThis'}})).status,400);
 assert.equal((await (await post({action:'propose',tool:response.tool})).json()).number,27);
 assert.equal((await post({action:'propose',tool:rule})).status,429);
}finally{server.close();db.close()}
console.log('Road rules, geometry, budget, AI response and public tool proposal rehearsal passed.');
