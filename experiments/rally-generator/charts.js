// Shared drawing primitives for Free Draw's forward projection.
function stroke(ctx,points,color,width=1) {
  ctx.beginPath();
  for (const [x,y] of points) ctx.lineTo(x,y);
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
}
function dot(ctx,x,y,r,fill,border) {
  ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fillStyle=fill;ctx.fill();
  if (border) {ctx.strokeStyle=border;ctx.lineWidth=2;ctx.stroke();}
}
function surface(canvas) {
  const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(2,devicePixelRatio);
  if (canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)) {
    canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  }
  const ctx=canvas.getContext('2d');
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  ctx.lineCap=ctx.lineJoin='round';
  return {ctx,w,h};
}
function review(route) {
  const {line,handles}=route, turns=[];
  let up=0,down=0,length=0;
  line[0].d=0;
  for (let i=1;i<line.length;i++) {
    const p=line[i], a=line[i-1], dz=p.z-a.z;
    up+=Math.max(0,dz);down-=Math.min(0,dz);
    length+=Math.hypot(p.s-a.s,dz);p.d=length;
  }
  let current;
  for (let i=1;i<handles.length;i++) {
    const a=handles[i-1], b=handles[i], angle=b.heading-a.heading;
    const delta=Math.atan2(Math.sin(angle),Math.cos(angle));
    if (Math.abs(delta)<.0001) {current=null;continue;}
    if (!current || current.angle*delta<0) {
      current={start:a,end:b,angle:0,radius:Infinity};
      turns.push(current);
    }
    current.angle+=delta;
    current.end=b;
    current.radius=Math.min(current.radius,(b.s-a.s)/Math.abs(delta));
  }
  const bends=turns.filter(t=>Math.abs(t.angle)>8*Math.PI/180);
  for (const b of bends) {
    b.kind=Math.abs(b.angle)>=140*Math.PI/180?2:b.radius<55?1:0;
    b.hint=['Bend','Tight','Hairpin'][b.kind]+(b.angle>0?' right':' left');
  }
  return {route,up,down,length,bends};
}
function locate(stage,distance) {
  const {line}=stage.route;
  let a=0,b=line.length-1;
  while (b-a>1) {
    const m=(a+b)>>1;
    if (line[m].d>distance) b=m; else a=m;
  }
  const p=line[a],q=line[b];
  return Banking.sample(stage.route,p.s+(q.s-p.s)*(distance-p.d)/(q.d-p.d));
}
function profile(canvas,stage,distance,p) {
  const {ctx,w,h}=surface(canvas), pts=stage.route.handles;
  let hi=-Infinity,lo=Infinity;
  for (const a of pts) {hi=Math.max(hi,a.z);lo=Math.min(lo,a.z);}
  const x=d=>w*d/stage.length, y=z=>8+(hi-z)*(h-31)/Math.max(1,hi-lo);
  const path=pts.map(a=>[x(a.d),y(a.z)]);
  ctx.beginPath();ctx.moveTo(0,h-20);
  for (const a of path) ctx.lineTo(...a);
  ctx.lineTo(w,h-20);ctx.fillStyle='#dceae0';ctx.fill();
  const step=1000*Math.max(.5,Math.ceil(stage.length/(w/74)/500)/2);
  ctx.font='12px Segoe UI';ctx.fillStyle='#536c63';
  function label(d,align) {
    ctx.textAlign=align;
    const u=x(d);
    stroke(ctx,[[u,6],[u,h-19]],'#a2b3a955');
    ctx.fillText(+(d/1000).toFixed(1)+' km',u,h-4);
  }
  label(0,'left');label(stage.length,'right');
  for (let d=step;d<stage.length && x(d)<w-65;d+=step) label(d,'center');
  stroke(ctx,path,'#267465',2);
  const u=Math.max(5,Math.min(w-5,x(distance)));
  stroke(ctx,[[u,3],[u,h-19]],'#b37104',1.5);
  dot(ctx,u,y(p.z),4.5,'#ffbe40','#254c42');
}
// Schematic contour paper, intentionally independent of the road and height data.
function paper(ctx,w,h) {
  ctx.fillStyle='#eeeee3';ctx.fillRect(0,0,w,h);
  for (let j=-9;j<h/13+10;j++) {
    const path=[];
    for (let x=-4;x<w+6;x+=5) {
      const y=j*13+32*Math.sin(.009*x+.088*j)+21*Math.cos(x*.015-j*.12)+
        35*Math.sin(x*.004-j*.13)+5*Math.cos(x*.038+j*.18);
      path.push([x,y]);
    }
    stroke(ctx,path,j%5?'#c2c7af56':'#b0b99b77',j%5?.8:1.1);
  }
  for (let x=24;x<w;x+=80) stroke(ctx,[[x,0],[x,h]],'#8fa99d27');
  for (let y=24;y<h;y+=80) stroke(ctx,[[0,y],[w,y]],'#8fa99d27');
}
// Pick the rotation with the largest uniform scale, preserving handedness.
function drawPlan(canvas,stage,marker,zoom=1) {
  const {ctx,w,h}=surface(canvas), mini=!marker;
  if (!w||!h) return;
  const pts=stage.route.handles, centre=pts[Math.floor(pts.length/2)];
  const pad=mini?5:w<500?25:55, top=mini?5:64, bottom=mini?5:50;
  let best=0,project;
  for (let i=0;i<36;i++) {
    const co=Math.cos(Math.PI*i/36),si=Math.sin(Math.PI*i/36);
    let x1=Infinity,y1=Infinity,x2=-Infinity,y2=-Infinity;
    for (const p of pts) {
      const x=p.x*co-p.y*si,y=p.y*co+p.x*si;
      x1=Math.min(x,x1);y1=Math.min(y,y1);x2=Math.max(x,x2);y2=Math.max(y,y2);
    }
    const scale=Math.min((w-2*pad)/Math.max(1,x2-x1),(h-top-bottom)/Math.max(1,y2-y1));
    if (scale<=best) continue;
    best=scale;
    const flip=pts.at(-1).x*co-pts.at(-1).y*si<0?-1:1;
    const focus=zoom===1?centre:marker;
    const cx=zoom===1?(x1+x2)/2:focus.x*co-focus.y*si;
    const cy=zoom===1?(y1+y2)/2:focus.y*co+focus.x*si;
    project=p=>[w/2+flip*scale*zoom*(p.x*co-p.y*si-cx),
      (h+top-bottom)/2+flip*scale*zoom*(p.y*co+p.x*si-cy)];
  }
  const path=pts.map(project), green='#176557';
  if (mini) {stroke(ctx,path,green,2);dot(ctx,...path[0],2.6,'#cd8010');return;}
  paper(ctx,w,h);
  const weight=w<500?3.5:5.4;
  ctx.save();ctx.shadowBlur=4;ctx.shadowColor='#2d442d44';ctx.shadowOffsetY=2;
  stroke(ctx,path,'#fffef7',weight+4);ctx.restore();
  stroke(ctx,path,green,weight);
  for (const b of stage.bends) {
    if (b.kind) stroke(ctx,pts.filter(p=>p.s>=b.start.s && p.s<=b.end.s).map(project),
      b.kind===2?'#cc4933':'#e69418',weight);
  }
  const [mx,my]=project(marker);
  let previousLabel;
  for (const [idx,label] of [[0,'START'],[path.length-1,'FINISH']]) {
    const [x,y]=path[idx];
    if (x<0||x>w||y<0||y>h) continue;
    dot(ctx,x,y,6,idx?'#193e35':'#ffbd44','#fff');
    // Prefer a clear spot beside the endpoint, away from the line and controls.
    const candidates=[[-29,-39],[-29,16],[15,-12],[-73,-12],[12,10],[-70,-33]];
    let u,v,bestScore=Infinity;
    for (const [dx,dy] of candidates) {
      const a=x+dx,b=y+dy;
      let score=0;
      if (a<2||a>w-60||b<2||b>h-25) score+=10000;
      if ((a<226 && (b<59||b>h-70)) || (a>w-118 && (b<126||b>h-69))) score+=500;
      if (previousLabel && Math.abs(previousLabel[0]-a)<62 && Math.abs(previousLabel[1]-b)<27) score+=500;
      for (const [px,py] of path) if (px>a-6 && px<a+64 && py>b-6 && py<b+29) score++;
      if (score<bestScore) {bestScore=score;u=a;v=b;}
      if (!score) break;
    }
    previousLabel=[u,v];
    ctx.fillStyle='#153e36';ctx.beginPath();ctx.roundRect(u,v,58,23,5);ctx.fill();
    ctx.font='bold 11px Segoe UI';ctx.textAlign='center';ctx.fillStyle='white';
    ctx.fillText(label,u+29,v+15);
  }
  dot(ctx,mx,my,14,'#ffb52655');
  dot(ctx,mx,my,8,'#ffbf3f','#163d35');
  dot(ctx,mx,my,3,'#fff');
  const unit=[1,2,5,10,20,50,100,200,500,1000].filter(m=>m*best*zoom<Math.min(110,w*.22)).at(-1)||1;
  const x=w-19,y=h-19,start=x-unit*best*zoom;
  stroke(ctx,[[start,y-5],[start,y],[x,y],[x,y-5]],'#325349',1.6);
  ctx.fillStyle='#325349';ctx.textAlign='right';ctx.font='600 12px Segoe UI';ctx.fillText(unit+' m',x,y-9);
  return path;
}
