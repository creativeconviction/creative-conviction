"""Let the Felt Type word model choose styles for about 100,000 English words.

    pip install wordfreq numpy
    QUADRILLION_KEY=...  python3 model_words.py score    # about 30 minutes; saves as it goes
    python3 model_words.py pick                          # writes model_words.json for build.py

Step 1 (score): sends the 100,000 most common English words (from wordfreq) to the fine-tuned
Qwen word model on Quadrillion, 300 at a time. For each word it returns 8 scores between 0 and 1:
valence (unhappy to happy), arousal (calm to agitated), dominance (afraid to in control), and the
five senses. Scores go to scores.jsonl, which is not committed.

Step 2 (pick): keeps real dictionary words (LibreOffice's English dictionary, so names drop out),
skips the 500 most common words, and gives a style only to words the model rates far from average:

    shout   very unhappy and very agitated           riot, raging, assault
    shiver  very unhappy, very afraid, agitated      anxiety, nightmares, threats
    sag     very unhappy and not agitated            rotten, hostage, dire
    lift    very happy                               hopeful, paradise, enjoy

The 8 scores say how a word feels, not how it moves, so the motion styles (crack, dash, wobble,
vanish) and hush stay with the hand-picked lists in feelings.json, which always win.
"""
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCORES = HERE / "scores.jsonl"
URL = "https://app.quadrillion.ai/v1/models/rayouf/qwen-word-affect-senses/predict"
DICT_URL = "https://raw.githubusercontent.com/LibreOffice/dictionaries/master/en/en_US.dic"
N_WORDS, BATCH, SKIP_COMMON = 100_000, 300, 500
ORDER = ["valence", "arousal", "dominance", "visual", "auditory", "haptic", "olfactory", "gustatory"]


def common_words():
    from wordfreq import top_n_list
    out = []
    for w in top_n_list("en", 250_000):
        if w.isascii() and w.isalpha() and len(w) >= 3:
            out.append(w)
            if len(out) == N_WORDS:
                break
    return out


def score():
    key = os.environ.get("QUADRILLION_KEY")
    if not key:
        sys.exit("Set QUADRILLION_KEY first.")
    words = common_words()
    done = set()
    if SCORES.exists():
        for line in SCORES.open():
            done.update(json.loads(line))
    todo = [w for w in words if w not in done]
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    print(f"{len(done)} scored, {len(batches)} batches to go")

    def run(batch):
        for attempt in range(4):
            try:
                req = urllib.request.Request(URL, data=json.dumps({"text": " ".join(batch)}).encode(),
                                             headers={"Authorization": f"Bearer {key}",
                                                      "Content-Type": "application/json"})
                rows = json.load(urllib.request.urlopen(req, timeout=120))
                return {r["word"].lower(): [round(r["scores"][k], 3) for k in ORDER] for r in rows}
            except Exception as e:  # network hiccup: wait and retry
                err = e
                time.sleep(5 * (attempt + 1))
        print("gave up on a batch starting", batch[0], err)
        return {}

    with ThreadPoolExecutor(4) as pool, SCORES.open("a") as f:
        for i, result in enumerate(pool.map(run, batches)):
            f.write(json.dumps(result) + "\n")
            f.flush()
            if i % 20 == 0:
                print(f"{i}/{len(batches)}")


def dictionary():
    text = urllib.request.urlopen(DICT_URL, timeout=60).read().decode("utf-8", "ignore")
    return {w for w in (line.split("/")[0] for line in text.split("\n")[1:]) if w.isalpha() and w.islower()}


def is_real(w, lower):
    """A dictionary word, or a dictionary word plus a normal ending (falling, screams, hopeful)."""
    if w in lower:
        return True
    for suf in ("ing", "ed", "es", "s", "ly", "er", "est", "ness", "ful", "less", "ers", "ment"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            b = w[: -len(suf)]
            stems = {b, b + "e", b[:-1] + "y" if b.endswith("i") else b}
            if len(b) >= 2 and b[-1] == b[-2]:
                stems.add(b[:-1])
            if stems & lower:
                return True
    return False


def style(z):
    v, a, d = z[0], z[1], z[2]
    if v <= -1.4 and a >= 1.4:
        return "shout"
    if v <= -1.4 and d <= -1.4 and a >= 0.6:
        return "shiver"
    if v <= -1.9 and a < 1.0:
        return "sag"
    if v >= 2.7:
        return "lift"
    return None


def pick():
    import numpy as np
    scores = {}
    for line in SCORES.open():
        scores.update(json.loads(line))
    common = set(common_words()[:SKIP_COMMON])
    lower = dictionary()
    words = [w for w in scores if w not in common and is_real(w, lower)]
    x = np.array([scores[w] for w in words])
    z = (x - x.mean(0)) / x.std(0)  # how far from average, in standard deviations
    picked = {}
    for w, row in zip(words, z):
        s = style(row)
        if s:
            picked[w] = s
    (HERE / "model_words.json").write_text(json.dumps(dict(sorted(picked.items())), indent=0))
    counts = {}
    for s in picked.values():
        counts[s] = counts.get(s, 0) + 1
    print(f"{len(scores)} scored, {len(words)} real words, {len(picked)} styled: {counts}")


if __name__ == "__main__":
    {"score": score, "pick": pick}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
