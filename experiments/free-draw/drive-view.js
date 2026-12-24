// Project the actual sampled centreline, wheel tracks, edges and shoulders
// into a forward-facing camera. No assets, libraries or server required.
function driveView(canvas,route,station,bank,painting,gradeMode,showHandles=true) {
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
  function project(p,d,rise=0) {
    const x=p.x-at.x-Math.sin(p.heading)*d, y=p.y-at.y+Math.cos(p.heading)*d;
    const z=FreeDraw.height(p,d)-at.z+rise;
    const forward=x*co+y*si, right=y*co-x*si;
    const depth=back+forward*cos+z*sin;
    const k=focal/Math.max(.35,depth);
    return [w*.5+right*k,horizon+(eye+forward*sin-z*cos)*k,depth];
  }
  function poly(points,color,outline=0) {
    ctx.beginPath();
    for (const [x,y] of points) ctx.lineTo(x,y);
    ctx.closePath();ctx.fillStyle=color;ctx.fill();
    if (outline) {ctx.lineWidth=outline;ctx.strokeStyle=color;ctx.stroke();}
  }
  const sky=ctx.createLinearGradient(0,0,0,horizon);
  sky.addColorStop(0,'#75afc4');sky.addColorStop(1,'#ffebc9');
  ctx.fillStyle=sky;ctx.fillRect(0,0,w,h);
  const sun=w*.73+Math.sin(at.heading)*w*.12;
  dot(ctx,sun,h*.17,h*.052,'#fff4c8','#fff4c8');
  // A panoramic desert backdrop, independent of the level reference line.
  for (let i=0;i<4;i++) {
    const ridge=[[0,h]];
    for (let x=0;x<w+5;x+=4) {
      const a=Math.atan((x-w*.5)/focal)+at.heading+i*3;
      const relief=.04*Math.sin(8*a)+.018*Math.sin(17*a)+.009*Math.sin(33*a);
      ridge.push([x,h*(.28+.053*i+relief+.19*sin)]);
    }
    poly([...ridge,[w,h]],['#d4b399','#c49372','#d8a372','#e6b982'][i]);
  }

  const rows=[];
  // Tight bends can put the next leg behind the eye. Stop the strip when
  // it returns toward the near plane instead of projecting it inside-out.
  for (let s=station-back+.6;s<station+190;s+=s<station+42 ? .95 : 2.5) {
    const p=Banking.sample(route,s,bank);
    const centre=project(p,0);
    if (s<station && centre[2]<.5) continue;
    if (centre[2]<.5 || (s>station+8 && Math.cos(p.heading-at.heading)<-.35)) break;
    const half=p.width/2;
    const row={p,centre,edges:[],verge:[],outer:[],tracks:[]};
    for (const side of [-1,1]) {
      row.edges.push(project(p,side*half));
      row.verge.push(project(p,side*(half+.9)));
      row.outer.push(project(p,side*(half+10)));
      row.tracks.push([.63,.75,1.01,1.13].map(d=>project(p,side*d)));
    }
    rows.push(row);
  }
  const quad=(a,b,j,k,color)=>poly([a[j][k],b[j][k],b.edges[k],a.edges[k]],color,.6);
  for (let i=rows.length-1;i>0;i--) {
    const a=rows[i], b=rows[i-1];
    for (let k=0;k<2;k++) {
      const grade=k?a.p.right:a.p.left;
      const light='hsl(29 56% '+(67-Math.atan(grade/40)*(k?14:8))+'%)';
      quad(a,b,'outer',k,light);
    }
  }
  // Finish the hillside before drawing the shoulder to keep the seam continuous.
  for (let i=rows.length-1;i>0;i--) {
    for (const k of [0,1]) quad(rows[i],rows[i-1],'verge',k,'#eed1a1');
  }
  for (let i=rows.length-1;i>0;i--) {
    const a=rows[i], b=rows[i-1];
    const scale=focal/Math.max(1,a.centre[2]);
    const inRoute=a.p.s>=0 && b.p.s<=route.length;
    poly([a.edges[0],a.edges[1],b.edges[1],b.edges[0]],inRoute?'#ac896a':'#caa881',1);
    for (const k of [0,1]) {
      stroke(ctx,[a.edges[k],b.edges[k]],'#80664e',Math.max(.6,.045*scale));
      const u=a.tracks[k],v=b.tracks[k];
      poly([u[0],u[3],v[3],v[0]],inRoute?'#9d7c60':'#bc9976',.6);
      poly([u[1],u[2],v[2],v[1]],inRoute?'#a78466':'#c4a07b',.6);
    }
    // Sparse fixed gravel flecks provide motion cues even on a straight.
    if (a.centre[2]<46) {
      for (let n=Math.ceil(b.p.s*5);n<a.p.s*5;n++) {
        const f=(n/5-b.p.s)/(a.p.s-b.p.s);
        const d=.5+.46*Math.sin(n*391.71);
        const q=a.edges.map(([x,y],k)=>[b.edges[k][0]*(1-f)+x*f,b.edges[k][1]*(1-f)+y*f]);
        ctx.fillStyle=n%2?'#f9d9ad60':'#5e4f433d';
        ctx.fillRect(q[0][0]+d*(q[1][0]-q[0][0]),q[0][1]+d*(q[1][1]-q[0][1]),scale*.032,scale*.012);
      }
    }
  }
  for (const {p,centre} of rows.slice().reverse()) {
    if (p.s<0 || p.s>route.length || centre[2]<2 || centre[2]>115) continue;
    const s=Math.ceil(p.s/12)*12;
    if (s>=p.s+(p.s<station+42 ? .95 : 2.5) || s>route.length) continue;
    const post=Banking.sample(route,s,bank);
    for (const d of [-1,1]) {
      const offset=d*(post.width/2+.58);
      const base=project(post,offset), top=project(post,offset,.85);
      if (base[2]<1) continue;
      const size=Math.max(1,.105*focal/base[2]);
      stroke(ctx,[base,top],'#fff3dc',size);
      stroke(ctx,[project(post,offset,.62),project(post,offset,.76)],'#954023',size);
    }
  }
  if (!showHandles) return;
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
