"""
Transition model: how a patient state moves from surgery (M0I) to the
six-month follow-up visit (M6).

This is the piece that makes the twin a simulation instead of a snapshot.
It is trained only on patients who have both visits, and it predicts the
*next expression state*; the risk engine then reads that predicted state.
No follow-up outcome is used as an input.
"""
from __future__ import annotations

import numpy as np
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge


class TransitionModel:
    """M0I state -> M6 expression state, via a PCA bottleneck + ridge map."""

    def __init__(self, n_components: int = 20, alpha: float = 10.0,
                 random_state: int = 0, predict_delta: bool = False):
        self.n_components = n_components
        self.alpha = alpha
        self.random_state = random_state
        self.predict_delta = predict_delta
        self.train_mean_ = None
        self.pca_: PCA | None = None
        self.ridge_: Ridge | None = None
        self.n_genes_: int | None = None

    def _encode(self, X_expression: np.ndarray, X_clinical: np.ndarray) -> np.ndarray:
        assert self.pca_ is not None
        z = self.pca_.transform(np.atleast_2d(np.asarray(X_expression, float)))
        return np.hstack([np.atleast_2d(np.asarray(X_clinical, float)), z])

    def fit(self, X_expression_0, X_clinical_0, X_expression_1) -> "TransitionModel":
        X0 = np.atleast_2d(np.asarray(X_expression_0, float))
        C0 = np.atleast_2d(np.asarray(X_clinical_0, float))
        X1 = np.atleast_2d(np.asarray(X_expression_1, float))
        self.n_genes_ = X1.shape[1]
        self.train_mean_ = X1.mean(axis=0)

        k = min(self.n_components, X0.shape[0] - 1, X0.shape[1])
        self.pca_ = PCA(n_components=k, random_state=self.random_state)
        self.pca_.fit(X0)

        self.ridge_ = Ridge(alpha=self.alpha)
        # Modelling the *change* rather than the absolute profile: the absolute
        # M6 profile is dominated by the average gene level, which a constant
        # predictor already gets right, so predicting it directly flatters the
        # model without saying anything about the individual patient.
        target = X1 - X0 if self.predict_delta else X1
        self.ridge_.fit(self._encode(X0, C0), target)
        return self

    def predict(self, X_expression_0, X_clinical_0) -> np.ndarray:
        assert self.ridge_ is not None
        X0 = np.atleast_2d(np.asarray(X_expression_0, float))
        out = self.ridge_.predict(self._encode(X0, X_clinical_0))
        return X0 + out if self.predict_delta else out

    # ---------------------------------------------------------- diagnostics
    def score(self, X_expression_0, X_clinical_0, X_expression_1) -> dict:
        """Per-patient correlation between forecast and observed next state."""
        pred = self.predict(X_expression_0, X_clinical_0)
        obs = np.atleast_2d(np.asarray(X_expression_1, float))
        cors = []
        delta_cors = []
        X0 = np.atleast_2d(np.asarray(X_expression_0, float))
        for p, o, x0 in zip(pred, obs, X0):
            if np.std(p) > 0 and np.std(o) > 0:
                cors.append(float(np.corrcoef(p, o)[0, 1]))
            dp, do = p - x0, o - x0
            if np.std(dp) > 0 and np.std(do) > 0:
                delta_cors.append(float(np.corrcoef(dp, do)[0, 1]))
        cors_arr = np.asarray(cors)
        delta_arr = np.asarray(delta_cors)
        mu = self.train_mean_ if self.train_mean_ is not None else obs.mean(axis=0)

        def centred_r(preds, obss):
            vals = [float(np.corrcoef(p - mu, o - mu)[0, 1])
                    for p, o in zip(preds, obss)
                    if np.std(p - mu) > 0 and np.std(o - mu) > 0]
            return float(np.mean(vals)) if vals else float("nan")

        return {
            "n_patients": int(len(cors_arr)),
            "mean_pearson_r": float(cors_arr.mean()) if len(cors_arr) else float("nan"),
            "mean_pearson_r_of_change": (
                float(delta_arr.mean()) if len(delta_arr) else float("nan")
            ),
            # centred on the training mean profile: the trivial predictor scores 0
            "centred_r_forecast": centred_r(pred, obs),
            "centred_r_persistence": centred_r(X0, obs),
            "mean_abs_error": float(np.abs(pred - obs).mean()),
            "baseline_mean_abs_error": float(
                np.abs(obs - obs.mean(axis=0, keepdims=True)).mean()
            ),
            "persistence_mean_abs_error": float(np.abs(X0 - obs).mean()),
        }

    def save(self, path) -> None:
        import joblib
        joblib.dump(self, path)

    @staticmethod
    def load(path) -> "TransitionModel":
        import joblib
        return joblib.load(path)
