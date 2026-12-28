# ESResearch desktop · user manual addendum 1.0.0-rc.3

This addendum replaces the setup and shutdown directions in the RC2 manuals. The scientific core remains 0.1.1. Use the [release assets](https://github.com/muhammedaay/ESResearch/releases/tag/v1.0.0-rc.3). Choose the desktop ZIP for your system. Source archives require development tools.

| Computer | Opening the application |
| --- | --- |
| Windows x64 | Right-click the ZIP, choose **Extract All** in a short local path under your user folder and double-click **ESResearch.exe**. Keep **Resources** beside it. |
| Apple Silicon, macOS 14+ | Expand the ZIP in Finder. Move the entire **ESResearch.app** into a local folder you own and double-click it. |

No terminal or system Python is required. Keep your usual browser and loopback connections enabled. The Windows launcher targets current x64 Windows with the system .NET Framework and Universal C Runtime. See [CPython embedding requirements](https://docs.python.org/3.13/using/windows.html#the-embeddable-package). It has no publisher signature. The Mac app is signed ad hoc without Developer ID or notarization. If blocked, keep protections in place and contact your institution's IT team. Do not run as administrator.

## Try the workbench

1. Wait for the default browser. The first start indexes fonts. Keep the launch URL private.
2. In M05.field use 12 kV across 15 cm and select **Run**. Expect 80,000 V/m for the nominal average field. For spatial variation see S2 and its boundary conditions.
3. Choose **Export**, then **Download export ZIP** for the PDF, SVG and reproducibility manifest. Wait until downloads complete. Check units, assumptions and warnings before sharing.
4. Use **New tab** inside ESResearch for another view of the same session. Reloading can reset unsaved form state. Each separate launch has an independent service.
5. Close the final application tab or window. Allow about 7–10 seconds under ordinary conditions. **End session** is optional and ends the whole session, including other tabs. On Mac, Quit also requests shutdown.

Closing during a calculation cancels temporary work at shutdown. Pending requests may take longer to drain. A figure already archived can survive a closed tab even if the browser download does not complete. Save or export first. A new session cannot restore temporary studies. Explicit saves, figures and the font cache use %LOCALAPPDATA%\ESResearch\v1 on Windows or ~/Library/Application Support/ESResearch/v1 on Mac. Browser downloads follow browser settings.

## If the workbench does not open

Check the extracted folder, write permissions, free disk space and default browser. A launch without any authenticated tab expires after two minutes of serving. If an expired link, a discarded tab or an extended connection outage ends a session, relaunch the application. Do not share session links. Report the OS, browser, release and steps with synthetic inputs through [GitHub Issues](https://github.com/muhammedaay/ESResearch/issues). Remove personal paths, identifiers and research data.

## Lifecycle and packaging notes

RC2 kept listening after tab closure because the server awaited an explicit quit request. RC3 retains the single-use launch ticket. Each authenticated tab opens a same-origin WebSocket with a first-message credential and per-tab session storage. The event loop makes one irreversible shutdown decision after the last connection. Page events speed up detection. Visibility changes and JavaScript timer frequency do not govern presence.

A normal departure starts a seven-second grace period. Unmarked disconnections get nine seconds for reconnection. A silent peer can take a protocol ping interval of 12 seconds plus a 45-second timeout before disconnection. After a clock gap over three seconds, an outstanding deadline receives at least 24 seconds for recovery. A browser that discards a tab and drops the socket can look like a crash. Reconnection during grace cancels expiry. Closing the launcher pipe or requesting quit bypasses grace. The shared shutdown path clears temporary studies and reaps simulation subprocesses before Uvicorn drains requests with a 30-second timeout.

The desktop folders pair small native launchers with isolated CPython 3.13.5 and pinned wheels. Unlike single-file extraction this keeps libraries, fonts, source fingerprints and worker interpreter paths stable. A frozen executable would require additional worker dispatch and data hooks. The packaged interpreter runs the same Python entry point and dependency checks as source installations.

For reproduction see [the workflow](../.github/workflows/desktop.yml). Build on the target architecture with the pinned setup environment and a separate kit using distribution/tools.txt. PyInstaller and Nuitka were considered. Keeping the isolated interpreter preserves subprocess entry points and runtime source hashing without bootstrap or resource-discovery hooks. The builder checks interpreter archive digests and copies allow-listed resources, metadata and licenses. Test only the extracted ZIP. See [verification](VERIFICATION.md) for measured results and limitations.
