import hashlib
import json
import re
import service
from esresearch.adapters.records import make_record, fingerprint
from importlib.metadata import version
from pathlib import Path

root=service.ROOT
expected=dict(re.findall(r"^([a-z_]+\.json) ([a-f0-9]{64})$", (root/"docs/TEST_RESULTS_Rev_02.md").read_text(),re.M))
assert len(expected)==8
for name, digest in expected.items():
    raw=(root/"fixtures/synthetic"/name).read_bytes()
    actual=service.record(raw)
    reference=make_record(raw)
    assert actual["science_sha256"]==reference["science_sha256"]==digest
    assert actual["calculation"]==reference["calculation"]
    print(name,digest)
f=fingerprint()
print(json.dumps(f,indent=2))
assert f["code_sha256"]=="43f7192c25a9a07d7fee2fcbdc388ab077709f72722cddf90a9ea589c9160859"
assert f["release_lock_sha256"]==hashlib.sha256((root/"uv.lock").read_bytes()).hexdigest()
for name,v in re.findall(r"^([\w-]+)==([\d.]+) \\",(root/"requirements-dev.txt").read_text(),re.M):
    assert version(name)==v,(name,v)
print("All eight service records and core dependencies match.")
