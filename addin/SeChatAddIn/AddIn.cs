// Phase 1 "hello world": a Solid Edge add-in that docks an EdgeBar page with a placeholder chat panel.
// Proves: per-user (HKCU) registration loads, the EdgeBar page appears, a WinForms panel lives in it.
// Rule: NOTHING may throw into Solid Edge - every entry point catches and logs (C:\SE_AddIn\addin.log).
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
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
        private object _addIn;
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
                _addIn = AddInInstance;
                _edgeBar = (ISolidEdgeBarEx2)AddInInstance;
                Log.Write("EdgeBar interface OK");
                var src = ((ISEAddInEx)AddInInstance).get_AddInEdgeBarEvents();
                var cpc = (IConnectionPointContainer)src;
                var iid = typeof(ISEAddInEdgeBarEvents).GUID;
                cpc.FindConnectionPoint(ref iid, out _edgeBarCp);
                _edgeBarCp.Advise(this, out _edgeBarCookie);
                Log.Write($"EdgeBar events advised, cookie {_edgeBarCookie}");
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
                if (_edgeBarCp != null && _edgeBarCookie != 0) _edgeBarCp.Unadvise(_edgeBarCookie);
                _edgeBarCp = null; _edgeBar = null; _addIn = null; _app = null;
            }
            catch (Exception e) { Log.Error("OnDisconnection", e); }
        }

        // ---- EdgeBar events -----------------------------------------------------------------------------
        public void AddPage(object theDocument)
        {
            try
            {
                if (theDocument == null || _pages.Exists(p => ReferenceEquals(p.Document, theDocument))) return;
                string name = DocName(theDocument);
                // no icon resource yet: our own dll as the resource file, bitmap id 0 (to be replaced in phase 3)
                string res = typeof(AddIn).Assembly.Location;
                _edgeBar.AddPageEx2(theDocument, res, 0, 0, "Claude", "Claude", "Claude", 0,
                                    Type.Missing, Type.Missing, Type.Missing, out int hWnd);
                Log.Write($"AddPage '{name}': EdgeBar page hWnd={hWnd}");
                if (hWnd == 0) return;
                var panel = new ChatPanel(this);
                panel.CreateControl();
                Native.SetParent(panel.Handle, (IntPtr)hWnd);
                var host = new PageHost((IntPtr)hWnd, panel);
                host.Fit();
                panel.Show();
                _pages.Add(new Page { Document = theDocument, HWnd = hWnd, Panel = panel, Host = host });
            }
            catch (Exception e) { Log.Error("AddPage", e); }
        }

        public void RemovePage(object theDocument)
        {
            try
            {
                var p = _pages.Find(x => ReferenceEquals(x.Document, theDocument));
                if (p != null) Remove(p);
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

        // ---- helpers used by the panel -----------------------------------------------------------------
        internal string SolidEdgeVersion()
        {
            try { return ((dynamic)_app).Version; } catch { return "?"; }
        }

        internal string ActiveDocumentName()
        {
            try { return ((dynamic)_app).ActiveDocument?.Name ?? "(none)"; } catch { return "(none)"; }
        }

        private static string DocName(object doc)
        {
            try { return ((dynamic)doc).Name; } catch { return "?"; }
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
