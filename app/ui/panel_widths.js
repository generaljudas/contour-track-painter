const key='contour.panelWidths.v1';
const min=[188,210],max=[420,400],minMap=390;
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
export function fitWidths(total,pair){
 if(!Array.isArray(pair)||pair.length!==2||!pair.every(Number.isFinite))return;
 const extra=Math.max(0,Math.floor(total)-minMap-min[0]-min[1]);
 const padding=pair.map((w,i)=>clamp(Math.round(w),min[i],max[i])-min[i]);
 const requested=padding[0]+padding[1];
 if(requested<=extra)return padding.map((v,i)=>v+min[i]);
 const left=Math.round(extra*padding[0]/requested);
 return [min[0]+left,min[1]+extra-left];
}

export function resizePanels(){
 const main=document.querySelector('main');
 const panes=['libraryPane','inspectorPane'].map(id=>document.getElementById(id));
 const edges=['libraryEdge','inspectorEdge'].map(id=>document.getElementById(id));
 const current=()=>panes.map(p=>p.offsetWidth);
 const limit=(i,widths)=>clamp(main.clientWidth-minMap-widths[1-i],min[i],max[i]);
 let preferred,drag;
 try{preferred=JSON.parse(localStorage.getItem(key))}catch{}
 function layout(){
  const widths=fitWidths(main.clientWidth,preferred);
  for(const [i,name] of ['--library-width','--inspector-width'].entries()){
   if(widths)main.style.setProperty(name,widths[i]+'px');
   else main.style.removeProperty(name);
  }
 }
 function announce(){
  const widths=current();
  for(const [i,edge] of edges.entries()){
   if(!edge.getClientRects().length)continue;
   edge.setAttribute('aria-valuemin',min[i]);edge.setAttribute('aria-valuemax',limit(i,widths));
   edge.setAttribute('aria-valuenow',widths[i]);edge.setAttribute('aria-valuetext',widths[i]+' pixels');
  }
 }
 function save(){
  try{
   if(preferred)localStorage.setItem(key,JSON.stringify(preferred));
   else localStorage.removeItem(key);
  }catch{}
 }
 function reset(){
  preferred=null;layout();save();
 }
 function change(i,widths,dx){
  preferred=[...widths];
  preferred[i]=clamp(widths[i]+Math.round(dx)*(i?-1:1),min[i],limit(i,widths));
  layout();
 }
 for(const [i,edge] of edges.entries()){
  edge.ondblclick=reset;
  edge.onkeydown=e=>{
   if(e.ctrlKey||e.metaKey||e.altKey)return;
   if(e.key==='Home'){e.preventDefault();e.stopPropagation();reset();return}
   if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
   e.preventDefault();e.stopPropagation();
   change(i,current(),(e.key==='ArrowRight'?1:-1)*(e.shiftKey?1:12));save();
  };
  edge.onpointerdown=e=>{
   if(drag||e.button!==0)return;
   e.preventDefault();edge.setPointerCapture(e.pointerId);
   drag={id:e.pointerId,x:e.clientX,widths:current(),before:preferred};
  };
  edge.onpointermove=e=>{
   if(drag?.id===e.pointerId)change(i,drag.widths,e.clientX-drag.x);
  };
  edge.onpointercancel=e=>{
   if(drag?.id===e.pointerId){preferred=drag.before;drag=null;layout()}
  };
  edge.onlostpointercapture=e=>{
   if(drag?.id===e.pointerId){drag=null;save()}
  };
 }
 // Keep the user's preferred split through a temporary smaller window.
 layout();new ResizeObserver(layout).observe(main);
 const observer=new ResizeObserver(announce);
 for(const item of [...panes,...edges])observer.observe(item);
}
