"""Executes the locked protocol 10_PAIRED_TISSUE_RESEARCH_PROTOCOL.md.
Usage: python paired_tissue.py <matrix.gz> <pilot_dir> <outdir> [repeats=20]"""
import sys, json, gzip, warnings
import numpy as np, pandas as pd
from geo_parse import read_series, annotate
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedGroupKFold, GridSearchCV, StratifiedKFold
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.base import BaseEstimator, TransformerMixin
from scipy.special import expit, logit
warnings.filterwarnings('ignore')
mat, pdir, out = sys.argv[1:4]; R = int(sys.argv[4]) if len(sys.argv) > 4 else 20
m, x, _ = read_series(mat); m = annotate(m)
d = m[m.location != 'Ctrl']
sets = d.groupby('patient').location.apply(set)
pts = sorted(sets[sets.apply(lambda s: {'M0I','M0M'} <= s)].index, key=lambda p: int(p[2:]))
assert len(pts) == 139
gI = d[d.location=='M0I'].set_index('patient').loc[pts]; gM = d[d.location=='M0M'].set_index('patient').loc[pts]
assert (gI.rutgeerts.values == gM.rutgeerts.values).all()
FORBIDDEN = {'postoperative anti tnf treatment','rutgeertrec'}
# shared gene universe exactly as pilot prepare.py
a = pd.read_csv(f'{pdir}/out/GPL570.csv.gz', index_col=0, dtype=str).fillna(''); b = pd.read_csv(f'{pdir}/out/GPL17586.csv.gz', index_col=0, dtype=str).fillna('')
first = a[a.entrez!='']; second = b[b.entrez!='']
both = pd.concat([first, second]).drop_duplicates(); both = both[~both.entrez.duplicated(False) & ~both.symbol.duplicated(False)]
shared = both[both.entrez.isin(first.entrez) & both.entrez.isin(second.entrez)]
assert len(shared) == 16674
panel = json.load(open(f'{pdir}/panel.json'))
mods = {k: sorted(set(v) & set(shared.symbol)) for k, v in panel.items()}
t = first[first.entrez.isin(shared.entrez)]
def modules(gsms):
    r = x.loc[t.index, gsms].groupby(t.symbol).median().rank(pct=True)
    return pd.DataFrame({k: r.loc[v].mean() for k, v in mods.items()})
MI = modules(list(gI.gsm if 'gsm' in gI else gI.index)) if False else None
gsmI = d[d.location=='M0I'].reset_index().set_index('patient').loc[pts, 'index']; gsmM = d[d.location=='M0M'].reset_index().set_index('patient').loc[pts, 'index']
MI = modules(list(gsmI)); MI.index = pts; MM = modules(list(gsmM)); MM.index = pts
# check M0M scores equal pilot development.csv
dev = pd.read_csv(f'{pdir}/out/development.csv', index_col=0)
assert np.allclose(dev.loc[list(gsmM)].values, MM.values), 'M0M module scores differ from pilot'
clin = pd.DataFrame({'male': (gI.gender=='Male').astype(float).values, 'smoker': (gI.smoking=='Yes').astype(float).values}, index=pts)
antitnf = (gI['postoperative anti tnf treatment']=='Yes').values
F = {'E2': clin, 'E3': MI.add_prefix('M0I_'), 'E4': MM.add_prefix('M0M_'),
     'E5': pd.concat([MI.add_prefix('M0I_'), MM.add_prefix('M0M_')], axis=1),
     'E6': (MI - MM).add_prefix('delta_'),
     'E7': pd.concat([clin, MI.add_prefix('M0I_'), MM.add_prefix('M0M_')], axis=1)}
for k, f in F.items(): assert not (set(f.columns) & FORBIDDEN) and f.index.tolist() == pts
# genome-wide (S1) raw log2 matrices
XI = x[list(gsmI)].T.values; XM = x[list(gsmM)].T.values
class TopVar(BaseEstimator, TransformerMixin):
    def __init__(self, k=500): self.k = k
    def fit(self, X, y=None):
        h = X.shape[1]//2
        self.idx_ = np.r_[np.argsort(-X[:, :h].var(0))[:self.k], h + np.argsort(-X[:, h:].var(0))[:self.k]]; return self
    def transform(self, X): return X[:, self.idx_]
S1 = np.hstack([XI, XM])
grade = gI.rutgeerts.values
Y = {'ge_i2': np.isin(grade, ['i2a','i2b','i3','i4']).astype(int), 'gt_i0': (grade != '0').astype(int)}
G = np.array(pts)
def folds(y, seed, n=5, groups=G):
    return list(StratifiedGroupKFold(n, shuffle=True, random_state=seed).split(np.zeros(len(y)), y, groups))
def fit(X, y, g, genome=False):
    steps = ([TopVar(500)] if genome else []) + [StandardScaler(), LogisticRegression(max_iter=5000)]
    pipe = make_pipeline(*steps)
    return GridSearchCV(pipe, {'logisticregression__C': [.01, .1, 1, 10]}, cv=folds(y, 411, 4, g), scoring='neg_log_loss').fit(X, y).best_estimator_
def calib(y, p):
    eta = logit(np.clip(p, 1e-6, 1-1e-6))
    if np.std(eta) < 1e-9: return np.nan, np.nan
    lr = LogisticRegression(C=1e9, max_iter=5000).fit(eta[:, None], y); return lr.intercept_[0], lr.coef_[0, 0]
def metrics(y, p, thr):
    yhat = (p >= thr).astype(int); se = yhat[y==1].mean(); sp = 1 - yhat[y==0].mean()
    ci, cs = calib(y, p)
    return dict(AUROC=roc_auc_score(y, p), AUPRC=average_precision_score(y, p), Brier=np.mean((y-p)**2), cal_intercept=ci, cal_slope=cs, sensitivity=se, specificity=sp, balanced_accuracy=(se+sp)/2)
def run_cv(name, y, seed, idx=None):
    idx = np.arange(len(y)) if idx is None else idx
    yy = y[idx]; gg = G[idx]; p = np.zeros(len(idx)); thr = np.zeros(len(idx)); coefs = []; contrib = None
    if name not in ('E1', 'S1'): Xf = F[name].values[idx]; cols = list(F[name].columns); contrib = np.zeros((len(idx), len(cols)))
    for k, (tr, te) in enumerate(folds(yy, seed, 5, gg)):
        prev = yy[tr].mean(); thr[te] = prev
        if name == 'E1': p[te] = prev; continue
        if name == 'S1': mdl = fit(S1[idx][tr], yy[tr], gg[tr], True); p[te] = mdl.predict_proba(S1[idx][te])[:, 1]; continue
        mdl = fit(Xf[tr], yy[tr], gg[tr]); p[te] = mdl.predict_proba(Xf[te])[:, 1]
        lr = mdl[-1]; contrib[te] = mdl[0].transform(Xf[te]) * lr.coef_[0]; coefs.append(dict(zip(cols, lr.coef_[0])) | {'C': lr.C, 'fold': k, 'seed': seed})
    return p, thr, coefs, contrib
rng = np.random.default_rng(2026); B = 2000
res_rows, pair_rows, rep_rows, coef_rows, oof_frames = [], [], [], [], []
designs = [('ge_i2', None, 'all139'), ('gt_i0', None, 'all139'), ('ge_i2', np.where(~antitnf)[0], 'no_antiTNF')]
for endpoint, idx, pop in designs:
    y_full = Y[endpoint]; idx_ = np.arange(139) if idx is None else idx; y = y_full[idx_]
    names = ['E1','E2','E3','E4','E5','E6','E7'] + (['S1'] if pop == 'all139' and endpoint == 'ge_i2' else [])
    if pop == 'no_antiTNF': names = ['E1','E2','E4','E5','E7']
    P = {}
    for n in names:
        p, thr, coefs, contrib = run_cv(n, y_full, 411, idx_); P[n] = (p, thr)
        mt = metrics(y, p, thr); boot = []
        for _ in range(B):
            i = rng.integers(len(y), size=len(y))
            if len(set(y[i])) < 2: continue
            boot.append(list(metrics(y[i], p[i], thr[i]).values()))
        boot = np.array(boot)
        for j, (kk, v) in enumerate(mt.items()):
            res_rows.append(dict(population=pop, endpoint=endpoint, experiment=n, metric=kk, value=v, ci_low=np.nanpercentile(boot[:, j], 2.5), ci_high=np.nanpercentile(boot[:, j], 97.5)))
        if contrib is not None and pop == 'all139':
            cdf = pd.DataFrame(contrib, columns=F[n].columns, index=np.array(pts)[idx_]); cdf.insert(0, 'prob', p); cdf.insert(0, 'y', y); cdf.insert(0, 'experiment', n); cdf.insert(0, 'endpoint', endpoint); oof_frames.append(cdf)
    # paired differences
    for n in names:
        for ref in ['E2', 'E1']:
            if n in (ref, 'E1') or (ref == 'E1' and n == 'E2' and False): continue
            pa, pr = P[n][0], P[ref][0]
            dA = roc_auc_score(y, pa) - (roc_auc_score(y, pr) if ref != 'E1' else 0.5)
            dB = np.mean((y-pa)**2) - np.mean((y-pr)**2)
            bA, bB = [], []
            for _ in range(B):
                i = rng.integers(len(y), size=len(y))
                if len(set(y[i])) < 2: continue
                bA.append(roc_auc_score(y[i], pa[i]) - (roc_auc_score(y[i], pr[i]) if ref != 'E1' else 0.5)); bB.append(np.mean((y[i]-pa[i])**2) - np.mean((y[i]-pr[i])**2))
            pair_rows.append(dict(population=pop, endpoint=endpoint, model=n, reference=ref if ref != 'E1' else 'AUROC .5 / E1 Brier', dAUROC=dA, dAUROC_lo=np.percentile(bA, 2.5), dAUROC_hi=np.percentile(bA, 97.5), dBrier=dB, dBrier_lo=np.percentile(bB, 2.5), dBrier_hi=np.percentile(bB, 97.5)))
    # repeated partitions
    for seed in range(1, R+1):
        for n in [nn for nn in names if nn != 'S1' or seed <= 5]:
            p, thr, coefs, _ = run_cv(n, y_full, seed, idx_)
            rep_rows.append(dict(population=pop, endpoint=endpoint, experiment=n, seed=seed, AUROC=roc_auc_score(y, p), Brier=np.mean((y-p)**2)))
            if pop == 'all139': coef_rows += [c | dict(endpoint=endpoint, experiment=n) for c in coefs]
    print('done', endpoint, pop, flush=True)
res = pd.DataFrame(res_rows); res.to_csv(f'{out}/metrics_primary_partition.csv', index=False)
pd.DataFrame(pair_rows).to_csv(f'{out}/paired_differences.csv', index=False)
rep = pd.DataFrame(rep_rows); rep.to_csv(f'{out}/repeated_cv.csv', index=False)
rep.groupby(['population','endpoint','experiment']).agg(AUROC_median=('AUROC','median'), AUROC_min=('AUROC','min'), AUROC_max=('AUROC','max'), Brier_median=('Brier','median'), n=('seed','size')).to_csv(f'{out}/repeated_cv_summary.csv')
co = pd.DataFrame(coef_rows); feat = [c for c in co.columns if c not in ('C','fold','seed','endpoint','experiment')]
st = co.melt(id_vars=['endpoint','experiment'], value_vars=feat).dropna().groupby(['endpoint','experiment','variable']).value.agg(mean='mean', sd='std', frac_positive=lambda v: (v>0).mean(), n='size')
st.to_csv(f'{out}/feature_stability.csv')
pd.concat(oof_frames).to_csv(f'{out}/oof_contributions.csv', index_label='patient')
pd.concat([MI.add_prefix('M0I_'), MM.add_prefix('M0M_')], axis=1).assign(rutgeerts=grade).to_csv(f'{out}/paired_module_scores.csv', index_label='patient')
print(res[res.metric.isin(['AUROC','Brier'])].round(3).to_string())
