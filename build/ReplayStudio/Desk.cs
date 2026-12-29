using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class ReplayDesk : Form
{
    const string Address = "https://studio.contour.local/";
    readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    readonly HashSet<string> galleries = new HashSet<string>();
    readonly HashSet<string> projects = new HashSet<string>();
    Dictionary<string,string> config;
    Process worker;
    bool recording, closeAllowed;
    string smokePath;

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        var desk = new ReplayDesk();
        if (args.Length == 2 && args[0] == "--smoke") {
            desk.smokePath = args[1];
            desk.ShowInTaskbar = false;
            desk.StartPosition = FormStartPosition.Manual;
            desk.Location = new Point(-30000, -30000);
        }
        Application.Run(desk);
    }

    ReplayDesk()
    {
        Text = "Contour Replay Studio";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode = AutoScaleMode.Dpi;
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(1280, 850);
        MinimumSize = new Size(845, 580);
        Controls.Add(view);
        Shown += async (s,e) => {
            try { await StartDesk(); }
            catch (Exception ex) {
                if (smokePath==null) MessageBox.Show(ex.Message, Text);
                Environment.ExitCode=1;
                Close();
            }
        };
        FormClosing += async (s,e) => {
            if (worker != null) {
                e.Cancel=true;
                if(smokePath==null)MessageBox.Show(recording?"Stop recording before closing.":"Wait for the open operation to finish.",Text);
            }
            else if (smokePath==null && !closeAllowed && view.CoreWebView2 != null) {
                e.Cancel=true;
                if (await view.ExecuteScriptAsync("!!window.planChanged")=="true" &&
                    MessageBox.Show("Close without saving the shot list?",Text,MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
                closeAllowed=true;
                BeginInvoke((Action)Close);
            }
        };
    }

    async Task StartDesk()
    {
        config=json.Deserialize<Dictionary<string,string>>(File.ReadAllText(Path.Combine(root,"local.json")));
        string data=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ContourReplayStudio","WebView");
        var env=await CoreWebView2Environment.CreateAsync(null,data);
        await view.EnsureCoreWebView2Async(env);
        var web=view.CoreWebView2;
        web.Settings.AreDevToolsEnabled=false;
        web.Settings.AreDefaultContextMenusEnabled=false;
        web.Settings.AreBrowserAcceleratorKeysEnabled=false;
        web.Settings.IsStatusBarEnabled=false;
        web.Settings.AreHostObjectsAllowed=false;
        web.NewWindowRequested+=(s,e)=>{e.Handled=true;};
        web.NavigationStarting+=(s,e)=>{if(e.Uri!=Address)e.Cancel=true;};
        web.PermissionRequested+=(s,e)=>{e.State=CoreWebView2PermissionState.Deny;};
        web.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
        web.WebResourceRequested+=(s,e)=>{
            if(e.Request.Uri!=Address){
                e.Response=env.CreateWebResourceResponse(new MemoryStream(),403,"Forbidden","");
                return;
            }
            var html=File.ReadAllBytes(Path.Combine(root,"desk.html"));
            e.Response=env.CreateWebResourceResponse(new MemoryStream(html),200,"OK","Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store");
        };
        web.WebMessageReceived+=async(s,e)=>{
            if(e.Source!=Address)return;
            try {await HandleMessage(json.Deserialize<Dictionary<string,object>>(e.WebMessageAsJson));}
            catch(Exception ex){Send(new{error=ex.Message});}
        };
        if(smokePath!=null)web.NavigationCompleted+=async(s,e)=>{
            try {
                for(int i=0;i<160;i++){
                    if(await view.ExecuteScriptAsync("!!window.readyForTest")=="true" && worker==null)break;
                    await Task.Delay(200);
                }
                string state=await view.ExecuteScriptAsync("window.smokeResult()");
                File.WriteAllText(smokePath,state);
                if(!state.Contains("\"ok\":true"))Environment.ExitCode=1;
            }catch{Environment.ExitCode=1;}
            Close();
        };
        web.Navigate(Address);
    }

    void Send(object data){view.CoreWebView2.PostWebMessageAsJson(json.Serialize(data));}

    async Task HandleMessage(Dictionary<string,object> msg)
    {
        string op=(string)msg["action"];
        if(smokePath!=null && op!="doctor" && op!="roads")throw new Exception("Read-only smoke test.");
        if(op=="stop"){
            if(worker!=null && recording && !worker.HasExited)worker.StandardInput.WriteLine("stop");
            return;
        }
        if(worker!=null)return;
        if(op=="open"){
            string file=(string)msg["path"];
            if(galleries.Contains(file) && (File.Exists(file)||Directory.Exists(file)))
                Process.Start(new ProcessStartInfo(file){UseShellExecute=true});
            return;
        }
        if(op=="addFolder" || op=="audioFolder"){
            using(var pick=new FolderBrowserDialog()){
                pick.Description=op=="audioFolder"?"Folder with matching process WAVs and .ready files":"Studio session or recording folder";
                pick.ShowNewFolderButton=false;
                if(pick.ShowDialog(this)!=DialogResult.OK)return;
                if(op=="audioFolder"){Send(new{audioFolder=pick.SelectedPath});return;}
                msg["directory"]=pick.SelectedPath;
                await Run(msg);
            }
            return;
        }
        if(op=="loadAngles" || op=="finish"){
            if(op=="finish"){
                if(!projects.Contains((string)msg["project"]))throw new Exception("Open the camera project first.");
                msg.Remove("file");
            }
            if(op=="loadAngles" || true.Equals(msg["revised"])){
                using(var pick=new OpenFileDialog{
                    Title=op=="loadAngles"?"Choose a local Multicam project":"Choose the cut saved from Multicam",
                    FileName=op=="loadAngles"?"angles.json":"",
                    Filter=op=="loadAngles"?"Multicam project|angles.json":"Saved cut|*.json"}){
                    if(pick.ShowDialog(this)!=DialogResult.OK)return;
                    msg["file"]=pick.FileName;
                }
            }
            await Run(msg);
            return;
        }
        if(op=="export" || op=="pickups"){
            string index=(string)msg["gallery"];
            if(String.IsNullOrWhiteSpace(index)){
                using(var pick=new OpenFileDialog{Filter="Review index|index.json",FileName="index.json"}){
                    if(pick.ShowDialog(this)!=DialogResult.OK)return;
                    index=pick.FileName;
                }
            }else{
                if(!galleries.Contains(index))throw new Exception("Choose a gallery made by this window.");
                index=Path.ChangeExtension(index,".json");
            }
            if(Path.GetFileName(index)!="index.json" || !File.Exists(index))throw new Exception("Choose a Studio index.json file.");
            msg["index"]=index;
            if(op=="export"){
                using(var pick=new OpenFileDialog{Filter="Selects|*.json",FileName="selects.json",Title="Choose the selects saved in Take review"}){
                    if(pick.ShowDialog(this)!=DialogResult.OK)return;
                    msg["selects"]=pick.FileName;
                }
            }
            await Run(msg);
            return;
        }
        if(op=="savePlan"){
            using(var pick=new SaveFileDialog{Filter="Shot list|*.json",FileName="reel.json",DefaultExt="json"}){
                if(pick.ShowDialog(this)==DialogResult.OK){
                    File.WriteAllText(pick.FileName,json.Serialize(msg["plan"]),new UTF8Encoding(false));
                    Send(new{wrote=pick.FileName});
                }
            }
            return;
        }
        if(op=="loadPlan" || op=="loadSession" || op=="clips" || op=="sync"){
            using(var pick=new OpenFileDialog{Multiselect=op=="clips",
                    Filter=op=="clips"?"Recordings|*.mkv;*.mp4;*.mov":op=="sync"?"Clock log|*.sync.csv":"JSON|*.json"}){
                if(op=="loadSession")pick.FileName="session.json";
                if(pick.ShowDialog(this)!=DialogResult.OK)return;
                if(op=="clips"){Send(new{clips=pick.FileNames});return;}
                if(op=="sync"){msg["action"]="marks";msg["sync"]=pick.FileName;}
                else {
                    if(new FileInfo(pick.FileName).Length>150000)throw new Exception("Choose a smaller Studio file.");
                    var data=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(pick.FileName));
                    if(op=="loadPlan"){msg["action"]="check";msg["plan"]=data;}
                    else {
                        if((string)data["format"]!="contour-replay-session/1" || Path.GetFileName(pick.FileName)!="session.json")
                            throw new Exception("Select the original Studio session.json file.");
                        Send(new{folder=Path.GetDirectoryName(pick.FileName),world=data["world"]});
                        return;
                    }
                }
            }
        }
        else if(op=="roll" || op=="status"){
            if(!msg.ContainsKey("handoff") || !true.Equals(msg["handoff"]))throw new Exception("Confirm the drive is over first.");
        }
        else if(op!="preview" && op!="prepare" && op!="remove" && op!="check" && op!="doctor" && op!="review" && op!="roads"
            && op!="coverage" && op!="direct" && op!="testEncoder"
            && op!="cover" && op!="inventory" && op!="assemble")
            throw new Exception("Unknown operation.");
        bool ok=await Run(msg);
        if(ok && op=="loadPlan")Send(new{plan=msg["plan"]});
    }

    async Task<bool> Run(Dictionary<string,object> request)
    {
        var info=new ProcessStartInfo(config["python"],"-I -B -u -X utf8 desk.py"){
            WorkingDirectory=config["source"],UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
            StandardErrorEncoding=Encoding.UTF8,StandardOutputEncoding=Encoding.UTF8
        };
        foreach(var item in config)if(item.Key.StartsWith("CONTOUR_",StringComparison.Ordinal))
            info.EnvironmentVariables[item.Key]=item.Value;
        var proc=new Process{StartInfo=info};
        bool error=false;
        try {
            worker=proc;
            recording=(string)request["action"]=="roll";
            Send(new{busy=true,recording=recording});
            proc.Start();
            var err=proc.StandardError.ReadToEndAsync();
            var bytes=Encoding.UTF8.GetBytes(json.Serialize(request)+"\n");
            await proc.StandardInput.BaseStream.WriteAsync(bytes,0,bytes.Length);
            proc.StandardInput.BaseStream.Flush();
            string line;
            while((line=await proc.StandardOutput.ReadLineAsync())!=null){
                var result=json.Deserialize<Dictionary<string,object>>(line);
                if(result.ContainsKey("gallery"))galleries.Add((string)result["gallery"]);
                if(result.ContainsKey("cuts"))galleries.Add((string)result["cuts"]);
                if(result.ContainsKey("project"))projects.Add((string)result["project"]);
                if(result.ContainsKey("board") && result["board"]!=null)galleries.Add((string)result["board"]);
                if(result.ContainsKey("movie")){
                    string movie=(string)result["movie"];
                    galleries.Add(movie);
                    galleries.Add(Path.GetDirectoryName(movie));
                }
                if(result.ContainsKey("error"))error=true;
                Send(result);
            }
            await Task.Run(()=>proc.WaitForExit());
            var details=await err;
            if(proc.ExitCode!=0 && !error)throw new Exception(String.IsNullOrWhiteSpace(details)?"Worker failed. Check the local runtime.":details);
            return !error;
        } finally {
            worker=null;
            recording=false;
            proc.Dispose();
            Send(new{busy=false});
        }
    }
}
