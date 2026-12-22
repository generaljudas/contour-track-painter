// Windows-only development test. No game, Steam, worker process or clipboard access.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Windows.Forms;

internal static class DoctorScreens {
    static void Render(Form form, string file) {
        form.ShowInTaskbar = false;
        form.Opacity = 0;
        form.Show();
        form.Refresh();
        using (var image = new Bitmap(form.Width, form.Height)) {
            form.DrawToBitmap(image, new Rectangle(Point.Empty, image.Size));
            image.Save(file+".png", ImageFormat.Png);
        }
    }

    [STAThread]
    static void Main(string[] args) {
        Application.EnableVisualStyles();
        foreach (string file in Directory.GetFiles(args[0], "*.fixture")) {
            var data = File.ReadAllLines(file);
            string name = Path.GetFileNameWithoutExtension(file);
            string target = Path.Combine(args[1], name);
            using (var form = new Setup()) {
#if LAUNCHER_ZIP
                if (name == "ready") {
                    Render(form, target);
                    if (!form.Controls.OfType<Button>().Any(b => b.Visible && b.Text == "Create launcher ZIP"))
                        throw new Exception("Missing ZIP action");
                    continue;
                }
                if (name != "exported" && name != "host" && name != "steam-export") continue;
#else
                if (name == "exported" || name == "steam-export") continue;
#endif
                if (name == "host")
                    form.Fail(new InvalidDataException(@"C:\Users\PRIVATE\secret"));
                else {
                    if (name == "launcher-done") {
                        var initial = File.ReadAllLines(Path.Combine(args[0], "launcher.fixture"));
                        form.Receive(new StringReader(initial[2]), "OPEN").GetAwaiter().GetResult();
                    }
                    form.Receive(new StringReader(data[2]), data[0]).GetAwaiter().GetResult();
                }
                Render(form, target);
                if (name == "conflicts" && !form.Controls.OfType<Label>().Any(label =>
                        label.Text.Contains("FILES-OPEN") && label.Text.Contains("TABLES-PACKAGES-OPEN")
                        && label.Text.Contains(Setup.ToolVersion())))
                    throw new Exception("Screenshot would omit a conflict or the installer version");
                if (form.Controls.OfType<LinkLabel>().Any(link => link.Visible &&
                        link.Text.Contains("ACRLauncher Edition") && link.Text.Contains(Pins.Title)) != (name == "menu-input"))
                    throw new Exception("Wrong stage handoff on "+name);
                var buttons = form.Controls.OfType<Button>().Where(b => b.Visible).ToList();
                if (buttons.Any(b => b.Text == "Choose ACR folder") != name.StartsWith("steam"))
                    throw new Exception("Unexpected folder picker state on "+name);
                if (name == "launcher-done" && !form.Controls.OfType<Label>().Any(label =>
                        label.Text.Contains("Waiting for ACR Launcher")))
                    throw new Exception("Setup reported success before the external refresh");
                if (name.StartsWith("launcher") && (!(form.Controls.OfType<Label>().Any(label =>
                        label.Text.Contains("ACR Launcher")) || form.Controls.OfType<Panel>().SelectMany(p =>
                        p.Controls.OfType<TextBox>()).Any(t => t.Text.Contains("ACR Launcher"))) || buttons.Any(b => b.Text == "Open ACR")))
                    throw new Exception("Launcher instructions missing or Steam shortcut still offered");
                if ((name.StartsWith("installed-") || name == "blocked-editor") &&
                    !form.Controls.OfType<Label>().Any(label => label.Text.StartsWith("Already installed")))
                    throw new Exception("Missing existing stage status on "+name);
                if (name == "installed-replace" && (!buttons.Any(b => b.Text == "Review replacement") ||
                        !buttons.Any(b => b.Text == "Keep copy")))
                    throw new Exception("Missing editor copy choice");
                if (name == "exported" && (!buttons.Any(b => b.Text == "Show ZIP") ||
                        buttons.Any(b => b.Text == "Open ACR")))
                    throw new Exception("Missing handoff to launcher");
                if (!buttons.Any(b => b.Text == "Stage Doctor") ||
                    (name != "ready" && name != "exported" && !name.StartsWith("launcher") && !name.StartsWith("installed-") && (!buttons.Any(b => b.Text == "Copy report") ||
                     buttons.Any(b => b.Text != "Copy report" && b.Text != "Stage Doctor" && b.Text != "Close" && b.Text != "Choose ACR folder"))))
                    throw new Exception("Missing diagnostics or unsafe action on "+name);
                using (var dialog = form.ReportWindow()) {
                    Render(dialog, target+"-report");
                    string preview = dialog.Controls.OfType<TextBox>().Single().Text;
                    if (!preview.Contains(Pins.Title) || preview.Contains("PRIVATE") ||
                        !preview.Contains("Edition "+Pins.Version) ||
                        !data[1].Split('|').All(item => preview.Contains(item)))
                        throw new Exception("Report failed for "+name);
                    File.WriteAllText(target+".txt", preview);
                }
            }
        }
    }
}
