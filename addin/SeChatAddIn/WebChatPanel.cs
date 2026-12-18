// The modern chat panel (0.6.0, user 2026-12-01 picked look 1): a WebView2 page (ui\chat.html, embedded) talking to
// the shared ClaudeSession through JSON messages. Falls back to the plain WinForms ChatPanel when WebView2 can't load
// or start, so the chat never disappears. Solid Edge ships its own WebView2Loader.dll (1.0.1245) in Program\; ours
// (with the managed WebView2 dlls) lives in C:\SE_AddIn and is loaded by full path (SetLoaderDllFolderPath).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.CompilerServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace SeChatAddIn
{
    /// Creates the web panel, or the plain one when the WebView2 dlls can't load. Kept apart from WebChatPanel so
    /// calling it never needs the WebView2 types.
    internal static class PanelFactory
    {
        public static System.Windows.Forms.Control Create(AddIn owner)
        {
            try { return MakeWeb(owner); }
            catch (Exception e) { Log.Error("web panel (using the plain panel)", e); return new ChatPanel(owner); }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static System.Windows.Forms.Control MakeWeb(AddIn owner) => new WebChatPanel(owner);
    }

    internal sealed class WebChatPanel : UserControl
    {
        private static bool _loaderSet;
        private static Dictionary<string, object> _auth;     // last `claude auth status` (shared by all pages)
        private static DateTime _authAt;

        private readonly AddIn _owner;
        private WebView2 _web;
        private bool _ready;
        private readonly System.Windows.Forms.Timer _ctxTimer = new System.Windows.Forms.Timer { Interval = 1500 };
        private string _lastCtx;
        private readonly JavaScriptSerializer _json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        private ClaudeSession S => ClaudeSession.Shared;

        public WebChatPanel(AddIn owner)
        {
            _owner = owner;
            _web = new WebView2 { Dock = DockStyle.Fill };
            Controls.Add(_web);
            S.Line += OnLine; S.Delta += OnDelta; S.ThinkDelta += OnThink; S.LimitsChanged += OnLimits; S.BusyChanged += OnBusy; S.Reset += OnReset;
            S.PermissionAsked += OnAsk; S.PermissionDone += OnAskDone;
            S.AuthNeeded += OnAuthNeeded; S.AuthOutput += OnAuthOutput; S.AuthFinished += OnAuthFinished;
            S.ThemeChanged += OnTheme;
            _ctxTimer.Tick += (s, e) => PushContext(false);
            Init();
        }

        private async void Init()
        {
            try
            {
                if (!_loaderSet)
                {
                    try { CoreWebView2Environment.SetLoaderDllFolderPath(AddIn.Folder); } catch (Exception e) { Log.Error("SetLoaderDllFolderPath", e); }
                    _loaderSet = true;
                }
                var data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                        "SolidEdgeMCP", "webview2");
                var env = await CoreWebView2Environment.CreateAsync(null, data, null);
                await _web.EnsureCoreWebView2Async(env);
                var c = _web.CoreWebView2;
                c.Settings.AreDevToolsEnabled = false;
                c.Settings.IsStatusBarEnabled = false;
                c.Settings.IsZoomControlEnabled = false;
                c.Settings.AreBrowserAcceleratorKeysEnabled = false;
                c.WebMessageReceived += OnWebMessage;
                c.NewWindowRequested += (s, e) => { e.Handled = true; OpenExternal(e.Uri); };
                c.NavigationStarting += (s, e) =>
                {
                    if (e.Uri.StartsWith("http", StringComparison.OrdinalIgnoreCase)) { e.Cancel = true; OpenExternal(e.Uri); }
                };
                c.NavigateToString(Page());
                Log.Write("web panel ready (WebView2 " + env.BrowserVersionString + ")");
            }
            catch (Exception e)
            {
                Log.Error("WebView2 start (using the plain panel)", e);
                Fallback();
            }
        }

        private void Fallback()
        {
            try
            {
                Unsubscribe();
                _ctxTimer.Stop();
                if (_web != null) { Controls.Remove(_web); _web.Dispose(); _web = null; }
                Controls.Add(new ChatPanel(_owner) { Dock = DockStyle.Fill });
            }
            catch (Exception e) { Log.Error("Fallback", e); }
        }

        private static string Page()
        {
            using (var st = typeof(WebChatPanel).Assembly.GetManifestResourceStream("chat.html"))
            using (var rd = new StreamReader(st)) return rd.ReadToEnd();
        }

        private static void OpenExternal(string url)
        {
            if (url != null && (url.StartsWith("https://") || url.StartsWith("http://")))
                try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); } catch (Exception e) { Log.Error("open url", e); }
        }

        // ---- page -> add-in -------------------------------------------------------------------------------------
        private void OnWebMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            try
            {
                var m = _json.DeserializeObject(e.WebMessageAsJson) as Dictionary<string, object>;
                if (m == null) return;
                string t = Str(m, "t");
                switch (t)
                {
                    case "ready": _ready = true; SendInit(); CheckAuth(false); _ctxTimer.Start(); break;
                    case "send":
                        List<Tuple<string, string>> imgs = null;
                        if (m.TryGetValue("images", out var io) && io is object[] ia)
                            foreach (var o in ia)
                                if (o is Dictionary<string, object> d && Str(d, "media") is string mt &&
                                    mt.StartsWith("image/") && Str(d, "data") is string b64 && b64.Length > 0)
                                    (imgs = imgs ?? new List<Tuple<string, string>>()).Add(Tuple.Create(mt, b64));
                        List<Tuple<string, string>> pdfs = null;     // (file name, base64)
                        if (m.TryGetValue("pdfs", out var po) && po is object[] pa)
                            foreach (var o in pa)
                                if (o is Dictionary<string, object> d && Str(d, "data") is string b64 && b64.Length > 0)
                                    (pdfs = pdfs ?? new List<Tuple<string, string>>()).Add(Tuple.Create(Str(d, "name") ?? "attachment.pdf", b64));
                        S.Send(Str(m, "text"), _owner.ContextLine(), imgs, pdfs);
                        break;
                    case "stop": S.Stop(); break;
                    case "new": S.New(); break;
                    case "clearchat":
                        if (!S.ClearChats(m.TryGetValue("all", out var all) && all is bool allb && allb ? null : Str(m, "id"))) break;
                        goto case "chats";
                    case "chats":
                        var list = new List<object>();
                        foreach (var ch in ClaudeSession.RecentChats())
                            list.Add(new Dictionary<string, object> { ["id"] = ch.Id, ["title"] = ch.Title,
                                ["when"] = ch.When.ToString("MMM d HH:mm"), ["current"] = ch.Id == S.SessionId });
                        Post(new Dictionary<string, object> { ["t"] = "chats", ["list"] = list });
                        break;
                    case "open":
                        var id = Str(m, "id");
                        var chat = ClaudeSession.RecentChats(50).Find(x => x.Id == id);
                        if (chat != null) S.Open(chat);
                        break;
                    case "answer": S.Answer(Str(m, "id"), m.TryGetValue("allow", out var a) && a is bool ab && ab); break;
                    case "choice":
                        if (!S.SetModelEffort(Str(m, "model"), Str(m, "effort")))
                            Post(new Dictionary<string, object> { ["t"] = "line", ["kind"] = "info",
                                ["text"] = "Wait for the reply to finish, then change model / effort." });
                        SendChoice();
                        break;
                    case "login": S.Login(Str(m, "mode")); Post(Auth("working")); break;
                    case "logincode": S.LoginInput(Str(m, "text")); break;
                    case "logincancel": S.CancelLogin(); CheckAuth(true); break;
                    case "logout": S.Logout(); CheckAuth(true); break;
                    case "openurl": OpenExternal(Str(m, "url")); break;
                    case "report": MakeReport(); break;
                    case "usage":
                        int days = m.TryGetValue("days", out var dv) && dv is int di ? di : 7;
                        Post(new Dictionary<string, object> { ["t"] = "usage", ["days"] = days, ["rows"] = UsageLog.Read(days) });
                        break;
                    case "usageopen":
                        System.IO.Directory.CreateDirectory(UsageLog.Folder);
                        Process.Start(new ProcessStartInfo("explorer.exe", "\"" + UsageLog.Folder + "\"") { UseShellExecute = true });
                        break;
                    case "theme": S.SetTheme(Str(m, "value")); break;
                    case "workspace": ChangeWorkspace(); break;
                    case "copy":
                        string ct = Str(m, "text");
                        if (!string.IsNullOrEmpty(ct)) Clipboard.SetText(ct.Replace("\r\n", "\n").Replace("\n", "\r\n"));
                        break;
                    case "workspaceopen":
                        Process.Start(new ProcessStartInfo("explorer.exe", "\"" + S.WorkingDirectory + "\"") { UseShellExecute = true });
                        break;
                    case "skills": SendSkills(null); break;
                    case "skillsopen":
                        System.IO.Directory.CreateDirectory(SkillStore.Folder);
                        Process.Start(new ProcessStartInfo("explorer.exe", "\"" + SkillStore.Folder + "\"") { UseShellExecute = true });
                        break;
                    case "skillimport": ImportSkill(Str(m, "kind"), Str(m, "source"), m.TryGetValue("overwrite", out var ow) && ow is bool owb && owb); break;
                    case "skilltoggle": ToggleSkill(Str(m, "id"), m.TryGetValue("on", out var on) && on is bool onb && onb); break;
                }
            }
            catch (Exception ex) { Log.Error("OnWebMessage", ex); }
        }

        // ---- add-in -> page -------------------------------------------------------------------------------------
        private void SendInit()
        {
            var tr = new List<object>();
            foreach (var x in S.Transcript.ToArray()) tr.Add(new object[] { x.Item1, x.Item2 });
            Post(new Dictionary<string, object>
            {
                ["t"] = "init", ["transcript"] = tr, ["busy"] = S.Busy, ["actualModel"] = S.Model,
                ["models"] = ClaudeSession.Models, ["efforts"] = ClaudeSession.Efforts,
                ["model"] = S.ModelChoice, ["effort"] = S.EffortChoice, ["theme"] = S.Theme,
                ["version"] = typeof(AddIn).Assembly.GetName().Version.ToString(3),
                ["server"] = _serverVersion, ["workspace"] = S.WorkingDirectory,
                ["se"] = _owner.SolidEdgeVersion(), ["tc"] = _owner.TeamcenterOn(), ["limits"] = S.Limits
            });
            if (S.Busy)   // opened mid-reply (e.g. the file the floating chat just opened): show the text so far
            {
                var part = S.PartialReply;
                if (part.Length > 0) Post(new Dictionary<string, object> { ["t"] = "delta", ["text"] = part });
            }
            PushContext(true);
            RefreshServerVersion();
        }

        // ---- server version (start screen) + problem report zip ---------------------------------------------------
        private static string _serverVersion;      // last one found (shown at once, refreshed in the background)

        private void RefreshServerVersion()
        {
            var ws = S.WorkingDirectory;
            ThreadPool.QueueUserWorkItem(_ =>
            {
                var v = ServerInfo.ServerVersion(ws);
                if (v == null || v == _serverVersion) return;
                _serverVersion = v;
                Ui(() => Post(new Dictionary<string, object> { ["t"] = "server", ["version"] = v }));
            });
        }

        private void MakeReport()
        {
            var info = new StringBuilder();
            info.AppendLine($"time: {DateTime.Now:yyyy-MM-dd HH:mm:ss}");
            info.AppendLine($"server: {_serverVersion ?? "unknown"}");
            info.AppendLine($"chat panel: {typeof(AddIn).Assembly.GetName().Version.ToString(3)}");
            info.AppendLine($"Solid Edge: {_owner.SolidEdgeVersion()}, Teamcenter: {_owner.TeamcenterOn()?.ToString() ?? "unknown"}");
            info.AppendLine($"model: {S.Model ?? S.ModelChoice ?? "default"}");
            info.AppendLine($"Windows: {Environment.OSVersion.VersionString}");
            ThreadPool.QueueUserWorkItem(_ =>
            {
                string text;
                try
                {
                    var zip = ServerInfo.MakeReportZip(info.ToString(), out var n);
                    Log.Write("report zip " + zip);
                    try { Process.Start("explorer.exe", "/select,\"" + zip + "\""); } catch { }
                    text = $"Report saved on your Desktop: {Path.GetFileName(zip)} ({n} logged problem" +
                           (n == 1 ? "" : "s") + " + logs). Send this file to the person who maintains the Solid Edge tools.";
                }
                catch (Exception ex) { Log.Error("MakeReport", ex); text = "Could not make the report zip: " + ex.Message; }
                Ui(() => Post(new Dictionary<string, object> { ["t"] = "line", ["kind"] = "info", ["text"] = text }));
            });
        }

        private void SendSkills(Dictionary<string, object> result)
        {
            var list = new List<object>();
            foreach (var sk in SkillStore.List())
                list.Add(new Dictionary<string, object> { ["name"] = sk.Name, ["desc"] = sk.Description, ["id"] = sk.Id, ["on"] = sk.Enabled });
            var msg = new Dictionary<string, object> { ["t"] = "skills", ["folder"] = SkillStore.Folder, ["list"] = list };
            if (result != null) msg["result"] = result;
            Post(msg);
        }

        /// Account menu > Workspace > Change folder: pick a folder; the session saves it, sets up its .mcp.json
        /// and starts a new chat (that Reset re-sends init with the new workspace).
        private void ChangeWorkspace()
        {
            string folder;
            using (var dlg = new FolderBrowserDialog
            {
                Description = "Choose the workspace folder: Claude works in it, and its CLAUDE.md (rules) and .claude\\skills (skills) are used.",
                ShowNewFolderButton = true, SelectedPath = S.WorkingDirectory
            })
            {
                if (dlg.ShowDialog(this) != DialogResult.OK) return;
                folder = dlg.SelectedPath;
            }
            var problem = S.SetWorkspace(folder);
            if (problem != null)
                Post(new Dictionary<string, object> { ["t"] = "line", ["kind"] = "info", ["text"] = problem });
            else
                RefreshServerVersion();
        }

        /// kind "folder" / "zip" opens a picker; "again" re-runs `source` (after the user said replace).
        private void ImportSkill(string kind, string source, bool overwrite)
        {
            if (kind == "folder")
                using (var dlg = new FolderBrowserDialog { Description = "Choose a skill folder (with SKILL.md), or a folder of skills", ShowNewFolderButton = false })
                {
                    if (dlg.ShowDialog(this) != DialogResult.OK) return;
                    source = dlg.SelectedPath;
                }
            else if (kind == "zip")
                using (var dlg = new OpenFileDialog { Title = "Choose a skill .zip", Filter = "Skill package (*.zip)|*.zip" })
                {
                    if (dlg.ShowDialog(this) != DialogResult.OK) return;
                    source = dlg.FileName;
                }
            if (string.IsNullOrEmpty(source)) return;
            var r = SkillStore.Import(source, overwrite);
            if (r.Imported.Count > 0)
                S.ReloadSkills((r.Imported.Count == 1 ? "Skill imported: " : "Skills imported: ") + string.Join(", ", r.Imported) + ".");
            SendSkills(new Dictionary<string, object>
            {
                ["source"] = source, ["imported"] = r.Imported, ["conflicts"] = r.Conflicts, ["problems"] = r.Problems
            });
        }

        /// Tick = use the skill, no tick = don't (SkillStore.SetEnabled). Not while a reply runs: Claude may be
        /// reading that skill's files.
        private void ToggleSkill(string id, bool on)
        {
            string problem = S.Busy ? "Wait for the reply to finish, then switch skills on / off." : SkillStore.SetEnabled(id, on);
            if (problem == null) S.ReloadSkills($"Skill {id} {(on ? "on" : "off")}.");
            SendSkills(problem == null ? null : new Dictionary<string, object>
            {
                ["imported"] = new List<string>(), ["conflicts"] = new List<string>(), ["problems"] = new List<string> { problem }
            });
        }

        private void SendChoice() =>
            Post(new Dictionary<string, object> { ["t"] = "choice", ["model"] = S.ModelChoice, ["effort"] = S.EffortChoice });

        private void PushContext(bool force)
        {
            if (!_ready || (!Visible && !force)) return;
            var info = _owner.ContextInfo();
            var tc = _owner.TeamcenterOn();
            var key = (info == null ? "-" : $"{info.Item1}|{info.Item2}|{info.Item3}") + $"|{S.Model}|{tc}";
            if (!force && key == _lastCtx) return;
            _lastCtx = key;
            Post(new Dictionary<string, object>
            {
                ["t"] = "ctx", ["doc"] = info?.Item1, ["unsaved"] = info?.Item2 ?? false, ["sel"] = info?.Item3 ?? 0,
                ["actualModel"] = S.Model, ["tc"] = tc
            });
        }

        /// Sign-in state: from the cache (60 s) unless forced; the check runs off the UI thread (0.3 s).
        private void CheckAuth(bool force)
        {
            if (!force && _auth != null && (DateTime.Now - _authAt).TotalSeconds < 60) { Post(Auth(null)); return; }
            Post(Auth("checking"));
            new Thread(() =>
            {
                var st = S.AuthStatus();
                _auth = st; _authAt = DateTime.Now;
                Ui(() => Post(Auth(null)));
            }) { IsBackground = true }.Start();
        }

        private Dictionary<string, object> Auth(string state)
        {
            var a = _auth;
            bool signedIn = a != null && a.TryGetValue("loggedIn", out var li) && li is bool lb && lb;
            return new Dictionary<string, object>
            {
                ["t"] = "auth", ["state"] = state ?? (a == null ? "unknown" : signedIn ? "in" : "out"),
                ["email"] = Str(a, "email"), ["plan"] = Str(a, "subscriptionType"), ["method"] = Str(a, "authMethod"),
                ["org"] = Str(a, "orgName")
            };
        }

        private void OnLine(string kind, string text) => Ui(() =>
            Post(new Dictionary<string, object> { ["t"] = "line", ["kind"] = kind, ["text"] = text }));
        private void OnDelta(string text) => Ui(() => Post(new Dictionary<string, object> { ["t"] = "delta", ["text"] = text }));
        private void OnLimits() => Ui(() => Post(new Dictionary<string, object> { ["t"] = "limits", ["limits"] = S.Limits }));
        private void OnThink(string text) => Ui(() => Post(new Dictionary<string, object> { ["t"] = "think", ["text"] = text }));
        private void OnBusy(bool busy) => Ui(() =>
        {
            Post(new Dictionary<string, object> { ["t"] = "busy", ["busy"] = busy, ["actualModel"] = S.Model });
            if (!busy) SendChoice();
        });
        private void OnReset() => Ui(SendInit);
        private void OnTheme() => Ui(() => Post(new Dictionary<string, object> { ["t"] = "theme", ["value"] = S.Theme }));
        private void OnAsk(string id, string tool, string what) => Ui(() =>
            Post(new Dictionary<string, object> { ["t"] = "ask", ["id"] = id, ["tool"] = tool, ["what"] = what }));
        private void OnAskDone(string id) => Ui(() => Post(new Dictionary<string, object> { ["t"] = "askdone", ["id"] = id }));
        private void OnAuthNeeded() => Ui(() => CheckAuth(true));
        private void OnAuthOutput(string line) => Ui(() =>
            Post(new Dictionary<string, object> { ["t"] = "authline", ["text"] = line }));
        private void OnAuthFinished(bool ok) => Ui(() => { _authAt = DateTime.MinValue; CheckAuth(true); });

        private void Post(object o)
        {
            try { if (_ready && _web?.CoreWebView2 != null) _web.CoreWebView2.PostWebMessageAsJson(_json.Serialize(o)); }
            catch (Exception e) { Log.Error("Post", e); }
        }

        private void Ui(Action a)
        {
            try
            {
                if (IsDisposed || !IsHandleCreated) return;
                if (InvokeRequired) BeginInvoke(a); else a();
            }
            catch (Exception e) { Log.Error("WebChatPanel.Ui", e); }
        }

        private void Unsubscribe()
        {
            S.Line -= OnLine; S.Delta -= OnDelta; S.ThinkDelta -= OnThink; S.LimitsChanged -= OnLimits; S.BusyChanged -= OnBusy; S.Reset -= OnReset;
            S.PermissionAsked -= OnAsk; S.PermissionDone -= OnAskDone;
            S.AuthNeeded -= OnAuthNeeded; S.AuthOutput -= OnAuthOutput; S.AuthFinished -= OnAuthFinished;
            S.ThemeChanged -= OnTheme;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) { Unsubscribe(); _ctxTimer.Dispose(); }
            base.Dispose(disposing);
        }

        private static string Str(Dictionary<string, object> d, string k) =>
            d != null && d.TryGetValue(k, out var v) ? v as string : null;
    }
}
