"""Narrow scenario boundary. No client-supplied evidence enters new records."""

from uuid import uuid4
from copy import deepcopy

import g1
import g2
import service
from registry import descriptor, PAGES
from esresearch.domain.contract import check

HIDDEN = set(
    "validation_target void_validation_target ref_id test_id support_id ps_mat pet_mat ps_coupon pet_coupon".split()
)


def uid():
    return "SYN-" + uuid4().hex[:20]


def plain(entries):
    return {
        k: dict(
            value=e["value"],
            **(
                {
                    "unit": e["unit"]
                    .replace("µ", "u")
                    .replace("²", "^2")
                    .replace("³", "^3")
                }
                if "unit" in e
                else {}
            ),
        )
        for k, e in entries.items()
        if k not in HIDDEN and e.get("value") is not None
    }


def example():
    d = {k: plain(v) for k, v in g1.sample().items()}
    i, c = d["inputs"], d["context"]
    c["component_volume.solvent"] = i.pop("charged_volume")
    c["component_role.solvent"] = dict(value="Solvent")
    for key in ("complete_inventory", "closed_charge"):
        i.pop(key)
    for k in ("flow", "current", "tension"):
        c["jet_" + k] = i["ref_" + k]
    i["rule"] = dict(value="Clear solution")
    return d


def catalog(c):
    return {
        **c,
        "pages": {m: {**p, "initial": plain(p["initial"])} for m, p in PAGES.items()},
    }


def fact(value):
    return dict(value=value, origin="assumed", verification="provisional", source=uid())


def fields(raw, context=False):
    check(isinstance(raw, dict), "Expected physical fields")
    out = {}
    for k, e in raw.items():
        check(
            k not in HIDDEN
            and type(e) == dict
            and set(e) in ({"value"}, {"value", "unit"}),
            "Enter values and units only",
        )
        v = e["value"]
        role = g1.context_key(k)
        if context:
            check(role or k in g2.CONTEXT, "Unknown context")
            units = g1.CONTEXT.get(role, "").split()
            spec = dict(kind="context", basis=role)
        else:
            try:
                spec = descriptor(k)
            except (ValueError, KeyError):
                raise ValueError("Unknown quantity") from None
            units = spec.get("units")
        check(bool(units) == ("unit" in e), f"Check unit for {k}")
        if units:
            check(e["unit"] in units, f"Check unit for {k}")
        if v is None or v == "" or v == []:
            continue
        a = fact(v)
        if units:
            check(type(v) in (int, float, str), "Use a number")
            a.update(
                kind=spec["kind"],
                basis=spec["basis"],
                unit=e["unit"],
                original=f"{v} {e['unit']}",
                value=service.numeric(v),
            )
        elif k in ("checks", "mixing"):
            keys = {"at", "outcome"} if k == "checks" else {"start", "stop"}
            check(
                type(v) == list
                and all(
                    type(r) == dict
                    and set(r) == keys
                    and all(type(x) == str for x in r.values())
                    for r in v
                ),
                "Check time rows",
            )
        else:
            check(type(v) in (bool, str), "Check scenario choice")
        out[k] = a
    return out


def pair(i, parent):
    if parent and i.get("fresh_siblings", {}).get("value") is True:
        for name in ("ps", "pet"):
            i[name + "_mat"] = fact(parent)
            i[name + "_coupon"] = fact(uid())


def model(m, raw):
    i = fields(raw)
    if m == "M13.delta":
        pair(i, uid())
    return service.apply(m, "teaching", i, scenario_id=uid())


def process(raw):
    g1.envelope(raw)
    check(raw["mode"] == "teaching", "Scenario only")
    d = {
        **raw,
        "inputs": fields(raw["inputs"]),
        "context": fields(raw["context"], True),
    }
    if any(k.startswith(("ref_", "test_")) for k in d["inputs"]):
        d["context"].update(ref_id=fact(uid()), test_id=fact(uid()))
    coordinate(d)
    return d


def examples():
    cases = g2.example_cases()
    for c in cases:
        for k in ("inputs", "context"):
            c[k] = plain(c[k])
        if c["parent"]:
            c["parent"] = uid()
    for c in cases:
        if "datum" in c["inputs"]:
            c["inputs"]["datum"] = dict(value="Liquid surface reference")
    return cases


def design(raw):
    d = deepcopy(raw)
    check(
        type(d) == dict
        and d.get("mode") == "teaching"
        and type(d.get("layers")) == list
        and type(d.get("cases")) == list,
        "Check scenario",
    )
    for l in d["layers"]:
        check(type(l) == dict, "Check layer")
        if l.get("kind") == "manual":
            e = l.get("evidence")
            check(type(e) == dict and set(e) <= set(g2.MANUAL), "Check layer values")
            l["evidence"] = {
                k: v
                for name in e
                for k, v in fields({name: e[name]}, name in g1.CONTEXT).items()
            }
    for c in d["cases"]:
        check(type(c) == dict and "inputs" in c and "context" in c, "Check analysis")
        c["inputs"] = fields(c["inputs"])
        c["context"] = fields(c["context"], True)
        if c.get("model") == "M13.delta":
            pair(c["inputs"], c.get("parent"))
    return d


# Only dimensional preparation here. All model requests stay in g1.evaluate.
def generated(group, k, v, method, parents, unit=None, context=False):
    check(k not in group, f"Choose a single route for {k}")
    a = fact(v)
    if unit:
        a = fields({k: dict(value=v, unit=unit)}, context)[k]
    a.update(
        origin="derived",
        method="Scenario." + method,
        ancestors=list(dict.fromkeys(e["source"] for e in parents)),
    )
    group[k] = a
    return a


def rows(d):
    i, c = d["inputs"], d["context"]
    names = sorted(
        {
            k.split(".")[1]
            for k in (*i, *c)
            if k.startswith(("component.", "component_"))
        }
    )
    check(len(names) <= 40, "Use up to 40 components")
    for n in names:
        role = c.get("component_role." + n, {}).get("value")
        check(
            role in ("Solvent", "Additive"),
            "Choose solvent or additive for each component",
        )
        yield (
            n,
            role,
            i.get("component." + n),
            c.get("component_volume." + n),
            c.get("component_density." + n),
        )


def amount(e):
    from math import isfinite

    if e is None:
        return None
    scale = {
        "mg": 0.001,
        "g": 1,
        "kg": 1000,
        "ug": 1e-6,
        "mL": 1,
        "L": 1000,
        "uL": 0.001,
        "g/mL": 1,
        "kg/m^3": 0.001,
    }
    x = e["value"] * scale[e["unit"]]
    check(
        isfinite(x) and x > 0,
        "Component amounts and density must be positive and finite",
    )
    return x


def balance(d):
    i, c = d["inputs"], d["context"]
    parts = list(rows(d))
    masses = [i.get("polymer_mass")] + [r[2] for r in parts]
    volumes = [r[3] for r in parts if r[1] == "Solvent"]
    return dict(
        mass=sum(amount(e) for e in masses if e and e["value"] > 0),
        # A separate charge total implies a solvent. Additives cannot close that inventory.
        complete=bool(parts)
        and ("charged_volume" not in i or bool(volumes))
        and all(e and e["value"] > 0 for e in masses),
        solvent=sum(amount(e) for e in volumes if e),
        missing=sum(1 for e in volumes if not e),
        rows=[
            dict(
                label=c.get("component_label." + n, {}).get("value", role),
                role=role,
                mass=m,
                volume=v,
            )
            for n, role, m, v, rho in parts
        ],
    )


def coordinate(d):
    import math

    i, c = d["inputs"], d["context"]
    check(
        not {"complete_inventory", "closed_charge"}.intersection(i),
        "Starting charge assumptions are generated",
    )
    for k, e in c.items():
        if k in ("continuous_mix", "feed_from_setting", "continuous_feed"):
            check(e["value"] == "Yes", "Check scenario assumption")
        if "unit" in e:
            x = e["value"]
            check(
                math.isfinite(x) and (x >= 0 or e["unit"] == "°C" and x >= -273.15),
                f"Check {k}",
            )
            if k == "humidity":
                check(x <= 100, "Humidity must be between 0 and 100%")
    for n, role, m, v, r in rows(d):
        mass, vol, rho = map(amount, (m, v, r))
        basis = [c["component_temp." + n]] if "component_temp." + n in c else []
        if rho and vol and mass:
            check(
                math.isclose(vol * rho, mass, rel_tol=1e-8),
                "Inconsistent mass, volume and density. Check m = ρV.",
            )
        elif rho and vol:
            generated(
                i,
                "component." + n,
                vol * rho,
                "mass-density-times-volume",
                [v, r, *basis],
                "g",
            )
        elif rho and mass:
            generated(
                c,
                "component_volume." + n,
                mass / rho,
                "volume-mass-over-density",
                [m, r, *basis],
                "mL",
                True,
            )
    b = balance(d)
    volumes = [r[3] for r in rows(d) if r[1] == "Solvent" and r[3]]
    if volumes:
        check(
            "charged_volume" not in i,
            "Choose solvent rows or one total solvent charge, never both.",
        )
        if not b["missing"]:
            generated(
                i, "charged_volume", b["solvent"], "sum-solvent-volumes", volumes, "mL"
            )
    if b["complete"]:
        parents = [i["polymer_mass"]] + [r[2] for r in rows(d)]
        for k in ("complete_inventory", "closed_charge"):
            generated(i, k, True, "nominal-listed-charge-no-loss", parents)
    for choice, src, dst in [
        ("feed_from_setting", "pump_setting", "feed_flow"),
        ("continuous_feed", "spinning_duration", "feed_time"),
    ]:
        if choice in c and src in c:
            generated(
                i, dst, c[src]["value"], choice, [c[src], c[choice]], c[src]["unit"]
            )
    if "continuous_mix" in c and "mix_duration" in c:
        t = c["mix_duration"]
        check(t["value"] > 0, "Enter a positive active mixing duration")
        parents = [c["continuous_mix"], t]
        a = generated(
            i, "elapsed.begin", 0, "continuous-from-contact", parents, t["unit"]
        )
        z = generated(
            i, "elapsed.end", t["value"], "continuous-from-contact", parents, t["unit"]
        )
        generated(
            i,
            "mixing",
            [dict(start="elapsed.begin", stop="elapsed.end")],
            "continuous-interval",
            [a, z],
        )
        generated(i, "mixing_complete", True, "continuous-interval", parents)
