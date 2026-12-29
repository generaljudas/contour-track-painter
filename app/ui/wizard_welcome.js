const key='contour.wizardWelcome.v2';

// This introduction has its own lifetime. An update should reach people who
// already finished the first-track guide without resetting their progress.
export function wizardWelcome(open,tryVersion){
 let done=false;
 try{done=localStorage.getItem(key)==='seen'}catch{}
 const card=document.getElementById('wizardWelcome');
 const guide=document.getElementById('firstTrackGuide');
 function remember(){
  done=true;
  document.removeEventListener('close',show,true);
  try{localStorage.setItem(key,'seen')}catch{}
 }
 function hide(){
  if(!done)remember();
  card.hidden=true;
 }
 function show(){
  if(done)return;
  if(document.querySelector('dialog[open]')){
   document.addEventListener('close',show,true);
   return;
  }
  if(!guide.hidden){
   document.getElementById('guideExtra').after(card);
   for(const id of ['guideBack','guideNext'])document.getElementById(id).addEventListener('click',hide,{once:true});
  }else{
   // Reserve a place in the footer, clear of the route controls.
   open.before(card);
   action.title=card.querySelector('p').textContent;
   action.textContent='✦ Meet Contour Wizard';
  }
  card.hidden=false;
  remember();
 }
 const action=document.getElementById('wizardTry');
 if(tryVersion){
  document.getElementById('wizardTitle').textContent='✦  Meet Contour Wizard';
  card.querySelector('p').textContent='Tell me what would make this stage easier to paint. Try “Add a halfway button” or “Find the sharpest bends.”';
  action.textContent='Open Wizard →';
 }
 action.onclick=tryVersion||(()=>open.click());
 document.getElementById('wizardDismiss').onclick=()=>{
  hide();
  open.focus({preventScroll:true});
 };
 card.onkeydown=event=>{
  if(event.key==='Escape'){
   event.stopPropagation();
   document.getElementById('wizardDismiss').click();
  }
 };
 return {show,hide};
}
