const $=id=>document.getElementById(id);
const isLegacyFill=id=>/^elatia-ground-\d+$|^refill-elatia-ground-\d+-\d+$/.test(id);
export const isGreeceFill=id=>id.startsWith('greece-soft-fill-');

const generated=id=>isGreeceFill(id)||id.startsWith('welsh-forest-');
export function setBackground(doc,preset){
 const wasForest=doc.far_away?.preset==='forest_360';
 if(preset==='forest_360' && doc.road_texture_width_m===5.5)doc.road_texture_width_m=1.2;
 if(preset!=='forest_360' && wasForest && doc.road_texture_width_m===1.2)doc.road_texture_width_m=5.5;
 doc.far_away=preset?{preset}:null;
}

export function applyGreeceFill(doc,placements,forest=false){
 if(forest)setBackground(doc,'forest_360');
 else if(doc.far_away?.preset==='forest_360')setBackground(doc,'elatia_360');
 doc.added=doc.added.filter(placement=>!generated(placement.id)).concat(placements);
}

export class GreeceFillUI {
 constructor({rpc,current,finishStroke,apply,note}){
  Object.assign(this,{rpc,current,finishStroke,apply,note});
  this.dialog=$('greeceFillDialog');
  this.message=$('greeceFillProgress');
  this.cancelButton=$('cancelGreeceFill');
  this.fillType=$('autofillType');
  this.fillType.onchange=()=>this.render();
  $('greeceFill').onclick=()=>this.start();
  this.cancelButton.onclick=()=>this.cancel();
  this.dialog.addEventListener('cancel',event=>{event.preventDefault();this.cancel();});
 }
 render(){
  const {doc,loading,testWindow} = this.current();
  if(doc && this.openDocument!==doc){
   this.openDocument=doc;
   this.fillType.value=doc.far_away?.preset==='forest_360'?'forest':'greece';
  }
  const available=doc?.stage.startsWith('lidar-')&&!testWindow;
  $('greeceFillPanel').hidden=!available;
  const busy=!available||loading||!!this.job;
  this.fillType.disabled=busy;
  $('greeceFill').disabled=busy||!['greece','forest'].includes(this.fillType.value);
 }
 cancel(){
  if(this.job){
   this.job.cancelled=true;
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
 async start(){
  const {loading,testWindow}=this.current();
  if(this.job||loading||testWindow||!['greece','forest'].includes(this.fillType.value))return;
  const forest=this.fillType.value==='forest';
  this.finishStroke();
  const {doc,serial}=this.current();
  if(!doc?.stage.startsWith('lidar-'))return;
  if(doc.added.some(placement=>isLegacyFill(placement.id))){
   this.note('This draft already contains the original Greece Soft Fill. Open a fresh track to generate a new fill.');
   return;
  }
  if(doc.added.some(placement=>generated(placement.id))){
   if(!confirm('Replace the generated scenery? This keeps your hand-painted scenery.'))return;
  }else if(doc.added.length){
   if(!confirm('Add foliage alongside the existing painting? Some scenery may overlap.'))return;
  }
  const job={id:null,cancelled:false};
  this.job=job;
  this.render();
  this.message.textContent='Preparing the survey…';
  this.cancelButton.textContent='Cancel';
  this.dialog.showModal();
  try{
   const manual=doc.added.filter(p=>!generated(p.id)).map(p=>[p.x,p.y]);
   let status=await this.rpc('greece_fill.start',{stage:doc.stage,revision:doc.revision,
    forest,imperial:!forest&&doc.far_away?.preset==='imperial_360',manual});
   job.id=status.id;
   while(status.status==='running'&&!job.cancelled){
    this.message.textContent=status.message||'Calculating the foliage layout…';
    await new Promise(resolve=>setTimeout(resolve,500));
    if(job.cancelled)return;
    status=await this.rpc('greece_fill.status',{id:job.id});
   }
   if(job.cancelled)return;
   if(status.status!=='ready')throw Error(status.message||'The foliage layout could not be generated.');
   if(status.stage!==doc.stage||status.revision!==doc.revision)throw Error('The foliage layout is for a different route.');
   if(!Number.isSafeInteger(status.total)||status.total<1)throw Error('No foliage could be placed on this survey.');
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
   this.apply(placements,forest);
   this.dialog.close();
   const skipped=status.summary?.rejected_cliff;
   const cliffs=skipped?` Skipped ${skipped.toLocaleString()} on steep ground.`:'';
   const fade=doc.far_away?.preset==='imperial_360'?' Foliage will fade into the dunes when you build.':'';
   const flags=status.summary?.screen?.windows?.filter(w=>w.review)||[];
   const review=flags.length?' Review '+flags.slice(0,3).map(w=>
    (w.from_m/1000).toFixed(2)+'–'+((w.from_m+300)/1000).toFixed(2)+' km '+(w.side>0?'right':'left')).join(', ')+
    (flags.length>3?' and '+(flags.length-3)+' more areas.':'.'):'';
   this.note(`${placements.length.toLocaleString()} ${forest?'Welsh Forest':'Greece'} foliage placements added.${cliffs}${fade}${review} Save to keep the fill, or use Undo.`);
  }catch(error){
   if(!job.cancelled){this.message.textContent=error.message;this.cancelButton.textContent='Close';}
  }finally{
   this.release(job);
   this.job=null;
   this.render();
  }
 }
}
