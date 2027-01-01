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
  function inspect(r,station,full=false){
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
    return {samples,ahead,bends:full?bends:bends.slice(start,start+80),totalBends:bends.length,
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
          // The replacement samples have their own automatic tangents.
          delete doc.bezier;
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
  // Compare like-for-like bends only. A split or merged bend invalidates ordinal matching.
  function matched(before,after){
    return before.length===after.length&&before.every((b,i)=>
      b[2]*after[i][2]>0&&Math.abs(b[0]-after[i][0])<40&&Math.abs(b[1]-after[i][1])<40);
  }
  function bendChanges(r,checked,station,lo,hi){
    const before=inspect(r,station).bends,after=inspect(checked,station).bends;
    if(!matched(before,after))return 'The bend sequence changed. Compare the two lines before applying.\n';
    const changes=before.flatMap(([start,end,angle,radius,apex],i)=>{
      if(end<lo||start>hi||radius===after[i][3])return [];
      return [(angle>0?'Right':'Left')+' at '+apex+' m: '+radius+' → '+after[i][3]+' m'];
    });
    return changes.length?'Measured bend radii\n'+changes.slice(0,6).join('\n')+
      (changes.length>6?' and '+(changes.length-6)+' more':'')+'\n':'';
  }

  // Search small normal shifts on the original spline. Emit only an ordinary
  // validated design so the preview and Apply still use the same evaluator.
  function fitBends(r,station,indexes,percent,full=false){
    const before=inspect(r,station,full).bends;
    if(!indexes.length||indexes.length>3||indexes.some(i=>!before[i])||
       !Number.isFinite(percent)||Math.abs(percent)>50||!percent)return;
    const targets=indexes.map(i=>before[i]);
    const from=Math.max(0,targets[0][0]-180),to=Math.min(r.length,targets.at(-1)[1]+180);
    if(to-from>1500)return;
    let terms=[],best;
    for(const index of indexes){
      const [start,end,angle,radius,apex]=before[index];
      const center=Math.round((start+end)/2);
      let winner,loss=Infinity;
      for(const [point,span] of [[apex,Math.max(30,Math.round((end-start)*.55))],[center,25],[apex,45]]){
        for(const amount of [.15,.4,.65,.85,1,1.6,3,5]){
          const shift=amount*Math.sign(percent*angle);
          const term='1 s '+point+' - '+span+' / 2 pow - 0 max 2 pow '+shift+' *';
          const spec={from,to,right:[...terms,term].join(' ')+' +'.repeat(terms.length)};
          let trial;
          try{trial=solve(r,station,spec)}catch{continue}
          const after=inspect(trial.checked,station,full).bends;
          if(!matched(before,after))continue;
          let cost=0,ok=true;
          for(let i=0;i<before.length;i++){
            const delta=100*(after[i][3]/before[i][3]-1);
            if(indexes.includes(i)){
              if(i<=index&&(delta*percent<=0||Math.abs(delta-percent)>Math.max(4,Math.abs(percent)*.55)))ok=false;
              cost+=Math.abs(delta-percent);
            }else{
              if(Math.abs(delta)>5)ok=false;
              if(before[i][1]>=from&&before[i][0]<=to)cost+=Math.abs(delta)*.45;
            }
          }
          if(ok&&cost<loss){winner={term,spec};loss=cost}
        }
      }
      if(!winner)return;
      terms.push(winner.term);best=winner.spec;
    }
    return best;
  }
  // A local radius edit must keep the path length. All profile keys are stored
  // as fractions of that length, including distant hills and banked turns.
  // Work on a short copy of the spline, then verify on the entire sketch.
  function fitLine(r,bends,index,{percent=0,stepFrom,stepScale,apexShift=0},lo,hi){
    const [start,end,angle,radius,apex]=bends[index],h=r.handles,path=r.doc.path;
    if(apexShift&&![4,-4,8,-8].includes(apexShift))return;
    if(end-start>600||!Number.isFinite(percent)||(!percent&&!apexShift)||Math.abs(percent)>50)return;
    const vars=[];
    for(let i=2;i<h.length-2;i++){
      const p=h[i];
      if(p.s<start-5||p.s>end+5||Math.abs(p.s-apex)>140)continue;
      // A moved control affects two cubic spans on either side. At the
      // boundary it can only slide along the chord, preserving that tangent.
      const left=h[i-2].s<lo+2,right=h[i+2].s>hi-2;
      if((left&&right)||h[i-1].s<lo+2||h[i+1].s>hi-2)continue;
      const span=Math.min(p.s-h[i-1].s,h[i+1].s-p.s);
      if(span<3)continue;
      const add=(a,scale)=>vars.push({i,x:scale*Math.cos(a),y:scale*Math.sin(a)});
      const slide=Math.min(4,span*.12);
      if(left||right){
        const q=h[left?i-1:i+1];
        add(Math.atan2(q.y-p.y,q.x-p.x),slide);
      }else{
        add(p.heading+Math.PI/2,Math.min(.9,span*.023));
        add(p.heading,slide);
      }
    }
    if(vars.length<2||vars.length>32)return;
    const first=vars[0].i,last=vars.at(-1).i;
    const a=Math.max(0,first-4),b=Math.min(h.length-1,last+4);
    const segment=path.slice(a,b+1);
    if(segment.some(p=>p.turn)||h[b].s-h[a].s>1500)return;
    const local=FreeDraw.blank();
    if(r.doc.bezier)local.bezier=r.doc.bezier.slice(a,b+1);
    function moved(x){
      const points=segment.slice();
      vars.forEach(({i,x:dx,y:dy},j)=>{
        const p=points[i-a];
        points[i-a]=[p[0]+x[j]*dx,p[1]+x[j]*dy];
      });
      try{return FreeDraw.build({...local,path:points})}catch{return}
    }
    const zero=vars.map(()=>0),base=moved(zero);
    if(!base)return;
    const origin=h[first-2].s-base.handles[first-2-a].s;
    if(start<origin+4||end>origin+base.length-4)return;
    const stations=Array.from({length:Math.ceil((end-start)/2)},(_,i)=>start+2*i);
    const measure=t=>stations.map(s=>Math.sign(angle)*curvature(t,s-origin));
    const values=measure(base),peak=Math.max(...values);
    const dot=(u,v)=>u.reduce((sum,x,i)=>sum+x*v[i],0);
    const add=(u,v,k)=>u.map((x,i)=>x+k*v[i]);
    // Finite differences give the sensitivity of length and signed curvature
    // to each motion. Project away the length component before fitting.
    // Moving an apex also changes which controls affect the sampled peak.
    // Recompute the local slopes after each bounded step in that case.
    function linearize(around,trial){
      const vals=measure(trial);
      const samples=vars.map((_,j)=>moved(around.map((v,i)=>i===j?v+.01:v)));
      if(samples.some(t=>!t))return;
      const len=samples.map(t=>(t.length-trial.length)*100),norm=dot(len,len);
      if(norm<1e-10)return;
      const probes=samples.map(measure);
      const gradients=vals.map((k,i)=>{
        const d=probes.map(col=>(col[i]-k)*100);
        return add(d,len,-dot(d,len)/norm);
      });
      // Prefer small changes in steering over isolated spikes in curvature.
      // P is the inverse of I + weight * D'D for the first differences D
      // of the curvature gradients. Each update adds one sample interval.
      const weight=150/(peak*peak);
      const rows=zero.map((_,i)=>zero.map((_,j)=>+(i===j)));
      const project=v=>rows.map(row=>dot(row,v));
      let penalty=zero;
      for(let i=1;i<gradients.length;i++){
        const d=add(gradients[i],gradients[i-1],-1);
        const v=project(d),scale=1/(1/weight+dot(v,d));
        for(let j=0;j<rows.length;j++)rows[j]=add(rows[j],v,-scale*v[j]);
        penalty=add(penalty,d,-weight*(vals[i]-vals[i-1]));
      }
      const smooth=project(penalty).map(v=>v*(apexShift?0:percent>0?0.6:.2));
      return {vals,gradients,len,norm,directions:gradients.map(project),smooth};
    }
    const original=linearize(zero,base);
    if(!original)return;
    function scan(t){
      let k=0,at,energy=0,variation=0,prev;
      for(let s=lo;s<hi;s+=.5){
        const v=Math.sign(angle)*curvature(t,s);
        if(v>k){k=v;at=s}
        if(prev!==undefined){
          energy+=(v-prev)**2;
          variation+=Math.abs(v-prev);
        }
        prev=v;
      }
      return {k,at,energy,variation};
    }
    const initial=scan(r);
    let best,loss=Infinity;
    const trials=apexShift?[1,.975,1.025]:[1,.85,.7,.55,.4,.3,.2];
    for(const factor of trials){
      const target=apexShift?peak*factor:peak/(1+factor*percent/100);
      const aim=stations.indexOf(apex+apexShift);
      if(aim<0&&apexShift)return;
      let x=zero,trial=base;
      for(let step=0;step<(apexShift?5:1);step++){
        const model=step?linearize(x,trial):original;
        if(!model)break;
        const {gradients,vals,len,norm}=model;
        // Scale the smoothing term too, otherwise a tiny revision can
        // reproduce the same full-strength line as the preceding preview.
        let dx=model.smooth.map(v=>v*Math.min(1,Math.abs(percent)*factor/9));
        for(let pass=0;pass<(apexShift?40:percent>0?12:1);pass++){
          const errors=vals.map((v,i)=>v+dot(gradients[i],dx)-target*(apexShift&&i!==aim ? .99 : 1));
          let i=aim;
          if(percent>0||apexShift&&Math.abs(errors[aim])<1e-6){
            i=errors.indexOf(Math.max(...errors));
            if(errors[i]<=1e-7)break;
          }
          if(i<0)break;
          const d=model.directions[i];
          dx=add(dx,d,-errors[i]/(1e-10+dot(d,gradients[i])));
          if(!apexShift&&dx.some(v=>Math.abs(v)>1.2))break;
        }
        const size=Math.max(...dx.map(Math.abs));
        if(size<1e-6)break;
        x=add(x,dx,apexShift?Math.min(.95,.85/size):1);
        const limit=apexShift?3:1.2;
        trial=undefined;
        for(let iter=0;iter<10&&x.every(v=>Math.abs(v)<=limit);iter++){
          trial=moved(x);
          if(!trial)break;
          const drift=trial.length-base.length;
          if(Math.abs(drift)<1e-9)break;
          x=add(x,len,-drift/norm);
        }
        if(!trial)break;
        if(apexShift){
          const z=measure(trial);
          if(z[aim]===Math.max(...z)&&Math.abs(z[aim]/peak-1)<.035)break;
        }
      }
      if(!trial||Math.abs(trial.length-base.length)>1e-8||trial.warning)continue;
      const shape=measure(trial);
      const change=100*(peak/Math.max(...shape)-1);
      const sampled=100*(1/(radius*Math.max(...shape.filter((_,i)=>i%2===0)))-1);
      if(shape.some((v,i)=>v<-.002&&v<values[i]-.0001))continue;
      if(apexShift){
        if(Math.abs(change)>5||Math.abs(sampled)>5||shape[aim]<Math.max(...shape)*.98)continue;
      }else if(change*percent<=0||sampled*percent<=0||Math.abs(change)<.65||
         Math.abs(change)>Math.abs(percent)*1.4)continue;
      const measured=100*(Math.round(radius*(1+sampled/100))/radius-1);
      const difference=Math.round(radius*(1+sampled/100))-radius;
      if(stepFrom!==undefined&&(Math.abs(difference)-Math.abs(stepFrom-radius))*(stepScale-1)<=0)continue;
      const cost=Math.abs(change-percent)+Math.abs(sampled-percent)+2*Math.abs(measured-percent);
      if(cost>=loss)continue;
      const next=path.slice();
      for(let i=first;i<=last;i++)next[i]=trial.doc.path[i-a];
      let checked;
      try{checked=FreeDraw.build({...r.doc,path:next})}catch{continue}
      if(checked.warning||Math.abs(checked.length-r.length)>1e-7)continue;
      const after=inspect(checked,0,true).bends;
      if(after.length!==bends.length||after.some((row,i)=>i!==index&&row.some((v,j)=>v!==bends[i][j])))continue;
      const bend=after[index];
      if(bend[2]*angle<=0||Math.abs(bend[0]-start)>12||Math.abs(bend[1]-end)>12||
         (apexShift?bend[4]!==apex+apexShift:(bend[3]-radius)*percent<=0))continue;
      // The 4 m bend list is for display. A peak landing between those
      // samples must also move in the requested direction on the actual line.
      const fine=scan(checked);
      if(apexShift){
        const shift=fine.at-initial.at;
        if(Math.abs(fine.k/initial.k-1)>.05||shift*apexShift<=0||Math.abs(shift-apexShift)>3.5)continue;
      }else if((initial.k-fine.k)*percent<=0)continue;
      // An opening should also smooth the steering transitions. Reject
      // a sharper spike even if the surveyed radius suggests improvement.
      if(percent>0&&(fine.energy>=initial.energy||fine.variation>initial.variation*1.15))continue;
      if(fine.variation>initial.variation*1.45)continue;
      loss=cost;best={checked,bend};
      if(loss<.65)break;
    }
    return best;
  }

  // Guard the two exterior secants so the profile's cubic interpolation is
  // identical outside this bend. Flat spans also work without interior keys.
  function cornerProfile(r,key,lo,hi,center,value){
    const keys=r.doc[key],length=r.length,curve=r.curves[key];
    const left=keys.findIndex(k=>k[0]*length>=lo);
    const right=keys.findLastIndex(k=>k[0]*length<=hi);
    function guard(i,dir,edge){
      const p=keys[i],q=keys[i+dir];
      const outer=keys[i-dir];
      if(outer&&outer[1]===p[1]&&curve(edge/length)===p[1])
        return [edge/length,p[1]];
      if(!q)return;
      const t=Math.min(.2,2/(length*Math.abs(p[0]-q[0])));
      return [p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])];
    }
    if(left<0||right<0)return;
    const a=guard(left,1,lo),b=guard(right,-1,hi);
    if(!a||!b||length*(b[0]-a[0])<20)return;
    const start=a[0]*length,end=b[0]*length;
    const at=Math.max(start+10,Math.min(end-10,center));
    const from=(start+Math.max(6,(at-start)*.6))/length;
    const to=(end-Math.max(6,(end-at)*.6))/length;
    const before=keys.filter(p=>p[0]<a[0]-1e-6),after=keys.filter(p=>p[0]>b[0]+1e-6);
    return [...before,a,[from,value],[to,value],b,...after];
  }

  function fitCorner(r,index,goal){
    const bends=inspect(r,0,true).bends,bend=bends[index];
    if(!bend||!goal||goal.part&&!['entry','exit'].includes(goal.part))return;
    const [start,end,angle,,apex]=bend;
    const lo=Math.max(0,start-30,bends[index-1]?.[1]??0);
    const hi=Math.min(r.length,end+30,bends[index+1]?.[0]??r.length);
    let checked=r,after=bend;
    if(goal.percent||goal.apexShift){
      if(goal.percent&&goal.apexShift)return;
      const line=fitLine(r,bends,index,goal,lo,hi);
      if(!line)return;
      checked=line.checked;after=line.bend;
    }
    // Profiles on the entry/exit can be changed without
    // retouching the opposite half. Work in the driver's turn direction.
    const mid=(start+end)/2;
    const from=goal.part==='exit'?mid:lo,to=goal.part==='entry'?mid:hi;
    const at=goal.part==='entry'?(start+mid)/2:goal.part==='exit'?(mid+end)/2:after[4];
    const was=Banking.sample(r,goal.part?at:apex);
    if(goal.widthDelta)goal={...goal,width:was.width+goal.widthDelta};
    if(goal.width!==undefined&&(!Number.isFinite(goal.width)||goal.width<3||goal.width>12))return;
    if(goal.camber!==undefined&&(!Number.isFinite(goal.camber)||Math.abs(goal.camber)>12))return;
    const doc={...checked.doc};
    for(const key of ['camber','width']){
      if(goal[key]===undefined)continue;
      const value=key==='camber'?-Math.sign(angle)*goal.camber:goal.width;
      const keys=cornerProfile(checked,key,from,to,at,value);
      if(!keys)return;
      doc[key]=keys;
    }
    let reach,lift=goal.relief;
    if(lift!==undefined){
      // Use the same tangent-preserving splice as the manual height brush.
      // Keep the transition within the chosen half and limit added grade.
      reach=Math.min(42,at-from,to-at)-.1;
      if(!Number.isFinite(lift)||Math.abs(lift)<.01||reach<8)return;
      if(goal.autoRelief){
        // The peak slope of the cubic height brush is 1.5 * height / reach.
        // Allow enough lift for both flanks to change direction even on a hill.
        const side=Math.sign(lift);
        const a=Banking.sample(checked,at-reach/2).grade,b=Banking.sample(checked,at+reach/2).grade;
        const height=(Math.max(-side*a,side*b)+.5)*reach/150;
        lift=side*Math.max(Math.abs(lift),Math.ceil(height*100)/100);
      }
      if(Math.abs(lift)>Math.min(2,.07*reach))return;
      doc.elevation=FreeDraw.lift(doc.elevation,checked,at,reach,lift);
    }
    if(goal.relief||doc.camber!==checked.doc.camber||doc.width!==checked.doc.width){
      try{checked=FreeDraw.build(doc)}catch{return}
    }
    if(checked===r||checked.warning)return;
    const now=Banking.sample(checked,at);
    if(goal.camber!==undefined&&Math.abs(now.camber+Math.sign(angle)*goal.camber)>.05||
       goal.width!==undefined&&Math.abs(now.width-goal.width)>.01)return;
    if(goal.relief){
      const base=Banking.sample(r,at);
      if(Math.abs(now.z-base.z-lift)>.01)return;
      if(goal.autoRelief&&(Banking.sample(checked,at-reach/2).grade*lift<=0||
                          Banking.sample(checked,at+reach/2).grade*lift>=0))return;
      for(let s=0;s<r.length;s++){
        const a=Banking.sample(r,s),b=Banking.sample(checked,s);
        if(Math.abs(s-at)>=reach){
          if(Math.abs(a.z-b.z)>1e-6||Math.abs(a.grade-b.grade)>1e-6)return;
        }else if(Math.abs(b.grade-a.grade)>12||Math.abs(b.grade)>50)return;
      }
    }
    if(!goal.relief&&after===bend&&Math.abs(was.camber-now.camber)<.05&&Math.abs(was.width-now.width)<.01)return;
    for(const key of ['camber','width']){
      if(goal[key]===undefined)continue;
      const c=checked.curves[key],old=r.curves[key];
      for(let s=0;s<r.length;s+=2){
        if(s>from&&s<to)continue;
        if(Math.abs(old(s/r.length)-c(s/r.length))>1e-6)return;
      }
    }
    // Recheck untouched stations in the final candidate including vertical
    // and width profiles. A sparse hand-drawn spline can have very long spans.
    if(after!==bend){
      for(let s=0;s<=r.length;s++){
        if(s>lo&&s<hi)continue;
        const a=Banking.sample(r,s),b=Banking.sample(checked,s);
        if(Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z)>1e-6||Math.abs(delta(a.heading,b.heading))>1e-6||
           Math.abs(a.grade-b.grade)>1e-6||Math.abs(a.width-b.width)>1e-6||Math.abs(a.camber-b.camber)>1e-6)return;
      }
    }
    return {checked,bend,after,lo,hi,was,now,reach,lift};
  }

  // Compare RMS curvature over the selected third. Cap peak changes independently
  // so one extreme corner cannot satisfy a request for a livelier section.
  function shapeSection(r,from,to,goal,pin){
    if(pin&&(r.handles.length!==pin.count||!r.handles[pin.first]||!r.handles[pin.last]))return;
    // No normal shift inside the selected corner or its tangent controls.
    const mask=pin?' '+Math.floor(r.handles[pin.first].s)+' s - s '+Math.ceil(r.handles[pin.last].s)+' - max 0 max 65 / 1 min *':'';
    const end=to==='finish'?r.length:to;
    if(end-from<100||!Number.isFinite(goal)||!goal)return;
    const before=metrics(r,from,end);
    if(before.rms<.0005)return;
    let best,loss=Infinity;
    for(const weight of ['k','u pi * sin 2 pow k *','u pi * sin 4 pow k *']){
      for(const size of [3,6,10,20,35,55,85,125,175]){
        const spec={from,to,right:weight+' '+(-Math.sign(goal)*size)+' *'+mask};
        let result;
        try{result=solve(r,0,spec)}catch{continue}
        const {stats,checked}=result;
        if(pin&&checked.handles.slice(pin.first,pin.last+1).some((p,i)=>{
          const old=r.handles[pin.first+i];
          return Math.hypot(old.x-p.x,old.y-p.y)>1e-6;
        }))continue;
        const delta=100*(stats.rms/before.rms-1);
        if(delta*goal<=0||Math.abs(delta)<.75||Math.abs(delta)>Math.abs(goal)*1.6||
           stats.peak>before.peak*(goal>0?1.35:1.015)||Math.abs(stats.turns-before.turns)>2||
           Math.abs(checked.length-r.length)>(end-from)*.015)continue;
        const cost=Math.abs(delta-goal);
        if(cost<loss){best={spec,delta:Math.round(delta*10)/10};loss=cost}
        if(loss<.3)return best;
      }
      if(loss<Math.abs(goal)*.25)break;
    }
    return best;
  }
  return {inspect,solve,formula,curvature,fitBends,fitCorner,bendChanges,shapeSection};
  // Resolve the same evaluator in the classic desktop script and Node.
})(typeof module!=='undefined'?require('./geometry.js'):FreeDraw,
   typeof module!=='undefined'?require('./banking.js'):Banking);
if(typeof module!=='undefined')module.exports=RoadMath;
