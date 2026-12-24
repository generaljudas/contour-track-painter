using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Threading;
using System.Web.Script.Serialization;

static class DesktopUpdateTests
{
#if QUICK_DRIVE
    const string Exe = "Quick Drive.exe", Prefix = "ACR-Quick-Drive/";
    static string Asset(string v) { return "ACR-Quick-Drive-v" + v + "-windows.zip"; }
#else
    const string Exe = "Contour.exe", Prefix = "Contour-1.2.3-beta.10-windows/";
    static string Asset(string v) { return "Contour-" + v + "-windows.zip"; }
#endif
    const string Old = "1.2.3-beta.9", Next = "1.2.3-beta.10";
    const string Inventory = "PACKAGE-MANIFEST.json";
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

    static string Hash(Stream stream)
    {
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }

    static void Write(string root, string name, string value)
    {
        string path = Path.Combine(root, name);
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        File.WriteAllText(path, value);
    }

    static void InventoryFor(string root, string version, params string[] names)
    {
        var files = new Dictionary<string, string>();
        foreach (var name in names)
            using (var stream = File.OpenRead(Path.Combine(root, name))) files.Add(name, Hash(stream));
        Write(root, Inventory, Json.Serialize(new { version, desktop_update = 1, files }));
    }

    static void Assert(bool condition, string message)
    {
        if (!condition) throw new Exception(message);
    }

    static void Reject<T>(Action action) where T : Exception
    {
        try { action(); }
        catch (T) { return; }
        throw new Exception("Expected " + typeof(T).Name);
    }

    static object Release(string version, bool beta, string asset, string digest, bool draft = false)
    {
        return new { tag_name = "v" + version, prerelease = beta, draft, assets = new[] {
            new { name = asset, size = 1024, state = "uploaded", digest } } };
    }

    static void CheckReleaseSelection()
    {
        string digest = "sha256:" + new string('a', 64);
        var rows = new[] {
            Release("1.4.0-beta.1", true, Asset("1.4.0-beta.1"), digest),
            Release("2.0.0", false, Asset("2.0.0"), digest, true),
            Release("1.2.4", false, "unrelated-windows.zip", digest),
            Release("1.3.0", false, Asset("1.3.0"), digest),
            Release("1.4.0", false, Asset("1.4.0"), null)
        };
        string releases = Json.Serialize(rows);
        string promoted = Json.Serialize(new[] {
            Release("1.4.0-beta.1", true, Asset("1.4.0-beta.1"), digest),
            Release("1.4.0", false, Asset("1.4.0"), digest) });
        foreach (var installed in new[] { "1.3.0", "1.4.0-beta.1" })
            Assert(DesktopUpdate.SelectRelease(promoted, installed).Version == "1.4.0", "Stable rollout missed " + installed);
        Assert(DesktopUpdate.SelectRelease(releases, Old).Version == "1.4.0-beta.1", "Beta update selection failed.");
        Assert(DesktopUpdate.SelectRelease(releases, "1.2.3").Version == "1.3.0", "Stable selection accepted a beta.");
        Assert(DesktopUpdate.SelectRelease(releases, "1.4.0") == null, "Release discovery allowed a downgrade.");
        Assert(DesktopUpdate.SelectRelease(Json.Serialize(new[] { Release(Next, true, Asset(Next), digest) }), Old).Version == Next,
            "Double-digit betas must compare numerically.");
    }

    static void CheckFiles(string directory)
    {
        string root = Path.Combine(directory, "installed"), source = Path.Combine(directory, "release");
        string ticket = Guid.NewGuid().ToString("N");
        string work = Path.Combine(root, ".app-update-" + ticket), zipPath = Path.Combine(directory, "release.zip");
        string early = "app/a.txt", late = "app/z.txt", added = "app/new.txt", retired = "app/retired.txt";
        string user = "Workspace/drafts/author.txt", shortcut = "Keep this shortcut.lnk";
        Write(root, Exe, "original launcher");
        Write(root, "AppUpdater.exe", "original helper");
        Write(root, early, "original early");
        Write(root, late, "original late");
        Write(root, retired, "retired payload");
        InventoryFor(root, Old, Exe, "AppUpdater.exe", early, late, retired);
        Write(root, user, "saved author data");
        Write(root, shortcut, Path.Combine(root, Exe));

        Write(source, Exe, "new launcher");
        Write(source, "AppUpdater.exe", "new helper");
        Write(source, early, "new early");
        Write(source, late, "new late");
        Write(source, added, "new payload");
        InventoryFor(source, Next, Exe, "AppUpdater.exe", early, late, added);
        using (var zip = ZipFile.Open(zipPath, ZipArchiveMode.Create))
            foreach (var name in new[] { Exe, "AppUpdater.exe", early, late, added, Inventory })
                zip.CreateEntryFromFile(Path.Combine(source, name), Prefix + name);

        var release = new DesktopUpdate.Release { Version = Next, Bytes = new FileInfo(zipPath).Length, Digest = new string('0', 64) };
        var update = new DesktopUpdate(root);
        Reject<IOException>(() => update.PrepareArchive(release, zipPath, work, CancellationToken.None));
        using (var stream = File.OpenRead(zipPath)) release.Digest = Hash(stream);
        Write(root, added, "user file with a colliding name");
        Reject<IOException>(() => update.PrepareArchive(release, zipPath, Path.Combine(directory, "collision"), CancellationToken.None));
        Assert(File.ReadAllText(Path.Combine(root, added)) == "user file with a colliding name", "Collision damaged a user file.");
        File.Delete(Path.Combine(root, added));

        update.PrepareArchive(release, zipPath, work, CancellationToken.None);
        Assert(update.Includes(ticket, added) && !update.Includes(ticket, retired),
            "The compatibility check must use the verified update inventory, not the current install.");
        Reject<IOException>(() => update.Includes("invalid", added));
        var plan = Json.Deserialize<DesktopUpdate.Plan>(File.ReadAllText(Path.Combine(work, "plan.json")));
        using (File.Open(Path.Combine(root, late), FileMode.Open, FileAccess.Read, FileShare.Read))
            Reject<IOException>(() => update.Apply(work, plan));
        Assert(File.ReadAllText(Path.Combine(root, early)) == "new early", "The failure fixture did not reach a partial update.");
        update.Rollback(work, plan);
        update.Rollback(work, plan);
        Assert(File.ReadAllText(Path.Combine(root, early)) == "original early", "Rollback lost an original file.");
        Assert(File.Exists(Path.Combine(root, retired)), "Rollback lost a retired file.");
        Assert(!File.Exists(Path.Combine(root, added)), "Rollback left a newly added file behind.");

        update.Apply(work, plan);
        update.Rollback(work, plan);
        Assert(File.ReadAllText(Path.Combine(root, Exe)) == "new launcher", "The original shortcut path does not contain the new launcher.");
        Assert(File.ReadAllText(Path.Combine(root, late)) == "new late", "The updated payload was not installed.");
        Assert(File.Exists(Path.Combine(root, added)) && !File.Exists(Path.Combine(root, retired)), "The managed inventory was not reconciled.");
        Assert(File.ReadAllText(Path.Combine(root, user)) == "saved author data", "The workspace changed.");
        Assert(File.ReadAllText(Path.Combine(root, shortcut)) == Path.Combine(root, Exe), "The shortcut changed.");
    }

    static int Main(string[] args)
    {
        CheckReleaseSelection();
        CheckFiles(args[0]);
        Console.WriteLine("Desktop update selection, integrity, collisions, rollback and replacement passed.");
        return 0;
    }
}
