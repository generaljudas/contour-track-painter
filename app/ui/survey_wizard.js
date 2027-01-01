// Keep file troubleshooting local. A preview can use only the active worker's
// inspected source or a numbered GPX alternative. The user always chooses Apply.
const number=n=>n.toLocaleString('en-US');
const metres=n=>n>=1000?(n/1000).toFixed(2)+' km':number(n)+' m';
const safe=c=>!c.warning&&c.length>=80;
const ordinal={first:1,second:2,third:3,fourth:4,fifth:5,one:1,two:2,three:3,four:4,five:5};
const choice=n=>({op:'roadEdit',value:'section',detail:String(n)});

function pointCounts({ground,returns,area}){
 return area?number(ground)+' usable class 2 returns in this area. The full survey has '+number(returns)+' points.':
  number(ground)+' of '+number(returns)+' points are usable class 2 ground returns.';
}
export function groundDetails(survey){
 const {coverage:g,epsg,spacing,units,returns,conversion:c,tiles}=survey;
 const parts=[];
 if(returns)parts.push(pointCounts(survey));
 if(survey.grid){
  const {measured_cells:a,estimated_cells:b}=survey.grid;
  parts.push(number(a)+' cells contain ground points. '+number(b)+' are estimated.');
 }
 if(g){
  parts.push((tiles?tiles+' tiles. ':'')+(epsg&&epsg!==32767?'EPSG:'+epsg+'. ':'Unknown projection. ')+
   spacing.map(x=>Number(x.toFixed(3))).join(' × ')+' m grid.');
  parts.push('Heights '+g.low+' to '+g.high+(units?' '+units+'.':'. No height unit is labelled. Verify it with the provider.'));
  if(c)parts.push('The source heights were in '+c.height_units+'. This session uses a metre grid. The original is unchanged.');
  parts.push(g.missing?number(g.missing)+' of '+number(g.cells)+' cells are empty. Only gaps near your line matter.':'All cells have heights.');
 }
 return parts.join(' ');
}

// Parse the input units independently of the requested destination.
// “Could you convert this to metres?” is never evidence for the source unit.
function heightChoice(s){
 if(/\b(?:unknown|unlabelled|unlabeled|unclear|assume|uncertain|unconfirmed|do you|do i|are my|is my|are the|does|map|projection|horizontal|eastings?|northings?|coordinates?|resolution|spacing|width|wide|distance|above|below)\b/.test(s)){
  // A horizontal unit never supplies the missing elevation label. A separate
  // clause that explicitly gives Z can still answer the question.
  const clause=s.split(/\b(?:and|but|while|whereas)\b/).find(c=>/\b(?:heights?|z|vertical|elevations?)\b/.test(c));
  if(!clause||clause===s)return;
  return heightChoice(clause.trim());
 }
 if(/\b(?:unsure|not sure|no idea|maybe|might|guess|probably|think|don't know|could be|how (?:do|can) i|is it|are they|what|which|would|difference|versus|vs|either|or)\b/.test(s))return;
 const source=s.replace(/\b(?:to|into|in(?:to)? a grid (?:of|in)) (?:m|met(?:er|re)s?)\b/g,'')
  .replace(/\b(?:to|into) (?:us |international )?(?:survey )?(?:feet|foot|ft)\b/g,'');
 const us=/\b(?:u\.?s\.? ?(?:survey )?(?:feet|foot|ft)|survey (?:feet|foot|ft)|ft[_-]?us|us[_-]ft)\b/.test(source);
 const intl=/\b(?:international|standard|imperial|int[l']?) (?:feet|foot|ft)\b/.test(source);
 const foot=/\b(?:feet|foot|ft)\b/.test(source);
 const metric=/\b(?:metres?|meters?)\b/.test(source)||/^(?:m|metric)$|\b(?:in|unit|height|elevation|z) (?:is )?m\b/.test(source);
 if((metric&&(foot||us))||(us&&intl)||/\b(?:not|don't|without|never|isn't|aren't)\b/.test(source))return;
 if(!/^(?:(?:actually|yes|use|yep|yeah|it'?s|they'?re|the|in|my|these|those|this|i checked|it says|they are|it is|on the site|the file says|the provider says|from|convert) )*(?:u\.?s\.? ?|international |standard |imperial |int[l']? |survey )*(?:metres?|meters?|m|metric|feet|foot|ft|ft[_-]?us|us[_-]ft)(?: please)?$/.test(source.trim())&&
    !/\b(?:heights?|elevations?|z|vertical|altitudes?|band|values|survey notes|metadata|label|provider|units?|documentation|readme|source|says|from)\b/.test(source))return;
 if(us)return 9003;
 if(intl)return 9002;
 if(foot)return 'feet';
 if(metric)return 9001;
}

// A missing-value marker is independent of the elevation unit. Both answers
// belong to this open file only, and either may come first.
function checkMarker(s,value){
 const mentioned=/\b(?:mask|ignore|missing|no ?data|empty|leave out|exclude|fill value)\b/.test(s);
 if(!mentioned)return;
 const specified=s.match(/(?:no ?data|missing|fill|mask|ignore|empty|exclude)(?: value| marker| code| cells?)? *(?:is |= *|of |at )?(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)/)
  ??s.match(/(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?) (?:is |as |means |for )?(?:the )?(?:no ?data|missing|empty|fill value)/);
 if(specified&&Number(Number(specified[1]).toPrecision(7))!==Number(value.toPrecision(7)))return 'conflict';
 if(/\b(?:don't|do not|never|not|isn't|unsure|uncertain|maybe|guess|probably|might|think|no idea|don't know|unknown|is it|does|what|why|how|could it|should i|^is -?\d+)\b/.test(s))return 'unclear';
 if(specified||/\b(?:leave|left empty|mask|ignore|exclude|verified|confirmed|i checked|yes)\b/.test(s))return 'confirmed';
}

function previewSection(snapshot,c){
 if(!c)return {reply:'I can’t find that section. Choose one of the numbered previews above.'};
 if(c.active)return {reply:'That section is already on the map. '+(c.warning||'Zoom in to check the guide, then choose Review road.')};
 const width=snapshot.survey.inspectedWidth;
 const changed=width&&width!==snapshot.survey.width;
 const why=changed?'The width changed since this check. Inspect the bends at the new width. ':c.warning?'This one will need adjustment. ':c.length<80?'You’ll need to extend this to at least 80 m. ':
  'This guide has ground for 16 m on both sides before fitting. ';
 return {reply:why+'Check the gold line. '+(snapshot.survey.swapped?'This preview reverses the coordinate fields. ':'')+
  'The GPX stays untouched.',operation:choice(c.number)};
}

function requestedSection(s,snapshot,turns){
 const {options}=snapshot.survey;
 if(!options.length)return;
 const selection=turns.findLast(t=>t.actions?.some(a=>a.value==='section')&&t.outcome!=='Discarded.');
 const last=Number(selection?.actions[0].detail)||options.find(c=>c.active)?.number;
 const named=s.match(/\b(?:segment|recording|track)\s*#?\s*(\d+|one|two|three|four|five)\b/)||
  s.match(/\b(first|second|third|fourth|fifth|\d+)(?:st|nd|rd|th)? (?:segment|recording|track)\b/);
 const explicit=s.match(/\b(?:section|option|choice|part|number|preview)\s*#?\s*(\d+|one|two|three|four|five)\b/)||
  s.match(/\b(first|second|third|fourth|fifth)(?: (?:one|option|choice|section|part))?\b/)||s.match(/^#?(\d+)$/);
 const best=/\b(?:longest|longer|safest|best|usable|covered|cleanest|continuous|clear|good|as much|as long as possible|recommended|recommend|fits?|will work|can i (?:use|keep)|no gaps|without (?:any )?(?:gaps|holes)|avoids? (?:the )?(?:gap|hole)|won't hit|stays? (?:inside|on))\b/.test(s);
 const trim=/\b(?:trim|trimmed|cut|clip|remove|drop|skip|crop|shorten|avoid)\b/.test(s);
 const shorter=/\b(?:shorter|shortest)\b/.test(s);
 const otherSide=/\b(?:other|opposite|far) (?:side|end|half|stretch|bit)\b/.test(s);
 const next=otherSide||/\b(?:other one|another one|other part|other section|next one|next section|next option|something else)\b/.test(s);
 const opening=/\b(?:opening|first (?:bit|stretch|part|half)|beginning|early (?:part|bit)|start of (?:the |my )?(?:track|route|recording)|one at the start)\b/.test(s);
 const finish=/\b(?:ending|finish|later (?:part|bit)|last (?:bit|stretch|part|half)|end of (?:the |my )?(?:track|route|recording)|one at the end)\b/.test(s);
 const ordered=options.filter(safe).sort((a,b)=>a.segment-b.segment||a.first-b.first||(a.start??0)-(b.start??0));
 const here=options.find(c=>c.number===last);
 const compare=/\b(?:how (?:much|many|far|long)|difference|longer than|shorter than|compare|distance (?:lost|between))\b/.test(s);
 if(compare&&ordered.length){
  const alternatives=ordered.filter(c=>c!==here);
  const target=opening?ordered[0]:finish?ordered.at(-1):explicit?options[(ordinal[explicit[1]]||Number(explicit[1]))-1]:
   otherSide||/\bother\b/.test(s)?alternatives[0]:undefined;
  const selected=here??(ordered.length===2?ordered.find(c=>c!==target):undefined);
  const pair=target&&selected?[selected,target]:ordered.length===2?ordered:null;
  if(pair&&pair[0]!==pair[1]){
   const [a,b]=pair,difference=Math.round((b.length-a.length)*10)/10;
   return {reply:'Section '+a.number+' is '+metres(a.length)+'. Section '+b.number+' is '+metres(b.length)+
    (difference?', '+metres(Math.abs(difference))+(difference>0?' longer':' shorter')+'.':'. They’re the same length.')+
    ' These are guide lengths before fitting, approach and runoff.'};
  }
  if(target||here&&/\b(?:this|it|that one)\b/.test(s)){
   const c=target??here;
   return {reply:'Section '+c.number+' covers '+metres(c.length)+' before fitting.'};
  }
  return;
 }
 if(!named&&(opening||finish)&&ordered.length&&!/\b(?:why|where|do not|don't)\b/.test(s))
  return previewSection(snapshot,opening?ordered[0]:ordered.at(-1));
 const before=/\b(?:before|up to) (?:(?:the |that )?(?:hole|gap|break|dropout|missing)|it\b|that\b)/.test(s);
 const after=/\b(?:after|past|beyond) (?:(?:the |that )?(?:hole|gap|break|dropout|missing)|it\b|that\b)/.test(s);
 if(/\b(?:why|where|explain|difference|what went wrong|what happened|how many|how long|compare|do not|don't|not yet|without changing)\b/.test(s))return;
 const value=match=>ordinal[match[1]]||Number(match[1]);
 if(!named&&explicit&&!before&&!after)return previewSection(snapshot,options[value(explicit)-1]);
 if(next){
  const same=here&&ordered.filter(c=>c.segment===here.segment);
  const other=otherSide&&here?
   same[same.indexOf(here)+1]??same.findLast(c=>c!==here):
   options.find(c=>c.number>last&&safe(c))||options.find(c=>safe(c)&&c.number!==last);
  if(!last&&options.length>1)return {reply:'Which section are you looking at? You can use the number above or ask for the longest one.'};
  if(!other)return {reply:'I don’t have a second covered section of at least 80 m here.'};
  return previewSection(snapshot,other);
 }
 const reversed=snapshot.survey.swapped&&/\b(?:swap|reverse|flip|switch|fix|try|yes|show|preview|correct)\b/.test(s);
 if(!named&&!best&&!trim&&!shorter&&!reversed&&!before&&!after&&!/^(?:(?:ok|okay|yes|please) )*(?:preview|show|try|use|fix)(?: me)?(?: it| that| one| a preview| this)?$/.test(s))return;
 let candidates=options;
 if(named)candidates=candidates.filter(c=>c.segment===value(named));
 if(!candidates.length)return {reply:'That recording has no preview here. Check whether its GPS points land on the loaded tiles and span at least 40 m.'};
 if(before||after){
  candidates=candidates.filter(c=>before?c.beforeGap:c.afterGap);
  if(!named&&here)candidates=candidates.filter(c=>c.segment===here.segment);
  if(new Set(candidates.filter(safe).map(c=>c.segment)).size>1)
   return {reply:'That matches more than one recording. Which one should I use? Try “after the gap in recording 2”.'};
 }
 if(named&&candidates.length===1&&!best&&!trim&&!before&&!after)return previewSection(snapshot,candidates[0]);
 const usable=candidates.filter(safe).sort((a,b)=>shorter?a.length-b.length:b.length-a.length);
 if(!usable.length)return {reply:'There isn’t a covered stretch of at least 80 m for that request. '+(snapshot.survey.warning||'Add neighbouring ground or adjust the guide by hand.')};
 return previewSection(snapshot,usable[0]);
}
// The map is deliberately unchanged during a terrain preview. Relate questions
// about “that” to the proposed grid, never to sections from the old grid.
function gridFollowUp(s,pending,turns){
 const stats=pending?.gridStats;
 if(!stats)return;
 const previous=turns.findLast(t=>t!==pending&&t.gridStats&&t.outcome==='Superseded before applying.');
 const grid=pending.surveyGrid;
 const label=g=>metres(g.grid_m)+(g.measured_only?' measured-only':' standard');
 const change=(a,b)=>{
  const d=Math.round((a-b)*10)/10;
  return d?metres(Math.abs(d))+(d>0?' longer':' shorter'):'the same length';
 };
 if(/\b(?:previous|last|earlier|other) (?:grid|preview|one|version)\b/.test(s)&&
    /\b(?:go back|switch|return|prefer|liked|try|use|show)\b/.test(s))
  return previous?{grid:previous.surveyGrid}:{reply:'This is the first grid preview here. Discard it to keep the current ground.'};
 const compare=/\b(?:how (?:much|many|far|long)|difference|compare|gain|extra|lost|lose|longer|shorter|how does|does (?:it|that|this) help|did (?:it|that|this) help|better|worth it|recommend|which (?:one|grid)|get me|give me|keep (?:it all|the whole|all of))\b/.test(s);
 const settings=/\b(?:try|preview a|switch|go (?:back|with)|use|make|what if|what about|how about)\b/.test(s)&&
  /\b(?:larger|bigger|coarser|finer|smaller|measured|estimates?|interpolation|spacing|\d+ *(?:m|metres?|meters?))\b/.test(s);
 if(settings)return;
 if(/\b(?:explain|why|how|what|where|which|are|is|any)\b/.test(s)&&/\b(?:estimated|estimates|measured|empty|interpolated) cells\b/.test(s))
  return {reply:'On the '+label(grid)+' preview, '+number(stats.measured)+' cells contain class 2 ground points, '+
   number(stats.estimated)+' use estimates and '+number(stats.empty)+' stay empty. Estimates average at least three directly adjacent measured cells. Try “measured points only” to turn them off.'};
 if(compare&&!/\b(?:shift|move|north|south|west|east|width|to the left|to the right)\b/.test(s)){
  if(stats.road&&(!stats.hasGPX||/\b(?:road|terrain|search)\b/.test(s))){
   const {length,before,summary}=stats.road;
   return {reply:summary+(length&&before&&length!==before?' That’s '+change(length,before)+'.':'')+
    ' The current grid stays in place until you choose Use this ground. Check the line in the preview before keeping it.'};
  }
  if(!stats.hasGPX)return {reply:pending.measurements+' Choose a GPX after accepting the ground to compare covered sections.'};
  const {best,current,missing}=stats;
  const lines=[best?'The longest covered section on the '+label(grid)+' preview is '+metres(best)+'.':
   'No covered section on the '+label(grid)+' preview reaches 80 m.'];
  if(best&&current)lines.push(best===current?'That matches the current grid.':
   'That’s '+change(best,current)+' than the longest on the current grid ('+metres(current)+').');
  else if(current)lines.push('The current grid offers '+metres(current)+'.');
  else if(best)lines.push('The current grid has no covered section of at least 80 m.');
  const last=previous?.gridStats.best;
  if(last&&best)lines.push('Compared with the previous '+label(previous.surveyGrid)+' preview ('+metres(last)+'), it’s '+change(best,last)+'.');
  if(missing)lines.push(number(missing)+' GPS '+(missing===1?'point still lacks':'points still lack')+' ground heights.');
  lines.push(grid.grid_m>stats.active?'Larger cells can hide narrow banks or ditches. The current map hasn’t changed.':'This is a preview. Your map hasn’t changed.');
  return {reply:lines.join(' ')};
 }
 if(/\b(?:what|why|how)\b/.test(s)&&/\b(?:estimate|estimates|estimated|interpolation)\b/.test(s))
  return {reply:'For a cell without ground points I can average three or four directly adjacent measured cells. I never use an estimate to fill another cell. Try “measured points only” to leave those holes empty.'};
 const longest=/\b(?:longest|best (?:covered )?(?:bit|part|stretch|section)|as much as possible)\b/.test(s);
 if(longest&&!/\b(?:don't|do not|never|without|why|where)\b/.test(s)){
  if(!stats.best)return {reply:stats.hasGPX?'This preview has no covered section of at least 80 m. Try a different grid or add coverage.':
   'Choose Use this ground, then load a GPX so I can check its covered sections.',reuse:true};
  return {reuse:true,previewLongest:true,reply:'On this preview that’s '+metres(stats.best)+'. Choose Use this ground and I’ll show that section in gold. You can check it before applying the guide.'};
 }
}

function gridChoice(s,q,pending){
 const prior=pending?.surveyGrid;
 const cells=/\b(?:grid|cell(?:s| size)?|spacing|resolutions?|regrid|rebin|resample|coarser|finer|larger pixels?)\b/.test(s);
 const strict=/\b(?:measured (?:cells?|points?|ground|returns?) only|only (?:the )?(?:actual |real )?measured|only (?:actual |real )?ground (?:points?|returns?)|(?:no|without|disable|stop|skip|avoid|turn off) (?:any |the )?(?:estimat\w*|interpolat\w*|filling)|don't (?:estimate|interpolate|fill))\b/.test(s);
 const normal=/\b(?:with|allow|enable|include|use|restore|turn on|bring back) (?:the |small |isolated |cell )*(?:estimates?|interpolation)\b/.test(s);
 const restore=cells&&/\b(?:restore|original|default|initial|reset)\b/.test(s);
 if(/\b(?:shift|slide|offset|move|east|west|north|south|altitude|elevations?|vertical|heights?|width|do not change|don't change)\b/.test(s))return;
 if(!cells&&!strict&&!normal&&!prior)return;
 if(!/\b(?:try|show|switch|turn|use|preview|change|what if|how about|go back|instead)\b/.test(s)&&
    /\b(?:why|how|are there|is this|what is|what are|does|can you explain)\b/.test(s))return;
 const input=s.replace(/\b(one|two|three|four|five)(?=[ -]+(?:m|meters?|metres?)\b)/g,n=>String(ordinal[n]));
 const sizes=Array.from(input.matchAll(/(?<![-\d.])(\d+(?:\.\d+)?)[ -]*(?:m|metres?|meters?)\b/g),m=>Number(m[1]));
 const coarser=/\b(?:bigger|larger|coarser|increase|wider)\b/.test(s);
 const finer=/\b(?:smaller|finer|decrease|more detail)\b/.test(s);
 const intent=/\b(?:try|test|show|preview|use|switch|what (?:about|if)|go (?:with|back)|make|please|give me|instead|change|how about|could we|can we|just|actually|resample|regrid|rebin)\b/.test(s);
 const simple=/^(?:(?:a|the) )?\d+(?:\.\d+)?[ -]*(?:m|metres?|meters?)(?: (?:grid|cells?|spacing|resolution))?$/.test(input);
 if(!strict&&!normal&&!restore&&!(intent||simple)&&!/^(?:coarser|finer)\b/.test(s))return;
 if(!cells&&!strict&&!normal&&(!sizes.length||/\b(?:why|how (?:long|far)|distance|section|guide|turn)\b/.test(s)))return;
 if(!q.grid){
  if(!q.blocked&&(strict||normal||sizes.length||coarser||finer))
   return 'Changing how points are grouped requires a classified LAS or LAZ. A finished elevation grid doesn’t contain those returns. Request another resolution from the provider.';
  return;
 }
 const initial=q.grid.minimum_m,active=q.spacing[0];
 const last=prior?.grid_m??active;
 if(sizes.length>1)return 'Which grid should I preview first? You can try another size before accepting.';
 if((s.includes('feet')||s.includes(' ft'))&&!strict)return 'Grid spacing is in metres. Height units are separate.';
 let spacing=restore?initial:sizes[0]??last;
 if(!restore&&!sizes.length){
  if(coarser)spacing=Math.floor(last)+1;
  else if(finer)spacing=Math.max(initial,Math.ceil(last)-1);
  else if(!strict&&!normal)return 'Larger cells can help with sparse points, but smooth small features. Try “preview a 2 m grid” or “measured cells only”.';
 }
 if(spacing<initial||spacing>4||(spacing!==initial&&!Number.isInteger(spacing)))
  return 'This cloud supports the default '+Number(initial.toFixed(3))+' m grid or a larger whole-metre spacing up to 4 m. A smaller crop may allow finer detail.';
 if(strict&&normal)return 'Should cells with no ground returns stay empty, or may I estimate isolated holes from measured neighbours?';
 const measured=restore?false:strict?true:normal?false:prior?.measured_only??q.grid.measured_only;
 if(spacing===active&&measured===q.grid.measured_only)
  return {reply:'That’s the grid currently in use. '+(prior?'I dropped the other preview. ':'')+groundDetails(q),discard:!!prior};
 return {grid_m:spacing,measured_only:measured};
}

function requestedShift(s,pending){
 const command=/\b(?:shift|move|slide|nudge|offset|translate|push|pull)\b/.test(s);
 const prior=pending?.surveyShift;
 if(!command&&!prior)return;
 if(!command&&prior&&!/^(?:(?:actually|please|no|make (?:that|it)|try|maybe|just|only|do|use|instead|the|go|a|bit|let's do) )*(?:\d+(?:\.\d+)? *(?:met(?:er|re)s?|m)\b|(?:opposite|other) (?:way|direction))/.test(s))return;
 if(/\b(?:the ground|terrain|tile|grid|lidar|height|elevation|vertically|do not|don't|why|looks|already|seems|wrong|is offset|is shifted)\b/.test(s))return;
 if(prior&&/\b(?:opposite|other) (?:way|direction)\b/.test(s))return prior.map(x=>-x);
 const amounts=Array.from(s.matchAll(/(?<![-\d.])(\d+(?:\.\d+)?) *(?:met(?:er|re)s?|m)\b/g));
 if(!amounts.length&&!command)return;
 const dirs=Array.from(s.matchAll(/\b(north|south|east|west)(?:ward|wards)?\b/g),m=>m[1]);
 const distance=Number(amounts[0]?.[1]);
 if(amounts.length!==1||dirs.length>1||!distance||!Number.isFinite(distance)||/\b(?:left|right|vertical|up|down|feet|ft)\b/.test(s))
  return 'Give me one map direction and distance, for example “move the GPX 4 m east”. I’ll preview the whole line and check ground coverage.';
 const axis={north:[0,1],south:[0,-1],east:[1,0],west:[-1,0]}[dirs[0]]??prior?.map(Math.sign);
 if(!axis)return 'Which way should I move the guide on the map — north, south, east or west?';
 return axis.map(v=>v*distance);
}

async function lineCheck(snapshot,shift,locate){
 const {state}=snapshot;
 if(typeof shift==='string')return {reply:shift};
 if(state.points<2)return {reply:'Load a guide on the map first. Select a section and choose Apply, or trace at least two points.'};
 const check=await snapshot.inspectLine(...(shift??[]));
 if(!snapshot.current())throw Error('The guide changed. Check it again.');
 const {result}=check;
 const slope=result.steep?'There’s a '+result.steep.label+' near '+result.steep.at_m+' m. Check whether the line went up a bank.':'';
 const warning=result.warning||slope;
 const coverage=warning||'The guide has 16 m of ground on both sides. I found no likely overlap at '+result.width_m+' m width.';
 const length=metres(result.length)+(result.length<80?' · extend it to 80 m for a stage.':'.');
 if(!shift){
  if(warning&&locate)check.locate();
  return {reply:'Current line · '+length+' '+coverage+(warning&&locate?' I marked the first issue in red.':'')+
    (warning?' Adjust the line and ask me to check again.':' Check Review road too, since fitting can shift the line.')};
 }
 const [east,north]=shift;
 const direction=east?(east>0?'east':'west'):north>0?'north':'south';
 const summary='Shift the whole guide '+metres(Math.abs(east||north))+' '+direction+' on this grid. '+length+' '+coverage+
  ' The terrain stays in place. Check the gold line before applying.';
 return {plan:check.preview(summary),surveyShift:shift};
}

const largeSurvey=s=>/\b(?:large|huge|big|size|crop|memory|slow|crash|forest|massive|entire survey|whole survey|gb|gigabytes?)\b|\d+\s*gb\b/.test(s);
const sizeHelp='You can bring a forest survey. Choose up to 32 compatible ground GeoTIFFs or adjacent classified LAS or LAZ tiles in projected metres. Large surveys open on an overview. Choose Find roads in view, or Pick start and finish. Each detailed box holds up to 16 million cells. The full-grid import limit is 64 million cells and conversions can use up to 8 million. Point clouds are read in chunks, so opening time depends on point count and storage speed.';

function explorerReply(q,s,turns){
 const {roads,marks,coarse,searching,full}=q;
 if(/\b(?:private|privacy|uploaded?|sent|overwrite|shared)\b/.test(s))
  return {reply:'The overview, road search and this chat run on this PC. Opening an area leaves the survey files untouched.'};
 if(/\b(?:gpx|gps|manual|draw|myself|by hand)\b/.test(s)&&!/\b(?:don't|cannot|can't|without|no drawing|no idea|no clue|where to|find (?:me|something)|for me|automatically)\b/.test(s))
  return {reply:'Choose the box covering your road, then open the area. Draw by dragging, click a few points or choose Use a GPX track.'+(full?' For a long track you can also open the full grid.':''),area:'open'};
 if(/\b(?:gap|holes?|blank|missing|failed|couldn't find|couldn't connect|no road|nothing|can't find)\b/.test(s))
  return {reply:'Try both marks on the same continuous stretch of shaded ground. Unshaded areas have no coverage. I won’t fill a missing road between separate scans. If the road is hard to see, open the area to draw or check a GPX.',area:'open'};
 if(/\b(?:whole|size|limit|large|huge|point count|gigabytes?)\b/.test(s))return {reply:sizeHelp};
 if(coarse)return {reply:'This ground is too coarse to search. Open the area to draw, or bring a grid with spacing of 2 m or finer.',area:'open'};
 if(/\b(?:pick|choose|select|mark|set|move|change)\b.*\b(?:start|finish|ends?|points?|a and b|from|segment)\b|\b(?:start and (?:finish|end)|a to b|between|from here|endpoints?)\b/.test(s))
  return marks?{reply:marks===1?'Click the finish on the map, or trace from A.':'Drag A or B to move it. You can preview the road between them now.',area:'search'}:
   {reply:'Click the start, then the finish. Click near a gold line to put the mark on it. Drag either end to adjust it and choose Follow road from A to B.',area:'ends'};
 const last=turns.findLast(t=>t.surveyRoad)?.surveyRoad;
 const id=s.match(/\b(?:road|line|number|route|option|segment|stretch)\s*#?\s*(\d+)\b|^#?(\d+)$/);
 const ordinal=s.match(/\b(first|second|third|fourth|fifth|sixth|last)\s+(?:one|road|suggestion|route|line|option)\b/);
 const numbered=id?Number(id[1]||id[2]):ordinal?.[1]==='last'?roads.length:
  ordinal?1+['first','second','third','fourth','fifth','sixth'].indexOf(ordinal[1]):null;
 const flip=/\b(?:backwards?|reverse|flip|other way|opposite direction|turn (?:it|that|this) around|b to a)\b/.test(s);
 const down=/\b(?:downhill|drop|drops|lose|loses|descent)\b/.test(s),up=/\b(?:uphill|climb|climbs|ascent)\b/.test(s);
 const length=/\b(?:longest|longer|shortest|shorter)\b/.test(s);
 const compare=length||down||up||/\b(?:recommend|which one|compare)\b/.test(s);
 const again=last&&(/\b(?:that one|it|this one|same road|same one)\b/.test(s)||flip&&!compare);
 if((numbered!=null||compare||again||flip)&&roads.length){
  const fixed=/\b(?:as (?:drawn|shown|marked)|a to b|without reversing)\b/.test(s);
  const score=r=>length?(/short/.test(s)?-r.length:r.length):
   (down||up)?fixed?(down?-r.rise:r.rise):Math.abs(r.rise):r.length;
  const number=numbered??(again?last.id:null);
  if(flip&&!number&&!compare)return {reply:'Which road should I reverse? Try “road 1 backwards”.'};
  const best=number!=null?roads.find(r=>r.id===number):roads.reduce((a,b)=>score(a)>=score(b)?a:b);
  if(!best)return {reply:'The map has roads 1 to '+roads.length+'. Which number would you like to preview?'};
  const reverse=!fixed&&(flip?(numbered==null&&again?!last.reverse:true):
   down?best.rise>0:up?best.rise<0:!!(numbered==null&&again&&last.reverse));
  const rise=reverse?-best.rise:best.rise;
  return {reply:'Road '+best.id+(reverse?' in reverse':'')+' covers '+(best.length/1000).toFixed(2)+' km and '+
   (Math.abs(rise)<.5?'ends at about the same height.':(rise>0?'climbs ':'drops ')+Math.round(Math.abs(rise))+' m overall.')+
   (reverse?' I’ll put A at the opposite end for this preview.':' Check the profile in Review road for changes along the way.'),
   area:best.id,reverseRoad:reverse};
 }
 if(searching)return {reply:'I’m checking the visible survey. You can open a numbered line as soon as it appears.'};
 return {reply:markHelp(marks,roads.length),area:'search'};
}
function markHelp(marks,count){
 if(marks)return marks===1?'Try tracing from A or click a finish to narrow the search.':'I can look for a road from A to B. You can move either mark first.';
 return (count?'There are '+count+' suggestions. Ask for the longest one, or say “show road 1”. ':'')+
  'I can check up to six areas at a time and show possible roads in gold. A visible bench can also be a trail or ditch. Check the line up close.';
}

function roadSearch(s,search){
 if(/\b(?:missing|hole|gap|offset|shift|broken|outside|gpx file|current line|original file|fix my|don't (?:search|trace|generate|find)|no automatic)\b/.test(s))return false;
 const want=/\b(?:auto(?:matic(?:ally)?)?|find|look for|look around|search|scan|spot|follow|detect|suggest|pick out|trace|generate|make|draw|map out|figure out|see)\b/;
 const target=/\b(?:roads?|roadway|street|route|stage|trail|path|stretch|drive|something (?:longer|to drive)|line through|my line|from here|between|for me)\b/;
 if(want.test(s)&&target.test(s))return true;
 if(/\b(?:(?:road|route) (?:detection|automatically)|without drawing|don'?t want to draw|no gpx|no gps|from here to there|what could i drive|where (?:can|could) i drive)\b/.test(s))return true;
 return !!search&&!/\b(?:gpx|gps|guide|recording|file|height|slope|coverage|cells)\b/.test(s)&&
  /\b(?:try again|try it again|go again|retry|again please|rerun|run (?:that|it) again|search again|any(?:thing)? longer|longer stretch|did (?:that|it) help|is (?:that|it) better|what did you find|show (?:it|that|me)|let'?s see it)\b/.test(s);
}

function searchReply(state,q,s,turns){
 if(q.spacing&&Math.max(...q.spacing)>2)return {reply:'I need a grid of 2 m or finer to pick out roads. '+
   (q.grid?.minimum_m<=2?'Try “preview a 2 m grid”, or sketch the line by hand.':'You can still draw or use a GPX guide here.')};
 const action=!state.points?'Find a road':state.points===1?'Trace from here':state.points===2?'Follow road between points':'Follow my line';
 const result=q.search;
 if(result?.length){
  const length=metres(Math.round(result.length)),old=result.before?metres(Math.round(result.before)):null;
  const comparison=old?' The previous grid gave '+old+' in this view.':'';
  const findRoad='Preview '+length+' road';
  if(/\b(?:trim|cut|only|shorten|part|piece|section|start (?:further|later)|end (?:sooner|earlier))\b/.test(s))
   return {reply:'Open the '+length+' line. Drag A to set the start and B for the finish. The distance and elevation change update as you move them. Restore both ends brings the full line back.',findRoad};
  if(turns.some(t=>t.surveySearch===result)){
   if(/\b(?:longer|further|more|other|another|elsewhere)\b/.test(s))
    return {reply:length+' is the longest I found here. Zoom out or move the map to include the next stretch, then mark the ends you want.',findRoad};
   if(/\b(?:retry|again|rerun|grid)\b/.test(s))
    return {reply:'On this '+q.spacing[0]+' m grid the same view gives '+length+'. You can move either end in the preview.',findRoad};
   return {reply:'Here’s the '+length+' option. It’s ready to check on the map.',findRoad};
  }
  return {reply:'The longest suggestion here is '+length+'.'+comparison+
   ' You can check it in gold and drag A or B to shorten it. To try another stretch, move the map or mark the two ends.',
   findRoad};
 }
 if(result)return {reply:'I couldn’t follow a continuous road here. Zoom in, move a mark or add a point at the fork.'+
  (q.grid&&q.spacing[0]<2&&q.coverage?.missing?' A 2 m grid can also help with gaps. Try “preview a 2 m grid”.':'')};
 return {reply:(!state.points?'I can look for a road on the visible terrain. Zoom in or mark two points if you have a specific road in mind.':
  state.points===1?'I can trace from your start, or you can click where you want to finish.':
  'I can look for a road between your endpoints. Include a point on the branch you want at a fork.')+
  ' You’ll see a gold preview first. Check crossings and bends before keeping it.',findRoad:action};
}

// This early help also works before the user has managed to choose a file.
export function fileGuidance(text){
 const s=text.toLowerCase().replace(/’/g,"'");
 if(/\b(?:zip|7z|rar|zipped|archive|compressed folder)\b/.test(s))
  return 'Extract the ZIP into its own folder first. Keep the provider’s notes for projection and height units. Choose the ground .tif or one classified .las or .laz inside. A LAZ file is already readable as-is.';
 if(/\b(?:asc|ascii|xyz|csv|geopackage|gpkg|img|bil|grid file|adf|e57|ply)\b/.test(s))
  return 'Export the measured ground from your mapping software as a single-band GeoTIFF. Keep its real coordinate system, height units and NoData value. For a point cloud, export a classified LAS or LAZ. Changing the extension won’t convert a file.';
 if(/\b(?:kml|kmz|fit file|tcx|waypoints?|wpt)\b/.test(s))
  return 'Export a GPX track or route from the original app. Individual waypoints have no reliable road order. Open your ground first, then choose Use a GPX track.';
 if(largeSurvey(s))return sizeHelp;
 if(/\b(?:tiles?|several|multiple|more than one)\b/.test(s))
  return 'Select up to 32 matching ground GeoTIFFs, or neighbouring classified LAS or LAZ tiles from the same survey. Keep the projection, vertical reference and spacing consistent. Gaps between tiles stay empty.';
 if(/\b(?:las|laz|classified|unclassified|returns?|point clouds?|copc)\b/.test(s))
  return 'Open a classified LAS or LAZ. Contour checks the map coordinates and looks for class 2 ground points, excluding withheld returns. If you only get a view of trees or buildings, ask the provider for classified points or their bare-earth DTM.';
 if(/\b(?:doesn't match|doesn't line up|misaligned|shifted|offset|wrong place|outside|off the map|overlap|gaps?)\b/.test(s))
  return 'Check the recording and survey cover the same place. Open the ground, then the GPX. I can locate a gap, check a covered stretch or preview a known offset such as “move the guide 3 m east”.';
 if(/\b(?:gpx|gps|route file|phone recording)\b/.test(s))
  return 'A GPX gives the route. You also need LiDAR terrain that covers the road and 16 m on each side. Choose the ground first, then Use a GPX track. The GPX can omit elevation. I can inspect separate recordings, duplicates and gaps before you apply a section.';
 if(/\b(?:feet|foot|units?|elevations?|heights?|vertical|projection|epsg|degrees|crs|flat|steep|wrong scale|rotated)\b/.test(s))
  return 'Look up the map projection and the height units separately in the survey notes. Open the file and I’ll check its labels. For a supported single file I can preview a metre grid, including a rotation or conversion from feet. I can’t guess a missing projection or change vertical datums.';
 if(/\b(?:won't|can't|cannot|error|fail|failed|broken|unsupported|open|missing|greyed|blank)\b/.test(s))
  return 'Tell me the file extension or choose the file here so I can check it. Extract zipped downloads first. The ground picker accepts .tif, .tiff, .las and .laz. A .gpx opens after the ground loads.';
 return 'Look for the provider’s LiDAR bare-earth terrain model, often called DTM or bare-earth DEM. A surface model (DSM) can include trees and buildings. Choose an elevation GeoTIFF with spacing up to 10 m or one classified LAS or LAZ. Then trace a road or use a GPX.';
}

// Replies use the most recent inspection. Conversation is discarded with the
// review. A stale button cannot select a result from another file.
export async function surveyReply(snapshot,text,turns=[]){
 const {survey:q,state,description}=snapshot;
 if(q.preflight)return {reply:fileGuidance(text),pickGround:true};
 const {advice,blocked,options}=q;
 const s=text.trim().toLowerCase().replace(/[’]/g,"'").replace(/−/g,'-').replace(/[?!.,]+$/,'').replace(/[,;:]+/g,' ').replace(/\s+/g,' ');
 if(q.explorer)return explorerReply(q.explorer,s,turns);
 if(q.browsable&&/\b(?:back to|browse|whole survey|another area|different area|other roads|explore)\b/.test(s))
  return {reply:'You can explore the whole survey and compare other roads. Your guide stays here until you choose to replace it.',area:'browse'};
 if(!q.blocked&&/\b(?:forest|size limit|maximum size|huge file|whole survey|large survey)\b/.test(s))return {reply:sizeHelp};
 const pending=turns.findLast(t=>t.outcome==='Proposed only.');
 const details=groundDetails(q);
 const unit=heightChoice(s);
 const asksForGuide=/\b(?:gpx|route|track|gps|trace|guide)\b/.test(s);
 const convert=/\b(?:convert|transform|reproject|rotate|resample|clean (?:it|that) up|make (?:it|that) work|prepare|preview|fix|yes|try it|go ahead|do it)\b/.test(s);
 const heights=/\b(?:feet|foot|ft|metres?|meters?|height|heights|too (?:high|steep|tall|low|flat)|vertical|spikes?|cliffs?|scale|z|elevations?|units?|mountains?|walls?)\b/.test(s);
 if(/\b(?:cancel|discard|forget it|never ?mind|scratch that|leave it alone|don't (?:apply|change|convert)|keep (?:my|the) original)\b/.test(s))
  return {discard:true,surveyBand:{},reply:pending?'I dropped the preview. The original files and the current guide are unchanged.':'There’s no pending change. Your files are untouched.'};
 const original=/\b(?:original|whole|entire|full|file|recording)\b/.test(s);
 const proposed=/\b(?:preview|proposed|gold|pending|yellow)\b/.test(s);
 if(!blocked&&/\b(?:why|do i need|what (?:are|is)|still need|too (?:wide|narrow)|really need|how (?:much|wide|far))\b/.test(s)&&
    /\b(?:16 *(?:m|metres?|meters?)|sixteen|verges?|shoulders?|each side|both sides|corridor)\b/.test(s)){
  return {reply:'The '+(q.width??4.2)+' m setting is the driving width. Contour samples 16 m either side of the centreline for the road, verges and surrounding terrain. Narrowing the road won’t fix missing ground. You can move the guide, trim it, or include the neighbouring tile.'};
 }
 const followUp=gridFollowUp(s,pending,turns);
 if(followUp?.reply)return followUp;
 if(pending&&pending.measurements&&!followUp&&(proposed&&/(?:original|current|which|explain|will|is |does |mean|what|about|how )/.test(s)||
    /\b(?:would (?:this|it|that) (?:work|fit|fix|help)|is that better|did (?:that|this) fix it|is (?:it|this|that) safe|still (?:have|a) (?:a )?(?:hole|gap|problem))\b/.test(s))&&
    !/\b(?:show|try|use|choose|select|switch|prefer|instead|longest|other|go back)\b/.test(s)){
  const file=original&&q.warning?'The original GPX check found a problem. '+q.warning+'\n\n':'';
  return {reply:file+'The preview is still waiting for a click. '+pending.measurements+
   (state.points?'\n\nThe current guide stays in place until you accept the preview.':'')};
 }
 if(/\b(?:upload|sent|shared|privacy|private|overwrite|original file|change my file|save (?:my|a|the) (?:file|copy)|export|download)\b/.test(s)&&!/\b(?:need|should|how|won't open|broken|error)\b/.test(s))
  return {reply:'The survey check, chat and previews run on this PC. The source files stay untouched. A created project keeps its sampled terrain, guide and source details, so check before sharing a draft. This tool doesn’t export a rewritten survey.'};
 if(pending&&/^(?:(?:ok|yes|please) )?(?:use it|do it|go ahead|yes|apply(?: it)?|looks good|keep it|show it again)$/.test(s))return {reuse:true};
 const trimSearch=q.search?.length&&!q.options?.length&&
  /\b(?:trim|shorten|take (?:a )?piece|use (?:only |just )?(?:a |the )?(?:bit|part|piece|section)|start (?:further|later)|end (?:sooner|earlier))\b/.test(s);
 const wantsRoad=!blocked&&(trimSearch||roadSearch(s,q.search));
 // A retry on the active grid is a road request. A different spacing
 // still goes through an explicit ground preview.
 const retry=q.search&&/\b(?:retry|try (?:it )?again|rerun|again please|search again)\b/.test(s);
 const spacing=s.match(/\b(\d+(?:\.\d+)?) *(?:m|metres?|meters?)\b/);
 if(wantsRoad&&retry&&!pending&&(!spacing||Number(spacing[1])===q.spacing[0]))return searchReply(state,q,s,turns);
 const grid=followUp?.grid??gridChoice(s,q,pending);
 if(grid){
  if(typeof grid==='string')return {reply:grid};
  if(grid.reply)return grid;
  snapshot.gridProgress?.();
  return {surveyGrid:grid,plan:await snapshot.previewGrid(grid)};
 }
 if(pending?.gridStats&&(requestedSection(s,snapshot,turns)?.operation||requestedShift(s,pending)||
   /\b(?:preview|use|pick|keep|show|zoom|mark|try|choose|go with|load|open)\b/.test(s)&&/\b(?:option|section|choice|recording|gpx|hole|issue|problem|gap|route|line|guide)\b/.test(s)))
  return {reuse:true,reply:'Choose Use this ground to see the sections on the new map. Discard keeps the current grid. Your guide is unchanged.'};
 if(/\b(?:gpx|gps)\b/.test(s)&&/\b(?:elevations?|heights?|altitudes?|alone|only|enough|no lidar|without (?:a |the )?(?:lidar|terrain|survey|ground)|instead of|just (?:my|the|a))\b/.test(s))
  return {reply:'GPX supplies the line in latitude and longitude. It can have no elevation at all. A stage here also needs LiDAR ground for the road and 16 m on both sides. Contour samples those heights from the terrain, even if the GPX includes altitude.'};
 if(/\b(?:datum|geoid|ellipsoid|navd|egm96|vertical offset|sea level)\b/.test(s))
  return {reply:'A metre conversion changes units only. I can’t reconcile different height references. Ask the provider for tiles using the same vertical datum and geoid before combining them. GPX altitude does not set this road’s height.'};
 if(/\b(?:difference|which|tell|know|how|what|unsure|guess|maybe|think)\b/.test(s)&&heights&&(!q.units||blocked)&&
    !/\b(?:preview|range|steep|spikes?|walls?|scale)\b/.test(s)){
  if(advice?.units||q.units)return {reply:'The height band is labelled in '+(advice?.units??q.units)+'. '+(blocked?description:details)};
  return {reply:'Look for “vertical units”, “elevation units” or “Z” in the provider’s metadata. Map units can be different. An international foot is 0.3048 m. A US survey foot is 1200/3937 m. If the notes don’t say, ask the provider before converting.'};
 }
 if(advice?.convertible&&advice.masked_value!=null){
  const marker=advice.masked_value,answer=checkMarker(s,marker);
  const prior=turns.findLast(t=>t.surveyBand||t.outcome==='Discarded.');
  const info=prior?.outcome==='Discarded.'?{}:prior?.surveyBand??{};
  if(answer==='conflict'||answer==='unclear')return {
   discard:true,surveyBand:{},reply:(answer==='conflict'?'That value doesn’t match the suspect height in this file. ':'')+
    'Check whether '+marker+' is the provider’s NoData value. I won’t remove cells on a guess. If the value differs, export a grid with the correct NoData tag.'};
  if(unit||answer||convert){
   const surveyBand={unit:unit??info.unit,mask:answer==='confirmed'||!!info.mask};
   if(!surveyBand.mask)return {surveyBand,reply:'I also need to know whether '+marker+' means missing ground. If the provider confirms it, say “'+marker+' is NoData” or choose a “Leave empty” preview.'};
   if(!advice.units&&(!surveyBand.unit||surveyBand.unit==='feet'))
    return {surveyBand,reply:'I’ll leave '+marker+' empty in the preview. Are the elevations in '+(surveyBand.unit?'':'metres, ')+'international feet or US survey feet?'};
   return {surveyBand,plan:await snapshot.previewGround(surveyBand.unit)};
  }
 }
 if(unit==='feet'&&(q.adjust||advice?.convertible)&&!advice?.units)
  return {reply:'Are those international feet or US survey feet? Check the vertical units in the provider’s notes. I’ll wait for that detail before making a copy.'};
 if((unit&&unit!=='feet'||blocked&&convert&&!asksForGuide)&&(q.adjust||advice?.convertible)){
  if(!unit&&!advice?.units)return {reply:description+' You can choose metres, international feet or US survey feet.'};
  if(!blocked&&unit===9001)return {reply:'The editor already reads those heights as metres. '+details};
  if(unit==='feet')return {reply:'The file labels the height band in '+advice.units+'. Check those units before proceeding.'};
  return {plan:await snapshot.previewGround(unit)};
 }
 if(/\b(?:class(?:ified|ification)?|class 2|ground points?|returns?|trees?|roofs?|buildings?|dsm|dtm|dem|surface model|canopy|bare earth|unclassified)\b/.test(s)){
  const info=q.returns?pointCounts(q)+' ':'';
  return {reply:info+(blocked?description+' ':'')+'Use bare-earth LiDAR (often called a DTM). A surface model can include trees and roofs. I can use classified ground points and exclude withheld points. I can’t reliably classify raw returns or prove a raster is bare earth.'};
 }
 if(blocked&&/\b(?:another|other|different|new file|try again|choose|browse|pick|retry|replace)\b/.test(s)&&!asksForGuide)
  return {reply:'Choose another ground file. The earlier check will close when the new file opens.',pickGround:true};
 if(blocked)return {reply:description+(asksForGuide?' First get usable ground, then choose the GPX.':'')};
 if(/\b(?:mouse|freehand|wobbly|shaky|jittery|draw (?:it |a road )?(?:myself|by hand)|how (?:can|do) i (?:sketch|draw))\b/.test(s))
  return {reply:'In Draw, hold the left button and sketch loosely. Let go to smooth it. Start on the orange end to keep drawing, or just click a few points. Right-drag to pan. Ctrl+Z undoes one stroke.'};
 if(/\b(?:drag|pull|move|adjust|reshape|correct|edit|tweak|fix)\b.*\b(?:one (?:turn|bend|corner)|turn|bend|corner|handle|end ?point|hairpin)\b/.test(s))
  return {reply:'Choose Adjust and drag the line where it should bend. A smaller drag radius keeps more of the road still. Click the line to add a handle, or drag either end. Ctrl+Z puts it back.'};
 if(wantsRoad&&pending?.gridStats?.road)
  return {reuse:true,reply:pending.gridStats.road.summary+' Choose Use this ground first to preview that road. Discard keeps your current grid.'};
 if(wantsRoad&&!/\b(?:compare|recording|section \d+|gpx track)\b/.test(s))return searchReply(state,q,s,turns);
 const locate=/\b(?:show|zoom|take me|pinpoint|locate|mark|find)\b/.test(s)&&
  /\b(?:where|problem|spot|hole|gap|overlap|crossing|issue|missing ground|steep|slope|grade|bank)\b/.test(s)&&
  !/\b(?:without|avoid|before|after|other side|longest|shorter|no (?:holes|gaps)|covered)\b/.test(s);
 const live=/\b(?:check (?:my |the |this )?(?:current |edited |new |adjusted )?(?:guide|line|trace|route|road)|check (?:it |that |this )?again|recheck|try again|did (?:i|that|it) (?:fix|work|help)|how (?:is|about) (?:it |that |this )?now|does (?:it|this|that) (?:fit|work) now|any gaps left|is (?:that|this|it) (?:better|ok|good) now|will this (?:work|fit))\b/.test(s);
 if(locate&&(!state.points||s.includes('file problem'))){
  if(q.missingFix&&snapshot.locateMissing&&(!options.some(c=>c.gap||c.overlap)||/\b(?:fix|point)\b/.test(s))){
   snapshot.locateMissing();
   return {reply:'I marked point '+q.missingFix.point+' of recording '+q.missingFix.segment+' in red. There’s no usable height here. Try the stretch before or after the gap, or add terrain coverage.'};
  }
  const c=options.find(c=>c.gap||c.overlap);
  if(c&&!c.active)return {...previewSection(snapshot,c),locate:true,reply:'I marked the first issue in red on the original guide. The gold line is a preview.'};
 }
 const shift=requestedShift(s,pending);
 const coveredNow=!original&&state.points>=2&&!q.problem&&
  /\b(?:still|current|adjusted|edited|now|remaining|any|check|covered|where|how is)\b/.test(s)&&
  /\b(?:gap|gaps|missing|problem|hole|holes|edge|overlap|coverage|enough room|safe|clear|fit)\b/.test(s)&&
  !/\b(?:after|before|longest|cut|trim|other|switch|instead|which|shorter|keep)\b/.test(s);
 if(snapshot.inspectLine&&(shift||live||locate&&state.points>=2||coveredNow))return lineCheck(snapshot,shift,locate);
 if(/\b(?:changed|shifted|drift|off by|offset|wrong place|misaligned|line up|lining up|moved|beside|somewhere else|wrong road|doesn't match|misses|align|slide|parallel)\b/.test(s)&&!q.swapped){
  return {reply:(state.counts?.outside?description+' ':'')+
   'Check that the GPX and tiles cover the same area. If the gold line follows the road but the fitted line drifts, turn off Follow flatter ground nearby under Road fitting. You can drag individual points. If the whole guide needs a shift, which direction and how far? For example, “move the GPX 4 m east”.'};
 }
 if(/\b(?:reverse|backwards?|direction|other way|wrong way)\b/.test(s)&&!q.swapped)
  return {reply:'Choose Review road, then select Drive the other way. You can also drag the two ends to trim the route.'};
 if(/\b(?:bridge|bridges|viaduct|tunnel|water|river|underpass)\b/.test(s)&&!/\b(?:bridge the gap|bridge those|connect|join|stitch|merge)\b/.test(s)){
  return {reply:'Bare-earth terrain can leave out a bridge deck or show the ground above a tunnel. A GPX cannot restore that surface. Check the terrain profile and the provider’s data. Choose another stretch if the actual road surface is missing.'};
 }
 if(/\b(?:join|combine|stitch|bridge|connect|merge|fill in)\b/.test(s)){
  if(/\b(?:tiles?|tiffs?|clouds?|las|laz)\b/.test(s))return {reply:'Select up to 32 aligned GeoTIFF tiles together in Import LiDAR. Keep the projection, pixel spacing and grid alignment identical. For LAS or LAZ, choose up to 32 adjacent classified tiles from the same survey. A gap between tiles stays empty.'};
  return {reply:'I keep separate recordings and gaps apart. Joining them could invent a road across missing ground. Try the longest covered section, or trace the intended connection by hand where the terrain is complete.'};
 }
 if(options.length&&/\b(?:other side|opposite side|far side|how much|how many metres|how many meters|how far|opening|ending|finish|before the|after the|beginning|first bit|last bit)\b/.test(s)){
  const answer=requestedSection(s,snapshot,turns);
  if(answer)return answer;
 }
 if(/\b(?:where|why|hole|gap|missing|enough room|coverage|edge|verge|shoulder|outside)\b/.test(s)&&
    !/\b(?:trim|keep|cut|longest|avoid|after|before|past|without|no gaps|which|use|skip|show (?:me )?the (?:best|good))\b/.test(s)){
  if(q.problem)return {reply:q.problem};
  if(state.points&&q.warning&&!original)return {reply:'The original GPX had a warning. '+q.warning+' Ask “Check current line” to check the line on the map after edits.'};
  if(q.warning&&options.some(c=>c.overlap)&&!options.some(c=>c.gap))return {reply:q.warning+' Try a shorter part that avoids the return leg, or redraw the crossing.'};
  if(q.warning)return {reply:q.warning+' Left and right follow the recording direction. Ask for the part before or after the gap to preview a shorter guide.'};
  if(state.failed||state.counts?.outside||state.counts?.invalid||state.counts?.missing||q.swapped)return {reply:description};
 }
 if(/\b(?:settings|can'?t (?:click|review)|disabled|gr[ae]yed|grey|next step|what (?:now|next)|ready|confirm|finish (?:the|my) (?:road|stage)|create (?:the |a )?(?:road|stage))\b/.test(s))
  return {reply:q.problem||state.issue||(state.points<2?'Trace at least two points, 40 m apart in total, or choose a GPX section. Keep 80 m for a stage.':
   (q.confirmed?'':'Verify the source is LiDAR bare earth and tick the ground confirmation yourself. ')+'Choose Review road and inspect the fitted line and slopes before continuing.')};
 if(/\b(?:choose|add|open|pick|load|another|different|browse|import|replace|new)\b/.test(s)&&asksForGuide)
  return {reply:'Choose a GPX track or route here. If a guide is already on the map, you can preview a replacement first.',pickGuide:true};
 if(state.failed&&asksForGuide)return {reply:description,pickGuide:true};
 if(/\b(?:duplicate|duplicates|repeats?|simplif\w*|dense|thinn\w*|too many|10,?000|point limit)\b/.test(s)){
  const thin=options.find(c=>c.simplified)?.simplified;
  return {reply:(thin?'The preview uses '+number(thin.kept)+' of '+number(thin.original)+' points. Maximum deviation at the original fixes is '+thin.error_m+' m. ':
   'The checker can inspect up to 100,000 fixes in an 8 MB GPX. Each guide fits 10,000 points and up to 29 km. ')+
   'It removes repeats closer than 5 cm. Dense tracks keep both ends when reducing points stays within 25 cm at recorded fixes. Otherwise it offers separate sections.'};
 }
 if(heights||/\b(?:ground|projection|crs|epsg|resolution|tiles?|tiff?|lidar|las|laz|elevation|terrain|blank|flat|map|holes?|empty|gaps?)\b/.test(s)&&!asksForGuide&&
    !/\b(?:best|trim|longest|keep|cut|avoid|before|after|past|no gaps|skip|which|without|use|show|where)\b/.test(s)){
  let answer=details;
  if(q.returns&&q.coverage?.missing&&/\b(?:hole|holes|empty|patchy|sparse|lidar|laz|las|gaps?|ground|blank|different)\b/.test(s)){
   const policy=q.grid?.measured_only?'Cells without ground returns stay empty. ':'I estimate isolated cells with at least three measured neighbours. ';
   const tryGrid=q.grid&&q.spacing[0]<4?'Try “preview a coarser grid” to see whether larger cells help. This loses some ground detail. ':'';
   return {reply:answer+' '+policy+tryGrid+'A provider’s bare-earth DTM may have more complete coverage. '+
    (state.points?'Ask “Check current line” to test the road.':options.length?'I can also compare GPX sections.':'Choose a GPX to see where your line is affected.'),pickGuide:!state.points&&!options.length};
  }
  if(q.adjust&&heights)answer+=' If the elevations are in feet, tell me “international feet” or “US survey feet” to preview a copy.';
  else if(q.units&&heights&&/\b(?:convert|feet|foot|scale|ft)\b/.test(s))answer+=' I won’t override labelled height units.';
  else if(!q.units&&!q.adjust)answer+=' Check the vertical units before confirming. To change them, export a smaller, single georeferenced tile with labelled heights.';
  return {reply:answer};
 }
 const section=requestedSection(s,snapshot,turns);
 if(section)return section;
 if(options.length&&/\b(?:how long|compare|difference|which|how many|what are|what choices|lengths)\b/.test(s))
  return {reply:options.map(c=>'Section '+c.number+' · recording '+c.segment+' · '+metres(c.length)+(c.warning?' · needs adjustment':c.length<80?' · too short for a stage':' · covered')).join('\n')};
 if(state.points>=2&&state.counts&&!q.problem&&!state.failed&&!original&&!state.issue&&snapshot.inspectLine){
  const checked=await lineCheck(snapshot,null,false);
  return {reply:checked.reply+' I can also compare GPX sections, find a gap on the map or preview an exact offset.'};
 }
 if(q.problem||state.failed||state.counts||state.issue)return {reply:description};
 return {reply:details+' Choose GPX to check a recorded line against this ground. You can also trace it by hand.',pickGuide:true};
}
