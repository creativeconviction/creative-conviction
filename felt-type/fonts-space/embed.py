"""Font Space: put fonts and words in the same visual space, and check it against human ratings.

    python3 embed.py <fontdata dir> <axes.txt> <out dir>

1. Render each font as specimen images ("Handgloves", "Rafgenduks": nonsense words type designers use,
   so the model sees letter shapes rather than a meaning).
2. Embed the specimens with CLIP's image encoder and words with its text encoder (openai/clip-vit-large-patch14).
   Each side is centred on its own mean first, which narrows the known gap between image and text embeddings.
   Fonts that sit close to every word are penalised (CSLS), so no single font wins everything.
3. Every word ranks every font by cosine similarity: the typeface that looks most like the word.
4. Evaluation against Google Fonts' expressive tags (human-assessed ratings 0-100 such as Calm, Playful, Loud;
   source: google/fonts tags/all/families.csv, described there as "human assessed"):
   zero-shot (similarity to "a <tag> font") and a trained ridge-regression probe (5-fold cross-validated).
   The probe also gives every font a predicted score on every tag, used as the map's axes.
"""
import json, sys, pathlib, re, time
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from transformers import CLIPModel, CLIPProcessor

FD, AXES, OUT = map(pathlib.Path, sys.argv[1:4])
OUT.mkdir(parents=True, exist_ok=True)
fonts = json.load(open(FD / 'fonts.json'))
name = 'openai/clip-vit-large-patch14'
model = CLIPModel.from_pretrained(name).eval()
proc = CLIPProcessor.from_pretrained(name)

def specimen(path, text):
    img = Image.new('RGB', (224, 224), 'white')
    d = ImageDraw.Draw(img)
    size = 90
    while size > 12:
        f = ImageFont.truetype(str(path), size)
        l, t, r, b = d.textbbox((0, 0), text, font=f)
        if r - l <= 200 and b - t <= 120: break
        size -= 4
    d.text(((224 - (r - l)) / 2 - l, (224 - (b - t)) / 2 - t), text, font=f, fill='black')
    return img

t0 = time.time()
img_emb = []
with torch.no_grad():
    for k, f in enumerate(fonts):
        path = FD / 'ttf' / (re.sub(r'[^A-Za-z0-9]+', '_', f['family']) + '.ttf')
        imgs = [specimen(path, s) for s in ('Handgloves', 'Rafgenduks')]
        px = proc(images=imgs, return_tensors='pt')['pixel_values']
        e = model.visual_projection(model.vision_model(pixel_values=px).pooler_output)
        e = torch.nn.functional.normalize(e, dim=-1).mean(0)
        img_emb.append(torch.nn.functional.normalize(e, dim=-1).numpy())
        if k % 100 == 0: print(f'fonts {k}/{len(fonts)} {time.time() - t0:.0f}s', file=sys.stderr)
        if k == 0: imgs[0].save(OUT / 'specimen-example.png')
I = np.stack(img_emb)

def encode_text(texts):
    out = []
    with torch.no_grad():
        for b in range(0, len(texts), 256):
            enc = proc.tokenizer(texts[b:b + 256], padding=True, return_tensors='pt')
            e = model.text_projection(model.text_model(input_ids=enc['input_ids'], attention_mask=enc['attention_mask']).pooler_output)
            out.append(torch.nn.functional.normalize(e, dim=-1).numpy())
    return np.concatenate(out)

words = [l.split(' ', 1)[0] for l in open(AXES) if not l.startswith('#')]
TEMPL = ['a {} font', '{} typography']
T = sum(encode_text([t.format(w) for w in words]) for t in TEMPL)
T /= np.linalg.norm(T, axis=1, keepdims=True)
print(f'words {time.time() - t0:.0f}s', file=sys.stderr)

def centre(X, mu):
    X = X - mu
    return X / np.linalg.norm(X, axis=1, keepdims=True)
Imu, Tmu = I.mean(0), T.mean(0)
Ic, Tc = centre(I, Imu), centre(T, Tmu)

np.savez_compressed(OUT / 'embeddings.npz', fonts=I, words=T)
# word -> best fonts. Hub correction (CSLS, Conneau et al. 2018): a font that sits close to every word
# would win too often, so each font's score is lowered by its average similarity to its 50 nearest words.
S = Tc @ Ic.T
hub = np.sort(S, axis=0)[-50:].mean(0)
top = np.argsort(-(2 * S - hub[None, :]), axis=1)[:, :8]
match = {w: [int(j) for j in top[i]] for i, w in enumerate(words)}

# ---- evaluation against human tags ----
TAGS = sorted({t for f in fonts for t in f['tags']})
def spearman(a, b):
    ra = np.argsort(np.argsort(a)); rb = np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])
report, probe_scores = {}, np.zeros((len(fonts), len(TAGS)))
for k, tag in enumerate(TAGS):
    lab = np.array([i for i, f in enumerate(fonts) if tag in f['tags']])
    y = np.array([fonts[i]['tags'][tag] for i in lab])
    q = centre(encode_text([f'a {tag.lower()} font']), Tmu)[0]
    zs = Ic @ q
    entry = {'n': int(len(lab))}
    if len(lab) >= 40 and y.std() > 0:
        entry['zero_shot'] = round(spearman(zs[lab], y), 3)
        # ridge probe, 5-fold cross-validated, trained on image embeddings -> human rating
        rng = np.random.default_rng(0); folds = rng.permutation(len(lab)) % 5
        pred = np.zeros(len(lab))
        for fo in range(5):
            tr, te = folds != fo, folds == fo
            X, Y = Ic[lab[tr]], y[tr]
            Xm, Ym = X.mean(0), Y.mean()
            w = np.linalg.solve((X - Xm).T @ (X - Xm) + 3.0 * np.eye(X.shape[1]), (X - Xm).T @ (Y - Ym))
            pred[te] = (Ic[lab[te]] - Xm) @ w + Ym
        entry['probe'] = round(spearman(pred, y), 3)
        X, Y = Ic[lab], y; Xm, Ym = X.mean(0), Y.mean()
        w = np.linalg.solve((X - Xm).T @ (X - Xm) + 3.0 * np.eye(X.shape[1]), (X - Xm).T @ (Y - Ym))
        probe_scores[:, k] = (Ic - Xm) @ w + Ym
    else:
        probe_scores[:, k] = zs * 100
    report[tag] = entry

json.dump(report, open(OUT / 'eval.json', 'w'), indent=1)
meta = [{'family': f['family'], 'category': f['category']} for f in fonts]
json.dump({'fonts': meta, 'tags': TAGS,
           'scores': np.round(probe_scores, 1).tolist(),
           'report': report}, open(OUT / 'fonts.json', 'w'), separators=(',', ':'))
json.dump(match, open(OUT / 'match.json', 'w'), separators=(',', ':'))
print('done', f'{time.time() - t0:.0f}s', file=sys.stderr)
for tag, e in report.items(): print(tag, e)
for w in 'stinky velvet thunder whisper scary elegant playful ancient robot candy love furious sleepy spooky luxury childish glitch ice fire'.split():
    if w in match: print(w, '->', [fonts[j]['family'] for j in match[w][:5]])
