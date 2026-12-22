// Native Windows front end for one verified community stage.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

#if LAUNCHER_ZIP
[assembly: AssemblyTitle("Contour ACRLauncher Edition")]
#else
[assembly: AssemblyTitle("Contour Stage Setup")]
#endif
[assembly: AssemblyProduct("Contour Community Stages")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.19."+Pins.Version)]

internal sealed class Setup : Form {
    // Shared with the editor header and the stage cards in docs/stages.css.
    static readonly Color green = Color.FromArgb(18, 60, 49), gold = Color.FromArgb(255, 195, 64);
    static readonly Color paper = Color.FromArgb(245, 246, 240), ink = Color.FromArgb(19, 46, 38);
    static readonly Color muted = Color.FromArgb(73, 94, 85), line = Color.FromArgb(215, 222, 214);
    readonly Label heading = new Label(), message = new Label();
    readonly Button primary = new Button(), other = new Button(), close = new Button(), copy = new Button();
    readonly Button doctor = new Button(), browse = new Button();
    readonly LinkLabel download = new LinkLabel();
    readonly LinkLabel showFiles = new LinkLabel();
    readonly TextBox detail = new TextBox();
    readonly ProgressBar progress = new ProgressBar();
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly string tempName = "Contour-"+Guid.NewGuid().ToString("N");
    string folder;
    Process process;
    bool busy, canLaunch, launcher;
    string location, approval, selected, summary, exact;
    string report, phase = "OPEN", step = "EXTRACT";

    static string Hash(string path) {
        using (var sha = SHA256.Create())
        using (var file = File.OpenRead(path))
            return BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "").ToLowerInvariant();
    }

    void Extract(string name, string expected) {
        step = name == "kit.zip" ? "KIT" : name == "stage.recipe" ? "RECIPE" : "MAINTENANCE";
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

    string NewTempFolder() {
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        foreach (string parent in new[] { Environment.GetEnvironmentVariable("TMP"),
                 Environment.GetEnvironmentVariable("TEMP"), String.IsNullOrEmpty(local) ? null : Path.Combine(local, "Temp") }) {
            try {
                if (String.IsNullOrEmpty(parent) || parent.Length < 3 || parent[1] != ':' ||
                    (parent[2] != '\\' && parent[2] != '/') || !Directory.Exists(parent)) continue;
                string candidate = Path.Combine(Path.GetFullPath(parent), tempName);
                // Leave room for the deepest runtime library under classic Windows path limits.
                if (candidate.Length > 150 || Directory.Exists(candidate)) continue;
                Directory.CreateDirectory(candidate);
                return candidate;
            } catch (IOException) { }
              catch (UnauthorizedAccessException) { }
              catch (ArgumentException) { }
              catch (NotSupportedException) { }
        }
        throw new IOException("No usable temporary folder.");
    }

    void Unpack() {
        step = "TEMP";
        folder = NewTempFolder();
        Extract("kit.zip", Pins.Kit);
        Extract("stage.recipe", Pins.Recipe);
#if MAINTENANCE
        File.Copy(Application.ExecutablePath, Path.Combine(folder, "Maintain.exe"));
#elif !LAUNCHER_ZIP
        Extract("Maintain.exe", Pins.Host);
#endif
        step = "UNPACK";
        ZipFile.ExtractToDirectory(Path.Combine(folder, "kit.zip"), folder);
#if COMPACT_RUNTIME
        // The verified kit contains a small Python bootstrap and the compressed libraries.
        var unpack = new ProcessStartInfo(Path.Combine(folder, @"runtime\python\python.exe"),
                                          "-I -B unpack_runtime.py");
        unpack.WorkingDirectory = folder;
        unpack.UseShellExecute = false;
        unpack.CreateNoWindow = true;
        unpack.EnvironmentVariables["PATH"] = Environment.SystemDirectory;
        unpack.EnvironmentVariables["TMP"] = unpack.EnvironmentVariables["TEMP"] = folder;
        using (var child = Process.Start(unpack)) {
            child.WaitForExit();
            if (child.ExitCode != 0) throw new InvalidDataException("Could not unpack the stage tools.");
        }
#endif
    }

    void SetText(Label field, int x, int y, int w, int h, float size, bool bold) {
        field.SetBounds(x, y, w, h);
        field.Font = new Font("Segoe UI", size, bold ? FontStyle.Bold : FontStyle.Regular);
        field.BackColor = Color.Transparent;
        field.UseMnemonic = false;
        Controls.Add(field);
    }

    static GraphicsPath RoundedBox(int x, int y, int w, int h, int radius) {
        int d = 2 * radius;
        var path = new GraphicsPath();
        path.AddArc(x, y, d, d, 180, 90);
        path.AddArc(x+w-d, y, d, d, 270, 90);
        path.AddArc(x+w-d, y+h-d, d, d, 0, 90);
        path.AddArc(x, y+h-d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    protected override void OnPaintBackground(PaintEventArgs e) {
        base.OnPaintBackground(e);
        var g = e.Graphics;
        var state = g.Save();
        g.ScaleTransform(ClientSize.Width / 680f, ClientSize.Height / 560f);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var bar = new SolidBrush(green))
        using (var mark = new Pen(gold, 3.5f))
        using (var route = new Pen(green, 3))
        using (var accent = new SolidBrush(gold))
        using (var border = new Pen(line))
        using (var card = RoundedBox(24, 166, 632, 296, 12)) {
            g.FillPath(Brushes.White, card);
            g.DrawPath(border, card);
            g.FillRectangle(bar, 0, 0, 680, 66);
            g.DrawLine(Pens.DarkSeaGreen, 188, 23, 188, 43);
            // Gold mountain from app/ui/index.html, in the same 42 by 38 view box.
            mark.StartCap = mark.EndCap = LineCap.Round;
            mark.LineJoin = route.LineJoin = LineJoin.Round;
            g.TranslateTransform(26, 14);
            g.DrawLine(mark, 3, 31, 16, 8);
            g.DrawBezier(mark, 16, 8, 19, 3, 24, 3, 27, 8);
            g.DrawLine(mark, 27, 8, 39, 31);
            g.DrawLine(mark, 10, 31, 20, 14);
            g.DrawBezier(mark, 20, 14, 21, 12, 22, 12, 23, 14);
            g.DrawLine(mark, 23, 14, 33, 31);
            g.DrawLines(mark, new[] { new PointF(17,31), new PointF(21.5f,23), new PointF(26,31) });
            g.TranslateTransform(488, 65);
            g.DrawLines(route, Pins.Route);
            var start = Pins.Route[0];
            var finish = Pins.Route[Pins.Route.Length-1];
            g.FillEllipse(bar, start.X-6, start.Y-6, 12, 12);
            g.FillEllipse(accent, start.X-4, start.Y-4, 8, 8);
            g.FillEllipse(Brushes.White, finish.X-6, finish.Y-6, 12, 12);
            g.FillEllipse(bar, finish.X-4, finish.Y-4, 8, 8);
        }
        g.Restore(state);
    }

    void AddButton(Button button, string text, int x, int width) {
        button.Text = text;
        button.SetBounds(x, 492, width, 44);
        button.FlatStyle = FlatStyle.Flat;
        button.FlatAppearance.BorderSize = 0;
        button.FlatAppearance.MouseOverBackColor = Color.FromArgb(231, 238, 227);
        button.BackColor = Color.White;
        button.ForeColor = green;
        button.Cursor = Cursors.Hand;
        button.Paint += delegate(object sender, PaintEventArgs e) {
            var rect = button.ClientRectangle;
            using (var box = RoundedBox(0, 0, rect.Width-1, rect.Height-1, rect.Height/6))
            using (var mask = (GraphicsPath)box.Clone())
            using (var outside = new SolidBrush(paper))
            using (var border = new Pen(line)) {
                mask.AddRectangle(Rectangle.Inflate(rect, 1, 1));
                e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                e.Graphics.FillPath(outside, mask);
                if (button.BackColor != gold) e.Graphics.DrawPath(border, box);
            }
        };
        Controls.Add(button);
    }

    internal Setup() {
#if LAUNCHER_ZIP
        Text = Pins.Title+"  ·  ACRLauncher Edition";
#else
        Text = Pins.Title+"  ·  Contour Stage Setup";
#endif
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        Font = new Font("Segoe UI", 10);
        ClientSize = new Size(680, 560);
        DoubleBuffered = true;
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        BackColor = paper;
        ForeColor = ink;
        SetText(new Label { Text = "Contour", ForeColor = Color.White }, 73, 14, 104, 40, 18, true);
#if LAUNCHER_ZIP
        SetText(new Label { Text = "ACRLauncher Edition", ForeColor = Color.FromArgb(213, 221, 205) },
                204, 23, 201, 24, 10, false);
#else
        SetText(new Label { Text = "Stage Setup", ForeColor = Color.FromArgb(213, 221, 205) },
                204, 23, 160, 24, 10, false);
#endif
        SetText(new Label { Text = "Offline Free Practice", ForeColor = Color.White,
                TextAlign = ContentAlignment.MiddleRight }, 410, 17, 244, 32, 10, true);
        SetText(new Label { Text = Pins.Title }, 23, 78, 484, 49, Pins.Title.Length > 24 ? 21 : 24, true);
        SetText(new Label { Text = "Assetto Corsa Rally    ·    "+Pins.Distance+"    ·    Forward    ·    Edition "+Pins.Version,
                ForeColor = muted }, 26, 129, 480, 28, 10, true);
        SetText(heading, 42, 183, 595, 34, 15, true);
        SetText(message, 44, 224, 590, 86, 10.5f, false);
        message.ForeColor = muted;
        var panel = new Panel();
        panel.SetBounds(44, 314, 592, 128);
        panel.BackColor = Color.FromArgb(241, 245, 239);
        panel.Padding = new Padding(14, 11, 14, 11);
        Controls.Add(panel);
        detail.Dock = DockStyle.Fill;
        detail.ReadOnly = true;
        detail.Multiline = true;
        panel.TabIndex = 5;
        detail.TextChanged += delegate {
            bool longText = detail.GetLineFromCharIndex(detail.TextLength) >= detail.ClientSize.Height / detail.Font.Height;
            detail.ScrollBars = longText ? ScrollBars.Vertical : ScrollBars.None;
        };
        detail.BackColor = panel.BackColor;
        detail.BorderStyle = BorderStyle.None;
        detail.ForeColor = green;
        detail.Font = new Font("Segoe UI", 10);
        panel.Controls.Add(detail);
        SetText(showFiles, 25, 465, 560, 24, 9, false);
        SetText(download, 25, 465, 600, 24, 10, true);
        download.Visible = false;
        download.LinkColor = green;
        download.Text = "Find ACRLauncher Edition for "+Pins.Title+" ↗";
        download.LinkClicked += delegate {
            const string url = Pins.Slug == "gold-hill"
                ? "https://github.com/generaljudas/contour-track-painter/releases/tag/gold-hill-v1.1"
                : "https://generaljudas.github.io/contour-track-painter/#"+Pins.Slug;
            try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
            catch (System.ComponentModel.Win32Exception) { detail.Text = "Open this page in your browser:\r\n"+url; }
        };
        showFiles.LinkColor = green;
        showFiles.Text = "Show exact file changes";
        showFiles.LinkClicked += delegate {
            bool expand = detail.Text == summary;
            detail.Text = expand ? exact : summary;
            showFiles.Text = expand ? "Show summary" : "Show exact file changes";
        };
        progress.SetBounds(26, 474, 628, 6);
        progress.Style = ProgressBarStyle.Marquee;
        Controls.Add(progress);
        AddButton(close, "Cancel", 24, 112);
        AddButton(other, "Uninstall", 284, 150);
        AddButton(browse, "Choose ACR folder", 284, 150);
        browse.Visible = false;
        AddButton(primary, "Continue", 446, 210);
        AddButton(copy, "Copy report", 446, 210);
        AddButton(doctor, "Stage Doctor", 148, 124);
        copy.Visible = false;
        close.TabIndex = 0;
        doctor.TabIndex = 1;
        other.TabIndex = browse.TabIndex = 2;
        primary.TabIndex = copy.TabIndex = 3;
        showFiles.TabIndex = 4;
        foreach (Button action in new[] { primary, copy }) {
            action.BackColor = gold;
            action.FlatAppearance.MouseOverBackColor = Color.FromArgb(255, 207, 104);
            action.FlatAppearance.MouseDownBackColor = Color.FromArgb(255, 174, 20);
            action.ForeColor = ink;
            action.Font = new Font("Segoe UI", 11, FontStyle.Bold);
        }
        copy.Click += delegate { CopyReport(copy); };
        browse.Click += async delegate {
            using (var dialog = new FolderBrowserDialog {
                Description = "Choose the Assetto Corsa Rally folder shown by Steam’s Browse local files.",
                ShowNewFolderButton = false
            }) {
                if (dialog.ShowDialog(this) != DialogResult.OK) return;
                Busy("Checking the selected game folder…");
                heading.ForeColor = ink;
                detail.Parent.BackColor = detail.BackColor = Color.FromArgb(241, 245, 239);
                detail.ForeColor = green;
                close.Text = "Cancel";
                await StartWorker(dialog.SelectedPath);
            }
        };
        doctor.Click += delegate {
            using (var window = ReportWindow()) window.ShowDialog(this);
        };
        close.Click += delegate { Close(); };
#if LAUNCHER_ZIP
        primary.Click += async delegate {
            if (location == null) {
                phase = "EXPORT";
                Busy("Preparing your ZIP…");
                await StartWorker();
            } else ShowZip();
        };
#else
        primary.Click += async delegate { await Advance(false); };
#endif
        other.Click += async delegate { await Advance(true); };
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if (busy) { e.Cancel = true; return; }
            if (process != null && !process.HasExited) {
                try { process.StandardInput.WriteLine("cancel"); process.StandardInput.Close(); }
                catch (IOException) { /* The worker closed its input. */ }
            }
        };
#if LAUNCHER_ZIP
        Idle();
        progress.Visible = other.Visible = showFiles.Visible = false;
        heading.Text = "Install with ACR Launcher";
        message.Text = "Create one ZIP using your Steam copy of ACR. This takes a few minutes. Your game and mods stay untouched until you import the ZIP in ACR Launcher.";
        detail.Text = "Already installed this stage with Contour? Keep managing it there to avoid a duplicate.\r\n\r\nUse the ZIP on this PC only. Share the original download link with friends.";
        primary.Text = "Create launcher ZIP";
#else
        Busy("Checking this download…");
#endif
    }

    void ShowZip() {
        try {
            Process.Start(new ProcessStartInfo("explorer.exe", "/select,\""+location+"\"") { UseShellExecute = false });
        } catch (System.ComponentModel.Win32Exception) {
            detail.Text = "Open this location in File Explorer to find your ZIP.\r\n\r\n"+location;
        }
    }

    void Busy(string text) {
        busy = true;
        progress.Visible = true;
        showFiles.Visible = doctor.Visible = copy.Visible = browse.Visible = false;
        primary.Visible = other.Visible = close.Enabled = false;
        heading.Text = text;
        message.Text = "Keep ACR closed until this finishes.";
        detail.Text = "Preparing "+Pins.Title+" for offline Free Practice. Keep this window open.";
    }

    void Idle() {
        busy = false;
        progress.Visible = false;
        close.Enabled = true;
        doctor.Visible = !String.IsNullOrEmpty(report);
        primary.Visible = true;
        close.Select();
    }

    internal static string ToolVersion() {
        var fileVersion = (AssemblyFileVersionAttribute)Attribute.GetCustomAttribute(
            typeof(Setup).Assembly, typeof(AssemblyFileVersionAttribute));
        return fileVersion.Version;
    }

    string ReportHeader() {
#if MAINTENANCE
        const string mode = "Windows maintenance";
#elif LAUNCHER_ZIP
        const string mode = "ACRLauncher Edition";
#else
        const string mode = "Stage Setup";
#endif
        return "Contour " + mode + " " + ToolVersion() + "\r\n" + Pins.Title +
               " / Edition " + Pins.Version + "\r\n";
    }

    void CopyReport(Button sender) {
        try {
            Clipboard.SetText(report);
            sender.Text = "Report copied";
        } catch (System.Runtime.InteropServices.ExternalException) {
            sender.Text = "Try copying again";
        }
    }

    internal Form ReportWindow() {
        var window = new Form {
            Text = "Contour  ·  Stage Doctor", Icon = Icon, StartPosition = FormStartPosition.CenterParent,
            FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false,
            Font = Font, BackColor = paper, ForeColor = ink, ShowInTaskbar = false,
            AutoScaleMode = AutoScaleMode.Dpi, AutoScaleDimensions = new SizeF(96,96),
            ClientSize = new Size(646, 530)
        };
        var title = new Label { Text = "Stage Doctor", Font = new Font("Segoe UI", 17, FontStyle.Bold),
            BackColor = green, ForeColor = Color.White, TextAlign = ContentAlignment.MiddleLeft,
            Padding = new Padding(20,0,0,0), Bounds = new Rectangle(0,0,646,58) };
        var note = new Label { Text = "This is exactly what Copy report puts on your clipboard. No personal paths, file contents or automatic uploads. Paste it into your support reply.",
            ForeColor = muted, Bounds = new Rectangle(21,74,601,49) };
        var preview = new TextBox {
            AccessibleName = "Support report", Multiline = true, ReadOnly = true, WordWrap = true,
            ScrollBars = ScrollBars.Vertical, BackColor = Color.White, ForeColor = ink,
            Font = new Font("Consolas", 10), Bounds = new Rectangle(24,128,598,316), Text = report,
            TabIndex = 2, BorderStyle = BorderStyle.FixedSingle
        };
        var back = new Button { Text = "Back", DialogResult = DialogResult.Cancel, FlatStyle = FlatStyle.Flat,
            BackColor = Color.White, Bounds = new Rectangle(24,462,112,44), TabIndex = 1 };
        var share = new Button { Text = "Copy report", BackColor = gold, FlatStyle = FlatStyle.Flat,
            Font = primary.Font, Bounds = new Rectangle(412,462,210,44), TabIndex = 0 };
        back.FlatAppearance.BorderColor = line;
        share.FlatAppearance.BorderSize = 0;
        share.Click += delegate { CopyReport(share); };
        window.Controls.AddRange(new Control[] {title, note, preview, back, share});
        window.CancelButton = back;
        return window;
    }

    void Failure(string code, string advice, int count, string second = "") {
        Idle();
        primary.Visible = other.Visible = false;
        showFiles.Visible = false;
        download.Visible = phase == "OPEN" && code == "MENU-INPUT-READ" && count == 1;
        copy.Visible = true;
        bool canBrowse = (phase == "OPEN" || phase == "EXPORT") &&
            (code == "STEAM-NONE" || code == "STEAM-MULTIPLE" || code == "STEAM-MANIFEST" ||
             code == "STEAM-BUILD" || code == "STEAM-FILES");
        browse.Visible = canBrowse;
        heading.Text = count > 1 ? "Stage Doctor found "+count+" issues" : "Stage Doctor needs your attention";
        heading.ForeColor = Color.FromArgb(142, 57, 28);
        detail.Parent.BackColor = detail.BackColor = Color.FromArgb(250, 239, 229);
        detail.ForeColor = ink;
        // A driver may only have a screenshot. Include both stops and the tool version.
        message.Text = code+"-"+phase+(count > 1 ? "    ·    "+second : "")+
            "    ·    v"+ToolVersion()+"\r\n\r\n"+advice;
        detail.Text = (phase == "APPLY" ? "Keep ACR closed. Reopen this download and check for Recover." :
                       phase == "LAUNCH" ? "Your installation is complete." : "Setup made no changes to game files.")+
            "\r\n\r\nChoose Stage Doctor to see "+(count > 1 ? "all findings" : "the checks")+
            ". For help, copy the report and paste it into your reply. Nothing is sent automatically.";
        if (canBrowse) {
            heading.Text = "Check your ACR installation";
            detail.Text = "In Steam, right-click Assetto Corsa Rally and select Manage → Browse local files.\r\n\r\nChoose that same folder here. Setup will check the game files and build again. This choice applies only to this session.";
        }
        close.Text = "Close";
    }

    internal void Fail(Exception error) {
        // Even extraction and worker failures need a shareable report. Do not copy
        // exception text, the command line, stdout or the private on-screen location.
        string code = "HOST-"+step;
        string advice = step == "LAUNCH" ? "Open ACR from your Steam library." :
            step == "TEMP" ? "Windows could not create a short working folder. Check that your local Temp folder is writable and retry." :
            error is UnauthorizedAccessException ? "Windows denied access. Close other setup windows and retry. Keep Windows protections on." :
            (error.HResult & 0xffff) == 112 ? "Free space on the Windows drive and reopen this download." :
            step == "WORKER" || step == "REPLY" ? "Setup lost contact with the stage worker. Send this report before retrying." :
            "Setup could not open this package. Download the stage again from the Contour page.";
        report = ReportHeader()+"Stage Doctor / 1\r\n"+code+"-"+phase+" / Windows 0x"+
            error.HResult.ToString("X8")+"\r\n"+advice+
            (String.IsNullOrEmpty(report) ? "\r\nStage checks unavailable." : "\r\n\r\nLast check\r\n"+report);
        Failure(code, advice, 1);
    }

    async Task StartWorker(string selectedFolder = null) {
        try {
            if (selectedFolder == null) await Task.Run((Action)Unpack);
            else {
                // A discovery failure ends the worker. Reuse the already verified kit.
                await Task.Run(() => process.WaitForExit());
                process.Dispose();
                process = null;
            }
            step = "WORKER";
            var info = new ProcessStartInfo(Path.Combine(folder, @"runtime\python\python.exe"),
#if LAUNCHER_ZIP
                                            "-I -B launcher_zip.py");
#else
                                            "-I -B worker.py");
#endif
            info.WorkingDirectory = folder;
            info.UseShellExecute = false;
            info.CreateNoWindow = true;
            info.RedirectStandardOutput = info.RedirectStandardInput = true;
            info.StandardOutputEncoding = Encoding.UTF8;
            info.EnvironmentVariables["TMP"] = info.EnvironmentVariables["TEMP"] = folder;
            info.EnvironmentVariables.Remove("CONTOUR_SETUP_FOLDER");
            if (selectedFolder != null) info.EnvironmentVariables["CONTOUR_SETUP_FOLDER"] = selectedFolder;
            info.EnvironmentVariables["PATH"] = Path.Combine(folder, @"runtime\node")+";"+
                Environment.SystemDirectory+";"+Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0");
            process = Process.Start(info);
            await Receive(process.StandardOutput, phase);
        } catch (Exception error) { Fail(error); }
    }

    static string Caption(string action) {
        switch(action) {
        case "install": return "Install stage";
        case "uninstall": return "Uninstall stage";
        case "update": return "Update stage";
        case "replace": return "Replace editor copy";
        case "repair": return "Verify and repair";
        case "recover": return "Recover";
        default: throw new InvalidDataException("Unknown stage action.");
        }
    }

    async Task Advance(bool remove) {
        if (busy) return;
        try {
            if (canLaunch) {
                phase = step = "LAUNCH";
                Process.Start(new ProcessStartInfo("steam://rungameid/3917090") { UseShellExecute = true });
                return;
            }
            if (remove) selected = "uninstall";
            phase = approval == null ? "REVIEW" : "APPLY";
            Busy(approval == null ? "Preparing the review…" : "Applying changes…");
            process.StandardInput.WriteLine(approval ?? selected);
            await Receive(process.StandardOutput, phase);
        } catch (Exception error) { Fail(error); }
    }

    internal async Task Receive(TextReader replies, string expectedPhase) {
        phase = expectedPhase;
        while (true) {
            step = "REPLY";
            string line = await replies.ReadLineAsync();
            if (line == null) throw new IOException("The stage worker stopped unexpectedly.");
            var row = json.Deserialize<Dictionary<string, object>>(line);
            string state = (string)row["state"];
            if (state == "progress") {
                heading.Text = "Preparing your stage…";
                detail.Text = (string)row["message"];
                continue;
            }
            var result = (Dictionary<string, object>)row["doctor"];
            if ((string)result["phase"] != phase) throw new InvalidDataException("Unexpected setup phase.");
            report = ReportHeader()+((string)result["report"]).Replace("\n", "\r\n");
            string menu = result.ContainsKey("menu_state") ? (string)result["menu_state"] : "unverified";
            int issues = Convert.ToInt32(result["issues"]);
            string owner = result.ContainsKey("installation") ? (string)result["installation"] : "";
            string edition = result.ContainsKey("installed_edition") ? Convert.ToString(result["installed_edition"]) : "";
            string installed = owner == "editor" ? "Already installed by the Contour editor" :
                "Already installed"+(String.IsNullOrEmpty(edition) ? "" : "  ·  Edition "+edition);
            if (state == "error") {
                string[] labels = json.ConvertToType<string[]>(result["labels"]);
                Failure((string)result["code"], (string)result["advice"], issues, issues > 1 ? labels[1] : "");
                if (phase == "OPEN" && (owner == "editor" || owner == "setup")) {
                    heading.Text = installed;
                    download.Visible = false;
                    detail.Text = "Setup couldn’t safely change this copy. Your game files are untouched.\r\n\r\n"+
                        (owner == "editor" ? "Keep using the editor to manage this copy. " : "")+
                        "Open Stage Doctor for details.";
                }
                return;
            }
            Idle();
            if (state == "exported" && phase == "EXPORT") {
                location = (string)row["location"];
                if (location != Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA"),
                       @"ContourDrivers\Exports", Pins.ZipName))
                    throw new InvalidDataException("Unexpected export location.");
                heading.Text = "Your ZIP is ready to import";
                message.Text = "Choose Show ZIP. In ACR Launcher, select Install mods… and open the ZIP. Choose Install, then Launch. Leave the ZIP packed.";
                detail.Text = "Free Practice  →  Change Rally Stage  →  Contour Stages\r\n"+Pins.Title+" (Forward)\r\n\r\nManage this stage in ACR Launcher. If the car revs but stays still, try Complete start with handbrake assist off.";
                close.Text = "Done";
                primary.Text = "Show ZIP";
            } else if (state == "ready") {
                launcher = row.ContainsKey("launcher") && (bool)row["launcher"];
                if ((string)row["title"] != Pins.Title || row["version"].ToString() != Pins.Version)
                    throw new InvalidDataException("A different stage was supplied.");
                var actions = json.ConvertToType<string[]>(row["actions"]);
                selected = actions[0];
                location = (string)row["location"];
                heading.Text = selected == "install" ? "Ready to install" :
                               selected == "recover" ? "An interrupted change needs recovery" : installed;
                message.Text = selected == "replace" ?
                    "You can keep your playable editor copy or replace it with Edition "+Pins.Version+
                    ". Replacing it will overwrite any local changes in the game. Your drafts and projects stay intact." :
                    selected == "update" ? (edition == Pins.Version ? "An updated stage menu is available." :
                        "Edition "+Pins.Version+" is available. Review the update before replacing your current edition.") :
                    selected == "repair" ? "You have this edition. Verify and repair checks the installed files and restores missing stage files. You can also uninstall this stage." :
                    selected == "uninstall" ? "Your installed edition is newer than this download. Setup won’t downgrade it." :
                    selected == "recover" ? "Review the interrupted change before continuing." :
                    String.Format("Edition {0} needs {1:0.00} GB of game storage. You’ll review changes before installation.",
                                  Pins.Version, Convert.ToDouble(row["size"])/1e9);
                detail.Text = "Keep ACR closed. Preparation can take several minutes.\r\n\r\n"+location;
                other.Visible = actions.Length > 1;
                primary.Text = selected == "replace" ? "Review replacement" :
                               selected == "update" ? "Review update" :
                               selected == "install" ? "Review installation" :
                               selected == "uninstall" ? "Review removal" : Caption(selected);
                if (selected == "replace") {
                    close.Text = "Keep copy";
                    detail.Text = "Review replacement shows the exact file changes before you decide. "+
                        "If you replace this copy, use Setup to manage it in the future.";
                }
                if (launcher && selected != "recover") {
                    detail.Text = (selected == "replace" ? detail.Text+"\r\n\r\n" : "")+
                        "Keep ACR Launcher closed until Setup finishes. Afterwards, reopen ACR Launcher and choose Launch to refresh the menu.";
                    if (menu == "pending")
                        detail.Text = "The ACR Launcher list differs from your stage files. Open Stage Doctor for the missing links. " +
                            "Keep your mods in place. Reinstalling alone may not fix the list.";
                    else if (menu == "checked" && selected == "repair")
                        detail.Text = "Stage Doctor checked the menu links and loading photo. Keep ACR Launcher closed during changes.";
                }
                if (issues > 0 && selected != "recover") {
                    if (selected == "install") heading.Text = "Check Stage Doctor before continuing";
                    message.Text = (string)result["advice"]+"\r\n\r\nChoose Stage Doctor for details.";
                }
            } else if (state == "review") {
                close.Text = "Cancel";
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
                    "We’ll list the stage under Contour Stages in Free Practice. You can delete your download afterward and manage the stage from Windows Installed apps.";
                exact = (files.Length == 0 ? "Stage files already match." : String.Join("\r\n", files))+
                    "\r\nReview "+approval;
                if (row.ContainsKey("replace_listing") && (bool)row["replace_listing"]) {
                    summary = "Only an old listing remains for this stage. Choose Install stage to replace it " +
                              "and add the stage to Free Practice. Your Contour projects are preserved.";
                    exact = "Replace old listing for " + Pins.Title + "\r\n" + exact;
                }
                if (selected == "replace") {
                    summary = "This will replace the playable editor copy with edition "+Pins.Version+
                        ", including any local changes in that copy. Drafts and projects stay in place. " +
                        "Setup keeps a recovery copy and adds the stage to Windows Installed apps.";
                    exact = "Replace editor copy of " + Pins.Title + "\r\n" + exact;
                }
                if (launcher && selected != "recover")
                    summary += "\r\n\r\nACR Launcher must update the list after Setup. Reopen this download afterward to check the menu.";
                else if (menu == "reviewed")
                    summary += "\r\n\r\nStage Doctor checked the proposed menu and found no loss of existing links.";
                detail.Text = summary;
                showFiles.Visible = true;
                primary.Text = Caption(selected);
            } else if (state == "complete") {
                canLaunch = menu == "verified" && selected != "uninstall" && selected != "recover";
                heading.Text = canLaunch ? "Ready for Free Practice" :
                               selected == "recover" ? "Recovered" : "Stage removed";
                message.Text = canLaunch ? "Open ACR through Steam, then choose\r\nFree Practice  →  Change Rally Stage  →  Contour Stages\r\n"+Pins.Title+" (Forward)" :
                    "Other stages have been preserved. You can close this window.";
                detail.Text = canLaunch ? "Keep custom stages offline. Avoid official events and leaderboards.\r\n\r\n"+
                    "If the car revs but stays still, try Complete start with handbrake assist off. Reopen Setup to remove this stage." :
                    "You can reopen this download to check the installed version.";
                primary.Visible = canLaunch;
                primary.Text = "Open ACR";
                if (launcher && selected != "recover") {
                    canLaunch = primary.Visible = false;
                    heading.Text = "Waiting for ACR Launcher";
                    message.Text = (selected == "uninstall" ? "Stage files removed." : "Stage files installed.") +
                        " Choose Done, reopen ACR Launcher and choose Launch to update the stage list.";
                    detail.Text = (selected == "uninstall" ? "Check your remaining stages in offline Free Practice. " :
                        "Check offline Free Practice → Contour Stages. ") + "To verify the menu, close the game and ACR Launcher, " +
                        "then reopen this download. If a stage is missing, choose Stage Doctor and send the report.";
                }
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
#if !LAUNCHER_ZIP
                setup.Shown += async delegate { await setup.StartWorker(); };
#endif
                Application.Run(setup);
                return 0;
            } catch (Exception error) {
                if (args.Length == 0) MessageBox.Show(error.Message, "ACR stage");
                return 1;
            } finally {
                if (setup.process != null) setup.process.WaitForExit();
                try {
                    var temp = setup.folder;
                    if (temp != null && Path.GetFileName(temp) == setup.tempName &&
                        Directory.Exists(temp) && (File.GetAttributes(temp) & FileAttributes.ReparsePoint) == 0)
                        Directory.Delete(temp, true);
                } catch (IOException) { /* Windows can still have a scanner lock. */ }
                  catch (UnauthorizedAccessException) { }
            }
        }
    }
}
