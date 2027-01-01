import {workflowRequest} from './wizard_workflow.js';

// Keep the full session on screen. Send only the goal, current brief and recent discussion.
export function roadEditRequest(text){
 if(workflowRequest(text))return false;
 if(/^(?:please |can you |could you |automatically )*(?:fix|repair|ease|resolve) (?:all |those |the |my )*tight (?:inside )?edges?\b/i.test(text))return true;
 const s=text.toLowerCase().replace(/\s+/g,' ');
 if(/\b(count|list|measure|highlight|find|flag|jump|show|mark|detect|identify|display|plot|rank|counter|panel|button|markers?)\b/.test(s))return false;
 return /\b(?:add|insert|remove|draw|change|edit|move|reshape|adjust|redo|delete|create|want)\s+(?:(?:some|a|an|my|the|more|extra|new|another|additional|sharper|tighter|road|control|stage|\d+)\s+){0,4}(?:turns?|curves?|bends?|hairpins?|corners?|points?|elevation|route|road|sketch|path|length)\b/.test(s)||
  /\b(?:lengthen|lenghten|shorten|extend|redraw|reshape|reroute|reopen)\b.*\b(?:stage|route|road|track|sketch)\b/.test(s)||
  /\b(?:stage|route|road|track|make it)\b.{0,42}\b(?:longer|shorter|more turns)\b/.test(s)||
  /\b(?:back to|return to|reopen)\b.{0,18}\b(?:drawing board|free draw)\b/.test(s);
}

export function conversation(log,editor){
 let previous='';
 const turns=[];
 function append(who,text,images=[]){
  const row=document.createElement('div');
  row.className=who;
  const label=document.createElement('strong');
  label.textContent=who==='mine'?'You':'Wizard';
  row.append(label);
  for(const src of images){
   const thumb=document.createElement('img');
   thumb.src=src;thumb.alt='Attached screenshot';row.append(thumb);
  }
  const parts=who==='answer'?text.split(/\*\*([^\n*]{1,100})\*\*/g):[text];
  parts.forEach((part,index)=>{
   if(index%2===0)return row.append(document.createTextNode(part));
   const emphasis=document.createElement('b');
   emphasis.textContent=part;row.append(emphasis);
  });
  log.append(row);
  turns.push(label.textContent+' — '+text);
  log.scrollTop=Math.min(log.scrollHeight-log.clientHeight,row.offsetTop-log.offsetTop);
 }
 let offer,buttons;
 function say(text,submit){
  append('answer',text);
  if(!offer||!submit)return;
  const {label,brief}=offer;
  offer=null;
  const row=log.lastChild;
  if(brief){
   const details=document.createElement('details'),title=document.createElement('summary');
   title.textContent='Tool details';
   details.append(title,document.createTextNode(brief));
   row.append(details);
  }
  buttons=document.createElement('div');buttons.className='helperChoices';
  for(const [name,value] of [[label,'yes'],['Cancel','no']]){
   const button=document.createElement('button');
   button.type='button';button.textContent=name;button.onclick=()=>submit(value);
   buttons.append(button);
  }
  row.append(buttons);
 }
 function clear(){log.replaceChildren();previous='';turns.length=0}
 function road(text,turns,message){
  const stage=editor.read().survey?.stage,key=stage?.key;
  const available=stage?.source?.kind==='contour-sketch/1'&&editor.editRoad;
  const preview=available&&text&&editor.previewRoad;
  say(message??(available?(preview?'I’ll take your request into Free Draw at this spot. You can review the changes together before applying them to a copy.':'Open the sketch to reshape this road. You can carry over scenery that still fits.'):
   'This road has no editable Free Draw sketch. For a measured route, import the survey again and trace a new line. For an invented route, choose New Track → Open Free Draw.'));
  if(available){
   const b=document.createElement('button');
   b.type='button';b.textContent=preview?'Preview road edits':'Edit sketch';
   const at=editor.read().station;
   b.onclick=async()=>{
    const here=editor.read();
    if(here.survey?.stage?.key!==key||preview&&here.station!==at)return say('The road or position changed. Ask again at the new spot.');
    if(preview)await editor.previewRoad(text,turns);
    else editor.editRoad();
   };
   log.lastChild.append(b);
   log.scrollTop=log.scrollHeight;
  }
 }
 function context(title){
  const pinned=[title&&'Current tool: '+title,previous&&'Current brief: '+previous,turns[0]].filter(Boolean).join('\n');
  let size=pinned.length;
  const recent=[];
  for(let i=turns.length-1;i>0;i--){
   size+=turns[i].length+1;
   if(size>32000)break;
   recent.push(turns[i]);
  }
  return [pinned,...recent.reverse()].join('\n');
 }
 return {clear,say,road,context,dismiss(){offer=null;buttons?.remove()},offer:(label,brief)=>{offer={label,brief}},
  ask(text,images){offer=null;buttons?.remove();append('mine',text,images)},remember:text=>{previous=text},
  get active(){return log.childElementCount>0}};
}

// Older hosts support generation but have no planning endpoint. Keep drafting
// local and visible until the person explicitly chooses to build.
export function localPlan(text,previous){
 if(!/\b(inspect|measure|show|plot|flag|mark|detect|find|count|identify|estimate)\b/i.test(text)){
  if(/\b(puddles?|rain|forest|weather|trees)\b/i.test(text))return {reply:'Creating scenery and weather needs the stage builder. Could a map of gaps in your recent scenery help you decide where to paint next?',proposal:'Find gaps between my recent scenery placements and give me buttons to inspect the largest gaps.'};
  if(/\b(pavement|asphalt|tarmac)\b/i.test(text))return {guide:'pavement'};
  if(/\b(bumps?|dips?|potholes?)\b/i.test(text))return {guide:'roughness'};
 }
 const proposal=previous?previous+'\nRefine it: '+text:text;
 if(proposal.length>480)return {reply:'That will exceed the build limit. Edit the brief below to keep the most important part.',proposal:previous};
 return {reply:previous?'I added that detail. What else should change before you try it?':'What should the tool show or let you do first? You can also edit the brief and build it now.',proposal};
}
