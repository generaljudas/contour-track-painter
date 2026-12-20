# Real desktop UI and QuickJS bundle with a disposable in-memory survey.
param([Parameter(Mandatory=$true)][string]$App)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $App).Path
$testDir=Join-Path $PSScriptRoot ("..\.local\tools-test-"+[Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($testDir)
foreach($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll')){
    Copy-Item -LiteralPath (Join-Path $root $name) -Destination $testDir
}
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
    var ui=Path.Combine(args[0],"ui");
    core.SetVirtualHostNameToFolderMapping("tools.invalid",ui,CoreWebView2HostResourceAccessKind.DenyCors);
    var fixture=File.ReadAllText(Path.Combine(ui,"editor_practice.js"))
      .Replace("#contourWizard, ","").Replace("Juniper Bend","Local fixture");
    await core.AddScriptToExecuteOnDocumentCreatedAsync(fixture+File.ReadAllText(args[1]));
    core.Navigate("https://tools.invalid/index.html?stage=practice");
    for(int i=0;i<200;i++){
     await Task.Delay(100);
     string result=await core.ExecuteScriptAsync("window.testResult");
     if(result=="\"passed\""){Console.WriteLine("Chat, native controls, stale preview, discard, apply, undo, redo, keep, reopen, cleanup, chart, reload, shortcut and saved spacing passed.");return;}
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
let builds=0;
window.fetch=async(url,options)=>{
 if(url!=='/api/helper')return localFetch(url,options);
 const data=JSON.parse(options.body);
 switch(data.action){
  case 'status':return Response.json({chat:true,coding:true,personalTools:1});
  case 'plan':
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
  await wait(()=>el('currentRoute')?.textContent.includes('Local fixture'),'stage');
  if(sessionStorage.secondPass){
   await wait(()=>el('personalTool')&&!el('personalTool').hidden,'toolbar at restart');
   check(!el('routeHalfway').hidden&&el('helper').hidden&&el('personalInspector').hidden,'Layout or startup failed');
   document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'3',code:'Digit3',altKey:true,bubbles:true}));
   await wait(()=>el('featureOutput')?.querySelector('input')&&!el('featureOutput').inert,'shortcut');
   check(el('featureOutput').querySelector('input').valueAsNumber===17,'Lost saved spacing');
   check(count()===0,'A tool ran an edit without review');
   window.testResult='passed';return;
  }
  el('contourWizard').click();
  const ask=async text=>{
   const n=el('helperChat').children.length;
   el('helperPrompt').value=text;
   el('helperPrompt').dispatchEvent(new Event('input'));
   el('helperForm').requestSubmit();
   await wait(()=>el('helperChat').children.length>=n+2,'answer to '+text);
   console.log(el('helperChat').lastChild.textContent);
  };
  check(el('helper').querySelectorAll('textarea,input,select').length===1,'Expected one composer');
  check(el('helper').querySelectorAll('button').length===2,'Unexpected wizard controls');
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
  check(!builds,'A request used an attempt without confirmation');
  await ask('yes');
  check(builds===1&&el('featureName').textContent==='Width chart','Custom tool missing '+el('helperChat').lastChild.textContent);
  el('helperClose').click();
  check(document.querySelector('.inspector canvas')&&!el('personalInspector').hidden,'Generated visual disappeared with chat');
  check(count()===added,'Chart changed the painting');
  sessionStorage.secondPass='yes';window.onbeforeunload=null;location.reload();
 }catch(e){window.testResult=e.message}
});
'@ | Set-Content "$testDir\exercise.js" -Encoding Ascii
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:exe /platform:x64 /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$testDir\Microsoft.Web.WebView2.Core.dll" "/r:$testDir\Microsoft.Web.WebView2.WinForms.dll" "/out:$testDir\PersonalTools.exe" "$testDir\PersonalTools.cs"
if($LASTEXITCODE){throw 'Test compilation failed.'}
& "$testDir\PersonalTools.exe" $root "$testDir\exercise.js"
if($LASTEXITCODE){throw 'Personal tool test failed.'}
