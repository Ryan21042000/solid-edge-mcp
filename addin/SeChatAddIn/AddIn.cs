// Solid Edge add-in: Claude DOCKED in every document's EdgeBar (0.5.0) + since 0.14.0 (user 2026-12-15) a floating
// window for the Solid Edge MAIN window only (no document open), shown / hidden by the user's macro button
// (SeChatToggle.exe). When a file opens the floating window hides and the chat goes on in the docked panel; when the
// last file closes it comes back if it was showing. Every view shows the same conversation (ClaudeSession.Shared).
// Rule: NOTHING may throw into Solid Edge - every entry point catches and logs (C:\SE_AddIn\addin.log).
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices.ComTypes;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace SeChatAddIn
{
    [ComVisible(true)]
    [Guid(AddIn.ClsId)]
    [ProgId("SeChatAddIn.AddIn")]
    [ClassInterface(ClassInterfaceType.None)]
    public class AddIn : ISolidEdgeAddIn, ISEAddInEdgeBarEvents
    {
        public const string ClsId = "6D2C9E41-8B3A-4F7E-9C15-2A7B5E0D4C93";

        // Solid Edge loads us from C:\SE_AddIn by CodeBase; .NET looks for our other dlls (WebView2) in Solid Edge's
        // Program folder. Resolve them from our own folder.
        internal static readonly string Folder = System.IO.Path.GetDirectoryName(typeof(AddIn).Assembly.Location);

        static AddIn()
        {
            AppDomain.CurrentDomain.AssemblyResolve += (s, e) =>
            {
                try
                {
                    var file = System.IO.Path.Combine(Folder, new System.Reflection.AssemblyName(e.Name).Name + ".dll");
                    return System.IO.File.Exists(file) ? System.Reflection.Assembly.LoadFrom(file) : null;
                }
                catch { return null; }
            };
        }

        private object _app;
        private ISolidEdgeBarEx2 _edgeBar;
        private IConnectionPoint _edgeBarCp;
        private int _edgeBarCookie;
        private readonly List<Page> _pages = new List<Page>();
        private FloatingWindow _floating;
        private PreviewWindow _preview;
        private ToggleWindow _toggle;
        private bool _restoreFloating;     // the floating window was showing when the first file opened

        private class Page
        {
            public object Document;
            public int HWnd;
            public Control Panel;
            public PageHost Host;
        }

        public void OnConnection(object Application, int ConnectMode, object AddInInstance)
        {
            try
            {
                Log.Write($"OnConnection mode={ConnectMode} pid={System.Diagnostics.Process.GetCurrentProcess().Id}");
                _app = Application;
                try
                {
                    var seHwnd = new IntPtr((int)((dynamic)Application).hWnd);
                    _floating = new FloatingWindow(this, seHwnd);
                    _toggle = new ToggleWindow(Toggle);
                    Log.Write($"floating window ready (owner hWnd={seHwnd}); toggle window {_toggle.Handle}");
                }
                catch (Exception e) { Log.Error("floating window setup", e); }
                try
                {
                    _preview = new PreviewWindow(this, new IntPtr((int)((dynamic)Application).hWnd));
                    Log.Write("build sketch preview window ready");
                }
                catch (Exception e) { Log.Error("preview window setup (sketches show in the chat only)", e); }
                try
                {
                    _edgeBar = (ISolidEdgeBarEx2)AddInInstance;
                    var cpc = (IConnectionPointContainer)((ISEAddInEx)AddInInstance).get_AddInEdgeBarEvents();
                    var iid = typeof(ISEAddInEdgeBarEvents).GUID;
                    cpc.FindConnectionPoint(ref iid, out _edgeBarCp);
                    _edgeBarCp.Advise(this, out _edgeBarCookie);
                    Log.Write($"EdgeBar events advised, cookie {_edgeBarCookie}");
                }
                catch (Exception e) { Log.Error("EdgeBar setup (no chat panel)", e); }
            }
            catch (Exception e) { Log.Error("OnConnection", e); }
        }

        public void OnConnectToEnvironment(string EnvCatID, object pEnvironmentDispatch, bool bFirstTime)
        {
            try { Log.Write($"OnConnectToEnvironment {EnvCatID} first={bFirstTime}"); }
            catch (Exception e) { Log.Error("OnConnectToEnvironment", e); }
        }

        public void OnDisconnection(int DisconnectMode)
        {
            try
            {
                Log.Write($"OnDisconnection mode={DisconnectMode}");
                ClaudeSession.Shared.Shutdown();
                foreach (var p in _pages.ToArray()) Remove(p);
                _toggle?.Dispose(); _toggle = null;
                _floating?.CloseForGood(); _floating = null;
                _preview?.CloseForGood(); _preview = null;
                if (_edgeBarCp != null && _edgeBarCookie != 0) _edgeBarCp.Unadvise(_edgeBarCookie);
                _edgeBarCp = null; _edgeBar = null;
                _app = null;
            }
            catch (Exception e) { Log.Error("OnDisconnection", e); }
        }

        // ---- EdgeBar events: one docked Claude page per document --------------------------------------
        public void AddPage(object theDocument)
        {
            try
            {
                if (theDocument == null || _edgeBar == null || _pages.Exists(p => ReferenceEquals(p.Document, theDocument))) return;
                string res = typeof(AddIn).Assembly.Location;   // no icon resource yet (phase 3)
                _edgeBar.AddPageEx2(theDocument, res, 0, 0, PanelTitle, PanelTitle, PanelTitle, 0,
                                    Type.Missing, Type.Missing, Type.Missing, out int hWnd);
                Log.Write($"AddPage '{DocName(theDocument)}': EdgeBar page hWnd={hWnd}");
                if (hWnd == 0) return;
                var panel = PanelFactory.Create(this);
                panel.CreateControl();
                Native.SetParent(panel.Handle, (IntPtr)hWnd);
                var host = new PageHost((IntPtr)hWnd, panel);
                host.Fit();
                panel.Show();
                _pages.Add(new Page { Document = theDocument, HWnd = hWnd, Panel = panel, Host = host });
                if (_floating != null && _floating.Visible)   // a file opened: the chat goes on in the docked panel
                {
                    _floating.HideFloating();
                    _restoreFloating = true;
                }
            }
            catch (Exception e) { Log.Error("AddPage", e); }
        }

        public void RemovePage(object theDocument)
        {
            try
            {
                var p = _pages.Find(x => ReferenceEquals(x.Document, theDocument));
                if (p != null) Remove(p);
                if (_pages.Count == 0 && _restoreFloating)   // the last file closed: back to the main window
                {
                    _restoreFloating = false;
                    _floating?.ShowFloating();
                }
            }
            catch (Exception e) { Log.Error("RemovePage", e); }
        }

        public void IsPageDisplayable(object theDocument, string EnvironmentCatID, out bool vbIsPageDisplayable)
        {
            vbIsPageDisplayable = true;
        }

        private void Remove(Page p)
        {
            try
            {
                Log.Write($"RemovePage hWnd={p.HWnd}");
                p.Host?.ReleaseHandle();
                p.Panel?.Dispose();
                _edgeBar?.RemovePage(p.Document, p.HWnd, 0);
            }
            catch (Exception e) { Log.Error("Remove", e); }
            _pages.Remove(p);
        }

        /// The macro button: on the main window (no file open) show / hide the floating window; with a file open,
        /// bring its docked panel to the front.
        private void Toggle()
        {
            if (_pages.Count > 0)
            {
                object active = null;
                try { active = ((dynamic)_app).ActiveDocument; } catch { }
                var p = _pages.Find(x => ReferenceEquals(x.Document, active)) ?? _pages[_pages.Count - 1];
                try { _edgeBar?.SetActivePage(p.Document, p.HWnd, 0); Log.Write($"toggle: docked page '{DocName(p.Document)}' to front"); }
                catch (Exception e) { Log.Error("SetActivePage", e); }
                return;
            }
            if (_floating == null) return;
            if (_floating.Visible) { _floating.HideFloating(); Log.Write("toggle: floating window hidden"); }
            else { _floating.ShowFloating(); Log.Write("toggle: floating window shown"); }
            _restoreFloating = false;
        }

        private static string DocName(object doc)
        {
            try { return ((dynamic)doc).Name; } catch { return "?"; }
        }

        // ---- helpers used by the panel -----------------------------------------------------------------
        internal const string PanelTitle = "Solid Edge Helper Agent";   // EdgeBar page caption (user 2026-12-04)

        /// Teamcenter mode, as the server reads it: "Teamcenter" in the Solid Edge caption. Null = can't tell.
        internal bool? TeamcenterOn()
        {
            try
            {
                string caption = ((dynamic)_app).Caption ?? "";
                return caption.IndexOf("Teamcenter", StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch { return null; }
        }

        internal string SolidEdgeVersion()
        {
            try { return ((dynamic)_app).Version; } catch { return "?"; }
        }

        internal string ActiveDocumentName()
        {
            try { return ((dynamic)_app).ActiveDocument?.Name ?? "(none)"; } catch { return "(none)"; }
        }

        /// What the status tags show: active document, unsaved?, selected items. Null = unknown.
        internal Tuple<string, bool, int> ContextInfo()
        {
            try
            {
                dynamic app = _app;
                if ((int)app.Documents.Count == 0) return null;
                dynamic doc = app.ActiveDocument;
                string path = doc.Path;
                int sel = 0;
                try { sel = (int)doc.SelectSet.Count; } catch { }
                return Tuple.Create((string)doc.Name, string.IsNullOrEmpty(path), sel);
            }
            catch { return null; }
        }

        /// One context line sent (unseen) with every message, so Claude works in the part the user has open.
        internal string ContextLine()
        {
            try
            {
                if ((int)((dynamic)_app).Documents.Count == 0) return "[Solid Edge: no document open]";
                dynamic doc = ((dynamic)_app).ActiveDocument;
                if (doc == null) return "[Solid Edge: no document open]";
                string path = doc.Path;
                string state = string.IsNullOrEmpty(path)
                    ? "an UNSAVED document - you may build in it: use it, don't create a new part"
                    : $"saved at {doc.FullName} (read-only for you)";
                return $"[Solid Edge: active document '{doc.Name}', {state}]";
            }
            catch { return "[Solid Edge: active document unknown]"; }
        }
    }

    // Keeps the panel filling the EdgeBar page: listens to the page window's WM_SIZE.
    internal class PageHost : NativeWindow
    {
        private readonly Control _child;

        public PageHost(IntPtr pageHwnd, Control child)
        {
            _child = child;
            AssignHandle(pageHwnd);
        }

        public void Fit()
        {
            if (Native.GetClientRect(Handle, out var r))
                _child.SetBounds(0, 0, r.Right - r.Left, r.Bottom - r.Top);
        }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == Native.WM_SIZE)
            {
                try { Fit(); } catch (Exception e) { Log.Error("PageHost.Fit", e); }
            }
        }
    }
}
