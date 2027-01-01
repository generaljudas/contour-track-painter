import {surveyReply} from './survey_wizard.js';
import {cornerIntent,fitRequest,localReference} from './road_corner.js';
import {compactRoad,restoredRoad} from './road_store.js';
import {focusedCorner,asksForBrief,noteRequest,briefSummary,driveMemory,rememberTurn,appliedTurn,rhythm,sectionRequest} from './road_memory.js';
import {checkRoadPlan} from './workspace_actions.js';

const newStages=['Surprise me with a wild stage','Draw a fast 3 km stage','Draw a technical downhill stage'];
const rollers='Try two gentle rollers over the next 200 m';
const examples={
 sketch:['Widen all remaining turns','Open the next 4 bends by 30%',rollers,'Bank the turns up to 5°','Raise it 2 m over 100 m','Add a 200 m straight','Add a 24 m right hairpin','Make the road 6 m wide','Set grade to -5%','Bank right 4° over 80 m'],
 installed:['Bank right 4° over 80 m','Bank left 3°','Set bank width to 10 m','Smooth width by 40 m']
};
function group(mode){return mode==='installed'||mode==='survey'?mode:'sketch'}
const action=(value,n,span)=>({op:'roadEdit',value,detail:String(n)+(span===undefined?'':','+span)});

function bendRequest(text,turns){
 const s=text.toLowerCase().trim().replace(/[.!]+$/,'');
 const prior=turns.findLast(turn=>turn.actions?.length);
 const correction=s.replace(/^actually,? (?:just )?/,'').replace(/,? please(?:\. keep the road width the same)?$/,'').match(/^(?:ok[, ]+)?(?:proceed,? but )?(?:make it |try |use )?(\d+(?:\.\d+)?)\s*([x×%])?(?: inst+ead)?$/);
 const pending=prior?.actions?.[0];
 if(correction&&pending?.value==='openBends'&&prior.outcome==='Proposed only.'){
  return action('openBends',multiplier(correction),pending.detail.split(',')[1]);
 }
 const match=s.match(/^(?:(?:please |can you |could you )*(?:open(?: up)?|widen|make|scale) )?(?:the )?next (a few|few|several|one|two|three|four|five|six|\d+) (?:bends?|turns?|corners?)(.*)$/);
 if(!match)return;
 const tail=match[2];
 const simple=tail.match(/^(?: wider)?(?: by| to)?\s*(\d+(?:\.\d+)?)\s*([x×%])$/);
 const scale=tail.match(/^\s*,?[^?]*\bwider\b[^?]*\bby (\d+(?:\.\d+)?)\s*([x×])\s*,?\s*(?:but )?keeping the same road width$/);
 if(!simple&&!scale&&!(tail===' wider'||!tail&&/\b(?:open|widen)\b/.test(s)))return;
 if(/\b(?:not|never|don['’]?t|except|without|instead)\b/.test(s))return;
 const count=({one:1,two:2,three:3,four:4,five:5,six:6,'a few':3,few:3,several:4})[match[1]]??match[1];
 return action('openBends',simple||scale?multiplier(simple||scale):1.3,count);
 function multiplier(m){return m[2]==='%'?(100+Number(m[1]))/100:m[1]}
}

export function terrainRequest(text){
 const s=text.trim().toLowerCase().replace(/[.!?]+$/,'');
 return /^(?:(?:can|could|would|will) you |please |help me |i (?:need|want) you to )*(?:fix|repair|smooth(?: out)?|remove|get rid of|sort out|check)\b/.test(s)&&
  /\b(?:kinks?|ridges?|folds?|creases?|spikes?|harsh corners?|terrain|verges?)\b/.test(s)&&
  !/\b(?:not|don['’]?t|never|without|except|only|line|lane|pacenotes?|camber|install|save|and then)\b/.test(s);
}

export function quickPlan(text,state){
 const one=localRoadAction(text,state.mode,state);
 if(one)return one;
 if(state.sketchEdits!==1)return;
 const parts=text.split(/\s*(?:,?\s+and(?: then)?\s+|,\s*(?:then\s+)?|\s+then\s+)\s*/i);
 if(parts.length<2||parts.length>6)return;
 const edits=parts.map(s=>localRoadAction(s,state.mode,state));
 if(edits.every(Boolean))return edits;
}

// The common requests also work without a planner. Match whole requests so
// an explanation, negation or multi-step request cannot silently turn into an edit.
export function localRoadAction(text,mode,state={}){
 const s=text.toLowerCase().trim().replace(/[.!?]+$/,'').replace(/\s+/g,' ')
  .replace(/^(?:can you |could you |would you )?(?:please )?/,'').replace(/(?<=\d|\s)met(?:er|re)s?\b/g,'m')
  .replace(/(?<=\d|\s)degrees?\b/g,'°').replace(/\bpercent\b/g,'%');
 let m;
 if(state.sketchEdits===1){
  if((m=s.match(/^(?:bank|camber) (?:all |the |these |my )*(?:turns|corners|bends)(?: inward)?(?: (?:by|to|up to) (\d+(?:\.\d+)?)\s*°?)?$/)))
   return action('bankTurns',m[1]??5);
  if((m=s.match(/^(raise|lift|lower|drop) (?:it|this|the road|here) (?:by )?(\d+(?:\.\d+)?)\s*m (?:over|for) (\d+(?:\.\d+)?)\s*m$/)))
   return action('lift',Number(m[2])*(/lower|drop/.test(m[1])?-1:1),m[3]);
 }
 if((m=s.match(/^(?:make (?:it|this|the road|the bank) )?(\d+(?:\.\d+)?)\s*m (wider|narrower)$/))&&Number.isFinite(state.width)&&!state.variableWidth){
  const delta=Number(m[1])*(m[2]==='wider'?1:-1);
  return action(mode==='installed'?'bankWidth':'roadWidth',Number((state.width+delta).toFixed(3)));
 }
 if((m=s.match(/^make (?:it|this) (\d+(?:\.\d+)?)\s*m wide$/)))return action(mode==='installed'?'bankWidth':'roadWidth',m[1]);
 if(mode!=='installed'&&/^(?:level|flatten) (?:here|the banking|the camber)$/.test(s))return action('bank',0);

 if((m=s.match(/^(?:use |preview |choose )?section (\d+)$/)))return action('section',m[1]);
 if((m=s.match(/^(?:add|draw|append|start with|make) (?:a )?(\d+(?:\.\d+)?)\s*m straight$/))||
    (m=s.match(/^(?:extend|lengthen)(?: the road)? by (\d+(?:\.\d+)?)\s*m$/)))return action('straight',m[1]);
 if((m=s.match(/^(?:add|append|draw) (?:a )?(\d+(?:\.\d+)?)\s*m (left|right) hairpin$/)))return action(m[2]+'Hairpin',m[1]);
 if((m=s.match(/^(?:add|append|draw) (?:a )?(left|right) hairpin(?: with)? (?:a )?(?:radius (?:of )?)?(\d+(?:\.\d+)?)\s*m(?: radius)?$/)))return action(m[1]+'Hairpin',m[2]);
 if((m=s.match(/^(?:make (?:the |this )?(road|bank) |(?:set )?(?:(?:the )?(road|bank) )?width (?:to )?)(\d+(?:\.\d+)?)\s*m(?: wide)?$/))){
  const target=m[1]||m[2]||(mode==='installed'?'bank':'road');
  return action(target+'Width',m[3]);
 }
 if((m=s.match(/^(?:set )?(?:the )?(?:grade|slope) (?:to )?(-?\d+(?:\.\d+)?)\s*%$/)))return action('grade',m[1]);
 if((m=s.match(/^(?:smooth (?:the )?width by|set (?:width )?smoothing to) (\d+)\s*m$/)))return action('smoothing',m[1]);
 if((m=s.match(/^(?:set )?(?:bank|tilt|camber)(?: (?:this|here|the road|this turn|this corner|it))? (left|right) (?:by |to )?(\d+(?:\.\d+)?)(?:\s*°)?(?: (?:over|for) (\d+(?:\.\d+)?)\s*m)?$/)))
  return action('bank',m[1]==='left'?-Number(m[2]):Number(m[2]),m[3]);
 if((m=s.match(/^(?:set )?(?:bank|tilt|camber)(?: (?:this|here|the road|this turn|this corner|it))? (?:by |to )?(\d+(?:\.\d+)?)\s*° (?:to the )?(left|right)(?: (?:over|for) (\d+(?:\.\d+)?)\s*m)?$/)))
  return action('bank',m[2]==='left'?-Number(m[1]):Number(m[1]),m[3]);
}

// Keep whole-stage requests useful even when the sponsor cannot be reached.
// Always preview, and never turn a question or a local adjustment into a replacement.
function stageRequest(text,state){
 if(state.stageGenerator!==1||group(state.mode)!=='sketch')return;
 const s=text.toLowerCase().trim().replace(/^(?:(?:could|can|would) you |please )+/,'');
 if(state.points&&!newStages.includes(text)&&
   (!/\b(?:new (?:[\w.]+ ){0,5}(?:stage|track|road|route|course)|replace (?:the |my |this )?(?:stage|track|road|route|course)|from scratch|surprise me|start over)\b/.test(s)||
    /\b(?:next|section|segment|stretch|keep|preserve|only|without|don['’]?t|not)\b/.test(s)))return;
 if(!/^(?:draw|build|design|make|give|create|generate|surprise|sketch|i want|i'd like)\b/.test(s)||
   !/\b(?:track|road|stage|route|course|surprise me)\b/.test(s)||
   /^(?:make|give) (?:the|this|my|that) (?:road|stage|track|route|course)\b/.test(s)||
   /\b(?:do not|don['’]?t|never|without|no)\s+(?:make|draw|generate|replace|change|build|create|add|turns|hairpins)\b/.test(s))return;
 const distance=s.match(/(\d+(?:\.\d+)?)\s*(km|kilomet(?:er|re)s?|miles?|mi|m|met(?:er|re)s?)\b(?!\s+wide)/);
 const metres=distance?Math.round(Number(distance[1])*(distance[2][0]==='k'?1000:distance[2].startsWith('mi')?1609.344:1)):
  /\bshort\b/.test(s)?1500:/\blong\b/.test(s)?7200:4200;
 const style=/wild|turn after turn|twist|crazy|surprise|unpredict|hairpin|switchback|technical|tight|blind|winding|chaos/.test(s)?'wild':
  /fast|quick|speed|sweep/.test(s)?'fast':'flowing';
 const terrain=/flat/.test(s)?'flat':/downhill|descent/.test(s)?'descent':/uphill|climb/.test(s)?'climb':'rolling';
 const width=s.match(/(\d+(?:\.\d+)?)\s*(?:m|met(?:er|re)s?)\s+wide\b/)?.[1]??5.5;
 return action('stage',[metres,style,terrain,width].join(','));
}

function stagePreview(box,samples,blind,comparison){
 const canvas=document.createElement('canvas');
 canvas.width=480;canvas.height=260;canvas.className='rw-map';
 canvas.setAttribute('aria-label','Stage layout and elevation profile');
 const ctx=canvas.getContext('2d');
 const extent=i=>{
  const values=samples.map(p=>p[i]);
  const low=Math.min(...values);
  return [low,Math.max(1,Math.max(...values)-low)];
 };
 const [l,w]=extent(0),[t,h]=extent(1),[z,d]=extent(2);
 const k=Math.min(428/w,(comparison?220:150)/h);
 const xy=([x,y])=>[240+(x-l-w/2)*k,(comparison?130:99)+(y-t-h/2)*k];
 const path=(points,color,size)=>{
  ctx.beginPath();for(const p of points)ctx.lineTo(...p);
  ctx.lineCap=ctx.lineJoin='round';ctx.lineWidth=size;ctx.strokeStyle=color;ctx.stroke();
 };
 if(comparison){
  canvas.setAttribute('aria-label','Original bends in gold and proposed bends in blue');
  path(comparison[0].map(xy),'#ffca66',6);
  path(comparison[1].map(xy),'#70d9ff',3);
  box.append(canvas);
  return;
 }
 path(samples.map(xy),'#fff6d1',5);
 for(const [p,color] of [[samples[0],'#74eeb3'],[samples.at(-1),'#ffc44c']]){
  ctx.fillStyle=color;ctx.beginPath();ctx.arc(...xy(p),8,0,2*Math.PI);ctx.fill();
 }
 path(samples.map((p,i)=>[18+444*i/(samples.length-1),242-(p[2]-z)/d*36]),'#ffca66',3);
 const label=document.createElement('label'),toggle=document.createElement('input');
 toggle.type='checkbox';toggle.checked=canvas.hidden=blind;
 label.append(toggle,' Start in 3D with the map hidden');
 toggle.onchange=()=>{canvas.hidden=toggle.checked;label.scrollIntoView({block:'nearest'})};
 box.append(canvas,label);
 return toggle;
}

export function proposal(snapshot,operation,drive){
 const steps=checkRoadPlan(snapshot.state,Array.isArray(operation)?operation:[operation]);
 if(!snapshot.current())throw Error('The editor changed. Ask again here.');
 const args=steps[0][0]==='stage'?[...steps[0],drive]:steps[0];
 const plan=steps.length>1?snapshot.combine(steps):snapshot.propose(...args);
 return {...plan,apply(blind=false){
  if(!snapshot.current())throw Error('The editor changed. Ask again here.');
  plan.apply(blind);
 }};
}

function driveBrief(text,prior={}){
 const s=text.toLowerCase();
 const drive={...prior};
 if(/\b(?:flat|downhill|uphill|rolling|descent|climb)\b/.test(s))delete drive.pass;
 if(/\b(?:throughout|all the way|whole (?:road|stage))\b/.test(s))delete drive.sequence;
 if(/\b(?:no|without|avoid|skip|zero) (?:any |the )?(?:hairpins?|switchbacks?)\b/.test(s))drive.noHairpins=true;
 if(/\b(?:allow|include|add) (?:some )?hairpins?\b/.test(s))delete drive.noHairpins;
 if(/\b(?:climb|uphill|ascend)\b.*\b(?:descent|downhill|down|descend)\b/.test(s))drive.pass=true;
 const styles=rhythm(s);
 if(styles)drive.sequence=styles;
 return drive;
}

function tuneRequest(s,snapshot,turns){
 const {state,tune}=snapshot;
 if(!tune||!state.survey)return;
 if(/\b(?:dont|should|would it|could i|describe|tell me|what|which|without|instead of|save|install)\b/.test(s)||/\b(?:avoid|never|don't|not|except|unless|why|explain|how|what if)\b/.test(s))return;
 let bends=state.survey.bends;
 const last=turns.findLast(t=>t.actions?.length||t.target?.number);
 const revise=last?.outcome==='Proposed only.'&&last.target&&Number.isFinite(last.target.percent)&&
   s.match(/^(?:actually |try |make (?:it|that) |just )*(\d+)% *(?:instead|please)?$/);
 let indexes,percent;
 const numbered=[...s.matchAll(/\b(?:turn|corner|bend)\s*#?\s*(\d+)\b(?!\.\d|%|\s*(?:%|m\b|degrees?))/g)];
 const full=!!snapshot.allBends&&(revise?last.target.full:numbered.length>0);
 if(full)bends=snapshot.allBends();
 if(revise){
  indexes=last.target.indexes;
  percent=Math.sign(last.target.percent)*Number(revise[1]);
 }else{
  const m=s.match(/\b(first|second|third|fourth|fifth|sixth|next|\d+(?:st|nd|rd|th)) (left|right|corner|bend|turn)\b/);
  const group=s.match(/\bnext (two|three|2|3) (?:after those|bends|turns|corners)\b/);
  if(!m&&!group&&!numbered.length)return;
  if(numbered.length&&(numbered.length!==1||m||group||/\b(?:and|then|through|except|or)\b|\d\s*[-–]\s*\d/.test(s)))return;
  if(/\b(?:lane|road) (?:wider|narrower)|\bwidth (?:to|by)|\b(?:and|then) (?:make|open|tighten|widen|set|change)\b/.test(s))return;
  if((s.match(/\b(?:first|second|third|fourth|fifth|sixth|next|\d+(?:st|nd|rd|th)) (?:left|right|corner|bend|turn)\b/g)??[]).length>1)return;
  if(/\b\d+(?:\.\d+)?\s*(?:m|metres?|meters?|degrees?)\b/.test(s))return;
  const tight=/\b(?:tighten|tighter|sharper|sharpen)\b/.test(s);
  const open=/\b(?:open|wider|gentler|ease|softer)\b/.test(s);
  if(tight===open||/\b(?:bank|grade|crest|straights?|hairpins?|add|remove|move)\b/.test(s))return;
  const amount=s.match(/(\d+(?:\.\d+)?)\s*%/);
  percent=(tight?-1:1)*Number(amount?.[1]??(/little|slightly|bit/.test(s)?8:15));
  if(numbered.length){
   // Turn N is counted from the start, even when the cursor has moved past it.
   const n=Number(numbered[0][1]),index=n-1;
   if(!bends[index])return {reply:n<1||n>(state.survey.totalBends??bends.length)?
    'I can’t find Turn '+n+' on this road.':'Move closer to Turn '+n+' so I can measure it before changing it.'};
   indexes=[index];
  }else if(group){
   let skip=0;
   if(s.includes('after those')){
    if(last?.actions?.[0]?.value!=='openBends'||last.outcome!=='Applied as an unsaved edit.')return;
    skip=Number(last.actions[0].detail.split(',')[1]);
   }
   const start=bends.findIndex(b=>b[1]>=state.station);
   if(start<0)return;
   indexes=Array.from({length:/two|2/.test(group[1])?2:3},(_,i)=>start+skip+i);
  }else{
   const number=['next','first','second','third','fourth','fifth','sixth'].indexOf(m[1]);
   const ordinal=number<0?parseInt(m[1]):Math.max(1,number);
   const candidates=bends.map((b,i)=>({b,i})).filter(({b})=>b[1]>=state.station&&
    (m[2]==='left'?b[2]<0:m[2]==='right'?b[2]>0:true));
   indexes=[candidates[ordinal-1]?.i];
  }
 }
 if(indexes.some(i=>!bends[i]))return {reply:'I can’t find that turn ahead. Move just before it and ask for the next bend.'};
 if(Math.abs(percent)<1||Math.abs(percent)>50)return {reply:'Try a radius change between 1% and 50%.'};
 if(snapshot.fitCorner&&indexes.length===1){
  const ref=full?indexes[0]+1:snapshot.allBends().findIndex(b=>b[0]===bends[indexes[0]][0])+1;
  return fitRequest(snapshot,turns,{ref,numeric:s.includes('%'),goal:{percent}});
 }
 const spec=tune(indexes,percent,full);
 if(!spec)return {reply:indexes.length>1?'I couldn’t get every bend close enough. Try one at a time, starting at '+bends[indexes[0]][4]+' m.':'I couldn’t get close to that radius at '+bends[indexes[0]][4]+' m without affecting nearby turns. Try a smaller change or adjust the sketch points.'};
 return {operation:action('design',JSON.stringify(spec)),target:full?{indexes,percent,full}:{indexes,percent},
  anchor:indexes.length===1?snapshot.anchor?.(bends[indexes[0]]):undefined,
  reply:'I aimed for '+Math.abs(percent)+'% '+(percent<0?'tighter':'more open')+' at '+
    indexes.map(i=>bends[i][4]+' m').join(', ')+'. Check the measured radii below.'};
}

export async function roadReply(request,snapshot,text,turns,focus,fromPainter=false){
 const {state}=snapshot;
 if(state.mode==='survey'&&snapshot.survey)return surveyReply(snapshot,text,turns);
 const s=text.trim().toLowerCase().replace(/[.!?]+$/,'').replace(/[,]+/g,'').replace(/’/g,"'");
 if(state.edgeRepair===1&&
    /^(?:(?:please|can you|could you|would you|automatically|auto) )*(?:fix|repair|ease|smooth|resolve|remove) (?:all |the |those |these |my |any )*tight (?:inside |inner )?edges?(?: warnings?| errors?| issues?)?(?: for me| automatically| please)*$/.test(s)){
  if(!state.tightEdges)return {reply:'There are no tight inside edges to repair.'+(state.warning?' The remaining issue is '+state.warning+'.':'')};
  return {operation:action('repairEdges','')};
 }
 if(state.bendRefit===1){
  if(/\b(?:pen tool|pen mode|bezier|bézier|curve handles?|pen handles?)\b/.test(s)||/\b(?:use|find|activate) (?:the )?pen\b/.test(s))
   return {reply:'Choose Pen (P) on the map. Click for a corner or drag as you place a point to set the curve. Select a point and drag a blue handle. Alt-drag a handle to adjust one side, or Alt-drag the point to link both sides again. Ctrl-click the point for automatic smoothing. Esc exits Pen. Expand Free Draw tutorial below the road measurements for a practice bend.'};
  if(/\b(?:add|insert|place)\s+(?:a |another |new )*point\b/.test(s)&&!/\b(?:end|extend|append)\b/.test(s))
   return {reply:'In plan view choose Add point beside Undo or press 2 in the map. Click the road between two white points, then drag the new point to reshape it. Esc cancels. Drag the gold point for a fixed hairpin.'};
  const command=s.replace(/^(?:ok |so |instead |please |can you |could you |i need |it doesn.t matter )+/,'');
  const all=command.match(/^(?:make |widen |open (?:up )?)?all (?:the )?(?:remaining )?(?:turns|bends|corners)(?: after this point| from here| ahead| to the finish)?(?: wider| widened| wider and longer| up)?(?: by (\d+(?:\.\d+)?)%)?$/);
  const next=command.match(/^(?:widen|open(?: up)?|make) (?:the )?next (?:turn|bend|corner)(?: wider)?(?: by (\d+(?:\.\d+)?)%)?( then the next then the next| then move the little arrow to the next turn and repeat)?$/);
  if((all||next)&&/\b(?:widen|wider|widened|open)\b/.test(command)){
   const factor=(100+Number((all||next)[1]??40))/100;
   if(factor<=1||factor>2)return {reply:'Choose a radius increase above 0% and up to 100%.'};
   return {operation:all||next[2]?.includes('repeat')?action('openRemaining',factor):action('openBends',factor,next[2]?3:1)};
  }
  if(turns.at(-1)?.outcome==='Proposed only.'&&['openBends','openRemaining','repairEdges'].includes(turns.at(-1).actions?.[0]?.value)&&/^(?:ok go|go|ok|apply|do it)$/.test(s))
   return {reuse:true,reply:'Choose Apply on the preview to change the sketch.'};
  if(turns.at(-1)?.failed&&/^(?:ok go|go|what|what is going on|still nothing|why|ok)?$/.test(s))
   return {reply:'No preview was created. The sketch is unchanged. '+turns.at(-1).outcome};
 }
 const pending=turns.findLast(t=>t.outcome==='Proposed only.');
 if(pending?.target?.number&&/^(?:(?:actually|no|never mind|nevermind) )?(?:nevermind|never mind|cancel|discard|scratch that|drop it|leave (?:it|that one) alone|don't change (?:it|that one)|(?:cancel|discard) (?:it|that|the preview))$/.test(s)){
  return {discard:true,focus:pending.target.number,reply:'I dropped that preview. The road is unchanged.'};
 }
 if(pending?.target?.number&&/^(?:try it|preview it|show (?:it|me that)|show me the preview)$/.test(s))
  return {reuse:true,focus:pending.target.number,reply:'Use Apply to keep this preview.'};
 const note=!fromPainter&&state.sketchEdits===1&&noteRequest(text,turns.filter(t=>t.preference).map(t=>t.preference),focus);
 if(state.sketchEdits===1&&state.points&&snapshot.fitCorner&&!note?.reply){
  const ref=focusedCorner(text)??focus;
  if(ref&&/\b(?:what (?:exactly )?(?:changed|did we (?:do|change)|have we changed)|which changes|what(?:'s| is) (?:its |the )?radius|show (?:me )?(?:the |its )?measurements)\b/.test(s)){
   const bend=snapshot.allBends()[ref-1];
   if(!bend)return {reply:'I can’t find Turn '+ref+' on this road.'};
   const history=turns.filter(t=>t.target?.number===ref&&['Applied as an unsaved edit.','Saved edit.'].includes(t.outcome));
   const lines=['Turn '+ref+' · '+(bend[2]>0?'right':'left')+' · '+bend[0]+'–'+bend[1]+' m',
    'Current sampled radius '+bend[3]+' m. Tightest point at '+bend[4]+' m.'];
   for(const t of history.slice(-3))lines.push((t.measurements??'').split('\n').filter(l=>l.includes('→')).join('\n'));
   if(!history.length)lines.push('I don’t have a recent applied change for this turn.');
   if(pending?.target?.number===ref)lines.push('The preview is still waiting for Apply.');
   return {focus:ref,reply:lines.join('\n')};
  }
  const intent=cornerIntent(text,focus);
  if(intent){
   const preview=fitRequest(snapshot,turns,intent);
   if(preview.plan&&!snapshot.current())throw Error('The sketch changed. Ask again here.');
   return note?{...note,...preview}:preview;
  }
 }
 if(note)return note.reply?note:{...note,reply:'I’ll keep “'+note.preference+'” in mind. Save this sketch to keep your brief.'};
 if(state.sketchEdits===1&&asksForBrief(s))
  return {reply:briefSummary(driveMemory(turns))};
 if(pending&&/^(?:yes|yep|ok|okay|great|perfect|sounds good|looks good|go ahead|apply|do it|go with (?:it|that)|i like it|that'?s fine)(?: (?:please |go ahead and )?(?:draw it(?: for me)?|apply it|do it|go ahead|please))?$/.test(s)){
  return {reuse:true,focus:pending.target?.number,reply:'Your preview is ready. Use Apply to keep this exact version.'};
 }
 if(state.sketchEdits===1&&state.points){
  if(/^(?:(?:it'?s|this is|that'?s|feels|it feels) )?(?:a bit |way )?too (?:wide|narrow|tight)$/.test(s))
   return {reply:'Do you mean the width of the driving lane or the shape of the corners?'};
  if(turns.at(-1)?.reply?.startsWith('Do you mean the width')){
   const wider=/too (?:narrow|tight)/i.test(turns.at(-1).request);
   if(/^(?:the )?(?:road|lane|driving lane|width)(?: width)?$/.test(s)&&!state.variableWidth&&Number.isFinite(state.width)){
    const width=Math.round((state.width+(wider ? .5 : -.5))*10)/10;
    if(width>=3&&width<=12)return {reply:'Try half a metre '+(wider?'wider':'narrower')+' along the whole road. The line stays the same.',operation:action('roadWidth',width)};
   }
   if(/^(?:the )?(?:turns|bends|corners)(?: please)?$/.test(s))
    return {reply:'Which ones? Try “'+(wider?'Open the next two turns':'Tighten the second right')+' by 10%”.'};
  }
  const clarified=turns.at(-1)?.reply?.startsWith('Do you mean the width')?
   s.replace(/^(?:sorry )?(?:i meant )?(?:the )?(?:corners|bends|turns)(?: not (?:the )?(?:lane|road))?[.!]? /,''):s;
  const section=sectionRequest(text,snapshot,turns);
  if(section)return section;
  const tuned=tuneRequest(clarified,snapshot,turns);
  if(tuned)return tuned;
 }
 const prior=turns.findLast(t=>t.actions?.[0]?.value==='stage'&&t.outcome==='Proposed only.');
 const previous=turns.findLast(t=>t.request)?.request??'';
 const follow=prior&&!/\b(?:new|scratch|start over)\b/.test(s);
 const drive=driveBrief(text,follow?prior.drive:undefined);
 const sketch=state.stageGenerator===1&&group(state.mode)==='sketch';
 if(sketch&&!state.points&&!/\b(?:don't|never|do not|what|why|how|is that|can i|could i)\b/.test(s)){
  const distance=s.match(/\b(\d+(?:\.\d+)?)\s*km\b/);
  const revision=/\b(?:okay|actually|let's|make that|instead)\b/.test(s);
  if(revision&&!prior)Object.assign(drive,driveBrief(text,driveBrief(previous)));
  if(follow){
   const [length,style,terrain]=prior.actions[0].detail.split(',');
   const size=s.match(/^(?:actually |please )?(?:make (?:that|it|the road|the lane) |try )?(\d+(?:\.\d+)?)\s*m (?:wide|wide instead)$/);
   if(size){
    if(+size[1]<3||+size[1]>12)return {reply:'Choose a driving width from 3 to 12 m.'};
    return {operation:action('stage',[length,style,terrain,size[1]].join(',')),drive,keepLayout:true,
     reply:'Same layout, with a '+size[1]+' m lane.'};
   }
   if(/^(?:actually |please )?(?:no|without|skip|avoid) (?:any )?(?:hairpins|switchbacks)(?: please| this time)?$/.test(s))
    return prior.clearOfHairpins?{reuse:true,drive,reply:'This preview already avoids hairpins. I’ll keep that constraint on Shuffle.'}:
     {operation:prior.actions[0],drive,reply:'I’ll try a new layout without hairpins.'};
  }
  if(distance&&(Number(distance[1])>10||Number(distance[1])<.5)&&/\b(stage|track|road|route)\b/.test(s))
   return {reply:'I can generate 0.5 to 10 km at a time. Would you like a 10 km starting layout or a shorter one?'};
  if(distance&&(drive.pass||drive.sequence||drive.noHairpins)&&
     !/\b(?:exactly|specific|bank|camber|jump|crest|left|right|except|only|not|dont)\b/.test(s)&&
     (/\b(?:draw|build|create|make|want|sketch|generate|give me|design)\b/.test(s)||revision)){
   const clean=s.replace(/\b(?:no|without|avoid|skip|zero) (?:any |the )?(hairpins?|switchbacks?)\b/g,'');
   const operation=stageRequest('draw a '+distance[0]+' stage '+clean,state);
   if(operation){
    const fields=operation.detail.split(',');
    if(follow&&!/\bwide\b/.test(s))fields[3]=prior.actions[0].detail.split(',')[3];
    if(+fields[3]<3||+fields[3]>12)return {reply:'Choose a driving width from 3 to 12 m.'};
    return {operation:action('stage',fields.join(',')),drive,reply:'Here’s a first layout. You can adjust individual turns after applying it.'};
   }
  }
 }
 const answer=await interpretRoad(request,snapshot,text,turns);
 if(answer.operation&&snapshot.fitCorner&&state.points&&localReference(text,focus)){
  return {focus:focusedCorner(text)??focus,reply:'I couldn’t verify that the other turns would stay in place. Shall we change the radius, the camber or the driving width here?'};
 }
 if(answer.operation?.value==='stage')return {...answer,drive};
 return answer;
}

async function interpretRoad(request,snapshot,text,turns){
 const {state}=snapshot;
 if(state.sketchEdits===1&&terrainRequest(text))
  return {reply:'The inside verge now narrows gradually through tight turns. When you create the stage, Contour fits the ground to the sketch and keeps your driving line. To compare an older stage with the new terrain, ask “fix the kinks” from its painting.'};
 if(state.roadMath===1&&text.toLowerCase().replace(/[.!]$/,'')===rollers.toLowerCase()){
  if(state.station+200>state.length)return {reply:'Move back until there are at least 200 m left.'};
  return {operation:action('design',JSON.stringify({from:'here',to:state.station+200,
   rise:'u pi * 4 * sin a *',trials:[1,.7,.4],score:'grade 8 - 0 max a -'}))};
 }
 const operation=(state.bendRefit===1&&bendRequest(text,turns))||quickPlan(text,state);
 if(operation)return {operation};
 if(/^(?:help|what can you do|what can i ask)[.!?]*$/i.test(text))
  return {reply:state.mode==='survey'?snapshot.description:'Try one of these requests with your own numbers.\n\n'+examples[group(state.mode)].join('\n')};

 const fallback=stageRequest(text,state);
 if(fallback&&newStages.includes(text))
  return {operation:fallback};
 const config=await request('status',{}).catch(()=>({}));
 if(fallback&&(!config.chat||config.workspace!==2||config.roadEditor!==1||config.stageGenerator!==1))return {operation:fallback};
 if(!config.chat||config.workspace!==2||config.roadEditor!==1){
  if(state.sketchEdits===1)return {reply:state.points?
   'The planner is offline. I can still tune turns here. Try “Tighten the second right by 10%” or “Make the road 6 m wide”.':
   'The planner is offline. Try “Draw a 3 km stage, fast then technical, no hairpins” to start locally.'};
  return {reply:state.mode==='survey'?snapshot.description:'I couldn’t reach the road planner. Try sending again. The local road commands above still work.'};
 }
 if(!snapshot.current())throw Error('The editor changed. Ask again here.');
 const recent=turns.slice(-6);
 const memory=state.sketchEdits===1?driveMemory(turns):undefined;
 const encode=()=>JSON.stringify({state:{roadEditor:memory?{...state,appliedBrief:memory}:state},turns:recent});
 while(recent.length>1&&encode().length>62000)recent.shift();
 const context='Contour workspace v2\n'+encode();
 let result;
 try{result=await request('plan',{text,context})}
 catch(error){
  if(fallback&&/offline|unavailable|timed out|couldn.t finish planning/i.test(error.message))return {operation:fallback};
  throw error;
 }
 if(!snapshot.current())throw Error('The editor changed while I was thinking. Ask again here.');
 if(!result.reply||result.proposal||!Array.isArray(result.actions))throw Error('I couldn’t verify that reply. Try a road command.');
 if(result.intent==='discuss'&&!result.actions.length)return {reply:result.reply};
 if(result.intent!=='preview')throw Error('I couldn’t verify that road preview.');
 if(state.points&&!fallback&&result.actions.some(a=>a.value==='stage'))
  return {reply:'I kept your sketch. To replace the whole road, ask for a new stage explicitly. To adjust this section, try “Open the next 4 bends by 30%”.'};
 checkRoadPlan(state,result.actions);
 return {reply:result.reply,operation:result.actions.length===1?result.actions[0]:result.actions};
}

// One bounded revision of an invalid mathematical design. The correction
// cannot switch to a different action, bypass validation or apply a preview.
export async function designPreview(request,snapshot,text,turns,answer){
 if(answer.operation?.value!=='design')return answer;
 try{return {...answer,plan:proposal(snapshot,answer.operation)}}
 catch(error){
  if(!snapshot.current()||text.toLowerCase().replace(/[.!]$/,'')===rollers.toLowerCase())throw error;
  const failed={request:text,actions:[answer.operation],failed:true,outcome:error.message.slice(0,300)};
  const revised=await roadReply(request,snapshot,text,[...turns,failed]);
  if(!revised.operation)return revised;
  if(revised.operation.value!=='design')throw error;
  return {...revised,plan:proposal(snapshot,revised.operation)};
 }
}

function designCharts(box,plan){
 for(const key of plan.graphs){
  const [index,title]=({curve:[5,'Curvature (1/km)'],rise:[2,'Height (m)'],width:[3,'Driving width (m)'],camber:[4,'Camber (%)']})[key];
  const values=plan.comparison.flat().map(p=>p[index]);
  const lo=Math.min(...values),hi=Math.max(...values);
  const label=document.createElement('div');
  label.textContent=title+' · '+lo.toFixed(2)+' to '+hi.toFixed(2);
  const canvas=document.createElement('canvas');
  canvas.width=480;canvas.height=100;canvas.className='rw-map';
  canvas.setAttribute('aria-label',label.textContent+' · original gold, proposed blue');
  const ctx=canvas.getContext('2d');
  plan.comparison.forEach((line,j)=>{
   ctx.beginPath();
   line.forEach((p,i)=>ctx.lineTo(10+460*i/(line.length-1),90-80*(p[index]-lo)/(hi-lo||1)));
   ctx.lineWidth=j?3:6;ctx.strokeStyle=j?'#70d9ff':'#ffca66';ctx.stroke();
  });
  box.append(label,canvas);
 }
 if(!plan.trials?.length)return;
 const details=document.createElement('details'),title=document.createElement('summary');
 title.textContent='Compare trials';details.append(title);
 for(const t of plan.trials){
  const row=document.createElement('div');
  row.textContent='a = '+t.a+' · '+(t.error||'score '+Number(t.score.toPrecision(4))+' · '+
   Math.round(t.length)+' m · peak grade '+t.grade.toFixed(1)+'% · '+t.turns+' turn runs');
  details.append(row);
 }
 box.append(details);
}

export function mountRoadWizard(button,dialog,read,request,pause){
 const panel=document.createElement('div');
 panel.className='road-wizard';panel.hidden=true;panel.id=button.id+'Panel';
 panel.setAttribute('role','region');panel.setAttribute('aria-label','Contour Wizard');
 panel.innerHTML='<div class="rw-title"><strong>✦ Contour Wizard</strong><button type="button" aria-label="Close Wizard">×</button></div>'+
  '<div class="rw-log" role="log"></div><form><textarea rows="2" maxlength="2000" aria-label="Ask Contour Wizard" placeholder="Ask about this road…"></textarea>'+
  '<button class="primary">Send</button></form><div class="rw-privacy">Save keeps this road’s brief locally. Remember saves notes on named roads. Other questions share recent chat, your sketch brief, editor settings and sampled road measurements with the Wizard host and OpenAI. No files or GPS points are attached.</div>';
 dialog.append(panel);
 button.setAttribute('aria-controls',panel.id);button.setAttribute('aria-expanded','false');
 const log=panel.querySelector('.rw-log'),form=panel.querySelector('form'),input=panel.querySelector('textarea');
 const send=form.querySelector('button');
 let turns=[],focus;
 let pending,serial=0;
 function say(text,role=''){
  const p=document.createElement('div');p.className=role;p.textContent=text;log.append(p);
  log.scrollTop=log.scrollHeight;
  return p;
 }
 function option(parent,label,click,primary=false){
  const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=click;
  if(primary)b.className='primary';
  parent.append(b);
 }
 function discard(){
  pending?.plan.discard?.();pending?.box.remove();pending=null;
 }
 function close(){
  serial++;
  if(pending)pending.record.outcome='Discarded.';
  discard();panel.hidden=true;button.setAttribute('aria-expanded','false');
  send.disabled=false;input.value='';turns=[];focus=undefined;log.replaceChildren();
 }
 function examplesPanel(){
  const details=document.createElement('details'),summary=document.createElement('summary');
  summary.textContent='Examples';
  const actions=document.createElement('div');
  actions.className='rw-options';
  details.append(summary,actions);log.append(details);
  return actions;
 }
 function intro(){
  const snapshot=read(),{state,description,sections,pick}=snapshot;
  if(snapshot.memory)turns=snapshot.memory.turns;
  const mode=group(state.mode);
  if(mode==='survey'){
   input.placeholder='Ask about roads, ground or GPX…';
   panel.querySelector('.rw-privacy').textContent='Survey checks and this chat stay on this PC. Your source files stay unchanged.';
   const survey=snapshot.survey;
   if(survey.blocked)say(description);
   const actions=examplesPanel();
   if(survey.preflight){
    for(const label of ['I only have a GPX','Which terrain file do I need?','My file won’t open'])
     option(actions,label,()=>ask(label));
    option(actions,'Choose ground…',snapshot.pickGround,true);
   }else if(survey.explorer){
    const view=survey.explorer;
    if(view.roads.length)option(actions,'Compare roads',()=>ask('Which road is the longest?'));
    if(!view.coarse&&!view.searching){
     if(!view.marks)option(actions,'Pick start and finish',()=>snapshot.areaAction('ends'));
     option(actions,view.marks?'Trace my marks':'Find roads',()=>snapshot.areaAction('search'));
    }
    option(actions,'Open area to draw',()=>snapshot.areaAction('open'));
   }else if(survey.blocked){
    const {advice}=survey;
    if(advice?.convertible){
     const mask=advice.masked_value!=null;
     const label=mask?'Leave empty · ':'Heights in ';
     const prefix=mask?'Leave missing cells empty. Heights in ':'Heights in ';
     if(advice.units)option(actions,mask?'Leave empty and preview':'Preview conversion',()=>ask(mask?'Preview with missing cells left empty':'Preview conversion'));
     else for(const unit of ['metres','international feet','US survey feet'])
      option(actions,label+unit,()=>ask(prefix+unit));
    }
    option(actions,'Choose another ground file…',snapshot.pickGround);
   }else{
    if(snapshot.findRoad&&!sections.length)option(actions,snapshot.findLabel||'Find a road',snapshot.findRoad);
    option(actions,'Choose GPX…',pick);
    if(!sections.length&&!survey.problem&&survey.coverage)option(actions,'Check my terrain',()=>ask('Check my terrain'));
    if(state.points>=2)option(actions,'Check current line',()=>ask('Check the current line'));
    if(survey.grid&&survey.spacing[0]<4&&survey.coverage?.missing&&(survey.warning||survey.missingFix))
     option(actions,'Try a coarser grid',()=>ask('Preview a coarser grid'));
    if(survey.missingFix||survey.options.some(c=>c.gap||c.overlap))option(actions,'Show problem on map',()=>ask('Show the file problem on the map'));
    if(sections.length>1)option(actions,'Longest covered section',()=>ask('Preview the longest covered section'));
    let list=actions;
    if(sections.length>4){
     list=document.createElement('details');
     const title=document.createElement('summary');title.textContent='All '+sections.length+' sections';
     list.append(title);actions.append(list);
    }
    sections.forEach((label,i)=>option(list,(i+1)+'. '+label,()=>ask('Preview section '+(i+1))));
   }
  }else{
   const label=mode==='installed'?(state.draft?'Draft road':'Installed road'):state.mode==='plan'?'Free Draw':'3D sketch';
   say(label+' · '+state.station+' m of '+state.length+' m','rw-caption');
   const actions=examplesPanel();
   const prompts=mode==='sketch'&&!state.points?
    [...newStages,'Add a 200 m straight']:examples[mode];
   for(const label of prompts)option(actions,label,()=>ask(label));
  }
 }
 function show(text,history=[]){
  focus=undefined;
  close();pause?.();panel.hidden=false;button.setAttribute('aria-expanded','true');
  try{intro()}catch(error){say(error.message)}
  log.scrollTop=0;input.focus({preventScroll:true});
  if(typeof text==='string'&&text){
   for(const t of history.slice(-4))rememberTurn(turns,{request:t.request,reply:t.reply});
   ask(text,undefined,undefined,true);
  }
 }
 async function ask(text,shuffle,hideRoute,fromPainter=false){
  if(!text||send.disabled||panel.hidden)return;
  if(/^new chat[.!]?$/i.test(text)){
   turns.splice(0,turns.length,...restoredRoad(compactRoad(turns)));show();return;
  }
  if(!shuffle){say(text,'rw-mine');input.value=''}
  send.disabled=true;
  const turn=++serial;
  let attempted;
  const wait=say('Checking…','rw-caption');
  try{
   const active=read();
   if(active.survey&&pending?.current&&!pending.current()){
    pending.record.outcome='Superseded before applying.';
    discard();
    say('The line or settings changed, so I dropped the earlier preview.');
   }
   if(active.memory&&/^forget this road[.!]?$/i.test(text)){
    await active.memory.clear();
    if(serial===turn){show();say('Wizard memory cleared for this road. The road is unchanged.')}
    return;
   }
   const snapshot={...active,current:()=>serial===turn&&!panel.hidden&&active.current()};
   if(active.survey?.grid)snapshot.gridProgress=()=>{wait.textContent='Reading the original ground points and checking the new grid…'};
   const answer=shuffle?{operation:shuffle,drive:pending?.record.drive}:await roadReply(request,snapshot,text,turns,focus,fromPainter);
   if(serial!==turn)return;
   focus=answer.focus??focusedCorner(answer.preference??text);
   if(answer.discard&&pending){
    pending.record.outcome='Discarded.';
    discard();
   }
   if(answer.reuse&&pending){
    wait.remove();
    if(answer.drive)pending.record.drive=answer.drive;
    const label=pending.plan.groundPreview?'Use this ground':pending.plan.samples&&active.state.points?'Replace whole sketch':'Apply';
    if(answer.previewLongest)pending.previewLongest=true;
    say((answer.drive||active.survey)&&answer.reply?answer.reply:'Here’s the same preview. Choose '+label+' to keep it.');
    log.append(pending.box);
    return;
   }
   const {reply,operation,plan:design}=await designPreview(request,active,text,turns,answer);
   if(serial!==turn)return;
   wait.remove();
   if(answer.preference){
    if(active.memory?.scope){
     await active.memory.note(answer.preference,answer.replaceNote);
     if(serial!==turn)return;
     say(answer.confirmation??(answer.replaceNote===undefined?'Saved':'Updated')+' for this road — “'+answer.preference+'”');
    }else{
     rememberTurn(turns,{request:text,preference:answer.preference,replaceNote:answer.replaceNote});
     if(!answer.focus)say(reply);
    }
    if(!answer.focus)return;
   }
   if(reply&&!operation&&!design)say(reply.replace(/\*\*([^*]+)\*\*/g,'$1'));
   if(answer.pickGround&&active.pickGround)option(say('','rw-options'),'Choose ground…',active.pickGround);
   if(answer.area&&active.areaAction){
    const label={ends:'Pick start and finish',search:'Find a road',open:'Open area to draw',browse:'Whole survey'}[answer.area];
    option(say('','rw-options'),label||'Preview road '+answer.area+(answer.reverseRoad?' in reverse':''),()=>active.areaAction(answer.area,answer.reverseRoad));
   }
   if(answer.findRoad&&active.findRoad)option(say('','rw-options'),answer.findRoad,active.findRoad);
   if(answer.pickGuide&&active.pick)option(say('','rw-options'),'Choose GPX…',active.pick);
   const record={request:text,reply:reply?.slice(0,1600),anchor:answer.anchor,protect:answer.protect,attempt:answer.attempt};
   if(answer.findRoad&&active.survey?.search)record.surveySearch=active.survey.search;
   if(Number.isInteger(answer.area))record.surveyRoad={id:answer.area,reverse:!!answer.reverseRoad};
   if(answer.surveyShift)record.surveyShift=answer.surveyShift;
   if(answer.surveyBand)record.surveyBand=answer.surveyBand;
   if(answer.surveyGrid)record.surveyGrid=answer.surveyGrid;
   rememberTurn(turns,record);
   attempted=record;
   if(!operation&&!design){
    if(pending?.record.target?.number&&focus&&pending.record.target.number!==focus){
     pending.record.outcome='Superseded before applying.';
     discard();
    }
    return;
   }
   const plan=answer.keepLayout&&pending?.plan.withWidth?
    pending.plan.withWidth(Number(operation.detail.split(',')[3])):design??proposal(active,operation,answer.drive);
   if(reply&&operation?.value!=='repairEdges'&&operation?.value!=='openBends'&&operation?.value!=='openRemaining')say(reply.replace(/\*\*([^*]+)\*\*/g,'$1'));
   if(operation?.value==='stage'&&pending?.plan.samples&&!/\b(?:new|scratch|start over)\b/i.test(text))
    record.originalBrief=pending.record.originalBrief??pending.record.request;
   record.startedBlank=!active.state.points;record.feel=answer.feel;
   if(pending)pending.record.outcome='Superseded before applying.';
   discard();
   record.drive=answer.drive;record.target=answer.target;record.clearOfHairpins=plan.clearOfHairpins;
   record.actions=operation?[operation].flat():[];record.outcome='Proposed only.';
   record.measurements=plan.summary.slice(0,1400);
   if(plan.gridStats)record.gridStats=plan.gridStats;
   const box=say(plan.summary,'rw-plan');
   pending={box,plan,record,current:active.survey?active.current:null};
   if(answer.locate)plan.locate?.();
   if(plan.comparison)stagePreview(box,plan.comparison.flat(),false,plan.comparison);
   if(plan.graphs)designCharts(box,plan);
   if(plan.groundPreview){
    const image=document.createElement('img');image.className='rw-map';
    image.alt='Converted ground preview. Dark gaps have no height data.';image.src=plan.groundPreview;
    box.append(image);
   }
   const blind=plan.samples&&stagePreview(box,plan.samples,hideRoute??/surprise|blind|unpredict|don['’]?t want to know|no spoilers/i.test(text));
   const buttons=document.createElement('div');box.append(buttons);
   if(plan.locate)option(buttons,'Zoom to problem',plan.locate);
   option(buttons,plan.groundPreview?'Use this ground':plan.samples&&active.state.points?'Replace whole sketch':'Apply',async()=>{
    if(send.disabled||pending?.plan!==plan)return;
    try{
     if(!active.current())throw Error('The road or position changed. Ask again here.');
     if(plan.groundPreview){
      send.disabled=true;
      await plan.apply();
      if(pending?.plan!==plan||panel.hidden)return;
      const previewLongest=pending.previewLongest;
      show();
      const road=record.surveyGrid&&read().survey?.search;
      say((record.surveyGrid?'Using the new grid. ':'Using the converted ground for this review. ')+
       (road?.length?'Use the road preview to check the result. ':'')+
       'Verify that it is LiDAR bare earth with heights in metres before ticking the confirmation.');
      if(previewLongest)await ask('Preview the longest covered section');
      return;
     }
     plan.apply(!!blind?.checked);appliedTurn(turns,record);discard();
     say(active.survey?'Guide applied. Undo GPX restores the previous line. Check the fit with Review road.':
      blind?.checked?'Ready at the start. Hold W to ride. Map reveals the route. Undo restores your previous sketch.':'Applied. You can undo this in the editor.');
    }catch(error){if(pending?.plan===plan){discard();say(error.message)}}
    finally{send.disabled=false}
   },true);
   if(plan.samples)option(buttons,'Shuffle',()=>{record.outcome='Shuffled.';ask(text,operation,blind.checked)});
   option(buttons,'Discard',()=>{if(send.disabled||pending?.plan!==plan)return;discard();record.outcome='Discarded.';say('Discarded. The road is unchanged.')});
  }catch(error){
   if(serial===turn){
    wait.remove();
    if(attempted){
     Object.assign(attempted,{failed:true,reply:'No preview. Sketch unchanged.',outcome:error.message.slice(0,300)});
     if(pending){pending.record.outcome='Superseded before applying.';discard()}
     say('No preview created. Nothing was applied.');
    }
    say(error.message==='Unsupported workspace operation.'?
     'For wider bends use a multiplier above 1 up to 2 and 1–12 bends. Use 0.5–10 km for a generated stage. Straights can extend to 29 km, hairpin radius 8–100 m, road width 3–12 m, grade ±50%, banking ±16°, turn banking 1–12°, a rise or dip up to 20 m over 20–500 m, bank width 6–18 m and smoothing 0–100 m.':error.message);
   }
  }finally{if(serial===turn){send.disabled=false;log.scrollTop=log.scrollHeight}}
 }
 if(button.id==='sketchWizard'){
  const repair=dialog.querySelector('#roadRepair');
  if(repair)repair.onclick=()=>show('Fix tight edges');
 }
 button.onclick=()=>panel.hidden?show():close();
 dialog.addEventListener('roadchange',()=>{if(!panel.hidden)show()});
 panel.querySelector('.rw-title button').onclick=close;
 form.onsubmit=e=>{e.preventDefault();ask(input.value.trim())};
 panel.onkeydown=e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s')return;
  e.stopPropagation();
  if(e.key==='Escape'){e.preventDefault();close();button.focus()}
  if(e.target===input&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();form.requestSubmit()}
 };
 dialog.addEventListener('close',close);
 return show;
}
