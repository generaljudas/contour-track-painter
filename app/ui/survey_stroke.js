// A mouse reports positions at irregular intervals. Work in survey metres,
// with a little extra smoothing when the author is zoomed out. Never change
// existing anchors here, including an endpoint shared by two strokes.
const gap=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

function spaced(points,step){
 const station=[0];
 for(let i=1;i<points.length;i++)station.push(station[i-1]+gap(points[i],points[i-1]));
 const length=station.at(-1);
 if(length<.05)return {};
 const count=Math.min(8192,Math.max(4,Math.ceil(length/step)));
 const samples=[points[0]];
 let k=1;
 for(let i=1;i<count;i++){
  const d=length*i/count;
  while(k<station.length-1&&station[k]<d)k++;
  const t=(d-station[k-1])/(station[k]-station[k-1]);
  samples.push(points[k-1].map((v,j)=>v+t*(points[k][j]-v)));
 }
 samples.push(points.at(-1));
 return {samples,length,pitch:length/count};
}

function filtered(points,sigma){
 // Reflect about each end so the stroke reaches both exact clicks without
 // introducing a hook. A broader, negative lobe reduces drift inside bends.
 const last=points.length-1,n=Math.min(last,Math.ceil(5*sigma));
 const weights=Array.from({length:n},(_,i)=>{
  const u=(i+1)/sigma;
  return 1.35*Math.exp(-.5*u*u)-.175*Math.exp(-.125*u*u);
 });
 const sum=1.175+2*weights.reduce((a,b)=>a+b,0);
 return points.map(([x,y],i)=>{
  if(!i||i===last)return points[i];
  let dx=0,dy=0;
  for(let k=1;k<=n;k++){
   const a=i-k,b=i+k;
   const left=points[Math.abs(a)],right=points[b>last?2*last-b:b];
   const weight=weights[k-1];
   dx+=weight*((a<0?2*points[0][0]-left[0]:left[0])+(b>last?2*points[last][0]-right[0]:right[0])-2*x);
   dy+=weight*((a<0?2*points[0][1]-left[1]:left[1])+(b>last?2*points[last][1]-right[1]:right[1])-2*y);
  }
  return [x+dx/sum,y+dy/sum];
 });
}

export function smoothStroke(pixels,units,zoom){
 if(pixels.length<2)return [];
 const metres=pixels.map(p=>[p[0]*units[0],p[1]*units[1]]);
 const tolerance=Math.min(9,Math.max(.4,3/zoom));
 const anchors=[metres[0]];
 for(const p of metres.slice(1,-1)){
  if(gap(p,anchors.at(-1))>=tolerance)anchors.push(p);
 }
 if(anchors.length>1&&gap(anchors.at(-1),metres.at(-1))<tolerance*.55)anchors.pop();
 anchors.push(metres.at(-1));
 const {samples,length,pitch}=spaced(anchors,Math.max(.6,tolerance/2));
 if(!samples)return [];
 const sigma=Math.min(length*.2,24,Math.max(11,14/Math.sqrt(zoom)));
 const fine=filtered(samples,Math.min(sigma,8)/pitch);
 const coarse=filtered(samples,sigma/pitch);
 const k=Math.max(1,Math.round(12/pitch));
 // Estimate curvature on the smoother pass so jitters cannot masquerade as a hairpin.
 const rate=coarse.map((p,i)=>{
  const a=coarse[Math.max(0,i-k)],b=coarse[Math.min(coarse.length-1,i+k)];
  const v=gap(a,p)*gap(p,b)*gap(a,b);
  return v?2*Math.abs((p[0]-a[0])*(b[1]-a[1])-(p[1]-a[1])*(b[0]-a[0]))/v:0;
 });
 const amount=rate.map((v,i)=>{
  const r=rate.slice(Math.max(0,i-k),i+k+1);
  return Math.min(1,Math.max(0,(r.reduce((a,b)=>a+b)/r.length-.020)/.041));
 });
 const smooth=coarse.map(([x,y],i)=>[x+(fine[i][0]-x)*amount[i],y+(fine[i][1]-y)*amount[i]]);
 // Space the editable points more closely through hairpins.
 let total=0;
 const density=amount.map(w=>total+=pitch/(Math.min(32,1.6*sigma)*(1-.65*w)));
 const count=Math.min(smooth.length-1,Math.max(1,Math.round(total)));
 const controls=[pixels[0]];
 let pos=1;
 for(let i=1;i<count;i++){
  while(pos<smooth.length-2&&density[pos]<total*i/count)pos++;
  const p=smooth[pos];
  const point=p.map((v,j)=>v/units[j]);
  if(gap(p,metres.at(-1))>=.05&&gap(p,controls.at(-1).map((v,j)=>v*units[j]))>=.05)
   controls.push(point);
 }
 controls.push(pixels.at(-1));
 return controls;
}
