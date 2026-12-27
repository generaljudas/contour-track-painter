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
     if(result=="\"passed\""){Console.WriteLine("New Track sources, Free Draw, road commands, project menu, header alignment, conversation, paired buttons, native controls, stale preview, discard, apply, undo, redo, keep, reopen, cleanup, chart, reload, shortcut, saved spacing, Plan and Driver experiments passed.");return;}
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
const localFetch=window.fetch;
let builds=0,workspace=false,plans=0;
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
  const {method}=JSON.parse(options.body);
  if(method==='showcase.list')return Response.json({result:[{id:'preview',title:'El Habal - La Noria',distance_km:6.2}]});
  if(method==='camber.list')return Response.json({result:[]});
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
  if(sessionStorage.tryPlants){
   await wait(()=>count()===240,'Autofill fixture');
   el('contourWizard').click();el('helperExperiments').click();
   const frame=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
   const map=()=>el('map').toDataURL();
   await frame();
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
  project.click();el('newTrack').click();
  await wait(()=>el('showcaseChoice').value,'Showcase choices');
  for(const radio of el('trackSources').elements){
   radio.focus();radio.click();
   const panels=document.querySelectorAll('.track-detail section:not([hidden])');
   check(panels.length===1&&panels[0].id===radio.getAttribute('aria-controls'),'Track source selection');
   for(const button of panels[0].querySelectorAll('button')){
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
  child('demo').click();child('enterRide').click();
  check(!child('ride').hidden&&child('drive').width>0,'Bank in 3D');
  const confirmBefore=window.confirm;
  window.confirm=()=>false;el('roadBack').click();
  check(drawing()&&!child('ride').hidden,'Lost sketch on cancel');
  window.confirm=()=>true;el('roadBack').click();window.confirm=confirmBefore;
  check(el('newTrackDialog').open&&!el('roadEditor').open,'Return to New Track');
  el('newTrackDialog').close();
  await ask('Open Free Draw');
  check(drawing()&&el('roadName').value===''&&el('roadBack').textContent==='Back to painting','Wizard new sketch');
  el('roadBack').click();
  await ask('Open Bank in 3D');
  check(drawing()&&!child('ride').hidden&&!el('roadCamber').hidden,'Wizard bank tool');
  el('roadBack').click();
  await ask('Open Camber in 3D');
  check(el('camber').open&&!el('cbPicker').hidden,'Wizard installed camber');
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
  sessionStorage.secondPass='yes';window.onbeforeunload=null;location.reload();
 }catch(e){window.testResult=e.message}
});
'@ | Set-Content "$testDir\exercise.js" -Encoding Ascii
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:exe /platform:x64 /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$testDir\Microsoft.Web.WebView2.Core.dll" "/r:$testDir\Microsoft.Web.WebView2.WinForms.dll" "/out:$testDir\PersonalTools.exe" "$testDir\PersonalTools.cs"
if($LASTEXITCODE){throw 'Test compilation failed.'}
& "$testDir\PersonalTools.exe" $root "$testDir\exercise.js"
if($LASTEXITCODE){throw 'Personal tool test failed.'}
