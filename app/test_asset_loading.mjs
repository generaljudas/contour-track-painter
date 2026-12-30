import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {assetIndex,findAssets,cardContent} from './ui/asset_finder.js';

class Element {
 constructor(tag){this.tag=tag;this.children=[];this.parent=null;}
 setAttribute(name,value){this[name]=value;}
 append(...children){for(const child of children){child.remove();child.parent=this;this.children.push(child);}}
 remove(){if(this.parent){this.parent.children.splice(this.parent.children.indexOf(this),1);this.parent=null;}}
 replaceWith(next){const parent=this.parent,index=parent.children.indexOf(this);this.parent=null;next.parent=parent;parent.children[index]=next;}
}
const source=await readFile(new URL('./ui/app.js',import.meta.url),'utf8');
const start=source.indexOf('function assetArt(a)');
const end=source.indexOf('\nlet ecosystemAssets=',start);
assert.ok(start>=0&&end>start);
const assetArt=vm.runInNewContext('('+source.slice(start,end)+')',{document:{createElement:tag=>new Element(tag)},encodeURIComponent});
const asset={name:'Tree',path:'/some asset'};
let shell=assetArt(asset),[image,spinner]=shell.children;
assert.equal(image.src,'/api/thumb?asset=%2Fsome%20asset');
assert.equal(spinner.className,'asset-loading');
image.onload();
assert.deepEqual(shell.children,[image]);

shell=assetArt(asset);[image,spinner]=shell.children;
const selected=new Element('div');selected.append(...shell.children.slice());
image.onerror();
assert.equal(selected.children.length,1);
assert.equal(selected.children[0].textContent,'Preview unavailable');
assert.equal(spinner.parent,null);
console.log('Asset previews show loading indicators and resolve on success or failure.');

// Exercise actual library rendering, refresh, history and out-of-order replies.
const elements=new Map(),requests=[],notices=[];
const el=id=>{
 if(!elements.has(id))elements.set(id,Object.assign(new Element('div'),{value:'',dataset:{},
  replaceChildren(fragment){this.children=fragment.children;}}));
 return elements.get(id);
};
const shrub='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03';
const spruce='/Game/Foliage/Trees/SpruceWales/SM_SpruceWales05';
const maple='/Game/Foliage/Trees/Blackmaple/SM_Blackmaple01';
const draft=(preset='elatia_360')=>({stage:'lidar-123456789abc',added:[],removed:[],far_away:{preset}});
const context={
 assetIndex,findAssets,cardContent,
 ctx:{assets:new Map([shrub,spruce,maple].map(path=>[path,{name:path,path}]))},
 doc:draft(),stage:{new_stage:true},chosen:null,selected:null,gesture:null,limit:36,
 history:[],future:[],live:false,selection:new Set(),groupPose:null,
 desk:{pinned:()=>false,results(){}},
 assistant:{trials:{active:false}},layersUI:{active:false,refresh(){}},workUI:null,
 syncFar(){},syncRoadWidth(){},syncLoadingPhoto(){},redraw(){},syncDressingPreview(){},
 $:el,serial:0,pendingChanges:false,note:text=>notices.push(text),
 matchesSizeFilter:()=>true,matchesTestingFilter:()=>true,fineDetailSize:()=>null,
 assetArt:()=>new Element('span'),pick:a=>{context.chosen=a;},
 document:{createElement:tag=>Object.assign(new Element(tag),{dataset:{},ownerDocument:context.document}),
           createDocumentFragment:()=>new Element('fragment')},
 rpc(method,params){
  assert.equal(method,'asset.ecosystem');
  return new Promise((resolve,reject)=>requests.push({params,resolve,reject}));
 }
};
const block=(start,end)=>source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start)));
vm.runInNewContext([
 block('function refresh(){','let loadingPhotoRequest='),
 block('function hist(undo)','function download('),
 block('let ecosystemAssets=','function pick(a)'),
].join('\n'),context);
const cards=()=>el('assetList').children.filter(c=>c.dataset?.path).map(c=>c.dataset.path);
const reply=async(request,path,label)=>{
 request.resolve({assets:[path],basis:label});
 await new Promise(resolve=>setImmediate(resolve));
};
el('collection').value='ecosystem';
context.simple=()=>true;
context.library();
assert.equal(requests.length,0);
context.simple=()=>false;
context.library();
context.library();
assert.equal(requests.length,1);
assert.equal(requests[0].params.style,'desert_gravel');
await reply(requests[0],shrub,'Greece');
assert.deepEqual(cards(),[shrub]);
assert.equal(context.chosen.path,shrub);

const before=context.snapshot();
context.doc.far_away={preset:'forest_360'};
context.record(before);
assert.equal(requests[1].params.style,'forest_gravel');
assert.deepEqual(cards(),[]);
const gravel=context.snapshot();
context.doc.pavement=true;
context.record(gravel);
assert.equal(requests[2].params.style,'forest_pavement');
context.hist(true);
context.hist(false);
assert.equal(requests[3].params.style,'forest_gravel');
assert.equal(requests[4].params.style,'forest_pavement');
await reply(requests[4],maple,'Munster');
await reply(requests[1],spruce,'Wales');
await reply(requests[2],shrub,'Stale pavement');
requests[3].reject(Error('stale gravel'));
await new Promise(resolve=>setImmediate(resolve));
assert.equal(el('alphaPalette').textContent,'Munster.');
assert.deepEqual(cards(),[maple]);
assert.equal(context.chosen.path,maple);
assert.equal(el('collection').value,'ecosystem');
assert.equal(notices.length,0);

// A different draft can have the same recipe while its predecessor is loading.
context.doc=draft('forest_360');
context.refresh();
assert.deepEqual(cards(),[]);
context.doc=draft('forest_360');
context.refresh();
await reply(requests[5],shrub,'Old draft');
assert.deepEqual(cards(),[]);
assert.equal(requests.length,7);
await reply(requests[6],spruce,'Wales');
assert.deepEqual(cards(),[spruce]);
assert.equal(context.chosen.path,spruce);

context.doc=draft('imperial_360');
context.refresh();
assert.equal(requests[7].params.style,'desert_gravel');
el('collection').value='local';
context.library();
requests[7].reject(Error('left collection'));
await new Promise(resolve=>setImmediate(resolve));
assert.equal(notices.length,0);
assert.equal(el('collection').value,'local');
assert.deepEqual(cards(),[shrub,spruce,maple]);
context.doc=draft('forest_360');
context.refresh();
assert.equal(requests.length,8);
el('collection').value='ecosystem';
context.library();
requests[8].reject(Error('missing installation'));
await new Promise(resolve=>setImmediate(resolve));
assert.equal(el('collection').value,'local');
assert.match(notices[0],/Forest Gravel/);

context.stage={new_stage:false};
context.doc={...draft(),stage:'ajo'};
el('collection').value='ecosystem';
context.library();
assert.equal(Object.keys(requests[9].params).length,0);
await reply(requests[9],shrub,'Legacy');
assert.deepEqual(cards(),[shrub]);
console.log('Ecosystem palettes follow drafts and history without accepting stale replies.');

// Inspecting another model or closing the window invalidates an older reply.
const detail=[],previewElements=new Map(),events={};
function inspector(id){
 if(!previewElements.has(id))previewElements.set(id,{
  parentElement:{},decode:async()=>{},addEventListener:(type,listener)=>{events[type]=listener;},showModal(){}
 });
 return previewElements.get(id);
}
const viewer={
 doc:{},libraryResults:[],libraryRevision:0,document:{},$:inspector,desk:{syncPreview(){}},encodeURIComponent,setTimeout,clearTimeout,
 json:url=>new Promise((resolve,reject)=>detail.push({url,resolve,reject}))
};
vm.runInNewContext(block('let previewAsset,previewTimer','function syncPalette()'),viewer);
viewer.openPreview({name:'First',path:'/first'});
viewer.openPreview({name:'Second',path:'/second'});
assert.match(detail[1].url,/detail=1&asset=%2Fsecond&angle=0/);
detail[1].resolve({mode:'partial',png:'second',preview_only:true});
await new Promise(resolve=>setImmediate(resolve));
detail[0].resolve({mode:'textured',png:'first'});
await new Promise(resolve=>setImmediate(resolve));
assert.equal(inspector('assetPreview').src,'data:image/png;base64,second');
assert.match(inspector('previewNote').textContent,/Grey parts/);
assert.match(inspector('previewNote').textContent,/Preview only/);
assert.equal(inspector('usePreview').disabled,true);
viewer.openPreview(asset);
detail[2].resolve({mode:'no-mesh',png:'third'});
await new Promise(resolve=>setImmediate(resolve));
assert.equal(inspector('previewAngle').parentElement.hidden,true);
assert.equal(inspector('usePreview').disabled,true);
viewer.openPreview(asset);
detail[3].resolve({mode:'edge-on',png:'rotate'});
await new Promise(resolve=>setImmediate(resolve));
assert.equal(inspector('previewAngle').parentElement.hidden,false);
viewer.openPreview({name:'Ground',group:'Terrain',path:'/tile'});
assert.equal(inspector('previewAngle').parentElement.hidden,true);
events.close();
detail[4].resolve({mode:'reference',png:'stale'});
await new Promise(resolve=>setImmediate(resolve));
assert.equal(inspector('assetPreview').src,'data:image/png;base64,rotate');
console.log('Inspector labels, rotation and late preview replies verified.');

viewer.openPreview(asset);
assert.equal(inspector('previewElevation').value,'standard');
inspector('previewElevation').value='top';
inspector('previewElevation').onchange();
assert.match(detail[6].url,/angle=0&elevation=top/);
detail[6].resolve({mode:'textured',png:'upper'});
detail[5].resolve({mode:'textured',png:'older'});
await new Promise(resolve=>setImmediate(resolve));
assert.equal(inspector('assetPreview').src,'data:image/png;base64,upper');
assert.equal(inspector('usePreview').disabled,false);

// Holding an arrow must not ask the thumbnail worker to render every model
// passed during the repeat. Moving past the end keeps the current result.
const lineup=['A','B','C','D'].map(name=>({asset:{name,path:'/'+name}}));
viewer.libraryResults=lineup;
viewer.openPreview(lineup[0].asset);
let deferred;
viewer.setTimeout=fn=>{deferred=fn;return 999};
const move=()=>events.keydown({target:{closest:()=>false},key:'ArrowRight',repeat:true,preventDefault(){}});
const queued=detail.length;
move();move();move();move();
assert.equal(inspector('previewPath').textContent,'/D');
assert.equal(inspector('previewNext').disabled,true);
assert.equal(inspector('usePreview').disabled,true);
assert.equal(detail.length,queued);
deferred();
assert.equal(detail.length,queued+1);
assert.match(detail.at(-1).url,/asset=%2FD&angle=0/);
detail.at(-1).resolve({mode:'textured',png:'last'});
detail[queued-1].resolve({mode:'textured',png:'obsolete'});
await new Promise(resolve=>setImmediate(resolve));
assert.equal(inspector('assetPreview').src,'data:image/png;base64,last');
