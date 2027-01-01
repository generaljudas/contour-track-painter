import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const code=await readFile(new URL('./ui/greece_fill_ui.js',import.meta.url),'utf8');
const {GreeceFillUI,applyGreeceFill,checkDraftSurface,ecosystemWarning,setBackground}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
const html=await readFile(new URL('./ui/index.html',import.meta.url),'utf8');
const chooser=html.split('<dialog id="ecosystemDialog"')[1].split('</dialog>')[0];
assert.deepEqual([...chooser.matchAll(/<strong>([^<]+)<\/strong>/g)].map(m=>m[1]),['Forest Gravel','Forest Pavement','Desert Gravel v2']);
const elements=new Map();
for(const id of ['wildshift','wildshiftSeed','wildshiftNote','ecosystem','ecosystemDialog','chooseForest','choosePavement','chooseDesert','ecosystemManual','ecosystemWarning','chooseImperial',
 'greeceFill','greeceFillPanel','greeceFillDialog','greeceFillProgress','cancelGreeceFill']){
 assert.ok(html.includes('id="'+id+'"'),id);
 elements.set(id,{open:false,addEventListener(){},showModal(){this.open=true},close(){this.open=false}});
}

globalThis.document={getElementById:id=>elements.get(id)};
globalThis.confirm=()=>true;
const state={doc:{stage:'lidar-0123456789ab',revision:'road',added:[]},serial:1};
const placements=[{id:'greece-soft-fill-0'},{id:'greece-soft-fill-1'}];
for(const preset of [null,'elatia_360','continuous_dunes','imperial_360','wales_360','future_forest']){
 const manual={id:'hand-placed'};
 const doc={added:[manual,{id:'greece-soft-fill-older'}],far_away:preset?{preset}:null,road_texture_width_m:12};
 const expected=structuredClone(doc);
 expected.added=[manual,...placements];
 expected.far_away={preset:'elatia_360'};
 applyGreeceFill(doc,placements);
 applyGreeceFill(doc,placements);
 assert.deepEqual(doc,expected);
}
const ready={id:'job',status:'ready',total:2,stage:state.doc.stage,revision:state.doc.revision,summary:{rejected_cliff:7}};
const applied=[],calls=[];
let note='';
const rpc=async(method,params)=>{
 calls.push({method,params});
 if(method==='far_away.prepare_imperial')return {};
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
await ui.start('imperial');
assert.match(note,/fade into the dunes when you build/);
assert.deepEqual(applied,[placements]);
assert.equal(calls[1].params.imperial,true);
assert.deepEqual(calls[1].params.manual,[[4,7]]);
assert.match(note,/3.00–3.30 km right/);
assert.deepEqual(calls.map(({method})=>method),['far_away.prepare_imperial','greece_fill.start','greece_fill.page','greece_fill.page','greece_fill.close']);
assert.match(note,/Save to keep the fill/);
assert.match(note,/Skipped 7 on steep ground/);

let finishPage;
const pagePending=new Promise(resolve=>{finishPage=resolve;});
ui.rpc=(method,params)=>method==='greece_fill.page'?pagePending:rpc(method,params);
const inProgress=ui.start('desert');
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
await ui.start('desert');
assert.equal(applied.length,1);
assert.match(elements.get('greeceFillProgress').textContent,/painting changed/);
ui.cancel();

const requestCount=calls.length;
state.doc.added=[{id:'elatia-ground-0000010'}];
await ui.start('desert');
assert.equal(calls.length,requestCount);
assert.match(note,/original Greece Soft Fill/);
state.testWindow={from_m:0,to_m:19};
ui.render();
assert.equal(elements.get('greeceFillPanel').hidden,true);
console.log('Greece Soft Fill pagination, cancellation, stale painting and legacy placement checks passed.');

state.testWindow=null;
state.doc.added=[{id:'hand'},{id:'greece-soft-fill-old'}];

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
await ui.start('forest');
assert.deepEqual(state.doc.far_away,{preset:'forest_360'});
assert.deepEqual(state.doc.added,[{id:'hand'},...forest]);

state.doc=structuredClone(state.doc);
ui.render();

assert.equal(state.doc.road_texture_width_m,1.2);
applyGreeceFill(state.doc,placements,false);
assert.equal(state.doc.far_away.preset,'elatia_360');
assert.equal(state.doc.road_texture_width_m,5.5);
state.doc.road_texture_width_m=3;
applyGreeceFill(state.doc,forest,true);
assert.equal(state.doc.road_texture_width_m,3);
assert.deepEqual(state.doc.added,[{id:'hand'},...forest]);
console.log('Forest preset, custom width, reopen and reversible replacement passed.');

// A skyline on a fresh route is not evidence of a completed fill.
const el=id=>elements.get(id);
const manual={id:'fence',x:30,y:70};
const fresh={stage:ready.stage,revision:ready.revision,road_texture_width_m:5.5,
 far_away:{preset:'elatia_360'},added:[]};
for(const [width,preset,sketch,expected] of [
 [5.5,'elatia_360',true,1.2],[5.5,null,true,1.2],[5.5,'imperial_360',true,5.5],
 [5.5,'elatia_360',false,5.5],[3.2,'elatia_360',true,3.2],[null,'elatia_360',true,null],
 [0,'elatia_360',true,0]
]){
 const doc={...fresh,road_texture_width_m:width};
 applyGreeceFill(doc,placements,false,preset,false,sketch);
 assert.equal(doc.road_texture_width_m,expected);
 // A deliberate return to the wider shoulder survives a later refill.
 doc.road_texture_width_m=5.5;
 applyGreeceFill(doc,placements,false,preset,false,sketch);
 assert.equal(doc.road_texture_width_m,5.5);
}
state.doc=structuredClone(fresh);
ui.render();
let resumes=0,built=0,edits=0;
assert.equal(ui.checkBuild(()=>resumes++),false);
assert.equal(el('ecosystemDialog').open,true);
assert.match(el('ecosystemWarning').textContent,/no painted scenery/);
assert.deepEqual(state.doc,fresh);
el('ecosystemManual').onclick();
assert.equal(resumes,1);
assert.deepEqual(state.doc,fresh);
state.doc.added=[manual];
assert.match(ecosystemWarning(state.doc),/manual scenery/);
const dry=[{id:'greece-soft-fill-v2-s-bush-1'},{id:'greece-soft-fill-v2-s-tree-2'}];
let returned=forest,requests=[];
ui.rpc=async(method,params)=>{
 requests.push(method);
 if(method==='greece_fill.start'){
  assert.deepEqual(params.manual,[[30,70]]);
  assert.equal(params.forest,returned===forest);
  assert.equal(params.imperial,returned[0].id.includes('v2-i-'));
  return ready;
 }
 if(method==='greece_fill.page')return {total:2,placements:returned,next_offset:null};
};
ui.apply=(rows,woods,preset,pavement)=>{edits++;applyGreeceFill(state.doc,rows,woods,preset,pavement)};
ui.onReady=()=>built++;
el('ecosystem').onclick();
globalThis.confirm=()=>assert.fail('A first fill should not ask about manual objects');
await el('chooseForest').onclick();
globalThis.confirm=()=>true;
assert.equal(edits,1);
assert.equal(built,1);
assert.equal(ui.checkBuild(),true);
assert.equal(state.doc.road_texture_width_m,1.2);
assert.deepEqual(state.doc.added,[manual,...forest]);
assert.equal(state.doc.far_away.preset,'forest_360');
const woods=structuredClone(state.doc);
el('ecosystem').onclick();
returned=dry;
globalThis.confirm=()=>false;
await el('chooseDesert').onclick();
assert.deepEqual(state.doc,woods);
assert.equal(built,1);
globalThis.confirm=()=>true;
await el('chooseDesert').onclick();
assert.equal(ui.checkBuild(),true);
assert.equal(state.doc.far_away.preset,'elatia_360');
assert.equal(state.doc.road_texture_width_m,5.5);
assert.deepEqual(state.doc.added,[manual,...dry]);

state.doc.far_away.variation=5;
el('ecosystem').onclick();
await el('chooseDesert').onclick();
assert.equal(state.doc.far_away.variation,5);
assert.ok(!requests.includes('far_away.prepare_imperial'));
el('ecosystem').onclick();
returned=dry.map(p=>({id:p.id.replace('v2-s-','v2-i-')}));
await el('chooseImperial').onclick();
assert.ok(requests.includes('far_away.prepare_imperial'));
assert.equal(state.doc.far_away.preset,'imperial_360');
assert.equal(ui.checkBuild(),true);
assert.equal(edits,4);
assert.equal(built,4);
assert.match(ecosystemWarning({...woods,far_away:null}),/360/);
assert.match(ecosystemWarning({...woods,added:dry}),/different ecosystems/);
assert.match(ecosystemWarning({...woods,added:[...forest,...dry]}),/different ecosystems/);
assert.match(ecosystemWarning({...state.doc,added:dry}),/edge treatment/);
Object.assign(state.doc,woods);
ui.render();

el('ecosystem').onclick();
ui.rpc=async()=>{throw Error('Survey unavailable')};
await el('chooseImperial').onclick();
assert.deepEqual(state.doc,woods);
assert.equal(edits,4);
assert.equal(built,4);
assert.match(el('greeceFillProgress').textContent,/Survey unavailable/);
ui.cancel();
state.testWindow={from_m:0,to_m:19};
ui.render();
ui.choose();
assert.equal(el('ecosystem').hidden,true);
assert.equal(el('ecosystemDialog').open,false);
assert.equal(ui.checkBuild(),true);
console.log('Ecosystem setup, manual bypass, one-edit replacement, failed survey and background checks passed.');

state.testWindow=null;
state.doc=structuredClone(woods);
state.doc.stage_dressing={density:'sparse',tape:false,officials:true};
const munster=[{id:'welsh-forest-v2-canopy-munster-0-0'},{id:'welsh-forest-v2-outcrop-1'}];
let paved=true;
ui.rpc=async(method,params)=>{
 if(method==='greece_fill.start'){
  assert.equal(params.forest,true);
  assert.equal(params.imperial,false);
  assert.deepEqual(params.manual,[[30,70]]);
  assert.equal(params.pavement,paved||undefined);
  if(paved)assert.deepEqual(params.stage_dressing,state.doc.stage_dressing);
  return ready;
 }
 if(method==='greece_fill.page')return {total:2,placements:paved?munster:forest,next_offset:null};
};
ui.render();
el('ecosystem').onclick();
await el('choosePavement').onclick();
assert.equal(edits,5);
assert.equal(built,5);
assert.equal(state.doc.pavement,true);
assert.equal(state.doc.road_texture_width_m,0);
assert.equal(state.doc.far_away.preset,'forest_360');
assert.deepEqual(state.doc.added,[manual,...munster]);
assert.equal(ui.checkBuild(),true);
assert.match(ecosystemWarning({...state.doc,pavement:false}),/different road surface/);
assert.match(ecosystemWarning({...state.doc,added:forest}),/different road surface/);
const saved=structuredClone(state.doc);
const gravelOnly={forest_pavement_available:false};
const previewCopy=structuredClone(saved);
assert.throws(()=>checkDraftSurface(gravelOnly,saved),/compatible preview/);
assert.deepEqual(saved,previewCopy);
checkDraftSurface({},saved);
checkDraftSurface({forest_pavement_available:true},saved);
state.doc=structuredClone(saved);
ui.render();

ui.onReady=null;
await ui.start('pavement');
assert.deepEqual(state.doc,saved);
assert.equal(built,5);
paved=false;
el('ecosystem').onclick();
await el('chooseForest').onclick();
assert.equal(Object.hasOwn(state.doc,'pavement'),false);
assert.equal(state.doc.road_texture_width_m,1.2);

setBackground(saved,'imperial_360');
assert.equal(Object.hasOwn(saved,'pavement'),false);
assert.equal(saved.road_texture_width_m,5.5);
console.log('Pavement fill, reopen, tape opt-out and switching to gravel passed.');

const shown=()=>['chooseForest','choosePavement','chooseDesert'].filter(id=>!el(id).hidden);
ui.configure(gravelOnly);
checkDraftSurface(gravelOnly,state.doc);
ui.render();
assert.deepEqual(shown(),['chooseForest','chooseDesert']);

assert.ok(el('choosePavement').disabled);
let gravelRequests=0;
const gravelRpc=ui.rpc;
ui.rpc=(...args)=>{gravelRequests++;return gravelRpc(...args);};
await el('choosePavement').onclick();

await ui.start('pavement');
assert.equal(gravelRequests,0);
assert.equal(Object.hasOwn(state.doc,'pavement'),false);

await el('chooseForest').onclick();
assert.ok(gravelRequests>0);
assert.equal(state.doc.road_texture_width_m,1.2);
for(const stage of [{},{forest_pavement_available:true}]){
 ui.configure(gravelOnly);
 ui.configure(stage);
 assert.deepEqual(shown(),['chooseForest','choosePavement','chooseDesert']);

}
console.log('Public gravel-only chooser, custom fill, draft protection and developer fallback passed.');

// Direct route setup skips the chooser, custom site review and build.
state.doc=structuredClone(fresh);
ui.simple=()=>true;
ui.sites={settings(){assert.fail('Unexpected custom site review')},move(){},render(){},finish(){}};
let previews=0;
ui.onReady=()=>previews++;
ui.rpc=async(method,params)=>{
 if(method==='greece_fill.start'){
  assert.equal(params.forest,returned===forest);
  assert.equal(params.imperial,false);
  return ready;
 }
 if(method==='greece_fill.page')return {total:2,placements:returned,next_offset:null};
};
for(const [choice,rows,preset] of [['forest',forest,'forest_360'],['desert',dry,'elatia_360']]){
 returned=rows;
 await ui.start(choice);
 assert.equal(el('ecosystemDialog').open,false);
 assert.deepEqual(state.doc.added,rows);
 assert.equal(state.doc.far_away.preset,preset);
}
assert.equal(previews,2);
state.doc=structuredClone(fresh);
assert.equal(ui.checkBuild(()=>resumes++),false);
await el('chooseDesert').onclick();
assert.equal(resumes,2);
assert.equal(previews,2);

assert.doesNotMatch(html,/id="autofillType"|id="ecosystemImperial"/);
const mixed={...woods,added:[...forest,...dry]};
state.doc=structuredClone(mixed);
assert.equal(ui.checkBuild(()=>assert.fail('Mixed build bypassed the chooser')),false);
assert.notEqual(el('ecosystemManual').textContent,'Build as is');
el('ecosystemManual').onclick();
assert.deepEqual(state.doc,mixed);
el('greeceFill').onclick();
assert.equal(el('ecosystemDialog').open,true);
el('ecosystemManual').onclick();

const store=new Map();
globalThis.localStorage={getItem:key=>store.get(key),setItem:(key,value)=>store.set(key,value)};
Object.assign(el('wildshiftSeed'),{value:'0',checkValidity:()=>true});
el('wildshift').checked=true;
el('wildshift').onchange();
const pageRpc=ui.rpc;
let trialCount=0;
ui.rpc=async(method,params)=>{
 if(method!=='greece_fill.start')return pageRpc(method,params);
 assert.equal(params.wildshift_seed,0);
 assert.deepEqual(params.wildshift_history,trialCount===1?['012345']:[]);
 trialCount++;
 return {...ready,summary:{wildshift:{seed:0,sequence:'012345',compared:0,repeats_m:[],cues_m:[]}}};
};
for(const choice of ['desert','desert','forest']){
 returned=choice==='forest'?forest:dry;
 await ui.start(choice);
 assert.match(el('wildshiftNote').textContent,/Wildshift trial · seed 0/);
}
assert.equal(trialCount,3);
el('wildshift').checked=false;
el('wildshift').onchange();
assert.equal(store.get('wildshift-enabled'),'off');
assert.equal(el('wildshiftSeed').disabled,true);
