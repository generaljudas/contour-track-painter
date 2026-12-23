import assert from 'node:assert/strict';
import {candidate,experiments} from './ui/wizard_trials.js';
import {assistantSession} from './ui/helper.js';
import {checkActions} from './ui/workspace_actions.js';
import {PlacementIndex} from './ui/plan_cache.js';

const plant=(id,x,y)=>({id,x,y,angle:0,radius:1,asset:'tree',scale:1});
const fill=Array.from({length:100},(_,i)=>plant('greece-soft-fill-'+i,i-50,12));
const rows=[...fill,plant('paint-by-hand',0,0),plant('event-3',0,12),plant('greece-soft-fill-123',165,0)];
const original=structuredClone(rows),survey={height:()=>0};
const index=new PlacementIndex(rows,()=>1);
let current=true,applied=null,reverted=0;
const base={rows,assets:new Map([['tree',{group:'Trees'}]]),center:[0,0],survey,visible:true,
 nearby:r=>index.query(-r,-r,r,r),canPlace:()=>true,width:5.5,current:()=>current,
 apply(patch){
  applied=patch;
  return {current:()=>current,revert(){reverted++;applied=null}};
 }};
const options={kind:'scatter',value:4,radius:150,seed:1};
const result=candidate(base,options);
assert.deepEqual(rows,original);
assert.deepEqual(result,candidate(base,options));
assert.notDeepEqual(result,candidate(base,{...options,seed:2}));
assert.deepEqual(rows.map(p=>p.id),result.patch.added.map(p=>p.id));
for(const [i,p] of result.patch.added.entries()){
 const d=Math.hypot(p.x-rows[i].x,p.y-rows[i].y);
 if(i>=100)assert.equal(p,rows[i]);
 else assert.ok(d>0&&d<=4);
}
for(const overrides of [{survey:{height:x=>x*2}},{survey:{height:()=>null}},{canPlace:()=>false},{visible:false},{assets:new Map()}])
 assert.throws(()=>candidate({...base,...overrides},options));
const thin=candidate(base,{...options,kind:'thin',value:45}).patch.added;
assert.ok(thin.length<rows.length&&thin.length>3);
assert.deepEqual(thin.slice(-3),rows.slice(-3));
for(const [value,detail] of [['apply',''],['scatter','0'],['thin','99'],['scatter','9'],['thin','6'],['scatter','1.5']])
 assert.throws(()=>checkActions([{op:'autofill',value,detail}]));
const ctx={doc:{added:rows,road_texture_width_m:5.5}},plans=[];
let stale=false;
const editor={experiment:()=>base,redraw(){},read:()=>({survey,mode:'driver'}),
 request:async(action,data)=>{
  if(action==='status')return {chat:true,workspace:2,images:1};
  plans.push(JSON.parse(data.context.slice(data.context.indexOf('\n')+1)));
  if(stale)current=false;
  return {intent:'preview',reply:'Compare the rows.',proposal:'',actions:[{op:'autofill',value:'scatter',detail:'4'}]};
 }};
const trials=editor.trials=experiments(editor);
const ask=assistantSession(editor,{}, {},{},()=>{},()=>null);
assert.match(await ask('i cant submit screenshots sadly, but that would be ideal'),/Share view/);
assert.match(await ask('this is already about a new issue with Autofill'),/Before and After/);
assert.deepEqual(plans[0].turns,[]);
assert.ok(plans[0].state.experiments.trials);
assert.doesNotMatch(JSON.stringify(plans),/greece-soft-fill|paint-by-hand/);
assert.deepEqual(trials.display(ctx).doc.added,result.patch.added);
await ask('before');await ask('apply');
assert.equal(trials.display(ctx),ctx);
assert.equal(applied,null);
await ask('after');await ask('stronger');await ask('less');
assert.deepEqual(trials.display(ctx).doc.added,result.patch.added);
await ask('try another');
assert.notDeepEqual(trials.display(ctx).doc.added,result.patch.added);
await ask('revert');
assert.equal(trials.active,false);
assert.equal(applied,null);
await ask('Try 3 metres of extra gravel on each side');
await ask('yes');
assert.equal(applied,null);
assert.equal(trials.display(ctx).doc.road_texture_width_m,3);
await ask('apply');
assert.deepEqual(applied,{road_texture_width_m:3});
await ask('revert');
assert.equal(reverted,1);
await ask('thin autofill');await ask('try 45%');await ask('apply');
assert.deepEqual(applied.added,thin);
current=false;
await ask('revert');
assert.equal(reverted,1);
current=true;await ask('soften autofill rows');
current=false;
assert.match(await ask('apply'),/changed/);
assert.deepEqual(applied.added,thin);
assert.equal(plans.length,1);
current=true;stale=true;
assert.match(await ask('could you help with this pattern?'),/changed/);
assert.equal(trials.active,false);
assert.deepEqual(rows,original);
console.log('Wizard experiments, model boundaries, topic reset, comparisons, stale edits and revert passed.');
