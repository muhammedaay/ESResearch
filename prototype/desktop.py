"""Shared workbench entry. Keep release metadata outside scientific records."""

import os
import json
import sys
import platform
from pathlib import Path
from importlib.metadata import version

HERE = Path(__file__).resolve().parent
APP_VERSION = json.loads((HERE / "package.json").read_text("utf-8"))["version"]


def home(system, env, user):
    if env.get("ES_HOME"):
        return Path(env["ES_HOME"]).expanduser()
    if system == "win32":
        return Path(env["LOCALAPPDATA"]) / "ESResearch" / "v1"
    if system == "darwin":
        return user / "Library" / "Application Support" / "ESResearch" / "v1"
    raise RuntimeError("Unsupported host")


def check():
    machine = platform.machine().lower()
    if (sys.platform, machine) not in {
        ("darwin", "arm64"),
        ("win32", "amd64"),
    } or platform.python_version() != "3.13.5":
        raise SystemExit("Use native Python 3.13.5 on Apple Silicon or Windows amd64.")
    for name, expected in [
        ("esresearch", "0.1.1"),
        ("numpy", "2.5.5"),
        ("scipy", "1.18.1"),
    ]:
        if version(name) != expected:
            raise SystemExit("Unexpected " + name + " version. Use the pinned setup.")
    if not (HERE / "dist/index.html").is_file():
        raise SystemExit("Missing built frontend.")


def main():
    if os.name == "posix":
        os.umask(0o077)
    check()
    root = home(sys.platform, os.environ, Path.home())
    if not root.is_absolute() or ".." in root.parts:
        raise SystemExit("Use an absolute ES_HOME without parent components.")
    cache = root / "FontCache"
    if any(
        p.is_symlink() or p.is_junction() or (p.exists() and not p.is_dir())
        for p in (cache, *cache.parents)
    ):
        raise SystemExit("Use a dedicated local directory without links or junctions.")
    os.environ.update(ES_HOME=str(root), MPLCONFIGDIR=str(cache))
    # Matplotlib can spend most of the first export enumerating system fonts.
    # Initialize its native cache before starting the HTTP request lifecycle.
    from matplotlib import font_manager

    if not font_manager.fontManager.ttflist:
        raise SystemExit("No fonts available for scientific figures.")
    if sys.argv[1:] == ["--check"]:
        import numpy, scipy, matplotlib, fastapi, uvicorn, esresearch

        print(
            "ESResearch",
            APP_VERSION,
            "core",
            version("esresearch"),
            "NumPy",
            numpy.__version__,
            "SciPy",
            scipy.__version__,
            "Python",
            platform.python_version(),
            platform.machine(),
        )
        return
    import server

    server.main()


if __name__ == "__main__":
    main()
