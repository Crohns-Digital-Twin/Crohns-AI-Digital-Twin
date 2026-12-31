"""Paired surgical tissue study. Read original scores and export aggregate statistics only."""
import sys
from pathlib import Path
import pandas as pd
import numpy as np
from scipy.stats import rankdata
from scipy.special import logit
from sklearn.model_selection import StratifiedGroupKFold, GridSearchCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from threadpoolctl import threadpool_limits

MODULES = ("interferon", "epithelial_barrier", "innate_inflammation", "matrix_remodeling")


def load(base):
    """Use the same 139 participants, in the original score table order, for all four arms."""
    folder = base / 'paired_tissue/results'
    scores = pd.read_csv(folder/'paired_module_scores.csv', index_col='patient',float_precision='round_trip')
    raw = pd.read_csv(base/'results/patient_table.csv',index_col='patient')
    assert raw.index.is_unique and scores.index.is_unique and len(scores)==139
    eligible = raw.tissues.str.contains('M0I') & raw.tissues.str.contains('M0M')
    assert set(raw.index[eligible]) == set(scores.index)
    clinical = raw.loc[scores.index]
    assert (clinical.rutgeerts==scores.rutgeerts).all()
    assert clinical.rutgeerts.isin(['0','1','i2a','i2b','i3','i4']).all()
    assert clinical.gender.isin(['Male','Female']).all() and clinical.smoking.isin(['Yes','No']).all()
    y = clinical.rutgeerts.isin(['i2a','i2b','i3','i4']).astype(int).to_numpy()
    ids = scores.index.to_numpy()
    assert y.sum()==78
    cx = np.column_stack([clinical.gender=='Male',clinical.smoking=='Yes']).astype(float)
    i = scores.filter(regex='^M0I_').to_numpy()
    m = scores.filter(regex='^M0M_').to_numpy()
    for site in ('M0I', 'M0M'):
        assert list(scores.filter(regex='^' + site + '_')) == [site + '_' + name for name in MODULES]
    assert i.shape==m.shape==(139,4) and np.isfinite(i+m).all()
    models = {'E2':cx, 'Clinical_I':np.c_[cx,i], 'Clinical_M':np.c_[cx,m], 'E7':np.c_[cx,i,m]}
    saved = pd.read_csv(folder/'oof_contributions.csv')
    saved = saved[saved.endpoint=='ge_i2'].pivot(index='patient',columns='experiment',values='prob').loc[ids]
    return y, ids, models, saved


def folds(y,g,seed,k=5):
    pairs = list(StratifiedGroupKFold(k,shuffle=True,random_state=seed).split(np.zeros(len(y)),y,g))
    assert all(not set(g[a]) & set(g[b]) for a, b in pairs)
    assert sorted(np.concatenate([b for a,b in pairs])) == list(range(len(y)))
    return pairs


def training(x,y,g):
    pipe=make_pipeline(StandardScaler(),LogisticRegression(max_iter=5000))
    search=GridSearchCV(pipe,{'logisticregression__C':[.01,.1,1,10]},cv=folds(y,g,411,4),scoring='neg_log_loss',error_score='raise')
    return search.fit(x,y).best_estimator_


def stats(y,p,t):
    auc=roc_auc_score(y,p)
    brier=np.mean((y-p)**2)
    ap=average_precision_score(y,p)
    lr=LogisticRegression(C=1e9,max_iter=5000).fit(logit(np.clip(p,1e-6,1-1e-6))[:,None],y)
    tn,fp,fn,tp=confusion_matrix(y,p>=t).ravel()
    return dict(auroc=auc,ap=ap,brier=brier,intercept=lr.intercept_[0],slope=lr.coef_[0,0],
                tp=tp,fp=fp,tn=tn,fn=fn,precision=tp/(tp+fp),recall=tp/(tp+fn),
                specificity=tn/(tn+fp),f1=2*tp/(2*tp+fp+fn),accuracy=(tp+tn)/len(y))


def compare(base, out):
    y, ids, models, saved = load(base)
    out.mkdir(parents=True, exist_ok=False)
    rows=[]
    for seed in [411]+list(range(1,21)):
        preds={k:np.zeros(len(y)) for k in models}
        t=np.zeros(len(y))
        for tr,te in folds(y,ids,seed):
            assert not set(ids[te]) & set(ids[tr])
            t[te]=y[tr].mean()
            for k,x in models.items():
                mdl=training(x[tr],y[tr],ids[tr])
                preds[k][te]=mdl.predict_proba(x[te])[:,1]
        for k,p in preds.items():
            rows.append(dict(seed=seed,model=k,**stats(y,p,t)))
        if seed==411:
            main=preds
            for k in ['E2','E7']:
                diff=np.max(abs(preds[k]-saved[k].to_numpy()))
                print(k,'maximum absolute difference vs saved',diff)
                assert diff < 1e-8
            print(pd.DataFrame(rows).to_string(index=False),flush=True)
    allruns=pd.DataFrame(rows)
    allruns.to_csv(out/'paired_runs.csv',index=False)
    repeats=allruns.loc[allruns.seed!=411]
    print(repeats.groupby('model')[['auroc','brier']].median())
    # A paired, conditional percentile bootstrap. No refit. No model selection.
    rng=np.random.default_rng(20261231)
    j=rng.integers(0,len(y),(10000,len(y)))
    yy=y[j]; count=yy.sum(1)
    assert 0<count.min() and count.max()<len(y)
    def bootstrap(p):
        q=p[j]
        r=rankdata(q,axis=1)
        return ((r*yy).sum(1)-count*(count+1)/2)/(count*(len(y)-count)),np.mean((q-yy)**2,axis=1)
    boot={k:bootstrap(v) for k,v in main.items()}
    summary=[]
    for k,ref in [('Clinical_I','E2'),('Clinical_M','E2'),('E7','E2'),('Clinical_M','Clinical_I'),('E7','Clinical_I'),('E7','Clinical_M')]:
        for pos,metric in enumerate(['auroc','brier']):
            tbl=allruns.pivot(index='seed',columns='model',values=metric)
            delta=tbl[k]-tbl[ref]
            rr=delta.drop(index=411)
            lo,hi=np.percentile(boot[k][pos]-boot[ref][pos],[2.5,97.5])
            summary.append(dict(model=k,reference=ref,metric=metric,delta=delta[411],low95=lo,high95=hi,
                                median_delta20=rr.median(),improved20=int((rr>0 if metric=='auroc' else rr<0).sum())))
    summary=pd.DataFrame(summary)
    print(summary.to_string(index=False))
    summary.to_csv(out/'paired_contrasts.csv',index=False)


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__:
        raise SystemExit("Use python paired_study.py MASTER NEW_OUTPUT with assertions enabled.")
    with threadpool_limits(limits=1):
        compare(Path(sys.argv[1]), Path(sys.argv[2]))
