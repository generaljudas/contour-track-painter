// Original 4.0 m hatchback to judge framing. Geometry in metres, +X forward, +Y right.
import {cross,delta,unit,shift} from './replay_math.js';

const palette={
 paint:[.96,.95,.90], orange:[1,.32,.057], green:[.035,.29,.23], glass:[.095,.17,.20],
 ink:[.045,.057,.065], rubber:[.085,.083,.082], lamp:[1.,.98,.76], red:[.84,.045,.02],
 steel:[.43,.48,.49], blue:[.23,.34,.39]
};
export const radius=.337;

function builder(){
 const parts=new Map();
 function face(colour,points,hint){
  const part=parts.get(colour)||{vertices:[],faces:[],tint:palette[colour]};
  parts.set(colour,part);
  const {vertices,faces}=part,base=vertices.length/8;
  let n=unit(cross(delta(points[1],points[0]),delta(points[2],points[0])));
  if(hint&&hint.some((v,i)=>v*n[i]<-.01))n=n.map(v=>-v);
  for(const p of points)vertices.push(...p,...n,0,0);
  for(let i=2;i<points.length;i++)faces.push(base,base+i-1,base+i);
 }
 function box(colour,x,y,z,w,d,h){
  const v=[];
  for(const k of [-1,1])for(const j of [-1,1])for(const i of [-1,1])v.push([x+i*w*.5,y+j*d*.5,z+k*h*.5]);
  for(const [a,b,c,d] of [[0,2,3,1],[4,5,7,6],[0,1,5,4],[1,3,7,5],[3,2,6,7],[2,0,4,6]]){
   face(colour,[v[a],v[b],v[c],v[d]]);
  }
 }
 return {parts,face,box};
}

export function body(){
 const {parts,face,box}=builder();
 // Seven cross sections. The lower skirts stop either side of each wheel arch.
 const stations=[
  [-1.96,.743,.821,.84],[-1.71,.84,.897,.966],[-.95,.84,.92,1.01],
  [.21,.83,.90,.993],[.91,.852,.884,.931],[1.64,.85,.78,.834],[1.991,.728,.664,.746]
 ];
 const hull=stations.map(([x,w,h,z])=>[
  [x,-w,.727],[x,-w,h],[x,-w*.82,z],[x,w*.82,z],[x,w,h],[x,w,.727]
 ]);
 for(let k=1;k<hull.length;k++){
  const a=hull[k-1],b=hull[k];
  for(let i=0;i+1<a.length;i++){
   const colour=k===hull.length-1&&i===2?'orange':'paint';
   face(colour,[a[i],b[i],b[i+1],a[i+1]],i<2?[0,-1,0]:i===2?[0,0,1]:[0,1,0]);
  }
 }
 face('orange',hull[0],[-1,0,0]);
 face('orange',hull.at(-1),[1,0,0]);
 box('ink',0,0,.493,3.80,1.30,.49);
 box('paint',0,0,.549,1.74,1.64,.45);
 for(const s of [-1,1]){
  // Projecting wheel arches, rocker panel, mud flaps and door graphics.
  box('ink',.01,s*.833,.30,1.745,.084,.13);
  box('orange',-.01,s*.85,.368,1.77,.051,.089);
  for(const x of [-1.24,1.24]){
   const ring=(a,r,y)=>[x+r*Math.cos(a),y*s,.337+r*Math.sin(a)];
   for(let j=0;j<20;j++){
    const a=Math.PI*j/20,b=Math.PI*(j+1)/20;
    face('ink',[ring(a,.369,.931),ring(a,.398,.929),ring(b,.398,.929),ring(b,.369,.931)],[0,s,0]);
    face('paint',[ring(a,.398,.928),ring(a,.428,.868),ring(b,.428,.868),ring(b,.398,.928)],[0,s,0]);
    face('paint',[ring(a,.428,.868),[x+.428*Math.cos(a),s*.83,.794],
     [x+.428*Math.cos(b),s*.83,.794],ring(b,.428,.868)],[0,s,0]);
   }
   box('ink',x-.389,s*.799,.236,.034,.234,.28);
  }
  const panel=(c,points)=>face(c,points.map(([x,z])=>[x,s*(.864+(.80-z)*.003),z]),[0,s,0]);
  panel('green',[[-.855,.735],[.17,.376],[.727,.376],[-.467,.855],[-.855,.855]]);
  panel('orange',[[-.785,.859],[.414,.391],[.625,.391],[-.55,.859]]);
  box('ink',.168,s*.872,.666,.506,.016,.379);
  box('paint',.168,s*.884,.655,.478,.013,.334);
  box('ink',.14,s*.895,.655,.075,.012,.248);
  box('ink',.209,s*.895,.744,.131,.012,.07);
  box('ink',-.44,s*.85,.842,.171,.035,.021);
  // Glass, pillars and mirror.
  const base=(x,h)=>[x,.795*s,h],top=(x,h)=>[x,.61*s,h];
  const rear=base(-1.77,.94),a=top(-1.235,1.408),b=top(.18,1.42),front=base(.904,.925);
  face('ink',[rear,front,b,a],[0,s,0]);
  face('glass',[[-1.674,s*.794,.981],[-.504,s*.794,.974],[-.506,s*.634,1.368],
                [-1.222,s*.634,1.36]],[0,s,0]);
  face('blue',[[-.424,s*.795,.971],[.786,s*.801,.954],[.144,s*.636,1.374],
               [-.424,s*.636,1.371]],[0,s,0]);
  box('ink',.617,s*.849,1.003,.12,.195,.043);
  box('orange',.63,s*.972,1.041,.154,.162,.093);
  box('glass',.55,s*.972,1.041,.008,.153,.081);
  box('ink',-1.621,s*.55,1.276,.094,.047,.27);
 }
 // Windscreen, rear screen, roof, scoop and rear wing.
 for(const [p,q,z,w,side] of [[.904,.18,.925,1.42,1],[-1.77,-1.235,.94,1.408,-1]]){
  face('glass',[[p,-.795,z],[p,.795,z],[q,.61,w],[q,-.61,w]],[side,0,0]);
 }
 face('paint',[[-1.27,-.626,1.414],[.212,-.626,1.43],[.212,.626,1.43],[-1.27,.626,1.414]],[0,0,1]);
 box('orange',-.52,0,1.429,1.411,.36,.019);
 box('paint',-.294,0,1.472,.38,.445,.068);
 box('ink',-.095,0,1.471,.023,.406,.055);
 box('ink',-1.69,0,1.409,.304,1.76,.051);
 for(const s of [-1,1])box('orange',-1.7,s*.87,1.41,.342,.03,.13);
 // Lamps and bumpers read from a long lens.
 for(const s of [-1,1]){
  box('paint',s*1.823,0,.539,.356,1.454,.456);
  box('ink',s*1.84,0,.29,.379,1.51,.091);
  box('ink',s*2.005,0,.525,.035,1.29,.262);
  box('steel',s*2.03,0,.49,.022,.425,.123);
  box('ink',s*2.022,0,.715,.03,1.315,.14);
  box('lamp',2.046,s*.492,.732,.035,.357,.094);
  box('lamp',2.037,s*.551,.511,.041,.096,.096);
  box('red',-2.048,s*.512,.746,.02,.36,.112);
  box('red',-2.023,s*.582,.382,.025,.13,.049);
  box('ink',1.185,s*.429,.914,.349,.168,.023);
 }
 box('green',-2.023,0,.606,.018,.764,.052);
 box('ink',-1.45,0,.276,.28,.24,.072);
 return parts;
}

export function wheel(){
 const {parts,face,box}=builder();
 const p=(a,r,y)=>[Math.cos(a)*r,y,Math.sin(a)*r];
 for(let i=0;i<24;i++){
  const a=i*Math.PI/12,b=(i+1)*Math.PI/12;
  face('rubber',[p(a,radius,-.098),p(b,radius,-.098),p(b,radius,.098),p(a,radius,.098)]);
  for(const s of [-1,1]){
   const ring=(colour,r,z,q,t)=>face(colour,[p(a,r,s*z),p(b,r,s*z),p(b,q,s*t),p(a,q,s*t)],[0,s,0]);
   ring('rubber',radius,.098,.307,.12);
   ring('ink',.307,.12,.23,.121);
   ring('steel',.23,.122,.214,.124);
   ring('ink',.214,.12,.01,.12);
   if(i%3===0)ring('paint',.217,.126,.047,.126);
  }
 }
 box('orange',0,0,0,.087,.265,.087);
 return parts;
}

export class FramingCar{
 constructor(renderer){
  const load=parts=>[...parts.values()].map(({vertices,faces,tint})=>{
   const g=renderer.geometry(new Float32Array(vertices),new Uint32Array(faces),0,[{count:faces.length}]);
   g.reference=true;g.tint=tint;return g;
  });
  this.shell=load(body());this.rolling=load(wheel());
  this.parts=[...this.shell,...this.rolling];
 }
 draw({point,forward,right,up,metres}){
  const hull=new Float32Array([...point,1,...forward,...right,...up,0]);
  for(const geo of this.shell)geo.upload(hull);
  const a=metres/radius,c=Math.cos(a),s=Math.sin(a),tires=[];
  const x=forward.map((v,i)=>c*v-s*up[i]),z=up.map((v,i)=>s*forward[i]+c*v);
  for(const axle of [-1.24,1.24])for(const side of [-.761,.761]){
   const pivot=shift(shift(shift(point,forward,axle),right,side),up,radius);
   tires.push(...pivot,1,...x,...right,...z,0);
  }
  const wheels=new Float32Array(tires);
  for(const geo of this.rolling)geo.upload(wheels);
  return this.parts;
 }
 dispose(){for(const g of this.parts)g.dispose()}
}
