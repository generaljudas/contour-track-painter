using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Threading;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class ContourWindow : Form {
    const string ApplicationMutex = @"Local\ContourTrackPainter-v1";
    [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr window, int command);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    readonly WebView2 view = new WebView2();
    readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue };
    readonly Dictionary<int, TaskCompletionSource<Dictionary<string,object>>> pending = new Dictionary<int, TaskCompletionSource<Dictionary<string,object>>>();
    Process worker;
    EditorExperiment experiment, preparingExperiment;

    void LayoutEditor(){
        if(WindowState==FormWindowState.Minimized||ClientSize.Width<1)return;
        int width=ClientSize.Width-Math.Min(384,ClientSize.Width*39/100);
        var previewBounds=new System.Drawing.Rectangle(0,0,width,ClientSize.Height);
        if(preparingExperiment!=null)preparingExperiment.Bounds=previewBounds;
        if(experiment!=null)experiment.Bounds=previewBounds;
        int left=experiment==null?0:width;
        view.SetBounds(left,0,ClientSize.Width-left,ClientSize.Height);
    }
    void ReturnToPainting(){
        var previous=experiment;
        var pendingView=preparingExperiment;
        experiment=preparingExperiment=null;
        LayoutEditor();
        view.BringToFront();
        if(previous!=null)previous.Dispose();
        if(pendingView!=null)pendingView.Dispose();
    }
    async Task PreviewEditor(Dictionary<string,object> files,CoreWebView2 core){
        EditorExperiment next=null;
        try {
            next=new EditorExperiment(root,files);
            preparingExperiment=next;
            // Initialize behind the existing view. A failed revision never replaces it.
            Controls.Add(next);
            next.SendToBack();
            LayoutEditor();
            await next.Start();
            if(next!=preparingExperiment||IsDisposed)return;
            var previous=experiment;
            experiment=next;preparingExperiment=null;
            LayoutEditor();next.BringToFront();
            if(previous!=null)previous.Dispose();
            core.PostWebMessageAsString("experiment-opened");
        }catch(Exception){
            if(IsDisposed||next!=preparingExperiment)return;
            preparingExperiment=null;
            if(next!=null)next.Dispose();
            core.PostWebMessageAsString("experiment-unavailable");
        }
    }
    readonly SemaphoreSlim requestWrites = new SemaphoreSlim(1,1);
    int sequence;
    bool allowClose, savingBeforeClose;
    readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    readonly DesktopUpdate updater = new DesktopUpdate(AppDomain.CurrentDomain.BaseDirectory);
    DesktopUpdate.Release release;
    string updateTicket;
    bool checkingUpdate, preparingUpdate, closeAfterDownload, applyingUpdate;
    CancellationTokenSource updateCancellation;
    string dataRoot, gameRoot;
    static bool forceSetup;

    Dictionary<string,object> SetupCommand(string python,string arguments) {
        var info=new ProcessStartInfo(python,"-B \""+Path.Combine(root,"bootstrap.py")+"\" "+arguments) {
            WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardOutput=true,RedirectStandardError=true,
            StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
        };
        using(var child=Process.Start(info)) {
            string output=child.StandardOutput.ReadToEnd(),error=child.StandardError.ReadToEnd();child.WaitForExit();
            if(String.IsNullOrWhiteSpace(output))throw new IOException("Setup could not start. Extract the complete Contour download. "+error);
            var result=json.Deserialize<Dictionary<string,object>>(output);
            if(child.ExitCode!=0 && result.ContainsKey("error"))throw new IOException(Convert.ToString(result["error"]));
            return result;
        }
    }

    void FirstRun(string python) {
        if(!Directory.Exists(Path.Combine(root,"engine"))) {
            dataRoot=Environment.GetEnvironmentVariable("CONTOUR_DATA")??Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ContourTrackPainter","Workspace");return;
        }
        var state=SetupCommand(python,"status");
        if(!forceSetup && state.ContainsKey("ready") && Convert.ToBoolean(state["ready"])) {
            dataRoot=Convert.ToString(state["workspace"]);gameRoot=Convert.ToString(state["game"]);return;
        }
        using(var setup=new Form()) {
            setup.Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            setup.Text="Contour setup";setup.Width=700;setup.Height=390;
            setup.StartPosition=FormStartPosition.CenterParent;setup.FormBorderStyle=FormBorderStyle.FixedDialog;setup.MaximizeBox=false;setup.MinimizeBox=false;
            var intro=new Label{Left=22,Top=18,Width=640,Height=48,Text="Contour includes its painting and build tools. Select your own ACR installation and a separate workspace for projects, drafts and builds. Setup does not change game files."};
            var game=new TextBox{Left=22,Top=98,Width=530,Text=state.ContainsKey("game")?Convert.ToString(state["game"]):""};
            if(game.Text.Length==0 && state.ContainsKey("candidates"))foreach(object value in (System.Collections.IEnumerable)state["candidates"]){game.Text=Convert.ToString(value);break;}
            var work=new TextBox{Left=22,Top=173,Width=530,Text=Convert.ToString(state["workspace"])};
            var chooseGame=new Button{Left=563,Top=96,Width=96,Text="Browse…"};
            var chooseWork=new Button{Left=563,Top=171,Width=96,Text="Browse…"};
            chooseGame.Click+=(sender,e)=>{using(var picker=new FolderBrowserDialog{Description="Choose the Assetto Corsa Rally Steam game folder",SelectedPath=game.Text}){if(picker.ShowDialog(setup)==DialogResult.OK)game.Text=picker.SelectedPath;}};
            chooseWork.Click+=(sender,e)=>{using(var picker=new FolderBrowserDialog{Description="Choose a separate Contour workspace",SelectedPath=work.Text}){if(picker.ShowDialog(setup)==DialogResult.OK)work.Text=picker.SelectedPath;}};
            var status=new Label{Left=22,Top=215,Width=640,Height=58,Text=state.ContainsKey("error")?Convert.ToString(state["error"]):"Supported Steam build: 26756580. Workspaces need at least 2 GiB and 10% free; full track builds need more space."};
            var next=new Button{Left=470,Top=285,Width=190,Height=34,Text="Check setup & open Contour"};
            bool accepted=false;
            next.Click+=(sender,e)=>{next.Enabled=false;try{
                if(game.Text.Contains("\"")||work.Text.Contains("\""))throw new IOException("Select valid folder paths.");
                var command="configure --game \""+game.Text.TrimEnd('\\')+"\" --workspace \""+work.Text.TrimEnd('\\')+"\"";
                var result=SetupCommand(python,command);
                if(result.ContainsKey("link_confirmation")) {
                    string target=Convert.ToString(result["link_confirmation"]);
                    var choice=MessageBox.Show(setup,"ACR’s mods folder redirects to:\n\n"+target+
                        "\n\nUse this folder for Contour stages? Each installation still requires your review.",
                        "Use redirected ACR mods folder?",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2);
                    if(choice!=DialogResult.Yes)return;
                    result=SetupCommand(python,command+" --approve-mod-target \""+target.TrimEnd('\\')+"\"");
                    if(result.ContainsKey("link_confirmation"))throw new IOException("Check setup again to review the current mods folder.");
                }
                dataRoot=Convert.ToString(result["workspace"]);gameRoot=Convert.ToString(result["game"]);accepted=true;setup.Close();
            }catch(Exception ex){status.Text=ex.Message;}finally{next.Enabled=true;}};
            setup.Controls.AddRange(new Control[]{intro,new Label{Left=22,Top=76,Width=500,Text="Assetto Corsa Rally game folder"},game,chooseGame,new Label{Left=22,Top=150,Width=500,Text="Workspace (kept when the app is updated)"},work,chooseWork,status,next});
            setup.ShowDialog(this);
            if(!accepted)throw new OperationCanceledException("Setup cancelled. Your existing projects and game files are unchanged.");
        }
    }

    public ContourWindow() {
        Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Text = "Contour Track Painter";
        Width = 1440; Height = 960; MinimumSize = new System.Drawing.Size(850,600);
        StartPosition = FormStartPosition.CenterScreen;
        Controls.Add(view);
        ClientSizeChanged+=(s,e)=>LayoutEditor();
        LayoutEditor();
        Load += async (s,e) => {
            try { await Initialize(); }
            catch(OperationCanceledException) {allowClose=true;Close();}
            catch(Exception ex) {
                if(ex is WebView2RuntimeNotFoundException) {
                    string message="Contour needs Microsoft Edge WebView2 Runtime. Install it from Microsoft's official page, then reopen Contour. Your projects are safe.";
                    if(MessageBox.Show(message+"\n\nOpen the official download page?","WebView2 required",MessageBoxButtons.YesNo,MessageBoxIcon.Information)==DialogResult.Yes)
                        Process.Start(new ProcessStartInfo("https://developer.microsoft.com/microsoft-edge/webview2/"){UseShellExecute=true});
                } else MessageBox.Show(ex.Message,"Contour startup");
                allowClose=true;Close();
            }
        };
        FormClosed += (s,e) => {
            if(worker!=null && !worker.HasExited) {
                worker.StandardInput.Close();
                if(applyingUpdate)worker.WaitForExit(2000);
            }
            updater.Discard(updateTicket);
        };
        FormClosing += async (s,e) => {
            if(preparingUpdate) {
                e.Cancel=true;closeAfterDownload=true;updateCancellation.Cancel();return;
            }
            if(allowClose || view.CoreWebView2==null || worker==null || worker.HasExited)return;
            e.Cancel=true;
            if(savingBeforeClose)return;
            savingBeforeClose=true;
            try { await view.CoreWebView2.ExecuteScriptAsync("window.contourClose()"); }
            catch(Exception ex) { OfferCloseWithoutSaving(ex.Message); }
        };
    }
    async Task Initialize() {
        string python = Environment.GetEnvironmentVariable("CONTOUR_PYTHON") ?? Path.Combine(root,"runtime","python","python.exe");
        if(!File.Exists(python))throw new FileNotFoundException("Contour's bundled worker is missing. Extract the complete download before opening Contour.",python);
        FirstRun(python);
        // A setup dialog may have been the first visible window (hidden launchers,
        // for example). Always reveal the editor after accepting setup.
        Show();
        Directory.CreateDirectory(dataRoot);
        var start = new ProcessStartInfo(python, "-u \"" + Path.Combine(root,"bridge.py") + "\"") {
            WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
        start.EnvironmentVariables["CONTOUR_DATA"]=dataRoot;
        if(!String.IsNullOrEmpty(gameRoot))start.EnvironmentVariables["CONTOUR_GAME_ROOT"]=gameRoot;
        if(Directory.Exists(Path.Combine(root,"engine")))start.EnvironmentVariables.Remove("ACR_STAGE_LAB");
        worker = Process.Start(start);
        worker.EnableRaisingEvents=true;
        worker.Exited += (s,e) => {
            if(IsDisposed)return;
            try {BeginInvoke((Action)(()=>{
                foreach(var task in pending.Values)task.TrySetException(new IOException("The editor worker stopped. Reopen Contour; your saved drafts are safe."));
                pending.Clear();
            }));}catch(InvalidOperationException) {}
        };
        worker.ErrorDataReceived += (s,e) => { if(e.Data!=null) File.AppendAllText(Path.Combine(dataRoot,"native-errors.log"),e.Data+Environment.NewLine); };
        worker.OutputDataReceived += (s,e) => {
            if(e.Data==null)return;
            try {
                var reply=json.Deserialize<Dictionary<string,object>>(e.Data);
                BeginInvoke((Action)(()=> {
                    int id=Convert.ToInt32(reply["id"]);
                    if(pending.ContainsKey(id)) { var task=pending[id]; pending.Remove(id); task.SetResult(reply); }
                }));
            } catch(Exception) {}
        };
        Directory.CreateDirectory(dataRoot);
        worker.BeginOutputReadLine();worker.BeginErrorReadLine();
        var environment = await CoreWebView2Environment.CreateAsync(null,Path.Combine(dataRoot,"native-profile"));
        await view.EnsureCoreWebView2Async(environment);
        var core=view.CoreWebView2;
        core.Settings.AreDefaultContextMenusEnabled=false;
        core.Settings.AreDevToolsEnabled=false;
        core.Settings.IsStatusBarEnabled=false;
        core.Settings.AreBrowserAcceleratorKeysEnabled=false;
        core.NewWindowRequested += (s,e)=>e.Handled=true;
        core.WebMessageReceived += async (s,e)=> {
            try {
                if(e.Source!="https://contour.local/")return;
                var message=json.Deserialize<Dictionary<string,object>>(e.WebMessageAsJson);
                string type=Convert.ToString(message["type"]);
                if(type=="experiment-close"){ReturnToPainting();return;}
                if(type=="experiment-open"){
                    if(preparingExperiment==null)await PreviewEditor((Dictionary<string,object>)message["files"],core);
                    return;
                }
                if(type=="update-check" && !checkingUpdate && updater.Available) {
                    checkingUpdate=true;
                    try {
                        release=await updater.Check();
                        if(release!=null && !IsDisposed) UpdateStatus("available",release.Version);
                    } catch(Exception) { /* Offline startup is normal. */ }
                }
                if(type=="update-prepare" && release!=null && !preparingUpdate) await PrepareUpdate();
                if(type=="update-install" && updateTicket!=null && !savingBeforeClose) {
                    try {
                        var pins=Path.Combine(dataRoot,"stage-protection.json");
                        if((File.Exists(pins) || File.Exists(pins+".sha256")) &&
                           !updater.Includes(updateTicket,"stage_protection.py") &&
                           MessageBox.Show(this,
                               "This update lacks the checks that protect your starred drafts and stage installs.\n\n"+
                               "Your workspace files will stay in place, but the new editor may let you overwrite a protected stage.\n\n"+
                               "Install the update anyway?",
                               "Stage protection unavailable",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,
                               MessageBoxDefaultButton.Button2)!=DialogResult.Yes) {
                            UpdateStatus("deferred","Update postponed. Your stage protections are still active.");
                            return;
                        }
                        updater.Begin(updateTicket,null);
                        updateTicket=null;applyingUpdate=true;allowClose=true;Close();
                    } catch(Exception ex) { UpdateStatus("error",ex.Message); }
                }
                if(type=="pick-lidar") {
                    using(var picker=new OpenFileDialog()) {
                        picker.Title="Open neighbouring ground tiles or one point cloud";
                        picker.Filter="LiDAR ground tiles or point cloud|*.tif;*.tiff;*.las;*.laz";
                        picker.CheckFileExists=true;picker.Multiselect=true;picker.RestoreDirectory=true;
                        if(picker.ShowDialog(this)==DialogResult.OK)
                            await core.ExecuteScriptAsync("window.contourLidarPicked("+json.Serialize(picker.FileNames)+")");
                    }
                }
                if(type=="open-free-draw") {
                    string openError=null;
                    try {
                        string sketch=Path.Combine(root,"free-draw","index.html");
                        if(!File.Exists(sketch)) throw new IOException("Free Draw is missing. Extract the complete Contour download.");
                        Process.Start(new ProcessStartInfo(sketch){UseShellExecute=true});
                    } catch(Exception ex) {
                        openError=ex.Message;
                    }
                    if(openError!=null) await core.ExecuteScriptAsync("window.contourFreeDrawOpenError("+json.Serialize(openError)+")");
                }
                if(type=="pick-guide") {
                    using(var picker=new OpenFileDialog()) {
                        picker.Title="Follow a GPX route";
                        picker.Filter="GPS track or route|*.gpx";
                        picker.CheckFileExists=true;picker.RestoreDirectory=true;
                        if(picker.ShowDialog(this)==DialogResult.OK)
                            await core.ExecuteScriptAsync("window.contourGuidePicked("+json.Serialize(picker.FileName)+")");
                    }
                }
                if(type=="pick-loading-photo") {
                    string path=null;
                    using(var picker=new OpenFileDialog()) {
                        picker.Title="Choose a loading photo";
                        picker.InitialDirectory=Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
                        picker.Filter="Photos (*.png;*.jpg;*.jpeg;*.webp)|*.png;*.jpg;*.jpeg;*.webp";
                        picker.CheckFileExists=true;
                        picker.Multiselect=false;
                        picker.RestoreDirectory=true;
                        if(picker.ShowDialog(this)==DialogResult.OK) path=picker.FileName;
                    }
                    await core.ExecuteScriptAsync("window.contourLoadingPhotoPicked("+json.Serialize(message["request"])+","+json.Serialize(path)+")");
                }
                if(type=="close-ready") {allowClose=true;Close();}
                if(type=="close-cancelled") savingBeforeClose=false;
                if(type=="close-error") OfferCloseWithoutSaving(Convert.ToString(message["message"]));
                if(type=="stage-title") {
                    string name=Convert.ToString(message["name"]);
                    if(!String.IsNullOrWhiteSpace(name) && name.Length<=120)Text="Contour Track Painter - "+name;
                }
            }catch(Exception) {savingBeforeClose=false;}
        };
        core.NavigationStarting += (s,e)=> {
            if(!e.Uri.StartsWith("https://contour.local/"))e.Cancel=true;
            else if(experiment!=null||preparingExperiment!=null)ReturnToPainting();
        };
        core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
        core.WebResourceRequested += async (s,e)=> {
            var defer=e.GetDeferral();
            try {
                var uri=new Uri(e.Request.Uri);
                if(uri.Host!="contour.local") {e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(),403,"Forbidden","");return;}
                if(!uri.AbsolutePath.StartsWith("/api/")) {
                    string name=uri.AbsolutePath=="/"?"index.html":uri.AbsolutePath.TrimStart('/');
                    if(name.IndexOf('/')>=0 || name.IndexOf('\\')>=0 || !File.Exists(Path.Combine(root,"ui",name))) {
                        e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(),404,"Missing","");return;
                    }
                    string type=name.EndsWith(".js")?"text/javascript":name.EndsWith(".css")?"text/css":"text/html; charset=utf-8";
                    e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(File.ReadAllBytes(Path.Combine(root,"ui",name))),200,"OK","Content-Type: "+type+"; charset=utf-8\r\nCache-Control: no-store");
                } else {
                    int id=++sequence;
                    var wait=new TaskCompletionSource<Dictionary<string,object>>();
                    pending[id]=wait;
                    Dictionary<string,object> result;
                    try {
                        // Forward the UTF-8 body without decoding and re-encoding large paintings on the UI thread.
                        using(var content=e.Request.Content)
                        using(var body=new MemoryStream()) {
                            if(content!=null)content.CopyTo(body);
                            body.Position=0;
                            var header=Encoding.UTF8.GetBytes(json.Serialize(new {id=id,method=e.Request.Method,url=uri.PathAndQuery,body_bytes=body.Length})+"\n");
                            await requestWrites.WaitAsync();
                            try {
                                var input=worker.StandardInput.BaseStream;
                                await input.WriteAsync(header,0,header.Length);
                                await body.CopyToAsync(input);
                                await input.FlushAsync();
                            } finally {requestWrites.Release();}
                        }
                        result=await wait.Task;
                    } finally {pending.Remove(id);}
                    e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(Convert.FromBase64String((string)result["data"])),Convert.ToInt32(result["status"]),"Response","Content-Type: "+result["kind"]+"\r\nCache-Control: no-store");
                }
            } catch(Exception ex) {e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(Encoding.UTF8.GetBytes(json.Serialize(new {error=ex.Message}))),400,"Error","Content-Type: application/json");}
            finally {defer.Complete();}
        };
        core.DownloadStarting += (s,e)=> {
            string folder=Path.Combine(dataRoot,"exports");Directory.CreateDirectory(folder);
            e.ResultFilePath=Path.Combine(folder,DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+Path.GetFileName(e.ResultFilePath));
        };
        core.Navigate("https://contour.local/");
    }
    void UpdateStatus(string state,string detail) {
        view.CoreWebView2.PostWebMessageAsJson(json.Serialize(new {type="desktop-update",state,detail}));
    }
    async Task PrepareUpdate() {
        preparingUpdate=true;
        try {
            if(updateTicket==null) {
                updateCancellation=new CancellationTokenSource();
                UpdateStatus("downloading","");
                var progress=new Progress<int>(percent=>{
                    if(!IsDisposed && preparingUpdate)
                        UpdateStatus(percent<0?"verifying":"downloading",percent<0?"":percent+"%");
                });
                updateTicket=await updater.Prepare(release,progress,updateCancellation.Token);
            }
            if(!IsDisposed && !closeAfterDownload)UpdateStatus("ready",release.Version);
        } catch(Exception ex) {
            if(!IsDisposed)UpdateStatus("error",closeAfterDownload?"Update cancelled.":ex.Message);
        } finally {
            preparingUpdate=false;
            if(updateCancellation!=null)updateCancellation.Dispose();
            updateCancellation=null;
            if(closeAfterDownload && !IsDisposed) {
                closeAfterDownload=false;
                Close();
            }
        }
    }
    void OfferCloseWithoutSaving(string error) {
        var choice=MessageBox.Show(this,
            "Contour could not save this window's painting.\n\n"+error+
            "\n\nClose this window anyway? Unsaved changes in this window will be lost. Your saved drafts will remain available.\n\nChoose No to keep the window open so you can export your painting.",
            "Unable to save",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2);
        if(choice==DialogResult.Yes) { allowClose=true; Close(); }
        else savingBeforeClose=false;
    }
    static bool ActivateExisting() {
        var current=Process.GetCurrentProcess();
        string path=current.MainModule.FileName;
        string previous=Path.Combine(Path.GetDirectoryName(path),"Contour-pre-singleton.exe");
        Process best=null;
        var candidates=new List<Process>(Process.GetProcessesByName(current.ProcessName));
        candidates.AddRange(Process.GetProcessesByName("Contour-pre-singleton"));
        foreach(var p in candidates) {
            try {
                if(p.Id==current.Id)continue;
                string exe=p.MainModule.FileName;
                if(!String.Equals(exe,path,StringComparison.OrdinalIgnoreCase) && !String.Equals(exe,previous,StringComparison.OrdinalIgnoreCase))continue;
                if(p.MainWindowHandle==IntPtr.Zero)continue;
                if(best==null || p.StartTime>best.StartTime)best=p;
            } catch(Exception) {}
        }
        if(best==null)return false;
        ShowWindowAsync(best.MainWindowHandle,9);
        SetForegroundWindow(best.MainWindowHandle);
        return true;
    }
    [STAThread] static void Main(string[] args) {
        var updater=new DesktopUpdate(AppDomain.CurrentDomain.BaseDirectory);
        using(var updateGate=updater.Enter()) {
            if(updateGate==null) {ActivateExisting();return;}
            try {
                if(updater.RecoverIfPending())return;
                updater.FinishStartup(args);
                RunEditor(args);
            } catch(Exception ex) {MessageBox.Show(ex.Message,"Contour startup");}
            finally {updateGate.ReleaseMutex();}
        }
    }
    static void RunEditor(string[] args) {
        forceSetup=args.Length==1 && args[0]=="--setup";
        bool first;
        string mutex=ApplicationMutex;
        using(var gate=new Mutex(true,mutex,out first)) {
            if(!first) {
                if(args.Length==1 && args[0]=="--singleton-check")return;
                // Another copy may still be creating its first window.
                for(int i=0;i<30;i++){if(ActivateExisting())break;Thread.Sleep(100);}
                return;
            }
            // Detect older running versions that predate the mutex.
            if(ActivateExisting())return;
            if(args.Length==1 && args[0]=="--singleton-check") {Thread.Sleep(3000);return;}
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new ContourWindow());
        }
    }
}

