import {planWorkspace} from './workspace.mjs';
import {AllowanceError} from './reasoning.mjs';
import {createHmac,randomBytes} from 'node:crypto';
import {isIP} from 'node:net';
import {classify,localDecision,decisions} from './scope.mjs';
import {guidance} from '../app/ui/wizard_brief.js';
import {allowanceTables,allowance,recordProgress} from './allowance.mjs';

const day=86400000;
const minute=60000;

export function guardTables(db){
 db.exec(
  "CREATE TABLE IF NOT EXISTS guard_attempts(member TEXT NOT NULL, network TEXT NOT NULL, at INTEGER NOT NULL);"+
  "CREATE INDEX IF NOT EXISTS guard_member ON guard_attempts(member,at);"+
  "CREATE INDEX IF NOT EXISTS guard_network ON guard_attempts(network,at);"+
  "CREATE TABLE IF NOT EXISTS guard_strikes(member TEXT NOT NULL, at INTEGER NOT NULL, kind TEXT NOT NULL);"+
  "CREATE INDEX IF NOT EXISTS guard_strike_member ON guard_strikes(member,at);"+
  "CREATE TABLE IF NOT EXISTS guard_suspensions(member TEXT PRIMARY KEY, at INTEGER NOT NULL, until INTEGER NOT NULL, reason TEXT NOT NULL);"+
  "CREATE TABLE IF NOT EXISTS guard_trusted(member TEXT PRIMARY KEY);"+
  "CREATE TABLE IF NOT EXISTS guard_settings(name TEXT PRIMARY KEY, value TEXT NOT NULL);"
 );
 allowanceTables(db);
}
export function suspend(db,member,until,reason,at=Date.now()){
 db.prepare("INSERT INTO guard_suspensions VALUES (?,?,?,?) ON CONFLICT(member) DO UPDATE SET at=excluded.at,until=excluded.until,reason=excluded.reason WHERE guard_suspensions.reason!='owner' OR excluded.reason='owner'")
  .run(member,at,until,reason);
 db.prepare('DELETE FROM guard_strikes WHERE member=?').run(member);
}
export function release(db,member){
 db.prepare('DELETE FROM guard_suspensions WHERE member=?').run(member);
 db.prepare('DELETE FROM guard_strikes WHERE member=?').run(member);
}

function canonicalIp(address){
 if(typeof address!=='string'||!isIP(address))return null;
 if(address.toLowerCase().startsWith('::ffff:')&&isIP(address.slice(7))===4)return address.slice(7);
 if(isIP(address)===4)return address;
 return new URL('http://['+address+']/').hostname.slice(1,-1);
}
export function clientIp(req,trustProxy){
 const peer=canonicalIp(req.socket.remoteAddress);
 if(!trustProxy)return peer;
 if(peer!=='127.0.0.1'&&peer!=='::1')return null;
 // ngrok appends its own value after any headers supplied by the client.
 if(trustProxy==='ngrok'){
  const last=name=>req.headers[name]?.split(',').at(-1).trim();
  if(last('x-forwarded-proto')!=='https')return null;
  return canonicalIp(last('x-forwarded-for'));
 }
 // A configured local reverse proxy must replace this header, not append to
 // it. Never trust X-Forwarded-For supplied by a contributor.
 return canonicalIp(req.headers['x-contour-client-ip']);
}

export function guardrails(config,db,providers,reserve,now=Date.now){
 guardTables(db);
 db.prepare('INSERT OR IGNORE INTO guard_settings VALUES (?,?)').run('network-key',randomBytes(32).toString('hex'));
 const secret=Buffer.from(db.prepare('SELECT value FROM guard_settings WHERE name=?').get('network-key').value,'hex');
 const network=address=>createHmac('sha256',secret).update(address).digest('hex');
 const active=new Set();
 const decide=providers.classify||classify;
 const problem=(status,message)=>({status,message});
 function blocked(member){
  const row=db.prepare('SELECT * FROM guard_suspensions WHERE member=?').get(member);
  if(!row)return null;
  if(row.until===0)return problem(403,'Wizard access has been suspended. Contact the Contour team.');
  if(row.until>now())return problem(403,'Wizard access is suspended until '+new Date(row.until).toISOString()+'. Contact the Contour team if this seems wrong.');
  return null;
 }
 function begin(member,address,planning=false){
  const suspension=blocked(member);
  if(suspension)return suspension;
  if(active.has(member)||active.size>=3)return problem(429,'The Wizard is busy. Try again shortly.');
  const time=now(),prefix=planning?'chat:':'',bucket=prefix+member,key=prefix+network(address);
  db.prepare('DELETE FROM guard_attempts WHERE at<?').run(time-day);
  db.prepare('DELETE FROM guard_strikes WHERE at<?').run(time-day);
  const countMember=since=>db.prepare('SELECT count(*) AS n FROM guard_attempts WHERE member=? AND at>=?').get(bucket,since).n;
  const countNetwork=since=>db.prepare('SELECT count(*) AS n FROM guard_attempts WHERE network=? AND at>=?').get(key,since).n;
  if(countMember(time-minute)>=(planning?12:4))
   return problem(429,'Your Wizard minute limit has been reached. Try again shortly.');
  const quota=allowance(db,member,time);
  if(!planning&&!quota.remaining)
   return problem(429,'Your daily Wizard limit has been reached. Request extra attempts from the allowance panel.');
  if(countMember(time-day)>=(planning?120:quota.limit+20))
   return problem(429,'Daily idea check limit reached. Try later or use local Quick tweaks.');
  if(countNetwork(time-minute)>=(planning?60:30)||countNetwork(time-day)>=(planning?500:100))
   return problem(429,'The Wizard request limit for this network has been reached. Try again later.');
  db.prepare('INSERT INTO guard_attempts VALUES (?,?,?)').run(bucket,key,time);
  active.add(member);
  return null;
 }
 function strike(member,kind){
  const time=now();
  db.prepare('INSERT INTO guard_strikes VALUES (?,?,?)').run(member,time,kind);
  const count=db.prepare('SELECT count(*) AS n FROM guard_strikes WHERE member=? AND at>=?').get(member,time-day).n;
  if(count>=3){
   const previous=db.prepare('SELECT at,reason FROM guard_suspensions WHERE member=?').get(member);
   const days=previous?.reason==='automatic'&&time-previous.at<30*day?7:1;
   suspend(db,member,time+days*day,'automatic',time);
   return blocked(member);
  }
  return problem(422,'Contour Wizard is for changes to the app and rally stages. '+(3-count)+' more rejected off-topic or abusive requests may suspend access.');
 }
 async function screen(member,text,context){
  let decision=localDecision(text,context),advice;
  if(!decision&&context.workspace){
   try{
    const plan=await planWorkspace(text,context.context,config.OPENAI_API_KEY,{
     meter:cents=>reserve.model(member,cents),fetcher:providers.workspaceFetch
    });
    const suspension=blocked(member);
    if(suspension)return suspension;
    if(plan.decision==='off_topic'||plan.decision==='abuse')return strike(member,plan.decision);
    const {reply,actions,proposal,revise,intent}=plan;
    return {reply,actions,proposal,revise,intent};
   }catch(error){
    if(error instanceof AllowanceError)return problem(429,error.message);
    return problem(503,'I couldn’t finish planning that change. Please try again.');
   }
  }
  if(!decision){
   if(!reserve(member,context.chat?'plan':'screen',null))return problem(429,'The shared Wizard allowance has been reached.');
   try{
    decision=await decide(text,context,config.OPENAI_API_KEY);
    if(context.chat&&decision?.decision){
     advice=decision;decision=advice.decision;
     if(typeof advice.reply!=='string'||typeof advice.proposal!=='string'||advice.reply.length>2000||advice.proposal.length>480)throw Error('Invalid suggestion.');
    }
    if(!decisions.includes(decision))throw Error('Invalid decision.');
   }catch{return problem(503,'The Wizard could not check your request. Try again later.')}
  }
  const suspension=blocked(member);
  if(suspension)return suspension;
  if(context.chat&&advice&&decision!=='off_topic'&&decision!=='abuse'){
   const {reply,proposal}=advice;
   if(reply.trim()){
    const preview=typeof advice.preview==='string'&&advice.preview.length<=120&&advice.preview;
    return {reply,proposal,...(preview?{preview}:{})};
   }
  }
  if(decision==='allow')return null;
  if(decision==='advanced'&&context.mode==='feature'&&db.prepare('SELECT 1 FROM guard_trusted WHERE member=?').get(member))return null;
  if(Object.hasOwn(guidance,decision))return {guide:decision};
  return strike(member,decision);
 }
 return {blocked,begin,end:member=>active.delete(member),screen,
  progress:(member,title)=>recordProgress(db,member,title,now())};
}
