# Run against BuildHost output or an extracted Windows package. This never
# launches the main editor, setup, a Python worker, a tunnel or the game.
param([Parameter(Mandatory=$true)][string]$App)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $App).Path
$testDir=Join-Path $PSScriptRoot ("..\.local\window-test-"+[Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($testDir)
foreach($name in @('Contour.exe','Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll')){
    Copy-Item -LiteralPath (Join-Path $root $name) -Destination $testDir
}
@'
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;

class PracticeTest {
 [STAThread] public static void Main(string[] args){
  var root=args[0];
  var type=Assembly.LoadFrom(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Contour.exe")).GetType("EditorExperiment",true);
  var files=new Dictionary<string,object>();
  files["workflow_ui.js"]=File.ReadAllText(Path.Combine(root,"ui","workflow_ui.js")).Replace(":'Save';",":'Save checkpoint';");
  files["app.js"]=File.ReadAllText(Path.Combine(root,"ui","app.js"))+
   "\nconst halfway=document.createElement('button');halfway.id='halfway';halfway.textContent='Halfway';"+
   "$('routeFinish').before(halfway);halfway.onclick=()=>jump(stage.length/2);";
  var form=new Form{Width=1400,Height=880};
  var preview=(UserControl)Activator.CreateInstance(type,root,files);
  preview.Dock=DockStyle.Fill;
  form.Controls.Add(preview);
  form.ShowInTaskbar=false;form.Opacity=0;
  form.Shown+=async(s,e)=>{
   try {
    await (System.Threading.Tasks.Task)type.GetMethod("Start").Invoke(preview,null);
    var view=(WebView2)type.GetField("browser",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(preview);
    var core=view.CoreWebView2;
    if(core.Settings.IsWebMessageEnabled||core.Settings.AreHostObjectsAllowed||view.AllowExternalDrop)
      throw new Exception("Unexpected native integration");
    var working=await core.ExecuteScriptAsync(@"(()=>{
      const el=id=>document.getElementById(id);
      el('halfway').click();
      return el('stage').selectedOptions[0]?.textContent.includes('Juniper Bend') &&
        el('saveDraft').textContent==='Save checkpoint' &&
        Math.abs(el('station').value-el('station').max/2)<1 &&
        !window.chrome?.webview && !window.RTCPeerConnection;
    })()");
    if(working!="true")throw new Exception("Check practice road, source changes and host isolation");
    await core.ExecuteScriptAsync("document.getElementById('editRoad').click()");
    for(int i=0;i<40;i++){
     await System.Threading.Tasks.Task.Delay(150);
     if(await core.ExecuteScriptAsync("!!document.querySelector('#roadFrame iframe[data-ready]')")=="true"){
      Console.WriteLine("Embedded practice editor, modified workflow, Halfway, native settings and Free Draw passed.");
      return;
     }
    }
    throw new Exception("Free Draw failed to open");
   }catch(Exception ex){Console.Error.WriteLine(ex);Environment.ExitCode=1;}
   finally{form.Close();}
  };
  Application.Run(form);
 }
}
'@ | Set-Content "$testDir\PracticeTest.cs" -Encoding Ascii
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:exe /platform:x64 /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$testDir\Microsoft.Web.WebView2.Core.dll" "/r:$testDir\Microsoft.Web.WebView2.WinForms.dll" "/out:$testDir\PracticeTest.exe" "$testDir\PracticeTest.cs"
if($LASTEXITCODE){throw 'Practice window test failed to compile.'}
& "$testDir\PracticeTest.exe" $root
if($LASTEXITCODE){throw 'Practice window test failed.'}
