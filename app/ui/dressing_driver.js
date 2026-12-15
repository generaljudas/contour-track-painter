// Survey-scale reference figures. Only the game plays the crowd animations.
import {InstanceBatch} from './driver_distance.js';
import {poseOf} from './driver_math.js';

function figure(){
 const vertices=[],faces=[];
 function rings(rows){
  const sides=8;
  for(const [row,[height,width,depth,offset=0]] of rows.entries()){
   const base=vertices.length/8;
   for(let j=0;j<sides;j++){
    const angle=j*2*Math.PI/sides;
    vertices.push(depth*Math.cos(angle),offset+width*Math.sin(angle),height,0,0,0,0,0);
    if(row){
     const a=base+j,b=base+(j+1)%sides;
     faces.push(a-sides,b-sides,a,a,b-sides,b);
    }
   }
  }
 }
 for(const side of [-1,1]){
  rings([[0,.07,.12,side*.13],[.48,.074,.075,side*.11],[.94,.09,.11,side*.08]]);
  rings([[.79,.035,.04,side*.26],[1.15,.06,.065,side*.24],[1.44,.067,.085,side*.185]]);
 }
 rings([[.83,.16,.105],[1.1,.16,.11],[1.39,.21,.125],[1.47,.18,.09],
        [1.51,.065,.065],[1.55,.065,.075],[1.62,.098,.11],[1.73,.09,.095],[1.78,0,0]]);
 return {vertices,faces};
}

function box(width,depth,low,high){
 const vertices=[],faces=[];
 for(const z of [low,high])for(const x of [-width/2,width/2])for(const y of [-depth/2,depth/2]){
  vertices.push(x,y,z,0,0,0,0,0);
 }
 for(const [a,b,c,d] of [[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]]){
  faces.push(a,b,c,a,c,d);
 }
 return {vertices,faces};
}

export class DressingDriver{
 constructor(renderer){
  const person=figure();
  const model=({vertices,faces},tint)=>{
   const geo=renderer.geometry(new Float32Array(vertices),new Uint32Array(faces),0,[{count:faces.length}]);
   geo.tint=tint;
   geo.batch=new InstanceBatch();
   geo.reference=true;
   return geo;
  };
  this.meshes={
   people:model(person,[.13,.47,.79]),runners:model(person,[.66,.3,.73]),
   marshals:model(person,[1,.45,.09]),signs:model(box(.08,.85,.62,1.32),[1,.76,.15]),
   post:model(box(.045,.045,0,1.15),[.92,.91,.83]),tape:model(box(1,.024,-.045,.045),[.94,.17,.14])
  };
 }
 dispose(){for(const geo of Object.values(this.meshes))geo.dispose()}
 draw(layout,x,y,range){
  const near=([a,b])=>(a-x)**2+(b-y)**2<=range**2;
  const meshes=this.meshes;
  for(const geo of Object.values(meshes))geo.batch.reset();
  function add(geo,[x,y,z,heading=0]){
   const item={x,y,scale:1,angle:heading*Math.PI/180};
   geo.batch.add(item,poseOf(item,z,false),0,false);
  }
  for(const key of ['people','runners','marshals','signs']){
   for(const point of layout[key]){
    if(!near(point))continue;
    add(meshes[key],point);
    if(key==='signs')add(meshes.post,point);
   }
  }
  for(const [a,b] of layout.tape){
   if(!near(a)&&!near(b))continue;
   const dx=b[0]-a[0],dy=b[1]-a[1],dz=b[2]-a[2],length=Math.hypot(dx,dy);
   if(length<.001)continue;
   add(meshes.post,[a[0],a[1],a[2]-1.13]);
   add(meshes.post,[b[0],b[1],b[2]-1.13]);
   const at={x:(a[0]+b[0])/2,y:(a[1]+b[1])/2,scale:1};
   const pose=[(a[2]+b[2])/2,dx,dy,dz,-dy/length,dx/length,0,0,0,1];
   meshes.tape.batch.add(at,pose,0,false);
  }
  const visible=Object.values(meshes).filter(geo=>geo.batch.length);
  for(const geo of visible)geo.batch.upload(geo);
  return visible;
 }
}
