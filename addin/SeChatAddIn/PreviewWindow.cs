// 0.15.0 (user 2026-12-18): the BUILD SKETCH preview window. When build_steps(preview=true) returns, the server has
// written an animated page (<data>\previews\build_sketch_*.html) and, inside the panel (SE_MCP_PREVIEW_WINDOW=panel),
// leaves the window to us: this window shows that page and its chat box talks to the SAME conversation
// (ClaudeSession.Shared): what the user types goes in like a panel message, replies stream back into the page.
// Owned by Solid Edge's main window (stays above it). Close / Esc hides it; a new sketch shows it again.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace SeChatAddIn
{
    internal sealed class PreviewWindow : Form
    {
        internal static readonly string Folder = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SolidEdgeMCP", "previews");
        private static string PlaceFile => Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SolidEdgeMCP", "preview_place.txt");

        private readonly AddIn _addIn;
        private readonly IntPtr _owner;
        private WebView2 _web;
        private bool _webStarted, _ready, _closing;
        private string _pending;                 // page to show once WebView2 is up
        private readonly JavaScriptSerializer _json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        private ClaudeSession S => ClaudeSession.Shared;

        public PreviewWindow(AddIn addIn, IntPtr seMainWindow)
        {
            _addIn = addIn;
            _owner = seMainWindow;
            Text = "Build sketch";
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            MinimumSize = new Size(640, 420);
            BackColor = Color.FromArgb(28, 29, 32);
            FormClosing += (s, e) =>
            {
                if (!_closing && e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; SavePlace(); Hide(); }
            };
            ResizeEnd += (s, e) => SavePlace();
            var _ = Handle;                      // made now, on Solid Edge's UI thread: BeginInvoke works from any thread
            S.Line += OnLine; S.Delta += OnDelta; S.BusyChanged += OnBusy;
            S.SketchReady += OnSketch;
        }

        // ---- a sketch arrived (reader thread) ---------------------------------------------------------------------
        private void OnSketch(string page) => Ui(() => ShowSketch(page));

        private void ShowSketch(string page)
        {
            try
            {
                if (!IsSketchPage(page)) { Log.Write("preview: ignored page " + page); return; }
                if (!Visible)
                {
                    Bounds = SavedPlace() ?? Centred();
                    Show(new OwnerWindow(_owner));
                }
                if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
                Activate();
                _pending = page;
                if (!_webStarted) StartWeb();
                else if (_web?.CoreWebView2 != null) Navigate();
            }
            catch (Exception e) { Log.Error("ShowSketch", e); }
        }

        /// Only the server's own pages: build_sketch_*.html in <data>\previews.
        private static bool IsSketchPage(string page)
        {
            try
            {
                if (string.IsNullOrEmpty(page) || !File.Exists(page)) return false;
                var full = Path.GetFullPath(page);
                return string.Equals(Path.GetDirectoryName(full), Path.GetFullPath(Folder), StringComparison.OrdinalIgnoreCase)
                       && Path.GetFileName(full).StartsWith("build_sketch_", StringComparison.OrdinalIgnoreCase)
                       && full.EndsWith(".html", StringComparison.OrdinalIgnoreCase);
            }
            catch { return false; }
        }

        private async void StartWeb()
        {
            _webStarted = true;
            try
            {
                _web = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.FromArgb(28, 29, 32) };
                Controls.Add(_web);
                var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                try
                {   // the panel's own WebView2 folder (same process inside Solid Edge)
                    var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(local, "SolidEdgeMCP", "webview2"), null);
                    await _web.EnsureCoreWebView2Async(env);
                }
                catch (System.Runtime.InteropServices.COMException e) when ((uint)e.HResult == 0x8007139F)
                {   // that folder is in use by another process with other settings: use our own
                    Log.Write("preview: webview2 folder busy, using webview2_preview");
                    var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(local, "SolidEdgeMCP", "webview2_preview"), null);
                    await _web.EnsureCoreWebView2Async(env);
                }
                var c = _web.CoreWebView2;
                c.Settings.AreDevToolsEnabled = false;
                c.Settings.IsStatusBarEnabled = false;
                c.Settings.AreDefaultContextMenusEnabled = false;
                c.WebMessageReceived += OnWebMessage;
                c.WindowCloseRequested += (s, e) => { SavePlace(); Hide(); };
                c.NewWindowRequested += (s, e) => e.Handled = true;
                c.NavigationStarting += (s, e) =>
                {
                    _ready = false;
                    if (!e.Uri.StartsWith("file:", StringComparison.OrdinalIgnoreCase) || !IsSketchPage(new Uri(e.Uri).LocalPath))
                        e.Cancel = true;
                };
                Navigate();
            }
            catch (Exception e)
            {
                Log.Error("preview WebView2 start", e);
                _webStarted = false;
                if (_web != null) { Controls.Remove(_web); _web.Dispose(); _web = null; }
            }
        }

        private void Navigate()
        {
            if (_pending == null || _web?.CoreWebView2 == null) return;
            var page = _pending;
            _pending = null;
            _web.CoreWebView2.Navigate(new Uri(page).AbsoluteUri);
            Log.Write("preview: " + Path.GetFileName(page));
        }

        // ---- page -> conversation ---------------------------------------------------------------------------------
        private void OnWebMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            try
            {
                var m = _json.DeserializeObject(e.WebMessageAsJson) as Dictionary<string, object>;
                if (m == null) return;
                var t = m.TryGetValue("t", out var tv) ? tv as string : null;
                if (t == "ready")
                {
                    _ready = true;
                    Post(new Dictionary<string, object> { ["t"] = "busy", ["busy"] = S.Busy });
                }
                else if (t == "send" && m.TryGetValue("text", out var tx) && tx is string text && text.Trim().Length > 0)
                    S.Send(text, _addIn.ContextLine());
            }
            catch (Exception ex) { Log.Error("preview message", ex); }
        }

        // ---- conversation -> page ---------------------------------------------------------------------------------
        private void OnLine(string kind, string text) => Ui(() =>
            Post(new Dictionary<string, object> { ["t"] = "line", ["kind"] = kind, ["text"] = text }));
        private void OnDelta(string text) => Ui(() => Post(new Dictionary<string, object> { ["t"] = "delta", ["text"] = text }));
        private void OnBusy(bool busy) => Ui(() => Post(new Dictionary<string, object> { ["t"] = "busy", ["busy"] = busy }));

        private void Post(object o)
        {
            try { if (_ready && Visible && _web?.CoreWebView2 != null) _web.CoreWebView2.PostWebMessageAsJson(_json.Serialize(o)); }
            catch (Exception e) { Log.Error("preview Post", e); }
        }

        private void Ui(Action a)
        {
            try
            {
                if (IsDisposed || !IsHandleCreated) return;
                if (InvokeRequired) BeginInvoke(a); else a();
            }
            catch (Exception e) { Log.Error("PreviewWindow.Ui", e); }
        }

        // ---- place ------------------------------------------------------------------------------------------------
        private Rectangle Centred()
        {
            Native.GetWindowRect(_owner, out var r);
            int w = Math.Max(900, (int)((r.Right - r.Left) * 0.72)), h = Math.Max(600, (int)((r.Bottom - r.Top) * 0.78));
            var area = Screen.FromHandle(_owner).WorkingArea;
            w = Math.Min(w, area.Width); h = Math.Min(h, area.Height);
            return new Rectangle(r.Left + (r.Right - r.Left - w) / 2, r.Top + (r.Bottom - r.Top - h) / 2, w, h);
        }

        private static Rectangle? SavedPlace()
        {
            try
            {
                if (!File.Exists(PlaceFile)) return null;
                var p = File.ReadAllText(PlaceFile).Split(',');
                var rect = new Rectangle(int.Parse(p[0]), int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]));
                foreach (var s in Screen.AllScreens)
                    if (s.WorkingArea.IntersectsWith(rect)) return rect;
            }
            catch (Exception e) { Log.Error("preview SavedPlace", e); }
            return null;
        }

        private void SavePlace()
        {
            try
            {
                if (WindowState != FormWindowState.Normal || !Visible) return;
                Directory.CreateDirectory(Path.GetDirectoryName(PlaceFile));
                File.WriteAllText(PlaceFile, $"{Left},{Top},{Width},{Height}");
            }
            catch (Exception e) { Log.Error("preview SavePlace", e); }
        }

        public void CloseForGood()
        {
            try
            {
                S.Line -= OnLine; S.Delta -= OnDelta; S.BusyChanged -= OnBusy; S.SketchReady -= OnSketch;
                SavePlace();
                _closing = true;
                Close();
                Dispose();
            }
            catch (Exception e) { Log.Error("PreviewWindow.Close", e); }
        }

        private sealed class OwnerWindow : IWin32Window
        {
            public OwnerWindow(IntPtr h) { Handle = h; }
            public IntPtr Handle { get; }
        }
    }
}
