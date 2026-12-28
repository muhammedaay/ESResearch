<p align="center">
  <img src="docs/images/esresearch.png" alt="ESR logo" width="100">
</p>

<h1 align="center">ESResearch</h1>

**Scientific computing and simulation workbench for electrospinning and fibrous membranes.**

ESResearch connects physical models, numerical experiments, and reproducible scientific records in a local browser-based workbench. It is designed for researchers and engineering students who want to examine the assumptions behind a calculation, not only its output.

<p align="center"><img src="docs/images/morphology-rc2.jpg" alt="ESResearch stochastic morphology studio with a refined synthetic fibre surface, orthogonal voxel slices and numerical statistics" width="900"></p>

*Stochastic morphology studio, captured in the verified RC2 build. The rendered structure is synthetic, not a microscopy image.*

**Desktop pre-release 1.0.0-rc.3 · Scientific core 0.1.1**
The portable editions include the interpreter, numerical libraries, fonts and built workbench. Use an up-to-date browser on the same computer.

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

[Open the RC3 release](https://github.com/muhammedaay/ESResearch/releases/tag/v1.0.0-rc.3) and choose the ZIP that matches your computer. Only packages listed under **Assets** are available. The desktop editions run locally without installing Python, uv, Node or Git.

### Windows x64

1. Download **ESResearch-1.0.0-rc.3-Windows-x64.zip**. Right-click it and select **Extract All** into a local folder you own.
2. Open the extracted ESResearch folder and double-click **ESResearch.exe**. Keep the Resources folder beside it.
3. Wait for the default browser. Indexing fonts can delay the first start. Keep the launch link private.

### Apple Silicon Mac

Open **ESResearch-1.0.0-rc.3-macOS-arm64.zip** in Finder. Move **ESResearch.app** to a local folder you own and double-click it. Use macOS 14 or later. The build has a local ad hoc signature only. It has no Developer ID signature or Apple notarization.

The Windows executable has no publisher signature. If your system blocks either package, leave security protections enabled and ask your IT administrator. See the [desktop addendum](docs/DESKTOP_RC3.md) for data locations and troubleshooting. For a **source** installation use [OFFLINE_SETUP.md](OFFLINE_SETUP.md) and the [Windows verification checklist](WINDOWS_OWNER_CHECKLIST.md).

### First study

1. Open **Quick start**, select **M05.field** and run a simple field estimate.
2. Read the assumptions, units, applicability warnings and **Method & Literature** entries.
3. Explore a G-Series workflow, generate an S1 synthetic morphology, or run an independent S4 transport example.
4. Export a result and its reproducibility manifest explicitly. Retain the inputs, version, units and warnings.
5. Finish downloads and close the last workbench tab. The service exits automatically. **End session** stops all tabs in that session immediately.

## Documentation

- [RC3 user manual addendum](docs/DESKTOP_RC3.md) supersedes the RC2 setup and shutdown instructions.

- [Scientific Reference Manual](docs/ESResearch_Scientific_Reference.pdf) — governing equations, assumptions, discretization, model and method reference, numerical evidence.
- [User Manual](docs/ESResearch_User_Manual.pdf) — platform setup, guided studies, exports and troubleshooting.
- [Scientific Presentation](docs/ESResearch_Scientific_Presentation.pdf) — academic overview. The three documents are RC2 review editions, not new experimental validation.
- [Verification summary](docs/VERIFICATION.md) — tested scope and limits.
- [Known limitations](docs/KNOWN_LIMITATIONS.md) — scientific, platform and accessibility boundaries.

## Reproducibility and evidence

The RC2 baseline recorded 849 automated tests (176 core and 673 application) on each reference platform, including prepared physically disconnected installation runs, eight canonical scientific digests, 13 G1 and four G2 local replays, and cross-platform numerical tolerance checks. These are software and numerical verification results, not independent laboratory validation. The Windows disconnected supplementary run was elevated; its connected run used ordinary privileges. These results apply to the frozen RC2 runtime. See the separate [RC3 verification record](docs/VERIFICATION.md) and the release checksums for this build.

## Local data and safety

The service binds to loopback; it is not intended as a shared web server. Keep the initial session link private. Analysis is temporary by default; explicit save and export operations may write local files. Review exported records before sharing them. Do not expose unpublished measurements, credentials or personal paths. Use an isolated `ES_HOME` for independent studies where appropriate. See [TECHNICAL_NOTES.md](TECHNICAL_NOTES.md) for data roots and rollback precautions.

**Research software, not a laboratory operating procedure.** Results depend on declared input conditions, physical assumptions, model applicability and numerical resolution. A converged calculation does not establish experimental validity. No prediction is a substitute for supervised equipment authorization, safety assessment or independent experimental measurement. ESResearch does not claim to predict all electrospinning instabilities, actual dry-fiber diameters from every jet model, or measured membrane selectivity.

## Citation

Use the repository citation metadata ([CITATION.cff](CITATION.cff)) and cite the exact release used. Cite the underlying primary literature when using a specific physical model. Cite software and any associated experimental data separately. No journal publication or DOI is claimed for ESResearch itself.

## License and contributions

The original project material is licensed under BSD-3-Clause; third-party material remains under its respective terms. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); third-party terms remain separate. Contributions and bug reports should include reproducible synthetic inputs, exact version, platform and relevant warnings. See [CONTRIBUTING.md](CONTRIBUTING.md).
