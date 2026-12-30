import assert from 'node:assert/strict';
import {Camera, hitSurface, paintedFaces, surfaceVertices, poseOf, parsePacket} from './ui/driver_math.js';
import {Driver} from './ui/driver.js';
import {DressingDriver} from './ui/dressing_driver.js';
import {PlacementIndex} from './ui/plan_cache.js';

const near=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-6,`${actual} != ${expected}`);
const camera=new Camera();
camera.reset({stage:{length:100},at:s=>[s,0,2]},50);
near(camera.eye[2],3.55);
assert.ok(camera.ray(700,200,800,400)[1]>0);
assert.ok(camera.ray(100,200,800,400)[1]<0);
camera.fly(0,1,0,5);
near(camera.eye[1],5);
camera.fly(0,0,-1,1);
near(camera.eye[2],2.55);
camera.turn(0,10000);
assert.ok(camera.pitch>-Math.PI/2);
camera.reset({stage:{length:100},at:s=>[0,s,0]},30);
assert.ok(camera.ray(700,200,800,400)[0]<0);

const survey={
 v:new Float32Array([0,0,0, 3,0,0, 0,3,0, 3,3,0, 0,0,1, 3,0,1, 0,3,1]),
 f:new Uint32Array([0,1,2, 2,1,3, 4,5,6]),
 tris:{query:()=>[0,3,6]}
};
assert.deepEqual(hitSurface(survey,[.5,.5,2],[0,0,-1]),[.5,.5,1]);
assert.equal(hitSurface(survey,[.5,.5,2],[0,0,1]),null);
assert.equal(hitSurface(survey,[.5,.5,2],[0,0,-1],.5),null);
assert.equal(hitSurface(survey,[4,4,2],[0,0,-1]),null);
const painted=paintedFaces(survey,[{asset:'old',x:1,y:1,radius:2},{asset:'new',x:2,y:2,radius:.4}]);
assert.deepEqual(painted.get('new'),[2,1,3]);
assert.deepEqual(painted.get('old'),[0,1,2,4,5,6]);
const vertices=surfaceVertices(survey.v,new Float32Array(21).fill(.75),survey.f);
assert.equal(vertices.length,49);
assert.deepEqual([...vertices.slice(4,10)],[.75,.75,.75,3,0,0]);
const sketchFrame=new Float32Array(28).fill(2.5);
const sketchVertices=surfaceVertices(survey.v,sketchFrame,survey.f);
assert.equal(sketchVertices.length,56);
assert.equal(sketchVertices[7],2.5);
assert.equal(sketchVertices[8],3);
// Custom painted patches must use the same vertex stride as the underlying verge.
const patchDriver={survey,camera,paint:[],ground:{buffer:{},sketchRoom:true},colour:()=>({}),
 renderer:{geometry:(_v,_f,_kind,_parts,buffer,sketchRoom)=>({buffer,sketchRoom})}};
Driver.prototype.materialPaint.call(patchDriver,
 {painted:()=>({query:()=>[0]})},
 {edits:false,doc:{added:[{asset:'dust',x:1,y:1,radius:2}]},assets:new Map([['dust',{group:'Terrain'}]])});
assert.deepEqual(patchDriver.paint,[patchDriver.ground]);
const pose=poseOf({angle:0},8,true);
near(pose[0],8);near(pose[1],0);near(pose[2],1);near(pose[4],-1);
assert.deepEqual(poseOf({angle:0},8,false).slice(0,3),[8,1,0]);

let released=0;
const dressing=new DressingDriver({geometry:(vertices,indices)=>{
 assert.ok(indices.every(i=>i<vertices.length/8));
 return {upload(data){this.data=Array.from(data)},dispose(){released++}};
}});
const preview={people:[[1,2,3,90],[400,0,0,0]],runners:[],marshals:[],signs:[],tape:[[[0,1,2],[3,5,3]]]};
const visible=dressing.draw(preview,0,0,50);
assert.ok(visible.every(geo=>geo.reference));
const {people,tape,post}=dressing.meshes;
assert.equal(people.data.length,14);
assert.deepEqual(people.data.slice(0,4),[1,2,3,1]);
near(people.data[4],0);near(people.data[5],1);
assert.deepEqual(tape.data.slice(0,7),[1.5,3,2.5,1,3,4,1]);
assert.equal(post.data.length,28);
assert.deepEqual(dressing.draw(preview,-100,0,50),[]);
dressing.dispose();
assert.equal(released,6);

const data=new ArrayBuffer(20);
new DataView(data).setUint32(0,8,true);
new Uint8Array(data,4,8).set(new TextEncoder().encode('{"n":1} '));
new Float32Array(data,12,1)[0]=2.25;
new Uint32Array(data,16,1)[0]=91;
const packed=parsePacket(data);
assert.equal(packed.info.n,1);
near(packed.floats(1)[0],2.25);
assert.equal(packed.indices(1)[0],91);

// An appended item, undo and a same-size replacement must invalidate the query.
const driver=Object.create(Driver.prototype);
const index=rows=>new PlacementIndex(rows,()=>1);
let current=index([{x:1,y:1},{x:800,y:500}]);
const view={painted:()=>current};
const first=driver.nearby(view,{},0,0);
assert.deepEqual(first,[0]);
assert.equal(driver.nearby(view,{},2,2),first);
current.placements.push({x:4,y:1});current.extend();
assert.deepEqual(driver.nearby(view,{},0,0),[0,2]);
current=index([{x:900,y:500},{x:0,y:0},{x:800,y:500}]);
assert.deepEqual(driver.nearby(view,{},0,0),[1]);
// Moving to a different part of the route should release distant models while
// preserving shared materials, ground paint and everything in the current frame.
const discarded=[],freed=[];
const shared={gpu:1},unused={gpu:2},paint={gpu:3};
Object.assign(driver,{
 tick:9,busy:0,models:new Map(),textures:new Map([['shared',shared],['unused',unused],['soil',paint]]),
 paint:[{parts:[{texture:paint}]}],renderer:{gl:{deleteTexture:t=>freed.push(t)}}
});
for(let i=0;i<58;i++)driver.models.set(i,{
 used:i<44?9:2,geo:{parts:[{texture:i===57?unused:shared}],dispose:()=>discarded.push(i)}
});
driver.trimCache();
assert.equal(driver.models.size,44);
assert.equal(discarded.length,14);
assert.deepEqual(freed,[2]);
assert.ok(driver.textures.has('shared')&&driver.textures.has('soil'));
console.log('Driver camera, handedness, ray depth, materials, poses, placement updates and cache eviction passed.');
