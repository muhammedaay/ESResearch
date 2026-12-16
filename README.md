<p align="center">
  <img src="docs/images/esresearch.png" alt="ESR logo" width="100">
</p>

<h1 align="center">ESResearch</h1>

**Scientific computing and simulation workbench for electrospinning and fibrous membranes.**

ESResearch connects physical models, numerical experiments, and reproducible scientific records in a local browser-based workbench. It is designed for researchers and engineering students who want to examine the assumptions behind a calculation, not only its output.

<p align="center"><img src="docs/images/morphology-rc2.jpg" alt="ESResearch stochastic morphology studio with a refined synthetic fibre surface, orthogonal voxel slices and numerical statistics" width="900"></p>

*Stochastic morphology studio, captured in the verified RC2 build. The rendered structure is synthetic, not a microscopy image.*

**Version: 1.0.0-rc.2 (pre-release). Scientific core: 0.1.1.** This packaging-only staging copy retains the tested RC2 runtime, scientific source, lockfiles and built browser assets. It has not been independently executed as a newly assembled distribution.

## Scientific scope

| Workspace | What it does |
| --- | --- |
| M-Series | 17 original model outputs covering material balance, solvent affinity, solution observations, electrostatics, deposition, porosity and wetting. |
| G-Series | Linked solution and process calculations (G1), and multilayer membrane design (G2). |
| Calibration | Bounded parameter fitting, sensitivity, uncertainty propagation and separate holdout assessment. |
| S1 — Morphology | Reproducible stochastic capsule structures, voxel grids, section views and connectivity screening. |
| S2 — Electrostatics | Charge-free axisymmetric finite-volume field solutions. |
| S3 — Fiber formation | Four independent methods, including a bounded straight charged-jet boundary-value problem. |
| S4 — Transport | Ideal layered capillaries, saturated diffusion, saturated Stokes flow and finite-droplet Janus path dynamics. |

The workbench uses a Python scientific core, NumPy/SciPy numerical solvers, a local FastAPI service and a React/TypeScript browser interface. The application and the scientific core have separate version numbers.

<p align="center"><img src="docs/images/janus-rc2.jpg" alt="Two synthetic finite-droplet Janus paths with separate arrival times and a shared-inventory plot" width="900"></p>

*Finite-droplet Janus comparison, captured in RC2. The displayed arrival times are predictions for idealized input paths, not experimental evidence of a working water diode.*

## Getting started

Use the versioned ESResearch RC2 source distribution (when published), rather than an old review archive. The distribution includes prebuilt browser assets, hash-locked dependency requirements and verification scripts. It does not include Python, uv, a browser or offline dependency wheels.

Supported targets: **Apple Silicon macOS (arm64)** and **Windows (AMD64)**. Native CPython **3.13.5** and **uv 0.13.13** are the reference prerequisites. No Node installation is needed for normal use. Other architectures and operating systems are not verified targets.

Extract to a fresh, local, user-owned directory. Verify the distribution SHA-256 against the separately published digest before extraction; then check its internal `SHA256SUMS`. Do not install over an existing environment or study directory.

### macOS

From the extracted root in Terminal:

```sh
shasum -a 256 -c SHA256SUMS
uv python find --offline 3.13.5
zsh prototype/setup.command
zsh prototype/verify.command
zsh prototype/launch.command
```

Stop if any step fails. Invoking the scripts through `zsh` also works when an extraction utility has discarded executable permissions.

### Windows

From the extracted root in a standard-user PowerShell session:

```powershell
uv python find --offline 3.13.5
.\prototype\setup.cmd
.\prototype\verify.cmd
.\prototype\launch.cmd
```

Check `$LASTEXITCODE` after each step and stop on failure. The security-test fixtures require permission to create symbolic links; Developer Mode may be needed for **verification**, not normal use. Do not bypass failed security tests or run the workbench elevated as a workaround. See [OFFLINE_SETUP.md](OFFLINE_SETUP.md) for prepared-wheel installation and platform-specific manifest checks. A normal connected installation downloads locked wheels; prepared offline installation needs the matching verified inventory in advance.

### First study

1. Open **Quick start**, select **M05.field** and run a simple field estimate.
2. Read the assumptions, units, applicability warnings and **Method & Literature** entries.
3. Explore a G-Series workflow, generate an S1 synthetic morphology, or run an independent S4 transport example.
4. Export a result and its reproducibility manifest explicitly. Retain the inputs, version, units and warnings.
5. Use **End session** to shut down the local service.

## Documentation

- [Scientific Reference Manual](docs/ESResearch_Scientific_Reference.pdf) — governing equations, assumptions, discretization, model and method reference, numerical evidence.
- [User Manual](docs/ESResearch_User_Manual.pdf) — platform setup, guided studies, exports and troubleshooting.
- [Scientific Presentation](docs/ESResearch_Scientific_Presentation.pdf) — academic overview. The three documents are RC2 review editions, not new experimental validation.
- [Verification summary](docs/VERIFICATION.md) — tested scope and limits.
- [Known limitations](docs/KNOWN_LIMITATIONS.md) — scientific, platform and accessibility boundaries.

## Reproducibility and evidence

The RC2 baseline recorded 849 automated tests (176 core and 673 application) on each reference platform, including prepared physically disconnected installation runs, eight canonical scientific digests, 13 G1 and four G2 local replays, and cross-platform numerical tolerance checks. These are software and numerical verification results, not independent laboratory validation. The Windows disconnected supplementary run was elevated; its connected run used ordinary privileges. These results apply to the frozen RC2 runtime. This documentation/licensing overlay has been checked for byte identity of runtime files, but not rerun on native hosts.

## Local data and safety

The service binds to loopback; it is not intended as a shared web server. Keep the initial session link private. Analysis is temporary by default; explicit save and export operations may write local files. Review exported records before sharing them. Do not expose unpublished measurements, credentials or personal paths. Use an isolated `ES_HOME` for independent studies where appropriate. See [TECHNICAL_NOTES.md](TECHNICAL_NOTES.md) for data roots and rollback precautions.

**Research software, not a laboratory operating procedure.** Results depend on declared input conditions, physical assumptions, model applicability and numerical resolution. A converged calculation does not establish experimental validity. No prediction is a substitute for supervised equipment authorization, safety assessment or independent experimental measurement. ESResearch does not claim to predict all electrospinning instabilities, actual dry-fiber diameters from every jet model, or measured membrane selectivity.

## Citation

Use the repository citation metadata ([CITATION.cff](CITATION.cff)) and cite the exact release used. Cite the underlying primary literature when using a specific physical model. Cite software and any associated experimental data separately. No journal publication or DOI is claimed for ESResearch itself.

## License and contributions

The original project material is licensed under BSD-3-Clause; third-party material remains under its respective terms. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); third-party terms remain separate. Contributions and bug reports should include reproducible synthetic inputs, exact version, platform and relevant warnings. See [CONTRIBUTING.md](CONTRIBUTING.md).
