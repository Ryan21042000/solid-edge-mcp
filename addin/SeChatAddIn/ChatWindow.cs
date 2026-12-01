// The application-level chat window (owned by Solid Edge's main window) + its keyboard toggle.
using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace SeChatAddIn
{
    internal sealed class ChatWindow : Form
    {
        private readonly IntPtr _owner;
        private bool _closing;
        private static string PlaceFile => Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SolidEdgeMCP", "chat_window.txt");

        public ChatWindow(AddIn addIn, IntPtr seMainWindow)
        {
            _owner = seMainWindow;
            Text = "Claude  (Ctrl+Alt+C hides / shows)";
            FormBorderStyle = FormBorderStyle.SizableToolWindow;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            MinimumSize = new Size(260, 300);
            Controls.Add(new ChatPanel(addIn) { Dock = DockStyle.Fill });
            FormClosing += (s, e) =>
            {
                if (!_closing && e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; SavePlace(); Hide(); }
            };
            ResizeEnd += (s, e) => SavePlace();
        }

        /// Show at the saved place, or along the right edge of Solid Edge's window.
        public void ShowDocked()
        {
            if (!Visible)
            {
                Bounds = SavedPlace() ?? RightEdge();
                Show(new OwnerWindow(_owner));
            }
            Activate();
        }

        private Rectangle RightEdge()
        {
            Native.GetWindowRect(_owner, out var r);
            int w = 380, top = r.Top + 170, h = Math.Max(400, r.Bottom - r.Top - 230);
            return new Rectangle(r.Right - w - 12, top, w, h);
        }

        private Rectangle? SavedPlace()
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

        public void SavePlace()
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
            _closing = true;
            Close();
            Dispose();
        }

        private sealed class OwnerWindow : IWin32Window
        {
            public OwnerWindow(IntPtr h) { Handle = h; }
            public IntPtr Handle { get; }
        }
    }

    /// Ctrl+Alt+<key> inside Solid Edge only: a WH_KEYBOARD hook on Solid Edge's UI thread (the add-in's thread).
    internal sealed class KeyHook : IDisposable
    {
        private const int WH_KEYBOARD = 2;
        private delegate IntPtr HookProc(int code, IntPtr wParam, IntPtr lParam);
        [DllImport("user32.dll")] private static extern IntPtr SetWindowsHookEx(int id, HookProc proc, IntPtr hMod, uint threadId);
        [DllImport("user32.dll")] private static extern bool UnhookWindowsHookEx(IntPtr hook);
        [DllImport("user32.dll")] private static extern IntPtr CallNextHookEx(IntPtr hook, int code, IntPtr wParam, IntPtr lParam);
        [DllImport("kernel32.dll")] private static extern uint GetCurrentThreadId();

        private readonly HookProc _proc;   // kept referenced: the GC must not collect the delegate
        private readonly IntPtr _hook;
        private readonly Keys _key;
        private readonly bool _ctrl, _alt;
        private readonly Action _onPress;

        public KeyHook(Keys key, bool ctrl, bool alt, Action onPress)
        {
            _key = key; _ctrl = ctrl; _alt = alt; _onPress = onPress;
            _proc = Proc;
            _hook = SetWindowsHookEx(WH_KEYBOARD, _proc, IntPtr.Zero, GetCurrentThreadId());
            if (_hook == IntPtr.Zero) Log.Write("keyboard hook not installed (Ctrl+Alt+C won't toggle)");
        }

        private IntPtr Proc(int code, IntPtr wParam, IntPtr lParam)
        {
            try
            {
                bool keyDown = ((long)lParam & 0x80000000L) == 0 && ((long)lParam & 0x40000000L) == 0;  // first press
                if (code >= 0 && keyDown && (Keys)(int)wParam == _key &&
                    (Control.ModifierKeys & Keys.Control) != 0 == _ctrl && (Control.ModifierKeys & Keys.Alt) != 0 == _alt)
                {
                    _onPress();
                    return (IntPtr)1;   // swallow it
                }
            }
            catch (Exception e) { Log.Error("KeyHook", e); }
            return CallNextHookEx(_hook, code, wParam, lParam);
        }

        public void Dispose()
        {
            if (_hook != IntPtr.Zero) UnhookWindowsHookEx(_hook);
        }
    }
}
