// Pure numeric programs. The model never supplies JavaScript, property
// access, loops, callbacks or persistence. All candidates start at the source.
const RoadMath=((FreeDraw,Banking)=>{
  const unary={sin:Math.sin,cos:Math.cos,tanh:Math.tanh,abs:Math.abs,sqrt:Math.sqrt,
    exp:Math.exp,log:Math.log,floor:Math.floor,neg:x=>-x,sign:Math.sign};
  const binary={'+':(a,b)=>a+b,'-':(a,b)=>a-b,'*':(a,b)=>a*b,'/':(a,b)=>a/b,
    min:Math.min,max:Math.max,pow:Math.pow,atan2:Math.atan2,hypot:Math.hypot,
    '<':(a,b)=>+(a<b),'>':(a,b)=>+(a>b)};
  const fields=['right','forward','rise','width','camber'];
  const inputs=['u','s','d','span','k','grade','w','bank','z','pi','a','x','y'];
  const measures=['peak','rms','grade','length','relief','a','minWidth','maxWidth','turns'];
  function formula(source,names,route){
    const lookups=['heightAt','curveAt','gradeAt','widthAt','bankAt'];
    if(typeof source!=='string'||source.length>400)throw Error('Use a short numeric formula.');
    const tokens=source.trim().split(/\s+/);
    if(tokens.length>80)throw Error('Use at most 80 terms per formula.');
    let depth=0;
    const steps=tokens.map(t=>{
      if(route&&depth>=1&&lookups.includes(t))return (v,b)=>{
        const s=Math.max(0,Math.min(route.length,b.pop()));
        if(t==='curveAt')b.push(curvature(route,s));
        else b.push(Banking.sample(route,s)[{heightAt:'z',gradeAt:'grade',widthAt:'width',bankAt:'camber'}[t]]);
      };
      if(Object.hasOwn(unary,t)&&depth>=1)return (v,b)=>b.push(unary[t](b.pop()));
      if(Object.hasOwn(binary,t)&&depth>=2){
        depth--;
        return (v,b)=>{const right=b.pop();b.push(binary[t](b.pop(),right))};
      }
      depth++;
      if(names.includes(t))return (v,b)=>b.push(v[t]);
      if(/^-?(?:\d+\.?\d*|\.\d+)$/.test(t)&&Math.abs(Number(t))<=1e6)return (v,b)=>b.push(Number(t));
      throw Error('Unknown token or missing operand in the road formula.');
    });
    if(depth!==1)throw Error('A road formula must return one number.');
    return values=>{
      const stack=[];
      for(const step of steps){
        step(values,stack);
        if(!Number.isFinite(stack.at(-1)))throw Error('The road formula produced a non-finite value.');
      }
      return stack[0];
    };
  }
  const round=n=>Math.round(n*100)/100;
  const delta=(a,b)=>Math.atan2(Math.sin(b-a),Math.cos(b-a));
  function curvature(r,s){
    const lo=Math.max(0,s-4),hi=Math.min(r.length,s+4);
    return delta(Banking.sample(r,lo).heading,Banking.sample(r,hi).heading)/(hi-lo);
  }
  function inspect(r,station){
    // Send measurements, never world or GPS coordinates. Positive is right.
    const samples=[],bends=[];
    let run;
    const close=()=>{
      if(run&&Math.abs(run.angle)>.12)bends.push([Math.round(run.start),Math.round(run.end),
        Math.round(run.angle*180/Math.PI),Math.round(1/run.peak),Math.round(run.apex)]);
      run=null;
    };
    for(let s=0;s<r.length;s+=4){
      const k=curvature(r,s);
      if(run&&(k*run.angle<0||Math.abs(k)<.002))close();
      if(Math.abs(k)<.002)continue;
      run??={start:s,peak:0,angle:0};
      run.end=Math.min(r.length,s+4);
      run.angle+=k*(run.end-s);
      if(Math.abs(k)>run.peak){run.peak=Math.abs(k);run.apex=s}
    }
    close();
    const row=s=>{
      const p=Banking.sample(r,s);
      return [round(s),Math.round(curvature(r,s)*10000),round(p.z),round(p.grade),round(p.width),round(p.camber)];
    };
    const n=Math.min(120,Math.ceil(r.length/12));
    for(let i=0;i<=n;i++)samples.push(row(r.length*i/n));
    const ahead=[];
    for(let s=station;s<Math.min(station+400,r.length);s+=8)ahead.push(row(s));
    const index=bends.findIndex(b=>b[1]>=station);
    const start=index<0?Math.max(0,bends.length-80):Math.max(0,index-12);
    return {samples,ahead,bends:bends.slice(start,start+80),totalBends:bends.length,
      tightest:bends.slice().sort((a,b)=>a[3]-b[3]).slice(0,8)};
  }
  function metrics(r,lo,hi){
    let peak=0,rms=0,grade=0,minWidth=Infinity,maxWidth=0,low=Infinity,high=-Infinity,turns=0,sign=0;
    const n=Math.min(3000,Math.ceil((hi-lo)/2));
    for(let i=0;i<=n;i++){
      const s=lo+(hi-lo)*i/n,p=Banking.sample(r,s),k=curvature(r,s);
      peak=Math.max(peak,Math.abs(k));rms+=k*k;
      if(Math.abs(k)>.003&&Math.sign(k)!==sign){turns++;sign=Math.sign(k)}
      grade=Math.max(grade,Math.abs(p.grade));
      minWidth=Math.min(minWidth,p.width);maxWidth=Math.max(maxWidth,p.width);
      low=Math.min(low,p.z);high=Math.max(high,p.z);
    }
    return {peak,rms:Math.sqrt(rms/(n+1)),grade,minWidth,maxWidth,length:hi-lo,relief:high-low,turns};
  }

  function solve(r,station,spec){
    const m=spec.from==='here'?station:spec.from;
    const end=spec.to==='finish'?r.length:spec.to;
    const h=r.handles;
    const active=fields.filter(key=>Object.hasOwn(spec,key));
    const plan=active.includes('right')||active.includes('forward');
    const fn=Object.fromEntries(active.map(key=>[key,formula(spec[key],inputs,r)]));
    const score=formula(spec.score??'a neg',measures);
    if(!active.length||!Number.isFinite(m)||!Number.isFinite(end)||m<0||end>r.length+.51||end-m<20)
      throw Error('Choose at least 20 m inside the sketch and a dimension to change.');
    const lo=m,hi=Math.min(end,r.length),span=hi-lo;
    // A two-point straight has no interior controls. Give the solver
    // ordinary editable points while leaving the approach and exit straight.
    const line=plan&&h.length===2;
    const divisions=Math.min(1000,Math.ceil(span/12))+4;
    const controls=line?Array.from({length:divisions+1},(_,i)=>
      Banking.sample(r,i===divisions?hi:lo+span*i/divisions)):h;
    const first=controls.findIndex(p=>p.s>=lo),last=controls.findLastIndex(p=>p.s<=hi);
    if(plan&&(last-first<4||r.doc.path.slice(first,last+1).some(p=>p.turn)))
      throw Error('For a plan change include at least five points and avoid fixed semicircles.');
    const origin=Banking.sample(r,lo);
    function displacement(key,s,a){
      if(!fn[key])return 0;
      const p=Banking.sample(r,s),d=s-lo,u=d/span;
      const dx=p.x-origin.x,dy=p.y-origin.y;
      const x=dx*Math.cos(origin.heading)+dy*Math.sin(origin.heading);
      const y=dy*Math.cos(origin.heading)-dx*Math.sin(origin.heading);
      const v=fn[key]({u,s,d,span,a,x,y,pi:Math.PI,k:curvature(r,s),w:p.width,
        bank:p.camber,grade:p.grade,z:p.z});
      const edge=Math.min(1,Math.max(0,Math.min(d,span-d)/Math.min(30,span/4)));
      return v*edge*edge*(3-2*edge);
    }
    function candidate(a){
      let doc={...r.doc},changed=false;
      if(plan){
        // Retain two neighbouring handles on each side so cubic tangents
        // outside the selected interval do not change.
        const path=line?controls.map(p=>[p.x,p.y]):doc.path;
        doc.path=path.map((p,i)=>{
          if(i<first+2||i>last-2)return p;
          const {s,heading}=controls[i],right=displacement('right',s,a),along=displacement('forward',s,a);
          if(Math.hypot(right,along)>100)throw Error('Reduce the shift below 100 m.');
          if(Math.hypot(right,along)>.0001)changed=true;
          return [p[0]+along*Math.cos(heading)-right*Math.sin(heading),
                  p[1]+along*Math.sin(heading)+right*Math.cos(heading)];
        });
        if(line){
          if(lo>=.5)doc.path.unshift(r.doc.path[0]);
          else doc.path[0]=r.doc.path[0];
          if(r.length-hi>=.5)doc.path.push(r.doc.path[1]);
          else doc.path[doc.path.length-1]=r.doc.path[1];
        }
      }
      for(const key of ['rise','width','camber']){
        if(!fn[key])continue;
        const field=key==='rise'?'elevation':key,curve=r.curves[field],keys=doc[field];
        const n=Math.min(160,Math.max(20,10*Math.ceil(span/40)));
        const originals=new Map(keys.map(p=>[p[0],p]));
        const stations=Array.from(originals.keys());
        for(let i=0;i<=n;i++){
          const t=(lo+span*i/n)/r.length;
          if(!keys.some(p=>Math.abs(t-p[0])<1.1e-6))stations.push(t);
        }
        doc[field]=stations.sort((a,b)=>a-b).map(t=>{
          const s=t*r.length;
          const change=s>lo&&s<hi?displacement(key,s,a):0;
          if(Math.abs(change)>.0001)changed=true;
          const value=curve(t)+change*(key==='rise'?1000/r.length:1);
          if(key==='rise'&&(s<=lo||s>=hi)){
            const existing=originals.get(t);
            if(existing&&(s<lo||s>hi))return existing;
            return [t,value,curve.derivative(t)];
          }
          return [t,value];
        });
      }
      if(!changed)throw Error('No measurable change. Try more distance or a different formula.');
      const checked=FreeDraw.build(doc);
      if(checked.warning)throw Error(checked.warning);
      if(checked.peak>50&&checked.peak>r.peak+.01)throw Error('Peak grade would exceed 50%.');
      const finish=hi+checked.length-r.length;
      const stats=metrics(checked,lo,finish);
      return {checked,stats,a,finish,score:score({...stats,a})};
    }
    let best,reason;
    const trials=[];
    const variable=active.some(key=>spec[key].split(/\s+/).includes('a'));
    for(const a of variable?(spec.trials??[1,.75,.5,.25]):[1]){
      try{
        const result=candidate(a);
        trials.push({a,score:result.score,...result.stats});
        if(!best||result.score<best.score)best=result;
      }catch(error){reason=error.message;trials.push({a,error:reason})}
    }
    if(!best)throw Error('No valid trial. '+reason);
    return {...best,lo,hi,trials,before:metrics(r,lo,hi)};
  }
  return {inspect,solve,formula};
  // Resolve the same evaluator in the classic desktop script and Node.
})(typeof module!=='undefined'?require('./geometry.js'):FreeDraw,
   typeof module!=='undefined'?require('./banking.js'):Banking);
if(typeof module!=='undefined')module.exports=RoadMath;
