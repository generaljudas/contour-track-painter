const $=id=>document.getElementById(id);

export function startNotice(message,busy=false){
 const notice=$('startNotice');
 notice.hidden=!message;
 notice.dataset.busy=String(busy);
 notice.textContent=message;
 if(message)notice.scrollIntoView({block:'nearest'});
}

export async function startScreen({list,open,requested}){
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
 rows.sort((a,b)=>Number(!!b.drive)-Number(!!a.drive)||Number(b.id===last)-Number(a.id===last)||
  (b.modified||0)-(a.modified||0)||a.name.localeCompare(b.name));
 function render(){
  const query=search.value.trim().toLowerCase();
  const matches=rows.filter(row=>row.name.toLowerCase().includes(query));
  tracks.replaceChildren();
  if(!matches.length)tracks.textContent=rows.length?'No tracks match your search.':
   'Your tracks will appear here. Try New Track for a showcase, a practice road or your own survey.';
  for(const row of matches){
   const button=document.createElement('button'),title=document.createElement('strong');
   button.className='track-row';
   title.textContent=(row.drive?'★ ':'')+row.name;
   button.append(title);
   if(row.drive||row.id===last){
    const recent=document.createElement('small');
    recent.textContent=row.drive?'Baseline '+row.drive.baseline:'Last opened';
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
