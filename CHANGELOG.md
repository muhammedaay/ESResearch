# Changelog

## 1.0.0-rc.3 · Standalone desktop and automatic session shutdown

- Bundle an isolated CPython runtime and a native windowless launcher for Windows x64 and Apple Silicon.
- Track authenticated workbench tabs across refresh and temporary disconnects. Close the final tab to end the session. End session remains available.
- Preserve scientific core 0.1.1, all RC2 numerical oracles, the original 849 tests and prior user data locations. Update the application version assertion and add five lifecycle tests.
- Add native build workflows, browser tests and a versioned manual addendum. Historical RC2 guides remain available.

## First public pre-release candidate — 1.0.0-rc.2 (staged)

- 17 scientific model outputs; G1 and G2 linked workflows.
- Calibration workbench with bounded fitting, uncertainty and independent holdout assessment.
- Four simulation studios (12 independent methods), reproducible synthetic morphology, numerical field and transport solvers.
- Local analysis, explicit reproducibility exports and literature/method readers.
- RC1 fixes: representable calibration boundary handling, single-drive-layer Stokes boundary contributions and pinned Janus dense-output state.
- RC2 updates: FastAPI, Starlette, KaTeX, setuptools, Vite and esbuild security-related pins; unchanged scientific core 0.1.1.
- Packaging-only staging: original project license, citation metadata and RC2 documentation. The known 125% macOS clipping remains; no CSS patch applied.

See docs/VERIFICATION.md and docs/KNOWN_LIMITATIONS.md for the exact scope.
