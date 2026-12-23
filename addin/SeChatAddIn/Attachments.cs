// PDFs attached in the panel (0.9.2, user 2026-12-07: "allow parsing pdf file to the chat window"). Each one is saved
// under %LOCALAPPDATA%\SolidEdgeMCP\attachments (so Claude can Read it again later, page by page) and, if small
// enough, also sent inline as a document block (verified 2026-12-07: claude -p stream-json accepts
// {"type":"document","source":{"type":"base64","media_type":"application/pdf",...}} and reads every page).
// Inline PDFs stay in the conversation history and are re-sent with every later message, and one request takes at
// most ~32 MB and ~100 PDF pages; so big PDFs go by path only and Claude reads them with its Read tool.
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace SeChatAddIn
{
    internal sealed class PdfFile
    {
        public string Name;      // file name as attached
        public string Path;      // saved copy
        public string Base64;    // the bytes as sent by the panel
        public long Bytes;
        public int Pages;        // 0 = could not count
    }

    internal static class Attachments
    {
        public const int KeepDays = 14;

        public static string Folder => System.IO.Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SolidEdgeMCP", "attachments");

        /// Decode, check and save one attached PDF. Throws with a message for the user when it isn't a PDF.
        public static PdfFile SavePdf(string name, string base64)
        {
            byte[] bytes;
            try { bytes = Convert.FromBase64String(base64 ?? ""); }
            catch (FormatException) { throw new InvalidDataException($"{name}: could not read the file."); }
            if (bytes.Length < 5 || Encoding.ASCII.GetString(bytes, 0, 5) != "%PDF-")
                throw new InvalidDataException($"{name}: not a PDF file.");
            Directory.CreateDirectory(Folder);
            Cleanup();
            var safe = SafeName(name);
            var stamp = DateTime.Now.ToString("yyyyMMdd-HHmmss");
            var path = System.IO.Path.Combine(Folder, $"{stamp}_{safe}.pdf");
            for (int i = 2; File.Exists(path); i++) path = System.IO.Path.Combine(Folder, $"{stamp}_{safe}_{i}.pdf");
            File.WriteAllBytes(path, bytes);
            return new PdfFile { Name = name, Path = path, Base64 = base64, Bytes = bytes.Length, Pages = CountPages(bytes) };
        }

        private static string SafeName(string name)
        {
            var n = System.IO.Path.GetFileNameWithoutExtension(string.IsNullOrWhiteSpace(name) ? "attachment" : name.Trim());
            foreach (var c in System.IO.Path.GetInvalidFileNameChars()) n = n.Replace(c, '_');
            n = n.Trim(' ', '.');
            if (n.Length == 0) n = "attachment";
            return n.Length > 80 ? n.Substring(0, 80) : n;
        }

        /// Saved copies older than KeepDays are deleted (the folder would grow forever otherwise).
        private static void Cleanup()
        {
            try
            {
                var cut = DateTime.Now.AddDays(-KeepDays);
                foreach (var f in Directory.GetFiles(Folder, "*.pdf"))
                    if (File.GetLastWriteTime(f) < cut) File.Delete(f);
                if (Directory.Exists(PagesFolder))
                    foreach (var f in Directory.GetFiles(PagesFolder, "*.png"))
                        if (File.GetLastWriteTime(f) < cut) File.Delete(f);
            }
            catch (Exception e) { Log.Error("attachments cleanup", e); }
        }

        /// How Claude should read a PDF that was not sent inline. The panel only runs the skills' own scripts
        /// (CommandPolicy), so the hint is the exact command for the workspace's page renderer, with a Python that has
        /// pypdfium2 (the installer's private one first). Without them: the Read tool's pages option, which needs
        /// poppler's pdftoppm (missing on this PC, 2026-12-07).
        /// Servers after 1.0.4 have read_pdf (comments + text + pictures in one call): that one first.
        public static string ReadHint(string workspace, string pdf) =>
            $"Read it with the solid-edge tool read_pdf(source=\"{pdf}\"): an overview with all comments first, then only " +
            "the pages you need with pages=\"1-3\". If the server has no read_pdf: " + OldReadHint(workspace, pdf);

        private static string OldReadHint(string workspace, string pdf)
        {
            var script = System.IO.Path.Combine(workspace ?? "", ".claude", "scripts", "render_pages.py");
            var py = PdfPython.Value;
            if (py == null || py.Item2 != "pypdfium2" || !File.Exists(script))
                return "read it a few pages at a time with the Read tool's pages option (needs pdftoppm / poppler), " +
                       "or with a PDF tool of a connected server.";
            return "make pictures of the pages you need (not all of them), then Read the pictures. Run exactly this, " +
                   "changing only the pages (\"1-3\" or \"2,5\"): " +
                   $"& \"{py.Item1}\" -I \"{script}\" \"{pdf}\" \"{PagesFolder}\" \"1-3\" . " +
                   "To zoom in, add the scale and a crop in page fractions from the top left: 3 \"0.5,0.5,1,1\".";
        }

        /// Pictures made from big PDFs: inside Folder, so Claude may Read them.
        public static string PagesFolder => System.IO.Path.Combine(Folder, "pages");

        private static readonly Lazy<Tuple<string, string>> PdfPython = new Lazy<Tuple<string, string>>(FindPdfPython);

        private static Tuple<string, string> FindPdfPython()
        {
            try
            {
                var dirs = new List<string>();
                dirs.Add(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                    "Solid Edge MCP", "python"));                      // the installer's private Python (all users)
                dirs.Add(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Programs", "Solid Edge MCP", "python"));          // ... installed per user (until 2026-12-22, /CURRENTUSER)
                var local = System.IO.Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "Python");
                if (Directory.Exists(local))
                    dirs.AddRange(Directory.GetDirectories(local, "Python3*").OrderByDescending(d => d.Length).ThenByDescending(d => d));
                var pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
                if (Directory.Exists(pf))
                    dirs.AddRange(Directory.GetDirectories(pf, "Python3*").OrderByDescending(d => d.Length).ThenByDescending(d => d));
                foreach (var p in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
                    if (p.Trim().Length > 0 && p.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) < 0)
                        dirs.Add(p.Trim());
                var roaming = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
                foreach (var d in dirs)
                {
                    var exe = System.IO.Path.Combine(d, "python.exe");
                    if (!File.Exists(exe)) continue;
                    var sites = new List<string> { System.IO.Path.Combine(d, "Lib", "site-packages") };
                    // per-user installs (pip install --user): %APPDATA%\Python\Python311\site-packages
                    sites.Add(System.IO.Path.Combine(roaming, "Python", System.IO.Path.GetFileName(d.TrimEnd('\\')), "site-packages"));
                    foreach (var mod in new[] { "pypdfium2", "fitz", "pypdf" })
                        if (sites.Any(s => Directory.Exists(System.IO.Path.Combine(s, mod))))
                            return Tuple.Create(exe, mod == "fitz" ? "PyMuPDF (fitz)" : mod);
                }
            }
            catch (Exception e) { Log.Error("FindPdfPython", e); }
            return null;
        }

        private static readonly Regex PageObj = new Regex(@"/Type\s*/Page(?![A-Za-z])", RegexOptions.Compiled);
        private static readonly Regex ObjStm = new Regex(@"/Type\s*/ObjStm", RegexOptions.Compiled);
        private static readonly Encoding Latin1 = Encoding.GetEncoding(28591);   // 1 byte = 1 char

        /// Number of page objects; 0 when they can't be found. PDF 1.5+ may keep them in compressed object streams,
        /// which are inflated and searched too.
        public static int CountPages(byte[] bytes)
        {
            try
            {
                var s = Latin1.GetString(bytes);
                int n = PageObj.Matches(s).Count;
                if (n > 0) return n;
                foreach (Match m in ObjStm.Matches(s))
                {
                    int st = s.IndexOf("stream", m.Index, StringComparison.Ordinal);
                    if (st < 0) continue;
                    st += 6;
                    if (st < s.Length && s[st] == '\r') st++;
                    if (st < s.Length && s[st] == '\n') st++;
                    int end = s.IndexOf("endstream", st, StringComparison.Ordinal);
                    if (end < 0 || end - st < 3) continue;
                    try
                    {
                        // zlib: skip the 2-byte header, DeflateStream reads the raw deflate data
                        using (var z = new DeflateStream(new MemoryStream(bytes, st + 2, end - st - 2), CompressionMode.Decompress))
                        using (var o = new MemoryStream())
                        {
                            z.CopyTo(o);
                            n += PageObj.Matches(Latin1.GetString(o.ToArray())).Count;
                        }
                    }
                    catch { }   // not Flate or damaged: skip this stream
                }
                return n;
            }
            catch (Exception e) { Log.Error("CountPages", e); return 0; }
        }
    }
}
