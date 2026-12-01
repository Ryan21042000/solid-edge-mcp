// One long-lived claude.exe (Claude Code, the user's own login) per chat, talking stream-json over stdin/stdout:
//   claude -p --input-format stream-json --output-format stream-json --verbose --include-partial-messages ...
// Long-lived on purpose: the MCP servers it starts (solid-edge) stay alive between messages, so parts created
// online in one message can still be changed in the next (the server only changes parts its own process made).
// Verified 2026-12-01: headless claude in C:\RYAN\Design Engineer -> auth via the user's login (apiKeySource none),
// solid-edge MCP connected, get_session_info answered in 7 s.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

namespace SeChatAddIn
{
    internal sealed class ClaudeSession
    {
        public static readonly ClaudeSession Shared = new ClaudeSession();

        // what may run without asking (no prompts in this mode; approve buttons = phase 3)
        private static readonly string[] Allowed =
        {
            "mcp__solid-edge", "Read", "Glob", "Grep", "Skill", "ToolSearch", "TodoWrite",
            "Bash(C:/Users/tadoan/AppData/Local/Programs/Python/Python311/python.exe:*)",
            "PowerShell(& \"C:\\Users\\tadoan\\AppData\\Local\\Programs\\Python\\Python311\\python.exe\":*)",
        };
        private const string SystemNote =
            "You are running inside a docked chat panel in Solid Edge. The user sees only your text replies in a " +
            "narrow panel: keep them short and plain. Tool calls are shown as one line each.";

        public string WorkingDirectory = Environment.GetEnvironmentVariable("SE_CHAT_CWD") ?? @"C:\RYAN\Design Engineer";
        public string SessionId { get; private set; }
        public string Model { get; private set; }
        public bool Busy { get; private set; }
        public readonly List<Tuple<string, string>> Transcript = new List<Tuple<string, string>>();  // (kind, text)

        public event Action<string, string> Line;      // kind (you / claude / tool / info / error), text
        public event Action<string> Delta;             // streamed text of the current reply
        public event Action<bool> BusyChanged;
        public event Action Reset;                     // the conversation was replaced (New / Open): redraw from Transcript

        internal sealed class ChatInfo { public string Id, Title; public DateTime When; }
        private static string ChatsFile => Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SolidEdgeMCP", "chats.txt");
        private string _title;          // first message of the current chat (its name in the Chats list)
        private string _listedId;       // the id it is listed under (resume may hand out a new id)

        private Process _proc;
        private StreamWriter _stdin;
        private readonly JavaScriptSerializer _json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        private readonly StringBuilder _reply = new StringBuilder();
        private DateTime _turnStart;

        public static string FindClaude()
        {
            var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            var standalone = Path.Combine(home, @".local\bin\claude.exe");
            if (File.Exists(standalone)) return standalone;
            var ext = Path.Combine(home, @".vscode\extensions");
            if (Directory.Exists(ext))
            {
                string best = null;
                foreach (var d in Directory.GetDirectories(ext, "anthropic.claude-code-*"))
                {
                    var p = Path.Combine(d, @"resources\native-binary\claude.exe");
                    if (File.Exists(p) && (best == null || string.CompareOrdinal(p, best) > 0)) best = p;
                }
                if (best != null) return best;
            }
            return null;
        }

        /// `text` is shown; `context` (unseen, e.g. the active document) is sent before it.
        public void Send(string text, string context = null)
        {
            if (Busy) { Emit("info", "Still working on the last message - wait or press Stop."); return; }
            if (_proc == null || _proc.HasExited) Start();
            if (_proc == null) return;
            Emit("you", text);
            if (_title == null) _title = text.Replace('\r', ' ').Replace('\n', ' ');
            if (!string.IsNullOrEmpty(context)) text = context + "\n" + text;
            _reply.Clear();
            _turnStart = DateTime.Now;
            SetBusy(true);
            var msg = new Dictionary<string, object>
            {
                ["type"] = "user",
                ["message"] = new Dictionary<string, object>
                {
                    ["role"] = "user",
                    ["content"] = new object[] { new Dictionary<string, object> { ["type"] = "text", ["text"] = text } }
                }
            };
            try
            {
                _stdin.WriteLine(_json.Serialize(msg));
                _stdin.Flush();
            }
            catch (Exception e) { Emit("error", "Could not send to claude: " + e.Message); SetBusy(false); }
        }

        /// Stop the current reply: ends the process; the next message resumes the same conversation.
        public void Stop()
        {
            Kill();
            if (Busy) { Emit("info", "Stopped."); SetBusy(false); }
        }

        /// Forget the conversation: the next message starts a new one (the old one stays in the Chats list).
        public void New()
        {
            Kill();
            SessionId = null; _title = null; _listedId = null;
            Transcript.Clear();
            SetBusy(false);
            Transcript.Add(Tuple.Create("info", "New chat. Earlier chats: Chats button."));
            FireReset();
        }

        /// Continue an earlier chat: its messages are read back from Claude Code's own transcript file.
        public void Open(ChatInfo chat)
        {
            Kill();
            SessionId = chat.Id; _title = chat.Title; _listedId = chat.Id;
            Transcript.Clear();
            SetBusy(false);
            try { LoadHistory(chat.Id); } catch (Exception e) { Log.Error("LoadHistory", e); }
            Transcript.Add(Tuple.Create("info", $"Reopened chat from {chat.When:g}. Type to continue."));
            FireReset();
        }

        private void FireReset()
        {
            try { Reset?.Invoke(); } catch (Exception e) { Log.Error("Reset handler", e); }
        }

        /// Claude Code keeps every session in ~/.claude/projects/<cwd with non-alphanumerics as '-'>/<id>.jsonl.
        private void LoadHistory(string id)
        {
            var dir = System.Text.RegularExpressions.Regex.Replace(WorkingDirectory, "[^A-Za-z0-9]", "-");
            var file = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                                    ".claude", "projects", dir, id + ".jsonl");
            if (!File.Exists(file)) { Transcript.Add(Tuple.Create("info", "(earlier messages not found)")); return; }
            foreach (var line in File.ReadLines(file, Encoding.UTF8))
            {
                Dictionary<string, object> r;
                try { r = _json.DeserializeObject(line) as Dictionary<string, object>; } catch { continue; }
                var type = Str(r, "type");
                if (type != "user" && type != "assistant") continue;
                if (r.TryGetValue("isSidechain", out var sc) && sc is bool b && b) continue;
                if (!(r.TryGetValue("message", out var m) && m is Dictionary<string, object> mm)) continue;
                mm.TryGetValue("content", out var c);
                if (type == "user")
                {
                    string text = c as string;
                    if (text == null && c is object[] arr)
                        foreach (var o in arr)
                            if (o is Dictionary<string, object> bd && Str(bd, "type") == "text") text = Str(bd, "text");
                    if (string.IsNullOrEmpty(text)) continue;                 // tool results
                    if (text.StartsWith("[Solid Edge:"))                       // our unseen context line
                    {
                        int nl = text.IndexOf('\n');
                        text = nl >= 0 ? text.Substring(nl + 1) : "";
                    }
                    if (text.StartsWith("<")) continue;                        // harness notes
                    if (text.Trim().Length > 0) Transcript.Add(Tuple.Create("you", text));
                }
                else
                    foreach (var bd in Blocks(r))
                    {
                        if (Str(bd, "type") == "text" && !string.IsNullOrEmpty(Str(bd, "text")))
                            Transcript.Add(Tuple.Create("claude", Str(bd, "text")));
                        else if (Str(bd, "type") == "tool_use")
                            Transcript.Add(Tuple.Create("tool", Pretty(Str(bd, "name"))));
                    }
            }
        }

        /// The add-in's chats, newest first.
        public static List<ChatInfo> RecentChats(int max = 20)
        {
            var list = ReadChats();
            list.Sort((a, b) => b.When.CompareTo(a.When));
            return list.Count > max ? list.GetRange(0, max) : list;
        }

        private static List<ChatInfo> ReadChats()
        {
            var list = new List<ChatInfo>();
            try
            {
                if (!File.Exists(ChatsFile)) return list;
                foreach (var line in File.ReadAllLines(ChatsFile, Encoding.UTF8))
                {
                    var p = line.Split(new[] { '\t' }, 3);
                    if (p.Length == 3 && DateTime.TryParse(p[1], null,
                            System.Globalization.DateTimeStyles.RoundtripKind, out var when))
                        list.Add(new ChatInfo { Id = p[0], When = when, Title = p[2] });
                }
            }
            catch (Exception e) { Log.Error("ReadChats", e); }
            return list;
        }

        /// Remember the current chat (after each reply): id, time, first message.
        private void RememberChat()
        {
            try
            {
                if (SessionId == null) return;
                var list = ReadChats();
                list.RemoveAll(x => x.Id == SessionId || (_listedId != null && x.Id == _listedId));
                list.Add(new ChatInfo { Id = SessionId, When = DateTime.Now, Title = _title ?? "(chat)" });
                _listedId = SessionId;
                list.Sort((a, b) => b.When.CompareTo(a.When));
                if (list.Count > 50) list.RemoveRange(50, list.Count - 50);
                Directory.CreateDirectory(Path.GetDirectoryName(ChatsFile));
                var lines = new List<string>();
                foreach (var x in list) lines.Add($"{x.Id}\t{x.When:o}\t{x.Title.Replace('\t', ' ')}");
                File.WriteAllLines(ChatsFile, lines, new UTF8Encoding(false));
            }
            catch (Exception e) { Log.Error("RememberChat", e); }
        }

        public void Shutdown() => Kill();

        private void Start()
        {
            var exe = FindClaude();
            if (exe == null) { Emit("error", "claude.exe not found (install Claude Code, or the VS Code extension)."); return; }
            var args = new StringBuilder("-p --input-format stream-json --output-format stream-json --verbose ");
            args.Append("--include-partial-messages --permission-mode acceptEdits ");
            args.Append("--allowedTools");
            foreach (var a in Allowed) args.Append(' ').Append(Quote(a));
            args.Append(" --append-system-prompt ").Append(Quote(SystemNote));
            if (SessionId != null) args.Append(" --resume ").Append(SessionId);
            var psi = new ProcessStartInfo(exe, args.ToString())
            {
                WorkingDirectory = WorkingDirectory,
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
            };
            try
            {
                _proc = Process.Start(psi);
                _stdin = new StreamWriter(_proc.StandardInput.BaseStream, new UTF8Encoding(false)) { AutoFlush = false };
                var p = _proc;
                new Thread(() => ReadLoop(p)) { IsBackground = true, Name = "claude stdout" }.Start();
                new Thread(() => ErrLoop(p)) { IsBackground = true, Name = "claude stderr" }.Start();
                Log.Write($"claude started pid={_proc.Id} cwd={WorkingDirectory} resume={SessionId ?? "-"}");
                Emit("info", SessionId == null ? "Starting Claude..." : "Resuming the conversation...");
            }
            catch (Exception e)
            {
                Log.Error("ClaudeSession.Start", e);
                Emit("error", "Could not start claude.exe: " + e.Message);
                _proc = null;
            }
        }

        private void ReadLoop(Process p)
        {
            try
            {
                string line;
                while ((line = p.StandardOutput.ReadLine()) != null) Handle(line);
            }
            catch (Exception e) { Log.Error("ReadLoop", e); }
            if (ReferenceEquals(p, _proc) && Busy) { Emit("error", "Claude stopped unexpectedly."); SetBusy(false); }
        }

        private void ErrLoop(Process p)
        {
            try
            {
                string line;
                while ((line = p.StandardError.ReadLine()) != null)
                    if (line.Trim().Length > 0) Log.Write("claude stderr: " + line);
            }
            catch { }
        }

        private void Handle(string line)
        {
            Dictionary<string, object> r;
            try { r = _json.DeserializeObject(line) as Dictionary<string, object>; }
            catch { Log.Write("claude non-json: " + line); return; }
            if (r == null) return;
            var type = Str(r, "type");
            switch (type)
            {
                case "system":
                    if (Str(r, "subtype") == "init")
                    {
                        SessionId = Str(r, "session_id") ?? SessionId;
                        Model = Str(r, "model");
                        Log.Write($"claude init session={SessionId} model={Model}");
                    }
                    break;
                case "stream_event":
                    var ev = r.TryGetValue("event", out var e) ? e as Dictionary<string, object> : null;
                    if (ev != null && Str(ev, "type") == "content_block_delta" &&
                        ev.TryGetValue("delta", out var d) && d is Dictionary<string, object> dd && Str(dd, "type") == "text_delta")
                    {
                        var t = Str(dd, "text");
                        _reply.Append(t);
                        Delta?.Invoke(t);
                    }
                    break;
                case "assistant":
                    foreach (var b in Blocks(r))
                    {
                        if (Str(b, "type") == "tool_use") Emit("tool", Pretty(Str(b, "name")));
                        else if (Str(b, "type") == "text")
                        {   // a finished text block: the streamed text, or the block itself if nothing streamed
                            var text = _reply.Length > 0 ? _reply.ToString() : Str(b, "text");
                            _reply.Clear();
                            if (!string.IsNullOrEmpty(text)) Emit("claude", text);
                        }
                    }
                    break;
                case "result":
                    if (_reply.Length > 0) { Emit("claude", _reply.ToString()); _reply.Clear(); }
                    var secs = (DateTime.Now - _turnStart).TotalSeconds;
                    if (Str(r, "subtype") != "success") Emit("error", "Claude: " + (Str(r, "result") ?? Str(r, "subtype")));
                    Emit("info", $"({secs:0} s)");
                    SessionId = Str(r, "session_id") ?? SessionId;
                    RememberChat();
                    SetBusy(false);
                    break;
            }
        }

        private static IEnumerable<Dictionary<string, object>> Blocks(Dictionary<string, object> r)
        {
            if (r.TryGetValue("message", out var m) && m is Dictionary<string, object> mm &&
                mm.TryGetValue("content", out var c) && c is object[] arr)
                foreach (var b in arr) if (b is Dictionary<string, object> bd) yield return bd;
        }

        private static string Pretty(string tool)
        {
            if (tool == null) return "tool";
            return tool.StartsWith("mcp__solid-edge__") ? "Solid Edge: " + tool.Substring(17) : tool;
        }

        private void Emit(string kind, string text)
        {
            Transcript.Add(Tuple.Create(kind, text));
            try { Line?.Invoke(kind, text); } catch (Exception e) { Log.Error("Line handler", e); }
        }

        private void SetBusy(bool b)
        {
            Busy = b;
            try { BusyChanged?.Invoke(b); } catch (Exception e) { Log.Error("Busy handler", e); }
        }

        private void Kill()
        {
            try
            {
                if (_proc != null && !_proc.HasExited)
                {
                    var pid = _proc.Id;
                    Log.Write($"claude stop pid={pid}");
                    try { _stdin?.Close(); } catch { }                 // graceful: claude exits and stops its MCP servers
                    if (!_proc.WaitForExit(3000))                      // else the whole tree (claude + MCP servers)
                        Process.Start(new ProcessStartInfo("taskkill", $"/T /F /PID {pid}")
                                      { UseShellExecute = false, CreateNoWindow = true })?.WaitForExit(5000);
                }
            }
            catch (Exception e) { Log.Error("Kill", e); }
            _proc = null;
            _stdin = null;
        }

        private static string Str(Dictionary<string, object> d, string k) =>
            d != null && d.TryGetValue(k, out var v) ? v as string : null;

        // Windows command-line quoting (CommandLineToArgvW rules): backslashes are literal unless they precede a quote.
        private static string Quote(string s)
        {
            var sb = new StringBuilder("\"");
            int slashes = 0;
            foreach (var ch in s)
            {
                if (ch == '\\') { slashes++; continue; }
                if (ch == '"') { sb.Append('\\', slashes * 2 + 1); sb.Append('"'); }
                else { sb.Append('\\', slashes); sb.Append(ch); }
                slashes = 0;
            }
            sb.Append('\\', slashes * 2);
            return sb.Append('"').ToString();
        }
    }
}
