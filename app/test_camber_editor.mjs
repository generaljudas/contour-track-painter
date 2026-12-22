import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {camberEditor,widthStroke} from './ui/camber.js';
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
  get lastChild(){return this.children.at(-1)},add(){},click(){if(!this.disabled)return this.onclick({})}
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
camberEditor(async(method,p)=>{
 if(method==='camber.list')return [{stage:'test',title:'Test',length:300}];
 if(method==='camber.open')return {stage:'test',length:300,stations,rows,edits:structuredClone(saved),installed:turns};
 assert.equal(method,'camber.save');
 saved=structuredClone(p.edits);writes++;
 return {revision:String(writes)};
},()=>'test');
const input=(id,value)=>{const el=cb(id);el.value=value;el.oninput({target:el})};
const go=s=>input('Travel',s);
const click=id=>cb(id).click();
const key=code=>listeners.keydown({code,key:code,preventDefault(){},stopPropagation(){}});

await get('openCamber').click();
assert.equal(cb('Mode').textContent,'Pass 3');
assert.equal(cb('Save').disabled,true);
// Straight 300 m route with 14 pixels of padding at each end of the map.
cb('Map').onpointerdown({offsetX:14+94*272/300,offsetY:100});
assert.equal(cb('Mode').textContent,'Turn 1');
assert.equal(cb('WidthOut').textContent,'Original');
input('Width',12);
click('Apply');
assert.equal(cb('Count').textContent,'3 edits');
assert.equal(cb('Mode').textContent,'Turn 1');
input('Width',14);
go(119);
assert.equal(cb('Mode').textContent,'Turn 2');
assert.equal(writes,0);
await click('Save');
assert.deepEqual(saved,[{...turns[0],width:14},...turns.slice(1)]);
go(109);
key('KeyW');key('Space');
assert.equal(cb('Mode').textContent,'Turn 1');
go(137);
assert.equal(cb('Mode').textContent,'Pass 3');
input('Width',16);
cb('Scene').onpointerdown({button:0,offsetX:0,offsetY:0});
assert.equal(cb('Mode').textContent,'Pass 3');
click('Apply');
click('Undo');
assert.equal(cb('WidthOut').textContent,'10 m');
click('Redo');
await click('Save');
assert.deepEqual(saved,[{...turns[0],width:14},turns[1],{...turns[2],width:16}]);
cb('List').children[1].click();
input('Width',18);
click('Cancel');
assert.equal(cb('WidthOut').textContent,'Original');
assert.equal(cb('Save').disabled,true);
click('New');
input('Angle',1);
click('Apply');
assert.equal(cb('Count').textContent,'4 edits');
click('Undo');
assert.equal(cb('Count').textContent,'3 edits');
go(250);
assert.equal(cb('Mode').textContent,'New turn');
assert.equal(cb('WidthOut').textContent,'10 m');
click('Close');
await get('openCamber').click();
assert.equal(cb('WidthOut').textContent,'16 m');
assert.equal(writes,2);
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
 const paint=widthStroke([bank],70);
 paint.add(70,8);paint.add(100,16);paint.add(130,9);
 const [edit]=paint.finish();
 assert.equal(edit.width,undefined);
 assert.deepEqual(bank,source);
 assert.equal(edit.widths.length,51);
 assert.equal(widthAt(54,edit),bank.width??0);
 assert.equal(widthAt(146,edit),bank.width??0);
 for(const [s,w] of [[70,8],[85,12],[100,16],[130,9]]){
  assert.ok(Math.abs(profileAt(s,[edit]).width-w)<.001);
  assert.equal(profileAt(s,[bank]).angle,profileAt(s,[edit]).angle);
 }
 const reverse=widthStroke([edit],110);
 reverse.add(110,7);reverse.add(90,13);
 const [again]=reverse.finish();
 assert.equal(widthAt(100,again),10);
 assert.equal(widthAt(100,edit),16);
 assert.equal(widthAt(70,again),8);
 assert.equal(widthAt(130,again),9);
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
assert.deepEqual(saved,turns.map(e=>({...e,width:13.5})));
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
assert.deepEqual(saved,turns.map(e=>({...e,width:9.7})));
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
assert.ok(saved[0].widths.includes(7)&&saved[0].widths.includes(16));
assert.equal(saved[0].degrees,turns[0].degrees);
click('Close');await get('openCamber').click();
go(100);
assert.equal(cb('WidthOut').textContent,'7 m');
go(90);input('Width',11);
click('Apply');
await click('Save');
assert.ok(saved[0].widths.includes(16));
console.log('Variable width within one turn survives save, reopen and a local adjustment.');

// A fast sideways move has a smooth transition even on a straight road.
const jump=widthStroke([{at:100,length:100,degrees:4}],60);
jump.add(60,8);jump.add(98,8);jump.add(100,16);jump.add(140,16);
assert.deepEqual(jump.finish()[0].widths.slice(22,28),[8,8.5,10.5,13.5,15.5,16]);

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
go(65);key('KeyW');
advance(169,()=>{
 const here=profileAt(+cb('Travel').value,saved);
 assert.ok(Math.abs(+cb('Angle').value-here.angle)<=.051);
 assert.ok(Math.abs(+cb('Width').value-here.width)<=.051);
 assert.equal(cb('Save').disabled,true);
});
key('Space');
assert.equal(cb('Save').disabled,true);
assert.equal(writes,before);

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
