"""
What the IBDMDB longitudinal layer can actually do.

Questions, in order:
  1. cohort description: patients, visits, which activity measures exist
  2. cross-section: does the microbiome differ between active and quiescent visits
  3. prediction: does the microbiome add anything to a patient's own recent activity
  4. lead-lag: does microbiome change track, lead, or follow activity change

Run: python -m Src.microbiome.analyze
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from .ibdmdb import build_visits, cache

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Outputs" / "microbiome"


def aitchison(clr: np.ndarray) -> np.ndarray:
    from sklearn.metrics import pairwise_distances
    return pairwise_distances(clr, metric="euclidean")


def permanova(dist: np.ndarray, groups: np.ndarray, n_perm: int = 999,
              seed: int = 0) -> dict:
    """One-factor PERMANOVA (Anderson 2001), as vegan::adonis computes it."""
    rng = np.random.default_rng(seed)
    labels = np.asarray(groups)
    keep = ~pd.isna(labels)
    d = dist[np.ix_(keep, keep)]
    labels = labels[keep]

    def pseudo_f(dmat, lab):
        """Sum-of-squares from the distance matrix, in the numerically stable form.

        Total SS about the centroid is (1/n) * sum_{i<j} d_ij^2, and the
        within-group SS is the same quantity restricted to each group. Using
        the double-centred matrix directly cancels catastrophically at this n.
        """
        n = len(lab)
        iu = np.triu_indices(n, k=1)
        sq = dmat[iu] ** 2
        sst = sq.sum() / n
        ssw = 0.0
        levels = np.unique(lab)
        for lev in levels:
            idx = np.where(lab == lev)[0]
            if len(idx) < 2:
                continue
            sub = dmat[np.ix_(idx, idx)]
            su = np.triu_indices(len(idx), k=1)
            ssw += (sub[su] ** 2).sum() / len(idx)
        a = len(levels)
        ssa = sst - ssw
        return (ssa / (a - 1)) / (ssw / (n - a)), ssa / sst

    f_obs, r2 = pseudo_f(d, labels)
    null = np.array([pseudo_f(d, rng.permutation(labels))[0] for _ in range(n_perm)])
    return {
        "n": int(len(labels)),
        "groups": {str(k): int(v) for k, v in pd.Series(labels).value_counts().items()},
        "pseudo_F": round(float(f_obs), 3),
        "R2": round(float(r2), 5),
        "p_value": round(max(float((null >= f_obs).mean()), 1 / (n_perm + 1)), 4),
        "permutations": n_perm,
    }


def mantel(d1: np.ndarray, d2: np.ndarray, n_perm: int = 999, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    iu = np.triu_indices(d1.shape[0], k=1)
    a, b = d1[iu], d2[iu]
    r_obs = float(stats.spearmanr(a, b).statistic)
    null = np.empty(n_perm)
    n = d1.shape[0]
    for i in range(n_perm):
        perm = rng.permutation(n)
        null[i] = stats.spearmanr(a, d2[np.ix_(perm, perm)][iu]).statistic
    return {"spearman_r": round(r_obs, 4),
            "p_value": round(max(float((np.abs(null) >= abs(r_obs)).mean()), 1 / (n_perm + 1)), 4),
            "n": int(n)}


def pcs(clr: np.ndarray, n: int = 10) -> np.ndarray:
    from sklearn.decomposition import PCA
    return PCA(n_components=n, random_state=0).fit_transform(clr)


def grouped_auc(X: np.ndarray, y: np.ndarray, groups: np.ndarray) -> dict:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    oof = np.full(len(y), np.nan)
    for tr, te in GroupKFold(n_splits=5).split(X, y, groups):
        if len(np.unique(y[tr])) < 2:
            continue
        pipe = Pipeline([("scale", StandardScaler()),
                         ("clf", LogisticRegression(max_iter=2000,
                                                    class_weight="balanced"))])
        pipe.fit(X[tr], y[tr])
        oof[te] = pipe.predict_proba(X[te])[:, 1]
    mask = ~np.isnan(oof)
    if mask.sum() == 0 or len(np.unique(y[mask])) < 2:
        return {"auc": float("nan"), "n": int(mask.sum())}
    return {"auc": round(float(roc_auc_score(y[mask], oof[mask])), 4),
            "n": int(mask.sum()), "positives": int(y[mask].sum())}


def grouped_regression(X: np.ndarray, y: np.ndarray, groups: np.ndarray) -> dict:
    from sklearn.linear_model import RidgeCV
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    oof = np.full(len(y), np.nan)
    for tr, te in GroupKFold(n_splits=5).split(X, y, groups):
        pipe = Pipeline([("scale", StandardScaler()),
                         ("reg", RidgeCV(alphas=(0.1, 1.0, 10.0, 100.0)))])
        pipe.fit(X[tr], y[tr])
        oof[te] = pipe.predict(X[te])
    mask = ~np.isnan(oof)
    ss_res = float(((y[mask] - oof[mask]) ** 2).sum())
    ss_tot = float(((y[mask] - y[mask].mean()) ** 2).sum())
    return {"mae": round(float(np.abs(y[mask] - oof[mask]).mean()), 3),
            "r2": round(1 - ss_res / ss_tot, 4) if ss_tot > 0 else float("nan"),
            "spearman": round(float(stats.spearmanr(y[mask], oof[mask]).statistic), 4),
            "n": int(mask.sum())}


CANDIDATE_TAXA = [
    "Faecalibacterium prausnitzii",
    "Bacteroides fragilis",
    "Ruminococcus gnavus",
    "Escherichia coli",
    "Bacteroides vulgatus",
    "Roseburia intestinalis",
    "Akkermansia muciniphila",
    "Ruminococcus torques",
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    visits = build_visits()
    cache(visits)
    t = visits.table.copy()
    report: dict = {}

    visits_per_patient = t.groupby("participant").size()
    report["cohort"] = {
        "patients": int(t.participant.nunique()),
        "visits_with_metagenome": int(len(t)),
        "visits_with_hbi": int(t.hbi.notna().sum()),
        "visits_with_calprotectin": int(t.calprotectin.notna().sum()),
        "visits_with_crp": int(t.crp.notna().sum()),
        "visits_per_patient_median": float(visits_per_patient.median()),
        "visits_per_patient_max": int(visits_per_patient.max()),
        "week_range": [float(t.week.min()), float(t.week.max())],
        "species_kept": len(visits.species_names),
        "species_filter": "present in >=20% of visits, renormalised",
        "active_definition": "HBI >= 5",
        "active_share_of_visits_with_hbi": round(float(t.activity.mean()), 4),
        "hbi_median": float(t.hbi.median()),
        "hbi_iqr": [float(t.hbi.quantile(.25)), float(t.hbi.quantile(.75))],
    }

    # ------------------------------------------------ 2. cross-sectional
    dist = aitchison(visits.clr)
    idx_act = t.index[t.activity.notna()].to_numpy()
    report["permanova_microbiome_by_activity"] = permanova(
        dist[np.ix_(idx_act, idx_act)], t.loc[idx_act, "activity"].to_numpy())

    cal_idx = t.index[t.calprotectin.notna()].to_numpy()
    if len(cal_idx) > 30:
        logcal = np.log1p(t.loc[cal_idx, "calprotectin"].to_numpy())
        d_cal = np.abs(logcal[:, None] - logcal[None, :])
        report["mantel_microbiome_vs_calprotectin"] = mantel(
            dist[np.ix_(cal_idx, cal_idx)], d_cal)

    # ------------------------------------------------ alpha diversity
    from scipy.stats import mannwhitneyu, wilcoxon
    rel = visits.species
    with np.errstate(divide="ignore", invalid="ignore"):
        shannon = -np.nansum(np.where(rel > 0, rel * np.log(rel), 0.0), axis=1)
    richness = (rel > 0).sum(axis=1)
    t["shannon"] = shannon
    t["richness"] = richness
    visits.table["shannon"] = shannon
    visits.table["richness"] = richness

    act = t.dropna(subset=["activity"])
    hi = act.loc[act.activity == 1, "shannon"]
    lo = act.loc[act.activity == 0, "shannon"]
    per_patient = (act.groupby(["participant", "activity"])["shannon"].mean()
                   .unstack())
    per_patient = per_patient.dropna()
    report["alpha_diversity_vs_activity"] = {
        "median_shannon_active": round(float(hi.median()), 3),
        "median_shannon_quiescent": round(float(lo.median()), 3),
        "mannwhitney_p": float(f"{mannwhitneyu(hi, lo).pvalue:.3g}"),
        "patients_with_both_states": int(len(per_patient)),
        "paired_mean_difference": round(float(
            (per_patient[1.0] - per_patient[0.0]).mean()), 3),
        "wilcoxon_p_within_patient": float(
            f"{wilcoxon(per_patient[1.0], per_patient[0.0]).pvalue:.3g}")
        if len(per_patient) > 5 else None,
        "median_richness_active": int(act.loc[act.activity == 1, "richness"].median()),
        "median_richness_quiescent": int(act.loc[act.activity == 0, "richness"].median()),
    }

    # ------------------------------------------------ 3. consecutive visits
    pairs = visits.consecutive_pairs()
    pairs = pairs.assign(gap_weeks=pairs["next_week"] - pairs["week"])
    report["pairs"] = {
        "n_consecutive_pairs": int(len(pairs)),
        "patients": int(pairs.participant.nunique()),
        "median_gap_weeks": float(pairs.gap_weeks.median()),
        "pairs_gap_ge_4w": int((pairs.gap_weeks >= 4).sum()),
        "pairs_gap_ge_8w": int((pairs.gap_weeks >= 8).sum()),
    }

    P = pcs(visits.clr, 10)
    i_t = pairs["index"].to_numpy()
    i_n = pairs["next_idx"].to_numpy()

    def evaluate(sub: pd.DataFrame, label: str) -> dict:
        it = sub["index"].to_numpy()
        y = sub["next_activity"].to_numpy()
        g = sub["participant"].to_numpy()
        out = {
            "n_pairs": int(len(sub)),
            "patients": int(sub.participant.nunique()),
            "hbi_only": grouped_auc(sub[["hbi"]].to_numpy(), y, g),
            "hbi_plus_microbiome": grouped_auc(
                np.hstack([sub[["hbi"]].to_numpy(), P[it]]), y, g),
            "microbiome_only": grouped_auc(P[it], y, g),
        }
        if "next_hbi" in sub:
            yn = sub["next_hbi"].to_numpy()
            out["hbi_value_hbi_only"] = grouped_regression(
                sub[["hbi"]].to_numpy(), yn, g)
            out["hbi_value_hbi_plus_microbiome"] = grouped_regression(
                np.hstack([sub[["hbi"]].to_numpy(), P[it]]), yn, g)
        return out

    report["predict_next_visit_activity"] = {
        "all_pairs": evaluate(pairs, "all"),
        "gap_ge_4_weeks": evaluate(pairs[pairs.gap_weeks >= 4], "4w"),
        "gap_ge_8_weeks": evaluate(pairs[pairs.gap_weeks >= 8], "8w"),
        "note": "GroupKFold by participant; AUC for 'active at the next visit' "
                "(HBI>=5), R2/MAE for the next HBI value",
    }

    # diversity-only and diversity+microbiome channels
    sub_all = pairs.dropna(subset=["hbi", "next_activity"])
    it = sub_all["index"].to_numpy()
    y_all = sub_all["next_activity"].to_numpy()
    g_all = sub_all["participant"].to_numpy()
    div = np.column_stack([visits.table["shannon"].to_numpy()[it],
                           visits.table["richness"].to_numpy()[it]])
    report["predict_next_visit_activity"]["hbi_plus_diversity"] = grouped_auc(
        np.hstack([sub_all[["hbi"]].to_numpy(), div]), y_all, g_all)
    report["predict_next_visit_activity"]["hbi_plus_diversity_plus_pcs"] = grouped_auc(
        np.hstack([sub_all[["hbi"]].to_numpy(), div, P[it]]), y_all, g_all)

    # candidate taxa, same folds
    present = [c for c in CANDIDATE_TAXA if c in visits.species_names]
    if present:
        cols = [visits.species_names.index(c) for c in present]
        clr_cand = np.log(visits.clr[:, cols] - visits.clr[:, cols].min(axis=0) + 1)
        sub = pairs.dropna(subset=["hbi", "next_activity"])
        it = sub["index"].to_numpy()
        report["candidate_taxa"] = {
            "taxa": present,
            "n_pairs": int(len(sub)),
            "hbi_plus_candidate_taxa": grouped_auc(
                np.hstack([sub[["hbi"]].to_numpy(), clr_cand[it]]),
                sub["next_activity"].to_numpy(), sub["participant"].to_numpy()),
            "hbi_only": grouped_auc(sub[["hbi"]].to_numpy(),
                                    sub["next_activity"].to_numpy(),
                                    sub["participant"].to_numpy()),
        }

    # calprotectin as the outcome (objective inflammation, fewer visits)
    cal_pairs = pairs.dropna(subset=["calprotectin", "next_calprotectin"])
    if len(cal_pairs) > 40:
        it = cal_pairs["index"].to_numpy()
        y_cal = np.log1p(cal_pairs["next_calprotectin"].to_numpy())
        g = cal_pairs["participant"].to_numpy()
        report["predict_next_calprotectin"] = {
            "n_pairs": int(len(cal_pairs)),
            "patients": int(cal_pairs.participant.nunique()),
            "calprotectin_only": grouped_regression(
                np.log1p(cal_pairs[["calprotectin"]].to_numpy()), y_cal, g),
            "calprotectin_plus_microbiome": grouped_regression(
                np.hstack([np.log1p(cal_pairs[["calprotectin"]].to_numpy()), P[it]]),
                y_cal, g),
        }

    # ------------------------------------------------ 4. lead-lag
    # Interval i of a patient: (t, t+1). Compare the change in interval i with
    # the change in interval i+1, in both directions.
    d_change = np.sqrt(((visits.clr[i_t] - visits.clr[i_n]) ** 2).sum(axis=1))
    pairs = pairs.assign(mb_change=d_change,
                         hbi_change=pairs["next_hbi"] - pairs["hbi"])
    pairs = pairs.sort_values(["participant", "week"])
    pairs["next_mb_change"] = pairs.groupby("participant")["mb_change"].shift(-1)
    pairs["next_hbi_change"] = pairs.groupby("participant")["hbi_change"].shift(-1)

    chains = pairs.dropna(subset=["next_mb_change", "next_hbi_change"])
    report["lead_lag"] = {
        "n_consecutive_interval_chains": int(len(chains)),
        "patients": int(chains.participant.nunique()),
        "microbiome_leads_activity": round(float(stats.spearmanr(
            chains["mb_change"], chains["next_hbi_change"]).statistic), 4),
        "activity_leads_microbiome": round(float(stats.spearmanr(
            chains["hbi_change"], chains["next_mb_change"]).statistic), 4),
        "same_interval_microbiome_vs_activity": round(float(stats.spearmanr(
            pairs["mb_change"], pairs["hbi_change"]).statistic), 4),
        "note": "Spearman between the magnitude of microbiome change (Aitchison) "
                "and the signed change in HBI, one interval apart",
    }

    (OUT / "analysis.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
