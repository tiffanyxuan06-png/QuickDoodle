# Doodle Studio: design (approved 2026-12-31)

## Why
The lecturer asked for the Doodle Completer to grow into a real product: upload a photo and turn it
into a doodle, type a prompt and watch a doodle draw itself in colour lines, and restyle photos in
different art styles. The half-drawing completer stays as the first mode. Demo: next week, on the
student's laptop, with internet.

## Decisions (all confirmed by the user)
1. Audience: everyone, playful but not babyish.
2. Online AI: Google Gemini (one key for text and images).
3. Key in a server-side `.env` (`GEMINI_API_KEY`), never in the page or the submitted zip; `.env.example` shows where.
4. Offline: "Finish my half" and "Photo to doodle" work without internet; prompt and art styles show a friendly message.
5. Start page: one screen. Title, one line, Start button, three small cards. Not a marketing page.
6. Start page on every fresh visit; the studio has its own address `/studio`; logo links back.
7. Footer says honestly that prompts and art-style photos go to Google and nothing is stored.
8. Art styles: pencil, watercolour, anime, pop art, crayon, pixel art.
9. User lines stay charcoal; AI lines draw in rainbow by default, with a toggle back to ink.
10. Report and slides are updated after the app works (separate step).
11. Prompt mode: if the prompt names one of the 9 categories, our LSTM also draws one (best of 3,
    scribbles that hit the 100-point cap are dropped), labelled "drawn by our model".

## Approaches considered
- A. One image AI for everything: simplest, but returns pictures, not strokes, so no real line-by-line
  drawing, and the trained model is unused.
- B. Hybrid (chosen): local XDoG line filter -> strokes for photos; Gemini text model writes strokes
  for prompts; Gemini image model for art styles; our LSTM where it can help.
- C. Fully local: no key, but only ~4 painting styles and prompts limited to 9 categories.

## Design
- Look: unchanged design language (cream paper, butter/coral eraser buttons, Fredoka + Nunito,
  hamster, rabbit, chick). UI/UX Pro Max rules applied: SVG icons, visible focus, 44px targets,
  reduced motion respected, single-pointer alternative for the before/after slider.
- Start page: Start button squishes, real Quick, Draw! starter doodles burst out and draw themselves
  in colour (GSAP), then the page cross-fades into the studio. Reduced motion: no burst, instant switch.
- Studio: mode tabs (Finish my half / Photo to doodle / Prompt to doodle) above the shared paper.
  - Finish my half: exactly as before.
  - Photo: upload (button + drag and drop), detail slider, "Turn into doodle" (local), then
    "Finish it" (existing completer) and an art-style grid with a before/after comparison.
  - Prompt: text box + idea chips, "Draw it"; AI version and, for the 9 categories, our model's version.
- Backend (Flask, no new dependencies; Gemini over REST with `requests`):
  - `POST /api/photo` image -> strokes (XDoG, thinning, chain tracing, RDP).
  - `POST /api/prompt` text -> AI strokes (+ LSTM strokes when a category is named).
  - `POST /api/style` image + style -> PNG data URL.
- Gemini model names are set in `.env` (`GEMINI_TEXT_MODEL`, `GEMINI_IMAGE_MODEL`) because Google
  renames them often; defaults are `gemini-flash-latest` and `gemini-2.5-flash-image`.
