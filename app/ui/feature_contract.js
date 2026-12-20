export function checkFeature(value){
 const {title,source}=value||{};
 if(typeof title!=='string'||!/^[A-Za-z][A-Za-z0-9 -]{1,39}$/.test(title)||
    typeof source!=='string'||!source.trim()||source.length>10000||
    /[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]/.test(source))
  throw Error('Codex could not fit this idea into the editor. Try a smaller change.');
 return {title,source};
}

// Shared by the disposable worker and the trusted renderer. A button may
// request a preview only. No paths, IDs or editor commands cross this boundary.
export function checkEdit(edit,length,event){
 if(edit==null)return;
 const bad=()=>{throw Error('Unsupported painting proposal. Use a preview button and up to 128 items.')};
 if(!event||event.value!==null||typeof event.id!=='string'||edit.version!==1||
    !Array.isArray(edit.items)||edit.items.length<1||edit.items.length>128||
    Object.keys(edit).some(k=>!['version','kind','items'].includes(k)))bad();
 const {kind,items}=edit;
 if(kind==='remove'){
  if(items.some(i=>!Number.isInteger(i)||i<0||i>=500)||new Set(items).size!==items.length)bad();
  return {version:1,kind,items:[...items]};
 }
 if(kind!=='place')bad();
 const within=(n,a,b)=>Number.isFinite(n)&&n>=a&&n<=b;
 return {version:1,kind,items:items.map(item=>{
  if(!item||Object.keys(item).some(k=>!['m','offset','angle','scale','maxSlope'].includes(k)))bad();
  const {m,offset,angle=0,scale=1,maxSlope=90}=item;
  if(!within(m,0,length)||!within(Math.abs(offset),.1,100)||!Number.isFinite(offset)||
     !within(angle,-360,360)||!within(scale,.05,10)||!within(maxSlope,0,90))bad();
  return {m,offset,angle,scale,maxSlope};
 })};
}

export function checkResult(data,length,event){
 const bad=()=>{throw Error('Unsupported feature output. Ask Codex to simplify it.')};
 const ids=new Set();
 const finite=n=>Number.isFinite(n)&&Math.abs(n)<=1e9;
 const onRoad=m=>finite(m)&&m>=0&&m<=length;
 let count=0;
 function node(item,depth=0){
  if(++count>160||depth>9)bad();
  if(finite(item)||typeof item==='string'&&item.length<=300)return String(item);
  const {tag,props,children}=item||{};
  if(!['div','row','strong','small','p','button','input','plot'].includes(tag)||
     !Array.isArray(children)||!props||typeof props!=='object')bad();
  const p={};
  if(tag==='button'||tag==='input'){
   if(typeof props.id!=='string'||!/^[\w-]{1,30}$/.test(props.id)||ids.has(props.id))bad();
   ids.add(props.id);p.id=props.id;
  }
  if(tag==='input'){
   const {min,max,step,value,range}=props;
   if(![min,max,step,value].every(finite)||min>=max||step<=0||value<min||value>max)bad();
   Object.assign(p,{min,max,step,value,range:range===true});
  }
  if(tag==='plot'){
   if(!Array.isArray(props.points)||props.points.length>200||!props.points.every(finite))bad();
   p.points=props.points;
  }
  return {tag,props:p,children:children.map(c=>node(c,depth+1))};
 }
 const {view,state={},marks=[],jump}=data||{};
 if(!state||typeof state!=='object'||Array.isArray(state)||JSON.stringify(state).length>8000||
    !Array.isArray(marks)||marks.length>40||jump!=null&&(!event||!onRoad(jump)))bad();
 const clean=node(view);
 if(!clean||typeof clean==='string'&&!clean.trim())bad();
 const edit=checkEdit(data.edit,length,event);
 if(edit&&jump!=null)bad();
 return {view:clean,state,...(edit?{edit}:{}),marks:marks.map(({m,label})=>{
  if(!onRoad(m)||typeof label!=='string'||label.length>16)bad();
  return {m,label};
 }),jump};
}

export function sample(survey){
 const length=survey.stage.length;
 const round=n=>Math.round(n*100)/100;
 const count=Math.min(500,Math.max(2,Math.ceil(length/4)));
 return Array.from({length:count},(_,i)=>{
  const m=length*(i/(count-1));
  const [x,y,z,width]=survey.at(m),a=survey.at(Math.max(0,m-16)),b=survey.at(Math.min(length,m+16));
  const u=x-a[0],v=y-a[1],r=b[0]-x,s=b[1]-y;
  return {m:Math.min(length,round(m)),x:round(x),y:round(y),z:round(z),width:round(width),
   grade:round(100*(b[2]-a[2])/Math.max(1,b[4]-a[4])),turn:i&&m<length?round(Math.atan2(u*s-v*r,u*r+v*s)*180/Math.PI):0};
 });
}
