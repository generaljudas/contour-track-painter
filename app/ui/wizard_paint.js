import {checkEdit} from './feature_contract.js';

// A proposal is bound to one local editor snapshot. Keep references here,
// never in the generated program or the saved tool.
function eligible(ctx){
 if(!ctx?.survey||ctx.blocked)throw Error('Finish the current edit and open an editable painting in Plan with painted objects visible.');
 if(ctx.survey.stage.official)throw Error('Open an editable copy of this showcase first.');
 if(!ctx.asset||ctx.asset.available===false||ctx.asset.group==='Terrain')
  throw Error('Choose an available scenery asset in the library first.');
}

export function unchanged(a,b){
 return !!a&&!!b&&!b.blocked&&a.survey===b.survey&&a.doc===b.doc&&a.rows===b.rows&&
  a.serial===b.serial&&a.asset===b.asset&&a.station===b.station&&a.count===b.rows.length;
}

export function slope(survey,x,y){
 const heights=[[.5,0],[-.5,0],[0,.5],[0,-.5]].map(([dx,dy])=>survey.height(x+dx,y+dy));
 if(!heights.every(Number.isFinite))return Infinity;
 return Math.atan(Math.hypot(heights[0]-heights[1],heights[2]-heights[3]))*180/Math.PI;
}

export function previewEdit(ctx,proposal,event){
 eligible(ctx);
 const {survey,asset,rows}=ctx;
 const {kind,items}=checkEdit(proposal,survey.stage.length,event);
 const points=[];
 if(kind==='place'){
  for(const {m,offset,angle,scale,maxSlope} of items){
   const [cx,cy,,width]=survey.at(m);
   const [ax,ay]=survey.at(Math.max(0,m-.5)),[bx,by]=survey.at(Math.min(survey.stage.length,m+.5));
   const length=Math.hypot(bx-ax,by-ay);
   if(!length)continue;
   const distance=(offset+Math.sign(offset)*width/2)/length;
   const x=cx-(by-ay)*distance,y=cy+(bx-ax)*distance;
   if(!Number.isFinite(x)||!Number.isFinite(y)||Math.abs(x)>100000||Math.abs(y)>100000)continue;
   if(!ctx.canPlace(asset,x,y,scale)||maxSlope<90&&slope(survey,x,y)>maxSlope)continue;
   if(ctx.occupied(x,y)||points.some(p=>Math.hypot(p.x-x,p.y-y)<.03))continue;
   points.push({x,y,angle:angle*Math.PI/180,scale,asset:asset.path,radius:1});
  }
 }else{
  const recent=rows.slice(-500);
  for(const index of items){
   const p=recent[index];
   if(!p)throw Error('The tool requested an unknown placement.');
   if(p.asset===asset.path&&!p.id.startsWith('event-'))points.push(p);
  }
 }
 if(!points.length)throw Error(kind==='place'?'No valid spots. Check the ground, spacing and road clearance.':
  'No matching editable objects. Check the selected asset and the last 500 placements.');
 return {ctx,kind,points,skipped:items.length-points.length};
}

export function applyEdit(plan,now){
 eligible(now);
 if(!unchanged(plan.ctx,now))throw Error('The painting changed. Preview again.');
 const {points,kind}=plan;
 if(kind==='remove'){
  const removed=new Set(points);
  const rows=now.rows.filter(p=>!removed.has(p));
  if(rows.length!==now.rows.length-points.length)throw Error('Preview again.');
  return rows;
 }
 const id='paint-'+crypto.randomUUID();
 return now.rows.concat(points.map((p,i)=>({...p,id:id+'-'+i})));
}

export function drawEdit(view,plan){
 if(!plan||view.mode!=='plan'||plan.ctx.survey!==view.survey)return;
 const c=view.ctx,remove=plan.kind==='remove';
 c.save();c.setTransform(view.dpr,0,0,view.dpr,0,0);
 for(const point of plan.points){
  const [x,y]=view.pixel(point.x,point.y);
  c.save();c.translate(x,y);
  c.fillStyle=remove?'#a32b23':'#006751';c.strokeStyle='white';c.lineWidth=1.5;
  c.beginPath();c.arc(0,0,7,0,2*Math.PI);c.fill();c.stroke();
  if(remove)c.rotate(Math.PI/4);
  c.beginPath();c.moveTo(-4,0);c.lineTo(4,0);c.moveTo(0,-4);c.lineTo(0,4);c.stroke();
  c.restore();
 }
 c.restore();
}
