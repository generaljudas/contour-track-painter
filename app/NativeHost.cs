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
    readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 100000000 };
    readonly Dictionary<int, TaskCompletionSource<Dictionary<string,object>>> pending = new Dictionary<int, TaskCompletionSource<Dictionary<string,object>>>();
    Process worker;
    readonly SemaphoreSlim requestWrites = new SemaphoreSlim(1,1);
    int sequence;
    bool allowClose, savingBeforeClose;
    readonly string root = AppDomain.CurrentDomain.BaseDirectory;

    public ContourWindow() {
        Text = "Contour Track Painter";
        Width = 1440; Height = 960; MinimumSize = new System.Drawing.Size(850,600);
        StartPosition = FormStartPosition.CenterScreen;
        Controls.Add(view); view.Dock = DockStyle.Fill;
        Load += async (s,e) => {
            try { await Initialize(); }
            catch(Exception ex) { MessageBox.Show(ex.ToString(),"Contour startup"); Close(); }
        };
        FormClosed += (s,e) => { if(worker!=null && !worker.HasExited) worker.StandardInput.Close(); };
        FormClosing += async (s,e) => {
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
        if(!File.Exists(python))throw new FileNotFoundException("Configure CONTOUR_PYTHON for the development worker. Standalone runtime packaging is not available yet. See docs/development.md.",python);
        var start = new ProcessStartInfo(python, "-u \"" + Path.Combine(root,"bridge.py") + "\"") {
            WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
        worker = Process.Start(start);
        worker.EnableRaisingEvents=true;
        worker.Exited += (s,e) => {
            if(IsDisposed)return;
            try {BeginInvoke((Action)(()=>{
                foreach(var task in pending.Values)task.TrySetException(new IOException("The editor worker stopped. Reopen Contour; your saved drafts are safe."));
                pending.Clear();
            }));}catch(InvalidOperationException) {}
        };
        worker.ErrorDataReceived += (s,e) => { if(e.Data!=null) File.AppendAllText(Path.Combine(root,"local","native-errors.log"),e.Data+Environment.NewLine); };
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
        Directory.CreateDirectory(Path.Combine(root,"local"));
        worker.BeginOutputReadLine();worker.BeginErrorReadLine();
        var environment = await CoreWebView2Environment.CreateAsync(null,Path.Combine(root,"local","native-profile"));
        await view.EnsureCoreWebView2Async(environment);
        var core=view.CoreWebView2;
        core.Settings.AreDefaultContextMenusEnabled=false;
        core.Settings.AreDevToolsEnabled=false;
        core.Settings.IsStatusBarEnabled=false;
        core.Settings.AreBrowserAcceleratorKeysEnabled=false;
        core.NewWindowRequested += (s,e)=>e.Handled=true;
        core.WebMessageReceived += async (s,e)=> {
            try {
                var message=json.Deserialize<Dictionary<string,object>>(e.WebMessageAsJson);
                string type=Convert.ToString(message["type"]);
                if(type=="pick-lidar") {
                    using(var picker=new OpenFileDialog()) {
                        picker.Title="Select a LiDAR ground-elevation GeoTIFF";
                        picker.Filter="LiDAR ground GeoTIFF (*.tif;*.tiff)|*.tif;*.tiff";
                        picker.CheckFileExists=true;picker.Multiselect=false;
                        if(picker.ShowDialog(this)==DialogResult.OK)
                            await core.ExecuteScriptAsync("window.contourLidarPicked("+json.Serialize(picker.FileName)+")");
                    }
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
        core.NavigationStarting += (s,e)=> {if(!e.Uri.StartsWith("https://contour.local/"))e.Cancel=true;};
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
                    e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(File.ReadAllBytes(Path.Combine(root,"ui",name))),200,"OK","Content-Type: "+type+"\r\nCache-Control: no-store");
                } else {
                    object body=null;
                    if(e.Request.Content!=null)using(var reader=new StreamReader(e.Request.Content)) { string raw=reader.ReadToEnd();if(raw.Length>0)body=json.DeserializeObject(raw); }
                    int id=++sequence;var wait=new TaskCompletionSource<Dictionary<string,object>>();pending[id]=wait;
                    var payload=Encoding.UTF8.GetBytes(json.Serialize(new {id=id,method=e.Request.Method,url=uri.PathAndQuery,body=body})+"\n");
                    await requestWrites.WaitAsync();
                    try {
                        await worker.StandardInput.BaseStream.WriteAsync(payload,0,payload.Length);
                        await worker.StandardInput.BaseStream.FlushAsync();
                    } finally {requestWrites.Release();}
                    var result=await wait.Task;
                    e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(Convert.FromBase64String((string)result["data"])),Convert.ToInt32(result["status"]),"Response","Content-Type: "+result["kind"]+"\r\nCache-Control: no-store");
                }
            } catch(Exception ex) {e.Response=core.Environment.CreateWebResourceResponse(new MemoryStream(Encoding.UTF8.GetBytes(json.Serialize(new {error=ex.Message}))),400,"Error","Content-Type: application/json");}
            finally {defer.Complete();}
        };
        core.DownloadStarting += (s,e)=> {
            string folder=Path.Combine(root,"local","exports");Directory.CreateDirectory(folder);
            e.ResultFilePath=Path.Combine(folder,DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+Path.GetFileName(e.ResultFilePath));
        };
        core.Navigate("https://contour.local/");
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
        bool first;
        using(var gate=new Mutex(true,ApplicationMutex,out first)) {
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

