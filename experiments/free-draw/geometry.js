// Metres in plan, x right and y down. Cross-section offsets are driver-right.
// Classic script for double-click/file: use. The Node probe runs this same code.
const FreeDraw = (() => {
  const format = 'contour-sketch/1';
  const fields = {
    elevation: ['Elevation', 'm', -5000, 5000],
    left: ['Left bank', '%', -100, 100],
    right: ['Right bank', '%', -100, 100],
    camber: ['Camber', '%', -100, 100],
    width: ['Width', 'm', 3, 12]
  };
  const constant = v => [[0, v], [1, v]];
  function blank() {
    return {format, path: [], elevation: constant(0), left: constant(0),
      right: constant(0), camber: constant(0), width: constant(5.5)};
  }
  function example() {
    return {...blank(),
      path: [[0,80],[78,80],[140,22],[223,82],[300,16],[375,78],[444,48],[510,48],
        {turn:1, radius:24},[438,106],[384,157],[311,123],[228,182],
        [160,132],[91,180],[0,180]],
      elevation: [[0,0],[1,-120]], left: [[0,12],[.4,50],[.62,-20],[1,10]],
      right: [[0,-24],[.4,-32],[.58,50],[.8,-35],[1,8]],
      width: [[0,5.5],[.43,5.5],[.51,8],[.59,5.5],[1,5.5]],
      camber: [[0,0],[.42,0],[.51,-8],[.61,0],[1,0]]};
  }
  function validate(doc) {
    const invalid = () => { throw Error('Open a valid Contour sketch.'); };
    if (doc?.format !== format || !Array.isArray(doc.path) || doc.path.length > 2000) invalid();
    if ('heightLength' in doc && !(Number.isFinite(doc.heightLength) && doc.heightLength>=.5 && doc.heightLength<=29000)) invalid();
    if ('keepGrade' in doc && typeof doc.keepGrade!=='boolean') invalid();
    const pair = p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite);
    doc.path.forEach((p,i) => {
      if (Array.isArray(p)) {
        if (!pair(p) || p.some(x => Math.abs(x)>50000)) invalid();
      } else if (i<2 || ![1,-1].includes(p?.turn) || !Number.isFinite(p.radius)
          || p.radius<8 || p.radius>100) invalid();
    });
    // Relative control points in metres. Missing entries use automatic tangents.
    if ('bezier' in doc) {
      if (!Array.isArray(doc.bezier) || doc.bezier.length>doc.path.length) invalid();
      doc.bezier.forEach((arms,i)=>{
        if (arms===null) return;
        if (!Array.isArray(doc.path[i]) || !Array.isArray(arms) || arms.length!==3 ||
            typeof arms[2]!=='boolean' || !arms.slice(0,2).every(v=>v===null ||
              (pair(v) && Math.hypot(...v)<=29000))) invalid();
      });
    }
    for (const [key,[,,lo,hi]] of Object.entries(fields)) {
      const a = doc[key];
      // Both 3D tools may record one key every two metres along a 29 km route.
      const maxKeys=key==='camber'||key==='elevation'?16000:500;
      if (!Array.isArray(a) || a.length<2 || a.length>maxKeys || a[0]?.[0]!==0 || a.at(-1)?.[0]!==1) invalid();
      a.forEach((p,i) => {
        const tangent=key==='elevation' && Array.isArray(p) && p.length===3 && p.every(Number.isFinite);
        if ((!pair(p) && !tangent) || (i && p[0]-a[i-1][0]<1e-6)) invalid();
        // On a short mountain road the absolute height in metres per km
        // can be large even when the driving surface is completely flat.
        if (key==='elevation' && doc.heightLength) {
          if (Math.abs(p[1]*doc.heightLength/1000)>10000.000001)
            throw Error('Keep the whole profile between −10,000 and 10,000 m.');
        } else if (p[1]<lo || p[1]>hi) invalid();
      });
    }
    return doc;
  }

  // Shape-preserving cubic slopes flatten at local extrema. A straight line
  // between endpoints stays exactly straight, including a constant descent.
  function profile(keys) {
    const slopes = keys.slice(1).map(([x,y],i) => (y-keys[i][1])/(x-keys[i][0]));
    const tangent = keys.map((key,i) => {
      const a = slopes[i-1], b = slopes[i];
      // Splitting an existing hill must retain its derivative at both
      // ends of each untouched span. Limit stored tangents if a later
      // graph edit changes a neighbour or introduces a new extremum.
      if (key.length===3) {
        const left=a??b, right=b??a;
        if (left*right<=0 || key[2]*left<=0) return 0;
        return Math.sign(left)*Math.min(Math.abs(key[2]),3*Math.min(Math.abs(left),Math.abs(right)));
      }
      if (!i) return b;
      if (i===slopes.length) return a;
      return a*b>0 ? 2*a*b/(a+b) : 0;
    });
    function evaluate(t,derivative) {
      let l=0, r=keys.length-1;
      while (l+1<r) {
        const m=(l+r)>>1;
        if (keys[m][0] <= t) l=m; else r=m;
      }
      const h=keys[r][0]-keys[l][0], u=(t-keys[l][0])/h;
      if (derivative) return 6*u*(1-u)*slopes[l]+(1-u)*(1-3*u)*tangent[l]+u*(3*u-2)*tangent[r];
      return cubic(keys[l][1], keys[r][1], h*tangent[l], h*tangent[r], u);
    }
    const value=t=>evaluate(t,false);
    value.derivative=t=>evaluate(t,true);
    return value;
  }
  function cubic(a,b,da,db,t) {
    return a+(b-a)*t*t*(3-2*t)+t*(1-t)*((1-t)*da-t*db);
  }

  // A side-view drag displaces height, not grade. Add a smooth bump with
  // zero displacement and zero slope at both ends. Work from the original
  // curve on every move so event rate has no effect on the finished hill.
  function lift(keys,route,station,radius,metres) {
    const {length,curves:{elevation}}=route;
    if (!length || !metres || radius<=0) return keys;
    const centre=station/length, span=radius/length;
    const lo=centre-span<1e-6?0:centre-span;
    const hi=centre+span>1-1e-6?1:centre+span;
    // Leave a short unmodified interval at either edge. Otherwise the
    // monotonicity limiter at a sharp crest can flatten an approach too.
    const reach=span-Math.max(span*.01,2e-6);
    const delta=metres*1000/length;
    const before=keys.filter(([t])=>t<lo-1e-6);
    const after=keys.filter(([t])=>t>hi+1e-6);
    // Freeze the old tangents on both sides of the splice, including the
    // nearest untouched controls. A new crest must not move a distant one.
    const original=t=>[t,elevation(t),elevation.derivative(t)];
    if (before.length) before[before.length-1]=original(before.at(-1)[0]);
    if (after.length) after[0]=original(after[0][0]);
    const positions=[lo,hi,centre];
    for (let i=-4;i<=4;i++) {
      const t=centre+i*reach/4;
      if (lo<t && t<hi) positions.push(t);
    }
    for (const [t] of keys) if (lo<t && t<hi) positions.push(t);
    const changed=[];
    for (let t of positions.sort((a,b)=>a-b)) {
      if (hi-t<1e-6) t=hi;
      if (changed.length && t-changed.at(-1)[0]<1e-6) continue;
      const u=(t-centre)/reach, d=Math.min(1,Math.abs(u));
      const z=elevation(t)+delta*(1-d)*(1-d)*(1+2*d);
      const tangent=elevation.derivative(t)-delta*6*u*(1-d)/reach;
      changed.push([t,z,tangent]);
    }
    return [...before,...changed,...after];
  }

  // Record absolute mouse heights on a distance grid. Interpolate skipped
  // cells on fast drags and let the last pass win when the pen doubles back.
  function drawElevation(route,span) {
    const {length,curves:{elevation},doc}=route;
    const detailSpacing=Math.min(2,Math.max(.1,span/80));
    const count=Math.ceil(length/Math.max(detailSpacing,span/240));
    const step=length/count, samples=[];
    let first=count,last=0,previous;
    function add(station,metres) {
      const x=Math.max(0,Math.min(count,station/step));
      const i=Math.round(x), z=metres*1000/length;
      if (previous && previous.x!==x) {
        const a=Math.ceil(Math.min(x,previous.x)), b=Math.floor(Math.max(x,previous.x));
        for (let k=a;k<=b;k++)
          samples[k]=previous.z+(z-previous.z)*(k-previous.x)/(x-previous.x);
      }
      // Store a grid crossing once. Several events can fall in the same
      // cell, especially on a full-stage view. Keep the live tip separate.
      if (samples[i]===undefined || x===i) samples[i]=z;
      first=Math.min(first,i);last=Math.max(last,i);
      previous={x,z,i};
    }
    const value=i=>i===previous.i?previous.z:samples[i];
    function smooth(i) {
      // A symmetric filter softens hand jitter without shifting the ends.
      const r=Math.min(i-first,last-i,2);
      if (!r || i===previous.i) return value(i);
      if (r===1) return (value(i-1)+2*value(i)+value(i+1))/4;
      return (value(i-2)+4*value(i-1)+6*value(i)+4*value(i+1)+value(i+2))/16;
    }
    function finish() {
      if (first>last) return doc.elevation;
      // Ease back to the old road on both sides. A big vertical gap needs
      // more room than a small correction. Keep untouched endpoints fixed.
      const delta=i=>value(i)-elevation(i/count);
      const blend=i=>{
        const distance=Math.max(Math.min(20,span/8),Math.abs(delta(i))*length*.003);
        return Math.max(4,Math.ceil(Math.min(distance,Math.max(span,20))/step));
      };
      const a=Math.max(0,first-blend(first)), b=Math.min(count,last+blend(last));
      const keys=doc.elevation.filter(([t])=>t<a/count-1e-6);
      const anchor=t=>[t,elevation(t),elevation.derivative(t)];
      if (keys.length) keys[keys.length-1]=anchor(keys.at(-1)[0]);
      for (let i=a;i<=b;i++) {
        const t=i/count;
        if (i>=first && i<=last) keys.push([t,smooth(i)]);
        else if (i===a || i===b) keys.push(anchor(t));
        else {
          const edge=i<first?first:last;
          const u=i<first?(i-a)/(first-a):(b-i)/(b-last);
          keys.push([t,elevation(t)+delta(edge)*u*u*(3-2*u)]);
        }
      }
      const after=doc.elevation.filter(([t])=>t>b/count+1e-6);
      if (after.length) after[0]=anchor(after[0][0]);
      return [...keys,...after];
    }
    return {add,finish};
  }

  // Keep the original sampled cubic until a handle moves. Check the
  // coordinates on reload so stale indices cannot hide unrelated edits.
  function layoutFor(doc) {
    const {path,inserted,bezier=[]}=doc;
    if(!Array.isArray(inserted)||!inserted.length)return plan(path,bezier);
    const marks=new Set(inserted.filter(i=>Number.isInteger(i)&&i>0&&i<path.length-1&&Array.isArray(path[i])&&!bezier[i]));
    let base;
    try{base=plan(path.filter((_,i)=>!marks.has(i)),bezier.filter((_,i)=>!marks.has(i)))}
    catch{return plan(path,bezier)}
    const handles=[];
    let j=0, sample=0;
    for(let i=0;i<path.length;i++){
      if(!marks.has(i)){handles.push(base.handles[j++]);continue}
      const [x,y]=path[i];
      while(sample<base.line.length&&base.line[sample].s<base.handles[j].s){
        const p=base.line[sample++];
        if(p.s>handles.at(-1).s&&p.x===x&&p.y===y){handles.push(p);break}
      }
      if(handles.length!==i+1)return plan(path,bezier);
    }
    const arms=handles.map((p,i)=>{
      if(!marks.has(i))return base.arms[base.handles.indexOf(p)];
      const j=base.line.indexOf(p), a=base.line[j-1], b=base.line[j+1];
      const angle=Math.atan2(b.y-a.y,b.x-a.x);
      return [i-1,i+1].map(k=>{
        const d=(handles[k].s-p.s)/3;
        return [d*Math.cos(angle),d*Math.sin(angle)];
      });
    });
    return {...base,handles,arms,inserted:[...marks]};
  }

  function insertPoint(route,x,y,tolerance){
    let best=tolerance, point;
    for(const p of route.line){
      const d=Math.hypot(p.x-x,p.y-y);
      if(d<best){point=p;best=d}
    }
    if(!point)throw Error('Click closer to the road centre line.');
    const index=route.handles.findIndex(p=>p.s>=point.s);
    if(index<1||route.handles[index].s-point.s<.5||point.s-route.handles[index-1].s<.5)
      throw Error('Click between two points, away from the ends.');
    if(route.doc.path[index].turn)throw Error('Drag the gold point to resize a fixed hairpin.');
    const path=route.doc.path.slice();
    path.splice(index,0,[point.x,point.y]);
    const inserted=(route.inserted||[]).map(i=>i>=index?i+1:i);
    inserted.push(index);
    const doc={...route.doc,path,inserted};
    if(doc.bezier){
      doc.bezier=doc.bezier.slice();
      doc.bezier.splice(index,0,null);
    }
    return {doc,index};
  }

  function plan(path,bezier=[]) {
    const arms=path.map((_,i)=>bezier[i]?.slice(0,2)??[null,null]);
    const line=[], handles=[];
    let length=0, heading;
    function push(x,y) {
      const last=line.at(-1);
      if (last) {
        const gap=Math.hypot(x-last.x,y-last.y);
        if (gap<.05) throw Error('Separate overlapping points or ease the reversal.');
        length+=gap;
        if (length>29000) throw Error('This sketch exceeds 29 km.');
      }
      line.push({x,y,s:length});
    }
    for (let i=0;i<path.length;i++) {
      const p=path[i], start=line.at(-1);
      if (!i) push(...p);
      else if (p.turn) {
        // Analytic semicircle with fixed radius and tangent entry and exit.
        const r=p.radius, sign=p.turn, n=2*Math.ceil(Math.PI*r/3);
        for (let k=1;k<=n;k++) {
          const theta=heading+sign*Math.PI*k/n;
          push(start.x+sign*r*(Math.sin(theta)-Math.sin(heading)),
               start.y+sign*r*(Math.cos(heading)-Math.cos(theta)));
        }
        heading+=sign*Math.PI;
      } else {
        const dx=p[0]-start.x, dy=p[1]-start.y, d=Math.hypot(dx,dy);
        if (d<.5) throw Error('Leave at least half a metre between points.');
        const dir=Math.atan2(dy,dx), next=path[i+1];
        if (i===1) heading=dir;
        let end=dir;
        if (Array.isArray(next)) {
          const out=Math.atan2(next[1]-p[1],next[0]-p[0]);
          end=dir+Math.atan2(Math.sin(out-dir),Math.cos(out-dir))/2;
        }
        // Hermite derivatives are three times the signed Bézier offsets.
        // A clicked corner follows the chord on each unextended side.
        const derivative=(entry,side,angle)=>{
          if(!entry)return [d*Math.cos(angle),d*Math.sin(angle)];
          return entry[side]?.map(v=>v*(side?3:-3))??[dx,dy];
        };
        const a=derivative(bezier[i-1],1,heading), b=derivative(bezier[i],0,end);
        if(!bezier[i-1]&&!path[i-1].turn)arms[i-1][1]=a.map(v=>v/3);
        if(!bezier[i])arms[i][0]=b.map(v=>-v/3);
        const custom=bezier[i-1]||bezier[i];
        const span=custom?Math.max(d,Math.hypot(...a),Math.hypot(...b),
          Math.hypot(3*dx-a[0]-b[0],3*dy-a[1]-b[1])):d;
        const count=Math.ceil(span/1.4);
        for (let k=1;k<=count;k++) {
          const x=cubic(start.x,p[0],a[0],b[0],k/count);
          const y=cubic(start.y,p[1],a[1],b[1],k/count);
          if(custom&&k<count&&(Math.hypot(x-line.at(-1).x,y-line.at(-1).y)<.05 ||
              Math.hypot(x-p[0],y-p[1])<.05))continue;
          push(x,y);
        }
        heading=bezier[i]?Math.atan2(b[1],b[0]):end;
      }
      handles.push(line.at(-1));
    }
    return {line,handles,arms,length};
  }

  // Tilt the reference line through the two ends. Each existing hill key
  // keeps its vertical distance from that line, including keys from 3D.
  function setHeights(doc,length,start,finish) {
    if (!(length>0) || ![start,finish].every(Number.isFinite))
      throw Error('Draw a road and enter both heights in metres.');
    const keys=doc.elevation, first=keys[0][1], last=keys.at(-1)[1];
    const a=start*1000/length, b=finish*1000/length;
    const tilt=(b-a)-(last-first);
    const elevation=keys.map(([t,z,slope])=>{
      const y=t===0?a:t===1?b:a+(z-first)+t*tilt;
      return slope===undefined?[t,y]:[t,y,slope+tilt];
    });
    return {...doc,elevation,heightLength:length,keepGrade:false};
  }

  function fullSlope(doc,grade) {
    const start=doc.elevation[0][1];
    const elevation=[[0,start],[1,start+10*grade]];
    return doc.heightLength?{...doc,elevation,keepGrade:true}:{...doc,elevation};
  }

  // Ordinary sketches preserve grade as the plan changes. After an explicit
  // height edit, preserve metres instead. Keep the reference length even if
  // the path is briefly reduced to one point.
  function resizeProfile(doc,length) {
    const ratio=doc.heightLength/length;
    const offset=doc.keepGrade?doc.elevation[0][1]*(ratio-1):0;
    const scale=doc.keepGrade?1:ratio;
    const elevation=doc.elevation.map(([t,z,m])=>{
      const value=z*scale+offset;
      return m===undefined?[t,value]:[t,value,m*scale];
    });
    return {...doc,elevation,heightLength:length};
  }

  // Elevations in the saved recipe are metres per km of plan distance.
  // All layers share the same fraction of true sampled horizontal length.
  function build(doc) {
    validate(doc);
    const layout=layoutFor(doc), {line,length}=layout;
    if('inserted' in doc&&!layout.inserted){
      doc={...doc};
      delete doc.inserted;
    }
    if (length && doc.heightLength && doc.heightLength!==length)
      doc=validate(resizeProfile(doc,length));
    const curves=Object.fromEntries(Object.keys(fields).map(k => [k,profile(doc[k])]));
    for (const p of line) {
      p.t=length ? p.s/length : 0;
      for (const k of Object.keys(fields)) p[k]=curves[k](p.t);
      p.z=p.elevation*length/1000;
    }
    const cells=new Map();
    let warning='', peak=0;
    line.forEach((p,i) => {
      const a=line[i-1] || p, b=line[i+1] || p;
      const dx=b.x-a.x, dy=b.y-a.y;
      p.heading=Math.atan2(dy,dx);
      p.grade=(b.z-a.z)*100/(b.s-a.s || 1);
      peak=Math.max(peak,Math.abs(p.grade));
      if (i && i<line.length-1) {
        const area=(p.x-a.x)*(b.y-p.y)-(p.y-a.y)*(b.x-p.x);
        const k=2*area/((p.s-a.s)*(b.s-p.s)*Math.hypot(dx,dy));
        if (!Number.isFinite(k) || Math.abs(k)*(p.width/2+.3)>.9)
          p.issue='Tight inside edge';
      }
      const x=Math.floor(p.x/13), y=Math.floor(p.y/13);
      for (let u=x-1;u<=x+1;u++) for (let v=y-1;v<=y+1;v++) {
        for (const q of cells.get(u+','+v) || []) {
          const gap=(p.width+q.width)/2;
          if (p.s-q.s>gap*1.6 && Math.hypot(p.x-q.x,p.y-q.y)<gap+.5)
            p.issue=q.issue='Possible overlap';
        }
      }
      const id=x+','+y;
      if (!cells.has(id)) cells.set(id,[]);
      cells.get(id).push(p);
    });
    const issue=line.find(p=>p.issue);
    if(issue)warning=issue.issue+' near '+Math.round(issue.s)+' m';
    return {...layout, curves, peak, warning, doc};
  }
  // The first chord keeps its direction, preserving the previous cubic.
  function stretch(route,station,factor){
    const from=route.handles.findIndex(p=>p.s>=station);
    if(from<0||from>=route.handles.length-1)throw Error('Move back before the last point.');
    const {x,y}=route.handles[from];
    const path=route.doc.path.map((p,i)=>{
      if(i<=from)return p;
      if(p.turn){
        if(p.radius*factor>100)throw Error('A fixed hairpin would exceed 100 m radius.');
        return {...p,radius:p.radius*factor};
      }
      return [x+(p[0]-x)*factor,y+(p[1]-y)*factor];
    });
    const doc={...route.doc,path};
    if(doc.bezier)doc.bezier=doc.bezier.map((entry,i)=>!entry||i<from?entry:
      entry.map((v,side)=>side===2||!v||(i===from&&!side)?v:v.map(n=>n*factor)));
    return {doc,from,to:path.length-1};
  }

  function alignWidth(route,{doc,from,to}){
    if(!route.doc.width.some(p=>p[1]!==route.doc.width[0][1]))return doc;
    // Keep width keys on the same parts of the road as the finish moves.
    const join=route.handles[from].s;
    const end=route.handles[to].s;
    const {length,handles}=layoutFor(doc);
    const delta=handles[to].s-end;
    const width=route.doc.width.map(([t,w])=>{
      const s=t*route.length;
      const mapped=s<=join?s:s>=end?s+delta:s+delta*(s-join)/(end-join);
      return [t===1?1:mapped/length,w];
    });
    return {...doc,width};
  }

  // The warning belongs to a sampled point, often just inside the short
  // span between two controls. Try spreading that span or easing its ends.
  // Each accepted edit must remove a warning without moving one elsewhere.
  function repairEdges(route){
    const tight=p=>p.issue==='Tight inside edge';
    if(!route.line.some(tight))throw Error('There are no tight inside edges to repair.');
    const key=p=>p.issue+'@'+p.x+','+p.y;
    let checked=route, attempts=0;
    const moved=new Set();
    const tried=new Set();
    const sites=[];
    // Bound synchronous work even on a 29 km sketch with many reversals.
    const budget=Math.max(16,Math.min(128,Math.floor(400000/route.line.length)));
    while(attempts<budget){
      const {doc,handles,line}=checked;
      const issue=line.find(p=>tight(p)&&!tried.has(key(p)));
      if(!issue)break;
      const end=handles.findIndex(p=>p.s>=issue.s);
      const existing=new Set(line.filter(p=>p.issue).map(key));
      const path=doc.path;
      const movable=i=>i>0&&i<path.length-1&&!path[i].turn&&
        !path[i+1].turn&&!path[i+2]?.turn&&!moved.has(i);
      const span=[end-1,end];
      const controls=span.filter(movable);
      for(const p of line)if(tight(p)&&p.s>handles[end-1].s&&p.s<=handles[end].s)tried.add(key(p));
      if(!controls.length||path[end].turn)continue;
      const a=handles[end-1],b=handles[end];
      const length=Math.hypot(b.x-a.x,b.y-a.y);
      const limit=Math.min(4,length*.35);
      search:for(const distance of [.25,.5,.75,1,1.25,1.5,2,2.5,3,4]){
        if(distance>limit||attempts>=budget)break;
        for(const spread of [true,false]){
          const next=path.slice();
          for(const i of controls){
            const p=handles[i],left=handles[i-1],right=handles[i+1];
            const sign=i===end?1:-1;
            const x=spread?sign*(b.x-a.x):(left.x+right.x)/2-p.x;
            const y=spread?sign*(b.y-a.y):(left.y+right.y)/2-p.y;
            const scale=distance/Math.max(.001,Math.hypot(x,y));
            next[i]=[p.x+x*scale,p.y+y*scale];
          }
          attempts++;
          let candidate;
          try{candidate=build({...doc,path:next})}catch{continue}
          if(candidate.inserted?.length!==checked.inserted?.length)continue;
          if(candidate.peak>50&&candidate.peak>route.peak+.01)continue;
          const problems=candidate.line.filter(p=>p.issue);
          if(problems.some(p=>!existing.has(key(p))))continue;
          if(problems.some(p=>key(p)===key(issue)))continue;
          for(const i of controls)moved.add(i);
          sites.push(Math.round(issue.s));
          checked=candidate;
          break search;
        }
      }
    }
    if(!moved.size)throw Error('I couldn’t safely ease these edges with small point moves. Use Show on map and spread the nearby points.');
    const indexes=[...moved];
    const shift=Math.max(...indexes.map(i=>Math.hypot(checked.handles[i].x-route.handles[i].x,
      checked.handles[i].y-route.handles[i].y)));
    return {checked,sites,shift,points:moved.size,remaining:checked.line.some(tight),
      from:Math.max(0,Math.min(...indexes)-2),to:Math.min(route.handles.length-1,Math.max(...indexes)+2)};
  }

  function previewBends(route,station,target,count){
    const key=p=>p.issue+'@'+p.x+','+p.y;
    const existing=new Set(route.line.filter(p=>p.issue).map(key));
    let problem;
    for(const fraction of [1,.75,.5,.25]){
      const factor=1+(target-1)*fraction;
      try{
        const fit=count?openBends(route,station,factor,count):stretch(route,station,factor);
        const checked=build(alignWidth(route,fit));
        const added=checked.line.find(p=>p.issue&&!existing.has(key(p)));
        if(added)throw Error(added.issue+' near '+Math.round(added.s)+' m.');
        if(checked.peak>50&&checked.peak>route.peak+.01)
          throw Error('Shortening the road would increase peak grade to '+checked.peak.toFixed(1)+'%.');
        return {...fit,doc:checked.doc,checked,factor};
      }catch(error){problem=error}
    }
    throw Error('No safe preview at the requested or smaller sizes. '+problem.message);
  }

  // Fit signed inverse radii on the control polygon. A cubic span depends
  // on both neighbouring handles, so leave two fixed handles at each join.
  function openBends(route,station,factor,count) {
    const {handles:h,doc}=route;
    const path=doc.path.map(p=>Array.isArray(p)?p.slice():p);
    const start=h.findIndex(p=>p.s>=station-1e-7);
    const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
    function curvature(i) {
      const a=path[i-1], b=path[i], c=path[i+1];
      return 2*((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))/
        (distance(a,b)*distance(b,c)*distance(a,c));
    }
    // A native semicircle derives its position from its entry. Stop before
    // it so a change in approach cannot move the rest of the road.
    const pin=path.findIndex((p,i)=>i>start&&p.turn);
    const end=pin<0?path.length:pin;
    const first=start<0?end:start+(path[start].turn?3:2), bends=[];
    let last, previous=0;
    // Keep the final approach heading fixed when a semicircle follows.
    const stop=pin<0?end-1:end-2;
    for(let i=first;i<stop;i++){
      const k=curvature(i);
      if(Math.abs(k)<.001)continue;
      if(k*previous<=0||h[i].s-h[last].s>100&&i>last+1){
        if(bends.length===count)break;
        bends.push(i);
      }
      last=i;
      previous=k;
    }
    if(!bends.length)throw Error('No editable bends ahead before the finish or a fixed hairpin. Move back a little or try after the hairpin.');
    // Minimise radius error while penalising shifts of the original points.
    // Include the shoulders in the cost to avoid concentrating curvature
    // just outside the requested range. Never reverse a distinct turn.
    // Signed curvature at both ends of the same cubic used in plan().
    // The end tangent bisects the incoming and outgoing directions.
    function ends(i){
      const dir=j=>Math.atan2(path[j+1][1]-path[j][1],path[j+1][0]-path[j][0]);
      const d=distance(path[i],path[i+1]), angle=dir(i);
      const half=x=>Math.atan2(Math.sin(x),Math.cos(x))/2;
      const a=i>0&&Array.isArray(path[i-1])?half(angle-dir(i-1)):0;
      const b=i+2<end?half(dir(i+1)-angle):0;
      const shared=2*Math.sin(a+b);
      return [(6*Math.sin(a)-shared)/d,(6*Math.sin(b)-shared)/d];
    }
    const original=new Map();
    for(let i=first-2;i<=last+1&&i<end-1;i++){
      original.set(i,{k:i>=first-1?curvature(i):0,limits:ends(i)});
    }
    function cost(lo,hi){
      let sum=0;
      for(let i=lo;i<=hi;i++)sum+=(distance(path[i],doc.path[i])/60)**2;
      for(let j=lo-2;j<=hi+1;j++){
        const ref=original.get(j);
        if(!ref)continue;
        if(j>=lo-1&&Math.abs(ref.k)>=.001&&ref.k*curvature(j)<=0)return Infinity;
        const limits=ends(j);
        for(let side=0;side<2;side++){
          const k=limits[side],old=ref.limits[side];
          const target=j+side<first||j+side>last?old:old/factor;
          const excess=Math.max(0,Math.abs(k)-Math.abs(old));
          sum+=((k-target)/.015)**2+8*(excess/.015)**2;
        }
      }
      return sum;
    }
    // Move neighbouring handles together first. Moving a single handle on
    // a densely sampled arc mostly transfers curvature to its neighbours.
    for(let step=8;step>=.015;step/=2){
      for(const radius of [16,8,4,2,1]){
        for(let i=first;i<=last;i+=Math.max(1,radius/2)){
          const lo=Math.max(first,i-radius+1),hi=Math.min(last,i+radius-1);
          for(let axis=0;axis<2;axis++){
            const base=path.slice(lo,hi+1).map(p=>p[axis]);
            function move(delta){
              for(let j=lo;j<=hi;j++){
                const w=.5+.5*Math.cos(Math.PI*(j-i)/radius);
                path[j][axis]=base[j-lo]+delta*w;
              }
            }
            let best=0, score=cost(lo,hi);
            for(const delta of [-step,step]){
              move(delta);
              const trial=cost(lo,hi);
              if(trial<score){score=trial;best=delta}
            }
            move(best);
          }
        }
      }
    }
    const from=first-2,to=Math.min(end-1,last+2);
    return {doc:{...doc,path},count:bends.length,from,to,last};
  }

  // Sample signed heading changes on a metre grid. A wrapped heading
  // must not turn a small bend past north into a full reverse lock.
  function bankTurns({line,length},degrees) {
    const n=Math.max(2,Math.ceil(length/6));
    const limit=100*Math.tan(degrees*Math.PI/180);
    let cursor=0;
    const angles=Array.from({length:n+1},(_,i)=>{
      while(cursor<line.length-1&&line[cursor].s<i*length/n)cursor++;
      const a=line[Math.max(0,cursor-1)], b=line[cursor];
      const d=b.heading-a.heading;
      return a.heading+Math.atan2(Math.sin(d),Math.cos(d))*(i*length/n-a.s)/(b.s-a.s||1);
    });
    const turns=angles.map((a,i)=>{
      const d=a-angles[Math.max(0,i-1)];
      return Math.atan2(Math.sin(d),Math.cos(d));
    });
    return turns.map((_,i)=>{
      const bend=turns.slice(Math.max(1,i-1),i+3).reduce((a,b)=>a+b,0);
      return [i/n,i&&i<n?-limit*Math.max(-1,Math.min(1,bend/.8)):0];
    });
  }

  // In the sketch preview the old fixed strip could extend right through
  // the centre of a hairpin. Cap each ray at the nearest road bisector,
  // including the return leg. Compute lazily once per drawing in 3D.
  function vergeLimits(route) {
    const {line}=route, size=36, cells=new Map();
    for(const p of line){
      const key=Math.floor(p.x/size)+','+Math.floor(p.y/size);
      if(!cells.has(key))cells.set(key,[]);
      cells.get(key).push(p);
    }
    const limits=line.map(p=>{
      const x=Math.floor(p.x/size),y=Math.floor(p.y/size);
      const nx=-Math.sin(p.heading),ny=Math.cos(p.heading);
      const result=[16,16];
      for(let u=x-1;u<=x+1;u++)for(let v=y-1;v<=y+1;v++){
        for(const q of cells.get(u+','+v)||[]){
          const dx=q.x-p.x,dy=q.y-p.y,along=dx*nx+dy*ny;
          if(Math.abs(along)<1e-5)continue;
          const i=Number(along>0);
          result[i]=Math.min(result[i],.92*(dx*dx+dy*dy)/(2*Math.abs(along)));
        }
      }
      return result;
    });
    for(const step of [1,-1]){
      for(let i=step>0?1:line.length-2;i>=0&&i<line.length;i+=step){
        const gap=.55*Math.abs(line[i].s-line[i-step].s);
        for(const k of [0,1])limits[i][k]=Math.min(limits[i][k],limits[i-step][k]+gap);
      }
    }
    return limits;
  }

  function height(p, offset) {
    const edge=p.width/2, d=Math.abs(offset);
    const slope=offset<0 ? p.left : p.right;
    return p.z+Math.min(d,edge)*Math.sign(offset)*p.camber/100
      + Math.max(0,d-edge-.9)*slope/100;
  }
  return {blank,example,fields,constant,profile,build,insertPoint,repairEdges,previewBends,openBends,bankTurns,vergeLimits,height,lift,drawElevation,setHeights,fullSlope};
})();
if (typeof module!=='undefined') module.exports=FreeDraw;
