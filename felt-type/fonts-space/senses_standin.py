"""STAND-IN sense and feeling scores, until the fine-tuned Qwen model's scores arrive.

    python3 senses_standin.py numberbatch-en-19.08.txt.gz match.json senses.json

Same format the real model will provide: for each word, 0-1 scores for
valence, arousal, dominance, visual, auditory, haptic, olfactory, gustatory.

Method (deliberately simple, and clearly not the real model): each dimension is a small group
of example words; a word's score is how close it sits to that group in ConceptNet Numberbatch
(CC BY-SA 4.0), turned into 0-1. Senses are scaled so only strongly sensory words score high.
"""
import gzip, json, sys
import numpy as np

nb_path, match_path, out_path = sys.argv[1:4]
vocab = set(json.load(open(match_path)))
kv = {}
with gzip.open(nb_path, 'rt') as f:
    next(f)
    for line in f:
        w, rest = line.split(' ', 1)
        if w in vocab: kv[w] = np.array(rest.split(), dtype=np.float32)
words = list(kv)
M = np.stack([kv[w] / np.linalg.norm(kv[w]) for w in words])
mu = M.mean(0); U = np.linalg.svd(M - mu, full_matrices=False)[2][:2]
M = M - mu; M -= (M @ U.T) @ U; M /= np.linalg.norm(M, axis=1, keepdims=True)
idx = {w: i for i, w in enumerate(words)}
def centre(ws):
    c = M[[idx[w] for w in ws.split() if w in idx]].mean(0)
    return c / np.linalg.norm(c)

SENSES = {
    'visual':    'bright color colour light shiny glow sparkle glitter vivid shimmer dazzling colorful radiant gleam',
    'auditory':  'loud noise sound music whisper thunder crash scream echo song bang roar buzz ring',
    'haptic':    'soft rough smooth velvet texture sticky fuzzy silky prickly slimy furry bumpy squishy fluffy',
    'olfactory': 'smell odor stink aroma scent perfume fragrant smelly stench rotten musty fragrance reek whiff',
    'gustatory': 'taste sweet sour salty bitter delicious flavor spicy sugar chocolate tasty savory juicy honey',
}
POLES = {
    'valence':   ('good happy joy love wonderful pleasant beautiful nice delight lovely', 'bad sad misery hate terrible unpleasant ugly nasty horrible awful'),
    'arousal':   ('excited frantic wild furious thrilled intense panic energetic explosive frenzy', 'calm relaxed sleepy quiet peaceful still tranquil serene gentle drowsy'),
    'dominance': ('powerful control strong dominant mighty command confident leader authority victorious', 'weak helpless submissive powerless afraid timid controlled vulnerable meek obedient'),
}
cols = {}
for name, (pos, neg) in POLES.items():
    raw = M @ (centre(pos) - centre(neg))
    rank = raw.argsort().argsort() / (len(raw) - 1)       # spread evenly across 0-1
    cols[name] = rank
for name, seeds in SENSES.items():
    raw = M @ centre(seeds)
    z = (raw - raw.mean()) / raw.std()
    cols[name] = 1 / (1 + np.exp(-(z - 1.6) * 1.8))       # most words low; only strongly sensory words high

ORDER = ['valence', 'arousal', 'dominance', 'visual', 'auditory', 'haptic', 'olfactory', 'gustatory']
out = {'standin': True, 'order': ORDER,
       'scores': {w: [int(round(cols[c][i] * 100)) for c in ORDER] for i, w in enumerate(words)}}
json.dump(out, open(out_path, 'w'), separators=(',', ':'))
print(len(words), 'words', file=sys.stderr)
for w in 'stinky velvet thunder honey coffee idea glitter whisper lemon garden sandpaper perfume rainbow tuesday'.split():
    if w in idx:
        s = out['scores'][w]
        print(f'{w:10}', ' '.join(f'{c[:4]}={v:>3}' for c, v in zip(ORDER, s)))
