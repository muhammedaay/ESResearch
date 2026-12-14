import io
import json
import threading
import zipfile
import time
import pytest
import morph
import morph_api
import transport_api as api
import diffusion
import evolution
from cal_test import post as post
from xml.etree import ElementTree as ET


def test_authenticated_only(request):
    call = request.getfixturevalue("post")
    for code, headers in [
        (401, {"Authorization": "Bearer wrong"}),
        (403, {"Origin": "null"}),
        (403, {"Host": "other.invalid"}),
        (403, {"method": "GET"}),
        (415, {"Content-Type": "text/plain"}),
    ]:
        call({"action": "catalog"}, "transport", code, **headers)
    call({"action": "x" * 70000}, "transport", 413)
    call({}, "transport?file=anything", 422)
    call({"action": "freeze", "key": "x", "maskSHA256": "bad"}, "transport", 422)
    call({}, "experiments", 405)


@pytest.mark.parametrize("mode", ["jet", "channel", "diffusion"])
def test_downloads(request, mode):
    call = request.getfixturevalue("post")

    def send(action, status=200, **kw):
        return call(dict(action=action, **kw), "transport", status)

    req = send("catalog")[mode]["preset"] | dict(accept=True)
    key = send("start")["key"]
    if mode == "diffusion":
        mkey = call(dict(action="start"), "morphology")["key"]
        m = morph.preset() | dict(h=0.5)
        mresult = call(dict(action="generate", key=mkey, payload=m), "morphology")[
            "manifest"
        ]
        send("freeze", 422, key=mkey, maskSHA256="bad")
        s = send("freeze", key=mkey, maskSHA256=mresult["metrics"]["maskSHA256"])
        call(dict(action="cancel", key=mkey, payload={}), "morphology")
        send("freeze", 422, key=mkey, maskSHA256=mresult["metrics"]["maskSHA256"])
        key = s["key"]
        req["source"] = morph.sha(morph.encode(mresult))
        assert req["source"] == s["info"]["manifestSHA256"]

    def go(op, p, status=200):
        return send(op, status, key=key, payload=p)

    args = dict(studio=mode, request=req)
    go("calculate", args | dict(path="private"), 422)
    out = go("calculate", args)
    r = out["result"]
    digest = out["digest"]
    assert morph.sha(morph.encode(r)) == digest
    base = dict(format="zip", mask=False, digest=digest)
    for change in [
        dict(path="x"),
        dict(format="../"),
        dict(mask=1),
        dict(digest="bad"),
    ]:
        go("export", base | change, 422)
    raw = go("export", base)
    assert raw == go("export", base)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert (
            not z.testzip()
            and len(z.namelist()) == 4
            and "solid.bits" not in z.namelist()
        )
        for line in z.read("SHA256SUMS").decode().splitlines():
            h, name = line.split("  ")
            assert h == morph.sha(z.read(name))
            assert go("export", base | dict(format=name.split(".")[1])) == z.read(name)
        assert ET.fromstring(z.read("profile.svg")).tag.endswith("svg")
        assert json.loads(z.read("manifest.json"))["payload"]["result"] == r
    include = base | dict(mask=True)
    if mode == "diffusion":
        assert mresult == r["manifest"]
        with zipfile.ZipFile(io.BytesIO(go("export", include))) as z:
            assert morph.bits(morph.generate(m)[1]) == z.read("solid.bits")
    else:
        go("export", include, 422)
    transfer = dict(digest=digest, consent=True, index=10)
    go("transfer", transfer | dict(consent=False), 422)
    if mode == "jet":
        mark = go("transfer", transfer)
        assert evolution.restore(mark["request"])["id"] == mark["id"]
        go("transfer", transfer | dict(index=-1), 422)
    else:
        go("transfer", transfer, 422)
    go("cancel", {})
    go("export", base, 422)
    assert not call({}, "history")["rows"]


def setup_session():
    s = morph_api.Session()
    key = s.run(dict(action="start"))["key"]
    s.snapshot = morph.generate(morph.preset() | dict(h=0.5))
    t = api.Session(s)
    value = t.run(
        dict(
            action="freeze", key=key, maskSHA256=s.snapshot[0]["metrics"]["maskSHA256"]
        )
    )
    assert s.snapshot[1] is not t.source[1][1]
    assert not s.snapshot[1].flags.writeable
    s.clear()
    q = diffusion.preset() | dict(accept=True, source=value["info"]["manifestSHA256"])
    return t, dict(
        action="calculate", key=t.key, payload=dict(studio="diffusion", request=q)
    )


def test_cancel_running(monkeypatch):
    t, msg = setup_session()
    start = threading.Event()
    done = threading.Event()

    def slow(s, q, tick):
        start.set()
        assert done.wait(3)
        tick()

    monkeypatch.setattr(diffusion, "solve", slow)
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(1) as pool:
        f = pool.submit(t.run, msg)
        assert start.wait(3)
        t.run(dict(action="cancel", key=t.key, payload={}))
        done.set()
        with pytest.raises(morph.Invalid):
            f.result()
    assert t.key is t.source is t.result is None


@pytest.mark.parametrize("event", ["shutdown", "expiry", "new"])
def test_forget(event):
    t, msg = setup_session()
    assert t.ttl == 900
    if event == "expiry":
        t.ttl = 0.15
    t.run(msg)
    if event == "expiry":
        time.sleep(0.3)
    elif event == "shutdown":
        t.clear(end=True)
    else:
        t.run(dict(action="start"))
    assert t.source is t.result is None
    with pytest.raises(morph.Invalid):
        t.run(msg)
    t.clear()
