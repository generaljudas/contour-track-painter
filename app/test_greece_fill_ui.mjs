import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const code=await readFile(new URL('./ui/greece_fill_ui.js',import.meta.url),'utf8');
const {GreeceFillUI,applyGreeceFill}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const elements=new Map();
for(const id of ['autofillType','greeceFill','greeceFillPanel','greeceFillDialog','greeceFillProgress','cancelGreeceFill']){
 elements.set(id,{open:false,addEventListener(){},showModal(){this.open=true},close(){this.open=false}});
}
elements.get('autofillType').value='greece';
globalThis.document={getElementById:id=>elements.get(id)};
globalThis.confirm=()=>true;
const state={doc:{stage:'lidar-0123456789ab',revision:'road',added:[]},serial:1};
const placements=[{id:'greece-soft-fill-0'},{id:'greece-soft-fill-1'}];
for(const preset of [null,'elatia_360','continuous_dunes','imperial_360','wales_360','future_forest']){
 const manual={id:'hand-placed'};
 const doc={added:[manual,{id:'greece-soft-fill-older'}],far_away:preset?{preset}:null,road_texture_width_m:12};
 const expected=structuredClone(doc);
 expected.added=[manual,...placements];
 applyGreeceFill(doc,placements);
 applyGreeceFill(doc,placements);
 assert.deepEqual(doc,expected);
}
const ready={id:'job',status:'ready',total:2,stage:state.doc.stage,revision:state.doc.revision,summary:{rejected_cliff:7}};
const applied=[],calls=[];
let note='';
const rpc=async(method,params)=>{
 calls.push({method,params});
 if(method==='greece_fill.start')return ready;
 if(method==='greece_fill.page')return {
  placements:placements.slice(params.offset,params.offset+1),next_offset:params.offset===0?1:null,total:2,
 };
 if(method==='greece_fill.close')return {};
 assert.fail('Unexpected request '+method);
};
const ui=new GreeceFillUI({rpc,current:()=>state,finishStroke(){},apply:value=>applied.push(value),note:value=>{note=value;}});
state.doc.far_away={preset:'imperial_360'};
state.doc.added=[{id:'manual',x:4,y:7},{id:'greece-soft-fill-v2-s-a',x:1,y:2}];
ready.summary.screen={windows:[{review:true,from_m:3000,side:1}]};
await ui.start();
assert.match(note,/fade into the dunes when you build/);
assert.deepEqual(applied,[placements]);
assert.equal(calls[0].params.imperial,true);
assert.deepEqual(calls[0].params.manual,[[4,7]]);
assert.match(note,/3.00–3.30 km right/);
assert.deepEqual(calls.map(({method})=>method),['greece_fill.start','greece_fill.page','greece_fill.page','greece_fill.close']);
assert.match(note,/Save to keep the fill/);
assert.match(note,/Skipped 7 on steep ground/);

let finishPage;
const pagePending=new Promise(resolve=>{finishPage=resolve;});
ui.rpc=(method,params)=>method==='greece_fill.page'?pagePending:rpc(method,params);
const inProgress=ui.start();
await Promise.resolve();
ui.cancel();
finishPage({placements,next_offset:null,total:2});
await inProgress;
assert.equal(applied.length,1);
assert.equal(calls.at(-1).method,'greece_fill.close');
assert.match(note,/cancelled/);

ui.rpc=async(method,params)=>{
 if(method==='greece_fill.page')state.serial++;
 return rpc(method,params);
};
await ui.start();
assert.equal(applied.length,1);
assert.match(elements.get('greeceFillProgress').textContent,/painting changed/);
ui.cancel();

const requestCount=calls.length;
state.doc.added=[{id:'elatia-ground-0000010'}];
await ui.start();
assert.equal(calls.length,requestCount);
assert.match(note,/original Greece Soft Fill/);
state.testWindow={from_m:0,to_m:19};
ui.render();
assert.equal(elements.get('greeceFillPanel').hidden,true);
console.log('Greece Soft Fill pagination, cancellation, stale painting and legacy placement checks passed.');

state.testWindow=null;
state.doc.added=[{id:'hand'},{id:'greece-soft-fill-old'}];
elements.get('autofillType').value='forest';
globalThis.confirm=()=>true;
state.doc.road_texture_width_m=5.5;
state.doc.added.push({id:'welsh-forest-v1-canopy0-0'});
const forest=[{id:'welsh-forest-v2-canopy0-0'},{id:'welsh-forest-v2-bank0-0'}];
ui.rpc=async(method,params)=>{
 if(method==='greece_fill.start'){
  assert.equal(params.forest,true);
  assert.equal(params.imperial,false);
  return ready;
 }
 if(method==='greece_fill.page')return {total:2,placements:forest,next_offset:null};
};
ui.apply=(rows,isForest)=>applyGreeceFill(state.doc,rows,isForest);
ui.render();
assert.equal(elements.get('greeceFill').disabled,false);
await ui.start();
assert.deepEqual(state.doc.far_away,{preset:'forest_360'});
assert.deepEqual(state.doc.added,[{id:'hand'},...forest]);
elements.get('autofillType').value='greece';
state.doc=structuredClone(state.doc);
ui.render();
assert.equal(elements.get('autofillType').value,'forest');
assert.equal(state.doc.road_texture_width_m,1.2);
applyGreeceFill(state.doc,placements,false);
assert.equal(state.doc.far_away.preset,'elatia_360');
assert.equal(state.doc.road_texture_width_m,5.5);
state.doc.road_texture_width_m=3;
applyGreeceFill(state.doc,forest,true);
assert.equal(state.doc.road_texture_width_m,3);
assert.deepEqual(state.doc.added,[{id:'hand'},...forest]);
console.log('Forest preset, custom width, reopen and reversible replacement passed.');
