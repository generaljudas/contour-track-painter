# Real desktop UI and QuickJS bundle with a disposable in-memory survey.
param([Parameter(Mandatory=$true)][string]$App)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $App).Path
$testDir=Join-Path $PSScriptRoot ("..\.local\tools-test-"+[Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($testDir)
foreach($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll')){
    Copy-Item -LiteralPath (Join-Path $root $name) -Destination $testDir
}
# Serve both documents on the same origin, as the real desktop host does.
$site=Join-Path $testDir 'site'
Copy-Item -LiteralPath (Join-Path $root 'ui') -Destination $site -Recurse
$api=New-Item -ItemType Directory -Path (Join-Path $site 'api')
Copy-Item -LiteralPath (Join-Path $root 'free-draw') -Destination $api.FullName -Recurse
@'
using System;
using System.IO;
using System.Windows.Forms;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;
class PersonalTools {
 [STAThread] public static void Main(string[] args){
  var form=new Form{Width=1400,Height=880,ShowInTaskbar=false,Opacity=0};
  var view=new WebView2{Dock=DockStyle.Fill};
  form.Controls.Add(view);
  form.Shown+=async(s,e)=>{
   try{
    await view.EnsureCoreWebView2Async();
    var core=view.CoreWebView2;
    var ui=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"site");
    core.SetVirtualHostNameToFolderMapping("tools.invalid",ui,CoreWebView2HostResourceAccessKind.DenyCors);
    var fixture=File.ReadAllText(Path.Combine(ui,"editor_practice.js"))
      .Replace("#contourWizard, ","").Replace("Juniper Bend","Local fixture");
    await core.AddScriptToExecuteOnDocumentCreatedAsync("if(window===top){\n"+fixture+File.ReadAllText(args[1])+"\n}");
    core.Navigate("https://tools.invalid/index.html?stage=practice");
    for(int i=0;i<200;i++){
     await Task.Delay(100);
     string result=await core.ExecuteScriptAsync("window.testResult");
     if(result=="\"passed\""){Console.WriteLine("New Track sources, Free Draw, draft camber save, landscape switching, road commands, project menu, header alignment, conversation, paired buttons, native controls, stale preview, discard, apply, undo, redo, keep, reopen, cleanup, chart, reload, shortcut, saved spacing, Plan and Driver experiments passed.");return;}
     if(result!="null")throw new Exception(result);
    }
    throw new Exception("Personal tool test timed out");
   }catch(Exception ex){Console.Error.WriteLine(ex);Environment.ExitCode=1;}
   finally{form.Close();}
  };
  Application.Run(form);
 }
}
'@ | Set-Content "$testDir\PersonalTools.cs" -Encoding Ascii
@'
// Exercise the sponsored path through the desktop request boundary without a
// provider or private stage. A checked fixture stands in for the generated tool.
window.confirm=window.alert=text=>{window.testResult='Unexpected dialog '+text;return false};
const localFetch=window.fetch;
let camberFrame=false,savedBank=null,forestRequest=null;
const drawImage=CanvasRenderingContext2D.prototype.drawImage;
CanvasRenderingContext2D.prototype.drawImage=function(image,...args){
 if(this.canvas.id==='cbScene'&&image instanceof HTMLCanvasElement)camberFrame=true;
 return drawImage.call(this,image,...args);
};
let builds=0,workspace=false,plans=0,savedRoad;
const messages=["what can u do?","can you help re organize buttons? the edit road button takes me back one step and is located on the top right but then to return to this page the buttons is on the bottom left, it is really hard to find","but you didnt asnwer the question","can you help re organize buttons? the edit road button takes me back one step and is located on the top right but then to return to this page the buttons is on the bottom left, it is really hard to find"];
async function workspacePlan(data){
 const context=JSON.parse(data.context.split('\n').slice(1).join('\n'));
 if(!context.state.freeDraw||/Olive tree|Local fixture/.test(data.context))throw Error('Incorrect workspace context');
 if(data.text==='Compare these views'){
  if(!context.state.imageSharing||data.images?.length!==2||data.images.some(s=>!s.startsWith('data:image/jpeg;base64,/9j/')))throw Error('Image transport');
  return Response.json({reply:'Compared two images.',intent:'discuss',proposal:'',actions:[]});
 }
 if(data.text==='Try 3 metres')return Response.json({reply:'Try this verge.',intent:'preview',proposal:'',actions:[{op:'gravelWidth',value:'3',detail:''}]});
 if(data.images||data.context.includes('data:image'))throw Error('Image leaked into later turns');
 if(plans>=2&&!context.turns.some(turn=>turn.request===messages[1]&&turn.actions?.[0]?.op==='roadSwitch'))throw Error('Lost design request or outcome');
 plans++;
 if(data.text==='Add my shortcuts')return Response.json({reply:'I will group the shortcuts.',intent:'preview',
  proposal:'',revise:false,actions:[{op:'workflow',value:'top',detail:'paint,saveDraft'}]});
 const value=data.text.match(/\b(top|bottom) (left|right) instead/)?.slice(1).join('-')||'top-right';
 return Response.json({reply:'I can keep the return button in reach.',proposal:'',revise:false,
  intent:plans===1?'discuss':'preview',actions:plans===1?[]:[{op:'roadSwitch',value,detail:''}]});
}
window.fetch=async(url,options)=>{
 if(url==='/api/v1/rpc'){
  const body=options.body instanceof Blob?await options.body.text():options.body;
  const {method}=JSON.parse(body);
  if(method==='showcase.list')return Response.json({result:[{id:'preview',title:'El Habal - La Noria',distance_km:6.2}]});
  const result=data=>Response.json({result:data});
  if(method==='stage.review_verges')return result({changed:true,
   before:{max_step_m:3.2,gap_angle:81,side:'left',station_m:500},after:{max_step_m:.8,gap_angle:41}});
  if(method==='stage.create_sketch'){
   const {params}=JSON.parse(options.body);
   if(params.preserve_lane!=='practice'||!params.sketch)throw Error('Missing lane guard');
   return result({stage:'practice'});
  }
  if(method==='sketch.save'){
   const {params}=JSON.parse(options.body);
   savedRoad={name:params.name,id:'saved',revision:'rev',sketch:JSON.parse(params.sketch)};
   return result(savedRoad);
  }
  if(method==='sketch.list')return result(savedRoad?[{...savedRoad,modified:1}]:[]);
  if(method==='sketch.get')return result(savedRoad);
  if(method==='draft.create'){
   const {params}=JSON.parse(body);
   savedBank=params.project.draft_camber;
   return result({revision:'banked',draft:{stage:'practice',id:'test',name:params.name,revision:'banked',painted:0,removed:0}});
  }
  if(method==='camber.list')return result([{stage:'training',title:'Test road',length:300}]);
  if(method==='camber.preview'||method==='camber.open'){
   const stations=Array.from({length:151},(_,i)=>2*i);
   const rows=stations.map(s=>Array.from({length:19},(_,i)=>[s,i-9,0]));
   return result({stage:'training',title:'Test road',length:300,stations,rows,edits:[],installed:[]});
  }
  if(method==='survey.open')return result({token:'test',source:{filename:'Survey.tif',width:500,height:300,
   resolution_m:[1,1]},preview:document.createElement('canvas').toDataURL()});
  if(method==='survey.inspect_guide')return result({counts:{segments:1,duplicates:1,outside:1},total:5,
   choices:[{first:2,last:5,length:370,segment:1,points:[[50,50],[230,210],[345,225]]}]});
  if(method==='survey.close')return result({});
 }
 if(url.startsWith('/api/driver/surround')){
  forestRequest=new URL(url,location.href).searchParams.get('forest');
  const json=JSON.stringify({vertices:3,indices:3}).padEnd(64);
  return new Response(new Blob([new Uint32Array([64]),json,new Float32Array([0,0,0,300,0,0,0,300,0]),new Uint32Array([0,1,2]),new Float32Array(9)]));
 }
 if(url.startsWith('/api/driver/surface')){
  const json=JSON.stringify({vertices:4,ground:4,indices:6}).padEnd(64);
  const vertices=new Float32Array([0,-3,.1,110,103,.1,110,109,.1,0,3,.1]);
  return new Response(new Blob([new Uint32Array([64]),json,vertices,new Uint32Array([0,1,2,0,2,3]),new Float32Array(24)]));
 }
 if(sessionStorage.tryPlants&&url.startsWith('/api/project-state')){
  const data=await (await localFetch(url,options)).json();
  data.project.added=Array.from({length:240},(_,i)=>({
   id:'greece-soft-fill-'+i,x:5*i,y:80*Math.sin(i/22)+20*Math.sin(i/8)+16,
   asset:'/Practice/0',scale:1,radius:1,angle:0
  }));
  return Response.json(data);
 }
 if(url!=='/api/helper')return localFetch(url,options);
 const data=JSON.parse(options.body);
 switch(data.action){
  case 'status':return Response.json({chat:true,coding:true,personalTools:1,images:1,workspace:workspace?2:1});
  case 'plan':
   if(workspace)return workspacePlan(data);
   if(/Olive tree|Local fixture/.test(data.context))throw Error('Local data leaked into planning');
   return Response.json({reply:'I can chart width along this route.',proposal:'Plot road width'});
  case 'createTool':builds++;return Response.json({id:'test-build'});
  case 'result':{
   const feature={title:'Width chart',source:"return {view:h('plot',{points:road.slice(0,150).map(r=>r.width)})}"};
   const bytes=new TextEncoder().encode(JSON.stringify(feature));
   const digest=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
   return Response.json({feature,digest});
  }
  default:throw Error('Unexpected Wizard request');
 }
};
addEventListener('DOMContentLoaded',async()=>{
 const el=id=>document.getElementById(id);
 const count=()=>parseInt(el('changes').textContent);
 const check=(ok,message)=>{if(!ok)throw Error(message)};
 const wait=async(fn,name)=>{
  for(let i=0;i<120;i++){
   if(fn())return;
   await new Promise(resolve=>setTimeout(resolve,40));
  }
  throw Error('Waiting for '+name+' '+el('featureStatus')?.textContent+' '+el('status')?.textContent+' '+el('helperChat')?.lastChild?.textContent);
 };
 const preview=async()=>{
  await wait(()=>!el('featureOutput').inert&&el('featureOutput').querySelector('button'),'preview button');
  el('featureOutput').querySelector('button').click();
  await wait(()=>!el('featurePainting').hidden,'review');
 };
 try{
  await wait(()=>el('stage').selectedOptions[0]?.textContent.includes('Local fixture'),'stage');
  await wait(()=>el('loading').hidden&&!document.body.classList.contains('at-start'),'ready');
  check(el('simpleMode').getAttribute('aria-pressed')==='true'&&!el('libraryPane').offsetWidth&&!el('inspectorPane').offsetWidth,'Simple workspace');
  check(el('simpleVisibility').contains(el('showEdits'))&&!el('stamp').offsetWidth,'Simple controls');
  el('advancedMode').click();el('planMode').click();
  await new Promise(r=>requestAnimationFrame(r));
  check(el('libraryPane').offsetWidth&&el('inspectorPane').offsetWidth&&el('advancedVisibility').contains(el('showEdits')),'Advanced workspace');
  el('simpleMode').click();
  check(!el('libraryPane').offsetWidth&&!el('inspectorPane').offsetWidth&&el('simpleVisibility').contains(el('showEdits')),'Return to Simple');
  el('advancedMode').click();
  if(sessionStorage.tryPlants){
   await wait(()=>count()===240,'Autofill fixture');
   el('contourWizard').click();el('helperExperiments').click();
   const frame=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
   const map=()=>el('map').toDataURL();
   await frame();
   check(el('mapLayers').querySelectorAll('input').length===1&&el('mapLayers').textContent.includes('Stage assets'),'Visibility control');
   await frame();
   const shown=map();
   el('showEdits').click();await frame();
   check(map()!==shown&&count()===240,'Hide scenery without editing it');
   el('showEdits').click();await frame();
   const restored=map();
   check(restored===shown,'Restore scenery '+shown.length+' '+restored.length);
   el('trialStart').click();await frame();
   check(!el('trialReview').hidden&&!el('wizardTrials').hidden&&el('undo').disabled,'Local Autofill preview '+el('helperNote').textContent);
   const after=map();
   el('trialBefore').click();await frame();
   check(map()!==after&&el('trialApply').disabled,'Before comparison '+el('trialInfo').textContent);
   el('trialAfter').click();await frame();
   check(map()===after,'After comparison');
   el('trialShuffle').click();
   el('driverMode').click();
   await new Promise(resolve=>setTimeout(resolve,1500));
   check(!el('perspective').hidden&&!el('trialReview').hidden,'Driver lost preview '+el('status').textContent);
   el('trialBefore').click();await frame();el('trialAfter').click();await frame();
   el('helperView').click();
   const img=el('helperImages').querySelector('img');
   check(img,'Driver snapshot missing '+el('helperNote').textContent);
   await img.decode();
   const sample=document.createElement('canvas').getContext('2d');
   sample.drawImage(img,0,0,300,150);
   check(new Set(sample.getImageData(0,0,300,150).data).size>20,'Blank driver preview');
   // Fixed vertex lighting distinguishes the slopes without moving with the camera.
   const {Renderer}=await import(new URL('/driver_gl.js',location.href).href);
   const {surfaceVertices}=await import(new URL('/driver_math.js',location.href).href);
   const canvas=document.createElement('canvas');
   canvas.width=canvas.height=64;
   const renderer=new Renderer(canvas),gl=renderer.gl;
   const positions=new Float32Array([-4,-4,0, 0,-4,3, -4,4,0, 0,4,3, 0,-4,3, 4,-4,0, 0,4,3, 4,4,0]);
   const faces=new Uint32Array([0,1,2,2,1,3,4,5,6,6,5,7]);
   const ridge=renderer.geometry(surfaceVertices(positions,new Float32Array(positions.length),faces),faces,3,[{count:faces.length}]);
   ridge.tint=[.4,.6,.8];
   const camera={forward:[0,0,-1],right:[1,0,0],up:[0,1,0],tx:.5,ty:.5};
   const scene={camera,ground:[ridge],objects:[],focus:[],width:0};
   const pixel=new Uint8Array(4);
   for(const eye of [[0,0,7],[.4,.35,8]]){
    camera.eye=eye;
    renderer.render(scene);
    for(const x of [16,48]){
     gl.readPixels(x,32,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
     const gain=x<32?1.046:.842;
     check([102,153,204].every((v,i)=>Math.abs(pixel[i]-v*gain)<=1),'Unexpected terrain shading '+pixel);
    }
   }
   check(gl.getError()===gl.NO_ERROR,'Driver lighting WebGL error');
   ridge.dispose();
   el('planMode').click();await frame();
   el('trialKind').value='thin';el('trialKind').dispatchEvent(new Event('change'));
   check(count()===240,'Preview changed original');
   el('trialApply').click();
   check(count()<240&&!el('trialUndo').hidden,'Trial was not applied');
   el('trialUndo').click();
   check(count()===240&&el('undo').disabled,'Revert was not one step');
   el('trialStart').click();el('helperClose').click();
   check(el('trialReview').hidden&&count()===240,'Close kept a preview');
   window.testResult='passed';return;
  }
  if(sessionStorage.secondPass){
   await wait(()=>el('personalTool')&&!el('personalTool').hidden,'toolbar at restart');
   check(!el('routeHalfway').hidden&&el('helper').hidden&&el('personalInspector').hidden,'Layout or startup failed');
   document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'3',code:'Digit3',altKey:true,bubbles:true}));
   await wait(()=>el('featureOutput')?.querySelector('input')&&!el('featureOutput').inert,'shortcut');
   check(document.body.dataset.roadSwitch==='top-right','Lost paired controls on restart');
   check(el('featureOutput').querySelector('input').valueAsNumber===17,'Lost saved spacing');
   check(count()===0,'A tool ran an edit without review');
   sessionStorage.tryPlants='yes';window.onbeforeunload=null;location.reload();return;
  }
  const planKey=(key,code)=>el('map').dispatchEvent(new KeyboardEvent('keydown',{key,code,bubbles:true,cancelable:true}));
  el('map').focus();
  const radius=el('ctl-radius'), initialRadius=radius.valueAsNumber;
  planKey(']','BracketRight');check(radius.valueAsNumber===initialRadius+1,'Increase brush');
  planKey('[','BracketLeft');check(radius.valueAsNumber===initialRadius,'Decrease brush');
  const project=el('projectMenu'),menu=el('menu');
  const rect=id=>el(id).getBoundingClientRect();
  const header=project.closest('header');
  const topRow=['projectMenu','openCamber','editRoad','build'];
  for(const id of topRow){
   const r=rect(id);
   check(header.contains(el(id))&&r.top===rect('build').top&&r.height===rect('build').height,'Header alignment: '+id);
   check(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===el(id),'Header target: '+id);
  }
  check(rect('saveStatus').right<=rect('projectMenu').left&&rect('saveStatus').width>0,'Draft status placement');
  check(menu.hidden&&!el('save')&&!el('saveAsMenu'),'Duplicate project actions');
  project.click();
  check(!menu.hidden&&project.getAttribute('aria-expanded')==='true','Project did not expand');
  for(const id of ['newTrack','drafts','saveDraft','saveAs','collaborate','open','download','exportScene']){
   const r=rect(id);
   check(menu.contains(el(id))&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===el(id),'Project target: '+id);
  }
  const key=(target,key)=>target.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true}));
  key(project,'ArrowDown');
  check(document.activeElement===el('newTrack'),'Project focus');
  key(el('newTrack'),'Escape');
  check(menu.hidden&&document.activeElement===project,'Project dismissal');
  for(const [id,dialog] of [['saveDraft','saveAsDialog'],['saveAs','saveAsDialog'],['collaborate','collabDialog']]){
   project.click();el(id).click();
   check(menu.hidden&&el(dialog).open,'Project action: '+id);
   el(dialog).close();
  }
  for(const shiftKey of [false,true]){
   project.click();
   project.dispatchEvent(new KeyboardEvent('keydown',{key:'s',ctrlKey:true,shiftKey,bubbles:true}));
   check(el('saveAsDialog').open&&menu.hidden,'Unnamed draft save shortcut');
   el('saveAsDialog').close();
  }
  project.click();document.body.click();
  check(menu.hidden&&project.getAttribute('aria-expanded')==='false','Outside click');
  el('contourWizard').click();
  const ask=async text=>{
   const n=el('helperChat').children.length;
   el('helperPrompt').value=text;
   el('helperPrompt').dispatchEvent(new Event('input'));
   el('helperForm').requestSubmit();
   await wait(()=>text==='new chat'?el('helperChat').children.length===1:el('helperChat').children.length>=n+2,'answer to '+text);
   console.log(el('helperChat').lastChild.textContent);
  };
  check(el('helperForm').querySelectorAll('textarea,input,select').length===1,'Expected one composer');
  check(el('helper').querySelectorAll('button:not(#wizardTrials button)').length===6,'Unexpected wizard controls');
  await ask('Please fix the kinks');
  check(el('helperChat').lastChild.textContent.includes('3.2 m to 0.8 m'),'Verge measurements missing');
  await ask('yes');
  check(el('helperChat').lastChild.textContent.includes('opened the smoothed copy'),'Did not make guarded copy');
  await ask('Bank the turns and raise it 2 m over 100 m');
  el('helperChat').lastChild.querySelector('button').click();
  await wait(()=>el('sketchWizardPanel').querySelector('.rw-plan .primary'),'painting to road preview');
  el('roadBack').click();
  await ask('new chat');
  project.click();el('newTrack').click();
  await wait(()=>el('showcaseChoice').value,'Showcase choices');
  for(const radio of el('trackSources').elements){
   radio.focus();radio.click();
   const panels=document.querySelectorAll('.track-detail section:not([hidden])');
   check(panels.length===1&&panels[0].id===radio.getAttribute('aria-controls'),'Track source selection');
   for(const button of panels[0].querySelectorAll('button')){
    if(button.closest('[hidden]'))continue;
    const r=button.getBoundingClientRect();
    check(!button.disabled&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===button,'Track action '+button.id);
   }
  }
  el('trackSources').elements[0].click();
  el('sketchName').value='A new road';
  const drawing=()=>document.querySelector('#roadFrame iframe[data-ready]')?.contentWindow;
  el('openFreeDraw').click();
  await wait(drawing,'New Free Draw frame');
  const child=id=>drawing().document.getElementById(id);
  check(!JSON.parse(drawing().contourDrawing.serialize()).path.length&&el('roadName').value==='A new road','Blank sketch');
  check(el('roadCamber').hidden&&el('roadBack').textContent==='Back to New Track','Wrong new road actions');
  const runWizard=async(id,text)=>{
   const panel=el(id+'Panel'),box=panel.querySelector('textarea');
   box.value=text;panel.querySelector('form').requestSubmit();
   await wait(()=>!panel.querySelector('form button').disabled,'road edit');
   const apply=panel.querySelector('.rw-plan .primary');
   check(apply,panel.textContent);
   return apply;
  };
  const sketchDoc=()=>JSON.parse(drawing().contourDrawing.serialize());
  {
  const map=child('map'), win=drawing();
  const key=(code,key,options={})=>map.dispatchEvent(new win.KeyboardEvent('keydown',{code,key,bubbles:true,cancelable:true,...options}));
  const pixel=()=>map.toDataURL();
  child('demo').click();
  map.dispatchEvent(new win.WheelEvent('wheel',{deltaY:-600,clientX:320,clientY:240,cancelable:true}));
  const zoomed=pixel();
  child('left').click();
  key('KeyZ','z',{ctrlKey:true});
  check(pixel()===zoomed,'Undo changed the map view');
  key('KeyZ','z',{ctrlKey:true,shiftKey:true});
  check(sketchDoc().path.length===17,'Shift redo failed');
  key('KeyZ','z',{ctrlKey:true});
  check(!key('Space',' '),'Space was not captured by the map');
  check(map.style.cursor==='grab','Missing pan cursor');
  const beforePan=sketchDoc();
  map.setPointerCapture=()=>{};
  map.hasPointerCapture=()=>true;
  const pointer=(type,x,y)=>map.dispatchEvent(new win.PointerEvent(type,{clientX:x,clientY:y,button:0,pointerId:1}));
  pointer('pointerdown',320,240);pointer('pointermove',390,284);pointer('lostpointercapture',390,284);
  check(pixel()!==zoomed&&JSON.stringify(beforePan)===JSON.stringify(sketchDoc()),'Space pan edited the road');
  check(!el('roadBack').dispatchEvent(new KeyboardEvent('keydown',{code:'Space',key:' ',bubbles:true,cancelable:true})),'Space activated Back');
  map.dispatchEvent(new win.KeyboardEvent('keyup',{code:'Space',bubbles:true}));
  key('Digit0','0',{ctrlKey:true});
  check(pixel()!==zoomed,'Fit shortcut did not reset zoom');
  const box=map.getBoundingClientRect();
  const x=box.x+15, y=box.y+18;
  pointer('pointerdown',x,y);pointer('pointermove',x+42,y+17);
  key('Escape','Escape');pointer('lostpointercapture',x+42,y+17);
  check(JSON.stringify(sketchDoc())===JSON.stringify(beforePan),'Escape lost a point');
  pointer('pointerdown',x,y);pointer('lostpointercapture',x,y);
  check(sketchDoc().path.length===17,'Place a test road handle');
  pointer('pointerdown',x,y);pointer('lostpointercapture',x,y);
  key('Delete','Delete');check(sketchDoc().path.length===16,'Delete a road handle');
  key('KeyZ','z',{ctrlKey:true});key('KeyY','y',{ctrlKey:true});
  check(sketchDoc().path.length===16,'Ctrl+Y failed');
  delete map.setPointerCapture;delete map.hasPointerCapture;
  const originalClick=win.HTMLAnchorElement.prototype.click;
  win.HTMLAnchorElement.prototype.click=()=>{};
  child('exportSketch').click();
  win.HTMLAnchorElement.prototype.click=originalClick;
  check(win.contourDrawing.changed(),'Export cleared the draft warning');
  key('KeyS','s',{ctrlKey:true});
  await wait(()=>savedRoad&&!win.contourDrawing.changed(),'Save sketch');
  el('roadBack').click();
  check(el('leaveRoad').open&&el('roadDiscard').textContent==='Leave sketch','Saved sketch review');
  el('roadDiscard').click();
  await wait(()=>!el('savedSketches').hidden,'Saved sketches');
  el('resumeSketch').click();await wait(drawing,'Reopen sketch');
  check(sketchDoc().path.length===16,'Sketch did not survive');
  child('new').click();
  }
  el('sketchWizard').click();
  const challenge='draw me up a wild stage, turn after turn after turn, i dont want to know whats coming when im driving this';
  const wild=await runWizard('sketchWizard',challenge);
  const panel=el('sketchWizardPanel');
  const toggle=panel.querySelector('.rw-plan input');
  check(!sketchDoc().path.length&&toggle.checked&&panel.querySelector('canvas').hidden,'Spoiled layout');
  toggle.click();
  check(!panel.querySelector('canvas').hidden,'Reveal layout');
  toggle.click();
  wild.nextElementSibling.click();
  await wait(()=>panel.querySelector('.rw-plan .primary')!==wild&&panel.querySelector('.rw-plan .primary'),'Shuffle stage');
  const rideStage=panel.querySelector('.rw-plan .primary');
  rideStage.click();
  check(sketchDoc().path.length>60&&sketchDoc().camber.length>50,'Generated sketch geometry');
  check(!child('ride').hidden&&child('mini').hidden&&+child('rideSeek').value===0,'Start without spoilers');
  child('toggleMini').click();check(!child('mini').hidden,'Show map');
  child('rideUndo').click();
  check(!sketchDoc().path.length&&child('ride').hidden,'Undo a whole stage');
  const firstStraight=await runWizard('sketchWizard','Add a 200 m straight');
  check(!sketchDoc().path.length,'Wizard applied before review');
  firstStraight.click();
  check(sketchDoc().path[1][0]===200,'Wizard straight');
  (await runWizard('sketchWizard','Add a 24 m right hairpin')).click();
  check(sketchDoc().path.at(-1).turn===1,'Wizard hairpin');
  (await runWizard('sketchWizard','Make the road 6 m wide')).click();
  check(sketchDoc().width[0][1]===6,'Wizard width');
  const unchanged=JSON.stringify(sketchDoc());
  const together=await runWizard('sketchWizard','Bank the turns and raise it 2 m over 100 m');
  check(JSON.stringify(sketchDoc())===unchanged,'Combined preview mutated sketch');
  together.click();
  check(sketchDoc().camber.some(p=>p[1]<-6)&&sketchDoc().elevation.some(p=>p[1]>0),'Combined profile edit');
  child('undo').click();
  check(JSON.stringify(sketchDoc())===unchanged,'Combined undo');
  child('enterRide').click();
  const stale=await runWizard('sketchWizard','Bank left 2 degrees');
  child('rideSeek').value=100;child('rideSeek').dispatchEvent(new Event('input'));
  const beforeBank=JSON.stringify(sketchDoc().camber);
  stale.click();
  check(JSON.stringify(sketchDoc().camber)===beforeBank,'Moved since preview');
  (await runWizard('sketchWizard','Bank right 4 degrees over 80 m')).click();
  check(sketchDoc().camber.some(point=>point[1]<-6),'Wizard sketch bank');
  child('rideUndo').click();
  check(JSON.stringify(sketchDoc().camber)===beforeBank,'Wizard undo');
  el('sketchWizardPanel').querySelector('.rw-title button').click();
  child('exitRide').click();
  child('demo').click();child('left').click();child('enterRide').click();
  check(!child('ride').hidden&&child('drive').width>0,'Bank in 3D');
  const desert=child('drive').toDataURL();
  el('roadStyle').value='forest';el('roadStyle').dispatchEvent(new Event('change'));
  check(child('drive').dataset.style==='forest'&&child('drive').toDataURL()!==desert,'Forest ride preview');
  el('roadBack').click();
  check(el('leaveRoad').open,'Leave review missing');
  el('roadKeep').click();
  check(drawing()&&!child('ride').hidden,'Lost sketch on cancel');
  el('roadBack').click();el('roadDiscard').click();
  check(el('newTrackDialog').open&&!el('roadEditor').open,'Return to New Track');
  window.contourLidarPicked(['Survey.tif']);
  await wait(()=>el('surveyDialog').getAttribute('aria-busy')==='false','open survey');
  await window.contourGuidePicked('test.gpx');
  check(!el('surveyWizardPanel').hidden,'GPX diagnosis');
  const replaceGuide=await runWizard('surveyWizard','Preview section 1');
  check(el('surveyLength').textContent==='0 points','GPX changed before review');
  replaceGuide.click();
  check(el('surveyLength').textContent==='3 points','GPX replacement');
  el('surveyUndo').click();
  check(el('surveyLength').textContent==='0 points','Undo GPX');
  el('exitSurvey').click();
  el('newTrackDialog').close();
  await ask('Open Free Draw');
  check(drawing()&&el('roadName').value===''&&el('roadBack').textContent==='Back to painting','Wizard new sketch');
  el('roadBack').click();
  await ask('Open Bank in 3D');
  check(drawing()&&!child('ride').hidden&&!el('roadCamber').hidden,'Wizard bank tool');
  el('roadBack').click();
  await ask('Open Camber in 3D');
  check(el('camber').open&&el('cbBuild').hidden,'Wizard draft camber');
  await wait(()=>el('cbRoad').value==='draft','draft camber source');
  await wait(()=>el('cbPicker').hidden,'camber road');
  el('cbWizard').click();
  const addBank=await runWizard('cbWizard','Bank left 4 degrees over 100 m');
  addBank.click();
  check(!el('cbSave').disabled,'Applied camber');
  el('cbUndo').click();
  check(el('cbSave').disabled,'Undo camber');
  await wait(()=>camberFrame,'Driver landscape in Camber');
  el('cbRoad').value='installed';
  el('cbRoad').dispatchEvent(new Event('change'));
  await wait(()=>el('cbChoices').firstChild,'installed roads');
  el('cbChoices').firstChild.click();
  await wait(()=>el('cbPicker').hidden&&!el('cbBuild').hidden,'installed camber');
  el('cbClose').click();
  await ask('new chat');
  const checkPair=async corner=>{
   check(document.body.dataset.roadSwitch===corner,'Wrong corner '+document.body.dataset.roadSwitch+' '+el('helperChat').lastChild.textContent);
   const a=el('editRoad').getBoundingClientRect();
   const x=a.x+a.width/2,y=a.y+a.height/2;
   check((x>innerWidth/2)===corner.endsWith('right')&&(y<innerHeight/2)===corner.startsWith('top'),'Incorrect target');
   check(document.elementFromPoint(x,y)===el('editRoad'),'Covered Edit road');
   el('editRoad').click();
   await wait(()=>el('roadEditor').open&&document.querySelector('#roadFrame iframe[data-ready]')&&!el('roadCreate').disabled,'Free Draw');
   const b=el('roadBack').getBoundingClientRect();
   check(a.x===b.x&&a.y===b.y&&a.width===b.width&&a.height===b.height,'Buttons do not match');
   check(document.elementFromPoint(x,y)===el('roadBack'),'Covered Back to painting');
   el('roadBack').click();
   await wait(()=>!el('roadEditor').open,'Return to painting');
  };
  workspace=true;
  el('helperView').click();
  check(!el('helperImages').hidden&&!el('helperSend').disabled,'Snapshot preview missing');
  el('helperImages').querySelector('button').click();
  check(el('helperImages').hidden&&el('helperSend').disabled,'Remove image failed');
  el('helperView').click();
  const pasted=new DataTransfer();
  const png=await new Promise(resolve=>el('map').toBlob(resolve));
  pasted.items.add(new File([png],'private.png',{type:'image/png'}));
  el('helperPrompt').dispatchEvent(new ClipboardEvent('paste',{bubbles:true,clipboardData:pasted}));
  await wait(()=>el('helperImages').children.length===2&&!el('helperSend').disabled,'pasted screenshot');
  await ask('Compare these views');
  check(el('helperChat').lastChild.textContent.includes('Compared two images')&&el('helperImages').hidden,'Attachment round trip');
  await ask('new chat');
  check(!el('helperChat').querySelector('img'),'Image remained after clearing');
  for(const text of messages){
   await ask(text);
   check(!el('helper').classList.contains('pointing'),'Unexpected tour');
   if(text===messages[1])await checkPair('top-right');
  }
  check(plans===4,'A free-form turn bypassed the planner');
  await ask('Actually put them at the bottom right instead');
  await checkPair('bottom-right');
  await ask('undo');
  await checkPair('top-right');
  await ask('Add my shortcuts');
  check(!el('workflowDock').hidden,'Missing shortcuts');
  el('workflowDock').querySelector('[data-action="saveDraft"]').click();
  check(menu.hidden&&el('saveAsDialog').open,'Workflow Save with Project closed');
  el('saveAsDialog').close();
  await checkPair('top-right');
  for(const corner of ['top-left','bottom-left','top-right']){
   await ask('Put them at the '+corner.replace('-',' ')+' instead');
   await checkPair(corner);
  }
  await ask('keep it');
  await ask('new chat');
  workspace=false;
  await ask('Add a halfway button');
  check(!el('routeHalfway').hidden&&el('routeHalfway').closest('.station'),'No real route button');
  await ask('Move eraser before paint');
  check(document.querySelector('.tools [data-tool]').dataset.tool==='erase','Toolbar unchanged');
  await ask('undo');
  check(document.querySelector('.tools [data-tool]').dataset.tool==='paint','Toolbar undo failed');
  await ask('keep it');
  await ask('Place trees every 15 m on both sides');
  await wait(()=>!el('featurePainting').hidden,'chat preview');
  check(el('personalTool').closest('.tools')&&el('featureOutput').closest('.inspector'),'Wrong tool location');
  check(el('featureOutput').querySelector('input').valueAsNumber===15,'Spacing request lost');
  el('helperClose').click();
  check(count()===0&&el('undo').disabled,'Preview changed the painting');
  el('featureDiscard').click();
  check(count()===0&&el('featurePainting').hidden,'Discard failed');
  await preview();
  el('routeHalfway').click();
  await wait(()=>el('featurePainting').hidden,'invalidate after navigation');
  el('featureApply').click();check(count()===0,'Stale preview applied');
  el('routeStart').click();
  await preview();
  el('featureApply').click();
  const added=count();
  check(added>0&&el('saveStatus').textContent==='Unsaved changes','Expected unsaved additions');
  el('undo').click();check(count()===0,'Undo failed');
  el('redo').click();check(count()===added,'Redo failed');
  el('contourWizard').click();
  await ask('keep it');
  el('helperClose').click();
  el('featureClose').click();
  const picker=el('personalTool');
  picker.selectedIndex=1;picker.dispatchEvent(new Event('change'));
  check(el('featureName').textContent==='Roadside Rows'&&el('helper').hidden,'Saved tool unavailable outside chat '+el('helperChat').lastChild.textContent+' '+picker.innerHTML);
  await wait(()=>el('featureOutput').querySelector('input')&&!el('featureOutput').inert,'spacing');
  el('contourWizard').click();
  await ask('set spacing to 17 m');
  check(el('featureOutput').querySelector('input').valueAsNumber===17,'Adjustment failed');
  await ask('remember these settings');
  await ask('assign Alt+3');
  await ask('Open Nearby Cleanup');
  el('helperClose').click();
  await preview();el('featureApply').click();
  check(count()<added,'No cleanup applied');
  el('undo').click();check(count()===added,'Cleanup undo failed');
  el('featureClose').click();
  el('contourWizard').click();
  await ask('Can you chart the width of my road?');
  check(!builds&&!/attempt/i.test(el('helperChat').lastChild.textContent),'Unexpected confirmation or build');
  check(el('helperChat').querySelector('details')?.textContent.includes('Plot road width'),'Tool details missing');
  el('helperChat').querySelector('.helperChoices button').click();
  await wait(()=>el('featureName').textContent==='Width chart'&&!el('helperReset').disabled,'build button');
  check(builds===1&&el('featureName').textContent==='Width chart','Custom tool missing '+el('helperChat').lastChild.textContent);
  el('helperClose').click();
  check(document.querySelector('.inspector canvas')&&!el('personalInspector').hidden,'Generated visual disappeared with chat');
  check(count()===added,'Chart changed the painting');
  el('contourWizard').click();workspace=true;
  await ask('Try 3 metres');
  check(!el('roadWidthEnabled').checked,'Changed before confirmation');
  check(!el('trialReview').hidden,'No width experiment');
  await ask('before');await ask('apply');
  check(!el('roadWidthEnabled').checked,'Applied hidden preview');
  await ask('after');await ask('apply');
  check(el('roadWidth').valueAsNumber===3&&el('roadWidthEnabled').checked,'Width confirmation failed');
  await ask('revert');
  check(!el('roadWidthEnabled').checked,'Width undo failed');
  await ask('new chat');
  const background=preset=>{
   el('farPreset').add(new Option(preset,preset));
   el('farPreset').value=preset;el('farPreset').onchange();
   camberFrame=false;el('openCamber').click();
  };
  background('elatia_360');
  await wait(()=>camberFrame&&forestRequest==='0','desert draft landscape');
  el('cbAngle').value='-4';el('cbAngle').oninput();el('cbSave').click();
  await wait(()=>savedBank?.[0]?.degrees===-4&&!el('cbClose').disabled,'save bank in draft');
  check(el('cbSave').disabled,'Save failed '+el('cbNotice').textContent);
  el('cbClose').click();background('forest_360');
  await wait(()=>camberFrame&&forestRequest==='1'&&el('cbCount').textContent==='1 edit','forest landscape and saved bank');
  el('cbClose').click();
  sessionStorage.secondPass='yes';window.onbeforeunload=null;location.reload();
 }catch(e){window.testResult=e.message}
});
'@ | Set-Content "$testDir\exercise.js" -Encoding Ascii
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:exe /platform:x64 /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$testDir\Microsoft.Web.WebView2.Core.dll" "/r:$testDir\Microsoft.Web.WebView2.WinForms.dll" "/out:$testDir\PersonalTools.exe" "$testDir\PersonalTools.cs"
if($LASTEXITCODE){throw 'Test compilation failed.'}
& "$testDir\PersonalTools.exe" $root "$testDir\exercise.js"
if($LASTEXITCODE){throw 'Personal tool test failed.'}
