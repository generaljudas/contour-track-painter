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

  // Heights are in metres per km of plan length. Divide the derivative
  // by ten to obtain the grade in percent.
  function sample(route,s,bank=route.curves.camber,limits) {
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
    const grade=curves.elevation.derivative(t)/10, elevation=curves.elevation(t);
    return {s,t,heading,grade,elevation,
      ...(limits?{verges:limits[low].map((d,i)=>d+f*(limits[high][i]-d))}:{}),camber:bank(t),width:curves.width(t),
      left:curves.left(t),right:curves.right(t),
      x:a.x+f*(b.x-a.x)+extra*Math.cos(heading),
      y:a.y+f*(b.y-a.y)+extra*Math.sin(heading),
      z:elevation*length/1000+extra*grade/100};
  }

  // Lock the first deliberate drag direction. Horizontal dragging leans
  // toward the mouse. Vertical dragging moves the grabbed side of the road.
  function tilt(grab,dx,dy) {
    if (!grab.axis && Math.hypot(dx,dy)>=2)
      grab.axis=Math.abs(dx)>Math.abs(dy)?'x':'y';
    if (!grab.axis) return grab.start;
    // Keep small adjustments precise but reach 45 degrees in a single drag.
    const boost=Math.max(0,Math.abs(dx)-100)**2*.00175;
    const change=grab.axis==='x'?-dx/10-Math.sign(dx)*boost:-grab.side*dy*100/grab.halfSpan;
    const value=limit(grab.start+change,-100,100);
    return Math.abs(value)<.25?0:value;
  }

  function incline(grab,dy) {
    if (Math.abs(dy)>=2) grab.axis='y';
    if (!grab.axis) return grab.start;
    const value=limit(grab.start-dy/4,-50,50);
    return Math.abs(value)<.25?0:value;
  }

  // Store the last pass in each two-metre cell, even when reversing or
  // skipping cells at high speed. Ease both ends into the original curve.
  function stroke(route,field='camber') {
    const {length,curves}=route;
    const uphill=field==='elevation';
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
    function weight(i) {
      const distance=Math.max(first-i,i-end,0);
      if (distance>=9) return 0;
      const u=Math.max(0,distance-1)/8, mix=1-u*u*(3-2*u);
      return mix;
    }
    function target(i) {
      const get=j=>values.get(limit(j,first,end));
      return uphill
        ? (get(i-2)+4*get(i-1)+6*get(i)+4*get(i+1)+get(i+2))/16
        : (get(i-1)+2*get(i)+get(i+1))/4;
    }
    function cell(i) {
      const mix=weight(i);
      return limit((1-mix)*curves.camber(i/count)+mix*target(i),-100,100);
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
      const keys=original.filter(([t])=>t<a/count-1e-6);
      const height=curves.elevation;
      const anchor=([t,z])=>[t,z,height.derivative(t)];
      if (uphill && keys.length) keys[keys.length-1]=anchor(keys.at(-1));
      let rise=0;
      for (let i=a;i<=b;i++) {
        const t=i/count;
        if (!uphill) {
          keys.push([t,cell(i)]);
          continue;
        }
        // A 1% slope for 1 km gains 10 m. Integrating in increasing
        // station order also works when the pass was drawn in reverse.
        if (i>a) {
          const desired=(target(i-1)+target(i))*5/count;
          const prior=height(t)-height((i-1)/count);
          rise+=weight(i-.5)*(desired-prior);
        }
        const key=[t,height(t)+rise];
        keys.push((i===a && a>0)||(i===b && b<count)?anchor(key):key);
      }
      let next=true;
      for (const key of original) if (key[0]>b/count+1e-6) {
        const shifted=uphill && next?anchor(key):key.slice();
        shifted[1]+=rise;
        keys.push(shifted);
        next=false;
      }
      return keys;
    }
    return {add,preview,finish};
  }
  return {adjust,advance,sample,tilt,incline,stroke};
})();
if (typeof module!=='undefined') module.exports=Banking;
