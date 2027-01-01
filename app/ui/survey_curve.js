// Survey coordinates are pixels. Distances along the guide and drag radii are metres.
const gap=(a,b,[sx,sy])=>Math.hypot((a[0]-b[0])*sx,(a[1]-b[1])*sy);

// Natural cubic spline, like survey_review.resample. Solve the tridiagonal
// system for second derivatives independently for the two pixel coordinates.
function derivatives(points,t,axis){
 const n=t.length,upper=new Float64Array(n),m=new Float64Array(n);
 for(let i=1;i<n-1;i++){
  const a=t[i]-t[i-1],b=t[i+1]-t[i],pivot=2*(a+b)-a*upper[i-1];
  const slope=(points[i+1][axis]-points[i][axis])/b-(points[i][axis]-points[i-1][axis])/a;
  upper[i]=b/pivot;
  m[i]=(6*slope-a*m[i-1])/pivot;
 }
 for(let i=n-2;i>0;i--)m[i]-=upper[i]*m[i+1];
 return m;
}

// Arrays are authored points. An untouched handle stores only its fraction
// between two authored points and never changes the worker's input.
export function guideCurve(guide,units){
 const controls=guide.filter(Array.isArray);
 if(controls.length<2)return {controls,points:controls,line:controls};
 const knots=[0];
 let issue='';
 for(let i=1;i<controls.length;i++){
  const d=gap(controls[i-1],controls[i],units);
  if(d<.05)issue='Separate overlapping points by at least 5 cm.';
  knots.push(knots[i-1]+Math.max(.05,d));
 }
 const length=knots.at(-1);
 if(length>29000)issue='Shorten the guide to 29 km or less.';
 const mx=derivatives(controls,knots,0),my=derivatives(controls,knots,1);
 function at(t,i){
  const h=knots[i+1]-knots[i],b=(t-knots[i])/h,a=1-b;
  const u=(a*a*a-a)*h*h/6,v=(b*b*b-b)*h*h/6;
  return [a*controls[i][0]+b*controls[i+1][0]+u*mx[i]+v*mx[i+1],
          a*controls[i][1]+b*controls[i+1][1]+u*my[i]+v*my[i+1]];
 }
 const line=[],times=[],points=[];
 let segment=-1;
 for(const item of guide){
  if(Array.isArray(item)){
   times.push(knots[++segment]);points.push(item);
  }else{
   const t=knots[segment]+item.fraction*(knots[segment+1]-knots[segment]);
   times.push(t);points.push(at(t,segment));
  }
 }
 // Bound previews even for an oversized GPX, before the worker validates it.
 const count=Math.min(20000,Math.ceil(length/1.5));
 segment=0;
 for(let i=0;i<=count;i++){
  const t=i===count?length:i*length/count;
  while(segment<knots.length-2&&t>knots[segment+1])segment++;
  line.push([...at(t,segment),t]);
 }
 return {controls,points,times,line,issue,knots,at};
}

export function insertHandle(curve,screen,p){
 const {line,knots,times,at}=curve;
 let best=9,time=null;
 for(let i=1;i<line.length;i++){
  const [x,y]=screen(line[i-1]),end=screen(line[i]),dx=end[0]-x,dy=end[1]-y;
  const length2=dx*dx+dy*dy;
  if(!length2)continue;
  const u=Math.min(1,Math.max(0,((p[0]-x)*dx+(p[1]-y)*dy)/length2));
  const d=Math.hypot(p[0]-x-u*dx,p[1]-y-u*dy);
  if(d<best){best=d;time=line[i-1][2]+u*(line[i][2]-line[i-1][2])}
 }
 if(time===null||times.some(t=>Math.abs(t-time)<.05))return null;
 const index=times.findIndex(t=>t>time),segment=knots.findIndex(t=>t>time)-1;
 const fraction=(time-knots[segment])/(knots[segment+1]-knots[segment]);
 return {index,item:{fraction},point:at(time,segment)};
}

// If an anchor disappears, the handles on either side lose their reference
// segment. Pin those handles where they were. Save just this span for undo.
export function deletePoint(guide,points,index){
 let first=index,last=index;
 if(Array.isArray(guide[index])){
  while(first>0&&!Array.isArray(guide[first-1]))first--;
  while(last+1<guide.length&&!Array.isArray(guide[last+1]))last++;
 }
 const next=guide.slice();
 for(let i=first;i<=last;i++)next[i]=points[i];
 next.splice(index,1);
 return {next,undo:{index:first,removed:guide.slice(first,last+1)}};
}

// Use distance along the guide, so the other bank of a hairpin stays put.
// Always start from the pointer-down snapshot, independently of event rate.
export function pullRadius(from,to,units){
 // A short nudge stays local. A larger correction needs a longer transition
 // into the unedited road to avoid two sharp kinks on either side.
 return Math.min(120,Math.max(30,Math.ceil(16*Math.sqrt(gap(from,to,units))+4)));
}

export function movePoint(guide,curve,index,target,radius,bounds){
 const {points,times}=curve,[x,y]=points[index];
 const dx=target[0]-x,dy=target[1]-y,split=guide[index].fraction;
 let left=index,right=index;
 while(!Array.isArray(guide[left]))left--;
 while(!Array.isArray(guide[right]))right++;
 return guide.map((item,i)=>{
  if(i===index)return target;
  if(!Array.isArray(item)){
   // A moved handle becomes a new anchor. Rebase its passive siblings.
   if(i>left&&i<right){
    const f=item.fraction;
    return {fraction:i<index?f/split:(f-split)/(1-split)};
   }
   return item;
  }
  const u=Math.abs(times[i]-times[index])/radius;
  if(u>=1||i===0||i===guide.length-1)return item;
  const weight=(1-u*u)**3;
  return [Math.max(0,Math.min(bounds.width-1,item[0]+dx*weight)),
          Math.max(0,Math.min(bounds.height-1,item[1]+dy*weight))];
 });
}

// Several warnings can describe the entry, apex and exit of one hairpin.
// Keep the actual coloured spans, but visit the whole bend in one zoom.
export function inspectionAreas(spots,line){
 const areas=[];
 for(const s of spots){
  const a=areas.at(-1);
  if(a&&line[s.first][2]-line[a.last][2]<24&&line[s.last][2]-line[a.first][2]<65){
   a.last=s.last;
   if(s.level>a.level){a.level=s.level;a.reason=s.reason}
  }else areas.push({...s});
 }
 return areas;
}

// Advisory checks in survey metres. A steady tight radius is fine as long
// as the inside road edge can follow it. Look for rapid changes in curvature.
export function bendWarnings(line,units,width,first=0,last=line.length-1){
 const levels=new Uint8Array(line.length),spots=[];
 const reasons=[];
 const cells=new Map();
 let station=0,previous=0;
 for(let i=first;i<=last;i++){
  const p=line[i],a=line[i-1],b=line[i+1];
  if(i>first)station+=gap(p,a,units);
  // Check non-adjacent portions of the road against one driving width.
  const x=Math.floor(p[0]*units[0]/width),y=Math.floor(p[1]*units[1]/width);
  // Keep one early sample per cell so long traces stay linear in size.
  for(let j=x-1;j<=x+1;j++)for(let k=y-1;k<=y+1;k++){
   const other=cells.get(j)?.get(k);
   if(other&&station-other.station>2*width&&gap(p,line[other.index],units)<width){
    levels[i]=levels[other.index]=2;
    reasons[i]=reasons[other.index]='Possible overlap';
   }
  }
  if(!cells.has(x))cells.set(x,new Map());
  const column=cells.get(x);
  if(!column.has(y))column.set(y,{index:i,station});
  if(i===first||i===last)continue;
  const u=gap(p,a,units),v=gap(b,p,units),chord=gap(a,b,units);
  const cross=((p[0]-a[0])*(b[1]-p[1])-(p[1]-a[1])*(b[0]-p[0]))*units[0]*units[1];
  const curvature=2*cross/(u*v*chord);
  const change=i>first+1?Math.abs(curvature-previous)/u:0;
  if(!Number.isFinite(curvature)||chord<Math.max(u,v)||Math.abs(curvature)*width/2>=.85){
   levels[i]=2;reasons[i]='Tight inside edge';
  }else if(change>.003&&!levels[i]){
   levels[i]=change>.01?2:1;reasons[i]=levels[i]===2?'Possible kink':'Sharp change';
  }
  previous=curvature;
 }
 for(let i=first;i<=last;i++){
  if(!levels[i])continue;
  const start=i;
  let peak=i;
  while(i<last&&levels[i+1]){
   i++;
   if(levels[i]>levels[peak])peak=i;
  }
  spots.push({first:Math.max(first,start-1),last:Math.min(last,i+1),index:peak,level:levels[peak],reason:reasons[peak]});
 }
 return spots;
}
// Keep the original knots inside a selected stretch. A short sample just
// inside a fresh cut keeps the first and last tangents close to the old curve.
export function sectionPoints(curve,first,last){
 const a=curve.line[first],b=curve.line[last];
 const points=curve.controls.filter((_,i)=>curve.knots[i]>a[2]+.8&&curve.knots[i]<b[2]-.8);
 const times=curve.knots.filter(t=>t>a[2]+.8&&t<b[2]-.8);
 if(first>0&&(times[0]??b[2])-a[2]>6)points.unshift(curve.line[first+2].slice(0,2));
 if(last<curve.line.length-1&&b[2]-(times.at(-1)??a[2])>6)points.push(curve.line[last-2].slice(0,2));
 return [a.slice(0,2),...points,b.slice(0,2)];
}
