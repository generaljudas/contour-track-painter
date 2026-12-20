import {checkFeature} from './feature_contract.js';

const legacy='contour.wizard.library.v1';
const key='contour.wizard.library.v2';
export const toolApi=1;
function revision(feature,goal='',api=toolApi){
 if(!Number.isSafeInteger(api)||api<1)throw Error('Invalid tool version.');
 return {feature:checkFeature(feature),api,goal:typeof goal==='string'?goal.slice(0,480):''};
}
function same(a,b){return a.title===b.title&&a.source===b.source}

export function exportTool(feature){
 return JSON.stringify({format:'contour-tool/1',api:toolApi,feature:checkFeature(feature)});
}
export function importTool(text){
 if(text.length>65536)throw Error('Tool too large.');
 const data=JSON.parse(text);
 if(data?.format!=='contour-tool/1'||data.api!==toolApi)throw Error('Incompatible tool. Check for a Contour update.');
 return checkFeature(data.feature);
}

// v1 remains untouched for rollback. Don't write v2 until the first change.
// Records are data only. No code runs on load or during the compatibility scan.
export function library(storage){
 function list(){
  const raw=storage.getItem(key);
  const data=JSON.parse(raw??storage.getItem(legacy)??'[]');
  if(!Array.isArray(data)||data.length>20)throw Error('Invalid tool library.');
  return data.map((entry,i)=>{
   try{
    if(!raw)return {id:'legacy-'+i,...revision(entry),history:[],enabled:true};
    if(typeof entry.id!=='string'||!Array.isArray(entry.history)||entry.history.length>5)throw Error();
    const {feature,goal,api}=entry;
    return {id:entry.id,...revision(feature,goal,api),enabled:entry.enabled===true,
     history:entry.history.map(r=>revision(r.feature,r.goal,r.api))};
   }catch{return {broken:true,original:entry}}
  });
 }
 function read(){
  return list().map(r=>{
   if(r.broken)throw Error('Invalid saved tool.');
   return r.feature;
  });
 }
 function write(rows){
  storage.setItem(key,JSON.stringify(rows.map(row=>row.broken?row.original:row)));
 }
 function keep(feature,goal='',replace=null){
  const saved=list(),next=revision(feature,goal);
  const old=replace&&saved.find(r=>r.id===replace.id);
  if(replace&&(!old||!same(old.feature,replace.feature)))throw Error('Saved version changed. Reopen it first.');
  if(saved.some(r=>!r.broken&&r!==old&&same(r.feature,next.feature)))return;
  if(old){
   old.history.unshift(revision(old.feature,old.goal,old.api));
   old.history.length=Math.min(5,old.history.length);
   Object.assign(old,next,{enabled:true});
  }else{
   if(saved.length>=20)throw Error('You have 20 tools. Remove one to make room.');
   saved.unshift({id:crypto.randomUUID(),...next,enabled:true,history:[]});
  }
  write(saved);
 }
 function change(entry,action){
  const rows=list(),index=rows.findIndex(r=>!r.broken&&r.id===entry.id&&same(r.feature,entry.feature));
  if(index<0)throw Error('Reopen My tools and try again.');
  const row=rows[index];
  if(action==='remove')rows.splice(index,1);
  else if(action==='toggle'&&row.api===toolApi)row.enabled=!row.enabled;
  else if(action==='revert'&&row.history.length)Object.assign(row,row.history.shift());
  else throw Error('This version needs a repair.');
  write(rows);
 }
 function remove(feature){
  const entry=list().find(r=>!r.broken&&same(r.feature,feature));
  if(entry)change(entry,'remove');
 }
 return {list,read,keep,change,remove,same};
}
