"""Would choosing a reference per gene, instead of per record, place genes better?

Reads a finished `multi_reference` run folder and re-scores its lifts: every
gene taken from the reference that fits that gene best, against every gene
taken from the reference the record used. Also reports how often the genes of
one record point at different references, which is what the UI's "Gene by
gene" block shows (over scored genes only, so fewer records than the UI
flags: the UI reads every gene it placed, annotated or not).

No tblastn: the lifts are the run's own `per_prediction.tsv`.

    python -m validation.units.11_multi_reference.per_gene_choice \
        --run validation/outputs/<run_id>
"""
from __future__ import annotations

import argparse
import collections
import csv
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.src.features.multi_ref import MIN_LEAN_POINTS, MIN_LEAN_RESIDUES
from app.src.lifting.base import PASS_STATUSES

SINGLE = "single "


def _rows(path: Path) -> List[dict]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _references(folder: Path) -> List[str]:
    """The run's references for one dataset, in run order (A first).

    From the run's own `configurations.tsv`, which lists one `single <label>`
    row per reference in the order the run held them.
    """
    return [
        row["configuration"][len(SINGLE):]
        for row in _rows(folder / "configurations.tsv")
        if row["configuration"].startswith(SINGLE)
    ]


def _identities(predictions: List[dict]) -> Tuple[Dict, Dict]:
    """{(record, gene): {reference: identity}} and the shortest length seen."""
    identity: Dict[Tuple[str, str], Dict[str, float]] = collections.defaultdict(dict)
    length: Dict[Tuple[str, str], int] = {}
    for row in predictions:
        if not row["configuration"].startswith(SINGLE) or not row["truth_name"]:
            continue
        if row["status"] not in PASS_STATUSES or not row["identity"]:
            continue
        key = (row["record_id"], row["truth_name"])
        identity[key][row["configuration"][len(SINGLE):]] = float(row["identity"])
        if row["pred_len"]:
            aa = int(row["pred_len"]) // 3
            length[key] = min(length.get(key, aa), aa)
    return identity, length


def _correct(predictions: List[dict]) -> Dict[Tuple[str, str, str], bool]:
    """Was the gene placed correctly, per (record, gene, reference)?"""
    return {
        (row["record_id"], row["truth_name"], row["configuration"][len(SINGLE):]): row["coord_correct"] == "True"
        for row in predictions
        if row["configuration"].startswith(SINGLE) and row["truth_name"]
    }


def score(run: Path, dataset: str) -> Optional[dict]:
    folder = run / dataset
    if not (folder / "per_prediction.tsv").is_file():
        return None
    predictions = _rows(folder / "per_prediction.tsv")
    records = {row["record_id"]: row for row in _rows(folder / "per_record.tsv")}
    references = _references(folder)
    if len(references) < 2:
        return None
    identity, length = _identities(predictions)
    correct = _correct(predictions)

    used: Dict[str, str] = {}
    for record_id, row in records.items():
        index = ord(row["chosen"]) - ord("A")
        if 0 <= index < len(references):
            used[record_id] = references[index]

    totals = collections.Counter()
    leaning: Dict[str, set] = collections.defaultdict(set)
    for (record_id, gene), per_reference in identity.items():
        chosen = used.get(record_id)
        if chosen is None or len(per_reference) < len(references):
            continue
        ranked = sorted(per_reference.items(), key=lambda kv: -kv[1])
        closest, gap = ranked[0][0], ranked[0][1] - ranked[1][1]
        residues = gap / 100 * length.get((record_id, gene), 0)
        strict = closest
        margin = closest if gap >= MIN_LEAN_POINTS and residues >= MIN_LEAN_RESIDUES else chosen
        totals["genes"] += 1
        totals["per_record"] += correct.get((record_id, gene, chosen), False)
        totals["per_gene_strict"] += correct.get((record_id, gene, strict), False)
        totals["per_gene_margin"] += correct.get((record_id, gene, margin), False)
        totals["oracle"] += any(correct.get((record_id, gene, ref), False) for ref in per_reference)
        if gap >= MIN_LEAN_POINTS and residues >= MIN_LEAN_RESIDUES:
            leaning[record_id].add(closest)
            if closest != chosen:
                totals["genes_elsewhere"] += 1
    if not totals["genes"]:
        return None
    split = sum(1 for refs in leaning.values() if len(refs) > 1)
    return {
        "dataset": dataset,
        "references": references,
        "genes": totals["genes"],
        "records": len(records),
        "per_record_pct": 100 * totals["per_record"] / totals["genes"],
        "per_gene_strict_pct": 100 * totals["per_gene_strict"] / totals["genes"],
        "per_gene_margin_pct": 100 * totals["per_gene_margin"] / totals["genes"],
        "oracle_pct": 100 * totals["oracle"] / totals["genes"],
        "genes_elsewhere": totals["genes_elsewhere"],
        "records_split": split,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path, help="a multi_reference run folder")
    parser.add_argument("--datasets", default=None, help="comma-separated; default every one in the run")
    args = parser.parse_args()

    names = args.datasets.split(",") if args.datasets else sorted(
        path.name for path in args.run.iterdir() if path.is_dir()
    )
    results = [found for found in (score(args.run, name) for name in names) if found]
    if not results:
        print("no scored dataset in", args.run)
        return
    head = f"{'dataset':12s} {'genes':>6s} {'per record':>11s} {'per gene':>9s} {'+margin':>8s} {'oracle':>7s} {'split':>6s}"
    print(head)
    print("-" * len(head))
    for found in results:
        print(
            f"{found['dataset']:12s} {found['genes']:6d} {found['per_record_pct']:10.2f}% "
            f"{found['per_gene_strict_pct']:8.2f}% {found['per_gene_margin_pct']:7.2f}% "
            f"{found['oracle_pct']:6.2f}% {found['records_split']:4d}/{found['records']}"
        )
    print(
        "\nper record: the gene from the reference the record used (what ships).\n"
        "per gene:   each gene from the reference most identical to it.\n"
        "+margin:    the same, but only when it clears "
        f"{MIN_LEAN_POINTS:g} point and {MIN_LEAN_RESIDUES} residues.\n"
        "oracle:     correct if any reference places it: the ceiling.\n"
        "split:      records whose genes point at more than one reference.\n\n"
        "The denominator is the genes every reference placed and the record annotates,\n"
        "so it is smaller than configurations.tsv's and its percentages differ a little."
    )


if __name__ == "__main__":
    main()
