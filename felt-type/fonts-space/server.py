"""Felt Type server.

Serves the Felt Type page and answers POST /api/read for the live "Write it" panel:
  - the fine-tuned word model on Quadrillion scores every word (valence, arousal, dominance, 5 senses)
  - Claude reads the sentence and names what each word means *here* ("cold" -> "aloof")
The page then styles each word as its meaning: the meaning word picks the typeface and the motion.

Keys stay on the server (environment variables), never in the page:
  QUADRILLION_KEY   - the model's API key from app.quadrillion.ai
  ANTHROPIC_API_KEY - for the meaning step (or sign in with `ant auth login`)

Run:  python3 server.py      then open http://localhost:8000
Nothing people type is stored or logged.

Public hosting (see DEPLOY.md): set HOST=0.0.0.0. Each visitor gets READS_PER_HOUR full reads
(default 30), and the whole site gets READS_PER_DAY (default 500), so nobody can run up the bill.
"""
import base64
import gzip
import hashlib
import threading
import time
from collections import deque
import json
import os
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get("HOST", "0.0.0.0" if os.environ.get("RENDER") else "127.0.0.1")
READS_PER_HOUR = int(os.environ.get("READS_PER_HOUR", "30"))     # per visitor, sentences Claude reads
SCORES_PER_HOUR = int(os.environ.get("SCORES_PER_HOUR", "120"))  # per visitor, word-model scores only
READS_PER_DAY = int(os.environ.get("READS_PER_DAY", "500"))      # whole site
USE_IRONY_MODEL = os.environ.get("IRONY_MODEL") == "1"           # experimental; the page doesn't show it
QUAD_URL = "https://app.quadrillion.ai/v1/models/rayouf/qwen-word-affect-senses/predict"
IRONY_URL = "https://app.quadrillion.ai/v1/models/rayouf/word-feel-irony/predict"  # experimental
QUAD_KEY = os.environ.get("QUADRILLION_KEY", "")
MOCK = os.environ.get("MOCK") == "1"  # offline rehearsal: fake scores and meanings
MODEL = "claude-opus-5-5"
MAX_CHARS = 200
# The only files the server sends. "/" is Felt Sans (the font people can download, no AI needed);
# "/type" is Felt Type, the research behind it.
SERVED = {"/": "../felt-sans/index.html", "/fonts/FeltSans.woff2": "../felt-sans/fonts/FeltSans.woff2",
          "/fonts/FeltSans.ttf": "../felt-sans/fonts/FeltSans.ttf", "/preview.png": "../felt-sans/preview.png",
          "/type": "page.html", "/page.html": "page.html",
          "/fonts.json": "fonts.json", "/match.json": "match.json", "/senses.json": "senses.json",
          "/eval.json": "eval.json"}
CTYPES = {"html": "text/html; charset=utf-8", "json": "application/json", "woff2": "font/woff2",
          "ttf": "font/ttf", "png": "image/png"}

try:
    import anthropic
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
            or (Path.home() / ".config" / "anthropic").exists()):
        raise RuntimeError("no Anthropic key (set ANTHROPIC_API_KEY or run `ant auth login`)")
    CLAUDE = anthropic.Anthropic()
except Exception as e:  # missing package or credentials: the page still works, without meanings
    print("meaning step off:", e, file=sys.stderr)
    CLAUDE = None

WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")

# ---------------------------------------------------------------- Quadrillion
def quad_scores(text):
    if MOCK:
        import random
        out = []
        for m in WORD.finditer(text):
            r = random.Random(m.group().lower() + text)
            out.append({"word": m.group(), "start": m.start(), "end": m.end(),
                        "scores": {k: round(r.random(), 3) for k in
                                   ["valence", "arousal", "dominance", "visual", "auditory", "haptic", "olfactory", "gustatory"]}})
        return out
    if not QUAD_KEY:
        raise RuntimeError("QUADRILLION_KEY is not set")
    req = urllib.request.Request(QUAD_URL, data=json.dumps({"text": text}).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {QUAD_KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    if isinstance(data, dict):  # tolerate {"words": [...]} or {"predictions": [...]}
        data = data.get("words") or data.get("predictions") or data.get("output") or []
    return data

# ---------------------------------------------------------------- irony (experimental, still weak)
def _num(d, *keys):
    for k in keys:
        if isinstance(d.get(k), (int, float)):
            return float(d[k])
    return None

def irony(text):
    """Sentence-level irony estimate from the separate experimental model. Returns None if unavailable."""
    if MOCK:
        return {"probability": 0.5, "type": "mock", "cues": []}
    req = urllib.request.Request(IRONY_URL, data=json.dumps({"text": text}).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {QUAD_KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    ir = data.get("irony") if isinstance(data, dict) else None
    if not isinstance(ir, dict):
        return None
    p = _num(ir, "probability", "prob", "p_ironic", "score", "ironic")
    t = ir.get("type") or ir.get("label") or ir.get("irony_type") or ""
    raw = ir.get("cues") or ir.get("contrast_cues") or ir.get("contrast") or ir.get("cue_words") or []
    cues = []
    for c in raw if isinstance(raw, list) else []:
        if isinstance(c, str):
            cues.append(c)
        elif isinstance(c, dict):
            cues.append(str(c.get("word") or c.get("text") or ""))
    return {"probability": p, "type": str(t)[:40], "cues": [c for c in cues if c][:6]}

# ---------------------------------------------------------------- Claude: meaning in context
# Felt Type's motions (fixed animations); Claude chooses one per word, live. "feeling/variant".
MOTIONS = {"fall": ["tumble", "drop", "crumble", "hang"], "rise": ["ascend", "float", "lift off"], "sink": ["sag", "slump", "drown"], "grow": ["swell", "crescendo", "burst"], "shrink": ["diminish", "recede", "pinch", "distance"], "squeeze": ["squeeze", "crush", "crowd"], "open": ["unfold", "part"], "long": ["slow down", "drawn out"], "heavy": ["thud", "settle"], "fade": ["dissolve", "ghost", "erode"], "empty": ["drain", "hollowed"], "light": ["radiate", "glow"], "dark": ["lights out", "deep shadow"], "break": ["scatter", "shatter", "burst"], "tremble": ["tremble", "shiver", "quake"], "harsh": ["snap", "spiked"], "pulse": ["breathe", "heartbeat"], "flow": ["wave", "ripple", "drift"], "rain": ["drip", "drizzle"], "flicker": ["flicker", "gutter"], "echo": ["sonar", "stutter", "trail"], "back": ["turn around", "upside down", "each letter"], "twist": ["twist", "spiral"], "against": ["gusts", "push"], "split": ["crack", "torn"], "alone": ["wander off", "distant"], "pull": ["magnet", "converge"], "soft": ["plush", "fluffy"], "bounce": ["hop", "jiggle", "giggle"], "gross": ["fumes", "melt", "rot"], "irk": ["buzz", "prickle"], "speed": ["dash", "zoom"], "spin": ["globe", "orbit"]}
MOTION_IDS = ["none"] + [f"{k}/{v}" for k, vs in MOTIONS.items() for v in vs]

SYSTEM = """You read one short sentence and say what each content word means in THIS sentence, how it should move, and whether the sentence is ironic.
For every word that carries meaning (skip articles, pronouns, prepositions, auxiliaries and other function words), give:
- meaning: ONE common, concrete or vivid English word, lower case, for this word's sense here. Prefer a different word from the original when the sense is figurative or ambiguous (cold to a person -> "aloof"; cold coffee -> "chilly"; a heavy heart -> "sorrowful"; a sharp mind -> "brilliant"). If the word is used ironically or sarcastically, give what the speaker really means ("Wonderful, the printer jammed" -> wonderful means "awful").
- gloss: 1 to 3 plain lower-case words naming the sense.
- motion: the animation that best fits the meaning here, as "feeling/variant" from the list below, or "none" if nothing fits. Each feeling names what the letters do: fall, rise, sink, grow, shrink, squeeze, open, long (stretch out), heavy, fade, empty, light (glow), dark, break, tremble, harsh, pulse, flow, rain, flicker, echo, back (reversed), twist, against (pushed by wind), split, alone (drift apart), pull (attract), soft, bounce, gross, irk (irritating buzz), speed, spin.
- ironic: true only if this word is used to mean its opposite (sarcasm, verbal irony).
- literal_motion: for ironic words only, the motion of what the word SAYS on the surface (wonderful -> "bounce/giggle"); "none" for every other word.
Copy each word exactly as written, in order.
Then judge the whole sentence: ironic (true/false) and why, in one short plain sentence.
Motions:
""" + ", ".join(MOTION_IDS)

SCHEMA = {
    "type": "object",
    "properties": {
        "words": {"type": "array", "items": {
            "type": "object",
            "properties": {"word": {"type": "string"}, "meaning": {"type": "string"}, "gloss": {"type": "string"},
                           "motion": {"type": "string", "enum": MOTION_IDS}, "ironic": {"type": "boolean"},
                           "literal_motion": {"type": "string", "enum": MOTION_IDS}},
            "required": ["word", "meaning", "gloss", "motion", "ironic", "literal_motion"], "additionalProperties": False}},
        "irony": {"type": "object", "properties": {"ironic": {"type": "boolean"}, "why": {"type": "string"}},
                  "required": ["ironic", "why"], "additionalProperties": False},
    },
    "required": ["words", "irony"], "additionalProperties": False,
}

MOCK_MEANINGS = {"cold": "chilly", "sharp": "razor", "heavy": "weighty"}

def meanings(text):
    if MOCK:
        lower = text.lower()
        out = []
        for m in WORD.finditer(text):
            w = m.group().lower()
            if w == "cold" and (" to " in lower or "she" in lower or "he " in lower):
                out.append({"word": m.group(), "meaning": "aloof", "gloss": "unfriendly", "motion": "alone/distant", "ironic": False})
            elif w in ("wonderful", "great", "perfect", "lovely") and len(lower.split()) > 2:
                out.append({"word": m.group(), "meaning": "awful", "gloss": "ironic", "motion": "sink/slump", "ironic": True, "literal_motion": "bounce/giggle"})
            elif w in MOCK_MEANINGS:
                out.append({"word": m.group(), "meaning": MOCK_MEANINGS[w], "gloss": "literal", "motion": "tremble/shiver", "ironic": False})
        return {"words": out, "irony": {"ironic": any(o.get("ironic") for o in out), "why": "mock answer for rehearsal"}}
    if CLAUDE is None:
        return {}
    kwargs = dict(
        model=MODEL, max_tokens=4000, system=SYSTEM,
        messages=[{"role": "user", "content": text}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
    )
    try:  # with server-side refusal fallback
        resp = CLAUDE.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    except anthropic.BadRequestError:
        resp = CLAUDE.messages.create(**kwargs)
    if resp.stop_reason == "refusal":
        return {}
    txt = next((b.text for b in resp.content if b.type == "text"), "")
    return json.loads(txt) if txt else {}

# ---------------------------------------------------------------- backup: the word model picks the sense
# When Claude is unavailable, ambiguous demo words choose between two senses by feeling alone:
# the sense whose own valence/arousal/dominance (scored by the same model) sits closest to the word's
# scores in this sentence wins. Checked on the demo sentences: right for cold, sharp, heavy.
SENSES = {
    "cold": [("chilly", "temperature", "chilly"), ("aloof", "unfriendly", "unfriendly")],
    "sharp": [("razor", "cutting edge", "razor"), ("brilliant", "clever", "brilliant")],
    "heavy": [("downpour", "lots of water", "downpour"), ("sorrowful", "sad", "sorrowful")],
}
VAD = ("valence", "arousal", "dominance")
_probe = {}

def probe(word):
    if word not in _probe:
        r = quad_scores(word)
        _probe[word] = r[0]["scores"] if r else None
    return _probe[word]

def pick_sense(word, scores):
    best = None
    for meaning, gloss, p in SENSES[word]:
        ps = probe(p)
        if not ps:
            return None
        d = sum((scores.get(k, 0) - ps.get(k, 0)) ** 2 for k in VAD)
        if best is None or d < best[0]:
            best = (d, meaning, gloss)
    return best and {"meaning": best[1], "gloss": best[2]}

def read(text, full=True):
    with ThreadPoolExecutor(3) as pool:
        fq = pool.submit(quad_scores, text)
        fm = pool.submit(meanings, text) if full else None  # scores only: no Claude, no irony
        fi = pool.submit(irony, text) if full and USE_IRONY_MODEL else None
        out, errors = [], {}
        try:
            scores = fq.result()
        except urllib.error.HTTPError as e:
            scores, errors["scores"] = [], f"Quadrillion said {e.code}" + (" (check the key)" if e.code in (401, 403) else "")
        except Exception as e:
            scores, errors["scores"] = [], f"Quadrillion: {e}"
        try:
            cl = (fm.result() if fm else None) or {}
        except Exception as e:
            cl, errors["meaning"] = {}, f"Claude: {getattr(e, 'message', e)}"
        means = cl.get("words", [])
        try:
            ir = fi.result() if fi else None
        except Exception:
            ir = None  # not published yet, or no access: the page just leaves it out
    # line everything up on the sentence's own words
    byword = {}
    for s in scores or []:
        if isinstance(s, dict) and s.get("word"):
            byword.setdefault(s["word"].lower().strip("'’"), []).append(s.get("scores") or {})
    mean = {}
    for m in means:
        mean.setdefault(m.get("word", "").lower(), []).append(m)
    for m in WORD.finditer(text):
        w = m.group()
        k = w.lower()
        item = {"word": w, "start": m.start(), "end": m.end()}
        if byword.get(k):
            item["scores"] = byword[k].pop(0)
        if mean.get(k):
            mm = mean[k].pop(0)
            item["meaning"] = re.sub(r"[^a-z’'-]", "", mm.get("meaning", "").lower())[:30]
            item["gloss"] = mm.get("gloss", "")[:40]
            item["by"] = "claude"
            if mm.get("motion") in MOTION_IDS:
                item["motion"] = mm["motion"]  # "none" too: Claude chose no motion
            if mm.get("ironic"):
                item["ironic"] = True
                if mm.get("literal_motion") in MOTION_IDS:
                    item["literal_motion"] = mm["literal_motion"]
        elif k in SENSES and item.get("scores") and not MOCK:
            try:
                ps = pick_sense(k, item["scores"])
            except Exception:
                ps = None
            if ps:
                item.update(ps, by="scores")
        out.append(item)
    return {"words": out, "errors": errors, "irony": ir, "claude_irony": cl.get("irony")}

# ---------------------------------------------------------------- HTTP
# ---------------------------------------------------------------- limits
# Counts only, in memory: no sentence and no address is written anywhere.
_lock = threading.Lock()
_hits = {}            # (visitor, kind) -> recent request times
_day = [0.0, 0]       # [day start, full reads today]

def allowed(visitor, full):
    now = time.time()
    with _lock:
        if len(_hits) > 20000:
            _hits.clear()
        q = _hits.setdefault((visitor, full), deque())
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= (READS_PER_HOUR if full else SCORES_PER_HOUR):
            return "You've read a lot of sentences in the last hour. Try again in a little while."
        if full:
            if now - _day[0] > 86400:
                _day[0], _day[1] = now, 0
            if _day[1] >= READS_PER_DAY:
                return "Felt Type has read all the sentences it can for today. Come back tomorrow."
            _day[1] += 1
        q.append(now)
    return None

_cache = {}  # served file -> (bytes, gzipped bytes)
def load(name):
    if name not in _cache:
        raw = (HERE / name).read_bytes()
        _cache[name] = (raw, gzip.compress(raw, 6))
    return _cache[name]

def csp(name="page.html"):
    # Only the page's own script may run (pinned by its hash), it may only talk to this server,
    # and other sites can't frame it. Styles and fonts may also come from Google Fonts.
    page = (HERE / name).read_text()
    script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return "; ".join([
        "default-src 'none'",
        f"script-src 'sha256-{digest}'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "connect-src 'self'",
        "img-src 'self' data:",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ])
CSP = {n: csp(n) for n in set(SERVED.values()) if n.endswith(".html")}
PUBLIC = HOST != "127.0.0.1"
PUBLIC_ERRORS = {"scores": "The word model isn't answering right now, so the numbers are missing.",
                 "meaning": "The meaning reader isn't answering right now. Try again in a moment."}

class Handler(SimpleHTTPRequestHandler):
    timeout = 20  # drop connections that stall

    def log_message(self, *a):  # no request logging: sentences never touch disk or console
        pass

    def end_headers(self):
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if PUBLIC:
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        name = SERVED.get(path)
        if not name or not (HERE / name).is_file():
            return self.send_error(404)
        # online: files are read once and sent compressed; on your laptop: read fresh, so a pulled
        # change shows on refresh
        raw, packed = load(name) if PUBLIC and not MOCK else ((HERE / name).read_bytes(), None)
        zipped = packed is not None and "gzip" in (self.headers.get("Accept-Encoding") or "")
        body = packed if zipped else raw
        ctype = CTYPES[name.rsplit(".", 1)[1]]
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-cache" if name.endswith(".html") else "public, max-age=86400")
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        if name.endswith(".html"):
            self.send_header("Content-Security-Policy", CSP[name] if PUBLIC else csp(name))
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def visitor(self):
        # Behind a host's proxy, the address it saw is the visitor; the first X-Forwarded-For entry
        # can be made up by the visitor, so it is never trusted. Run locally, it's the socket's.
        if HOST == "127.0.0.1":
            return self.client_address[0]
        cf = self.headers.get("CF-Connecting-IP")
        xff = [p.strip() for p in (self.headers.get("X-Forwarded-For") or "").split(",") if p.strip()]
        return cf or (xff[-1] if xff else self.client_address[0])

    def do_POST(self):
        if self.path != "/api/read":
            return self.send_error(404)
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2000:
            return self.send_error(413)
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
            text = str(req.get("text", "")).strip()[:MAX_CHARS]
            full = req.get("only") != "scores"
        except Exception:
            return self.send_error(400)
        status, res = 200, {"words": [], "errors": {}}
        if text:
            visitor = self.visitor()
            limit = None if MOCK else allowed(visitor, full)
            if limit:
                status, res = 429, {"words": [], "errors": {"limit": limit}}
            else:
                res = read(text, full)
                if PUBLIC:  # visitors see a plain message, never error details from the services
                    res["errors"] = {k: PUBLIC_ERRORS.get(k, "Something went wrong.") for k in res.get("errors", {})}
        body = json.dumps(res).encode()
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    print(f"Felt Type live: http://localhost:{PORT}" + ("   (MOCK mode)" if MOCK else ""))
    if not MOCK:
        print("  scores :", "ready" if QUAD_KEY else "QUADRILLION_KEY not set")
        print("  meaning:", "ready" if CLAUDE else "off")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
