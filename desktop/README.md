# ViraLift desktop app (Tauri)

A native Windows / macOS app around the web app (`web/` + `frontend/`, see
`docs/WEB_APP.md`). Users install it once; after that it updates itself.

```
desktop/
  src-tauri/          Rust shell: window, starts the engine, updater
  backend/            PyInstaller entry + spec for the engine (python -m web, frozen)
  scripts/            fetch_blast.py (bundles tblastn), smoke_backend.py
  splash/             the page shown while the engine starts
  build/              (generated) backend/ and blast/, bundled as resources
```

## How it works

1. The app picks a free port and starts `resources/backend/viralift-server`
   with `resources/blast` (NCBI BLAST+ 2.16.0 `tblastn`, as in Docker) first on
   `PATH`. A splash shows until the engine answers, then the window loads the UI
   from it.
2. The engine keeps your data in the per-user folder
   (`~/Library/Application Support/ViraLift`, `%APPDATA%\ViraLift`), never in the
   app, so an update or reinstall keeps alias configs, references and settings.
3. Downloads (FASTA, TSV) go to your Downloads folder.
4. The engine watches its stdin and exits as soon as the app is gone, even
   after a crash. Its log: `~/Library/Logs/vn.edu.vinuni.viralift/backend.log`
   on macOS, `%LOCALAPPDATA%\vn.edu.vinuni.viralift\logs\backend.log` on Windows.
5. Once the UI is up, the app checks
   `https://github.com/cookingminh/viralift/releases/latest/download/latest.json`.
   When a newer version is out it asks; **Update now** downloads, verifies the
   signature, installs and restarts.

## Release

1. Set the same version in `pyproject.toml` and `frontend/package.json`, and
   list the changes in `WHATS_NEW.md` (one `- ` line each). The release page
   shows them above `release-template.md`; the update prompt in the app shows
   the same list as plain text.
2. Merge, then `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. `.github/workflows/desktop.yml` builds macOS (Apple silicon and Intel) and
   Windows, smoke-tests the frozen engine, and publishes the GitHub release
   with the installers and `latest.json`. Installed apps see it on next launch.

`Actions → Desktop app → Run workflow` builds the same as a **draft** release,
to try installers before anyone gets the update.

### One-time setup

- Repository secrets: `TAURI_SIGNING_PRIVATE_KEY` (the private key file's
  contents) and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` (empty for the key that
  was generated without a password). Keep a backup of the key: installed apps
  only accept updates signed with it, and the public half is in
  `src-tauri/tauri.conf.json`.
- The updater downloads `latest.json` and the installers anonymously, so the
  releases must be public. With a private repository, publish releases to a
  public one and point `plugins.updater.endpoints` at it.

### Not code-signed

- macOS: ad-hoc signed. First launch: open ViraLift, then **System Settings →
  Privacy & Security → Open Anyway**. If macOS says the app “is damaged”, run
  `xattr -cr /Applications/ViraLift.app` once.
- Windows: SmartScreen shows “Windows protected your PC” → **More info → Run
  anyway**, once.

## Build locally

Needs Python 3.11, Node 22, Rust (stable) and, on Linux, the Tauri system
packages (`libwebkit2gtk-4.1-dev` …).

```bash
cd frontend && npm ci && npm run build && cd ..
pip install -r web/requirements.txt pyinstaller
pyinstaller desktop/backend/viralift-server.spec --distpath desktop/build --workpath desktop/build/.pyi --noconfirm
python desktop/scripts/fetch_blast.py            # or --from "$(which tblastn)"
python desktop/scripts/smoke_backend.py
cd desktop && npm ci && npx tauri build           # installers in src-tauri/target/release/bundle
```

Updater artifacts are only signed when `TAURI_SIGNING_PRIVATE_KEY` is set; a
local build without it fails at that step, so set it, or build with
`npx tauri build --config '{"bundle":{"createUpdaterArtifacts":false}}'`.

Developing the shell against a running engine: start `python -m web`, then
`VIRALIFT_BACKEND_URL=http://127.0.0.1:8765 npx tauri dev`.
