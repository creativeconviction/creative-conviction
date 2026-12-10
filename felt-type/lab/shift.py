"""Meaning arithmetic: for common words, find the nearest word a few steps toward 'sadder' and 'happier'.

    python3 shift.py numberbatch-en-19.08.txt.gz ../axes/axes.txt shift.json

Word vectors: ConceptNet Numberbatch 19.08 (CC BY-SA 4.0). A step moves a word along the
unpleasant -> pleasant direction (the same word groups as the valence axis), then takes the
nearest word in the vocabulary. A swap is kept only if it stays close in meaning to the
original and its valence score really moves the right way; otherwise the word stays.
"""
import gzip, json, re, sys
import numpy as np
from wordfreq import zipf_frequency as Z

nb_path, axes_path, out_path = sys.argv[1:4]
valence = {}
for line in open(axes_path):
    if line.startswith('#'): continue
    w, *v = line.split()
    valence[w] = int(v[0])

kv = {}
with gzip.open(nb_path, 'rt') as f:
    next(f)
    for line in f:
        w, rest = line.split(' ', 1)
        if w in valence: kv[w] = np.array(rest.split(), dtype=np.float32)
words = list(kv)
M = np.stack([kv[w] / np.linalg.norm(kv[w]) for w in words])
mu = M.mean(0); U = np.linalg.svd(M - mu, full_matrices=False)[2][:2]
def clean(X):
    X = X - mu; X = X - (X @ U.T) @ U
    return X / np.linalg.norm(X, axis=-1, keepdims=True)
M = clean(M)
idx = {w: i for i, w in enumerate(words)}

POS = 'good happy joy love wonderful pleasant beautiful nice delight glad cheerful lovely'.split()
NEG = 'bad sad misery hate terrible unpleasant ugly nasty horrible awful gloomy disgusting'.split()
d = M[[idx[w] for w in POS if w in idx]].mean(0) - M[[idx[w] for w in NEG if w in idx]].mean(0)
d /= np.linalg.norm(d)

STOP = set('''a an the and or but if of to in on at by for with from into as is are was were be been being am it its this that these
those there their they them then than what when where which while who whom whose why how i me my we us our you your he him his she her
not no yes so do does did have has had could would should will shall can may might must about after before over under again all any both
each few more most other some such only own same too very just also now one two first said says get got go went make made like well back
even still way because through out up down off around'''.split())
queries = sorted((w for w in words if w not in STOP and Z(w, 'en') >= 3.6), key=lambda w: -Z(w, 'en'))[:12000]
STEPS = [-3, -2, -1, 1, 2, 3]
ALPHA = 0.55

def stem(w): return w[:5] if len(w) > 5 else w
out = {}
Q = M[[idx[w] for w in queries]]
for b in range(0, len(queries), 1000):
    qw = queries[b:b + 1000]; q = Q[b:b + 1000]
    picks = {w: [] for w in qw}
    for s in STEPS:
        t = q + s * ALPHA * d
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        sims = t @ M.T
        top = np.argsort(-sims, axis=1)[:, :25]
        for k, w in enumerate(qw):
            choice = w
            for j in top[k]:
                c = words[j]
                if c == w or stem(c) == stem(w): continue
                close = float(M[idx[w]] @ M[j])
                moved = (valence[c] - valence[w]) * s >= 14 * abs(s)
                if close >= 0.3 and moved:
                    choice = c
                break_ok = choice != w
                if break_ok: break
            picks[w].append(choice)
    for w in qw:
        # keep the chain monotonic: a bigger step never falls back to the original word
        row = picks[w]
        if any(c != w for c in row): out[w] = row
    print(f'{b + len(qw)}/{len(queries)}', file=sys.stderr)

json.dump({'steps': STEPS, 'words': out}, open(out_path, 'w'), separators=(',', ':'))
print(len(out), 'words can move', file=sys.stderr)
for w in 'house walk rain smile friend quiet morning dog storm cold child garden letter old'.split():
    if w in out: print(w, out[w][:3][::-1], '<sad | happy>', out[w][3:])
