// Synthesize signed curvature as a function of distance. A reference is a
// statistical summary, never an ordered list of turns or a piece of a map.
const Rally = ((geometry,baseline) => {
  const clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
  const rad=Math.PI/180;
  const styles={
    Flowing:   {angle:.78,radius:1.48,gap:1.22,flip:.09},
    Balanced:  {angle:1,radius:1.05,gap:.77,flip:0},
    Technical: {angle:1.31,radius:.85,gap:.43,flip:.04},
    Switchbacks:{angle:1.15,radius:.92,gap:.67,flip:-.08}
  };
  const hills=['Rolling','Downhill','Uphill','Mountain'];
  function random(seed) {
    return ()=>{
      seed=(Math.imul(seed,1664525)+1013904223)>>>0;
      return seed/4294967296;
    };
  }
  function draw(q,u) {
    const x=clamp(u,0,.999999)*4, i=Math.floor(x);
    return q[i]+(q[i+1]-q[i])*(x-i);
  }
  function layout(rng,model,style,metres) {
    const spec=styles[style], count=Math.min(1900,Math.ceil(metres/5)), step=metres/count;
    const points=[[0,0]], curvature=[0], history=[];
    let heading=0, direction=1, mood=0, lastPin=-Infinity;
    // Reserve both timing extensions. Test against all earlier legs with
    // a margin for the interpolation between samples, even on reversals.
    const approach=Array.from({length:10},(_,i)=>[-5*(10-i),0]);
    function append(k) {
      heading+=k*step;
      const [x,y]=points.at(-1), u=x+step*Math.cos(heading), v=y+step*Math.sin(heading);
      for (let i=points.length-Math.ceil(50/step);i>=0;i--) {
        const a=points[i];
        if ((a[0]-u)**2+(a[1]-v)**2<36**2) return false;
      }
      if (points.length*step>50 && approach.some(([a,b])=>(a-u)**2+(b-v)**2<36**2)) return false;
      points.push([u,v]);
      curvature.push(k);
      return true;
    }
    function restore(state) {
      ({heading,direction,mood,lastPin}=state);
      curvature.length=points.length=state.n;
    }
    for (let tries=0;tries<1500;tries++) {
      const state={heading,direction,mood,lastPin,n:points.length};
      let ok=false;
      for (let attempt=0;attempt<10 && !ok;attempt++) {
        restore(state);
        const remain=count+1-state.n;
        // A short run of related bends gives way to a different tempo.
        if (!history.length || rng()<.32) mood=rng()*2-1;
        const pin=style==='Switchbacks' && (state.n-lastPin)*step>230 &&
          (rng()<.24 || (state.n-lastPin)*step>770);
        const q=draw(model.angle,rng()+.12*mood);
        const angle=pin ? 142+35*rng() : clamp(q*spec.angle*(.82+.4*rng()),10,style==='Flowing'?92:168);
        const bin=angle<35?0:angle<80?1:2;
        const radius=clamp(draw(model.radius[bin]||baseline.radius[bin],rng())*spec.radius,
          Math.max(22,step*3.4),pin?34:230);
        const ease=.24+.32*rng(), skew=.23+.54*rng();
        const n=Math.max(7,Math.round(angle*rad*radius/step/(1-ease/2)));
        const gap=history.length?clamp(draw(model.gap,rng()-.11*mood)*spec.gap,5,style==='Technical'?110:300):60+65*rng();
        const straight=Math.round(gap/step);
        direction*=(!history.length?rng()<.5:rng()<clamp(model.flip+spec.flip,.42,.86))?-1:1;
        const finish=n+straight+Math.ceil(42/step)>remain;
        if (finish && remain>Math.ceil(175/step) && attempt<8) continue;
        ok=true;
        if (finish) {
          for (let j=0;j<remain+Math.ceil(135/step) && ok;j++) ok=append(0);
          if (ok) {
            points.length=curvature.length=count+1;
            return {points,curvature,step};
          }
          continue;
        }
        for (let j=0;j<straight && ok;j++) ok=append(0);
        if (angle>=140) lastPin=points.length;
        // Different turn-in and unwind distances, with a broad or late apex.
        const weights=Array.from({length:n},(_,i)=>{
          const t=(i+.5)/n, ramp=Math.min(1,t/(ease*skew),(1-t)/(ease*(1-skew)));
          return Math.sin(ramp*Math.PI/2)**2*(1+.38*(skew-.5)*(2*t-1));
        });
        const scale=direction*angle*rad/(step*weights.reduce((a,b)=>a+b));
        for (const weight of weights) if (ok) ok=append(weight*scale);
      }
      if (ok) history.push(state);
      else if (history.length) {
        const index=Math.max(0,history.length-1-Math.floor(5*rng()));
        restore(history[index]);
        history.length=index;
      } else break;
    }
    return null;
  }
  function sketch(rng,model,style,terrain,metres) {
    let plan;
    for (let retry=0;retry<12 && !plan;retry++) plan=layout(rng,model,style,metres);
    if (!plan) throw Error('No clear route found. Try a new rally.');
    const {points,curvature,step}=plan;
    const doc=geometry.blank();
    doc.path=points;
    for (const key of ['elevation','width','camber','left','right']) doc[key]=[];
    // Integrate a smoothly varying grade. Longer folds carry short rollers.
    const drift={Downhill:-5.6,Uphill:5.6,Rolling:0,Mountain:0}[terrain];
    const scale=clamp(model.grade[2]/4.84,.45,1.22);
    const magnitude=(terrain==='Mountain'?10:terrain==='Rolling'?5.6:4.5)*scale;
    // Irregularly spaced grade controls avoid a repeating roller-coaster
    // rhythm. Sample several length scales with independent phases.
    const folds=[520,218,88,42].map((span,i)=>{
      const keys=[];
      for (let s=-span;s<metres+span*2;s+=span*(.56+.87*rng()))
        keys.push([s,(2*rng()-1)*[1.15,.68,.38,.16][i]]);
      return geometry.profile(keys);
    });
    const count=points.length-1;
    const grade=i=>clamp(drift+magnitude*folds.reduce((v,w)=>v+w(i*step),0),-13,13);
    let z=0;
    const bankScale=.78+.38*rng(), phase=rng()*6.28, width=5.15+.6*rng();
    const stride=Math.ceil(count/485);
    for (let i=0;i<=count;i++) {
      const t=i/count, s=i*step;
      if (i) z+=grade(i-.5)*step/100;
      doc.elevation.push([t,z*1000/metres,10*grade(i)]);
      if (i%stride && i<count) continue;
      let bend=0;
      for (let j=-4;j<=4;j++) bend+=(curvature[i+j]||0)*(5-Math.abs(j))/25;
      const intensity=clamp(bend*27,-1,1);
      doc.camber.push([t,-5.8*bankScale*intensity]);
      doc.width.push([t,width+1.05*Math.abs(intensity)]);
      const slope=21*Math.sin(s/190+phase)+11*Math.cos(s/63)+12*intensity;
      doc.left.push([t,6+slope]);
      doc.right.push([t,6-slope]);
    }
    return doc;
  }
  function distance(line) {
    let d=0;
    for (let i=1;i<line.length;i++) d+=Math.hypot(line[i].s-line[i-1].s,line[i].z-line[i-1].z);
    return d;
  }
  function generate({seed,km,style,terrain},model=baseline) {
    if (!Object.hasOwn(styles,style) || !hills.includes(terrain) || !Number.isFinite(km) ||
        km<1 || km>15 || !Number.isInteger(seed)) throw Error('Choose a style, terrain and 1–15 km.');
    const doc=sketch(random(seed),model,style,terrain,km*1000);
    // Target travelled distance, including grade, excluding start and runoff.
    const ratio=km*1000/distance(geometry.build(doc).line);
    doc.path=doc.path.map(([x,y])=>[ratio*x,ratio*y]);
    const route=geometry.build(doc);
    if (route.warning || route.peak>15 || Math.abs(distance(route.line)-km*1000)>.25)
      throw Error(route.warning || 'Check the elevation and distance.');
    return route;
  }
  return {generate,styles:Object.keys(styles),hills,distance,random};
})(typeof module==='undefined'?FreeDraw:require('../free-draw/geometry.js'),
   typeof module==='undefined'?Wales:require('./wales.js'));
if (typeof module!=='undefined') module.exports=Rally;
