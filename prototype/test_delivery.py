"""Exercise the real listener with disposable synthetic records and no external service."""

import http.client
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from esresearch.adapters.records import replay, save, sha

import delivery
import history
import service


@pytest.fixture(scope="module")
def listener(tmp_path_factory):
    root = tmp_path_factory.mktemp("delivery") / "Çıktı"
    proc = subprocess.Popen(
        [sys.executable, Path(__file__).with_name("server.py"), "--test-session"],
        env=dict(os.environ, ES_HOME=str(root)),
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        url = urlsplit(proc.stdout.readline().strip())
        assert url.hostname == "127.0.0.1"
        key = url.fragment

        def call(route, payload, expected=200, method="POST", **headers):
            conn = http.client.HTTPConnection(url.hostname, url.port, timeout=60)
            args = {
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "Origin": "http://" + url.netloc,
                **headers,
            }
            try:
                conn.request(method, "/api/" + route, json.dumps(payload), args)
                res = conn.getresponse()
                data = res.read()
                assert res.status == expected
                if expected != 200:
                    assert not res.getheader("Content-Disposition")
                    assert str(root).encode() not in data and key.encode() not in data
                    return
                assert res.getheader("Cache-Control") == "no-store"
                if res.getheader("Content-Disposition"):
                    assert res.getheader("X-Content-SHA256") == sha(data)
                    assert res.getheader("X-Content-Type-Options") == "nosniff"
                    name = res.getheader("Content-Disposition")
                    assert name.startswith('attachment; filename="ESResearch-')
                    assert "/" not in name and "\\" not in name and key not in name
                    return data, name, res.getheader("Content-Type")
                return json.loads(data)
            finally:
                conn.close()

        key = call("session", {})["session"]
        yield root, call
        call("quit", {})
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)


def snapshot(path):
    return {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in path.iterdir()}


def check_zip(attachment, path, names):
    data, name, kind = attachment
    assert kind == "application/zip" and name.endswith('.zip"')
    with zipfile.ZipFile(io.BytesIO(data)) as arc:
        assert arc.testzip() is None
        assert sorted(arc.namelist()) == sorted(path.name + "/" + k for k in names)
        for k in names:
            assert arc.read(path.name + "/" + k) == (path / k).read_bytes()
    return data


def test_saved_bytes_and_reimport(listener, tmp_path):
    root, call = listener
    raw = (service.ROOT / "fixtures/synthetic/partial.json").read_bytes()
    raw = b"\xef\xbb\xbf" + raw.replace(b"\n", b"\r\n")
    path = save(raw, root / "Runs")
    (path / ".DS_Store").write_bytes(b"metadata")
    before = snapshot(path)
    req = {"run": path.name, "action": "md"}
    doc, name, kind = call("run-file", req)
    assert kind.startswith("text/markdown") and name.endswith('.md"')
    assert doc == before["report.md"][0]
    assert call("run-file", req)[1] != name
    z = check_zip(call("run-file", dict(req, action="zip")), path, history.FILES)
    with zipfile.ZipFile(io.BytesIO(z)) as arc:
        arc.extractall(tmp_path)
    assert replay(tmp_path / path.name)["exact_science_hash"]
    assert snapshot(path) == before


def test_figures_exact_and_distinct(listener):
    root, call = listener
    inputs = call("catalog", {})["pages"]["M05.field"]["initial"]
    rec = call("apply", dict(model="M05.field", mode="teaching", inputs=inputs))[
        "record"
    ]
    s = call("scan", dict(digest=rec["record_sha256"], axis="gap", low="5", high="30"))
    req = dict(digest=s["manifest_sha256"])
    result = call("export", req)
    path = Path(result["folder"])
    assert path.parent == root / "Figures"
    before = snapshot(path)
    again = call("export", req)
    assert (
        again["folder"] != str(path) and again["publication"] != result["publication"]
    )

    def get(action, status=200):
        return call(
            "figure-file",
            dict(publication=result["publication"], action=action),
            status,
        )

    for ext, media in [("pdf", "application/pdf"), ("svg", "image/svg+xml")]:
        data, name, kind = get(ext)
        assert kind == media and name.endswith(ext + '"')
        assert data == before["figure." + ext][0]
    check_zip(get("zip"), path, delivery.FIGURES)
    assert snapshot(path) == before
    assert (
        json.loads(before["manifest.json"][0])["manifest_sha256"]
        == s["manifest_sha256"]
    )
    (path / "figure.svg").write_bytes(b"changed")
    for action in ("pdf", "svg", "zip", "folder"):
        get(action, 409)


@pytest.mark.parametrize(
    "endpoint,field,value",
    [
        ("run-file", "run", "00000000-0000-0000-0000-000000000000"),
        ("figure-file", "publication", "0" * 32),
    ],
)
def test_access_control(listener, endpoint, field, value):
    _, call = listener
    req = {field: value, "action": "zip"}
    call(endpoint, req, 409)
    for action in ("zip", "folder"):
        call(endpoint, dict(req, action=action), 401, Authorization="")
        call(endpoint, dict(req, action=action), 403, Origin="null")
        call(endpoint, dict(req, action=action), 403, Host="localhost")
        call(endpoint, dict(req, action=action), 403, method="GET")
    for bad in [
        "../",
        "/tmp/example",
        "C:\\example",
        value + "/report.md",
        value + "..",
    ]:
        call(endpoint, {field: bad, "action": "folder"}, 422)
    call(endpoint, dict(req, path="/tmp"), 422)
    call(endpoint, dict(req, action="input.json"), 422)


def test_modified_run_rejected(listener):
    root, call = listener
    path = save(
        (service.ROOT / "fixtures/synthetic/pair.json").read_bytes(), root / "Runs"
    )
    req = {"run": path.name, "action": "zip"}
    extra = path / "other.txt"
    extra.write_text("unexpected")
    call("run-file", req, 409)
    extra.unlink()
    (path / "input.json").write_bytes(b"{}")
    for action in ("zip", "md", "folder"):
        call("run-file", dict(req, action=action), 409)


def test_link_rejection(tmp_path, monkeypatch):
    monkeypatch.setenv("ES_HOME", str(tmp_path))
    path = save(
        (service.ROOT / "fixtures/synthetic/pair.json").read_bytes(), tmp_path / "Runs"
    )
    report = path / "report.md"
    (tmp_path / "copy").hardlink_to(report)
    with pytest.raises(ValueError):
        history.read(path.name)
    if sys.platform != "win32":
        report.unlink()
        report.symlink_to(tmp_path / "copy")
        with pytest.raises(ValueError):
            history.read(path.name)
        (tmp_path / "Figures").symlink_to(path, target_is_directory=True)
        with pytest.raises(ValueError):
            delivery.Publication("example", {}).read()


def test_folder_dispatch(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(delivery.sys, "platform", "darwin")
    monkeypatch.setattr(
        delivery.subprocess, "run", lambda args, **kwargs: calls.append(args)
    )
    assert delivery.open_folder(tmp_path) == {"opened": True}
    assert calls == [["/usr/bin/open", "-a", "Finder", str(tmp_path.resolve())]]
    monkeypatch.setattr(delivery.sys, "platform", "win32")
    monkeypatch.setattr(
        delivery.os, "startfile", lambda *args: calls.append(args), raising=False
    )
    assert delivery.open_folder(tmp_path) == {"opened": True}
    assert calls[-1] == (str(tmp_path.resolve()), "explore")
    assert delivery.open_folder(tmp_path / "absent").status_code == 409
