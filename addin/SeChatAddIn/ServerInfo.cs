// Server version for the start screen, and the "Report a problem" zip (user 2026-12-09).
// The version comes from the Python the workspace's .mcp.json starts the solid-edge server with, so it is the
// version the NEXT chat loads. The zip holds the server's problem reports, its logs and the add-in log; it is
// written to the Desktop for the user to send to whoever maintains the server.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Web.Script.Serialization;

namespace SeChatAddIn
{
    internal static class ServerInfo
    {
        private const long MaxLogBytes = 5L * 1024 * 1024;     // only the end of a bigger log goes into the zip

        internal static string DataDir =>
            Environment.GetEnvironmentVariable("SE_MCP_DATA") is string d && d.Trim().Length > 0 ? d.Trim() :
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SolidEdgeMCP");

        // "0.17.0", or null when it can't be found (no .mcp.json, no solid-edge entry, Python failed).
        internal static string ServerVersion(string workspace)
        {
            try
            {
                var cfg = Path.Combine(workspace, ".mcp.json");
                if (!File.Exists(cfg)) return null;
                var root = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(cfg));
                if (!(root.TryGetValue("mcpServers", out var s) && s is Dictionary<string, object> servers)) return null;
                if (!(servers.TryGetValue("solid-edge", out var e) && e is Dictionary<string, object> entry)) return null;
                var exe = entry.TryGetValue("command", out var c) ? c as string : null;
                if (string.IsNullOrWhiteSpace(exe)) return null;
                // Keep the interpreter flags before "-m" (e.g. -s for the private Python), then ask for the version.
                var flags = new StringBuilder();
                if (entry.TryGetValue("args", out var a) && a is System.Collections.ArrayList args)
                    foreach (var x in args) { var t = x as string; if (t == null || t == "-m") break; flags.Append(Quote(t)).Append(' '); }
                var psi = new ProcessStartInfo(exe,
                    flags + "-c \"import solid_edge_mcp; print(solid_edge_mcp.__version__)\"")
                {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
                    RedirectStandardError = true, WorkingDirectory = workspace
                };
                using (var p = Process.Start(psi))
                {
                    var outText = p.StandardOutput.ReadToEnd();
                    if (!p.WaitForExit(20000)) { try { p.Kill(); } catch { } return null; }
                    var v = outText.Trim();
                    return p.ExitCode == 0 && v.Length > 0 && v.Length < 40 ? v : null;
                }
            }
            catch (Exception ex) { Log.Error("ServerVersion", ex); return null; }
        }

        private static string Quote(string s) => s.IndexOf(' ') >= 0 ? "\"" + s + "\"" : s;

        // Zip reports + logs onto the Desktop; returns the zip path and how many reports went in.
        internal static string MakeReportZip(string info, out int reports)
        {
            reports = 0;
            var desk = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            var zipPath = Path.Combine(desk, $"SolidEdgeMCP-report-{DateTime.Now:yyyyMMdd-HHmmss}.zip");
            using (var zip = ZipFile.Open(zipPath, ZipArchiveMode.Create))
            {
                // Server 0.18.1+: every problem of a session is in logs\problems.log (failed / refused calls
                // automatically, Claude's report_issue entries too). Older servers wrote reports\*.md: still packed.
                reports = CountProblems(Path.Combine(DataDir, "logs", "problems.log"));
                var rdir = Path.Combine(DataDir, "reports");
                if (Directory.Exists(rdir))
                    foreach (var f in Directory.GetFiles(rdir, "*.md"))
                    {
                        AddFile(zip, f, "reports/" + Path.GetFileName(f));
                        reports++;
                    }
                var ldir = Path.Combine(DataDir, "logs");
                if (Directory.Exists(ldir))
                    foreach (var f in Directory.GetFiles(ldir, "*.log"))
                        AddFile(zip, f, "logs/" + Path.GetFileName(f));
                var addinLog = Path.Combine(Path.GetDirectoryName(typeof(ServerInfo).Assembly.Location) ?? "", "addin.log");
                if (File.Exists(addinLog)) AddFile(zip, addinLog, "logs/addin.log");
                var e = zip.CreateEntry("info.txt");
                using (var w = new StreamWriter(e.Open(), new UTF8Encoding(false))) w.Write(info);
            }
            return zipPath;
        }

        /// Entries ("=== " lines) in the problem log; 0 when there is none.
        private static int CountProblems(string path)
        {
            try
            {
                if (!File.Exists(path)) return 0;
                using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                using (var r = new StreamReader(fs, Encoding.UTF8))
                {
                    int n = 0; string line;
                    while ((line = r.ReadLine()) != null) if (line.StartsWith("=== ")) n++;
                    return n;
                }
            }
            catch (Exception ex) { Log.Error("count problems", ex); return 0; }
        }

        // Logs are open in the running server / add-in: read with sharing, only the last MaxLogBytes.
        private static void AddFile(ZipArchive zip, string path, string name)
        {
            try
            {
                using (var src = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                {
                    if (src.Length > MaxLogBytes) src.Seek(-MaxLogBytes, SeekOrigin.End);
                    var e = zip.CreateEntry(name, CompressionLevel.Optimal);
                    using (var dst = e.Open()) src.CopyTo(dst);
                }
            }
            catch (Exception ex) { Log.Error("report zip " + name, ex); }
        }
    }
}
