import assert from 'node:assert/strict';
import {assistantSession,exampleFor} from './ui/helper.js';
import {nativeChange} from './ui/wizard_layout.js';
import {classify} from '../helper/scope.mjs';

const layout={order:['paint','erase','pan'],finish:'Finish side'};
assert.deepEqual(nativeChange('put eraser before paint',layout).order,['erase','paint','pan']);
assert.equal(nativeChange('put build before paint',layout),undefined);
assert.equal(nativeChange('add a halfway button',layout).halfway,true);
assert.equal(nativeChange('make Finish side say Finish line',layout).finish,'Finish line');
assert.equal(nativeChange('change Install to Save',layout),undefined);
assert.equal(exampleFor('place trees every 15 m on both sides'),'Roadside Rows');
assert.equal(exampleFor('place trees every 15 m on the left'),undefined);
assert.equal(exampleFor('find sharp bends'),'Corner Scout');
assert.equal(exampleFor('find sharp bends with short approaches'),undefined);
assert.equal(exampleFor('how do i remove trees nearby'),undefined);

const preview={decision:'tweaks',proposal:'',reply:'Try the larger tiles.',preview:'larger thumbnails'};
const result=await classify('make it easier to see the pictures',{mode:'feature',chat:true,context:'Contour workspace v1\n'},'fixture',async(url,request)=>{
 const {text}=JSON.parse(request.body);
 assert.ok(text.format.schema.required.includes('preview'));
 return {ok:true,json:async()=>({status:'completed',output:[{content:[{type:'output_text',text:JSON.stringify(preview)}]}]})};
});
assert.deepEqual(result,preview);

let response=result,builds=0,applied=0;
const requests=[];
const tools={
 current:null,manage(){},adjust(){},build(){builds++;return 'built'},apply(){applied++},
 openExample(){return 'Private stage and local tree'},keep(){return 'kept'}
};
const editor={request(action,data){
 requests.push({action,data});
 if(action==='status')return Promise.resolve({chat:true,coding:true,personalTools:1});
 assert.equal(action,'plan');
 assert.doesNotMatch(data.context,/Private stage|local tree/);
 return response;
}};
const answer=assistantSession(editor,{tryText:text=>text==='larger thumbnails'?'larger':'',keep:()=>'stored'}, {},{},()=>{},async()=>tools);
assert.match(await answer('find sharp bends'),/Private stage/);
assert.deepEqual(requests.map(r=>r.action),['status']);
assert.equal(await answer('make it easier to see the pictures'),'larger');
assert.equal(await answer('keep it'),'stored');
response={reply:'Manual review required',preview:'apply',proposal:''};
assert.equal(await answer('tell me about this change'),response.reply);
assert.equal(applied,0);
response={reply:'Try a chart.',proposal:'Plot road width.'};
assert.match(await answer('chart the road width'),/Build this/);
assert.equal(builds,0);
await answer('no');assert.equal(builds,0);
await answer('chart the road width');
tools.current={feature:{title:'Different tool'}};
assert.match(await answer('yes'),/changed/);
assert.equal(builds,0);
await answer('chart the road width');
assert.equal(await answer('yes'),'built');
await answer('yes');
assert.equal(builds,1);
assert.equal(applied,0);
await answer('apply');
assert.equal(applied,1);
console.log('Workspace routing, local privacy, preview limits and confirmations passed.');

// Direct commands never go to the planner. Questions and layout requests still do.
{
 const targets=[];
 const session=assistantSession({
  openRoadEditor:target=>{targets.push(target);return 'Opened locally.'},
  request:async action=>action==='status'?{chat:true}:{reply:'Discussed.',proposal:''}
 },{tryText(){}},{},{},()=>{},async()=>null);
 for(const command of ['Open Free Draw','Open Edit sketch','Open Bank in 3D','Open Camber in 3D']){
  assert.equal(await session(command),'Opened locally.');
 }
 await session('Can you move the Open Free Draw button?');
 await session('Do not open Camber in 3D');
 assert.deepEqual(targets,['new','plan','tilt','camber']);
}

{
 let checks=0,copies=0,offered;
 const stage={key:'sketch',length:2500,source:{kind:'contour-sketch/1'}};
 const editor={
  read:()=>({survey:{stage},station:600}),
  async reviewVerge(){
   checks++;
   return {report:{changed:true,before:{max_step_m:3.2,gap_angle:81,side:'left',station_m:560},
    after:{max_step_m:.8,gap_angle:41}},create:()=>{copies++;return 'Opened copy.'}};
  },
  request:async()=>({})
 };
 const talk=assistantSession(editor,{tryText(){}},{},{offer:label=>offered=label},()=>{},async()=>null);
 assert.match(await talk('Can you fix the kinks?'),/3.2 m to 0.8 m/);
 assert.equal(offered,'Create smoothed copy');
 assert.equal(copies,0);
 await talk('no');
 assert.equal(copies,0);
 await talk('please smooth out the terrain beside the hairpin');
 assert.equal(await talk('yes'),'Opened copy.');
 assert.equal(copies,1);
 await talk('Do not fix the kinks');
 assert.equal(checks,2);
}
