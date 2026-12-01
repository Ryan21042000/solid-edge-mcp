// Phase 1 placeholder panel: shows that a WinForms control lives in the EdgeBar page, takes keyboard input and
// can reach Solid Edge. Phase 2 replaces the echo with claude.exe (Claude Code, the user's own login).
using System;
using System.Drawing;
using System.Windows.Forms;

namespace SeChatAddIn
{
    internal class ChatPanel : UserControl
    {
        private readonly AddIn _owner;
        private readonly TextBox _log;
        private readonly TextBox _input;

        public ChatPanel(AddIn owner)
        {
            _owner = owner;
            BackColor = SystemColors.Window;
            var title = new Label
            {
                Text = "Claude chat - phase 1 (hello world)", Dock = DockStyle.Top, Height = 24,
                Font = new Font(SystemFonts.DefaultFont, FontStyle.Bold), Padding = new Padding(4, 4, 0, 0)
            };
            _log = new TextBox { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill };
            var bottom = new Panel { Dock = DockStyle.Bottom, Height = 64 };
            _input = new TextBox { Multiline = true, Dock = DockStyle.Fill };
            var send = new Button { Text = "Send", Dock = DockStyle.Right, Width = 64 };
            send.Click += (s, e) => Send();
            _input.KeyDown += (s, e) =>
            {
                if (e.KeyCode == Keys.Enter && !e.Shift) { e.SuppressKeyPress = true; Send(); }
            };
            bottom.Controls.Add(_input);
            bottom.Controls.Add(send);
            Controls.Add(_log);
            Controls.Add(bottom);
            Controls.Add(title);
            Append($"Add-in loaded in Solid Edge {_owner.SolidEdgeVersion()}.");
            Append("Type something and press Enter: it is echoed back (phase 1).");
        }

        private void Send()
        {
            try
            {
                var text = _input.Text.Trim();
                if (text.Length == 0) return;
                Append("You: " + text);
                Append($"Echo: {text}   (active document: {_owner.ActiveDocumentName()})");
                _input.Clear();
            }
            catch (Exception e) { Log.Error("ChatPanel.Send", e); }
        }

        private void Append(string line)
        {
            _log.AppendText(line + Environment.NewLine);
        }
    }
}
