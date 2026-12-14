"""Authenticated end-to-end selection, lifecycle and content integrity."""

import io
import json
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
import pytest
import morph
import morph_api
import hydraulic as hy
import transport_api
import diffusion
from cal_test import post as post
from hydraulic_test import sample


def test_security(request):
    call = request.getfixturevalue("post")
    for code, h in [
        (401, dict(Authorization="Bearer invalid")),
        (403, dict(Origin="null")),
        (403, dict(Host="elsewhere.invalid")),
        (415, {"Content-Type": "text/plain"}),
    ]:
        call(dict(action="freezeHydraulic"), "transport", code, **h)
    call(dict(action="section", path="PRIVATE_HINT"), "transport", 422)
    call(dict(action="freezeHydraulic", key="old", maskSHA256="a"), "transport", 422)
    call({}, "experiments", 405)


def test_contract(request):
    call = request.getfixturevalue("post")

    def send(op, status=200, **d):
        return call(dict(action=op, **d), "transport", status)

    key = call(dict(action="start"), "morphology")["key"]
    snap = call(dict(action="generate", key=key, payload=sample()), "morphology")[
        "manifest"
    ]
    data = dict(key=key, maskSHA256=snap["metrics"]["maskSHA256"])
    send("freezeHydraulic", 422, **(data | dict(maskSHA256="x")))
    send("freezeHydraulic", 422, **data, path="PRIVATE_HINT")
    old = send("freeze", **data)
    p = hy.preset() | dict(source=old["info"]["manifestSHA256"], accept=True)
    msg = dict(studio="hydraulic", request=p)
    send("calculate", 422, key=old["key"], payload=msg)
    frozen = send("freezeHydraulic", **data)
    call(dict(action="cancel", key=key, payload={}), "morphology")
    send("freezeHydraulic", 422, **data)
    send("calculate", 422, key=old["key"], payload=msg)

    def go(op, v, status=200):
        return send(op, status, key=frozen["key"], payload=v)

    go("calculate", dict(studio="diffusion", request=diffusion.preset()), 422)
    go("calculate", msg | dict(request=p | dict(source="x")), 422)
    output = go("calculate", msg)
    result = output["result"]
    assert result["manifest"] == snap and output["digest"] == morph.sha(
        morph.encode(result)
    )
    section = dict(digest=output["digest"], plane="YZ", index=3)
    cut = go("section", section)
    assert cut["width"] == 10 and cut["height"] == 8
    for v in [
        dict(index=200),
        dict(index=True),
        dict(plane="bad"),
        dict(digest="bad"),
        dict(path="PRIVATE_HINT"),
    ]:
        go("section", section | v, 422)
    spec = section | dict(mask=False, full=False, format="zip")
    for v in [
        dict(format="path"),
        dict(full=1),
        dict(mask=True, format="csv"),
        dict(digest="bad"),
        dict(path="PRIVATE_HINT"),
    ]:
        go("export", spec | v, 422)
    raw = go("export", spec)
    assert raw == go("export", spec)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert set(z.namelist()) == {
            "manifest.json",
            "profile.csv",
            "profile.svg",
            "section.json",
            "SHA256SUMS",
        }
        assert json.loads(z.read("section.json")) == cut
        for name in ["manifest.json", "profile.csv", "profile.svg"]:
            assert go("export", spec | dict(format=name.split(".")[1])) == z.read(name)
    raw = go("export", spec | dict(mask=True, full=True))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert not z.testzip()
        assert morph.sha(z.read("solid.bits")) == data["maskSHA256"]
        for k, v in result["fields"].items():
            assert morph.sha(z.read(k + ".bin")) == v["sha256"]
        for line in z.read("SHA256SUMS").decode().splitlines():
            digest, name = line.split("  ")
            assert digest == morph.sha(z.read(name))
    go("calculate", msg | dict(request=p | dict(accept=False)), 422)
    go("export", spec, 422)
    go("cancel", {})
    go("section", section, 422)
    assert not call({}, "history")["rows"]


def slot():
    s = morph_api.Session()
    key = s.run(dict(action="start"))["key"]
    s.snapshot = morph.generate(sample())
    t = transport_api.Session(s)
    out = t.run(
        dict(
            action="freezeHydraulic",
            key=key,
            maskSHA256=s.snapshot[0]["metrics"]["maskSHA256"],
        )
    )
    assert not t.source[1][1].flags.writeable and t.source[1][1] is not s.snapshot[1]
    s.clear()
    p = hy.preset() | dict(accept=True, source=out["info"]["manifestSHA256"])
    return t, dict(
        action="calculate", key=t.key, payload=dict(studio="hydraulic", request=p)
    )


@pytest.mark.parametrize("op", ["expiry", "shutdown", "cancel", "start"])
def test_release(op):
    t, msg = slot()
    assert t.ttl == 900
    t.run(msg)
    assert t.data and t.source
    if op == "expiry":
        t.ttl = 0.02
        t.arm()
        time.sleep(0.08)
    elif op == "shutdown":
        t.clear(end=True)
    elif op == "start":
        t.run(dict(action="start"))
    else:
        t.run(dict(action="cancel", key=t.key, payload={}))
    assert t.result is t.data is t.source is None
    with pytest.raises(morph.Invalid):
        t.run(msg)
    t.clear()


def test_superseded(monkeypatch):
    t, msg = slot()
    entered = threading.Event()
    resume = threading.Event()

    def slow(source, q, tick):
        entered.set()
        assert resume.wait(2)
        tick()

    monkeypatch.setattr(hy, "solve", slow)
    with ThreadPoolExecutor(1) as pool:
        fut = pool.submit(t.run, msg)
        assert entered.wait(2)
        t.run(dict(action="cancel", key=t.key, payload={}))
        resume.set()
        with pytest.raises(morph.Invalid, match="cancelled"):
            fut.result()
    assert t.source is t.result is t.data is None
