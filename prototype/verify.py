"""Native RC verification. No private fixtures or automatic baseline regeneration."""

import os, sys, tempfile, platform, subprocess, json, math, hashlib
from pathlib import Path
from xml.etree import ElementTree as ET


def measure():
    import g1, g1_test, g2, g2_test, charged, charged_test, janus, janus_test, hydraulic, hydraulic_test, morph, field_fv, fiber, diffusion_test, numpy as np

    a = g1.evaluate(g1_test.scenario())
    b = g2.evaluate(*g2_test.demo([g2.example(m, "teaching") for m in ("PS", "PET")]))
    c = charged.study(charged_test.SI)
    j = janus.study(janus_test.example())
    h = hydraulic_test.go(
        hydraulic.freeze(morph.generate(hydraulic_test.sample())), reverse=True
    )[0]
    d = diffusion_test.run(np.zeros((1, 4, 5), bool))
    e = field_fv.solve(field_fv.preset(True))
    f = fiber.calculate(fiber.preset("wet") | dict(accept=True))
    from esresearch.adapters.records import make_record, encode, sha

    groups = {}
    for key, w, n in [("G1", a, 13), ("G2", b, 4)]:
        assert len(w["records"]) == n
        groups[key] = {}
        for r in w["records"].values():
            for _ in range(2):
                actual = make_record(encode(r["input"]))
                assert actual["science_sha256"] == r["science_sha256"]
            print(key, r["science_sha256"], "same input replay exact")
            groups[key].update(r["calculation"]["outputs"])
        assert len(groups[key]) == n
    m = morph.generate(morph.preset())[0]["metrics"]
    exact = {
        k: sha(encode(v))
        for k, v in dict(
            groups=groups,
            mask=m,
            field=e,
            fiber=f,
            charged=c,
            janus=j,
            hydraulic=h,
            diffusion=d,
        ).items()
    }
    reference = dict(
        analytic=dict(workflows=groups, mask=m["maskSHA256"], dryNM=f["dryNM"]),
        pde=dict(
            probeVm=e["stats"]["probe"],
            converged=e["stats"]["converged"],
            diffusion={
                k: d[k] for k in ["state", "effectiveM2S", "minFaceMolS", "maskSHA256"]
            },
            hydraulic=[
                {
                    k: h[mode][k]
                    for k in ["state", "flowM3S", "kM2", "maskSHA256", "axis", "dropPa"]
                }
                for mode in ["base", "reverse"]
            ],
        ),
        adaptive=dict(
            radiusM=c["profile"]["radius"][-1],
            units=c["units"],
            janusUnits=j["units"],
            paths=[
                {
                    k: run[k]
                    for k in ["status", "face", "duration", "arrival", "warnings"]
                }
                for run in j["runs"]
            ],
        ),
    )
    return exact, json.loads(encode(reference))


def compare(ref, result, tol, path):
    assert type(ref) == type(result), path
    if isinstance(ref, dict):
        assert ref.keys() == result.keys(), path
        for k in ref:
            compare(ref[k], result[k], tol, path + "/" + k)
    elif isinstance(ref, list):
        assert len(ref) == len(result), path
        for i, (a, b) in enumerate(zip(ref, result)):
            compare(a, b, tol, path + "/" + str(i))
    elif isinstance(ref, float):
        assert (
            math.isfinite(result)
            and math.isclose(ref, result, rel_tol=tol, abs_tol=0)
            and (ref == 0 or (ref > 0) == (result > 0))
        ), (path, ref, result)
    else:
        assert ref == result, path


def replay():
    ref = json.loads(Path("prototype/oracles.json").read_text("utf-8"))
    assert ref["schema"] == "synthetic-1"
    a, r = measure()
    b, s = measure()
    assert a == b and r == s
    print("Two same-stack passes exact", json.dumps(a))
    print("Measured", json.dumps(r, sort_keys=True))
    for key, tol in dict(analytic=1e-12, pde=1e-9, adaptive=1e-6).items():
        compare(ref["reference"][key], r[key], tol, key)
        print(key, "semantic comparison passed, rtol", tol)


def main():
    if not __debug__ or os.getenv("PYTHONOPTIMIZE"):
        raise SystemExit("Enable assertions")
    ev = Path(tempfile.mkdtemp(prefix="ESResearch-verify-")).resolve()
    print("Evidence", ev, flush=True)
    os.environ.update(
        ES_HOME=str(ev / "Scratch"),
        MPLCONFIGDIR=str(ev / "Scratch" / "FontCache"),
        UV_NO_CONFIG="1",
        UV_PYTHON_DOWNLOADS="never",
    )
    import desktop

    (ev / "platform.json").write_text(
        json.dumps(
            dict(
                version=desktop.APP_VERSION,
                os=platform.platform(),
                arch=platform.machine(),
                python=sys.version,
                candidate=json.loads(Path("CANDIDATE.json").read_bytes())
                if Path("CANDIDATE.json").exists()
                else "development",
            ),
            indent=2,
        ),
        encoding="utf8",
    )

    def run(name, *args):
        with (ev / (name + ".log")).open("w", encoding="utf8") as out:
            p = subprocess.run(args, stdout=out, stderr=subprocess.STDOUT)
        print(name, "exit", p.returncode, flush=True)
        if p.returncode:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                # CI uses only synthetic fixtures. Keep capability URLs out of logs.
                import re
                log = (ev / (name + ".log")).read_text("utf8", errors="replace")
                print(re.sub(r"[A-Za-z0-9_-]{42,}|http://127\.0\.0\.1:\d+/[^ ]*", "[redacted]", log[-4800:]))
            raise SystemExit(p.returncode)

    py = sys.executable
    run("uv", "uv", "--version")
    run("stack", py, "prototype/desktop.py", "--check")
    run("dependencies", "uv", "pip", "check", "--offline", "--python", py)
    run("environment", "uv", "pip", "list", "--offline", "--python", py)
    run("science", py, "prototype/check_service.py")
    for name, folder, count in [("core", "tests", 176), ("app", "prototype", 678)]:
        xml = ev / (name + ".xml")
        run(
            name,
            py,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            folder,
            "--junitxml",
            str(xml),
        )
        tree = ET.parse(xml)
        assert len(tree.findall(".//testcase")) == count and all(
            not tree.findall(".//" + k) for k in ("skipped", "failure", "error")
        ), name
        print(count, "passed without skips")
    run("replay", py, "prototype/verify.py", "--replay")
    print(
        "Automated verification passed. Physical, browser and owner checks are separate."
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--replay"]:
        replay()
    else:
        main()
