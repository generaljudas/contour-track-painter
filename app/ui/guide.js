const $=id=>document.getElementById(id);
const KEY='contour.firstTrackGuide.v1';
const steps=[
 {title:'Try the practice road',text:'This optional guide walks you through painting a short section of Gold Hill Road, saving a draft and installing it for a drive. Choose Next to begin.'},
 {title:'Start a new track',text:"Choose New Track on the welcome screen or Project → New Track in the editor. We'll use a prepared road so you can start without finding or importing LiDAR.",target:'newTrack',extra:'Prefer to draw your own road? Choose Free Draw → Open Free Draw. Expand Free Draw tutorial below the road measurements for Pen controls and help with tight bends.'},
 {title:'Try Gold Hill',text:'Choose Practice Area, then Open Testing Area. This short surveyed section is a useful first test and is quicker to build than a full route.',target:'createSample'},
 {title:'Choose your scenery',text:'Pick an asset in the library on the left. The selected asset appears in Brush settings on the right. You can search or change the collection to explore.',target:'assetList'},
 {title:'Paint beside the road',text:'Press 1 to paint beside the road. Hold Ctrl and scroll for radius, or Alt and scroll for density. Press 2 to sample scenery and 3 to erase. Scroll to zoom or hold Space and drag to pan.',target:'viewport'},
 {title:'Save your painting',text:'Choose Project → Save, give your draft a name, and confirm Save As. Press Ctrl+S to save further changes.',target:'saveDraft'},
 {title:'Build your track',text:'Open Build & Install. Choose Build current draft (or Save & build current draft if you changed it). Contour builds from a saved snapshot; you can keep painting while it runs.',target:'build'},
 {title:'Start the build',text:'Choose Build current draft (or Save & build current draft). The build may take a little while. Its status appears here and in the footer if you close this window. When it is ready, check the built draft before installing.',target:'runBuild'},
 {title:'Review and install',text:'Close ACR, review the built draft and Installation details, then choose Install this draft. The button approves the displayed file plan. Wait for the installed status before driving.',target:'installBuild'},
 {title:'Drive your first track',text:'Once installation finishes, look under Wales in ACR local Free Practice. Or use the separate ACR Quick Drive launcher to select the stage, a car and Hot Lap or Free Roam. Reopen Quick Drive if it was already running.',extra:'Quick Drive: github.com/generaljudas/acr-quick-drive. For a longer gravel stage, open New Track and choose a showcase.'}
];
export class FirstTrackGuide{
 constructor({isDismissed=async()=>({dismissed:false}),dismissForever=async()=>{},onError=()=>{}}={}){
  Object.assign(this,{isDismissed,dismissForever,onError});
  this.el=$('firstTrackGuide');this.step=0;this.enabled=false;
  $('guideBack').onclick=()=>this.go(this.step-1);
  $('guideNext').onclick=()=>this.step===steps.length-1?this.dismiss():this.go(this.step+1);
  $('guideDismiss').onclick=()=>this.dismiss();
  this.dialogs=[];
  this.observer=new MutationObserver(records=>{for(const {target} of records){this.dialogs=this.dialogs.filter(dialog=>dialog!==target);if(target.open)this.dialogs.push(target);}this.place();});
  for(const dialog of document.querySelectorAll('dialog'))this.observer.observe(dialog,{attributes:true,attributeFilter:['open']});
 }
 async start(){
  try{if((await this.isDismissed()).dismissed)return;}catch{this.onError('Could not read the guide preference.');}
  let saved;try{saved=JSON.parse(localStorage.getItem(KEY)||'null');}catch{}
  if(saved?.done)return;
  this.enabled=true;this.step=Number.isInteger(saved?.step)?Math.max(0,Math.min(steps.length-1,saved.step)):0;
  this.el.hidden=false;this.render();
 }
 persist(done=false){try{localStorage.setItem(KEY,JSON.stringify({done,step:this.step}));}catch{}}
 async dismiss(){
  if(this.dismissing)return;this.dismissing=true;$('guideDismiss').disabled=true;
  try{await this.dismissForever();this.enabled=false;this.persist(true);this.el.hidden=true;this.clearTarget();}
  catch{this.onError('Could not save the guide preference. Please try Turn off guide again.');}
  finally{this.dismissing=false;$('guideDismiss').disabled=false;}
 }
 go(step){this.step=Math.max(0,Math.min(steps.length-1,step));this.persist();this.render();}
 event(name){
  if(!this.enabled)return;
  const transitions={'new-track':[1,2],'sample-ready':[2,3],saved:[5,6],'build-open':[6,7],'build-ready':[7,8],installed:[8,9]};
  const transition=transitions[name];if(transition&&this.step===transition[0])this.go(transition[1]);else this.place();
 }
 clearTarget(){document.querySelectorAll('.guide-target').forEach(el=>el.classList.remove('guide-target'));}
 place(){
  if(!this.enabled)return;
  const dialogs=this.dialogs.filter(dialog=>dialog.open);
  const home=document.body.classList.contains('at-start');
  const parent=dialogs.length?dialogs[dialogs.length-1]:home?$('startGuide'):document.body;
  if(this.el.parentElement!==parent)parent.appendChild(this.el);
  this.clearTarget();
  const id=steps[this.step].target;
  const action=$(home&&id==='newTrack'?'startNew':id);
  const target=action?.closest('#menu[hidden]')?$('projectMenu'):action;
  if(target&&(!dialogs.length||parent.contains(target)))target.classList.add('guide-target');
 }
 render(){
  const step=steps[this.step];$('guideProgress').textContent='FIRST TRACK \u00b7 '+(this.step+1)+' / '+steps.length;
  $('guideTitle').textContent=step.title;$('guideText').textContent=step.text;
  $('guideExtra').textContent=step.extra||'';$('guideExtra').hidden=!step.extra;
  $('guideBack').disabled=this.step===0;$('guideNext').textContent=this.step===steps.length-1?'Finish guide':'Next';
  this.place();
 }
}

export function installToolTips(){
 const tip=$('toolTip');let timer,active,point;
 const descriptions={paint:'Paint (1) · Drag to paint. Ctrl+wheel changes radius. Alt+wheel changes density.',dropper:'Dropper (2) · Click scenery to select its asset.',erase:'Erase (3) · Drag to erase within the selected scope. Ctrl+wheel changes radius.'};
 // Result cards already have an individual title including source and shortcuts.
 function targetFor(node){return node?.closest?.('[data-tool="paint"], [data-tool="dropper"], [data-tool="erase"]');}
 function position(){if(!point)return;const x=Math.min(point.x+16,window.innerWidth-tip.offsetWidth-8),y=Math.min(point.y+20,window.innerHeight-tip.offsetHeight-8);tip.style.left=Math.max(8,x)+'px';tip.style.top=Math.max(8,y)+'px';}
 function hide(){clearTimeout(timer);timer=null;if(active)active.removeAttribute('aria-describedby');active=null;tip.hidden=true;}
 function arm(el,x,y){hide();active=el;point={x,y};timer=setTimeout(()=>{if(!active)return;tip.textContent=descriptions[active.dataset.tool];tip.hidden=false;active.setAttribute('aria-describedby','toolTip');position();},900);}
 document.addEventListener('pointerover',e=>{const el=targetFor(e.target);if(el&&el!==active)arm(el,e.clientX,e.clientY);});
 document.addEventListener('pointermove',e=>{if(active&&targetFor(e.target)===active){point={x:e.clientX,y:e.clientY};if(!tip.hidden)position();}});
 document.addEventListener('pointerout',e=>{if(active&&targetFor(e.target)===active&&!active.contains(e.relatedTarget))hide();});
 document.addEventListener('focusin',e=>{const el=targetFor(e.target);if(el){const r=el.getBoundingClientRect();arm(el,r.right,r.bottom);}});
 document.addEventListener('focusout',e=>{if(e.target===active)hide();});
 document.addEventListener('pointerdown',hide);document.addEventListener('scroll',hide,true);window.addEventListener('blur',hide);
}
