import {proposal,localRoadAction} from './ui/road_wizard.js';
import assert from 'node:assert/strict';
import {roadEditor} from './ui/road_editor.js';
import {createRequire} from 'node:module';
import {camberEditor,widthStroke,smoothBank} from './ui/camber.js';
import {profileAt,widthAt,widthGuide,resizeWidths} from './ui/camber_view.js';

// Exercise the editor's navigation, buttons and save payload with a short
// synthetic road. Canvas drawing is covered separately by the view tests.
const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]??(()=>{})});
const listeners={};
function element(){
 return {
  style:{},dataset:{},children:[],classList:{toggle(){}},clientWidth:300,clientHeight:200,
  setAttribute(k,v){this[k]=v},setPointerCapture(){},hasPointerCapture(){return false},
  getContext:()=>ctx,getBoundingClientRect:()=>({top:0}),addEventListener(name,fn){this[name]=fn},querySelector:()=>({}),
  showModal(){this.open=true},close(){this.open=false},replaceChildren(){this.children=[]},
  append(child){this.children.push(child);child.remove=()=>this.children.splice(this.children.indexOf(child),1)},
  get lastChild(){return this.children.at(-1)},add(){},focus(){},click(){if(!this.disabled)return this.onclick({})}
 };
}
const nodes=new Map();
const get=id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)};
const cb=id=>get('cb'+id);
globalThis.document={getElementById:get,createElement:element,addEventListener(){}};
globalThis.window={addEventListener:(name,fn)=>listeners[name]=fn};
globalThis.ResizeObserver=class{observe(){}};
globalThis.Option=class{};
globalThis.Banking=createRequire(import.meta.url)('../experiments/free-draw/banking.js');
globalThis.cancelAnimationFrame=()=>{};
let tick;
globalThis.requestAnimationFrame=fn=>{tick=fn;return 1};
const turns=[
 {at:100.25,length:80,degrees:4},
 {at:120.5,length:40,degrees:-2},
 {at:150,length:48,samples:[0,...Array(23).fill(3),0],width:10}
];
const stations=Array.from({length:151},(_,i)=>2*i);
const rows=stations.map(s=>Array.from({length:19},(_,i)=>[s,i-9,0]));
let saved=structuredClone(turns),writes=0;
const preferences=new Map([['contour.camber.widthSmoothing','99']]);
globalThis.localStorage={getItem:k=>preferences.get(k)??null,setItem:(k,v)=>preferences.set(k,v)};
let current={key:'test'};
const opened=[];
let installed=turns,badReadback=false,verified=0;
const plan={plan_id:'approved',actions:{remove:{},install:{}}};
cb('PickerHint').textContent='Choose an installation';
const camber=camberEditor(async(method,p)=>{
 if(method==='camber.list')return ['test','lidar-survey','lidar-drawing'].map(stage=>({
  stage,title:stage,length:300,matches_draft:stage==='lidar-survey'&&p.stage==='lidar-copy'
 }));
 if(method==='camber.open')opened.push(p.stage);
 if(method==='camber.open'){
  if(p.verify_plan){
   assert.equal(p.verify_plan,plan.plan_id);verified++;
   if(badReadback)throw Error('Tyre surface changed');
  }
  return {stage:p.stage,title:p.stage,length:300,stations,rows,edits:structuredClone(saved),installed};
 }
 if(method==='camber.build')return {status:'ready',id:'job',plan};
 if(method==='workflow.install'){
  assert.deepEqual(p,{id:'job',approval:plan.plan_id});
  installed=structuredClone(saved);
  return {status:'installed',plan,receipt:{plan_id:plan.plan_id}};
 }
 assert.equal(method,'camber.save');
 saved=structuredClone(p.edits);writes++;
 return {revision:String(writes)};
},()=>current.key);
const input=(id,value)=>{const el=cb(id);el.value=value;el.oninput({target:el})};
const go=s=>input('Travel',s);
const click=id=>cb(id).click();
const key=code=>listeners.keydown({code,key:code,preventDefault(){},stopPropagation(){}});

// Both map entries target the current installation, even when it isn't first.
const sketch={key:'lidar-drawing',name:'Drawing',source:{kind:'contour-sketch/1'}};
const road=roadEditor({current:()=>current,openCamber:camber.open,canOpen:()=>true,hasChanges:()=>false,
 rpc:async(method,args)=>{
  if(method==='wizard.memory.get'){
   assert.deepEqual(args.scope,{stage:sketch.key});
   return {version:'',records:[]};
  }
  assert.equal(method,'stage.get_sketch');return {};
 }});
await get('openCamber').click();
const propose=text=>proposal(camber.wizard(),localRoadAction(text,'installed'));
go(240);
const previous=propose('Bank right 4 degrees over 80 m');
go(245);
assert.throws(()=>previous.apply(),/changed/);
assert.throws(()=>propose('Set grade to 5%'),/unavailable/);
const addTurn=propose('Bank right 4 degrees over 80 m');
assert.equal(cb('Count').textContent,'3 edits');
addTurn.apply();
assert.equal(cb('Count').textContent,'4 edits');
assert.throws(()=>addTurn.apply(),/changed/);
propose('Set bank width to 11 m').apply();
assert.equal(camber.wizard().state.width,11);
click('Undo');click('Undo');
go(150);
assert.throws(()=>propose('Bank left 3 degrees'),/recorded pass/);
assert.equal(cb('Count').textContent,'3 edits');
assert.equal(writes,0);
click('Close');opened.length=0;

for(const stage of [sketch,{key:'lidar-survey'}]){
 current=stage;road.stageLoaded(stage);
 assert.equal(get('openCamber').hidden,false);
 assert.equal(get('editRoad').hidden,stage!==sketch);
 await get('openCamber').click();
 assert.equal(cb('Road').value,stage.key);
 assert.equal(cb('Picker').hidden,true);
 assert.equal(cb('Count').textContent,'3 edits');
 click('Close');
}
current={key:'lidar-missing'};road.stageLoaded(current);
await get('openCamber').click();
assert.equal(cb('Picker').hidden,false);
assert.deepEqual(opened,['lidar-drawing','lidar-survey']);
click('Close');
current={key:'lidar-copy'};
for(let attempt=0;attempt<2;attempt++){
 await get('openCamber').click();
 assert.equal(cb('Picker').hidden,true);
 assert.equal(cb('Road').value,'lidar-survey');
 assert.equal(opened.at(-1),'lidar-survey');
 click('Close');
}
await camber.open();
assert.equal(cb('PickerHint').textContent,'Choose an installation');
click('Close');
// Opening camber on top of a modified drawing must keep the frame alive.
current=sketch;road.stageLoaded(current);
const slot=get('roadFrame');
const drawing={open(){},setStyle(){},changed:()=>true};
slot.replaceChildren=frame=>{
 slot.frame=frame;
 if(frame){frame.contentWindow={contourDrawing:drawing};frame.onload()}
};
await get('editRoad').click();
const frame=slot.frame;
await get('roadCamber').click();
assert.equal(cb('Road').value,sketch.key);
click('Close');
assert.equal(get('roadEditor').open,true);
assert.equal(slot.frame,frame);
globalThis.confirm=()=>false;
get('roadBack').click();
assert.equal(get('roadEditor').open,true);
assert.equal(get('leaveRoad').open,true);
get('roadKeep').click();
get('roadBack').click();
get('roadDiscard').click();
assert.equal(get('roadEditor').open,false);
delete globalThis.confirm;
current={key:'test'};road.stageLoaded(current);
assert.ok(get('openCamber').hidden&&get('editRoad').hidden);
await get('openCamber').click();
assert.equal(cb('SmoothingOut').textContent,'40 m each way');
input('Smoothing',0);
assert.equal(cb('SmoothingOut').textContent,'Off');
assert.equal(preferences.get('contour.camber.widthSmoothing'),'99');
assert.equal(cb('Build').disabled,true);
assert.equal(cb('Save').disabled,false);
click('Undo');
assert.equal(cb('SmoothingOut').textContent,'40 m each way');
assert.equal(cb('Mode').textContent,'Pass 3');
assert.equal(cb('Save').disabled,true);
// Straight 300 m route with 14 pixels of padding at each end of the map.
cb('Map').onpointerdown({offsetX:14+94*272/300,offsetY:100});
assert.equal(cb('Mode').textContent,'Turn 1');
assert.equal(cb('WidthOut').textContent,'Original');
input('Smoothing',16);
input('Width',12);
click('Apply');
assert.equal(cb('Count').textContent,'3 edits');
assert.equal(cb('Mode').textContent,'Turn 1');
input('Width',14);
go(119);
assert.equal(cb('Mode').textContent,'Turn 2');
assert.equal(cb('SmoothingOut').textContent,'40 m each way');
input('Smoothing',0);
assert.equal(writes,0);
await click('Save');
assert.deepEqual(saved,[{...turns[0],width:14,smoothing:16},{...turns[1],smoothing:0},turns[2]]);
go(109);
key('KeyW');key('Space');
assert.equal(cb('Mode').textContent,'Turn 1');
go(137);
assert.equal(cb('Mode').textContent,'Pass 3');
input('Smoothing',72);
input('Width',16);
cb('Scene').onpointerdown({button:0,offsetX:0,offsetY:0});
assert.equal(cb('Mode').textContent,'Pass 3');
click('Apply');
click('Undo');
assert.equal(cb('WidthOut').textContent,'10 m');
click('Redo');
await click('Save');
const configured=turns.map((e,i)=>({...e,smoothing:[16,0,72][i]}));
assert.deepEqual(saved,[{...configured[0],width:14},configured[1],{...configured[2],width:16}]);
cb('List').children[1].click();
input('Width',18);
click('Cancel');
assert.equal(cb('WidthOut').textContent,'Original');
assert.equal(cb('Save').disabled,true);
click('New');
assert.equal(cb('SmoothingOut').textContent,'40 m each way');
input('Smoothing',8);
input('Angle',1);
click('Apply');
assert.equal(cb('Count').textContent,'4 edits');
assert.equal(cb('SmoothingOut').textContent,'8 m each way');
click('Undo');
assert.equal(cb('Count').textContent,'3 edits');
go(250);
assert.equal(cb('Mode').textContent,'New turn');
assert.equal(cb('WidthOut').textContent,'10 m');
click('Close');
await get('openCamber').click();
assert.equal(cb('WidthOut').textContent,'16 m');
assert.equal(writes,2);
assert.equal(cb('SmoothingOut').textContent,'72 m each way');
go(120);assert.equal(cb('SmoothingOut').textContent,'Off');
go(90);assert.equal(cb('SmoothingOut').textContent,'16 m each way');
console.log('Editing old camber turns and passes in place, navigation, undo and reopen passed.');

const guide=widthGuide(rows[0],11.4);
assert.deepEqual(guide[0],[0,-5.7,0]);
assert.deepEqual(guide.at(-1),[0,5.7,0]);
const short={at:191,length:4,samples:[0,1,0],width:8};
const stroke=widthStroke([...turns,short],200);
stroke.add(184,12.5);
assert.deepEqual(stroke.preview[3].widths,[12.5,12.5,12.5]);
assert.equal(stroke.preview[3].width,undefined);
assert.deepEqual(stroke.preview.slice(0,3),turns);
stroke.add(184,8);
stroke.add(200,8);
assert.equal(stroke.changed.size,0);

// A single section can taper both ways. Interpolate through skipped frames,
// and repaint only the part crossed when reversing through the same bank.
for(const bank of [{at:100,length:100,degrees:4,width:10},
                   {at:100,length:100,samples:[0,...Array(49).fill(4),0]}]){
 const source=structuredClone(bank);
 const paint=widthStroke([{...bank,smoothing:16}],70);
 paint.add(70,8);paint.add(100,16);paint.add(130,9);
 const [edit]=paint.finish();
 assert.equal(edit.width,undefined);
 assert.deepEqual(bank,source);
 assert.equal(edit.widths.length,51);
 assert.equal(widthAt(54,edit),bank.width??0);
 assert.equal(widthAt(146,edit),bank.width??0);
 // The long linear approach remains linear. A momentary peak is rounded.
 for(const [s,w] of [[70,8.8],[85,12],[100,14.5],[130,9.7]]){
  assert.ok(Math.abs(profileAt(s,[edit]).width-w)<.01);
  assert.equal(profileAt(s,[bank]).angle,profileAt(s,[edit]).angle);
 }
 const beforeReverse=structuredClone(edit);
 const reverse=widthStroke([edit],110);
 reverse.add(110,7);reverse.add(90,13);
 const [again]=reverse.finish();
 assert.equal(widthAt(100,again),10);
 assert.deepEqual(edit,beforeReverse);
 assert.equal(widthAt(70,again),widthAt(70,edit));
 assert.equal(widthAt(130,again),widthAt(130,edit));
 assert.equal(resizeWidths(again,200)[50],10);
}

// A held stroke spans several banks, including overlaps, in a single undo.
const pointer={pointerId:1,button:0,clientX:100,clientY:50};
function ride(code,until){
 key(code);key('ShiftLeft');
 for(let t=0;t<6000&&!until(+cb('Travel').value);t+=80)tick(t);
 assert.ok(until(+cb('Travel').value));
}
go(50);
click('PaintWidth');
input('Width',11.5);
cb('Scene').onpointerdown(pointer);
cb('Scene').onpointermove({...pointer,clientX:144});
ride('KeyW',s=>s>180);
cb('Scene').onpointerup(pointer);
assert.equal(cb('WidthOut').textContent,'13.5 m');
assert.match(cb('Pace').textContent,/Forward/);
key('Space');
assert.equal(cb('Count').textContent,'3 edits');
assert.equal(writes,2);
click('Undo');
assert.equal(cb('Save').disabled,true);
click('Redo');
await click('Save');
assert.deepEqual(saved,configured.map(e=>({...e,width:13.5})));
click('PaintWidth');

// Slider drag during reverse cruise must neither stop nor add a turn.
go(195);
ride('KeyS',s=>s<177);
cb('Width').onpointerdown(pointer);
input('Width',9.7);
for(let t=1600;t<5000&&+cb('Travel').value>50;t+=80)tick(t);
listeners.pointerup(pointer);
assert.match(cb('Pace').textContent,/Reverse/);
key('Space');
await click('Save');
assert.deepEqual(saved,configured.map(e=>({...e,width:9.7})));
go(120);click('PaintWidth');
input('Width',16);
cb('Scene').onpointerdown(pointer);
key('Escape');
assert.equal(cb('Save').disabled,true);
go(250);
cb('Scene').onpointerdown(pointer);
cb('Scene').onpointerup(pointer);
assert.equal(cb('Save').disabled,true);
assert.equal(writes,4);
click('PaintWidth');
go(90);
cb('Width').onpointerdown(pointer);
input('Width',15.4);
ride('KeyW',s=>s>175);
listeners.pointerup(pointer);
key('Space');
assert.equal(cb('Save').disabled,false);
click('Undo');
assert.equal(cb('Save').disabled,true);
console.log('Continuous bank width, reverse slider, skipped frames, gaps, cancellation and undo passed.');

go(90);
click('PaintWidth');
input('Width',7);
cb('Scene').onpointerdown(pointer);
ride('KeyW',s=>s>=110);
cb('Scene').onpointermove({...pointer,clientX:298});
for(let t=1600;t<5000&&+cb('Travel').value<125;t+=80)tick(t);
cb('Scene').onpointerup(pointer);key('Space');
await click('Save');
assert.equal(saved.length,3);
const high=Math.max(...saved[0].widths);
assert.ok(saved[0].widths.includes(7)&&high>15.5&&high<=16);
assert.equal(saved[0].degrees,turns[0].degrees);
click('Close');await get('openCamber').click();
go(90);
assert.equal(cb('WidthOut').textContent,'7 m');
go(90);input('Width',11);
click('Apply');
await click('Save');
assert.equal(Math.max(...saved[0].widths),high);
assert.equal(cb('SmoothingOut').textContent,'16 m each way');
// Preview each input while the pointer is down. A live readout change
// must not create a pending local width dab or an extra undo step.
const originalEdits=structuredClone(saved);
const previewAt=radius=>smoothBank(originalEdits[0],radius);
const checkPreview=radius=>{
 const local=widthAt(90,previewAt(radius));
 assert.equal(+cb('Width').value,Math.round(local*10)/10);
 assert.equal(cb('Apply').disabled,true);
 assert.equal(cb('Count').textContent,'3 edits');
};
cb('Smoothing').onpointerdown(pointer);
for(const radius of [6,50,24,0,24]){
 input('Smoothing',radius);
 checkPreview(radius);
}
assert.equal(cb('Save').disabled,false);
assert.deepEqual(saved,originalEdits);
listeners.pointerup(pointer);
click('Undo');
assert.equal(cb('Save').disabled,true);
assert.equal(cb('SmoothingOut').textContent,'16 m each way');
click('Redo');
await click('Save');
assert.deepEqual(saved,[previewAt(24),...originalEdits.slice(1)]);
click('Close');await get('openCamber').click();go(90);
input('Smoothing',50);checkPreview(50);
input('Smoothing',24);
assert.equal(cb('Save').disabled,true);
input('Smoothing',0);checkPreview(0);
await click('Save');
assert.deepEqual(saved[0].widths,originalEdits[0].widths);
assert.equal(saved[0].source_widths,undefined);
input('Smoothing',16);await click('Save');
assert.deepEqual(saved[0],previewAt(16));
console.log('Variable width within one turn survives save, reopen and a local adjustment.');

// An old turn and a recorded pass can both be tuned without stacking
// filters, changing the joins or bringing back a width that was repainted.
for(const angle of [{degrees:4},{samples:[0,...Array(39).fill(4),0]}]){
 const painted={at:100,length:80,...angle,widths:[8,...Array(39).fill(8),9]};
 painted.widths[20]=18;
 const mild=smoothBank(painted,8),strong=smoothBank(mild,40);
 assert.ok(8<strong.widths[20]&&strong.widths[20]<mild.widths[20]&&mild.widths[20]<18);
 assert.equal(strong.widths[0],8);
 assert.equal(strong.widths.at(-1),9);
 assert.deepEqual(smoothBank(strong,8),mild);
 assert.deepEqual(smoothBank(strong,0),{...painted,smoothing:0});
 assert.deepEqual(strong.source_widths,painted.widths);
 const paint=widthStroke([strong],100);
 paint.add(100,13);
 const [changed]=paint.finish();
 assert.equal(changed.source_widths,undefined);
 assert.equal(smoothBank(smoothBank(changed,18),0).widths[20],13);
}
const narrow={at:100,length:40,degrees:5,widths:Array(21).fill(8)};
narrow.widths[10]=18;
assert.ok(smoothBank(narrow,100).widths[10]<smoothBank(narrow,40).widths[10]);
console.log('Live segment smoothing, independent samples, repaint, undo, save and reopen passed.');

// Both fine and large changes ease over 32 m. Smaller steps used to
// bypass the filter entirely. No dependence on repeated pointer events.
const base={at:100,length:140,degrees:4,width:8};
for(const target of [8.5,16]){
 const points=[[60,8],[98,8],[100,target],[140,target]];
 function paint(points,repeats){
  const stroke=widthStroke([{...base,smoothing:16}],points[0][0]);
  for(const p of points)for(let i=0;i<repeats;i++)stroke.add(...p);
  return stroke.finish()[0];
 }
 const edit=paint(points,1);
 assert.deepEqual(edit,paint(points,5));
 assert.deepEqual(edit,paint(points.slice().reverse(),1));
 assert.equal(widthAt(82,edit),8);
 assert.equal(widthAt(116,edit),target);
 assert.equal(widthAt(124,edit),target);
 assert.equal(widthAt(148,edit),(8+target)/2);
 assert.equal(widthAt(156,edit),8);
 for(let s=84;s<=116;s+=2){
  const step=widthAt(s,edit)-widthAt(s-2,edit);
  assert.ok(step>0&&step<=(target-8)*.1+.001);
 }
}
for(const step of [-2,0,2,6]){
 const flick=widthStroke([{...base,smoothing:16}],100);
 flick.add(100,8);flick.add(100+step,16);
 const [edit]=flick.finish();
 if(!step)assert.equal(widthAt(100,edit),16);
 else assert.ok(widthAt(100+step,edit)>8&&widthAt(100+step,edit)<16);
 assert.ok(edit.widths.every((w,j,a)=>w>=8&&w<=16&&(!j||Math.abs(a[j-1]-w)<1.5)));
}

// An uneven or denser saved grid must not produce overshoot at the ends.
for(const spacing of [1.99,1.78,1.5,1,.5]){
 const bank={at:120,length:100*spacing,degrees:4,widths:Array(101).fill(8)};
 const paint=widthStroke([{...bank,smoothing:16}],120);
 for(let j=0;j<36;j++){
  paint.add(120+j*spacing,j%3?18:6);
  assert.ok(paint.preview[0].widths.every(w=>w>=6&&w<=18));
 }
 assert.equal(widthAt(100,paint.finish()[0]),8);
}
console.log('Gradual width changes, short strokes and nonuniform stage spacing passed.');

// A width change must already be gradual in the live preview, before
// the mouse is released. Travel direction cannot change the footprint.
for(const radius of [0,10,40,60]){
 const dab=widthStroke([{...base,smoothing:radius}],100);
 dab.add(100,16);
 const [bank]=dab.preview;
 assert.equal(widthAt(100,bank),16);
 if(radius){
  for(const sign of [-1,1]){
   assert.ok(Math.abs(widthAt(100+sign*radius/2,bank)-12)<.01);
   assert.ok(Math.abs(widthAt(100+sign*radius,bank)-8)<1e-9);
  }
 }else assert.equal(widthAt(102,bank),8);
 assert.deepEqual(dab.finish()[0],bank);
}
// Blend into touching banks on both sides, including a pass that has
// not been reached yet. A gap stops the brush.
const chain=[50,90,130,174].map(at=>({at,length:40,width:8,degrees:2,smoothing:80}));
const joined=widthStroke(chain,90);
joined.add(90,16);
assert.deepEqual([...joined.changed],[0,1,2]);
assert.equal(widthAt(70,joined.preview[0]),widthAt(70,joined.preview[1]));
assert.equal(widthAt(110,joined.preview[1]),widthAt(110,joined.preview[2]));
assert.equal(widthAt(130,joined.preview[2]),12);
assert.equal(joined.preview[3],chain[3]);
// A single held stroke applies the local reach, including Off. A dab on
// a neighbouring bank cannot import its smoothing into an untouched bank.
const mixed=chain.slice(0,3).map((e,i)=>({...e,smoothing:[20,0,10][i]}));
const dab=widthStroke(mixed,65);dab.add(65,16);
assert.equal(dab.preview[1],mixed[1]);
const cross=widthStroke(mixed,50);
cross.add(50,16);cross.add(130,16);
const across=cross.finish();
assert.equal(widthAt(40,across[0]),12);
assert.equal(widthAt(90,across[1]),16);
assert.equal(widthAt(140,across[2]),8);
assert.deepEqual(across.map(e=>e.smoothing),[20,0,10]);
// Touching sections with different distances must agree at the join.
for(const second of [0,10]){
 const pair=[{at:60,length:80,width:8,degrees:3,smoothing:50},
             {at:140,length:80,width:8,degrees:3,smoothing:second}];
 for(const points of [[[40,8],[100,15],[160,15]],[[160,15],[110,15],[90,13],[40,8]]]){
  const paint=widthStroke(pair,points[0][0]);
  for(const point of points)paint.add(...point);
  const [left,right]=paint.finish();
  assert.equal(widthAt(100,left),widthAt(100,right));
  assert.ok(Math.abs(widthAt(98,left)-widthAt(102,right))<.4);
 }
}
const live=widthStroke([base],40);
live.add(40,8);live.add(98,8);live.add(100,16);
assert.ok(widthAt(90,live.preview[0])>8);
assert.ok(widthAt(110,live.preview[0])>8);
assert.ok(widthAt(100,live.preview[0])<13);
assert.deepEqual(live.preview[0].degrees,base.degrees);

const down=id=>{
 const target=cb(id);
 get('camber').pointerdown({target});
 target.onpointerdown(pointer);
};
const advance=(end,check)=>{
 for(let t=0;t<6000&&+cb('Travel').value<end;t+=40){tick(t);check?.()}
 assert.ok(+cb('Travel').value>=end);
};
const before=writes;
go(65);key('KeyW');tick(0);
down('Smoothing');input('Smoothing',32);input('Smoothing',52);
assert.match(cb('Pace').textContent,/Forward/);
assert.equal(cb('Save').disabled,false);
advance(116,()=>assert.equal(+cb('Smoothing').value,52));
input('Smoothing',55);listeners.pointerup(pointer);
assert.equal(cb('SmoothingOut').textContent,'Off');
key('Space');click('Undo');
assert.equal(cb('Save').disabled,true);
go(65);assert.equal(+cb('Smoothing').value,16);
down('Smoothing');input('Smoothing',80);listeners.pointercancel(pointer);
assert.equal(cb('Redo').disabled,false);
key('KeyW');
advance(169,()=>{
 const s=+cb('Travel').value;
 assert.equal(+cb('Smoothing').value,s<110.375?16:s<135.25?0:72);
 const here=profileAt(+cb('Travel').value,saved);
 assert.ok(Math.abs(+cb('Angle').value-here.angle)<=.051);
 assert.ok(Math.abs(+cb('Width').value-here.width)<=.051);
 assert.equal(cb('Save').disabled,true);
});
key('Space');
assert.equal(cb('Save').disabled,true);
assert.equal(writes,before);
down('Smoothing');input('Smoothing',3);listeners.pointercancel(pointer);
assert.equal(+cb('Smoothing').value,72);
assert.equal(cb('Save').disabled,true);

go(82);key('KeyW');advance(89);
down('Angle');input('Angle',6);
advance(102,()=>{
 assert.equal(+cb('Angle').value,6);
 assert.equal(cb('Angle').disabled,false);
 assert.match(cb('Pace').textContent,/Forward/);
});
input('Angle',8);advance(116);listeners.pointerup(pointer);
advance(125);
assert.match(cb('Pace').textContent,/Forward/);
assert.equal(writes,before);
key('Space');click('Undo');assert.equal(cb('Save').disabled,true);
click('Redo');const old=saved;await click('Save');
assert.equal(saved.length,old.length+1);
assert.equal(saved.find(e=>!old.some(o=>o.at===e.at)).smoothing,16);
for(const [s,a] of [[96,6],[110,8]]){
 const here=profileAt(s,saved);
 assert.ok(Math.abs(here.angle-a)<.001);
 assert.ok(Math.abs(here.width-profileAt(s,old).width)<.001);
}
go(105);click('PaintWidth');key('KeyS');tick(0);
down('Angle');input('Angle',-4);tick(80);
assert.match(cb('Pace').textContent,/Reverse/);
listeners.pointercancel(pointer);key('Space');
assert.equal(cb('Save').disabled,true);
click('PaintWidth');
go(92);down('Angle');input('Angle',-15);key('KeyW');advance(116);
listeners.pointerup(pointer);key('Space');click('Undo');
assert.equal(cb('Save').disabled,true);
click('Redo');await click('Save');
assert.ok(saved.every(e=>!e.samples||e.samples.every(v=>Math.abs(v)<=16)));
assert.ok(Math.abs(profileAt(96,saved).angle+15)<.001);
console.log('Live knobs, continuous angle slider, reversal, cancellation and undo passed.');

await click('Build');
assert.equal(cb('Install').hidden,false);
await click('Install');
assert.equal(verified,1);
assert.match(cb('ReviewTitle').textContent,/Installed .*Forward/);
assert.match(cb('Progress').textContent,/Verified the road and tyre surface/);
click('Return');
go(150);click('Remove');
badReadback=true;
await click('Build');await click('Install');
assert.equal(verified,2);
assert.match(cb('ReviewTitle').textContent,/Could not confirm/);
assert.match(cb('Progress').textContent,/Tyre surface changed/);

// Creation is also available from the welcome screen, with no current stage.
{
 let source,creates=0,attempts=0,ready=0,dirty=false,cancel=true;
 const payload='{"format":"contour-sketch/1"}';
 const frameSlot=get('roadFrame');
 frameSlot.replaceChildren=page=>{
  frameSlot.page=page;
  if(!page)return;
  page.contentWindow={contourDrawing:{
   open(data){assert.equal(data,undefined)},setStyle(value){this.style=value},changed:()=>dirty,serialize:()=>payload
  }};
  page.onload();
 };
 const editor=roadEditor({
  current:()=>source,hasChanges:()=>!!source,canOpen:()=>true,note(){},
  rpc:async(method,params)=>{
   if(method==='wizard.memory.save'){
    assert.deepEqual(params,{scope:{stage:'lidar-new'},records:[],expected:''});
    return {version:'created',records:[]};
   }
   assert.equal(method,'stage.create_sketch');
   assert.deepEqual(params,{name:'Ridge',sketch:payload});
   if(++creates===1)throw Error('Draw at least 80 m of road.');
   return {stage:'lidar-new'};
  },
  refreshStageList:async()=>{},load:async key=>{assert.equal(key,'lidar-new');return ++attempts>1},
  afterCreate:(style,manual)=>{assert.equal(style,'forest');assert.equal(manual,false);ready++}
 });
 get('newTrackDialog').showModal();get('sketchName').value='Ridge';
 await get('openFreeDraw').click();
 assert.equal(get('roadCamber').hidden,true);
 assert.equal(get('roadName').value,'Ridge');
 dirty=true;
 globalThis.confirm=()=>!cancel;
 get('roadBack').click();
 assert.equal(get('roadEditor').open,true);
 get('roadKeep').click();
 const original=frameSlot.page;
 const drawing=original.contentWindow.contourDrawing;
 let located=false;
 drawing.blocker=()=> 'Tight inside edge near 1968 m';
 drawing.showIssue=()=>{located=true};
 drawing.onGeometry();
 assert.equal(get('roadBlock').hidden,false);
 assert.match(get('roadProblem').textContent,/creation blocked.*1968 m/);
 assert.ok(get('roadCreate').disabled&&get('roadManual').disabled);
 get('roadLocate').click();
 assert.ok(located);
 drawing.blocker=()=>'';
 drawing.onGeometry();
 assert.ok(get('roadBlock').hidden&&!get('roadCreate').disabled&&!get('roadManual').disabled);
 assert.equal(original.contentWindow.contourDrawing.style,'desert');
 get('roadStyle').value='forest';get('roadStyle').onchange();
 assert.equal(original.contentWindow.contourDrawing.style,'forest');
 await get('roadCreate').click();
 assert.equal(frameSlot.page,original);
 assert.match(get('roadNotice').textContent,/80 m/);
 await get('roadCreate').click();
 assert.equal(frameSlot.inert,true);
 assert.equal(editor.canClose(),true);
 await get('roadCreate').click();
 assert.equal(creates,2);assert.equal(attempts,2);assert.equal(ready,1);
 assert.ok(!get('newTrackDialog').open&&!get('roadEditor').open);
 source=sketch;
 await editor.openNew();
 get('roadName').value='Ridge';
 await get('roadCreate').click();
 assert.equal(creates,2);
 cancel=false;get('roadBack').click();get('roadDiscard').click();
 assert.equal(get('roadEditor').open,false);
 delete globalThis.confirm;
}

// A draft has no installation or plan. Opening it must never query the registry.
{
 cb('Review').close();get('camber').close();
 const key='lidar-unbuilt';
 let edits=[],preset='imperial_360',renders=0,saves=0;
 const editor=camberEditor(()=>assert.fail('Unexpected installed RPC'),()=>key,{
  eligible:()=>true,close(){},
  async open(stage){
   return {stage,title:'Ridge',named:!!saves,rows,stations,length:300,edits,
    stage_version:{surround:preset},
    landscape(canvas,w,h,camera){assert.ok(camera.eye.every(Number.isFinite));renders++;return {}},
    async saveDraft(next,name){assert.equal(name,'Ridge');edits=structuredClone(next);saves++;return name}};
  }
 });
 await editor.open(key);
 assert.ok(cb('Build').hidden);
 assert.equal(cb('Save').textContent,'Save draft');
 input('Angle',4);click('Apply');
 assert.equal(saves,0);
 assert.equal(await click('Save'),true);
 assert.equal(edits[0].degrees,4);
 click('Close');
 preset='forest_360';
 const before=renders;
 await editor.open(key);
 assert.ok(renders>before);
 assert.equal(cb('Count').textContent,'1 edit');
 assert.ok(cb('Name').hidden);
 assert.equal(cb('Angle').value,4);
 click('Close');
}
