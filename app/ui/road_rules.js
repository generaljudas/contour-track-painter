// The only executable language for Workshop tools. No JS source evaluation,
// object access, loops, strings, assignments, or host-supplied callable values.
const inputs=new Set(['turn','grade','crest','m','length','height','width','limit']);
const unary={abs:Math.abs,sin:Math.sin,cos:Math.cos};
const binary={
 '||':[1,(a,b)=>+(!!a||!!b)],'&&':[2,(a,b)=>+(!!a&&!!b)],
 '>':[3,(a,b)=>+(a>b)],'<':[3,(a,b)=>+(a<b)],'>=':[3,(a,b)=>+(a>=b)],'<=':[3,(a,b)=>+(a<=b)],
 '+':[4,(a,b)=>a+b],'-':[4,(a,b)=>a-b],
 '*':[5,(a,b)=>a*b],'/':[5,(a,b)=>a/b],'%':[5,(a,b)=>a%b]
};
const invalid=()=>{throw Error('Use a numeric road rule with at most 64 tokens.');};
export function compileRule(source){
 if(typeof source!=='string'||source.length>240)invalid();
 const tokens=source.match(/[0-9]+(?:\.[0-9]+)?|[a-z]+|&&|\|\||>=|<=|\S/g)||[];
 if(tokens.length>64)invalid();
 let cursor=0;
 const program=[];
 function expression(min){
  const token=tokens[cursor++];
  if(token==='-'||token==='+'){
   expression(6);
   if(token==='-')program.push('neg');
  }else if(token==='('||Object.hasOwn(unary,token)){
   if(token!=='('&&tokens[cursor++]!=='(')invalid();
   expression(1);
   if(tokens[cursor++]!==')')invalid();
   if(token!=='(')program.push(token);
  }else if(inputs.has(token))program.push(token);
  else if(token && /^[0-9]/.test(token) && +token<=1000000)program.push(+token);
  else invalid();
  while(Object.hasOwn(binary,tokens[cursor])&&binary[tokens[cursor]][0]>=min){
   const op=tokens[cursor++];
   expression(binary[op][0]+1);
   program.push(op);
  }
 }
 expression(1);
 if(cursor!==tokens.length)invalid();
 return sample=>{
  const stack=[];
  for(const op of program){
   let n;
   if(typeof op==='number')n=op;
   else if(inputs.has(op))n=sample[op];
   else if(op==='neg')n=-stack.pop();
   else if(Object.hasOwn(unary,op))n=unary[op](stack.pop());
   else {
    const b=stack.pop(),a=stack.pop();
    n=binary[op][1](a,b);
   }
   if(!Number.isFinite(n))throw Error('Rule produced an invalid number. Check the divisors.');
   stack.push(n);
  }
  return stack[0];
 };
}

export const effects=['mark','tree','stones'];
export const sides=['outside','left','right'];
export function checkTool(value){
 if(!value||typeof value!=='object'||Array.isArray(value)||
    Object.keys(value).sort().join()!=='effect,limit,rule,side,spacing,title')invalid();
 const {title,rule,limit,spacing,effect,side}=value;
 if(typeof title!=='string'||!/^[A-Za-z][A-Za-z0-9 -]{2,39}$/.test(title)||
  !Number.isInteger(limit)||limit<0||limit>100||!Number.isInteger(spacing)||spacing<20||spacing>500||
  !effects.includes(effect)||!sides.includes(side))throw Error('Unsupported road tool settings.');
 const score=compileRule(rule);
 // Exercise the same code on known measurements before any preview or PR.
 for(const v of [-45,0,45]){
  score({turn:v,grade:v/5,crest:-v/4,m:v+45,length:100,height:v,width:6,limit});
 }
 return {title,rule,limit,spacing,effect,side};
}

const prefix='Contour/1 ';
export function shareTool(tool){
 return prefix+JSON.stringify(checkTool(tool));
}
export function readIdea(text){
 const input=text.trim();
 if(input.length>640)throw Error('Tool too long.');
 if(!input.startsWith(prefix))return localTool(input);
 try{return checkTool(JSON.parse(input.slice(prefix.length)))}
 catch{throw Error('Invalid shared tool. Copy the entire Contour/1 line.')}
}

export const starters=[
 {title:'Hairpin hunter',rule:'abs(turn) - limit',limit:40,spacing:120,effect:'mark',side:'outside'},
 {title:'Crest lookout',rule:'crest - limit',limit:4,spacing:160,effect:'mark',side:'outside'},
 {title:'Olives on downhill bends',rule:'(grade < 0) * (abs(turn) - limit)',limit:22,spacing:100,effect:'tree',side:'outside'}
];

// Offline combinations are transparent and editable, even with no AI account.
export function localTool(description){
 const words=description.toLowerCase();
 const spacing=Number(words.match(/(?:every|spacing)\s+(\d+)\s*m/)?.[1]||100);
 const strength=Number(words.match(/(?:over|above|threshold)\s+(\d+)/)?.[1]??-1);
 const effect=/tree|olive/.test(words)?'tree':/rock|stone/.test(words)?'stones':'mark';
 const side=/\bleft\b/.test(words)?'left':/\bright\b/.test(words)?'right':'outside';
 const slopes=/downhill|descen/.test(words)?-1:/uphill|climb/.test(words)?1:0;
 let title,rule,limit;
 if(/hairpin|turn|bend|corner|curve/.test(words)){
  title='Bends';
  const dir=/right (turn|bend|corner)/.test(words)?'turn':/left (turn|bend|corner)/.test(words)?'-turn':'abs(turn)';
  rule=dir+' - limit';
  limit=/tight|sharp|hairpin/.test(words)?40:18;
  if(slopes){
   title=(slopes<0?'Downhill':'Uphill')+' bends';
   rule='(grade '+(slopes<0?'<':'>')+' 0) * ('+rule+')';
  }
 }else if(/crest|dip/.test(words)){
  const dip=words.includes('dip');
  title=dip?'Dips':'Crests';rule=(dip?'-':'')+'crest - limit';limit=4;
 }else if(slopes||/steep|gradient|slope/.test(words)){
  title=slopes<0?'Descents':slopes?'Climbs':'Steep sections';
  rule=(slopes<0?'-grade':slopes?'grade':'abs(grade)')+' - limit';limit=6;
 }else if(/straight/.test(words)){
  title='Straights';rule='limit - abs(turn)';limit=5;
 }else if(/every\s+\d+\s*m/.test(words)){
  title='Regular intervals';rule='1';limit=0;
 }else throw Error('Try bends, crests, dips, straights or steep climbs. You can also write a custom rule.');
 if(strength>=0)limit=strength;
 return checkTool({title,rule,limit,spacing,effect,side});
}

// Survey coordinates follow the editor's increasing-station convention, +Y right.
export function sampleRoad(survey){
 const stage=survey.stage;
 const elHabal=stage.showcase==='hafren'&&stage.source?.showcase_edition===
  'ab4cd6bf379fc13922f79e3b249a43de7764f92772618b1a7293d382fb651ee8';
 const start=elHabal?40:stage.test_window?.from_m??0;
 const end=elHabal?6240:stage.test_window?.to_m??stage.length;
 const length=end-start;
 if(!Number.isFinite(length)||length<8||length>stage.length)throw Error('Open a longer road in Plan.');
 const samples=[];
 const step=Math.max(4,Math.ceil(length/6000));
 for(let s=start;s<=end;s+=step){
  const a=survey.at(Math.max(0,s-16)),p=survey.at(s),b=survey.at(Math.min(stage.length,s+16));
  const dx=p[0]-a[0],dy=p[1]-a[1],ex=b[0]-p[0],ey=b[1]-p[1];
  const turn=Math.atan2(dx*ey-dy*ex,dx*ex+dy*ey)*180/Math.PI;
  const up=(p[2]-a[2])*100/Math.max(1,s-a[4]);
  const down=(b[2]-p[2])*100/Math.max(1,b[4]-s);
  const grade=100*(b[2]-a[2])/Math.max(1,b[4]-a[4]);
  const crest=dx*dx+dy*dy<1||ex*ex+ey*ey<1?0:up-down;
  samples.push({s,m:s-start,length,turn,grade,crest,width:p[3],height:p[2]});
 }
 return samples;
}

export function previewTools(input,samples,survey){
 const tool=checkTool(input),score=compileRule(tool.rule);
 const best=samples.map(row=>({row,score:score({...row,limit:tool.limit})}))
  .filter(item=>item.score>0).sort((a,b)=>b.score-a.score);
 const points=[];
 for(const {row} of best){
  if(points.some(p=>Math.abs(p.m-row.m)<tool.spacing))continue;
  const {s,width,turn}=row;
  const a=survey.at(s-1),b=survey.at(s+1),[x,y]=survey.at(s);
  const dx=b[0]-a[0],dy=b[1]-a[1],d=Math.hypot(dx,dy);
  if(!d)continue;
  const right=tool.side==='outside'?turn<=0:tool.side==='right';
  const offset=tool.effect==='mark'?0:(right?1:-1)*(width/2+8);
  points.push({...row,x:x-dy*offset/d,y:y+dx*offset/d,right});
  if(points.length===64)break;
 }
 return points.sort((a,b)=>a.s-b.s);
}
