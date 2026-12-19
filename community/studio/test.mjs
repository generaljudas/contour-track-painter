import assert from 'node:assert/strict';
import {createHash,randomBytes} from 'node:crypto';
import {once} from 'node:events';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {examples,rain} from '../../app/ui/studio_examples.js';
import {checkSource,measurements,validatePanel} from '../../app/ui/studio_contract.js';
import {generatePanel,publishPanel,verifyPanel} from '../providers.mjs';
import {pilot} from '../server.mjs';
import {execute} from './engine.mjs';

const samples=Array.from({length:6001},(_,i)=>({
 m:i*4,length:24000,height:230+i%25,turn:3,grade:-2,width:5,x:135,y:101,project:'private'
}));
const input={...measurements(samples),values:[]};
assert.ok(input.road.length<=512);
assert.deepEqual(Object.keys(input.road[0]),['m','height','grade','turn','width']);
const original=examples[0].source;
const split=await execute(original,input);
assert.equal(split.stops.length,6);
assert.equal(split.stops.at(-1).m,input.length);
assert.notEqual((await execute(rain,input)).stats[2].value,split.stats[2].value);
assert.equal((await execute(rain,{...input,values:[90,12,0]})).stats[2].value,split.stats[2].value);
const withoutHost='for(const name of ["fetch","process","document","postMessage","require","WebAssembly","XMLHttpRequest","Worker","console","std","os"]) if(name in globalThis)throw Error(name);';
await execute(withoutHost+'globalThis.leak=1;\n'+original,input);
await execute('if(globalThis.leak)throw Error();\n'+original,input);
for(const source of ['','x'.repeat(5201),'x\u0000','\u202e'])assert.throws(()=>checkSource(source));
for(const source of ['return 0;','return (','while(true){}','return "x".repeat(17000);','return {title:"<img>"};']){
 await assert.rejects(execute(source,input));
}
for(const fields of [{html:'x'},{stats:Array(4).fill({name:'x',value:'0'})},{plot:[Infinity]},
 {stops:[{name:'Off road',m:-1}]},{sliders:[{name:'bad',min:0,max:2,step:0,initial:1}]}]){
 assert.throws(()=>validatePanel({...split,...fields},input.length));
}
const baseline=readFileSync(new URL('gallery.json',import.meta.url));
const gallery=JSON.parse(baseline);
for(const entry of [...examples,...gallery]){
 assert.equal(await verifyPanel(entry.source),entry.title);
}
await assert.rejects(verifyPanel('for(;;){}'));
assert.equal(await verifyPanel(original),'Split planner');

const answer=value=>({ok:true,json:async()=>value});
const text='Add a rain loss slider';
const ai=async(url,req)=>{
 assert.equal(url,'https://api.openai.com/v1/responses');
 const body=JSON.parse(req.body);
 assert.equal(body.store,false);
 assert.equal(body.text.format.strict,true);
 assert.equal(body.max_output_tokens,1800);
 assert.deepEqual(JSON.parse(body.input),{request:text,source:original});
 return answer({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify({source:rain})}]}]});
};
assert.equal(await generatePanel(text,original,'fake',ai),rain);

const calls=[];
const candidate=rain.replace('Wet stage planner','Test '+randomBytes(6).toString('hex'));
const github=async(url,req)=>{
 assert.ok(url.startsWith('https://api.github.com/repos/generaljudas/contour-track-painter/'));
 calls.push({url,method:req.method,data:req.body&&JSON.parse(req.body)});
 return answer([{object:{sha:'start'}},{content:baseline.toString('base64'),sha:'file'},{},{},{number:27}][calls.length-1]);
};
await assert.rejects(publishPanel('return null','fake',github));
assert.equal(calls.length,0);
assert.equal(await publishPanel(candidate,'fake',github),27);
assert.equal(calls.length,5);
assert.match(calls[1].url,/\/contents\/community\/studio\/gallery.json\?ref=start$/);
assert.match(calls[2].data.ref,/^refs\/heads\/feature\/workshop-/);
assert.match(calls[3].url,/\/contents\/community\/studio\/gallery.json$/);
assert.equal('refs/heads/'+calls[3].data.branch,calls[2].data.ref);
const next=JSON.parse(Buffer.from(calls[3].data.content,'base64'));
assert.deepEqual(next.slice(0,-1),gallery);
assert.equal(next.at(-1).source,candidate);
assert.equal(calls[4].data.base,'main');
assert.equal(calls[4].data.draft,true);
assert.equal(calls[4].data.head,calls[3].data.branch);

const invite=randomBytes(24).toString('hex');
for(const enabled of [false,true]){
 const db=new DatabaseSync(':memory:');
 const server=pilot({
  WORKSHOP_STUDIO:enabled?'panels':'',WORKSHOP_PUBLISH:'drafts',WORKSHOP_GITHUB_TOKEN:'fake',
  WORKSHOP_INVITES:createHash('sha256').update(invite).digest('hex'),WORKSHOP_BUDGET_CENTS:'2',OPENAI_API_KEY:'fake'
 },db,{
  generatePanel:(t,s,key)=>generatePanel(t,s,key,ai),
  publishPanel:async s=>{assert.equal(s,rain);return 27}
 });
 server.listen(0,'127.0.0.1');await once(server,'listening');
 try{
  const api=data=>fetch('http://127.0.0.1:'+server.address().port+'/api/community',{
   method:'POST',headers:{Authorization:'Bearer '+invite,'Content-Type':'application/json'},body:JSON.stringify(data)
  });
  const request={action:'code',text,source:original};
  const submit={action:'submitPanel',source:rain};
  if(!enabled){
   assert.equal((await api(request)).status,403);
   assert.equal((await api(submit)).status,403);
   continue;
  }
  assert.equal((await api({...request,source:'x'.repeat(5201)})).status,400);
  assert.deepEqual(await (await api(request)).json(),{source:rain});
  assert.equal((await api(request)).status,429);
  assert.deepEqual(await (await api(submit)).json(),{number:27});
  assert.equal((await api(submit)).status,429);
 }finally{server.close();db.close()}
}
console.log('Studio panels, isolation, recovery, budget, disabled routes and draft PR rehearsal passed.');
