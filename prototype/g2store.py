"""Immutable local G2 archive. File names derive only from the validated case grammar."""

import os
import shutil
from datetime import datetime
from esresearch.adapters.records import encode, decode, sha, markdown, make_record
from esresearch.workflows.evaluate import compare
from history import safe, check, ID, FILES, read_files
import explore
import g1store
import g2


def folder(*, create=True):
    home = explore.home()
    check(
        home.is_absolute()
        and ".." not in home.parts
        and all(safe(p) for p in (home, *home.parents))
    )
    return explore.folder("Designs", create=create)


def path_for(uid):
    check(g2.pattern(uid, ID))
    return folder() / uid


def validate(w):
    g2.exact(w, "uid version created digest scenario records sources blocked")
    check(g2.pattern(w["uid"], ID) and w["version"] == g2.VERSION)
    check(datetime.fromisoformat(w["created"]).utcoffset() is not None)
    check(sha(encode({k: v for k, v in w.items() if k != "digest"})) == w["digest"])
    d = w["scenario"]
    check(g2.stack(d, w["sources"]) == w["sources"])
    for src in w["sources"].values():
        g1store.validate(src)
    seen = set()
    denied = {}
    valid = set()
    for c in d["cases"]:
        k, m = c["id"], c["model"]
        doc, reason = g2.request_for(d, c, w["sources"])
        if reason:
            denied[k] = reason
            continue
        valid.add(k)
        r = w["records"][k]
        check(
            r["schema_version"] == g2.SCHEMA
            and r["input_sha256"] == r["raw_sha256"] == sha(encode(doc))
            and encode(r["input"]) == encode(doc)
        )
        check(g2.pattern(r["run_id"], ID) and r["run_id"] not in seen)
        seen.add(r["run_id"])
        check(
            r["record_sha256"]
            == sha(encode({key: v for key, v in r.items() if key != "record_sha256"}))
        )
        check(
            r["science_sha256"]
            == sha(
                encode(
                    {key: r[key] for key in ("input", "calculation", "schema_version")}
                )
            )
        )
        calc = r["calculation"]
        check(
            calc["synthetic"] is True
            and calc["mode"] == d["mode"]
            and list(calc["outputs"]) == [m]
            and calc["outputs"][m]["model"]["id"] == m
        )
    check(denied == w["blocked"] and valid == set(w["records"]))


def citations():
    bib = g1store.BIB
    links = [
        v
        for v in bib["links"]
        if v["model_id"] in g2.MODELS or v["model_id"].startswith(("M07.", "M08."))
    ]
    return dict(
        schema=bib["schema"],
        links=links,
        sources={
            row["source_id"]: row
            for row in bib["sources"]
            if any(v["source_id"] == row["source_id"] for v in links)
        },
    )


def bound(o):
    v = o["value"]
    if v is None:
        return o["reason"]
    if not isinstance(v, dict):
        return str(v) + " " + o["unit"]
    a, b = v["lower"], v["upper"]
    if a is None:
        return ("≤ " if v["upper_inclusive"] else "< ") + str(b) + " " + o["unit"]
    if b is None:
        return ("≥ " if v["lower_inclusive"] else "> ") + str(a) + " " + o["unit"]
    return (
        ("[" if v["lower_inclusive"] else "(")
        + str(a)
        + ", "
        + str(b)
        + ("]" if v["upper_inclusive"] else ")")
        + " "
        + o["unit"]
    )


def summary(w, bib):
    d = w["scenario"]
    lines = [
        "# G2 · Membrane Design Studio",
        "",
        f"Synthetic {d['mode']} · {d['id']} · r{d['revision']} · {w['created']}",
        "",
        w["uid"] + " · " + w["digest"],
        "",
        "Conceptual planar arrangement. No evidence of bonding, composite performance, independent validation or calibration. Signed pressures and event bounds describe separate cases.",
        "",
        "## Layers from exposed face",
        "",
    ]

    def block(v):
        return "\n".join("    " + t for t in encode(v, True).decode().splitlines())

    for l in d["layers"]:
        lines.append(
            f"- {l['mat']} · face {l['up']} up · "
            + l.get("digest", "manual synthetic evidence")
        )
    lines += [
        "",
        "## Applied outcomes",
        "",
        "| Case | Model | Result | Availability | Evidence | Support | Calibration |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in d["cases"]:
        k, m = c["id"], c["model"]
        if k in w["blocked"]:
            lines.append(
                f"| {k} | {m} | " + w["blocked"][k] + " | G2 blocked | — | — | — |"
            )
        else:
            o = w["records"][k]["calculation"]["outputs"][m]
            lines.append(
                "| "
                + " | ".join(
                    [
                        k,
                        m,
                        bound(o),
                        o["availability"],
                        o["evidence_class"],
                        o["support"],
                        o["calibration"],
                    ]
                )
                + " |"
            )
    for c in d["cases"]:
        k, m = c["id"], c["model"]
        lines += ["", f"## {k} · {m}", "", block(c), ""]
        if k in w["records"]:
            r = w["records"][k]
            lines += [
                markdown(r).split("## " + m, 1)[1].lstrip(" ·"),
                "",
                "Science SHA-256 · " + r["science_sha256"],
                "",
            ]
        else:
            lines.append(w["blocked"][k])
        for link in bib["links"]:
            if link["model_id"] == m:
                src = bib["sources"][link["source_id"]]
                lines.append(
                    "- "
                    + link["role"]
                    + " · "
                    + link["equation_status"]
                    + " · "
                    + src.get("citation", src["title"])
                )
    lines += [
        "",
        "## Source evidence · supplied entries retain their original qualifications",
        "",
    ]
    for l in d["layers"]:
        lines += [block(l)]
        if l["kind"] == "g1":
            lines += [block(g1store.handoff(w["sources"][l["digest"]]))]
    return ("\n".join(lines) + "\n").encode()


def files(w):
    validate(w)
    w = decode(encode(w))
    bib = citations()
    data = {
        "design.json": encode(w),
        "scenario.json": encode(w["scenario"], True),
        "citations.json": encode(bib, True),
        "report.md": summary(w, bib),
    }
    for i, l in enumerate(w["scenario"]["layers"], 1):
        data[f"layer-{i}.json"] = encode(
            g2.mat_info(w["sources"][l["digest"]])
            if l["kind"] == "g1"
            else dict(version=g2.VERSION, manual=l),
            True,
        )
    for k, r in w["records"].items():
        for name, b in {
            "input.json": encode(r["input"]),
            "result.json": encode(r, True) + b"\n",
            "report.md": markdown(r).encode(),
        }.items():
            check(len(b) <= FILES[name])
            data[k + "/" + name] = b
    manifest = dict(
        uid=w["uid"],
        version=w["version"],
        digest=w["digest"],
        records={k: g1store.identity(r) for k, r in w["records"].items()},
        blocked=w["blocked"],
        files={k: sha(v) for k, v in data.items()},
    )
    data["manifest.json"] = encode(manifest, True)
    check(
        len(data["design.json"]) <= 40 << 20
        and sum(map(len, data.values())) <= 64 << 20
    )
    return data


def read_stage(path, uid):
    check(safe(path) and path.is_dir())
    parent = path.stat()
    root = path / "design.json"
    check(safe(root) and root.is_file())
    st = root.stat()
    check(0 < st.st_size <= 40 << 20 and st.st_nlink == 1)
    with root.open("rb") as fp:
        check(os.path.samestat(st, os.fstat(fp.fileno())))
        b = fp.read(st.st_size + 1)
    check(len(b) == st.st_size)
    w = decode(b)
    check(w["uid"] == uid)
    content = files(w)
    names = {k for k in content if "/" not in k}

    def entries(p):
        seen = set()
        for child in p.iterdir():
            check(safe(child))
            if child.name in (".DS_Store", "desktop.ini"):
                check(child.is_file() and child.stat().st_nlink == 1)
            else:
                seen.add(child.name)
        return seen

    check(entries(path) == names | set(w["records"]))
    for name in names:
        p = path / name
        check(safe(p) and p.is_file())
        st = p.stat()
        check(st.st_nlink == 1 and st.st_size == len(content[name]))
        with p.open("rb") as fp:
            check(
                os.path.samestat(st, os.fstat(fp.fileno()))
                and fp.read(st.st_size + 1) == content[name]
            )
    for k in w["records"]:
        p = path / k
        check(safe(p) and entries(p) == set(FILES))
        for name, raw in read_files(p, FILES).items():
            check(raw == content[k + "/" + name])
    check(safe(path) and os.path.samestat(parent, path.stat()))
    return w, content


def read(uid):
    return read_stage(path_for(uid), uid)


def save(w):
    dest = path_for(w["uid"])
    content = files(w)
    stage = dest.parent / (".partial-" + w["uid"])
    stage.mkdir(mode=0o700)
    try:
        for k in w["records"]:
            (stage / k).mkdir()
        for k, b in content.items():
            with (stage / k).open("xb") as fp:
                fp.write(b)
        check(read_stage(stage, dest.name)[1] == content)
        if not safe(dest) or dest.exists():
            raise FileExistsError
        stage.rename(dest)
        return dest.name
    finally:
        if stage.exists() and safe(stage):
            shutil.rmtree(stage)


def listing(mode):
    parent = folder(create=False)
    rows = []
    for p in sorted(
        (
            p
            for p in (parent.iterdir() if parent.exists() else ())
            if g2.pattern(p.name, ID)
        ),
        key=lambda p: p.lstat().st_mtime_ns,
        reverse=True,
    )[:100]:
        try:
            w, _ = read(p.name)
            d = w["scenario"]
            if d["mode"] == mode:
                rows.append(
                    dict(
                        uid=p.name,
                        id=d["id"],
                        revision=d["revision"],
                        created=w["created"],
                        count=len(d["cases"]),
                        layers=len(d["layers"]),
                    )
                )
        except Exception:
            rows.append(dict(uid=p.name, corrupt=True))
    return rows


def replay(uid):
    w, data = read(uid)
    results = {}
    for k, r in w["records"].items():
        new = make_record(data[k + "/input.json"])
        results[k] = dict(
            original=r["science_sha256"],
            current=new["science_sha256"],
            exact=r["science_sha256"] == new["science_sha256"],
            differences=compare(r["calculation"], decode(encode(new["calculation"]))),
            environment_changes=compare(r["environment"], new["environment"]),
        )
    return dict(
        uid=uid,
        results=results,
        blocked=w["blocked"],
        exact=all(x["exact"] for x in results.values()),
        environment_drift=any(x["environment_changes"] for x in results.values()),
    )


def comparison(uid, other):
    a, b = (read(k)[0] for k in (uid, other))

    def index(w):
        return [
            (
                c["model"],
                c["condition"],
                c["target"],
                c["face"],
                c["parent"],
                c["context"],
                c["inputs"],
            )
            for c in w["scenario"]["cases"]
        ]

    reasons = []
    if a["scenario"]["mode"] != b["scenario"]["mode"]:
        reasons.append("Different modes")
    if encode(a["scenario"]["layers"]) != encode(b["scenario"]["layers"]):
        reasons.append("Layer order, face, label or evidence differs")
    if encode(index(a)) != encode(index(b)):
        reasons.append("Test conditions, observations or protocol differ")
    differences = []
    if not reasons:
        for x, y in zip(a["scenario"]["cases"], b["scenario"]["cases"], strict=True):
            k, j = x["id"], y["id"]
            if k in a["blocked"] or j in b["blocked"]:
                reasons.append("G2 association blocked · " + k)
                continue
            m = x["model"]
            left, right = [
                r["calculation"]["outputs"][m]
                for r in (a["records"][k], b["records"][j])
            ]
            if (
                left["model"]["version"] != right["model"]["version"]
                or left["unit"] != right["unit"]
            ):
                reasons.append("Version or unit differs")
            elif (
                left["availability"] != "available"
                or right["availability"] != "available"
            ):
                reasons.append("Unavailable result · " + k)
            else:
                differences.append(
                    dict(
                        case=k,
                        model=m,
                        first=bound(left),
                        second=bound(right),
                        differences=compare(left, right),
                    )
                )
    return dict(first=uid, second=other, reasons=reasons, results=differences)
