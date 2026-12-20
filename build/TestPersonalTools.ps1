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
     if(result=="\"passed\""){Console.WriteLine("Plan preview, discard, apply, undo, redo, keep, reopen, cleanup, reload, shortcut and saved spacing passed.");return;}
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
addEventListener('DOMContentLoaded',async()=>{
 const el=id=>document.getElementById(id);
 const count=()=>parseInt(el('changes').textContent);
 const check=(ok,message)=>{if(!ok)throw Error(message)};
 const wait=async(fn,name)=>{
  for(let i=0;i<120;i++){
   if(fn())return;
   await new Promise(resolve=>setTimeout(resolve,40));
  }
  throw Error('Waiting for '+name+' '+el('featureStatus')?.textContent+' '+el('status')?.textContent);
 };
 const preview=async()=>{
  await wait(()=>!el('featureOutput').inert&&el('featureOutput').querySelector('button'),'preview button');
  el('featureOutput').querySelector('button').click();
  await wait(()=>!el('featurePainting').hidden,'review');
 };
 try{
  await wait(()=>el('currentRoute')?.textContent.includes('Local fixture'),'stage');
  if(sessionStorage.secondPass){
   document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'3',code:'Digit3',altKey:true,bubbles:true}));
   await wait(()=>el('featureOutput')?.querySelector('input')&&!el('featureOutput').inert,'shortcut');
   check(el('featureOutput').querySelector('input').valueAsNumber===17,'Lost saved spacing');
   check(count()===0,'A tool ran an edit without review');
   window.testResult='passed';return;
  }
  el('contourWizard').click();
  await wait(()=>el('labTools')&&!el('labTools').hidden,'personal tools');
  el('labTools').click();
  const example=title=>Array.from(el('featureGallery').children).find(b=>b.textContent.includes(title)).click();
  example('Roadside Rows');
  await preview();
  check(count()===0&&el('undo').disabled,'Preview changed the painting');
  el('featureDiscard').click();
  check(count()===0&&el('featurePainting').hidden,'Discard failed');
  await preview();
  el('featureApply').click();
  const added=count();
  check(added>0&&el('saveStatus').textContent==='Unsaved changes','Expected unsaved additions');
  el('undo').click();check(count()===0,'Undo failed');
  el('redo').click();check(count()===added,'Redo failed');
  await wait(()=>!el('featureKeep').disabled,'keep button');
  el('featureKeep').click();
  el('featureClear').click();
  el('featureSaved').querySelector('button').click();
  check(el('featureName').textContent==='Roadside Rows','Saved tool unavailable');
  await wait(()=>el('featureOutput').querySelector('input')&&!el('featureOutput').inert,'spacing');
  const spacing=el('featureOutput').querySelector('input');
  spacing.value=17;spacing.dispatchEvent(new Event('change'));
  await wait(()=>!el('featureSettings').hidden,'settings');
  el('featureSettings').click();
  el('featureClear').click();example('Nearby Cleanup');
  await preview();el('featureApply').click();
  check(count()<added,'No cleanup applied');
  el('undo').click();check(count()===added,'Cleanup undo failed');
  el('featureClear').click();
  const binding=el('featureSaved').querySelector('select');
  binding.value='3';binding.dispatchEvent(new Event('change'));
  sessionStorage.secondPass='yes';window.onbeforeunload=null;location.reload();
 }catch(e){window.testResult=e.message}
});
'@ | Set-Content "$testDir\exercise.js" -Encoding Ascii
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:exe /platform:x64 /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$testDir\Microsoft.Web.WebView2.Core.dll" "/r:$testDir\Microsoft.Web.WebView2.WinForms.dll" "/out:$testDir\PersonalTools.exe" "$testDir\PersonalTools.cs"
if($LASTEXITCODE){throw 'Test compilation failed.'}
& "$testDir\PersonalTools.exe" $root "$testDir\exercise.js"
if($LASTEXITCODE){throw 'Personal tool test failed.'}
