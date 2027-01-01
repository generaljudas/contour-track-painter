// Turn descriptions are design goals. A preview measures radius, width and
// crossfall only. The Wizard has no car simulation or scenery visibility test.
import {asksForBrief,focusedCorner,preferenceFor} from './road_memory.js';

const label=/\b(?:turn|corner|bend)\s*#?\s*\d+\b/g;
const relative=/\b(first|second|third|fourth|fifth|sixth|next|last|final|\d+(?:st|nd|rd|th)) (left|right|bend|corner|turn)\b/g;
const normal=text=>text.toLowerCase().trim().replace(/’/g,"'").replace(/[.!?]+$/,'');
const view=/\b(?:view|sight[ -]?lines?|visibility|blind|reveal|visible|see (?:more|less|the|further|farther|past))\b/;
const banking=/\b(?:bank(?:ed|ing)?|camber(?:ed)?|crossfall)\b/;
const hill=/\b(?:crest|dip|compression|rise|hump|brow)\b/;
const lane=/\b(?:lane|width|road surface|driving space|(?:more|less) room (?:on|at|through) (?:the )?(?:entry|exit))\b/;
const saved=/^(?:please )?(?:preview|show|use|try|apply|put|turn|make)\b.*\b(?:brief|preferences?|saved|notes?|discussed|described|asked for|planned|agreed|wanted|look like|feel like|geometry|on the road|into the road)\b|^(?:preview|try|show me) (?:it|that|those|the changes|that turn|(?:turn|bend|corner) #?\d+)$/;
// If an edit names one bend, a fallback cannot silently widen the scope.
export function localReference(text,focus){
 const s=normal(text);
 if(s.match(label)||s.match(relative))return true;
 if(!focus||scope.test(s)&&!/\b(?:rest of the|elsewhere)\b/.test(s))return false;
 // Explicit global commands remain available after discussing a corner.
 return /\b(?:there|here|that|this|it|instead|same|less|more|half|back|earlier|later|entry|exit|apex|again)\b/.test(s);
}

const scope=/\b(?:everyone|every|whole|stage|entire|other corners|all the|next section|opening|middle|finish)\b/;

function readGoal(text){
 const s=normal(text)
  .replace(/(?:,| but| and)\s*(?:keep|leave|without changing) .+$/,'')
  .replace(/^(?:(?:back to |for )?(?:turn|bend|corner) #?\d+[, -]*)?(?:keep|leave) [^,]+?(?:,| but )\s*/,'')
  .replace(/\b(?:instead of|rather than|not a|not another)\b.*$/,'');
 const mild=/\b(?:slightly|little|touch|bit|subtle|gently|hair)\b/.test(s);
 const goal={};
 const easy=/\b(?:keep (?:it|this) pinned|carry (?:more )?pace|stay on it|flat[ -]out|full throttle|no brak(?:ing|es)|no lift|no need to brake|less braking|lighter braking|brake less|brake a little less|stay on (?:the )?(?:gas|throttle|power)|stay flat|stay planted|take (?:it|that) flat|carry speed|brush the brake|touch (?:of|on) the brakes|keep (?:my |your )?foot (?:in|down)|flat through|roll through|(?:dab|tap) (?:on )?(?:the )?brakes|(?:quick|gentle|slight|little) lift|brush (?:of )?(?:the )?brakes|(?:small |just a |a |only a |slight |gentle |quick |little |brief )lift|lift off|breath(?:e|ing) off|carry (?:more |my )?(?:speed|momentum)|keep (?:the )?flow|keep (?:my |the )?(?:speed|momentum)|flow(?:ing|s|ier)?|smoother|smooth (?:out )?(?:the )?(?:line|bend|corner|turn|it)|more forgiving|calmer|less (?:nervous|snappy|edgy|technical|intimidating|abrupt|harsh|aggressive|punishing)|more confidence|more relaxed|relax|sweepier|less of a stop|let me breathe|more flowing|easier|more open|soften|gentler|less demanding|faster|more speed|sweeper)\b/.test(s);
 const hard=/\b(?:(?:big|hard|heavy) stop|hard on (?:the )?brakes|mash the brakes|get on the brakes|heavy on the brakes|hard(?:er)? brak(?:ing|e|es)|heavy braking|more braking|(?:hit|stand on|lean on) the brakes|trail brak(?:ing|e)|brake more|brake a little more|brak(?:ing|e) (?:hard|harder|later)|(?:a )?(?:proper |real |big |heavy |serious )+braking (?:zone|point)|scrub (?:off )?(?:a lot of |more )?speed|slower|more technical|more nervous|more demanding|more bite|late braking)\b/.test(s);
 const open=/\b(?:open(?: it| that)? up|open|ease|softer)\b/.test(s)&&!/\b(?:view|sightline|road|lane|width|camber|banking|exit|entry)\b/.test(s);
 const tighter=/\b(?:tighten|tighter|sharper|sharpen)\b/.test(s)&&!/\b(?:lane|width|entry|exit)\b/.test(s);
 if((easy||open)&&(hard||tighter))return {conflict:true};
 if(open||tighter)goal.percent=(open?1:-1)*(mild?5:12);
 if(easy||hard)goal.percent=(easy?1:-1)*(mild?5:hard?14:/flat[ -]out|full throttle|no lift/.test(s)?14:9);
 if(/\bapex\b/.test(s)&&!/\b(?:view|see|sightline|braking|brakes|camber|width)\b/.test(s)){
  if(/\b(?:late|later|delay|delayed)\b/.test(s))goal.apexShift=mild?4:8;
  if(/\b(?:early|earlier|sooner)\b/.test(s))goal.apexShift=mild?-4:-8;
 }
 if((banking.test(s)||/\b(?:lean(?:ing)? (?:away from|into) the (?:turn|bend|corner))\b/.test(s)||/\b(?:entry|exit) (?:a bit |a little )?(?:positive|negative|neutral)\b/.test(s))&&!/\b(?:leave|keep|same|without|don't|unchanged)\b.*\b(?:bank|banking|camber)\b/.test(s)){
  if(/\b(?:neutral|level|flat|zero|flatten|no (?:camber|banking))\b/.test(s.replace(/flat[ -]out/g,'')))goal.camber=0;
  else if(/\b(?:more|less) (?:positive |negative |inward |outward |off[ -])?(?:camber|banking)\b/.test(s)){
   const side=/\b(?:negative|outward|off[ -]camber)\b/.test(s)?-1:1;
   goal.bankDelta=side*(/\bless\b/.test(s)?-1:1)*(mild?.75:1.5);
  }
  else if(/\b(?:adverse|negative|outward|outwards|off[ -]camber|bank away|lean(?:ing)? away)\b/.test(s))goal.camber=mild?-1.5:-2.5;
  else if(/\b(?:inward|inwards|positive|supportive|bank into|lean(?:ing)? into|favourable|favorable)\b/.test(s))goal.camber=mild?2:3.5;
 }
 if(lane.test(s)){
  if(/\b(?:wider|widen|more room|more space)\b/.test(s))goal.widthDelta=mild?.25:.5;
  if(/\b(?:narrow|narrower|less room)\b/.test(s))goal.widthDelta=mild?-.25:-.5;
 }
 if(hill.test(s)&&/\b(?:give|add|want|i'd like|would like|need|needs|put|make it|introduce|should|try|create|build)\b/.test(s)&&
    !/\b(?:flatten|existing|before|after|keep|leave|without|no|remove|less|lower|unseen|hidden)\b/.test(s)){
  const up=/\b(?:crest|rise|hump|brow)\b/.test(s),down=/\b(?:dip|compression)\b/.test(s);
  if(up!==down)goal.relief=(up?1:-1)*((mild||/\b(?:small|gentle)\b/.test(s))?.3:.6);
 }
 if(goal.widthDelta||goal.camber!==undefined||goal.bankDelta||goal.relief){
  const part=s.match(/\b(entry|exit)\b/);
  if(part)goal.part=part[1];
 }
 return {goal,visibility:view.test(s)};
}

// A user may move between plain language and units in the same conversation.
// Only consume a single, unambiguous measurement with its matching dimension.
function measurement(s){
 const units=[...s.matchAll(/([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(%|°|degrees?\b|m\b|metres?\b|meters?\b)/g)];
 if(units.length!==1)return;
 const [,amount,unit]=units[0],value=Number(amount);
 const goal={};
 if(banking.test(s)&&!/^(?:m|met)/.test(unit)){
  const outward=/\b(?:negative|adverse|off[ -]camber|outward|outwards|away)\b/.test(s);
  const slope=unit==='%'?value:100*Math.tan(value*Math.PI/180);
  if(Math.abs(value)>12||Math.abs(slope)>12)return;
  goal.camber=outward?-Math.abs(slope):slope;
 }else if(/^(?:m|met)/.test(unit)&&value>0){
  if(/\bapex\b/.test(s)&&/\b(?:later|earlier)\b/.test(s)&&[4,8].includes(value))
   goal.apexShift=s.includes('later')?value:-value;
  else if(hill.test(s)&&value<=2)goal.relief=/\b(?:dip|compression)\b/.test(s)?-value:value;
  else if(/\b(?:wider|narrower|more room|less room|widen|narrow)\b/.test(s))
   goal.widthDelta=/\b(?:less|narrow|narrower)\b/.test(s)?-value:value;
  else if(/\b(?:wide|width)\b/.test(s)&&value>=3&&value<=12)goal.width=value;
  else return;
 }else if(unit==='%'&&value>=1&&value<=50){
  const direction=readGoal(s).goal?.percent;
  if(!direction)return;
  goal.percent=Math.sign(direction)*value;
 }else return;
 const part=s.match(/\b(entry|exit)\b/);
 if(part&&!goal.percent&&!goal.apexShift)goal.part=part[1];
 return goal;
}

export function cornerIntent(text,focus){
 let s=normal(text).replace(/^(?:(?:ok(?:ay)?|hmm|right|well|hey|yeah|yep|please|fine)[, ]+)+/,'');
 if(asksForBrief(s)||!s||preferenceFor(text)||/^(?:actually|on second thought)[, ]+(?:remember|keep in mind)/.test(s))return;
 // A protected bend is not a second edit target.
 const excluded=[];
 s=s.replace(/\b(?:(?:leave|keep) (?:the )?(?:turn|corner|bend) #?(\d+) (?:alone|untouched|unchanged|as (?:it is|is))|(?:don't touch|do not touch|without (?:changing|touching)) (?:turn|corner|bend) #?(\d+))\b/g,
  (_,a,b)=>{excluded.push(Number(a??b));return ''})
  .replace(/^(?:[, .]+|and |but )+|[, .]+(?:and |but )?$/g,'').trim();
 let ask=saved.test(s);
 const num=focusedCorner(s);
 const refs=[...s.matchAll(relative)];
 const place=refs[0];
 const named=[...s.matchAll(label)];
 if(!num&&!place&&!focus&&!ask)return;
 if(!ask&&!num&&!place&&/\b(?:turns|bends|corners|sketch|tool|dialog|file|map|road|lane|stage|layout|route)\b/.test(s)&&
    !/\b(?:there|here|this turn|that turn|entry|exit|apex|that bend)\b/.test(s))return;
 if(!ask&&/\b(?:everyone|every|whole|entire|all the)\b/.test(s)&&
    !/\b(?:keep|leave|unchanged|without|alone)\b/.test(s))return;
 if(/^(?:don't|do not|never|leave .* alone|keep .* unchanged)\b/.test(s))return;
 if(/^(?:what|why|how|should|is|are|does|do (?!the same|that)|describe|tell|explain|would (?:it|that)|can i|could i|did|where|which|i wonder|if )\b/.test(s)||
    /\b(?:never|don't|do not|undo|discard|cancel|save|install|replace|export|measure|advice|discuss|compare|would it)\b/.test(s)||
    text.includes('?')&&!/^(?:could|can|would) (?:we|you)\b/.test(s))return;
 if(!ask&&scope.test(s)&&!num&&!place)return;
 const ref=num??(place?undefined:focus);
 const repeat=/\b(?:same (?:thing|treatment|change)|do that|do the same|(?:i )?meant)\b/.test(s)&&!!(num||place);
 const units=/[%°]|\b\d+(?:\.\d+)?\s*(?:m|metres?|meters?|degrees?)\b/.test(s);
 const scale=/^(?:(?:actually|okay|no|hmm|now|try|please|go|just|make it)[, ]+)*(?:that'?s (?:a bit )?too much|too much|dial (?:it|that) back|tone (?:it|that) down|a (?:bit|little|touch) less|take half (?:of )?(?:that|it) back|half (?:that|as much)|a (?:bit|little|touch) more(?: pronounced)?|more of that|less,? please|back it off|not quite that much)(?: (?:please|a bit|a little))?$/.test(s)?
   (/\bmore\b/.test(s)?1.5:.5):undefined;
 if(!ask&&!scale&&!repeat&&!/^(?:open |tighten |sharpen |smooth |apex |put |move |actually|on second thought|no[, ]|turn |bend |corner |for |at |on |back to |go back|let's |i |i'd |it |that |the |just |only |more |less |a |make |give |ease |soften |try |show |preview |please |can |could |would |bank |keep |leave |now |change |switch |let |reduce |lighten |add |use |take |carry |bring |help )/.test(s))return;
 const request=readGoal(s.replace(/,\s*not (?:stand on them|a hard stop|hard braking|heavy braking)\b.*$/,''));
 if(units){
  const measured=measurement(s);
  if(!measured)return;
  if(measured.camber!==undefined||measured.width||measured.widthDelta||measured.relief){
   delete request.goal?.bankDelta;
   request.goal={...request.goal,...measured};
  }else request.goal=measured;
 }
 if(request.conflict||Object.keys(request.goal).length)ask=false;
 if(!ask&&!scale&&/\b(?:later|earlier)\b.*\b(?:view|sightline)\b/.test(s)&&!request.conflict)request.visibility=true;
 if(!ask&&/\b(?:not|isn't|shouldn't|wouldn't|can't|couldn't|won't)\b/.test(s)&&!scale&&
    !/(?:,\s*not stand on them|\b(?:not a|not another|not) (?:hard |heavy )?brak)/.test(s))return {reply:'Do you want a faster line or a tighter one? I haven’t changed the bend.'};
 if(!ask&&!scale&&!repeat&&!request.conflict&&!request.visibility&&!Object.keys(request.goal).length)return;
 if(named.length+refs.length>1||named.length&&!num||/\b(?:turns|bends|corners)\s+\d+/.test(s))return {reply:'Which single bend should we start with? I’ll keep the others in place.'};
 if(!ref&&!place)return {reply:'Which turn should I preview? You can name a number or say “the next right”.'};
 if(!ask&&/\b(?:add|remove|move|delete|insert) (?:a |the )?(?:turn|bend|corner|jump|straight|hairpin)\b/.test(s))return;
 return {ref,place,ask,scale,repeat,excluded,numeric:units,...request};
}

function selectBend(bends,station,[,ordinal,side]){
 const backwards=ordinal==='last'||ordinal==='final';
 const candidates=bends.flatMap((b,i)=>(backwards||b[1]>=station)&&
  (side==='left'?b[2]<0:side==='right'?b[2]>0:true)?[i+1]:[]);
 const rank=['next','first','second','third','fourth','fifth','sixth'].indexOf(ordinal);
 return backwards?candidates.at(-1):candidates[(rank<0?parseInt(ordinal):Math.max(1,rank))-1];
}

function savedGoal(turns,n){
 const notes=turns.filter(t=>t.preference&&focusedCorner(t.preference)===n);
 const goal={};
 let visibility=false;
 for(const note of notes){
  const part=readGoal(note.preference);
  if(part.conflict)return part;
  visibility||=part.visibility;
  for(const [key,value] of Object.entries(part.goal)){
   if(goal[key]!==undefined&&goal[key]!==value)return {conflict:true};
   goal[key]=value;
  }
 }
 return {goal,visibility};
}

export function fitRequest(snapshot,turns,intent){
 if(intent.reply)return intent;
 const bends=snapshot.allBends();
 const n=intent.ref??selectBend(bends,snapshot.state.station,intent.place);
 if(intent.excluded?.includes(n))return {reply:'You also asked me to leave Turn '+n+' alone. Which turn should change?'};
 const bend=bends[n-1];
 if(!bend)return {reply:n?'I can’t find Turn '+n+'. I counted '+bends.length+' bends from the start.':'I can’t find that bend here. Try its number from the start.'};
 const respond=reply=>({reply,focus:n});
 const refused=(reply,goal)=>({...respond(reply),attempt:{number:n,goal}});
 const current=intent.ask?savedGoal(turns,n):intent;
 if(current.conflict)return respond('Should Turn '+n+' let you carry more speed, or should it need more braking?');
 const recent=turns.filter(t=>t.target?.number&&['Proposed only.','Applied as an unsaved edit.','Saved edit.'].includes(t.outcome));
 const previous=recent.findLast(t=>t.target.number===n);
 const pending=previous?.outcome==='Proposed only.';
 let goal={...current.goal};
 if(intent.repeat&&!Object.keys(goal).length){
  const last=turns.findLast(t=>t.attempt||t.target?.number);
  const prior=last?.attempt??(last?.outcome==='Discarded.'?undefined:last?.target);
  if(!prior||prior.number===n)return respond('Which change would you like to copy to Turn '+n+'?');
  goal={...prior.goal};
  current.goal=goal;
 }
 const surface=snapshot.cornerSurface(bend,goal.part);
 if(intent.ask||goal.percent&&(goal.camber!==undefined||goal.bankDelta||goal.width||goal.widthDelta)){
  // A brief describes the result to keep. Do not keep stepping a relative
  // request forward each time the user reopens or asks for a preview.
  const applied=recent.filter(t=>t.target.number===n&&t.outcome!=='Proposed only.').map(t=>t.target);
  const line=applied.findLast(a=>a.goal.percent||a.goal.apexShift);
  if(line?.after===bend[3]&&line.peak===bend[4]){
   // Repeating the same braking cue while adding a camber preference
   // doesn't call for a second radius change.
   if(intent.ask?Math.sign(goal.percent)===Math.sign(line.goal.percent):goal.percent===line.goal.percent)
    delete goal.percent;
   if(goal.apexShift===line.goal.apexShift)delete goal.apexShift;
  }
  const hill=applied.findLast(a=>a.goal.relief&&a.goal.part===goal.part);
  if(hill&&Math.sign(hill.goal.relief)===Math.sign(goal.relief)&&Math.abs(hill.heightAfter-surface.z)<.01)
   delete goal.relief;
  const width=applied.findLast(a=>a.goal.widthDelta||a.goal.width);
  if(width?.goal.widthDelta===goal.widthDelta&&Math.abs(surface.width-width?.widthAfter)<.01)delete goal.widthDelta;
  const bank=applied.findLast(a=>a.goal.camber!==undefined);
  if(!goal.percent&&Math.abs(surface.camber-goal.camber)<.05)delete goal.camber;
  if(goal.bankDelta&&bank&&Math.abs(surface.camber-bank.goal.camber)<.05&&
     Math.abs(bank.goal.camber-bank.bankBefore-goal.bankDelta)<.05)delete goal.bankDelta;
  if(Object.keys(current.goal).length&&!Object.keys(goal).some(k=>k!=='part'))
   return respond('Turn '+n+' already matches those road changes. Its sampled radius is '+bend[3]+' m.'+
    (current.visibility?' I can’t check the view from the sketch.':''));
 }
 if(goal.bankDelta!==undefined){
  const baseline=pending&&previous.target.goal.part===goal.part?previous.target.goal.camber:undefined;
  goal.camber=(baseline??surface.camber)+goal.bankDelta;
  delete goal.bankDelta;
 }
 let dimension=Object.keys(goal).find(k=>k!=='part');
 if(intent.scale){
  const prior=previous?.target;
  dimension=prior?.dimension;
  if(!dimension)return respond('What should change at Turn '+n+' — braking, the line, camber or height?');
  // Manual edits and Undo can separate a conversation from the current road.
  const measured=snapshot.cornerSurface(bend,prior.goal.part);
  const stale=(!pending&&prior.peak!==bend[4])||bend[3]!==(pending?prior.before:prior.after)||
   (dimension==='camber'&&Math.abs(measured.camber-(pending?prior.bankBefore:prior.goal.camber))>.05)||
   (dimension.startsWith('width')&&Math.abs(measured.width-(pending?prior.widthBefore:prior.widthAfter))>.01)||
   (dimension==='relief'&&!pending&&Math.abs(measured.z-prior.heightAfter)>.01);
  if(stale)return respond('This bend changed since that preview. Tell me how it should feel now.');
  // Scale the measured change, not a target the solver may never have reached.
  const factor=pending?intent.scale:intent.scale-1;
  if(dimension==='percent'){
   const radius=pending?prior.before:prior.after;
   goal={percent:100*factor*(prior.after-prior.before)/radius};
  }else if(dimension==='camber'){
   goal={camber:prior.bankBefore+intent.scale*(prior.goal.camber-prior.bankBefore)};
  }else if(dimension==='widthDelta')goal={widthDelta:factor*prior.goal.widthDelta};
  else if(dimension==='width')goal={width:prior.widthBefore+intent.scale*(prior.widthAfter-prior.widthBefore)};
  else if(dimension==='relief')goal={relief:factor*prior.goal.relief};
  else if(dimension==='apexShift'){
   const shift=4*Math.round(factor*prior.goal.apexShift/4);
   if(!shift||pending&&shift===prior.goal.apexShift)return respond('The bend survey uses 4 m steps. I can’t show a smaller shift.');
   goal={apexShift:shift};
  }
  if(prior.goal.part)goal.part=prior.goal.part;
 }
 if(!Object.keys(goal).length)return respond(current.visibility?
  'I can’t check that sightline in Free Draw. Keep the view in the brief and review it with the scenery. The road is unchanged.':
  'What should Turn '+n+' feel like? Try “Just a lift” or “Give it a little positive camber”.');
 if(pending&&!intent.ask){
  const retained={...previous.target.goal};
  if(goal.width!==undefined||goal.widthDelta){
   delete retained.widthDelta;delete retained.width;
  }
  if(goal.part!==retained.part&&(goal.camber!==undefined||goal.width||goal.widthDelta||goal.relief)){
   if(retained.camber!==undefined&&goal.camber===undefined||retained.width||retained.widthDelta||retained.relief&&!goal.relief)
    return respond('These changes affect different parts of the turn. Apply the first preview, then ask for the second one.');
   delete retained.part;
  }
  if(goal.percent)delete retained.apexShift;
  if(goal.apexShift)delete retained.percent;
  goal={...retained,...goal};
 }
 if(goal.percent&&goal.apexShift)return respond('Let’s move the tightest point first, then adjust how sharp the bend is. Which should we try?');
 if(intent.scale&&pending&&dimension==='percent'){
  goal.stepFrom=previous.target.after;
  goal.stepScale=intent.scale;
 }
 const autoRelief=!!current.goal?.relief&&!intent.numeric&&!intent.scale;
 const fit=()=>snapshot.fitCorner(n-1,{...goal,autoRelief});
 let plan=fit();
 if(!plan&&goal.apexShift&&!intent.scale&&!intent.numeric&&!intent.repeat){
  goal.apexShift=goal.apexShift>0?(goal.apexShift===4?8:4):(goal.apexShift===-4?-8:-4);
  plan=fit();
 }
 if(!plan&&goal.apexShift)return refused('The tightest sample on Turn '+n+' is at '+bend[4]+' m. I couldn’t shift it that way while keeping the radius within 5% and the other turns in place.',goal);
 delete goal.stepFrom;delete goal.stepScale;
 if(!plan&&autoRelief)return refused('I couldn’t fit both sides of that '+(goal.relief>0?'crest':'dip')+' inside Turn '+n+' on this grade. Try the full bend or a smaller height in metres.',goal);
 if(plan?.lift)goal.relief=plan.lift;
 if(!plan&&goal.camber!==undefined&&Math.abs(surface.camber-goal.camber)<.05&&!goal.percent&&!goal.width&&!goal.widthDelta)
  return respond('Turn '+n+' already has that camber here. The road is unchanged.');
 if(!plan&&intent.scale&&pending)return respond('I couldn’t find a distinct step in that direction. The earlier preview is still here.');
 if(!plan)return refused('I couldn’t isolate that change at Turn '+n+' without disturbing the road around it. I left the sketch alone.',goal);
 const target={number:n,indexes:[n-1],full:true,percent:goal.percent,goal,dimension,
  before:bend[3],after:plan.radius,peak:plan.changedBend[4],bankBefore:plan.bankBefore,
  widthBefore:plan.widthBefore,widthAfter:plan.widthAfter,heightAfter:plan.heightAfter};
 const messages=[];
 if(intent.repeat)messages.push('I used the same request on Turn '+n+' and measured it here.');
 if(intent.scale&&pending)messages.push(dimension==='percent'?'I adjusted the preview from '+previous.target.after+' to '+plan.radius+' m.':'I adjusted the preview from the original road.');
 else if(goal.apexShift)messages.push('I used the tightest point on the road centerline as the apex. The driving line can differ.');
 else if(goal.percent){
  messages.push(goal.percent>0?'This preview opens the bend to help carry speed.':'This preview tightens the bend for more braking.');
  if(intent.numeric&&dimension==='percent')messages.push('The measured radius change is '+Math.abs(100*(plan.radius/bend[3]-1)).toFixed(1)+'%.');
 }
 if(current.visibility)messages.push('The sightline still needs a scenery check.');
 if(goal.relief)messages.push('I '+(goal.relief>0?'raised':'lowered')+' the road locally.'+
  (plan.summary.includes('Slope ·')?' The road still slopes the same way on both sides.':' The height chart shows the approach and exit.'));
 else if(!goal.percent&&!goal.apexShift)messages.push('The centerline stays in place.');
 return {plan,target,anchor:snapshot.anchor?.(plan.changedBend),focus:n,reply:messages.join(' ')};
}
