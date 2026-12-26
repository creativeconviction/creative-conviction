"""Build Felt Sans: a font that sets feeling words in letters that look and move like them.

    pip install fonttools brotli
    python3 build.py

How it works
- Base: Archivo (SIL Open Font License), from ../fonts.
- Ten styles (shiver, sag, lift, shout, hush, vanish, dash, crack, wobble, eyeroll). Each style is a
  set of alternate letters a-z and A-Z taken from its own open-licensed typeface in sources/ (a
  script for lift, dripping letters for sag, glitched letters for crack...), then moved, tilted,
  scaled or roughened. Plain letters stay Archivo.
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
from fontTools.pens.recordingPen import DecomposingRecordingPen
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
    # Each style draws its letters from its own open-licensed typeface (sources/, all SIL Open Font
    # License), then poses them. Kept inside the font's line height so nothing gets cut off.
    "shiver":  dict(font="Mansalva.ttf", scale=1.1, a=dict(jit=28, rot=7, noise=5),  b=dict(jit=45, rot=11, noise=9)),
    "sag":     dict(font="RubikWetPaint.ttf", scale=0.95, a=dict(dy=(-10, -60), rot=5), b=dict(dy=(-50, -100), rot=9)),
    "lift":    dict(font="Playball.ttf", scale=1.25, a=dict(dy=(70, 70)),       b=dict(dy=(160, 160))),  # script joins: float as one
    "shout":   dict(font="Bungee.ttf", scale=1.2, a=dict(rot=4),               b=dict(rot=-4, grow=1.07)),
    "hush":    dict(font="PoiretOne.ttf", scale=0.72, a=dict(dy=(-10, 10)),    b=dict(grow=0.85)),
    "vanish":  dict(font="PoiretOne.ttf", scale=0.75, track=1.8, a=dict(),     b=dict(grow=0.02)),
    "dash":    dict(font="RacingSansOne.ttf", scale=1.1, a=dict(skew=10, dx=20), b=dict(skew=24, dx=90)),
    "crack":   dict(font="RubikGlitch.ttf", scale=1.0, a=dict(dy=(-90, 90), rot=5), b=dict(dy=(-150, 150), rot=9)),
    "wobble":  dict(font="Sniglet.ttf", scale=1.05, a=dict(rot=16, alt=True),  b=dict(rot=-16, alt=True)),
    "eyeroll": dict(font="Caveat.ttf", scale=1.35, a=dict(skew=-8, dy=(10, 40)), b=dict(skew=-16, dy=(60, 100))),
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
    # Some letters are built from parts (an i is a dotless i plus a dot): flatten them first.
    rec = DecomposingRecordingPen(src_font.getGlyphSet())
    src_font.getGlyphSet()[gname].draw(rec)
    pen = TTGlyphPen(None)
    rec.replay(NoisePen(TransformPen(pen, matrix), noise, seed))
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
            src = TTFont(HERE / "sources" / spec["font"]) if "font" in spec else instance(*spec["axes"])
            src_cmap = src.getBestCmap()
            for ch in LETTERS:
                g, sg = names[ch], src_cmap[ord(ch)]
                w = src["hmtx"][sg][0]
                adv = round(w * spec.get("scale", 1.0) * spec.get("track", 1.0))
                m = pose_matrix(spec[which], ch, style, w, spec.get("scale", 1.0))
                if spec.get("track"):  # wide letter spacing: centre the letter in its wider box
                    m = m[:4] + (m[4] + (adv - w * spec.get("scale", 1.0)) / 2, m[5])
                new = f"{g}.{style}"
                glyph = draw(src, sg, m, spec[which].get("noise", 0), style + ch)
                # Letters that reach past their own space (a script f's long tail) would crash into
                # their neighbours, since the source font's spacing rules don't come along. Make room.
                glyph.recalcBounds(None)
                if glyph.numberOfContours and (glyph.xMin < -120 or glyph.xMax > adv + 120):
                    shift = max(0, -120 - glyph.xMin)
                    m = m[:4] + (m[4] + shift, m[5])
                    glyph = draw(src, sg, m, spec[which].get("noise", 0), style + ch)
                    glyph.recalcBounds(None)
                    adv = max(adv + shift, glyph.xMax - 120)
                glyf[new] = glyph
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
            if len(w) >= 3:  # "up", "go", "no" are too common to style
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
    lines = ["Copyright 2020 The Archivo Project Authors (https://github.com/Omnibus-Type/Archivo)."]
    for fn in sorted({spec["font"] for spec in STYLES.values() if "font" in spec}):
        lines.append(TTFont(HERE / "sources" / fn)["name"].getDebugName(0).strip().rstrip(".") + ".")
    name.setName(" ".join(lines) + " Felt Sans is a Modified Version combining these fonts.", 0, 3, 1, 0x409)
    name.setName("This Font Software is licensed under the SIL Open Font License, Version 1.1. "
                 "This license is available with a FAQ at: https://openfontlicense.org", 13, 3, 1, 0x409)
    name.setName("https://openfontlicense.org", 14, 3, 1, 0x409)

    # Room for drips below and tall script letters above, so Windows apps don't cut them off.
    vf["OS/2"].usWinAscent, vf["OS/2"].usWinDescent = 1150, 520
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
