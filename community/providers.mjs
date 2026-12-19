import {randomUUID} from 'node:crypto';
import {defaults} from '../app/ui/community_defaults.js';
import {choices,describe,settings} from '../app/ui/community_model.js';

export const repo='generaljudas/contour-track-painter';
const file='app/ui/community_defaults.js';

async function call(fetcher,url,token,method,body){
 const response=await fetcher(url,{
  method,redirect:'error',signal:AbortSignal.timeout(12000),
  headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','User-Agent':'Contour-Workshop'},
  body:body?JSON.stringify(body):undefined
 });
 if(!response.ok)throw Error('Provider declined the request.');
 return response.json();
}

export async function suggest(text,key,fetcher=fetch){
 // Fixed model, no tools, no user-selected endpoints or code execution.
 if(!key||typeof text!=='string'||!text.trim()||text.length>240)throw Error('Invalid idea.');
 const properties=Object.fromEntries(Object.entries(choices).map(([k,values])=>
  [k,{type:'string',enum:[...values,'unchanged']}]));
 const response=await call(fetcher,'https://api.openai.com/v1/responses',key,'POST',{
  model:'gpt-4.1-mini-2025-04-14',store:false,max_output_tokens:128,
  instructions:'Map a Contour editor UI request to settings. Tools means toolbar size, assets means thumbnail size, labels means asset font size, contrast highlights the active tool and asset, zoom changes the Plan wheel speed. Use unchanged for unrelated, unsupported or unrequested properties.',
  input:text,
  text:{format:{type:'json_schema',name:'editor_settings',strict:true,schema:{
   type:'object',properties,required:Object.keys(properties),additionalProperties:false
  }}}
 });
 if(response.status!=='completed')throw Error('No preview.');
 const answer=response.output.flatMap(o=>o.content||[]).find(c=>c.type==='output_text');
 const result=JSON.parse(answer.text);
 return settings(Object.fromEntries(Object.entries(result).filter(([,v])=>v!=='unchanged')),true);
}

export async function publish(input,token,fetcher=fetch){
 const checked=settings(input);
 const label=describe(checked);
 if(!token||!label)throw Error('Missing authorization or no change.');
 const api=(path,method='GET',body)=>call(fetcher,'https://api.github.com/repos/'+repo+path,token,method,body);
 const base=(await api('/git/ref/heads/main')).object.sha;
 const original=await api('/contents/'+file+'?ref='+base);
 const source=v=>'export const defaults = '+JSON.stringify(v)+';\n';
 const old=Buffer.from(original.content,'base64').toString('utf8').replaceAll('\r\n','\n');
 if(old!==source(defaults))throw Error('Update host to match public main before submitting.');
 const branch='feature/workshop-'+randomUUID();
 await api('/git/refs','POST',{ref:'refs/heads/'+branch,sha:base});
 await api('/contents/'+file,'PUT',{
  branch,sha:original.sha,message:'Preview community editor settings',
  content:Buffer.from(source(checked)).toString('base64')
 });
 const pr=await api('/pulls','POST',{
  head:branch,base:'main',draft:true,title:'Workshop preview · '+label,
  body:'Community editor proposal. Only the listed interface defaults change.\n\n'+label+
   '\n\nReview the Plan wheel zoom, toolbar and asset library at narrow and wide window sizes. Automated checks and maintainer review pending. No draft format or game changes. Revert the one defaults file to undo.'
 });
 return pr.number;
}
