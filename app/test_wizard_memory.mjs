import assert from 'node:assert/strict';
import {test} from 'node:test';
import {assistantSession} from './ui/helper.js';
import {roadStore,stageScope,compactRoad,restoredRoad} from './ui/road_store.js';
import {driveMemory,resumeBrief,preferenceFor,rememberTurn,noteRequest} from './ui/road_memory.js';
import {roadReply} from './ui/road_wizard.js';

function storage(){
 const files=new Map();
 return async(method,{scope,records,expected})=>{
  const key=JSON.stringify(scope),prior=files.get(key)??{version:'',records:[]};
  if(method==='wizard.memory.get')return structuredClone(prior);
  assert.equal(expected,prior.version);
  const result={version:String(+expected+1),records:JSON.parse(JSON.stringify(records))};
  files.set(key,result);
  return result;
 };
}

test('save as, preferences, stale updates, and previews stay isolated',async()=>{
 const rpc=storage(),a={sketch:'a',revision:'r'},b={sketch:'b',revision:'r'};
 const store=await roadStore(rpc);
 store.turns.push({request:'Draw a gentle start',actions:[{value:'stage',detail:'2000,flowing,flat,6'}],
  outcome:'Applied as an unsaved edit.',reply:'private text',images:['private image']},
  {request:'not accepted',outcome:'Proposed only.'});
 await store.save(a);
 const copy=await roadStore(rpc,a);
 await copy.save(b);
 await Promise.all([copy.note('forest'),copy.note('low power')]);
 assert.deepEqual((await roadStore(rpc,b)).brief.userPreferences,['forest','low power']);
 assert.equal((await roadStore(rpc,a)).brief.userPreferences,undefined);
 const stale=await roadStore(rpc,b);
 await copy.clear();
 await assert.rejects(stale.note('stale'));
 assert.equal((await roadStore(rpc,b)).brief,undefined);
 assert.doesNotMatch(JSON.stringify(compactRoad(store.turns)),/private|accepted/);
 assert.equal((await roadStore(rpc,a)).brief.initial.request,'Draw a gentle start');
});

test('section intent and selected corner survive without replaying operations',async()=>{
 const records=[{request:'Make the middle nervous',measurements:'4%',feel:{zone:'middle',delta:4}},
  {protect:{first:4,last:9,count:20,apex:300,side:'right'}},{preference:'avoid hairpins'}];
 const turns=restoredRoad(records);
 assert.deepEqual(JSON.parse(JSON.stringify(compactRoad(turns))),records);
 const result=await roadReply(async()=>assert.fail(),{state:{mode:'plan',points:20,length:3000,sketchEdits:1},
  shapeSection(from,to,goal,pin){
   assert.deepEqual([from,to,goal,pin.apex],[1000,2000,-2,300]);
   return {spec:{from,to,right:'k 20 *'},delta:-2};
  }},'Back to the middle, dial it back a bit.',turns);
 assert.equal(result.feel.delta,-2);
 assert.equal(driveMemory(turns).userPreferences[0],'avoid hairpins');
});

test('painting session switches draft IDs even on identical stage and revision',async()=>{
 const rpc=storage();
 let id='a',context,release,entered;
 const waiting=new Promise(resolve=>entered=resolve);
 const editor={memoryScope:()=>stageScope('road',{id,stage:'road'}),memoryRpc:rpc,
  request:async(method,data)=>{
   if(method==='status')return {chat:true,workspace:2};
   context=data.context;
   if(data.text==='slow request'){entered();await new Promise(resolve=>release=resolve)}
   return {reply:'answer',intent:'discuss',actions:[],proposal:''};
  }};
 const ask=assistantSession(editor,{}, {},{clear(){}},()=>{},async()=>null);
 await ask('Remember that I like cactus');
 const slow=ask('slow request');
 await waiting;
 id='b';ask.sync();release();
 assert.equal(await slow,undefined);
 await ask('Remember that I like pines');
 await ask('Give me advice');
 assert.match(context,/pines/);
 assert.doesNotMatch(context,/cactus|slow request/);
 id='a';
 await ask('Give me advice');
 assert.match(context,/cactus/);
 assert.doesNotMatch(context,/pines/);
 await ask('forget this road');
 assert.doesNotMatch(await ask('show my brief'),/cactus/);
 id='b';
 assert.match(await ask('show my brief'),/pines/);
 await ask('Remember that I want to carry speed in the MX-5.');
 const recap=await ask('Where did we leave off?');
 assert.match(recap,/2. I want to carry speed in the MX-5/);
 assert.equal(await ask('Remind me what we decided?'),recap);
 assert.doesNotMatch(recap,/cactus/);
 assert.equal(preferenceFor('Remember that I’m driving an MX-5.'),'I’m driving an MX-5.');
 assert.match(resumeBrief({userPreferences:['old','MX-5']},'draft'),/draft’s brief\n“MX-5”/);
});

import {roadEditor} from './ui/road_editor.js';
test('editor Save As, resume, import and stage handoff do not share live turns',async t=>{
 const files=storage(),saved=new Map(),elements=new Map();
 const element=id=>{
  if(!elements.has(id))elements.set(id,{value:'',setAttribute(){},showModal(){this.open=true},
   close(){this.open=false},replaceChildren(page){if(page)queueMicrotask(()=>page.onload())},
   dispatchEvent(){}});
  return elements.get(id);
 };
 const previous={document:globalThis.document,prompt:globalThis.prompt};
 t.after(()=>Object.assign(globalThis,previous));
 let editor;
 globalThis.document={getElementById:element,createElement(){
  editor={open(){},setStyle(){},changed:()=>false,markSaved(){},serialize:()=>'{}',wizard:()=>({state:{},current:()=>true})};
  return {contentWindow:{contourDrawing:editor},dataset:{}};
 }};
 globalThis.prompt=()=>'Same name';
 const rpc=async(method,p)=>{
  if(method==='sketch.save'){
   const row={...p,id:p.id??String(saved.size+1),revision:'r'};
   saved.set(row.id,row);return row;
  }
  if(method==='sketch.get')return saved.get(p.id);
  if(method==='sketch.list')return [];
  if(method==='stage.create_sketch')return {stage:'new-stage'};
  return files(method,p);
 };
 const open=()=>roadEditor({rpc,current:()=>null,canOpen:()=>true,hasChanges:()=>false,
  refreshStageList:async()=>{},load:async()=>true,afterCreate(){},note(){}});
 let road=open();
 await road.openNew();
 road.wizard().memory.turns.push({preference:'flowing'});
 await editor.save(false);
 await editor.save(true);
 await road.wizard().memory.note('forest');
 assert.deepEqual((await roadStore(rpc,{sketch:'1',revision:'r'})).brief.userPreferences,['flowing']);
 editor.detach();
 assert.equal(road.wizard().memory.turns.length,0);
 element('roadEditor').close();
 road=open();
 element('newTrackDialog').open=true;
 element('savedSketch').value='2';
 await element('resumeSketch').onclick();
 assert.deepEqual(road.wizard().memory.brief.userPreferences,['flowing','forest']);
 await element('roadCreate').onclick();
 assert.deepEqual((await roadStore(rpc,{stage:'new-stage'})).brief.userPreferences,['flowing','forest']);
});

test('long sketch conversations retain notes, corrections and the original stage across saves',async()=>{
 const rpc=storage(),scope={sketch:'endurance',revision:'r'};
 const store=await roadStore(rpc,scope);
 const stage={request:'Momentum road',outcome:'Saved edit.',actions:[{value:'stage',detail:'4000,fast,flat,7'}]};
 rememberTurn(store.turns,stage);
 for(let n=1;n<=40;n++){
  const text='Remember that Turn '+n+' needs a lift.';
  const note=await roadReply(async()=>assert.fail(),{state:{sketchEdits:1}},text,store.turns);
  rememberTurn(store.turns,{...note,request:text});
  rememberTurn(store.turns,{request:'How does the entry look?'});
 }
 await store.save(scope);
 const opened=await roadStore(rpc,scope);
 const update=noteRequest('Actually, Turn 4 should be flat out instead.',opened.brief.userPreferences);
 assert.equal(update.replaceNote,3);
 await opened.note(update.preference,update.replaceNote);
 await opened.save(scope);
 const {brief}=await roadStore(rpc,scope);
 assert.equal(brief.initial.request,'Momentum road');
 assert.equal(brief.userPreferences.length,40);
 assert.equal(brief.userPreferences.at(-1),'Turn 4 should be flat out instead.');
 assert.ok(brief.userPreferences.includes('Turn 1 needs a lift.'));
 assert.ok(brief.userPreferences.includes('Turn 40 needs a lift.'));
 assert.ok(!brief.userPreferences.includes('Turn 4 needs a lift.'));
 assert.match(noteRequest('Actually, Turn 4 should be tighter.',['Turn 4 is fast','Turn 4 is narrow']).reply,/unchanged/);
 assert.equal(noteRequest('Replace note 2 with a gentle entry',brief.userPreferences).replaceNote,1);
 assert.equal(noteRequest('Actually, Turn 4 should be tighter?',brief.userPreferences),undefined);
});

test('numbered bends use the complete road even after moving, and a revision retains its target',async()=>{
 const bends=Array.from({length:100},(_,i)=>[i*50,i*50+30,30,80,i*50+15]);
 const scene={state:{sketchEdits:1,points:200,roadMath:1,mode:'plan',station:4200,survey:{bends:bends.slice(20)}},
  allBends:()=>bends,tune:([i],percent,full)=>{
   assert.ok(full);assert.equal(i,3);return {from:100,to:300,right:String(percent)};
  }};
 const offline=async()=>assert.fail();
 const first=await roadReply(offline,scene,'Back to Turn 4, tighten it by 8%',[]);
 assert.equal(first.target.percent,-8);
 const next=await roadReply(offline,scene,'Make that 10% instead',[{target:first.target,actions:[first.operation],outcome:'Proposed only.'}]);
 assert.equal(next.target.percent,-10);
 assert.equal((await roadReply(offline,scene,'Open Turn 110',[])).operation,undefined);
});

test('same bend, separate goals, conversational revisions and a different draft',async()=>{
 const rpc=storage();
 let draft='pine';
 const editor={memoryRpc:rpc,memoryScope:()=>({stage:'hill',draft}),
  request:async method=>method==='status'?{chat:true,workspace:2}:{reply:'Advice',proposal:'',intent:'discuss',actions:[]}};
 const session=()=>assistantSession(editor,{}, {},{clear(){}},()=>{},async()=>null);
 const ask=session();
 for(const text of ['Turn 4 needs hard braking.','Turn 4 should have neutral camber.',
   'I want an early view of the bridge at Turn 4.','Turn 6 needs a lift.'])await ask(text);
 await ask('Actually, Turn 4 should only need a brush of the brakes.');
 await ask('How should the approach to Turn 4 feel now?');
 await ask('Just the camber there — a little off camber instead.');
 await ask('Back to Turn 6, I want hard braking instead.');
 await ask('For Turn 4, I want a later view of the bridge.');
 const before=await session()('Show my brief');
 assert.match(before,/brush of the brakes/);
 assert.match(before,/off camber/);
 assert.match(before,/later view/);
 assert.match(before,/Turn 6.*hard braking/);
 assert.doesNotMatch(before,/needs a lift|neutral camber|early view|Turn 4 needs hard braking/);
 draft='desert';
 await ask('Turn 4 needs hard braking.');
 draft='pine';
 await ask('Just a lift there instead.');
 assert.equal(await ask('Show my brief'),before);
});

test('compound preferences retain the untouched details across two Free Draw changes',async()=>{
 const turns=[],snapshot={state:{sketchEdits:1}};
 for(const text of ['Turn 7 needs hard braking, neutral camber and a clear view of the valley.',
  'Actually, just a lift there instead.','Make the camber a little positive there.']){
  const note=await roadReply(async()=>assert.fail(),snapshot,text,turns,turns.length?7:undefined);
  rememberTurn(turns,{...note,request:text});
 }
 const [result]=compactRoad(turns);
 assert.equal(turns.length,1);
 assert.match(result.preference,/lift/);
 assert.match(result.preference,/positive/);
 assert.match(result.preference,/valley/);
 assert.doesNotMatch(result.preference,/neutral|hard braking/);
});

test('questions, ambiguous revisions, praise and geometry instructions avoid overwrites',()=>{
 const notes=['Turn 4 needs hard braking on entry','Turn 4 needs a lift on exit','Turn 4 has neutral camber'];
 for(const text of ['Would less braking help there?','I like that camber','Keep the camber unchanged',
  'Tighten Turn 4 by 10%','Less braking on Turns 4 and 5','Make the next turn blind','I want to see the map'])
  assert.equal(noteRequest(text,notes,4),undefined,text);
 assert.match(noteRequest('Less braking there',notes,4).reply,/Which one/);
 assert.equal(noteRequest('Less braking on entry',notes,4).replaceNote,0);
 assert.equal(noteRequest('Keep the camber, just a lift on entry instead',notes,4).replaceNote,0);
 assert.equal(noteRequest('Turn 4 should have more camber on exit',notes).replaceNote,2);
});
