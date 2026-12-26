# Felt Sans

A free font that knows how words feel.

![Felt Sans preview](preview.png)
Type a feeling and its letters change: *cold* shivers,
*heavy* sags, *vanish* disappears, and *oh great* rolls its eyes.

- `index.html`: a page to try it and download it. It's fully static (no server, no keys), so it can
  go on GitHub Pages or any host.
- `fonts/FeltSans.ttf`: install this to use the font in apps.
- `fonts/FeltSans.woff2`: for websites.
- `model_words.py`: has the word model score 100,000 words and picks which get a style.
- `build.py`: rebuilds the font from Archivo and `feelings.json` (`pip install fonttools brotli`).

## How it works
Felt Sans is an ordinary font file. Plain words are Archivo; each feeling's letters come from its own
open-licensed typeface (in `sources/`): Playball for lift, Rubik Wet Paint for sag, Bungee for shout,
Rubik Glitch for crack, Mansalva for shiver, Poiret One for hush and vanish, Racing Sans One for dash,
Sniglet for wobble and Caveat for the eye-roll. It uses two standard OpenType features:

1. **Contextual alternates (`calt`).** The font holds about 4,100 hand-picked feeling words from Felt Type, 1,300 more chosen by the
   Felt Type word model (`model_words.py`), their
   common endings, and a set of phrases. When a listed word appears with no letter touching it, the
   font swaps in that word's styled letters. Phrases are checked first, so context can change a
   word: "cold" shivers, "cold shoulder" turns aloof.
2. **A motion axis (`MOVE`, 0–100).** Every styled letter has two poses. Animating the axis with CSS
   makes the words move; apps that can't animate show the first pose.

## Limits
- A font can't read. It only knows the words and phrases written into it.
- Some apps turn contextual alternates off, and some split text into separate runs; the styles
  won't appear there.
- Motion needs a web page (CSS animation of `font-variation-settings`).

## License
Built from Archivo and nine other fonts, each by its authors under the SIL Open Font License 1.1
(all copyright lines are in `OFL.txt`). Felt Sans is released under the same license.
