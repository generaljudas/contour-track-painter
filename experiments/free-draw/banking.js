// Station and speed are in metres and m/s. The view keeps facing the finish
// in reverse, so the driver's left edge always stays on the left.
const Banking = (() => {
  const limit=(x,a,b)=>Math.max(a,Math.min(b,x));
  const adjust=(speed,step)=>limit(speed+step,-40,40);
  function advance(state,keys,dt,length) {
    const direction=Number(keys.has('KeyW'))-Number(keys.has('KeyS'));
    const speed=adjust(state.speed,direction*10*dt);
    const velocity=speed*(keys.has('ShiftLeft')||keys.has('ShiftRight')?5:1);
    const s=limit(state.s+velocity*dt,0,length);
    if ((s<=0 && velocity<0) || (s>=length && velocity>0)) return {s,speed:0,velocity:0};
    return {s,speed,velocity};
  }

  function sample(route,s,bank=route.curves.camber) {
    const {line,length,curves}=route;
    let low=0, high=line.length-1;
    while (high-low>1) {
      const mid=(low+high)>>1;
      if (line[mid].s<=s) low=mid; else high=mid;
    }
    const a=line[low], b=line[high], f=limit((s-a.s)/(b.s-a.s),0,1);
    const t=limit(s/length,0,1), extra=s-t*length;
    const turn=b.heading-a.heading;
    const heading=a.heading+f*Math.atan2(Math.sin(turn),Math.cos(turn));
    const grade=a.grade+f*(b.grade-a.grade);
    return {s,t,heading,grade,camber:bank(t),width:curves.width(t),
      left:curves.left(t),right:curves.right(t),
      x:a.x+f*(b.x-a.x)+extra*Math.cos(heading),
      y:a.y+f*(b.y-a.y)+extra*Math.sin(heading),
      z:a.z+f*(b.z-a.z)+extra*grade/100};
  }

  // Lock the first deliberate drag direction. Horizontal dragging leans
  // toward the mouse. Vertical dragging moves the grabbed side of the road.
  function tilt(grab,dx,dy) {
    if (!grab.axis && Math.hypot(dx,dy)>=2)
      grab.axis=Math.abs(dx)>Math.abs(dy)?'x':'y';
    if (!grab.axis) return grab.start;
    const change=grab.axis==='x'?-dx/10:-grab.side*dy*100/grab.halfSpan;
    const value=limit(grab.start+change,-15,15);
    return Math.abs(value)<.25?0:value;
  }

  // Store the last pass in each two-metre cell, even when reversing or
  // skipping cells at high speed. Ease both ends into the original curve.
  function stroke(route) {
    const {length,curves}=route;
    const count=Math.ceil(length/2), spacing=length/count;
    const values=new Map();
    let last, first=count, end=0;
    function add(s,v) {
      const i=limit(Math.round(s/spacing),0,count);
      const from=last??i, previous=values.get(from);
      for (let k=Math.min(i,from);k<=Math.max(i,from);k++)
        values.set(k,k===i?v:previous+(v-previous)*(k-from)/(i-from));
      last=i;
      first=Math.min(first,i); end=Math.max(end,i);
    }
    function bounds() {
      return [Math.max(0,first-10),Math.min(count,end+10)];
    }
    function cell(i) {
      const distance=Math.max(first-i,i-end,0);
      if (distance>=9) return curves.camber(i/count);
      const u=distance/9, mix=1-u*u*(3-2*u);
      const get=j=>values.get(limit(j,first,end));
      const value=(get(i-1)+2*get(i)+get(i+1))/4;
      return mix*value+(1-mix)*curves.camber(i/count);
    }
    function preview(t) {
      if (!values.size) return curves.camber(t);
      const k=t*count, i=Math.floor(k);
      if (k<first-9 || k>end+9) return curves.camber(t);
      return cell(i)+(k-i)*(cell(Math.min(count,i+1))-cell(i));
    }
    function finish(original) {
      if (!values.size) return original;
      const [a,b]=bounds();
      const keep=original.filter(([t])=>t<a/count-1e-6 || t>b/count+1e-6);
      for (let i=a;i<=b;i++) keep.push([i/count,cell(i)]);
      return keep.sort((p,q)=>p[0]-q[0]);
    }
    return {add,preview,finish};
  }
  return {adjust,advance,sample,tilt,stroke};
})();
if (typeof module!=='undefined') module.exports=Banking;
