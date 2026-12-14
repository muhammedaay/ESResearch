# Execution evidence • Phase 01 Rev_02

11 December 2026. Developer-run Linux x86-64 checks. Independent verification remains pending.

## Environment

CPython 3.13.5, Linux 6.18.64, uv 0.13.13, esresearch 0.1.1, Pint 0.26.2, flexcache 0.3, flexparser 0.4, platformdirs 4.14.10, typing-extensions 4.16.0 and pytest 9.2.0. The Windows-only colorama dependency was not installed on Linux. The source checkout and installed wheel reported the same package code digest.

| SHA-256 scope | Digest |
|---|---|
| Preserved Rev_01 ZIP | `63eadf9291cbd862dcc3bfadfc9f5178e507aa6ab2efef0eb722885110f1301d` |
| Package Python code, canonical file digest map | `43f7192c25a9a07d7fee2fcbdc388ab077709f72722cddf90a9ea589c9160859` |
| uv.lock | `2f9dba653077739945a26295b69f49fc88e46a5b81a95f012264d101fdc7a2b8` |
| requirements.txt | `c46fdc7f38e08563ecf60196746839394a524a83d50c3a6812f0609a09e27e04` |
| requirements-dev.txt | `129e01f023a27defc4c678dfc73985026b62e7c20ef5a57a0bcc0e4b36135d45` |

## Results

| Check | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Rev_01 baseline before edits | 106 | 0 | 0 |
| Original Phase 01 T01–T29 subset | 36 | 0 | 0 |
| New regression subset | 70 | 0 | 0 |
| Rev_02 full suite from extracted source | 176 | 0 | 0 |
| Same suite from installed wheel | 176 | 0 | 0 |
| CLI validate, calculate and replay per installation | 8 | 0 | 0 |

Counts overlap. The complete suite has 176 unique pytest items. No xfails, xpasses or collection errors. All 17 catalogue entries were present and the generated cards matched the committed rendering. Ruff 0.17.7 passed lint and format checks for 31 Python files after import ordering and dictionary style corrections.

The source install used a freshly extracted project, locked dependencies and an isolated environment. A new wheel was built from the source distribution. A second environment installed hash-checked dependencies, then the wheel with dependency resolution disabled. The import path was checked under site-packages. The dependency compatibility check passed. The command sequence below uses Linux shell syntax from the project root with a populated cache.

```sh
uv lock --check --offline
uv sync --locked --offline --python 3.13
.venv/bin/python -m pytest -q tests/reference
.venv/bin/python -m pytest -q tests/*/test_review*.py
.venv/bin/python tools/check_targets.py
uv build --offline --out-dir ../dist
uv venv --python 3.13 ../wheel
uv pip install --offline --python ../wheel/bin/python --require-hashes -r requirements-dev.txt
uv pip install --offline --python ../wheel/bin/python --no-deps ../dist/*.whl
uv pip check --offline --python ../wheel/bin/python
../wheel/bin/python tools/check_targets.py
```

## Captured source run

```text
Host ('Linux', 'x86_64') 3.13.5
Development host only. Not a target verification.
........................................................................ [ 40%]
........................................................................ [ 81%]
................................                                         [100%]
176 passed in 2.57s
checks.json d2d9a7e33bb2361774bf035a75cfef5079b0a532ca18826ccd2a38a9857f0ff7
checks_window.json 9a7b42c1d3adbf8ab7bc955337c8ca6507b5a6431aadf3146be6b770dd458bf1
jet.json 5303ae921a76f83e9fa9b44fbf579f6d5dce4c99d14a784996c3e52fa89c4c06
mat.json 2fd2f2e99866362387ea314bde52beb76112a95f4d791b81b924bd79b4709871
pair.json 006213a726406175f6066358e6e84069904a7f8889acf1a38e8458db80671e11
partial.json 08618782a61fd4a24c7059710bd4742d42156a60cfc435475f3f76787ce94007
pressure.json 489e88b1dcb3da132bf980d3803826c13d7c11ea7900f0800500d2dbae81987d
solution.json 354a0fc29dd6012745a6e296e2ec2008a74acf6c1c5dbccb8cbbc8b9d855d8d6
```

## Captured wheel run

```text
Host ('Linux', 'x86_64') 3.13.5
Development host only. Not a target verification.
........................................................................ [ 40%]
........................................................................ [ 81%]
................................                                         [100%]
176 passed in 2.56s
checks.json d2d9a7e33bb2361774bf035a75cfef5079b0a532ca18826ccd2a38a9857f0ff7
checks_window.json 9a7b42c1d3adbf8ab7bc955337c8ca6507b5a6431aadf3146be6b770dd458bf1
jet.json 5303ae921a76f83e9fa9b44fbf579f6d5dce4c99d14a784996c3e52fa89c4c06
mat.json 2fd2f2e99866362387ea314bde52beb76112a95f4d791b81b924bd79b4709871
pair.json 006213a726406175f6066358e6e84069904a7f8889acf1a38e8458db80671e11
partial.json 08618782a61fd4a24c7059710bd4742d42156a60cfc435475f3f76787ce94007
pressure.json 489e88b1dcb3da132bf980d3803826c13d7c11ea7900f0800500d2dbae81987d
solution.json 354a0fc29dd6012745a6e296e2ec2008a74acf6c1c5dbccb8cbbc8b9d855d8d6
```

## Negative controls and limitations

- The original implementation reproduced the three reported problems in synthetic probes. Assumed declarations allowed percentages, a false conditioning flag allowed four dry outputs and an empty history gave zero. These cases now have explicit regression tests.
- A real saved synthetic checks run created by Rev_01 was read with Rev_02. The CLI returned expected exit 3, match=false, schema 1.0.0 to 1.1.0, and changes to code digest, package and lock. Tampering and policy drift tests also passed. Exact replay requires the original release. This is a sensitivity check, not an integrity failure.
- Initial offline setup lacked cached pytest and resolver metadata. Fetching the pinned packages and preserving the lock except for the project version resolved setup. Clean local installs then passed with uv offline. Network isolation was also tested by intercepting socket connections and DNS in a persistence test. The host was not physically disconnected.
- Apple Silicon and Windows native execution were not attempted. They are outstanding review tasks, not skipped pytest items. No private observations were used, and no empirical model accuracy, authorization or real-world independence was tested.
