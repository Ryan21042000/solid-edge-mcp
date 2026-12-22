// Phase 2 chat panel: talks to the shared ClaudeSession (claude.exe, the user's own login). Every document's
// EdgeBar page shows the same conversation. Session events come from reader threads -> marshalled to the UI thread.
using System;
using System.Drawing;
using System.Windows.Forms;

namespace SeChatAddIn
{
    /// Plain WinForms chat: the FALLBACK when WebView2 can't start (WebChatPanel is the normal one).
    internal class ChatPanel : UserControl
    {
        private readonly AddIn _owner;
        private readonly RichTextBox _log;
        private readonly TextBox _input;
        private readonly Button _send, _stop, _new, _chats;
        private readonly Label _status;
        private readonly ComboBox _model, _effort;
        private bool _syncing;
        private readonly Panel _ask;            // Allow / Deny card for a permission question
        private readonly Label _askText;
        private string _askId;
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
            _model = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 72, Margin = new Padding(6, 4, 0, 0) };
            _effort = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 64, Margin = new Padding(3, 4, 0, 0) };
            _model.Items.Add("model"); _model.Items.AddRange(ClaudeSession.Models);
            _effort.Items.Add("effort"); _effort.Items.AddRange(ClaudeSession.Efforts);
            SyncChoices();
            _model.SelectedIndexChanged += (s, e) => ChoiceChanged();
            _effort.SelectedIndexChanged += (s, e) => ChoiceChanged();
            var tips = new ToolTip();
            tips.SetToolTip(_model, "Model (\"model\" = Claude Code's default)");
            tips.SetToolTip(_effort, "Effort. Medium = each skill chooses; any other level applies to every job. Higher = slower, more careful");
            top.Controls.AddRange(new Control[] { _new, _chats, _model, _effort });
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
            _ask = new Panel { Dock = DockStyle.Bottom, Height = 64, BackColor = Color.FromArgb(255, 246, 214),
                               Padding = new Padding(6), Visible = false };
            _askText = new Label { Dock = DockStyle.Fill, AutoEllipsis = true };
            var askButtons = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = 28, FlowDirection = FlowDirection.RightToLeft };
            var allow = new Button { Text = "Allow", AutoSize = true };
            var deny = new Button { Text = "Deny", AutoSize = true };
            allow.Click += (s, e) => { if (_askId != null) S.Answer(_askId, true); };
            deny.Click += (s, e) => { if (_askId != null) S.Answer(_askId, false); };
            askButtons.Controls.AddRange(new Control[] { allow, deny });
            _ask.Controls.Add(_askText);
            _ask.Controls.Add(askButtons);
            Controls.Add(_log);
            Controls.Add(_ask);
            Controls.Add(_status);
            Controls.Add(bottom);
            Controls.Add(top);

            _timer.Tick += (s, e) =>
            {
                var secs = (int)(DateTime.Now - _busySince).TotalSeconds;
                _status.Text = secs < 60 ? $"Working... {secs} s" : $"Working... {secs / 60} min {secs % 60:00} s";
            };
            S.Line += OnLine;
            S.Delta += OnDelta;
            S.BusyChanged += OnBusy;
            S.Reset += OnReset;
            S.PermissionAsked += OnAsk;
            S.PermissionDone += OnAskDone;
            Redraw();
            OnBusy(S.Busy);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                S.Line -= OnLine; S.Delta -= OnDelta; S.BusyChanged -= OnBusy; S.Reset -= OnReset;
                S.PermissionAsked -= OnAsk; S.PermissionDone -= OnAskDone;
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
        private void OnReset() => Ui(() => { Redraw(); SyncChoices(); });

        private void SyncChoices()
        {
            _syncing = true;
            _model.SelectedIndex = S.ModelChoice == null ? 0 : Array.IndexOf(ClaudeSession.Models, S.ModelChoice) + 1;
            _effort.SelectedIndex = S.EffortChoice == null ? 0 : Array.IndexOf(ClaudeSession.Efforts, S.EffortChoice) + 1;
            _syncing = false;
        }

        private void ChoiceChanged()
        {
            if (_syncing) return;
            var m = _model.SelectedIndex > 0 ? (string)_model.SelectedItem : null;
            var e = _effort.SelectedIndex > 0 ? (string)_effort.SelectedItem : null;
            if (!S.SetModelEffort(m, e)) Show("info", "Wait for the reply to finish, then change model / effort.");
            SyncChoices();
        }

        private void OnAsk(string id, string tool, string what) => Ui(() =>
        {
            _askId = id;
            _askText.Text = $"Claude wants to use {tool}:{Environment.NewLine}{what}";
            _ask.Visible = true;
        });

        private void OnAskDone(string id) => Ui(() =>
        {
            if (_askId != id) return;
            _askId = null;
            _ask.Visible = false;
        });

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
            _send.Enabled = !busy; _stop.Enabled = busy; _chats.Enabled = !busy; _model.Enabled = !busy; _effort.Enabled = !busy;
            if (!busy) SyncChoices();   // another document's panel may have changed them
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
            if (kind == "toolres") return;                                       // shown as chips in the web panel only
            if (kind == "tool") text = text.Split('\u0001')[0];                  // name \u0001 id \u0001 input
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
