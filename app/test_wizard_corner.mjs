import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import FreeDraw from '../experiments/free-draw/geometry.js';
import Banking from '../experiments/free-draw/banking.js';
import RoadMath from '../experiments/free-draw/road-math.js';
import generate from '../experiments/free-draw/stage.js';
import {roadReply} from './ui/road_wizard.js';
import {appliedTurn,focusedCorner,rememberTurn} from './ui/road_memory.js';
import {compactRoad,restoredRoad} from './ui/road_store.js';

// Use the actual editor's snapshot, preview and commit functions. Supply only
// the canvas-independent editor state and a deterministic road to work on.
const source=readFileSync(new URL('../experiments/free-draw/sketch.js',import.meta.url),'utf8');
const snapshotCode=source.slice(source.indexOf('function wizardSketch(){'),source.indexOf('// The desktop editor'));
const survey=r=>RoadMath.inspect(r,0,true).bends;
const offline=async()=>({chat:false});

function sketch(seed=73){
 const random=()=>(seed=seed*16807%2147483647)/2147483647;
 const route=generate(FreeDraw,4000,'flowing','rolling',7,random,
  {sequence:['gentle','nervous','breather'],noHairpins:true}).road;
 const seek={value:0};
 const editor={FreeDraw,Banking,RoadMath,route,doc:route.doc,action:false,grab:false,frame:false,
  pendingHeights:()=>false,$:id=>id==='ride'?{hidden:true}:seek,
  edit(doc){editor.route=FreeDraw.build(doc);editor.doc=editor.route.doc}};
 const read=runInNewContext(snapshotCode+'\nwizardSketch',editor);
 let turns=[],focus;
 async function ask(text,request=offline){
  const active=read(),before=JSON.stringify(editor.doc);
  const a=await roadReply(request,active,text,turns,focus);
  assert.equal(JSON.stringify(editor.doc),before,'chat or preview mutated the road');
  focus=a.focus??focusedCorner(a.preference??text);
  if(a.preference)rememberTurn(turns,{request:text,preference:a.preference,replaceNote:a.replaceNote});
  const pending=turns.findLast(t=>t.outcome==='Proposed only.');
  if(pending&&a.discard)pending.outcome='Discarded.';
  if(a.attempt)rememberTurn(turns,{request:text,attempt:a.attempt});
  if(!a.plan)return a;
  if(pending)pending.outcome='Superseded before applying.';
  const record={request:text,measurements:a.plan.summary,anchor:a.anchor,target:a.target,
   outcome:'Proposed only.',actions:[]};
  rememberTurn(turns,record);
  return {...a,apply(){
   const original=editor.route;
   a.plan.apply();appliedTurn(turns,record);
   isolated(original,editor.route,a.target.number,a.plan.bounds,a.target.goal);
  }};
 }
 return {ask,seek,read,get route(){return editor.route},get records(){return compactRoad(turns)},
  reopen(){focus=undefined;turns=restoredRoad(JSON.parse(JSON.stringify(compactRoad(turns))))}};
}

function isolated(before,after,number,[lo,hi],goal){
 assert.equal(after.warning,'');
 assert.ok(Math.abs(after.length-before.length)<1e-7);
 const a=survey(before),b=survey(after);
 assert.equal(a.length,b.length);
 a.forEach((row,i)=>{if(i!==number-1)assert.deepEqual(b[i],row)});
 assert.ok(a[number-1][2]*b[number-1][2]>0);
 assert.ok(lo>=(a[number-2]?.[1]??0)&&hi<=(a[number]?.[0]??before.length));
 for(let s=0;s<before.length;s++){
  const p=Banking.sample(before,s),q=Banking.sample(after,s);
  const fields=s>lo&&s<hi?(goal.relief?['left','right']:['grade','z','left','right']):['x','y','heading','grade','z','left','right','camber','width'];
  for(const k of fields)assert.ok(Math.abs(p[k]-q[k])<1e-6,k+' at '+s+' m');
 }
}

test('revise just braking, then a different bend, save, reopen, and ask again',async()=>{
 const road=sketch(),other=sketch(108);
 road.seek.value=900;
 const hard=await road.ask('Turn 4 needs hard braking, neutral camber and a clear view of the valley.');
 assert.ok(hard.target.after<hard.target.before);
 assert.match(hard.reply,/sightline/);
 assert.equal(road.records.length,1);
 const gentle=await road.ask('Actually, just a lift there instead.');
 assert.equal(gentle.target.before,hard.target.before);
 assert.match(gentle.plan.summary,/Largest centerline movement [\d.]+ cm/);
 assert.ok(gentle.target.after>hard.target.before);
 assert.equal(gentle.target.goal.camber,0);
 gentle.apply();
 const b=survey(road.route)[3];
 assert.equal(Banking.sample(road.route,b[4]).camber,0);
 const next=await road.ask('Make Turn 6 more forgiving so I can carry speed. Leave Turn 4 alone.');
 const less=await road.ask('A little less.');
 assert.equal(less.target.number,6);
 assert.ok(less.target.after>next.target.before&&less.target.after<next.target.after);
 less.apply();
 assert.deepEqual(survey(road.route)[3],b);
 road.reopen();
 const result=await road.ask('Preview my preferences for Turn 4.');
 assert.equal(result.plan,undefined);
 assert.match(result.reply,/already matches/);
 const recall=await road.ask('Back to Turn 6, what did we do?');
 assert.ok(recall.reply.includes(less.target.before+' → '+less.target.after+' m'));
 assert.doesNotMatch((await other.ask('What did we do on Turn 6?')).reply,/→/);
 assert.match((await other.ask('Preview my preferences for Turn 4.')).reply,/feel like/);
});

test('exit width and entry camber are independent, including after restart',async()=>{
 const road=sketch(),base=road.route;
 const first=await road.ask('Can you give Turn 8 a little more room on the exit?');
 assert.match(first.plan.summary,/7\.00 → 7\.25/);
 const wider=await road.ask('Actually 0.4 m wider on exit.');
 assert.match(wider.plan.summary,/7\.00 → 7\.40/);
 wider.apply();
 const [start,end]=survey(base)[7],mid=(start+end)/2;
 const exit=road.route;
 for(let m=0;m<=mid;m+=.5)
  assert.equal(Banking.sample(exit,m).width,Banking.sample(base,m).width);
 road.reopen();
 await road.ask('What did we do on Turn 8?');
 const half=await road.ask('Now take half of that back.');
 assert.match(half.plan.summary,/7\.40 → 7\.20/);
 assert.equal((await road.ask('Never mind, leave it alone.')).discard,true);
 assert.equal(road.route,exit);
 const bank=await road.ask('Just a little off camber on entry there.');
 assert.match(bank.plan.summary,/Entry camber .*outward/);
 bank.apply();
 assert.deepEqual(road.route.doc.width,exit.doc.width);
 assert.deepEqual(road.route.doc.path,base.doc.path);
 for(let m=mid;m<=end;m+=.5)
  assert.ok(Math.abs(Banking.sample(road.route,m).camber-Banking.sample(base,m).camber)<1e-8);
});

test('turn direction, apex, measured revisions and stale plans',async()=>{
 const road=sketch();
 const shift=await road.ask('Bring the apex of Turn 3 a little later. Leave Turn 4 alone.');
 const before=survey(road.route)[2];
 shift.apply();
 const after=survey(road.route)[2];
 assert.equal(after[4]-before[4],4);
 assert.ok(Math.abs(after[3]/before[3]-1)<=.05);
 const left=await road.ask('Give Turn 4 2% positive camber.');
 left.apply();
 const right=await road.ask('Do the same on Turn 5.');
 right.apply();
 for(const b of survey(road.route).slice(3,5))
  assert.ok(Math.abs(Banking.sample(road.route,b[4]).camber+Math.sign(b[2])*2)<.01);
 const planned=await road.ask('Make the next right a proper braking zone.');
 assert.equal(planned.target.number,1);
 road.seek.value=400;
 assert.throws(()=>planned.plan.apply(),/changed/);
 assert.equal(road.records.filter(r=>r.corner).length,3);
});

test('unsafe planner fallback, ambiguous goals and sightlines cannot broaden an edit',async()=>{
 const road=sketch();
 const unsafe=async method=>method==='status'?{chat:true,workspace:2,roadEditor:1}:
  {reply:'Try this',intent:'preview',actions:[{op:'roadEdit',value:'roadWidth',detail:'5'}]};
 for(const message of ['Make Turn 4 feel like a surprise over a crest.', 'Do not change Turn 6.',
  'Make Turn 4 faster and Turn 5 slower.', 'I want a better view at Turn 3.',
  'Make Turn 3 faster. Leave Turn 3 alone.', 'Turn 4 should be flat out with hard braking.']){
  const a=await road.ask(message,unsafe);
  assert.equal(a.plan,undefined,message);
  assert.equal(a.operation,undefined,message);
 }
 assert.equal((await road.ask('Make the road 6 m wide.')).operation.value,'roadWidth');
 assert.equal((await road.ask('Open the next 4 bends by 30%.')).operation.value,'openBends');
 assert.equal(RoadMath.fitCorner(FreeDraw.build(FreeDraw.example()),0,{percent:9}),undefined);
});

test('repeating a braking cue while adding one detail does not tighten twice',async()=>{
 const road=sketch(108);
 const first=await road.ask('Okay, just make Turn 7 need hard braking.');
 first.apply();
 const next=await road.ask('Turn 7 needs hard braking and 2% off camber.');
 assert.equal(next.target.after,first.target.after);
 assert.deepEqual(next.target.goal,{camber:-2});
 next.apply();
});

test('local crests and dips use both grades and preserve the opposite half',async()=>{
 const road=sketch();
 const crest=await road.ask("I'd like a gentle crest right at the apex of Turn 4.");
 assert.match(crest.plan.summary,/Crest · approach [\d.]+%, departure -/);
 crest.apply();
 const base=road.route;
 const dip=await road.ask('Now give Turn 6 a small dip on the exit.');
 assert.match(dip.plan.summary,/Dip · approach -[\d.]+%, departure [\d.]+%/);
 dip.apply();
 const [start,end]=survey(base)[5];
 for(let s=start;s<=(start+end)/2;s+=.5)
  for(const k of ['grade','z'])assert.ok(Math.abs(Banking.sample(road.route,s)[k]-Banking.sample(base,s)[k])<1e-6);
 const steep=await road.ask('Turn 12 should have a short crest on entry.');
 assert.equal(steep.plan,undefined);
 const copy=await road.ask('Do the same on Turn 11.');
 assert.match(copy.plan.summary,/Crest/);
 assert.ok(copy.target.goal.relief>0);
 copy.apply();
});
