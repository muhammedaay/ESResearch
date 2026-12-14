"""One short-lived analysis per authenticated launcher. No filesystem operations."""

import csv
import hashlib
import io
import json
import re
import secrets
import threading
import time
import numpy as np
from cal_routes import ROUTES, check, exact, domain, convert, num, demo, Refusal, si
import cal_math as mathlab

TAGS = "group source batch run mat alias".split()
TTL = 900
MAX_BYTES = 40960
MAX_ROWS = 96


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def unique(items):
    check(len(dict(items)) == len(items), "Duplicate JSON key")
    return dict(items)


def reject(value):
    raise Refusal("Invalid JSON number")


def loads(text):
    return json.loads(
        text,
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=num,
        parse_int=lambda v: int(v) if len(v) < 20 else num(v),
    )


def table(text):
    check(
        type(text) is str and 0 < len(text.encode()) <= MAX_BYTES,
        "Select or paste up to 40 KiB of UTF-8",
    )
    s = text.removeprefix("\ufeff").strip()
    check(s and "\x00" not in s, "Missing table or invalid encoding")
    if s.startswith("["):
        data = loads(s)
        check(
            type(data) is list and data and all(type(a) is dict for a in data),
            "Use a JSON array of row objects",
        )
        h = list(data[0])
        check(
            all(set(a) == set(h) for a in data),
            "JSON rows must share columns. Use null for missing values.",
        )
    else:
        lines = list(csv.reader(io.StringIO(s, newline=""), strict=True))
        h = lines[0]
        check(len(h) == len(set(h)), "Duplicate CSV header")
        check(
            all(len(a) == len(h) for a in lines[1:]),
            "Inconsistent column count. Use decimal points.",
        )
        data = [dict(zip(h, a)) for a in lines[1:]]
    check(1 <= len(data) <= MAX_ROWS, "Use 1–96 rows")
    check(1 <= len(h) <= 24 and all(len(k) < 64 for k in h))
    return h, data


def mapping(r, h):
    fields = set(r["fields"]) - {r["parameter"]}
    specs = {}
    for label in h:
        if label in TAGS + ["lower_closed", "upper_closed"]:
            specs[label] = (label, None, None)
            continue
        match = re.fullmatch(r"([a-z_]+)\[([^\[\]]+)\]", label)
        check(match, "Use quantity[unit] column headings")
        k, u = match.groups()
        base = k.removeprefix("u_")
        if k in ("target", "lower", "upper", "u_target", "u_common"):
            base = r["target"]
        else:
            check(
                base in fields,
                "Unexpected predictor or ambiguous geometry. Check template.",
            )
        check(k not in specs, "Duplicate physical quantity")
        convert(base, 1, u)
        specs[k] = (label, base, u)
    check(
        fields <= specs.keys(), "Missing required predictor. Check the route template."
    )
    interval = {"lower", "upper", "lower_closed", "upper_closed"}
    if interval & specs.keys():
        check(
            interval <= specs.keys()
            and not {"target", "u_target", "u_common"} & specs.keys(),
            "Intervals require both endpoints and closure columns, without exact targets",
        )
    else:
        check("target" in specs, "Missing target column")
    return specs


def parse_row(r, raw, specs):
    d = {}
    tags = {}
    ux = {}
    obs = {}
    closure = {}
    for k, (label, base, u) in specs.items():
        v = raw[label]
        if k in TAGS:
            if v is not None and v != "":
                check(
                    type(v) is str
                    and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,39}", v),
                    "Use short opaque group tokens only",
                )
                tags[k] = v.casefold()
        elif k.endswith("_closed"):
            check(
                type(v) is bool or v in ("true", "false"),
                "Use true or false for endpoint closure",
            )
            closure[k] = v in (True, "true")
        elif k in ("lower", "upper") and v in (None, ""):
            obs[k] = None
        else:
            check(v not in (None, ""), "Required numeric value missing")
            z = convert(base, v, u)
            if k.startswith("u_"):
                check(
                    k == "u_common" or z >= 0,
                    "Standard uncertainties cannot be negative",
                )
                if k == "u_target":
                    check(z > 0, "Positive target SD required")
                    obs["u"] = z
                elif k == "u_common":
                    obs["common"] = z
                else:
                    ux[base] = z
            else:
                domain(base, z)
                check(
                    not (base == "dry_mass" and k == "dry_mass" and z == 0),
                    "Positive conditioned mass required for fitting",
                )
                if k in ("lower", "upper", "target"):
                    obs["y" if k == "target" else k] = z
                else:
                    d[k] = z
    if closure:
        a, b = obs["lower"], obs["upper"]
        check(
            (a is not None or b is not None)
            and (a is not None or not closure["lower_closed"])
            and (b is not None or not closure["upper_closed"])
            and (a is None or b is None or a < b),
            "Use ordered bounds with open missing endpoints",
        )
        obs.update(closure)
    return dict(d=d, tags=tags, ux=ux, **obs)


def preview(r, text):
    h, data = table(text)
    specs = mapping(r, h)
    rows = []
    errors = []
    for j, raw in enumerate(data):
        try:
            rows.append(parse_row(r, raw, specs))
        except (ArithmeticError, ValueError) as exc:
            errors.append(
                dict(
                    row=j + 1,
                    reason=str(exc)
                    if isinstance(exc, Refusal)
                    else "Check numeric types and scale",
                )
            )
    units = {
        k: ("Pa" if base == "pressure" else si(base))
        for k, (_, base, u) in specs.items()
        if base
    }
    return dict(
        headers=h,
        units=units,
        rows=rows,
        errors=errors,
        count=len(data),
        interval="lower" in specs,
        digest=digest(dict(route=r["id"], headers=h, rows=rows)),
    )


def identity(t):
    # Conservative exposure comparison absorbs unit-conversion roundoff.
    # Original values and the audit digest retain full precision.
    def key(v):
        return None if v is None else format(v or 0.0, ".13g")

    return digest(
        [
            {k: key(v) for k, v in t["d"].items()},
            *[key(t.get(k)) for k in ("y", "lower", "upper")],
        ]
    )


def screen(data):
    rows = data["rows"]
    reasons = []
    if not rows or data["errors"]:
        reasons.append("Correct every invalid row. No automatic exclusions.")
    groups = set()
    sources = set()
    tokens = set()
    seen = set()
    for t in rows:
        tags = t["tags"]
        if tags.get("group"):
            groups.add(tags["group"])
        if tags.get("source"):
            sources.add(tags["source"])
        labels = set(tags.values())
        if tokens & labels:
            reasons.append("Repeated group, source, alias or shared ancestry")
        tokens.update(labels)
        key = identity(t)
        if key in seen:
            reasons.append("Duplicate physical observation")
        seen.add(key)
        if any(t["ux"].values()):
            reasons.append(
                "Predictor uncertainty present. EIV deferred. Propagation assumes zero cross covariance."
            )
    if len(groups) != len(rows) or len(sources) != len(rows):
        reasons.append(
            "Supply distinct group and source tokens for independent assessment"
        )
    return dict(
        groups=len(groups), sources=len(sources), reasons=list(dict.fromkeys(reasons))
    )


def freeze(r, data, q):
    check(not data["errors"] and data["rows"], "Fix every row before freezing")
    check(
        not data["interval"],
        "Intervals support compatibility assessment only. No midpoint fit.",
    )
    exact(q, "method bounds baseline covariance basis independent errors scope")
    check(q["scope"] in ("synthetic", "external"))
    check(
        q["basis"] is True,
        "Confirm the model-specific basis. Wrong conventions cannot be fitted.",
    )
    check(
        q["independent"] is True,
        "Circular, target-derived or unconfirmed data cannot be fitted",
    )
    check(type(q["errors"]) is bool)
    for key in ("low", "high"):
        if q["bounds"].get(key) is not None:
            q["bounds"][key] = num(q["bounds"][key])
    if q["baseline"] is not None:
        q["baseline"] = num(q["baseline"])
    rows = data["rows"]
    reasons = screen(data)["reasons"]
    if len(rows) == 1:
        reasons.append("Single observation · algebra only")
    elif sum(mathlab.coordinate(r, t["d"]) != 0 for t in rows) < 2:
        reasons.append("At most one informative row. Algebra only.")
    if not q["errors"]:
        reasons.append(
            "Confirm uncertainty and dependence assumptions before inference"
        )
    if q["method"] == "OLS" and any(v.get("u") != rows[0].get("u") for v in rows):
        reasons.append("Unequal SDs ignored under OLS. Consider WLS.")
    mathlab.limits(r, rows, q["bounds"])
    mathlab.whitening(rows, q)
    if q["baseline"] is not None:
        domain(r["parameter"], num(q["baseline"]))
        for t in rows:
            mathlab.predict(r, t["d"], num(q["baseline"]))
    return dict(
        **q,
        infer=not reasons,
        reasons=reasons,
        training=data["digest"],
        route=r["id"],
        version=r["version"],
        metrics="bias, MAE, RMSE · prediction minus observation · exact targets only",
        preprocessing="SI conversion only · no exclusions",
        estimator="scalar-linear/1.0",
    )


def public_fit(f):
    return {k: v for k, v in f.items() if k != "records"}


class Session:
    def __init__(self, ttl=TTL):
        self.lock = threading.RLock()
        self.worker = threading.Lock()
        self.salt = secrets.token_bytes(32)
        self.seen = set()
        self.timer = None
        self.ttl = ttl
        self.token = None
        self.state = {}
        self.ended = False
        self.generation = 0

    def clear(self, token=None, end=False):
        with self.lock:
            if token is not None and token != self.token:
                return
            self.generation += 1
            if self.timer:
                self.timer.cancel()
            self.timer = None
            self.state = {}
            self.token = None
            if end:
                self.seen.clear()
                self.ended = True

    def renew(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(self.ttl, self.clear, args=[self.token])
        self.timer.daemon = True
        self.timer.start()

    def fingerprints(self, data):
        return {
            hashlib.sha256(self.salt + s.encode()).digest()
            for t in data["rows"]
            for s in ["row:" + identity(t), *["token:" + v for v in t["tags"].values()]]
        }

    def reserve(self, data, hold=False):
        keys = self.fingerprints(data)
        with self.lock:
            check(len(self.seen) + len(keys) <= 32768, "Session audit limit reached")
            conflict = bool(self.seen & keys)
            self.seen.update(keys)
            check(
                not hold or not conflict,
                "Prior exposure, overlapping group, source, alias or row. Use a fresh holdout.",
            )

    def run(self, q):
        action = q.get("action")
        if action == "catalog":
            exact(q, "action")
            return dict(
                routes=[dict(**r, training=demo(r)) for r in ROUTES.values()],
                ttl=self.ttl,
            )
        with self.lock:
            check(not self.ended, "Session closed")
            if action == "start":
                exact(q, "action route")
                check(q["route"] in ROUTES)
                self.clear()
                self.token = secrets.token_hex(16)
                self.state = dict(route=q["route"], stage="new")
                self.renew()
                return dict(token=self.token)
            exact(q, "action token payload")
            check(
                self.token and q["token"] == self.token,
                "Expired or cancelled. Start a new analysis.",
            )
            if action == "cancel":
                self.clear()
                return dict(cancelled=True)
            self.generation += 1
            generation = self.generation
            self.renew()
            state = self.state.copy()
        end = time.monotonic() + 25

        def tick():
            check(
                self.generation == generation and time.monotonic() < end,
                "Analysis superseded, cancelled or timed out",
            )

        with self.worker, np.errstate(over="raise", invalid="raise", divide="raise"):
            tick()
            result = self.operation(state, action, q["payload"], tick)
            with self.lock:
                tick()
                if isinstance(result, dict):
                    canonical(result)
                self.state = state
                return result

    def operation(self, s, action, q, tick):
        r = ROUTES[s["route"]]
        if action == "explore":
            return mathlab.explore(r, q, tick)
        if action == "preview":
            exact(q, "text")
            check(
                s["stage"] in ("new", "preview"),
                "Plan frozen. Clear to change training.",
            )
            data = preview(r, q["text"])
            self.reserve(data)
            s.update(stage="preview", training=data)
            return {**data, **screen(data)}
        if action == "freeze":
            check(s["stage"] == "preview", "Preview training first")
            plan = freeze(r, s["training"], q)
            s.update(stage="frozen", plan=plan, planDigest=digest(plan))
            return dict(plan=plan, digest=s["planDigest"])
        if action == "fit":
            exact(q, "")
            check(
                s["stage"] == "frozen" and digest(s["plan"]) == s["planDigest"],
                "Freeze one plan before fitting",
            )
            f = mathlab.fit(r, s["training"]["rows"], s["plan"], tick)
            s.update(stage="fitted" if "estimate" in f else "blocked", fit=f)
            return public_fit(f)
        from cal_export import deliver, reuse

        if action == "reuse":
            return reuse(r, q)
        check(
            s["stage"] in ("fitted", "assessed"),
            "Fit training before holdout or export",
        )
        check(digest(s["plan"]) == s["planDigest"], "Plan drift")
        if action == "export":
            return deliver(r, s, q)
        check(
            s["stage"] == "fitted" and s["plan"]["infer"],
            "Independent assessment blocked. Check fit eligibility or use a fresh plan.",
        )
        if action == "example":
            exact(q, "")
            check(s["plan"]["scope"] == "synthetic", "Demo requires synthetic scope")
            return dict(text=demo(r, True))
        if action == "assess":
            exact(q, "text independent")
            check(
                q["independent"] is True,
                "Confirm withheld, independent data on the same physical basis",
            )
            data = preview(r, q["text"])
            check(
                not data["errors"], "Invalid holdout. Check units, blanks and domains."
            )
            self.reserve(data, True)
            check(
                not screen(data)["reasons"],
                "Holdout requires distinct groups and sources, independent rows and fixed predictors.",
            )
            result, records = assess(r, s, data, tick)
            s.update(
                stage="assessed", holdout=data, assessment=result, holdRecords=records
            )
            return result
        raise Refusal("Unknown operation or unavailable analysis stage")


def compatible(y, t):
    a, b = t["lower"], t["upper"]
    return (a is None or y > a or y == a and t["lower_closed"]) and (
        b is None or y < b or y == b and t["upper_closed"]
    )


def metrics(z):
    a = np.array(z)
    return dict(
        bias=float(a.mean()),
        mae=float(abs(a).mean()),
        rmse=float(np.sqrt(np.mean(a * a))),
    )


def assess(r, s, data, tick):
    info = screen(data)
    rows = data["rows"]
    exact_data = not data["interval"]
    p = s["fit"]["estimate"]
    base = s["plan"]["baseline"]
    details = []
    records = []
    for row in rows:
        tick()
        y, rec = mathlab.predict(r, row["d"], p)
        entry = dict(fitted=rec)
        item = dict(**row, prediction=y)
        if exact_data:
            item["residual"] = num(y - row["y"])
        else:
            item["compatible"] = compatible(y, row)
        if base is not None:
            z, entry["baseline"] = mathlab.predict(r, row["d"], num(base))
            item["baseline"] = z
            if exact_data:
                item["baseResidual"] = num(z - row["y"])
            else:
                item["baseCompatible"] = compatible(z, row)
        records.append(entry)
        details.append(item)

    def scores(baseline):
        if exact_data:
            return metrics(
                [d["baseResidual" if baseline else "residual"] for d in details]
            )
        return dict(
            compatible=sum(
                d["baseCompatible" if baseline else "compatible"] for d in details
            )
        )

    return dict(
        digest=data["digest"],
        groups=info["groups"],
        rows=len(rows),
        interval=data["interval"],
        metrics=scores(False),
        baseline=scores(True) if base is not None else None,
        details=details,
        headers=data["headers"],
    ), records
