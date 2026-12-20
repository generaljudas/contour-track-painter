using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// Never navigate ContourWindow to generated content. This window has no Python
// worker, editor profile, host objects, update handlers or WebMessage listener.
sealed class EditorExperiment : Form {
    readonly WebView2 browser=new WebView2();
    readonly Dictionary<string,string> content=new Dictionary<string,string>();
    readonly string origin="https://"+Guid.NewGuid().ToString("N")+".invalid";
    readonly Label banner=new Label();
    const string Policy="default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self'; base-uri 'none'; form-action 'none'; worker-src 'none'; connect-src 'none'";
    public EditorExperiment(string root,Dictionary<string,object> files) {
        Text="Contour  /  My version";
        Width=1320;Height=880;StartPosition=FormStartPosition.CenterScreen;
        banner.Dock=DockStyle.Top;banner.Height=40;
        banner.BackColor=System.Drawing.Color.FromArgb(255,217,134);
        banner.TextAlign=System.Drawing.ContentAlignment.MiddleCenter;
        banner.Text="PRACTICE ONLY   /   AI-generated editor. Never enter private information. Close this window to return to your painting.";
        browser.Dock=DockStyle.Fill;
        browser.AllowExternalDrop=false;
        Controls.Add(browser);Controls.Add(banner);
        var allowed=new HashSet<string>{"index.html","style.css","app.js","map.js","navigation.js","shortcuts.js","layers_ui.js","road_editor.js","workflow_ui.js"};
        foreach(var pair in files) {
            var value=pair.Value as string;
            if(!allowed.Contains(pair.Key)||value==null||value.Length>150000)throw new InvalidDataException();
        }
        foreach(var path in Directory.GetFiles(Path.Combine(root,"ui"))) {
            var name=Path.GetFileName(path);
            if(name=="feature_engine.js"||!(name.EndsWith(".js")||name.EndsWith(".css")||name=="index.html"))continue;
            content["/"+name]=files.ContainsKey(name)?(string)files[name]:File.ReadAllText(path);
        }
        foreach(var name in new[]{"index.html","sketch.css","geometry.js","banking.js","drive-view.js","sketch.js","side-view.js","ride.js"})
            content["/api/free-draw/"+name]=File.ReadAllText(Path.Combine(root,"free-draw",name));
    }
    public async Task Start() {
        browser.CreationProperties=new CoreWebView2CreationProperties {
            UserDataFolder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ContourTrackPainter","practice-webview"),
            IsInPrivateModeEnabled=true
        };
        await browser.EnsureCoreWebView2Async();
        var core=browser.CoreWebView2;
        var settings=core.Settings;
        settings.AreHostObjectsAllowed=false;
        settings.IsWebMessageEnabled=false;
        settings.AreDevToolsEnabled=false;
        settings.IsPasswordAutosaveEnabled=false;
        settings.IsGeneralAutofillEnabled=false;
        settings.AreBrowserAcceleratorKeysEnabled=false;
        settings.AreDefaultContextMenusEnabled=false;
        settings.AreDefaultScriptDialogsEnabled=false;
        core.NewWindowRequested+=(s,e)=>e.Handled=true;
        core.LaunchingExternalUriScheme+=(s,e)=>e.Cancel=true;
        core.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
        core.DownloadStarting+=(s,e)=>e.Cancel=true;
        core.NavigationStarting+=(s,e)=>e.Cancel=e.Uri!=origin+"/?stage=practice";
        core.FrameNavigationStarting+=(s,e)=>e.Cancel=e.Uri!=origin+"/api/free-draw/index.html";
        core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All,CoreWebView2WebResourceRequestSourceKinds.All);
        core.WebResourceRequested+=(s,e)=>{
            string body;
            var url=new Uri(e.Request.Uri);
            var name=url.AbsolutePath=="/"?"/index.html":url.AbsolutePath;
            if(e.Request.Method!="GET"||url.GetLeftPart(UriPartial.Authority)!=origin||!content.TryGetValue(name,out body)){
                e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(),403,"Forbidden","");return;
            }
            string mime=name.EndsWith(".js")?"text/javascript":name.EndsWith(".css")?"text/css":"text/html";
            e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(Encoding.UTF8.GetBytes(body)),200,"OK",
                "Content-Type: "+mime+"; charset=utf-8\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nContent-Security-Policy: "+Policy+
                "\r\nPermissions-Policy: camera=(), microphone=(), geolocation=(), display-capture=(), fullscreen=(), clipboard-read=(), clipboard-write=()");
        };
        await core.CallDevToolsProtocolMethodAsync("Page.setInterceptFileChooserDialog","{\"enabled\":true}");
        await core.AddScriptToExecuteOnDocumentCreatedAsync(content["/editor_practice.js"]);
        var loaded=new TaskCompletionSource<bool>();
        core.NavigationCompleted+=(s,e)=>loaded.TrySetResult(e.IsSuccess);
        core.Navigate(origin+"/?stage=practice");
        if(await Task.WhenAny(loaded.Task,Task.Delay(9000))!=loaded.Task||!await loaded.Task)
            throw new InvalidDataException("Preview navigation failed.");
        for(int i=0;i<35&&!IsDisposed;i++) {
            if(await core.ExecuteScriptAsync("document.body && !document.body.classList.contains('at-start') && !!document.querySelector('#map')")=="true")return;
            await Task.Delay(150);
        }
        throw new InvalidDataException("Editor did not load.");
    }
}
