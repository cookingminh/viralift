import json
import shutil

import pytest

from validation.valkit.datasets import load_datasets
from validation.valkit.paths import CONFIGS, ROOT


def test_dataset_config_is_well_formed():
    datasets = load_datasets()
    # The three original viruses must stay; JEV and any later virus may be added.
    assert {"prrs", "fmd", "ped"} <= set(datasets)
    for label, ds in datasets.items():
        assert ds["references"] and ds["query"] and ds["feature_level"] in ("CDS", "mat_peptide")
        assert ds["virus"], f"{label} declares no virus"


def test_engine_config_points_at_existing_adapters():
    engines = json.loads((CONFIGS / "engines.json").read_text(encoding="utf-8"))["engines"]
    production = [name for name, e in engines.items() if e["production"]]
    assert production == ["viralift_tblastn", "viralift_pipeline"]
    for name in production:
        assert (ROOT / "validation" / "valkit" / "engines" / f"{engines[name]['adapter']}.py").exists()


@pytest.mark.skipif(shutil.which("tblastn") is None, reason="tblastn (BLAST+) not installed on PATH")
def test_runner_manifest_records_tool_versions():
    from validation.valkit.runner import environment_manifest
    env = environment_manifest()
    assert env["tblastn"].startswith("tblastn:")
    assert env["python"] and env["biopython"]


def test_gene_groups_name_only_genes_the_reference_has():
    """A declared gene group must not contain a typo: every gene it names has to
    exist in the dataset's reference, or its rows would silently vanish."""
    from validation.valkit.datasets import load_datasets, load_reference_bundle
    from pathlib import Path

    for label, ds in load_datasets().items():
        groups = ds.get("gene_groups")
        if not groups:
            continue
        ref_path = Path(ds["references"][0])
        if not ref_path.exists():
            continue  # app/data is git-ignored; skip where the genomes are absent
        ref_genes = {f["name"] for f in load_reference_bundle(ref_path)["features"]}
        named = [g for genes in groups.values() for g in genes]
        assert len(named) == len(set(named)), f"{label}: a gene is in two groups"
        missing = sorted(set(named) - ref_genes)
        assert not missing, f"{label}: gene_groups name genes the reference lacks: {missing}"
