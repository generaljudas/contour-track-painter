import assert from 'node:assert/strict';
import {settings,localIdea,locate,readPin,wheelZoom} from './ui/community_model.js';
import {defaults} from './ui/community_defaults.js';
import {suggest,publish} from '../community/providers.mjs';
import {pilot} from '../community/server.mjs';
import {createHash,generateKeyPairSync,randomBytes,sign} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {once} from 'node:events';

assert.deepEqual(localIdea('larger tools and compact assets'),{tools:'large',assets:'compact'});
assert.deepEqual(localIdea('run a program'),{});
assert.deepEqual(localIdea('slower zoom'),{zoom:'slow'});
assert.equal(wheelZoom(-120,'normal'),Math.exp(.16));
assert.ok(wheelZoom(-120,'slow')<wheelZoom(-120,'fast'));
assert.throws(()=>settings({...defaults,tools:'large;'}));
assert.throws(()=>settings({...defaults,path:'other'}));
assert.throws(()=>settings(JSON.parse('{"__proto__":"large"}'),true));
const pin=readPin('EH1 3042 R tree');
const survey={stage:{showcase:'hafren',length:6500,official:false,source:{
 showcase_edition:'ab4cd6bf379fc13922f79e3b249a43de7764f92772618b1a7293d382fb651ee8'
}},at:s=>[s,0,0,6]};
assert.deepEqual(locate(pin,survey),{x:3082,y:11});
assert.deepEqual(locate(readPin('EH1 0 L stones'),survey),{x:40,y:-11});
assert.equal(readPin('EH1 6200 R finish').asset,undefined);
for(const s of ['EH1 6201 R tree','EH1 4 X tree','EH1 -1 R tree','EH1 1 R file'])assert.throws(()=>readPin(s));
survey.stage.official=true;
assert.throws(()=>locate(pin,survey));
survey.stage.official=false;
survey.stage.source.showcase_edition='wrong';
assert.throws(()=>locate(pin,survey));

const answer=value=>({ok:true,json:async()=>value});
const ai=v=>async(url,request)=>{
 assert.equal(url,'https://api.openai.com/v1/responses');
 const payload=JSON.parse(request.body);
 assert.equal(payload.store,false);
 assert.equal(payload.text.format.strict,true);
 return answer({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify(v)}]}]});
};
assert.deepEqual(await suggest('bigger','test',ai({assets:'large',tools:'unchanged'})),{assets:'large'});
await assert.rejects(()=>suggest('x','test',ai({assets:'invalid'})));

const draft={...defaults,tools:defaults.tools==='large'?'normal':'large'};
const baseline=readFileSync(new URL('ui/community_defaults.js',import.meta.url));
const calls=[];
const number=await publish(draft,'test',async(url,r)=>{
 assert.ok(url.startsWith('https://api.github.com/repos/generaljudas/contour-track-painter/'));
 calls.push([url,r.method,r.body&&JSON.parse(r.body)]);
 return answer([{object:{sha:'abc'}},{sha:'def',content:baseline.toString('base64')},{},{},{number:11}][calls.length-1]);
});
assert.equal(number,11);
assert.equal(calls.length,5);
assert.equal(calls[2][2].sha,'abc');
assert.equal(calls[2][2].ref,'refs/heads/'+calls[4][2].head);
assert.equal(calls[3][2].branch,calls[4][2].head);
assert.equal(calls[4][2].draft,true);
assert.equal(calls[4][2].base,'main');
assert.equal(Buffer.from(calls[3][2].content,'base64').toString(),'export const defaults = '+JSON.stringify(draft)+';\n');

const {privateKey,publicKey}=generateKeyPairSync('ed25519');
const token=randomBytes(32).toString('hex');
const db=new DatabaseSync(':memory:');
const server=pilot({
 WORKSHOP_INVITES:createHash('sha256').update(token).digest('hex'),WORKSHOP_BUDGET_CENTS:'2',
 OPENAI_API_KEY:'fixture',WORKSHOP_GITHUB_TOKEN:'fixture',WORKSHOP_PUBLISH:'drafts',
 DISCORD_PUBLIC_KEY:publicKey.export({type:'spki',format:'der'}).subarray(-32).toString('hex'),
 DISCORD_GUILD:'g',DISCORD_CHANNEL:'c',WORKSHOP_MAP_ORIGIN:'https://example.org'
},db,{suggest:async()=>({tools:'large'}),publish:async()=>11});
server.listen(0,'127.0.0.1');
await once(server,'listening');
try{
 const post=(url,data,headers)=>fetch('http://127.0.0.1:'+server.address().port+url,{
  method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify(data)
 });
 const api=data=>post('/api/community',data,{authorization:'Bearer '+token});
 assert.equal((await post('/api/community',{},{})).status,401);
 assert.deepEqual(await (await api({action:'status'})).json(),{ai:true,submit:true,pins:true});
 const results=await Promise.all([1,2].map(()=>api({action:'idea',text:'big'})));
 assert.deepEqual(results.map(r=>r.status).sort(),[200,429]);
 assert.equal((await api({action:'submit',settings:{...draft,code:'not allowed'}})).status,400);
 assert.equal((await api({action:'submit',settings:draft})).status,200);
 assert.equal((await api({action:'submit',settings:draft})).status,429);
 const discord=async(data,time=Date.now())=>{
  const ts=String(Math.floor(time/1000));
  const signature=sign(null,Buffer.from(ts+JSON.stringify(data)),privateKey).toString('hex');
  return post('/discord',data,{'x-signature-timestamp':ts,'x-signature-ed25519':signature});
 };
 assert.equal((await post('/discord',{type:1},{})).status,401);
 assert.equal((await discord({type:1},0)).status,401);
 assert.deepEqual(await (await discord({type:1})).json(),{type:1});
 const member={guild_id:'g',channel_id:'c',member:{user:{id:'u'}}};
 const response=await (await discord({...member,type:2,data:{name:'stage',options:[
  {name:'metres',value:3042},{name:'side',value:'R'},{name:'idea',value:'tree'}
 ]}})).json();
 assert.equal(response.data.flags,64);
 const share={...member,type:3,data:{custom_id:response.data.components[0].components[0].custom_id}};
 const pins=async()=> (await (await api({action:'pins'})).json()).pins;
 assert.deepEqual(await pins(),[]);
 await discord({...share,member:{user:{id:'v'}}});
 assert.deepEqual(await pins(),[]);
 assert.equal((await (await discord(share)).json()).data.flags,0);
 await discord(share);
 assert.deepEqual(await pins(),['EH1 3042 R tree']);
 const card=await (await discord({...member,type:2,data:{name:'pit'}})).json();
 assert.equal(card.data.flags,0);
 const open={...member,type:3,data:{custom_id:card.data.components[0].components[0].custom_id}};
 const wrong=await (await discord({...open,channel_id:'wrong'})).json();
 assert.equal(wrong.data.components.length,0);
 async function pass(event){
  const result=await (await discord(event)).json();
  assert.equal(result.data.flags,64);
  const link=result.data.components[0].components[0].url;
  assert.match(link,/^https:\/\/example\.org\/pit#[a-f0-9]{64}$/);
  return {authorization:'Bearer '+link.split('#')[1]};
 }
 const auth=await pass(open);
 const page=await fetch('http://127.0.0.1:'+server.address().port+'/pit');
 assert.match(await page.text(),/const demo=false;\s*const road=\[\[0,0,0\]/);
 assert.equal((await post('/api/community',{action:'status'},auth)).status,401);
 assert.equal((await post('/pit',{action:'list'},{})).status,401);
 assert.equal((await post('/pit',{action:'submit'},auth)).status,401);
 assert.equal((await post('/pit',{action:'share',code:'EH1 7000 R tree'},auth)).status,400);
 const idea={action:'share',code:'EH1 4160 L stones'};
 const preview=await (await post('/pit',idea,auth)).json();
 assert.deepEqual(preview.pins[0],{code:idea.code,mine:true});
 await post('/pit',idea,auth);
 assert.deepEqual(await pins(),[idea.code,'EH1 3042 R tree']);
 const friend=await pass({...open,member:{user:{id:'friend'}}});
 assert.deepEqual((await (await post('/pit',{action:'list'},friend)).json()).pins[0],{code:idea.code,mine:false});
 await pass(open);
 assert.equal((await post('/pit',idea,auth)).status,401);
 db.exec('UPDATE tickets SET expires=0');
 assert.equal((await post('/pit',idea,friend)).status,401);
}finally{server.close();db.close()}
console.log('Workshop settings, budget, signed Discord pins and draft PR rehearsal passed.');
