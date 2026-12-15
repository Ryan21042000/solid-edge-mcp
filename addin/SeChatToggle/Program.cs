// SeChatToggle.exe: run by Solid Edge as a macro (Quick Access Toolbar button). Posts the toggle message to the
// chat panel add-in's hidden window (caption "SeChatAddIn.Toggle", a message-only window) in the Solid Edge the
// user clicked in: the one owning the foreground window, else the only one running. No window of its own.
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace SeChatToggle
{
    internal static class Program
    {
        internal const string Caption = "SeChatAddIn.Toggle";   // AddIn.ToggleWindow.Caption
        internal const int WM_TOGGLE = 0x8000 + 0x51;            // WM_APP + 0x51, AddIn.ToggleWindow.WM_TOGGLE

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string cls, string caption);
        [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
        [DllImport("user32.dll")] private static extern bool PostMessage(IntPtr hWnd, int msg, IntPtr w, IntPtr l);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int MessageBox(IntPtr hWnd, string text, string caption, uint type);

        [STAThread]
        private static int Main()
        {
            var found = new List<IntPtr>();
            IntPtr h = IntPtr.Zero, msgParent = new IntPtr(-3);   // HWND_MESSAGE
            while ((h = FindWindowEx(msgParent, h, null, Caption)) != IntPtr.Zero) found.Add(h);
            if (found.Count == 0)
            {
                MessageBox(IntPtr.Zero, "The Solid Edge Helper Agent panel is not loaded in Solid Edge.",
                           "Solid Edge Helper Agent", 0x40);   // MB_ICONINFORMATION
                return 1;
            }
            GetWindowThreadProcessId(GetForegroundWindow(), out uint fg);
            IntPtr target = found[0];
            foreach (var w in found)
            {
                GetWindowThreadProcessId(w, out uint pid);
                if (pid == fg) { target = w; break; }
            }
            return PostMessage(target, WM_TOGGLE, IntPtr.Zero, IntPtr.Zero) ? 0 : 2;
        }
    }
}
