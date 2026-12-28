"""Exercise a local build without sending a launch capability to logs or a file."""
from contextlib import contextmanager
from pathlib import Path
import argparse
import json
import os
import socket
import statistics
import subprocess
import tempfile
import threading
import time
from urllib.parse import urlsplit
import psutil
from playwright.sync_api import sync_playwright, expect


@contextmanager
def run(cmd, home):
    env = dict(os.environ, ES_HOME=str(home))
    proc = subprocess.Popen([*cmd, "--test-session"], env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    ready = []
    t = threading.Thread(target=lambda: ready.append(proc.stdout.readline().strip()), daemon=True)
    t.start()
    try:
        t.join(90)
        assert ready and ready[0].startswith("http://127.0.0.1:"), "launch failed"
        addr = urlsplit(ready[0])
        assert len(addr.fragment) > 30
        children = psutil.Process(proc.pid).children(recursive=True)

        def done(start, limit=11):
            assert proc.wait(timeout=limit) == 0
            assert not psutil.wait_procs(children, timeout=2)[1]
            # A refused TCP connection on Windows can itself take seconds.
            elapsed = round(time.monotonic()-start, 3)
            with socket.socket() as sock:
                assert sock.connect_ex(("127.0.0.1", addr.port)) != 0
            return elapsed

        yield proc, ready[0], done
    finally:
        if proc.poll() is None:
            proc.stdin.close()
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(10)


def connected(page):
    page.locator('html[data-session="connected"]').wait_for(state="attached", timeout=15000)
    assert not urlsplit(page.url).fragment
    expect(page.get_by_role("button", name="End session", exact=True)).to_be_enabled()


def visit(browser, url):
    context = browser.new_context(viewport={"width": 1480, "height": 960}, service_workers="block")
    allowed = "http://" + urlsplit(url).netloc + "/"
    def guard(rt):
        if rt.request.url.startswith((allowed, "blob:", "data:")):
            rt.continue_()
        else:
            rt.abort()
    context.route("**/*", guard)
    page = context.new_page()
    page.set_default_timeout(14000)
    page.goto(url)
    connected(page)
    return page


def cycles(browser, cmd, home, count):
    times = []
    for i in range(count):
        with run(cmd, home) as (proc, url, done):
            page = visit(browser, url)
            if i == 0:
                page.reload()
                connected(page)
                with page.expect_popup() as popup:
                    page.get_by_role("button", name="New tab", exact=True).click()
                other = popup.value
                connected(other)
                other.bring_to_front()
                other.wait_for_timeout(8500)
                page.close()
                other.wait_for_timeout(8500)
                connected(other)
                assert proc.poll() is None
                page = other
                print("Reload, background and two tabs passed", flush=True)
            start = time.monotonic()
            if i % 2:
                page.context.close()
            else:
                page.close()
            elapsed = done(start)
            page.context.close()
            assert 6.8 <= elapsed <= 10.5, elapsed
            times.append(elapsed)
            print("cycle", i+1, elapsed, "s, exited, descendants gone, port closed", flush=True)
    print("min/median/max", min(times), statistics.median(times), max(times), flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--browser", default="chrome")
    p.add_argument("--cycles", type=int, default=1)
    p.add_argument("command", nargs="+")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="Deney ölçü ") as folder, sync_playwright() as pw:
        browser = (pw.chromium.launch(channel=args.browser) if args.browser in ("chrome","msedge")
                   else getattr(pw, args.browser).launch())
        print(args.browser, browser.version, flush=True)
        cycles(browser, args.command, Path(folder).resolve(), args.cycles)
        browser.close()


if __name__ == "__main__":
    main()
