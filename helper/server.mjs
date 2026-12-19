import {createServer} from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {mkdirSync} from 'node:fs';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {publish,suggest} from './providers.mjs';
import {describe,validate} from '../app/ui/helper_model.js';
import {presets} from '../app/ui/helper_presets.js';
import {featureJobs} from './features.mjs';

const hash=v=>createHash('sha256').update(v).digest('hex');
const day=86400000;
export function pilot(config,db,providers={publish,suggest}){
 const invites=new Set((config.HELPER_INVITES||'').split(',').filter(Boolean));
 if([...invites].some(s=>!/^([a-f0-9]{64})$/.test(s)))throw Error('Use SHA-256 invitation digests.');
 const budget=Number(config.HELPER_BUDGET_CENTS||0);
 if(!Number.isInteger(budget)||budget<0||budget>10000)throw Error('Pilot budget must be 0–10000 cents.');
 const ai=!!config.OPENAI_API_KEY && budget>0;
 const coding=config.HELPER_CODE==='enabled'&&budget>0&&(ai||!!providers.generate);
 const submit=config.HELPER_PUBLISH==='drafts' && !!config.HELPER_GITHUB_TOKEN;
 db.exec('CREATE TABLE IF NOT EXISTS usage(member TEXT, action TEXT, at INTEGER, fingerprint TEXT)');
 const count=(member,action,since)=>db.prepare(
  'SELECT count(*) AS n FROM usage WHERE action=? AND at>=? AND (member=? OR ? IS NULL)'
 ).get(action,since,member,member).n;
 // Reserve before I/O. A failed request still counts. One owner process per database.
 function reserve(member,action,fingerprint){
  const since=Date.now()-day;
  if(action==='idea'||action==='code'){
   const spent=2*count(null,'idea',0)+15*count(null,'code',0);
   if(spent+(action==='code'?15:2)>budget||
      count(member,'idea',since)+count(member,'code',since)>=20)return false;
  }else if(!submit || count(member,action,since)>=2 || count(null,action,since)>=6 ||
    db.prepare('SELECT 1 FROM usage WHERE fingerprint=? AND at>=?').get(fingerprint,since))return false;
  db.prepare('INSERT INTO usage VALUES (?,?,?,?)').run(member,action,Date.now(),fingerprint);
  return true;
 }
 const features=featureJobs(config,providers,reserve);
 return createServer(async(req,res)=>{
  const reply=(n,obj)=>{res.writeHead(n,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(obj))};
  const reject=(n,error)=>reply(n,{error});
  if(req.method!=='POST'||req.url!=='/api/helper')return reject(404,'Unknown route.');
  if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))return reject(415,'Expected JSON.');
  const member=hash(req.headers.authorization?.match(/^Bearer ([a-zA-Z0-9_-]{32,128})$/)?.[1]||'');
  if((member===hash('')||!invites.has(member)))return reject(401,'Invalid invitation.');
  try{
   let size=0;
   const chunks=[];
   for await(const chunk of req){
    size+=chunk.length;
    if(size>4096)return reject(413,'Too large.');
    chunks.push(chunk);
   }
   const raw=Buffer.concat(chunks);
   const data=JSON.parse(raw.toString());
   if(data.action==='status')return reply(200,{ai,submit,...(coding?{coding:true}:{})});
   if(coding&&['create','result','review'].includes(data.action))return await features(member,data,reply,reject,submit);
   if(data.action==='idea'&&ai){
    if(typeof data.text!=='string'||!data.text.trim()||data.text.length>240)return reject(400,'Describe a change in at most 240 characters.');
    const settings=validate(data.settings);
    if(!reserve(member,'idea',null))return reject(429,'Preview budget or daily limit reached.');
    try{return reply(200,{patch:validate(await providers.suggest(data.text,settings,config.OPENAI_API_KEY),true)})}
    catch{return reject(422,'No supported change. Try the local examples.')}
   }
   if(data.action==='submit'&&submit){
    const settings=validate(data.settings);
    const label=describe(settings).join(', ');
    if(!label||presets.some(p=>JSON.stringify(validate(p))===JSON.stringify(settings)))return reject(409,'Choose a new layout.');
    if(!reserve(member,'submit',hash(label)))return reject(429,'Duplicate idea or daily proposal limit reached.');
    try{return reply(200,{number:await providers.publish(settings,config.HELPER_GITHUB_TOKEN)})}
    catch{return reject(502,'Check GitHub before retrying. The host must match the gallery on main.')}
   }
   reject(403,'Action disabled.');
  }catch{reject(400,'Invalid request.')}
 });
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
 const dir=new URL('../.local/helper/',import.meta.url);
 mkdirSync(dir,{recursive:true});
 const server=pilot(process.env,new DatabaseSync(fileURLToPath(new URL('pilot.sqlite',dir))));
 server.listen(4181,'127.0.0.1',()=>console.log('Helper API listening on loopback port 4181.'));
}
