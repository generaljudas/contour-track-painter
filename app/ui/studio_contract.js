// The desktop, preview worker and publisher agree on this small display protocol.
export const maxSource=5200;
export function checkSource(source){
 if(typeof source!=='string'||!source.trim()||source.length>maxSource||
    /[^\x09\x0a\x0d\x20-\x7e]/.test(source))
  throw Error('Use 1 to 5,200 plain ASCII characters of JavaScript.');
 return source;
}

function requireValue(ok,message){
 if(!ok)throw Error(message);
}
function shape(object,keys){
 requireValue(object&&typeof object==='object'&&!Array.isArray(object)&&
  Object.keys(object).every(k=>keys.includes(k)),'Unknown preview field.');
}
function text(s,n){
 requireValue(typeof s==='string'&&s.trim().length>0&&s.length<=n&&
  !/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/.test(s),'Invalid panel text.');
 return s;
}
function list(a,n){
 requireValue(Array.isArray(a)&&a.length<=n,'Too many panel elements.');
 return a;
}
function number(n){
 requireValue(Number.isFinite(n)&&Math.abs(n)<=1e7,'Invalid panel number.');
 return n;
}
export function validatePanel(panel,length){
 shape(panel,['title','summary','stats','plot','sliders','stops']);
 const title=text(panel.title,40);
 requireValue(/^[A-Za-z][A-Za-z0-9 -]+$/.test(title),'Choose a short English title.');
 const summary=text(panel.summary,160);
 const stats=list(panel.stats,3).map(s=>{
  shape(s,['name','value']);
  return {name:text(s.name,24),value:text(s.value,24)};
 });
 const plot=list(panel.plot,180).map(number);
 const sliders=list(panel.sliders,4).map(s=>{
  shape(s,['name','min','max','step','initial']);
  const name=text(s.name,30),min=number(s.min),max=number(s.max),step=number(s.step),initial=number(s.initial);
  requireValue(min<max&&step>0&&step<=max-min&&(max-min)/step<=10000&&initial>=min&&initial<=max,'Invalid slider range.');
  return {name,min,max,step,initial};
 });
 const stops=list(panel.stops,16).map(s=>{
  shape(s,['name','m']);
  const m=number(s.m);
  requireValue(m>=0&&m<=length,'A marker falls outside the road.');
  return {name:text(s.name,36),m};
 });
 return {title,summary,stats,plot,sliders,stops};
}

// Only rounded road measurements cross into the interpreter. No project identity,
// local coordinates, placement lists, thumbnails, credentials or host functions.
export function measurements(samples){
 const round=x=>Math.round(x*100)/100;
 const step=Math.max(1,Math.ceil(samples.length/512));
 return {length:round(samples[0].length),road:samples.filter((_,i)=>i%step===0).map(p=>({
  m:round(p.m),height:round(p.height),grade:round(p.grade),turn:round(p.turn),width:round(p.width)
 }))};
}
