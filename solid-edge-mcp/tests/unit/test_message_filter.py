"""OLE message filter: called through its vtable like COM does; registered on a real STA thread."""
import ctypes
import threading

import pythoncom

from solid_edge_mcp.core.message_filter import (CANCEL_CALL, IID_IMESSAGEFILTER, PENDINGMSG_WAITDEFPROCESS,
                                                SERVERCALL_ISHANDLED, SERVERCALL_REJECTED, SERVERCALL_RETRYLATER,
                                                MessageFilter, _guid)


def _vtbl(f: MessageFilter):
    this = ctypes.addressof(f._obj)
    return this, f._obj.lpVtbl.contents


def test_retry_later_is_resent_until_timeout():
    f = MessageFilter(timeout_s=2.0, delay_ms=100)
    this, v = _vtbl(f)
    assert v.RetryRejectedCall(this, None, 0, SERVERCALL_RETRYLATER) == 100
    assert v.RetryRejectedCall(this, None, 1500, SERVERCALL_RETRYLATER) == 100
    assert v.RetryRejectedCall(this, None, 2500, SERVERCALL_RETRYLATER) == CANCEL_CALL
    stats = f.reset_stats()
    assert stats == {"busy_retries": 2, "busy_waited_ms": 1600, "busy_gave_up": 1}
    assert f.reset_stats()["busy_retries"] == 0


def test_hard_rejection_is_not_retried():
    f = MessageFilter()
    this, v = _vtbl(f)
    assert v.RetryRejectedCall(this, None, 0, SERVERCALL_REJECTED) == CANCEL_CALL
    assert f.retries == 0


def test_incoming_and_pending_defaults():
    f = MessageFilter()
    this, v = _vtbl(f)
    assert v.HandleInComingCall(this, 0, None, 0, None) == SERVERCALL_ISHANDLED
    assert v.MessagePending(this, None, 0, 0) == PENDINGMSG_WAITDEFPROCESS


def test_query_interface():
    f = MessageFilter()
    this, v = _vtbl(f)
    out = ctypes.c_void_p()
    iid = IID_IMESSAGEFILTER
    assert v.QueryInterface(this, ctypes.byref(iid), ctypes.byref(out)) == 0
    assert out.value == this
    other = _guid("{00020400-0000-0000-C000-000000000046}")  # IDispatch: not supported
    assert v.QueryInterface(this, ctypes.byref(other), ctypes.byref(out)) != 0


def test_register_and_revoke_on_sta_thread():
    errors: list = []

    def run():
        pythoncom.CoInitialize()
        try:
            f = MessageFilter()
            f.register()
            assert f.registered
            f.revoke()
            assert not f.registered
        except Exception as e:  # noqa: BLE001
            errors.append(e)
        finally:
            pythoncom.CoUninitialize()

    t = threading.Thread(target=run)
    t.start()
    t.join(5)
    assert not errors, errors
