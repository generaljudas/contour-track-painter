import {supports,powerID,spanCount} from './power_view.js';

const $=id=>document.getElementById(id);
const filters=['siteField','siteHay','siteYard','siteHome','siteWork','sitePower'];
const modes={q:'quiet',v:'varied',f:'fields'};
const labels={field:'Open field',hay:'Hay field',timber:'Timber landing',farm:'Farmyard',house:'House',solar:'Solar row',cabin:'Cabin',power:'Power line'};
const pattern=/^((?:welsh-forest-v2-(?:munster-)?|greece-soft-fill-v2-[is]-)site1-([qvf])([0-9a-f]{8})-(field|hay|timber|farm|house|solar|cabin)-[0-9a-f]{16}-)\d+$/;

export function readSite(id){
 if(!id?.includes('-site1-'))return;
 const m=id.includes('-power-')?powerID.exec(id):pattern.exec(id);
 return m&&{key:m[1],mode:modes[m[2]],seed:parseInt(m[3],16),kind:m[4]};
}

export function groupsFor(rows,station){
 // On demand. Recompute from actual surviving items after an edit, undo or reopened draft.
 const groups=new Map();
 for(const item of rows){
  const meta=readSite(item.id);
  if(!meta)continue;
  if(!groups.has(meta.key))groups.set(meta.key,{...meta,rows:[],x:0,y:0});
  const group=groups.get(meta.key);
  group.rows.push(item);
  group.x+=item.x;
  group.y+=item.y;
 }
 for(const g of groups.values()){
  g.x/=g.rows.length;g.y/=g.rows.length;
  g.station=station(g.x,g.y);
  g.reach=g.rows.reduce((r,p)=>Math.max(r,Math.hypot(p.x-g.x,p.y-g.y)),0);
 }
 return [...groups.values()].sort((a,b)=>a.station-b.station);
}

function fresh(previous){
 const number=crypto.getRandomValues(new Uint32Array(1))[0];
 return number===Number(previous)?(number+1)>>>0:number;
}
function list(select,texts){
 select.replaceChildren(...texts.map((text,i)=>new Option(text,String(i))));
 if(texts.length)select.selectedIndex=0;
}
const km=s=>(s/1000).toFixed(2)+' km';

function siteDescription(site){
 const line=site.power;
 if(!line)return site.area_m2?Math.round(site.area_m2).toLocaleString()+' m²':site.pieces+' pcs';
 const detail=site.pieces+' poles · '+line.conductors+' wire'+(line.conductors===1?'':'s');
 if(line.lane_gap_m!=null)return detail+' · road '+line.lane_gap_m.toFixed(1)+' m';
 if(line.road_gap_m!=null)return detail+' · verge '+line.road_gap_m.toFixed(1)+' m';
 return detail;
}

export class LandmarksUI {
 constructor({current,station,visit,note,redraw}){
  Object.assign(this,{current,station,visit,note,redraw});
  $('siteDismiss').onclick=()=>{this.stop();this.redraw(false);};
  $('sitePrevious').onclick=()=>this.step(-1);
  $('siteCurrent').onclick=()=>this.browse();
  $('siteNext').onclick=()=>this.step(1);
  $('siteView').onclick=()=>this.step(0,'Driver');
  this.mode=$('siteMode');
  this.seed=$('siteSeed');
  this.mode.onchange=()=>this.describe();
  $('sitePin').onchange=()=>{
   const item=this.sites?.[$('siteProposal').selectedIndex];
   if(!item)return;
   if($('sitePin').checked)this.keep.add(item.group);
   else this.keep.delete(item.group);
   this.proposal(item.group);
  };
  $('siteProposal').onchange=()=>this.showPin();
  $('siteShuffle').onclick=()=>{this.seed.value=String(fresh(this.seed.value));};
  $('browseSites').onclick=()=>this.browse();
  $('siteBrowser').addEventListener('close',()=>{this.groups=null;});
  for(const action of ['Plan','Select','Driver'])$('site'+action).onclick=()=>this.inspect(action);
  $('siteVisits').ondblclick=() =>this.inspect('Driver');
  $('siteVisits').onkeydown=e=>{
   if(e.key==='Enter'){e.preventDefault();this.inspect('Driver');}
  };
  $('remixSites').onclick=()=>this.finish('remix');
  $('acceptSites').onclick=()=>this.finish('apply');
 }
 move(dialog){
  const host=$(dialog?'siteModalHost':'siteSideHost');
  host.append($('landmarkControls'));
 }
 describe(){
  const active=!!this.mode.value;
  $('siteVariation').hidden=!active;
  $('siteFilter').hidden=!active||this.mode.value==='fields';
  $('siteHint').textContent=!active?'Optional fields, buildings and clearings on suitable ground.':
   this.mode.value==='fields'?'Open the canopy on gentle ground. No buildings or props.':
   'Choose features for fields, buildings and power lines. Shuffle to vary the sites.';
 }
 render(doc,busy){
  if(!doc||this.document!==doc||busy)this.stop();
  if(!doc){this.rows=this.document=null;}
  if(doc&&this.rows!==doc.added){
   this.rows=doc.added;
   let choice;
   if(doc.stage.startsWith('lidar-')){
    for(let i=doc.added.length-1;i>=0;i--){
     choice=readSite(doc.added[i].id);
     if(choice)break;
    }
   }
   if(this.document!==doc){
    for(const id of filters)$(id).checked=id!=='sitePower'||!!supports(doc.added).length;
    $('siteFilter').open=false;
   }
   if(this.document!==doc||choice){
    this.mode.value=choice?.mode||'';
    this.seed.value=String(choice?.seed??0);
    this.describe();
   }
   this.document=doc;
   $('browseSites').hidden=!choice;
  }
  for(const el of [this.mode,this.seed,$('siteShuffle'),$('browseSites'),...filters.map($)])el.disabled=busy;
 }
 settings(forest){
  if(!this.mode.value)return null;
  const seed=Number(this.seed.value);
  if(!this.seed.value.trim()||!Number.isInteger(seed)||seed<0||seed>4294967295){
   this.seed.focus();
   this.seed.reportValidity();
   throw Error('Choose a whole landmark seed from 0 to 4294967295.');
  }
  const options={mode:this.mode.value,seed};
  if(options.mode!=='fields'){
   const all=['field','hay',forest?'cabin':'farm','house',forest?'timber':'solar'];
   const families=all.filter((kind,i)=>$(filters[i]).checked);
   if($('sitePower').checked)families.push('power');
   if(!families.length){
    $('siteFilter').open=true;
    $('siteField').focus();
    throw Error('Choose at least one feature or turn landmarks off.');
   }
   if($('sitePower').checked||families.length!==all.length)options.families=families;
  }
  return options;
 }
 showPin(){
  const item=this.sites?.[$('siteProposal').selectedIndex];
  $('sitePin').checked=!!item&&this.keep.has(item.group);
  $('sitePinned').textContent=this.keep.size?this.keep.size+' kept':'';
  $('remixSites').disabled=this.keep.size>0&&this.keep.size===this.sites.length;
 }
 proposal(selected){
  const el=$('siteProposal');
  list(el,this.sites.map(s=>(this.keep.has(s.group)?'✓ ':'')+km(s.station_m)+' · '+
   (s.side>0?'Right':'Left')+' · '+labels[s.kind]+' · '+siteDescription(s)));
  const i=this.sites.findIndex(s=>s.group===selected);
  if(i>=0)el.selectedIndex=i;
  this.showPin();
 }
 review(summary,total,progress){
  if(!summary?.settings||!Array.isArray(summary.sites))throw Error('The landmark report is missing. Reopen the editor with a matching worker.');
  const sites=summary.sites;
  this.seed.value=String(summary.settings.seed);
  progress.textContent=sites.length?sites.length+' proposed '+(sites.length===1?'site':'sites')+' · Seed '+this.seed.value:
    'No complete site fits this variation. You can keep the vegetation or try another seed.';
  const parts=Object.entries(summary.families).map(([kind,count])=>{
   const item=document.createElement('span');
   item.textContent=labels[kind]+' × '+count;
   return item;
  });
  $('siteComposition').replaceChildren(...parts);
  $('siteReviewInfo').textContent=total.toLocaleString()+' placements in the full fill. '+
    (summary.unavailable?.length?'Some landmark assets are unavailable. ':'')+
    (sites.length?'Select a site to visit after applying. ':'')+'Nothing changes until you apply.';
  this.sites=sites;
  this.keep=new Set(sites.filter(s=>s.pinned).map(s=>s.group));
  this.proposal(this.keep.values().next().value);
  $('sitePinPanel').hidden=$('siteProposal').hidden=$('siteProposalLabel').hidden=!sites.length;
  $('acceptSites').textContent=sites.length?'Apply and visit':'Apply vegetation';
  $('acceptSites').hidden=$('remixSites').hidden=$('siteReview').hidden=false;
  (sites.length?$('siteProposal'):$('acceptSites')).focus();
  return new Promise(resolve=>{this.resolve=resolve;});
 }
 finish(action='cancel'){
  if(!this.resolve)return;
  const resolve=this.resolve;
  this.resolve=null;
  const chosen=this.sites[$('siteProposal').selectedIndex]||this.sites[0];
  this.sites=null;
  $('acceptSites').hidden=$('remixSites').hidden=$('siteReview').hidden=true;
  $('cancelGreeceFill').focus();
  resolve({action,chosen,keep:[...this.keep],seed:action==='remix'?fresh(this.seed.value):Number(this.seed.value)});
 }
 browse(){
  const {doc,serial,loading}=this.current();
  if(loading||!doc)return;
  this.groups=groupsFor(doc.added,this.station);
  if(!this.groups.length){
   $('browseSites').hidden=true;
   this.note('There are no landmark groups left in this painting.');
   return;
  }
  this.serial=serial;
  $('siteBrowserInfo').textContent='Visit the current placements or select a whole group in Driver view. Selection leaves the painting unchanged.';
  list($('siteVisits'),this.groups.map(g=>km(g.station)+' · '+labels[g.kind]+' · '+g.rows.length.toLocaleString()+
    (g.kind==='power'?' poles · '+spanCount(g.rows)+' spans':' items')));
  const index=this.groups.findIndex(g=>g.key===this.focused?.key);
  if(index>=0)$('siteVisits').selectedIndex=index;
  $('siteBrowser').showModal();
  $('siteVisits').focus();
 }
 inspect(action){
  const {doc,serial,loading}=this.current();
  const group=this.groups?.[$('siteVisits').selectedIndex];
  $('siteBrowser').close();
  if(!group||doc!==this.document||serial!==this.serial||loading){
   this.note('The painting changed. Reopen Visit landmarks.');
   return;
  }
  this.enter(group,action);
 }
 accepted(site){
  if(!site)return;
  const {doc}=this.current();
  const group=groupsFor(doc.added,this.station).find(g=>g.key===site.group);
  if(group)this.enter(group,'Plan');
 }
 enter(group,action){
  this.stop();
  if(action==='Plan'){
   this.focused=group;
   this.focusSerial=this.current().serial;
   $('siteCurrent').textContent=km(group.station)+' · '+labels[group.kind];
   $('siteNav').hidden=false;
  }
  this.visit(group,action);
 }
 step(by,action='Plan'){
  const {doc,serial}=this.current();
  if(!doc||serial!==this.focusSerial)return this.stop();
  const list=groupsFor(doc.added,this.station);
  const i=list.findIndex(g=>g.key===this.focused?.key);
  if(i<0)return this.stop();
  this.enter(list[(i+by+list.length)%list.length],action);
 }
 stop(){
  this.focused=null;
  $('siteNav').hidden=true;
 }
 draw(view,doc,serial,live){
  if(!this.focused)return;
  if(live||doc!==this.document||serial!==this.focusSerial)return this.stop();
  const ctx=view.ctx;
  ctx.save();
  ctx.fillStyle='#ce5816';
  ctx.strokeStyle='#fffde9';
  ctx.lineWidth=1.4;
  for(const p of this.focused.rows){
   const [x,y]=view.pixel(p.x,p.y);
   const r=this.focused.rows.length>30?2.8:6;
   if(x< -r||y< -r||x>view.w+r||y>view.h+r)continue;
   ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();ctx.stroke();
  }
  ctx.restore();
 }
}
