const $=id=>document.getElementById(id);
export class CollaborationUI {
 constructor({rpc,current,save,refresh,open,note}){
  Object.assign(this,{rpc,current,save,refresh,open,note,bundle:null,choices:{}});
  $('collaborate').onclick=()=>{$('collabNotice').textContent='Share the track once. Teammates open that file, paint their part, and export their work back for review.';$('collabDialog').showModal();};
  $('shareProject').onclick=()=>this.export().catch(e=>this.fail(e));
  $('chooseShared').onclick=()=>$('sharedFile').click();
  $('sharedFile').onchange=e=>this.read(e.target.files[0]).catch(e=>this.fail(e));
  $('openShared').onclick=()=>this.openTrack().catch(e=>this.fail(e));
  $('combineShared').onclick=()=>this.apply().catch(e=>this.fail(e));
 }
 fail(e){$('collabNotice').textContent=e.message;this.note(e.message);}
 async export(){
  const {doc}=this.current();if(!doc)throw Error('Create or open a track first.');
  const bundle=await this.rpc('collaboration.export',{project:structuredClone(doc),author:$('contributorName').value});
  const url=URL.createObjectURL(new Blob([JSON.stringify(bundle)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download=doc.stage+'-'+bundle.id.slice(0,10)+'.contour.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  $('collabNotice').textContent='Shared project exported. It includes the surveyed road, terrain and painting, without game assets. Your painting is not automatically saved.';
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
  const text=result.already_imported?'This work has already been combined.':
   'Your painting: '+doc.added.length.toLocaleString()+' · Shared painting: '+this.bundle.project.added.length.toLocaleString()+' · Combined: '+result.project.added.length.toLocaleString()+'.';
  $('collabNotice').textContent=text+(result.overlaps?' '+result.overlaps+' same-asset placements nearly overlap; review their positions after combining.':'');
  const fragment=document.createDocumentFragment();
  for(const conflict of result.conflicts){
   const row=document.createElement('label');row.className='merge-conflict';
   const label=document.createElement('span');
   const describe=value=>value===null?'deleted / default':typeof value==='object'?(value.asset?.split('/').at(-1)||'scenery')+' at '+Number(value.x||0).toFixed(1)+', '+Number(value.y||0).toFixed(1)+' m':String(value);
   label.textContent=(conflict.id.startsWith('setting:')?'Track setting · ':'Scenery edit · ')+'Mine: '+describe(conflict.mine)+' · Shared: '+describe(conflict.incoming);
   const select=document.createElement('select');
   for(const [value,text] of [['','Choose a version'],['mine','Keep my version'],['incoming','Use shared version']])select.add(new Option(text,value));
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
  $('collabNotice').textContent=result.already_imported?'This work was already combined.':'Work combined and saved. Your previous painting is available in Drafts as a recovery checkpoint. Build this draft when ready to drive.';
  this.note($('collabNotice').textContent);
 }
}
