import {AllowanceError} from './reasoning.mjs';
import {execFile} from 'node:child_process';
import {createHash,randomUUID} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {readFileSync,readdirSync} from 'node:fs';
import {checkFeature} from '../app/ui/feature_contract.js';
import {generate} from './codex.mjs';
import {publishFeature} from './providers.mjs';

export const digest=item=>createHash('sha256').update(JSON.stringify(checkFeature(item))).digest('hex');

export function gallery(){
 const dir=new URL('./features/',import.meta.url);
 return readdirSync(dir).filter(name=>/^[A-Za-z0-9_-]+\.json$/.test(name)).map(name=>
  checkFeature(JSON.parse(readFileSync(new URL(name,dir),'utf8'))));
}

export function verifyFeature(feature){
 const path=name=>fileURLToPath(new URL(name,import.meta.url));
 const files=['./runtime/verify.mjs','./runtime/engine.mjs','./runtime/node_modules/','../app/ui/feature_contract.js'];
 return new Promise((resolve,reject)=>{
  const child=execFile(process.execPath,[
   '--permission',...files.map(name=>'--allow-fs-read='+path(name)),path(files[0])
  ],{env:{},cwd:path('./runtime/'),windowsHide:true,timeout:4000,maxBuffer:4096},(error,out)=>{
   if(!error&&out==='ok')resolve();
   else reject(Error('This version failed the sample road test. Try a smaller change.'));
  });
  child.stdin.on('error',()=>{});
  child.stdin.end(JSON.stringify(checkFeature(feature)));
 });
}

// Source remains in memory for one hour. Publication never accepts replacement
// code from the browser. A ticket belongs to the same invitation that made it.
export function featureJobs(config,providers,reserve,guard){
 const jobs=new Map();
 let examples;
 const run=providers.generate||generate;
 const publish=providers.publishFeature||publishFeature;
 return async function handle(member,data,reply,reject,submit){
  for(const [key,job] of jobs)if(Date.now()-job.created>3600000&&!job.sending)jobs.delete(key);
  const mine=id=>{
   const j=jobs.get(id);
   return j?.member===member?j:null;
  };
  if(data.action==='create'||data.action==='createTool'){
   const personal=data.action==='createTool';

   if(data.parent&&typeof data.parent!=='string')return reject(400,'Invalid preview.');
   let prior=data.parent?mine(data.parent)?.feature:null;
   if(personal&&data.previous!=null){
    if(data.parent)return reject(400,'Choose one previous version.');
    try{prior=checkFeature(data.previous)}catch{return reject(400,'Invalid previous version.')}
   }
   if(data.parent?.startsWith('example-')){
    examples??=new Map(gallery().map(feature=>['example-'+digest(feature),feature]));
    prior=examples.get(data.parent);
   }
   if(data.parent&&!prior)return reject(410,'This preview expired. Start a new idea.');
   const denied=await guard.screen(member,data.text,{mode:'feature',previousTitle:prior?.title});
   if(denied?.guide)return reply(200,denied);
   if(denied)return reject(denied.status,denied.message);
   const metered=!providers.generate;
   if(!metered&&!reserve(member,'code',null))return reject(429,'The shared allowance or daily limit has been reached.');
   const id=randomUUID(),job={member,created:Date.now()};
   jobs.set(id,job);
   reply(200,{id});
   try{
    let counted=false;
    const meter=cents=>{
     const settle=reserve.model(member,cents);
     if(settle&&!counted){
      counted=reserve(member,'code','metered');
      if(!counted){settle(0);return false}
     }
     return settle;
    };
    const build=async tier=>{
     const feature=checkFeature(await run(data.text,prior,config.OPENAI_API_KEY,providers.generationFetch||fetch,personal,tier,
      metered?meter:undefined));
     await verifyFeature(feature);
     return feature;
    };
    let feature;
    try{feature=await build('sol')}
    catch(error){
     if(!personal||!metered||error instanceof AllowanceError)throw error;
     job.retry=true;feature=await build('astra');
    }
    guard.progress(member,feature.title);
    job.feature=feature;job.digest=digest(feature);
   }catch(error){job.failed=true;job.limited=error instanceof AllowanceError}
   return;
  }
  const job=mine(data.id);
  if(!job)return reject(410,'Preview expired. Create a fresh version.');
  if(data.action==='result'){
   if(job.limited)return reject(429,'The shared Wizard allowance is too low for this build.');
   if(job.failed)return reject(422,'This version could not be built or tested. Try a smaller change.');
   if(job.feature)job.retrieved=true;
   return reply(200,job.feature?{feature:job.feature,digest:job.digest}:{pending:true,...(job.retry?{retry:true}:{})});
  }
  if(data.action!=='review'||!submit)return reject(403,'Review is unavailable.');
  if(!job.retrieved||data.digest!==job.digest||Object.keys(data).length!==5)
   return reject(409,'Try this version before sending.');
  if(job.number)return reply(200,{number:job.number});
  if(job.sending||!reserve(member,'submit',job.digest))return reject(429,'Already sent or review limit reached.');
  job.sending=true;
  try{
   job.number=await publish(job.feature,config.HELPER_GITHUB_TOKEN,data.benefit);
   return reply(200,{number:job.number});
  }catch{return reject(502,'Could not confirm delivery. Check with the team before resending.')}
  finally{job.sending=false}
 };
}
