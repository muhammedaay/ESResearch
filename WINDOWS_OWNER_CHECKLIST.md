# Windows amd64 · optional local verification

RC2. Use a short path on a local NTFS volume. Work without administrator privileges. On managed hosts check native Python and symlink privileges with your administrator. Record blocked symlink tests as failures. Avoid protected or synchronized directories. No MacReplay directory needed. Check the detached digest against the separately received SHA256SUMS, then run in PowerShell from the directory containing the ZIP.

```powershell
$ErrorActionPreference = 'Stop'
$zip = '.\ESResearch_1.0.0-rc.2_Staged_Source.zip'
Get-FileHash $zip -Algorithm SHA256
$root = Join-Path $env:LOCALAPPDATA 'ES RC2 test'
if (Test-Path $root) {throw 'Choose a fresh folder'}
Expand-Archive $zip -DestinationPath $root
Set-Location $root
$files = Get-Content SHA256SUMS -Encoding UTF8
foreach ($line in $files) {
  $h,$p = $line -split '  ',2
  if ((Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -ne $h) {throw $p}
}
if ((Get-ChildItem -Recurse -File -Force).Count -ne ($files.Count + 1)) {throw 'Unexpected files'}
Get-Content CANDIDATE.json
uv --version
uv python find --offline 3.13.5
if ($LASTEXITCODE) {throw 'Check native interpreter'}
.\prototype\setup.cmd
if ($LASTEXITCODE) {throw 'Setup failed'}
.\prototype\verify.cmd
if ($LASTEXITCODE) {throw 'Verification failed'}
$env:ES_HOME = Join-Path $env:LOCALAPPDATA ('ES ölçü ' + [guid]::NewGuid())
.\prototype\launch.cmd --check
if ($LASTEXITCODE) {throw 'Stack failed'}
.\prototype\launch.cmd
if ($LASTEXITCODE) {throw 'Launch failed'}
```

Record the printed Evidence directory before cleanup. Preserve platform.json, uv.log, stack.log, dependencies.log, environment.log, core.xml/log, app.xml/log, science.log and replay.log. Expect rc.2, core 0.1.1, NumPy 2.5.5, SciPy 1.18.1, 176 + 673 passed with zero skips, eight canonical hashes, 13 + 4 exact local replays and three tolerance groups. Retain failure output if the process stops earlier. Do not edit baselines. Record Windows build, browser and GPU driver versions, OS scaling, viewport and keyboard or screen-reader findings.

1. Confirm fragment clears, help opens with keyboard, Tab/Shift+Tab stay inside, Escape restores focus. Check Narrator or NVDA announces title, warning and invalid viscosity. Test both themes at 100% and 125%.
2. Run M05.field, G1 and G2 examples and calibration synthetic preview. Save only explicitly into the isolated directory. Verify single/history exports, integrity, replay and refusal of stale input.
3. In S1 generate and orbit right, pan, zoom, switch layer and cross-section. Compare refined surface with voxel union. Record hardware renderer, frame times and graphics fallback on a separate graphics-disabled browser session. In S2 check plates. In S3 solve a charged jet and retain applicability warnings. In S4 solve diffusion, Stokes and Janus both faces. Compare signed reversal, pressure and event states. Export and inspect ZIP and manifest. Cancel jobs and verify child exit and no stale exports.
4. Check no unsaved analysis files or browser storage, only cache until deliberate actions. End session, confirm listener and worker exit, restart, recheck authorization and saved data. Record failures with sanitized evidence only. Do not capture launch fragments, tokens, usernames or research records.
5. Repeat from a second fresh directory with prepared wheels and physically disconnected networking per OFFLINE_SETUP.md. Replace setup command only. Record disconnect method and time, installation, tests, representative workflows, downloads, closure and restored local settings. Share only sanitized evidence when reporting an issue. Native Mac physical checks follow the same checklist with VoiceOver.
