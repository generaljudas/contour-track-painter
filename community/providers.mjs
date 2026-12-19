import {randomUUID} from 'node:crypto';
import {defaults} from '../app/ui/community_defaults.js';
import {choices,describe,settings} from '../app/ui/community_model.js';
import {checkTool,effects,sides} from '../app/ui/road_rules.js';
import {communityTools} from '../app/ui/road_tools.js';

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

export async function invent(text,key,fetcher=fetch){
 if(!key||typeof text!=='string'||!text.trim()||text.length>240)throw Error('Invalid idea.');
 const properties={
  title:{type:'string'},rule:{type:'string'},limit:{type:'integer'},spacing:{type:'integer'},
  effect:{type:'string',enum:effects},side:{type:'string',enum:sides}
 };
 const response=await call(fetcher,'https://api.openai.com/v1/responses',key,'POST',{
  model:'gpt-4.1-mini-2025-04-14',store:false,max_output_tokens:320,
  instructions:[
   'Write a reusable rally road tool. Return a short descriptive English title beginning with a letter, only ASCII letters digits spaces and hyphens, 3 to 40 characters. No personal information.',
   'rule is one arithmetic expression up to 64 tokens and 240 characters. Each positive result is a match. Higher scores rank first. Variables: turn (signed degrees over 32 m, right positive), grade (percent climb), crest (approach grade minus departure grade), m (distance in metres), length, height, width, limit (user threshold).',
   'Only decimals starting with digits, parentheses, + - * / % > < >= <= && || and functions abs, sin, cos. Comparisons give 0 or 1. No statements or strings. Set limit 0 to 100, spacing in metres 20 to 500. Mark unless the request asks for trees or stones. Use outside on bends unless a side is specified.',
   'Example for downhill bends: (grade < 0) * (abs(turn) - limit). For requests outside this language use an empty rule.'
  ].join(' '),
  input:text,text:{format:{type:'json_schema',name:'road_tool',strict:true,schema:{
   type:'object',properties,required:Object.keys(properties),additionalProperties:false
  }}}
 });
 if(response.status!=='completed')throw Error('No tool returned.');
 const answer=response.output.flatMap(o=>o.content||[]).find(c=>c.type==='output_text');
 return checkTool(JSON.parse(answer.text));
}

export async function publish(input,token,fetcher=fetch){
 const checked=settings(input);
 const label=describe(checked);
 if(!token||!label)throw Error('Missing authorization or no change.');
 const source=v=>'export const defaults = '+JSON.stringify(v)+';\n';
 return publishFile(file,source(defaults),source(checked),'Preview community editor settings',label,
  'Only the listed interface defaults change. Review Plan zoom, toolbar and library at narrow and wide window sizes.',token,fetcher);
}

export async function propose(input,token,fetcher=fetch){
 const tool=checkTool(input);
 if(!token||communityTools.some(t=>t.title===tool.title))throw Error('Unavailable tool name or authorization.');
 const source=tools=>'export const communityTools = '+JSON.stringify(tools)+';\n';
 return publishFile('app/ui/road_tools.js',source(communityTools),source([...communityTools,tool]),
  'Add a community road tool',tool.title,
  'Adds a rule to Workshop → Invent → Remix. Test on multiple surveys and review the markers, clearance and undo.\n\n'+
  JSON.stringify(tool,null,2).split('\n').map(line=>'    '+line).join('\n'),token,fetcher);
}

async function publishFile(file,expected,next,message,label,review,token,fetcher){
 const api=(path,method='GET',body)=>call(fetcher,'https://api.github.com/repos/'+repo+path,token,method,body);
 const base=(await api('/git/ref/heads/main')).object.sha;
 const original=await api('/contents/'+file+'?ref='+base);
 const old=Buffer.from(original.content,'base64').toString('utf8').replaceAll('\r\n','\n');
 if(old!==expected)throw Error('Update host to match public main before submitting.');
 const branch='feature/workshop-'+randomUUID();
 await api('/git/refs','POST',{ref:'refs/heads/'+branch,sha:base});
 await api('/contents/'+file,'PUT',{
  branch,sha:original.sha,message,
  content:Buffer.from(next).toString('base64')
 });
 const pr=await api('/pulls','POST',{
  head:branch,base:'main',draft:true,title:'Workshop preview · '+label,
  body:review+'\n\nAutomated checks and maintainer review pending. No draft format or game changes. Revert the single file to undo.'
 });
 return pr.number;
}
