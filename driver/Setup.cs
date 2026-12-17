// Native Windows front end for one verified community stage.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("Contour Stage Setup")]
[assembly: AssemblyProduct("Contour Community Stages")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.5")]

internal sealed class Setup : Form {
    readonly Color green = Color.FromArgb(17, 85, 68);
    readonly Label heading = new Label(), message = new Label(), meta = new Label();
    readonly Button primary = new Button(), other = new Button(), close = new Button();
    readonly LinkLabel showFiles = new LinkLabel();
    readonly TextBox detail = new TextBox();
    readonly ProgressBar progress = new ProgressBar();
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly string folder = Path.Combine(Path.GetTempPath(), "Contour-"+Guid.NewGuid().ToString("N"));
    Process process;
    bool busy, canLaunch;
    string location, approval, selected, summary, exact;

    static string Hash(string path) {
        using (var sha = SHA256.Create())
        using (var file = File.OpenRead(path))
            return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }

    void Extract(string name, string expected) {
        var path = Path.Combine(folder, name);
#if MAINTENANCE
        File.Copy(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, name), path);
#else
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
            stream.CopyTo(file);
#endif
        if (Hash(path) != expected)
            throw new InvalidDataException("A required file has changed. Download the stage again.");
    }

    void Unpack() {
        Directory.CreateDirectory(folder);
        Extract("kit.zip", Pins.Kit);
        Extract("stage.recipe", Pins.Recipe);
#if MAINTENANCE
        File.Copy(Application.ExecutablePath, Path.Combine(folder, "Maintain.exe"));
#else
        Extract("Maintain.exe", Pins.Host);
#endif
        ZipFile.ExtractToDirectory(Path.Combine(folder, "kit.zip"), folder);
    }

    void SetText(Label field, int x, int y, int w, int h, float size, bool bold) {
        field.SetBounds(x, y, w, h);
        field.Font = new Font("Segoe UI", size, bold ? FontStyle.Bold : FontStyle.Regular);
        field.BackColor = Color.Transparent;
        Controls.Add(field);
    }

    void AddButton(Button button, string text, int x, int width) {
        button.Text = text;
        button.SetBounds(x, 476, width, 43);
        button.FlatStyle = FlatStyle.Flat;
        button.FlatAppearance.BorderColor = Color.FromArgb(179, 201, 194);
        button.BackColor = Color.White;
        button.ForeColor = green;
        button.Cursor = Cursors.Hand;
        Controls.Add(button);
    }

    Setup() {
        Text = Pins.Title+"  ·  Contour Stage Setup";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        Font = new Font("Segoe UI", 10);
        ClientSize = new Size(670, 544);
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        BackColor = Color.White;
        ForeColor = Color.FromArgb(21, 49, 42);
        Label name = new Label();
        SetText(name, 0, 0, 670, 81, 22, true);
        name.Padding = new Padding(26, 19, 0, 0);
        name.Text = Pins.Title;
        name.BackColor = Color.FromArgb(19, 59, 51);
        name.ForeColor = Color.White;
        SetText(meta, 0, 81, 670, 40, 10, true);
        meta.BackColor = name.BackColor;
        meta.ForeColor = Color.FromArgb(255, 213, 146);
        meta.Padding = new Padding(29, 2, 0, 0);
        meta.Text = "CONTOUR     /     ASSETTO CORSA RALLY     /     OFFLINE FREE PRACTICE";
        meta.BringToFront();
        SetText(heading, 26, 145, 620, 36, 16, true);
        SetText(message, 28, 192, 616, 88, 11, false);
        var panel = new Panel();
        panel.SetBounds(30, 284, 610, 137);
        panel.BackColor = Color.FromArgb(241, 246, 243);
        panel.Padding = new Padding(12, 10, 10, 10);
        Controls.Add(panel);
        detail.Dock = DockStyle.Fill;
        detail.ReadOnly = true;
        detail.Multiline = true;
        detail.ScrollBars = ScrollBars.None;
        detail.BackColor = Color.FromArgb(241, 246, 243);
        detail.BorderStyle = BorderStyle.None;
        detail.ForeColor = green;
        detail.Font = new Font("Segoe UI", 9);
        panel.Controls.Add(detail);
        SetText(showFiles, 29, 426, 560, 28, 9, false);
        showFiles.LinkColor = green;
        showFiles.Text = "Show exact file changes";
        showFiles.LinkClicked += delegate {
            bool expand = detail.Text == summary;
            detail.ScrollBars = expand ? ScrollBars.Vertical : ScrollBars.None;
            detail.Text = expand ? exact : summary;
            showFiles.Text = expand ? "Show summary" : "Show exact file changes";
        };
        progress.SetBounds(30, 445, 610, 6);
        progress.Style = ProgressBarStyle.Marquee;
        Controls.Add(progress);
        AddButton(close, "Cancel", 30, 105);
        AddButton(other, "Uninstall", 271, 150);
        AddButton(primary, "Continue", 433, 207);
        primary.BackColor = green;
        primary.ForeColor = Color.White;
        primary.Font = new Font("Segoe UI", 10, FontStyle.Bold);
        close.Click += delegate { Close(); };
        primary.Click += async delegate { await Advance(false); };
        other.Click += async delegate { await Advance(true); };
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if (busy) { e.Cancel = true; return; }
            if (process != null && !process.HasExited) {
                try { process.StandardInput.WriteLine("cancel"); process.StandardInput.Close(); }
                catch (IOException) { /* The worker closed its input. */ }
            }
        };
        Busy("Checking this download…");
    }

    void Busy(string text) {
        busy = true;
        progress.Visible = true;
        showFiles.Visible = false;
        primary.Visible = other.Visible = close.Enabled = false;
        heading.Text = text;
        message.Text = "Keep ACR closed until this finishes.";
        detail.Text = "Preparing "+Pins.Title+" for offline Free Practice. Keep this window open.";
    }

    void Idle() {
        busy = false;
        progress.Visible = false;
        close.Enabled = true;
        primary.Visible = true;
    }

    void Fail(Exception error) {
        Idle();
        primary.Visible = other.Visible = false;
        heading.Text = "Unable to continue";
        detail.ScrollBars = ScrollBars.Vertical;
        message.Text = "Keep ACR closed if a change was interrupted. Reopen this download to check recovery.";
        detail.Text = error.Message;
        close.Text = "Close";
    }

    async Task StartWorker() {
        try {
            await Task.Run((Action)Unpack);
            var info = new ProcessStartInfo(Path.Combine(folder, @"runtime\python\python.exe"),
                                            "-I -B worker.py");
            info.WorkingDirectory = folder;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.RedirectStandardOutput = info.RedirectStandardInput = true;
            info.StandardOutputEncoding = Encoding.UTF8;
            info.EnvironmentVariables["PATH"] = Path.Combine(folder, @"runtime\node")+";"+
                Environment.SystemDirectory+";"+Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0");
            process = Process.Start(info);
            await Receive();
        } catch (Exception error) { Fail(error); }
    }

    static string Caption(string action) {
        switch(action) {
        case "install": return "Install stage";
        case "uninstall": return "Uninstall stage";
        case "update": return "Update stage";
        case "repair": return "Verify and repair";
        case "recover": return "Recover";
        default: throw new InvalidDataException("Unknown stage action.");
        }
    }

    async Task Advance(bool remove) {
        if (busy) return;
        try {
            if (canLaunch) {
                Process.Start(new ProcessStartInfo("steam://rungameid/3917090") { UseShellExecute = true });
                return;
            }
            if (remove) selected = "uninstall";
            Busy(approval == null ? "Preparing the review…" : "Applying changes…");
            process.StandardInput.WriteLine(approval ?? selected);
            await Receive();
        } catch (Exception error) { Fail(error); }
    }

    async Task Receive() {
        while (true) {
            string line = await process.StandardOutput.ReadLineAsync();
            if (line == null) throw new IOException("The stage worker stopped unexpectedly.");
            var row = json.Deserialize<Dictionary<string, object>>(line);
            string state = (string)row["state"];
            if (state == "error") throw new InvalidDataException((string)row["message"]);
            if (state == "progress") {
                heading.Text = "Preparing your stage…";
                detail.Text = (string)row["message"];
                continue;
            }
            Idle();
            if (state == "ready") {
                if ((string)row["title"] != Pins.Title || row["version"].ToString() != Pins.Version)
                    throw new InvalidDataException("A different stage was supplied.");
                var actions = json.ConvertToType<string[]>(row["actions"]);
                selected = actions[0];
                location = (string)row["location"];
                heading.Text = selected == "install" ? "Your Steam game is compatible" :
                               selected == "recover" ? "An interrupted change needs recovery" :
                               selected == "update" ? "An update is available" : "Manage this stage";
                message.Text = String.Format("{0:0.00} km   ·   Forward   ·   Release {1}   ·   {2:0.00} GB installed\r\n\r\n"+
                    "Close ACR first. Preparing this stage can take several minutes. You’ll review changes before installation or removal.", row["km"], row["version"],
                    Convert.ToDouble(row["size"])/1e9);
                detail.Text = "ACR build 26756580\r\n"+location+"\r\n\r\n"+
                    "Installation adds a maintenance entry in Windows Installed apps. "+
                    "You can also reopen this download to remove the stage.";
                other.Visible = actions.Length > 1;
                primary.Text = selected == "install" ? "Review installation" :
                               selected == "uninstall" ? "Review removal" : Caption(selected);
            } else if (state == "review") {
                approval = (string)row["id"];
                heading.Text = "Review changes";
                message.Text = (selected == "uninstall" ?
                    "Remove this stage and its Windows entry. Keep a local recovery copy. " :
                    selected == "recover" ? "Return to the last verified installation. " :
                    "We’ll update the stage files and its Windows entry. ")+
                    "Other stages will stay installed.\r\n\r\n"+location;
                string[] files = json.ConvertToType<string[]>(row["files"]);
                summary = selected == "uninstall" ?
                    "This removes the stage from Free Practice and Windows Installed apps. Your saved progress stays in place." :
                    selected == "recover" ? "Only the interrupted operation will be reversed." :
                    selected == "repair" ? (files.Length == 0 ? "All stage files match the original download." :
                    "Restore "+files.Length+" missing stage files. Existing files will be preserved.") :
                    "We’ll add the stage to Free Practice under Wales. You can delete your download afterward and manage the stage from Windows Installed apps.";
                detail.Text = summary;
                exact = (files.Length == 0 ? "Stage files already match." : String.Join("\r\n", files))+
                    "\r\nReview "+approval;
                showFiles.Visible = true;
                primary.Text = Caption(selected);
            } else if (state == "complete") {
                canLaunch = selected != "uninstall" && selected != "recover";
                heading.Text = canLaunch ? "Ready for Free Practice" :
                               selected == "recover" ? "Recovered" : "Stage removed";
                message.Text = canLaunch ? "Open ACR through Steam, then choose\r\nFree Practice  →  Change Rally Stage  →  Wales\r\n"+Pins.Title+" (Forward)" :
                    "Other stages have been preserved. You can close this window.";
                detail.Text = canLaunch ? "Keep custom stages offline. Avoid official events and leaderboards.\r\n\r\n"+
                    "To remove this stage, reopen this download or search for the stage in Windows Settings → Apps → Installed apps." :
                    "You can reopen this download to check the installed version.";
                primary.Visible = canLaunch;
                primary.Text = "Open ACR";
                close.Text = "Done";
            } else throw new InvalidDataException("Unknown installation result.");
            return;
        }
    }

    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        using (var setup = new Setup()) {
            try {
                if (args.Length == 1 && args[0] == "--verify") {
                    setup.Unpack();
                    return 0;
                }
                setup.Shown += async delegate { await setup.StartWorker(); };
                Application.Run(setup);
                return 0;
            } catch (Exception error) {
                if (args.Length == 0) MessageBox.Show(error.Message, "ACR stage");
                return 1;
            } finally {
                if (setup.process != null) setup.process.WaitForExit();
                try {
                    var root = Path.GetFullPath(Path.GetTempPath());
                    var temp = Path.GetFullPath(setup.folder);
                    if (temp.StartsWith(root, StringComparison.OrdinalIgnoreCase) &&
                        Directory.Exists(temp) && (File.GetAttributes(temp) & FileAttributes.ReparsePoint) == 0)
                        Directory.Delete(temp, true);
                } catch (IOException) { /* Windows can still have a scanner lock. */ }
                  catch (UnauthorizedAccessException) { }
            }
        }
    }
}
