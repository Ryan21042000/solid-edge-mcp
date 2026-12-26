"""Dedicated STA thread that owns every Solid Edge COM call.

Why: COM pointers are bound to the apartment (thread) that created them, Solid Edge is an
out-of-proc STA server, and FastMCP runs tools on an asyncio loop. So every COM call goes
through one worker thread via a queue, and jobs return plain Python data only.

Usage:
    worker = ComWorker(); worker.start()
    info = await worker.run(lambda app: app.Version)     # from async code
    info = worker.submit(lambda app: app.Version).result()  # from sync code
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import pythoncom
import pywintypes
import win32com.client
from win32com.client import gencache

from .message_filter import MessageFilter

log = logging.getLogger(__name__)

# HRESULTs (signed 32-bit, as pywin32 reports them)
RPC_E_CALL_REJECTED = -2147418111          # 0x80010001 "Application is busy"
RPC_E_SERVERCALL_RETRYLATER = -2147417846  # 0x8001010A "Call was rejected by callee"
RPC_E_DISCONNECTED = -2147417848           # 0x80010108 object disconnected from clients
RPC_S_SERVER_UNAVAILABLE = -2147023174     # 0x800706BA RPC server unavailable (SE closed)
RPC_S_CALL_FAILED = -2147023170            # 0x800706BE remote procedure call failed
RPC_E_SERVERFAULT = -2147417851            # 0x80010105 the call crashed inside Solid Edge (and mostly Solid Edge with it)
MK_E_UNAVAILABLE = -2147221021             # 0x800401E3 SE not running (not in ROT)
DISP_E_BADINDEX = -2147352565              # 0x8002000B index/name not in collection

BUSY_HRESULTS = {RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER}
GONE_HRESULTS = {RPC_E_DISCONNECTED, RPC_S_SERVER_UNAVAILABLE, RPC_S_CALL_FAILED}

# Type libraries we want early-bound wrappers for: (GUID, lcid, major, minor)
TYPELIBS = [
    ("{8A7EFA3A-F000-11D1-BDFC-080036B4D502}", 0, 1, 0),  # SolidEdgeFramework
    ("{943AC5C6-F4DB-11D1-BE00-080036B4D502}", 0, 1, 0),  # SolidEdgeFrameworkSupport
    ("{8A7EFA42-F000-11D1-BDFC-080036B4D502}", 0, 1, 0),  # SolidEdgePart
    ("{3E2B3BD4-F0B9-11D1-BDFD-080036B4D502}", 0, 1, 0),  # SolidEdgeAssembly
    ("{3E2B3BDC-F0B9-11D1-BDFD-080036B4D502}", 0, 1, 0),  # SolidEdgeDraft
    ("{C467A6F5-27ED-11D2-BE30-080036B4D502}", 0, 1, 0),  # SolidEdgeConstants
    ("{3E2B3BE1-F0B9-11D1-BDFD-080036B4D502}", 0, 1, 0),  # SolidEdgeGeometry
]


SE_APP_CLSID = "{DED89DB0-45B6-11CE-B307-0800363A1E02}"  # SolidEdge.Application


def alive(app: Any) -> bool:
    """True if the Solid Edge object answers (a dead ROT entry raises RPC_S_SERVER_UNAVAILABLE)."""
    try:
        _ = app.Caption
        return True
    except pywintypes.com_error as e:
        return e.hresult not in GONE_HRESULTS


SE_DOC_EXTENSIONS = (".par", ".psm", ".asm", ".dft", ".pwd")


def _live_app_from_rot() -> Any | None:
    """A live Solid Edge application found in the Running Object Table, or None. Attach only.

    Tries the application entries first, then the open Solid Edge documents' file entries (doc.Application):
    seen 2026-12-14, after a Solid Edge restart BOTH application entries were dead while the open part's
    entry answered.
    """
    rot = pythoncom.GetRunningObjectTable()
    ctx = pythoncom.CreateBindCtx(0)
    apps, docs = [], []
    for moniker in rot:
        try:
            name = moniker.GetDisplayName(ctx, None)
        except pywintypes.com_error:
            continue
        if name.upper() == "!" + SE_APP_CLSID:
            apps.append(moniker)
        elif name.lower().endswith(SE_DOC_EXTENSIONS):
            docs.append(moniker)
    for moniker, via_doc in [(m, False) for m in apps] + [(m, True) for m in docs]:
        try:
            obj = win32com.client.Dispatch(rot.GetObject(moniker).QueryInterface(pythoncom.IID_IDispatch))
            app = obj.Application if via_doc else obj
            if via_doc and "Solid Edge" not in str(app.Caption):
                continue
        except (pywintypes.com_error, AttributeError):
            continue
        if alive(app):
            return app
    return None


CRASHED_HINT = ("Solid Edge crashed during this call. Start it again; unsaved parts are gone. After hours of work or hundreds of "
                "documents in one session a restart beforehand helps.")


class SolidEdgeError(RuntimeError):
    """A COM failure, carrying the raw HRESULT so tools can report it verbatim."""

    def __init__(self, message: str, hresult: int | None = None, detail: str | None = None,
                 hint: str | None = None) -> None:
        super().__init__(message)
        self.hresult = hresult
        self.detail = detail
        self.hint = hint

    def to_dict(self) -> dict[str, Any]:
        return {
            "message": str(self),
            "hresult": f"0x{self.hresult & 0xFFFFFFFF:08X}" if self.hresult is not None else None,
            "detail": self.detail,
            "hint": self.hint,
        }


def describe_com_error(e: pywintypes.com_error) -> SolidEdgeError:
    """Turn a pywin32 com_error into SolidEdgeError, keeping HRESULT and server text."""
    hr, msg, exc, _arg = e.args
    detail = None
    if exc:  # EXCEPINFO: (wCode, source, description, helpfile, helpctx, scode)
        detail = f"{exc[1]}: {exc[2]}" if exc[2] else None
        if exc[5]:
            hr = exc[5]  # the server's scode is more specific than DISP_E_EXCEPTION
    hint = None
    if hr in BUSY_HRESULTS:
        hint = "Solid Edge is busy. Is a dialog or command open? Finish or cancel it and try again."
    elif hr == MK_E_UNAVAILABLE:
        hint = "Solid Edge is not running. Start it (and log in to Teamcenter) first."
    elif hr == DISP_E_BADINDEX:
        hint = "No item with that index/name in the collection."
    elif hr in GONE_HRESULTS:
        hint = "Lost the connection to Solid Edge (was it closed?). It will reconnect on the next call."
    return SolidEdgeError(msg or "COM error", hresult=hr, detail=detail, hint=hint)


@dataclass
class _Job:
    fn: Callable[[Any], Any]
    future: concurrent.futures.Future
    retry_busy: bool


class ComWorker:
    """Single STA thread + job queue. All Solid Edge access goes through here."""

    def __init__(self, busy_timeout_s: float = 30.0) -> None:
        self._q: queue.Queue[_Job | None] = queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="se-com-sta", daemon=True)
        self._app: Any = None
        self._busy_timeout_s = busy_timeout_s
        self.thread_id: int | None = None
        # OLE message filter: COM resends a call SE rejected as busy (safe for writes: a rejected call never ran)
        self.message_filter = MessageFilter(busy_timeout_s)

    # ---- public API -------------------------------------------------------
    def start(self) -> None:
        self._thread.start()

    @property
    def running(self) -> bool:
        return self._thread.is_alive()

    def stop(self, timeout: float = 5.0) -> None:
        self._q.put(None)
        self._thread.join(timeout)

    def submit(self, fn: Callable[[Any], Any], retry_busy: bool = True) -> concurrent.futures.Future:
        """Queue fn(app) to run on the COM thread. fn must return plain Python data.

        retry_busy: re-run the whole job while SE reports busy. Keep True for read-only jobs.
        Write jobs should pass False so a partially-applied job is never repeated.
        """
        fut: concurrent.futures.Future = concurrent.futures.Future()
        self._q.put(_Job(fn, fut, retry_busy))
        return fut

    async def run(self, fn: Callable[[Any], Any], retry_busy: bool = True) -> Any:
        """Async wrapper around submit(); doesn't block the event loop."""
        return await asyncio.wrap_future(self.submit(fn, retry_busy))

    # ---- worker thread ----------------------------------------------------
    def _loop(self) -> None:
        pythoncom.CoInitialize()  # STA
        self.thread_id = threading.get_ident()
        try:
            try:
                self.message_filter.register()
            except OSError as e:  # fall back to the whole-job retry for reads
                log.warning("OLE message filter not registered: %s", e)
            self._ensure_wrappers()
            while True:
                try:
                    job = self._q.get(timeout=0.05)
                except queue.Empty:
                    pythoncom.PumpWaitingMessages()  # an STA thread must pump
                    continue
                if job is None:
                    break
                if job.future.set_running_or_notify_cancel():
                    self._execute(job)
        finally:
            self._app = None
            try:
                self.message_filter.revoke()
            except OSError:
                pass
            pythoncom.CoUninitialize()

    def _ensure_wrappers(self) -> None:
        """Make sure makepy wrappers exist (gencache lives in %TEMP% and can be wiped)."""
        for guid, lcid, major, minor in TYPELIBS:
            try:
                gencache.EnsureModule(guid, lcid, major, minor)
            except Exception as e:  # noqa: BLE001 - log and fall back to late binding
                log.warning("makepy wrapper for %s unavailable: %s", guid, e)

    def _get_app(self) -> Any:
        """Attach to the running Solid Edge. Never starts a new instance.

        After Solid Edge crashes or is killed, its Running Object Table entry can stay behind next to the new
        instance's, and GetActiveObject may hand back the dead one (0x800706BA on every call, even from a fresh
        server). So the attached object is probed, and if it is dead every Solid Edge entry in the ROT is tried.
        """
        if self._app is None:
            try:
                app = win32com.client.GetActiveObject("SolidEdge.Application")
            except pywintypes.com_error as e:
                if e.hresult not in GONE_HRESULTS:
                    raise describe_com_error(e) from None
                app = _live_app_from_rot()
                if app is None:
                    raise describe_com_error(e) from None
                log.info("GetActiveObject hit a dead Solid Edge entry; attached to a live one from the ROT")
            if not alive(app):
                live = _live_app_from_rot()
                if live is not None:
                    log.info("GetActiveObject returned a dead Solid Edge entry; attached to a live one from the ROT")
                    app = live
            self._app = app
        return self._app

    def _execute(self, job: _Job) -> None:
        deadline = time.monotonic() + self._busy_timeout_s
        delay = 0.25
        reattached = False
        self.message_filter.reset_stats()
        while True:
            try:
                result = job.fn(self._get_app())
                busy = self.message_filter.reset_stats()
                if busy["busy_retries"] and isinstance(result, dict):
                    result["busy_waited_s"] = round(busy["busy_waited_ms"] / 1000, 1)
                job.future.set_result(result)
                return
            except pywintypes.com_error as e:
                err = describe_com_error(e)
                crashed = err.hresult == RPC_E_SERVERFAULT and not alive(self._app)
                if crashed:
                    err.hint = CRASHED_HINT
                if err.hresult in GONE_HRESULTS or crashed:
                    self._app = None              # re-attach on the next call
                    if job.retry_busy and not reattached:   # reads only: a write may have run partly
                        log.info("Solid Edge connection lost (%s); re-attaching once", err.to_dict()["hresult"])
                        reattached = True
                        continue
                if err.hresult in BUSY_HRESULTS and job.retry_busy and time.monotonic() < deadline:
                    pythoncom.PumpWaitingMessages()
                    time.sleep(delay)
                    delay = min(delay * 2, 1.0)
                    continue
                job.future.set_exception(err)
                return
            except BaseException as e:  # noqa: BLE001 - always resolve the future
                if isinstance(e, StopIteration):  # asyncio can't carry it: the caller would wait forever
                    e = RuntimeError("Nothing found where one item was expected (StopIteration).")
                job.future.set_exception(e)
                return
