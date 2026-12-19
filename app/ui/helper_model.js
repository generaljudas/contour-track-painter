export const defaults={step:0,profile:false,tools:'normal',assets:'normal',labels:'normal',contrast:'normal',zoom:'normal'};
export const choices={
 tools:['normal','large'],assets:['normal','large','compact'],
 labels:['normal','large'],contrast:['normal','strong'],zoom:['normal','slow','fast']
};
export function validate(input,partial=false){
 if(!input||typeof input!=='object'||Array.isArray(input)||!Object.keys(input).length||
  Object.keys(input).some(k=>!Object.hasOwn(defaults,k)))throw Error('Unknown editor option.');
 const out={};
 for(const k of Object.keys(defaults)){
  if(partial&&!Object.hasOwn(input,k))continue;
  const v=input[k];
  const ok=k==='step'?Number.isInteger(v)&&v>=0&&v<=1000:
   k==='profile'?typeof v==='boolean':choices[k].includes(v);
  if(!ok)throw Error('Invalid editor option.');
  out[k]=v;
 }
 return out;
}
export function describe(input){
 const s=validate(input);
 return [
  s.step&&'Jump buttons every '+s.step+' m',s.profile&&'Interactive elevation profile',
  s.tools==='large'&&'Larger painting tools',s.contrast==='strong'&&'Highlighted selections',
  s.assets==='compact'&&'Compact thumbnails',s.assets==='large'&&'Large thumbnails',
  s.labels==='large'&&'Larger asset names',s.zoom==='slow'&&'Finer Plan zoom',s.zoom==='fast'&&'Faster Plan zoom'
 ].filter(Boolean);
}
const prefix='Contour/layout/1 ';
export function shareLayout(input){
 const layout=validate(input);
 return prefix+JSON.stringify(Object.fromEntries(Object.entries(layout).filter(([k,v])=>v!==defaults[k])));
}
export function localChange(text,current=defaults){
 if(text.startsWith('Contour/')){
  try{
   if(!text.startsWith(prefix)||text.length>240)throw Error();
   return {patch:{...defaults,...validate(JSON.parse(text.slice(prefix.length)),true)},partial:false};
  }catch{throw Error('Paste the entire Contour layout from Copy layout.')}
 }
 const patch={};
 const missed=[];
 for(const raw of text.toLowerCase().split(/[,;]|\band\b|\bthen\b|\bplus\b/)){
  const clause=raw.trim();
  if(!clause)continue;
  const off=/\b(remove|disable|hide|normal|default|reset|restore|without|no|off)\b/.test(clause);
  const bigger=/bigger|big|large|bold|tall|huge|easier|readable|enlarge|too small/.test(clause);
  const distance=clause.match(/(?:^|\s)(\d+(?:\.\d+)?)\s*(km|metres?|meters?|m)\b/);
  const jump=/\b(jumps?|skip|steps?|forward|backwards?|increments?|advance|intervals?|hop)\b/.test(clause);
  let matched=false;
  if(jump||(current.step&&distance)||(/\bbuttons?\b/.test(clause)&&distance)){
   const step=distance?Number(distance[1])*(distance[2]==='km'?1000:1):50;
   if(!off&&(!Number.isInteger(step)||step<1||step>1000||(!distance&&/\d/.test(clause))))
    throw Error('Choose a step from 1 m to 1,000 m. Try “jump 75 m”.');
   patch.step=off?0:step;matched=true;
  }
  if(/\b(elevation|altitude|height profile|grade|slope|hill profile|road profile)\b/.test(clause)){
   patch.profile=!off;matched=true;
  }
  if(/zoom|wheel/.test(clause)){
   patch.zoom=off?'normal':/fast|quick|more|speed up/.test(clause)&&!/too fast/.test(clause)?'fast':'slow';matched=true;
  }
  if(/contrast|highlight|selected tool|active tool/.test(clause)){
   patch.contrast=off?'normal':'strong';matched=true;
  }
  if(/labels?|names?|font|text/.test(clause)){
   patch.labels=off||/smaller/.test(clause)?'normal':'large';matched=true;
  }else if(/thumbnails?|asset|tiles?|library/.test(clause)&&(bigger||off||/compact|small|more|dense|fit/.test(clause))){
   patch.assets=off?'normal':bigger?'large':'compact';matched=true;
  }
  if((/toolbar|tools?|brush button/.test(clause)||(!jump&&!distance&&/buttons?/.test(clause)))&&(bigger||off||/smaller/.test(clause))){
   patch.tools=off||!bigger?'normal':'large';matched=true;
  }
  if(!matched)missed.push(clause);
 }
 return {patch,partial:missed.length>0};
}
export function stepTo(position,delta,length){
 return Math.max(0,Math.min(position+delta,length));
}
export function zoomFactor(delta,pace){
 return Math.exp(-Math.sign(delta)*(pace==='slow'?.07:pace==='fast'?.27:.16));
}
