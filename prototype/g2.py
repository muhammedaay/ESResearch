"""G2 1.0.0. Synthetic layer snapshots and scoped cases. No composite inference."""

import os
import re
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import explore
import g1
import g1store
import history
import service
from esresearch.adapters.records import encode, decode, sha
from esresearch.domain.contract import check, SCHEMA
from registry import PAGES

VERSION = "1.0.0"
MODELS = ("M11.entry", "M11.head", "M11.ramp", "M13.delta")
MODES = ("teaching", "research")
MANUAL = (
    "material",
    "thickness",
    "area",
    "dry_mass",
    "conditioned",
    "solid_density",
    "void_fraction",
    "support_id",
    "sem_diameter",
    "orientation",
)
CONTEXT = (
    "dose",
    "aperture",
    "edge_seal",
    "gravity_direction",
    "receiving_face",
    "protocol",
)
HEX = r"[a-f0-9]{64}"
CASE = r"C-[a-z0-9]{1,16}"


def exact(obj, keys):
    check(
        type(obj) is dict and set(obj) == set(keys.split()), "Check fields in G2 object"
    )


def pattern(x, regex):
    return isinstance(x, str) and re.fullmatch(regex, x) is not None


def source_root(origin):
    check(origin in ("local", "prior"), "Select a G1 library")
    if origin == "prior":
        check(bool(os.environ.get("ES_G1_SOURCE")), "No prior library configured")
        root = Path(os.environ["ES_G1_SOURCE"])
    else:
        root = explore.home() / "Workflows"
    check(
        root.is_absolute()
        and ".." not in root.parts
        and all(history.safe(p) for p in (root, *root.parents)),
        "Unsafe G1 library",
    )
    return root


def ingest(origin, uid):
    check(pattern(uid, history.ID), "Invalid G1 UUID")
    w, _ = g1store.read_stage(source_root(origin) / uid, uid)
    return freeze(w)


def freeze(w):
    """Preserve the full canonical workflow. Regenerate handoff from verified evidence."""
    g1store.validate(w)
    check(len(encode(w)) <= g1store.ROOT["workflow.json"], "Oversize source")
    for r in w["records"].values():
        check(
            service.record(encode(r["input"]))["science_sha256"] == r["science_sha256"],
            "Incompatible G1 science",
        )
    return decode(encode(w))


def catalog(origin, mode):
    root = source_root(origin)
    if not root.exists():
        return []
    rows = []
    paths = sorted(
        (p for p in root.iterdir() if pattern(p.name, history.ID)),
        key=lambda p: p.lstat().st_mtime_ns,
        reverse=True,
    )
    for p in paths[:100]:
        try:
            w, _ = g1store.read_stage(p, p.name)
            d = w["scenario"]
            if d["mode"] == mode:
                rows.append(
                    dict(
                        uid=p.name,
                        digest=w["digest"],
                        mat=d["mat"],
                        created=w["created"],
                        material=d["context"].get("material", {}).get("value"),
                    )
                )
        except Exception:
            rows.append(dict(uid=p.name, corrupt=True))
    return rows


def example(material, mode):
    """Two separately specified synthetic deposition scenarios, with no shared evidence IDs."""
    check(mode in MODES and material in ("PET", "PS"), "Invalid example")
    tag = "SYN-" + material

    def fact(k, v):
        return dict(
            value=v, source=tag + "-" + k, origin="assumed", verification="provisional"
        )

    if material == "PET":
        values = dict(
            feed_flow=1.1,
            feed_concentration=85,
            feed_time=1,
            capture=52,
            dry_gross=254,
            tare=201,
            dry_mass=53,
            area=0.01,
            solid_density=1360,
            thickness=27,
            void_fraction=84,
        )
    else:
        values = dict(
            feed_flow=0.7,
            feed_concentration=120,
            feed_time=1.25,
            capture=44,
            dry_gross=228,
            tare=182,
            dry_mass=46,
            area=0.01,
            solid_density=1040,
            thickness=32,
            void_fraction=87,
        )
    units = "mL/h kg/m^3 h % mg mg mg m^2 kg/m^3 um %".split()
    from registry import descriptor

    inputs = {}
    for (k, v), unit in zip(values.items(), units, strict=True):
        spec = descriptor(k)
        inputs[k] = dict(
            **fact(k, v),
            unit=unit,
            kind=spec["kind"],
            basis=spec["basis"],
            original=f"{v} {unit}",
        )
    for k in ("conditioned", "mat_present"):
        inputs[k] = fact(k, True)
    d = dict(
        version=g1.VERSION,
        mode=mode,
        synthetic=True,
        revision=1,
        inputs=inputs,
        context=dict(
            material=fact("material", material),
            support_id=fact("support", tag + "-carrier"),
        ),
        **{k: tag + "-" + k for k in g1.IDS},
    )
    return freeze(g1.evaluate(d))


def mat_info(w):
    h = g1store.handoff(w)
    return dict(digest=w["digest"], handoff=h, sha256=sha(encode(h, True)))


def material(layer, sources):
    if layer["kind"] == "manual":
        e = layer["evidence"]["material"]
    else:
        e = sources[layer["digest"]]["scenario"]["context"].get("material", {})
    return (
        str(e.get("value") or "Unknown")
        if e.get("verification") != "disputed"
        else "Disputed"
    )


def stack(d, sources):
    g1.bounded(d)
    check(len(encode(d)) <= 64000, "G2 scenario exceeds 64 kB")
    exact(d, "version synthetic mode id revision layers cases")
    check(
        d["synthetic"] is True and d["version"] == VERSION and d["mode"] in MODES,
        "G2 synthetic scenarios only",
    )
    check(
        type(d["revision"]) is int
        and 1 <= d["revision"] <= 10**9
        and pattern(d["id"], g1.ID),
        "Invalid scenario ID or revision",
    )
    check(
        type(d["layers"]) is list and 1 <= len(d["layers"]) <= 8,
        "Select one to eight layers",
    )
    frozen = {}
    mats = set()
    for layer in d["layers"]:
        manual = layer.get("kind") == "manual"
        exact(layer, "kind mat label up " + ("evidence" if manual else "digest"))
        mat = layer["mat"]
        check(
            pattern(mat, g1.ID) and mat not in mats and mat != d["id"],
            "Supply distinct SYN- mat IDs",
        )
        mats.add(mat)
        check(
            layer["up"] in ("A", "B")
            and isinstance(layer["label"], str)
            and layer["label"].strip()
            and len(layer["label"]) <= 40,
            "Check layer label or face",
        )
        if manual:
            fields = layer["evidence"]
            check(
                isinstance(fields, dict)
                and "material" in fields
                and set(fields) <= set(MANUAL),
                "Supply manual layer material",
            )
            for k, e in fields.items():
                g1.convert(k, e, k in g1.CONTEXT)
        else:
            key = layer["digest"]
            check(
                layer["kind"] == "g1" and pattern(key, HEX) and key in sources,
                "Select the complete G1 source again",
            )
            w = sources[key]
            check(
                w["digest"] == key
                and w["scenario"]["mat"] == mat
                and w["scenario"]["mode"] == d["mode"],
                "Incompatible source identity or mode",
            )
            frozen[key] = w
    check(type(d["cases"]) is list and len(d["cases"]) <= 12, "Use up to twelve cases")
    ids = set()
    for c in d["cases"]:
        exact(c, "id model target face condition inputs parent context")
        check(
            pattern(c["id"], CASE) and c["id"] not in ids,
            "Each case needs a distinct case ID",
        )
        ids.add(c["id"])
        m = c["model"]
        check(
            m in MODELS
            and isinstance(c["inputs"], dict)
            and set(c["inputs"]) <= PAGES[m]["fields"].keys(),
            "Unexpected case role",
        )
        check(
            isinstance(c["condition"], str) and 0 < len(c["condition"].strip()) <= 60,
            "Name the test condition",
        )
        check(
            (c["target"] == "stack" and c["face"] in ("top", "bottom", "both"))
            or (c["target"] in mats and c["face"] in ("A", "B")),
            "Choose a current layer and face",
        )
        check(
            type(c["context"]) is dict and set(c["context"]) <= set(CONTEXT),
            "Check protocol fields",
        )
        for e in c["context"].values():
            g1.convert("rule", e)
        if m == "M13.delta":
            check(c["target"] == "stack" and c["face"] == "both", "Use paired faces")
            parent = c["parent"]
            if parent:
                check(
                    pattern(parent, g1.ID) and parent not in mats | {d["id"]},
                    "Use a distinct fabricated SYN- mat ID",
                )
            else:
                check(
                    parent == "" and not c["inputs"] and not c["context"],
                    "Declare a synthetic fabricated mat before entering tests",
                )
        else:
            check(
                c["parent"] == "" and not c["context"] and c["face"] != "both",
                "Select one pressure face",
            )
    return deepcopy(frozen)


def blank(mode="teaching"):
    return dict(
        version=VERSION,
        synthetic=True,
        mode=mode,
        id="SYN-stack-" + uuid4().hex[:10],
        revision=1,
        layers=[],
        cases=[],
    )


def layer_for(w):
    mat = w["scenario"]["mat"]
    return dict(kind="g1", mat=mat, label=mat[:40], up="A", digest=w["digest"])


def case(m):
    return dict(
        id="C-" + uuid4().hex[:10],
        model=m,
        condition=PAGES[m]["title"],
        target="stack",
        face="both" if m == "M13.delta" else "top",
        inputs={},
        context={},
        parent="",
    )


def example_cases():
    cases = []
    for m in MODELS:
        c = case(m)
        page = PAGES[m]
        c["inputs"] = {
            k: deepcopy(v) for k, v in page["initial"].items() if k in page["fields"]
        }
        if m == "M13.delta":
            c["parent"] = "SYN-M"
            c["context"] = {
                k: dict(
                    value=v,
                    origin="assumed",
                    verification="provisional",
                    source="SYN-pair-" + k,
                )
                for k, v in zip(
                    CONTEXT,
                    ["5 uL", "6 mm", "SYN-sealed", "down", "opposite side", "SYN-P1"],
                    strict=True,
                )
            }
        cases.append(c)
    return cases


def request_for(d, c, sources):
    """Check only application associations here. The core decides physical eligibility."""
    m = c["model"]
    inputs = {}
    for k, item in c["inputs"].items():
        try:
            inputs[k] = g1.convert(k, item)
        except (ValueError, TypeError, KeyError, ArithmeticError) as e:
            raise ValueError(f"{c['condition']} · {k} · {str(e)[:120]}") from e
    if m == "M13.delta":
        names = [material(l, sources).upper() for l in d["layers"]]
        families = [{"RPET": "PET", "RPS": "PS"}.get(x, x) for x in names]
        if set(families) != {"PET", "PS"} or families[0] == families[-1]:
            return (
                None,
                "Named PS-up / PET-up contrast needs PET and PS layers with opposite exposed materials.",
            )
        if not c["parent"]:
            return (
                None,
                "Declare a separate synthetic fabricated mat and enter fresh sibling observations.",
            )
        ids = [inputs.get(k, {}).get("value") for k in ("ps_mat", "pet_mat")]
        if ids[0] == ids[1] and ids[0] is not None and ids[0] != c["parent"]:
            return None, "Coupon parent differs from the declared fabricated mat."
    return dict(
        schema_version=SCHEMA,
        id=d["id"] + "-r" + str(d["revision"]) + "-" + c["id"],
        mode=d["mode"],
        synthetic=True,
        requests=[m],
        inputs=inputs,
    ), None


def evaluate(d, sources):
    from datetime import datetime, UTC

    frozen = stack(d, sources)
    records = {}
    blocked = {}
    for c in d["cases"]:
        doc, why = request_for(d, c, frozen)
        if why:
            blocked[c["id"]] = why
        else:
            records[c["id"]] = service.record(encode(doc))
    w = dict(
        version=VERSION,
        uid=str(uuid4()),
        created=datetime.now(UTC).isoformat(),
        scenario=deepcopy(d),
        records=records,
        blocked=blocked,
        sources=frozen,
    )
    return dict(**w, digest=sha(encode(w)))


def view(w):
    axes = {}
    for k, r in w["records"].items():
        m = r["input"]["requests"][0]
        if r["calculation"]["outputs"][m]["availability"] == "available":
            axes[k] = {
                key: a
                for key, a in explore.axes(m, r["input"]["inputs"]).items()
                if -1e30 <= a["low"] < a["high"] <= 1e30
            }
    return {
        **w,
        "sources": {k: mat_info(v) for k, v in w["sources"].items()},
        "axes": axes,
    }
