const $=id=>document.getElementById(id);
function trialInputs(preset,pavement){
 if(pavement||preset==='imperial_360'||!$('wildshift').checked)return {};
 const input=$('wildshiftSeed');
 if(!input.checkValidity())throw Error('Enter a whole Wildshift seed from 0 to 2147483647.');
 const seed=input.value===''?crypto.getRandomValues(new Uint32Array(1))[0]>>>1:Number(input.value);
 let history=[];
 try{
  const saved=JSON.parse(localStorage.getItem('wildshift-v1-'+preset)||'[]');
  if(Array.isArray(saved))history=saved.filter(s=>typeof s==='string'&&s.length<=8192&&/^[0-8]+$/.test(s)).slice(-20);
 }catch{}
 return {wildshift_seed:seed,wildshift_history:history};
}

function rememberTrial(report,preset,inputs){
 if(!report)return '';
 let warning='';
 try{
  const history=[...inputs.wildshift_history,report.sequence].slice(-20);
  localStorage.setItem('wildshift-v1-'+preset,JSON.stringify(history));
 }catch{warning=' History unavailable.';}
 const message='Wildshift trial · seed '+report.seed+' · '+report.compared+' earlier fills · '+
  report.repeats_m.length+' repeated views · '+report.cues_m.length+' possible cues.'+warning+
  ' Uncheck Wildshift and regenerate for original planting.';
 $('wildshiftNote').textContent=message;
 return message+' ';
}

const isLegacyFill=id=>/^elatia-ground-\d+$|^refill-elatia-ground-\d+-\d+$/.test(id);
export const isGreeceFill=id=>id.startsWith('greece-soft-fill-');

const generated=id=>isGreeceFill(id)||id.startsWith('welsh-forest-');
export function checkDraftSurface(stage,doc){
 if(stage?.forest_pavement_available===false&&doc?.pavement)
  throw Error('This draft uses a preview road surface. Open it in a compatible preview build. Your draft is unchanged.');
}

export function setBackground(doc,preset,pavement=false){
 const wasForest=doc.far_away?.preset==='forest_360';
 if(pavement&&preset==='forest_360'){
  doc.pavement=true;
  doc.road_texture_width_m=0;
 }else{
  if(doc.pavement)doc.road_texture_width_m=1.2;
  delete doc.pavement;
  if(preset==='forest_360' && doc.road_texture_width_m===5.5)doc.road_texture_width_m=1.2;
  if(preset!=='forest_360' && wasForest && doc.road_texture_width_m===1.2)doc.road_texture_width_m=5.5;
 }
 doc.far_away=preset?{preset}:null;
}

// A fresh route already has a skyline. Check the painting as well, only
// when beginning a build, never on each frame while editing a large fill.
export function ecosystemWarning(doc){
 const preset=doc.far_away?.preset;
 const forest=doc.added.some(p=>p.id.startsWith('welsh-forest-'));
 const dry=doc.added.some(p=>isGreeceFill(p.id)||isLegacyFill(p.id));
 if(!forest&&!dry)return doc.added.length
  ?'This draft uses manual scenery without a foliage fill.'
  :'This road has no painted scenery. A background alone leaves the verges bare.';
 if(!preset)return 'The foliage stops at the survey edge without a 360° background.';
 if(forest&&dry||forest!==(preset==='forest_360'))return 'The foliage and background use different ecosystems.';
 if(forest&&doc.added.some(p=>p.id.startsWith('welsh-forest-')&&
    (!!doc.pavement!==(p.id.includes('-munster-')||p.id.startsWith('welsh-forest-v2-outcrop-')))))
  return 'The woodland belongs to a different road surface. Choose a matching forest ecosystem to refresh it.';
 const other=preset==='imperial_360'?'s':'i';
 if(dry&&doc.added.some(p=>p.id.startsWith('greece-soft-fill-v2-'+other+'-')))
  return 'The plants still use the edge treatment for another desert background.';
 return '';
}

const ecosystems={forest:'forest_360',pavement:'forest_360',desert:'elatia_360',imperial:'imperial_360'};

function fillSettings(doc,forest,preset,pavement,sketch){
 // Keep the 5.5 m blank project and explicit verge edits. A first Desert
 // fill on a sketch has a continuous gravel mask out to the background.
 const starter=sketch&&(!doc.added.length||doc.far_away?.preset==='forest_360');
 if(forest)setBackground(doc,'forest_360',pavement);
 else {
  const background=preset||'elatia_360';
  if(doc.far_away?.preset!==background)setBackground(doc,background);
 }
 if(starter&&doc.far_away?.preset==='elatia_360'&&doc.road_texture_width_m===5.5)doc.road_texture_width_m=1.2;
}

export function applyGreeceFill(doc,placements,forest=false,preset=null,pavement=false,sketch=false){
 fillSettings(doc,forest,preset,pavement,sketch);
 doc.added=doc.added.filter(placement=>!generated(placement.id)).concat(placements);
}

export class GreeceFillUI {
 constructor({rpc,current,finishStroke,apply,note,onReady,sites,simple=()=>false}){
  Object.assign(this,{rpc,current,finishStroke,apply,note,onReady,sites,simple});
  this.dialog=$('greeceFillDialog');
  this.message=$('greeceFillProgress');
  this.cancelButton=$('cancelGreeceFill');
  $('greeceFill').onclick=()=>this.choose();
  this.cancelButton.onclick=()=>this.cancel();
  this.dialog.addEventListener('cancel',event=>{event.preventDefault();this.cancel();});
  this.chooser=$('ecosystemDialog');
  $('ecosystem').onclick=()=>this.choose();
  $('chooseForest').onclick=()=>this.start('forest');
  $('choosePavement').onclick=()=>this.start('pavement');
  $('chooseDesert').onclick=()=>this.start('desert');
  $('chooseImperial').onclick=()=>this.start('imperial');
  $('ecosystemManual').onclick=()=>{
   const resume=this.resume;
   this.chooser.close();
   if(resume)resume();
  };
  const toggle=$('wildshift');
  try{toggle.checked=localStorage.getItem('wildshift-enabled')!=='off';}catch{}
  toggle.onchange=()=>{
   $('wildshiftSeed').disabled=!toggle.checked;
   try{localStorage.setItem('wildshift-enabled',toggle.checked?'on':'off');}catch{}
  };
  $('wildshiftSeed').disabled=!toggle.checked;
  this.chooser.addEventListener('close',()=>{
   if(!this.chooser.open){this.resume=null;this.sites?.move(false);}
  });
 }
 configure(stage){
  this.sketch=stage.source?.kind==='contour-sketch/1';
  this.gravelOnly=stage.forest_pavement_available===false;
  $('choosePavement').hidden=this.gravelOnly;
  $('choosePavement').disabled=this.gravelOnly;
 }
 choose(warning='',resume=null){
  const {doc,testWindow,loading}=this.current();
  if(!doc?.stage.startsWith('lidar-')||testWindow||loading||this.job||this.chooser.open)return;
  this.finishStroke();
  this.resume=resume;
  $('ecosystemWarning').textContent=warning;
  $('ecosystemWarning').hidden=!warning;
  $('ecosystemManual').textContent=resume?'Build as is':this.simple()?'Back to stage':'Keep editing manually';
  this.sites?.move(true);
  this.chooser.showModal();
 }
 checkBuild(resume){
  const {doc,testWindow,loading}=this.current();
  if(!doc?.stage.startsWith('lidar-')||testWindow)return true;
  if(loading||this.job)return false;
  const warning=ecosystemWarning(doc);
  if(!warning)return true;
  // Allow deliberate manual builds. Mixed generated layers need a complete refill.
  const mismatch=doc.added.some(p=>generated(p.id)||isLegacyFill(p.id));
  this.choose(mismatch?warning+' Reapply one Autofill preset before building.':warning,mismatch?null:resume);
  return false;
 }
 render(){
  const {doc,loading,testWindow} = this.current();
  const available=doc?.stage.startsWith('lidar-')&&!testWindow;
  $('greeceFillPanel').hidden=!available;
  const busy=!available||loading||!!this.job;
  $('ecosystem').hidden=!available;
  $('ecosystem').disabled=busy;
  this.sites?.render(doc,busy);
  $('greeceFill').disabled=busy;
 }
 cancel(){
  if(this.job){
   this.job.cancelled=true;
   this.sites?.finish();
   this.release(this.job);
   this.note('Autofill cancelled.');
  }
  this.dialog.close();
 }
 release(job){
  if(job.id){
   this.rpc('greece_fill.close',{id:job.id}).catch(()=>{});
   job.id=null;
  }
 }
 async start(choice){
  const {loading,testWindow}=this.current();
  if(this.job||loading||testWindow||!Object.hasOwn(ecosystems,choice))return;
  const preset=ecosystems[choice];
  const pavement=choice==='pavement';
  if(pavement&&this.gravelOnly)return;
  const forest=preset==='forest_360';
  this.finishStroke();
  const {doc,serial}=this.current();
  if(!doc?.stage.startsWith('lidar-'))return;
  if(doc.added.some(placement=>isLegacyFill(placement.id))){
   const message='This draft already contains the original Greece Soft Fill. Open a fresh track to generate a new fill.';
   if(this.chooser.open){$('ecosystemWarning').textContent=message;$('ecosystemWarning').hidden=false;}
   this.note(message);
   return;
  }
  let landmarks,trial;
  try{trial=trialInputs(preset,pavement);landmarks=this.simple()?null:this.sites?.settings(forest);}
  catch(error){
   if(this.chooser.open){$('ecosystemWarning').textContent=error.message;$('ecosystemWarning').hidden=false;}
   this.note(error.message);return;
  }
  if(doc.added.some(placement=>generated(placement.id))){
   if(!confirm('Replace the current Autofill preset and generated scenery? You can undo this change.'))return;
  }
  const resume=this.chooser.open?this.resume:null;
  if(this.chooser.open)this.chooser.close();
  const job={id:null,cancelled:false};
  let completed=false,chosen=null;
  this.job=job;
  this.render();
  this.message.textContent='Preparing the survey…';
  this.cancelButton.textContent='Cancel';
  this.dialog.showModal();
  try{
   if(preset==='imperial_360'){
    this.message.textContent='Preparing Imperial dunes (390 MB on first use)…';
    await this.rpc('far_away.prepare_imperial',{});
    if(job.cancelled)return;
   }
   const hand=doc.added.filter(p=>!generated(p.id));
   const target={...doc};
   fillSettings(target,forest,preset,pavement,this.sketch);
   const inputs=landmarks?{landmarks,road_texture_width_m:target.road_texture_width_m,
     manual_items:hand.map(({asset,x,y,scale,radius})=>({asset,x,y,scale,radius}))}:
     {manual:hand.map(p=>[p.x,p.y])};
   let status=await this.rpc('greece_fill.start',{stage:doc.stage,revision:doc.revision,
    forest,...(pavement?{pavement,stage_dressing:doc.stage_dressing??null}:{}),
    imperial:preset==='imperial_360',...inputs,...trial});
   for(;;){
    job.id=status.id;
    while(status.status==='running'&&!job.cancelled){
     this.message.textContent=status.message||'Calculating the foliage layout…';
     await new Promise(resolve=>setTimeout(resolve,400));
     if(job.cancelled)return;
     status=await this.rpc('greece_fill.status',{id:job.id});
    }
    if(job.cancelled)return;
    if(status.status!=='ready')throw Error(status.message||'The foliage layout could not be generated.');
    if(status.stage!==doc.stage||status.revision!==doc.revision)throw Error('The foliage layout is for a different route.');
    if(!Number.isSafeInteger(status.total)||status.total<1)throw Error('No foliage could be placed on this survey.');
    if(!landmarks)break;
    const decision=await this.sites.review(status.summary?.landmarks,status.total,this.message);
    if(job.cancelled||decision.action==='cancel')return;
    const active=this.current();
    if(active.doc!==doc||active.serial!==serial||active.loading)throw Error('The painting changed while reviewing the fill.');
    if(decision.action==='apply'){chosen=decision.chosen;break;}
    this.message.textContent='Finding other sites on the same planting…';
    status=await this.rpc('greece_fill.remix',{id:job.id,landmarks:{...landmarks,seed:decision.seed},keep:decision.keep});
   }
   const placements=[];
   let offset=0;
   do{
    this.message.textContent=`Loading foliage ${placements.length.toLocaleString()} of ${status.total.toLocaleString()}…`;
    const page=await this.rpc('greece_fill.page',{id:job.id,offset});
    if(job.cancelled)return;
    if(page.total!==status.total||!page.placements?.length)throw Error('The foliage layout is incomplete.');
    for(const placement of page.placements){
     if(!(forest?placement.id.startsWith('welsh-forest-'):isGreeceFill(placement.id)))throw Error('The foliage layout has an invalid placement ID.');
     placements.push(placement);
    }
    offset=page.next_offset;
    if(offset!==null&&(offset!==placements.length||offset>=status.total))throw Error('The foliage layout is incomplete.');
   }while(offset!==null);
   if(placements.length!==status.total)throw Error('The foliage layout is incomplete.');
   const current=this.current();
   if(current.doc!==doc||current.serial!==serial||current.loading)throw Error('The painting changed while the fill was running.');
   const mismatch=ecosystemWarning({...target,added:placements});
   if(mismatch)throw Error(mismatch+' The painting is unchanged.');
   const narrower=this.sketch&&target.far_away?.preset==='elatia_360'&&
    target.road_texture_width_m===1.2&&doc.road_texture_width_m===5.5;
   this.apply(placements,forest,preset,pavement,this.sketch);
   completed=true;
   this.dialog.close();
   const skipped=status.summary?.rejected_cliff;
   const cliffs=skipped?` Skipped ${skipped.toLocaleString()} on steep ground.`:'';
   const fade=doc.far_away?.preset==='imperial_360'?' Foliage will fade into the dunes when you build.':'';
   const flags=status.summary?.screen?.windows?.filter(w=>w.review)||[];
   const review=flags.length?' Review '+flags.slice(0,3).map(w=>
    (w.from_m/1000).toFixed(2)+'–'+((w.from_m+300)/1000).toFixed(2)+' km '+(w.side>0?'right':'left')).join(', ')+
    (flags.length>3?' and '+(flags.length-3)+' more areas.':'.'):'';
   const count=status.summary?.landmarks?.sites.length;
   const gravel=narrower?' Extra gravel now extends 1.2 m per side. Adjust it in Road texture width.':'';
   const locations=count?' Visit landmarks to inspect '+count+' sites.':'';
   const reminder=rememberTrial(status.summary?.wildshift,preset,trial);
   this.note(`${reminder}${placements.length.toLocaleString()} ${pavement?'Forest Pavement':forest?'Forest Gravel':preset==='imperial_360'?'Imperial Dunes':'Desert Gravel v2'} scenery placements added.${gravel}${locations}${cliffs}${fade}${review} Save to keep the fill, or use Undo.`);
  }catch(error){
   if(!job.cancelled){this.message.textContent=error.message;this.cancelButton.textContent='Close';}
  }finally{
   this.release(job);
   this.job=null;
   this.render();
  }
  if(completed&&chosen)this.sites.accepted(chosen);
  else if(completed&&resume)resume();
  else if(completed)this.onReady?.();
 }
}
