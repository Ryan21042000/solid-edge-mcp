// 0.14.0 (user 2026-12-15): a floating chat window for the Solid Edge MAIN window (no document open, e.g. the
// Teamcenter home page), shown / hidden by the user's macro button (SeChatToggle.exe -> ToggleWindow). It shows the
// shared conversation (ClaudeSession.Shared) like every docked page. Owned by Solid Edge's main window: stays above
// it, minimizes with it, no taskbar entry. Close (X) just hides it. Place remembered in <data>\panel_window.txt.
using System;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace SeChatAddIn
{
    internal sealed class FloatingWindow : Form
    {
        private readonly AddIn _addIn;
        private readonly IntPtr _owner;
        private Control _panel;            // made on first show (no WebView2 start while it is never used)
        private bool _closing;
        private static string PlaceFile => Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SolidEdgeMCP", "panel_window.txt");

        public FloatingWindow(AddIn addIn, IntPtr seMainWindow)
        {
            _addIn = addIn;
            _owner = seMainWindow;
            Text = AddIn.PanelTitle;
            FormBorderStyle = FormBorderStyle.SizableToolWindow;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            MinimumSize = new Size(300, 360);
            FormClosing += (s, e) =>
            {
                if (!_closing && e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; SavePlace(); Hide(); }
            };
            ResizeEnd += (s, e) => SavePlace();
        }

        /// Show at the saved place, else along the right edge of Solid Edge's window.
        public void ShowFloating()
        {
            if (!Visible)
            {
                if (_panel == null)
                {
                    _panel = PanelFactory.Create(_addIn);
                    _panel.Dock = DockStyle.Fill;
                    Controls.Add(_panel);
                }
                Bounds = SavedPlace() ?? RightEdge();
                Show(new OwnerWindow(_owner));
            }
            if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
            Activate();
        }

        public void HideFloating()
        {
            if (!Visible) return;
            SavePlace();
            Hide();
        }

        private Rectangle RightEdge()
        {
            Native.GetWindowRect(_owner, out var r);
            int w = 420, top = r.Top + 120, h = Math.Max(420, r.Bottom - r.Top - 180);
            return new Rectangle(r.Right - w - 16, top, w, h);
        }

        private static Rectangle? SavedPlace()
        {
            try
            {
                if (!File.Exists(PlaceFile)) return null;
                var p = File.ReadAllText(PlaceFile).Split(',');
                var rect = new Rectangle(int.Parse(p[0]), int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]));
                foreach (var s in Screen.AllScreens)   // only if it is still on a screen
                    if (s.WorkingArea.IntersectsWith(rect)) return rect;
            }
            catch (Exception e) { Log.Error("SavedPlace", e); }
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
            catch (Exception e) { Log.Error("SavePlace", e); }
        }

        public void CloseForGood()
        {
            try
            {
                SavePlace();
                _closing = true;
                Close();
                Dispose();
            }
            catch (Exception e) { Log.Error("FloatingWindow.Close", e); }
        }

        private sealed class OwnerWindow : IWin32Window
        {
            public OwnerWindow(IntPtr h) { Handle = h; }
            public IntPtr Handle { get; }
        }
    }

    /// Hidden message-only window the macro (SeChatToggle.exe) finds by its caption and posts WM_TOGGLE to. It lives
    /// on Solid Edge's UI thread (made in OnConnection), so the toggle runs there.
    internal sealed class ToggleWindow : NativeWindow, IDisposable
    {
        public const string Caption = "SeChatAddIn.Toggle";     // SeChatToggle.Program.Caption
        public const int WM_TOGGLE = 0x8000 + 0x51;              // WM_APP + 0x51, SeChatToggle.Program.WM_TOGGLE
        private readonly Action _onToggle;

        public ToggleWindow(Action onToggle)
        {
            _onToggle = onToggle;
            CreateHandle(new CreateParams { Caption = Caption, Parent = new IntPtr(-3) });   // HWND_MESSAGE
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WM_TOGGLE)
            {
                try { _onToggle(); } catch (Exception e) { Log.Error("toggle", e); }
                m.Result = IntPtr.Zero;
                return;
            }
            base.WndProc(ref m);
        }

        public void Dispose()
        {
            try { DestroyHandle(); } catch (Exception e) { Log.Error("ToggleWindow.Dispose", e); }
        }
    }
}
