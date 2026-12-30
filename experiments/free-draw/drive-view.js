// Project the actual sampled centreline, wheel tracks, edges and shoulders
// into a forward-facing camera. No assets, libraries or server required.
function driveView(canvas,route,station,bank,painting,gradeMode) {
  const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);
  const ctx=canvas.getContext('2d');
  if (canvas.width!==Math.round(w*dpr) || canvas.height!==Math.round(h*dpr)) {
    canvas.width=Math.round(w*dpr); canvas.height=Math.round(h*dpr);
  }
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.lineJoin=ctx.lineCap='round';
  const at=Banking.sample(route,station,bank);
  const co=Math.cos(at.heading), si=Math.sin(at.heading);
  // Follow part of the pitch. A camera exactly parallel to the road hides
  // a sustained incline. Leave room for both handles at full banking.
  const slope=.6*Math.atan(at.grade/100), cos=Math.cos(slope), sin=Math.sin(slope);
  const focal=Math.min(w*.94,h*1.12);
  const back=Math.max(6.5,focal*at.width/Math.min(w*.60,h*.62));
  const cy=h*.51, horizon=h*.27, eye=back*(cy-horizon)/focal;
  const near=.35;
  function screen([x,y,depth]) {
    return [w*.5+x*focal/depth,horizon+y*focal/depth];
  }
  function camera(p,d,rise=0) {
    const x=p.x-at.x-Math.sin(p.heading)*d, y=p.y-at.y+Math.cos(p.heading)*d;
    const z=FreeDraw.height(p,d)-at.z+rise;
    const forward=x*co+y*si, right=y*co-x*si;
    const depth=back+forward*cos+z*sin;
    return [right,eye+forward*sin-z*cos,depth];
  }
  const project=(...args)=>screen(camera(...args));
  // Clip in camera space before dividing by depth. A hairpin can take
  // just one shoulder behind the eye, then bring the whole road back.
  function clip(points) {
    if (points.every(p=>p[2]>=near)) return points.map(screen);
    const result=[];
    let a=points.length===2?points[0]:points.at(-1);
    for (const b of points) {
      if ((a[2]>=near)!==(b[2]>=near)) {
        const t=(near-a[2])/(b[2]-a[2]);
        result.push(screen([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),near]));
      }
      if (b[2]>=near) result.push(screen(b));
      a=b;
    }
    return result;
  }
  function surface(points,color,outline) {
    const face=clip(points);
    if (face.length>=3) poly(face,color,outline);
  }
  function poly(points,color,outline=0) {
    ctx.beginPath();
    for (const [x,y] of points) ctx.lineTo(x,y);
    ctx.closePath();ctx.fillStyle=color;ctx.fill();
    if (outline) {ctx.lineWidth=outline;ctx.strokeStyle=color;ctx.stroke();}
  }
  const forest=canvas.dataset?.style==='forest';
  const sky=ctx.createLinearGradient(0,0,0,horizon);
  sky.addColorStop(0,'#75afc4');sky.addColorStop(1,forest?'#e8f1e9':'#ffebc9');
  ctx.fillStyle=sky;ctx.fillRect(0,0,w,h);
  // A distant light has a fixed world bearing and elevation. Rotate it
  // with the landscape, without translating it with the camera.
  const azimuth=.45-at.heading, up=Math.tan(.09), ahead=Math.cos(azimuth);
  const depth=ahead*cos+up*sin, radius=h*.052;
  if (depth>0) {
    const [x,y]=screen([Math.sin(azimuth),ahead*sin-up*cos,depth]);
    if (x>=-radius && x<=w+radius && y>=-radius && y<=h+radius)
      dot(ctx,x,y,radius,'#fff4c8','#fff4c8');
  }
  // Anchor ridges and the tree line to world bearings as the road turns.
  const colors=forest?['#91acb4','#698d8c','#446959','#5c7548']:['#d4b399','#c49372','#d8a372','#e6b982'];
  for (let i=0;i<4;i++) {
    const ridge=[[0,h]];
    for (let x=0;x<w+5;x+=4) {
      const a=Math.atan((x-w*.5)/focal)+at.heading+i*3;
      const relief=.04*Math.sin(8*a)+.018*Math.sin(17*a)+.009*Math.sin(33*a);
      const y=forest ? .21+.064*i+1.5*relief:.28+.053*i+relief;
      const trees=forest&&i>=2 ? .045*Math.pow(Math.abs(Math.cos(256*a)),4)*(.75+.25*Math.cos(43*a)):0;
      ridge.push([x,h*(y+.19*sin-trees)]);
    }
    poly([...ridge,[w,h]],colors[i]);
  }

  const rows=[];
  const limits=route.previewLimits??=FreeDraw.vergeLimits(route);
  // Ease out the far end rather than exposing a moving cut across the road.
  const far=station+260;
  for (let s=station-back+.6;s<far;s+=s<station+42 ? .95 : 2.5) {
    const p=Banking.sample(route,s,bank,limits);
    const centre=camera(p,0);
    const half=p.width/2;
    const row={p,centre,edges:[],verge:[],outer:[],tracks:[]};
    for (const side of [-1,1]) {
      row.edges.push(camera(p,side*half));
      const outer=Math.max(half,Math.min(half+10,p.verges[Number(side>0)]));
      row.verge.push(camera(p,side*(half+Math.min(.9,(outer-half)*.45))));
      row.outer.push(camera(p,side*outer));
      row.tracks.push([.63,.75,1.01,1.13].map(d=>camera(p,side*d)));
    }
    rows.push(row);
  }
  // Keep adjacent samples paired even across invisible stretches. On the
  // return leg of a bend, station order is no longer depth order.
  const strips=[];
  for (let i=1;i<rows.length;i++) {
    const a=rows[i], b=rows[i-1];
    const bounds=[...a.outer,...b.outer,...a.edges,...b.edges];
    if (bounds.every(p=>p[2]<near) ||
        bounds.every(p=>p[0]*focal < -w*.5*Math.max(near,p[2])) ||
        bounds.every(p=>p[0]*focal > w*.5*Math.max(near,p[2])) ||
        bounds.every(p=>p[1]*focal > (h-horizon)*Math.max(near,p[2]))) continue;
    strips.push({a,b,depth:a.centre[2]+b.centre[2],alpha:Math.min(1,(far-a.p.s)/70)});
  }
  strips.sort((a,b)=>b.depth-a.depth);
  const quad=(a,b,j,k,color)=>surface([a[j][k],b[j][k],b.edges[k],a.edges[k]],color,.6);
  for (const {a,b,alpha} of strips) {
    ctx.globalAlpha=alpha;
    for (let k=0;k<2;k++) {
      const grade=k?a.p.right:a.p.left;
      const light=(forest?'hsl(85 29% ':'hsl(29 56% ')+((forest?36:67)-Math.atan(grade/40)*(k?14:8))+'%)';
      quad(a,b,'outer',k,light);
    }
  }
  // Finish the hillside before drawing the shoulder to keep the seam continuous.
  for (const {a,b,alpha} of strips) {
    ctx.globalAlpha=alpha;
    for (const k of [0,1]) quad(a,b,'verge',k,forest?'#898567':'#eed1a1');
  }
  for (const {a,b,alpha} of strips) {
    ctx.globalAlpha=alpha;
    const scale=focal/Math.max(1,a.centre[2]);
    const inRoute=a.p.s>=0 && b.p.s<=route.length;
    surface([a.edges[0],a.edges[1],b.edges[1],b.edges[0]],forest?(inRoute?'#696a61':'#83857a'):inRoute?'#ac896a':'#caa881',1);
    for (const k of [0,1]) {
      stroke(ctx,clip([a.edges[k],b.edges[k]]),forest?'#474e3b':'#80664e',Math.max(.6,.045*scale));
      const u=a.tracks[k],v=b.tracks[k];
      surface([u[0],u[3],v[3],v[0]],forest?'#575951':inRoute?'#9d7c60':'#bc9976',.6);
      surface([u[1],u[2],v[2],v[1]],forest?'#63645d':inRoute?'#a78466':'#c4a07b',.6);
    }
    // Sparse fixed gravel flecks provide motion cues even on a straight.
    if (a.centre[2]<46 && [...a.edges,...b.edges].every(p=>p[2]>=near)) {
      const start=b.edges.map(screen), end=a.edges.map(screen);
      for (let n=Math.ceil(b.p.s*5);n<a.p.s*5;n++) {
        const f=(n/5-b.p.s)/(a.p.s-b.p.s);
        const d=.5+.46*Math.sin(n*391.71);
        const q=end.map(([x,y],k)=>[start[k][0]*(1-f)+x*f,start[k][1]*(1-f)+y*f]);
        ctx.fillStyle=n%2?'#f9d9ad60':'#5e4f433d';
        ctx.fillRect(q[0][0]+d*(q[1][0]-q[0][0]),q[0][1]+d*(q[1][1]-q[0][1]),scale*.032,scale*.012);
      }
    }
  }
  ctx.globalAlpha=1;
  for (const {a,b:{p,centre}} of strips) {
    if (p.s<0 || p.s>route.length || centre[2]<2 || centre[2]>115) continue;
    const s=Math.ceil(p.s/12)*12;
    if (s>=a.p.s || s>route.length) continue;
    const post=Banking.sample(route,s,bank);
    for (const d of [-1,1]) {
      const offset=d*(post.width/2+.58);
      const base=camera(post,offset);
      if (base[2]<1) continue;
      const size=Math.max(1,.105*focal/base[2]);
      stroke(ctx,[screen(base),project(post,offset,.85)],'#fff3dc',size);
      stroke(ctx,[project(post,offset,.62),project(post,offset,.76)],'#954023',size);
    }
  }
  // In elevation mode the gold line runs along the road. Its dashed
  // counterpart shows where the same path would lie at constant height.
  const left=project(at,-at.width/2), right=project(at,at.width/2);
  const halfSpan=(right[0]-left[0])/2;
  const active=painting?'#fff4b3':'#ffc340';
  let guide=[left,right], reference=[[left[0]-28,cy],[right[0]+28,cy]];
  if (gradeMode) {
    guide=[];reference=[];
    for (let i=0;i<=24;i++) {
      const p=Banking.sample(route,station+i*.5,bank);
      guide.push(project(p,0));
      reference.push(project(p,0,at.z-p.z));
    }
  }
  ctx.setLineDash([6,6]);
  stroke(ctx,reference,'#fff8decc',2);
  ctx.setLineDash([]);
  stroke(ctx,guide,'#193c32',8);
  stroke(ctx,guide,active,4);
  for (const [x,y] of gradeMode?[guide.at(-1)]:[left,right]) {
    dot(ctx,x,y,13,'#123c31','#fffbe6');
    for (const k of [-1,1]) stroke(ctx,[[x-4,y+3*k],[x,y+7*k],[x+4,y+3*k]],'#ffc340',2.3);
  }
  dot(ctx,w/2,cy,6,'#fff9df');
  return {at,halfSpan};
}
