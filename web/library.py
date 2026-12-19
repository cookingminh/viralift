"""Alias manager and Sequence crawler for the web UI (ui/alias_manager_page.py,
ui/data_crawler_page.py, without Streamlit)."""
from __future__ import annotations

import copy
import csv
import re
import shutil
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.src.alias.alias_manager import (
    list_registry_entries,
    load_alias_config,
    load_registry,
    remove_registry_entry,
    resolve_config_path,
    save_registry,
    save_validated_alias_config,
    update_registry_entry,
)
from app.src.alias.alias_registry import get_alias_config_path_from_entry
from app.src.alias.gene_alias import canonical_entry_aliases, get_excluded_names, normalize_text
from app.src.io.genbank_parser import load_single_genbank
from app.src.features.ref_loader import prepare_reference_features
from app.src.alias import alias_pack
from app.src.paths import CONFIG_DIR, DATA_DIR, OUTPUT_DIR, REGISTRY_PATH, REPO_ROOT
from gbcrawler import fetch as fetch_mod
from gbcrawler import split as split_mod
from ui.reference_library import (
    list_references,
    reference_file,
    references_for,
    remove_reference,
    rename_virus,
    save_reference,
    set_default,
    suggest_reference,
)
from web import settings as app_settings
from web.core import StepError, reference_genes

CRAWL_DIR = OUTPUT_DIR / "gbcrawler"
LEDGER = OUTPUT_DIR / "gbcrawler_ledger.txt"


# ── alias manager ────────────────────────────────────────────────────────

def _entry(virus: str) -> Dict:
    entry = next((e for e in list_registry_entries(REGISTRY_PATH) if e.get("virus_name") == virus), None)
    if entry is None:
        raise StepError(f"{virus} is not in the registry.")
    return entry


def _config_path(entry: Dict) -> Path:
    return get_alias_config_path_from_entry(entry, REGISTRY_PATH) or REGISTRY_PATH.parent / Path(entry.get("alias_config", "")).name


def _aliases(entry) -> List[str]:
    return list(entry.get("aliases", [])) if isinstance(entry, dict) else list(entry or [])


def _set_aliases(cfg: Dict, canonical: str, aliases: List[str]) -> None:
    current = cfg["canonical_names"].get(canonical)
    if isinstance(current, dict):
        current["aliases"] = aliases
    else:
        cfg["canonical_names"][canonical] = aliases


def viruses() -> List[Dict[str, Any]]:
    out = []
    saved = list_references()
    for entry in list_registry_entries(REGISTRY_PATH):
        path = _config_path(entry)
        try:
            cfg = load_alias_config(path)
            canonicals = len(cfg.get("canonical_names", {}))
        except Exception:
            canonicals = 0
        out.append({
            "virus": entry.get("virus_name"),
            "config": path.name,
            "canonicals": canonicals,
            "references": len(references_for(entry.get("virus_name"), saved)),
        })
    return out


_MAP_CACHE: Dict[Tuple[str, float, str, float], Optional[Dict[str, Any]]] = {}


def _reference_map(path: Path, refs: List[Dict]) -> Optional[Dict[str, Any]]:
    """The virus's default (else most recent) saved reference as a gene strip,
    gene names standardised with this alias config. None without a reference."""
    entry = suggest_reference(refs[0].get("virus_name"), refs) if refs else None
    if entry is None:
        return None
    file = reference_file(entry)
    if not file.exists():
        return None
    key = (str(file), file.stat().st_mtime, str(path), path.stat().st_mtime if path.exists() else 0.0)
    if key not in _MAP_CACHE:
        try:
            record = load_single_genbank(file)
            features, _, _, _, _ = prepare_reference_features(record, str(path) if path.exists() else None, str(REGISTRY_PATH))
            _MAP_CACHE[key] = {"id": record.id, "length": len(record.seq), "genes": reference_genes(features)}
        except Exception:
            _MAP_CACHE[key] = None
    return _MAP_CACHE[key]


def _pack_view(path: Path, cfg: Dict) -> Optional[Dict[str, Any]]:
    """How this virus's config stands against the ViraLift alias pack (data
    folder only: in the repo layout the configs are the pack)."""
    if DATA_DIR is None:
        return None
    base = alias_pack.base_config(CONFIG_DIR, path.name)
    if base is None:
        return None
    state = alias_pack.load_state(CONFIG_DIR)["files"].get(path.name, {})
    B, M = alias_pack.name_map(base), alias_pack.name_map(cfg)
    same = lambda norm: alias_pack._target(B.get(norm)) == alias_pack._target(M.get(norm))
    conflicts = [c for c in state.get("conflicts", []) if not same(normalize_text(c["name"]))]
    update = state.get("update")
    new = []
    if update and not update.get("seen"):
        new = [n for n in update.get("added", []) + update.get("moved", []) if normalize_text(n) in M and same(normalize_text(n))]
    origin = alias_pack.origins(base, cfg)
    return {
        "version": state.get("version"),
        "changes": alias_pack.changes(base, cfg)["count"],
        "yours": origin.get("yours", {}),
        "removed": origin.get("removed", {}),
        "genes_yours": origin.get("genes_yours", []),
        "conflicts": conflicts,
        "new": new,
        "update": None if not update or update.get("seen") else {
            "version": update.get("version"),
            **{k: len(update.get(k, [])) for k in ("added", "moved", "removed", "genes", "renamed")},
            "renamed_names": update.get("renamed", []),
        },
    }


def _pack_edit(path: Path, op: str, body: Dict[str, Any], cfg: Dict) -> Optional[str]:
    """Alias-pack edits: restore, revert, resolve a conflict, dismiss a notice."""
    base = alias_pack.base_config(CONFIG_DIR, path.name) if DATA_DIR is not None else None
    if base is None:
        raise StepError("This virus has no ViraLift alias pack to compare with.")
    state = alias_pack.load_state(CONFIG_DIR)
    entry = state["files"].setdefault(path.name, {})
    if op == "dismiss_update":
        if entry.get("update"):
            entry["update"]["seen"] = True
        alias_pack.save_state(CONFIG_DIR, state)
        return "Dismissed."
    if op == "restore_aliases":
        B = alias_pack.name_map(base)
        restored = [B[normalize_text(n)] for n in body.get("names", []) if normalize_text(n) in B]
        for item in restored:
            alias_pack.put_name(cfg, item, base)
        save_validated_alias_config(path, cfg)
        return f"Restored {len(restored)} alias(es)."
    if op == "revert_gene":
        gene = body.get("canonical")
        save_validated_alias_config(path, alias_pack.revert_gene(base, cfg, gene))
        return f"{gene} is back to ViraLift's aliases."
    if op == "revert_virus":
        reverted = copy.deepcopy(base)
        reverted.pop("renamed_genes", None)
        save_validated_alias_config(path, reverted)
        entry["conflicts"] = []
        alias_pack.save_state(CONFIG_DIR, state)
        return "Reverted to the ViraLift alias pack · backup written."
    if op == "resolve_conflict":
        name, choice = body.get("name", ""), body.get("choice")
        if choice == "viralift":
            save_validated_alias_config(path, alias_pack.take_pack(base, base, cfg, name))
        entry["conflicts"] = [c for c in entry.get("conflicts", []) if normalize_text(c["name"]) != normalize_text(name)]
        alias_pack.save_state(CONFIG_DIR, state)
        return f"Kept {'ViraLift' if choice == 'viralift' else 'your'} mapping for {name}."
    return None


def virus_detail(virus: str) -> Dict[str, Any]:
    entry = _entry(virus)
    path = _config_path(entry)
    cfg = load_alias_config(path) if path.exists() else {"canonical_names": {}, "excluded_names": []}
    canonicals = []
    for name, value in cfg.get("canonical_names", {}).items():
        canonicals.append({
            "name": name,
            "aliases": canonical_entry_aliases(name, value),
            "parent": value.get("parent") if isinstance(value, dict) else None,
        })
    refs = references_for(virus, list_references())
    return {
        "virus": virus,
        "config": path.name,
        "path": str(path),
        "exists": path.exists(),
        "keywords": entry.get("keywords", []),
        "canonicals": canonicals,
        "excluded": get_excluded_names(cfg),
        "references": refs,
        "counts": {
            "canonical": len(canonicals),
            "aliases": sum(len(c["aliases"]) for c in canonicals),
            "references": len(refs),
            "excluded": len(get_excluded_names(cfg)),
            "keywords": len(entry.get("keywords", [])),
        },
        "notes": cfg.get("notes"),
        "map": _reference_map(path, refs),
        "pack": _pack_view(path, cfg) if path.exists() else None,
    }


def edit_virus(virus: str, op: str, body: Dict[str, Any]) -> str:
    """One edit to a virus's alias config or registry entry. Returns a confirmation."""
    entry = _entry(virus)
    path = _config_path(entry)
    cfg = load_alias_config(path)
    cfg.setdefault("canonical_names", {})
    names = [n.strip() for n in body.get("names", []) if str(n).strip()]

    if op in ("dismiss_update", "restore_aliases", "revert_gene", "revert_virus", "resolve_conflict"):
        return _pack_edit(path, op, body, cfg)
    if op == "add_canonical":
        canonical = (body.get("canonical") or "").strip()
        if not canonical:
            raise StepError("Type a canonical name first.")
        existing = next((n for n in cfg["canonical_names"] if normalize_text(n) == normalize_text(canonical)), None)
        target = existing or canonical
        cfg["canonical_names"].setdefault(target, [])
        aliases = _aliases(cfg["canonical_names"][target])
        norms = {normalize_text(a) for a in aliases}
        for alias in names:
            if normalize_text(alias) not in norms:
                aliases.append(alias)
                norms.add(normalize_text(alias))
        _set_aliases(cfg, target, aliases)
        save_validated_alias_config(path, cfg)
        return f"{'Updated' if existing else 'Added'} canonical {target}."
    if op == "add_aliases":
        canonical = body.get("canonical")
        if canonical not in cfg["canonical_names"]:
            raise StepError(f"No canonical {canonical}.")
        aliases = _aliases(cfg["canonical_names"][canonical])
        norms = {normalize_text(a) for a in aliases}
        added = [a for a in names if normalize_text(a) not in norms]
        for alias in added:
            aliases.append(alias)
            norms.add(normalize_text(alias))
        if not added:
            raise StepError("No new alias to add.")
        _set_aliases(cfg, canonical, aliases)
        save_validated_alias_config(path, cfg)
        return f"Added {len(added)} alias(es) to {canonical}."
    if op == "remove_aliases":
        canonical = body.get("canonical")
        drop = {normalize_text(a) for a in names}
        _set_aliases(cfg, canonical, [a for a in _aliases(cfg["canonical_names"].get(canonical)) if normalize_text(a) not in drop])
        save_validated_alias_config(path, cfg)
        return f"Removed {len(names)} alias(es) from {canonical}."
    if op == "move_aliases":
        source, target = body.get("canonical"), body.get("target")
        if source not in cfg["canonical_names"] or target not in cfg["canonical_names"] or source == target:
            raise StepError("Pick another canonical name to move the aliases to.")
        moving = {normalize_text(a) for a in names}
        kept, moved = [], []
        for alias in _aliases(cfg["canonical_names"][source]):
            (moved if normalize_text(alias) in moving else kept).append(alias)
        if not moved:
            raise StepError("No alias to move.")
        _set_aliases(cfg, source, kept)
        dest = _aliases(cfg["canonical_names"][target])
        norms = {normalize_text(a) for a in dest}
        dest += [a for a in moved if normalize_text(a) not in norms]
        _set_aliases(cfg, target, dest)
        save_validated_alias_config(path, cfg)
        return f"Moved {len(moved)} alias(es) from {source} to {target}."
    if op == "delete_canonical":
        canonical = body.get("canonical")
        cfg["canonical_names"].pop(canonical, None)
        save_validated_alias_config(path, cfg)
        return f"Deleted canonical {canonical} · backup written."
    if op == "add_excluded":
        existing = get_excluded_names(cfg)
        norms = {normalize_text(n) for n in existing}
        added = [n for n in names if normalize_text(n) not in norms]
        if not added:
            raise StepError("No new excluded name to add.")
        cfg["excluded_names"] = sorted(existing + added, key=normalize_text)
        cfg.pop("ignored_names", None)
        cfg.pop("ambiguous_names", None)
        save_validated_alias_config(path, cfg)
        return f"Added {len(added)} excluded name(s)."
    if op == "remove_excluded":
        drop = {normalize_text(n) for n in names}
        cfg["excluded_names"] = [n for n in get_excluded_names(cfg) if normalize_text(n) not in drop]
        cfg.pop("ignored_names", None)
        cfg.pop("ambiguous_names", None)
        save_validated_alias_config(path, cfg)
        return f"Removed {len(names)} excluded name(s)."
    if op == "add_keywords":
        keywords = list(entry.get("keywords", []))
        norms = {normalize_text(k) for k in keywords}
        added = [k for k in names if normalize_text(k) not in norms]
        if not added:
            raise StepError("No new keyword to add.")
        update_registry_entry(REGISTRY_PATH, entry["alias_config"], entry["virus_name"], keywords + added)
        return f"Added {len(added)} keyword(s)."
    if op == "remove_keywords":
        drop = {normalize_text(k) for k in names}
        update_registry_entry(REGISTRY_PATH, entry["alias_config"], entry["virus_name"],
                              [k for k in entry.get("keywords", []) if normalize_text(k) not in drop])
        return f"Removed {len(names)} keyword(s)."
    if op == "rename":
        new = (body.get("name") or "").strip()
        if not new:
            raise StepError("Type a virus name first.")
        if new != virus and any(e.get("virus_name") == new for e in list_registry_entries(REGISTRY_PATH)):
            raise StepError(f"{new} is already registered.")
        update_registry_entry(REGISTRY_PATH, entry["alias_config"], new, entry.get("keywords", []))
        rename_virus(virus, new)
        return f"Renamed {virus} to {new}."
    if op == "delete":
        # remove_registry_entry resolves the config against `root`: the repo for a
        # legacy "app/config/x.json" entry, the registry's folder for a bare name.
        root = REPO_ROOT if len(Path(entry["alias_config"]).parts) > 1 else REGISTRY_PATH.parent
        remove_registry_entry(REGISTRY_PATH, entry["alias_config"], root=root,
                              archive_alias_config=bool(body.get("archive")))
        return f"{virus} deleted · backup written."
    if op == "make_default":
        set_default(body.get("ref_id"))
        return f"{body.get('ref_id')} is now the default reference for {virus}."
    if op == "remove_reference":
        remove_reference(body.get("ref_id"))
        return f"Removed reference {body.get('ref_id')}."
    raise StepError(f"Unknown edit {op}.")


def add_reference(virus: str, upload_path: Path) -> str:
    entry = _entry(virus)
    record = load_single_genbank(upload_path)
    features, feature_type, _, _, _ = prepare_reference_features(
        ref_record=record, alias_config_arg=str(_config_path(entry)), alias_registry_arg=str(REGISTRY_PATH),
    )
    if not features:
        raise StepError(f"{record.id} has no CDS or mat_peptide features.")
    save_reference(upload_path, record, virus, feature_type, len(features))
    return f"Saved {record.id} as a {virus} reference."


def reference_path(ref_id: str) -> Path:
    entry = next((e for e in list_references() if e["id"] == ref_id), None)
    if entry is None:
        raise StepError(f"No saved reference {ref_id}.")
    return reference_file(entry)


def raw_config(virus: str) -> Path:
    return _config_path(_entry(virus))


# ── sequence crawler ─────────────────────────────────────────────────────────

def crawler_viruses() -> List[Dict[str, str]]:
    out = []
    for entry in list_registry_entries(REGISTRY_PATH):
        keywords = entry.get("keywords", [])
        organism = next((k for k in keywords if " " in k), keywords[0] if keywords else entry.get("virus_name"))
        out.append({"virus": entry.get("virus_name"), "organism": organism})
    return out


def build_query(body: Dict[str, Any]) -> str:
    """The NCBI query from the form (ui/data_crawler_page.build_ncbi_query)."""
    if body.get("manual"):
        return str(body["manual"]).strip()
    parts = []
    organism = (body.get("organism") or "").strip()
    if organism:
        parts.append(f'"{organism}"[Organism]')
    kind = body.get("dataset", "complete")
    if kind == "complete":
        parts.append("complete genome[Title]")
    elif kind == "fragments":
        parts.append("NOT complete genome[Title]")
    if body.get("use_length"):
        parts.append(f'("{int(body.get("min_length") or 0)}"[SLEN] : "{int(body.get("max_length") or 0)}"[SLEN])')
    if body.get("use_dates"):
        parts.append(f'("{body.get("date_from")}"[PDAT] : "{body.get("date_to")}"[PDAT])')
    region = (body.get("country") or "").strip()
    if region:
        parts.append(f'"{region}"[All Fields]')
    extra = (body.get("extra") or "").strip()
    if extra:
        parts.append(extra)
    return " AND ".join(parts)


def _accessions(raw: str) -> List[str]:
    return list(dict.fromkeys(a for a in re.split(r"[\s,;]+", raw or "") if a))


def _ncbi(body: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """The NCBI email and API key: from the request, else from Settings."""
    saved = app_settings.ncbi()
    email = (body.get("email") or saved["email"] or "").strip()
    if not email:
        raise StepError("NCBI asks for an email address before any request. Add it in Settings.")
    return email, (body.get("api_key") or saved["api_key"] or None)


def count(body: Dict[str, Any]) -> Dict[str, Any]:
    email, api_key = _ncbi(body)
    fetch_mod.configure(email, api_key)
    query = build_query(body)
    total = fetch_mod.count_query(query, api_key=api_key)
    return {"query": query, "count": total, "ledger": len(split_mod.load_ledger(LEDGER))}


def crawl(body: Dict[str, Any], report: Callable) -> Dict[str, Any]:
    email, api_key = _ncbi(body)
    fetch_mod.configure(email, api_key)
    stamp = date.today().strftime("%Y%m%d")
    # a typed organism can hold "/" or brackets: keep the folder name plain
    name = re.sub(r"[^\w.-]+", "_", (body.get("virus") or "crawl").strip()).strip("_") or "crawl"
    out = CRAWL_DIR / f"{stamp}_{name}"
    index = 2
    while out.exists():
        out = CRAWL_DIR / f"{stamp}_{name}_{index}"
        index += 1
    out.mkdir(parents=True)
    raw_path = out / "raw_combined.gb"
    report(0, 0, "Downloading from NCBI…")
    with open(raw_path, "w", encoding="utf-8") as handle:
        if body.get("by") == "accessions":
            fetched = fetch_mod.fetch_from_accessions(_accessions(body.get("accessions", "")), handle, api_key=api_key, quiet=True)
        else:
            fetched = fetch_mod.fetch_from_query(build_query(body), handle, retmax=int(body.get("max_records") or 1000),
                                                 api_key=api_key, quiet=True)
    report(1, 2, f"Downloaded {fetched} records · splitting by virus…")
    # Skipping records fetched before suits a query run again later (only the
    # new ones come back). A typed accession list asks for those records, so
    # it keeps them all unless told otherwise.
    skip = body.get("use_ledger", body.get("by") != "accessions")
    result = _split(out, skip)
    report(2, 2, "Done")
    return {**result, **_unmatched_label(body, out, result)}


def _split(out: Path, skip_known: bool) -> Dict[str, Any]:
    """Split ``out/raw_combined.gb`` by virus and record its accessions in the
    ledger (so a later query run can skip them)."""
    known = split_mod.load_ledger(LEDGER)
    summary = split_mod.split_genbank(out / "raw_combined.gb", split_mod.load_registry(REGISTRY_PATH), out,
                                      seen=known if skip_known else None)
    added = [a for a in summary["new_accessions"] if a not in known]
    split_mod.append_ledger(LEDGER, added)
    result = crawl_summary(out, summary)
    result["skipped_known"] = bool(skip_known)
    # kept because the ledger was not used, but fetched in an earlier run
    result["fetched_before"] = 0 if skip_known else len(summary["new_accessions"]) - len(added)
    return result


def _unmatched_label(body: Dict[str, Any], out: Path, result: Dict[str, Any]) -> Dict[str, Any]:
    """An unregistered virus asked for by name: its records are the unmatched ones."""
    label = (body.get("virus") or "").strip() if body.get("custom") else ""
    if not label:
        return {}
    return {"files": [{**f, "label": label} if f["key"] == split_mod.UNMATCHED else f for f in result["files"]]}


def resplit(body: Dict[str, Any]) -> Dict[str, Any]:
    """Split a finished crawl again keeping every record, also those fetched
    before. Uses the records already downloaded: NCBI is not asked again."""
    out = Path(body.get("folder") or "").resolve()
    if CRAWL_DIR.resolve() not in out.parents or not (out / "raw_combined.gb").is_file():
        raise StepError("That crawl folder is not available any more. Fetch the records again.")
    result = _split(out, False)
    return {**result, **_unmatched_label(body, out, result)}


def crawl_summary(out: Path, summary: Dict[str, Any], unmatched_label: Optional[str] = None) -> Dict[str, Any]:
    files = []
    for key, n in sorted(summary.get("counts", {}).items()):
        path = Path(summary["files"][key])
        unmatched = unmatched_label or "Unmatched records"
        files.append({"key": key, "label": unmatched if key == split_mod.UNMATCHED else key,
                      "file": path.name, "path": str(path), "records": n})
    return {
        "folder": str(out),
        "total": summary.get("total"), "new": summary.get("new"),
        "dup_in_batch": summary.get("dup_in_batch"), "dup_in_ledger": summary.get("dup_in_ledger"),
        "files": files,
        "manifest": str(summary.get("manifest")) if summary.get("manifest") else None,
    }


def crawl_file(path: str) -> Path:
    """A file under the crawler folder (never anywhere else)."""
    target = Path(path).resolve()
    if CRAWL_DIR.resolve() not in target.parents:
        raise StepError("That file is not a crawler output.")
    if not target.is_file():
        raise StepError("That file no longer exists.")
    return target
