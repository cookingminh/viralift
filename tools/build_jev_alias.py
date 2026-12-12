"""Regenerate app/config/jev_alias.json.

    python tools/build_jev_alias.py app/config/jev_alias.json

The alias lists were harvested from 730 near-complete JEV genomes (NCBI
txid11072), 250 partial records and app/data/JEV/JEV_100seqs.gb — 980 records,
after which every mature peptide and every single-gene CDS resolves.

Canonical names follow the reference app/data/JEV/JEV_ref_AF315119.gb
(SA14-14-2), whose ten mature peptides carry the short form in /note:
C, PrM/M, E, NS1, NS2A, NS2B, NS3, NS4A, NS4B, NS5. The precursor is written
`prM` here (the standard spelling) and "PrM/M" is kept as an alias.

Five more canonicals cover peptides that occur in GenBank but not in this
reference (anchC, pr, M, 2K, NS1'); they resolve to `not_in_reference`, a pass
status, instead of landing in Review names.
"""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1])

CANONICAL = {
    # ── the ten peptides of the reference ──────────────────────────
    "C": [
        "C", "c", "capsid protein", "capsid", "Capsid", "Capsid (C)", "capsid protein C",
        "core protein", "core protein C", "protein C", "nucleocapsid protein",
        "capsid protein c", "C protein", "C; putative", "Capsid protein",
    ],
    "prM": [
        "prM", "PrM", "prm", "PrM/M", "prm/m", "premembrane/membrane protein",
        "premembrane/membrane protein PrM/M", "premembrane/membrane protein prm/m",
        "premembrane protein", "pre-membrane protein", "preM", "preM protein",
        "PrM protein", "prM protein", "membrane glycoprotein precursor prM",
        "Premembrane (prM)", "premembrane", "prM; putative", "pre-membrane",
        "PrM/M; premembrane/membrane protein", "premembrane/membrane",
    ],
    "E": [
        "E", "e", "Env", "env", "envelope", "envelope protein", "envelope glycoprotein",
        "envelope glycoprotein E", "envelope protein E", "Envelope (E)", "protein E",
        "E protein", "envelope protein; E", "E; envelope glycoprotein", "E; putative",
        "envelope region", "envelope protein region", "Envelope", "Envelope protein",
    ],
    "NS1": [
        "NS1", "ns1", "NS1 protein", "nonstructural protein 1", "non-structural protein 1",
        "nonstructural protein NS1", "non-structural protein NS1", "nonstructure protein 1",
        "Nonstructural protein 1 (NS1)", "nonstructural protein 1 NS1",
        "nonstructural protein 1; NS1", "NS-1",
    ],
    "NS2A": [
        "NS2A", "NS2a", "ns2a", "NS2a protein", "NS 2a protein", "nonstructural protein 2A",
        "nonstructural protein 2a", "non-structural protein 2A", "non-structural protein 2a",
        "nonstructural protein NS2a", "non-structural protein NS2a",
        "Nonstructural protein 2A (NS2A)", "nonstructural protein 2A NS2A",
        "nonstructural protein 2A; NS2A",
    ],
    "NS2B": [
        "NS2B", "NS2b", "ns2b", "NS2b protein", "NS 2b protein", "nonstructural protein 2B",
        "nonstructural protein 2b", "non-structural protein 2B", "non-structural protein 2b",
        "nonstructural protein NS2b", "non-structural protein NS2b",
        "Nonstructural protein 2B (NS2B)", "nonstructural protein 2B NS2B",
        "nonstructural protein 2B; NS2B", "serine protease subunit NS2B",
    ],
    "NS3": [
        "NS3", "ns3", "NS3 protein", "nonstructural protein 3", "non-structural protein 3",
        "nonstructural protein NS3", "non-structural protein NS3",
        "Nonstructural protein 3 (NS3)", "nonstructural protein 3 NS3",
        "nonstructural protein 3; NS3", "serine protease NS3",
        "NS3 proteinase/ATPase/helicase peptide", "protease/helicase NS3",
    ],
    "NS4A": [
        "NS4A", "NS4a", "ns4a", "NS4a protein", "NS 4a protein", "nonstructural protein 4A",
        "nonstructural protein 4a", "non-structural protein 4A", "non-structural protein 4a",
        "nonstructural protein NS4a", "non-structural protein NS4a",
        "Nonstructural protein 4A (NS4A)", "nonstructural protein 4A NS4A",
        "nonstructural protein 4A; NS4A",
    ],
    "NS4B": [
        "NS4B", "NS4b", "ns4b", "NS4b protein", "NS 4b protein", "nonstructural protein 4B",
        "nonstructural protein 4b", "non-structural protein 4B", "non-structural protein 4b",
        "nonstructural protein NS4b", "non-structural protein NS4b",
        "Nonstructural protein 4B (NS4B)", "nonstructural protein 4B NS4B",
        "nonstructural protein 4B; NS4B",
    ],
    "NS5": [
        "NS5", "ns5", "NS5 protein", "nonstructural protein 5", "non-structural protein 5",
        "nonstructural protein NS5", "non-structural protein NS5",
        "Nonstructural protein 5 (NS5)", "nonstructural protein 5 NS5",
        "nonstructural protein 5; NS5", "RNA-dependent RNA polymerase NS5",
        "RNA-directed RNA polymerase NS5", "RNA-dependent RNA polymerase",
        "RNA dependent RNA polymerase", "methyltransferase/RdRp NS5",
    ],
    # ── peptides absent from this reference (-> not_in_reference) ──
    "anchC": [
        "anchC", "ancC", "anchored core protein anchC", "anchored capsid protein ancC",
        "anchored capsid protein C", "anchored capsid protein anchC", "anchored core protein",
    ],
    "pr": ["pr", "protein pr", "peptide pr", "pr peptide"],
    "M": [
        "M", "m", "M protein", "membrane protein", "membrane glycoprotein M",
        "membrane glycoprotein", "matrix protein M", "M; putative",
        "nonglycosylated envelope protein", "small envelope protein M",
    ],
    "2K": ["2K", "2k", "2K protein", "2K peptide", "protein 2K", "peptide 2K"],
    "NS1'": ["NS1'", "NS1`", "NS1 prime", "non-structural protein NS1'", "nonstructural protein NS1'"],
}

# Names that describe the whole ORF, a multi-gene region, or a record label.
# They must never resolve to a single gene.
EXCLUDED = [
    "polyprotein", "POLY", "poly", "pol", "ORF", "JEV ORF", "1",
    "genome polyprotein", "JEV polyprotein", "GP78 polyprotein", "viral protein",
    "polypeptide", "polyprotein gene", "complete polyprotein",
    "truncated polyprotein", "truncated JEV polyprotein", "GP2",
    "C-PrM", "C/PrM", "C-prM", "c/prm", "Capsid - premembrane polyprotein",
    "NS23", "polyprotein precursor", "structural polyprotein",
    "contains deletion", "encodes structural and non-structural proteins",
    "contains structural and non-structural proteins",
    "codes for 3 structural and 7 nonstructural proteins",
]

cfg = {
    "virus": "JEV",
    "excluded_names": EXCLUDED,
    "notes": (
        "Canonical names follow app/data/JEV/JEV_ref_AF315119.gb (SA14-14-2): its ten mature "
        "peptides carry the short name in /note. The precursor is written prM. anchC, pr, M, 2K "
        "and NS1' occur in GenBank but not in this reference, so they resolve to not_in_reference "
        "instead of Review names. Built from 730 near-complete JEV genomes, 250 partial records "
        "and app/data/JEV/JEV_100seqs.gb."
    ),
    "canonical_names": {k: list(dict.fromkeys(v)) for k, v in CANONICAL.items()},
}
OUT.write_text(json.dumps(cfg, indent=2) + "\n")
print(f"{len(cfg['canonical_names'])} canonicals, "
      f"{sum(len(v) for v in cfg['canonical_names'].values())} aliases, "
      f"{len(EXCLUDED)} excluded -> {OUT}")
