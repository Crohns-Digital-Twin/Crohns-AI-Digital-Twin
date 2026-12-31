"""Loading the processed cohort into arrays the twin can consume."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "Data" / "Processed"

TISSUES = ("M0I", "M0M", "M6")


@dataclass
class Cohort:
    genes: list[str]
    patients: pd.DataFrame                       # index: patient_id
    expression: dict[str, tuple[list[str], np.ndarray]]

    @property
    def clinical_columns(self) -> list[str]:
        return ["gender", "smoking"]

    def matrix(self, tissue: str) -> tuple[list[str], np.ndarray]:
        return self.expression[tissue]

    def state_for(self, patient_id: str, tissue: str):
        """(clinical vector, expression vector) for one patient and tissue."""
        ids, mat = self.expression[tissue]
        if patient_id not in ids:
            return None
        row = self.patients.loc[patient_id]
        clinical = np.array([row["gender_bin"], row["smoking_bin"]], dtype=float)
        return clinical, mat[ids.index(patient_id)].copy()

    def labelled(self, tissue: str) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
        """Patients that have this tissue, with clinical matrix and labels."""
        ids, mat = self.expression[tissue]
        sub = self.patients.loc[ids]
        clinical = sub[["gender_bin", "smoking_bin"]].to_numpy(dtype=float)
        y = sub["recurrence_label"].to_numpy(dtype=int)
        return list(ids), clinical, mat, y


def load_cohort() -> Cohort:
    genes = (PROC / "genes.txt").read_text().splitlines()
    samples = pd.read_csv(PROC / "samples_crohn.csv")
    values = np.load(PROC / "gene_expression.npz")["values"]   # genes x samples
    sample_ids = (PROC / "samples.txt").read_text().splitlines()
    col_of = {s: i for i, s in enumerate(sample_ids)}

    # Patients in the same first-appearance order the notebooks used, so the
    # train/test split below matches theirs.
    first = samples.drop_duplicates(subset="patient_id")[["patient_id"]]
    patients = (samples.drop_duplicates(subset="patient_id")
                .set_index("patient_id"))
    patients = patients.loc[first["patient_id"].tolist()]

    expression: dict[str, tuple[list[str], np.ndarray]] = {}
    for tissue in TISSUES:
        sub = samples[samples["location"] == tissue]
        sub = sub.drop_duplicates(subset="patient_id")
        ids = sub["patient_id"].tolist()
        cols = [col_of[s] for s in sub["sample_id"]]
        expression[tissue] = (ids, values[:, cols].T.astype(np.float32))

    return Cohort(genes=genes, patients=patients, expression=expression)


def split_patients(patients: pd.DataFrame, test_size: float = 0.2,
                   seed: int = 42) -> tuple[list[str], list[str]]:
    """Patient-level stratified split, the same call NoteBooks/02 makes."""
    train, test = train_test_split(
        patients["patient_id"] if "patient_id" in patients.columns else patients.index.to_series(),
        test_size=test_size,
        random_state=seed,
        stratify=patients["recurrence_label"],
    )
    return list(train), list(test)
