import assert from 'node:assert/strict';
import {checkRoadAction,checkActions,projectLayout} from './ui/workspace_actions.js';
import {localRoadAction,roadReply,proposal,designPreview} from './ui/road_wizard.js';
import {planWorkspace} from '../helper/workspace.mjs';

const road=(value,detail)=>({op:'roadEdit',value,detail});
const bank=road('bank','-4,80');
for(const [mode,text,expected] of [
 ['plan','Add a 200 m straight',road('straight','200')],
 ['plan','Add a 24 m right hairpin',road('rightHairpin','24')],
 ['plan','Draw a left hairpin with a radius of 15 metres',road('leftHairpin','15')],
 ['plan','Make the road 6 m wide',road('roadWidth','6')],
 ['plan','Make it 0.5 m wider',road('roadWidth','6')],
 ['elevation','Set grade to -5%',road('grade','-5')],
 ['camber','Bank left 4° over 80 m',bank],
 ['camber','Could you please bank this corner 4 degrees to the left for 80 meters?',bank],
 ['installed','Bank right 4° over 80 m',road('bank','4,80')],
 ['installed','Set bank width to 10 m',road('bankWidth','10')],
 ['installed','Smooth width by 40 m',road('smoothing','40')],
 ['survey','Preview section 2',road('section','2')]
]){
 const snapshot={state:{mode,width:5.5}};
 const {operation}=await roadReply(()=>{throw Error('Local requests must stay local')},snapshot,text,[]);
 assert.deepEqual(operation,expected);
 checkRoadAction(mode,operation);
}
for(const request of ['Do not bank left 4°','Bank left 4° and save','explain bank left 4°','Bank left NaN'])
 assert.equal(localRoadAction(request,'plan'),undefined);
for(const item of [road('bank','0,0'),road('grade','Infinity'),road('straight','29001'),road('smoothing','1.1'),
 road('bank','17'),road('bank','2,80,4'),road('roadWidth','2'),road('section','0'),road('section','2.3'),
 road('bankWidth','19'),road('leftHairpin','7'),road('install','0')])
 assert.throws(()=>checkActions([item]));
assert.throws(()=>checkActions([bank,bank]));
assert.throws(()=>checkRoadAction('survey',bank));
assert.throws(()=>projectLayout({layout:{},buttons:{order:[]}},[bank]));

const state={mode:'installed',length:500,station:200,selection:'new'};
let valid=true,applied=false;
const snapshot={state,current:()=>valid,propose:(...args)=>{
 assert.deepEqual(args,['bank',-4,80]);
 return {summary:'Turn',apply(){applied=true}};
}};
const answer={decision:'allow',intent:'preview',actions:[bank],proposal:'',reply:'Try this turn.',revise:false,escalate:false};
async function plan(context,actions){
 const fetcher=async()=>Response.json({status:'completed',usage:{input_tokens:100,output_tokens:50},
  output:[{content:[{type:'output_text',text:JSON.stringify({...answer,actions})}]}]});
 return planWorkspace('Try a gentle left tilt here',JSON.stringify(context),'fixture',{fetcher});
}
const context={state:{roadEditor:state},turns:[]};
const request=async(method,data)=>{
 if(method==='status')return {chat:true,workspace:2,roadEditor:1};
 assert.equal(method,'plan');
 assert.equal(data.context,'Contour workspace v2\n'+JSON.stringify(context));
 return plan(context,[bank]);
};
const text='Try a gentle left tilt here';
const result=await roadReply(request,snapshot,text,[]);
const turn=proposal(snapshot,result.operation);
assert.equal(applied,false);
valid=false;
assert.throws(()=>turn.apply(),/changed/);
assert.equal(applied,false);
valid=true;
await assert.rejects(roadReply(async(method,data)=>{
 const response=await request(method,data);
 if(method==='plan')valid=false;
 return response;
},snapshot,text,[]),/changed/);
await assert.rejects(plan(context,[road('grade','4')]));
await assert.rejects(plan(context,[{op:'editRoute',value:'open',detail:''}]));
await assert.rejects(plan({state:{},turns:[]},[bank]));
const old=await roadReply(async method=>{
 assert.equal(method,'status');
 return {chat:true,workspace:2};
},snapshot,text,[]);
assert.match(old.reply,/local road commands/);
console.log('Road Wizard quick edits, request boundaries, stale editor checks and planner passed.');

const fresh={state:{mode:'plan',stageGenerator:1,length:0,points:0},current:()=>true};
assert.equal((await roadReply(async()=>({}),{...fresh,state:{...fresh.state,points:10}},'I want a more technical stage',[])).operation,undefined);
const wild=road('stage','4200,wild,rolling,5.5');
const offline=async()=>{throw Error('offline')};
const challenge='draw me up a wild stage, turn after turn after turn, i dont want to know whats coming when im driving this';
assert.deepEqual((await roadReply(offline,fresh,challenge,[])).operation,wild);
assert.deepEqual((await roadReply(offline,fresh,'Create a 2.5 km fast downhill stage 6 m wide',[])).operation,
 road('stage','2500,fast,descent,6'));
assert.deepEqual(checkRoadAction('plan',wild),['stage',4200,'wild','rolling',5.5]);
for(const mode of ['installed','survey'])assert.throws(()=>checkRoadAction(mode,wild));
for(const detail of ['0,wild,rolling,5','10001,fast,climb,6','500,fast,climb,16','800,flowing,?,5','500,fast,flat,5,2'])
 assert.throws(()=>checkRoadAction('plan',road('stage',detail)));
for(const message of ['Do not draw a wild stage','Make the road wider','Give the road 3 degrees of camber'])
 assert.equal((await roadReply(offline,fresh,message,[])).operation,undefined);
assert.equal((await roadReply(offline,snapshot,challenge,[])).operation,undefined);
await assert.rejects(plan({state:{roadEditor:{mode:'plan'}},turns:[]},[wild]));
const stageContext={state:{roadEditor:fresh.state},turns:[]};
const hosted=async method=>method==='status'?{chat:true,workspace:2,roadEditor:1,stageGenerator:1}:plan(stageContext,[wild]);
assert.deepEqual((await roadReply(hosted,fresh,'Make me a real rollercoaster',[])).operation,wild);

const extended={...fresh,state:{...fresh.state,sketchEdits:1,points:12,length:400}};
const combo=[road('bankTurns','5'),road('lift','2,100')];
const message='Bank the turns up to 5 degrees and raise it 2 m over 100 m';
assert.deepEqual((await roadReply(offline,extended,message,[])).operation,combo);
const updatedContext={state:{roadEditor:extended.state},turns:[]};
assert.deepEqual((await plan(updatedContext,combo)).actions,combo);
await assert.rejects(plan(stageContext,combo));
await assert.rejects(plan(updatedContext,[...combo,wild]));
await assert.rejects(plan(updatedContext,[...combo,road('grade','2')]));
await assert.rejects(plan(updatedContext,[...combo,bank]));
await assert.rejects(plan(updatedContext,[road('lift','4,1')]));
await assert.rejects(plan(updatedContext,[road('bankTurns','17')]));
await assert.rejects(plan(updatedContext,[...combo,{op:'example',value:'Corner Scout',detail:''}]));
await assert.rejects(plan(updatedContext,Array(7).fill(road('straight','10'))));
const repair={op:'editRoute',value:'verges',detail:''};
await assert.rejects(plan({state:{freeDraw:true},turns:[]},[repair]));
assert.deepEqual((await plan({state:{freeDraw:true,vergeReview:1},turns:[]},[repair])).actions,[repair]);

const local={...extended,state:{...extended.state,bendRefit:1,variableWidth:true}};
const repairable={state:{...local.state,edgeRepair:1,tightEdges:true}};
for(const text of ['Fix tight edges','can you fix those tight edges for me automatically?','Repair all the tight inside edges'])
 assert.deepEqual((await roadReply(offline,repairable,text,[])).operation,road('repairEdges',''));
assert.match((await roadReply(offline,{state:{...repairable.state,tightEdges:false}},'Fix tight edges',[])).reply,/no tight/);
assert.throws(()=>checkRoadAction('plan',road('repairEdges','ignore')));
assert.throws(()=>checkRoadAction('installed',road('repairEdges','')));
const remaining=road('openRemaining','1.4');
for(const text of ['ok instead can you make all the turns after this point wider and longer','Widen all remaining turns','widen the next turn then move the little arrow to the next turn and repeat'])
 assert.deepEqual((await roadReply(offline,local,text,[])).operation,remaining);
assert.deepEqual((await roadReply(offline,local,'WIDEN THE NEXT TURN',[])).operation,road('openBends','1.4,1'));
assert.match((await roadReply(offline,local,'how do I use the pen tool?',[])).reply,/Alt-drag a handle/);
assert.match((await roadReply(offline,local,'how do i add a point to the already existing path?',[])).reply,/Add point/);
assert.match((await roadReply(offline,local,'ok go',[{failed:true,outcome:'Tight inside edge'}])).reply,/No preview.*Tight inside/);
assert.throws(()=>checkRoadAction('plan',road('openRemaining','2.5')));
const initial=road('openBends','1.4,4');
const revised=road('openBends','1.3,4');
const prompt='The next several turns, keep them in the same pattern but wider. As if we multiplied the stage size by 1.4x, keeping the same road width';
assert.deepEqual((await roadReply(offline,local,prompt,[])).operation,initial);
const history=[{request:prompt,actions:[initial],outcome:'Proposed only.'}];
assert.deepEqual((await roadReply(offline,local,'ok proceed, but make it 1.3 insttead',history)).operation,revised);
assert.deepEqual((await roadReply(offline,local,'Open the next 4 bends by 30%',[])).operation,revised);
assert.equal((await roadReply(hosted,local,'thats fine',history)).operation,undefined);
assert.deepEqual((await roadReply(hosted,local,'Draw a new stage',[])).operation,wild);
const bendContext={state:{roadEditor:local.state},turns:[]};
assert.deepEqual((await plan(bendContext,[revised])).actions,[revised]);
await assert.rejects(plan(updatedContext,[revised]));
await assert.rejects(plan(bendContext,[revised,bank]));
for(const detail of ['1.2','1,3','2.1,3','1.3,0','1.3,3.5','1.3,13'])
 assert.throws(()=>checkRoadAction('plan',road('openBends',detail)));
assert.equal((await roadReply(hosted,local,'Draw a new section on this stage',history)).operation,undefined);

const designing={...local.state,roadMath:1,station:100};
const designContext={state:{roadEditor:designing},turns:[]};
const design=spec=>road('design',JSON.stringify({from:'here',to:300,...spec}));
const rollers=(await roadReply(offline,{state:designing},'Try two gentle rollers over the next 200 m',[])).operation;
assert.equal(rollers.value,'design');
assert.deepEqual((await plan(designContext,[rollers])).actions,[rollers]);
await assert.rejects(plan(bendContext,[rollers]));
await assert.rejects(plan(designContext,[rollers,bank]));
for(const spec of [{},{width:5},{right:'2',extra:1},{camber:'1',trials:Array(8).fill(1)}])
 await assert.rejects(plan(designContext,[design(spec)]));
let current=true;
const designer={state:designing,current:()=>current,propose:(kind,spec)=>{
 assert.equal(kind,'design');
 if(spec.width==='20')throw Error('Would exceed the width limit.');
 return {summary:'response',apply(){current=false}};
}};
const repairDesign=async(method,data)=>{
 if(method==='status')return {chat:true,workspace:2,roadEditor:1};
 assert.match(data.context,/Would exceed the width limit/);
 return plan(designContext,[design({width:'1'})]);
};
const corrected=await designPreview(repairDesign,designer,'Ease the width',[],{operation:design({width:'20'})});
assert.ok(current);
corrected.plan.apply();
assert.throws(()=>corrected.plan.apply(),/changed/);

// Local drive descriptions and revisions must work without an account or network.
const blankRoad={state:{...fresh.state,points:0,sketchEdits:1}};
const pass=await roadReply(offline,blankRoad,
 'Draw a 4 km stage, fast at first then technical. Climb followed by a descent. No hairpins.',[]);
assert.deepEqual(pass.drive,{pass:true,sequence:['fast','wild'],noHairpins:true});
const pendingPass=[{outcome:'Proposed only.',actions:[pass.operation],drive:pass.drive,clearOfHairpins:true}];
for(const text of ['Yes','Sounds good, draw it for me.','Looks good','No hairpins please']){
 const accepted=await roadReply(offline,blankRoad,text,pendingPass);
 assert.equal(accepted.reuse,true);
 assert.equal(accepted.operation,undefined);
}
const wider=await roadReply(offline,blankRoad,'Actually make it 7 m wide',pendingPass);
assert.equal(wider.keepLayout,true);
assert.equal(wider.operation.detail.split(',')[3],'7');
assert.deepEqual(wider.drive,pass.drive);
const unclear=await roadReply(offline,local,"It's too wide.",[]);
assert.match(unclear.reply,/lane.*corners/);
const lane=await roadReply(offline,{state:{...local.state,width:5.5,variableWidth:false}},'the lane',
 [{request:"It's too wide.",reply:unclear.reply}]);
assert.deepEqual(lane.operation,road('roadWidth','5'));
const scene={state:{...designing,survey:{bends:[[120,160,30,80,130],[180,240,-30,50,200],[260,300,40,60,280]]}},
 tune:(indexes,percent)=>({from:100,to:400,right:String(percent)})};
const target=await roadReply(offline,scene,'Tighten the second right a little',[]);
assert.deepEqual(target.target,{indexes:[2],percent:-8});
const again=await roadReply(offline,scene,'Make that 10% instead',
 [{target:target.target,actions:[target.operation],outcome:'Proposed only.'}]);
assert.deepEqual(again.target,{indexes:[2],percent:-10});
for(const text of ["Don't tighten the second right",'How do I tighten the second right?',
 'Tighten the second right and open the first left','Tighten the second right and save'])
 assert.equal((await roadReply(offline,scene,text,[])).operation,undefined);

import {appliedTurn,driveMemory,rememberTurn,rhythm,sectionRequest} from './ui/road_memory.js';
const stages=['gentle','nervous','breather'];
assert.deepEqual(rhythm('a gentle opening, a nervous middle and room to breathe at the finish'),stages);
assert.deepEqual(rhythm('the opening is a warm-up, the middle nervous, the finish a breather'),stages);
const session=[];
const baseRoad={request:'6 m wide instead',originalBrief:'Start gently, nervous middle, no hairpins',
 actions:[road('stage','3000,flowing,rolling,6')],drive:{sequence:stages,noHairpins:true}};
rememberTurn(session,baseRoad);
appliedTurn(session,baseRoad);
rememberTurn(session,{preference:'Keep momentum in my low-powered car'});
const testAnchor={first:6,last:11,count:120,apex:292,side:'right'};
rememberTurn(session,{protect:testAnchor});
const middle={request:'Nervous middle',actions:[design({right:'1'})],feel:{zone:'middle',delta:6}};
rememberTurn(session,middle);appliedTurn(session,middle);
rememberTurn(session,{request:'Nervous finish',outcome:'Superseded before applying.'});
for(let i=0;i<35;i++)rememberTurn(session,{request:'Show the radius near '+i*50+' m'});
assert.equal(session.filter(t=>!t.preference).length,24);
const memory=driveMemory(session);
assert.equal(memory.initial.request,baseRoad.originalBrief);
assert.deepEqual(memory.userPreferences,['Keep momentum in my low-powered car']);
assert.deepEqual(memory.neverApplied,['Nervous finish']);
assert.equal(memory.finish,undefined);
assert.equal(memory.middle[0].feel.delta,6);
const revisit=sectionRequest('Back to the middle. Dial that back a bit.',{
 state:{length:3000},shapeSection(from,to,goal,pin){
  assert.deepEqual([from,to,goal,pin],[1000,2000,-3,testAnchor]);
  return {spec:{from,to,right:'k 25 *'},delta:-3};
 }
},session);
assert.equal(revisit.feel.remaining,2.8);
const protectedScene={state:{length:3000},shapeSection(){throw Error('No edit expected')}};
for(const msg of ['Do not make the middle nervous','What made the finish nervous?',
 'Give me a breather in the last 300 m','Make the second right calmer','Make the middle nervous and save'])
 assert.equal(sectionRequest(msg,protectedScene,session),undefined);
const replacement={request:'A fresh stage',actions:[road('stage','2000,fast,flat,6')]};
rememberTurn(session,replacement);appliedTurn(session,replacement);
assert.deepEqual(session,[replacement]);
assert.equal(driveMemory(session).preserveDuringSectionEdits,undefined);
assert.equal(driveMemory(session).userPreferences,undefined);
