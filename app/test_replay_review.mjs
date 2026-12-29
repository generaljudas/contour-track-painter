import assert from 'node:assert/strict';
import {atShot,focal,centre,carPose,viewCamera,poseFor,visible,warnings,savedCues,cues} from './ui/replay_math.js';
import {body,wheel,radius,FramingCar} from './ui/replay_car.js';
import {ReplayDriver} from './ui/replay_driver.js';

const path=new Float32Array([0,0,0,0,100,100,0,0,200,100,100,0]);
const a={number:1,eye_m:[50,5,3],keys_m:[0,25,50,75,100],lens_mm:[90,45,12,60,80],
 start_m:0,end_m:100,pass_m:50,review_m:[[0,0],[10,14]]};
const b={...a,number:2,start_m:100,end_m:200,pass_m:150,keys_m:a.keys_m.map(x=>x+100),
 lens_mm:[95,55,15,40,78],review_m:[],terrain:1};
const info={id:'example',name:'Ride',shots:[a,b],sensor_width_mm:23.76,target_height_m:.85,
 length_m:200,coverage:{state:'measured'},surface:{},site_check:'projection'};
assert.equal(atShot(info.shots,100),b);
assert.equal(atShot(info.shots,200),b);
assert.equal(atShot(info.shots,99.999),a);
assert.equal(focal(a,100),80);assert.equal(focal(b,100),95);
assert.equal(focal(a,62.5),36);
assert.equal(focal(a,0),90);
assert.deepEqual(centre(path,105.5),[100,5.5,0]);
assert.deepEqual(centre(path,-10),[0,0,0]);assert.deepEqual(centre(path,215),[100,100,0]);
const v=viewCamera([0,0,0],[20,0,0],20,24,16/9);
assert.equal(v.tx,.6);assert.equal(v.ty,.3375);
assert(visible(v,5,2,0,.01));assert(!visible(v,5,2,2,.01));
assert(visible(v,5,2,2,1));assert(!visible(v,-5,0,0,.5));
const off=poseFor(info,path,a,50,.55);
assert.deepEqual(off.car.point,[50,.55,0]);assert.equal(off.lens,12);
assert(off.camera.forward[1]<0&&off.camera.forward[2]<0);
assert.deepEqual(carPose(path,200,.5).point,[99.5,100,0]);
const plane={v:[0,-4,-.4,100,-4,-.4,100,4,.4,0,4,.4],f:[0,1,2,0,2,3],tris:{query:()=>[0,3]}};
const banked=carPose(path,50,.5,plane);
assert(Math.abs(banked.point[2]-.05)<1e-5);
assert(banked.right[2]>.09&&banked.up[1]<-.09);
assert(Math.abs(banked.up[2]**2+banked.up[1]**2-1)<1e-6);
const far={...plane,v:plane.v.map((z,i)=>i%3===2?z+5:z)};
assert.deepEqual(carPose(path,50,0,far).point,[50,0,0]);

assert.deepEqual(warnings(info).map(m=>[m.number,m.at,m.kind]),[[1,0,'Scenery'],[1,12,'Scenery'],[2,150,'Terrain']]);
const stars=savedCues(info,[[99,23],[1,-1],null,[1,20],[2,1000],[2,NaN],['2',125]]);
assert.deepEqual([...stars],[[1,20]]);
assert.equal(savedCues(info,{}).size,0);
const data=cues(info,[a,b],stars,()=> 'Bend',()=>165);
assert.deepEqual(data.shots.map(s=>[s.cue_m,s.starred]),[[20,true],[165,false]]);
assert.equal(cues(info,[b],stars,()=>'',()=>null).shots[0].cue_m,150);
assert.equal(data.site_check,'projection');
assert.equal(data.format,'contour-replay-cues/1');

for(const model of [body(),wheel()]){
 assert(model.size>=4);
 for(const {vertices,faces,tint} of model.values()){
  assert.equal(vertices.length%8,0);assert.equal(faces.length%3,0);
  assert(faces.every(i=>Number.isInteger(i)&&i>=0&&i<vertices.length/8));
  assert(vertices.every(Number.isFinite));assert(tint?.length===3);
  for(let i=0;i<vertices.length;i+=8)assert(Math.abs(Math.hypot(...vertices.slice(i+3,i+6))-1)<1e-5);
 }
}
const car=new FramingCar({geometry(){return {upload(data){this.data=data},dispose(){this.released=true}}}});
car.draw(carPose(path,0));
const tires=car.rolling[0].data;
assert.equal(tires.length,4*14);
assert(Math.abs(tires[2]-radius)<1e-5);
assert(Math.abs(tires[0]+1.24)<1e-6);assert(Math.abs(tires[28]-1.24)<1e-6);
assert(tires[1]<0&&tires[15]>0);
car.draw(carPose(path,Math.PI*radius*.5));
assert(Math.abs(car.rolling[0].data[6]+1)<1e-5);
car.dispose();assert(car.parts.every(g=>g.released));
const apply=ReplayDriver.prototype.use;
for(const meta of [{shot:1,plan_id:'stale'},{shot:2,plan_id:'expected'}])
 assert.throws(()=>apply.call({},{info:meta},a,'expected'),/camera changed/);
console.log('Replay framing, cut boundaries, contact, saved cues, car and shot identity passed.');
