// Usage log (user 2026-12-13: cost per task inside the panel, as graphs). One JSON line per finished turn in
// <data>\usage\turns.jsonl, written from Claude Code's own "result" message: its total_cost_usd is a RUNNING total
// for the claude.exe process (verified 2026-12-13: 0.0078 then 0.0099 over two turns), so a turn's cost is the
// difference from the previous result of the same process; usage tokens and duration_ms are per turn.
// The Usage page (Account menu) reads the lines back; dev\scripts\panel_usage.py reads the same file.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace SeChatAddIn
{
    internal static class UsageLog
    {
        internal static string Folder => Path.Combine(ServerInfo.DataDir, "usage");
        internal static string FileName => Path.Combine(Folder, "turns.jsonl");
        private static readonly object Lock = new object();

        internal static void Append(Dictionary<string, object> row)
        {
            try
            {
                var line = new JavaScriptSerializer().Serialize(row);
                lock (Lock)
                {
                    Directory.CreateDirectory(Folder);
                    File.AppendAllText(FileName, line + "\n", new UTF8Encoding(false));
                }
            }
            catch (Exception e) { Log.Error("UsageLog.Append", e); }
        }

        /// Turns of the last `days` days (0 = all), oldest first. Broken lines are skipped.
        /// <summary>The chat's last logged running cost (cost_total), or -1 if it has none.</summary>
        internal static double LastTotal(string session)
        {
            double last = -1;
            if (string.IsNullOrEmpty(session)) return last;
            foreach (var r in Read(0))
                if (r.TryGetValue("session", out var s) && s as string == session &&
                    r.TryGetValue("cost_total", out var t) && t != null)
                    try { last = Convert.ToDouble(t, System.Globalization.CultureInfo.InvariantCulture); } catch { }
            return last;
        }

        internal static List<Dictionary<string, object>> Read(int days)
        {
            var list = new List<Dictionary<string, object>>();
            try
            {
                if (!File.Exists(FileName)) return list;
                var since = days > 0 ? DateTime.Now.Date.AddDays(-(days - 1)) : DateTime.MinValue;
                var json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
                string[] lines;
                lock (Lock) lines = File.ReadAllLines(FileName, Encoding.UTF8);
                foreach (var l in lines)
                {
                    if (l.Trim().Length == 0) continue;
                    try
                    {
                        var r = json.DeserializeObject(l) as Dictionary<string, object>;
                        if (r == null) continue;
                        if (days > 0 && r.TryGetValue("time", out var t) && t is string ts &&
                            DateTime.TryParse(ts, out var when) && when < since) continue;
                        list.Add(r);
                    }
                    catch { }
                }
            }
            catch (Exception e) { Log.Error("UsageLog.Read", e); }
            return list;
        }
    }
}
