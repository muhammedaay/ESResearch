"""Render the public model catalogue from the same immutable cards used at runtime."""

import sys
from pathlib import Path

from esresearch.domain.units import REGISTRY_VERSION, SPECS
from esresearch.models import MODELS


def render():
    lines = [
        "# Model cards • Phase 01",
        "",
        "Catalogue v1.1.0. Each output has its own model revision. Input support is evaluated separately from model class and calibration. See [contract](../CONTRACT.md). Input roles and units appear below. Read the input contract for alternatives and censoring rules. All observations in the examples are synthetic.",
        "",
    ]
    for key, model in MODELS.items():
        c = model.card
        lines.extend(
            [
                f"## {key} · v{c.version}",
                "",
                "`" + c.equation + "`",
                "",
                "- Output unit `" + c.unit + "`",
                f"- Evidence class `{c.evidence.value}`",
                f"- Calibration `{c.calibration.value}`",
                f"- Source or derivation — {c.reference}",
                f"- Conditions and limits — {c.assumptions}",
                f"- Reference checks — {c.tests}",
                "",
            ]
        )
    lines.extend(
        [
            f"## Quantity registry · v{REGISTRY_VERSION}",
            "",
            "| Kind | Basis or state | SI | Accepted input labels |",
            "|---|---|---|---|",
        ]
    )
    for key, s in SPECS.items():
        lines.append(f"| `{key}` | `{s.basis}` | {s.si} | {', '.join(s.units)} |")
    lines.extend(
        [
            "",
            "µ and μ can replace the micro prefix u. Unicode squared and cubed are accepted. In g/dL the denominator is exactly 100 mL of final solution. Percent and fraction are explicitly different input labels.",
            "",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    dest = Path(__file__).resolve().parents[1] / "docs" / "model_cards" / "v1.1.0.md"
    if "--check" in sys.argv:
        if dest.read_text(encoding="utf-8") != render():
            raise SystemExit("Model card drift")
    else:
        dest.write_text(render(), encoding="utf-8", newline="\n")
