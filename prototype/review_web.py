"""Run with the independent Playwright/psutil review environment on the same Mac."""
import argparse
import csv
import http.client
import json
import os
import socket
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit
from contextlib import contextmanager
import psutil
from playwright.sync_api import sync_playwright, expect

HERE=Path(__file__).resolve().parent
@contextmanager
def session():
    proc=subprocess.Popen([HERE.parent/".venv/bin/python",HERE/"server.py","--test-session"],stdout=subprocess.PIPE,text=True)
    try:
        url=proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:") and len(urlsplit(url).fragment)>30
        yield proc,url
    finally:
        if proc.poll() is None: proc.terminate()
        proc.wait(timeout=10)

def call(url,route,body,extra=None):
    addr=urlsplit(url)
    conn=http.client.HTTPConnection(addr.hostname,addr.port,timeout=10)
    headers={"Origin":"http://"+addr.netloc,"Authorization":"Bearer "+addr.fragment,"Content-Type":"application/json"}
    headers.update(extra or {})
    conn.request("POST","/api/"+route,json.dumps(body),headers)
    res=conn.getresponse()
    status,data=res.status,json.loads(res.read())
    conn.close()
    return status,data

def secure(dest):
    with session() as (proc,url):
        draft=dict(mode="teaching",voltage="12",vu="kV",gap="15",gu="cm")
        cases={}
        for title,headers,status in [("unauthenticated",{"Authorization":""},401),("wrong-host",{"Host":"invalid.example"},403),("cross-origin",{"Origin":"http://invalid.example"},403),("missing-origin",{"Origin":""},403)]:
            code,_=call(url,"field",draft,headers)
            assert code==status
            cases[title]=code
        for name,changes in [("nominal",{}),("negative",{"voltage":"-12"}),("zero",{"gap":"0"}),("missing",{"gap":""}),("dimension",{"gu":"s"})]:
            code,data=call(url,"field",draft|changes)
            assert code==200
            if name=="dimension":
                assert "error" in data
                cases[name]=data
            else:
                o=data["output"]
                assert o["value"]==(80000 if name in ("nominal","negative") else None)
                cases[name]={k:o[k] for k in ("value","support","availability","reason")}
        code,s=call(url,"sweep",{"mode":"teaching"})
        assert code==200 and len(s["points"])==50
        code,saved=call(url,"export",{"digest":s["manifest_sha256"]})
        assert code==200
        cases.update(export=saved["folder"],manifest=s["manifest_sha256"])
        assert call(url,"quit",{})[0]==200 and proc.wait(timeout=10)==0
        with socket.socket() as probe:
            assert probe.connect_ex(("127.0.0.1",urlsplit(url).port))!=0
        cases["shutdown"]="exit 0, listener closed"
        (dest/"http-cases.json").write_text(json.dumps(cases,indent=2))
        print(json.dumps(cases,indent=2))

def render_frame(page):
    page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")

def bench(dest):
    with sync_playwright() as pw:
        for i in range(1,6):
            start=time.perf_counter_ns()
            with session() as (proc,url):
                browser=pw.chromium.launch()
                try:
                    page=browser.new_page(viewport={"width":1240,"height":800},device_scale_factor=1)
                    external=[]
                    def guard(route):
                        if urlsplit(route.request.url).hostname not in ("127.0.0.1",None):
                            external.append(urlsplit(route.request.url).hostname)
                            route.abort()
                        else: route.continue_()
                    page.route("**/*",guard)
                    page.goto(url)
                    page.wait_for_function("!!document.querySelector('.katex') && Number(document.querySelector('#plot')?.dataset.draw)>0 && document.querySelector('#result')?.textContent==='80 kV/m'")
                    render_frame(page)
                    launch=(time.perf_counter_ns()-start)/1e6
                    def tree_rss():
                        try:
                            return sum(p.memory_info().rss for p in psutil.Process().children(recursive=True) if p.is_running())/1048576
                        except (PermissionError,psutil.Error):
                            return None
                    idle=tree_rss()
                    t=time.perf_counter_ns()
                    draw=int(page.locator("#plot").get_attribute("data-draw"))
                    page.get_by_role("button",name="Run sweep",exact=True).click()
                    page.wait_for_function("n=>Number(document.querySelector('#plot').dataset.draw)>n",arg=draw)
                    render_frame(page)
                    sweep=(time.perf_counter_ns()-t)/1e6
                    t=time.perf_counter_ns()
                    page.get_by_role("button",name="Export PDF + SVG",exact=True).click()
                    expect(page.locator("#message")).to_contain_text("Saved")
                    render_frame(page)
                    export=(time.perf_counter_ns()-t)/1e6
                    data=dict(trial=i,launch_ms=launch,sweep_ms=sweep,export_ms=export,idle_mib=idle,post_export_mib=tree_rss(),
                              export=page.locator("#message").inner_text().split("Saved",1)[1].strip())
                    if i==1:
                        page.screenshot(path=dest/"paper-1240.png")
                        page.get_by_role("button",name="Graphite",exact=True).click()
                        render_frame(page)
                        page.screenshot(path=dest/"graphite-1240.png")
                        page.set_viewport_size({"width":1512,"height":982})
                        page.get_by_text("Equation reference · static derivation").scroll_into_view_if_needed()
                        page.screenshot(path=dest/"derivation-1512.png")
                        page.set_viewport_size({"width":1240,"height":800})
                        for label,value,expected in [("Potential difference","-12","80 kV/m"),("Electrode gap","0","No value"),("Electrode gap","","No value"),("Electrode gap","15","80 kV/m"),("Electrode gap unit","s","Input rejected")]:
                            page.get_by_role("textbox",name=label,exact=True).fill(value)
                            expect(page.locator("#state")).to_contain_text("Edited")
                            page.get_by_role("button",name="Run calculation",exact=True).click()
                            expect(page.locator("#state")).to_contain_text("Applied")
                            expect(page.locator("#result")).to_have_text(expected)
                            if value=="":
                                expect(page.locator("#summary")).to_contain_text("blocked")
                                page.screenshot(path=dest/"blocked.png")
                        page.get_by_label("Scientific context").select_option("research")
                        expect(page.locator("#result")).to_have_text("80 kV/m")
                        page.get_by_label("Scientific context").select_option("teaching")
                        expect(page.locator("#result")).to_have_text("Input rejected")
                        page.get_by_role("button",name="Explorer",exact=True).click()
                        assert page.locator("nav").count()==0
                        page.get_by_role("separator").first.focus()
                        page.keyboard.press("ArrowLeft")
                    assert not external, external
                    page.get_by_role("button",name="End session").click()
                    expect(page.get_by_text("Session closed",exact=True)).to_be_visible()
                    assert proc.wait(timeout=10)==0
                    (dest/f"trial-{i}.json").write_text(json.dumps(data,indent=2))
                    print(json.dumps(data),flush=True)
                finally:
                    browser.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("dest",type=Path)
    parser.add_argument("--api-only",action="store_true")
    args=parser.parse_args()
    args.dest.mkdir(parents=True,exist_ok=True)
    secure(args.dest)
    if not args.api_only:
        bench(args.dest)
