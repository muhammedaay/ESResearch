"""The only process boundary. No interactivity or implicit downloads."""

import argparse
import sys
from dataclasses import asdict
from pathlib import Path

from ..domain.units import SPECS
from ..models import MODELS
from ..workflows.evaluate import evaluate
from .records import decode, encode, replay, save


def main(argv=None):
    parser = argparse.ArgumentParser(prog="esresearch")
    commands = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("validate", "calculate", "replay"):
        item = commands.add_parser(cmd)
        item.add_argument(
            "path",
            type=Path,
            help="saved run directory" if cmd == "replay" else "input JSON file",
        )
        if cmd == "calculate":
            item.add_argument(
                "--out",
                type=Path,
                required=True,
                help="local directory for new immutable runs",
            )
    commands.add_parser("catalog")
    args = parser.parse_args(argv)
    code = 0
    try:
        if args.cmd == "catalog":
            result = {
                "models": {k: asdict(m.card) for k, m in MODELS.items()},
                "quantities": {k: asdict(s) for k, s in SPECS.items()},
            }
        elif args.cmd == "validate":
            calculation = evaluate(decode(args.path.read_bytes()))
            result = {
                "contract": "valid",
                "outputs": {
                    k: {
                        field: o[field]
                        for field in (
                            "availability",
                            "reason",
                            "support",
                            "limitations",
                            "qualifiers",
                        )
                    }
                    for k, o in calculation["outputs"].items()
                },
            }
            if any(
                o["availability"] in ("invalid", "outside_domain")
                for o in result["outputs"].values()
            ):
                code = 2
        elif args.cmd == "calculate":
            folder = save(args.path.read_bytes(), args.out)
            outputs = decode((folder / "result.json").read_bytes())["calculation"][
                "outputs"
            ]
            result = {
                "run": str(folder),
                "support": {k: v["support"] for k, v in outputs.items()},
                "qualifiers": {k: v["qualifiers"] for k, v in outputs.items()},
                "outputs": {k: v["availability"] for k, v in outputs.items()},
            }
            if any(
                s in ("invalid", "outside_domain") for s in result["outputs"].values()
            ):
                code = 2
        else:
            result = replay(args.path)
            if not result["match"] or result["environment_changes"]:
                code = 3
        sys.stdout.buffer.write(encode(result, True) + b"\n")
        return code
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError) as e:
        sys.stderr.buffer.write(encode({"error": str(e)}) + b"\n")
        return 2
