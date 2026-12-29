// An isolated, read-only camera monitor. Never borrow an active brush, selection or placement.
import {Driver} from './driver.js';
import {DressingDriver} from './dressing_driver.js';
import {FramingCar} from './replay_car.js';
import {poseFor,visible} from './replay_math.js';
import {parsePacket} from './driver_math.js';

export async function readPacket(url,signal){
 const response=await fetch(url,{signal});
 if(!response.ok)throw Error((await response.json()).error||'Could not read this build');
 return parsePacket(await response.arrayBuffer());
}

export class ReplayDriver extends Driver{
 resetScene(){
  this.clearShot();
  this.vehicle?.dispose();
  this.vehicle=null;
  super.resetScene();
 }
 clearShot(){
  for(const wire of this.lines||[])wire.dispose();
  this.lines=[];
  this.parts=[];
  this.actors=null;
  this.shot=null;
 }
 use(packet,shot,token){
  const {info,floats,indices}=packet;
  if(info.plan_id!==token||info.shot!==shot.number)throw Error('The recorded camera changed. Reopen its build.');
  this.clearShot();
  this.tick=(this.tick||0)+1;
  const [x,y]=shot.eye_m;
  for(const part of info.parts){
   const data=floats(part.count*14);
   const asset={...part,name:part.path.split('/').pop()};
   const entry=this.model(asset);
   const distance=new Float32Array(part.count);
   for(let i=0;i<part.count;i++){
    const j=i*14;
    distance[i]=Math.max(.1,Math.hypot(data[j]-x,data[j+1]-y));
   }
   this.parts.push({asset,entry,data,distance});
  }
  for(const wire of info.wires){
   const g=this.renderer.geometry(floats(wire.vertices*8),indices(wire.indices),0,[{count:wire.indices}]);
   g.reference=true;
   g.tint=[.14,.117,.119];
   g.upload(new Float32Array([0,0,0,1,1,0,0,0,1,0,0,0,1,0]));
   this.lines.push(g);
  }
  if(info.dressing){
   this.dressing??=new DressingDriver(this.renderer);
   this.actors=this.dressing.draw(info.dressing,x,y,360);
  }
  this.shot=shot;
 }
 scenery(camera,car){
  const objects=[];
  let count=0, atlas=false,building=false;
  const pixels=this.canvas.width*.5/camera.tx;
  // Test bounds in the live frustum. Keep full detail in front of the car
  // where a billboard could turn a small branch into a solid screen.
  const [x,y,z]=camera.eye;
  const targetDistance=Math.hypot(car.point[0]-x,car.point[1]-y,car.point[2]-z);
  for(const part of this.parts){
   const {data,distance,asset,entry}=part;
   entry.used=this.tick;
   const mesh=entry.geo;
   if(!mesh)continue;
   const waiting=entry.info.parts.some(p=>p.texture&&!p.texture.gpu&&!p.texture.failed);
   if(mesh.green&&waiting)continue;
   const [cx,cy,cz,radius]=mesh.bounds;
   const grass=asset.group==='Grass';
   let close=0,distant=0,shadows=0;
   part.near??=new Float32Array(data.length);
   part.far??=new Float32Array(data.length);
   for(let i=0;i<distance.length;i++){
    const j=i*14,scale=data[j+3],r=radius*scale,d=distance[i];
    const a=data[j]+scale*(cx*data[j+4]+cy*data[j+7]+cz*data[j+10]);
    const b=data[j+1]+scale*(cx*data[j+5]+cy*data[j+8]+cz*data[j+11]);
    const h=data[j+2]+scale*(cx*data[j+6]+cy*data[j+9]+cz*data[j+12]);
    const shadow=(a-car.point[0])**2+(b-car.point[1])**2<(r+28)**2;
    if(!shadow&&!visible(camera,a,b,h,r))continue;
    const size=2*r*pixels/d;
    const background=d>targetDistance+r+4.;
    if(!shadow&&background&&size<(grass?4:1.5))continue;
    const lod=!shadow&&background&&mesh.triangles>12&&d>Math.max(42,r*10)&&size<120&&
     (mesh.green||asset.group==='Rocks')&&!waiting;
    if(lod&&entry.far===undefined){
     if(!atlas){entry.far=this.renderer.makeDistant(mesh);atlas=true}
     else {building=true;continue}
    }
    if(lod&&entry.far){
     part.far.set(data.subarray(j,j+14),distant);distant+=14;
    }else{
     part.near.set(data.subarray(j,j+14),close);close+=14;
     if(shadow)shadows=close/14;
    }
   }
   if(close){
    mesh.upload(part.near.subarray(0,close));
    mesh.shadowCount=shadows;
    objects.push(mesh);
   }
   if(distant){
    entry.far.upload(part.far.subarray(0,distant));
    objects.push(entry.far);
   }
   count+=(close+distant)/14;
  }
  if(building)this.redraw();
  this.loadingAtlas=building;
  this.visible=count;
  return objects;
 }
 paintFrame(info,path,at,lane,carVisible,peopleVisible){
  if(!this.shot||!this.ready)return;
  const {width,height}=this.canvas;
  const {car,camera,lens}=poseFor(info,path,this.shot,at,lane,this.hitMesh,width/height);
  const objects=this.scenery(camera,car);
  objects.push(...this.lines);
  if(peopleVisible&&this.actors)objects.push(...this.actors);
  if(carVisible){
   this.vehicle??=new FramingCar(this.renderer);
   objects.push(...this.vehicle.draw(car));
  }
  const ground=[this.road,this.ground];
  if(this.surround)ground.push(this.surround);
  this.renderer.render({camera,ground,objects,focus:[],selected:0,gravel:this.gravel.gpu,
   width:info.surface.road_texture_width_m,pavement:this.pavement,continuous:this.greece,
   shadowTarget:car.point,brush:null,eraser:false});
  this.trimCache();
  return {lens,visible:this.visible,pending:this.busy+this.queue.length+Number(this.loadingHorizon)+Number(this.loadingAtlas),
   warnings:[...this.warnings]};
 }
}
