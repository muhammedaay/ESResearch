"""Dimensionless pressure-work Stokes equations. Drive-first coordinates, no periodicity."""

import math
import time
import numpy as np
from morph import Invalid, require, noop

LIMIT = 3200


def guard(shape):
    require(
        len(shape) == 3
        and min(shape) > 0
        and max(shape) <= 64
        and math.prod(shape) <= 262144,
        "Hydraulic limit is 64 per axis. Select an explicitly smaller S1 domain.",
    )
    cells = math.prod(shape)
    size = 4 * cells + sum(cells // n for n in shape)
    estimate = 14 * 8 * size + 32 * cells + 2**20
    require(estimate <= 128 * 2**20, "Stokes allocation exceeds 128 MiB.")
    return estimate


def pair(j):
    return tuple(
        tuple([slice(None)] * j + [s]) for s in (slice(None, -1), slice(1, None))
    )


PAIRS = tuple(pair(j) for j in range(3))


def norm(a):
    return math.sqrt(float(np.einsum("i,i->", a, a)))


class MAC:
    """Padded slots for constrained faces and masked cells are identically zero."""

    def __init__(self, span):
        self.estimate = guard(span.shape)
        self.shapes = [
            tuple(n + int(i == k) for i, n in enumerate(span.shape)) for k in range(4)
        ]
        self.bounds = [0]
        for s in self.shapes:
            self.bounds.append(self.bounds[-1] + math.prod(s))
        self.size = self.bounds[-1]
        self.live = np.zeros(self.size, bool)
        self.diag = np.zeros(self.size)
        for k, (active, diag) in enumerate(
            zip(self.parts(self.live), self.parts(self.diag))
        ):
            if k == 3:
                active[:] = span
                break
            lower, r = PAIRS[k]
            active[lower] = span
            active[r] &= span
            if k == 0:
                active[0] = span[0]
                active[-1] = span[-1]
            if k != 0:
                active.swapaxes(k, 0)[0] = False
                active.swapaxes(k, 0)[-1] = False
            for j, (a, b) in enumerate(PAIRS):
                term = np.zeros_like(diag)
                if j == k:
                    term.fill(2)
                    if k == 0:
                        term[[0, -1]] = 1
                else:
                    # Two half-step walls per row, replace each internal link by unit distance.
                    term.fill(4)
                    term[a] -= active[b]
                    term[b] -= active[a]
                    if j == 0:
                        # Both open ends contribute even on a single plane.
                        term[0] -= 2
                        term[-1] -= 2
                    if k == 0:
                        term[[0, -1]] *= 0.5
                diag += term
            diag *= active
        self.scale = np.ones(self.size)
        np.sqrt(self.diag, out=self.scale, where=self.diag > 0)
        np.reciprocal(self.scale, out=self.scale)

    def parts(self, v):
        return [
            v[a:b].reshape(s)
            for a, b, s in zip(self.bounds, self.bounds[1:], self.shapes)
        ]

    def drive(self, sign):
        f = np.zeros(self.size)
        u = self.parts(f)[0]
        u[0] = sign / 2
        u[-1] = sign / 2
        f *= self.live
        return f

    def apply(self, v):
        """H v. Input must belong to retained space. No wrap across exterior faces."""
        w = self.diag * v
        x = self.parts(v)
        y = self.parts(w)
        for k in range(3):
            u, t = x[k], y[k]
            for j, (a, b) in enumerate(PAIRS):
                t[a] -= u[b]
                t[b] -= u[a]
                if k == 0 and j != 0:
                    for e in (0, -1):
                        t[a][e] += 0.5 * u[b][e]
                        t[b][e] += 0.5 * u[a][e]
            lower, r = PAIRS[k]
            t[lower] += x[3]
            t[r] -= x[3]
            y[3] += u[lower]
            y[3] -= u[r]
        w *= self.live
        return w

    def diagnostics(self, x, f):
        u = self.parts(x)[0]
        split = self.bounds[3]
        rates = u.sum(axis=(1, 2))
        error = self.apply(x) - f
        momentum = norm(error[:split]) / norm(f[:split])
        absolute = float(np.max(np.abs(error[split:])))
        top = float(np.max(np.abs(x[:split])))
        v = x.copy()
        v[split:] = 0
        work = float(np.einsum("i,i->", v, f))
        loss = float(np.einsum("i,i->", v, self.apply(v)))
        require(
            top > 0 and loss > 0 and work > 0,
            "Degenerate flow or nonpositive dissipation.",
        )
        return dict(
            momentum=momentum,
            continuity=absolute / top,
            absoluteDivergence=absolute,
            workStar=work,
            lossStar=loss,
            energyError=abs(work - loss) / work,
            ratesStar=rates.tolist(),
        )

    def solve(self, f, tick=noop, limit=LIMIT):
        """MINRES via symmetric scaling, three-term Lanczos and incremental Givens QR."""
        end = time.monotonic() + 25
        v = f * self.scale
        start = norm(v)
        require(
            start > 0 and math.isfinite(start) and not np.any(f[~self.live]),
            "Expected nonzero active forcing.",
        )
        v /= start
        x = np.zeros_like(v)
        prev = np.zeros_like(v)
        wold = np.zeros_like(v)
        wlast = np.zeros_like(v)
        beta = sn = tail = off = 0.0
        cs = -1.0
        eta = start
        for i in range(1, min(limit, LIMIT) + 1):
            tick()
            require(time.monotonic() < end, "Stokes time limit exceeded.")
            z = self.apply(v * self.scale)
            z *= self.scale
            z -= beta * prev
            alpha = float(np.einsum("i,i->", z, v))
            z -= alpha * v
            beta = norm(z)
            # Apply preceding rotations, then eliminate the new subdiagonal.
            delta = cs * off + sn * alpha
            pivot = sn * off - cs * alpha
            gamma = math.hypot(pivot, beta)
            require(gamma > 0 and math.isfinite(gamma), "Lanczos breakdown.")
            cs0, sn0 = cs, sn
            cs, sn = pivot / gamma, beta / gamma
            wold *= -tail
            wold += v
            wold -= delta * wlast
            wold /= gamma
            x += (cs * eta) * wold
            eta *= sn
            wold, wlast = wlast, wold
            tail, off = sn0 * beta, -cs0 * beta
            if abs(eta) <= start * 2e-12 or not beta or i == limit:
                sol = x * self.scale
                stats = self.diagnostics(sol, f)
                if (
                    stats["momentum"] <= 1e-9
                    and stats["continuity"] <= 1e-9
                    and stats["energyError"] <= 1e-7
                ):
                    stats.update(iterations=i, estimatedResidual=abs(eta) / start)
                    return sol, stats
                del sol
                if not beta:
                    break
            prev, v = v, z
            v /= beta
        raise Invalid(
            "Stokes MINRES did not meet true residual and energy limits. No result."
        )


def compute(span, sign, tick=noop):
    op = MAC(span)
    x, stats = op.solve(op.drive(sign), tick)
    q = stats["ratesStar"]
    require(q[0] * sign > 0, "Invalid through-flow direction.")
    stats["planeError"] = max(abs(v - q[0]) for v in q) / abs(q[0])
    require(stats["planeError"] <= 1e-7, "Unbalanced plane rates. No result.")
    return op.parts(x), stats
