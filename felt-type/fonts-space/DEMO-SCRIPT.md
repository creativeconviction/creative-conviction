# Felt Type: demo script (about 6 minutes)

## Before you start
- Server running in one Terminal tab, page open at http://localhost:8000.
- References closed. Part 1 showing the monster sentence.

---

## Opening: why I made this
**Open References and point at the Inspiration images.**

"I've always loved typography where a word looks like what it means, like these: words shaped like their meaning, and a whole song written in the shape of a guitar. A designer makes these by hand, one word at a time. I wanted to see whether a computer could do it for any word you type, live, so that's what Felt Type does. Every word gets a typeface and a movement that match what it means."

**Close References.**

"The page has five parts, and each one tests one idea. The small grey line under each title says which model does which job."

---

## Part 1: Every word finds its typeface
"Type any sentence and every word picks its own font and its own movement."

**How the font is picked:**
"First, a small program typed out all 619 Google Fonts as pictures, one per font. CLIP can only look at pictures, so a font has to become an image before it can be compared. Every picture shows the same two made-up words, Handgloves and Rafgenduks. I used made-up words on purpose, because if I had written a real word like monster, the AI would react to the meaning of monster instead of the shape of the letters.

Then CLIP looked at those pictures. CLIP is an AI from OpenAI that learned from 400 million pictures with their captions. It puts pictures and words into one shared embedding space, which is a kind of map it learned by itself from all those captioned images. Nobody drew this map by hand. Things that go together end up close, so a drippy, messy font lands near the words 'a stinky font'. Each word simply gets the font sitting closest to it. That's why stinky is in something rough and velvet is in something soft."

**Click a word** to show the grid of fonts under it.
"These are the eight fonts closest to the word. The first one is used, and the rest are runners-up."

**How the motion is picked:**
"There are 33 hand-made animations, each tied to a feeling, like tremble for cold or sink for heavy. In this first part, the page looks each word up in a word list sorted by feeling. If a word isn't on the list, it doesn't move. In the next parts a reasoning model chooses the motion instead, so any word works."

**My word model (Quadrillion):**
"Under the sentence there's a row of Senses buttons. That row is driven by a model I trained myself. It's a small open language model, Qwen2.5 with 1.5 billion parameters, that I fine-tuned on Quadrillion. For every word it gives eight scores: how pleasant it is, how energetic, how powerful, and how strongly it brings up sight, sound, touch, smell and taste. It learned from published studies where people rated thousands of words."

**Click Smell.**
"Now only the words my model says carry smell stay bright, and little wisps rise off them. Everything else fades."

**Click Sound, then Touch.**
"Sound gives words ripples, and touch gives them a dotted texture. Taste makes drops fall from them. Click Off to go back."

**Double-click stinky.**
"And this is what my model scored stinky, all eight scores from 0 to 100." (Read out whichever scores stand out, such as smell or pleasantness.)

---

## Part 2: Meanings change in the context of a sentence
"Part 1 reads every word on its own, and that breaks when a word has two meanings. 'The coffee is cold' and 'she was cold to me' use the same word, but they don't mean the same thing."

**Press Read them.**
"Here a reasoning model, Claude, reads the whole sentence first and decides what each word means there. That meaning picks the font and the motion, so one cold shivers and the other turns away. The numbers under each word come from my word model, and they change between the two sentences, because it reads the sentence too."

**Double-click each cold** to compare their scores.

**How do you visualize sarcasm?**
"The hardest case is when a word says the opposite of what it means."
**Pick an ironic example from the Try menu, like the printer one.**
"When Claude decides a word is ironic, the word goes into quote marks, and the polite version cracks open to show what's really meant underneath. I also trained a small irony model on Quadrillion, but it's still weak, so for now Claude does that job."

---

## Part 3: Words that fight
"Here you pick two words that pull against each other, like deafening silence. Each keeps its own font and movement, so you can see the clash. Type any two words."

---

## Part 4: A map of 619 fonts
"This is the whole map. Every dot is a font. The directions come from feelings people rated fonts on, like calm, playful and vintage, so fonts that feel alike end up near each other. Click any font to copy it and use it."

---

## Part 5: Does the model see fonts the way people do?
"This is the part that checks whether any of it is right. Google Fonts asked people to rate their fonts on 20 feelings. For each feeling, I ranked the fonts by the AI's score and compared that ranking to people's. A score of 1 means the AI puts the fonts in exactly the same order as people, and 0 means its order is no better than chance."

**Point at the purple and green dots.**
"Purple is untrained CLIP, used exactly as it comes. It scores 0.16 on average, barely better than chance. Green is CLIP with a small layer I trained on people's ratings and then tested on fonts it had never seen. It scores 0.56. So the raw AI sees a little, and it gets much closer to people once it learns from them.

To be honest about it, the fonts in parts 1 to 3 still come from untrained CLIP. Using the trained version there is the next step."

---

## Closing: References, Research
**Open References and scroll to Research.**

"This is how it all fits together. There are three pieces. The font map is CLIP. The motion comes from a hand-built library of animations. And the word model is the one I trained on Quadrillion."

**Point at the chart under the question.**
"I also tested whether reading the whole sentence helps my word model. People compared two sentences with the same word and said which felt more like sight, sound, touch, smell or taste. A model that sees only the word can't tell the sentences apart, so it's stuck at 50 percent. Reading the sentence, my model agreed with people 63 to 70 percent of the time."

**Scroll to Where the data comes from.**
"Everything is trained on published studies where real people rated words, and the sources are listed here."

"So in one line: I fine-tuned a language model to estimate what a word evokes, tested whether reading the sentence helped it agree with human sensory judgments, and used those predictions as inputs to a typography tool. You can type anything into it."

---

## If someone asks
- **Is it pre-made?** No. It runs live on my laptop, so type anything.
- **What is CLIP?** An AI from OpenAI that learned from 400 million captioned pictures, so it can compare pictures and words on one map.
- **What's the map called?** A shared embedding space. CLIP turns every picture and word into a list of numbers (an embedding), and similar things end up close together. It learned this from the captioned images, not from anyone mapping words by hand.
- **How is "closest" measured?** Every picture and word becomes an arrow. Arrows pointing the same way are close. The number for that is called cosine similarity, and there's a diagram in References.
- **Who tagged the motion word list?** It's a word list I put together while building Felt Type, not a study. That's why the live parts let Claude choose instead.
- **Does your Quadrillion model pick the font?** No. It scores what a word makes you feel and sense. On the page it draws the sense marks, shows the numbers, and picks a word's meaning if Claude isn't available.
- **Why is the irony model weak?** There isn't much good training data for sarcasm, and it's genuinely hard. A reasoning model does better for now.
- **What does 0.56 mean? Is it 56%?** No, it's a rank correlation, not a percentage. It means the AI ranks fonts in a fairly similar order to people: zero would be random and one would be identical. Roughly, that's agreeing with people on about 7 out of 10 pairs of fonts, compared with about 5½ out of 10 for untrained CLIP.
