const $=id=>document.getElementById(id);

export function showDressing(doc,stage){
 const enabled=!!stage?.supports_dressing;
 $('dressingPanel').hidden=!enabled;
 if(!enabled)return;
 const value=doc.stage_dressing;
 $('dressingDensity').value=value?.density??'off';
 $('dressingOptions').hidden=!value;
 $('dressingTape').checked=value?.tape??true;
 $('dressingOfficials').checked=value?.officials??true;
 $('dressingNote').textContent=value
  ?'Build adds spectators and crowd sounds where the road allows.'
  :'Choose Automatic to add spectators, rally tape and officials when you build.';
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
