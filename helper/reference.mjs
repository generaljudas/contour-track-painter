import {existsSync,readFileSync} from 'node:fs';

export function loadReference(url=new URL('./public-source.json',import.meta.url)){
 if(!existsSync(url))return null;
 const {revision,files}=JSON.parse(readFileSync(url,'utf8'));
 if(!/^[a-f0-9]{40}$/.test(revision))throw Error('Invalid Wizard source revision.');
 const source=new Map(files.map(([path,body])=>[path,body.split('\n')]));
 const index=[];
 for(const [path,lines] of source){
  for(let i=0;i<lines.length;i+=20){
   const body=lines.slice(i,i+20).join('\n').toLowerCase();
   index.push({path,i,body,name:path.toLowerCase()});
  }
 }
 function read(path,line=1){
  const lines=source.get(path);
  if(!lines||!Number.isSafeInteger(line)||line<1||line>lines.length)return null;
  return {path,line,text:lines.slice(line-1,line+38).join('\n').slice(0,4000)};
 }
 // Vocabulary in the editor often differs from module and function names.
 const topics=[
  [/gravel|road texture|\buvs?\b|texture mapping/i,'app/engine/tools/procmesh.py',49],
  [/gravel|road texture|shoulder/i,'app/continuous_ground.py',42],
  [/autofill|auto.fill|greece.*fill|vegetation|plants?|foliage/i,'app/greece_soft_fill.py',210],
  [/autofill|auto.fill|greece.*fill|vegetation|plants?|foliage/i,'app/greece_soft_fill.py',352],
  [/driver view|driver mode|camera/i,'docs/driver-view.md',1],
  [/documentation|user guide|attach|screenshot|upload|wizard|this chat/i,'docs/getting-started.md',163]
 ];
 function initial(text){
  const matches=topics.filter(([re])=>re.test(text)).map(([,path,line])=>read(path,line)).filter(Boolean);
  // Don't bootstrap product advice from the planner's own instructions.
  // Explicit searches and path reads still cover the whole public checkout.
  const related=search(text,5).filter(hit=>!/^helper\/(?:workspace|scope|reference)\.mjs$/.test(hit.path)&&
   !matches.some(source=>source.path===hit.path));
  return [...matches,...related.slice(0,2)].slice(0,5);
 }
 function search(query,limit=4){
  const terms=[...new Set(query.toLowerCase().match(/[a-z0-9_]{3,}/g)||[])]
   .filter(t=>!['can','could','the','you','for','from','that','with','this','what','how','why','and','does','about','there','have','are','when','contour','stage','please','would','into','want','like','where','some','your'].includes(t)).slice(0,24);
  if(!terms.length)return [];
  const scored=[];
  for(const entry of index){
   let score=0;
   for(const term of terms){
    if(entry.body.includes(term))score+=term.length>6?3:2;
    if(entry.name.includes(term))score+=3;
   }
   if(score)scored.push({...entry,score});
  }
  const hits=[];
  for(const {path,i} of scored.sort((a,b)=>b.score-a.score)){
   if(hits.some(hit=>hit.path===path))continue;
   hits.push(read(path,i+1));
   if(hits.length===limit)break;
  }
  return hits;
 }
 return {revision,search,read,initial};
}
