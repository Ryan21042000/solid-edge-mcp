"""Complete an outline whose end runs behind another shape, drawn there as a thin (dashed) line.

Spike: dev/explore/trace_hidden_spike.py. Free line-following fails where dashed lines cross; instead a smooth
bridge leaves each visible end along its edge (Hermite curve, tangent lengths searched on a grid), the one that
passes the caller's rough `through` points and lies on the most thin ink wins, then it is snapped to the line."""
from __future__ import annotations

import numpy as np

from . import TraceError
from .outline import bold_only, fill_holes, grow, shrink

AGAINST_PX = 14          # outline points this close to the covering shape = the hidden stretch
BACK_OFF = 12            # contour points stepped back from each end of that stretch
TANGENT_SPAN = 40        # contour points used for the end tangents
SAMPLES = 300
GRID = np.linspace(0.2, 4.0, 39)   # tangent length / chord
GUIDE_SLACK_PX = 8.0
GUIDE_WEIGHT = 0.05


def _close_circular(flags: np.ndarray, k: int) -> np.ndarray:
    """Fill breaks of up to 2k False values between True values (circular): another line touching the covering
    shape's outline can interrupt the stretch for a few points."""
    n = len(flags)
    if n <= 2 * k + 1:
        return flags
    ones = np.ones(2 * k + 1, int)

    def pad(v: np.ndarray) -> np.ndarray:
        return np.concatenate([v[-k:], v, v[:k]]).astype(int)

    grown = (np.convolve(pad(flags), ones, "same") > 0)[k:-k]
    return (np.convolve(pad(grown), ones, "same") == 2 * k + 1)[k:-k]


def _longest_run(flags: np.ndarray) -> tuple[int, int] | None:
    """(first, last) index of the longest circular run of True."""
    n = len(flags)
    if flags.all() or not flags.any():
        return None
    k0 = int(np.nonzero(~flags)[0][0])
    order = np.roll(np.arange(n), -k0)
    v = flags[order].astype(np.int8)
    d = np.diff(np.concatenate([[0], v, [0]]))
    starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0] - 1
    j = int(np.argmax(ends - starts))
    return int(order[starts[j]]), int(order[ends[j]])


def _coverage(near: np.ndarray, P: np.ndarray) -> np.ndarray:
    h, w = near.shape
    xi = np.clip(np.round(P[..., 0]).astype(int), 0, w - 1)
    yi = np.clip(np.round(P[..., 1]).astype(int), 0, h - 1)
    inside = (xi > 0) & (yi > 0) & (xi < w - 1) & (yi < h - 1)
    return (near[yi, xi] & inside)[..., 20:-20].mean(axis=-1)


def complete_hidden(a: np.ndarray, thr: int, R: np.ndarray, O: np.ndarray, through: np.ndarray,
                    S: np.ndarray | None = None, dil: int = 1) -> tuple[np.ndarray, np.ndarray, float]:
    """(full dense outline, the bridge, its thin-ink coverage), all in region px (y down).
    R = the visible shape's dense line-centre contour (closed), O = the covering shape's mask, S = the visible
    shape's mask, through = rough points on the hidden line."""
    h, w = a.shape
    n = len(R)
    ink = a < thr
    # the hidden line: thin ink (not bold) when the through points find thin ink next to them; else (a heavy
    # dashed pen survives `bold_only`) any ink that is not the two shapes' own outlines
    thin = ink & ~grow(bold_only(ink), 2)
    r = int(GUIDE_SLACK_PX) + 4
    if not all(thin[max(0, int(gy) - r): int(gy) + r + 1, max(0, int(gx) - r): int(gx) + r + 1].any()
               for gx, gy in through):
        Of = fill_holes(O)                   # lines inside a shape are holes in its mask: not its outline
        band = grow(Of, dil + 8) & ~shrink(Of, 2)
        if S is not None:
            Sf = fill_holes(S)
            band |= grow(Sf, dil + 8) & ~shrink(Sf, 2)
        thin = thin | (ink & ~band)
    xi = np.clip(np.round(R[:, 0]).astype(int), 0, w - 1)
    yi = np.clip(np.round(R[:, 1]).astype(int), 0, h - 1)
    run = _longest_run(_close_circular(grow(O, AGAINST_PX)[yi, xi], 15))
    if run is None:
        raise TraceError("The outline does not run along the covering shape: put `behind` inside the shape that "
                         "covers the hidden part, and the seed inside the visible part.")
    iA, iB = run
    if (iB - iA) % n > n - 2 * BACK_OFF - 2 * TANGENT_SPAN:
        raise TraceError("Almost the whole outline lies against the covering shape: check `behind` and the seed.")
    iA2, iB2 = (iA - BACK_OFF) % n, (iB + BACK_OFF) % n
    A, B = R[iA2], R[iB2]
    dA = A - R[(iA2 - TANGENT_SPAN) % n]
    dB = B - R[(iB2 + TANGENT_SPAN) % n]
    dA /= np.hypot(*dA) + 1e-9
    dB /= np.hypot(*dB) + 1e-9
    chord = float(np.hypot(*(B - A)))
    if chord < 3:
        raise TraceError("The two ends of the visible outline meet: nothing is hidden there.")

    t = np.linspace(0, 1, SAMPLES)
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    L = GRID * chord
    base = h00[:, None] * A + h01[:, None] * B                       # (S, 2)
    t1 = h10[None, :, None] * L[:, None, None] * dA                  # (G, S, 2)
    t2 = h11[None, :, None] * L[:, None, None] * dB
    P = base[None, None] + t1[:, None] - t2[None, :]                 # (G, G, S, 2)
    near = grow(thin, 2)
    score = _coverage(near, P)
    for g in through:
        gd = np.hypot(P[..., 0] - g[0], P[..., 1] - g[1]).min(axis=-1)
        score = score - GUIDE_WEIGHT * np.maximum(gd - GUIDE_SLACK_PX, 0)
    i, j = np.unravel_index(int(np.argmax(score)), score.shape)
    Pb = P[i, j].copy()

    weight = np.clip(thr + 40 - a, 0, None) * thin
    for win in (6, 4, 3, 3):                                         # snap to the thin line, then smooth
        Tg = np.gradient(Pb, axis=0)
        Tg /= np.hypot(Tg[:, 0], Tg[:, 1])[:, None] + 1e-9
        Nm = np.column_stack([-Tg[:, 1], Tg[:, 0]])
        offs = np.arange(-win, win + 0.01, 0.5)
        q = Pb[:, None, :] + offs[None, :, None] * Nm[:, None, :]
        qx = np.clip(np.round(q[..., 0]).astype(int), 0, w - 1)
        qy = np.clip(np.round(q[..., 1]).astype(int), 0, h - 1)
        v = weight[qy, qx]
        sv = v.sum(axis=1)
        move = np.where(sv > 0, (v * offs).sum(axis=1) / np.where(sv > 0, sv, 1), 0.0)
        move[:10] = 0
        move[-10:] = 0
        Q = Pb + move[:, None] * Nm
        for _ in range(3):
            Q[1:-1] = (Q[:-2] + 2 * Q[1:-1] + Q[2:]) / 4
        Pb = Q
    cov = float(_coverage(near, Pb))
    vis = R[(iB2 + np.arange((iA2 - iB2) % n)) % n]                  # B round the visible side to just before A
    return np.vstack([vis, Pb[:-1]]), Pb, cov
