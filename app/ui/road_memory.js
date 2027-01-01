// Short, sketch-scoped history. A proposed edit never becomes part of the
// applied brief until the editor confirms it.
const applied=t=>t.outcome==='Applied as an unsaved edit.'||t.outcome==='Saved edit.';
const stage=t=>t.actions?.[0]?.value==='stage';
const zones=['opening','middle','finish'];
const names=/\b(opening|start|beginning|first third|middle|midsection|middle third|finish|ending|end|final third|last third)\b/g;
const zone=name=>/opening|start|beginning|first/.test(name)?'opening':/mid/.test(name)?'middle':'finish';
const section=t=>t.feel?.zone??zoneName(t.request??'');
function zoneName(text){
 const matches=[...text.toLowerCase().matchAll(names)];
 return matches.length===1?zone(matches[0][0]):undefined;
}

export function rememberTurn(turns,record){
 if(record.replaceNote!==undefined){
  const old=turns.filter(t=>t.preference)[record.replaceNote];
  if(!old)throw Error('That note changed. Check your brief first.');
  turns.splice(turns.indexOf(old),1);
 }
 turns.push(record);
 if(record.preference||turns.filter(t=>!t.preference).length<=24)return;
 const pinned=new Set([
  turns.findLast(t=>t.outcome==='Discarded.'||t.outcome==='Superseded before applying.'),
  turns.findLast(t=>t.protect!==undefined),turns.findLast(t=>stage(t)&&applied(t)),turns.findLast(t=>t.outcome==='Proposed only.'),
  ...zones.map(z=>turns.findLast(t=>applied(t)&&section(t)===z)),
  ...zones.map(z=>turns.findLast(t=>applied(t)&&t.feel?.zone===z))]);
 turns.splice(turns.findIndex(t=>!t.preference&&!pinned.has(t)),1);
}
export function appliedTurn(turns,record){
 record.outcome='Applied as an unsaved edit.';
 if(stage(record)){
  const notes=record.startedBlank?turns.filter(t=>t.preference):[];
  turns.splice(0,turns.indexOf(record),...notes);
 }
}

export function driveMemory(turns){
 const base=turns.findLast(t=>stage(t)&&applied(t));
 const memory={};
 const notes=turns.filter(t=>t.preference);
 if(notes.length)memory.userPreferences=notes.map(t=>t.preference);
 if(base)memory.initial={request:base.originalBrief??base.request,settings:base.actions[0].detail,drive:base.drive};
 const protect=turns.findLast(t=>t.protect!==undefined)?.protect;
 if(protect)memory.preserveDuringSectionEdits=protect;
 const edits=turns.filter(t=>applied(t)&&!stage(t));
 for(const z of zones){
  const history=edits.filter(t=>section(t)===z).slice(-4);
  if(history.length)memory[z]=history.map(t=>({request:t.request.slice(0,300),feel:t.feel,
   measurements:t.measurements?.slice(0,300)}));
 }
 const other=edits.filter(t=>!section(t)).slice(-4);
 if(other.length)memory.otherAppliedRequests=other.map(t=>({request:t.request.slice(0,300),measurements:t.measurements?.slice(0,240)}));
 const skipped=turns.filter(t=>t.outcome==='Discarded.'||t.outcome==='Superseded before applying.').slice(-3);
 if(skipped.length)memory.neverApplied=skipped.map(t=>t.request.slice(0,250));
 return Object.keys(memory).length?memory:undefined;
}

function mood(s){
 if(/\b(nervous|edgy|edgier|restless|twitchy|busy|busier|frantic|on my toes|on edge)\b/.test(s))return 'nervous';
 if(/\b(breather|breathing room|room to breathe|catch my breath|respite|relax|let me breathe)\b/.test(s))return 'breather';
 if(/\b(warm[- ]?up|forgiving|gentle|gentler|calm|calmer|mellow|relaxed|settle in|ease me in|confidence)\b/.test(s))return 'gentle';
}
export function rhythm(text){
 const labels=[...text.matchAll(names)];
 const pace=s=>mood(s)??(/technical|tight|twist|wild/.test(s)?'wild':/fast|quick|sweep/.test(s)?'fast':/flow|easy/.test(s)?'flowing':null);
 if(labels.length===3&&labels.every((m,i)=>zone(m[0])===zones[i])){
  const clauses=text.split(/[,;]|\b(?:then|and)\b/).filter(t=>zoneName(t));
  if(clauses.length===3&&clauses.every(pace))return clauses.map(pace);
  const parts=labels.map((m,i)=>pace(text.slice(m.index,labels[i+1]?.index)));
  if(parts.every(Boolean))return parts;
  const leading=labels.map((m,i)=>pace(text.slice(i?labels[i-1].index+labels[i-1][0].length:0,m.index)));
  if(leading.every(Boolean))return leading;
 }
 const parts=text.split(/\b(?:then|followed by|second half|finishing with)\b/).map(pace)
  .filter((style,i,all)=>style&&style!==all[i-1]);
 if(parts.length===2||parts.length===3)return parts;
}

export function asksForBrief(s){
 return /^(?:(?:could|can|would) you |please )?(?:what do you remember(?: about (?:this|my) (?:road|draft|stage))?|(?:show|read back) (?:me )?(?:the |my )?(?:stage |road |draft )?brief|where did we leave off|(?:remind me )?what (?:we (?:decided|agreed on)|did we (?:decide|agree on))|remind me (?:of|about) (?:the|my) (?:plan|brief))$/.test(s);
}

export function resumeBrief(memory,kind){
 const last=memory?.userPreferences?.at(-1)??memory?.otherAppliedRequests?.at(-1)?.request??memory?.initial?.request;
 if(!last)return;
 const excerpt=last.length>140?last.slice(0,137).trimEnd()+'…':last;
 return 'From this '+kind+'’s brief\n“'+excerpt+'”\n\nWhat would you like to fine-tune? You can also ask “Where did we leave off?”';
}

export function briefSummary(memory){
 if(!memory)return 'There’s no saved brief for this road yet. Try “Remember that I want open, flowing turns”.';
 const rows=[];
 if(memory.userPreferences?.length){
  rows.push('You asked me to keep these in mind');
  memory.userPreferences.forEach((note,i)=>rows.push((i+1)+'. '+note));
  rows.push('You can change one detail, like “Less braking at Turn 4.”');
 }
 if(memory.initial)rows.push('Your original idea\n'+memory.initial.request);
 for(const z of zones)if(memory[z])rows.push(z[0].toUpperCase()+z.slice(1)+' · '+memory[z].at(-1).request);
 if(memory.preserveDuringSectionEdits)rows.push('Keep the bend near '+memory.preserveDuringSectionEdits.apex+' m.');
 if(memory.otherAppliedRequests?.length)rows.push('Last adjustment · '+memory.otherAppliedRequests.at(-1).request);
 return rows.join('\n')||'No applied edits to show.';
}

// Scope conversational references to a single turn in the current chat.
function cornerNumbers(text){
 return [...text.matchAll(/\b(?:turn|corner|bend)\s*#?\s*(\d+)\b/gi)].map(m=>Number(m[1]));
}

export function focusedCorner(text){
 const numbers=cornerNumbers(text);
 if(numbers.length===1&&!/\b(?:turns|corners|bends)\b|\d\s*(?:and|or|through|to|[-–])\s*\d/i.test(text))return numbers[0];
}

const attributes={
 braking:/\b(?:brak(?:e[sd]?|ing)|lift(?:ing| off)?|flat[ -]out|full throttle|scrub speed|slow down|off the gas|carry (?:more )?(?:speed|momentum)|keep (?:my |your )?foot (?:in|down)|flow(?:ing|s)?|stay on the throttle)\b/i,
 camber:/\b(?:camber(?:ed)?|banking|banked|crossfall)\b/i,
 visibility:/\b(?:sight[ -]?lines?|visibility|blind|view|see|visible|obscured|hidden|reveal)\b/i,
 apex:/\b(?:apex|apices)\b/i,
 width:/\b(?:width|wide|narrow)\b/i,
 elevation:/\b(?:crest|dip|compression|rise|hump|brow)\b/i,
 surface:/\b(?:gravel|tarmac|asphalt|surface|dirt|cobbles)\b/i
};
const topics=text=>Object.keys(attributes).filter(k=>attributes[k].test(text));
const cornerLabel=/\b(?:turn|corner|bend)\s*#?\s*\d+\b/i;
const unsure=corner=>({reply:'I left Turn '+corner+' unchanged. Which detail do you mean? Try “Just the braking there — a small lift.”'});

// Keep the untouched clauses of a combined preference. If their boundaries
// are unclear, avoid replacing the entire note on the strength of one keyword.
function reviseCorner(notes,corner,phrase,explicit,correction){
 const rows=notes.flatMap((note,i)=>cornerNumbers(note).includes(corner)?[{note,i}]:[]);
 const keys=topics(phrase);
 const preference=cornerLabel.test(phrase)?phrase:'Turn '+corner+' — '+phrase.replace(/\s+there\b/i,'');
 if(!rows.length){
  if(!explicit&&keys.length&&cornerLabel.test(phrase))return {preference};
  return;
 }
 if(preference.length>300)return unsure(corner);
 if(!keys.length){
  if(!correction)return;
  if(rows.length!==1||topics(rows[0].note).length)return unsure(corner);
 }else if(keys.length>1)return unsure(corner);
 let candidates=keys.length?rows.filter(r=>attributes[keys[0]].test(r.note)):rows;
 if(keys.length){
  const part=phrase.match(/\b(entry|exit|approach|turn-in)\b/i)?.[1].toLowerCase();
  if(part)candidates=candidates.filter(r=>!/\b(entry|exit|approach|turn-in)\b/i.test(r.note)||r.note.toLowerCase().includes(part));
 }
 if(!candidates.length)return {preference};
 if(candidates.length>1)return {reply:'I found more than one '+keys[0]+' preference for Turn '+corner+'. Which one should change? '+candidates.map(r=>'“'+r.note+'”').join(' ')};
 const {note,i}=candidates[0];
 if(cornerNumbers(note).length!==1)return unsure(corner);
 const parts=note.replace(/^(?:(?:back to|for|at|on) )?(turn \d+)[,:]\s*/i,'$1 ').split(/\s*(?:[,;]|\b(?:and|also|plus|with)\b|[.!?]\s+)\s*/i).filter(Boolean);
 if(parts.length===1&&topics(note).length<=1)return {preference,replaceNote:i};
 const rest=parts.filter(p=>!keys.length||!attributes[keys[0]].test(p));
 if(parts.length!==rest.length+1||parts.some(p=>topics(p).length!==1))return unsure(corner);
 const kept=rest.map(p=>p.replace(cornerLabel,'').trim().replace(/^—\s*/,''));
 const combined=[preference,...kept].map(p=>p.replace(/[.!]+$/,'')).join(', ');
 return combined.length<=300?{preference:combined,replaceNote:i}:unsure(corner);
}

// Only a preference statement should write memory. Questions, praise, and
// instructions that should produce a measured road preview stay in chat.
function requestedDetail(text){
 const s=text.replace(/’/g,"'");
 if(/[?%°]|\b(?:what|why|would|could|should i|how|maybe|if|preview|apply|undo|save|tighten|widen|open up|add|remove|don't change|don't touch|camera|driver view|map|layout|show|list|check|measure|find|inspect|try|can i|can you|is it|instead of|rather than)\b|\d\s*(?:m|meters?|degrees?)\b/i.test(s))return;
 const detail=s.replace(/^(?:please |no,\s*)/i,'')
  .replace(/^(?:leave|keep) [^,]+,\s*/i,'')
  .replace(/^just (?:the )?(\w+)(?: there)?\s*[—:-]\s*(.+)$/i,(all,label,body)=>
   topics(label).length&&topics(body).includes(topics(label)[0])?'Just '+body:all)
  .replace(/(?:,| but| and)\s*(?:keep|leave) .+$/i,'')
  .trim();
 const body=detail.replace(/^(?:back to |for |on |at )?(?:turn|corner|bend) #?\d+[:,\s—-]+/i,'');
 const intent=/^(?:i (?:want|prefer)|i'd (?:prefer|like)|let's|give me|make|change|switch|just|only|less|more|no|a little|a bit|it should|should|needs?|has to|give it|keep|lighter|heavier|harder|softer|earlier|later)\b/i;
 const description=/^(?:the )?(?:braking|camber|visibility|sightline|banking|apex)\b.*\b(?:should|needs?|too|instead|lighter|heavier|earlier|later)\b/i;
 if(!intent.test(body)&&!description.test(body))return;
 if(/^(?:i want to see|just show|keep (?:that|this|the) (?:braking|camber|view|sightline|apex)[.!]*)$/i.test(body))return;
 if(/^i want to see\b/i.test(body)&&!/\b(?:sooner|later|earlier|further|farther|more|less|bridge|exit|apex)\b/i.test(body))return;
 if(/^(?:keep|leave)\b.*\b(?:unchanged|alone|as is|same|as it is)\b/i.test(body))return;
 return detail;
}

export function noteRequest(text,notes=[],focus){
 const s=text.trim();
 const edit=s.match(/^(?:please )?(?:replace|change|update) (?:my )?note #?(\d+) (?:with|to|so it says) (.+)$/i);
 if(edit){
  const replaceNote=Number(edit[1])-1;
  if(!notes[replaceNote])return {reply:'I can’t find that note. Ask “Show my brief” for the current numbers.'};
  if(edit[2].length>300)return {reply:'Keep each note to 300 characters. I left the original alone.'};
  return {preference:edit[2],replaceNote};
 }
 const correction=s.match(/^(?:actually|on second thought|i(?:’|')ve changed my mind|i changed my mind)[, :—-]+(.+)$/i);
 const explicit=preferenceFor(correction?.[1]??s);
 const updating=!!correction||/\binstead\b/i.test(s);
 if(explicit&&!updating)return {preference:explicit};
 const preference=explicit??requestedDetail(correction?.[1]??s);
 if(!preference||preference.length>300)return;
 const corner=focusedCorner(s);
 if(!explicit&&!topics(preference).length&&!(correction&&corner&&/^(?:turn|corner|bend) #?\d+ (?:should|needs? to|has to) /i.test(preference)))return;
 const elsewhere=cornerNumbers(s).length||/\b(?:turns|corners|bends|next|previous|other|first|second|third|stage|whole|every|all|middle|finish|opening)\b/i.test(s);
 const target=corner??(!explicit&&!elsewhere?focus:undefined);
 if(target){
  const result=reviseCorner(notes,target,preference,explicit,updating);
  if(result){
   if(!explicit&&result.replaceNote!==undefined&&topics(preference).length===1){
    result.confirmation='Updated Turn '+target+'’s '+topics(preference)[0]+' preference. I kept the other details as they were.';
   }
   return result;
  }
 }
 if(explicit)return {preference};
}

export function preferenceFor(text){
 const s=text.toLowerCase().replace(/’/g,"'").trim();
 const note=s.match(/^(?:please )?(?:remember(?: that)?|keep in mind(?: that)?|for later)[:, ]+(.{3,300})$/);
 if(note&&!s.includes('?')&&!/^(?:what|when|how|why|where|to )\b/.test(note[1]))
  return text.trim().slice(-note[1].length);
}

export function sectionRequest(text,snapshot,turns){
 if(!snapshot.shapeSection)return;
 const s=text.toLowerCase().replace(/’/g,"'").trim();
 const pin=turns.findLast(t=>t.protect!==undefined)?.protect;
 if(/^(?:please )?(?:keep|preserve|lock|leave) (?:that|this|the last) (?:corner|bend|turn)(?: as (?:it is|is)| alone| unchanged)?[.!]*$/.test(s)){
  const last=turns.findLast(t=>applied(t)&&t.target);
  if(!last?.anchor||turns.some(t=>t.outcome==='Proposed only.'))
   return {reply:'Apply a single turn edit first, then tell me “keep that corner”.'};
  return {protect:last.anchor,reply:'I’ll keep the line through the '+last.anchor.side+' near '+last.anchor.apex+' m when reshaping the opening, middle or finish. Say “unlock that corner” to release it.'};
 }
 if(pin&&/^(?:unlock|release) (?:that|the) (?:turn|bend|corner)[.!]*$/.test(s))
  return {protect:null,reply:'That corner can change with the rest of the section again.'};
 // Leave complex combinations, questions and negative instructions to the planner.
 const focus=s.replace(/^actually[, ]+/,'').replace(/[, ]+(?:but |and )?(?:leave|keep) (?:the )?[\w ]+ (?:alone|untouched|unchanged|as is)[.!?]*$/,'');
 if(!/^(make|give|let|do the same|i want|i'd like|can (?:we|you)|could (?:we|you)|back to|go back to|dial|tone|now|try|please|how about)\b/.test(focus)||
   /\b(do not|don't|dont|not|never|without|avoid|except|save|install|add|remove|replace|width|wide|bank|camber|grade|crest|hill|straight|hairpin|left|right|next|first half|second half|last half)\b|\d/.test(focus))return;
 const matches=[...focus.matchAll(names)];
 if(matches.length>1)return;
 const dial=/\b(?:dial|tone|back) (?:it|that|this|things) (?:back|down|off)\b/.test(focus);
 const z=matches.length?zone(matches[0][0]):dial?turns.findLast(t=>t.feel&&(applied(t)||t.outcome==='Proposed only.'))?.feel.zone:null;
 if(!z)return;
 const prior=turns.findLast(t=>t.feel?.zone===z&&(applied(t)||t.outcome==='Proposed only.'));
 const same=/\b(?:same thing|do the same|same treatment)\b/.test(focus);
 let feel=mood(focus),amount=/little|slightly|a bit|a touch/.test(focus)?4:8;
 if(same&&!feel){
  const source=turns.findLast(t=>applied(t)&&t.feel&&t.feel.zone!==z);
  if(!source)return;
  amount=Math.abs(source.feel.delta);
  feel=source.feel.delta>0?'nervous':'gentle';
 }else if(dial){
  if(!prior)return;
  const delta=prior.feel.remaining??prior.feel.delta;
  if(applied(prior)&&Math.abs(delta)<1.5)return {reply:'That section is already close to its earlier curvature. Would you like it calmer or sharper?'};

  amount=Math.max(1,Math.abs(delta)/2);
  const direction=applied(prior)?-delta:delta;
  feel=direction>0?'nervous':'gentle';
 }else if(!feel)return;
 else if(/\bless\b/.test(focus))feel=feel==='nervous'?'gentle':'nervous';
 const index=zones.indexOf(z),length=snapshot.state.length;
 const from=Math.round(index*length/3),to=index===2?'finish':Math.round((index+1)*length/3);
 const result=snapshot.shapeSection(from,to,feel==='nervous'?amount:-amount,pin);
 if(!result&&pin)return {reply:'I couldn’t fit that change while keeping the selected bend. Try another section or say “unlock that corner”.'};
 if(!result)return {reply:'I couldn’t reshape the '+z+' cleanly. Which bend should we try on its own?'};
 const {spec,delta}=result;
 const remaining=dial&&applied(prior)?Math.round(((1+(prior.feel.remaining??prior.feel.delta)/100)*(1+delta/100)-1)*1000)/10:delta;
 const reply=(dial?'Back to the '+z:'The '+z)+' ('+from+'–'+(to==='finish'?length:to)+' m)'+
  (delta>0?' has sharper changes of direction':' has more open bends')+' in this preview. Overall curvature is '+Math.abs(delta)+'% '+(delta>0?'higher':'lower')+'.'+(pin?' The selected bend’s line stays in place.':'');
 return {reply,feel:{zone:z,delta,remaining},operation:{op:'roadEdit',value:'design',detail:JSON.stringify(spec)}};
}
