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
