# Verification · 1.0.0-rc.3 desktop

Application and test scope are separate from the historical RC2 record below. The source tree for the scientific core, tests under tests/, fixtures, uv.lock, equations and model cards is unchanged from fab5b86. The RC2 application version assertion was advanced and five lifecycle tests were added.

| Check | macOS Apple M4 arm64 | Windows x64 |
| --- | --- | --- |
| RC3 source suite | 176 core + 678 application, no failures or skips | 176 core + 678 application, no failures or skips |
| Science | 8 canonical hashes, 13 G1 and 4 G2 exact replays, all three comparison groups | Same checks passed |
| Extracted archive | Native application, Chrome and automated WebKit | Native executable, Chrome and Edge on Windows Server 2025 |

The local Mac reproduced 849/849 tests on the pre-change checkout. RC3 verification used CPython 3.13.5, NumPy 2.5.5, SciPy 1.18.1 and core 0.1.1. Relative tolerances remain 1e−12 analytical, 1e−9 PDE and 1e−6 adaptive. [Native Windows build and test steps](https://github.com/muhammedaay/ESResearch/actions/runs/52307592419) include the runtime and launcher.

### Scientific and lifecycle probes

The extracted packages ran M05.field at 80,000 V/m, synthetic G1 and all four G2 outputs, calibration, S1 mask equality, S2 convergence, S3 dry diameter and charged subprocess, and S4 reverse arrival at 153.055517 µs. PDF and SVG downloads and the manifest matched archived files byte for byte. The manual quit control remained functional. Production launch opens the default browser. For automation the same launcher passes the private launch URL via a pipe to an isolated browser instead. Tests used temporary Unicode folders and blocked external page requests.

Last-tab and last-window checks require launcher exit, descendant exit and refusal of TCP connections. Further checks cover reload, two tabs, background activity, a forced transport reset, independent instances, killing a dedicated test browser, closing during a native solve and export, invalid startup, ticket reuse, bad WebSocket credentials, unexpected origins and unauthorized quit.

### Packaged shutdown timing

| Extracted ZIP | Chrome cycles | Minimum / median / maximum (s) | Additional browser | End session (s) |
| --- | ---: | ---: | --- | ---: |
| Local M4, macOS 27.2.1 | 20/20 | 7.242 / 7.345 / 7.383 | Playwright WebKit 26.0, 9.338 s | 0.456 |
| Windows Server 2025 x64 | 20/20 | 7.214 / 7.270 / 7.334 | Microsoft Edge 159, 7.347 s | 0.336 |

Times start immediately before closing the page or browser context and stop after process exit. The separate TCP refusal probe is excluded. Chrome 159 was used on both platforms. WebKit and Edge were single additional cycles. A dedicated Chrome crash took 7.261 s on Mac and 9.255 s on Windows. Closing during the charged solve took 7.348 s and 7.306 s respectively. Closing at export took 7.402 s and 7.334 s with the archived figures intact. Mac application Quit with a connected tab released the service in 0.633 s.

The first Mac run completed all 20 application shutdown checks but Playwright 1.56 stalled closing its own browser. That driver was stopped. The table uses the complete clean rerun with 1.66.1. A further Mac study run with a system-only PATH and no development environment passed. The initial hosted builds exposed checkout newline conversion, mismatched archive selection, compiler path handling and generic runner paths embedded in upstream binaries. Checkouts now preserve exact bytes and generic runner paths are accepted only in files matching the original wheel RECORD.

[Windows build job](https://github.com/muhammedaay/ESResearch/actions/runs/52308828695/job/161773947654) on cdb7371 built and exercised the distributed Windows ZIP. The distributed Mac ZIP was built and tested locally on Apple Silicon. The hosted Mac job is a separate replication attempt. Later verification text and checksum edits do not change executable inputs. Use SHA256SUMS.txt for the release assets and SHA256SUMS for the extracted source.

### Limits

Wake recovery and startup expiry use simulated clocks. There was no physical sleep or fresh physically disconnected RC3 campaign. A dropped browser process, discarded tab and prolonged network interruption can all result in session loss. WebKit is engine coverage only. Safari automation was unavailable and the Firefox automation build failed to initialize its profile. No claim is made for these browsers, a physical Windows workstation, institution-specific security policies, or clinical or laboratory validity.

---

# Verification — RC2 baseline

Frozen candidate: `8461433c2f8771143eef608a0e5aa50b0b9375e7` (application `1.0.0-rc.2`, scientific core `0.1.1`). Evidence dated 14–15 December 2026. This is a sanitized baseline summary; a new runtime build requires its own final evidence and identification. This staging package retains all RC2 runtime and test files byte-for-byte; the newly assembled ZIP has not been run on native hosts.

| Platform/run | Core | Application | Failures / skips |
|---|---:|---:|---:|
| Apple M4 arm64, connected | 176 | 673 | 0 / 0 |
| Apple M4 arm64, physically disconnected | 176 | 673 | 0 / 0 |
| Windows AMD64, connected standard user | 176 | 673 | 0 / 0 |
| Windows AMD64, physically disconnected elevated terminal | 176 | 673 | 0 / 0 |

Original Windows runs had eight `WinError 1314` errors while creating symlink fixtures. These failed before the security assertions. After permission was enabled, all tests passed; the original evidence remains in the private audit archive. Mac's first disconnected runner lost an execute bit during extraction; invoking the original script through zsh recovered the browser run without modifying the candidate. Neither event is an application or empirical validation claim.

Reference stack: CPython 3.13.5, uv 0.13.13, NumPy 2.5.5, SciPy 1.18.1. All eight canonical digests and 13 G1 + four G2 local replays passed. Cross-host relative tolerances: analytic 1e-12, PDE 1e-9, adaptive 1e-6; discrete outcomes and zeros are exact. Same-stack local identity is distinct from cross-host numerical agreement. Sixty historical synthetic Mac browser outputs matched the RC2 baseline. Hardware and browser behavior were sampled, not certified on every device.

The RC2 dependency assessment cleared all 19 previously recorded advisory ranges; Five dependency scans dated 14 December 2026 reported zero advisories; no new authoritative scan was executed during packaging. Refresh before publication to check for new advisories. No empirical validation, security certification or WCAG conformance is claimed. See the limitations document for remaining interface and accessibility checks.
