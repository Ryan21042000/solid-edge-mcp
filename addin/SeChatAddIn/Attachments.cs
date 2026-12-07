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
            }
            catch (Exception e) { Log.Error("attachments cleanup", e); }
        }

        /// How Claude should read a PDF that was not sent inline. Claude Code's Read tool needs poppler's pdftoppm for
        /// PDF pages (missing on this PC, 2026-12-07), and Claude lost 5-6 commands finding a Python with a PDF
        /// library; so name one when there is one (found by folder checks only, nothing is started).
        public static string ReadHint()
        {
            var py = PdfPython.Value;
            if (py == null)
                return "Read it a few pages at a time with the Read tool's pages option (needs pdftoppm / poppler), " +
                       "or with Python and pypdfium2 / pypdf if one is installed.";
            return $"Read it a few pages at a time with Python: {py.Item1} has {py.Item2} (call " +
                   "sys.stdout.reconfigure(encoding='utf-8') before printing text; for drawings render the pages to " +
                   "PNG and look at them). The Read tool's pages option needs pdftoppm (poppler), often missing.";
        }

        private static readonly Lazy<Tuple<string, string>> PdfPython = new Lazy<Tuple<string, string>>(FindPdfPython);

        private static Tuple<string, string> FindPdfPython()
        {
            try
            {
                var dirs = new List<string>();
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
