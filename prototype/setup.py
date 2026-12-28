"""Fresh installation with the original wheel pins and a temporary build backend."""

import argparse, sys, os, subprocess, tempfile, platform
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--offline", type=Path, metavar="ABSOLUTE_WHEEL_DIRECTORY")
wheels = parser.parse_args().offline
windows = sys.platform == "win32"
if (
    platform.python_version() != "3.13.5"
    or (sys.platform, platform.machine().lower())
    not in {("win32", "amd64"), ("darwin", "arm64")}
    or Path(sys.prefix).resolve() != Path(".venv").resolve()
):
    raise SystemExit("Expected fresh native Python 3.13.5 in .venv")
if wheels and (not wheels.is_absolute() or not wheels.is_dir()):
    raise SystemExit("Supply the absolute path of the prepared wheel directory")


def pip(*args):
    subprocess.run(
        ["uv", "--no-cache", "pip", args[0], "--python", sys.executable, *args[1:]],
        check=True,
    )


lock = "windows.lock" if windows else "requirements.lock"
origin = (
    ["--offline", "--no-index", "--find-links", str(wheels)]
    if wheels
    else ["--default-index", "https://pypi.org/simple"]
)
pip(
    "install",
    "--only-binary",
    ":all:",
    "--require-hashes",
    "-r",
    "prototype/" + lock,
    "-r",
    "prototype/charged-requirements.txt",
    "-r",
    "prototype/build.lock",
    "-r",
    "prototype/session.lock",
    *origin,
)
pip(
    "install", "--no-deps", "--offline", "--no-index", "--no-build-isolation", "-e", "."
)
pip("uninstall", "--offline", "setuptools")
pip("check", "--offline")
with tempfile.TemporaryDirectory() as temp:
    subprocess.run(
        [sys.executable, "prototype/desktop.py", "--check"],
        env=dict(os.environ, ES_HOME=str(Path(temp).resolve())),
        check=True,
    )
print("Setup complete. Run prototype/verify." + ("cmd" if windows else "command"))
