import {checkFeature,checkResult,sample} from './feature_contract.js';
import {guidanceFor} from './wizard_brief.js';
import {drawEdit,previewEdit,unchanged} from './wizard_paint.js';
import {library,toolApi,exportTool,importTool} from './wizard_library.js';

const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function fingerprint(feature){
 const bytes=new TextEncoder().encode(JSON.stringify(feature));
 const hash=await crypto.subtle.digest('SHA-256',bytes);
 return [...new Uint8Array(hash)].map(x=>x.toString(16).padStart(2,'0')).join('');
}

// Only plain text, fixed elements and trusted event handlers reach the editor.
function render(item,act){
 if(typeof item==='string')return document.createTextNode(item);
 const {tag,props:p,children}=item;
 const el=document.createElement(tag==='row'?'div':tag==='plot'?'canvas':tag);
 if(tag==='plot'){
  const a=p.points,low=Math.min(...a),span=Math.max(...a)-low||1;
  el.width=600;el.height=132;
  const c=el.getContext('2d');
  c.beginPath();a.forEach((n,i)=>c.lineTo(i*600/Math.max(1,a.length-1),123-114*(n-low)/span));
  c.strokeStyle='#ffca56';c.lineWidth=4;c.stroke();return el;
 }
 if(tag==='row')el.className='featureRow';
 if(tag==='input'){
  el.type=p.range?'range':'number';
  for(const k of ['min','max','step','value'])el[k]=p[k];
  el.setAttribute('aria-label',p.id);
  el.onchange=()=>{if(el.checkValidity()&&Number.isFinite(el.valueAsNumber))act({id:p.id,value:el.valueAsNumber})};
  return el;
 }
 if(tag==='button'){
  el.dataset.action=p.id;el.type='button';el.onclick=()=>act({id:p.id,value:null});
 }
 el.append(...children.map(child=>render(child,act)));
 return el;
}

// Personal tools belong to the map toolbar and the inspector. Their lifetime
// is independent of the chat window. Only an explicit Apply commits a plan.
export function wizard(editor,engine){
 const picker=document.createElement('select');
 picker.id='personalTool';picker.setAttribute('aria-label','Personal tool');
 document.querySelector('.viewport .tools').append(picker);
 const panel=document.createElement('section');
 panel.id='personalInspector';panel.hidden=true;
 panel.innerHTML=`<div><strong id="featureName"></strong><button id="featureClose" aria-label="Close tool">×</button></div>
 <div id="featureOutput"></div><p id="featureStatus" role="status"></p>
 <div id="featurePainting" hidden><p id="featureSummary"></p>
 <button id="featureApply">Apply</button> <button id="featureDiscard">Discard</button></div>`;
 const inspector=document.querySelector('.inspector');
 inspector.prepend(panel);
 const get=name=>document.getElementById('feature'+name);
 const output=get('Output'),note=text=>get('Status').textContent=text;
 let worker,timeout,timer,survey,road,station,paintCount,painting,lastSerial,lastAsset;
 let current=null,marks=[],ready=false,running=false;
 const history=[],future=[];
 let shelf,rows=[];
 try{shelf=library(localStorage);rows=shelf.list()}catch{shelf=null}
 function refreshPicker(){
  rows=shelf?.list()||[];
  picker.replaceChildren(new Option('Personal tools',''));
  if(current&&!current.entry)picker.add(new Option(current.feature.title,'preview'));
  for(const row of rows){
   if(row.enabled&&row.api===toolApi)picker.add(new Option(row.feature.title+(row.shortcut?' · Alt+'+row.shortcut:''),'saved:'+row.id));
  }
  picker.hidden=picker.length===1;
  picker.value=current?.entry?'saved:'+current.entry.id:current?'preview':'';
  picker.title=current?.feature.title||'Open a saved tool';
 }
 function openSaved(entry){
  select({feature:entry.feature,state:{...entry.settings},entry,goal:entry.goal});
 }
 picker.onchange=()=>{
  if(!picker.value)select(null);
  else if(picker.value.startsWith('saved:'))openSaved(rows.find(r=>r.id===picker.value.slice(6)));
 };
 get('Close').onclick=()=>select(null);
 refreshPicker();
 function discard(){
  painting=null;get('Painting').hidden=true;
 }
 get('Discard').onclick=()=>{discard();editor.redraw();note('Preview discarded.')};
 get('Apply').onclick=()=>{
  if(!painting||running||!ready)return;
  const plan=painting;
  discard();
  try{
   editor.commitPainting(plan);
   run();
   note('Applied. Use Undo to revert or save your draft to keep it.');
  }catch(error){note(error.message);editor.redraw()}
 };
 function reviewPainting(edit,event,context){
  try{
   if(!editor.paintingContext)throw Error('Open the desktop editor to preview painting changes.');
   if(context.blocked)throw Error('Switch to Plan, show painted objects and finish other edits before previewing.');
   if(!unchanged(context,editor.paintingContext()))throw Error('The painting changed. Preview again.');
   if(editor.trials?.active)throw Error('Apply or revert the Wizard experiment first.');
   painting=previewEdit(context,edit,event);
   const {kind,points,skipped}=painting;
   const verb=kind==='place'?'Add':'Remove';
   const label=verb+' '+points.length+' × '+context.asset.name;
   get('Summary').textContent=label+' on '+context.survey.stage.name+'. '+(kind==='place'?'Green +':'Red ×')+' in Plan.'+
    (skipped?' Skipped '+skipped+' unavailable or protected spots.':'');
   get('Apply').textContent='Apply · '+verb+' '+points.length;
   get('Painting').hidden=false;
   get('Painting').scrollIntoView({block:'nearest'});
   note('');
  }catch(error){note(error.message);get('Status').scrollIntoView({block:'nearest'})}
 }
 function settings(){
  return Object.fromEntries([...output.querySelectorAll('input')].flatMap(input=>{
   const key=input.getAttribute('aria-label'),value=input.valueAsNumber;
   return current?.state?.[key]===value?[[key,value]]:[];
  }));
 }
 function stop(){
  discard();clearTimeout(timeout);clearTimeout(timer);
  worker?.terminate();worker=null;running=false;
 }
 function fail(message){
  stop();ready=false;marks=[];output.inert=true;
  note(message);editor.redraw();
 }
 function run(event=null){
  if(!current||running)return;
  const clear=!!painting;
  stop();
  const here=editor.read();
  if(!here.survey)return fail('Open a road to try this feature.');
  try{
   if(survey!==here.survey){
    survey=here.survey;road=sample(survey);
    for(const version of [...history,current,...future])version.state={...version.entry?.settings};
   }
   const context=editor.paintingContext?.();
   lastSerial=context?.serial;lastAsset=context?.asset;
   station=here.station;
   const placements=editor.placements();
   paintCount=placements.length;
   const objects=placements.slice(-500).map(({x,y,angle,scale,asset,id})=>({
    x,y,angle,scale,selectedAsset:!!context&&asset===context.asset?.path&&typeof id==='string'&&!id.startsWith('event-')
   }));
   const input={road,station,objects,painted:paintCount,length:survey.stage.length,state:current.state,event};
   const url=URL.createObjectURL(new Blob([engine.worker],{type:'text/javascript'}));
   try{worker=new Worker(url)}finally{URL.revokeObjectURL(url)}
   const instance=worker;
   running=true;output.inert=true;ready=false;note('');
   if(clear)editor.redraw();
   timeout=setTimeout(()=>fail('This feature took too long. Try a simpler revision.'),3000);
   worker.onerror=e=>{e.preventDefault();if(worker===instance)fail('Unable to run the preview.')};
   worker.onmessage=({data})=>{
    if(worker!==instance)return;
    stop();
    if(survey!==editor.read().survey||station!==editor.read().station||
       lastSerial!==editor.paintingContext()?.serial||lastAsset!==editor.paintingContext()?.asset)return run();
    try{
     if(data.error)throw Error();
     const result=checkResult(data.panel,input.length,event);
     const scroll=output.scrollTop;
     output.replaceChildren(render(result.view,run));
     const heading=output.querySelector(':scope > div > strong:first-child');
     if(heading?.textContent.toLowerCase()===current.feature.title.toLowerCase())heading.remove();
     output.scrollTop=scroll;
     current.state=result.state;
     marks=result.marks.map(p=>({label:p.label,point:survey.at(p.m)}));
     ready=true;output.inert=false;
     if(result.edit)reviewPainting(result.edit,event,context);
     if(event&&event.value===null&&result.jump!=null)editor.jump(result.jump);
     editor.redraw();
    }catch(error){fail('This tool couldn’t run here. Ask me to repair it.')}
   };
   worker.postMessage({feature:current.feature,input});
  }catch(error){fail('This tool couldn’t run here. Ask me to repair it.')}
 }
 function select(next,restore=false){
  stop();marks=[];ready=false;
  if(!restore){
   future.length=0;
   if(current&&next)history.push(current);
   if(history.length>20)history.shift();
   if(!next)history.length=0;
  }
  current=next;
  panel.hidden=!next;output.replaceChildren();note('');
  get('Name').textContent=next?.feature.title||'';
  refreshPicker();
  if(next)inspector.scrollTop=0;
  editor.redraw();run();
 }
 async function settled(target){
  while(running&&current===target)await sleep(25);
  if(current!==target)throw Error('The active tool changed. Try again with the tool you want open.');
  if(!ready)throw Error(get('Status').textContent||'Open the tool again to try it.');
 }
 async function preview(){
  if(!current)return 'Open a tool first.';
  await settled(current);
  const action=output.querySelector('button[data-action="preview"]');
  if(!action)return 'Use the controls in the inspector to try this tool.';
  action.click();await settled(current);
  if(!painting)return get('Status').textContent||'Check the inspector for the result.';
  return 'I marked '+painting.points.length+' × '+painting.ctx.asset.name+' for '+(painting.kind==='place'?'placement':'removal')+' in Plan. Say “apply” or “discard”.';
 }
 async function adjust(text,explicit){
  const match=text.match(/^(?:(?:please )?(?:make|set|change|use|adjust) )?(?:the )?([a-z _-]+?)(?: to| at| of)?\s+(-?\d+(?:\.\d+)?)\s*(?:m|metres?|meters?|degrees?|°)?$/i);
  if(!current||!match&&!explicit)return;
  const name=explicit?.id??match[1].toLowerCase().replace(/ /g,'');
  await settled(current);
  const aliases={slopelimit:'limit',maxslope:'slope',pairs:'count',fromedge:'gap',that:current.last,it:current.last};
  const control=[...output.querySelectorAll('input')].find(input=>{
   if(explicit)return input.getAttribute('aria-label')===name;
   const id=input.getAttribute('aria-label').toLowerCase();
   return id===name||id===aliases[name]||name==='slopelimit'&&id==='slope';
  });
  if(!control)return;
  const value=Number(explicit?.value??match[2]),old=control.value;
  control.value=value;
  if(!control.checkValidity()||control.valueAsNumber!==value){
   control.value=old;
   return 'Choose a value between '+control.min+' and '+control.max+' in steps of '+control.step+'.';
  }
  current.last=control.getAttribute('aria-label').toLowerCase();
  control.dispatchEvent(new Event('change'));
  await settled(current);
  return output.querySelector('[data-action="preview"]')?preview():'Updated '+name+' in the inspector.';
 }
 async function openExample(title,text=''){
  const feature=engine.gallery.find(item=>item.title===title);
  if(!feature)return 'That tool isn’t available in this build.';
  const entry=rows.find(r=>r.enabled&&r.api===toolApi&&shelf.same(r.feature,feature));
  if(entry)openSaved(entry);else select({feature:checkFeature(feature),state:{}});
  await settled(current);
  const distance=text.match(/(?:every|spacing(?: of)?)\s*(\d+(?:\.\d+)?)\s*(?:m|meters?|metres?)\b/i);
  const message=title==='Roadside Rows'&&distance?await adjust('spacing '+distance[1]):
   output.querySelector('[data-action="preview"]')?await preview():
   title==='Corner Scout'||title==='Slope Changes'?
    (marks.length?'I marked '+marks.length+' locations on the map. Use Jump in the inspector to visit each one.':'I found no matching locations on this road.'):
    'Check the inspector for the result.';
  return title+' is on your toolbar. '+message+(entry?'':' Say “keep it” to use it again.');
 }
 async function keep(){
  if(!shelf)throw Error('I can’t read your saved tools. Your existing tools are untouched.');
  if(!current)return 'Try a working tool first.';
  await settled(current);
  if(current.entry)shelf.change(current.entry,'settings',settings());
  else shelf.keep(current.feature,current.goal,current.replace,settings());
  current.entry=shelf.list().find(r=>!r.broken&&shelf.same(r.feature,current.feature));
  if(!current.entry.enabled){shelf.change(current.entry,'toggle');current.entry.enabled=true}
  refreshPicker();
  return current.feature.title+' and its settings are saved on this device. Open it from the map toolbar on any stage.';
 }
 function restore(from,to){
  if(!from.length)return 'There’s no other tool version to switch to.';
  to.push(current);select(from.pop(),true);
  return 'I opened '+current.feature.title+'.';
 }
 async function build(text,target=current,progress=()=>{}){
  const start=Date.now(),original=current,stage=editor.read().survey;
  const result=await editor.request('createTool',{text,parent:null,previous:target?.feature||null});
  if(result.guide)return guide(result.guide);
  if(!result.id)throw Error('I couldn’t start this tool. Please try again.');
  while(Date.now()-start<275000){
   await sleep(1100);
   const data=await editor.request('result',{id:result.id});
   if(data.pending){
    if(data.retry)progress('The first version didn’t pass. I’m checking a revised version…');
    continue;
   }
   const feature=checkFeature(data.feature);
   if(await fingerprint(feature)!==data.digest)throw Error('I couldn’t verify this tool. Try again.');
   if(stage!==editor.read().survey)throw Error('You changed stages while I was building. I left this stage alone.');
   if(original!==current)throw Error('The active tool changed. I left it open.');
   select({feature,state:{},goal:text,replace:target?.entry||target?.replace});
   await settled(current);
   return feature.title+' is on the map toolbar. Try it in the inspector. Tell me what to change or say “keep it” to save '+(current.replace?'this revision over the previous version.':'it on this device.');
  }
  throw Error('This took too long. Try a smaller change.');
 }
 function guide(key){
  if(key==='example'||key==='slopes')return openExample(key==='example'?'Corner Scout':'Slope Changes');
  return guidanceFor(key,editor)?.[1]||'What should change on this road?';
 }
 async function manage(text,confirm){
  if(/^(?:list|show|what are)(?: me)? (?:all )?(?:my |saved |my saved )?tools$/.test(text)){
   if(!shelf)return 'I can’t read your saved tools on this device.';
   return rows.map(r=>r.broken?'Unreadable tool':r.feature.title+(r.api!==toolApi?' (needs repair)':!r.enabled?' (disabled)':'')+(r.shortcut?' · Alt+'+r.shortcut:'')).join('\n')||'You haven’t saved any tools yet. Try “find sharp bends”.';
  }
  if(/^(?:close|dismiss|discard) (?:the |this )?tool$/.test(text)){
   select(null);return 'I closed the tool.';
  }
  if(/^(?:share|export) (?:the |this |my )?tool$/.test(text)&&current){
   const a=document.createElement('a');
   a.download='Contour tool.json';a.href=URL.createObjectURL(new Blob([exportTool(current.feature)],{type:'application/json'}));
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
   return 'I prepared a tool file to share. Your stage and painting stay here.';
  }
  if(/^(?:import|load|open) (?:a |a shared |shared )?tool(?: file)?$/.test(text)){
   const input=document.createElement('input');input.type='file';input.accept='.json';
   const file=await new Promise(resolve=>{
    input.oncancel=()=>resolve(null);input.onchange=()=>resolve(input.files[0]);input.click();
   });
   if(!file)return 'Nothing imported.';
   let feature;
   try{if(file.size>65536)throw Error();feature=importTool(await file.text())}
   catch{return 'I couldn’t read that tool. Choose a compatible Contour tool file.'}
   return confirm('Try “'+feature.title+'”? It can inspect local samples, mark the map, move the view and suggest scenery. Only you can apply edits.',async()=>{
    select({feature,state:{}});await settled(current);return 'It’s in the inspector. Say “keep it” to save it.';
   });
  }
  const command=text.match(/^(open|use|enable|disable|remove|delete|repair|revert|restore) (.+)$/);
  const binding=text.match(/^(?:assign|set|use|bind)?\s*(?:shortcut )?alt\s*\+?\s*([1-9])$/);
  const clear=/^(?:clear|remove) (?:the )?shortcut$/.test(text);
  const matches=command?rows.filter(r=>!r.broken&&r.feature.title.toLowerCase()===command[2]):[];
  if(matches.length>1)return 'Multiple tools have that name. Select one on the toolbar and refer to “this tool”.';
  const named=matches[0];
  const entry=named||current?.entry;
  if(!(named||binding||clear||command&&/^(?:(?:the|this|my) )?(?:tool|previous version|it)$/.test(command[2])))return;
  if(!entry)return 'Open a saved tool first.';
  const name=entry.feature.title,action=command?.[1];
  if(binding||clear){
   shelf.change(entry,'shortcut',binding?.[1]||'');refreshPicker();
   return clear?'Shortcut removed.':'Alt+'+binding[1]+' opens '+name+'.';
  }
  if(action==='repair')return confirm('Send this tool to the host and OpenAI for repair? Your road stays here.',()=>build(('Restore this tool on the current version of Contour. '+entry.goal).slice(0,2000),{feature:entry.feature,entry}));
  if(action==='delete'||action==='remove')return confirm('Remove '+name+' and its saved versions from this device?',()=>{
   shelf.change(entry,'remove');if(current?.entry?.id===entry.id)select(null);else refreshPicker();return 'Removed '+name+'.';
  });
  if(action==='restore'||action==='revert'){
   if(!entry.history.length)return 'There’s no earlier saved version.';
   return confirm('Replace '+name+' with the previous saved version?',()=>{
    shelf.change(entry,'revert');if(current?.entry?.id===entry.id)select(null);else refreshPicker();return 'Restored the previous version.';
   });
  }
  if(entry.api!==toolApi)return 'This version needs an update. Say “repair '+name+'” to try a repair.';
  if(action==='enable'||action==='disable'){
   if(entry.enabled!==(action==='enable'))shelf.change(entry,'toggle');
   if(current?.entry?.id===entry.id)select(null);else refreshPicker();
   return name+' is '+action+'d.';
  }
  if(!entry.enabled)return 'Say “enable '+name+'” first.';
  openSaved(entry);await settled(current);return 'I opened '+name+' in the inspector.';
 }
 return {
  get current(){return current},get pending(){return !!painting},
  shortcut(digit){
   const entry=shelf?.shortcut(digit);
   if(!entry||current&&!current.entry)return false;
   openSaved(entry);return true;
  },
  describe(){
   if(!current)return null;
   const controls=ready?[...output.querySelectorAll('input')].map(el=>({
    id:el.getAttribute('aria-label')
   })):[];
   return {title:current.feature.title,saved:!!current.entry,preview:!!painting,controls};
  },
  adjust,preview,openExample,manage,keep,build,guide,
  undo:()=>restore(history,future),redo:()=>restore(future,history),
  discard(){if(painting){discard();editor.redraw();return 'I discarded the painting preview.'}select(null);return 'I closed the tool.'},
  apply(){
   if(!painting||running||!ready)return 'Preview the painting change first.';
   get('Apply').click();return get('Status').textContent||'Applied. You can undo this. Save the draft manually to keep it.';
  },
  refresh(){
   if(!current||running)return;
   const here=editor.read();
   if(!here.survey)return;
   if(here.survey!==survey){clearTimeout(timer);run();return}
   const context=editor.paintingContext?.();
   if(painting&&!unchanged(painting.ctx,context)){
    discard();note('The painting or view changed. Preview again.');
   }
   if(ready&&(here.station!==station||context?.serial!==lastSerial||context?.asset!==lastAsset||editor.placements().length!==paintCount)){
    clearTimeout(timer);timer=setTimeout(()=>run(),90);
   }
  },
  draw(view){
   if(!current||survey!==view.survey||view.mode!=='plan')return;
   drawEdit(view,painting);
   if(!marks.length)return;
   const c=view.ctx;
   c.save();c.setTransform(view.dpr,0,0,view.dpr,0,0);
   c.font='600 12px "Segoe UI"';c.textBaseline='middle';c.textAlign='left';
   const labels=[];
   for(const {point,label} of marks){
    const [x,y]=view.pixel(point[0],point[1]);
    if(x<0||x>view.w||y<0||y>view.h)continue;
    const w=25+c.measureText(label).width,left=Math.max(0,Math.min(x+7,view.w-w));
    const offset=[0,-25,25,-50,50,-75,75].find(d=>(d!==0||left>x+4)&&y+d>=11&&y+d<view.h-11&&
     labels.every(p=>Math.abs(y+d-p.y)>23||left>p.right||left+w<p.left));
    if(offset!=null){
     const v=y+offset;
     labels.push({left,right:left+w,y:v});
     c.strokeStyle='#194636';c.lineWidth=1.5;c.beginPath();c.moveTo(x,y);c.lineTo(left+8,v);c.stroke();
     c.fillStyle='#194636';c.beginPath();c.roundRect(left,v-11,w,22,11);c.fill();
     c.fillStyle='#ffca54';c.fillText(label,left+10,v);
    }
    c.fillStyle='#ffca54';c.beginPath();c.arc(x,y,4,0,Math.PI*2);c.fill();
   }
   c.restore();
  }
 };
}
