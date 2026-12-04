# Step 1 · Setup — pick the reference (saved or uploaded) and the query, and
# configure the run. The query is read first: the virus it is detected as
# decides which saved reference to suggest (ui/reference_library.py).
import html
import io
import re
import streamlit as st
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from Bio import SeqIO
from app.src.alias.alias_bootstrap import build_seed_alias_config_from_ref
from app.src.features.multi_ref import (
    MAX_REFERENCES, SWITCH_MARGIN, Reference, load_reference, merged_features, reference_set_problems,
)
from app.src.features.ref_loader import prepare_reference_features
from app.src.io.genbank_parser import load_genbank_records, load_single_genbank
from app.src.io.run_logger import log_error
from ui.components import _card, _render_callout, _render_page_intro, _render_section_title
from ui.guide import _open_guide
from ui.i18n import _t, _tn
from ui.services import _load_excluded_names, _record_metadata_candidates, _save_upload, _scan_unknown_names, _scan_unknown_ref_names, _suggest_virus_name
from ui.reference_library import (
    DETECT_BYTES,
    detect_virus_in_bytes,
    list_references,
    reference_file,
    remove_reference,
    suggest_reference,
)
from ui.state import REGISTRY_PATH
from ui import genome_map
from ui import multi_reference


UPLOAD_NEW = "__upload__"
# Reference mode (segmented control above the reference picker).
ONE, SEVERAL = "one", "several"
# Record lengths come from the LOCUS lines, so the preview never parses the query.
LOCUS_LENGTH = re.compile(rb"^LOCUS\s+\S+\s+(\d+)\s+bp", re.MULTILINE)
# Below this share of the reference length a query record counts as partial.
PARTIAL_SHARE = 0.6
# (virus_name, records matched, records checked)
VirusMatch = Tuple[str, int, int]


def _clear_crawler_query() -> None:
    st.session_state.crawler_query_path = None
    st.session_state.crawler_query_label = ""


def _forget_reference(ref_id: str) -> None:
    remove_reference(ref_id)
    st.session_state.ref_choice = UPLOAD_NEW


def _query_virus(query_file, crawled_query_path: Optional[str]) -> Tuple[Optional[str], Optional[VirusMatch]]:
    """(cache key, detected virus) for the current query; detection runs once per file."""
    if query_file is not None:
        key = f"upload:{getattr(query_file, 'file_id', None) or query_file.name}"
    elif crawled_query_path:
        key = f"path:{crawled_query_path}"
    else:
        return None, None
    cache = st.session_state.query_virus_cache
    if key not in cache:
        try:
            if query_file is not None:
                head = query_file.getvalue()[:DETECT_BYTES]
            else:
                with open(crawled_query_path, "rb") as handle:
                    head = handle.read(DETECT_BYTES)
            cache[key] = detect_virus_in_bytes(head, REGISTRY_PATH)
        except Exception as e:  # a convenience only: never block the upload
            log_error("detecting query virus", e)
            cache[key] = None
    return key, cache[key]


def _reference_label(entry: Dict) -> str:
    label = _t(
        "ref_option",
        virus=entry.get("virus_name") or _t("unknown_virus"),
        id=entry["id"],
        length=f"{entry.get('length', 0):,}",
        genes=entry.get("genes", 0),
    )
    return f"{label} · {_t('ref_default')}" if entry.get("default") else label


def _render_reference_picker(query_key: Optional[str], query_virus: Optional[VirusMatch]):
    """Saved-reference dropdown plus uploader. Returns (saved entry, uploaded file)."""
    saved = list_references()
    if not saved:
        ref_file = st.file_uploader(
            "Reference GenBank (.gb)", type=["gb", "gbk"], key="ref_upload", label_visibility="collapsed"
        )
        st.caption(_t("ref_saved_hint"))
        return None, ref_file

    by_id = {entry["id"]: entry for entry in saved}
    suggestion = suggest_reference(query_virus[0] if query_virus else None, saved)
    # Pre-select the suggestion once per query file, unless a reference was
    # already uploaded by hand; after that the user's choice stands.
    if (
        suggestion
        and st.session_state.ref_suggested_for != query_key
        and not st.session_state.get("ref_upload")
    ):
        st.session_state.ref_choice = suggestion["id"]
        st.session_state.ref_suggested_for = query_key
    if st.session_state.get("ref_choice") not in (*by_id, UPLOAD_NEW):
        st.session_state.ref_choice = UPLOAD_NEW

    choice = st.selectbox(
        _t("saved_reference"),
        [*by_id, UPLOAD_NEW],
        format_func=lambda value: _t("ref_upload_new") if value == UPLOAD_NEW else _reference_label(by_id[value]),
        key="ref_choice",
        label_visibility="collapsed",
    )
    if choice == UPLOAD_NEW:
        ref_file = st.file_uploader(
            "Reference GenBank (.gb)", type=["gb", "gbk"], key="ref_upload", label_visibility="collapsed"
        )
        if query_virus and not suggestion:
            st.caption(_t("ref_none_for_virus", virus=query_virus[0]))
        return None, ref_file

    entry = by_id[choice]
    if query_virus and entry.get("virus_name") and entry["virus_name"] != query_virus[0]:
        _render_callout(
            html.escape(_t("ref_virus_mismatch", ref_virus=entry["virus_name"], query_virus=query_virus[0])),
            tone="warn",
            icon="!",
        )
    elif suggestion and entry["id"] == suggestion["id"]:
        _render_callout(
            html.escape(_t(
                "ref_suggested",
                virus=query_virus[0],
                kind=_t("ref_default") if entry.get("default") else _t("ref_most_recent"),
            )),
            tone="ok",
            icon="✓",
        )
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.caption(entry.get("description", ""))
        st.button(
            _t("forget_reference"),
            icon=":material/delete:",
            type="tertiary",
            key="forget_reference",
            help=_t("forget_reference_help"),
            on_click=_forget_reference,
            args=(entry["id"],),
        )
    return entry, None


def _source(saved_ref: Optional[Dict], ref_file) -> Optional[Dict]:
    """A reference to load: a saved library entry or an uploaded file."""
    if saved_ref:
        return {"key": f"saved:{saved_ref['id']}", "name": saved_ref["id"], "entry": saved_ref}
    if ref_file is not None:
        return {"key": f"upload:{getattr(ref_file, 'file_id', None) or ref_file.name}", "name": ref_file.name, "file": ref_file}
    return None


def _read_source(source: Dict):
    if source.get("entry"):
        return load_single_genbank(reference_file(source["entry"]))
    text = source["file"].getvalue().decode("utf-8", errors="replace")
    records = list(SeqIO.parse(io.StringIO(text), "genbank"))
    if len(records) != 1:
        raise ValueError(f"Expected 1 record, found {len(records)} in {source['file'].name}")
    return records[0]


def _reference_preview(saved_ref: Optional[Dict], ref_file) -> Optional[Dict]:
    """The chosen reference's genes as the run will read them, cached per file."""
    source = _source(saved_ref, ref_file)
    if source is None:
        return None
    key = source["key"]
    cache = st.session_state.setdefault("ref_preview_cache", {})
    if key not in cache:
        try:
            record = _read_source(source)
            features, feature_type, alias_path, virus, _ = prepare_reference_features(
                ref_record=record, alias_config_arg=None, alias_registry_arg=str(REGISTRY_PATH),
            )
            cache[key] = {
                "ref": genome_map.reference_payload(record.id, len(record.seq), features, feature_type),
                "feature_type": feature_type,
                "genes": len(features),
                "alias": Path(alias_path).name if alias_path else None,
                "raw": [f.get("raw_name") or f.get("name") for f in features if f.get("name_source") == "raw"],
            }
        except Exception as e:  # shown in the preview; the run reports it again
            log_error("previewing the reference", e)
            cache[key] = {"error": str(e)}
    return cache[key]


def _missing_hint(mode: str, references: List[Reference], problems: List[str], has_ref: bool, has_query: bool) -> str:
    """What still stands between the user and Continue, named."""
    if mode == SEVERAL:
        if problems:
            return _t("hint_fix_refs")
        need = max(0, 2 - len(references))
        if not need:
            return _t("hint_query")
        return _tn("hint_refs" if has_query else "hint_refs_query", need, count=need)
    if not has_ref and not has_query:
        return _t("add_files_hint")
    return _t("hint_query") if has_ref else _t("hint_ref")


# ── several references ───────────────────────────────────────────────────

def _render_multi_picker(query_key: Optional[str], query_virus: Optional[VirusMatch]) -> List[Dict]:
    """Saved references (several) plus uploads, and which one is the main
    reference. Returns the picked references as sources, main first."""
    saved = list_references()
    by_id = {entry["id"]: entry for entry in saved}
    sources: List[Dict] = []
    if saved:
        virus = query_virus[0] if query_virus else None
        # Pre-select the detected virus's saved references once per query file,
        # its default reference first: that one becomes the main reference, which
        # most records keep (SWITCH_MARGIN), so it must not be whichever was saved last.
        if virus and st.session_state.get("multi_suggested_for") != query_key:
            matches = [entry for entry in saved if entry.get("virus_name") == virus]
            matches.sort(key=lambda entry: not entry.get("default"))
            if matches:
                st.session_state.multi_saved = [entry["id"] for entry in matches[:MAX_REFERENCES]]
                st.session_state.pop("multi_main", None)
            st.session_state.multi_suggested_note = virus if matches else None
            st.session_state.multi_suggested_main = (
                matches[0]["id"] if matches and matches[0].get("default") else None
            )
            st.session_state.multi_suggested_for = query_key
        st.session_state.multi_saved = [i for i in st.session_state.get("multi_saved", []) if i in by_id]
        picked = st.multiselect(
            _t("multi_saved"),
            list(by_id),
            # Accession first: a chip is cut short, and the virus is the same for all.
            format_func=lambda value: _t(
                "multi_option", id=value, virus=by_id[value].get("virus_name") or _t("unknown_virus"),
                genes=by_id[value].get("genes", 0),
            ),
            key="multi_saved",
            placeholder=_t("multi_saved_placeholder"),
            max_selections=MAX_REFERENCES,
        )
        sources += [_source(by_id[ref_id], None) for ref_id in picked]
    uploads = st.file_uploader(
        _t("multi_upload"), type=["gb", "gbk"], accept_multiple_files=True, key="multi_upload",
    ) or []
    sources += [_source(None, upload) for upload in uploads]

    keys = [source["key"] for source in sources]
    if len(sources) >= 2:
        if st.session_state.get("multi_main") not in keys:
            st.session_state.multi_main = keys[0]
        names = {source["key"]: source["name"] for source in sources}
        main = st.selectbox(
            _t("multi_main"),
            keys,
            format_func=lambda key: names[key],
            key="multi_main",
            help=_t("multi_main_help", margin=f"{SWITCH_MARGIN * 100:g}"),
        )
        sources.sort(key=lambda source: source["key"] != main)
    note = st.session_state.get("multi_suggested_note")
    if note and any(source.get("entry") for source in sources):
        default = st.session_state.get("multi_suggested_main")
        if default and len(sources) >= 2 and sources[0].get("entry", {}).get("id") == default:
            suggested = _t("multi_suggested_default", virus=note, main=default)
        else:
            suggested = _t("multi_suggested", virus=note)
        st.caption(suggested + " " + _t("multi_hint", max=MAX_REFERENCES))
    else:
        st.caption(_t("multi_hint", max=MAX_REFERENCES))
    return sources


def _loaded_reference(source: Dict, alias_config: Optional[str]):
    """A Reference read with `alias_config` (None: found by the registry), or
    the error text; cached per file and config."""
    cache = st.session_state.setdefault("ref_object_cache", {})
    key = (source["key"], alias_config)
    if key not in cache:
        try:
            cache[key] = load_reference(_read_source(source), alias_config, str(REGISTRY_PATH))
        except Exception as e:  # shown with the references; the run is blocked
            log_error("loading a reference", e)
            cache[key] = str(e) or e.__class__.__name__
    return cache[key]


def _problem_text(code: str, said_virus: bool) -> Optional[str]:
    kind, _, detail = code.partition(":")
    if kind == "duplicate":
        return _t("multi_problem_duplicate", labels=detail)
    if kind == "too_many":
        return _t("multi_problem_too_many", max=MAX_REFERENCES, count=detail)
    if kind == "levels":
        return _t("multi_problem_levels", detail=detail)
    if kind == "configs" and not said_virus:
        return _t("multi_problem_configs", detail=detail)
    return None


def _reference_set(sources: List[Dict]) -> Tuple[List[Reference], List[str]]:
    """The picked references, main first, all named with one alias config (the
    first reference that has one lends it to those the registry did not
    recognise), and what stops them being used together."""
    problems: List[str] = []
    pairs = []
    for source in sources:
        ref = _loaded_reference(source, None)
        if isinstance(ref, str):
            problems.append(_t("multi_problem_error", ref=source["name"], error=ref))
        else:
            pairs.append((source, ref))
    lender = next((ref for _, ref in pairs if ref.alias_config_path), None)
    references: List[Reference] = []
    said_virus = False
    for source, ref in pairs:
        if lender is not None and ref.alias_config_path != lender.alias_config_path:
            if ref.virus_name and lender.virus_name and ref.virus_name != lender.virus_name:
                problems.append(_t("multi_problem_virus", ref=ref.label, virus=ref.virus_name, main_virus=lender.virus_name))
                said_virus = True
            else:
                again = _loaded_reference(source, str(lender.alias_config_path))
                ref = again if not isinstance(again, str) else ref
        references.append(ref)
    for code in reference_set_problems(references):
        text = _problem_text(code, said_virus)
        if text:
            problems.append(text)
    return references, problems


def _render_multi_preview(references: List[Reference], problems: List[str], lengths: List[int]) -> None:
    """Who the references are and how they differ, before anything runs."""
    with _card("ref_preview"):
        main = references[0] if references else None
        caption = None
        if main is not None:
            caption = _tn(
                "multi_caption",
                len(references),
                count=len(references),
                level=main.feature_type,
                source=Path(main.alias_config_path).name if main.alias_config_path else _t("ref_preview_no_alias"),
            )
        _render_section_title(_t("multi_title"), caption)
        if references:
            st.html(multi_reference.cards_html(references))
        for problem in problems:
            _render_callout(html.escape(problem), tone="warn", icon="!")
        if problems:
            return
        if len(references) < 2:
            _render_callout(html.escape(_t("multi_need_more")), tone="info", icon="+")
            return
        multi_reference.render_comparison(references, "setup")
        if lengths:
            partial = sum(1 for length in lengths if length < PARTIAL_SHARE * main.length)
            st.caption(_t(
                "ref_preview_query",
                count=f"{len(lengths):,}",
                full=f"{len(lengths) - partial:,}",
                partial=f"{partial:,}",
                share=f"{PARTIAL_SHARE:.0%}",
            ))


def _query_lengths(query_key: Optional[str], query_file, crawled_path: Optional[str]) -> List[int]:
    if query_key is None:
        return []
    cache = st.session_state.setdefault("query_length_cache", {})
    if query_key not in cache:
        try:
            data = query_file.getvalue() if query_file is not None else Path(crawled_path).read_bytes()
            cache[query_key] = [int(length) for length in LOCUS_LENGTH.findall(data)]
        except OSError as e:
            log_error("reading query record lengths", e)
            cache[query_key] = []
    return cache[query_key]


def _render_reference_preview(preview: Dict, lengths: List[int]) -> None:
    with _card("ref_preview"):
        if preview.get("error"):
            _render_section_title(_t("ref_preview_title"))
            _render_callout(html.escape(_t("ref_preview_error", error=preview["error"])), tone="warn", icon="!")
            return
        ref = preview["ref"]
        _render_section_title(
            _t("ref_preview_title"),
            _t(
                "ref_preview_caption",
                count=preview["genes"],
                level=preview["feature_type"],
                source=preview["alias"] or _t("ref_preview_no_alias"),
            ),
        )
        genome_map.render({"view": "reference", "ref": ref}, "vl_map_reference")
        notes = []
        if preview["raw"]:
            notes.append(_t("ref_preview_raw", count=len(preview["raw"]), names=", ".join(preview["raw"][:6])))
        if lengths:
            partial = sum(1 for length in lengths if length < PARTIAL_SHARE * ref["length"])
            notes.append(_t(
                "ref_preview_query",
                count=f"{len(lengths):,}",
                full=f"{len(lengths) - partial:,}",
                partial=f"{partial:,}",
                share=f"{PARTIAL_SHARE:.0%}",
            ))
        for note in notes:
            st.caption(note)


def _references_for_run(sources: List[Dict], previewed: List[Reference]) -> Tuple[List[Reference], List[Dict]]:
    """The references read afresh from their files (uploads saved first), with
    the alias config the preview settled on. Returns them and where each came
    from, for the reference library."""
    config = next((str(ref.alias_config_path) for ref in previewed if ref.alias_config_path), None)
    references, origins = [], []
    for source in sources:
        path = reference_file(source["entry"]) if source.get("entry") else _save_upload(source["file"])
        references.append(load_reference(load_single_genbank(path), config, str(REGISTRY_PATH)))
        origins.append({"path": str(path), "saved_id": source["entry"]["id"] if source.get("entry") else None})
    problems = reference_set_problems(references)
    if problems:
        raise ValueError("These references cannot be used together: " + " | ".join(problems))
    return references, origins


def stage_upload():
    _render_page_intro(
        _t("run_setup"),
        _t("upload_title"),
        _t("upload_body"),
        guide=_open_guide,
    )

    col_ref, col_query = st.columns(2, gap="medium")
    with col_query, _card("query"):
        _render_section_title(_t("query_records"), _t("query_caption"))
        crawled_query_path = st.session_state.get("crawler_query_path")
        if crawled_query_path:
            _render_callout(
                f"<b>{html.escape(_t('crawler_query_ready'))}</b><br>"
                f"<span class='vl-mono'>{html.escape(Path(crawled_query_path).name)}</span>",
                tone="ok",
                icon="✓",
            )
            st.button(_t("clear_crawler_query"), key="clear_crawler_query", on_click=_clear_crawler_query)
            query_file = None
        else:
            query_file = st.file_uploader("Query GenBank (.gb)", type=["gb", "gbk"], label_visibility="collapsed")
        query_key, query_virus = _query_virus(query_file, crawled_query_path)
        if query_virus:
            virus, matched, checked = query_virus
            st.caption(_t("query_detected", virus=virus, matched=matched, checked=checked))
    saved_ref = ref_file = None
    sources: List[Dict] = []
    with col_ref, _card("ref"):
        several = st.session_state.get("ref_mode") == SEVERAL
        _render_section_title(
            _t("references_record") if several else _t("reference_record"),
            _t("references_caption", max=MAX_REFERENCES) if several else _t("reference_caption"),
        )
        mode = st.segmented_control(
            _t("ref_mode"),
            [ONE, SEVERAL],
            format_func=lambda value: _t("ref_mode_one") if value == ONE else _t("ref_mode_multi"),
            default=ONE,
            required=True,
            key="ref_mode",
            help=_t("ref_mode_help"),
            label_visibility="collapsed",
        )
        if mode == SEVERAL:
            sources = _render_multi_picker(query_key, query_virus)
        else:
            saved_ref, ref_file = _render_reference_picker(query_key, query_virus)

    lengths = _query_lengths(query_key, query_file, crawled_query_path)
    references: List[Reference] = []
    problems: List[str] = []
    if mode == SEVERAL:
        references, problems = _reference_set(sources)
        if sources:
            _render_multi_preview(references, problems, lengths)
    else:
        preview = _reference_preview(saved_ref, ref_file)
        if preview:
            _render_reference_preview(preview, lengths)

    with _card("options"):
        _render_section_title(_t("run_options"), _t("run_options_caption"))
        st.session_state.use_ref_names = st.toggle(
            _t("use_ref_names"),
            value=False,
            help=_t("use_ref_names_help"),
        )
        st.session_state.lift_missing = st.toggle(
            _t("lift_missing"),
            value=st.session_state.lift_missing,
            help=_t("lift_missing_help"),
        )
        st.session_state.check_annotations = st.toggle(
            _t("check_annotations"),
            value=st.session_state.check_annotations,
            help=_t("check_annotations_help"),
        )
        with st.expander(_t("lifting_thresholds"), expanded=False):
            st.caption(_t("threshold_caption"))
            c1, c2, c3, c4 = st.columns(4)
            st.session_state.min_coverage   = c1.number_input(_t("min_coverage"),  0.0, 1.0, 0.5, 0.05)
            st.session_state.min_identity   = c2.number_input(_t("min_identity"),  0.0, 1.0, 0.3, 0.05)
            st.session_state.evalue         = c3.number_input(_t("evalue"),       value=1e-5, format="%.0e")
            st.session_state.rescue_window  = c4.number_input(_t("rescue_window"), 10,  500,   200,   10)
        with st.expander(_t("file_requirements"), expanded=False):
            st.markdown(_t("file_requirements_body"))

    has_query = bool(query_file or st.session_state.get("crawler_query_path"))
    if mode == SEVERAL:
        ready = len(references) >= 2 and not problems and has_query
    else:
        ready = bool(saved_ref or ref_file) and has_query
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        if ready:
            query_label = query_file.name if query_file else Path(st.session_state.crawler_query_path).name
            if mode == SEVERAL:
                st.caption(
                    _t("ready_to_run_multi", count=len(references), main=references[0].label, query=query_label)
                    + " · " + _t("multi_cost", count=len(references))
                )
            else:
                ref_label = saved_ref["id"] if saved_ref else ref_file.name
                st.caption(_t("ready_to_run", ref=ref_label, query=query_label))
        else:
            st.caption(_missing_hint(mode, references, problems, bool(saved_ref or ref_file), has_query))
        run_clicked = st.button(
            _t("run_button"),
            icon=":material/arrow_forward:",
            disabled=not ready,
            type="primary",
        )

    if run_clicked:
        # persist files to temp dir
        if st.session_state.tmp is None:
            st.session_state.tmp = tempfile.TemporaryDirectory()

        with st.spinner(_t("loading_files")):
            try:
                if mode == SEVERAL:
                    run_refs, run_sources = _references_for_run(sources, references)
                    main = run_refs[0]
                    # Remembered when the run starts (stages/running.py).
                    st.session_state.ref_source_path = run_sources[0]["path"]
                    st.session_state.ref_saved_id = run_sources[0]["saved_id"]
                    ref_record = main.record
                    ref_features, ref_feature_type = main.features, main.feature_type
                    alias_config_path, virus_name, alias_lookup = main.alias_config_path, main.virus_name, main.alias_lookup
                else:
                    run_refs, run_sources = [], []
                    ref_path = reference_file(saved_ref) if saved_ref else _save_upload(ref_file)
                    # Remembered when the run starts (stages/running.py).
                    st.session_state.ref_source_path = str(ref_path)
                    st.session_state.ref_saved_id = saved_ref["id"] if saved_ref else None
                    ref_record = load_single_genbank(ref_path)
                    ref_features, ref_feature_type, alias_config_path, virus_name, alias_lookup = (
                        prepare_reference_features(
                            ref_record=ref_record,
                            alias_config_arg=None,
                            alias_registry_arg=str(REGISTRY_PATH),
                        )
                    )
                st.session_state.references = run_refs
                st.session_state.reference_sources = run_sources
                if query_file:
                    query_path = _save_upload(query_file)
                else:
                    query_path = Path(st.session_state.crawler_query_path)
                query_records = load_genbank_records(query_path)

                if alias_config_path is None:
                    virus_guess = _suggest_virus_name(ref_record)
                    seed_config = build_seed_alias_config_from_ref(
                        ref_record=ref_record,
                        ref_features=ref_features,
                        virus_name=virus_guess,
                    )

                    st.session_state.ref_record        = ref_record
                    st.session_state.query_records     = query_records
                    st.session_state.ref_features      = ref_features
                    st.session_state.ref_feature_type  = ref_feature_type
                    st.session_state.alias_lookup      = {}
                    st.session_state.alias_config_path = None
                    st.session_state.virus_name        = virus_guess
                    st.session_state.canonical_list    = sorted(seed_config["canonical_names"])
                    st.session_state.unknown_names     = {}
                    st.session_state.unknown_ref_names = []
                    st.session_state.bootstrap_alias_config = seed_config
                    st.session_state.bootstrap_virus_name = virus_guess
                    st.session_state.bootstrap_keywords = virus_guess
                    st.session_state.bootstrap_suggestions = []
                    st.session_state.bootstrap_diagnostics = {}
                    st.session_state.virus_review_metadata = _record_metadata_candidates(ref_record)
                    st.session_state.virus_review_guess = virus_guess
                    st.session_state.stage = "virus_review"
                    st.rerun()

                # canonical list for resolver dropdowns
                canonical_list = sorted(set(alias_lookup.values())) if alias_lookup else []

                # scan for unknown names in query records AND in ref
                excluded = _load_excluded_names(alias_config_path)
                unknown     = _scan_unknown_names(query_records, alias_lookup, excluded, ref_feature_type)
                # Every reference's genes: one only an extra reference has is named too.
                unknown_ref = _scan_unknown_ref_names(merged_features(run_refs) if run_refs else ref_features, excluded)
            except Exception as e:
                log_error("loading UI inputs", e)
                st.error(f"{_t('load_error')}: {e}")
                return

        # store to session state
        st.session_state.ref_record        = ref_record
        st.session_state.query_records     = query_records
        st.session_state.ref_features      = ref_features
        st.session_state.ref_feature_type  = ref_feature_type
        st.session_state.alias_lookup      = alias_lookup
        st.session_state.alias_config_path = alias_config_path
        st.session_state.virus_name        = virus_name
        st.session_state.canonical_list    = canonical_list
        st.session_state.unknown_names     = unknown
        st.session_state.unknown_ref_names = unknown_ref

        if unknown or unknown_ref:
            st.session_state.stage = "resolve"
        else:
            st.session_state.stage = "running"

        st.rerun()
