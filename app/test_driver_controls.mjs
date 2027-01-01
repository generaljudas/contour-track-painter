import assert from 'node:assert/strict';
import {readTransform,changeTransform,stepTransform,dragTransform,nudge,samePoint,selectionPose,transformSelection} from './ui/driver_controls.js';
import {Distance,distanceFor,SceneryCells,InstanceBatch,modelBounds} from './ui/driver_distance.js';
import {PlacementIndex} from './ui/plan_cache.js';
import {nearestPick} from './ui/driver_gl.js';
import {Camera} from './ui/driver_math.js';
import {Driver} from './ui/driver.js';

// Switching styles on one survey must request a distinct forest surround.
{
 const saved=globalThis.fetch, urls=[];
 globalThis.fetch=async url=>{urls.push(new URL(url,'http://localhost')); return {ok:false,json:async()=>({error:'test'})}};
 const driver=Object.assign(Object.create(Driver.prototype),{
  generation:1,survey:{stage:{key:'same',revision:'same'}},forest:true,pavement:true,
  warnings:new Set(),redraw:()=>{}
 });
 const doc={far_away:{preset:'forest_360'},added:[]};
 driver.horizon(doc);
 driver.pavement=false;
 driver.horizon(doc);
 await new Promise(resolve=>setImmediate(resolve));
 assert.deepEqual(urls.map(url=>url.searchParams.get('pavement')),['1','0']);
 assert.deepEqual(urls.map(url=>url.searchParams.get('forest')),['1','1']);
 globalThis.fetch=saved;
}

const near=(value,expected)=>assert.ok(Math.abs(value-expected)<1e-8,`${value} expected ${expected}`);
const item=Object.freeze({id:'a',asset:'rail',angle:-Math.PI/2,scale:1.1234567,x:12,y:3,radius:9});
assert.deepEqual(readTransform(item),{angle:270,scale:112.35});
assert.deepEqual(changeTransform(item,'angle',-450),{...item,angle:3*Math.PI/2});
assert.equal(stepTransform(item,'angle',90).angle,0);
assert.equal(changeTransform(item,'scale',-1).scale,.05);
assert.equal(changeTransform(item,'scale',1100).scale,10);
assert.equal(changeTransform(item,'scale',NaN),item);
assert.deepEqual(changeTransform(item,'scale',100),{...item,scale:1});
assert.equal(readTransform(dragTransform(item,'angle',190,10)).angle,5);
assert.equal(dragTransform({...item,scale:1},'scale',90,-130).scale,2);
assert.equal(dragTransform({...item,scale:1},'scale',0,130).scale,.5);
assert.ok(samePoint(item,{...item,angle:item.angle+2*Math.PI}));
assert.ok(!samePoint(item,stepTransform(item,'angle',1)));
assert.ok(!samePoint(item,{...item,asset:'tree'}));
near(nudge(item,0,'arrowright',false).y,3.1);
near(nudge(item,Math.PI/2,'arrowup',true).y,3.01);
near(nudge(item,Math.PI/2,'arrowleft',true).x,12.01);

const cam=Object.assign(new Camera(),{eye:[8,9,32],yaw:.85,pitch:-.33});
const point=cam.ray(724,423,1280,720).map((v,i)=>cam.eye[i]+v*80);
const [x,y]=cam.project(point,1280,720);
near(x,724);near(y,423);
assert.equal(cam.project(cam.eye,1280,720),null);

// Visible pixels only. Include a thin rail, an adjacent object, a preview,
// and a clipped corner where the pointer is no longer centred in the patch.
const bytes=new Uint8Array(5*5*4);
const pixel=(x,y,value)=>bytes.set([value&255,value>>8&255,value>>16&255,255],4*(x+5*y));
pixel(0,0,5);
assert.equal(nearestPick(bytes,5,2,2,2),0);
pixel(1,2,0x10308);pixel(2,2,0xfffffe);
assert.equal(nearestPick(bytes,5,2,2,2),0x10308);
pixel(2,2,91);
assert.equal(nearestPick(bytes,5,2,2,2),91);
assert.equal(nearestPick(bytes,5,0,0,2),5);

const distance=new Distance();
let time=1000;
function frames(dt,loading=false){
 for(let i=0;i<20;i++)distance.sample(time+=dt,loading);
}
distance.sample(time,false);
frames(40,true);frames(300);
assert.equal(distance.factor,1);
frames(37);assert.equal(distance.factor,.75);
frames(25);assert.equal(distance.factor,.75);
frames(16);assert.equal(distance.factor,1);
distance.set('near');frames(8);assert.equal(distance.factor,0);
distance.set('max');frames(55);assert.equal(distance.factor,1);
assert.equal(distanceFor('Trees',0),155);
assert.equal(distanceFor('Trees',1),1800);
assert.equal(distanceFor('Structures',1),3000);

const catalog=new Map([['rail','Fences'],['tree','Trees'],['blade','Grass'],['hall','Structures'],['sand','Terrain']]
 .map(([path,group])=>[path,{path,group}]));
const place=(id,asset,x)=>({...item,id,asset,x});
const index=new PlacementIndex([item,place('b','blade',550),place('c','tree',550),
 place('d','hall',2700),place('e','sand',12),place('f','tree',3300)],p=>p.scale);
const cells=new SceneryCells();
const query=f=>cells.query(index,catalog,0,0,f);
assert.deepEqual(query(1),[0,2,3]);
assert.deepEqual(query(0),[0]);
function update(i,changes){
 const next=index.placements.slice();
 next[i]={...next[i],...changes};
 return index.transform(next,i);
}
assert.equal(update(0,{asset:'hall'}),false);
assert.equal(update(0,{angle:.23,scale:6}),true);
assert.equal(index.margin,6);
assert.equal(update(0,{x:550}),true);
assert.equal(update(2,{x:13}),true);
assert.deepEqual(query(1),[2,0,3]);
assert.deepEqual(index.query(549,2,551,4),[0,1]);
assert.equal(update(0,{x:-8,y:-70}),true);
assert.deepEqual(index.query(-9,-71,-7,-69),[0]);
assert.deepEqual(query(0),[2,0]);

const bounds=modelBounds([0,1,2,0,0,1,0,0, 4,5,6,0,0,1,1,1]);
assert.deepEqual(bounds.slice(0,3),[2,3,4]);
near(bounds[3],Math.sqrt(12)*1.05);
const instances=new InstanceBatch();
const mesh={upload(data){this.values=data.slice()},triangles:14,bounds,parts:[]};
const pose=[37,1,0,0,0,1,0,0,0,1];
for(let i=0;i<138;i++)instances.add(item,pose,i);
instances.upload(mesh);
assert.equal(mesh.values.length,138*14);
assert.equal(mesh.values[137*14+13],137);
assert.equal(mesh.values[2],37);
instances.reset();instances.add(item,pose,77);instances.upload(mesh);
assert.equal(mesh.values.length,14);
assert.equal(mesh.values[13],77);

// Select the second of two copies. During a drag the original must disappear,
// and only the replacement may occupy the first (outlined) instance slot.
const canvas={width:1280,height:720,addEventListener(){}};
const driver=new Driver(canvas,()=>{},()=>{},assert.fail);
driver.resetScene();
Object.assign(driver.camera,{eye:[0,0,1],yaw:0,pitch:0});
const survey={height:()=>0};
Object.assign(driver,{survey,ground:{},gravel:{},renderer:{render(){}},greece:false});
driver.models.set('rail',{geo:mesh,info:{parts:[]}});
const other=place('other','rail',14);
const rows=[other,item];
const state={doc:{added:rows},edits:true,assets:catalog};
const spatial=new PlacementIndex(rows,()=>1);
const view={canvas,w:1280,h:720,survey,painted:()=>spatial};
driver.draw(view,state,item,0,null);
assert.deepEqual(driver.frame.focus,[mesh]);
assert.equal(mesh.focusCount,1);
assert.equal(driver.items[driver.frame.selected],item);
assert.equal(mesh.values[0],item.x);
assert.equal(mesh.values[14],other.x);
assert.equal(mesh.values[13],-4);
assert.equal(mesh.values[27],2);
// Hidden scenery includes course markers and dressing, even with a preview.
driver.draw(view,{...state,edits:false,dressing:{course:[{}]}},item,0,{item,asset:catalog.get('rail')});
assert.deepEqual(driver.frame.objects,[]);
assert.deepEqual(driver.frame.focus,[]);
assert.deepEqual(driver.items,[null]);
for(const [valid,id] of [[true,-3],[false,-2]]){
 const preview={valid,hit:[23,3,0],item:{...item,x:23},asset:catalog.get('rail')};
 driver.draw(view,state,item,0,preview);
 assert.equal(driver.frame.selected,id);
 assert.equal(mesh.values[13],id);
 assert.equal(mesh.values[0],23);
 assert.equal(mesh.values.length,28);
 assert.deepEqual(driver.items,[null,other]);
}
driver.draw(view,state,null,0,{valid:true,hit:[18,3,0],item:{...item,x:18},asset:catalog.get('rail')});
assert.equal(driver.frame.selected,-1);
assert.equal(mesh.values.length,42);
driver.distance.set('near');
const far=place('far','rail',1000);
driver.draw(view,state,far,0,null);
assert.equal(driver.items[driver.frame.selected],far);
assert.equal(mesh.values[0],1000);

// Mixed sizes and orientations survive a common pivot rotation and resize.
const group=[{...item,x:4,y:8,scale:.5,angle:.2}, {...other,x:8,y:8,scale:2,angle:1.2}];
const pivot=selectionPose(group);
assert.equal(selectionPose([]),null);
assert.deepEqual(pivot,{x:6,y:8,angle:0,scale:1});
const turn={...pivot,angle:Math.PI/2,scale:2};
const rotated=transformSelection(group,pivot,turn);
near(rotated[0].x,6);near(rotated[0].y,4);
near(rotated[1].x,6);near(rotated[1].y,12);
near(rotated[0].scale,1);near(rotated[1].scale,4);
near(rotated[0].angle,.2+Math.PI/2);
assert.equal(rotated[0].id,group[0].id);
const restored=transformSelection(rotated,turn,pivot);
for(let i=0;i<2;i++)for(const field of ['x','y','angle','scale'])near(restored[i][field],group[i][field]);
const single=transformSelection([item],item,{...item,x:13});
assert.deepEqual(single,[{...item,x:13}]);

// Two selected copies precede the third, untouched copy in the same draw.
const third=place('third','rail',17);
rows.push(third);spatial.extend();
const multi=new Set([other,item]);
driver.draw(view,state,multi,0,null);
assert.equal(mesh.focusCount,2);
assert.equal(mesh.values.length,42);
assert.deepEqual([...mesh.values].filter((_,i)=>i%14===13),[-4,-5,3]);
assert.deepEqual(driver.items,[null,other,item,third]);
driver.draw(view,state,multi,0,{items:rotated,hit:[6,8,0],valid:true});
assert.equal(mesh.focusCount,2);
assert.deepEqual([...mesh.values].filter((_,i)=>i%14===13),[-3,-3,1]);
assert.deepEqual(driver.items,[null,third]);
assert.equal(mesh.values[2],0); // Every ghost uses its own surveyed height.
driver.draw(view,state,multi,0,{items:rotated,hit:[6,8,0],valid:false});
assert.deepEqual([...mesh.values].filter((_,i)=>i%14===13),[-2,-2,1]);

// Updating several rows must reindex each from its previous coordinates.
const many=new PlacementIndex(group,()=>1);
const moved=group.map(p=>({...p,x:p.x+200}));
for(let i=0;i<moved.length;i++)assert.ok(many.transform(moved,i,group[i]));
assert.deepEqual(many.query(0,0,30,30),[]);
assert.deepEqual(many.query(200,0,230,30),[0,1]);
console.log('Driver transforms, picking, drag pivots, highlights, distance, cell changes and batches passed.');

// The outer layer has preview transforms only and never becomes a selectable draft row.
{
 const saved=globalThis.fetch;
 const stage={key:'lidar-example',revision:'r'};
 const driver=Object.assign(Object.create(Driver.prototype),{survey:{stage},imperial:true,greece:true,
  warnings:new Set(),apronRequest:0,poses:new WeakMap(),redraw(){}});
 let calls=0;
 const plant={id:'dune-edge-v2-a',x:2,y:-2};
 let options;
 globalThis.fetch=async (url,request)=>{
  assert.match(url,/driver\/habitat/);
  options=request;
  calls++;
  return {ok:true,json:async()=>[{placement:plant,position:[2,-2,1],axes:[[1,0,0],[0,1,0],[0,0,1]]}]};
 };
 const legacy={added:[{id:'greece-soft-fill-001'}]};
 const modern={added:[{id:'greece-soft-fill-v2-i-a'}]};
 driver.apronFor(legacy);
 assert.equal(calls,0);
 driver.apronFor(modern);
 driver.apronFor(legacy);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(driver.apron,null);
 driver.apronFor(modern);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(driver.apron.get('0,-1')[0],plant);
 assert.equal(driver.poses.get(plant)[0],1);
 assert.equal(modern.added.length,1);
 assert.equal(options,undefined);
 const shed={id:'greece-soft-fill-v2-i-site1-v00000002-farm-0000000000000123-0',asset:'/Game/Props/Shed',x:20,y:15};
 const mixed={added:[...modern.added,shed,{...shed,id:'manual-site1-1'}, {...shed,asset:'/Game/Foliage/Grass'}]};
 driver.apronFor(mixed);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(options.method,'POST');
 assert.deepEqual(JSON.parse(options.body),[shed]);
 driver.apronFor({added:mixed.added.slice()});
 assert.equal(calls,3);
 driver.apronFor(modern);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(calls,4);
 assert.equal(options,undefined);
 driver.imperial=false;
 driver.apronFor(modern);
 assert.equal(driver.apron,null);
 globalThis.fetch=saved;
}
