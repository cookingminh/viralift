<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-dark.svg">
    <img alt="ViraLift" src="docs/brand/logo.svg" height="44">
  </picture>
</h1>

**Consistent gene names and coordinates for every viral genome in a GenBank set: annotated or not, named the same way or not.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/results-dark.png">
  <img alt="ViraLift results: a records × genes matrix under a map of the reference genome" src="docs/screenshots/results.png">
</picture>

ViraLift is one step of a primer-design pipeline. You give it a set of GenBank records for one virus and a reference genome, and get back every gene of every record under one standard name, with coordinates. Then you export the gene you need (for example ORF5 of every PRRSV genome) as FASTA.

GenBank data gets in the way in two ways:

| Problem | Example | What ViraLift does |
|---|---|---|
| **Annotated, but named differently.** Each lab labels the same gene its own way, in `/gene`, `/product` or `/note`. | PRRSV ORF5: `GP5`, `gp5`, `glycoprotein 5`, `major envelope glycoprotein`<br>FMDV 3C: `3Cpro`, `3C`, `protease 3C`, `3C protease` | Maps each name to one canonical name through a per-virus **alias config**. This is a lookup and needs no alignment. |
| **Not annotated at all**, or only partly annotated (only the P1/P2/P3 precursors, short peptides such as 2A left out). | A bare genomic sequence | **Lifts** each reference protein onto the record with `tblastn`, then checks start, stop, frame and internal stop codons. |

Both cases are handled in the same run. ViraLift can also check annotated genes against the reference protein of the same name, so that a 69 nt "VP1" fragment is caught instead of being trusted.

## Download

ViraLift is a desktop app for **Windows** and **macOS**. NCBI BLAST+ is bundled, so there is nothing else to install.

1. Open the [latest release](https://github.com/cookingminh/viralift/releases/latest) and download:
   - **Windows:** `ViraLift_x.y.z_x64-setup.exe`
   - **macOS:** the `.dmg` for your Mac. `aarch64` is for Apple silicon (M1 and later), `x64` is for Intel.
2. The installers are not code-signed, so the system asks once:
   - **Windows:** if SmartScreen says *Windows protected your PC*, click **More info → Run anyway**.
   - **macOS:** drag ViraLift to Applications and open it. If macOS blocks it, go to **System Settings → Privacy & Security → Open Anyway**.
3. **Updates:** when a new version is out, ViraLift asks on launch, or check any time under **Settings → Check for updates**. **Update now** downloads it, checks its signature and restarts.

Your alias configs, saved references, settings and API keys live outside the app, so updating or reinstalling never touches them:

| OS | Folder |
|---|---|
| macOS | `~/Library/Application Support/ViraLift` |
| Windows | `%APPDATA%\ViraLift` |

Exported FASTA and TSV files go to your Downloads folder.

## How a run works

The app has three parts, **Run pipeline**, **Sequence crawler** and **Alias manager**, plus **Settings**. Press **?** on any page for a guide to that page.

### 1 · Setup

Drop your query GenBank file. ViraLift recognises the virus and suggests its saved reference. The reference map shows what every record will be searched for. Add more references (drop files, or pick from **Saved references**) when the query spans lineages that one reference does not represent: with 2–4, each record uses its closest one ([how this works](docs/MULTI_REFERENCE.md)).

![Setup: query file, reference and the genes it will look for](docs/screenshots/setup.png)

### 2 · Names

Names that the alias config does not know yet are listed with where they sit on the reference. For example, `product of -2 frameshift` lies inside ORF1a, so it is a sub-part and not a gene of its own. Map each name to a canonical name, or keep the raw name. Ticked mappings are saved, so the next run already recognises them.

![Names: unknown names placed on the reference](docs/screenshots/names.png)

### 3 · Results

One row per record, one column per reference gene, so a whole set can be reviewed at a glance:

- **solid** cells were found in the record's annotation;
- **hatched** cells were placed by tblastn;
- **orange** cells need review.

The pass rate of each gene is shown under its name, and **Review next** jumps to the next problem. Keyboard: ↑ ↓ change record, ← → change gene, J / K jump between problems.

A gene the reference itself has no start codon for, such as PRRSV ORF1b (a −1 frameshift product), passes without one.

Clicking a cell opens the record and the gene underneath, without leaving the page. The genome map draws ribbons from each reference gene to where it landed. The gene panel shows coverage and identity against the run's thresholds, and the start, stop, frame and internal-stop checks. Below that are the sequence, the raw tblastn hit, and **Approve for export** or **Re-lift**.

![A record on the genome map, and one gene that needs review](docs/screenshots/record.png)

### Export

Pick the genes on the reference and the output format (one file per gene, or all in one). Set the coverage and identity filters and how sequence names are built (for example `Accession|Gene|Start|End|Strand`).

Sequences the filters exclude are counted by reason (for example *1 excluded · 1 need review*). **View** lists them; selecting one shows it on the genome map against the reference. Genes that need review are exported once you approve them. The full results table can also be exported as TSV.

![Export: genes, filters, sequence names and downloads](docs/screenshots/export.png)

### Alias manager

Each virus has its own alias config: a set of canonical gene names, each with its aliases. Here you can:

- pick a gene on the reference strip;
- edit its aliases as a list: paste several, search, remove, undo, or move them to another gene;
- keep keyword rules and excluded names, such as precursors or labels shared by several genes, that must never become a gene;
- manage the saved references.

Changes save automatically, with a backup.

**Your aliases and ViraLift's.** Every version ships an *alias pack*. Your changes are kept apart from it, so an update brings the pack's new aliases without undoing yours:

- aliases you added are tagged **Yours**, pack aliases you removed are listed with **Restore**, and new ones from the latest update are tagged **New**;
- **Revert to ViraLift** undoes your changes for one gene or the whole virus;
- if you and the pack map the same name to different genes, your mapping is used and the name is listed under *needs your decision* (**Keep mine** / **Use ViraLift's**).

![Alias manager: canonical genes and their aliases](docs/screenshots/aliases.png)

### Sequence crawler

Fetch genomes for a virus from NCBI by organism or an NCBI search query, with filters for length, date and complete genomes. Downloads are split by species and de-duplicated. The output is a `.gb` file per species that goes straight into a run ([guide](DATA_CRAWLER_GUIDE.md)). NCBI asks for a contact email, which you enter once in Settings.

![Sequence crawler: what to fetch, and the fetch panel](docs/screenshots/crawler.png)

### Settings

| Section | What it holds |
|---|---|
| **NCBI** | Your email (required by NCBI) and an optional API key for faster downloads. Used by the Sequence crawler. |
| **LLM alias review** | On/off, OpenAI API key and model. Adds **Suggest with LLM** to the Names step. |
| **Updates** | Check for a newer version; the desktop app installs it and restarts. |
| **Files** | Data folder, alias registry and settings file, with Copy and, in the desktop app, Open. |

**Test** next to an API key checks it, typed or saved: it reports whether the key works, was rejected, or (OpenAI) whether the chosen model exists. Text fields save when you leave them. Keys are stored in `settings.json` in the data folder, readable only by your user account, and only their last four characters are shown again.

![Settings: NCBI, LLM review, updates and files](docs/screenshots/settings.png)

### Feedback

The speech-bubble button in the top bar sends a bug report, an alias request or an idea to the ViraLift team, with a screenshot of the app attached (remove it, or add up to four images by pasting or dropping them). **Suggest to ViraLift** in the Alias manager sends your alias changes the same way. The app version and OS go with it; sequences and GenBank files never do. Reports reach the team by email through a small Google Apps Script ([setup](feedback/README.md)).

## Other ways to run

### From source (web app)

Use this if you change the code. It is the same app as the desktop version, in your browser.

```bash
git clone https://github.com/cookingminh/viralift && cd viralift
pip install -r web/requirements.txt
(cd frontend && npm ci && npm run build)     # Node 20+; writes frontend/dist
python -m web --open                         # http://127.0.0.1:8765
```

`tblastn` from NCBI BLAST+ must be on `PATH` (`brew install blast`, or `apt install ncbi-blast+`). Without it the app still opens, shows a notice, and processes only records that have usable annotation. The options and the UI dev server are described in [docs/WEB_APP.md](docs/WEB_APP.md). How the desktop app is built and released is described in [desktop/README.md](desktop/README.md).

### Command line

```bash
python -m app.src.main --reference ref.gb --query genomes.gb --output output/run
```

An annotated record keeps its own coordinates and, by default, returns only the genes it names. Two flags change that. Both are off on the command line, so output matches earlier validated runs, and both are on in the app.

- `--lift-missing` also lifts, with tblastn, the reference genes that a record does not name. The annotated rows are not changed, and genes that lie outside a partial record are not searched.
- `--check-annotations` translates every annotated gene and aligns it to the reference protein of the same name, so its coverage and identity are measured rather than assumed. The same Min coverage and Min identity thresholds then apply. A gene that fails (partial, too divergent, or clearly longer than the gene) is searched with tblastn, whose row replaces it when it places the gene differently. The TSV gains the columns `annotation_check`, `best_match`, `annotation_start` and `annotation_end`.

`python -m app.src.main --help` lists every option.

### Docker (Streamlit app)

The published Docker image runs the earlier Streamlit interface. Its results are the same as the new app's.

```bash
docker compose pull && docker compose up -d     # http://localhost:8501
```

- Pin a version: `VIRALIFT_IMAGE_TAG=0.2.0 docker compose up -d`
- Build from your checkout: `docker compose up -d --build`

Alias configs, outputs and logs stay in `app/config`, `output` and `logs` on your machine.

### Optional LLM alias review

An LLM can suggest canonical names for the uncertain names in the Names step. In the app, turn it on under **Settings**. For Docker or the Streamlit app, set `VIRALIFT_LLM_ENABLED=1` and `OPENAI_API_KEY` in `.env` (copy `.env.example`); a key saved in Settings takes precedence over `.env`. Only the uncertain name rows are sent, never sequences or GenBank records. Everything else works without it.

## Output

| File | Contents |
|---|---|
| `extracted_cds.tsv` | One row per gene per record: standard name, raw source name, record and reference coordinates, strand, method, status, coverage, identity, start/stop/frame checks |
| `<gene>.fasta` / `all_genes.fasta` | The gene sequences that pass the export filters |
| `manifest.csv` (Sequence crawler) | The fetched records: accession, organism, status |

## Versions and reproducibility

- **Desktop app:** pushing a `vX.Y.Z` tag builds the installers for macOS (Apple silicon and Intel) and Windows, smoke-tests the bundled engine and publishes the release (`.github/workflows/desktop.yml`). The bundled BLAST+ is 2.16.0, the same as in Docker.
- **Docker image:** `.github/workflows/ci.yml` tests every push and publishes `ghcr.io/cookingminh/viralift`.
  - A push to `main` is tagged `main` and `sha-<commit>`.
  - A `vX.Y.Z` tag is published as `X.Y.Z`, `X.Y` and `latest`.
  - Each image pins the Python base image by digest, BLAST+ by its Debian version, and the Python packages by `ui/requirements.lock`.
- **Citing a result:** report the version, or the image digest (`docker inspect --format '{{index .RepoDigests 0}}' ghcr.io/cookingminh/viralift:0.2.0`). Also report the alias config's fingerprint, since alias configs change as people use the app. The validation run manifest records it.
- **Alias pack:** the configs in `app/config` are the pack every release ships. Edit them from a checkout (`python -m web --repo-data`, or the Streamlit app), commit, release. Installed apps merge the change into each user's configs at the next start ([how](docs/ALIAS_PACK.md)). To rename a gene, add `"renamed_genes": {"old": "new"}` to the config so users' aliases follow.
- **Making a release:**
  1. Set the same version in `pyproject.toml` and `frontend/package.json`, and merge.
  2. Run `pytest` locally: tests that need the sample genomes in `app/data` are skipped in CI.
  3. `git tag vX.Y.Z && git push origin vX.Y.Z`. CI refuses a tag that does not match `pyproject.toml`.

## Repository

```text
viralift/
├── app/           pipeline engine: parse, alias lookup, tblastn lifting, checks, export
│   └── config/    virus registry and per-virus alias configs
├── web/           FastAPI backend over the engine
├── frontend/      React + TypeScript UI
├── desktop/       Tauri desktop app: window, bundled engine and BLAST+, updater
├── gbcrawler/     NCBI fetch and split (Sequence crawler)
├── feedback/      Google Apps Script that receives in-app feedback
├── ui/            Streamlit app (Docker image)
├── validation/    benchmark harnesses and notebooks
└── docs/          design notes, validation reports, screenshots
```

Further reading:

- [Pipeline runner](PIPELINE_RUNNER_GUIDE.md): what happens between input and output.
- [Alias manager](ALIAS_MANAGER_GUIDE.md): canonical names, aliases, keywords and exclusions.
- [Sequence crawler](DATA_CRAWLER_GUIDE.md).
- [Codebase guide](CODEBASE_GUIDE.md).
- [Validation and paper notes](docs/README.md), in Vietnamese.

## License

MIT © 2026 Nhat Minh Pham, Thi Chau Giang Tran
