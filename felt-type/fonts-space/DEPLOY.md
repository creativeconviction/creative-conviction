# Putting Felt Type online

Felt Type needs a small server, because the page asks Claude and the word model on Quadrillion
to read each sentence. The server holds the keys; visitors' browsers only ever talk to the server.

## 1. Before you start
- **Make a new Quadrillion key** (app.quadrillion.ai) and delete the old one. Use the new one only on the host.
- **Make a Claude API key** in the Claude Console (platform.claude.com). `ant auth login` only works on
  your own laptop, so the website needs a key of its own.
- **Set spending limits** in the Claude Console and in Quadrillion, so a bad day can't cost much.

## 2. Deploy on Render (free plan)
1. Sign in at render.com with GitHub and give it access to the `felt-types` repository.
2. New → Blueprint → pick the repository. Render reads `render.yaml` and creates the `felt-type` service.
3. When it asks, paste `QUADRILLION_KEY` and `ANTHROPIC_API_KEY`. They are stored as secrets on Render,
   never in the code or on GitHub.
4. Deploy. Your site will be at `https://felt-type.onrender.com` (or similar): Felt Sans, the free
   font, on the front page, and Felt Type at `/type`. Felt Sans works even if the keys are missing.
5. Optional: Settings → Custom Domains to use your own address, such as `felt.yoursite.com`.

The free plan sleeps after about 15 minutes without visitors; the next visit takes a little under a
minute to wake it. The cheapest paid plan keeps it awake.

## 3. What keeps it safe
- Keys live only in the host's environment variables. They are never sent to the page, and nothing
  in this repository contains a real key.
- Each visitor gets 30 full readings an hour, and the whole site gets 500 a day (`READS_PER_HOUR`,
  `READS_PER_DAY`). Change them in Render's Environment settings.
- Sentences are limited to 200 characters. Requests over 2 KB are refused.
- The server only serves the page and its data files, nothing else from the folder.
- Visitors see plain error messages, never details from Claude or Quadrillion.
- The page may only run its own script and only talk to its own server (a Content-Security-Policy),
  and other sites can't put it in a frame.
- Nothing anyone types is saved or logged. The limits keep only counts in memory.

## 4. Updating the site
Push to the branch Render is watching and it redeploys by itself.
