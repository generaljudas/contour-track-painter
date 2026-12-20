// This list is also the capability boundary for a personal toolbar.
// Build opens the normal review window. Never forward a build or install approval.
const steps={
 newTrack:['New Track','Start a road or import a sketch.'],
 editRoad:['Edit road','Open the original Free Draw drawing. I’ll point out Back to painting when you open it.'],
 roadBack:['Back to painting','Return to your painting without creating a stage. You can cancel if you still have road edits.'],
 paint:['Paint','Pick an asset, then use Paint to place it on the road map.'],
 driverMode:['Driver view','Inspect the stage from the car. Choose Plan to return to the map.'],
 saveDraft:['Save','Save this draft before building. Give it a name the first time.'],
 drafts:['Drafts','Reopen a saved painting or an earlier version.'],
 build:['Build & Install','Open the build window to check the draft and review the next step.'],
 runBuild:['Build current draft','Read the draft details first. Installation is a separate step after the build.'],
 installBuild:['Install this draft','Review the built draft and installation details. Close ACR before you approve.'],
 collaborate:['Share & Combine','Review and share a project or combine placement edits.']
};
const defaults=['newTrack','paint','saveDraft','build'];
const optional=['driverMode','drafts','collaborate'];
const allowed=[...defaults,...optional];
const key='contour.workflow.v1';
const $=id=>id==='paint'?document.querySelector('[data-tool="paint"]'):document.getElementById(id);
const visible=el=>!!el?.getClientRects().length&&getComputedStyle(el).visibility!=='hidden';

export function workflowRequest(input){
 const s=input.toLowerCase().replace(/\s+/g,' ');
 const road=/\b(edit(?:ing)? (?:the )?road|road editor|back to (?:the )?(?:a?p[ai]+nting|apinting|paint|editor)|return to painting)\b/.test(s);
 const named=[
  ['saveDraft',/\bsav(?:e|ing)\b/],['drafts',/\bdrafts\b/],['build',/\b(build|install)(?:ing)?\b/],
  ['newTrack',/\bnew track\b/],['driverMode',/\bdriver view\b/],['collaborate',/\bshare (?:and|&) combine\b/],
  ['paint',/\bpaint(?:ing)?\b/]
 ].find(([,pattern])=>pattern.test(s))?.[0];
 const flow=/\b(work ?flow|step.by.step|all over the place|opposite ends|no flow|doesn.t flow)\b/.test(s);
 const ui=/\b(buttons?|controls?|navigation|ui|interface|toolbar|layout|menu|screen)\b/.test(s);
 const friction=/\b(intuitive|confusing|awkward|hard to find|redesign|rearrange|reorganize|simplify|closer together|too far apart|all over the place|opposite ends|no flow|doesn.t flow|step.by.step)\b/.test(s);
 const locate=/\b(where (?:is|are|do|can|did)|where.s|how (?:do|can) i|point (?:to|out)|show me where|can.t find|cannot find|locate)\b/.test(s);
 // A feature idea can mention a workflow without asking for navigation help.
 if(!((road||named)&&(locate||friction||ui&&/\b(move|place|position|put)\b/.test(s))||
      (ui||flow)&&friction||flow&&locate))return null;
 const back=/\b(back|return) to\b/.test(s);
 return {target:road?'editRoad':flow?'newTrack':named||'newTrack',back:back&&!flow,flow};
}

export function workflowQuestion(request,canEdit){
 const intro=request.target==='editRoad'&&!canEdit?
  'Edit road is available on Free Draw stages. I can point to New Track to start one, or help arrange your workflow bar.':
  request.target==='editRoad'?
  'Edit road and Back to painting are on different screens. I can point to each one, or put them in the same corner with a bar for painting, saving and building.':
  'I can point to the controls you have now, or help you arrange the steps in your own workflow bar.';
 return intro+' The tour is quick. The redesign takes a little setup and you can undo it.';
}

export function validLayout(value){
 if(!value||!['top','bottom'].includes(value.edge)||!Array.isArray(value.items)||
    !value.items.length||new Set(value.items).size!==value.items.length||
    !value.items.every(item=>allowed.includes(item)))return null;
 return {edge:value.edge,items:[...value.items]};
}
const button=(text,action)=>{
 const b=document.createElement('button');
 b.type='button';b.textContent=text;b.onclick=action;return b;
};

// Follow the real controls across modal dialogs without clicking any of them.
function spotlight(request,done){
 const dialog=$('roadEditor'),build=$('buildDialog');
 const path=['newTrack','editRoad','paint','saveDraft','build'].filter(id=>visible($(id)));
 if(!request.flow&&visible($(request.target)))path.splice(0,path.length,request.target);
 if(!path.length)return;
 let index=path.indexOf(request.target),target,lastDialog,frame;
 if(index<0)index=0;
 const tip=document.createElement('aside');
 tip.id='workflowPointer';tip.setAttribute('role','status');
 const title=document.createElement('strong'),body=document.createElement('p');
 const next=button('Next',()=>{index++;render()});
 const end=button('Done',stop);
 tip.append(title,body,next,end);
 const observer=new MutationObserver(render);
 for(const d of document.querySelectorAll('dialog'))observer.observe(d,{attributes:true,attributeFilter:['open']});
 observer.observe(build,{attributes:true,subtree:true,attributeFilter:['hidden']});
 function stop(){
  observer.disconnect();cancelAnimationFrame(frame);
  document.removeEventListener('keydown',escape,true);
  window.removeEventListener('resize',schedule);document.removeEventListener('scroll',schedule,true);
  target?.classList.remove('workflowTarget');tip.remove();done();
 }
 function escape(e){
  if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();stop()}
 }
 function position(){
  if(!tip.isConnected||!visible(target))return;
  const r=target.getBoundingClientRect(),width=tip.offsetWidth,height=tip.offsetHeight;
  const left=Math.max(10,Math.min(innerWidth-width-10,r.left+(r.width-width)/2));
  const above=r.bottom+height+22>innerHeight;
  tip.style.left=left+'px';
  tip.style.top=(above?Math.max(8,r.top-height-14):r.bottom+14)+'px';
  tip.style.setProperty('--pointer',Math.max(18,Math.min(width-18,r.left+r.width/2-left))+'px');
  tip.classList.toggle('above',above);
 }
 function schedule(){cancelAnimationFrame(frame);frame=requestAnimationFrame(position)}
 function render(){
  target?.classList.remove('workflowTarget');
  const modal=document.querySelector('dialog[open]');
  if(lastDialog===dialog&&!modal&&request.flow)index=Math.max(0,path.indexOf('paint'));
  if(lastDialog&&!modal&&!request.flow)return stop();
  lastDialog=modal;
  let id=path[index];
  if(dialog.open)id='roadBack';
  else if(build.open)id=visible($('installBuild'))?'installBuild':'runBuild';
  else if(modal)return stop();
  target=$(id);
  if(!visible(target)){stop();return}
  target.classList.add('workflowTarget');
  const [label,description]=steps[id];
  title.textContent=label;
  body.textContent=id==='editRoad'&&request.back?'Open Edit road here. I’ll highlight Back to painting inside the drawing.':description;
  next.hidden=!!modal||!request.flow||index>=path.length-1;
  (modal||document.body).append(tip);
  target.scrollIntoView({block:'nearest',inline:'nearest'});
  position();schedule();
 }
 document.addEventListener('keydown',escape,true);
 window.addEventListener('resize',schedule);document.addEventListener('scroll',schedule,true);
 render();
 return stop;
}

export function workflowTools(root){
 const dock=document.createElement('nav'),road=$('editRoad'),anchor=document.createComment('Edit road');
 dock.id='workflowDock';dock.setAttribute('aria-label','My workflow');
 road.before(anchor);document.body.prepend(dock);
 const panel=document.createElement('section');
 panel.id='workflowPanel';panel.hidden=true;
 root.querySelector('.helper-head').after(panel);
 let saved=null,layout=null,stopGuide,undo=[];
 try{saved=validLayout(JSON.parse(localStorage.getItem(key)))}catch{}
 function apply(next){
  layout=next;
  if(road.parentElement===dock)anchor.after(road);
  dock.replaceChildren();dock.hidden=!next;
  const dialog=$('roadEditor');
  if(!next){delete dialog.dataset.workflow;return}
  dock.dataset.edge=dialog.dataset.workflow=next.edge;
  dock.append(road);
  for(const id of next.items){
   const original=$(id);
   const b=button(steps[id][0],()=>{
    if(visible(original)&&!original.disabled)original.click();
   });
   b.dataset.action=id;b.title=steps[id][1];
   dock.append(b);
  }
  sync();
 }
 function sync(){
  for(const b of dock.querySelectorAll('button[data-action]')){
   const source=$(b.dataset.action);
   b.disabled=!!source?.disabled||!!source?.hidden;
  }
 }
 const observer=new MutationObserver(sync);
 for(const id of allowed)observer.observe($(id),{attributes:true,attributeFilter:['disabled','hidden']});
 function display(message=''){
  panel.hidden=false;panel.replaceChildren();
  const heading=document.createElement('strong'),description=document.createElement('p');
  heading.textContent='My workflow';
  description.textContent=message||'Try the bar now. You can also type “Move Save before Paint” in the chat.';
  description.setAttribute('role','status');
  panel.append(heading,description);
  if(layout){
   const edge=document.createElement('div');
   edge.className='helper-row';
   for(const value of ['top','bottom']){
    const b=button(value==='top'?'Top':'Bottom',()=>change({...layout,edge:value}));
    b.setAttribute('aria-pressed',String(layout.edge===value));edge.append(b);
   }
   panel.append(edge);
   const list=document.createElement('ol');
   layout.items.forEach((id,i)=>{
    const row=document.createElement('li'),label=document.createElement('span');
    label.textContent=steps[id][0];row.append(label);
    for(const [text,verb,offset] of [['↑','Move up',-1],['↓','Move down',1],['×','Remove',0]]){
     const b=button(text,()=>{
      const items=[...layout.items];items.splice(i,1);
      if(offset)items.splice(i+offset,0,id);
      change({...layout,items});
     });
     b.setAttribute('aria-label',verb+' '+steps[id][0]);
     b.disabled=offset?i+offset<0||i+offset>=layout.items.length:layout.items.length===1;
     row.append(b);
    }
    list.append(row);
   });
   panel.append(list);
   const missing=allowed.filter(id=>!layout.items.includes(id));
   if(missing.length){
    const add=document.createElement('select');add.setAttribute('aria-label','Add a workflow shortcut');
    add.add(new Option('+ Add shortcut',''));
    for(const id of missing)add.add(new Option(steps[id][0],id));
    add.onchange=()=>{if(add.value)change({...layout,items:[...layout.items,add.value]})};
    panel.append(add);
   }
  }
  const actions=document.createElement('div');actions.className='helper-row';
  const keep=button('Keep for me',()=>{
   try{
    if(layout)localStorage.setItem(key,JSON.stringify(layout));else localStorage.removeItem(key);
    saved=layout;undo=[];display(layout?'Saved on this device.':'Original layout restored.');
   }catch{display('Storage unavailable. This change lasts until you close Contour.')}
  });
  const back=button('Undo',()=>{if(undo.length){apply(undo.pop());display()}});
  back.disabled=!undo.length;
  const close=button(layout===saved?'Done':'Discard',cancel);
  actions.append(keep,back,close);panel.append(actions);
  if(layout)panel.append(button('Try original layout',()=>change(null)));
  else panel.append(button('Preview workflow bar',()=>change({edge:'top',items:defaults})));
 }
 function change(next){
  undo.push(layout);if(undo.length>20)undo.shift();
  apply(next);display();
 }
 function cancel(){apply(saved);undo=[];panel.hidden=true}
 function preview(){
  if(panel.hidden){
   undo=[];
   if(!saved)change({edge:'top',items:defaults});
   else display('Adjust your saved bar. You can undo each change.');
  }
  panel.scrollIntoView({block:'nearest'});
 }
 function offer(container,request,onDiscuss){
  const choices=document.createElement('div');
  choices.className='workflowChoices';
  choices.append(button('Show me where',()=>show(request)),button('Redesign my layout',preview));
  if(onDiscuss)choices.append(button('Discuss the full idea',onDiscuss));
  container.append(choices);
 }
 function reply(text,request){
  const s=text.trim().toLowerCase().replace(/[.!?]+$/,'');
  if(/^(?:please )?(?:show me(?: where)?|guide me|walk me through it|the first one)$/.test(s)){
   show(request);return 'I’ll point out the controls. You decide which ones to open.';
  }
  if(/^(?:(?:let.s|please) )?(?:redesign(?: (?:it|the ui|my layout))?|try the layout|the second one)$/.test(s)){
   preview();return 'Try the workflow bar. Move it to the top or bottom and choose the shortcuts to keep.';
  }
  if(panel.hidden||!layout)return '';
  if(/^(?:undo|undo that|undo change)$/.test(s)&&undo.length){apply(undo.pop());display();return 'I undid the last layout change.'}
  if(/^(?:discard|cancel|discard preview)$/.test(s)){cancel();return 'I restored your previous layout.'}
  const match=s.match(/^(?:please )?(?:(?:move|put|place|dock) (?:it|the (?:bar|toolbar|workflow bar)) (?:on |to |at )?(?:the )?)?(top|bottom)$/);
  if(match){change({...layout,edge:match[1]});return 'The bar is at the '+match[1]+'. Choose Keep for me to save it.'}
  const shortcut=name=>allowed.find(id=>steps[id][0].toLowerCase().replace('&','and')===name.replace('&','and'));
  const order=s.match(/^(?:please )?(?:move|place|put) (.+?) (before|after) (.+)$/);
  if(order){
   const item=shortcut(order[1]),anchor=shortcut(order[3]);
   if(!layout.items.includes(item)||!layout.items.includes(anchor)||item===anchor)return '';
   const items=layout.items.filter(id=>id!==item);
   items.splice(items.indexOf(anchor)+(order[2]==='after'?1:0),0,item);
   change({...layout,items});return 'Updated the order. Choose Undo to go back.';
  }
  const action=s.match(/^(?:please )?(add|remove|hide|put|move) (.+?)(?: (first|last))?$/);
  if(!action)return '';
  const item=shortcut(action[2]);
  if(!item)return '';
  const items=layout.items.filter(id=>id!==item);
  if(!['hide','remove'].includes(action[1])){
   if(action[3]==='first')items.unshift(item);else items.push(item);
  }
  if(!items.length)return 'Keep one shortcut, or discard the bar.';
  change({...layout,items});return 'Updated the bar. Try it before you keep it.';
 }
 function show(request){
  stopGuide?.();
  root.classList.add('pointing');
  stopGuide=spotlight(request,()=>{stopGuide=null;root.classList.remove('pointing')});
  if(!stopGuide)root.classList.remove('pointing');
 }
 apply(saved);
 return {preview,offer,reply,cancel,stop:()=>stopGuide?.()};
}
