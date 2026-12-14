"""Run on each intended host. Reports the local OS, architecture and tested interpreter."""

import json
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]


def call(*args):
    return json.loads(
        subprocess.check_output([sys.executable, "-m", "esresearch", *args], cwd=root)
    )


def main():
    machine = platform.machine().lower()
    target = (platform.system(), machine)
    print("Host", target, platform.python_version(), flush=True)
    if target not in {("Darwin", "arm64"), ("Windows", "amd64"), ("Windows", "x86_64")}:
        print("Development host only. Not a target verification.", flush=True)
    subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=root, check=True)
    subprocess.run(
        [sys.executable, "tools/render_cards.py", "--check"], cwd=root, check=True
    )
    catalog = call("catalog")
    examples = sorted((root / "fixtures" / "synthetic").glob("*.json"))
    if len(examples) != 8 or len(catalog["models"]) != 17:
        raise SystemExit("Unexpected release inventory")
    with TemporaryDirectory() as dest:
        for example in examples:
            call("validate", example)
            result = call("calculate", example, "--out", dest)
            replay = call("replay", result["run"])
            if not replay["match"] or not replay["exact_science_hash"]:
                raise SystemExit("Replay mismatch")
            record = json.loads((Path(result["run"]) / "result.json").read_bytes())
            if replay["environment_changes"] or set(result["support"].values()) - {
                "teaching_only",
                "not_applicable",
            }:
                raise SystemExit("Unexpected drift or example qualification")
            print(example.name, record["science_sha256"], flush=True)


if __name__ == "__main__":
    main()
