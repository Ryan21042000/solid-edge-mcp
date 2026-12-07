// Skills for the panel's Claude (user 2026-11-30 requirement, built 2026-12-01: "missing function for user to import
// their skills"). A skill = a folder with SKILL.md (frontmatter name + description), like casegoods / seating.
// They live in the panel workspace's .claude\skills (Claude Code loads them from there). Import = copy a skill folder,
// a folder of skill folders, or a .zip; an existing skill is replaced only when the user confirms (backup kept).
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text.RegularExpressions;

namespace SeChatAddIn
{
    internal static class SkillStore
    {
        // Enabled = in .claude\skills (Claude Code loads it). Off = moved to .claude\skills-off, which Claude Code
        // never reads (user 2026-12-07: tick = used, no tick = not used). A deny rule was tested first: denied skills
        // stay listed to Claude, so moving the folder is the only reliable switch. Off applies to every Claude Code
        // chat in that workspace (the panel and VS Code alike).
        public sealed class Skill { public string Name, Description, Folder, Id; public bool Enabled; }

        public sealed class ImportResult
        {
            public List<string> Imported = new List<string>();
            public List<string> Conflicts = new List<string>();   // already installed: needs overwrite=true
            public List<string> Problems = new List<string>();    // skipped, with the reason
        }

        public static string Folder => Path.Combine(ClaudeSession.Shared.WorkingDirectory, ".claude", "skills");
        public static string OffFolder => Path.Combine(ClaudeSession.Shared.WorkingDirectory, ".claude", "skills-off");
        private static string BackupFolder => Path.Combine(ClaudeSession.Shared.WorkingDirectory, ".claude", "skills-backup");
        private static readonly HashSet<string> Skip = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
            { ".git", "__pycache__", ".venv", "node_modules", "evals-workspace" };

        /// Every skill, on and off, sorted by name.
        public static List<Skill> List()
        {
            var list = new List<Skill>();
            Collect(Folder, true, list);
            Collect(OffFolder, false, list);
            list.Sort((a, b) => string.Compare(a.Name, b.Name, StringComparison.OrdinalIgnoreCase));
            return list;
        }

        private static void Collect(string root, bool enabled, List<Skill> list)
        {
            if (!Directory.Exists(root)) return;
            foreach (var dir in Directory.GetDirectories(root))
            {
                var md = Path.Combine(dir, "SKILL.md");
                if (!File.Exists(md)) continue;
                var fm = Frontmatter(md, out _);
                list.Add(new Skill
                {
                    Name = fm.TryGetValue("name", out var n) ? n : Path.GetFileName(dir),
                    Description = fm.TryGetValue("description", out var d) ? d : "",
                    Folder = dir, Id = Path.GetFileName(dir), Enabled = enabled
                });
            }
        }

        /// Tick / untick: move the skill folder (id = its folder name) between skills and skills-off.
        /// Returns null on success, else the reason (shown to the user).
        public static string SetEnabled(string id, bool enabled)
        {
            if (string.IsNullOrEmpty(id) || id.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 || id == "." || id == "..")
                return "Unknown skill.";
            var from = Path.Combine(enabled ? OffFolder : Folder, id);
            var to = Path.Combine(enabled ? Folder : OffFolder, id);
            if (Directory.Exists(to) && !Directory.Exists(from)) return null;            // already there
            if (!Directory.Exists(from)) return $"Skill '{id}' not found.";
            if (Directory.Exists(to)) return $"Skill '{id}' is in both skills and skills-off: remove one copy first.";
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(to));
                Directory.Move(from, to);
                Log.Write($"skill {id}: {(enabled ? "on" : "off")} ({from} -> {to})");
                return null;
            }
            catch (Exception e)
            {
                Log.Error("SetEnabled " + id, e);
                return $"Could not switch '{id}' {(enabled ? "on" : "off")}: {e.Message} (a file in it may be open).";
            }
        }

        /// SKILL.md frontmatter (between the first two '---' lines): key: value, continuation lines appended.
        public static Dictionary<string, string> Frontmatter(string skillMd, out string error)
        {
            var d = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            error = null;
            var lines = File.ReadAllLines(skillMd);
            int i = 0;
            while (i < lines.Length && lines[i].Trim().Length == 0) i++;
            if (i >= lines.Length || lines[i].Trim() != "---") { error = "SKILL.md has no frontmatter (it must start with ---)"; return d; }
            string key = null;
            for (i++; i < lines.Length && lines[i].Trim() != "---"; i++)
            {
                var l = lines[i];
                var m = Regex.Match(l, @"^([A-Za-z_][\w-]*):\s*(.*)$");
                if (m.Success) { key = m.Groups[1].Value; d[key] = Unquote(m.Groups[2].Value.Trim()); }
                else if (key != null && l.StartsWith(" ")) d[key] = (d[key].TrimEnd('>', '|', ' ') + " " + l.Trim()).Trim();
            }
            if (i >= lines.Length) error = "SKILL.md frontmatter is not closed with ---";
            return d;
        }

        private static string Unquote(string v) =>
            v.Length >= 2 && (v[0] == '"' && v[v.Length - 1] == '"' || v[0] == '\'' && v[v.Length - 1] == '\'') ? v.Substring(1, v.Length - 2) : v;

        /// Check a skill folder: SKILL.md with name + description; the name must be a plain folder-safe word.
        public static string Validate(string dir, out string name)
        {
            name = null;
            var md = Path.Combine(dir, "SKILL.md");
            if (!File.Exists(md)) return "no SKILL.md";
            var fm = Frontmatter(md, out var err);
            if (err != null) return err;
            if (!fm.TryGetValue("name", out name) || string.IsNullOrWhiteSpace(name)) return "SKILL.md has no name:";
            if (!Regex.IsMatch(name, @"^[a-z0-9][a-z0-9-]{0,63}$"))
                return $"name '{name}' must be lowercase letters, digits and hyphens";
            if (!fm.TryGetValue("description", out var desc) || string.IsNullOrWhiteSpace(desc)) return "SKILL.md has no description:";
            return null;
        }

        /// Import from a folder (one skill, or a folder of skills) or a .zip. overwrite=false never replaces anything.
        public static ImportResult Import(string source, bool overwrite)
        {
            var r = new ImportResult();
            string temp = null;
            try
            {
                string root = source;
                if (File.Exists(source) && source.EndsWith(".zip", StringComparison.OrdinalIgnoreCase))
                {
                    temp = Path.Combine(Path.GetTempPath(), "se_skill_import_" + Guid.NewGuid().ToString("N"));
                    ExtractSafely(source, temp);
                    root = temp;
                }
                else if (!Directory.Exists(source)) { r.Problems.Add("Not found: " + source); return r; }

                var candidates = new List<string>();
                if (File.Exists(Path.Combine(root, "SKILL.md"))) candidates.Add(root);
                else
                    foreach (var sub in Directory.GetDirectories(root))
                    {
                        if (File.Exists(Path.Combine(sub, "SKILL.md"))) candidates.Add(sub);
                        else foreach (var sub2 in Directory.GetDirectories(sub))        // zip with a top folder
                            if (File.Exists(Path.Combine(sub2, "SKILL.md"))) candidates.Add(sub2);
                    }
                if (candidates.Count == 0) { r.Problems.Add("No skill found: a skill is a folder with a SKILL.md file."); return r; }

                Directory.CreateDirectory(Folder);
                foreach (var dir in candidates)
                {
                    var problem = Validate(dir, out var name);
                    if (problem != null) { r.Problems.Add($"{Path.GetFileName(dir)}: {problem}"); continue; }
                    var target = Path.Combine(Folder, name);
                    if (string.Equals(Path.GetFullPath(dir).TrimEnd('\\'), Path.GetFullPath(target).TrimEnd('\\'),
                                      StringComparison.OrdinalIgnoreCase))
                    { r.Problems.Add($"{name}: that is the installed copy itself"); continue; }
                    var offCopy = Path.Combine(OffFolder, name);                       // installed but switched off
                    if (string.Equals(Path.GetFullPath(dir).TrimEnd('\\'), Path.GetFullPath(offCopy).TrimEnd('\\'),
                                      StringComparison.OrdinalIgnoreCase))
                    { r.Problems.Add($"{name}: that is the installed copy itself (switched off: tick it instead)"); continue; }
                    var existing = new[] { target, offCopy }.Where(Directory.Exists).ToList();
                    if (existing.Count > 0)
                    {
                        if (!overwrite) { r.Conflicts.Add(name); continue; }
                        Directory.CreateDirectory(BackupFolder);
                        foreach (var old in existing)                                  // the new copy is installed ON
                        {
                            var backup = Path.Combine(BackupFolder, $"{name}-{DateTime.Now:yyyyMMdd-HHmmss}");
                            if (Directory.Exists(backup)) backup += "-off";
                            Directory.Move(old, backup);
                            Log.Write($"skill {name}: old copy backed up to {backup}");
                        }
                    }
                    CopyDir(dir, target);
                    r.Imported.Add(name);
                    Log.Write($"skill imported: {name} from {source}");
                }
            }
            catch (Exception e) { Log.Error("Import skill", e); r.Problems.Add("Import failed: " + e.Message); }
            finally
            {
                if (temp != null) try { Directory.Delete(temp, true); } catch { }
            }
            return r;
        }

        private static void ExtractSafely(string zip, string dest)
        {
            var full = Path.GetFullPath(dest) + Path.DirectorySeparatorChar;
            using (var z = ZipFile.OpenRead(zip))
                foreach (var e in z.Entries)
                {
                    var path = Path.GetFullPath(Path.Combine(dest, e.FullName));
                    if (!path.StartsWith(full, StringComparison.OrdinalIgnoreCase)) continue;   // no paths outside dest
                    if (e.FullName.EndsWith("/") || e.FullName.EndsWith("\\")) { Directory.CreateDirectory(path); continue; }
                    Directory.CreateDirectory(Path.GetDirectoryName(path));
                    e.ExtractToFile(path, true);
                }
        }

        private static void CopyDir(string from, string to)
        {
            Directory.CreateDirectory(to);
            foreach (var f in Directory.GetFiles(from)) File.Copy(f, Path.Combine(to, Path.GetFileName(f)), true);
            foreach (var d in Directory.GetDirectories(from).Where(d => !Skip.Contains(Path.GetFileName(d))))
                CopyDir(d, Path.Combine(to, Path.GetFileName(d)));
        }
    }
}
