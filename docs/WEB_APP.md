# ViraLift web app (React + FastAPI)

The new UI for ViraLift, built from the Swiss data-ink design. It replaces the
Streamlit app (`ui/streamlit_app.py`), which still works until it is removed.

```
frontend/   React + TypeScript (Vite). `npm run build` → frontend/dist
web/        FastAPI backend over the real pipeline (app/src), serves frontend/dist
```

Everything the UI does goes through the same functions as the CLI and the
Streamlit app: `run_pipeline` / `run_pipeline_multi`, the alias registry and
configs, `position_evidence`, `build_coordinate_supported_alias_suggestions`,
the reference library, the FASTA header builder and the gbcrawler.

## Run it

```bash
pip install -r web/requirements.txt        # once: fastapi, uvicorn, python-multipart
python -m web --open                       # http://127.0.0.1:8765
```

`tblastn` (NCBI BLAST+) must be on `PATH`, as for the CLI. On a Mac:
`brew install blast`. Without it the app still opens, shows a notice, and only
records with usable annotation are processed.

Options: `--port 8765` (a free port is picked when it is taken), `--host 0.0.0.0`
to reach it from other machines on the network, `--data-dir PATH`,
`--repo-data` (keep the old in-repo layout, see below), `--reload` (development).

The app answers only to the names it is served under, and only its own pages
may change anything (`web/security.py`): another website open in the same
browser cannot use it. By default that is this computer (`127.0.0.1`,
`localhost`). With `--host 0.0.0.0` it answers to any name, as the lab reaches
it by IP; name the server to limit that:
`--host 0.0.0.0 --allowed-host lab-server --allowed-host 192.168.1.5`.

## Your data lives outside the app

`python -m web` keeps everything you change in a per-user folder, so updating
or reinstalling the app never touches it:

| OS      | Folder                                    |
|---------|-------------------------------------------|
| macOS   | `~/Library/Application Support/ViraLift`  |
| Windows | `%APPDATA%\ViraLift`                      |
| Linux   | `~/.local/share/viralift`                 |

```
config/      alias configs, virus_alias_registry.json, references/, backups/,
             export_settings.json
config/pack/ the ViraLift alias pack as last merged, and state.json (update
             notices, conflicts): see docs/ALIAS_PACK.md
output/      crawler downloads
logs/        viralift.log
settings.json  NCBI email and API key, LLM review switch, OpenAI key and model
               (Settings page; readable by this user only, web/settings.py)
```

On first start it is seeded from `app/config` (your current alias configs and
saved references come along). Later starts add viruses a new version ships
and merge a newer alias pack into your configs without undoing your changes
(docs/ALIAS_PACK.md). All of this is `app/src/paths.py`;
it is switched on by the `VIRALIFT_DATA_DIR` environment variable, which
`python -m web` sets. The CLI, the Streamlit app, Docker and validation do not
set it, so they keep using `app/config`, `output/` and `logs/` exactly as before.

## Develop the UI

```bash
python -m web --reload               # backend on :8765
cd frontend && npm install && npm run dev   # UI on http://localhost:5173, /api proxied
```

`npm run build` type-checks and writes `frontend/dist`, which `python -m web`
serves (no Node needed at run time).

## Tests

`pytest` runs `web/tests/test_api.py` with the rest: a whole run on the PRRSV
test data through the HTTP API (setup → names → run → results → gene actions →
export → alias manager), in a temporary data folder.

## Screens

| Design board            | Where                                   |
|-------------------------|-----------------------------------------|
| C01–C03 Setup           | `frontend/src/pages/Setup.tsx`          |
| C04 Which virus · C05 New virus · C06 Review names | `pages/Names.tsx` |
| C07 Running             | `pages/Running.tsx`                     |
| C08 Results · C10 several references | `pages/Results.tsx`        |
| C09 Gene detail         | `pages/Record.tsx`                      |
| C11 Export              | `pages/Export.tsx`                      |
| C12 Data crawler        | `pages/Crawler.tsx`                     |
| C13–C14 Alias manager   | `pages/Aliases.tsx`                     |
| C15 Guide and states    | `Guide.tsx`, notices throughout          |
| Genome maps             | `frontend/src/maps.tsx`                 |

Next: wrap it in Tauri (the backend as a sidecar built with PyInstaller,
BLAST+ bundled per platform, the updater on GitHub Releases).
