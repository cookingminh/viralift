"""The alias pack merge: the pack's changes reach the user, the user's own
changes are never lost, and disagreements become conflicts."""
import json

from app.src.alias import alias_pack as ap
from app.src.alias.alias_manager import save_validated_alias_config, validate_alias_config


def cfg(genes, excluded=(), notes="n"):
    return {"virus": "X", "notes": notes, "excluded_names": list(excluded), "canonical_names": {k: list(v) for k, v in genes.items()}}


BASE = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, ["polyprotein"])


def aliases(c, gene):
    return c["canonical_names"][gene] if isinstance(c["canonical_names"][gene], list) else c["canonical_names"][gene]["aliases"]


def test_pack_additions_reach_an_untouched_config():
    theirs = cfg({"ORF5": ["GP5", "glycoprotein 5", "GP5a"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"], "ORF7": ["N"]}, ["polyprotein"])
    merged, report = ap.merge(BASE, theirs, BASE)
    assert "GP5a" in aliases(merged, "ORF5") and aliases(merged, "ORF7") == ["N"]
    assert report["added"] == ["GP5a", "N"] or set(report["added"]) == {"GP5a", "N"}
    assert report["genes"] == ["ORF7"] and not report["conflicts"]
    assert not validate_alias_config(merged)


def test_the_users_changes_are_kept():
    mine = cfg({"ORF5": ["GP5", "my5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, ["polyprotein"])  # removed "glycoprotein 5", added "my5"
    theirs = cfg({"ORF5": ["GP5", "glycoprotein 5", "GP5a"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, ["polyprotein"])
    merged, report = ap.merge(BASE, theirs, mine)
    assert aliases(merged, "ORF5") == ["GP5", "my5", "GP5a"]          # removal and addition kept, pack addition in
    assert not report["conflicts"]


def test_same_answer_is_not_a_conflict():
    mine = cfg({"ORF5": ["GP5", "glycoprotein 5", "GP5a"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, ["polyprotein"])
    theirs = mine
    merged, report = ap.merge(BASE, theirs, mine)
    assert merged == mine and not any(report.values())


def test_different_answers_are_a_conflict_and_the_user_wins_meanwhile():
    mine = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a", "nsp2"], "ORF2a": ["GP2"]}, ["polyprotein"])
    theirs = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"], "NSP2": ["nsp2 protein"]}, ["polyprotein"])
    merged, report = ap.merge(BASE, theirs, mine)
    assert "nsp2" in aliases(merged, "ORF1a") and "NSP2" not in merged["canonical_names"]
    assert report["conflicts"] == [{"name": "NSP2", "mine": "ORF1a", "viralift": "NSP2", "gene": True}]
    assert not validate_alias_config(merged)
    resolved = ap.take_pack(theirs, theirs, merged, "NSP2")
    assert "nsp2" not in [a.lower() for a in aliases(resolved, "ORF1a")]
    assert aliases(resolved, "NSP2") == ["nsp2 protein"]
    assert not validate_alias_config(resolved)


def test_moved_alias_conflict():
    mine = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "ORF2a": []}, ["polyprotein", "GP2"])   # user excluded GP2
    theirs = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "ORF2a": [], "GP2b": ["GP2"]}, ["polyprotein"])
    merged, report = ap.merge(BASE, theirs, mine)
    assert {"name": "GP2", "mine": "excluded", "viralift": "GP2b", "gene": False} in report["conflicts"]
    assert "GP2" in merged["excluded_names"]


def test_pack_drop_keeps_a_users_remapping_and_removes_untouched():
    mine = cfg({"ORF5": ["GP5"], "ORF1a": ["pp1a", "glycoprotein 5"], "ORF2a": ["GP2"]}, ["polyprotein"])
    theirs = cfg({"ORF5": ["GP5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, [])
    merged, report = ap.merge(BASE, theirs, mine)
    assert "glycoprotein 5" in aliases(merged, "ORF1a")      # the user's move stands
    assert "polyprotein" not in merged["excluded_names"]       # untouched: follows the pack
    assert not report["conflicts"]


def test_renamed_gene_carries_the_users_aliases():
    mine = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2", "mine2"]}, ["polyprotein"])
    theirs = {**cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "GP2a": ["GP2", "ORF2a"]}, ["polyprotein"]), "renamed_genes": {"ORF2a": "GP2a"}}
    merged, report = ap.merge(BASE, theirs, mine)
    assert "ORF2a" not in merged["canonical_names"]
    assert {"GP2", "mine2", "ORF2a"} <= set(aliases(merged, "GP2a"))
    assert not report["conflicts"] and not validate_alias_config(merged)


def test_deleted_gene_stays_deleted():
    mine = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"]}, ["polyprotein"])        # user deleted ORF2a
    theirs = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2", "GP2 new"]}, ["polyprotein"])
    merged, _ = ap.merge(BASE, theirs, mine)
    assert "ORF2a" not in merged["canonical_names"]


def test_bootstrap_only_adds():
    mine = cfg({"ORF5": ["GP5", "mine5"], "ORF1a": ["pp1a"]}, [])
    theirs = cfg({"ORF5": ["GP5", "glycoprotein 5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, ["polyprotein"])
    merged, report = ap.merge(None, theirs, mine)
    assert set(aliases(merged, "ORF5")) == {"GP5", "mine5", "glycoprotein 5"} and aliases(merged, "ORF2a") == ["GP2"]
    assert "polyprotein" in merged["excluded_names"] and not report["conflicts"]


def test_origins_and_revert():
    mine = cfg({"ORF5": ["GP5", "my5"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, ["polyprotein"])
    o = ap.origins(BASE, mine)
    assert o["yours"] == {"ORF5": ["my5"]} and o["removed"] == {"ORF5": ["glycoprotein 5"]}
    assert ap.changes(BASE, mine)["count"] == 2
    reverted = ap.revert_gene(BASE, mine, "ORF5")
    assert sorted(aliases(reverted, "ORF5")) == ["GP5", "glycoprotein 5"]
    assert ap.changes(BASE, reverted)["count"] == 0


def test_keywords():
    assert ap.merge_keywords(["a", "b"], ["a", "c"], ["a", "b", "mine"]) == ["a", "mine", "c"]
    assert ap.merge_keywords(None, ["a", "c"], ["a"]) == ["a", "c"]


def test_sync_files(tmp_path):
    bundled, config = tmp_path / "bundled", tmp_path / "config"
    bundled.mkdir(); config.mkdir()
    (bundled / "x_alias.json").write_text(json.dumps(BASE))
    (config / "x_alias.json").write_text(json.dumps(BASE))
    ap.sync(bundled, config, ["x_alias.json"], ["x_alias.json"], "0.4.0", save_validated_alias_config)
    assert ap.base_config(config, "x_alias.json") == BASE
    mine = json.loads((config / "x_alias.json").read_text())
    aliases(mine, "ORF5").append("my5")
    (config / "x_alias.json").write_text(json.dumps(mine))
    theirs = cfg({"ORF5": ["GP5", "glycoprotein 5", "GP5a"], "ORF1a": ["pp1a"], "ORF2a": ["GP2"]}, ["polyprotein"])
    (bundled / "x_alias.json").write_text(json.dumps(theirs))
    lines = ap.sync(bundled, config, ["x_alias.json"], [], "0.5.0", save_validated_alias_config)
    after = json.loads((config / "x_alias.json").read_text())
    assert aliases(after, "ORF5") == ["GP5", "glycoprotein 5", "my5", "GP5a"]
    state = ap.load_state(config)["files"]["x_alias.json"]
    assert state["update"]["added"] == ["GP5a"] and state["update"]["version"] == "0.5.0" and lines
    assert ap.base_config(config, "x_alias.json") == theirs
    assert ap.sync(bundled, config, ["x_alias.json"], [], "0.5.0", save_validated_alias_config) == []  # nothing new
