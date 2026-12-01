// Solid Edge add-in: ONE Claude chat window for the whole application (user 2026-12-01: "why not having Claude at
// the outside screen" - phase 1-2 used per-document EdgeBar pages, which need an open document).
// The window is owned by Solid Edge's main window (stays above it, minimizes with it, no taskbar entry), shown when
// the add-in loads (start screen included), docked by default along the right edge, remembers its place.
// Ctrl+Alt+C toggles it (thread keyboard hook: only while Solid Edge has the focus). Close (X) just hides it.
// Rule: NOTHING may throw into Solid Edge - every entry point catches and logs (C:\SE_AddIn\addin.log).
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace SeChatAddIn
{
    [ComVisible(true)]
    [Guid(AddIn.ClsId)]
    [ProgId("SeChatAddIn.AddIn")]
    [ClassInterface(ClassInterfaceType.None)]
    public class AddIn : ISolidEdgeAddIn
    {
        public const string ClsId = "6D2C9E41-8B3A-4F7E-9C15-2A7B5E0D4C93";

        private object _app;
        private ChatWindow _window;
        private KeyHook _hook;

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
                _window?.SavePlace();
                _window?.CloseForGood();
                _window = null; _hook = null; _app = null;
            }
            catch (Exception e) { Log.Error("OnDisconnection", e); }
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
}
