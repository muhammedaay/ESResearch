# ESResearch v1.0.0-rc.3
## Standalone Desktop & Automatic Session Shutdown

This public pre-release brings the electrospinning and membrane workbench to desktop users. The scientific core stays at 0.1.1.

- **[Windows x64](https://github.com/muhammedaay/ESResearch/releases/download/v1.0.0-rc.3/ESResearch-1.0.0-rc.3-Windows-x64.zip)** — choose Extract All, then double-click ESResearch.exe. Keep Resources alongside it.
- **[Apple Silicon](https://github.com/muhammedaay/ESResearch/releases/download/v1.0.0-rc.3/ESResearch-1.0.0-rc.3-macOS-arm64.zip)** — extract in Finder and double-click ESResearch.app on macOS 14 or newer.
- **[Quick start in English](https://github.com/muhammedaay/ESResearch/releases/download/v1.0.0-rc.3/QUICK_START_EN.pdf)** · **[Türkçe hızlı başlangıç](https://github.com/muhammedaay/ESResearch/releases/download/v1.0.0-rc.3/QUICK_START_TR.pdf)**

The desktop ZIPs bundle the runtime and scientific libraries. Use a current browser and allow local loopback connections. First launch can take longer while fonts are indexed. No account or external Python installation is required. The Source ZIP is for developers. Verify downloads against SHA256SUMS.txt.

### What changed

Close the last workbench tab to end a session automatically, typically within 7–10 seconds. The optional End session control ends the session across tabs. Reloads and reconnects have a grace period. Save results and finish downloads first. Closing the last view during a solve ends temporary work. Explicit saves and archived figures remain local.

### Evidence and limits

The 849-test RC2 baseline is extended by five session tests. The 17 models, scientific reference inputs and eight canonical hashes are retained. See [verification](https://github.com/muhammedaay/ESResearch/blob/v1.0.0-rc.3/docs/VERIFICATION.md) and the [manual addendum](https://github.com/muhammedaay/ESResearch/blob/v1.0.0-rc.3/docs/DESKTOP_RC3.md). Numerical checks do not establish laboratory validity. The [known limitations](https://github.com/muhammedaay/ESResearch/blob/v1.0.0-rc.3/docs/KNOWN_LIMITATIONS.md) include zoom and accessibility caveats.

The Windows launcher is unsigned. The Mac app has an ad hoc signature only, without Developer ID or notarization. Operating systems may block first launch. Keep security controls enabled and consult your IT team if blocked. No antivirus certification is claimed.

BSD-3-Clause covers original project material. Keep LICENSE, THIRD_PARTY_NOTICES.md, the ThirdParty tree and runtime terms with each copy. Use and redistribution of the Microsoft components in the Windows package require agreement to the Microsoft Distributable Code terms in Resources/runtime/LICENSE.txt. Keep those components on Microsoft platforms and preserve their notices.

Report issues with a synthetic example, version, operating system and browser. Omit private research data and session URLs.
