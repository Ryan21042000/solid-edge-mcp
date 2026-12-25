"""The surface behind a face as P(u, v), u and v measured about in mm: what crowns and pads are laid on (numpy only, mm).

On a flat face u, v are plain lengths, on a cylinder u is the way round. On a free-form face they are its own parameters,
stretched to the face's mean size: `terms` then says how lengths really run there."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import nurbs


def _unit(v: Any) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class Sheet:
    """face: as shape_read gives it (kind, pt, n ...); lines: the edges of its outer loop as polylines in space."""

    def __init__(self, face: dict, lines: list) -> None:
        self.kind = face["kind"]
        self.plain = self.kind in ("plane", "cylinder")      # lengths along u, v are true lengths
        pts = [np.asarray(ln, float) for ln in lines]
        n, pt = _unit(face["n"]), np.asarray(face["pt"], float)
        self.around = 0.0                                    # u comes back to the same place after this much
        if self.kind == "plane":
            a, b = max(((ln[0], ln[-1]) for ln in pts), key=lambda e: np.linalg.norm(e[1] - e[0]))
            x = b - a - n * ((b - a) @ n)                    # knots along the longest side
            x = _unit(x if np.linalg.norm(x) > 1e-6 else np.cross(n, [1.0, 0, 0] if abs(n[0]) < 0.9 else [0, 1.0, 0]))
            self.pt, self.x, self.y, self.n = pt, x, np.cross(n, x), n
        elif self.kind == "cylinder":
            self.base, self.axis, self.r = np.asarray(face["base"], float), _unit(face["axis"]), float(face["r"])
            ref = pt - self.base
            self.ref = _unit(ref - self.axis * (ref @ self.axis))
            self.side = np.cross(self.axis, self.ref)
            self.hollow = float(self.ref @ n) < 0            # out of the material = towards the axis
            self.around = 2 * math.pi * self.r
        elif self.kind == "other" and face.get("nurbs"):
            s = face["nurbs"]
            self.s = nurbs.prepare(s)
            self.poles = np.array(self.s["lifted"], float).reshape(s["nv"], s["nu"], 4)
            self.ku, self.kv = np.array(s["ku"], float), np.array(s["kv"], float)
            self.lo, self.by, self.sign = np.zeros(2), np.ones(2), 1.0
            closed = nurbs.closed(s)
            if closed[1]:
                raise ValueError("the face's surface closes in a ring across it: make the piece from two halves")
            q = np.concatenate([self.uv(ln) for ln in pts])
            self.lo = q.min(0)
            g = np.stack(np.meshgrid(*(np.linspace(a, b, 15) for a, b in zip(q.min(0), q.max(0))), indexing="ij"), -1).reshape(-1, 2)
            self.by = np.array([np.linalg.norm(d, axis=1).mean() for d in self.at(g - self.lo)[1:]])
            if min(self.by) <= 0:
                raise ValueError("the face shrinks to a line")
            self.around = (self.ku[-1] - self.ku[0]) * self.by[0] if closed[0] else 0.0
            _, a, b = self.at(self.uv(pt[None]))
            self.sign = 1.0 if np.cross(a[0], b[0]) @ n > 0 else -1.0
        else:
            raise ValueError("Solid Edge gives no numbers for this free-form face" if self.kind == "other" else
                             f"the face is a {self.kind}: only flat, cylindrical and free-form faces take a crown")

    def uv(self, points: Any) -> np.ndarray:
        """The u, v of points on the surface (or near it)."""
        q = np.asarray(points, float).reshape(-1, 3)
        if self.kind == "plane":
            return np.stack([(q - self.pt) @ self.x, (q - self.pt) @ self.y], 1)
        if self.kind == "cylinder":
            q = q - self.base
            return np.stack([np.arctan2(q @ self.side, q @ self.ref) * self.r, q @ self.axis], 1)
        u, v, _ = nurbs.project(self.s, q)
        return (np.stack([u, v], 1) - self.lo) * self.by

    def at(self, q: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Points and first derivatives at many (u, v); a little way past the surface's sides its end pieces run on."""
        q = np.asarray(q, float).reshape(-1, 2)
        if self.kind == "plane":
            return self.pt + q[:, :1] * self.x + q[:, 1:] * self.y, np.tile(self.x, (len(q), 1)), np.tile(self.y, (len(q), 1))
        if self.kind == "cylinder":
            c, s = np.cos(q[:, :1] / self.r), np.sin(q[:, :1] / self.r)
            return (self.base + q[:, 1:] * self.axis + self.r * (c * self.ref + s * self.side), c * self.side - s * self.ref,
                    np.tile(self.axis, (len(q), 1)))
        uv = q / self.by + self.lo
        if self.around:
            uv[:, 0] = self.ku[0] + (uv[:, 0] - self.ku[0]) % (self.ku[-1] - self.ku[0])
        (i, a0, a1, _), (j, b0, b1, _) = nurbs._many_basis(self.ku, self.s["ou"], uv[:, 0]), nurbs._many_basis(self.kv, self.s["ov"], uv[:, 1])
        w = self.poles[(j[:, None] + np.arange(self.s["ov"]))[:, :, None], (i[:, None] + np.arange(self.s["ou"]))[:, None, :]]
        h, hu, hv = (np.einsum("mj,mi,mjik->mk", b, a, w) for b, a in ((b0, a0), (b0, a1), (b1, a0)))
        p = h[:, :3] / h[:, 3:]
        return p, (hu[:, :3] - hu[:, 3:] * p) / h[:, 3:] / self.by[0], (hv[:, :3] - hv[:, 3:] * p) / h[:, 3:] / self.by[1]

    def out(self, q: Any) -> np.ndarray:
        """Unit normals out of the material."""
        if self.kind == "plane":
            return np.tile(self.n, (len(np.asarray(q).reshape(-1, 2)), 1))
        _, a, b = self.at(q)
        n = np.cross(a, b)
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
        return n * (self.sign if self.kind == "other" else -1.0 if self.hollow else 1.0)

    def outline(self, lines: list) -> list[np.ndarray]:
        """The edges as polylines in (u, v), in one piece where the surface closes in a ring."""
        two = [self.uv(ln) for ln in lines]
        if self.around:
            us = np.sort(np.concatenate([t[:, 0] for t in two]) % self.around)
            gaps = np.diff(np.concatenate([us, us[:1] + self.around]))
            k = int(gaps.argmax())
            if gaps[k] < self.around / 6:
                raise ValueError("the face runs all the way round: only a part of a ring takes a crown")
            start = us[(k + 1) % len(us)] - gaps[k] / 2      # the cut lies in the middle of the widest gap
            two = [np.stack([start + (t[:, 0] - start) % self.around, t[:, 1]], 1) for t in two]
            if self.kind == "cylinder":                      # the face's own middle stays at u = 0
                turn = round(np.concatenate(two)[:, 0].mean() / self.around) * self.around
                two = [t - [turn, 0.0] for t in two]
        return two

    def terms(self, q: Any) -> tuple[np.ndarray, ...] | None:
        """The surface's own Laplacian there: (fuu, fuv, fvv, fu, fv) = what each derivative counts; None = the plain one."""
        if self.plain:
            return None
        q = np.asarray(q, float).reshape(-1, 2)

        def lengths(x: np.ndarray) -> tuple[np.ndarray, ...]:
            _, a, b = self.at(x)
            e, f, g = (a * a).sum(1), (a * b).sum(1), (b * b).sum(1)
            w = np.sqrt(np.maximum(e * g - f * f, 1e-12))
            return g / w, -f / w, e / w, w
        d = 1e-3 * max(1.0, float(np.ptp(q, axis=0).max()) / 100)
        gw, fw, ew, w = lengths(q)
        du = [(a - b) / (2 * d) for a, b in zip(lengths(q + [d, 0.0]), lengths(q - [d, 0.0]))]
        dv = [(a - b) / (2 * d) for a, b in zip(lengths(q + [0.0, d]), lengths(q - [0.0, d]))]
        return gw / w, 2 * fw / w, ew / w, (du[0] + dv[1]) / w, (dv[2] + du[1]) / w
