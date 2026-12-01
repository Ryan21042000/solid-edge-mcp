// Phase 2 chat panel: talks to the shared ClaudeSession (claude.exe, the user's own login). Every document's
// EdgeBar page shows the same conversation. Session events come from reader threads -> marshalled to the UI thread.
using System;
using System.Drawing;
using System.Windows.Forms;

namespace SeChatAddIn
{
    internal class ChatPanel : UserControl
    {
        private readonly AddIn _owner;
        private readonly RichTextBox _log;
        private readonly TextBox _input;
        private readonly Button _send, _stop, _new, _chats;
        private readonly Label _status;
        private readonly Timer _timer = new Timer { Interval = 1000 };
        private DateTime _busySince;
        private bool _streaming;
        private ClaudeSession S => ClaudeSession.Shared;

        public ChatPanel(AddIn owner)
        {
            _owner = owner;
            BackColor = SystemColors.Window;
            Font = new Font("Segoe UI", 9f);
            var top = new FlowLayoutPanel { Dock = DockStyle.Top, Height = 30, Padding = new Padding(2, 2, 0, 0),
                                            WrapContents = false };
            _new = new Button { Text = "New chat", AutoSize = true };
            _chats = new Button { Text = "Chats ▾", AutoSize = true };
            _new.Click += (s, e) => S.New();
            _chats.Click += (s, e) => ShowChats();
            top.Controls.AddRange(new Control[] { _new, _chats });
            _log = new RichTextBox
            {
                ReadOnly = true, Dock = DockStyle.Fill, BorderStyle = BorderStyle.None, BackColor = SystemColors.Window,
                DetectUrls = false, ScrollBars = RichTextBoxScrollBars.Vertical
            };
            _status = new Label { Dock = DockStyle.Bottom, Height = 18, ForeColor = Color.DimGray, Text = "Ready" };
            var bottom = new Panel { Dock = DockStyle.Bottom, Height = 76 };
            _input = new TextBox { Multiline = true, Dock = DockStyle.Fill, ScrollBars = ScrollBars.Vertical };
            var buttons = new FlowLayoutPanel { Dock = DockStyle.Right, Width = 70, FlowDirection = FlowDirection.TopDown };
            _send = new Button { Text = "Send", Width = 64 };
            _stop = new Button { Text = "Stop", Width = 64, Enabled = false };
            _send.Click += (s, e) => Send();
            _stop.Click += (s, e) => S.Stop();
            _input.KeyDown += (s, e) =>
            {
                if (e.KeyCode == Keys.Enter && !e.Shift) { e.SuppressKeyPress = true; Send(); }
            };
            buttons.Controls.AddRange(new Control[] { _send, _stop });
            bottom.Controls.Add(_input);
            bottom.Controls.Add(buttons);
            Controls.Add(_log);
            Controls.Add(_status);
            Controls.Add(bottom);
            Controls.Add(top);

            _timer.Tick += (s, e) => _status.Text = $"Working... {(DateTime.Now - _busySince).TotalSeconds:0} s";
            S.Line += OnLine;
            S.Delta += OnDelta;
            S.BusyChanged += OnBusy;
            S.Reset += OnReset;
            Redraw();
            OnBusy(S.Busy);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                S.Line -= OnLine; S.Delta -= OnDelta; S.BusyChanged -= OnBusy; S.Reset -= OnReset;
                _timer.Dispose();
            }
            base.Dispose(disposing);
        }

        private void Send()
        {
            try
            {
                var text = _input.Text.Trim();
                if (text.Length == 0) return;
                _input.Clear();
                S.Send(text, _owner.ContextLine());
            }
            catch (Exception e) { Log.Error("ChatPanel.Send", e); }
        }

        private void Redraw()
        {
            _log.Clear();
            _streaming = false;
            foreach (var t in S.Transcript.ToArray()) Show(t.Item1, t.Item2);   // every page shows the same chat
            if (S.Transcript.Count == 0)
                Show("info", $"Solid Edge {_owner.SolidEdgeVersion()}. Ask Claude anything - it can use the " +
                             "solid-edge tools and your design skills. Enter = send, Shift+Enter = new line.");
        }

        private void ShowChats()
        {
            try
            {
                var menu = new ContextMenuStrip();
                var chats = ClaudeSession.RecentChats();
                if (chats.Count == 0) menu.Items.Add(new ToolStripMenuItem("(no earlier chats yet)") { Enabled = false });
                foreach (var c in chats)
                {
                    var t = c.Title.Length > 48 ? c.Title.Substring(0, 47) + "…" : c.Title;
                    var item = new ToolStripMenuItem($"{c.When:MMM d HH:mm}   {t}") { ToolTipText = c.Title };
                    if (c.Id == S.SessionId) { item.Checked = true; item.Enabled = false; }
                    var chat = c;
                    item.Click += (s, e) => S.Open(chat);
                    menu.Items.Add(item);
                }
                menu.Closed += (s, e) => BeginInvoke(new Action(menu.Dispose));
                menu.Show(_chats, new Point(0, _chats.Height));
            }
            catch (Exception e) { Log.Error("ShowChats", e); }
        }

        // ---- session events (any thread) ----
        private void OnReset() => Ui(Redraw);

        private void OnLine(string kind, string text) => Ui(() =>
        {
            if (_streaming && kind == "claude") { EndStream(); return; }   // already shown as it streamed
            EndStream();
            Show(kind, text);
        });

        private void OnDelta(string t) => Ui(() =>
        {
            if (!_streaming) { StartBlock(Color.Black, FontStyle.Regular); _streaming = true; }
            _log.AppendText(t);
            _log.ScrollToCaret();
        });

        private void OnBusy(bool busy) => Ui(() =>
        {
            _send.Enabled = !busy; _stop.Enabled = busy; _chats.Enabled = !busy;
            if (busy) { _busySince = DateTime.Now; _timer.Start(); _status.Text = "Working..."; }
            else { _timer.Stop(); _status.Text = S.Model != null ? $"Ready - {S.Model}" : "Ready"; EndStream(); }
        });

        // ---- drawing ----
        private void EndStream()
        {
            if (!_streaming) return;
            _streaming = false;
            _log.AppendText(Environment.NewLine);
        }

        private void Show(string kind, string text)
        {
            switch (kind)
            {
                case "you": StartBlock(Color.FromArgb(0, 84, 147), FontStyle.Bold); _log.AppendText(text); break;
                case "tool": StartBlock(Color.DimGray, FontStyle.Italic); _log.AppendText("> " + text); break;
                case "error": StartBlock(Color.Firebrick, FontStyle.Regular); _log.AppendText(text); break;
                case "info": StartBlock(Color.Gray, FontStyle.Regular); _log.AppendText(text); break;
                default: StartBlock(Color.Black, FontStyle.Regular); _log.AppendText(text); break;
            }
            _log.AppendText(Environment.NewLine);
            _log.ScrollToCaret();
        }

        private void StartBlock(Color c, FontStyle st)
        {
            _log.SelectionStart = _log.TextLength;
            _log.SelectionLength = 0;
            _log.SelectionColor = c;
            _log.SelectionFont = new Font(_log.Font, st);
        }

        private void Ui(Action a)
        {
            try
            {
                if (IsDisposed || !IsHandleCreated) return;
                if (InvokeRequired) BeginInvoke(a); else a();
            }
            catch (Exception e) { Log.Error("ChatPanel.Ui", e); }
        }
    }
}
