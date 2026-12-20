import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {planWorkspace} from '../helper/workspace.mjs';
import {AllowanceError,reserveModel,spent} from '../helper/reasoning.mjs';
import {assistantSession} from './ui/helper.js';
import {checkActions,projectLayout,toolIds} from './ui/workspace_actions.js';

const pair={op:'roadSwitch',value:'top-right',detail:''};
const move={op:'before',value:'erase',detail:'paint'};
const preview={decision:'allow',intent:'preview',actions:[pair],proposal:'',reply:'I’ll put both in the same corner.',revise:false,escalate:false};
const original={layout:{profile:false},buttons:{order:toolIds}};
const next=projectLayout(original,[pair,move,{op:'profile',value:'show',detail:''}]);
assert.equal(next.buttons.order[0],'erase');
assert.equal(next.layout.profile,true);
assert.equal(original.buttons.order[0],'paint');
assert.equal(original.layout.profile,false);
for(const ops of [
 [pair,pair],[pair,{...pair,op:'apply'}],[{...move,detail:'save'}],
 [{...pair,value:'#install'}],[{...pair,op:'__proto__'}],[{op:'step',value:'5000',detail:''}],
 [pair,{op:'locate',value:'editRoad',detail:''}],[{op:'workflow',value:'top',detail:'paint,paint'}]
])assert.throws(()=>checkActions(ops));

const db=new DatabaseSync(':memory:');
db.exec("CREATE TABLE usage(member,action,at,fingerprint); INSERT INTO usage VALUES ('m','code',1,null)");
assert.equal(spent(db),15);
const calls=[];
const meter=cents=>reserveModel(db,200,'m',cents);
const answers=[];
const fetcher=async(url,request)=>{
 const payload=JSON.parse(request.body);
 assert.equal(payload.store,false);
 const expert=payload.model==='gpt-6.3-astra';
 assert.equal(payload.reasoning.effort,expert?'high':'medium');
 assert.equal(payload.text.format.strict,true);
 calls.push(payload.model);
 const answer=answers.shift();
 if(answer===null)return new Response('',{status:429});
 return Response.json({status:'completed',usage:{input_tokens:100,output_tokens:100},
  output:[{content:[{type:'output_text',text:JSON.stringify(answer)}]}]});
};
const plan=(turns=[],options={})=>planWorkspace('move them',JSON.stringify({state:{freeDraw:true},turns}),'fixture',{meter,fetcher,...options});
const sol='gpt-6.2-sol',astra='gpt-6.3-astra';
answers.push(preview);
assert.deepEqual(await plan(),preview);
assert.deepEqual(calls.splice(0),[sol]);
assert.equal(spent(db),16);
for(const bad of [null,{...preview,actions:[{...pair,op:'apply'}]},{...preview,escalate:true},{...preview,intent:'locate'}]){
 answers.push(bad,preview);
 assert.deepEqual(await plan(),preview);
 assert.deepEqual(calls.splice(0),[sol,astra]);
}
for(const turns of [[{failed:true}],[{request:'Move them'},{request:'you missed it'}]]){
 answers.push(preview);
 assert.deepEqual(await plan(turns),preview);
 assert.deepEqual(calls.splice(0),[astra]);
}
await assert.rejects(plan([],{meter:cents=>reserveModel(db,spent(db),'m',cents)}),AllowanceError);
assert.equal(calls.length,0);
db.close();

// Two stages may have identical control settings. A delayed action belongs
// only to the stage that was open when planning started.
let survey={},applied=0;
const editor={
 read:()=>({survey}),
 request:async action=>{
  if(action==='status')return {chat:true,workspace:2};
  survey={};return preview;
 }
};
const ask=assistantSession(editor,{preview(){applied++}}, {},{},()=>{},()=>null);
assert.match(await ask('move them'),/changed/);
assert.equal(applied,0);
console.log('Wizard action validation, escalation, usage and stage changes passed.');
