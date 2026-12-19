"""Sequence crawler: which fetched records are kept, and the ledger of
accessions fetched before. No network: a finished download is simulated."""
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

ROOT = Path(__file__).resolve().parents[2]
QUERY = ROOT / "app" / "data" / "PRRS" / "PRRSV_test.gb"

pytestmark = pytest.mark.skipif(not QUERY.exists(), reason="PRRSV test data not present")


@pytest.fixture
def crawl(tmp_path, monkeypatch):
    from Bio import SeqIO

    from web import library

    crawl_dir = tmp_path / "gbcrawler"
    registry = tmp_path / "registry.json"
    registry.write_text('{"viruses": [{"virus_name": "PRRSV", "keywords": ["porcine reproductive", "betaarterivirus"]}]}', encoding="utf-8")
    monkeypatch.setattr(library, "CRAWL_DIR", crawl_dir)
    monkeypatch.setattr(library, "LEDGER", tmp_path / "ledger.txt")
    monkeypatch.setattr(library, "REGISTRY_PATH", registry)
    records = list(SeqIO.parse(str(QUERY), "genbank"))[:3]

    def folder(name):
        out = crawl_dir / name
        out.mkdir(parents=True)
        SeqIO.write(records, str(out / "raw_combined.gb"), "genbank")
        return out

    return library, folder, [r.id for r in records]


def test_query_run_skips_records_fetched_before(crawl):
    library, folder, ids = crawl
    first = library._split(folder("a"), True)
    assert first["new"] == 3 and first["dup_in_ledger"] == 0
    again = library._split(folder("b"), True)
    assert again["new"] == 0 and again["dup_in_ledger"] == 3 and again["files"] == []
    assert library.LEDGER.read_text().split() == ids  # recorded once


def test_accession_list_keeps_records_fetched_before(crawl):
    library, folder, ids = crawl
    library._split(folder("a"), True)
    kept = library._split(folder("b"), False)
    assert kept["new"] == 3 and kept["fetched_before"] == 3
    assert sum(f["records"] for f in kept["files"]) == 3
    assert library.LEDGER.read_text().split() == ids  # not written twice


def test_resplit_keeps_everything_without_fetching_again(crawl):
    library, folder, _ = crawl
    library._split(folder("a"), True)
    empty = library._split(folder("b"), True)
    assert empty["files"] == []
    redone = library.resplit({"folder": empty["folder"]})
    assert redone["fetched_before"] == 3 and sum(f["records"] for f in redone["files"]) == 3


def test_resplit_only_inside_the_crawler_folder(crawl, tmp_path):
    library, _, _ = crawl
    from web.core import StepError

    with pytest.raises(StepError):
        library.resplit({"folder": str(tmp_path)})
