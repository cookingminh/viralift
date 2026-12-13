"""The ViraLift alias pack and the user's alias configs, kept apart.

Each app version ships alias configs in ``app/config`` (the *pack*). A user's
working configs live in their data folder and are what the engine reads. When
a new version ships a different pack, its changes are merged into the user's
configs with a three-way merge, the way version control merges a branch:

    base    the pack as it was at the last merge   <data>/config/pack/<file>
    theirs  the pack shipped with this version      app/config/<file>
    mine    the user's working config               <data>/config/<file>

For every name (an alias, an excluded name, or a gene's own name) the pack
changed between ``base`` and ``theirs``:

* the user left it as it was in ``base``  ->  take the pack's change;
* the user already has what the pack now says  ->  nothing to do;
* the pack dropped it but the user mapped it elsewhere  ->  keep the user's;
* otherwise the two disagree  ->  keep the user's and record a *conflict*,
  which the Alias manager asks about ("Keep mine" / "Use ViraLift's").

Names the pack did not change are never touched, so everything the user added,
removed or moved stays. A pack may rename a gene with ``"renamed_genes":
{"old": "new"}``; the user's aliases follow the rename.

In the repo layout (no data folder) the configs *are* the pack and none of
this runs.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.src.alias.gene_alias import canonical_entry_aliases, canonical_entry_parent, get_excluded_names, normalize_text

EXCLUDED = "\x00excluded"          # target of an excluded name
PACK_DIR_NAME = "pack"
STATE_NAME = "state.json"


# ── name maps ────────────────────────────────────────────────────────────

Entry = Tuple[str, str, bool]       # (target gene key or EXCLUDED, display name, is the gene's own name)


def name_map(cfg: Dict) -> Dict[str, Entry]:
    """Every name in a config, normalised, with where it points."""
    out: Dict[str, Entry] = {}
    for gene, value in (cfg.get("canonical_names") or {}).items():
        out[normalize_text(gene)] = (gene, gene, True)
        for alias in canonical_entry_aliases(gene, value) or []:
            norm = normalize_text(alias)
            if norm and norm not in out:
                out[norm] = (gene, alias, False)
    for name in get_excluded_names(cfg):
        out.setdefault(normalize_text(name), (EXCLUDED, name, False))
    return out


def _target(entry: Optional[Entry]) -> Optional[str]:
    """Comparable target: a normalised gene key, EXCLUDED, or None."""
    if entry is None:
        return None
    return EXCLUDED if entry[0] == EXCLUDED else normalize_text(entry[0])


def _gene_key(cfg: Dict, gene: str) -> Optional[str]:
    norm = normalize_text(gene)
    return next((k for k in cfg.get("canonical_names", {}) if normalize_text(k) == norm), None)


def _aliases(value) -> List[str]:
    return list(value.get("aliases", [])) if isinstance(value, dict) else list(value or [])


def _set_aliases(cfg: Dict, gene: str, aliases: List[str]) -> None:
    value = cfg["canonical_names"].get(gene)
    if isinstance(value, dict):
        value["aliases"] = aliases
    else:
        cfg["canonical_names"][gene] = aliases


def _ensure_gene(cfg: Dict, gene: str, shape_from: Optional[Dict] = None) -> str:
    key = _gene_key(cfg, gene)
    if key:
        return key
    template = (shape_from or {}).get("canonical_names", {}).get(gene)
    cfg["canonical_names"][gene] = {"aliases": [], "parent": template["parent"]} if isinstance(template, dict) and template.get("parent") else []
    return gene


def remove_name(cfg: Dict, norm: str) -> None:
    """Take a name off every gene and the excluded list (a gene key stays)."""
    for gene, value in cfg.get("canonical_names", {}).items():
        aliases = _aliases(value)
        kept = [a for a in aliases if normalize_text(a) != norm]
        if len(kept) != len(aliases):
            _set_aliases(cfg, gene, kept)
    excluded = get_excluded_names(cfg)
    if any(normalize_text(n) == norm for n in excluded):
        cfg["excluded_names"] = [n for n in excluded if normalize_text(n) != norm]
        cfg.pop("ignored_names", None)
        cfg.pop("ambiguous_names", None)


def put_name(cfg: Dict, entry: Entry, shape_from: Optional[Dict] = None) -> None:
    """Point a name where ``entry`` says (after removing it elsewhere)."""
    target, display, is_key = entry
    norm = normalize_text(display)
    remove_name(cfg, norm)
    if target == EXCLUDED:
        cfg["excluded_names"] = sorted(get_excluded_names(cfg) + [display], key=normalize_text)
        cfg.pop("ignored_names", None)
        cfg.pop("ambiguous_names", None)
        return
    key = _ensure_gene(cfg, target, shape_from)
    if is_key or normalize_text(key) == norm:
        return
    _set_aliases(cfg, key, _aliases(cfg["canonical_names"][key]) + [display])


def _rename_genes(cfg: Dict, renames: Dict[str, str]) -> List[str]:
    done = []
    for old, new in renames.items():
        old_key = _gene_key(cfg, old)
        if not old_key or normalize_text(old) == normalize_text(new):
            continue
        value = cfg["canonical_names"].pop(old_key)
        new_key = _gene_key(cfg, new)
        if new_key:
            merged = _aliases(cfg["canonical_names"][new_key])
            norms = {normalize_text(a) for a in merged}
            merged += [a for a in _aliases(value) + [old_key] if normalize_text(a) not in norms and normalize_text(a) != normalize_text(new_key)]
            _set_aliases(cfg, new_key, merged)
        else:
            aliases = _aliases(value)
            if normalize_text(old_key) not in {normalize_text(a) for a in aliases}:
                aliases.append(old_key)           # the old name keeps resolving
            cfg["canonical_names"][new] = {**value, "aliases": aliases} if isinstance(value, dict) else aliases
        for value in cfg["canonical_names"].values():
            if isinstance(value, dict) and value.get("parent") and normalize_text(value["parent"]) == normalize_text(old):
                value["parent"] = new_key or new
        done.append(f"{old_key} → {new_key or new}")
    return done


# ── merge ────────────────────────────────────────────────────────────────

def merge(base: Optional[Dict], theirs: Dict, mine: Dict) -> Tuple[Dict, Dict[str, Any]]:
    """Three-way merge of one alias config. ``base`` None: first merge of an
    install that predates the pack, so only names the user lacks are added."""
    mine = copy.deepcopy(mine)
    mine.setdefault("canonical_names", {})
    report: Dict[str, Any] = {"added": [], "moved": [], "removed": [], "genes": [], "renamed": [], "conflicts": []}
    renames = theirs.get("renamed_genes") or {}
    if renames:
        report["renamed"] = _rename_genes(mine, renames)
        if base is not None:
            base = copy.deepcopy(base)
            base.setdefault("canonical_names", {})
            _rename_genes(base, renames)

    B = name_map(base) if base is not None else {}
    T = name_map(theirs)
    M = name_map(mine)
    keys_first = sorted(set(B) | set(T), key=lambda n: not ((T.get(n) or B.get(n))[2]))  # gene names first

    # Genes the user deleted stay deleted; genes whose own name the user uses
    # for something else wait for the user's decision, with their aliases.
    deleted = {n for n, e in B.items() if e[2] and n not in M}
    blocked = set()
    for norm in keys_first:
        b, t, u = B.get(norm), T.get(norm), M.get(norm)
        if t is not None and _target(t) in blocked:
            continue
        if t is not None and _target(t) in deleted and not t[2]:
            continue
        if base is None:                                  # bootstrap: only add what the user lacks
            if t is not None and u is None:
                put_name(mine, t, theirs)
                (report["genes"] if t[2] else report["added"]).append(t[1])
            elif t is not None and t[2] and _target(u) != _target(t):
                blocked.add(_target(t))
            continue
        if _target(b) == _target(t):
            continue
        if _target(u) == _target(b):
            if t is None:
                if not b[2]:
                    remove_name(mine, norm)
                    report["removed"].append(b[1])
            else:
                put_name(mine, t, theirs)
                kind = "genes" if t[2] else ("added" if b is None else "moved")
                report[kind].append(t[1])
        elif _target(u) == _target(t):
            continue
        elif t is None:
            continue                                      # the pack dropped it; the user's mapping stands
        else:
            if t[2]:
                blocked.add(_target(t))
            report["conflicts"].append({
                "name": t[1],
                "mine": None if u is None else ("excluded" if u[0] == EXCLUDED else u[0]),
                "viralift": "excluded" if t[0] == EXCLUDED else t[0],
                "gene": t[2],
            })

    if base is not None:
        # Genes the pack dropped go when nothing of the user's is left on them.
        for gene in list(mine["canonical_names"]):
            norm = normalize_text(gene)
            if norm in B and B[norm][2] and norm not in T and _target(M.get(norm)) == _target(B.get(norm)) and not _aliases(mine["canonical_names"][gene]):
                del mine["canonical_names"][gene]
                report["removed"].append(gene)
        # A changed parent follows the pack unless the user changed it.
        for gene, value in (theirs.get("canonical_names") or {}).items():
            key = _gene_key(mine, gene)
            old = (base.get("canonical_names") or {}).get(gene)
            if key and canonical_entry_parent(value) != canonical_entry_parent(old) and canonical_entry_parent(mine["canonical_names"][key]) == canonical_entry_parent(old):
                current = mine["canonical_names"][key]
                aliases = _aliases(current)
                parent = canonical_entry_parent(value)
                mine["canonical_names"][key] = {"aliases": aliases, "parent": parent} if parent else aliases
        if mine.get("notes") == base.get("notes") and theirs.get("notes") != base.get("notes"):
            mine["notes"] = theirs.get("notes")
    return mine, report


def changes(base: Optional[Dict], mine: Dict) -> Dict[str, Any]:
    """How the user's config differs from the pack, name by name."""
    if base is None:
        return {"count": 0, "names": {}}
    B, M = name_map(base), name_map(mine)
    names = {n: (B.get(n), M.get(n)) for n in set(B) | set(M) if _target(B.get(n)) != _target(M.get(n))}
    return {"count": len(names), "names": names}


def origins(base: Optional[Dict], mine: Dict) -> Dict[str, Any]:
    """Per gene: which aliases are the user's, and pack aliases the user removed."""
    if base is None:
        return {}
    B, M = name_map(base), name_map(mine)
    yours: Dict[str, List[str]] = {}
    removed: Dict[str, List[str]] = {}
    for norm, entry in M.items():
        if entry[2]:
            continue
        if _target(B.get(norm)) != _target(entry):
            yours.setdefault("excluded" if entry[0] == EXCLUDED else entry[0], []).append(entry[1])
    for norm, entry in B.items():
        if entry[2] or norm in M:
            continue
        removed.setdefault("excluded" if entry[0] == EXCLUDED else entry[0], []).append(entry[1])
    gene_keys = {normalize_text(g): g for g in mine.get("canonical_names", {})}
    def keyed(groups):                                  # pack gene spelling -> the user's spelling
        return {gene_keys.get(normalize_text(g), g) if g != "excluded" else g: v for g, v in groups.items()}
    return {"yours": keyed(yours), "removed": keyed(removed),
            "genes_yours": [g for g in mine.get("canonical_names", {}) if normalize_text(g) not in B]}


def revert_gene(base: Dict, mine: Dict, gene: str) -> Dict:
    """The gene as the pack has it: its pack aliases back, the user's own taken off."""
    mine = copy.deepcopy(mine)
    B, M = name_map(base), name_map(mine)
    norm_gene = normalize_text(gene)
    for norm, entry in M.items():
        if not entry[2] and normalize_text(entry[0]) == norm_gene and _target(B.get(norm)) != norm_gene:
            if B.get(norm):
                put_name(mine, B[norm], base)
            else:
                remove_name(mine, norm)
    for norm, entry in B.items():
        if normalize_text(entry[0]) == norm_gene and _target(M.get(norm)) != norm_gene:
            put_name(mine, entry, base)
    return mine


def take_pack(base: Optional[Dict], theirs: Dict, mine: Dict, name: str) -> Dict:
    """Resolve a conflict with the pack's answer. For a gene the user's
    spelling blocked, the gene comes with the pack aliases the user lacks."""
    mine = copy.deepcopy(mine)
    T = name_map(theirs)
    norm = normalize_text(name)
    entry = T.get(norm)
    if entry is None:
        return mine
    put_name(mine, entry, theirs)
    if entry[2]:
        M = name_map(mine)
        for other, e in T.items():
            if normalize_text(e[0]) == norm and other not in M:
                put_name(mine, e, theirs)
    return mine


# ── files ────────────────────────────────────────────────────────────────

def fingerprint(cfg: Dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def pack_dir(config_dir: Path) -> Path:
    return config_dir / PACK_DIR_NAME


def read_json(path: Path) -> Optional[Dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json(path: Path, data: Dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_state(config_dir: Path) -> Dict[str, Any]:
    return read_json(pack_dir(config_dir) / STATE_NAME) or {"files": {}}


def save_state(config_dir: Path, state: Dict[str, Any]) -> None:
    write_json(pack_dir(config_dir) / STATE_NAME, state)


def base_config(config_dir: Path, file_name: str) -> Optional[Dict]:
    return read_json(pack_dir(config_dir) / file_name)


def sync(bundled_dir: Path, config_dir: Path, files: List[str], seeded: List[str], version: str, save) -> List[str]:
    """Bring each user config up to the bundled pack. ``save(path, cfg)``
    writes a user config (with a backup). Returns a line per changed file."""
    state = load_state(config_dir)
    lines = []
    for name in files:
        theirs = read_json(bundled_dir / name)
        if theirs is None:
            continue
        base_path = pack_dir(config_dir) / name
        entry = state["files"].setdefault(name, {})
        if name in seeded:
            write_json(base_path, theirs)
            entry.update({"fingerprint": fingerprint(theirs), "version": version})
            continue
        base = read_json(base_path)
        if base is not None and fingerprint(base) == fingerprint(theirs):
            continue
        mine_path = config_dir / name
        mine = read_json(mine_path)
        if mine is None:
            continue
        try:
            merged, report = merge(base, theirs, mine)
            if merged != mine:
                save(mine_path, merged)
        except (ValueError, KeyError, TypeError) as error:
            entry["error"] = f"{version}: {error}"
            lines.append(f"{name}: not merged ({error})")
            continue
        entry.pop("error", None)
        write_json(base_path, theirs)
        counts = {k: len(v) for k, v in report.items() if k != "conflicts"}
        entry.update({"fingerprint": fingerprint(theirs), "version": version})
        if any(counts.values()) or report["conflicts"]:
            entry["update"] = {"version": version, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               **{k: v for k, v in report.items() if k != "conflicts"}, "seen": False}
            known = {normalize_text(c["name"]) for c in entry.get("conflicts", [])}
            entry["conflicts"] = entry.get("conflicts", []) + [c for c in report["conflicts"] if normalize_text(c["name"]) not in known]
            lines.append(f"{name}: " + ", ".join(f"{v} {k}" for k, v in counts.items() if v) + (f", {len(report['conflicts'])} conflicts" if report["conflicts"] else ""))
    save_state(config_dir, state)
    return lines


def merge_keywords(base: Optional[List[str]], theirs: List[str], mine: List[str]) -> List[str]:
    """Registry keywords: the pack's additions and removals, the user's kept."""
    norm = normalize_text
    have = {norm(k) for k in mine}
    out = list(mine)
    for keyword in theirs:
        if norm(keyword) not in have and (base is None or norm(keyword) not in {norm(k) for k in base}):
            out.append(keyword)
            have.add(norm(keyword))
    if base is not None:
        dropped = {norm(k) for k in base} - {norm(k) for k in theirs}
        out = [k for k in out if norm(k) not in dropped]
    return out
