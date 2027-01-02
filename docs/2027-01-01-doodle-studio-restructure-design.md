# Doodle Studio – restructure design (2027-01-01)

Follows `2026-12-31-doodle-studio-design.md`. Same backend and features; new flow and layout for kids.

## Why
The current studio works but feels wrong as a whole (Q1). The flow gets fixed first, then the look. It is for **kids aged 6–10** (Q2, Q14) and is demoed on a **laptop** (Q5). About 2–3 days of build (Q6).

## Keep
- Cream / butter / coral colours, Fredoka + Nunito, the hamster, rabbit and chick (Q4).
- All features: finishing a half doodle (LSTM, 3 endings), photo to doodle plus styles, a typed idea (Gemini plus our model), colouring in, and live guess.
- Backend routes stay as they are. The Gemini key stays in the server `.env` only.

## Scenes

### 1. Start page (Q3, Q15)
- Shows only the title, the hamster and one big **Start** button.
- Tapping Start makes Quick, Draw! doodles burst out of the button and draw themselves in colour.
- Transition (Q8): the doodles swirl, the camera zooms into the paper, and the paper opens to the hub. About 1.5 s, skippable by tap or key.

### 2. Home hub: meadow (Q7, Q16, Q17, Q28)
- A meadow scene with sky and grass hills. Three mascots stand on it, each holding a big card:
  - hamster: **Finish my half**
  - rabbit: **Photo to doodle**
  - chick: **Type an idea**
- A **fridge** shows the last 12 saved drawings, held by magnets. Tap one to see it big or remove it. Saved in `localStorage`, so it stays in this browser only.
- A small **For grown-ups** button in a corner opens About & privacy, the AI percentages and notes on how the models work.
- Going in: the tapped card zooms up into the notebook. Going home: the notebook shrinks back into the card (Q22).

### 3. Mode scene layout, shared by all three modes (Q18, Q20–Q23)
```
[🏠]                                      [🔊]
 ░ faded meadow ░                 ┌──────────┐
  ┌○○○○○○○○○○○○○○○○○○○○○┐          │ ● ● ● ●  │  colour grid
  │                     │          │ ● ● ● ●  │  (always on)
  │   spiral notebook   │  mascot  │ ─ ─ ─    │  thickness
  │   page (2/3 width)  │  peeks   │ ↶  ⌫  🗑 │  undo/eraser/clear
  │                     │  + bubble│ [ BIG GO ]│  mode action
  └─────────────────────┘          └──────────┘
```
- The notebook page has spiral rings and sits on the left 2/3. It is the drawing or photo surface.
- There is **one** right-hand panel. The colour grid is always visible; it sets the AI pen colour while the AI draws and the crayon colour while colouring. The panel also holds line thickness, undo / eraser / clear and the mode's big button.
- After the AI finishes, the **panel flips** to show results (polaroids or style cards) with a "back to tools" tab. Nothing covers the notebook (Q21).
- The Home button (house) sits top left and Mute top right. There are no mode tabs (Q22).
- Big icon plus 1–2 words on every button, at least 56 px. The mascot explains what to do (Q9).
- The mascot greets you with one short line on entering its scene (Q29).

### 4. Finish my half: hamster (Q19, Q24)
- Panel contents: colours and thickness, undo, clear, **Need an idea?** (the 9 half-doodle starters) and a big **Finish it!** button.
- The live guess appears in the hamster's bubble: "Is it a cat? ⭐⭐".
- Confidence shows as 1–3 stars, with the % small (Q10).
- Results: the panel flips to 3 polaroids, and tapping one shows it big on the notebook. Below them: **Colour it in**, **Try again**, **Save**.

### 5. Photo to doodle: rabbit (Q25)
- Three numbered stickers run along the top of the notebook.
- **Step 1:** the notebook page is the photo drop zone, with a big **Choose a photo** button.
- **Step 2:** the photo shows on the page. The panel has a simple ↔ detailed slider (turtle / rabbit icons) and **Make a doodle!**.
- **Step 3:** the panel flips to style polaroids. Choosing one shows the before/after slider on the page.
- The anime style sends the photo to Gemini, so **"Ask a grown-up first"** appears before it is sent (Q13).

### 6. Type an idea: chick (Q12, Q26)
- The panel shows 6 big picture idea cards: rocket, robot, cake, cat in a hat, fish, flower.
- Below them: a **Type my own** box and **Draw it!**.
- Cards that match our 9 categories carry an "offline" badge and work without a key.
- Result: the panel flips to show the Gemini picture and our model's picture.
- Unsafe words are blocked before anything reaches Gemini (Q13).

## Across every scene
- **Save** sticks the drawing on the hub fridge with a sticker-stamp "ta-da". A small download icon next to it gives grown-ups a PNG (Q27).
- Sound: soft effects for tap, pop, ta-da and the swirl, with a mute switch that is remembered (Q11).
- Reduced motion: the burst becomes a fade and the zooms become cross-fades.

## Builder's calls
- Sounds are synthesised with the Web Audio API, so no audio files or licences are needed.
- The unsafe-word list is a small server-side list checked in `/api/prompt` and `/api/style`.
- "Try again" reruns Finish with a new seed.
- The meadow is inline SVG in the existing hand-drawn stroke style. No new image assets.
- Scenes are React state: `start | hub | finish | photo | idea`. No router, so no new dependency.
- Tablet and phone get a stacked fallback (notebook above the panel) but are not tuned.

## Not in scope
- User accounts, cloud gallery, sharing, or new AI models.
- Updating the report and slides, which is a later task (Q11 earlier).
