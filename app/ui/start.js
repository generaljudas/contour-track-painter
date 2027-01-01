const $=id=>document.getElementById(id);

export function startNotice(message,busy=false){
 const notice=$('startNotice');
 notice.hidden=!message;
 notice.dataset.busy=String(busy);
 notice.textContent=message;
 if(message)notice.scrollIntoView({block:'nearest'});
}

export async function startScreen({list,open,requested,rpc,showDrafts}){
 const tracks=$('trackList'),search=$('trackSearch');
 let rows;
 try{rows=await list();}
 catch(error){
  tracks.textContent='Could not list your tracks. '+error.message;
  return;
 }
 let last;
 try{last=localStorage.getItem('contour.lastStage');}catch{}
 // Remembering a route only promotes it in the list. Opening is always explicit.
 const sort=()=>rows.sort((a,b)=>Number(!!b.drive)-Number(!!a.drive)||Number(b.id===last)-Number(a.id===last)||
  (b.modified||0)-(a.modified||0)||a.name.localeCompare(b.name));
 sort();
 const manage=$('manageTracks'),tools=$('trackTools'),filter=$('trackFilter'),change=$('changeTracks'),message=$('trackMessage');
 let managing=false,busy=false;
 const selected=new Set();
 const deleted=()=>filter.value==='deleted';
 const verb=()=>deleted()?'Restore':'Delete';
 function count(){
  change.disabled=!selected.size;
  change.textContent=verb()+' selected'+(selected.size?' ('+selected.size+')':'');
 }
 async function refresh(next,ids){
  if(busy)return;
  busy=true;manage.disabled=tracks.inert=tools.inert=search.disabled=true;
  try{
   if(ids){
    const names=rows.filter(row=>ids.includes(row.id)).map(row=>'• '+row.name+' ('+row.id.slice(-6)+')');
    if(!deleted()&&!confirm('Move to Deleted tracks?\n\n'+names.join('\n')+
      '\n\nThese tracks and their drafts will leave the active lists. You can restore them. Installed stages in ACR will stay installed.'))return;
    await rpc('stage.archive',{stages:ids,deleted:!deleted()});
    message.textContent=ids.length+(deleted()?' restored.':' moved to Deleted tracks. ACR is unchanged.');
   }
   if(ids)await list();
   rows=next?await rpc('stage.browse',{manage:true}):await list();
   managing=next;
   sort();selected.clear();
   tools.hidden=!next;
   manage.textContent=next?'Done':'Manage';
   manage.setAttribute('aria-expanded',String(next));
   search.hidden=!next&&rows.length<6;
   if(!ids){filter.value='active';message.textContent='';search.value=''}
   render();
  }catch(error){startNotice(error.message)}
  finally{busy=false;manage.disabled=tracks.inert=tools.inert=search.disabled=false}
 }
 if(manage){
  manage.onclick=()=>refresh(!managing);
  filter.onchange=()=>{search.value='';message.textContent='';render()};
  change.onclick=()=>refresh(true,[...selected]);
 }
 function managedRow(row){
  const item=document.createElement('div'),label=document.createElement('label'),check=document.createElement('input');
  const title=document.createElement('strong'),meta=document.createElement('small'),info=row.installation;
  item.className='track-manage';
  check.type='checkbox';check.disabled=!row.personal;
  check.onchange=()=>{if(check.checked)selected.add(row.id);else selected.delete(row.id);count()};
  title.textContent=row.name;
  const status=info.installed?(info.author&&info.author!==row.id?'Updates “':'Installed as “')+info.title+'”':
   info.installed===false?'Not installed':'Installation unknown';
  meta.textContent=status+' · '+row.id.slice(-6)+(row.personal?'':' · Protected');
  title.append(meta);label.append(check,title);item.append(label);
  function button(text,click){
   const b=document.createElement('button');b.textContent=text;b.onclick=click;item.append(b);return b;
  }
  if(!row.deleted){
   button(row.drafts+(row.drafts===1?' draft':' drafts'),()=>showDrafts(row)).disabled=!row.drafts;
   if(row.drive)button('Maintain original',()=>{
    if(confirm('Open the original working draft? A reviewed build can update the existing installation.'))
     open(row.id,{...row.drive,maintain:true}).catch(()=>{});
   });
  }
  if(row.personal)button(verb(),()=>refresh(true,[row.id])).className=row.deleted?'':'remove';
  tracks.append(item);
 }
 function render(){
  const query=search.value.trim().toLowerCase();
  const matches=rows.filter(row=>{
   if(managing&&(row.deleted!==deleted()||filter.value==='installed'&&!row.installation.installed||
     filter.value==='missing'&&row.installation.installed!==false))return false;
   return [row.name,row.id,row.installation?.title].some(s=>s?.toLowerCase().includes(query));
  });
  if(managing){selected.clear();count()}
  tracks.replaceChildren();
  if(!matches.length)tracks.textContent=rows.length?'No tracks match your search.':
   'Your tracks will appear here. Try New Track for a showcase, a practice road or your own survey.';
  if(managing){
   if(!matches.length)tracks.textContent=deleted()?'No deleted tracks found.':'No matching tracks.';
   matches.forEach(managedRow);return;
  }
  for(const row of matches){
   const button=document.createElement('button'),title=document.createElement('strong');
   button.className='track-row';
   title.textContent=row.name;
   button.append(title);
   if(row.drive||row.id===last){
    const recent=document.createElement('small');
    recent.textContent=row.drive?'Edit a copy':'Last opened';
    button.append(recent);
   }
   if(row.modified){
    const time=document.createElement('time'),date=new Date(row.modified*1000);
    time.dateTime=date.toISOString();
    time.textContent=date.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'});
    time.title='Painting last modified';
    button.append(time);
   }
   button.onclick=()=>open(row.id,row.drive).catch(()=>{}); // load displays the error beside the list.
   tracks.append(button);
  }
 }
 search.hidden=rows.length<6;
 search.oninput=render;
 render();
 if(requested){
  if(rows.some(row=>row.id===requested))await open(requested,rows.find(row=>row.id===requested).drive).catch(()=>{});
  else startNotice('The requested track is unavailable in this workspace. Choose another track or open Drafts.');
 }
}
