// Editor-only preferences never participate in a painting or a draft revision.
import {testingDescription} from './asset_testing.js';
import {toolFinder} from './tool_finder.js';
import {bindAssetLayout,markFavourite} from './asset_finder.js';
import {resizePanels} from './panel_widths.js';

const $=id=>document.getElementById(id);
const savedKey='contour.favourites.v1';

export function readFavourites(raw){
 try{
  const list=JSON.parse(raw);
  if(Array.isArray(list))return new Set(list.filter(x=>typeof x==='string'&&x.length>0&&x.length<=1024));
 }catch{}
 return new Set();
}

export function filtersLabel(test,size,origin=''){
 const parts=[];
 if(origin)parts.push(origin);
 if(test==='tested')parts.push('Tested');
 if(test==='untested')parts.push('Untested');
 if(size==='details')parts.push('Fine only');
 if(size==='all')parts.push('All sizes');
 const summary=[...parts];
 if(size==='standard')summary.push('Fine details hidden');
 return {label:parts.length?'Filters · '+parts.length:'Filters',description:summary.join(' · ')};
}

// The search field and the standalone library share the same ordered results.
export function nextCard(index,count,columns,key){
 if(!count||index<0||index>=count)return;
 const target={ArrowLeft:index-1,ArrowRight:index+1,ArrowUp:index-columns,
  ArrowDown:Math.min(count-1,index+columns),Home:0,End:count-1}[key];
 if(typeof target==='number')return Math.min(count-1,Math.max(0,target));
}

export function workbench({chosen,preview,refresh,notice,expand,advanced}){
 resizePanels();
 bindAssetLayout($('assetList'),$('assetLayout'));
 const inspector=document.querySelector('.inspector');
 // Saved tools, larger labels and individual buttons can change the row count.
 const toolbar=document.querySelector('.viewport .tools');
 new ResizeObserver(()=>{
  $('viewport').style.setProperty('--toolbar-height',toolbar.offsetHeight+'px');
 }).observe(toolbar);
 const filter=$('assetFilters'),panel=$('filterPanel');
 let favourites=new Set();
 try{favourites=readFavourites(localStorage.getItem(savedKey))}catch{}
 function pinned(path){return favourites.has(path)}
 function syncPin(asset){
  const pin=$('pinAsset'),on=pinned(asset?.path);
  pin.disabled=$('bigIcon').disabled=!asset;
  pin.setAttribute('aria-pressed',String(on));pin.textContent=on?'★':'☆';
  pin.title=on?'Remove from favourites':'Add to favourites';
  pin.setAttribute('aria-label',pin.title+(asset?' · '+asset.name:''));
 }
 function syncPreview(asset){
  const on=pinned(asset?.path);
  $('pinPreview').textContent=on?'★ Favourite':'☆ Favourite';
  $('pinPreview').setAttribute('aria-pressed',String(on));
 }
 $('pinAsset').onclick=()=>toggle(chosen());
 $('pinPreview').onclick=()=>toggle(preview());
 function toggle(asset){
  if(!asset)return;
  const path=asset.path;
  if(pinned(path))favourites.delete(path);else favourites.add(path);
  syncPin(chosen());syncPreview(preview());
  try{localStorage.setItem(savedKey,JSON.stringify([...favourites]))}
  catch{notice('Favourites are available for this session only.')}
  if($('collection').value==='pinned')refresh(false);
  else for(const card of $('assetList').querySelectorAll('.card')){
   if(card.dataset.path===path)markFavourite(card,pinned(path));
  }
 };
 function section(brush,reset=true){
  const selected=brush?'brush':'stage';
  for(const name of ['stage','brush']){
   $(name+'Tab').setAttribute('aria-pressed',String(name===selected));
   $(name+'Panel').hidden=name!==selected;
  }
  if(reset)inspector.scrollTop=0;
 }
 $('brushTab').onclick=()=>section(true);
 $('stageTab').onclick=()=>section(false);

 function options(open,focus=false){
  panel.hidden=!open;filter.setAttribute('aria-expanded',String(open));
  if(focus)(open?$('assetOrigin'):filter).focus({preventScroll:true});
 }
 filter.onclick=()=>options(panel.hidden,true);
 $('filterDone').onclick=()=>options(false,true);
 function outside(event){
  if(!panel.hidden&&!$('assetBrowser').open&&!panel.contains(event.target)&&!filter.contains(event.target))options(false);
 }
 for(const name of ['pointerdown','focusin'])document.addEventListener(name,outside,true);
 $('assetLibraryPanel').addEventListener('keydown',event=>{
  if(event.key==='Escape'&&!panel.hidden&&!$('assetBrowser').open){
   event.preventDefault();event.stopPropagation();options(false,true);
  }
 });
 $('clearFilters').onclick=()=>{
  $('assetOrigin').value=$('group').value=$('search').value='';
  $('sizeFilter').value='standard';$('testingFilter').value='all';
  $('testingHint').textContent=testingDescription('all');
  refresh(true);
 };
 function results(count){
  const origin=$('assetOrigin');
  const {label,description}=filtersLabel($('testingFilter').value,$('sizeFilter').value,
   origin.value?origin.selectedOptions[0].textContent:'');
  filter.textContent=label;filter.title=description;
  filter.setAttribute('aria-label',label+' · '+description);
  filter.classList.toggle('filtered',label!=='Filters');
  $('filterDone').textContent='Show '+count.toLocaleString()+(count===1?' result':' results');
  for(const id of ['group','collection']){
   const el=$(id);el.title=el.selectedOptions[0]?.textContent||'';
  }
  $('alphaPalette').title=$('alphaPalette').textContent;
 }
 $('assetList').addEventListener('keydown',event=>{
  const card=event.target.closest('.card');
  if(!card||event.ctrlKey||event.metaKey||event.altKey||event.shiftKey)return;
  const grid=$('assetList');
  const columns=getComputedStyle(grid).gridTemplateColumns.split(' ').length;
  const cards=[...grid.querySelectorAll('.card')];
  const next=nextCard(cards.indexOf(card),cards.length,columns,event.key);
  if(next!==undefined){
   event.preventDefault();event.stopPropagation();cards[next].focus();
  }
 });
 $('search').addEventListener('keydown',event=>{
  if(event.key==='ArrowDown'||event.key==='Enter'){
   event.preventDefault();$('assetList').querySelector('button')?.focus();
  }
 });
 function revealPanels(){
  advanced?.();
  expand(false);
  if(!document.querySelector('.library').getClientRects().length&&!$('helper').hidden)$('helperClose').click();
 }
 function search(){
  revealPanels();$('assetLibraryTab').click();options(false);
  $('search').focus();$('search').select();
 }
 function show(id){
  const target=$(id);
  if(target.closest('.inspector'))advanced?.();
  if(target.closest('.library'))revealPanels();else expand(false);
  if(target.closest('#stagePanel'))section(false);
  if(target.closest('#brushPanel'))section(true);
  if(target.closest('#assetLibraryPanel'))$('assetLibraryTab').click();
  target.focus({preventScroll:true});target.scrollIntoView({block:'center'});
 }
 const finder=toolFinder({search,show});
 return {pinned,toggle,syncPin,syncPreview,section,results,options,search,finder};
}


// Keep bounded text in this window only. No disk writes or remote requests.
export function noticeLog(){
 const rows=[];
 $('recentNotes').onclick=()=>{
  const list=$('noteList');
  list.replaceChildren(...rows.map(({time,text})=>{
   const item=document.createElement('li');
   const stamp=document.createElement('time');
   stamp.dateTime=time.toISOString();
   stamp.textContent=time.toLocaleTimeString();
   const message=document.createElement('span');message.textContent=text;
   item.append(stamp,message);return item;
  }));
  $('noteDialog').showModal();$('noteDialog').scrollTop=0;
 };
 return text=>{
  $('status').textContent=text;
  $('recentNotes').title=text+' · Read recent messages';
  if(text&&text!==rows[0]?.text){
   rows.unshift({text,time:new Date()});
   if(rows.length>24)rows.pop();
  }
 };
}
