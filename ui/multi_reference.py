# Several references in the UI (app/src/features/multi_ref.py).
#
# Shared by Setup (choose references, see how they differ before the run) and
# Results (which reference each record used, and why). Each reference goes by
# a letter, A-D, in a colour of its own (theme.py --vl-ref-a..d); the letter is
# always printed, so the colour is never the only cue. A is the main
# reference: it wins ties and sets the gene order.
import html
from typing import Dict, List, Optional, Sequence, Tuple

import streamlit as st

from app.src.features.multi_ref import (
    FAR_IDENTITY_PCT,
    MIN_LEAN_POINTS,
    MIN_LEAN_RESIDUES,
    SWITCH_MARGIN,
    Reference,
    ReferenceChoice,
    letter,
)
from app.src.features.reference_compare import (
    PairComparison,
    compare_references,
    describe,
)
from app.src.lifting.tblastn_lifter import translate_feature
from ui import genome_map
from ui.components import _esc, _render_callout
from ui.fasta_names import record_metadata
from ui.i18n import _t, _tn


def run_references() -> List[Reference]:
    """The run's references when there are several, else []."""
    refs = st.session_state.get("references") or []
    return refs if len(refs) > 1 else []


def letters_of(references: Sequence[Reference]) -> Dict[str, str]:
    return {ref.label: letter(index) for index, ref in enumerate(references)}


def chip_html(ref_letter: str) -> str:
    return f"<span class='vl-refchip ref-{_esc(ref_letter.lower())}'>{_esc(ref_letter)}</span>"


def name_html(ref_letter: str, label: str) -> str:
    """The letter chip and the accession, as one inline unit."""
    return f"<span class='vl-refname'>{chip_html(ref_letter)}<span class='vl-mono'>{_esc(label)}</span></span>"


def comparisons_for(references: Sequence[Reference]) -> Dict[Tuple[str, str], PairComparison]:
    """Every pair compared once per set of references (kept in session state)."""
    # Gene names are in the key: a new alias config renames the genes.
    key = tuple((ref.label, id(ref.record), tuple(f.get("name") for f in ref.features)) for ref in references)
    cache = st.session_state.setdefault("reference_comparisons", {})
    if key not in cache:
        cache[key] = compare_references(
            [(ref.label, ref.features, ref.record) for ref in references], translate_feature,
        )
    return cache[key]


# ── who the references are ───────────────────────────────────────────────

def _strain(ref: Reference) -> str:
    meta = record_metadata(ref.record)
    bits = [meta.get("isolate"), meta.get("serotype"), meta.get("country"), meta.get("collection_date")]
    return " · ".join(b for b in bits if b)


def cards_html(references: Sequence[Reference], usage: Optional[Dict] = None, total: int = 0) -> str:
    """One small card per reference: letter, accession, strain, size and, after
    a run, how many records used it (`usage`: label -> ReferenceUsage)."""
    cards = []
    for index, ref in enumerate(references):
        ref_letter = letter(index)
        role = _t("ref_role_main") if index == 0 else _t("ref_role_extra")
        facts = [f"{ref.length:,} bp", _t("ref_card_genes", count=len(ref.features), level=ref.feature_type)]
        strain = _strain(ref)
        use = ""
        if usage is not None:
            entry = usage.get(ref.label)
            count = entry.records if entry else 0
            share = count / total if total else 0.0
            note = _tn("ref_card_use", count, count=f"{count:,}", share=f"{share:.0%}")
            if entry and entry.median_identity is not None:
                note += _t("ref_card_use_identity", identity=f"{entry.median_identity:.1f}%")
            use = (
                f"<div class='vl-refcard-use'><span class='vl-refcard-usebar'>"
                f"<span style='width:{share * 100:.1f}%'></span></span>"
                f"<span class='vl-refcard-usenote'>{note}</span></div>"
            )
        cards.append(
            f"<div class='vl-refcard ref-{ref_letter.lower()}{' is-main' if index == 0 else ''}'>"
            f"<div class='vl-refcard-head'>{chip_html(ref_letter)}"
            f"<span class='vl-mono vl-refcard-id'>{_esc(ref.label)}</span>"
            f"<span class='vl-refcard-role'>{_esc(role)}</span></div>"
            f"<div class='vl-refcard-desc' title='{_esc(ref.record.description)}'>{_esc(ref.record.description)}</div>"
            + (f"<div class='vl-refcard-strain'>{_esc(strain)}</div>" if strain else "")
            + f"<div class='vl-refcard-facts'>{_esc(' · '.join(facts))}</div>{use}</div>"
        )
    return "<div class='vl-refcards'>" + "".join(cards) + "</div>"


# ── how they differ ──────────────────────────────────────────────────────

KIND_TONE = {
    "same": "ok",
    "divergent": "info",
    "boundary": "warn",
    "only_a": "neutral",
    "only_b": "neutral",
    "no_protein": "neutral",
}


def _span_cell(span: Optional[Tuple[int, int, str]]) -> str:
    if span is None:
        return f"<span class='vl-faint'>{_esc(_t('cmp_absent'))}</span>"
    start, end, _strand = span
    return f"<span class='vl-mono'>{start:,}–{end:,}</span><span class='vl-gt-len'>{end - start + 1:,} nt</span>"


def _identity_cell(identity: Optional[float]) -> str:
    if identity is None:
        return "<span class='vl-faint'>—</span>"
    width = max(0.0, min(1.0, (identity - 0.7) / 0.3)) * 100
    return (
        f"<div class='vl-gt-id'><span class='vl-gt-idbar'><span style='width:{width:.0f}%'></span></span>"
        f"<b>{identity * 100:.1f}%</b></div>"
    )


def gene_table_html(pair: PairComparison, a_letter: str, b_letter: str, only_differences: bool) -> str:
    rows = []
    for gene in pair.genes:
        if only_differences and gene.kind == "same":
            continue
        kind_label = _t(f"cmp_kind_{gene.kind}", a=a_letter, b=b_letter)
        words = describe(gene, a_letter, b_letter)
        note = "" if gene.kind in ("same", "only_a", "only_b") else f"<span class='vl-gt-note'>{_esc(words)}</span>"
        rows.append(
            f"<tr class='is-{gene.kind}'>"
            f"<td class='vl-mono vl-gt-gene'>{_esc(gene.name)}</td>"
            f"<td>{_span_cell(gene.a)}</td><td>{_span_cell(gene.b)}</td>"
            f"<td>{_identity_cell(gene.identity)}</td>"
            f"<td><span class='vl-badge tone-{KIND_TONE[gene.kind]}'>{_esc(kind_label)}</span>{note}</td></tr>"
        )
    if not rows:
        rows.append(f"<tr><td colspan='5' class='vl-faint'>{_esc(_t('cmp_no_differences'))}</td></tr>")
    head = (
        "<tr>"
        f"<th>{_esc(_t('cmp_col_gene'))}</th>"
        f"<th>{name_html(a_letter, pair.a)}</th><th>{name_html(b_letter, pair.b)}</th>"
        f"<th>{_esc(_t('cmp_col_identity'))}</th><th>{_esc(_t('cmp_col_difference'))}</th></tr>"
    )
    return f"<div class='vl-gt-wrap'><table class='vl-gt'><thead>{head}</thead><tbody>{''.join(rows)}</tbody></table></div>"


def pair_summary_html(pair: PairComparison, a_letter: str, b_letter: str) -> str:
    """The pair in a few numbers."""
    only_a, only_b = len(pair.only_a), len(pair.only_b)
    if only_a and only_b:
        only_key = "cmp_sum_only_both"
    elif only_a or only_b:
        only_key = "cmp_sum_only_one"
    else:
        only_key = "cmp_sum_only_none"
    items = [
        ("cmp_sum_identity", f"{pair.identity * 100:.1f}%" if pair.identity is not None else "—", "plain"),
        ("cmp_sum_shared", f"{len(pair.shared)}", "plain"),
        ("cmp_sum_boundary", f"{len(pair.boundary)}", "warn" if pair.boundary else "plain"),
        (only_key, f"{only_a + only_b}", "plain"),
    ]
    words = dict(a=a_letter, b=b_letter, owner=a_letter if only_a else b_letter, count_a=only_a, count_b=only_b)
    cells = "".join(
        f"<div class='vl-cmpsum-cell tone-{tone}'><div class='vl-cmpsum-value'>{_esc(value)}</div>"
        f"<div class='vl-cmpsum-label'>{_esc(_t(key, **words))}</div></div>"
        for key, value, tone in items
    )
    return f"<div class='vl-cmpsum'>{cells}</div>"


def _join(names: Sequence[str], limit: int = 8) -> str:
    shown = ", ".join(names[:limit])
    return shown + (f" +{len(names) - limit}" if len(names) > limit else "")


def _render_redundant(pair: PairComparison, a_letter: str, b_letter: str) -> None:
    _render_callout(
        html.escape(_t("cmp_warn_redundant", a=a_letter, b=b_letter, identity=f"{pair.identity * 100:.1f}%")),
        tone="warn", icon="=",
    )


def render_pair_callouts(pair: PairComparison, a_letter: str, b_letter: str, redundant_shown: bool = False,
                         a_is_main: bool = False) -> None:
    """What the differences mean for the run, most consequential first."""
    if pair.boundary:
        _render_callout(
            html.escape(_tn("cmp_warn_boundary", len(pair.boundary), count=len(pair.boundary), genes=_join(pair.boundary), a=a_letter, b=b_letter)),
            tone="warn", icon="!",
        )
    if a_is_main and not pair.redundant and pair.identity is not None and 1 - pair.identity < SWITCH_MARGIN:
        # A record is about as close to one as to the other, so a lift rarely
        # fits B by the margin it takes to leave the main reference.
        _render_callout(
            html.escape(_t(
                "cmp_note_close", a=a_letter, b=b_letter, identity=f"{pair.identity * 100:.1f}%",
                margin=f"{SWITCH_MARGIN * 100:g}",
            )),
            tone="info", icon="i",
        )
    if pair.redundant and not redundant_shown:
        _render_redundant(pair, a_letter, b_letter)
    only = [(b_letter, a_letter, pair.only_b), (a_letter, b_letter, pair.only_a)]
    for owner, other, genes in only:
        if genes:
            _render_callout(
                html.escape(_t("cmp_info_only", genes=_join(genes), owner=owner, other=other, count=len(genes))),
                tone="info", icon="+",
            )
    if pair.divergent and not pair.redundant:
        lowest = min((g for g in pair.genes if g.kind == "divergent"), key=lambda g: g.identity or 0)
        _render_callout(
            html.escape(_t(
                "cmp_ok_divergent", genes=_join(pair.divergent), gene=lowest.name,
                identity=f"{(lowest.identity or 0) * 100:.0f}%",
            )),
            tone="ok", icon="✓",
        )


def identity_matrix_html(references: Sequence[Reference], comparisons: Dict) -> str:
    """Protein identity between every two references (three or more)."""
    head = "<th></th>" + "".join(f"<th>{chip_html(letter(i))}</th>" for i in range(len(references)))
    rows = []
    for i, a in enumerate(references):
        cells = []
        for j, b in enumerate(references):
            if i == j:
                cells.append("<td class='vl-faint'>—</td>")
                continue
            pair = comparisons.get((a.label, b.label)) or comparisons.get((b.label, a.label))
            value = pair.identity if pair else None
            cells.append(f"<td class='vl-mono'>{value * 100:.1f}%</td>" if value is not None else "<td>—</td>")
        rows.append(f"<tr><th>{name_html(letter(i), a.label)}</th>{''.join(cells)}</tr>")
    return f"<table class='vl-idm'><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def render_comparison(references: Sequence[Reference], key: str) -> Dict:
    """How the references differ: the stacked map, then one pair in numbers,
    in words and gene by gene. Returns the comparisons."""
    comparisons = comparisons_for(references)
    genome_map.render(
        genome_map.compare_payload(references, comparisons, describe),
        f"vl_map_compare_{key}",
    )
    st.caption(_t("cmp_legend"))

    pairs = list(comparisons)
    labels = letters_of(references)
    redundant = [p for p in pairs if comparisons[p].redundant]
    if len(references) > 2:
        st.html(identity_matrix_html(references, comparisons))
        # A near-duplicate reference matters whichever pair is open.
        for a_label, b_label in redundant:
            _render_redundant(comparisons[(a_label, b_label)], labels[a_label], labels[b_label])
        # Options are indexes: a (label, label) tuple would be read as two defaults.
        index = st.segmented_control(
            _t("cmp_pick_pair"),
            list(range(len(pairs))),
            format_func=lambda i: f"{labels[pairs[i][0]]} ↔ {labels[pairs[i][1]]}",
            default=0,
            required=True,
            key=f"cmp_pair_{key}",
        )
        a_label, b_label = pairs[index if index is not None else 0]
    else:
        a_label, b_label = pairs[0]
    pair = comparisons[(a_label, b_label)]
    a_letter, b_letter = labels[a_label], labels[b_label]
    st.html(pair_summary_html(pair, a_letter, b_letter))
    render_pair_callouts(pair, a_letter, b_letter, redundant_shown=len(references) > 2,
                         a_is_main=a_label == references[0].label)

    differences = sum(1 for g in pair.genes if g.kind != "same")
    show = st.segmented_control(
        _t("cmp_show"),
        ["diff", "all"],
        format_func=lambda v: _t("cmp_show_diff", count=differences) if v == "diff" else _t("cmp_show_all", count=len(pair.genes)),
        default="diff" if differences else "all",
        required=True,
        key=f"cmp_show_{key}",
        label_visibility="collapsed",
    )
    st.html(gene_table_html(pair, a_letter, b_letter, only_differences=show == "diff"))
    return comparisons


# ── why a record used its reference ──────────────────────────────────────

def choice_html(choice: ReferenceChoice, letters: Dict[str, str]) -> str:
    """Each reference's fit for one record as a bar, the chosen one marked."""
    if choice is None or not choice.fits:
        return ""
    basis = _t(f"choice_basis_{choice.basis}")
    best = max(fit.fit for fit in choice.fits) or 1.0
    rows = []
    for fit in choice.fits:
        chosen = fit.label == choice.chosen
        identity = f"{fit.identity:.1f}%" if fit.identity is not None else "—"
        rows.append(
            f"<div class='vl-fit{' is-chosen' if chosen else ''}'>"
            f"{name_html(letters.get(fit.label, '?'), fit.label)}"
            f"<span class='vl-fit-bar ref-{letters.get(fit.label, 'a').lower()}'>"
            f"<span style='width:{fit.fit / best * 100 if best else 0:.1f}%'></span></span>"
            f"<span class='vl-fit-num'>{fit.fit * 100:.1f}</span>"
            f"<span class='vl-fit-facts'>{_esc(_t('choice_facts', passed=fit.passed, expected=fit.expected, identity=identity))}"
            + (f"<span class='vl-fit-tag'>{_esc(_t('choice_closest'))}</span>" if chosen else "")
            + "</span></div>"
        )
    margin = choice.margin
    kept_over = choice.kept_over
    note = ""
    if kept_over is not None:
        note = "<div class='vl-fit-note'>" + _esc(_t(
            "choice_kept", other=letters.get(kept_over.label, kept_over.label),
            chosen=letters.get(choice.chosen, choice.chosen), margin=f"{SWITCH_MARGIN * 100:g}",
            points=f"{(kept_over.fit - (choice.fit_of(choice.chosen).fit)) * 100:.1f}",
        )) + "</div>"
    elif margin is not None and margin < 0.005:
        note = f"<div class='vl-fit-note'>{_esc(_t('choice_close_call'))}</div>"
    elif choice.basis == "default":
        note = f"<div class='vl-fit-note'>{_esc(_t('choice_default_note'))}</div>"
    return (
        f"<div class='vl-fits' title='{_esc(_t('choice_fit_help'))}'><div class='vl-fits-head'>{_esc(_t('choice_title'))}"
        f"<span class='vl-faint'> · {_esc(basis)}</span></div>{''.join(rows)}{note}</div>"
    )


def affinity_html(choice: ReferenceChoice, letters: Dict[str, str]) -> str:
    """Which reference each gene of one record looks most like.

    Only shown when some gene points away from the reference the record used:
    with one reference per record that is the whole of what this adds.
    Marking only, as the note says: the coordinates are the run's.
    """
    if choice is None or not choice.elsewhere:
        return ""
    chosen_letter = letters.get(choice.chosen, "?")
    rows = []
    for label, genes in choice.leaning.items():
        by_name = {a.name: a for a in choice.affinities}
        named = " ".join(
            f"<span class='vl-aff-gene'>"
            f"{_esc(_t('affinity_gene', gene=name, points=f'{by_name[name].gap:.0f}'))}</span>"
            for name in genes
        )
        rows.append(
            f"<div class='vl-aff{' is-chosen' if label == choice.chosen else ''}'>"
            f"{name_html(letters.get(label, '?'), label)}"
            f"<span class='vl-aff-genes'>{named}</span></div>"
        )
    elsewhere = _tn(
        "affinity_elsewhere",
        len(choice.elsewhere),
        genes=_join([a.name for a in choice.elsewhere]),
        other=_join(sorted({letters.get(a.closest, '?') for a in choice.elsewhere})),
        chosen=chosen_letter,
    )
    note = _t("affinity_why") if choice.is_split else ""
    help_text = _t("affinity_help", points=f"{MIN_LEAN_POINTS:g}", residues=MIN_LEAN_RESIDUES)
    return (
        f"<div class='vl-affs' title='{_esc(help_text)}'>"
        f"<div class='vl-fits-head'>{_esc(_t('affinity_title'))}"
        f"<span class='vl-faint'> · {_esc(_t('affinity_sub'))}</span></div>"
        f"{''.join(rows)}"
        f"<div class='vl-fit-note'>{_esc(elsewhere)}"
        + (f" {_esc(note)}" if note else "")
        + "</div></div>"
    )


def far_identity() -> float:
    return FAR_IDENTITY_PCT
