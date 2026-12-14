import json
from pathlib import Path

import pytest

from esresearch.workflows.evaluate import evaluate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def load():
    def read(name):
        return json.loads(
            (ROOT / "fixtures" / "synthetic" / (name + ".json")).read_text(
                encoding="utf-8"
            )
        )

    return read


@pytest.fixture
def out():
    def run(doc, name):
        return evaluate(doc)["outputs"][name]

    return run
