import {createHash,randomBytes} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {readPin} from '../app/ui/community_model.js';
import {fileURLToPath,pathToFileURL} from 'node:url';

const ttl=15*60*1000;
const hash=s=>createHash('sha256').update(s).digest('hex');
const file=name=>readFileSync(new URL(name,import.meta.url));
export function page(demo=false){
 const {road}=JSON.parse(gunzipSync(file('../app/sample-data/showcases/hafren.extended.survey.json.gz')));
 const points=road.centre.map(([x,y],i)=>[x,y,road.station[i]].map(n=>Math.round(n*100)/100));
 return file('pit.html').toString().replace('/*ROAD*/[]',JSON.stringify(points))
  .replace('const demo=false','const demo='+demo);
}

export function pit(db,origin){
 if(!origin)return null;
 const url=new URL(origin);
 if(url.protocol!=='https:'||url.origin!==origin)throw Error('Use a bare HTTPS origin for the stage map.');
 const html=page();
 db.exec('CREATE TABLE IF NOT EXISTS tickets(digest TEXT PRIMARY KEY, author TEXT, expires INTEGER)');
 function clean(){
  db.prepare('DELETE FROM tickets WHERE expires<=?').run(Date.now());
  db.prepare('DELETE FROM pins WHERE accepted<?').run(Date.now()-30*86400000);
 }
 return {
  html,
  link(user){
   clean();
   const token=randomBytes(32).toString('hex');
   db.prepare('DELETE FROM tickets WHERE author=?').run(user);
   db.prepare('INSERT INTO tickets VALUES (?,?,?)').run(hash(token),user,Date.now()+ttl);
   return origin+'/pit#'+token;
  },
  handle(auth,data){
   const token=auth?.match(/^Bearer ([a-f0-9]{64})$/)?.[1];
   if(!token)return null;
   clean();
   const user=db.prepare('SELECT author FROM tickets WHERE digest=?').get(hash(token))?.author;
   if(!user)return null;
   const now=Date.now();
   if(data.action==='share'){
    const pin=readPin(data.code);
    const code=['EH1',pin.metres,pin.side,pin.kind].join(' ');
    if(db.prepare('SELECT count(*) AS n FROM pins WHERE author=? AND created>?').get(user,now-3600000).n>=12)
     return {error:'You have used all 12 pins for this hour.'};
    if(!db.prepare('SELECT id FROM pins WHERE code=? AND accepted>?').get(code,now-30*86400000)){
     db.prepare('INSERT INTO pins VALUES (?,?,?,?,?)').run(randomBytes(16).toString('hex'),user,code,now,now);
    }
   }else if(data.action!=='list')return null;
   const pins=db.prepare('SELECT author,code FROM pins WHERE accepted>? ORDER BY accepted DESC LIMIT 30')
    .all(now-30*86400000).map(p=>({code:p.code,mine:p.author===user}));
   return {pins};
  }
 };
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const out=new URL('../.local/StageParty.html',import.meta.url);
 mkdirSync(new URL('.',out),{recursive:true});
 writeFileSync(out,page(true));
 console.log(fileURLToPath(out));
}
