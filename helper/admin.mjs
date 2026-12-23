import {DatabaseSync} from 'node:sqlite';
import {existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {guardTables,suspend,release} from './guardrails.mjs';

const [command,member,...extra]=process.argv.slice(2);
const database=fileURLToPath(new URL('../.local/helper/pilot.sqlite',import.meta.url));
const valid=(command==='list'&&member===undefined)||
 (['ban','unban','trust','untrust'].includes(command)&&/^[a-f0-9]{64}$/.test(member||'')&&!extra.length);
if(!valid){
 console.error('Usage: node helper/admin.mjs list | ban DIGEST | unban DIGEST | trust DIGEST | untrust DIGEST');
 process.exit(1);
}
if(!existsSync(database)){
 console.error('Start the shared Wizard service first to initialize its database.');
 process.exit(1);
}
const db=new DatabaseSync(database);
try{
 db.exec('PRAGMA busy_timeout=5000');
 guardTables(db);
 if(command==='list'){
  console.table(db.prepare('SELECT member AS trusted FROM guard_trusted').all());
  const rows=db.prepare('SELECT member,until,reason FROM guard_suspensions ORDER BY at DESC').all();
  console.table(rows.map(row=>({...row,until:row.until===0?'Until restored by owner':new Date(row.until).toISOString()})));
  console.table(db.prepare('SELECT member,count(*) AS strikes FROM guard_strikes WHERE at>=? GROUP BY member').all(Date.now()-86400000));
 }else if(command==='trust'||command==='untrust'){
  db.prepare(command==='trust'?'INSERT OR IGNORE INTO guard_trusted VALUES (?)':'DELETE FROM guard_trusted WHERE member=?').run(member);
  console.log(command==='trust'?'Multi-step analysis enabled.':'Standard analysis restored.');
 }else if(command==='ban'){
  suspend(db,member,0,'owner');
  console.log('Invitation suspended until restored by owner.');
 }else{
  release(db,member);
  console.log('Invitation restored and strikes cleared. It must still be in HELPER_INVITES.');
 }
}catch(error){console.error(error.message);process.exitCode=1}
finally{db.close()}
