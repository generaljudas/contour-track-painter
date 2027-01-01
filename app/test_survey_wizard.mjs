import test from 'node:test';
import assert from 'node:assert/strict';
import {roadReply} from './ui/road_wizard.js';

const unknown='The ground uses degrees. What units are the heights in?';
const missing='Missing ground near 232 m, 7 m to the left at a hole in the elevation grid.';
const overlap='Possible overlap near 396 m with the line at 383 m.';
function conversation(q={},state={}){
 const actual=[],turns=[];
 const snapshot={state:{mode:'survey',points:0,...state},description:q.message??unknown,
  survey:{options:[],coverage:{low:1677.53,high:1711.77,missing:500,cells:259000},spacing:[1,1],epsg:32613,...q},
  previewGround:async unit=>{actual.push(unit);return {groundPreview:'data:image/png;base64,xxx',summary:'Test preview'}},
  current:()=>true};
 return {actual,turns,async say(text){
  const answer=await roadReply(()=>{throw Error('Survey data must stay local')},snapshot,text,turns);
  const last=turns.findLast(t=>t.outcome==='Proposed only.');
  if(last&&(answer.discard||answer.operation||answer.plan))last.outcome=answer.discard?'Discarded.':'Superseded before applying.';
  turns.push({request:text,reply:answer.reply,surveyBand:answer.surveyBand,actions:answer.operation?[answer.operation]:[],
   outcome:answer.operation||answer.plan?'Proposed only.':undefined});
  return answer;
 }};
}
const projected=()=>conversation({blocked:true,advice:{convertible:true,units:null}});
const options=[
 {number:1,segment:1,start:244,afterGap:true,first:1,length:365.2},
 {number:2,segment:1,start:0,beforeGap:true,first:1,length:230.5},
 {number:3,segment:1,first:1,length:609.2,warning:missing,gap:{at_m:232}}];
const gaps=()=>conversation({message:missing,warning:missing,options},{counts:{segments:1,warnings:1}});
const proposal=async (say,text,index)=>{
 const answer=await say(text);
 assert.deepEqual(answer.operation,{op:'roadEdit',value:'section',detail:String(index)},text+' → '+answer.reply);
};

test('USGS geographic grid waits for source units then previews, never applies by chat',async()=>{
 const {say,actual}=projected();
 assert.match((await say('I downloaded a DEM, why is my map blank? Can you just convert it to metres?')).reply,/degrees/);
 assert.match((await say('Do you know if the heights are in feet?')).reply,/provider/);
 assert.equal(actual.length,0);
 assert.ok((await say('The USGS notes say elevations are in meters. Can you fix it now?')).plan);
 assert.deepEqual(actual,[9001]);
 assert.ok((await say('Use it')).reuse);
 assert.ok((await say('Never mind, keep my original for now.')).discard);
 assert.deepEqual(actual,[9001]);
});

test('units, corrections and ambiguity on a readable file',async()=>{
 const {say,actual}=conversation({adjust:true});
 assert.match((await say('My elevations seem about three times too high.')).reply,/feet/i);
 assert.match((await say('Looks like the heights are in feet')).reply,/international feet or US survey feet/i);
 assert.ok((await say('US survey feet')).plan);
 assert.ok((await say('Actually, international feet please')).plan);
 assert.deepEqual(actual,[9003,9002]);
 const labelled=conversation({units:'metres'});
 assert.match((await labelled.say('Z is in feet, please fix it')).reply,/labelled/);
 assert.deepEqual(labelled.actual,[]);
});

test('questions and map units cannot accidentally choose the source height unit',async()=>{
 for(const text of ['Convert this to meters','Can you make this metric?', 'Probably US survey feet',
  'How do I know whether this file uses feet?', 'Do you need meters or feet?',
  'Not feet','I think maybe metres','Use the units from the map','Map units are metres',
  'My stage should be 6 meters wide','The projection says meters but Z is unknown','I do not know the height unit',
  'Can you convert my file from feet to metres?','The ground looks like 100 meters above sea level']){
  const {say,actual}=projected();
  await say(text);
  assert.deepEqual(actual,[],text);
 }
});

test('a missing-data sentinel requires its own reviewed action',async()=>{
 const {say,actual}=conversation({blocked:true,advice:{convertible:true,masked_value:-9999},message:'Check -9999 first.'});
 assert.match((await say('metres')).reply,/-9999/);
 assert.equal(actual.length,0);
 assert.ok((await say('Leave missing cells empty. Heights in metres')).plan);
 assert.deepEqual(actual,[9001]);
});

test('height units and the missing marker can arrive in either order or be corrected',async()=>{
 const problem=()=>conversation({blocked:true,advice:{convertible:true,masked_value:-9999}});
 const first=problem();
 assert.match((await first.say('My elevations are in meters')).reply,/missing ground/);
 assert.ok((await first.say('I checked. −9999 is NoData.')).plan);
 assert.deepEqual(first.actual,[9001]);
 assert.ok((await first.say('Actually NoData is -32768')).discard);
 assert.equal((await first.say('Try it')).plan,undefined);
 const second=problem();
 assert.match((await second.say('Is -9999 no data?')).reply,/guess/);
 assert.match((await second.say('The provider says -9999 is missing')).reply,/elevations/);
 assert.ok((await second.say('International feet')).plan);
 assert.deepEqual(second.actual,[9002]);
 for(const phrase of ['NoData = 0, elevations in metres','-32768 is missing, heights in metres',
   'I think -9999 means missing. My heights are metres','Maybe ignore missing values, heights are in metres',
   'Do not mask -9999. Z in metres','Please discard the preview']){
  assert.equal((await problem().say(phrase)).plan,undefined,phrase);
 }
});

test('the spoken before/after sequence can change direction and compare lengths',async()=>{
 const {say}=gaps();
 assert.match((await say('I can see the whole line on the map, why won’t it fit?')).reply,/232 m, 7 m to the left/);
 await proposal(say,"Let's keep the bit before the hole, I really like that opening.",2);
 await proposal(say,'Actually what does the other side of that gap look like?',1);
 const result=await say('How much distance do I lose if we go back to the opening?');
 assert.match(result.reply,/134.7 m shorter/);
 assert.equal(result.operation,undefined);
 await proposal(say,'Show me the other one',2);
 await proposal(say,'Go back to the finish instead',1);
 assert.ok((await say('Cancel that')).discard);
});

test('a missing fix separates covered parts without joining another recording',async()=>{
 const choices=[
  {number:1,segment:2,length:360,first:1,last:2},
  {number:2,segment:1,length:160,first:4,last:5,afterGap:true},
  {number:3,segment:1,length:145,first:1,last:2,beforeGap:true}
 ];
 const q={options:choices,missingFix:{segment:1,point:3}};
 let located=false;
 const pin=await roadReply(null,{state:{mode:'survey',points:0},survey:q,locateMissing:()=>located=true},
  'Show me exactly where the ground is missing',[]);
 assert.match(pin.reply,/point 3 of recording 1/);
 assert.ok(located);
 const {say}=conversation(q,{counts:{segments:2,missing:1}});
 await proposal(say,'Keep the stretch after that gap',2);
 await proposal(say,'What about the other side?',3);
 await proposal(say,'I prefer the part after it',2);
 const multi=conversation({options:[...choices,{number:4,first:4,length:180,segment:2,afterGap:true}]});
 assert.match((await multi.say('Can I keep the bit after the hole?')).reply,/more than one recording/);
 await proposal(multi.say,'After the gap in recording 1',2);
 assert.equal((await conversation({options:choices.slice(0,1)}).say('Before the gap')).operation,undefined);
});

test('choice numbers and the original recording order have distinct meanings',async()=>{
 const {say}=conversation({options:[
  {number:1,segment:2,length:345.5,first:1},{number:2,segment:1,length:253.4,first:1}
 ]},{counts:{segments:2}});
 await proposal(say,'Preview section 1',1);
 await proposal(say,'Can I see the first recording instead?',2);
 await proposal(say,'Use the second segment please',1);
 await proposal(say,'I like the shorter one',2);
 assert.match((await say('Can you just stitch those together?')).reply,/separate/);
 assert.equal((await say('Preview section 3')).operation,undefined);
});

test('a warning cannot win a request for a covered section',async()=>{
 const {say}=gaps();
 for(const message of ['Longest covered section', 'Which part can I keep?', 'What will work without gaps?',
  'Can you cut it after the hole?', 'Show me the best one', 'Keep as much of the route as possible',
  'Give me the longest bit without any holes', 'Can you trim off the broken bit for me?'])await proposal(say,message,1);
 await proposal(say,'Preview section 3',3);
 assert.equal((await say('Could you fill in the missing ground between those recordings?')).operation,undefined);
 const noChoice=conversation({options:[{number:1,length:79.9,segment:1},{number:2,length:609.2,segment:1,warning:missing}]});
 assert.match((await noChoice.say('Longest usable part')).reply,/80 m/);
});

test('coordinate reversal is tied to the inspected recording',async()=>{
 const fixed=conversation({message:'Reversing latitude and longitude puts all 61 here.',swapped:true,options:[{number:1,segment:1,length:609.2}]});
 await proposal(fixed.say,'Yeah, the fields look backwards. Can you flip them for me?',1);
 const next=conversation({message:'61 points outside the survey.'},{counts:{outside:61}});
 assert.equal((await next.say('Swap them here too')).operation,undefined);
 assert.match((await next.say('Why is my GPX outside?')).reply,/61 points outside/);
 assert.ok((await next.say('Load a different GPX')).pickGuide);
});

test('explains bare earth, missing elevations, overlap and common import issues',async()=>{
 const {say}=conversation({ground:135,returns:256,warning:overlap,options:[{number:1,segment:1,length:270,warning:overlap}]});
 assert.match((await say('Is this LAS classified?')).reply,/135 of 256/);
 assert.match((await say('Can I use just my GPX?')).reply,/latitude and longitude/);
 assert.match((await say('Does my GPX need elevations?')).reply,/no elevation/);
 assert.match((await say('Is this a vertical datum shift?')).reply,/height references/);
 assert.match((await say('Why does the guide double back?')).reply,/overlap/);
 assert.match((await say('How do I combine tiles?')).reply,/32 aligned/);
 assert.match((await say('Does the wizard upload the GPS?')).reply,/this PC/);
 assert.match((await say('The fitted line moved onto a parallel road')).reply,/Follow flatter/);
 assert.ok((await say('Can we load my GPX and see if it lines up?')).pickGuide);
});
test('a width question preserves the pending offset and separates the original warning',async()=>{
 const q={width:4.2,options,warning:missing,adjust:true};
 const snapshot={state:{mode:'survey',points:245},survey:q,description:missing,current:()=>true,
  inspectLine:async()=>({result:{length:365.2,width_m:4.2},preview:summary=>({summary})})};
 const history=[{outcome:'Proposed only.',measurements:'Shift 2.5 m east. The preview has full coverage.',surveyShift:[2.5,0]}];
 const say=text=>roadReply(null,snapshot,text,history);
 const answer=await say('Why do I need 16 m if my road is only 4.2 m wide?');
 assert.match(answer.reply,/driving width/);
 assert.equal(answer.plan,undefined);
 const distinction=await say('Wait, are you talking about my original GPX or this preview?');
 assert.match(distinction.reply,/original GPX.*232 m/);
 assert.match(distinction.reply,/preview.*2.5 m east/);
 assert.match((await say('Are there any gaps left in my current guide?')).reply,/Current line · 365.2/);
 assert.match((await say('Make that 3.5 m instead')).plan.summary,/3.5 m east/);
 assert.equal((await say('Why is there a 7 m difference?')).plan,undefined);
});

test('offers a local entry point even when the file cannot be selected',async()=>{
 const {say}=conversation({preflight:true});
 for(const [question,match] of [
  ['I only have a GPX',/ground first/],['The survey was delivered as a zip',/Extract the ZIP/],
  ['Why is my .asc missing?',/GeoTIFF/],['I have waypoints in a KML',/GPX track/],
  ['My file won’t open',/file extension/],['A single .LAZ',/class 2/],
  ['Will it work for my tiles?',/32 matching/],['How about a TIFF in feet?',/height units/],
  ['Which terrain file do I need?',/bare-earth/]
 ]){
  const answer=await say(question);
  assert.match(answer.reply,match);
  assert.equal(answer.pickGround,true);
  assert.equal(answer.plan,undefined);
 }
});
test('rechecks a cloud at different spacings without assuming a height unit or a shift',async()=>{
 const previews=[],survey={options,ground:6793495,returns:22799689,epsg:6342,width:4.2,
  grid:{minimum_m:1,measured_only:false,measured_cells:843989,estimated_cells:10601},
  spacing:[1,1],units:'metres',coverage:{cells:1000000,missing:145410,low:1671.29,high:1727.08}};
 const snapshot={survey,state:{mode:'survey',points:0},description:missing,current:()=>true,
  previewGrid:async grid=>{previews.push(grid);return {summary:'Grid measurement'}}};
 let turns=[];
 async function say(text){
  const answer=await roadReply(null,snapshot,text,turns);
  if(answer.plan)turns=[{outcome:'Proposed only.',measurements:answer.plan.summary,surveyGrid:answer.surveyGrid}];
  if(answer.discard)turns=[];
  return answer;
 }
 for(const q of ['What is my cell size?','Why do I have so many holes in this LAZ?','Is there an issue with my grid?','How about moving 2 m east?'])
  assert.equal((await say(q)).plan,undefined,q);
 assert.match((await say('How many terrain cells were estimated?')).reply,/10,601/);
 for(const [message,grid_m,measured_only] of [
   ['Try a coarser grid',2,false],['Can we use measured points only?',2,true],
   ['Actually three meters',3,true],['Switch to the finer grid',2,true],
   ['Bring back the estimates',2,false],['What if we use a four-metre grid?',4,false]
 ]){
  assert.ok((await say(message)).plan,message);
  assert.deepEqual(previews.at(-1),{grid_m,measured_only},message);
 }
 assert.match((await say('Try a coarser grid')).reply,/up to 4 m/);
 assert.ok((await say('Return to the original grid')).discard);
 assert.match((await say('Try a 2.5 m grid')).reply,/whole/);
 assert.equal(previews.length,6);
 assert.match((await conversation({}).say('Preview a 2 m grid')).reply,/classified LAS/);
 const labelled=conversation({blocked:true,advice:{convertible:true,units:'metres',masked_value:-9999}});
 assert.ok((await labelled.say('Preview with missing cells left empty')).plan);
});
test('questions about a proposed grid compare the new GPX check with the map and the previous proposal',async()=>{
 const q={options,warning:missing,grid:{minimum_m:1,measured_cells:843989,estimated_cells:10601},
  spacing:[1,1],units:'metres',coverage:{cells:1000000,missing:145410,low:1671.29,high:1727.08}};
 const snapshot={survey:q,state:{mode:'survey',points:0},description:missing,current:()=>true,previewGrid:async g=>({summary:'rebuilt'})};
 const first={outcome:'Proposed only.',measurements:'356.6 m on a 2 m grid',
  surveyGrid:{grid_m:2,measured_only:false},gridStats:{current:257.7,best:356.6,active:1,hasGPX:true,missing:12}};
 const turns=[first];
 const say=text=>roadReply(null,snapshot,text,turns);
 assert.match((await say('How much more road does that actually give me?')).reply,/98.9 m longer/);
 assert.match((await say('Does this let me keep the whole recording?')).reply,/12 GPS points still lack/);
 const second={outcome:'Proposed only.',measurements:'325.1 m in measured cells',
  surveyGrid:{grid_m:2,measured_only:true},gridStats:{current:257.7,best:325.1,active:1,hasGPX:true,missing:12,
   measured:219169,estimated:0,empty:30831}};
 first.outcome='Superseded before applying.';
 turns.push(second);
 const difference=await say('How much do we lose compared with the previous one?');
 assert.match(difference.reply,/67.4 m longer/);
 assert.match(difference.reply,/31.5 m shorter/);
 assert.match((await say('Are there any estimated cells now?')).reply,/0 use estimates/);
 const queue=await say("Sounds good. Let's go with the longest stretch on that.");
 assert.ok(queue.reuse&&queue.previewLongest);
 assert.equal(queue.operation,undefined);
 assert.match(queue.reply,/325.1 m.*Use this ground/);
 for(const message of ['Preview section 1','Show me option 1','the first one','Move 3 m east','Show me the gap']){
  const answer=await say(message);
  assert.equal(answer.operation,undefined,message);
  assert.ok(answer.reuse,message);
 }
 assert.deepEqual((await say('Go back to the previous grid')).surveyGrid,first.surveyGrid);
});
