"""
Data preparation for the Crohn's Disease Digital Twin.

Rebuilds the artefacts that NoteBooks/01_data_exploration.ipynb and
NoteBooks/02_data_preprocessing.ipynb produce, but as a single runnable script
so that everything downstream can be reproduced from the two raw GEO files.

Inputs (not stored in the GitHub repo - see README):
    Data/Raw/GSE186582_series_matrix.txt.gz   GSE186582 series matrix
    Data/Raw/GPL570.annot.gz                  GPL570 platform annotation

Outputs (Data/Processed/):
    clinical.csv          one row per sample, clinical characteristics
    patients.csv          one row per patient, label + split
    gene_expression.npz   genes x samples, log2 RMA values (float32)
    genes.txt             gene symbols, aligned with the npz rows
    samples.txt           GSM ids, aligned with the npz columns
    prep_report.json      counts and sanity checks

Run:  python -m Src.data_prep
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "Data" / "Raw"
PROC = ROOT / "Data" / "Processed"

SERIES_MATRIX = RAW / "GSE186582_series_matrix.txt.gz"
PLATFORM_ANNOT = RAW / "GPL570.annot.gz"

# Rutgeerts score -> recurrence label.
# Team convention (NoteBooks/02_data_preprocessing.ipynb): recurrence means i2 or worse.
RUTGEERTS_TO_LABEL = {
    "0": 0,
    "1": 0,
    "i0": 0,
    "i1": 0,
    "i2a": 1,
    "i2b": 1,
    "i2": 1,
    "i3": 1,
    "i4": 1,
}


def parse_metadata(path: Path) -> pd.DataFrame:
    """Read the !Sample_* header block of a GEO series matrix."""
    meta: dict[str, list[str]] = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("!series_matrix_table_begin"):
                break
            if not line.startswith("!Sample_"):
                continue
            parts = line.rstrip("\n").split("\t")
            field = parts[0]
            values = [v.strip('"') for v in parts[1:]]

            if field == "!Sample_geo_accession":
                meta["sample_id"] = values
            elif field == "!Sample_title":
                meta["sample_title"] = values
            elif field == "!Sample_characteristics_ch1":
                name = values[0].split(":")[0].strip()
                meta[name] = [v.split(":", 1)[-1].strip() for v in values]

    df = pd.DataFrame(meta)
    df["patient_id"] = df["sample_title"].str.extract(r"^(P_\d+)")
    return df


def load_expression(path: Path) -> pd.DataFrame:
    """probes x samples matrix of log2 RMA values."""
    return pd.read_csv(
        path, sep="\t", comment="!", compression="gzip",
        encoding="utf-8", index_col=0, low_memory=False,
    )


def load_probe_to_gene(path: Path) -> pd.Series:
    """Probe id -> gene symbol, from the GPL570 annotation table."""
    header_idx = None
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
        for i, line in enumerate(fh):
            if line.startswith("ID\tGene title"):
                header_idx = i
                break
    if header_idx is None:
        raise RuntimeError("could not find the annotation table header in GPL570.annot.gz")

    ann = pd.read_csv(
        path, sep="\t", compression="gzip", skiprows=header_idx,
        low_memory=False, on_bad_lines="skip",
    )
    ann = ann[["ID", "Gene symbol"]].dropna(subset=["Gene symbol"])
    ann = ann[~ann["Gene symbol"].str.contains("///", regex=False)]
    ann["Gene symbol"] = ann["Gene symbol"].str.strip()
    ann = ann[ann["Gene symbol"] != ""]
    return ann.drop_duplicates(subset="ID").set_index("ID")["Gene symbol"]


def main() -> None:
    PROC.mkdir(parents=True, exist_ok=True)
    report: dict = {}

    print("[1/4] reading sample metadata")
    clinical = parse_metadata(SERIES_MATRIX)
    report["samples"] = int(len(clinical))
    report["sample_types"] = clinical["location"].value_counts().to_dict()

    print("[2/4] reading expression matrix")
    expr = load_expression(SERIES_MATRIX)
    report["probes"] = int(expr.shape[0])
    report["expression_samples"] = int(expr.shape[1])
    report["sample_ids_match_order"] = bool(
        list(expr.columns) == clinical["sample_id"].tolist()
    )

    print("[3/4] mapping probes to genes")
    probe_to_gene = load_probe_to_gene(PLATFORM_ANNOT)
    shared = expr.index.intersection(probe_to_gene.index)
    report["probes_mapped"] = int(len(shared))
    gene_expr = expr.loc[shared].copy()
    gene_expr.index = probe_to_gene.loc[shared].values
    # Several probes can map to one gene: average them (the notebooks kept the
    # duplicate rows; averaging is the standard collapse and keeps the matrix
    # square for a per-gene model).
    gene_expr = gene_expr.groupby(level=0).mean()
    gene_expr = gene_expr.astype(np.float32)
    report["genes"] = int(gene_expr.shape[0])

    # Crohn's disease samples only (drop the 25 non-IBD controls).
    crohn = clinical[clinical["location"] != "Ctrl"].copy()
    crohn = crohn[crohn["patient_id"].notna()].copy()
    gene_expr = gene_expr[crohn["sample_id"].tolist()]
    report["crohn_samples"] = int(len(crohn))

    crohn = crohn.rename(columns={
        "postoperative anti tnf treatment": "anti_tnf",
        "rutgeerts": "rutgeerts_score",
        "rutgeertrec": "original_recurrence",
    })
    crohn["recurrence_label"] = crohn["rutgeerts_score"].map(RUTGEERTS_TO_LABEL)
    crohn["gender_bin"] = crohn["gender"].map({"Female": 0, "Male": 1})
    crohn["smoking_bin"] = crohn["smoking"].map({"No": 0, "Yes": 1})
    crohn["anti_tnf_bin"] = crohn["anti_tnf"].map({"No": 0, "Yes": 1})
    crohn["original_recurrence_bin"] = crohn["original_recurrence"].map(
        {"Rem": 0, "Rec": 1}
    )

    # One row per patient: labels are patient-level, repeated on every sample.
    patients = (crohn.drop_duplicates(subset="patient_id")
                .set_index("patient_id")
                .sort_index())
    report["patients"] = int(len(patients))
    report["recurrence_positive"] = int(patients["recurrence_label"].sum())
    report["recurrence_negative"] = int(
        (patients["recurrence_label"] == 0).sum()
    )
    report["original_definition_positive"] = int(
        patients["original_recurrence_bin"].sum()
    )
    report["label_disagreements_vs_original"] = int(
        (patients["recurrence_label"] != patients["original_recurrence_bin"]).sum()
    )
    report["patients_with_m0i"] = int(
        crohn.loc[crohn["location"] == "M0I", "patient_id"].nunique()
    )
    report["patients_with_m0m"] = int(
        crohn.loc[crohn["location"] == "M0M", "patient_id"].nunique()
    )
    report["patients_with_m6"] = int(
        crohn.loc[crohn["location"] == "M6", "patient_id"].nunique()
    )
    paired = (
        set(crohn.loc[crohn["location"] == "M0I", "patient_id"])
        & set(crohn.loc[crohn["location"] == "M6", "patient_id"])
    )
    report["patients_m0i_and_m6"] = int(len(paired))
    report["missing_labels"] = int(patients["recurrence_label"].isna().sum())

    print("[4/4] writing processed files")
    clinical.to_csv(PROC / "clinical.csv", index=False)
    crohn.to_csv(PROC / "samples_crohn.csv", index=False)
    patients.to_csv(PROC / "patients.csv")
    np.savez_compressed(
        PROC / "gene_expression.npz",
        values=gene_expr.to_numpy(dtype=np.float32),
    )
    (PROC / "genes.txt").write_text("\n".join(gene_expr.index))
    (PROC / "samples.txt").write_text("\n".join(gene_expr.columns))
    (PROC / "prep_report.json").write_text(json.dumps(report, indent=2))

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
