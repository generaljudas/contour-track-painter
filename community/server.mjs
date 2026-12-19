import {createServer} from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {mkdirSync} from 'node:fs';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {discord} from './discord.mjs';
import {pit} from './pit.mjs';
import {generatePanel,invent,propose,publish,publishPanel,suggest} from './providers.mjs';
import {checkSource} from '../app/ui/studio_contract.js';
import {checkTool} from '../app/ui/road_rules.js';
import {communityTools} from '../app/ui/road_tools.js';
import {describe,settings} from '../app/ui/community_model.js';

const hash=v=>createHash('sha256').update(v).digest('hex');
const day=86400000;
export function pilot(config,db,providers={publish,suggest,invent,propose,generatePanel,publishPanel}){
 const studio=config.WORKSHOP_STUDIO==='panels';
 const invites=new Set((config.WORKSHOP_INVITES||'').split(',').filter(Boolean));
 if([...invites].some(s=>!/^([a-f0-9]{64})$/.test(s)))throw Error('Use SHA-256 invitation digests.');
 const budget=Number(config.WORKSHOP_BUDGET_CENTS||0);
 if(!Number.isInteger(budget)||budget<0||budget>10000)throw Error('Pilot budget must be 0–10000 cents.');
 const ai=!!config.OPENAI_API_KEY && budget>0;
 const submit=config.WORKSHOP_PUBLISH==='drafts' && !!config.WORKSHOP_GITHUB_TOKEN;
 const board=config.DISCORD_PUBLIC_KEY&&pit(db,config.WORKSHOP_MAP_ORIGIN);
 const hook=config.DISCORD_PUBLIC_KEY && discord(db,{
  publicKey:config.DISCORD_PUBLIC_KEY,guild:config.DISCORD_GUILD,channel:config.DISCORD_CHANNEL,board
 });
 db.exec('CREATE TABLE IF NOT EXISTS usage(member TEXT, action TEXT, at INTEGER, fingerprint TEXT)');
 const count=(member,action,since)=>db.prepare(
  'SELECT count(*) AS n FROM usage WHERE action=? AND at>=? AND (member=? OR ? IS NULL)'
 ).get(action,since,member,member).n;
 // Reserve before I/O. A failed request still counts. One owner process per database.
 function reserve(member,action,fingerprint){
  const since=Date.now()-day;
  if(action==='idea'){
   // 2 US cents per constrained request, cumulative across restarts, no automatic reset.
   if(!ai || (count(null,action,0)+1)*2>budget || count(member,action,since)>=20)return false;
  }else if(!submit || count(member,action,since)>=2 || count(null,action,since)>=6 ||
    db.prepare('SELECT 1 FROM usage WHERE fingerprint=? AND at>=?').get(fingerprint,since))return false;
  db.prepare('INSERT INTO usage VALUES (?,?,?,?)').run(member,action,Date.now(),fingerprint);
  return true;
 }
 return createServer(async(req,res)=>{
  const reply=(n,obj)=>{res.writeHead(n,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(obj))};
  const reject=(n,error)=>reply(n,{error});
  const map=board&&req.url==='/pit';
  if(map&&req.method==='GET'){
   res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
    'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff',
    'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"});
   return res.end(board.html);
  }
  if(req.method!=='POST'||(!map&&!['/discord','/api/community'].includes(req.url)))return reject(404,'Unknown route.');
  if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))return reject(415,'Expected JSON.');
  const isDiscord=req.url==='/discord';
  const member=hash(req.headers.authorization?.match(/^Bearer ([a-zA-Z0-9_-]{32,128})$/)?.[1]||'');
  if(!map&&!isDiscord && (member===hash('')||!invites.has(member)))return reject(401,'Invalid invitation.');
  try{
   let size=0;
   const chunks=[];
   for await(const chunk of req){
    size+=chunk.length;
    if(size>(isDiscord?65536:studio?14000:4096))return reject(413,'Too large.');
    chunks.push(chunk);
   }
   const raw=Buffer.concat(chunks);
   if(isDiscord){
    const result=hook?.(req.headers,raw);
    return result?reply(200,result):reject(401,'Invalid interaction.');
   }
   const data=JSON.parse(raw.toString());
   if(map){
    const result=board.handle(req.headers.authorization,data);
    return result?reply(result.error?429:200,result):reject(401,'Open the bend again from Discord.');
   }
   if(data.action==='status')return reply(200,{ai,submit,pins:!!hook,...(studio?{studio}:{})});
   if(data.action==='pins'&&hook){
    const pins=db.prepare('SELECT code FROM pins WHERE accepted>? ORDER BY accepted DESC LIMIT 30').all(Date.now()-30*day);
    return reply(200,{pins:pins.map(row=>row.code)});
   }
   if((data.action==='idea'||data.action==='invent'||(studio&&data.action==='code')) && ai){
    if(typeof data.text!=='string'||!data.text.trim()||data.text.length>240)return reject(400,'Describe the UI in 240 characters or less.');
    if(data.action==='code')checkSource(data.source);
    if(!reserve(member,'idea',null))return reject(429,'Pilot budget or daily limit reached.');
    if(data.action==='code'){
     try{return reply(200,{source:checkSource(await providers.generatePanel(data.text,data.source,config.OPENAI_API_KEY))})}
     catch{return reject(422,'No panel returned. Try a smaller change.')}
    }
    if(data.action==='invent'){
     try{return reply(200,{tool:checkTool(await providers.invent(data.text,config.OPENAI_API_KEY))})}
     catch{return reject(422,'No usable rule. Describe the road feature you want to find.')}
    }
    try{return reply(200,{patch:await providers.suggest(data.text,config.OPENAI_API_KEY)})}
    catch{return reject(422,'No supported AI preview. Try the local controls.')}
   }
   if(data.action==='submitPanel' && studio && submit){
    const source=checkSource(data.source);
    if(!reserve(member,'submit',hash('panel:'+source)))return reject(429,'Duplicate panel or daily PR limit reached.');
    try{return reply(200,{number:await providers.publishPanel(source,config.WORKSHOP_GITHUB_TOKEN)})}
    catch{return reject(422,'Check the panel on other roads, the gallery version and GitHub before retrying.')}
   }
   if(data.action==='propose' && submit){
    const tool=checkTool(data.tool);
    if(communityTools.some(t=>t.title===tool.title))return reject(409,'Pick a different tool name.');
    if(!reserve(member,'submit',hash('tool:'+tool.title.toLowerCase())))return reject(429,'Duplicate title or daily PR limit reached.');
    try{return reply(200,{number:await providers.propose(tool,config.WORKSHOP_GITHUB_TOKEN)})}
    catch{return reject(502,'Check GitHub before retrying. The host must match public main.')}
   }
   if(data.action==='submit' && submit){
    const checked=settings(data.settings);
    const label=describe(checked);
    if(!label)return reject(400,'Choose a change first.');
    if(!reserve(member,'submit',hash(label)))return reject(429,'Duplicate change or daily PR limit reached.');
    try{return reply(200,{number:await providers.publish(checked,config.WORKSHOP_GITHUB_TOKEN)})}
    catch{return reject(502,'Check public branches and PRs before retrying. The host may need an update.')}
   }
   reject(403,'Action disabled.');
  }catch{reject(400,'Invalid request.')}
 });
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
 const dir=new URL('../.local/workshop/',import.meta.url);
 mkdirSync(dir,{recursive:true});
 const server=pilot(process.env,new DatabaseSync(fileURLToPath(new URL('pilot.sqlite',dir))));
 server.listen(4179,'127.0.0.1',()=>console.log('Workshop API listening on loopback port 4179.'));
}
