"""Build Felt Sans: a font that sets feeling words in letters that look and move like them.

    pip install fonttools brotli
    python3 build.py

How it works
- Base: Archivo (SIL Open Font License), from ../fonts.
- Ten styles (shiver, sag, lift, shout, hush, vanish, dash, crack, wobble, eyeroll). Each style is a
  set of alternate letters a-z and A-Z, drawn from Archivo at its own weight and width, then moved,
  tilted, scaled or roughened.
- One variable axis, MOVE (0 to 100). At 0 each styled letter sits in one pose, at 100 in another,
  so animating MOVE on a web page makes the words move. In apps that can't animate, you still see
  the styled pose.
- Contextual alternates (the OpenType feature `calt`) hold every word in feelings.json and a few
  phrases. When you type a listed word, with no letter touching it on either side, the font swaps
  in that style's letters. Phrases are checked first, so "cold shoulder" can look aloof while
  "cold" alone shivers.
"""
import hashlib
import json
import math
from pathlib import Path

from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, SourceDescriptor
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.basePen import BasePen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib import build as varlib_build
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "fonts" / "archivo-100-900-latin.woff2"
OUT = HERE / "fonts"
LETTERS = [chr(c) for c in range(ord("a"), ord("z") + 1)] + [chr(c) for c in range(ord("A"), ord("Z") + 1)]

# Which Felt Type feelings become which font style.
STYLE_OF = {
    "tremble": "shiver", "irk": "shiver", "pulse": "lift", "rain": "shiver",
    "fall": "sag", "sink": "sag", "heavy": "sag", "dark": "sag",
    "rise": "lift", "light": "lift", "grow": "lift", "open": "lift",
    "harsh": "shout", "against": "shout",
    "soft": "hush", "shrink": "hush", "squeeze": "hush", "alone": "hush", "back": "hush",
    "fade": "vanish", "echo": "vanish", "empty": "vanish", "flicker": "vanish",
    "speed": "dash", "flow": "dash", "long": "dash", "pull": "dash",
    "break": "crack", "split": "crack",
    "spin": "wobble", "twist": "wobble", "bounce": "wobble", "gross": "wobble",
}

# Phrases: checked before single words, so context can change how a word looks.
# style -> phrases. A phrase's words all take the style.
PHRASES = {
    "hush": ["cold shoulder", "cold stare", "cold heart", "cold hearted", "cold to me", "cold to him",
             "cold to her", "cold to them", "cold to us", "left out", "on my own"],
    "eyeroll": ["oh great", "oh wonderful", "oh perfect", "just perfect", "just great", "yeah right",
                "thanks a lot", "thanks for nothing", "how lovely", "what a surprise", "so much fun",
                "said no one", "said nobody", "oh joy", "big surprise", "love that for me", "cool cool cool",
                "living the dream", "best day ever", "just what i needed"],
    "lift": ["warm welcome", "warm smile", "bright idea", "light hearted", "on cloud nine"],
    "sag": ["heavy heart", "heavy rain", "feeling down", "worn out", "fed up"],
    "shout": ["shut up", "stop it", "get out", "watch out"],
}

# Ten styles. Each gives the Archivo weight/width to draw from, and the two poses (MOVE 0 and 100).
# A pose: dx, dy (font units), rot (degrees), skew (degrees), scale, noise (roughness in units).
STYLES = {
    # Big enough to read as a feeling even standing still (most apps can't animate), but kept
    # inside the font's line height (+1100 / -410 units) so nothing gets cut off.
    "shiver":  dict(axes=(500, 100), a=dict(jit=40, rot=8, noise=9),    b=dict(jit=60, rot=12, noise=14)),
    "sag":     dict(axes=(900, 125), a=dict(dy=(-60, -190), rot=9),     b=dict(dy=(-120, -190), rot=14)),
    "lift":    dict(axes=(100, 100), a=dict(dy=(60, 200), rot=6),       b=dict(dy=(140, 220), rot=10)),
    "shout":   dict(axes=(900, 125), scale=1.4, a=dict(rot=5),          b=dict(rot=-5, grow=1.08)),
    "hush":    dict(axes=(100, 62), scale=0.62, a=dict(dy=(-10, 10)),   b=dict(grow=0.85)),
    "vanish":  dict(axes=(100, 100), scale=0.7, track=1.9, a=dict(),    b=dict(grow=0.02)),
    "dash":    dict(axes=(800, 125), a=dict(skew=30, dx=30),            b=dict(skew=42, dx=110)),
    "crack":   dict(axes=(900, 100), a=dict(dy=(-150, 150), rot=7),     b=dict(dy=(-190, 190), rot=12)),
    "wobble":  dict(axes=(600, 100), a=dict(rot=20, alt=True),          b=dict(rot=-20, alt=True)),
    "eyeroll": dict(axes=(400, 100), a=dict(skew=-26, dy=(20, 60)),     b=dict(skew=-34, dy=(80, 120))),
}


def h(s, n=1.0):
    """A steady pseudo-random number in [0, 1) for a string, so every build is identical."""
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF * n


class NoisePen(BasePen):
    """Nudges every point by a steady amount, so both poses keep the same points (needed for MOVE)."""

    def __init__(self, other, amount, seed):
        super().__init__(None)
        self.other, self.amount, self.seed, self.i = other, amount, seed, 0

    def _n(self, pt):
        self.i += 1
        if not self.amount:
            return pt
        a = h(f"{self.seed}:{self.i}") * 2 * math.pi
        return (pt[0] + math.cos(a) * self.amount, pt[1] + math.sin(a) * self.amount)

    def _moveTo(self, p): self.other.moveTo(self._n(p))
    def _lineTo(self, p): self.other.lineTo(self._n(p))
    def _qCurveToOne(self, p1, p2): self.other.qCurveTo(self._n(p1), self._n(p2))
    def qCurveTo(self, *pts): self.other.qCurveTo(*[self._n(p) if p else p for p in pts])
    def _closePath(self): self.other.closePath()
    def _endPath(self): self.other.endPath()


VOWELS = set("aeiou")


def forms(w):
    """Common English endings for a listed word (a rough rule, not a dictionary)."""
    if len(w) < 3:
        return []
    out = []
    out.append(w + "es" if w.endswith(("s", "sh", "ch", "x", "z")) else (w[:-1] + "ies" if w.endswith("y") and w[-2] not in VOWELS else w + "s"))
    stem = w[:-1] if w.endswith("e") and not w.endswith("ee") else w
    if len(w) <= 5 and w[-1] not in VOWELS | set("wxy") and w[-2] in VOWELS and w[-3] not in VOWELS:
        stem = w + w[-1]  # stop -> stopping
    out += [stem + "ing", (w + "d") if w.endswith("e") else (w[:-1] + "ied" if w.endswith("y") and w[-2] not in VOWELS else stem + "ed")]
    return out


def pose_matrix(pose, letter, style, adv, base_scale):
    """Affine matrix for one letter in one pose, turning around the middle of the letter."""
    sc = base_scale * pose.get("grow", 1.0)
    cx, cy = adv / 2, 330
    rot = pose.get("rot", 0)
    if rot:
        sign = 1 if h(style + letter + "r") > 0.5 else -1
        rot = rot * (1 if pose.get("alt") else sign) * (0.6 + 0.4 * h(style + letter + "m"))
    dx, dy = pose.get("dx", 0), 0
    if "dy" in pose:
        lo, hi = pose["dy"]
        dy = lo + (hi - lo) * h(style + letter + "y")
    if pose.get("jit"):
        j = pose["jit"]
        dx += (h(style + letter + "jx") * 2 - 1) * j
        dy += (h(style + letter + "jy") * 2 - 1) * j
    t = math.radians(rot)
    k = math.tan(math.radians(pose.get("skew", 0)))
    c, s = math.cos(t) * sc, math.sin(t) * sc
    # scale+rotate around (cx, cy), then skew from the baseline, then shift
    a, b, cc, d = c, s, -s + k * c, c + k * s
    e = cx - (a * cx + cc * cy) + dx
    f = cy - (b * cx + d * cy) + dy
    return (a, b, cc, d, e, f)


def draw(src_font, gname, matrix, noise, seed):
    glyf = src_font["glyf"]
    pen = TTGlyphPen(None)
    glyf[gname].draw(NoisePen(TransformPen(pen, matrix), noise, seed), glyf)
    return pen.glyph()


def main():
    OUT.mkdir(exist_ok=True)
    base_var = TTFont(SRC)
    cmap = base_var.getBestCmap()
    names = {ch: cmap[ord(ch)] for ch in LETTERS}

    def instance(wght, wdth):
        return instantiateVariableFont(TTFont(SRC), {"wght": wght, "wdth": wdth}, updateFontNames=False)

    regular = instance(400, 100)
    masters = []
    for which in ("a", "b"):
        f = instance(400, 100)
        glyf, hmtx = f["glyf"], f["hmtx"]
        order = f.getGlyphOrder()
        for style, spec in STYLES.items():
            src = instance(*spec["axes"])
            for ch in LETTERS:
                g = names[ch]
                adv = round(src["hmtx"][g][0] * spec.get("scale", 1.0) * spec.get("track", 1.0))
                m = pose_matrix(spec[which], ch, style, src["hmtx"][g][0], spec.get("scale", 1.0))
                if spec.get("track"):  # wide letter spacing: centre the letter in its wider box
                    m = m[:4] + (m[4] + (adv - src["hmtx"][g][0] * spec.get("scale", 1.0)) / 2, m[5])
                new = f"{g}.{style}"
                glyf[new] = draw(src, g, m, spec[which].get("noise", 0), style + ch)
                hmtx[new] = (adv, 0)
                if new not in order:
                    order.append(new)
        f.setGlyphOrder(order)
        glyf.glyphOrder = order
        for t in ("GSUB", "STAT"):  # GSUB is rebuilt below; Archivo's kerning stays on the base letters
            if t in f:
                del f[t]
        f["maxp"].numGlyphs = len(order)
        p = OUT / f"_master_{which}.ttf"
        f.save(p)
        masters.append(p)

    ds = DesignSpaceDocument()
    ax = AxisDescriptor()
    ax.tag, ax.name, ax.minimum, ax.default, ax.maximum = "MOVE", "Motion", 0, 0, 100
    ds.addAxis(ax)
    for p, v in zip(masters, (0, 100)):
        s = SourceDescriptor()
        s.path, s.location = str(p), {"Motion": v}
        ds.addSource(s)
    vf, _, _ = varlib_build(ds)

    # The rules: one lookup per style (letter -> styled letter), then one lookup that finds words.
    styled_order = [names[ch] for ch in LETTERS]
    fea = ["languagesystem DFLT dflt;", "languagesystem latn dflt;",
           "@L = [" + " ".join(styled_order) + "];"]
    for style in STYLES:
        fea.append(f"lookup S_{style} {{ sub [{' '.join(styled_order)}] by [{' '.join(n + '.' + style for n in styled_order)}]; }} S_{style};")

    def cls(ch):
        return f"[{names[ch]} {names[ch.upper()]}]" if ch.isalpha() else ""

    space = cmap[32]
    words = {}
    feelings = json.loads((HERE / "feelings.json").read_text())
    for feel, ws in feelings.items():
        for w in ws:
            words.setdefault(w, STYLE_OF[feel])
    # Then the words the Felt Type word model styled (model_words.py). Hand-picked lists win.
    model = HERE / "model_words.json"
    n_model = 0
    if model.exists():
        for w, style in json.loads(model.read_text()).items():
            if w not in words:
                words[w] = style
                n_model += 1
    # A font can't guess endings, so write the usual ones in: fall -> falls, falling, falled is
    # harmless (nobody types it). Listed words keep their own style.
    for w, style in list(words.items()):
        for form in forms(w):
            words.setdefault(form, style)

    rules = []
    # phrases first (longest first), then words, longest first
    phrase_list = sorted(((p, s) for s, ps in PHRASES.items() for p in ps), key=lambda x: -len(x[0]))
    for text, style in phrase_list:
        parts = []
        for ch in text:
            parts.append(f"{space}'" if ch == " " else f"{cls(ch)}' lookup S_{style}")
        first, last = cls(text[0]), cls(text[-1])
        rules.append(f"  ignore sub @L {first}' " + " ".join(f"{cls(c)}'" if c != ' ' else f"{space}'" for c in text[1:]) + ";")
        rules.append(f"  ignore sub " + " ".join(f"{cls(c)}'" if c != ' ' else f"{space}'" for c in text) + " @L;")
        rules.append("  sub " + " ".join(parts) + ";")
    # Longest first: a word's "no letter after it" rule stops all checking at that spot, so
    # "freeze" and "falling" must be tried before "free" and "fall".
    for w, style in sorted(words.items(), key=lambda x: -len(x[0])):
        marked = " ".join(f"{cls(c)}'" for c in w)
        rules.append(f"  ignore sub @L {marked};")
        rules.append(f"  ignore sub {marked} @L;")
        rules.append("  sub " + " ".join(f"{cls(c)}' lookup S_{style}" for c in w) + ";")
    # ignore rules only stop the rules after them, so put every word's ignores before its sub
    fea.append("lookup WORDS {\n" + "\n".join(rules) + "\n} WORDS;")
    fea.append("feature calt { lookup WORDS; } calt;")
    addOpenTypeFeaturesFromString(vf, "\n".join(fea))

    # Name it Felt Sans (a renamed Modified Version, as the Open Font License asks).
    name = vf["name"]
    for rec in list(name.names):
        if rec.nameID in (1, 3, 4, 6, 16, 17, 25):
            name.removeNames(nameID=rec.nameID)
    for nid, val in {1: "Felt Sans", 2: "Regular", 3: "Felt Sans; Regular", 4: "Felt Sans Regular",
                     6: "FeltSans-Regular", 16: "Felt Sans", 17: "Regular", 25: "FeltSans"}.items():
        name.setName(val, nid, 3, 1, 0x409)
    # The Open Font License: keep the original copyright line as it is, and say which license applies.
    name.removeNames(nameID=0)
    name.setName("Copyright 2020 The Archivo Project Authors (https://github.com/Omnibus-Type/Archivo). "
                 "Felt Sans is a Modified Version of Archivo.", 0, 3, 1, 0x409)
    name.setName("This Font Software is licensed under the SIL Open Font License, Version 1.1. "
                 "This license is available with a FAQ at: https://openfontlicense.org", 13, 3, 1, 0x409)
    name.setName("https://openfontlicense.org", 14, 3, 1, 0x409)

    vf.flavor = None  # Archivo came as woff2; the .ttf must be a real TrueType file
    vf.save(OUT / "FeltSans.ttf")
    vf.flavor = "woff2"
    vf.save(OUT / "FeltSans.woff2")
    for p in masters:
        p.unlink()
    print(f"{len(words)} words ({n_model} chosen by the word model), {len(phrase_list)} phrases, {len(STYLES)} styles")
    for p in ("FeltSans.ttf", "FeltSans.woff2"):
        print(p, round((OUT / p).stat().st_size / 1024), "KB")


if __name__ == "__main__":
    main()
