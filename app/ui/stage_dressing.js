const $=id=>document.getElementById(id);

export function showDressing(doc,stage){
 const enabled=!!stage?.supports_dressing;
 $('dressingPanel').hidden=!enabled;
 if(!enabled)return;
 const value=doc.stage_dressing;
 $('dressingDensity').value=value?.density??'off';
 $('dressingOptions').hidden=!value;
 $('dressingPreview').hidden=!value;
 $('dressingTape').checked=value?.tape??true;
 $('dressingOfficials').checked=value?.officials??true;
 $('dressingNote').textContent=value
  ?'Preview spectators and trackside details where the road allows.'
  :'Choose Automatic to add spectators, rally tape and officials when you build.';
}

export function dressingPreview(current,request,display){
 const toggle=$('showDressing'),refresh=$('refreshDressing'),status=$('dressingStatus');
 let draft,settings,version,layout,pending=false,problem='';
 function render(){
  const visible=toggle.checked;
  refresh.hidden=!visible||pending;
  status.hidden=!visible;
  status.setAttribute('aria-busy',String(pending));
  $('dressingLegend').hidden=!visible||!layout;
  if(!visible)return;
  if(pending)status.textContent='Checking the layout… You can keep painting.';
  else if(problem)status.textContent=problem;
  else if(version!==current().serial)status.textContent='Showing the earlier layout. Refresh to check your edits.';
  else if(layout){
   const course=layout.course||[],signs=course.filter(o=>o.placement.asset.includes('/Signs/')).length;
   const counts=[[layout.people.length,'spectators'],[layout.runners.length,'reactions'],
    [layout.tape.length,'tape spans'],[layout.extra_marshals,'extra marshals'],[layout.signs.length+signs,'signs']];
   const source=layout.source==='installed'?'Installed layout':'Planned layout';
   if(course.length){
    const gates=course.filter(o=>o.placement.id.endsWith('-gantry')).length;
    counts.unshift([gates,gates===1?'gantry':'gantries']);
   }
   status.textContent=source+' · '+counts.map(([n,label])=>n.toLocaleString()+' '+label).join(' · ');
  }
 }
 function sync(){
  const {doc,stage}=current();
  const value=stage?.supports_dressing&&doc?.stage_dressing;
  if(doc!==draft||value!==settings){
   draft=doc;settings=value;layout=null;problem='';
   toggle.checked=false;
   display(null);
  }
  render();
 }
 async function load(){
  const {doc,serial}=current();
  if(!toggle.checked||!doc||!settings||pending)return;
  const options=settings;
  pending=true;problem='';render();
  try{
   const result=await request({...doc,added:doc.added.slice(),removed:doc.removed.slice()});
   if(doc!==draft||options!==settings)return;
   layout=result;version=serial;
   if(toggle.checked)display(layout);
  }catch(error){
   if(doc===draft&&options===settings){
    layout=null;display(null);
    problem=error.message||'Could not preview stage dressing. Try again.';
   }
  }finally{
   pending=false;render();
   if(toggle.checked&&(doc!==draft||options!==settings))load();
  }
 }
 toggle.onchange=()=>{
  if(toggle.checked&&(!layout||version!==current().serial))return load();
  display(toggle.checked?layout:null);
  render();
 };
 refresh.onclick=load;
 return sync;
}

export function bindDressing(current,edit){
 const change=()=>{
  const {doc,stage,loading}=current();
  if(!doc||loading||!stage?.supports_dressing)return;
  const density=$('dressingDensity').value;
  edit(density==='off'?null:{density,tape:$('dressingTape').checked,officials:$('dressingOfficials').checked});
  showDressing(doc,stage);
 };
 for(const id of ['dressingDensity','dressingTape','dressingOfficials'])$(id).onchange=change;
}
