"""Versioned synthetic G1 archive. Paths are generated from fixed roles and UUIDs only."""

import re
import shutil
import tempfile
from pathlib import Path

from esresearch.adapters.records import encode, decode, sha, markdown, make_record
from esresearch.workflows.evaluate import compare
import history
import explore
import g1
from history import check, safe

ROOT = {
    "workflow.json": 4 << 20,
    "report.md": 2 << 20,
    "G1_mat_handoff.json": 512 << 10,
    "manifest.json": 65536,
    "citations.json": 256 << 10,
}
BIB = decode(Path(__file__).with_name("literature.json").read_bytes())


def folder(*, create=True):
    home = explore.home()
    check(all(safe(p) for p in (home, *home.parents)))
    return explore.folder("Workflows", create=create)


def path_for(uid):
    check(isinstance(uid, str) and re.fullmatch(history.ID, uid))
    return folder() / uid


def identity(r):
    return {
        k: r[k] for k in ("run_id", "input_sha256", "science_sha256", "record_sha256")
    }


def handoff(w):
    d = w["scenario"]

    def evidence(k):
        entry = (
            d["inputs"].get(k)
            or d["context"].get(k)
            or w["transfers"].get(k, {}).get("entry")
        )
        supplied = bool(
            entry and entry["value"] is not None and entry["verification"] != "disputed"
        )
        return dict(
            state="supplied" if supplied else "unavailable",
            entry=entry,
            transfer=w["transfers"].get(k),
        )

    models = [m for m in g1.MODELS if m.startswith(("M07.", "M08."))]
    return dict(
        contract="G1_mat_handoff",
        version=g1.VERSION,
        synthetic=True,
        mode=d["mode"],
        workflow=w["workflow"],
        workflow_digest=w["digest"],
        scenario=d["id"],
        revision=d["revision"],
        **{k: d[k] for k in ("lot", "batch", "run", "mat")},
        evidence={
            k: evidence(k)
            for k in (
                "material",
                "area",
                "dry_mass",
                "conditioned",
                "mat_present",
                "thickness",
                "solid_density",
                "void_fraction",
                "gauge_load",
                "support_id",
                "sem_diameter",
                "orientation",
            )
        },
        records={
            m: {
                **identity(w["records"][m]),
                "output": w["records"][m]["calculation"]["outputs"][m],
            }
            for m in models
        },
        limitations=[
            "Synthetic only. Supplied entries are raw evidence candidates. Consult verification, conditioning and model outcomes before use.",
            "No automatic use of predicted or inverse results as observations. No independence, bonding, compatibility or transport claim.",
        ],
    )


def citations():
    links = [
        {
            k: v
            for k, v in row.items()
            if k
            in (
                "model_id",
                "source_id",
                "role",
                "relationship",
                "equation_status",
                "original_locator",
                "section_locator",
            )
        }
        for row in BIB["links"]
        if row["model_id"] in g1.MODELS
    ]
    return dict(
        version=BIB["schema"],
        links=links,
        sources={
            s["source_id"]: s
            for s in BIB["sources"]
            if any(l["source_id"] == s["source_id"] for l in links)
        },
    )


def summary(w, bib):
    d = w["scenario"]

    def block(data):
        return "\n".join(
            "    " + line for line in encode(data, True).decode().splitlines()
        )

    lines = [
        "# G1 · Electrospinning Process Studio",
        "",
        f"Synthetic {d['mode']} · {d['id']} · revision {d['revision']} · {w['created']}",
        "",
        f"Workflow {w['workflow']} · mapping {w['mapping']} · digest `{w['digest']}`",
        "",
        (
            "Scenario only. Nominal charge assumes all listed starting masses and no loss. Derived inputs use explicit unit conversions, solvent charge only, and declared schedule or feed assumptions. See original values, methods and sources below. No experimental validation."
            if any(
                e.get("method", "").startswith("Scenario.")
                for e in d["inputs"].values()
            )
            else "Uncalibrated synthetic scenario. No machine control, recommendation or experimental validation. Context values are excluded from calculations."
        ),
        "",
        f"Lot {d['lot']} · batch {d['batch']} · run {d['run']} · mat {d['mat']}",
        "",
        "## Applied outcomes",
        "",
        "| Model | Result | Value or bound | Unit | Availability | Support | Evidence |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for m in g1.MODELS:
        o = w["records"][m]["calculation"]["outputs"][m]
        v = o["value"]
        if isinstance(v, dict):
            v = (
                ("[" if v["lower_inclusive"] else "(")
                + str(v["lower"] if v["lower"] is not None else "−∞")
                + ", "
                + str(v["upper"] if v["upper"] is not None else "+∞")
                + ("]" if v["upper_inclusive"] else ")")
            )
        if v is None:
            v = o["reason"]
        lines.append(
            f"| {m} | {g1.ROWS[m][0]} | {v} | {o['unit']} | {o['availability']} | {o['support']} | {o['evidence_class']} |"
        )
    lines.extend(
        [
            "",
            "Each outcome below comes from its own canonical record. The wet ratio is not a dry diameter. Eq. 3 is a model-card attribution pending primary-source review.",
            "",
        ]
    )
    for m in g1.MODELS:
        r = w["records"][m]
        lines.extend(
            [
                f"## {m} · {g1.ROWS[m][0]}",
                "",
                markdown(r).split("## " + m, 1)[1].lstrip(" ·"),
                "",
                "### Source relationships",
                "",
            ]
        )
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
        lines.extend(
            [
                "",
                "Input SHA-256 `"
                + r["input_sha256"]
                + "` · record SHA-256 `"
                + r["record_sha256"]
                + "`",
                "",
            ]
        )
    lines.extend(
        [
            "## Accepted transfers",
            "",
            block(w["transfers"]),
            "",
            "## Applied scenario and original evidence",
            "",
            block(d),
        ]
    )
    return ("\n".join(lines) + "\n").encode()


def validate(w):
    check(
        set(w)
        == set(
            "workflow created mapping scenario models records errors failures offers transfers digest".split()
        )
    )
    check(re.fullmatch(history.ID, w["workflow"]) and w["mapping"] == g1.VERSION)
    from datetime import datetime

    check(datetime.fromisoformat(w["created"]).utcoffset() is not None)
    check(w["digest"] == sha(encode({k: v for k, v in w.items() if k != "digest"})))
    check(w["models"] == list(g1.MODELS) and set(w["records"]) == set(g1.MODELS))
    check(w["errors"] == w["failures"] == {})
    d = w["scenario"]
    inputs, errors = g1.prepare(d)
    check(not errors and set(w["transfers"]) <= g1.TRANSFERS.keys())
    for k, t in w["transfers"].items():
        check(k not in inputs and t and t == g1.offer(w["records"], k))
        inputs[k] = t["entry"]
    check(
        w["offers"]
        == {
            k: v
            for k in g1.TRANSFERS
            if k not in inputs and (v := g1.offer(w["records"], k))
        }
    )
    check(len({r["run_id"] for r in w["records"].values()}) == 13)
    for m in g1.MODELS:
        r = w["records"][m]
        doc, bad = g1.mapped({**d, "inputs": inputs}, m, inputs, {})
        check(not bad and encode(doc) == encode(r["input"]))
        check(
            re.fullmatch(history.ID, r["run_id"])
            and r["input_sha256"] == r["raw_sha256"] == sha(encode(doc))
        )
        check(
            r["record_sha256"]
            == sha(encode({k: v for k, v in r.items() if k != "record_sha256"}))
        )
        check(
            r["science_sha256"]
            == sha(
                encode({k: r[k] for k in ("input", "calculation", "schema_version")})
            )
        )
        calc = r["calculation"]
        check(
            calc["synthetic"] is True
            and calc["mode"] == d["mode"]
            and list(calc["outputs"]) == [m]
        )
        check(calc["outputs"][m]["model"]["id"] == m)


def files(w):
    validate(w)
    w = decode(encode(w))
    bib = citations()
    content = {
        "workflow.json": encode(w),
        "report.md": summary(w, bib),
        "G1_mat_handoff.json": encode(handoff(w), True),
        "citations.json": encode(bib, True),
    }
    refs = []
    for m in g1.MODELS:
        r = w["records"][m]
        refs.append(
            dict(
                model=m,
                availability=r["calculation"]["outputs"][m]["availability"],
                **identity(r),
            )
        )
        for name, data in {
            "input.json": encode(r["input"]),
            "result.json": encode(r, True) + b"\n",
            "report.md": markdown(r).encode(),
        }.items():
            check(0 < len(data) <= history.FILES[name])
            content[m + "/" + name] = data
    manifest = dict(
        workflow=w["workflow"],
        digest=w["digest"],
        version=g1.VERSION,
        records=refs,
        files={k: sha(v) for k, v in content.items()},
    )
    content["manifest.json"] = encode(manifest, True)
    check(all(0 < len(content[n]) <= limit for n, limit in ROOT.items()))
    return content


def save(w):
    dest = path_for(w["workflow"])
    content = files(w)
    stage = Path(tempfile.mkdtemp(prefix=".partial-", dir=dest.parent))
    try:
        for m in g1.MODELS:
            (stage / m).mkdir()
        for name, data in content.items():
            with (stage / name).open("xb") as f:
                f.write(data)
        check(read_stage(stage, w["workflow"])[1] == content)
        if dest.exists() or not safe(dest):
            raise FileExistsError
        stage.rename(dest)
    finally:
        if stage.exists() and safe(stage):
            shutil.rmtree(stage)
    return dest.name


def read_stage(path, uid):
    check(safe(path) and path.is_dir())
    parent = path.stat()
    names = set()
    for child in path.iterdir():
        check(safe(child))
        if child.name in (".DS_Store", "desktop.ini"):
            check(child.is_file() and child.stat().st_nlink == 1)
            continue
        check(child.name in ROOT or child.name in g1.MODELS)
        names.add(child.name)
    check(names == set(ROOT) | set(g1.MODELS))
    content = {}
    for name, limit in ROOT.items():
        p = path / name
        check(safe(p) and p.is_file())
        st = p.stat()
        check(st.st_nlink == 1 and 0 < st.st_size <= limit)
        import os

        with p.open("rb") as f:
            opened = os.fstat(f.fileno())
            check(os.path.samestat(st, opened) and opened.st_nlink == 1)
            content[name] = f.read(limit + 1)
        check(len(content[name]) == st.st_size)
    for m in g1.MODELS:
        check(safe(path / m))
        for extra in (".DS_Store", "desktop.ini"):
            candidate = path / m / extra
            check(
                safe(candidate)
                and (not candidate.exists() or candidate.stat().st_nlink == 1)
            )
        for k, b in history.read_files(path / m, history.FILES).items():
            content[m + "/" + k] = b
    check(safe(path) and path.stat().st_ino == parent.st_ino)
    w = decode(content["workflow.json"])
    check(w["workflow"] == uid and content == files(w))
    return w, content


def read(uid):
    return read_stage(path_for(uid), uid)


def listing():
    parent = folder(create=False)
    ids = sorted(
        (
            p
            for p in (parent.iterdir() if parent.exists() else ())
            if re.fullmatch(history.ID, p.name) and safe(p) and p.is_dir()
        ),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True,
    )
    rows = []
    for p in ids[:100]:
        try:
            w, _ = read(p.name)
            d = w["scenario"]
            rows.append(
                dict(
                    workflow=p.name,
                    created=w["created"],
                    mode=d["mode"],
                    id=d["id"],
                    mat=d["mat"],
                    revision=d["revision"],
                    digest=w["digest"],
                )
            )
        except Exception:
            rows.append(dict(workflow=p.name, corrupt=True))
    return dict(rows=rows, total=len(ids))


def replay(uid):
    w, content = read(uid)
    results = {}
    for m in g1.MODELS:
        old = w["records"][m]
        new = make_record(content[m + "/input.json"])
        results[m] = dict(
            exact=new["science_sha256"] == old["science_sha256"],
            original=old["science_sha256"],
            current=new["science_sha256"],
            differences=compare(old["calculation"], decode(encode(new["calculation"]))),
            environment_changes=compare(old["environment"], new["environment"]),
        )
    return dict(
        workflow=uid,
        exact=all(r["exact"] for r in results.values()),
        environment_drift=any(r["environment_changes"] for r in results.values()),
        results=results,
    )
