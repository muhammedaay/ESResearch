"""Dedicated Chrome test process only. Never attach to an existing browser."""
from desktop_smoke import connected, run, visit, sync_playwright, expect
import os
import psutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def exercise(cmd, home):
    button = lambda page, name: page.get_by_role("button", name=name, exact=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome")
        with run(cmd,home) as (one,url,done), run(cmd,home) as (two,url2,done2):
            a = visit(b,url)
            p = visit(b,url2)
            # Force one transport reset, using the normal reconnection path.
            p.add_init_script("""const Real=window.WebSocket;
              window.WebSocket=class extends Real {constructor(...args){
              super(...args);window.testTransport=this;}}""")
            p.reload()
            connected(p)
            p.evaluate("()=>{ window.oldSocket=window.testTransport; oldSocket.close(4101) }")
            for _ in range(60):
                p.wait_for_timeout(150)
                if p.evaluate("()=>window.oldSocket!==window.testTransport && window.testTransport.readyState===1"):
                    break
            else:
                raise AssertionError("No reconnect")
            connected(p)
            p.wait_for_timeout(11000)
            assert two.poll() is None
            print("Temporary disconnect survived past grace")
            # Close after file creation begins, before the export response.
            expect(button(a,"Export")).to_be_enabled()
            button(a,"Export").click()
            for _ in range(250):
                if list((home/"Figures").glob("*")):
                    break
                a.wait_for_timeout(10)
            start=time.monotonic()
            a.close()
            print("Close at export",done(start,40))
            folder=next((home/"Figures").iterdir())
            assert (folder/"figure.pdf").read_bytes().startswith(b"%PDF")
            assert all((folder/f).stat().st_size for f in ("manifest.json","figure.svg"))
            assert two.poll() is None
            print("Independent instance survived, complete export")
            button(p,"Simulation").click()
            button(p,"S3 Fiber Formation").click()
            button(p,"Steady charged jet").click()
            button(p,"Solve jet").click()
            button(p,"Accept & calculate").click()
            parent=psutil.Process(two.pid)
            for _ in range(120):
                children=parent.children(recursive=True)
                if len(children)>=2:
                    break
                p.wait_for_timeout(25)
            assert len(children)>=2
            start=time.monotonic()
            p.close()
            print("Close during native simulation",done2(start,36))
            assert not psutil.wait_procs(children,timeout=2)[1]
            print("Verified process tree empty")
        with run(cmd,home) as (proc,url,done):
            page = visit(b,url)
            browser_session=b.new_browser_cdp_session()
            details=browser_session.send("SystemInfo.getProcessInfo")["processInfo"]
            browser_pid=next(x["id"] for x in details if x["type"]=="browser")
            owned=psutil.Process(browser_pid)
            assert os.getpid() in [p.pid for p in owned.parents()]
            start=time.monotonic()
            owned.kill()
            print("Dedicated Chrome crash",done(start,36))
        b.close()
    fail=subprocess.run([*cmd,"--test-session"],env=dict(os.environ,ES_HOME="relative"),
                        capture_output=True,timeout=15)
    assert fail.returncode != 0 and b"127.0.0.1" not in fail.stdout
    print("Invalid home rejected before listening")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="Şebeke testi ") as d:
        exercise(sys.argv[1:], Path(d).resolve())
