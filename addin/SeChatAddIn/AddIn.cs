// Solid Edge add-in (0.4.0): Claude DOCKED in every document's EdgeBar (user 2026-12-01: "I still want docked chat
// window") + a floating window owned by Solid Edge for the start screen (no document = no EdgeBar). All of them show
// the same conversation (ClaudeSession.Shared). The floating window shows while no document is open and hides when
// the first docked page appears; Ctrl+Alt+C toggles it any time. Close (X) just hides it.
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

        private object _app;
        private ChatWindow _window;
        private KeyHook _hook;
        private ISolidEdgeBarEx2 _edgeBar;
        private IConnectionPoint _edgeBarCp;
        private int _edgeBarCookie;
        private readonly List<Page> _pages = new List<Page>();

        private class Page
        {
            public object Document;
            public int HWnd;
            public ChatPanel Panel;
            public PageHost Host;
        }

        public void OnConnection(object Application, int ConnectMode, object AddInInstance)
        {
            try
            {
                Log.Write($"OnConnection mode={ConnectMode} pid={System.Diagnostics.Process.GetCurrentProcess().Id}");
                _app = Application;
                var seHwnd = new IntPtr((int)((dynamic)Application).hWnd);
                _window = new ChatWindow(this, seHwnd);
                _window.ShowDocked();
                _hook = new KeyHook(Keys.C, ctrl: true, alt: true, onPress: Toggle);
                Log.Write($"chat window shown (owner hWnd={seHwnd}); Ctrl+Alt+C toggles");
                try
                {
                    _edgeBar = (ISolidEdgeBarEx2)AddInInstance;
                    var cpc = (IConnectionPointContainer)((ISEAddInEx)AddInInstance).get_AddInEdgeBarEvents();
                    var iid = typeof(ISEAddInEdgeBarEvents).GUID;
                    cpc.FindConnectionPoint(ref iid, out _edgeBarCp);
                    _edgeBarCp.Advise(this, out _edgeBarCookie);
                    Log.Write($"EdgeBar events advised, cookie {_edgeBarCookie}");
                }
                catch (Exception e) { Log.Error("EdgeBar setup (floating window only)", e); }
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
                _hook?.Dispose();
                foreach (var p in _pages.ToArray()) Remove(p);
                if (_edgeBarCp != null && _edgeBarCookie != 0) _edgeBarCp.Unadvise(_edgeBarCookie);
                _edgeBarCp = null; _edgeBar = null;
                _window?.SavePlace();
                _window?.CloseForGood();
                _window = null; _hook = null; _app = null;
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
                _edgeBar.AddPageEx2(theDocument, res, 0, 0, "Claude", "Claude", "Claude", 0,
                                    Type.Missing, Type.Missing, Type.Missing, out int hWnd);
                Log.Write($"AddPage '{DocName(theDocument)}': EdgeBar page hWnd={hWnd}");
                if (hWnd == 0) return;
                var panel = new ChatPanel(this);
                panel.CreateControl();
                Native.SetParent(panel.Handle, (IntPtr)hWnd);
                var host = new PageHost((IntPtr)hWnd, panel);
                host.Fit();
                panel.Show();
                _pages.Add(new Page { Document = theDocument, HWnd = hWnd, Panel = panel, Host = host });
                if (_window != null && _window.Visible) { _window.SavePlace(); _window.Hide(); }   // docked now
            }
            catch (Exception e) { Log.Error("AddPage", e); }
        }

        public void RemovePage(object theDocument)
        {
            try
            {
                var p = _pages.Find(x => ReferenceEquals(x.Document, theDocument));
                if (p != null) Remove(p);
                if (_pages.Count == 0 && _window != null && !_window.Visible) _window.ShowDocked();   // back to start screen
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

        private static string DocName(object doc)
        {
            try { return ((dynamic)doc).Name; } catch { return "?"; }
        }

        private void Toggle()
        {
            try { if (_window != null) { if (_window.Visible) _window.Hide(); else _window.ShowDocked(); } }
            catch (Exception e) { Log.Error("Toggle", e); }
        }

        // ---- helpers used by the panel -----------------------------------------------------------------
        internal string SolidEdgeVersion()
        {
            try { return ((dynamic)_app).Version; } catch { return "?"; }
        }

        internal string ActiveDocumentName()
        {
            try { return ((dynamic)_app).ActiveDocument?.Name ?? "(none)"; } catch { return "(none)"; }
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
