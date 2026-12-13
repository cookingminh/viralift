# Alias pack

Each ViraLift release ships alias configs in `app/config`: the **alias pack**.
A user's working configs live in their data folder (`<data>/config`) and are
what the engine reads. The two are kept apart so that a release can bring new
aliases without undoing anything a user changed. The code is
`app/src/alias/alias_pack.py`; it runs from `ensure_data_dir` at every start
of the web or desktop app. In the repo layout (`--repo-data`, Docker,
Streamlit, CLI) the configs *are* the pack and none of this applies.

## Three-way merge

| Copy | Where |
|---|---|
| base: the pack as it was at the last merge | `<data>/config/pack/<file>` |
| theirs: the pack shipped with this version | `app/config/<file>` (bundled) |
| mine: the user's working config | `<data>/config/<file>` |

When `theirs` differs from `base`, every name the pack changed (an alias, an
excluded name, or a gene's own name) is merged:

| The user… | Result |
|---|---|
| left it as in `base` | the pack's change is applied |
| already has what the pack now says | nothing to do |
| mapped it elsewhere, and the pack dropped it | the user's mapping stays |
| mapped it differently from the pack | the user's mapping stays and a **conflict** is recorded |

Names the pack did not change are never touched. Genes the user deleted stay
deleted. A gene whose own name the user uses for something else waits for the
user's decision, with its aliases. After the merge `base` becomes `theirs`.

An install that predates the pack (no `base` yet) gets a one-off merge that
only adds names the user lacks.

Registry keywords follow the same idea: the pack's additions and removals are
applied, the user's own keywords kept.

## What the user sees (Alias manager)

- `ViraLift alias pack 0.5.0 · 3 changes of yours`, with **Revert all to ViraLift**.
- After an update: `Updated with ViraLift 0.5.0: +30 aliases · +1 gene`, new aliases tagged **New**, until dismissed.
- Aliases the user added tagged **Yours**; pack aliases they removed listed with **Restore**; **Revert to ViraLift** per gene.
- Conflicts under *needs your decision*: **Keep mine** / **Use ViraLift's**. The user's mapping is used until they choose.

## Changing the pack (maintainer)

1. Edit `app/config/*.json` from a checkout: `python -m web --repo-data` or the Streamlit app edit the repo copies directly.
2. To rename a gene, also add `"renamed_genes": {"OldName": "NewName"}` so users' aliases follow the gene (the old name keeps resolving as an alias).
3. Commit and release. Installed apps merge the change at their next start.

`<data>/config/pack/state.json` records, per file, the pack version and
fingerprint merged, the last update's added / moved / removed / renamed names,
and open conflicts.
