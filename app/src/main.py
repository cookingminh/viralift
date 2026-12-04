import argparse
from pathlib import Path

from tqdm import tqdm

from app.src.alias.alias_registry import DEFAULT_REGISTRY_PATH
from app.src.features.multi_ref import FAR_IDENTITY_PCT, MAX_REFERENCES, load_reference, summarize_choices
from app.src.features.ref_loader import prepare_reference_features
from app.src.features.reference_compare import compare_references, describe
from app.src.io.genbank_parser import load_single_genbank, load_genbank_records
from app.src.io.result_writer import write_reference_report, write_results_tsv
from app.src.lifting.base import STATUS_LABELS
from app.src.lifting.tblastn_lifter import translate_feature
from app.src.pipeline import PipelineConfig, run_pipeline, run_pipeline_multi


"""
Module: main.py

Purpose:
    CLI entry point for ViraLift — reference-guided viral gene annotation transfer.

Workflow:
    1. Parse CLI arguments
    2. Load reference + query GenBank records
    3. Prepare reference features (detect type, load alias config)
    4. For each query record: decide strategy (direct / tblastn) and process
    5. Write TSV output + print run summary
"""


# ---------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="viralift",
        description="Reference-guided viral CDS transfer using tblastn.",
        epilog=(
            "Examples:\n"
            "  python -m app.src.main "
            "--reference data/PRRS_ref_test.gb "
            "--query data/PRRSV_test.gb "
            "--output output/prrsv_multi\n\n"
            "  python -m app.src.main "
            "--reference data/PRRS_ref_test.gb "
            "--query data/PRRSV_test.gb "
            "--output output/prrsv_multi "
            "--alias-config config/prrsv_alias.json\n"
        ),
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument("--reference", required=True,
                        help="Reference GenBank file (single record).")
    parser.add_argument("--query",     required=True,
                        help="Query GenBank file (one or more records).")
    parser.add_argument("--output",    default="output/run",
                        help="Output directory. Default: output/run")
    parser.add_argument("--min-coverage", type=float, default=0.5,
                        help="Minimum protein coverage threshold. Default: 0.5")
    parser.add_argument("--min-identity", type=float, default=0.3,
                        help="Minimum protein identity threshold. Default: 0.3")
    parser.add_argument("--evalue",       type=float, default=1e-5,
                        help="E-value threshold for tblastn. Default: 1e-5")
    parser.add_argument("--rescue-window", type=int, default=200,
                        help="Window size (bp) for start codon rescue. Default: 200")
    parser.add_argument("--alias-config",
                        help="Optional path to alias JSON config file.")
    parser.add_argument("--alias-registry",
                        default=str(DEFAULT_REGISTRY_PATH),
                        help="Path to virus alias registry. "
                             "Default: the registry shipped with the package.")
    parser.add_argument("--lift-missing", action="store_true",
                        help="Also lift, with tblastn, the reference genes an annotated record\n"
                             "does not name (e.g. a genome annotated only as P1/P2/P3\n"
                             "precursors, or missing short peptides such as 2A/3B).\n"
                             "Off by default; the annotated rows are never changed.")
    parser.add_argument("--check-annotations", action="store_true",
                        help="Check each annotated gene against the reference protein\n"
                             "(coverage, identity, annotation longer than the gene) and\n"
                             "use tblastn where the annotation fails. Off by default.")
    parser.add_argument("--extra-reference", action="append", default=[], metavar="GENBANK",
                        help="Another reference genome of the same virus (repeatable, up to\n"
                             f"{MAX_REFERENCES - 1}). Each record is then processed against the reference\n"
                             "closest to it; the TSV gains a `reference` column and\n"
                             "reference_report.txt says how the references differ and\n"
                             "which records chose each. --reference stays the main one.")
    parser.add_argument("--quiet", action="store_true",
                        help="Reduce console output.")
    return parser.parse_args()


# ---------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------

def main() -> None:
    """Run the ViraLift annotation transfer pipeline."""
    args = parse_args()

    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)

    if args.extra_reference:
        main_multi(args, outdir)
        return

    ref_record     = load_single_genbank(Path(args.reference))
    query_records  = load_genbank_records(Path(args.query))

    if not query_records:
        raise ValueError("No query records found.")

    ref_features, ref_feature_type, alias_config_path, detected_virus_name, alias_lookup = (
        prepare_reference_features(
            ref_record=ref_record,
            alias_config_arg=args.alias_config,
            alias_registry_arg=args.alias_registry,
        )
    )

    print("ViraLift")
    print(f"  Reference record   : {ref_record.id}")
    print(f"  Feature type       : {ref_feature_type}")
    print(f"  Reference features : {len(ref_features)}")
    print(f"  Query records      : {len(query_records)}")
    print(f"  Min coverage       : {args.min_coverage}")
    print(f"  Min identity       : {args.min_identity}")
    print(f"  E-value            : {args.evalue}")
    print(f"  Output folder      : {outdir}")

    if args.alias_config:
        print(f"  Alias config       : {alias_config_path} (user-provided)")
    elif alias_config_path:
        print(f"  Alias config       : {alias_config_path} (auto-detected)")
        if detected_virus_name:
            print(f"  Detected virus     : {detected_virus_name}")
    else:
        print("  Alias config       : none (using raw names)")

    iterator = tqdm(query_records, desc="Processing records", unit="record", dynamic_ncols=True)

    def update_progress(index: int, total: int, record_id: str) -> None:
        if index >= total:
            iterator.update(total - iterator.n)
            return
        if not args.quiet:
            iterator.set_postfix_str(record_id)
        iterator.update(index - iterator.n)

    run_result = run_pipeline(
        ref_record=ref_record,
        query_records=query_records,
        ref_features=ref_features,
        ref_feature_type=ref_feature_type,
        alias_lookup=alias_lookup,
        config=PipelineConfig(
            min_coverage=args.min_coverage,
            min_identity=args.min_identity,
            evalue=args.evalue,
            rescue_window=args.rescue_window,
            lift_missing=args.lift_missing,
            check_annotations=args.check_annotations,
        ),
        progress_callback=update_progress,
    )

    tsv_out = outdir / "extracted_cds.tsv"
    write_results_tsv(run_result.all_results, tsv_out)

    print("\nRun summary")
    print(f"  Query records processed : {len(query_records)}")
    print(f"    Direct (annotated)    : {run_result.direct_count}")
    if args.lift_missing or args.check_annotations:
        print(f"      + also lifted       : {run_result.missing_lifted_count}")
    if args.check_annotations:
        print(f"    Annotations checked   : {run_result.annotations_checked}"
              f" ({run_result.annotations_replaced} replaced by tblastn)")
    print(f"    Lifted (tblastn)      : {run_result.lifted_count}")
    for status, count in run_result.summary.items():
        label = STATUS_LABELS.get(status, status)
        print(f"  {label:<24}: {count}")
    print(f"\n  TSV : {tsv_out}")


def main_multi(args: argparse.Namespace, outdir: Path) -> None:
    """--reference plus --extra-reference: each record against its closest reference."""
    paths = [Path(args.reference)] + [Path(p) for p in args.extra_reference]
    records = [load_single_genbank(path) for path in paths]
    primary = load_reference(records[0], args.alias_config, args.alias_registry)
    # One vocabulary for every reference: the main one's alias config, unless
    # --alias-config names one. An extra reference of another virus is refused.
    config = args.alias_config or (str(primary.alias_config_path) if primary.alias_config_path else None)
    references = [primary]
    for record in records[1:]:
        detected = load_reference(record, None, args.alias_registry)
        if not args.alias_config and detected.virus_name and primary.virus_name and detected.virus_name != primary.virus_name:
            raise ValueError(
                f"Extra reference {detected.label} is {detected.virus_name}, but the main reference "
                f"{primary.label} is {primary.virus_name}: all references must be the same virus."
            )
        references.append(detected if detected.alias_config_path == primary.alias_config_path
                          else load_reference(record, config, args.alias_registry))
    query_records = load_genbank_records(Path(args.query))
    if not query_records:
        raise ValueError("No query records found.")

    print("ViraLift (several references)")
    for index, ref in enumerate(references):
        print(f"  Reference {chr(ord('A') + index)}        : {ref.label} ({ref.length:,} bp, {len(ref.features)} {ref.feature_type})")
    print(f"  Query records      : {len(query_records)}")
    print(f"  Alias config       : {primary.alias_config_path or 'none (using raw names)'}")
    print(f"  Output folder      : {outdir}")

    iterator = tqdm(query_records, desc="Processing records", unit="record", dynamic_ncols=True)

    def update_progress(index: int, total: int, record_id: str) -> None:
        if index >= total:
            iterator.update(total - iterator.n)
            return
        if not args.quiet:
            iterator.set_postfix_str(record_id)
        iterator.update(index - iterator.n)

    run_result = run_pipeline_multi(
        references=references,
        query_records=query_records,
        alias_lookup=primary.alias_lookup,
        config=PipelineConfig(
            min_coverage=args.min_coverage,
            min_identity=args.min_identity,
            evalue=args.evalue,
            rescue_window=args.rescue_window,
            lift_missing=args.lift_missing,
            check_annotations=args.check_annotations,
        ),
        progress_callback=update_progress,
    )

    tsv_out = outdir / "extracted_cds.tsv"
    write_results_tsv(run_result.all_results, tsv_out)
    comparisons = compare_references([(r.label, r.features, r.record) for r in references], translate_feature)
    usage, far = summarize_choices([r.label for r in references], run_result.reference_choices)
    report_out = outdir / "reference_report.txt"
    write_reference_report(
        report_out, references, comparisons, usage, far, run_result.reference_choices, describe, FAR_IDENTITY_PCT,
    )

    print("\nRun summary")
    print(f"  Query records processed : {len(query_records)}")
    print(f"    Direct (annotated)    : {run_result.direct_count}")
    print(f"    Lifted (tblastn)      : {run_result.lifted_count}")
    for index, ref in enumerate(references):
        print(f"    Closest to {chr(ord('A') + index)}          : {usage[ref.label].records}")
    for status, count in run_result.summary.items():
        label = STATUS_LABELS.get(status, status)
        print(f"  {label:<24}: {count}")
    print(f"\n  TSV    : {tsv_out}")
    print(f"  Report : {report_out}")


if __name__ == "__main__":
    main()
