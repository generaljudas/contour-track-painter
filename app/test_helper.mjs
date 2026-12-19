import assert from 'node:assert/strict';
import {randomBytes,createHash} from 'node:crypto';
import {once} from 'node:events';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {defaults,describe,localChange,shareLayout,validate,stepTo,zoomFactor} from './ui/helper_model.js';
import {presets} from './ui/helper_presets.js';
import {suggest,publish} from '../helper/providers.mjs';
import {pilot} from '../helper/server.mjs';

const layout={...defaults,step:50,profile:true};
assert.deepEqual(localChange(shareLayout(layout),{...defaults,zoom:'fast'}).patch,layout);
assert.throws(()=>localChange('Contour/layout/1 {"code":"arbitrary"}'));
assert.throws(()=>localChange('Contour/layout/1 {"__proto__":{}}'));
assert.deepEqual(localChange('Give me buttons to jump 50 m at a time and show elevation'),{
 patch:{step:50,profile:true},partial:false
});
assert.deepEqual(localChange('make that 100 m',layout).patch,{step:100});
assert.deepEqual(localChange('step by 0.25 km').patch,{step:250});
assert.deepEqual(localChange('remove jump buttons and hide elevation',layout).patch,{step:0,profile:false});
assert.deepEqual(localChange('bigger tools and compact thumbnails, zoom is too fast').patch,{tools:'large',assets:'compact',zoom:'slow'});
assert.deepEqual(localChange('larger asset labels').patch,{labels:'large'});
assert.deepEqual(localChange('install a track').patch,{});
assert.ok(localChange('highlight selections and install a track').partial);
assert.throws(()=>localChange('jump 3 km'));
assert.throws(()=>localChange('jump 8.5 m'));
assert.equal(stepTo(40,-50,100),0);
assert.equal(stepTo(80,50,100),100);
assert.equal(zoomFactor(123,'normal'),Math.exp(-.16));
assert.ok(zoomFactor(-10,'slow')<zoomFactor(-10,'fast'));
assert.equal(describe(layout).length,2);
for(const settings of [null,{},{...layout,step:-1},{...layout,profile:'no'},{...layout,step:1001},
 {...layout,script:'test'},{...layout,assets:'arbitrary'},{...layout,step:2.2}]){
 assert.throws(()=>validate(settings));
}
for(const preset of presets)validate(preset);

const answer=obj=>({ok:true,json:async()=>obj});
const ai=patch=>async(url,req)=>{
 assert.equal(url,'https://api.openai.com/v1/responses');
 const body=JSON.parse(req.body);
 assert.equal(body.store,false);
 assert.equal(body.text.format.strict,true);
 assert.deepEqual(JSON.parse(body.input),{text:'twice that',layout});
 return answer({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify(patch)}]}]});
};
assert.deepEqual(await suggest('twice that',layout,'fixture',ai({step:100,profile:null,tools:'unchanged'})),{step:100});
await assert.rejects(suggest('twice that',layout,'fixture',ai({step:10000})));
const baseline=readFileSync(new URL('ui/helper_presets.js',import.meta.url));
const calls=[];
const github=async(url,req)=>{
 assert.ok(url.startsWith('https://api.github.com/repos/generaljudas/contour-track-painter/'));
 calls.push({url,method:req.method,data:req.body&&JSON.parse(req.body)});
 return answer([{object:{sha:'base'}},{content:baseline.toString('base64'),sha:'old'},{},{},{number:12}][calls.length-1]);
};
await assert.rejects(publish(defaults,'fixture','navigation',github));
await assert.rejects(publish({...layout,code:'x'},'fixture','navigation',github));
assert.equal(calls.length,0);
const candidate={...layout};
while(presets.some(p=>JSON.stringify(validate(p))===JSON.stringify(candidate)))candidate.step++;
assert.equal(await publish(candidate,'fixture','navigation',github),12);
assert.match(calls[4].data.body,/Finding places/);
assert.match(calls[1].url,/\/contents\/app\/ui\/helper_presets.js\?ref=base$/);
assert.equal(calls[2].data.ref,'refs/heads/'+calls[3].data.branch);
assert.match(calls[3].data.branch,/^feature\/helper-/);
assert.match(calls[3].url,/\/contents\/app\/ui\/helper_presets.js$/);
assert.equal(Buffer.from(calls[3].data.content,'base64').toString(),'export const presets = '+JSON.stringify([...presets,candidate])+';\n');
assert.equal(calls[4].data.head,calls[3].data.branch);
assert.equal(calls[4].data.draft,true);
assert.equal(calls[4].data.base,'main');

const token=randomBytes(32).toString('hex');
const db=new DatabaseSync(':memory:');
const server=pilot({
 HELPER_INVITES:createHash('sha256').update(token).digest('hex'),HELPER_BUDGET_CENTS:'3',
 OPENAI_API_KEY:'fixture',HELPER_GITHUB_TOKEN:'fixture',HELPER_PUBLISH:'drafts'
},db,{classify:async()=> 'allow',suggest:async()=>({step:75}),publish:async()=>12});
server.listen(0,'127.0.0.1');
await once(server,'listening');
try{
 const api=(data,key=token)=>fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
  method:'POST',headers:{'Content-Type':'application/json',authorization:'Bearer '+key},body:JSON.stringify(data)
 });
 assert.equal((await api({action:'status'},'invalid')).status,401);
 assert.deepEqual(await (await api({action:'status'})).json(),{ai:true,submit:true});
 const requests=await Promise.all([1,2].map(()=>api({action:'idea',text:'jump 75m',settings:layout})));
 assert.deepEqual(requests.map(r=>r.status).sort(),[200,429]);
 const submission={action:'submit',settings:candidate,tested:true,benefit:'navigation'};
 assert.equal((await api({...submission,settings:{...layout,script:'x'}})).status,400);
 assert.equal((await api({...submission,tested:false})).status,422);
 assert.equal((await api({...submission,benefit:'__proto__'})).status,422);
 assert.equal((await api(submission)).status,200);
 assert.equal((await api(submission)).status,429);
}finally{server.close();db.close()}
console.log('Contour helper prompts, route controls, preview limits and proposal rehearsal passed.');
