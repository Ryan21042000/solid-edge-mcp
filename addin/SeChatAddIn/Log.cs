using System;
using System.IO;

namespace SeChatAddIn
{
    // Append-only log next to the dll (C:\SE_AddIn\addin.log): the only way to see what happens inside Solid Edge.
    internal static class Log
    {
        private static readonly object Gate = new object();

        private static string PathName =>
            Path.Combine(Path.GetDirectoryName(typeof(Log).Assembly.Location) ?? "C:\\SE_AddIn", "addin.log");

        public static void Write(string line)
        {
            try
            {
                lock (Gate)
                    File.AppendAllText(PathName, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff} {line}{Environment.NewLine}");
            }
            catch { /* logging must never break Solid Edge */ }
        }

        public static void Error(string where, Exception e) =>
            Write($"ERROR in {where}: {e.GetType().Name} 0x{e.HResult:X8} {e.Message}");
    }
}
