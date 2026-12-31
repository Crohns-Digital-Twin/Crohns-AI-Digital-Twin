"""
IBDMDB / HMP2 loader: per patient, per visit, microbiome + disease activity.

Sources (public, no account needed):
  metagenomic taxonomic profiles
    https://g-227ca.190ebd.75bc.data.globus.org/ibdmdb/products/HMP2/MGX/2018-05-04/taxonomic_profiles.tsv.gz
  clinical metadata
    https://g-227ca.190ebd.75bc.data.globus.org/ibdmdb/metadata/hmp2_metadata_2018-08-20.csv
    (linked from https://ibdmdb.org/results)

The metadata is sample-level: each visit appears once per assay, and the
clinical fields are filled on whichever row was collected. So a visit-level
clinical table is built by grouping on (participant, week) and taking the first
non-null value of each field across that visit's rows.
"""
from __future__ import annotations

import gzip
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "Data" / "Raw" / "IBDMDB"
PROC = ROOT / "Data" / "Processed" / "ibdmdb"

TAX_FILE = RAW / "taxonomic_profiles.tsv.gz"
META_FILE = RAW / "hmp2_meta.csv"

CLINICAL_FIELDS = {
    "hbi": "hbi",
    "fecalcal": "calprotectin",
    "CRP (mg/L)": "crp",
    "ESR (mm/hr)": "esr",
    "SES-CD Score": "sescd",
    "Age at diagnosis": "age_at_diagnosis",
    "diagnosis": "diagnosis",
}


@dataclass
class Visits:
    """One row per (participant, visit) with a metagenome."""

    table: pd.DataFrame          # participant, week, activity, metadata
    species: np.ndarray          # n_visits x n_species, relative abundance
    species_names: list[str]
    clr: np.ndarray              # centred-log-ratio version of `species`

    @property
    def n_patients(self) -> int:
        return int(self.table["participant"].nunique())

    def consecutive_pairs(self, require_activity: bool = True) -> pd.DataFrame:
        """Rows (visit t, visit t+1) for the same patient, in week order."""
        t = self.table.sort_values(["participant", "week"]).reset_index()
        t["next_idx"] = t.groupby("participant").index.shift(-1)
        t["next_week"] = t.groupby("participant")["week"].shift(-1)
        t["next_activity"] = t.groupby("participant")["activity"].shift(-1)
        t["next_hbi"] = t.groupby("participant")["hbi"].shift(-1)
        t["next_calprotectin"] = t.groupby("participant")["calprotectin"].shift(-1)
        pairs = t.dropna(subset=["next_idx"])
        pairs = pairs.assign(next_idx=pairs["next_idx"].astype(int))
        if require_activity:
            pairs = pairs.dropna(subset=["activity", "next_activity"])
        return pairs.reset_index(drop=True)


def _first_nonnull(s: pd.Series):
    s = s.dropna()
    return s.iloc[0] if len(s) else np.nan


def load_metadata() -> pd.DataFrame:
    meta = pd.read_csv(META_FILE, low_memory=False)
    meta["Participant ID"] = meta["Participant ID"].astype(str)
    meta["week_num"] = pd.to_numeric(meta["week_num"], errors="coerce")
    keep = {k: v for k, v in CLINICAL_FIELDS.items() if k in meta.columns}
    visit = (meta.groupby(["Participant ID", "week_num"])
             .agg({**{k: _first_nonnull for k in keep}})
             .reset_index()
             .rename(columns={**keep, "Participant ID": "participant",
                              "week_num": "week"}))
    # visits that actually have a metagenome
    mgx = meta.loc[meta["data_type"] == "metagenomics",
                   ["Participant ID", "week_num", "External ID"]]
    mgx = mgx.rename(columns={"Participant ID": "participant",
                              "week_num": "week", "External ID": "sample_id"})
    out = mgx.merge(visit, on=["participant", "week"], how="left")

    for col in ("hbi", "calprotectin", "crp", "esr", "sescd", "age_at_diagnosis"):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    out["participant"] = out["participant"].astype(str)
    out = out.dropna(subset=["week"]).sort_values(["participant", "week"])
    out = out.drop_duplicates(subset=["participant", "week"], keep="first")
    return out.reset_index(drop=True)


def load_species(min_prevalence: float = 0.2) -> tuple[list[str], pd.DataFrame]:
    """Species-level relative abundances, samples as columns.

    Rows are full lineage strings (k__..|p__..|...|s__..); the species level is
    the row whose deepest rank is s__.
    """
    table = pd.read_csv(TAX_FILE, sep="\t", index_col=0, compression="gzip")
    table.columns = [c.strip() for c in table.columns]
    table.index = table.index.astype(str)
    lineage = pd.Series(table.index, index=table.index)
    deepest = lineage.str.split("|").str[-1]
    is_species = deepest.str.startswith("s__")
    species = table.loc[is_species].copy()
    species.index = [d.replace("s__", "").replace("_", " ").strip()
                     for d in deepest[is_species]]
    species = species[~species.index.duplicated(keep="first")]
    keep = (species > 0).mean(axis=1) >= min_prevalence
    return list(species.index[keep]), species.loc[keep]


def clr_transform(values: np.ndarray, pseudocount: float = 1e-6) -> np.ndarray:
    logged = np.log(values + pseudocount)
    return logged - logged.mean(axis=1, keepdims=True)


def build_visits(min_prevalence: float = 0.2, diagnosis: str = "CD") -> Visits:
    PROC.mkdir(parents=True, exist_ok=True)
    meta = load_metadata()
    if diagnosis:
        meta = meta[meta["diagnosis"] == diagnosis].copy()
    names, species = load_species(min_prevalence)
    cols = [s for s in meta["sample_id"] if s in species.columns]
    meta = meta[meta["sample_id"].isin(cols)].reset_index(drop=True)
    values = species[meta["sample_id"].tolist()].to_numpy(dtype=np.float64).T
    # renormalise after the prevalence filter so each sample still sums to 1
    totals = values.sum(axis=1, keepdims=True)
    values = np.divide(values, totals, out=np.zeros_like(values), where=totals > 0)
    keep_rows = totals.ravel() > 0
    values = values[keep_rows]
    meta = meta.loc[keep_rows].reset_index(drop=True).copy()
    meta["activity"] = activity_state(meta["hbi"]).to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        meta["shannon"] = -np.nansum(
            np.where(values > 0, values * np.log(values), 0.0), axis=1)
    meta["richness"] = (values > 0).sum(axis=1)
    return Visits(
        table=meta,
        species=values,
        species_names=names,
        clr=clr_transform(values),
    )


def activity_state(hbi: pd.Series, threshold: float = 5.0) -> pd.Series:
    """Active disease by Harvey-Bradshaw index (>=5 is the usual cut)."""
    out = pd.Series(np.nan, index=hbi.index, dtype=float)
    out[hbi < threshold] = 0.0
    out[hbi >= threshold] = 1.0
    return out


def cache(visits: Visits) -> None:
    PROC.mkdir(parents=True, exist_ok=True)
    visits.table.to_csv(PROC / "visits_cd.csv", index=False)
    np.savez_compressed(PROC / "species.npz", species=visits.species,
                        clr=visits.clr)
    (PROC / "species.txt").write_text("\n".join(visits.species_names))


def load_cached() -> Visits:
    table = pd.read_csv(PROC / "visits_cd.csv")
    data = np.load(PROC / "species.npz")
    names = (PROC / "species.txt").read_text().splitlines()
    return Visits(table=table, species=data["species"], species_names=names,
                  clr=data["clr"])
