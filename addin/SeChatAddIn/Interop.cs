// COM declarations of the Solid Edge add-in interfaces, read from C:\Solid Edge 2026\Program\framewrk.tlb
// (2026-12-01, vtable order + types verified with pythoncom.LoadTypeLib). All are IUnknown-based (not dual), so
// ComImport interfaces must list EVERY method in vtable order (base interface methods repeated: COM interop rule).
using System;
using System.Runtime.InteropServices;

namespace SeChatAddIn
{
    // Implemented by the add-in. Solid Edge calls it on load / environment / unload.
    [ComImport, Guid("D3F30AE5-2582-11D2-BAF9-080036230602"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ISolidEdgeAddIn
    {
        void OnConnection([MarshalAs(UnmanagedType.IDispatch)] object Application, int ConnectMode,
                          [MarshalAs(UnmanagedType.IUnknown)] object AddInInstance);
        void OnConnectToEnvironment([MarshalAs(UnmanagedType.BStr)] string EnvCatID,
                                    [MarshalAs(UnmanagedType.IDispatch)] object pEnvironmentDispatch,
                                    [MarshalAs(UnmanagedType.VariantBool)] bool bFirstTime);
        void OnDisconnection(int DisconnectMode);
    }

    // Implemented by the add-in as an event sink: Solid Edge asks it to add / remove its EdgeBar page per document.
    [ComImport, Guid("6574DB79-DC47-4A1B-8F54-32B332037D7F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ISEAddInEdgeBarEvents
    {
        void AddPage([MarshalAs(UnmanagedType.IDispatch)] object theDocument);
        void RemovePage([MarshalAs(UnmanagedType.IDispatch)] object theDocument);
        void IsPageDisplayable([MarshalAs(UnmanagedType.IDispatch)] object theDocument,
                               [MarshalAs(UnmanagedType.BStr)] string EnvironmentCatID,
                               [MarshalAs(UnmanagedType.VariantBool)] out bool vbIsPageDisplayable);
    }

    // The AddIn object Solid Edge passes to OnConnection. Only slot 21 (AddInEdgeBarEvents) is called; the
    // placeholders keep the vtable positions (ISEAddIn slots 3-19, ISEAddInEx slot 20).
    [ComImport, Guid("DC601E2F-5BB3-4BF2-A9C7-03E60975E897"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ISEAddInEx
    {
        void _get_Application(); void _get_AddInEvents(); void _get_Connect(); void _put_Connect();
        void _get_Description(); void _put_Description(); void _get_GUID(); void _get_GuiVersion();
        void _put_GuiVersion(); void _get_Object(); void _put_Object(); void _get_ProgID(); void _get_Visible();
        void _put_Visible(); void _SetAddInInfo(); void _AddCommand(); void _AddCommandBarButton();
        void _SetAddInInfoEx();
        [return: MarshalAs(UnmanagedType.IUnknown)] object get_AddInEdgeBarEvents();
    }

    // EdgeBar page creation, QueryInterface'd from the AddIn object.
    [ComImport, Guid("B7156F1B-03D6-45C1-A923-C461472D843A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ISolidEdgeBarEx2
    {
        void AddPage([MarshalAs(UnmanagedType.IDispatch)] object theDocument, int InstanceHandle, int nBitmapID,
                     [MarshalAs(UnmanagedType.BStr)] string Tooltip, int nOptions, out int hWnd);
        void RemovePage([MarshalAs(UnmanagedType.IDispatch)] object theDocument, int hWnd, int nOptions);
        void SetActivePage([MarshalAs(UnmanagedType.IDispatch)] object theDocument, int hWnd, int nOptions);
        void AddPageEx([MarshalAs(UnmanagedType.IDispatch)] object theDocument,
                       [MarshalAs(UnmanagedType.BStr)] string ResourceFilename, int nBitmapID,
                       [MarshalAs(UnmanagedType.BStr)] string Tooltip, int nOptions, out int hWnd);
        void AddPageEx2([MarshalAs(UnmanagedType.IDispatch)] object theDocument,
                        [MarshalAs(UnmanagedType.BStr)] string ResourceFilename, int Index, int nBitmapID,
                        [MarshalAs(UnmanagedType.BStr)] string Tooltip, [MarshalAs(UnmanagedType.BStr)] string Title,
                        [MarshalAs(UnmanagedType.BStr)] string Caption, int nOptions,
                        [MarshalAs(UnmanagedType.Struct)] object Direction,
                        [MarshalAs(UnmanagedType.Struct)] object InitialWidth,
                        [MarshalAs(UnmanagedType.Struct)] object InitialHeight, out int hWnd);
        void RemovePageEx2([MarshalAs(UnmanagedType.IDispatch)] object theDocument, int Index, int hWnd, int nOptions);
        void SetActivePageEx2([MarshalAs(UnmanagedType.IDispatch)] object theDocument, int Index, int hWnd, int nOptions);
    }

    internal static class Native
    {
        [DllImport("user32.dll", SetLastError = true)] public static extern IntPtr SetParent(IntPtr child, IntPtr parent);
        [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hWnd, out RECT rect);
        [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
        [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
        public const int WM_SIZE = 0x0005;
    }
}
