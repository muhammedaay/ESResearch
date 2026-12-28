"""Acceptance examples on the application extracted from the actual ZIP."""
import argparse
import io
import json
import hashlib
from pathlib import Path
import tempfile
import time
from xml.etree import ElementTree
import zipfile

from desktop_smoke import run, visit, sync_playwright, expect


def suite(browser, cmd, home):
    with run(cmd, home) as (proc, url, done):
        p = visit(browser, url)
        p.on("dialog", lambda d: d.accept())
        button = lambda s: p.get_by_role("button", name=s, exact=True)
        def click(s):
            button(s).click()
        def text(s):
            p.get_by_text(s, exact=False).first.wait_for(state="visible")
        def operate(s, endpoint, approve=False):
            with p.expect_response(lambda r: r.url.endswith("/api/"+endpoint) and (not approve or r.request.post_data_json["action"]=="calculate"),timeout=35000) as ev:
                click(s)
                if approve and p.locator("dialog[open]").count():
                    click("Accept & calculate")
            assert ev.value.ok, (s,ev.value.status)
            return ev.value.json()
        def download(s):
            with p.expect_download(timeout=30000) as ev:
                click(s)
            return ev.value.path().read_bytes()

        rec = operate("Run","apply")["record"]
        field = rec["calculation"]["outputs"]["M05.field"]
        assert field["value"] == 80000 and field["unit"] == "V/m"
        assert rec["environment"]["code_sha256"] == "43f7192c25a9a07d7fee2fcbdc388ab077709f72722cddf90a9ea589c9160859"
        print("M05.field", field["value"], rec["science_sha256"])
        click("Export")
        pdf = download("Download PDF")
        svg = download("Download SVG")
        z = zipfile.ZipFile(io.BytesIO(download("Download export ZIP")))
        assert pdf.startswith(b"%PDF") and ElementTree.fromstring(svg).tag.endswith("svg")
        folder = next((home / "Figures").iterdir())
        assert sorted(z.namelist()) == sorted(folder.name + "/" + n for n in ("figure.pdf","figure.svg","manifest.json"))
        assert z.testzip() is None
        assert z.read(folder.name+"/figure.pdf") == pdf == (folder/"figure.pdf").read_bytes()
        assert z.read(folder.name+"/figure.svg") == svg == (folder/"figure.svg").read_bytes()
        manifest = z.read(folder.name+"/manifest.json")
        assert manifest == (folder/"manifest.json").read_bytes()
        assert json.loads(manifest)
        print("PDF, SVG and manifest archive integrity",len(pdf),len(svg),hashlib.sha256(manifest).hexdigest())
        click("G-Series")
        click("Load example")
        g1 = operate("Apply / Calculate","g1-apply")
        assert g1["digest"] and not g1["errors"] and not g1["failures"]
        p.locator("button.gTitle:visible").filter(has_text="Membrane").click()
        click("Load test example")
        g2 = operate("Apply / Calculate","g2")
        assert g2["digest"] and not g2.get("errors") and not g2.get("failures")
        assert not g2["blocked"] and len(g2["records"]) == 4
        results = {k:v for record in g2["records"].values()
                   for k,v in record["calculation"]["outputs"].items()}
        assert set(results) == {"M11.entry","M11.head","M11.ramp","M13.delta"}
        assert all(v["availability"] == "available" for v in results.values())
        print("Synthetic G1 and G2", g1["digest"],g2["digest"])
        click("Calibration")
        p.locator(".calchart .js-plotly-plot").first.wait_for()
        click("Fit")
        click("Load synthetic training")
        click("Preview training")
        text("3 groups")
        click("Freeze plan")
        click("Fit training")
        text("Prediction vs observation")
        print("Calibration fit passed")
        with p.expect_response(lambda r: r.url.endswith("/api/morphology") and r.request.post_data_json["action"]=="generate") as ev:
            click("Simulation")
        mask = ev.value.json()["manifest"]["metrics"]["maskSHA256"]
        assert mask == "33249f3ccd29f678bd4173e6746f1df8b2c010091e76c6e23f37052c5457050c"
        print("S1 default mask",mask)
        click("S2 Electrostatic Field")
        text("Converged")
        click("S3 Fiber Formation")
        operate("Calculate diameter","physics",True)
        text("Local log")
        click("S4 Membrane Transport")
        channel = operate("Calculate fronts","transport",True)["result"]
        assert abs(channel["reverse"]["arrivalUS"]-153.055517008)<1e-8
        print("S2 converged, S3 diameter, S4 arrival",channel["reverse"]["arrivalUS"])
        click("S3 Fiber Formation")
        click("Steady charged jet")
        jet=operate("Solve jet","charged",True)
        assert jet["digest"] and jet["result"]
        print("Charged subprocess passed")
        start = time.monotonic()
        click("End session")
        text("Session closed")
        print("Manual shutdown", done(start))
        p.context.close()


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser", default="chrome")
    parser.add_argument("cmd",nargs="+")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="Çalışma ") as d, sync_playwright() as pw:
        b=pw.chromium.launch(channel=args.browser)
        suite(b,args.cmd,Path(d).resolve())
        b.close()
