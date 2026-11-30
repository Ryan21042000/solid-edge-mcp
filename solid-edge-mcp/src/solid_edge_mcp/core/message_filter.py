"""OLE message filter for the COM worker thread (Siemens' recommended busy handling, gotchas G3).

When Solid Edge is busy (a modal dialog or a running command), it REJECTS incoming calls with
SERVERCALL_RETRYLATER. Without a filter the call fails at once with RPC_E_SERVERCALL_RETRYLATER /
RPC_E_CALL_REJECTED. With this filter COM asks RetryRejectedCall what to do, and we tell it to resend
the SAME call after a short delay, until a timeout. A rejected call was never executed, so retrying it is
safe for write calls too (unlike re-running a whole job).

pywin32 312 has no CoRegisterMessageFilter, so the IMessageFilter object is built with ctypes: a struct
whose first field points to a vtable of 6 callbacks (IUnknown + IMessageFilter). Register it on the STA
thread that makes the calls (the COM worker), after CoInitialize.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import POINTER, WINFUNCTYPE, Structure, byref, c_long, c_ubyte, c_ulong, c_ushort, c_void_p

log = logging.getLogger(__name__)

# IMessageFilter return / argument values (objidl.h)
SERVERCALL_ISHANDLED = 0
SERVERCALL_REJECTED = 1
SERVERCALL_RETRYLATER = 2
PENDINGMSG_WAITDEFPROCESS = 2
CANCEL_CALL = 0xFFFFFFFF  # RetryRejectedCall: -1 = give up, the call fails with RPC_E_CALL_REJECTED
S_OK = 0
E_NOINTERFACE = 0x80004002 - (1 << 32)

RETRY_DELAY_MS = 100


class GUID(Structure):
    _fields_ = [("Data1", c_ulong), ("Data2", c_ushort), ("Data3", c_ushort), ("Data4", c_ubyte * 8)]


def _guid(s: str) -> GUID:
    h = s.strip("{}").replace("-", "")
    return GUID(int(h[0:8], 16), int(h[8:12], 16), int(h[12:16], 16),
                (c_ubyte * 8)(*bytes.fromhex(h[16:32])))


IID_IUNKNOWN = _guid("{00000000-0000-0000-C000-000000000046}")
IID_IMESSAGEFILTER = _guid("{00000016-0000-0000-C000-000000000046}")

_QueryInterface = WINFUNCTYPE(c_long, c_void_p, POINTER(GUID), POINTER(c_void_p))
_AddRef = WINFUNCTYPE(c_ulong, c_void_p)
_Release = WINFUNCTYPE(c_ulong, c_void_p)
# HandleInComingCall(dwCallType, htaskCaller, dwTickCount, lpInterfaceInfo)
_HandleInComingCall = WINFUNCTYPE(c_ulong, c_void_p, c_ulong, c_void_p, c_ulong, c_void_p)
# RetryRejectedCall(htaskCallee, dwTickCount, dwRejectType)
_RetryRejectedCall = WINFUNCTYPE(c_ulong, c_void_p, c_void_p, c_ulong, c_ulong)
# MessagePending(htaskCallee, dwTickCount, dwPendingType)
_MessagePending = WINFUNCTYPE(c_ulong, c_void_p, c_void_p, c_ulong, c_ulong)


class _Vtbl(Structure):
    _fields_ = [("QueryInterface", _QueryInterface), ("AddRef", _AddRef), ("Release", _Release),
                ("HandleInComingCall", _HandleInComingCall), ("RetryRejectedCall", _RetryRejectedCall),
                ("MessagePending", _MessagePending)]


class _Obj(Structure):
    _fields_ = [("lpVtbl", POINTER(_Vtbl))]


def _same(a: GUID, b: GUID) -> bool:
    return bytes(a) == bytes(b)


class MessageFilter:
    """IMessageFilter that retries calls Solid Edge rejects as busy, up to `timeout_s`.

    Static object (lives as long as this Python object; keep a reference): AddRef / Release are no-ops.
    Stats (`retries`, `waited_ms`, `gave_up`) count busy rejections since start / reset_stats()."""

    def __init__(self, timeout_s: float = 30.0, delay_ms: int = RETRY_DELAY_MS) -> None:
        self.timeout_ms = int(timeout_s * 1000)
        self.delay_ms = int(delay_ms)
        self.retries = 0
        self.waited_ms = 0
        self.gave_up = 0
        self._registered_thread: int | None = None
        self._prev = c_void_p()
        # keep the callbacks + vtable alive: COM holds raw pointers to them
        self._vtbl = _Vtbl(_QueryInterface(self._query_interface), _AddRef(lambda this: 1),
                           _Release(lambda this: 1), _HandleInComingCall(self._handle_incoming),
                           _RetryRejectedCall(self._retry_rejected), _MessagePending(self._message_pending))
        self._obj = _Obj(ctypes.pointer(self._vtbl))

    # ---- IMessageFilter ---------------------------------------------------
    def _query_interface(self, this: int, riid, ppv) -> int:
        if _same(riid.contents, IID_IUNKNOWN) or _same(riid.contents, IID_IMESSAGEFILTER):
            ppv[0] = ctypes.addressof(self._obj)
            return S_OK
        ppv[0] = None
        return E_NOINTERFACE

    def _handle_incoming(self, this, call_type, htask, tick, info) -> int:
        return SERVERCALL_ISHANDLED

    def _retry_rejected(self, this, htask, tick_count: int, reject_type: int) -> int:
        """tick_count = ms since the call was first rejected. Return ms to wait before resending, or -1."""
        if reject_type == SERVERCALL_RETRYLATER and tick_count < self.timeout_ms:
            self.retries += 1
            self.waited_ms = max(self.waited_ms, int(tick_count) + self.delay_ms)
            return self.delay_ms
        if reject_type == SERVERCALL_RETRYLATER:
            self.gave_up += 1
            log.warning("Solid Edge stayed busy for %d ms; call cancelled", tick_count)
        return CANCEL_CALL

    def _message_pending(self, this, htask, tick, pending_type) -> int:
        return PENDINGMSG_WAITDEFPROCESS

    # ---- registration -----------------------------------------------------
    def register(self) -> None:
        """Install on the CURRENT thread (must be the STA thread that makes the COM calls)."""
        ctypes.oledll.ole32.CoRegisterMessageFilter(ctypes.c_void_p(ctypes.addressof(self._obj)),
                                                    byref(self._prev))
        self._registered_thread = threading.get_ident()
        log.info("OLE message filter registered (busy timeout %d ms)", self.timeout_ms)

    def revoke(self) -> None:
        """Restore the previous filter (call on the same thread)."""
        if self._registered_thread is None:
            return
        dummy = c_void_p()
        ctypes.oledll.ole32.CoRegisterMessageFilter(self._prev, byref(dummy))
        self._registered_thread = None

    @property
    def registered(self) -> bool:
        return self._registered_thread is not None

    def reset_stats(self) -> dict:
        out = {"busy_retries": self.retries, "busy_waited_ms": self.waited_ms, "busy_gave_up": self.gave_up}
        self.retries = self.waited_ms = self.gave_up = 0
        return out
