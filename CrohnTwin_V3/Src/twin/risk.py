"""
Risk engine: P(postoperative recurrence) from one patient state.

A state is (clinical vector, expression vector). The model is a scaled +
feature-selected L2 logistic regression, kept linear on purpose so the
per-patient explanation is an exact Shapley decomposition rather than an
approximation.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin, clone
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

CLINICAL_FEATURES = ("gender", "smoking")


class ColumnScaler(BaseEstimator, TransformerMixin):
    """Standardise the expression block, leave the clinical block untouched."""

    def __init__(self, n_clinical: int = len(CLINICAL_FEATURES)):
        self.n_clinical = n_clinical

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=np.float64)
        block = X[:, self.n_clinical:]
        self.scaler_ = StandardScaler().fit(block)
        return self

    def transform(self, X):
        X = np.asarray(X, dtype=np.float64).copy()
        X[:, self.n_clinical:] = self.scaler_.transform(X[:, self.n_clinical:])
        return X


@dataclass
class LinearRiskModel:
    """Flattened linear form of the fitted pipeline, in raw feature space.

    logit(x) = intercept + sum_j weight[j] * (x[j] - center[j])
    """

    weight: np.ndarray
    center: np.ndarray
    intercept: float
    feature_names: list[str] = field(default_factory=list)

    def logit(self, x: np.ndarray) -> float:
        return float(self.intercept + np.dot(self.weight, np.asarray(x) - self.center))

    def proba(self, x: np.ndarray) -> float:
        return float(1.0 / (1.0 + np.exp(-self.logit(x))))


class RiskEngine:
    """Trains and serves the recurrence risk model."""

    def __init__(
        self,
        n_genes: int = 100,
        C_grid: tuple[float, ...] = (0.01, 0.03, 0.1, 0.3, 1.0),
        random_state: int = 0,
        use_genes: bool = True,
    ):
        self.n_genes = n_genes
        self.C_grid = C_grid
        self.random_state = random_state
        self.use_genes = use_genes
        self.pipeline_: Pipeline | None = None
        self.linear_: LinearRiskModel | None = None
        self.cv_auc_: float | None = None
        self.best_C_: float | None = None
        self.n_features_in_: int | None = None

    # ------------------------------------------------------------------ fit
    def _make_pipeline(self, n_features: int) -> Pipeline:
        clf = LogisticRegression(
            max_iter=5000, solver="liblinear", class_weight="balanced",
        )
        if not self.use_genes:
            return Pipeline([("clf", clf)])
        k = min(self.n_genes, n_features)
        return Pipeline([
            ("scale", ColumnScaler(len(CLINICAL_FEATURES))),
            ("select", SelectKBest(f_classif, k=k)),
            ("clf", clf),
        ])

    def fit(
        self,
        X_clinical: np.ndarray,
        X_expression: np.ndarray,
        y: np.ndarray,
        feature_names: list[str] | None = None,
    ) -> "RiskEngine":
        X = np.hstack([np.asarray(X_clinical, float), np.asarray(X_expression, float)])
        y = np.asarray(y, int)
        self.n_features_in_ = X.shape[1]
        if feature_names is None:
            feature_names = (
                list(CLINICAL_FEATURES)
                + [f"gene_{i}" for i in range(X.shape[1] - len(CLINICAL_FEATURES))]
            )
        self.feature_names_ = feature_names

        grid = GridSearchCV(
            self._make_pipeline(X.shape[1]),
            param_grid={"clf__C": list(self.C_grid)},
            scoring="roc_auc",
            cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=self.random_state),
            refit=True,
        )
        grid.fit(X, y)
        self.pipeline_ = grid.best_estimator_
        self.cv_auc_ = float(grid.best_score_)
        self.best_C_ = float(grid.best_params_["clf__C"])
        self.linear_ = self._flatten(X)
        # the flattened form must reproduce the pipeline exactly, otherwise the
        # explanation would describe a different model than the one predicting
        probe = np.random.default_rng(0).choice(len(X), size=min(25, len(X)),
                                               replace=False)
        diff = np.max(np.abs(
            self.pipeline_.decision_function(X[probe])
            - (self.linear_.intercept + (X[probe] - self.linear_.center)
               @ self.linear_.weight)
        ))
        if diff > 1e-6:
            raise RuntimeError(
                f"flattened risk model disagrees with the pipeline (max |diff|={diff:.3g})"
            )
        return self

    def _flatten(self, X: np.ndarray) -> LinearRiskModel:
        """Collapse scaler -> selector -> logistic regression into one linear map."""
        pipe = self.pipeline_
        assert pipe is not None
        clf: LogisticRegression = pipe.named_steps["clf"]
        n_clin = len(CLINICAL_FEATURES)
        n_feat = X.shape[1]

        if not self.use_genes:
            w_raw = clf.coef_.ravel().astype(float)
            center = X.mean(axis=0)
            # clinical columns enter the pipeline unscaled, so centring them
            # here has to be paid back in the intercept
            intercept = float(clf.intercept_[0]) + float(np.dot(w_raw, center))
            return LinearRiskModel(
                weight=w_raw, center=center, intercept=intercept,
                feature_names=list(self.feature_names_),
            )

        scaler: ColumnScaler = pipe.named_steps["scale"]
        select: SelectKBest = pipe.named_steps["select"]
        # Weight of each *raw* feature: undo the standardisation of the gene block.
        w_raw = np.zeros(n_feat)
        center = np.zeros(n_feat)
        center[:n_clin] = X[:, :n_clin].mean(axis=0)
        center[n_clin:] = scaler.scaler_.mean_

        chosen = select.get_support(indices=True)
        coefs = clf.coef_.ravel()
        for coef, idx in zip(coefs, chosen):
            if idx >= n_clin:
                w_raw[idx] = coef / scaler.scaler_.scale_[idx - n_clin]
            else:
                w_raw[idx] = coef

        intercept = (float(clf.intercept_[0])
                     + float(np.dot(w_raw[:n_clin], center[:n_clin])))
        return LinearRiskModel(
            weight=w_raw, center=center, intercept=intercept,
            feature_names=list(self.feature_names_),
        )

    # -------------------------------------------------------------- predict
    def _stack(self, X_clinical, X_expression) -> np.ndarray:
        # The simulator retains expression for transitions even in clinical mode.
        clinical = np.atleast_2d(np.asarray(X_clinical, float))
        if not self.use_genes:
            return clinical
        return np.hstack([clinical, np.atleast_2d(np.asarray(X_expression, float))])

    def predict_proba(self, X_clinical, X_expression) -> np.ndarray:
        assert self.pipeline_ is not None, "RiskEngine is not fitted"
        return self.pipeline_.predict_proba(self._stack(X_clinical, X_expression))[:, 1]

    def logit(self, X_clinical, X_expression) -> np.ndarray:
        lin = self.linear_
        assert lin is not None
        X = self._stack(X_clinical, X_expression)
        return lin.intercept + (X - lin.center) @ lin.weight

    # ------------------------------------------------------------ persistence
    def save(self, path) -> None:
        import joblib
        joblib.dump(self, path)

    @staticmethod
    def load(path) -> "RiskEngine":
        import joblib
        return joblib.load(path)
