// Keep this updater source in sync with the other ACR desktop app.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

public sealed class DesktopUpdate
{
#if QUICK_DRIVE
    private const string Repo = "acr-quick-drive", Exe = "Quick Drive.exe", Title = "Quick Drive";
    private static string Asset(string version) { return "ACR-Quick-Drive-v" + version + "-windows.zip"; }
    private static string ZipRoot(string version) { return "ACR-Quick-Drive/"; }
#else
    private const string Repo = "contour-track-painter", Exe = "Contour.exe", Title = "Contour";
    private static string Asset(string version) { return "Contour-" + version + "-windows.zip"; }
    private static string ZipRoot(string version) { return "Contour-" + version + "-windows/"; }
#endif
    private const string ManifestName = "PACKAGE-MANIFEST.json";
    private const string Helper = "AppUpdater.exe";
    private const string TicketFile = ".app-update-pending";
    private const string WorkPrefix = ".app-update-";
    private const long MaxZipBytes = 2L * 1024 * 1024 * 1024;
    private const long MaxExpandedBytes = 8L * 1024 * 1024 * 1024;
    private static readonly Regex VersionPattern = new Regex(@"^(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-beta\.(\d{1,6}))?$", RegexOptions.CultureInvariant);
    private static readonly Regex ShaPattern = new Regex(@"\A[0-9a-f]{64}\z", RegexOptions.CultureInvariant);
    private static readonly Regex TicketPattern = new Regex(@"\A[0-9a-f]{32}\z", RegexOptions.CultureInvariant);
    private readonly string root;

    public DesktopUpdate(string directory) { root = Path.GetFullPath(directory); }
    public bool Available { get { return File.Exists(Path.Combine(root, ManifestName)) && File.Exists(Path.Combine(root, Helper)); } }

    private static JavaScriptSerializer Json() { return new JavaScriptSerializer { MaxJsonLength = 4 * 1024 * 1024 }; }
    private static string Hash(Stream stream)
    {
        using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }
    private static string HashFile(string path) { using (var file = File.OpenRead(path)) return Hash(file); }

    public sealed class Release
    {
        public string Version { get; internal set; }
        internal string Digest;
        internal long Bytes;
    }

    private sealed class ReleaseInfo
    {
        public string tag_name { get; set; }
        public bool draft { get; set; }
        public bool prerelease { get; set; }
        public AssetInfo[] assets { get; set; }
    }

    private sealed class AssetInfo
    {
        public string name { get; set; }
        public string state { get; set; }
        public long size { get; set; }
        public string digest { get; set; }
    }

    private sealed class Manifest
    {
        public string version { get; set; }
        public int desktop_update { get; set; }
        public Dictionary<string, string> files { get; set; }
    }

    internal sealed class Plan
    {
        public string[] Write { get; set; }
        public string[] Remove { get; set; }
        public string Resume { get; set; }
    }

    private static Version Order(string version)
    {
        var match = VersionPattern.Match(version ?? "");
        if (!match.Success) return null;
        return new Version(Int32.Parse(match.Groups[1].Value), Int32.Parse(match.Groups[2].Value),
            Int32.Parse(match.Groups[3].Value), match.Groups[4].Success ? Int32.Parse(match.Groups[4].Value) : Int32.MaxValue);
    }

    internal static Release SelectRelease(string response, string installed)
    {
        var best = Order(installed);
        if (best == null) throw new IOException("The installed package version could not be read.");
        bool beta = installed.Contains("-beta.");
        Release result = null;
        foreach (var release in Json().Deserialize<ReleaseInfo[]>(response))
        {
            if (release.draft || (!beta && release.prerelease) || release.tag_name == null || !release.tag_name.StartsWith("v", StringComparison.Ordinal)) continue;
            string version = release.tag_name.Substring(1);
            var candidate = Order(version);
            if (candidate == null || candidate <= best || release.prerelease != version.Contains("-beta.")) continue;
            var asset = (release.assets ?? new AssetInfo[0]).FirstOrDefault(a => a.name == Asset(version) && a.state == "uploaded");
            if (asset == null || asset.size <= 0 || asset.size > MaxZipBytes || asset.digest == null || !asset.digest.StartsWith("sha256:", StringComparison.Ordinal)) continue;
            string digest = asset.digest.Substring(7);
            if (!ShaPattern.IsMatch(digest)) continue;
            result = new Release { Version = version, Digest = digest, Bytes = asset.size };
            best = candidate;
        }
        return result;
    }

    private static HttpClient Client()
    {
        // The inbox compiler targets .NET Framework defaults, which can predate TLS 1.2.
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        var client = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false });
        client.DefaultRequestHeaders.UserAgent.ParseAdd(Repo + "-updater/1");
        client.DefaultRequestHeaders.Add("X-GitHub-Api-Version", "2022-11-28");
        return client;
    }

    public Task<Release> Check()
    {
        return Task.Run(async () =>
        {
            if (!Available) return null;
            var installed = ReadManifest(root);
            using (var client = Client())
            {
                client.Timeout = TimeSpan.FromSeconds(15);
                string url = "https://api.github.com/repos/generaljudas/" + Repo + "/releases?per_page=30";
                return SelectRelease(await client.GetStringAsync(url), installed.version);
            }
        });
    }

    private static async Task Download(Release release, string path, IProgress<int> progress, CancellationToken cancellation)
    {
        Uri url = new Uri("https://github.com/generaljudas/" + Repo + "/releases/download/v" + release.Version + "/" + Asset(release.Version));
        using (var client = Client())
        using (var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellation))
        {
            timeout.CancelAfter(TimeSpan.FromMinutes(15));
            for (int redirects = 0; redirects < 5; redirects++)
            {
                using (var response = await client.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, timeout.Token))
                {
                    if ((int)response.StatusCode >= 300 && (int)response.StatusCode < 400)
                    {
                        var location = response.Headers.Location;
                        url = location == null ? null : new Uri(url, location);
                        if (url == null || url.Scheme != "https" || !url.IsDefaultPort ||
                            (url.Host != "github.com" && url.Host != "release-assets.githubusercontent.com" && url.Host != "objects.githubusercontent.com"))
                            throw new IOException("GitHub returned an unknown download location.");
                        continue;
                    }
                    response.EnsureSuccessStatusCode();
                    using (var input = await response.Content.ReadAsStreamAsync())
                    using (var output = File.Create(path))
                    {
                        var buffer = new byte[128 * 1024];
                        long size = 0;
                        int read, last = -1;
                        while ((read = await input.ReadAsync(buffer, 0, buffer.Length, timeout.Token)) > 0)
                        {
                            size += read;
                            if (size > release.Bytes) throw new IOException("The update ZIP exceeds its published size.");
                            await output.WriteAsync(buffer, 0, read, timeout.Token);
                            int percent = (int)(size * 100 / release.Bytes);
                            if (percent != last && progress != null) progress.Report(percent);
                            last = percent;
                        }
                        if (size != release.Bytes) throw new IOException("The update ZIP download is incomplete.");
                    }
                    return;
                }
            }
        }
        throw new IOException("GitHub returned too many redirects.");
    }

    private static bool Exists(string path)
    {
        try
        {
            if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("The update encountered a linked file or folder: " + path);
            return true;
        }
        catch (FileNotFoundException) { return false; }
        catch (DirectoryNotFoundException) { return false; }
    }

    private static string SafePath(string directory, string relative)
    {
        string path = directory;
        foreach (string part in relative.Split('/'))
        {
            if (!Regex.IsMatch(part, @"\A[^<>:""/\\|?*\x00-\x1f]+\z") || part.EndsWith(".") || part.EndsWith(" ") ||
                Regex.IsMatch(part, @"\A(?:CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])(?:\.|$)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant) ||
                part.StartsWith(WorkPrefix, StringComparison.OrdinalIgnoreCase))
                throw new IOException("Invalid path in the update package: " + relative);
            path = Path.Combine(path, part);
            Exists(path);
        }
        return path;
    }

    private static Manifest ReadManifest(string directory)
    {
        var manifest = Json().Deserialize<Manifest>(File.ReadAllText(SafePath(directory, ManifestName)));
        if (manifest == null || manifest.desktop_update != 1 || manifest.files == null || Order(manifest.version) == null ||
            !manifest.files.ContainsKey(Exe) || !manifest.files.ContainsKey(Helper))
            throw new IOException("The package is missing its desktop update inventory.");
        manifest.files = new Dictionary<string, string>(manifest.files, StringComparer.OrdinalIgnoreCase);
        if (manifest.files.ContainsKey(ManifestName) || manifest.files.Values.Any(value => value == null || !ShaPattern.IsMatch(value)))
            throw new IOException("The desktop update inventory is invalid.");
        return manifest;
    }

    private void EnsureOrdinaryRoot()
    {
        for (var dir = new DirectoryInfo(root); dir != null; dir = dir.Parent) Exists(dir.FullName);
    }

    private string Work(string ticket)
    {
        if (ticket == null || !TicketPattern.IsMatch(ticket)) throw new IOException("Invalid desktop update identifier.");
        var path = Path.Combine(root, WorkPrefix + ticket);
        Exists(path);
        return path;
    }

    public Task<string> Prepare(Release release, IProgress<int> progress, CancellationToken cancellation)
    {
        return Task.Run(async () =>
        {
            EnsureOrdinaryRoot();
            var ticket = Guid.NewGuid().ToString("N");
            var work = Work(ticket);
            Directory.CreateDirectory(work);
            try
            {
                File.WriteAllText(Path.Combine(work, "desktop-update-work"), "");
                string path = Path.Combine(work, "download.zip");
                await Download(release, path, progress, cancellation);
                if (progress != null) progress.Report(-1);
                PrepareArchive(release, path, work, cancellation);
                cancellation.ThrowIfCancellationRequested();
                File.Delete(path);
                return ticket;
            }
            catch
            {
                DeleteWork(work);
                throw;
            }
        });
    }

    internal void PrepareArchive(Release release, string archive, string work, CancellationToken cancellation)
    {
        EnsureOrdinaryRoot();
        if (new FileInfo(archive).Length != release.Bytes || HashFile(archive) != release.Digest)
            throw new IOException("The download does not match the GitHub SHA-256 digest.");
        var installed = ReadManifest(root);
        if (Order(release.Version) <= Order(installed.version)) throw new IOException("This release is already installed or older.");
        string payload = Path.Combine(work, "payload");
        string prefix = ZipRoot(release.Version);
        var files = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var zip = ZipFile.OpenRead(archive))
        {
            if (zip.Entries.Count > 20000 || zip.Entries.Sum(entry => entry.Length) > MaxExpandedBytes)
                throw new IOException("The update package is too large.");
            foreach (var entry in zip.Entries)
            {
                cancellation.ThrowIfCancellationRequested();
                if (!entry.FullName.StartsWith(prefix, StringComparison.Ordinal))
                    throw new IOException("The ZIP contains files outside the app package.");
                string relative = entry.FullName.Substring(prefix.Length);
                if (!files.Add(relative)) throw new IOException("The ZIP contains duplicate paths.");
                string destination = SafePath(payload, relative);
                Directory.CreateDirectory(Path.GetDirectoryName(destination));
                entry.ExtractToFile(destination);
            }
        }
        var next = ReadManifest(payload);
        if (next.version != release.Version || files.Count != next.files.Count + 1 || !files.Contains(ManifestName))
            throw new IOException("The ZIP contents do not match the release inventory.");
        foreach (var entry in next.files)
        {
            cancellation.ThrowIfCancellationRequested();
            if (!files.Contains(entry.Key) || HashFile(SafePath(payload, entry.Key)) != entry.Value)
                throw new IOException("A packaged file failed verification: " + entry.Key);
        }
        var plan = new Plan {
            Write = next.files.Keys.Where(path => !installed.files.ContainsKey(path) || installed.files[path] != next.files[path] ||
                !File.Exists(SafePath(root, path))).OrderBy(path => path, StringComparer.OrdinalIgnoreCase).ToArray(),
            Remove = installed.files.Keys.Where(path => !next.files.ContainsKey(path)).ToArray()
        };
        // The launcher and inventory stay at their original paths. Replace them last.
        plan.Write = plan.Write.Where(path => !path.Equals(Exe, StringComparison.OrdinalIgnoreCase)).Concat(
            plan.Write.Where(path => path.Equals(Exe, StringComparison.OrdinalIgnoreCase))).Concat(new[] { ManifestName }).ToArray();
        ValidateTargets(plan, installed);
        File.WriteAllText(Path.Combine(work, "plan.json"), Json().Serialize(plan));
        File.Copy(SafePath(root, Helper), Path.Combine(work, "worker.exe"));
    }

    private void ValidateTargets(Plan plan, Manifest installed)
    {
        foreach (string relative in plan.Write.Concat(plan.Remove))
        {
            string target = SafePath(root, relative);
            if (!Exists(target)) continue;
            if (Directory.Exists(target) || (relative != ManifestName &&
                (!installed.files.ContainsKey(relative) || HashFile(target) != installed.files[relative])))
                throw new IOException("The update would replace a file outside the original package or a locally modified file: " + relative);
        }
    }

    public bool Includes(string ticket, string relative)
    {
        return ReadManifest(Path.Combine(Work(ticket), "payload")).files.ContainsKey(relative);
    }

    public void Discard(string ticket) { if (ticket != null) DeleteWork(Work(ticket)); }

    public void Begin(string ticket, string resume)
    {
        string work = Work(ticket);
        string marker = SafePathMarker();
        var plan = Json().Deserialize<Plan>(File.ReadAllText(Path.Combine(work, "plan.json")));
        plan.Resume = resume;
        File.WriteAllText(Path.Combine(work, "plan.json"), Json().Serialize(plan));
        if (Exists(marker)) throw new IOException("An update is already pending.");
        File.WriteAllText(Path.Combine(work, "ticket"), ticket);
        File.Move(Path.Combine(work, "ticket"), marker);
        try { StartWorker(ticket, "install"); }
        catch { File.Delete(marker); throw; }
    }

    private string SafePathMarker() { return Path.Combine(root, TicketFile); }

    private string Pending()
    {
        EnsureOrdinaryRoot();
        string marker = SafePathMarker();
        return Exists(marker) ? File.ReadAllText(marker) : null;
    }

    private void StartWorker(string ticket, string mode)
    {
        var path = Path.Combine(Work(ticket), "worker.exe");
        if (!Exists(path)) throw new IOException("The update recovery helper is missing.");
        using (var parent = Process.GetCurrentProcess())
        using (Process.Start(new ProcessStartInfo(path, mode + " " + parent.Id)
        {
            UseShellExecute = false, WorkingDirectory = root, CreateNoWindow = true
        })) { }
    }

    public bool RecoverIfPending()
    {
        // Ordinary launches need only check for the reserved marker.
        if (!File.Exists(SafePathMarker())) return false;
        StartWorker(Pending(), "recover");
        return true;
    }

    public Mutex Enter()
    {
        var gate = new Mutex(false, GateName());
        try
        {
            if (gate.WaitOne(0)) return gate;
        }
        catch (AbandonedMutexException) { return gate; }
        gate.Dispose();
        return null;
    }

    private string GateName()
    {
        using (var bytes = new MemoryStream(Encoding.UTF8.GetBytes(root.TrimEnd('\\').ToUpperInvariant())))
            return @"Local\ACRDesktopUpdate-" + Hash(bytes);
    }

    internal void Apply(string work, Plan plan)
    {
        ValidateTargets(plan, ReadManifest(root));
        string payload = Path.Combine(work, "payload"), backup = Path.Combine(work, "backup");
        File.WriteAllText(Path.Combine(work, "applying"), "");
        foreach (string relative in plan.Remove.Concat(plan.Write))
        {
            string target = SafePath(root, relative);
            string previous = SafePath(backup, relative);
            string next = SafePath(payload, relative);
            if (Exists(target))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(previous));
                if (File.Exists(next)) File.Replace(next, target, previous);
                else File.Move(target, previous);
            }
            else if (File.Exists(next))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                File.Move(next, target);
            }
        }
        File.WriteAllText(Path.Combine(work, "committed"), "");
    }

    internal void Rollback(string work, Plan plan)
    {
        if (!File.Exists(Path.Combine(work, "applying")) || File.Exists(Path.Combine(work, "committed"))) return;
        foreach (string relative in plan.Remove.Concat(plan.Write).Reverse())
        {
            string target = SafePath(root, relative);
            string previous = SafePath(Path.Combine(work, "backup"), relative);
            string next = SafePath(Path.Combine(work, "payload"), relative);
            if (File.Exists(previous))
            {
                if (File.Exists(target)) File.Replace(previous, target, File.Exists(next) ? null : next);
                else File.Move(previous, target);
            }
            else if (plan.Write.Contains(relative) && File.Exists(target) && !File.Exists(next))
                File.Move(target, next);
        }
    }

    private static void DeleteWork(string work)
    {
        try { if (Exists(work)) Directory.Delete(work, true); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    public string FinishStartup(string[] args)
    {
        if (Available)
        {
            // The caller holds the app gate and has already handled a pending transaction.
            // Capture old work folders now so the cleanup cannot race a new download.
            var abandoned = Directory.GetDirectories(root, WorkPrefix + "*")
                .Where(path => TicketPattern.IsMatch(Path.GetFileName(path).Substring(WorkPrefix.Length)) &&
                    (File.GetAttributes(path) & FileAttributes.ReparsePoint) == 0 &&
                    File.Exists(Path.Combine(path, "desktop-update-work"))).ToArray();
            if (abandoned.Length > 0) Task.Run(() =>
            {
                foreach (string work in abandoned)
                    for (int i = 0; i < 10 && Directory.Exists(work); i++) { DeleteWork(work); Thread.Sleep(250); }
            });
        }
        if (args.Length < 2 || args[0] != "--after-update" || !TicketPattern.IsMatch(args[1])) return null;
        return args.Length == 3 ? Encoding.UTF8.GetString(Convert.FromBase64String(args[2])) : null;
    }

    private void RunWorker(string ticket, bool install)
    {
        string work = Work(ticket);
        var plan = Json().Deserialize<Plan>(File.ReadAllText(Path.Combine(work, "plan.json")));
        string error = null;
        try { if (install) Apply(work, plan); }
        catch (Exception ex) { error = ex.Message; }
        Rollback(work, plan);
        if (error != null)
            MessageBox.Show("The previous version is ready to reopen.\n\n" + error, Title + " update", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        File.Delete(SafePathMarker());
        string args = "--after-update " + ticket;
        if (!String.IsNullOrEmpty(plan.Resume)) args += " " + Convert.ToBase64String(Encoding.UTF8.GetBytes(plan.Resume));
        // Release the update mutex before launching the app at the same executable path.
        restart = args;
    }

#if UPDATE_WORKER
    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            if (args.Length != 2) return 1;
            string work = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            var updater = new DesktopUpdate(Path.GetDirectoryName(work));
            Process process;
            try { process = Process.GetProcessById(Int32.Parse(args[1])); }
            catch (ArgumentException) { process = null; }
            using (process)
                if (process != null && !process.WaitForExit(60000)) throw new IOException("Close " + Title + " to finish the update.");
            using (var gate = new Mutex(false, updater.GateName()))
            {
                try { if (!gate.WaitOne(TimeSpan.FromSeconds(10))) throw new IOException("The app folder is in use."); }
                catch (AbandonedMutexException) { }
                try
                {
                    string ticket = updater.Pending();
                    if (ticket == null || !String.Equals(updater.Work(ticket), work, StringComparison.OrdinalIgnoreCase)) return 0;
                    updater.RunWorker(ticket, args[0] == "install");
                }
                finally { gate.ReleaseMutex(); }
            }
            using (Process.Start(new ProcessStartInfo(Path.Combine(updater.root, Exe), updater.restart)
            { UseShellExecute = false, WorkingDirectory = updater.root })) { }
            return 0;
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, Title + " update", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
#endif
    private string restart;
}
