"""
Tests for the IBDMDB layer. They need Data/Raw/IBDMDB to be present
(python -m Src.microbiome.ibdmdb downloads nothing; the two files are fetched
from the URLs in its docstring).

Run: python -m pytest tests/test_microbiome.py -q
"""
from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import pairwise_distances

from Src.microbiome.analyze import aitchison, permanova
from Src.microbiome.ibdmdb import build_visits, clr_transform
from Src.microbiome.activity_twin import ActivityTwin


@pytest.fixture(scope="module")
def visits():
    return build_visits()


def test_clr_rows_are_centred():
    x = np.array([[0.5, 0.3, 0.2], [0.1, 0.1, 0.8]])
    out = clr_transform(x)
    assert np.allclose(out.sum(axis=1), 0, atol=1e-9)


def test_aitchison_distance_is_zero_for_identical_profiles():
    clr = clr_transform(np.array([[0.5, 0.5], [0.2, 0.8]]))
    d = aitchison(np.vstack([clr[0], clr[0]]))
    assert d[0, 1] == pytest.approx(0.0, abs=1e-12)
    assert d[0, 1] == pytest.approx(d[1, 0])


def test_permanova_finds_separated_clusters_and_not_random_ones():
    rng = np.random.default_rng(0)
    x = np.vstack([rng.normal(0, 0.3, (20, 4)), rng.normal(4, 0.3, (20, 4))])
    y = np.array([0] * 20 + [1] * 20)
    strong = permanova(pairwise_distances(x), y, n_perm=199)
    assert strong["R2"] > 0.5
    assert strong["p_value"] <= 0.01

    noise = pairwise_distances(rng.normal(size=(40, 4)))
    weak = permanova(noise, y, n_perm=199)
    assert weak["R2"] < 0.1


@pytest.mark.study_data
def test_visit_table_is_one_row_per_patient_visit(visits):
    t = visits.table
    assert not t.duplicated(subset=["participant", "week"]).any()
    assert t["diagnosis"].dropna().unique().tolist() == ["CD"]


@pytest.mark.study_data
def test_activity_matches_the_hbi_threshold(visits):
    t = visits.table.dropna(subset=["hbi"])
    assert ((t["hbi"] >= 5) == (t["activity"] == 1)).all()


@pytest.mark.study_data
def test_species_rows_are_compositional(visits):
    assert np.allclose(visits.species.sum(axis=1), 1, atol=1e-5)


@pytest.mark.study_data
def test_consecutive_pairs_link_forward_within_a_patient(visits):
    pairs = visits.consecutive_pairs()
    assert len(pairs) > 0
    t = visits.table
    assert (pairs["next_week"] > pairs["week"]).all()
    assert (t.loc[pairs["next_idx"], "participant"].to_numpy()
            == pairs["participant"].to_numpy()).all()


@pytest.mark.study_data
def test_twin_trajectory_length_and_prediction_placement(visits):
    counts = visits.table.groupby("participant").size().sort_values(ascending=False)
    participant = counts.index[0]
    twin = ActivityTwin(visits, "hbi").fit()
    points = twin.trajectory(participant, forecast_steps=3)
    assert len(points) == counts[participant] + 3
    assert points[0].predicted_hbi is None          # nothing to step from yet
    assert all(p.source == "forecast" for p in points[-3:])
    assert points[-1].hops_since_observation == 3
