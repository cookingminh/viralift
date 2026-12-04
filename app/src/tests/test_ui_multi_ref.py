"""Streamlit smoke tests for runs with several references (ui/multi_reference.py).

Like test_ui_smoke.py these run the real app with AppTest on the git-ignored
sample genomes (two PEDV references) and tblastn, and skip without them.
Saved references go to tmp_path and logging is stubbed, so app/config and
logs/ are never touched.
"""
import itertools
import shutil
from pathlib import Path

import pytest
from Bio import SeqIO
from streamlit.testing.v1 import AppTest

import ui.fasta_names
import ui.reference_library
import ui.services
import ui.stages.resolve
from app.src.features.multi_ref import load_reference
from app.src.io.genbank_parser import load_genbank_records, load_single_genbank
from app.src.pipeline import PipelineConfig, run_pipeline_multi
from ui.state import REGISTRY_PATH


ROOT = Path(__file__).resolve().parents[3]
APP = str(ROOT / "ui" / "streamlit_app.py")
PED = ROOT / "app" / "data" / "PED"
REF_FILES = [PED / "PED_ref_1.gb", PED / "PED_ref_2.gb"]
QUERY_FILE = PED / "PED_100seqs.gb"
PRRS_REF = ROOT / "app" / "data" / "PRRS" / "PRRS_ref_test.gb"
N_RECORDS = 3

requires_sample_data = pytest.mark.skipif(
    shutil.which("tblastn") is None or not all(path.exists() for path in [*REF_FILES, QUERY_FILE, PRRS_REF]),
    reason="needs tblastn and the PEDV / PRRSV sample genomes in app/data",
)


@pytest.fixture(autouse=True)
def _quiet_side_effects(monkeypatch, tmp_path):
    monkeypatch.setattr(ui.reference_library, "REFERENCE_DIR", tmp_path / "references")
    monkeypatch.setattr(ui.fasta_names, "SETTINGS_FILE", tmp_path / "export_settings.json")
    for name in ("log_run_start", "log_run_complete", "log_alias_added", "log_canonical_added"):
        monkeypatch.setattr(ui.services, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(ui.stages.resolve, "log_session_decisions", lambda *args, **kwargs: None)
    monkeypatch.delenv("VIRALIFT_LLM_ENABLED", raising=False)


def _app(**state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=300)
    for key, value in state.items():
        at.session_state[key] = value
    return at


def _assert_clean(at: AppTest) -> None:
    assert not at.exception, [item.value for item in at.exception]


def _page_html(at: AppTest) -> str:
    return " ".join(element.proto.body for element in at.get("html"))


@pytest.fixture(scope="module")
def small_query(tmp_path_factory) -> Path:
    """The first few PEDV records, so a run takes seconds."""
    path = tmp_path_factory.mktemp("query") / "ped_small.gb"
    records = load_genbank_records(QUERY_FILE)[:N_RECORDS]
    SeqIO.write(records, path, "genbank")
    return path


@pytest.fixture(scope="module")
def ped_multi_run(small_query):
    references = [load_reference(load_single_genbank(path), None, str(REGISTRY_PATH)) for path in REF_FILES]
    main = references[0]
    query_records = load_genbank_records(small_query)
    result = run_pipeline_multi(
        references, query_records, main.alias_lookup, PipelineConfig(catch_record_errors=True),
    )
    return {
        "references": references,
        "reference_choices": result.reference_choices,
        "reference_errors": result.reference_errors,
        "ref_record": main.record,
        "ref_features": main.features,
        "ref_feature_type": main.feature_type,
        "alias_config_path": main.alias_config_path,
        "alias_lookup": main.alias_lookup,
        "virus_name": main.virus_name,
        "canonical_list": sorted(set(main.alias_lookup.values())),
        "query_records": query_records,
        "all_results": result.all_results,
    }


def _save(path: Path, virus: str):
    record = load_single_genbank(path)
    ui.reference_library.save_reference(path, record, virus, "CDS", 7)
    return record.id


# ── Setup ────────────────────────────────────────────────────────────────

@requires_sample_data
def test_several_references_are_compared_before_the_run(small_query):
    ids = [_save(path, "Porcine epidemic diarrhea virus") for path in REF_FILES]
    at = _app(crawler_query_path=str(small_query))
    at.run()
    _assert_clean(at)
    at.segmented_control(key="ref_mode").set_value("several").run()
    _assert_clean(at)
    # The detected virus's saved references are picked for the user.
    assert sorted(at.multiselect(key="multi_saved").value) == sorted(ids)
    page = _page_html(at)
    assert "Your references and how they differ" in page
    assert "vl-refcard ref-a is-main" in page and "vl-refcard ref-b" in page
    assert "vl-gt" in page  # the gene-by-gene table
    continue_button = next(button for button in at.button if button.label == "Continue")
    assert not continue_button.disabled
    assert any("2 references" in caption.value for caption in at.caption)


@requires_sample_data
def test_the_main_reference_comes_first(small_query):
    ids = [_save(path, "Porcine epidemic diarrhea virus") for path in REF_FILES]
    at = _app(crawler_query_path=str(small_query))
    at.run()
    at.segmented_control(key="ref_mode").set_value("several").run()
    at.selectbox(key="multi_main").set_value(f"saved:{ids[1]}").run()
    _assert_clean(at)
    page = _page_html(at)
    # The second reference is now A, the main one.
    assert page.index(ids[1]) < page.index(ids[0])


@requires_sample_data
def test_the_virus_default_reference_is_the_main_one(small_query, monkeypatch):
    # The first saved is the default; the second was used later, so it is listed first.
    clock = itertools.count(1)
    with monkeypatch.context() as patch:
        patch.setattr(ui.reference_library, "_now", lambda: f"2026-01-01T00:00:{next(clock):02d}+00:00")
        ids = [_save(path, "Porcine epidemic diarrhea virus") for path in REF_FILES]
    at = _app(crawler_query_path=str(small_query))
    at.run()
    at.segmented_control(key="ref_mode").set_value("several").run()
    _assert_clean(at)
    assert at.selectbox(key="multi_main").value == f"saved:{ids[0]}"
    assert any(f"with your default {ids[0]} as the main one" in caption.value for caption in at.caption)


@requires_sample_data
def test_references_of_different_viruses_are_refused(small_query):
    _save(REF_FILES[0], "Porcine epidemic diarrhea virus")
    prrs = _save(PRRS_REF, "PRRSV")
    at = _app(crawler_query_path=str(small_query))
    at.run()
    at.segmented_control(key="ref_mode").set_value("several").run()
    at.multiselect(key="multi_saved").select(prrs).run()
    _assert_clean(at)
    assert "All references must be the same virus" in _page_html(at)
    assert next(button for button in at.button if button.label == "Continue").disabled
    assert any(caption.value == "Fix the references above to continue." for caption in at.caption)


@requires_sample_data
def test_one_reference_needs_a_second_to_compare(small_query):
    ref_id = _save(REF_FILES[0], "Porcine epidemic diarrhea virus")
    at = _app(crawler_query_path=str(small_query))
    at.run()
    at.segmented_control(key="ref_mode").set_value("several").run()
    at.multiselect(key="multi_saved").set_value([ref_id]).run()
    _assert_clean(at)
    page = _page_html(at)
    assert "Add one more reference" in page
    assert "1 reference · " in page
    assert next(button for button in at.button if button.label == "Continue").disabled
    # The hint by Continue says what is missing, not "a reference and a query file".
    assert [caption.value for caption in at.caption if "to continue" in caption.value] == [
        "Pick one more reference to continue."
    ]


@requires_sample_data
def test_a_run_with_several_references_reaches_the_results(small_query):
    ids = [_save(path, "Porcine epidemic diarrhea virus") for path in REF_FILES]
    at = _app(crawler_query_path=str(small_query))
    at.run()
    at.segmented_control(key="ref_mode").set_value("several").run()
    next(button for button in at.button if button.label == "Continue").click().run()
    _assert_clean(at)
    assert at.session_state.stage == "results"
    assert [ref.label for ref in at.session_state.references] == ids
    assert set(at.session_state.reference_choices) == {r.id for r in load_genbank_records(small_query)}
    assert "References used" in _page_html(at)


def _three_references_script():
    import streamlit as st
    from app.src.features.multi_ref import load_reference
    from app.src.io.genbank_parser import load_genbank_records, load_single_genbank
    from ui import multi_reference
    from ui.state import REGISTRY_PATH, _init_state

    _init_state()
    third = load_genbank_records(st.session_state.third_path)[0]
    references = [
        load_reference(load_single_genbank(path), None, str(REGISTRY_PATH)) for path in st.session_state.ref_paths
    ] + [load_reference(third, None, str(REGISTRY_PATH))]
    multi_reference.render_comparison(references, "t")


@requires_sample_data
def test_three_references_pick_the_pair_to_compare():
    at = AppTest.from_function(_three_references_script, default_timeout=300)
    at.session_state["ref_paths"] = [str(path) for path in REF_FILES]
    at.session_state["third_path"] = str(QUERY_FILE)
    at.run()
    _assert_clean(at)
    assert "vl-idm" in _page_html(at)  # identity between every two references
    pick = at.segmented_control(key="cmp_pair_t")
    assert pick.value == 0 and len(pick.options) == 3
    pick.set_value(2).run()  # B <-> C
    _assert_clean(at)


# ── Results ──────────────────────────────────────────────────────────────

@requires_sample_data
def test_results_show_which_reference_each_record_used(ped_multi_run):
    at = _app(stage="results", **ped_multi_run)
    at.run()
    _assert_clean(at)
    page = _page_html(at)
    assert "References used" in page
    assert "Every record against the reference it used" in page
    # The record card says which reference it used, and why.
    assert "Why this reference" in page


@requires_sample_data
@pytest.mark.parametrize("sort", ["margin", "identity"])
def test_results_sort_and_filter_by_reference(ped_multi_run, sort):
    at = _app(stage="results", map_sort=sort, **ped_multi_run)
    at.run()
    _assert_clean(at)
    second = ped_multi_run["references"][1].label
    at.selectbox(key="map_ref").set_value(second).run()
    _assert_clean(at)
    shown = [q for q, c in ped_multi_run["reference_choices"].items() if c.chosen == second]
    assert f"{len(shown)} of {N_RECORDS} records" in _page_html(at)


@requires_sample_data
def test_results_open_a_gene_of_every_record(ped_multi_run):
    for record_id, features in ped_multi_run["all_results"]:
        gene = next((f.name for f in features if f.query_start is not None), None)
        at = _app(stage="results", map_record=record_id, map_gene=gene, **ped_multi_run)
        at.run()
        _assert_clean(at)


@requires_sample_data
def test_results_export_names_the_reference(ped_multi_run):
    from ui.services import _results_to_df

    frame = _results_to_df(ped_multi_run["all_results"])
    labels = {ref.label for ref in ped_multi_run["references"]}
    assert set(frame["reference"]) <= labels
    at = _app(stage="results", results_view="Export", **ped_multi_run)
    at.run()
    _assert_clean(at)


def test_one_reference_tsv_has_no_reference_column():
    from app.src.lifting.base import LiftedFeature
    from ui.services import _results_to_df

    row = LiftedFeature(
        name="A", source_name=None, ref_start=1, ref_end=9, strand="+", query_start=1, query_end=9,
        sequence="ATG", coverage=1.0, status="ok", method="tblastn",
    )
    assert "reference" not in _results_to_df([("Q", [row])]).columns


@requires_sample_data
def test_a_gene_from_another_reference_says_so(ped_multi_run):
    import dataclasses

    # PEDV's two references share every gene, so mark one row as taken from
    # the reference the record did not choose, as a JEV run would.
    record_id, features = ped_multi_run["all_results"][0]
    chosen = ped_multi_run["reference_choices"][record_id].chosen
    other = next(ref.label for ref in ped_multi_run["references"] if ref.label != chosen)
    index = next(i for i, f in enumerate(features) if f.query_start is not None)
    moved = dataclasses.replace(features[index], reference=other)
    all_results = [(record_id, features[:index] + [moved] + features[index + 1:])] + ped_multi_run["all_results"][1:]
    at = _app(stage="results", map_record=record_id, map_gene=moved.name, **{**ped_multi_run, "all_results": all_results})
    at.run()
    _assert_clean(at)
    assert "comes from reference" in _page_html(at)


def test_why_this_reference_says_when_the_main_one_was_kept():
    from app.src.features.multi_ref import ReferenceChoice, ReferenceFit
    from ui.multi_reference import choice_html

    a = ReferenceFit("AF315119.1", 0.900, 10, 10, 90.0, "tblastn")
    b = ReferenceFit("NC_001437.1", 0.906, 10, 10, 90.6, "tblastn")
    letters = {"AF315119.1": "A", "NC_001437.1": "B"}
    kept = choice_html(ReferenceChoice("r", "AF315119.1", [a, b]), letters)
    assert "B fits 0.6 points better, under the 2 needed to leave A" in kept
    switched = choice_html(ReferenceChoice("r", "NC_001437.1", [a, ReferenceFit("NC_001437.1", 0.95, 10, 10, 95.0, "tblastn")]), letters)
    assert "needed to leave" not in switched


@requires_sample_data
def test_results_count_the_records_that_kept_the_main_reference(ped_multi_run):
    from app.src.features.multi_ref import ReferenceChoice, ReferenceFit

    a, b = (ref.label for ref in ped_multi_run["references"])
    record_id = ped_multi_run["all_results"][0][0]
    choices = dict(ped_multi_run["reference_choices"])
    choices[record_id] = ReferenceChoice(record_id, a, [
        ReferenceFit(a, 0.900, 7, 7, 90.0, "annotation"), ReferenceFit(b, 0.906, 7, 7, 90.6, "annotation"),
    ])
    for other in choices:
        if other != record_id:
            choices[other] = ReferenceChoice(other, a, [ReferenceFit(a, 0.95, 7, 7, 95.0, "annotation")])
    at = _app(stage="results", **{**ped_multi_run, "reference_choices": choices})
    at.run()
    _assert_clean(at)
    assert any("1 record kept A although another reference fit it up to 2 points better" in c.value for c in at.caption)


# ── which reference each gene looks most like ───────────────────────────

def _split_choice(record_id, chosen, a="AF315119.1", b="NC_001437.1"):
    """A record whose capsid looks like B and whose Lpro looks like A."""
    from app.src.features.multi_ref import GeneAffinity, ReferenceChoice, ReferenceFit

    return ReferenceChoice(
        record_id, chosen,
        [ReferenceFit(a, 0.9, 10, 10, 90.0, "tblastn"), ReferenceFit(b, 0.91, 10, 10, 91.0, "tblastn")],
        "tblastn",
        affinities=[
            GeneAffinity("Lpro", {a: 99.0, b: 92.0}, 200),
            GeneAffinity("VP1", {a: 70.0, b: 95.0}, 210),
        ],
    )


def test_gene_by_gene_names_the_genes_that_point_at_another_reference():
    from ui.multi_reference import affinity_html

    letters = {"AF315119.1": "A", "NC_001437.1": "B"}
    page = affinity_html(_split_choice("r", "AF315119.1"), letters)
    assert "Gene by gene" in page
    assert "VP1 +25" in page and "Lpro +7" in page
    # The gene that disagrees with the reference the record used is named.
    assert "VP1 looks more like B than like A, the reference this record used." in page
    # A split record says what it can and cannot mean.
    assert "not a recombination test" in page


def test_gene_by_gene_is_silent_when_every_gene_agrees():
    from app.src.features.multi_ref import GeneAffinity, ReferenceChoice
    from ui.multi_reference import affinity_html

    letters = {"AF315119.1": "A", "NC_001437.1": "B"}
    agreed = ReferenceChoice("r", "NC_001437.1", [], "tblastn", affinities=[
        GeneAffinity("VP1", {"AF315119.1": 70.0, "NC_001437.1": 95.0}, 210),
    ])
    assert affinity_html(agreed, letters) == ""


@requires_sample_data
def test_results_count_the_records_whose_genes_point_elsewhere(ped_multi_run):
    record_id = ped_multi_run["all_results"][0][0]
    a, b = (ref.label for ref in ped_multi_run["references"])
    choices = dict(ped_multi_run["reference_choices"])
    choices[record_id] = _split_choice(record_id, a, a=a, b=b)
    at = _app(stage="results", **{**ped_multi_run, "reference_choices": choices})
    at.run()
    _assert_clean(at)
    assert any(
        "1 record has genes that look most like a reference it did not use" in c.value
        for c in at.caption
    )
