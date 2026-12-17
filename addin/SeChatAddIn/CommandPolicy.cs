using System;
using System.IO;
using System.Text.RegularExpressions;

namespace SeChatAddIn
{
    /// Which shell commands the panel's Claude may run (user 2026-12-17: "we should prevent the chat panel from
    /// doing that. all the coding things should be done by the author/developer team"). A panel chat had written
    /// Python COM scripts and run them against Solid Edge, past the server's checks and action log.
    /// Allowed: ONE command that runs a Python script that already exists under the workspace's .claude folder
    /// (the skills' own scripts: drawing reader, page renderer, stability check), with its arguments. Everything
    /// else is denied without a card: inline code, chains, pipes, redirects, other programs. Writing code files is
    /// blocked separately (DeniedFileRules: Edit rules cover Write and Edit). Kept C# 5 so PowerShell can test it.
    public static class CommandPolicy
    {
        public const string DenyMessage =
            "Not allowed in the Solid Edge panel: only the skills' own scripts may run (one command, no inline " +
            "code). Writing or running your own code or scripts (Python, PowerShell, COM) is the developers' job. " +
            "Use the solid-edge tools; if a tool or option is missing, call report_issue with what you needed and " +
            "tell the user it is reported. Never work around it.";

        /// Code files the panel may never write or edit (anywhere): --disallowedTools rules.
        public static readonly string[] DeniedFileRules =
        {
            "Edit(//**/*.py)", "Edit(//**/*.pyw)", "Edit(//**/*.ps1)", "Edit(//**/*.psm1)", "Edit(//**/*.bat)",
            "Edit(//**/*.cmd)", "Edit(//**/*.vbs)", "Edit(//**/*.js)", "Edit(//**/*.cs)", "Edit(//**/*.exe)",
            "Edit(//**/*.dll)",
        };

        // Inline code / expansion, anywhere (double quotes don't stop these).
        private static readonly Regex Forbidden = new Regex(
            @"`|\$\(|\$\{|@'|@""|\r|\n|(^|\s)-(c|m|Command|EncodedCommand|enc|e)(\s|$)" +
            @"|Invoke-Expression|\biex\b|Add-Type|ComObject|win32com|GetActiveObject|Start-Process",
            RegexOptions.IgnoreCase);
        // Chains, pipes, redirects: checked outside quotes (a job folder may be named "A&B Hotel").
        private static readonly Regex Operators = new Regex(@"[;&|<>]");
        private static readonly Regex Quoted = new Regex(@"""[^""]*""|'[^']*'");

        // [&] [quote]python[.exe][quote] [-I] [-s] [-X utf8] [quote]script.py[quote] args...
        private static readonly Regex Shape = new Regex(
            @"^\s*(&\s*)?(?<q>[""']?)(?<exe>[^""']*?(python|python3|py)(\.exe)?)\k<q>" +
            @"(\s+-(I|s|S|u|X\s+utf8))*\s+(?<q2>[""']?)(?<script>[^""']+?\.py)\k<q2>(\s+.*)?$",
            RegexOptions.IgnoreCase);

        /// null = allowed; else the reason (for the log).
        public static string Check(string command, string workspace)
        {
            if (string.IsNullOrWhiteSpace(command)) return "empty command";
            if (Forbidden.IsMatch(command)) return "inline code";
            var bare = Quoted.Replace(command, "\"\"").TrimStart();
            if (bare.StartsWith("&")) bare = bare.Substring(1);   // PowerShell call operator
            if (Operators.IsMatch(bare)) return "chain / pipe / redirect";
            var m = Shape.Match(command);
            if (!m.Success) return "not a skill script";
            var script = Expand(m.Groups["script"].Value);
            string full, root;
            try
            {
                full = Path.GetFullPath(script);
                root = Path.GetFullPath(Path.Combine(workspace ?? "", ".claude")).TrimEnd('\\') + "\\";
            }
            catch (Exception) { return "bad script path"; }
            if (!full.StartsWith(root, StringComparison.OrdinalIgnoreCase)) return "script outside the skills";
            if (!File.Exists(full)) return "script does not exist";
            return null;
        }

        private static string Expand(string path)
        {
            var p = path.Replace('/', '\\');
            p = Regex.Replace(p, @"\$(env:)?(?<v>[A-Za-z_][A-Za-z0-9_]*)", delegate(Match v)
            {
                var val = Environment.GetEnvironmentVariable(v.Groups["v"].Value);
                return val ?? v.Value;
            });
            p = Environment.ExpandEnvironmentVariables(p);
            // Git Bash style /c/RYAN/... -> C:\RYAN\...
            var gb = Regex.Match(p, @"^\\([A-Za-z])\\");
            if (gb.Success) p = gb.Groups[1].Value + ":\\" + p.Substring(3);
            return p;
        }

        public static bool IsShell(string toolName)
        {
            return toolName == "Bash" || toolName == "PowerShell";
        }
    }
}
