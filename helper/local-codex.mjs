// Personal, loopback-only developer preview. Never imported by the shared host.
import {execFile} from 'node:child_process';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {instructions,input,schema} from './codex.mjs';
import {checkFeature} from '../app/ui/feature_contract.js';
import {scopeInstructions,scopeInput,scopeSchema,checkDecision} from './scope.mjs';

export function localCodex(text,prior){
 return invoke(instructions+'\nInput:\n'+input(text,prior),schema).then(checkFeature);
}
export function localScope(text,context){
 return invoke(scopeInstructions+'\nInput:\n'+scopeInput(text,context),scopeSchema).then(checkDecision);
}
function invoke(prompt,outputSchema){
 const cwd=mkdtempSync(join(tmpdir(),'contour-idea-'));
 const format=join(cwd,'response.json');
 writeFileSync(format,JSON.stringify(outputSchema));
 const flags=['exec','--ephemeral','--ignore-user-config','--ignore-rules','--skip-git-repo-check',
  '--sandbox','read-only','--no-subagents','--disable','shell_tool','--disable','apps','--disable','plugins',
  '-c','web_search="disabled"','-c','model_reasoning_effort="low"','--output-schema',format,'-'];
 return new Promise((resolve,reject)=>{
  const child=execFile(process.platform==='win32'?'codex.exe':'codex',flags,{
   cwd,timeout:150000,maxBuffer:1000000,windowsHide:true
  },(error,out)=>{
   if(error)return reject(Error('Local Codex could not complete the request. Check codex login status.'));
   try{resolve(JSON.parse(out))}catch(error){reject(error)}
  });
  child.stdin.on('error',()=>{});
  child.stdin.end(prompt);
 }).finally(()=>rmSync(cwd,{recursive:true,force:true}));
}
