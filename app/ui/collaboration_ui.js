const $=id=>document.getElementById(id);
export class CollaborationUI {
 constructor({rpc,current,save,refresh,open,note}){
  Object.assign(this,{rpc,current,save,refresh,open,note,bundle:null,choices:{},target:null,source:null});
  $('collaborate').onclick=()=>{$('collabNotice').textContent='Choose a target draft and a source draft from the same track.';$('collabDialog').showModal();};
  $('chooseTarget').onclick=()=>$('targetFile').click();
  $('chooseSource').onclick=()=>$('sourceFile').click();
  $('targetFile').onchange=e=>this.selectDraft('target',e.target.files[0]).catch(error=>this.fail(error));
  $('sourceFile').onchange=e=>this.selectDraft('source',e.target.files[0]).catch(error=>this.fail(error));
  $('shareProject').onclick=()=>this.export().catch(e=>this.fail(e));
  $('chooseShared').onclick=()=>$('sharedFile').click();
  $('sharedFile').onchange=e=>this.read(e.target.files[0]).catch(e=>this.fail(e));
  $('openShared').onclick=()=>this.openTrack().catch(e=>this.fail(e));
  $('combineShared').onclick=()=>this.apply().catch(e=>this.fail(e));
 }
 fail(e){$('collabNotice').textContent=e.message;this.note(e.message);}
 async selectDraft(which,file){
  if(!file)return;
  if(file.size>64*1024*1024)throw Error('Choose a draft smaller than 64 MiB.');
  const bundle=JSON.parse(await file.text());
  if(bundle.format!=='contour-collaboration/1')throw Error('Choose a Contour .contour.json draft file. Export one from Share & Combine.');
  await this.rpc('collaboration.inspect',{bundle});
  this[which]=bundle;$(which+'Name').textContent=file.name;
  $('combineShared').disabled=true;$('mergeConflicts').replaceChildren();
  if(!this.target||!this.source){$('collabNotice').textContent='Choose the other draft file to review the blend.';return;}
  if(this.target.baseline.stage!==this.source.baseline.stage||this.target.baseline.revision!==this.source.baseline.revision)
   throw Error('These drafts are from different tracks. Choose files exported from the same original track.');
  if(JSON.stringify(this.target.base)!==JSON.stringify(this.source.base))
   throw Error('These drafts have different starting paintings. Choose drafts based on the same track.');
  await this.open(this.target,this.target.baseline.stage,'collaboration.target');
  this.bundle=this.source;this.choices={};this.info=await this.rpc('collaboration.inspect',{bundle:this.source});
  await this.review();
 }
 async export(){
  const {doc}=this.current();if(!doc)throw Error('Create or open a track first.');
  const bundle=await this.rpc('collaboration.export',{project:structuredClone(doc),author:$('contributorName').value});
  const url=URL.createObjectURL(new Blob([JSON.stringify(bundle)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download=doc.stage+'-'+bundle.id.slice(0,10)+'.contour.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  $('collabNotice').textContent='Draft file exported with its road and terrain. Your painting is not automatically saved.';
 }
 async read(file){
  if(!file)return;if(file.size>64*1024*1024)throw Error('Select a shared project smaller than 64 MiB.');
  this.bundle=null;$('combineShared').disabled=true;$('openShared').hidden=true;$('mergeConflicts').replaceChildren();
  const bundle=JSON.parse(await file.text()),info=await this.rpc('collaboration.inspect',{bundle});
  this.bundle=bundle;this.choices={};this.info=info;
  $('collabNotice').textContent=info.name+' · '+info.painted.toLocaleString()+' painted items'+(info.author?' · '+info.author:'');
  if(!info.existing||info.needs_join){$('openShared').hidden=false;return;}
  if(this.current().doc?.stage!==info.stage){$('openShared').hidden=false;return;}
  await this.review();
 }
 async openTrack(){
  if(!this.bundle)return;
  await this.open(this.bundle,this.info.stage);
  $('openShared').hidden=true;await this.review();
 }
 async review(){
  const {doc}=this.current();
  if(!doc||doc.stage!==this.info.stage)throw Error('Open the matching shared track first.');
  const result=await this.rpc('collaboration.preview',{bundle:this.bundle,project:structuredClone(doc),choices:this.choices});
  const text=result.already_imported?'This source was already blended.':
   'Target: '+doc.added.length.toLocaleString()+' · Source: '+this.bundle.project.added.length.toLocaleString()+' · After blend: '+result.project.added.length.toLocaleString()+'.';
  $('collabNotice').textContent=text+(result.overlaps?' '+result.overlaps+' same-asset placements nearly overlap; review their positions after combining.':'');
  const fragment=document.createDocumentFragment();
  for(const conflict of result.conflicts){
   const row=document.createElement('label');row.className='merge-conflict';
   const label=document.createElement('span');
   const describe=value=>value===null?'deleted / default':typeof value==='object'?(value.asset?.split('/').at(-1)||'scenery')+' at '+Number(value.x||0).toFixed(1)+', '+Number(value.y||0).toFixed(1)+' m':String(value);
   label.textContent=(conflict.id.startsWith('setting:')?'Track setting · ':'Scenery edit · ')+'Target: '+describe(conflict.mine)+' · Source: '+describe(conflict.incoming);
   const select=document.createElement('select');
   for(const [value,text] of [['','Choose a version'],['mine','Keep target'],['incoming','Use source']])select.add(new Option(text,value));
   select.onchange=async()=>{if(select.value)this.choices[conflict.id]=select.value;await this.review().catch(e=>this.fail(e));};row.append(label,select);fragment.append(row);
  }
  $('mergeConflicts').replaceChildren(fragment);
  $('combineShared').disabled=result.already_imported||result.conflicts.length>0;
 }
 async apply(){
  if(!this.bundle)return;
  $('combineShared').disabled=true;
  await this.save();
  const {revision}=this.current();
  const result=await this.rpc('collaboration.apply',{bundle:this.bundle,expected_revision:revision,choices:this.choices});
  await this.refresh(this.info.stage);
  $('collabNotice').textContent=result.already_imported?'This source was already blended.':'Drafts blended and saved. The previous target is in Drafts as a recovery checkpoint. Export this result or blend another source when ready.';
  this.note($('collabNotice').textContent);
 }
}
