import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {LandmarksUI,groupsFor,readSite} from './ui/landmarks_ui.js';
import {GreeceFillUI,applyGreeceFill,ecosystemWarning} from './ui/greece_fill_ui.js';

const html=await readFile(new URL('./ui/index.html', import.meta.url),'utf8');
class Control {
 constructor(){this.value='';this.open=false;this.hidden=false;}
 replaceChildren(...items){this.items=items;}
 append(control){control.parent=this;}
 addEventListener(name,func){this['listen'+name]=func;}
 focus(){this.focused=true;}
 reportValidity(){this.invalid=true;}
 showModal(){this.open=true;}
 close(){this.open=false;this.listenclose?.();}
}
const nodes=new Map([...html.matchAll(/\sid="([^"]+)"/g)].map(([,id])=>[id,new Control()]));
const get=id=>{assert(nodes.has(id),id);return nodes.get(id)};
globalThis.document={getElementById:get,createElement:()=>new Control()};
globalThis.Option=class {constructor(text,value){this.text=text;this.value=value;}};
globalThis.confirm=()=>true;
const control={asset:'manual',id:'hand',x:130,y:9,angle:3,scale:2.5,radius:1.1};
const state={doc:{stage:'lidar-000000000002',revision:'r',added:[control],road_texture_width_m:5.5},serial:3,loading:false};
const current=()=>state;
const station=x=>x;
let note='',applied=0,visits=[],calls=[],pending=null,reply,rows;
function propose(id,seed){
 const tag='welsh-forest-v2-site1-v'+seed.toString(16).padStart(8,'0')+'-';
 const sites=['cabin','field'].map((kind,i)=>({group:tag+kind+'-111111111111111'+i+'-',kind,
   side:i?1:-1,station_m:440+480*i,area_m2:i*525,pieces:1}));
 rows=sites.flatMap(s=>[0,1].map(n=>({id:s.group+n,asset:'piece',x:s.station_m+n,y:10,scale:1,angle:0,radius:1})));
 reply={id,status:'ready',stage:state.doc.stage,revision:'r',total:rows.length,
  summary:{landmarks:{settings:{mode:'varied',seed},sites,families:{cabin:1,field:1}}}};
 return reply;
}
const sites=new LandmarksUI({current,station,visit:(g,action)=>visits.push([g,action]),note:v=>note=v,redraw(){}});
const rpc=async(method,params)=>{
 calls.push([method,params]);
 if(method==='greece_fill.start')return propose('first',params.landmarks.seed);
 if(method==='greece_fill.remix')return pending??propose('second',params.landmarks.seed);
 if(method==='greece_fill.page')return {next_offset:null,placements:rows,total:rows.length};
 if(method==='greece_fill.close')return {closed:true};
 assert.fail(method);
};
const fill=new GreeceFillUI({sites,current,rpc,finishStroke(){},note:v=>note=v,
 apply:(rows,forest,preset,paved)=>{applied++;applyGreeceFill(state.doc,rows,forest,preset,paved);state.serial++;},
 onReady:()=>assert.fail('A review visit must not start a build.')});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
fill.render();
assert(!sites.settings());
fill.choose();
assert.equal(get('landmarkControls').parent,get('siteModalHost'));
get('siteMode').value='varied';get('siteMode').onchange();
get('siteSeed').value='-1';
await fill.start('forest');
assert.equal(calls.length,0);
assert.match(note,/seed/);
assert(get('siteSeed').invalid);
get('siteSeed').value='72';
const filters=['siteField','siteHay','siteYard','siteHome','siteWork'];
for(const k of filters)get(k).checked=false;
assert.throws(()=>sites.settings(true),/at least one/);
get('siteWork').checked=true;
assert.deepEqual(sites.settings(true).families,['timber']);
assert.deepEqual(sites.settings(false).families,['solar']);
get('siteMode').value='fields';get('siteMode').onchange();
assert.equal(get('siteFilter').hidden,true);
assert.equal(sites.settings(false).families,undefined);
get('siteMode').value='varied';get('siteMode').onchange();
for(const k of filters)get(k).checked=true;
const completed=fill.start('forest');
await tick();
assert.equal(get('landmarkControls').parent,get('siteSideHost'));
const request=calls[0][1];
assert.equal(request.road_texture_width_m,1.2);
assert(!('manual' in request));
assert.deepEqual(request.manual_items,[{asset:'manual',x:130,y:9,scale:2.5,radius:1.1}]);
assert.equal(applied,0);
assert(!get('siteReview').hidden);
const held=reply.summary.landmarks.sites[0].group;
const toggle=(index,on)=>{
 get('siteProposal').selectedIndex=index;
 get('siteProposal').onchange();
 get('sitePin').checked=on;
 get('sitePin').onchange();
};
toggle(0,true);
assert.equal(get('sitePinned').textContent,'1 kept');
toggle(1,true);
assert(get('remixSites').disabled);
toggle(1,false);
assert(!get('remixSites').disabled);
get('remixSites').onclick();
await tick();
assert.equal(calls[1][0],'greece_fill.remix');
assert.equal(calls[1][1].id,'first');
assert.deepEqual(calls[1][1].keep,[held]);
assert.notEqual(calls[1][1].landmarks.seed,72);
get('siteProposal').selectedIndex=1;get('acceptSites').onclick();
await completed;
assert.equal(applied,1);
assert.deepEqual(calls.slice(-2).map(([m,p])=>[m,p.id]),[['greece_fill.page','second'],['greece_fill.close','second']]);
assert.equal(visits[0][0].kind,'field');
assert.equal(state.doc.added[0],control);
assert.equal(ecosystemWarning(state.doc),'');
assert(!get('browseSites').hidden);
get('sitePrevious').onclick();assert.equal(visits.at(-1)[0].kind,'cabin');
get('siteNext').onclick();assert.equal(visits.at(-1)[0].kind,'field');
get('siteView').onclick();assert.equal(visits.at(-1)[1],'Driver');
assert(get('siteNav').hidden);
const saved=structuredClone(state.doc);
state.doc=structuredClone(saved);
state.doc.added.splice(1,1);
fill.render();
assert.deepEqual(sites.settings(),reply.summary.landmarks.settings);
const groups=groupsFor(state.doc.added,station);
assert.equal(groups[0].rows.length,1);
assert.equal(groups[1].rows.length,2);
assert(!readSite('hand-site1-v12345678-house-0123456789012345-0'));
for(const p of ['welsh-forest-v2-munster-','greece-soft-fill-v2-i-','greece-soft-fill-v2-s-'])
 assert.equal(readSite(p+'site1-qffffffff-hay-1010101010101010-1').seed,4294967295);
sites.browse();get('siteSelect').onclick();
assert.equal(visits.at(-1)[1],'Select');
assert.equal(visits.at(-1)[0].rows.length,1);
sites.browse();state.serial++;get('siteDriver').onclick();
assert.match(note,/changed/);
const started=fill.start('forest');await tick();fill.cancel();await started;
assert.equal(applied,1);
assert(get('siteReview').hidden);
assert.equal(calls.at(-1)[0],'greece_fill.close');
const stale=fill.start('forest');await tick();state.serial++;get('acceptSites').onclick();await stale;
assert.match(get('greeceFillProgress').textContent,/changed/);
fill.cancel();
assert.equal(applied,1);
let release;
pending=new Promise(ok=>release=ok);
const racing=fill.start('forest');await tick();get('remixSites').onclick();await tick();fill.cancel();
release(propose('late',42));await racing;
assert.equal(applied,1);
assert.deepEqual(calls.at(-1),['greece_fill.close',{id:'late'}]);
console.log('Landmark review, visit, selection, remix, stale response and late cancellation passed.');
