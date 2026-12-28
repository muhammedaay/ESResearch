# Known limitations — RC3 pre-release

- Synthetic models and geometry are not independent laboratory measurements. Numerical verification does not establish experimental predictive validity.
- Solvent-affinity screening is not a universal solubility model; observations alone do not establish viscosity or spinnability.
- Electrostatics assumes a charge-free domain; the straight charged-jet model is bounded and omits whipping and a complete evaporation/solidification model. A wet-jet prediction is not a dry-fiber measurement. Absolute Fridrikh prediction is deferred.
- Morphology is a stochastic capsule model on a finite voxel domain, not SEM reconstruction. A refined display mesh does not refine the scientific grid.
- Diffusion and Stokes studies describe specified saturated geometries. Apparent permeability is resolution and domain dependent. The three-level RC2 comparison is not proof of grid independence.
- Janus calculations use independent idealized cylindrical paths and a finite pinned drop; no general pore-network dynamics, outlet flow, retreat, or experimental water-diode guarantee.
- Calibration depends on the selected model, measurement quality, identifiability and independent holdout design. Do not interpret a successful fit as independent validation.
- Verified target architectures are Apple Silicon macOS and Windows AMD64. Only the source installation requires prepared dependencies. Desktop use requires a browser that allows loopback WebSockets. See [the RC3 addendum](DESKTOP_RC3.md) for signing and session limits. The security verification fixtures require symlink permissions on Windows.
- RC2 on macOS clips portions of the toolbar and assessment text at actual 125% Chrome zoom (960 CSS px viewport) in both themes. VoiceOver app-specific speech evidence is incomplete; Windows human speech confirmation requires an owner record. The owner accepts the zoom issue as a documented limitation for RC2; use 100% browser zoom or a wider effective viewport if controls are clipped. In-app plot zoom is a separate feature, not an accessibility substitute. Human screen-reader coverage remains incomplete; no full accessibility conformance is claimed.
