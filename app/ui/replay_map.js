import {centre,viewCamera,focal} from './replay_math.js';

export function surface(canvas){
 const scale=Math.min(2,window.devicePixelRatio||1);
 const w=canvas.clientWidth,h=canvas.clientHeight;
 if(!w||!h)return {};
 if(canvas.width!==Math.round(w*scale)||canvas.height!==Math.round(h*scale)){
  canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
 }
 const ctx=canvas.getContext('2d');
 ctx.setTransform(scale,0,0,scale,0,0);
 ctx.clearRect(0,0,w,h);
 return {ctx,w,h};
}

export function routePath(canvas,info,path,shot,position,large=false){
 const {w,h,ctx}=surface(canvas);
 if(!ctx)return;
 const low=large?Math.max(0,shot.start_m-25):0;
 const high=large?Math.min(info.length_m,shot.end_m+25):info.length_m;
 const step=large ? .65 : Math.max(2,info.length_m/550);
 const strip=[];
 let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity;
 function fit([x,y]){
  x0=Math.min(x0,x);y0=Math.min(y0,y);x1=Math.max(x1,x);y1=Math.max(y1,y);
 }
 for(let d=low;d<high;d+=step){const p=centre(path,d);strip.push([d,p]);fit(p)}
 const last=centre(path,high);
 strip.push([high,last]);fit(last);
 if(large){
  fit(shot.eye_m);
  for(const cue of shot.sites||[])fit(cue.target_m);
 }
 if(!large&&(w<28||h<28))return;
 const margin=large?Math.min(46,Math.min(w,h)*.25):13;
 const scale=Math.min((w-margin*2)/Math.max(x1-x0,.1),(h-margin*2)/Math.max(y1-y0,.1));
 const place=([x,y])=>[w/2+scale*(x-(x0+x1)/2),h/2+scale*(y-(y0+y1)/2)];
 const mapped=strip.map(([d,p])=>[d,...place(p)]);
 const marker=(p,r,col,edge='#112d2b')=>{
  ctx.fillStyle=col;ctx.strokeStyle=edge;ctx.lineWidth=1.7;ctx.beginPath();
  ctx.arc(...p,r,0,2*Math.PI);ctx.fill();ctx.stroke();
 };
 const line=(points,width,colour)=>{
  ctx.beginPath();for(const [,x,y]of points)ctx.lineTo(x,y);
  ctx.strokeStyle=colour;ctx.lineWidth=width;ctx.stroke();
 };
 ctx.lineCap='round';ctx.lineJoin='round';
 if(large){
  ctx.fillStyle='#102422';ctx.fillRect(0,0,w,h);
  ctx.strokeStyle='#203734';ctx.lineWidth=1;
  const unit=10**Math.round(Math.log10(65/scale));
  for(let x=w*.5;x<w;x+=unit*scale)for(const n of [x,w-x]){
   ctx.beginPath();ctx.moveTo(n,0);ctx.lineTo(n,h);ctx.stroke();
  }
  for(let y=h*.5;y<h;y+=unit*scale)for(const n of [y,h-y]){
   ctx.beginPath();ctx.moveTo(0,n);ctx.lineTo(w,n);ctx.stroke();
  }
  ctx.font='12px Consolas,monospace';ctx.fillStyle='#91b6a8';ctx.fillText(unit+' m grid',18,h-18);
 }
 line(mapped,large?Math.max(3,scale*7):2.2,'#54716c');
 line(mapped.filter(([d])=>d>=shot.start_m&&d<=shot.end_m),large?Math.max(2,scale*5):4,large?'#c5d6c8':'#ffaf67');
 if(!large){
  for(const s of info.shots)for(const [d]of s.review_m||[])marker(place(centre(path,d)),3,'#ffb977');
 }else{
  const a=place(shot.eye_m),b=place(centre(path,position));
  const target=centre(path,position);
  target[2]+=info.target_height_m;
  const camera=viewCamera(shot.eye_m,target,focal(shot,position),info.sensor_width_mm,16/9);
  const edge=side=>place(shot.eye_m.map((n,i)=>n+(camera.forward[i]+camera.right[i]*camera.tx*side)*Math.max(23,Math.hypot(b[0]-a[0],b[1]-a[1])/scale*1.3)));
  ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...edge(-1));ctx.lineTo(...edge(1));ctx.closePath();
  ctx.fillStyle='#94e5c966';ctx.fill();
  line([[0,...a],[1,...b]],1.4,'#abeedb');
  for(const [m]of shot.review_m||[])marker(place(centre(path,m)),5,'#ffad62');
  for(const cue of shot.sites||[]){
   const p=place(cue.target_m);
   marker(p,5,'#7deac1');
   ctx.font='bold 12px Segoe UI';ctx.fillStyle='#c1ffe9';ctx.fillText('Site',p[0]<w-40?p[0]+9:p[0]-32,p[1]+4);
  }
  marker(a,5,'#eee');ctx.fillStyle='#fff';ctx.font='bold 12px Segoe UI';
  ctx.fillText('Camera',a[0]<w-55?a[0]+10:a[0]-56,a[1]-10);
 }
 marker(place(centre(path,low)),large?4:3,'#a7cfc1');
 marker(place(centre(path,high)),large?4:3,'#e4e7d7');
 marker(place(centre(path,position)),large?6:4.3,'#ffad62','#fff0ce');
 return (x,y)=>{
  let best=Infinity,distance=low;
  for(const [d,a,b]of mapped){
   const d2=(x-a)**2+(y-b)**2;if(d2<best){best=d2;distance=d}
  }
  return distance;
 };
}

export function strip(canvas,info,shot){
 const {ctx,w,h}=surface(canvas);
 if(!ctx)return;
 const x=n=>7+(w-14)*(n-shot.start_m)/(shot.end_m-shot.start_m);
 const bar=(m,colour,r=2)=>{ctx.fillStyle=colour;ctx.fillRect(x(m)-r,0,2*r,h)};
 bar(shot.pass_m,'#d7f7e4',1);
 for(const cue of shot.sites||[])bar(cue.at_m,'#67e8c1',2.5);
 for(const m of info.timing_m||[])if(m>shot.start_m&&m<shot.end_m)bar(m,'#b1dfc9');
 for(const [a,b]of shot.review_m||[]){
  ctx.fillStyle='#ffac5c';ctx.fillRect(Math.max(0,x(a)-2.5),0,Math.max(5,x(b)-x(a)+5),h);
 }
}
