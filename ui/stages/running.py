# Auto-split from the original monolithic streamlit_app.py.
import streamlit as st
from pathlib import Path
from app.src.io.run_logger import log_error
from ui.components import _render_page_intro
from ui.i18n import _t
from ui.reference_library import mark_used, save_reference
from ui.services import _build_effective_lookup, _run_pipeline, _run_pipeline_multi


def _remember_reference() -> None:
    """Keep this run's references so the next run only needs the query file."""
    references = st.session_state.get("references") or []
    if references:
        origins = st.session_state.get("reference_sources") or []
        items = [
            (origin.get("path"), origin.get("saved_id"), ref.record, ref.feature_type, len(ref.features))
            for origin, ref in zip(origins, references)
        ]
    else:
        items = [(
            st.session_state.get("ref_source_path"),
            st.session_state.get("ref_saved_id"),
            st.session_state.ref_record,
            st.session_state.ref_feature_type,
            len(st.session_state.ref_features or []),
        )]
    for source, saved_id, record, feature_type, n_features in items:
        if not source:
            continue
        try:
            if saved_id:
                mark_used(saved_id)
            else:
                save_reference(Path(source), record, st.session_state.virus_name, feature_type, n_features)
        except OSError as e:  # never block a run over the convenience copy
            log_error("saving reference", e)


def stage_running():
    references = st.session_state.get("references") or []
    _render_page_intro(
        _t("run_setup"),
        _t("running_title"),
        _t("running_body") + (" " + _t("running_multi", count=len(references)) if len(references) > 1 else ""),
        step_note=_t("processing"),
    )
    progress = st.progress(0, text=_t("starting"))
    st.session_state.run_errors = []
    _remember_reference()

    effective_lookup = _build_effective_lookup(
        st.session_state.alias_lookup,
        st.session_state.resolver,
    )

    if len(references) > 1:
        all_results, choices, reference_errors = _run_pipeline_multi(
            references        = references,
            query_records     = st.session_state.query_records,
            effective_lookup  = effective_lookup,
            min_coverage      = st.session_state.min_coverage,
            min_identity      = st.session_state.min_identity,
            evalue            = st.session_state.evalue,
            rescue_window     = st.session_state.rescue_window,
            progress_bar      = progress,
            lift_missing      = st.session_state.lift_missing,
            check_annotations = st.session_state.check_annotations,
            virus_name        = st.session_state.virus_name,
            alias_config_path = st.session_state.alias_config_path,
            run_errors        = st.session_state.run_errors,
        )
        _finish(all_results, choices, reference_errors)
        return

    all_results = _run_pipeline(
        ref_record        = st.session_state.ref_record,
        query_records     = st.session_state.query_records,
        ref_features      = st.session_state.ref_features,
        ref_feature_type  = st.session_state.ref_feature_type,
        effective_lookup  = effective_lookup,
        min_coverage      = st.session_state.min_coverage,
        min_identity      = st.session_state.min_identity,
        evalue            = st.session_state.evalue,
        rescue_window     = st.session_state.rescue_window,
        progress_bar      = progress,
        lift_missing      = st.session_state.lift_missing,
        check_annotations = st.session_state.check_annotations,
        virus_name        = st.session_state.virus_name,
        alias_config_path = st.session_state.alias_config_path,
        run_errors        = st.session_state.run_errors,
    )

    _finish(all_results, {}, [])


def _finish(all_results, reference_choices, reference_errors) -> None:
    st.session_state.all_results = all_results
    st.session_state.reference_choices = reference_choices
    st.session_state.reference_errors = reference_errors
    # Choices made on an earlier run's rows do not carry over.
    st.session_state.annotation_choices = {}
    st.session_state.manual_lifts = {}
    st.session_state.annotation_choice_version += 1
    st.session_state.stage       = "results"
    st.rerun()
