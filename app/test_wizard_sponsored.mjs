import assert from 'node:assert/strict';
import {once} from 'node:events';
import {DatabaseSync} from 'node:sqlite';
import {randomBytes} from 'node:crypto';
import {defaults} from './ui/helper_model.js';
import {library} from './ui/wizard_library.js';
import {pilot} from '../helper/server.mjs';
import {clientIp} from '../helper/guardrails.mjs';

let raw=null;
const storage={getItem:()=>raw,setItem:(_,data)=>{raw=data}};
const tools=library(storage);
const feature={title:'My tool',source:'return {view:h("p",null,"Ready")};'};
tools.keep({...feature,id:'private',road:[1,2]});tools.keep(feature);
assert.deepEqual(library(storage).read(),[feature]);
tools.remove(feature);
assert.deepEqual(tools.read(),[]);
assert.throws(()=>tools.keep({title:'<img>',source:'1'}));
for(let i=0;i<20;i++)tools.keep({...feature,title:'Tool '+i});
assert.throws(()=>tools.keep(feature));
assert.equal(tools.read().length,20);
raw='[{"title":"Injected"}]';
assert.throws(()=>tools.read());

const headers={'x-forwarded-for':'198.51.100.1, 192.0.2.1','x-forwarded-proto':'http, https'};
assert.equal(clientIp({socket:{remoteAddress:'127.0.0.1'},headers},'ngrok'),'192.0.2.1');
assert.equal(clientIp({socket:{remoteAddress:'203.0.113.1'},headers},'ngrok'),null);
const db=new DatabaseSync(':memory:');
let calls=0;
const server=pilot({
 OPENAI_API_KEY:'fixture',HELPER_CODE:'enabled',HELPER_BUDGET_CENTS:'3',
 HELPER_ACCESS:'sponsored',HELPER_TRUST_PROXY:'ngrok'
},db,{classify:async()=> 'allow',suggest:async()=>{calls++;return {step:45}}});
server.listen(0,'127.0.0.1');
await once(server,'listening');
try{
 const client=()=> 'ctw1_'+randomBytes(32).toString('hex');
 const a=client(),b=client();
 const api=(who,data,proxy=headers)=>fetch('http://127.0.0.1:'+server.address().port+'/api/helper',{
  method:'POST',headers:{'content-type':'application/json',authorization:'Bearer '+who,...proxy},
  body:JSON.stringify(data)
 });
 assert.equal((await api(a,{action:'status'},{})).status,403);
 assert.equal((await api(a,{action:'status'},{...headers,'x-forwarded-proto':'http'})).status,403);
 assert.equal((await api('bad',{action:'quota'})).status,401);
 const idea={action:'idea',settings:defaults,text:'Jump 45 m'};
 assert.equal((await api(a,idea)).status,200);
 assert.equal((await (await api(a,{action:'quota'})).json()).unlimited,true);
 assert.equal((await (await api(b,{action:'quota'})).json()).unlimited,true);
 assert.equal((await api(b,idea)).status,429);
 assert.equal(calls,1);
 assert.equal(db.prepare('SELECT count(*) AS n FROM usage WHERE member IN (?,?)').get(a,b).n,0);
}finally{server.close();db.close()}
console.log('Sponsored desktop identity, tunnel address, cross-installation budget and saved tools passed.');
