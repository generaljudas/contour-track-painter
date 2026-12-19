import {randomBytes} from 'node:crypto';

const day=86400000;
export const defaultDailyLimit=20;
export function allowanceTables(db){
 db.exec(
  "CREATE TABLE IF NOT EXISTS usage(member TEXT, action TEXT, at INTEGER, fingerprint TEXT);"+
  "CREATE INDEX IF NOT EXISTS usage_member ON usage(member,at);"+
  "CREATE TABLE IF NOT EXISTS allowance_grants(member TEXT PRIMARY KEY, daily_limit INTEGER NOT NULL, expires INTEGER NOT NULL);"+
  "CREATE TABLE IF NOT EXISTS allowance_requests(id TEXT PRIMARY KEY, member TEXT NOT NULL, nickname TEXT NOT NULL, note TEXT NOT NULL, at INTEGER NOT NULL, status TEXT NOT NULL, used INTEGER NOT NULL, successful INTEGER NOT NULL, latest TEXT NOT NULL, reviewed INTEGER, approved_limit INTEGER, approved_until INTEGER);"+
  "CREATE INDEX IF NOT EXISTS allowance_member ON allowance_requests(member,at);"+
  "CREATE UNIQUE INDEX IF NOT EXISTS allowance_pending ON allowance_requests(member) WHERE status='pending';"+
  "CREATE TABLE IF NOT EXISTS allowance_progress(member TEXT NOT NULL, at INTEGER NOT NULL, title TEXT NOT NULL);"+
  "CREATE INDEX IF NOT EXISTS allowance_progress_member ON allowance_progress(member,at);"
 );
}
export function allowance(db,member,time=Date.now()){
 const grant=db.prepare('SELECT daily_limit,expires FROM allowance_grants WHERE member=? AND expires>?').get(member,time);
 // Count only reserved generation calls. guard_attempts includes checks and refusals.
 const used=db.prepare("SELECT count(*) AS n FROM usage WHERE member=? AND action IN ('idea','code') AND at>=?").get(member,time-day).n;
 const limit=grant?.daily_limit??defaultDailyLimit;
 const latest=db.prepare('SELECT id,status,reviewed FROM allowance_requests WHERE member=? ORDER BY at DESC,rowid DESC LIMIT 1').get(member);
 const pending=latest?.status==='pending';
 const declined=latest?.status==='declined'&&latest.reviewed>time-day;
 const suspension=db.prepare('SELECT until FROM guard_suspensions WHERE member=?').get(member);
 const suspended=!!suspension&&(suspension.until===0||suspension.until>time);
 return {
  limit,used,remaining:Math.max(0,limit-used),expires:grant?.expires??null,
  trusted:!!db.prepare('SELECT 1 FROM guard_trusted WHERE member=?').get(member),
  suspended,canRequest:used>=limit&&!pending&&!declined&&!suspended,
  request:latest?{reference:latest.id,status:latest.status}:null
 };
}

export function recordProgress(db,member,title,time=Date.now()){
 db.prepare('DELETE FROM allowance_progress WHERE at<?').run(time-day);
 db.prepare('INSERT INTO allowance_progress VALUES (?,?,?)').run(member,time,title);
}

function transaction(db,fn){
 db.exec('BEGIN IMMEDIATE');
 try{const result=fn();db.exec('COMMIT');return result}
 catch(error){db.exec('ROLLBACK');throw error}
}
export function requestAllowance(db,member,nickname,note,time=Date.now()){
 if(typeof nickname!=='string'||!nickname.trim()||nickname.length>40||
    typeof note!=='string'||!note.trim()||note.length>480||
    /[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(nickname)||
    /[\x00-\x09\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(note))
  throw Error('Enter a nickname and a short note (up to 480 characters).');
 return transaction(db,()=>{
  const status=allowance(db,member,time);
  if(status.suspended)throw Error('Wizard access is suspended. Contact the Contour team.');
  if(status.request?.status==='pending')return status;
  if(!status.canRequest)throw Error('Extra attempts can be requested after reaching your daily limit.');
  const successful=db.prepare('SELECT count(*) AS n FROM allowance_progress WHERE member=? AND at>=?').get(member,time-day).n;
  const latest=db.prepare('SELECT title FROM allowance_progress WHERE member=? AND at>=? ORDER BY at DESC,rowid DESC LIMIT 1').get(member,time-day)?.title??'';
  const id=randomBytes(8).toString('hex');
  db.prepare('INSERT INTO allowance_requests(id,member,nickname,note,at,status,used,successful,latest) VALUES (?,?,?,?,?,?,?,?,?)')
   .run(id,member,nickname.trim(),note.trim(),time,'pending',status.used,successful,latest);
  return allowance(db,member,time);
 });
}

export function reviewAllowance(db,reference,limit,days=1,time=Date.now()){
 const approving=limit!==null;
 if(approving&&(!Number.isInteger(limit)||limit<=defaultDailyLimit||limit>100||!Number.isInteger(days)||days<1||days>30))
  throw Error('Choose a daily limit of 21–100 for 1–30 days.');
 return transaction(db,()=>{
  const request=db.prepare('SELECT * FROM allowance_requests WHERE id=?').get(reference);
  if(!request||request.status!=='pending')throw Error('No pending request with that reference.');
  const status=allowance(db,request.member,time);
  if(approving&&(status.suspended||limit<=Math.max(status.limit,status.used)))
   throw Error('The invitation must be active and the new limit must exceed its current limit and usage.');
  const expires=approving?time+days*day:null;
  if(approving)db.prepare('INSERT INTO allowance_grants VALUES (?,?,?) ON CONFLICT(member) DO UPDATE SET daily_limit=excluded.daily_limit,expires=excluded.expires')
   .run(request.member,limit,expires);
  db.prepare('UPDATE allowance_requests SET status=?,reviewed=?,approved_limit=?,approved_until=? WHERE id=?')
   .run(approving?'approved':'declined',time,limit,expires,reference);
  return {reference,member:request.member,limit,expires};
 });
}
