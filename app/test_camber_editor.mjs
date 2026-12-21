import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {camberEditor} from './ui/camber.js';

// Exercise the editor's navigation, buttons and save payload with a short
// synthetic road. Canvas drawing is covered separately by the view tests.
const ctx=new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(o,k)=>o[k]??(()=>{})});
const listeners={};
function element(){
 return {
  style:{},dataset:{},children:[],classList:{toggle(){}},clientWidth:300,clientHeight:200,
  getContext:()=>ctx,getBoundingClientRect:()=>({top:0}),addEventListener(){},querySelector:()=>({}),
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
globalThis.requestAnimationFrame=()=>1;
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
