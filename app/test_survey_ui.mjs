import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {SurveyReview,closest,timing,steepest} from './ui/survey.js';
const line=[[0,0,0],[1,0,2],[2,0,3.5],[3,0,5]];
for(const [metres,i] of [[-1,0],[1.7,1],[3,2],[4.5,3],[9,3]])assert.equal(closest(line,metres),i);
assert.deepEqual(timing(80),{timed:15,runoff:25});
assert.deepEqual(timing(3041),{timed:2976,runoff:25});
assert.deepEqual(timing(3100),{timed:2976,runoff:84});
assert.deepEqual(timing(6161.7),{timed:6001.7,runoff:120});
const survey=[[0,0,0,0,3],[1,0,1.25,.75,1],[2,0,2.5,.75,18]];
assert.equal(steepest(survey,[0,.75,.75],0,2).index,1);
assert.equal(steepest(survey,[0,.75,.75],1,2).index,2);
assert.equal(steepest(survey,[0,.1,.1],0,1),null);

const html=await readFile(new URL('./ui/index.html',import.meta.url),'utf8');
const chooser=html.match(/<dialog id="newTrackDialog"[\s\S]*?<\/dialog>/)?.[0];
assert.ok(chooser,'New Track dialog is present');
const actions=[...chooser.matchAll(/<button[^>]*\bid="([^"]+)"/g)].map(match=>match[1]);
assert.deepEqual(actions,['driveShowcase','editShowcase','openSurvey','createSample']);
assert.doesNotMatch(chooser,/id="starterChoice"/);

const controls=new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(([,id])=>[id,{}]));
const messages=[];
globalThis.document={getElementById:id=>controls.get(id)};
globalThis.window={chrome:{webview:{postMessage:message=>messages.push(message)}}};
globalThis.ResizeObserver=class{observe(){}};
const editor=new SurveyReview({});
controls.get('openSurvey').onclick();
assert.deepEqual(messages,[{type:'pick-lidar'}]);
const paths=['terrain.tif'];
let opened;
editor.start=selected=>{opened=selected};
window.contourLidarPicked(paths);
assert.deepEqual(opened,paths);
console.log('New Track offers one LiDAR import action wired to the desktop picker.');

const map=editor.map,insert=controls.get('surveyInsert'),undo=controls.get('surveyUndo');
map.setPointerCapture=()=>{};
insert.setAttribute=(key,value)=>{insert[key]=value};
Object.assign(editor,{token:'survey',source:{width:400,height:200},z:2,units:[1,2],
 screen:([x,y])=>[10+2*x,20+4*y],pixel:([x,y])=>[(x-10)/2,(y-20)/4],draw:()=>{}});
const pointer=(offsetX,offsetY)=>({offsetX,offsetY,button:0});
function click(x,y){
 map.onpointerdown(pointer(x,y));map.onpointerup(pointer(x,y));
}
editor.resetGuide([]);
click(30,60);
assert.ok(insert.hidden);
click(230,60);click(230,260);
const original=[[10,10],[110,10],[110,60]];
assert.deepEqual(editor.points,original);
assert.equal(insert.hidden,false);
insert.onclick();
assert.equal(insert['aria-pressed'],'true');
click(90,160); // Missing the guide must not append a new endpoint.
click(30,60); // Existing pin
assert.deepEqual(editor.points,original);
click(130,64);
assert.deepEqual(editor.points,[[10,10],[60,10],[110,10],[110,60]]);
assert.equal(insert['aria-pressed'],'false');
map.onpointerdown(pointer(130,60));map.onpointermove(pointer(132,88));map.onpointerup(pointer(132,88));
assert.deepEqual(editor.points[1],[61,17]);
insert.onclick();click(225,180);
assert.deepEqual(editor.points[3],[110,40]);
click(330,260);
assert.deepEqual(editor.points.at(-1),[160,60]);
undo.onclick();undo.onclick();undo.onclick();
assert.deepEqual(editor.points,original);
insert.onclick();click(130,60);
editor.resetGuide([[20,20],[120,20],[220,20]]); // Loading GPX replaces trace history.
insert.onclick();click(330,100);
assert.deepEqual(editor.points[2],[160,20]);
undo.onclick();undo.onclick();
assert.deepEqual(editor.points,[[20,20],[120,20]]);
editor.source.view_only='Preview only';editor.render();
assert.ok(insert.hidden);
click(260,220);
assert.equal(editor.points.length,2);
console.log('Trace and GPX insertion, dragging, appending, undo and preview-only guards passed.');
