import {createServer} from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {mkdirSync} from 'node:fs';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {publish,suggest} from './providers.mjs';
import {describe,validate} from '../app/ui/helper_model.js';
import {presets} from '../app/ui/helper_presets.js';
import {editorJobs} from './editor.mjs';
import {featureJobs} from './features.mjs';
import {guardrails,clientIp} from './guardrails.mjs';
import {loadReference} from './reference.mjs';
import {spent,reserveModel} from './reasoning.mjs';
import {benefits} from '../app/ui/wizard_brief.js';

const hash=v=>createHash('sha256').update(v).digest('hex');
const day=86400000;
export function pilot(config,db,providers={publish,suggest}){
 db.exec('PRAGMA busy_timeout=5000');
 const invites=new Set((config.HELPER_INVITES||'').split(',').filter(Boolean));
 if([...invites].some(s=>!/^([a-f0-9]{64})$/.test(s)))throw Error('Use SHA-256 invitation digests.');
 const budget=Number(config.HELPER_BUDGET_CENTS||0);
 if(!Number.isInteger(budget)||budget<0||budget>10000)throw Error('Pilot budget must be 0–10000 cents.');
 const ai=!!config.OPENAI_API_KEY && budget>0;
 const coding=config.HELPER_CODE==='enabled'&&budget>0&&(ai||!!providers.generate);
 const chat=coding&&ai;
 const experimental=chat&&config.HELPER_EDITOR==='enabled';
 const submit=config.HELPER_PUBLISH==='drafts' && !!config.HELPER_GITHUB_TOKEN;
 const count=(member,action,since)=>db.prepare(
  'SELECT count(*) AS n FROM usage WHERE action=? AND at>=? AND (member=? OR ? IS NULL)'
 ).get(action,since,member,member).n;
 // Reserve before I/O. A failed request still counts. One owner process per database.
 function reserve(member,action,fingerprint){
  const since=Date.now()-day;
  if(['screen','idea','code','plan'].includes(action)){
   const cost={screen:1,idea:2,code:fingerprint==='editor'?45:fingerprint==='metered'?0:15,plan:5}[action];
   if(spent(db)+cost>budget)return false;
  }else if(!submit || count(member,action,since)>=2 || count(null,action,since)>=6 ||
    db.prepare('SELECT 1 FROM usage WHERE fingerprint=? AND at>=?').get(fingerprint,since))return false;
  db.prepare('INSERT INTO usage VALUES (?,?,?,?)').run(member,action,Date.now(),fingerprint);
  return true;
 }
 reserve.model=(member,cents)=>reserveModel(db,budget,member,cents);
 const guard=guardrails(config,db,{...providers,reference:providers.reference??loadReference()},reserve);
 const features=featureJobs(config,providers,reserve,guard);
 const editor=experimental&&editorJobs(config,db,providers,reserve,guard);
 const sponsored=config.HELPER_ACCESS==='sponsored';
 const trustProxy=config.HELPER_TRUST_PROXY==='ngrok'?'ngrok':config.HELPER_TRUST_PROXY==='1';
 return createServer(async(req,res)=>{
  const reply=(n,obj)=>{res.writeHead(n,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(obj))};
  const reject=(n,error)=>reply(n,{error});
  if(req.method!=='POST'||req.url!=='/api/helper')return reject(404,'Unknown route.');
  if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))return reject(415,'Expected JSON.');
  const token=req.headers.authorization?.match(/^Bearer ([a-zA-Z0-9_-]{32,128})$/)?.[1]||'';
  const member=hash(token);
  // Installation IDs give anonymous users separate counters. Anyone can
  // generate another ID, so network and shared limits always apply.
  if(!invites.has(member)&&!(sponsored&&/^ctw1_[a-f0-9]{64}$/.test(token)))
   return reject(401,'Wizard access unavailable.');
  const address=clientIp(req,trustProxy);
  if(trustProxy==='ngrok'&&!address)return reject(403,'HTTPS tunnel required.');
  let admitted=false;
  try{
   let size=0;
   const chunks=[];
   for await(const chunk of req){
    size+=chunk.length;
    if(size>2500000)return reject(413,'Too large.');
    chunks.push(chunk);
   }
   const raw=Buffer.concat(chunks);
   const data=JSON.parse(raw.toString());
   const planning=data.action==='plan'||(experimental&&data.action==='design');
   if(!planning&&size>(data.action==='createTool'?65536:4096))return reject(413,'Too large.');
   if(data.action==='status')return reply(200,{ai,submit,...(coding?{coding:true,personalTools:1}:{}),...(chat?{chat:true,workspace:2,images:1,roadEditor:1,stageGenerator:1}:{}),...(experimental?{experimental:true,editorRequests:true}:{})});
   // Earlier clients can query status without collecting names or notes.
   if(['quota','requestAllowance'].includes(data.action)&&(ai||coding))
    return reply(200,{unlimited:true,suspended:!!guard.blocked(member)});
   const workspace=data.action==='plan'&&typeof data.context==='string'&&data.context.startsWith('Contour workspace v2\n');
   const images=data.images??[];
   if(!Array.isArray(images)||images.length>2||images.some(value=>
      typeof value!=='string'||value.length>1050000||!/^data:image\/jpeg;base64,\/9j\/[A-Za-z0-9+/]+={0,2}$/.test(value))||
      (images.length&&!(workspace&&chat)))return reject(400,'Choose up to two smaller images for Wizard chat.');
   if(!images.length&&size>300000)return reject(413,'Too large.');
   if(planning&&chat&&(typeof data.context!=='string'||data.context.length>(workspace?64000:32000)))
    return reject(400,'Shorten the previous idea.');
   if((chat&&planning)||(experimental&&data.action==='experiment')||(coding&&['create','createTool'].includes(data.action))||(ai&&data.action==='idea')){
    const max=planning?3000:data.action==='createTool'?2000:data.action==='experiment'?1000:data.action==='idea'?240:480;
    if(typeof data.text!=='string'||!data.text.trim()||data.text.length>max)return reject(400,'Describe a change in at most '+max+' characters.');
    if(!address)return reject(400,'The Wizard could not identify the network. Contact the Contour team.');
    const denied=guard.begin(member,address,planning);
    if(denied)return reject(denied.status,denied.message);
    admitted=true;
   }
   if(chat&&planning){
    const result=await guard.screen(member,data.text,{mode:data.action==='design'?'editor':'feature',chat:true,workspace,images,context:workspace?data.context.slice('Contour workspace v2\n'.length):data.context});
    if(result?.status)return reject(result.status,result.message);
    return reply(200,result||{guide:'clarify'});
   }
   if(experimental&&['experiment','experimentResult','propose'].includes(data.action))
    return await editor(member,data,reply,reject);
   if(['submit','review'].includes(data.action)){
    const denied=guard.blocked(member);
    if(denied)return reject(denied.status,denied.message);
    if(data.tested!==true||typeof data.benefit!=='string'||!Object.hasOwn(benefits,data.benefit))
     return reject(422,'Try this version first and choose what it improved.');
   }
   if(coding&&['create','createTool','result','review'].includes(data.action))return await features(member,data,reply,reject,submit);
   if(data.action==='idea'&&ai){
    const settings=validate(data.settings);
    const denied=await guard.screen(member,data.text,{mode:'layout'});
    if(denied?.guide)return reply(200,denied);
    if(denied)return reject(denied.status,denied.message);
    if(!reserve(member,'idea',null))return reject(429,'The sponsor’s shared budget has been reached.');
    try{
     const patch=validate(await providers.suggest(data.text,settings,config.OPENAI_API_KEY),true);
     return reply(200,{patch});
    }
    catch{return reject(422,'No supported change. Try the local examples.')}
   }
   if(data.action==='submit'&&submit){
    const settings=validate(data.settings);
    const label=describe(settings).join(', ');
    if(!label||presets.some(p=>JSON.stringify(validate(p))===JSON.stringify(settings)))return reject(409,'Choose a new layout.');
    if(!reserve(member,'submit',hash(label)))return reject(429,'Duplicate idea or daily proposal limit reached.');
    try{return reply(200,{number:await providers.publish(settings,config.HELPER_GITHUB_TOKEN,data.benefit)})}
    catch{return reject(502,'Check GitHub before retrying. The host must match the gallery on main.')}
   }
   reject(403,'Action disabled.');
  }catch{if(!res.headersSent)reject(400,'Invalid request.')}
  finally{if(admitted)guard.end(member)}
 });
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
 const dir=new URL('../.local/helper/',import.meta.url);
 mkdirSync(dir,{recursive:true});
 const server=pilot(process.env,new DatabaseSync(fileURLToPath(new URL('pilot.sqlite',dir))));
 server.listen(4181,'127.0.0.1',()=>console.log('Helper API listening on loopback port 4181.'));
}
