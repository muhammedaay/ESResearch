# ESResearch 1.0.0-rc.3 · source-only setup

For desktop use follow [the RC3 guide](docs/DESKTOP_RC3.md). The following commands are for developers.

Use a new, short, local user-owned directory with no links, junctions or shared writers. Verify the detached ZIP hash from the trusted release source before extraction. Check SHA256SUMS before setup. Do not install over existing .venv or copy a prior environment or data. Extract on a local drive with space for wheels, source, environment, test scratch and downloads. Only Apple Silicon and Windows amd64 are targets. Both targets have RC2 native evidence; see docs/VERIFICATION.md.

Prerequisites available on PATH before starting are native CPython 3.13.5 and uv (reference 0.13.13). Check with `uv python find --offline 3.13.5`. Put the correct native interpreter directory on PATH if needed. Use approved official installers on a connected host in advance. No automatic interpreter download. Use an ordinary current browser and allow local loopback. No Node needed to run. Start from a fresh terminal free of Python path, proxy, uv index or test overrides. Windows also needs permission to create symlinks for the unmodified security tests.

## Mac · Terminal from extracted root

```sh
shasum -a 256 -c SHA256SUMS || exit 1
zsh prototype/setup.command
zsh prototype/verify.command
zsh prototype/launch.command
```

Check each exit before continuing. Setup acquires verified binary pins directly and installs the local editable core offline. The pinned temporary build backend is removed. Keep this directory in place. For Windows use WINDOWS_OWNER_CHECKLIST.md.

## Prepare a disconnected install on a matching connected machine

Use a separate disposable native 3.13.5 preparation environment with pip (reference 26.3). Supply a new empty directory. On Mac from the source root run

```sh
python3.13 -m pip download --index-url https://pypi.org/simple --only-binary=:all: --no-deps --require-hashes -r prototype/requirements.lock -r prototype/charged-requirements.txt -r prototype/build.lock -r prototype/session.lock -d "$HOME/ES-wheels"
```

On Windows from PowerShell use

```powershell
py -3.13 -m pip download --index-url https://pypi.org/simple --only-binary=:all: --no-deps --require-hashes -r prototype/windows.lock -r prototype/charged-requirements.txt -r prototype/build.lock -r prototype/session.lock -d "$HOME\ES-wheels"
```

Compare each wheel name and SHA256 with INVENTORY.json for the target (35 Mac or 36 Windows). Prepare native interpreter, uv, browser and source separately. The source ZIP does not contain wheels, an OS, an interpreter or caches. Move the complete wheel directory with the checked source. Disconnect network adapters. In another fresh extraction run **instead of online setup**

```sh
zsh prototype/setup.command --offline "$HOME/ES-wheels"
```

or in PowerShell

```powershell
.\prototype\setup.cmd --offline "$HOME\ES-wheels"
```

No index or uv cache fallback. If incomplete, stop, prepare again and use a fresh extraction. Verify, launch and record the disconnected exercises. Network filtering alone cannot certify this gate.

## Optional frontend reproduction

Prebuilt assets are present. To rebuild in a disposable copy only, use Node 24.19.0 and npm 11.17.0 from approved official distributions. Under prototype run `npm ci --no-audit --no-fund --cache ../build-cache`, `npm run build`, `node quality.mjs`. Compare dist against the original manifest. For a prepared offline rebuild on that platform first preserve the complete populated build-cache outside the source. In a separate fresh copy use `npm ci --offline --no-audit --no-fund --cache <absolute-cache-directory>` then build. No dev server is required. Review advisory findings before widening deployment.
