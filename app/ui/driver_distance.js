// Viewing ranges in survey metres. Distant grass and debris also have a
// projected size cutoff. The active selection bypasses these limits.
const ranges={
 Grass:[38,170],Rocks:[48,210],Bushes:[88,1100],Trees:[155,1800],
 Fences:[125,750],Structures:[195,3000],Props:[130,600],Spectators:[130,420]
};
export function distanceFor(group,factor) {
 const [near,far]=ranges[group]||ranges.Props;
 return near+(far-near)*factor;
}

export class Distance {
 constructor(){this.mode='auto';this.factor=1;this.reset()}
 reset(){this.last=0;this.samples=[]}
 set(mode){
  this.mode=mode;
  this.factor=mode==='near'?0:1;
  this.reset();
 }
 sample(time,loading){
  if(this.mode!=='auto')return;
  const delta=time-this.last;
  this.last=time;
  // Ignore idle gaps, first loads and isolated spikes. Hysteresis keeps a
  // demanding view from constantly changing the range at the threshold.
  if(loading||delta>180||delta<4){this.samples=[];return}
  this.samples.push(delta);
  if(this.samples.length<20)return;
  const median=this.samples.sort((a,b)=>a-b)[10];
  this.samples=[];
  if(median>30)this.factor=Math.max(.25,this.factor-.25);
  else if(median<19)this.factor=Math.min(1,this.factor+.25);
 }
}

// Bucket each 32 m Plan cell only on first use. There can be a million
// grass marks in a project. Distant cells only need their larger objects.
export class SceneryCells {
 constructor(){this.splits=new WeakMap()}
 split(bin,placements,assets){
  let entry=this.splits.get(bin);
  if(entry?.count===bin.length)return entry.groups;
  const groups=new Map();
  for(const i of bin){
   const group=assets?.get(placements[i].asset)?.group||'Props';
   if(group==='Terrain')continue;
   if(!groups.has(group))groups.set(group,[]);
   groups.get(group).push(i);
  }
  this.splits.set(bin,{count:bin.length,groups});
  return groups;
 }
 query(index,assets,col,row,factor){
  const cells=[],edge=Math.ceil(distanceFor('Structures',factor)/32)+1;
  // Iterate occupied cells, not every square of a mostly empty 6 km box.
  for(const [cx,column] of index.bins){
   if(Math.abs(cx-col)>edge)continue;
   for(const [cy,bin] of column){
    if(Math.abs(cy-row)>edge)continue;
    const dist=32*Math.hypot(Math.max(0,Math.abs(col-cx)-1),Math.max(0,Math.abs(row-cy)-1));
    if(dist<=distanceFor('Structures',factor))cells.push({dist,bin});
   }
  }
  cells.sort((a,b)=>a.dist-b.dist);
  const ids=[];
  for(const {dist,bin} of cells){
   for(const [group,rows] of this.split(bin,index.placements,assets)){
    if(dist<=distanceFor(group,factor))for(const i of rows)ids.push(i);
   }
  }
  return ids;
 }
}

// Bound the model once from its actual vertices, including off-centre pivots.
export function modelBounds(vertices){
 const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
 for(let i=0;i<vertices.length;i+=8)for(let j=0;j<3;j++){
  lo[j]=Math.min(lo[j],vertices[i+j]);hi[j]=Math.max(hi[j],vertices[i+j]);
 }
 const centre=lo.map((v,j)=>(v+hi[j])/2);
 let radius=.01;
 for(let i=0;i<vertices.length;i+=8){
  const x=vertices[i]-centre[0],y=vertices[i+1]-centre[1],z=vertices[i+2]-centre[2];
  radius=Math.max(radius,x*x+y*y+z*z);
 }
 return [...centre,Math.sqrt(radius)*1.05];
}

// Keep one reusable instance buffer per mesh. Cells arrive nearest first.
// Only the prefix reaching the last local shadow caster needs a shadow pass.
export class InstanceBatch {
 constructor(){
  this.data=new Float32Array(14*64);
  this.reset();
 }
 reset(){this.length=0;this.shadows=0}
 add(p,pose,id,shadow){
  const i=this.length;
  if(i===this.data.length){
   const larger=new Float32Array(i*2);
   larger.set(this.data);
   this.data=larger;
  }
  const v=this.data;
  v[i]=p.x;v[i+1]=p.y;v[i+2]=pose[0];v[i+3]=p.scale;
  for(let j=1;j<=9;j++)v[i+3+j]=pose[j];
  v[i+13]=id;
  this.length+=14;
  if(shadow)this.shadows=this.length/14;
 }
 upload(geo){
  geo.shadowCount=this.shadows;
  geo.upload(this.data.subarray(0,this.length));
 }
}
