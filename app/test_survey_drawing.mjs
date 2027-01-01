import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {guideCurve,movePoint,pullRadius,bendWarnings} from './ui/survey_curve.js';
import {smoothStroke} from './ui/survey_stroke.js';
import {SurveyExplorer,areaBox,areaSize,visibleBoxes} from './ui/survey_browser.js';
import {SurveyReview} from './ui/survey.js';
import {roadReply} from './ui/road_wizard.js';

const html=await readFile(new URL('./ui/index.html',import.meta.url),'utf8');
const noNetwork=()=>{throw Error('Survey request left this machine')};
const distance=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
const noop=()=>{};
function desktop(rpc=noNetwork){
 const paint=new Proxy({},{get:()=>noop});
 const controls=new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,{
  setAttribute(k,v){this[k]=v},getAttribute(k){return this[k]},focus:noop,style:{},textContent:'',
  querySelector:()=>({}),setPointerCapture:noop,getContext:()=>paint,replaceChildren:noop,append:noop,
 }]));
 const $=id=>controls.get(id);
 Object.assign(globalThis,{window:{},document:{getElementById:$,createElement:()=>({append:noop})},ResizeObserver:class{observe(){}},devicePixelRatio:1});
 const editor=new SurveyReview({rpc});
 const map=editor.map;
 Object.assign(map,{clientWidth:720,clientHeight:440});
 Object.assign(editor,{token:'test',source:{width:720,height:440},units:[1,1],z:1,origin:[360,220]});
 editor.dialog.open=true;
 $('surveyRadius').value='0';
 $('surveyWidth').value='4.2';
 editor.resetGuide([]);
 editor.render();
 function event([offsetX,offsetY],button=0){return {offsetX,offsetY,button,pointerId:3,preventDefault:noop}}
 function stroke(path,button=0){
  map.onpointerdown(event(path[0],button));
  for(const p of path.slice(1))map.onpointermove(event(p,button));
  map.onpointerup(event(path.at(-1),button));
 }
 function key(key,rest={}){editor.dialog.onkeydown({key,target:map,preventDefault:noop,...rest})}
 return {editor,$,map,event,stroke,key};
}

test('Irregular mouse motion makes one smooth edit, including a pause and a second stroke',()=>{
 const {editor,$,stroke,key}=desktop();
 const samples=Array.from({length:121},(_,i)=>[60+3*i,200+Math.sin(i*2.4)*2.5]);
 samples.splice(30,0,...Array(75).fill(samples[30]));
 stroke(samples);
 assert.equal(editor.edits.length,1);
 assert.deepEqual(editor.points[0],samples[0]);
 assert.deepEqual(editor.points.at(-1),samples.at(-1));
 assert.ok(editor.points.length<30);
 assert.deepEqual(editor.analysis.spots,[]);
 assert.ok(editor.curve.line.slice(5,-5).every(p=>Math.abs(p[1]-200)<1.5));
 assert.equal($('surveyUndo').textContent,'Undo stroke');
 const first=editor.guide;
 stroke([first.at(-1),[450,203],[504,246],[581,271]]);
 assert.deepEqual(editor.guide.slice(0,first.length),first);
 assert.deepEqual(editor.guide.at(-1),[581,271]);
 assert.ok(!editor.curve.issue);
 const second=editor.guide;
 key('z',{ctrlKey:true});assert.equal(editor.guide,first);
 key('z',{ctrlKey:true,shiftKey:true});assert.equal(editor.guide,second);
 $('surveyClear').onclick();assert.equal(editor.points.length,0);
 $('surveyUndo').onclick();assert.equal(editor.guide,second);
 stroke([[600,270]]);
 assert.equal($('surveyRedo').hidden,true);
});

test('Smoothing preserves a hairpin, pinned ends and non-square ground units',()=>{
 const intended=[
  ...Array.from({length:91},(_,i)=>[i*2,20]),
  ...Array.from({length:31},(_,i)=>[180+20*Math.sin((i+1)*Math.PI/31),40-20*Math.cos((i+1)*Math.PI/31)]),
  ...Array.from({length:90},(_,i)=>[178-i*2,60])];
 const shaky=intended.map(([x,y],i)=>[x+1.2*Math.sin(i*1.7),y+Math.sin(i*2.2)]);
 for(const scale of [.6,1,3]){
  const pts=smoothStroke(shaky,[1,1],scale);
  const same=smoothStroke(shaky.map(([x,y])=>[x*2,y/2]),[.5,2],scale);
  assert.deepEqual(pts,same.map(([x,y])=>[x/2,y*2]));
  assert.deepEqual(pts[0],shaky[0]);
  assert.deepEqual(pts.at(-1),shaky.at(-1));
  const {line}=guideCurve(pts,[1,1]);
  assert.ok(Math.max(...line.map(p=>p[0]))>197);
  assert.ok(line.every(p=>intended.some(q=>distance(p,q)<3)));
 }
 assert.deepEqual(smoothStroke([[4,4],[4,4]],[1,1],1),[]);
});

test('Drag the curve between points, cancel, adjust the end or pan without a stray knot',()=>{
 const {editor,$,map,event,stroke,key}=desktop();
 stroke([[65,90],[66,91]]);
 stroke([[515,90]]);
 assert.deepEqual(editor.points,[[66,91],[515,90]]);
 const original=editor.guide;
 map.onpointerdown(event([250,91]));
 map.onpointermove(event([246,139]));
 assert.equal(editor.points.length,3);
 key('Escape');assert.equal(editor.guide,original);
 map.onpointerup(event([246,139]));assert.equal(editor.guide,original);
 stroke([[250,91],[250,136]]);
 assert.equal(editor.points.length,3);
 assert.ok(Math.abs(editor.points[1][1]-136)<1);
 $('surveyUndo').onclick();assert.equal(editor.guide,original);
 key('2');stroke([[515,90],[536,111]]);
 assert.deepEqual(editor.points.at(-1),[536,111]);
 const prior=editor.guide,view=editor.origin;
 stroke([[536,111],[585,193]],2);
 assert.equal(editor.guide,prior);assert.notDeepEqual(editor.origin,view);
 key(' ');stroke([[245,184],[420,151]]);
 editor.dialog.onkeyup({key:' '});
 assert.equal(editor.guide,prior);
 key('4');stroke([[225,174],[450,180]]);
 assert.equal(editor.guide,prior);
 key('1');
 map.onpointerdown(event([210,100]));map.onpointermove(event([530,216]));
 map.onlostpointercapture(event([530,216]));
 assert.equal(editor.guide,prior);
 assert.equal(editor.drag,null);
});

test('Auto blends a correction by station and leaves distant control points untouched',()=>{
 const guide=Array.from({length:48},(_,i)=>[50+i*16,90]);
 const {line}=guideCurve(guide,[1,1]);
 assert.equal(bendWarnings(line,[1,1],4.2).length,0);
 for(const dy of [2,5,10,20,30,40]){
  const target=[guide[20][0],90+dy],c=guideCurve(guide,[1,1]);
  const radius=pullRadius(guide[20],target,[1,1]);
  const edit=movePoint(guide,c,20,target,radius,{width:900,height:400});
  assert.equal(edit[20],target);
  for(let i=0;i<guide.length;i++)if(Math.abs(i-20)*16>=radius)assert.equal(edit[i],guide[i]);
  assert.deepEqual(bendWarnings(guideCurve(edit,[1,1]).line,[1,1],4.2),[]);
 }
});
test('Suggestions are previews. Cancel restores the camera and undo restores the exact previous guide',async()=>{
 const choices=[
  {points:[[60,170],[255,140],[570,170]],length:514,rise:20},
  {points:[[99,130],[522,135]],length:423,rise:-3}
 ];
 const calls=[];
 const {editor,$,stroke,map,key}=desktop(async(k,args)=>{
  assert.equal(k,'survey.suggest_road');
  calls.push(args);return {choices};
 });
 const original=editor.guide,origin=editor.origin;
 await $('surveyFind').onclick();
 assert.deepEqual(calls[0],{token:'test',width_m:4.2,bounds:[[0,0],[720,440]]});
 assert.equal(editor.editable,false);
 assert.equal($('surveyNext').hidden,true);
 assert.equal(editor.guide,original);
 assert.equal($('nextMatch').hidden,false);
 $('nextMatch').onclick();
 assert.match($('matchStats').textContent,/423 m/);
 assert.equal(editor.match.index,1);
 stroke([[240,170],[300,170]]);
 key('Escape');
 assert.equal(editor.origin,origin);
 assert.equal(editor.z,1);
 assert.equal(editor.match,null);
 assert.equal(editor.guide,original);
 assert.equal(editor.editable,true);
 stroke([[60,180]]);assert.match($('surveyFind').textContent,/from here/);
 await editor.findRoad();
 assert.deepEqual(calls.at(-1).route_pixels,[[60,180]]);
 $('cancelMatch').onclick();
 stroke([[574,166]]);
 const old=editor.guide;
 $('surveyFollow').checked=true;
 $('surveyGround').checked=false;
 await editor.findRoad();
 assert.deepEqual(calls.at(-1).route_pixels,old);
 assert.equal(editor.guide,old);
 $('useMatch').onclick();
 assert.equal(editor.guide,choices[0].points);
 assert.equal($('surveyGround').checked,false);
 assert.equal($('surveyFollow').checked,false);
 assert.equal(editor.tool,'insert');
 assert.equal($('surveyUndo').textContent,'Undo trace');
 assert.equal($('surveyNext').disabled,true);
 editor.undo();
 assert.equal(editor.guide,old);assert.equal($('surveyFollow').checked,true);
 editor.redo();
 assert.equal(editor.guide,choices[0].points);assert.equal($('surveyFollow').checked,false);
 map.onwheel({preventDefault:noop,offsetX:150,offsetY:220,deltaY:2000});
 await editor.findRoad();
 assert.equal(calls.at(-1).snap_m,40);
});

test('No match keeps the stroke and a busy survey cannot start a second search',async()=>{
 let finish;
 const {editor,$,stroke}=desktop(()=>new Promise(done=>{finish=done}));
 stroke([[125,155],[260,160],[423,215]]);
 const guide=editor.guide;
 const waiting=editor.findRoad();
 assert.ok(editor.busy);
 await editor.findRoad();
 stroke([[200,155],[203,169]]);
 assert.equal(editor.guide,guide);
 finish({choices:[],message:'No continuous road in this area.'});
 await waiting;
 assert.equal(editor.guide,guide);assert.equal(editor.match,null);
 assert.equal(editor.editable,true);
 assert.match($('surveyStatus').textContent,/No continuous road/);
 editor.undo();assert.equal($('surveyStatus').textContent,'');
});

test('Natural survey questions stay local and follow the guide on screen',async()=>{
 const {editor,stroke}=desktop();
 const ask=text=>roadReply(noNetwork,editor.wizard(),text,[]);
 assert.equal((await ask("I don't want to draw this by hand")).findRoad,'Find a road');
 assert.equal((await ask('Can you find a road on my lidar?')).findRoad,'Find a road');
 assert.match((await ask('My mouse is really shaky')).reply,/sketch/);
 stroke([[151,235]]);
 assert.equal((await ask('Trace from here')).findRoad,'Trace from here');
 stroke([[465,249]]);
 assert.equal((await ask('Can you follow the road between those points?')).findRoad,'Follow road between points');
 assert.match((await ask('How do I only move one bend?')).reply,/drag radius/);
});
test('A late gap report cannot mark a different stroke, width or survey',async t=>{
 const pending=[],jobs=[];
 t.mock.method(globalThis,'setTimeout',callback=>{jobs.push(callback)});
 const {editor,$,stroke}=desktop((method,args)=>{
  assert.equal(method,'survey.inspect_line');
  return new Promise(done=>pending.push({args,done}));
 });
 editor.dialog.isConnected=true;
 stroke([[36,90],[370,91]]);
 const previous=jobs.pop()();
 $('surveyWidth').value=6;
 $('surveyWidth').oninput();
 const newer=jobs.pop()();
 const gap={at_m:124,side:'4 m to the right',pixel:[161,95]};
 pending[0].done({gap});await previous;
 assert.equal($('surveyIssue').hidden,true);
 assert.equal(pending[1].args.width_m,6);
 pending[1].done({gap});await newer;
 assert.match($('surveyIssue').textContent,/124 m.*right/);
 $('surveyIssue').onclick();
 assert.deepEqual(editor.issuePin,gap.pixel);
 assert.deepEqual(editor.origin,gap.pixel);
 $('surveyClear').onclick();
 assert.equal(editor.issuePin,null);
 assert.equal($('surveyIssue').hidden,true);
 editor.undo();
 const final=jobs.pop()();
 editor.token='another-survey';
 pending[2].done({gap});await final;
 assert.equal($('surveyIssue').hidden,true);
});
const forestSource={filename:'Forest.tif',overview:true,width:10012,height:10012,resolution_m:[1,1],area_limit:16000000,focus:[5222,3190]};
const roadChoice={length:1600,rise:12,points:[[250,900],[1050,900],[1850,900]],
 elevation_m:Array.from({length:1068},(_,i)=>200+12*i/1067)};
function overview(rpc){
 const scene=desktop(rpc);
 globalThis.Image=class{naturalWidth=64;async decode(){}};
 const {editor}=scene;
 editor.explorer=new SurveyExplorer(editor,forestSource,new Image());
 editor.setGround('forest',forestSource,new Image());
 return {...scene,browser:editor.explorer};
}
test('Scouting covers the view in bounded boxes and respects metric pixel spacing',()=>{
 const boxes=visibleBoxes(forestSource,[[0,0],[10012,10012]]);
 assert.equal(boxes.length,25);
 assert.deepEqual(boxes[0],[[3956,3956],[6056,6056]]);
 assert.ok(boxes.some(b=>b[1][0]===10012&&b[1][1]===10012));
 const s={...forestSource,width:200000000,height:100000000,resolution_m:[.25,.5]};
 const huge=visibleBoxes(s,[[0,0],[s.width,s.height]]);
 assert.ok(huge.length<=625);
 assert.ok(huge.every(b=>!areaSize(s,b).large));
 assert.equal(areaSize(s,areaBox(s,[1,1],[[1,1],[80000,90000]])).large,true);
 assert.equal(visibleBoxes(s,[[-500,-500],[-100,-100]]).length,0);
});
test('Forest search streams choices, preview is reversible, accepting alone switches the terrain',async()=>{
 let queries=0,commits=0;
 const {editor,browser,key,$,stroke}=overview(async(method,args)=>{
  if(method==='survey.search_area'){
   queries++;
   return {choices:[roadChoice]};
  }
  if(method==='survey.preview_area'){
   const {bounds}=args;
   return {revision:'snapshot',preview:'ground',source:{filename:'Section',width:2100,height:2100,area:bounds,resolution_m:[1,1]}};
  }
  assert.equal(method,'survey.use_ground');
  assert.equal(args.revision,'snapshot');
  commits++;
  return {token:'first-section'};
 });
 assert.equal(editor.editable,false);
 assert.equal($('surveyNext').hidden,true);
 assert.deepEqual(browser.centre,forestSource.focus);
 const origin=editor.origin,z=editor.z;
 await browser.search();
 assert.equal(queries,6);
 assert.equal(browser.roads.length,6);
 const road=browser.roads[1];
 await browser.open(road.box,road);
 assert.equal(editor.token,'forest');
 assert.equal(commits,0);
 assert.equal(editor.match.area,true);
 key('Escape');
 assert.equal(editor.exploring,true);
 assert.deepEqual(editor.origin,origin);assert.equal(editor.z,z);
 assert.equal(editor.token,'forest');
 await browser.open(road.box,road);
 await editor.acceptMatch();
 assert.equal(editor.token,'first-section');
 assert.equal(commits,1);
 assert.equal(editor.editable,true);
 assert.deepEqual(editor.guide,roadChoice.points);
 assert.equal(editor.tool,'insert');
 const middle=editor.screen(roadChoice.points[1]);
 stroke([middle,[middle[0],middle[1]+12]]);
 const handle=editor.guide,edits=editor.edits,source=editor.source;
 browser.show();
 const other=browser.roads[2];
 await browser.open(other.box,other);
 assert.match($('useMatch').textContent,/Replace/);
 key('Escape');
 browser.resume();
 assert.equal(editor.guide,handle);assert.equal(editor.edits,edits);
 assert.equal(editor.source,source);
 assert.equal(commits,1);
 key('z',{ctrlKey:true});
 assert.deepEqual(editor.guide,roadChoice.points);
 browser.show();
 await browser.open(other.box);
 assert.ok(browser.pending);
 assert.equal(commits,1);
 key('Escape');
 assert.equal(browser.pending,null);
});
test('Picking two endpoints at forest scale snaps to the visible road, supports drag and preserves marks on a miss',async()=>{
 let sent;
 const {browser,editor,stroke,key,$}=overview(async(method,args)=>{
  if(method==='survey.search_area')return {choices:[roadChoice]};
  assert.equal(method,'survey.preview_area');
  sent=args;
  return {choices:[],message:'There’s a gap in the ground.'};
 });
 await browser.search();
 const {line}=browser.roads[0];
 const a=editor.screen(line[8]),b=editor.screen(line.at(-5));
 key('p');
 stroke([[a[0],a[1]+4]]);
 stroke([[b[0],b[1]-5]]);
 assert.equal(browser.marks.length,2);
 assert.ok(browser.marks.every(v=>Math.abs(v[1]-line[0][1])<.01));
 const original=browser.marks[0];
 stroke([a,[a[0]+9,a[1]+3]]);
 assert.ok(browser.marks[0][0]>original[0]+20);
 assert.ok(Math.abs(browser.marks[0][1]-original[1])<.01);
 // Move B to another surveyed road, forcing a fresh search between them.
 const next=editor.screen(browser.roads[1].line[35]);
 stroke([b,next]);
 const points=structuredClone(browser.marks);
 await browser.search();
 assert.equal(sent.trace,true);
 assert.ok(sent.route_pixels.every((p,i)=>p.every((q,j)=>q+sent.bounds[0][j]===points[i][j])));
 assert.equal(editor.exploring,true);
 assert.match($('surveyStatus').textContent,/gap/);
 assert.deepEqual(browser.marks,points);
 assert.equal(editor.token,'forest');
 key('Escape');
 assert.deepEqual(browser.marks,[]);
});
test('Cancel while exploring ignores a late area response and holds onto earlier results',async()=>{
 let done,calls=0;
 const {browser,key}=overview(async()=>{
  if(++calls===1)return {choices:[roadChoice]};
  return new Promise(resolve=>{done=resolve});
 });
 const job=browser.search();
 await Promise.resolve();
 assert.equal(browser.roads.length,1);
 key('Escape');
 done({choices:[roadChoice]});await job;
 assert.equal(browser.roads.length,1);assert.equal(browser.searching,false);
 assert.equal(calls,2);
});
test('A sparse cloud suggests a grid preview. A steep pull can be located and undone',async t=>{
 const timers=[];
 t.mock.method(globalThis,'setTimeout',fn=>{timers.push(fn)});
 const {editor,map,$,stroke,key}=desktop(async(method)=>{
  if(method==='survey.suggest_road')return {choices:[],message:'No trace.'};
  return {steep:{at_m:209,label:'21° cross slope'},pixel:[315,201]};
 });
 editor.source.cloud_grid={minimum_m:1};
 editor.source.coverage={missing:813};
 map.isConnected=editor.dialog.isConnected=true;
 await editor.findRoad();
 assert.equal($('surveyGridHelp').hidden,false);
 let request;
 editor.showWizard=text=>request=text;
 $('surveyGridHelp').onclick();
 assert.equal(request,'Preview a 2 m grid');
 stroke([[115,201],[500,201]]);
 await timers.at(-1)();
 assert.match($('surveyIssue').textContent,/21° cross slope at 209/);
 $('surveyIssue').onclick();
 assert.deepEqual(editor.issuePin,[315,201]);
 key('z',{ctrlKey:true});
 assert.equal(editor.issuePin,null);
 assert.equal($('surveyIssue').hidden,true);
});
test('Browsing by conversation compares only detected roads and never changes the line by chat',async()=>{
 let seen=0;
 const {browser,editor}=overview(async(method,args)=>{
  if(method==='survey.search_area')return {choices:seen++?[]:[roadChoice,{points:[[500,620],[1475,620]],length:975,rise:-48}]};
  if(method==='survey.preview_area')return {preview:'road',revision:'peek',source:{resolution_m:[1,1],area:args.bounds}};
  throw new Error('Unexpected action');
 });
 const ask=text=>roadReply(noNetwork,editor.wizard(),text,[]);
 assert.equal((await ask('I have no clue where to draw, find something for me')).area,'search');
 assert.equal((await ask('Could I pick the start and the end?')).area,'ends');
 await browser.search();
 assert.equal((await ask('Which one is longest?')).area,1);
 const downhill=await ask('What about a downhill run?');
 assert.match(downhill.reply,/Road 2.*drops 48 m/);
 assert.equal(downhill.area,2);
 assert.equal((await ask('Show me road 18')).area,undefined);
 assert.equal(editor.token,'forest');
 const snapshot=editor.wizard();
 await snapshot.areaAction(downhill.area);
 assert.equal(editor.match.index,1);
 assert.equal(editor.token,'forest');
 assert.equal(snapshot.current(),false);
 assert.deepEqual(editor.guide,[]);
});
test('Size guidance covers forest-scale files and compatible tiles before import',async()=>{
 const s={state:{mode:'survey'},survey:{preflight:true}};
 for(const prompt of ['My lidar is a whole forest','Is there a size limit for a LAS?','Can I use a 20GB LAZ?']){
  const a=await roadReply(noNetwork,s,prompt,[]);
  assert.match(a.reply,/overview/);assert.match(a.reply,/Pick start and finish/);
 }
 assert.match((await roadReply(noNetwork,s,'Can I choose multiple LAZ tiles?',[])).reply,/32 matching/);
});
test('A and B slide on a suggestion. Cancel, restore and accept preserve the expected section',async()=>{
 const choice={points:[[30,180],[200,180],[378,180],[572,180]],length:542,rise:11};
 const {editor,$,map,event,stroke,key}=desktop(async()=>({choices:[choice]}));
 await editor.findRoad();
 const full=editor.match.full;
 const [start,end]=[editor.screen(choice.points[0]),editor.screen(choice.points.at(-1))];
 stroke([start,[start[0]+103,start[1]+21]]);
 const afterA=editor.match.points;
 assert.ok(afterA[0][0]>100);assert.equal(afterA[0][1],180);
 assert.equal(editor.points.length,0);
 map.onpointerdown(event(end));map.onpointermove(event([end[0]-130,end[1]-20]));
 key('Escape');
 assert.deepEqual(editor.match.points,afterA);
 $('resetMatch').onclick();
 assert.equal(editor.match.points,choice.points);
 assert.equal(editor.match.curve.line.length,full.line.length);
 stroke([end,[end[0]-130,end[1]-20]]);
 const selected=editor.match.points;
 assert.ok(selected.at(-1)[0]<500);
 assert.equal(selected.at(-1)[1],180);
 editor.acceptMatch();
 assert.equal(editor.guide,selected);
 assert.equal($('surveyFollow').checked,false);
 key('z',{ctrlKey:true});
 assert.deepEqual(editor.guide,[]);
});
test('Pick a piece on the same visible road, drive it in reverse and avoid a fresh route at the junction',async()=>{
 const requests=[];
 const {editor,browser,stroke,key,$}=overview(async(method,args)=>{
  if(method==='survey.search_area')return {choices:[roadChoice]};
  if(method==='survey.use_ground')return {token:'accepted'};
  requests.push(args);
  return {revision:'piece',preview:'line',source:{resolution_m:[1,1],area:args.bounds,width:2100,height:2100}};
 });
 await browser.search();
 const line=browser.roads[0].line;
 key('p');
 stroke([editor.screen(line.at(-40))]);stroke([editor.screen(line[50])]);
 const original=browser.marks;
 $('surveyReverse').checked=true;$('surveyScale').value=145;
 await browser.search();
 assert.equal(requests.length,1);
 assert.equal(requests[0].trace,false);
 assert.equal(editor.match.area,true);
 assert.ok(editor.match.points[0][0]>editor.match.points.at(-1)[0]);
 assert.equal($('resetMatch').hidden,false);
 assert.match($('matchStats').textContent,/selected.*8 m down/);
 await editor.acceptMatch();
 assert.equal($('surveyReverse').checked,false);
 assert.equal($('surveyScale').value,100);
 assert.equal(editor.token,'accepted');
 assert.ok(editor.points[0][0]>editor.points.at(-1)[0]);
 key('z',{ctrlKey:true});
 assert.deepEqual(editor.guide,original.map(p=>p.map((x,i)=>x-requests[0].bounds[0][i])));
});
test('The first road backwards reverses preview, not source. A follow-up can flip it back',async()=>{
 const {browser,editor,$}=overview(async(method,args)=>{
  if(method==='survey.search_area')return {choices:[roadChoice,{points:[[720,505],[1133,505]],length:413,rise:-10}]};
  return {revision:'down',preview:'mountain',source:{resolution_m:[1,1],area:args.bounds}};
 });
 await browser.search();
 const turns=[];
 async function ask(text){
  const answer=await roadReply(noNetwork,editor.wizard(),text,turns);
  turns.push({request:text,surveyRoad:{id:answer.area,reverse:answer.reverseRoad}});
  return answer;
 }
 assert.equal((await ask('which one would give me the longest drive?')).area,1);
 const descent=await ask('and which feels more downhill?');
 assert.equal(descent.area,1);
 assert.equal(descent.reverseRoad,true);
 assert.equal((await ask('what about downhill as marked?')).area,2);
 const road=await ask("couldn't we just do that first one backwards?");
 assert.equal(road.area,1);
 assert.equal(road.reverseRoad,true);assert.match(road.reply,/drops 12 m/);
 assert.equal((await ask('now flip it back')).reverseRoad,false);
 await editor.wizard().areaAction(road.area,road.reverseRoad);
 assert.match($('matchStats').textContent,/12 m down/);
 assert.deepEqual(editor.match.points,roadChoice.points.slice().reverse());
 assert.deepEqual(browser.roads[0].choices[0].points[0],[250,900]);
 assert.equal(editor.guide.length,0);
});
test('Zoom refines a settled view once, rejects stale detail and reuses a patch on a short pan',async t=>{
 const pending=[],jobs=new Map();
 t.mock.method(globalThis,'setTimeout',callback=>{jobs.set(callback,callback);return callback});
 t.mock.method(globalThis,'clearTimeout',handle=>{jobs.delete(handle)});
 const {editor,browser,map,$}=overview(async(method,args)=>{
  assert.equal(method,'survey.map_detail');
  return new Promise(done=>pending.push({args,done}));
 });
 function start(){
  assert.equal(jobs.size,1);
  const [key]=jobs.keys();jobs.clear();
  return key();
 }
 map.isConnected=true;
 editor.fitView();
 assert.equal(jobs.size,0);
 assert.match($('surveyScaleBar').textContent,/km/);
 editor.z=.3;editor.draw();
 editor.z=.75;editor.draw();
 const first=start();
 assert.equal(pending.length,1);
 assert.match($('surveyScaleBar').textContent,/m$/);
 assert.equal(pending[0].args.bounds[1][0]-pending[0].args.bounds[0][0],1200);
 editor.origin=[2300,3100];editor.draw();
 pending[0].done({preview:'wrong'});await first;
 assert.equal(browser.patch,undefined);
 const second=start();
 pending[1].done({preview:'here'});await second;
 assert.equal(browser.patch.image.src,'here');
 editor.origin=[2305,3100];editor.draw();
 assert.equal(jobs.size,0);
 editor.origin=[2600,2000];editor.draw();
 const last=start();
 editor.token='new-survey';
 pending[2].done({preview:'wrong-again'});await last;
 assert.equal(browser.patch.image.src,'here');
 assert.deepEqual(editor.guide,[]);
});
test('Try again on that grid compares the last road search, keeps the same view and forgets the old result after edits',async()=>{
 const small={points:[[100,100],[250,100]],length:150,rise:6};
 const long={points:[[10,65],[293.1,65]],length:566.2,rise:15};
 const fine={filename:'cloud.laz',width:1000,height:1000,resolution_m:[1,1],
  cloud_grid:{measured_only:false,minimum_m:1,measured_cells:992000,estimated_cells:937},
  coverage:{cells:1000000,missing:7063,low:2000,high:2300}};
 const two={...fine,width:500,height:500,resolution_m:[2,2],
  cloud_grid:{...fine.cloud_grid,measured_cells:249556,estimated_cells:378},
  coverage:{...fine.coverage,cells:250000,missing:66}};
 globalThis.Image=class{naturalWidth=64;async decode(){}};
 let calls=0,bounds;
 const {editor,$,stroke,map}=desktop(async(method,args)=>{
  if(method==='survey.suggest_road'){bounds=args.bounds;calls++;return {choices:[small]}}
  if(method==='survey.use_ground')return {token:'changed'};
  assert.equal(method,'survey.prepare_ground');
  assert.equal(args.trace,true);
  assert.deepEqual(args.bounds,bounds);
  assert.equal(args.grid_m,2);
  return {revision:'grid2',source:two,preview:'coarse',search:{choices:[long]}};
 });
 editor.setGround('initial',fine,new Image());
 editor.origin=[412.5,303.5];editor.z=1.1;editor.draw();
 const ask=(s,prior=[])=>roadReply(noNetwork,editor.wizard(),s,prior);
 for(const s of ['look for a road here then','can you find a longer stretch now?','see any roads?','what could I drive?'])
  assert.equal((await ask(s)).findRoad,'Find a road');
 await editor.findRoad();
 editor.cancelMatch();
 map.clientWidth-=220;editor.draw(); // make room for the wizard panel
 const grid=await ask('preview a 2 m grid');
 assert.match(grid.plan.summary,/566 m.*150 m.*0.706%.*0.026%/);
 const proposal={surveyGrid:grid.surveyGrid,gridStats:grid.plan.gridStats,outcome:'Proposed only.'};
 const more=await ask('did that make it any longer?',[proposal]);
 assert.match(more.reply,/416.2 m longer/);
 assert.equal(editor.token,'initial');
 await grid.plan.apply();
 assert.deepEqual(editor.origin,[206,151.5]);assert.equal(editor.z,1.1);
 map.clientWidth+=220;editor.draw();
 for(const s of ['can we see if you can find a longer stretch now?','try again on that 2m grid please','look for a road here then','show it','anything longer?']){
  const a=await ask(s);
  assert.match(a.reply,/566 m.*150 m/);assert.equal(a.findRoad,'Preview 566 m road');
 }
 const heard=[{surveySearch:editor.wizard().survey.search}];
 assert.match((await ask('try again on that 2m grid please',heard)).reply,/same view gives 566 m/);
 assert.match((await ask('look for a road here then',heard)).reply,/ready to check/);
 assert.match((await ask('anything longer?',heard)).reply,/Zoom out/);
 assert.match((await ask('Can I use just part of it?',heard)).reply,/Drag A.*B for the finish/);
 await editor.findRoad();
 assert.equal(calls,1);
 assert.equal(editor.match.choice,long);
 editor.cancelMatch();
 assert.equal($('surveyGround').checked,false);
 stroke([[185,132]]);
 assert.equal((await ask('look for a road here')).findRoad,'Trace from here');
 assert.equal(editor.wizard().survey.search,undefined);
 editor.setGround('unrelated',fine,new Image());
 assert.equal(editor.wizard().survey.search,undefined);
});
