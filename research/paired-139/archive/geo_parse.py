"""Shared GSE186582 parser for the Grad 1 master review. Read-only on inputs."""
import gzip, csv, re
import numpy as np, pandas as pd

def read_series(path):
    meta_rows, series = [], {}
    with gzip.open(path, 'rt') as f:
        rows = csv.reader(f, delimiter='\t')
        for row in rows:
            if not row: continue
            if row[0] == '!series_matrix_table_begin': break
            if row[0].startswith('!Sample_'): meta_rows.append(row)
            elif row[0].startswith('!Series_'): series.setdefault(row[0], []).append(row[1:])
        header = next(rows)
        probes, vals = [], []
        for row in rows:
            if row[0] == '!series_matrix_table_end': break
            probes.append(row[0]); vals.append(np.array(row[1:], float))
    ids = header[1:]
    m = pd.DataFrame(index=ids)
    for r in meta_rows:
        k = r[0][8:]
        if k == 'characteristics_ch1':
            key, _, _ = r[1].partition(': ')
            m[key] = [v.partition(': ')[2] for v in r[1:]]
        elif k not in m: m[k] = r[1:]
    x = pd.DataFrame(np.vstack(vals), index=probes, columns=ids)
    return m, x, series

def annotate(m):
    m = m.copy()
    suf = {'M0I': '_M0', 'M0M': '_MI', 'M6': '_M6'}
    m['patient'] = ''
    for i, r in m.iterrows():
        if r.location == 'Ctrl': continue
        mt = re.fullmatch(r'(P_\d+)' + suf[r.location], r.title)
        assert mt, (i, r.title, r.location)
        m.at[i, 'patient'] = mt[1]
    return m

def gpl570(path):
    with gzip.open(path, 'rt') as f:
        for l in f:
            if l.startswith('!platform_table_begin'): break
        t = pd.read_csv(f, sep='\t', dtype=str, comment=None)
    t = t[t.ID != '!platform_table_end'].set_index('ID')
    return t
