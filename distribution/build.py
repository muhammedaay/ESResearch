"""Build from a clean checkout + setup.py's hash-locked venv, on the target OS."""
import base64
import hashlib
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path as P
import zstandard

WIN = sys.platform == "win32"
assert platform.machine().lower() == ("amd64" if WIN else "arm64")
assert WIN or sys.platform == "darwin"
assert platform.python_version() == "3.13.5" and __debug__
version = json.loads(P("prototype/package.json").read_text())["version"]
target = "Windows-x64" if WIN else "macOS-arm64"
out = P(sys.argv[1]).resolve()
out.mkdir(exist_ok=True, parents=True)
name = "ESResearch" if WIN else "ESResearch.app"
stage = out / "stage" / name
root = (stage if WIN else stage / "Contents") / "Resources"
root.mkdir(parents=True)
runtime = root / "runtime"
site = runtime / ("packages" if WIN else "lib/python3.13/site-packages")
site.mkdir(parents=True)
venv = P(".venv/Lib/site-packages" if WIN else ".venv/lib/python3.13/site-packages")
assert (venv / "esresearch-0.1.1.dist-info").is_dir()
logo = P("docs/images/esresearch.png").resolve()


def artifact(filename, url, digest):
    file = out / filename
    if not file.exists():
        urllib.request.urlretrieve(url, file)
    assert hashlib.sha256(file.read_bytes()).hexdigest() == digest, filename
    return file


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    assert not src.is_symlink()
    shutil.copyfile(src, dst)


def mac():
    archive = artifact("mac.tar.zst",
        "https://github.com/astral-sh/python-build-standalone/releases/download/20250723/"
        "cpython-3.13.5%2B20250723-aarch64-apple-darwin-pgo%2Blto-full.tar.zst",
        "29017c37612d28fd705a35f3a435aae23b271eb7d35886ebf0e384954c7f9f0d")
    with archive.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as stream, tarfile.open(fileobj=stream, mode="r|") as t:
        for member in t:
            if not member.isfile():
                continue
            p = P(member.name)
            assert not p.is_absolute() and ".." not in p.parts
            if p.is_relative_to("python/licenses"):
                dest = root / "ThirdParty" / p
            elif p.is_relative_to("python/install"):
                rel = p.relative_to("python/install")
                if str(rel) not in ("bin/python3.13", "lib/libpython3.13.dylib"):
                    if not rel.is_relative_to("lib/python3.13") or any(
                        part in rel.parts for part in ("test","idlelib","ensurepip","site-packages","__pycache__","tkinter","turtledemo")
                    ) or rel.suffix in (".a", ".pyc"):
                        continue
                dest = runtime / rel
            else:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("wb") as dst:
                shutil.copyfileobj(t.extractfile(member), dst)
    (runtime / "bin/python3.13").chmod(0o755)
    copy(P("docs/images/ESResearch.icns"),root/"ESResearch.icns")
    info = dict(CFBundleName="ESResearch",CFBundleDisplayName="ESResearch",
        CFBundleExecutable="ESResearch",CFBundleIdentifier="io.github.muhammedaay.esresearch",
        CFBundleIconFile="ESResearch.icns",CFBundlePackageType="APPL",
        CFBundleShortVersionString="1.0.0",CFBundleVersion="1.0.3",
        CFBundleGetInfoString="ESResearch "+version, NSHighResolutionCapable=True,
        LSMinimumSystemVersion="14.0")
    (root.parent / "Info.plist").write_bytes(plistlib.dumps(info))
    binary = root.parent / "MacOS/ESResearch"
    binary.parent.mkdir()
    subprocess.run(["swiftc","-O","-target","arm64-apple-macos14.0","distribution/Mac.swift","-o",binary],check=True)
    subprocess.run(["codesign","--force","--sign","-",stage],check=True)
    subprocess.run(["codesign","--verify","--strict",stage],check=True)


def windows():
    archive = artifact("embedded.zip",
        "https://www.python.org/ftp/python/3.13.5/python-3.13.5-embed-amd64.zip",
        "7d2650fd9d1b9d002d4a315d5f354247fd6a44f30517c7ef577b08f57a0fb6d9")
    with zipfile.ZipFile(archive) as z:
        z.extractall(runtime)
    (runtime / "python313._pth").write_text("python313.zip\n.\npackages\n../prototype\n", encoding="ascii")
    compiler = P(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([P(".venv/Scripts/python.exe"),"-c",
        "from PIL import Image;import sys;Image.open(sys.argv[1]).save(sys.argv[2],sizes=[(n,n) for n in (16,24,32,48,64,128,256)])",logo,out/"esr.ico"],check=True)
    subprocess.run([compiler,"/nologo","/target:winexe","/platform:x64","/optimize+",
        "/reference:System.Windows.Forms.dll","/win32icon:"+str(out/"esr.ico"),
        "/out:"+str(stage/"ESResearch.exe"),P("distribution/Windows.cs").resolve()],check=True)


# Only version-controlled application material. Exclude review tools and fixtures
# other than the public synthetic scenarios required by the model catalogue.
for f in subprocess.check_output(["git","ls-files","-z"]).decode().split("\0"):
    p = P(f)
    if f.startswith("src/esresearch/"):
        copy(p, site / p.relative_to("src"))
    elif (f.startswith(("fixtures/synthetic/", "prototype/dist/", "ThirdParty/"))
          or f in ("LICENSE","THIRD_PARTY_NOTICES.md","INVENTORY.json","SBOM.cdx.json","CITATION.cff","docs/TEST_RESULTS_Rev_02.md","uv.lock")
          or (p.parent == P("prototype") and p.suffix in (".py",".json")
              and "test" not in p.name and p.name not in ("setup.py","verify.py","review_web.py","package-lock.json","tsconfig.json"))):
        copy(p,root/p)
copy(P("distribution/start.py"),root/"start.py")
# Take installed wheel files from the isolated build venv. Never ship the
# editable .pth file, wheel installer paths, console scripts or local bytecode.
import importlib.metadata as md
components = {}
upstream = {}
for dep in md.distributions(path=[str(venv)]):
    key = dep.name.lower().replace("_","-")
    if key in {"pytest","pygments","pluggy","iniconfig","pip","setuptools","wheel"}:
        continue
    components[key] = dep.version
    for f in dep.files or []:
        if ".." in f.parts or f.is_absolute() or f.suffix in (".pth",".pyc",".pyo") or f.name in (
            "direct_url.json","uv_build.json","uv_cache.json","INSTALLER","RECORD","REQUESTED"
        ) or "__pycache__" in f.parts:
            continue
        if f.parts[0] in ("tests","_pytest") or "tests" in f.parts:
            continue
        copy(venv/f,site/f)
        if f.hash and f.hash.mode == "sha256" and key != "esresearch":
            upstream[site/f] = f.hash.value
assert components["websockets"] == "16.0" and components["numpy"] == "2.5.5"
(root/"components.json").write_text(json.dumps(components,indent=2,sort_keys=True))
windows() if WIN else mac()
for p in root.rglob("*"):
    if p.is_file():
        content = p.read_bytes()
        assert os.fsencode(P.cwd()) not in content, p.name
        if os.fsencode(P.home()) in content:
            # Hosted builds can share a generic profile with upstream CI.
            # Only accept exact upstream wheel bytes on that runner.
            assert os.environ.get("GITHUB_ACTIONS") == "true"
            assert P.home().as_posix().lower() == ("c:/users/runneradmin" if WIN else "/users/runner")
            digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).decode().rstrip("=")
            assert upstream.get(p) == digest, p.name
            print("Unmodified upstream wheel build metadata",p.name)
dest = out/f"ESResearch-{version}-{target}.zip"
with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            z.write(p,p.relative_to(stage.parent))
with zipfile.ZipFile(dest) as z:
    assert z.testzip() is None
print(dest.name,dest.stat().st_size,hashlib.sha256(dest.read_bytes()).hexdigest())
