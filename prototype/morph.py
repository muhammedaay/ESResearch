"""Stochastic reference structure 1.0. Coordinates in µm, arrays in z,y,x order."""

import hashlib
import json
import math
import platform
import re
from dataclasses import dataclass
import numpy as np
from esresearch.domain.units import normalize

VERSION = "1.0"
REQUEST = "esresearch.morphology-request/" + VERSION
LIMITS = dict(
    voxels=2_000_000,
    axis=240,
    layers=8,
    expected=16000,
    grains=20000,
    localCells=40_000_000,
    faces=300000,
    seconds=25,
    ttl=900,
)
NOTES = [
    "Hypothetical penetrable straight capsules. No experimental reconstruction, bonding or contact mechanics.",
    "Independent slab crops. No interfacial adhesion or interpenetration model.",
    "Finite ROI, cell-center occupancy. A target is an ensemble expectation. No representative-volume or convergence claim.",
    "Six-face adjacency within the ROI only. No hydraulic accessibility, pore throat, permeability, flux or membrane performance inference.",
]


class Invalid(ValueError):
    pass


def require(ok, message="Check request version, fields and choices."):
    if not ok:
        raise Invalid(message)


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()))


def number(x, lo, hi, label):
    require(type(x) in (float, int) and lo <= x <= hi and math.isfinite(x), label)
    return float(x)


def encode(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def bits(solid):
    return np.packbits(solid, bitorder="little").tobytes()


def noop():
    pass


def preset(kind="random"):
    layers = [
        dict(
            label="Mat",
            stream=0,
            thickness=8,
            marks=[dict(d=1, length=10, weight=1)],
            orientation="planar",
            angle=0,
            spread=0,
            mode="void",
            value=0.8,
            density=None,
            source=None,
        )
    ]
    if kind == "aligned":
        layers[0].update(orientation="aligned", angle=25, spread=8)
    if kind == "bilayer":
        layers[0].update(label="PET", thickness=4)
        layers.append(
            dict(
                layers[0],
                label="PS",
                stream=1,
                orientation="aligned",
                angle=80,
                spread=6,
                marks=[dict(d=0.75, length=9, weight=1)],
                value=0.86,
            )
        )
    return dict(
        schema=REQUEST,
        unit="um",
        width=16,
        depth=16,
        h=0.25,
        seed=0,
        connect=False,
        layers=layers,
    )


def volume(d, length):
    r = d / 2
    return math.pi * r * r * (length + 4 * r / 3)


def grid(q, refine=False):
    fields(q, "schema unit width depth h seed connect layers")
    require(q["schema"] == REQUEST and q["unit"] in ("um", "nm"))
    require(
        type(q["seed"]) is int and 0 <= q["seed"] < 2**32,
        "Seed must be an unsigned 32-bit integer.",
    )
    require(type(q["connect"]) is bool)
    layers = q["layers"]
    require(type(layers) is list and 1 <= len(layers) <= 8, "Use 1 to 8 layers.")
    scale = 1 if q["unit"] == "um" else 0.001

    def dist(v):
        return (
            number(v, 1e-4, 1e8, "Enter finite positive lengths in the selected unit.")
            * scale
        )

    h = dist(q["h"]) / (2 if refine else 1)

    def cells(v):
        n = dist(v) / h
        require(
            round(n) > 0 and abs(round(n) - n) < 1e-9,
            "Each dimension must be an integer multiple of h. Check every slab.",
        )
        return round(n)

    x, y = cells(q["width"]), cells(q["depth"])
    slabs = []
    total = 0
    streams = set()
    for t in layers:
        fields(
            t,
            "label stream thickness marks orientation angle spread mode value density source",
        )
        require(
            type(t["stream"]) is int
            and 0 <= t["stream"] < 8
            and t["stream"] not in streams,
            "Use a distinct stream ID from 0 to 7 for every layer.",
        )
        streams.add(t["stream"])
        require(
            type(t["label"]) is str
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,23}", t["label"]),
            "Use a short synthetic label with letters, digits, spaces or hyphens.",
        )
        require(
            t["source"] is None
            or type(t["source"]) is str
            and re.fullmatch(r"[a-f0-9]{64}:[0-7]", t["source"])
        )
        require(
            t["orientation"] in ("planar", "aligned", "isotropic"),
            "Choose an explicit orientation law.",
        )
        number(t["angle"], 0, 180, "Axis must be 0–180°.")
        number(t["spread"], 0, 90, "Half-spread must be 0–90°.")
        require(
            t["orientation"] == "aligned" or t["angle"] == t["spread"] == 0,
            "Only aligned orientation takes an axis or spread.",
        )
        require(t["mode"] in ("void", "intensity"))
        if t["density"] is not None:
            number(
                t["density"],
                1e-6,
                1e6,
                "Supply positive solid density in kg/m³ or leave blank.",
            )
        z = cells(t["thickness"])
        require(
            type(t["marks"]) is list and 1 <= len(t["marks"]) <= 4,
            "Supply 1–4 bounded joint diameter/length pairs.",
        )
        marks = []
        for m in t["marks"]:
            fields(m, "d length weight")
            d, l = dist(m["d"]), dist(m["length"])
            require(
                d / h >= 2 - 1e-12,
                "Underresolved diameter. Reduce h to at most half the smallest diameter.",
            )
            require(
                max(l, d) / h <= 10000,
                "Mark exceeds aspect budget. Use a smaller virtual design.",
            )
            marks.append(
                dict(
                    d=d,
                    length=l,
                    weight=number(
                        m["weight"],
                        1e-12,
                        1,
                        "Joint weights must be positive and sum to 1.",
                    ),
                )
            )
        require(
            abs(sum(m["weight"] for m in marks) - 1) < 1e-12,
            "Joint weights must sum to 1.",
        )
        ev = sum(m["weight"] * volume(m["d"], m["length"]) for m in marks)
        pad = max((m["length"] + m["d"]) / 2 for m in marks)
        size = [i * h for i in (x, y, z)]
        if t["mode"] == "void":
            target = number(
                t["value"],
                1e-12,
                1 - 1e-12,
                "Target void must be strictly between 0 and 1, away from numerical limits.",
            )
            rate = -math.log(target) / ev
        else:
            rate = number(
                t["value"], 1e-18, 1e18, "Specify positive intensity in µm⁻³."
            )
            target = math.exp(-rate * ev)
            require(
                0 < target < 1, "Intensity gives numerically singular void probability."
            )
        expected = rate * math.prod(v + 2 * pad for v in size)
        slabs.append(
            dict(
                t,
                marks=marks,
                thickness=size[2],
                rate=rate,
                target=target,
                meanGrainVolume=ev,
                expected=expected,
                pad=pad,
                dimensions=size,
                shape=[x, y, z],
                offset=total,
            )
        )
        total += z
    require(
        max(x, y, total) <= 240 and x * y * total <= LIMITS["voxels"],
        "Grid exceeds 240 cells per axis or 2 million cells. Set an explicit smaller virtual subdomain or a compatible coarser h.",
    )
    require(
        sum(t["expected"] for t in slabs) <= LIMITS["expected"],
        "Padded expected count exceeds 16,000. Reduce virtual box, mark extent or intensity.",
    )
    return h, slabs


def directions(t, n, rng):
    if t["orientation"] == "isotropic":
        z = rng.uniform(-1, 1, n)
        a = rng.uniform(0, 2 * math.pi, n)
        w = np.sqrt(1 - z * z)
    else:
        z = np.zeros(n)
        w = 1.0
        a = (
            rng.uniform(0, math.pi, n)
            if t["orientation"] == "planar"
            else np.deg2rad(t["angle"] + rng.uniform(-t["spread"], t["spread"], n))
        )
    return np.column_stack((w * np.cos(a), w * np.sin(a), z))


def orient(u):
    if not len(u):
        return dict(tensor=None, histogram=[0] * 12, axes=0)
    projected = u[np.linalg.norm(u[:, :2], axis=1) > 0]
    az = np.arctan2(projected[:, 1], projected[:, 0]) % math.pi
    return dict(
        tensor=(u.T @ u / len(u)).tolist(),
        histogram=np.histogram(az, bins=12, range=(0, math.pi))[0].tolist(),
        axes=len(u),
    )


def intersections(a, b, r, size):
    """Exact quadratic pieces of distance to the closed box. Centerline clip separately."""
    delta = b - a
    require(np.all(np.sum(delta**2, axis=1) > 0), "Degenerate segment.")
    moving = delta != 0
    den = np.where(moving, delta, 1)
    first, last = -a / den, (size - a) / den
    crossings = np.where(moving[:, None, :], np.stack((first, last), axis=1), 0)
    cuts = np.sort(np.clip(crossings.reshape(len(a), 6), 0, 1), axis=1)
    cuts = np.pad(cuts, ((0, 0), (1, 1)), constant_values=(0, 1))
    best = np.full(len(a), np.inf)
    length = np.zeros(len(a))
    for low, high in zip(cuts.T, cuts.T[1:]):
        mid = a + delta * ((low + high) * 0.5)[:, None]
        outside = (mid < 0) | (mid > size)
        slope = np.where(outside, delta, 0)
        offset = np.where(outside, a - np.clip(mid, 0, size), 0)
        curvature = (slope * slope).sum(axis=1)
        t = np.clip(
            -(slope * offset).sum(axis=1) / np.where(curvature > 0, curvature, 1),
            low,
            high,
        )
        dist = ((offset + slope * t[:, None]) ** 2).sum(axis=1)
        best = np.minimum(best, dist)
        length += np.where(outside.any(axis=1), 0, high - low)
    return best <= r * r, length * np.linalg.norm(delta, axis=1)


@dataclass(frozen=True)
class Grains:
    a: np.ndarray
    b: np.ndarray
    r: np.ndarray
    info: dict


def sample(slabs, seed, tick=noop, remaining=None):
    sets = []
    total = 0
    for t in slabs:
        tick()
        rng = np.random.Generator(
            np.random.PCG64(np.random.SeedSequence([seed, t["stream"]]))
        )
        size = np.array(t["dimensions"])
        n = int(rng.poisson(t["expected"]))
        total += n
        if remaining is not None:
            remaining[0] -= n
            require(
                remaining[0] >= 0,
                "Comparison exceeds the aggregate grain budget. Choose a smaller ROI.",
            )
        require(
            total <= LIMITS["grains"],
            "Poisson count exceeded 20,000. Draw rejected without trimming or retry.",
        )
        centers = rng.uniform(-t["pad"], size + t["pad"], (n, 3))
        marks = t["marks"]
        idx = (
            rng.choice(len(marks), n, p=[m["weight"] for m in marks])
            if len(marks) > 1
            else np.zeros(n, int)
        )
        length = np.array([m["length"] for m in marks])[idx]
        r = np.array([m["d"] / 2 for m in marks])[idx]
        axes = directions(t, n, rng)
        half = axes * (length / 2)[:, None]
        a = centers - half
        b = centers + half
        keep, clipped = intersections(a, b, r, size)
        inside = (
            (np.minimum(a, b) >= r[:, None]) & (np.maximum(a, b) <= size - r[:, None])
        ).all(axis=1)
        stats = [
            dict(
                m,
                proposed=int((idx == j).sum()),
                intersecting=int(((idx == j) & keep).sum()),
            )
            for j, m in enumerate(marks)
        ]
        digest = sha(np.column_stack((a, b, r)).astype("<f8").tobytes())
        meta = dict(
            proposed=n,
            intersecting=int(keep.sum()),
            cutGrains=int((keep & ~inside).sum()),
            clippedLength=float(clipped.sum()),
            proposedLength=float(length.sum()),
            orientationSample=orient(axes),
            realizedMarks=stats,
            grainsSHA256=digest,
        )
        sets.append(Grains(a[keep], b[keep], r[keep], meta))
    return sets


def raster(shape, h, g, tick=noop, budget=None):
    """Local XYZ boxes, bounded z chunks, canonical [z,y,x] union."""
    budget = [LIMITS["localCells"]] if budget is None else budget
    mask = np.zeros(shape[::-1], bool)
    hits = 0
    for a, b, r in zip(g.a, g.b, g.r):
        tick()
        d = b - a
        denom = d @ d
        require(denom > 0, "Degenerate segment.")
        lo = np.maximum(0, np.floor((np.minimum(a, b) - r) / h).astype(int))
        hi = np.minimum(shape, np.floor((np.maximum(a, b) + r) / h).astype(int) + 1)
        if np.any(lo >= hi):
            continue
        budget[0] -= int(np.prod(hi - lo))
        require(
            budget[0] >= 0,
            "Local raster work limit reached. Use a smaller virtual subdomain.",
        )
        x0, y0, z0 = lo
        x1, y1, z1 = hi
        x = (np.arange(x0, x1) + 0.5) * h - a[0]
        y = ((np.arange(y0, y1) + 0.5) * h - a[1])[:, None]
        hit = False
        chunk = max(1, 65536 // ((x1 - x0) * (y1 - y0)))
        for k in range(z0, z1, chunk):
            tick()
            end = min(k + chunk, z1)
            z = ((np.arange(k, end) + 0.5) * h - a[2])[:, None, None]
            s = np.clip((x * d[0] + y * d[1] + z * d[2]) / denom, 0, 1)
            inside = (x - s * d[0]) ** 2 + (y - s * d[1]) ** 2 + (
                z - s * d[2]
            ) ** 2 <= r * r
            mask[k:end, y0:y1, x0:x1] |= inside
            hit |= bool(inside.any())
        hits += int(hit)
    return mask, hits


def topology(mask, tick=noop):
    """6-face graph with closed exterior. Count all void voxels of each spanning component."""
    z, y, x = mask.shape
    row = x + 2
    plane = (y + 2) * row
    data = bytearray(np.pad(~mask, 1).tobytes())
    offsets = (1, -1, row, -row, plane, -plane)
    queue = np.empty(mask.size, dtype=np.int32)
    count = 0
    largest = 0
    through = [0, 0, 0]
    at = 0
    while True:
        at = data.find(b"\x01", at)
        if at < 0:
            break
        count += 1
        queue[0] = at
        data[at] = 0
        front = 0
        tail = 1
        faces = 0
        while front < tail:
            if front % 2048 == 0:
                tick()
            cur = int(queue[front])
            front += 1
            zz, rest = divmod(cur, plane)
            yy, xx = divmod(rest, row)
            faces |= (
                (xx == 1)
                + 2 * (xx == x)
                + 4 * (yy == 1)
                + 8 * (yy == y)
                + 16 * (zz == 1)
                + 32 * (zz == z)
            )
            for step in offsets:
                other = cur + step
                if data[other]:
                    data[other] = 0
                    queue[tail] = other
                    tail += 1
        largest = max(largest, tail)
        for j, pair in enumerate((3, 12, 48)):
            if faces & pair == pair:
                through[j] += tail
    void = mask.size - int(mask.sum())
    return dict(
        components=count,
        largest=largest,
        spanningXYZ=through,
        fractionXYZ=[m / void for m in through] if void else None,
        denominatorVoid=void,
    )


def mass_check(t, solid, h):
    """An optional hypothetical mass. Reuse M07 only for an identical envelope."""
    rho = t["density"]
    if rho is None:
        return None
    mass = rho * solid * h**3 * 1e-18
    check = None
    if solid:
        import simple

        w, d, z = t["dimensions"]
        q = {
            k: dict(value=v, unit=u)
            for k, v, u in [
                ("area", w * d * 1e-12, "m^2"),
                ("solid_density", rho, "kg/m^3"),
                ("dry_mass", mass, "kg"),
                ("void_fraction", 1 - solid / math.prod(t["shape"]), "fraction"),
            ]
        }
        q["conditioned"] = dict(value=True)
        out = simple.model("M07.thickness", q)["calculation"]["outputs"][
            "M07.thickness"
        ]
        require(
            out["availability"] == "available"
            and math.isclose(out["value"], z * 1e-6, rel_tol=1e-9),
            "Hypothetical envelope consistency failed.",
        )
        check = out["value"]
    return dict(
        kg=mass,
        scenarioM07ThicknessM=check,
        role="Algebraic consistency only. Conditioning assumed.",
    )


def measure(q, h, slabs, sets, tick=noop):
    results = []
    parts = []
    budget = [LIMITS["localCells"]]
    for t, g in zip(slabs, sets):
        tick()
        part, hits = raster(t["shape"], h, g, tick, budget)
        solid = int(part.sum())
        results.append(
            dict(
                **t,
                **g.info,
                voxelHits=hits,
                solidCells=solid,
                solidVolume=solid * h**3,
                voidVolume=(part.size - solid) * h**3,
                void=1 - solid / part.size,
                mass=mass_check(t, solid, h),
                state="empty"
                if not solid
                else "all solid"
                if solid == part.size
                else "mixed",
            )
        )
        parts.append(part)
    mask = np.concatenate(parts)
    mask.flags.writeable = False
    solid = int(mask.sum())
    measures = dict(
        shape=list(mask.shape[::-1]),
        dimensions=[h * n for n in mask.shape[::-1]],
        h=h,
        solidCells=solid,
        void=1 - solid / mask.size,
        solidVolume=solid * h**3,
        voidVolume=(mask.size - solid) * h**3,
        target=sum(t["target"] * t["shape"][2] for t in slabs) / mask.shape[0],
        maskSHA256=sha(bits(mask)),
        layers=results,
        depthVoid=(1 - mask.mean(axis=(1, 2))).tolist(),
        connectivity=topology(mask, tick) if q["connect"] else None,
        localCells=LIMITS["localCells"] - budget[0],
    )
    return mask, measures


def generate(q, tick=noop):
    h, slabs = grid(q)
    grains = sample(slabs, q["seed"], tick)
    mask, metrics = measure(q, h, slabs, grains, tick)
    manifest = dict(
        schema="esresearch.morphology-result/" + VERSION,
        generator="stationary-poisson-capsules/1.0",
        request=q,
        requestSHA256=sha(encode(q)),
        rng="NumPy PCG64 · SeedSequence([seed, stable layer stream])",
        numpy=np.__version__,
        python=platform.python_version(),
        architecture=platform.machine(),
        units="µm, µm³, µm⁻³, kg/m³, degrees. Request length unit as specified.",
        storage="solid=1, C order ZYX, x fastest, little bit first, zero tail padding. Label map 1+slab index, void=0.",
        policy="Padded stationary centers. Intersect closed slab, union at voxel centers. Proposed axes equally weighted, azimuth modulo π, 12 bins. z starts at bottom.",
        metrics=metrics,
        limitations=NOTES,
        limits=LIMITS,
    )
    return manifest, mask, grains


def summary(seed, m):
    return dict(
        seed=seed,
        h=m["h"],
        void=m["void"],
        layerVoid=[t["void"] for t in m["layers"]],
        grains=[t["grainsSHA256"] for t in m["layers"]],
        mask=m["maskSHA256"],
        connectivity=m["connectivity"],
    )


def compare(snapshot, kind, tick=noop):
    manifest, _, grains = snapshot
    q = manifest["request"]
    seed = q["seed"]
    rows = [summary(seed, manifest["metrics"])]
    if kind == "resolution":
        h, slabs = grid(q, True)
        _, fine = measure(q, h, slabs, grains, tick)
        rows.append(summary(seed, fine))
        return dict(kind=kind, rows=rows, delta=fine["void"] - rows[0]["void"])
    require(kind == "seeds")
    h, slabs = grid(q)
    require(
        sum(t["expected"] for t in slabs) * 5 <= LIMITS["expected"],
        "Five seeds exceed the aggregate expected count. Reduce virtual ROI or intensity.",
    )
    remaining = [
        LIMITS["grains"] - sum(t["proposed"] for t in manifest["metrics"]["layers"])
    ]
    for j in range(1, 5):
        tick()
        s = (seed + j) % 2**32
        _, m = measure(q, h, slabs, sample(slabs, s, tick, remaining), tick)
        rows.append(summary(s, m))
    v = np.array([t["void"] for t in rows])
    return dict(
        kind=kind,
        rows=rows,
        mean=float(v.mean()),
        sd=float(v.std(ddof=1)),
        minimum=float(v.min()),
        maximum=float(v.max()),
    )


def source_profile(w, studio):
    """Explicit compatible assumed scalar inputs only. Never copy names, raw rows or process variables."""
    import g1store

    def extract(source):
        hand = g1store.handoff(source)
        require(
            hand["version"] == "1.0.0"
            and hand["mode"] == "teaching"
            and hand["synthetic"]
        )
        return {
            k: e["entry"]
            for k, e in hand["evidence"].items()
            if e["state"] == "supplied"
        }

    if studio == "G1":
        entries = [extract(w)]
    else:
        require(studio == "G2")
        entries = [
            layer["evidence"]
            if layer["kind"] == "manual"
            else extract(w["sources"][layer["digest"]])
            for layer in w["scenario"]["layers"]
        ]
    out = []
    for i, entry in enumerate(entries[:8]):
        info = {}
        for key, attr, scale in [
            ("thickness", "thickness", 1e6),
            ("solid_density", "density", 1),
            ("void_fraction", "value", 1),
        ]:
            e = entry.get(key)
            if (
                e
                and e.get("origin") in ("assumed", "design")
                and e.get("verification") != "disputed"
            ):
                v = float(normalize(key, e["value"], e["unit"]).magnitude) * scale
                if v > 0 and (attr != "value" or v < 1):
                    info[attr] = v
        if info:
            out.append(
                dict(studio=studio, id=w["digest"] + ":" + str(i), index=i, values=info)
            )
    return out
