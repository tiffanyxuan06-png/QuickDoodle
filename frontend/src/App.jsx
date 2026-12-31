import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef, useState } from "react";

import { Chick, Hamster, Paws, Rabbit, RabbitPaws } from "./Friends";
import starters from "./starters.json";
import { INK, MARKER, SIZE, countPoints, downloadPng, drawDoodle, reducedMotion, viewFor } from "./strokes";

const NO_LINES = [];

// ------------------------------------------------------------------ drawing

function Pad({ strokes, aiStrokes, locked, onStart, onStroke }) {
  const canvas = useRef(null);
  const live = useRef(null);         // the stroke being drawn now

  function paint(aiPoints) {
    const all = live.current ? [...strokes, live.current.stroke] : strokes;
    drawDoodle(canvas.current.getContext("2d"), all, aiStrokes, aiPoints);
  }

  // An invisible pencil draws the AI's lines point by point, in the order the model made them.
  useGSAP(() => {
    const total = countPoints(aiStrokes);
    if (total === 0 || reducedMotion()) {
      paint();
      return;
    }
    const drawn = { points: 1 };
    paint(1);
    gsap.to(drawn, {
      points: total, duration: gsap.utils.clamp(1.2, 3.4, total * 0.08), delay: 0.3, ease: "sine.inOut",
      onUpdate: () => paint(drawn.points),
    });
  }, { dependencies: [strokes, aiStrokes], revertOnUpdate: true });

  function position(event) {
    const box = canvas.current.getBoundingClientRect();
    const limit = (value) => Math.min(SIZE, Math.max(0, value));
    return [limit(((event.clientX - box.left) / box.width) * SIZE),
      limit(((event.clientY - box.top) / box.height) * SIZE)];
  }

  function start(event) {
    if (locked || live.current || event.button !== 0) return;
    canvas.current.setPointerCapture(event.pointerId);
    const [x, y] = position(event);
    live.current = { id: event.pointerId, stroke: [[x], [y]] };
    onStart();
    paint();
  }

  function move(event) {
    if (live.current?.id !== event.pointerId) return;
    const events = event.nativeEvent.getCoalescedEvents?.() ?? [];
    for (const each of events.length ? events : [event]) {
      const [x, y] = position(each);
      live.current.stroke[0].push(x);
      live.current.stroke[1].push(y);
    }
    paint();
  }

  function stop(event) {
    if (live.current?.id !== event.pointerId) return;
    const { stroke } = live.current;
    live.current = null;
    onStroke(stroke);
  }

  return (
    <canvas ref={canvas} width="1024" height="1024" role="img"
      aria-label="Drawing paper. Draw with a mouse, finger or pen, or borrow a half doodle from the list."
      onPointerDown={start} onPointerMove={move} onPointerUp={stop} onPointerCancel={stop} />
  );
}

function Doodle({ strokes, aiStrokes = NO_LINES }) {
  const view = viewFor([...strokes, ...aiStrokes]);
  const line = (color) => ([xs, ys], i) => (
    <polyline key={color + i} stroke={color} strokeWidth={view.size / 40} pathLength="1" style={{ "--order": i }}
      points={(xs.length > 1 ? xs : [xs[0], xs[0]]).map((x, j) => `${x},${ys[j] ?? ys[0]}`).join(" ")} />
  );
  return (
    <svg className="doodle" viewBox={`${view.left} ${view.top} ${view.size} ${view.size}`} aria-hidden="true">
      {strokes.map(line(INK))}
      <g className="ai-lines">{aiStrokes.map(line(MARKER))}</g>
    </svg>
  );
}

// ------------------------------------------------------------------ results

function sureness(prob) {
  const percent = Math.round(prob * 100);
  if (percent < 1) return "under 1% sure";
  return percent > 99 ? "over 99% sure" : `${percent}% sure`;
}

function Picture({ choice, strokes, selected, onSelect }) {
  return (
    <button type="button" className="picture" aria-pressed={selected} onClick={onSelect}>
      <Doodle strokes={strokes} aiStrokes={choice.ai_strokes} />
      <span className="name">{choice.category}</span>
      <span className="sure">{sureness(choice.prob)}</span>
    </button>
  );
}

// ---------------------------------------------------------------------- page

export default function App({ categories }) {
  const [strokes, setStrokes] = useState([]);
  const [result, setResult] = useState(null);      // what the AI returned
  const [selected, setSelected] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState({ text: "" });
  const [drawing, setDrawing] = useState(false);
  const paper = useRef(null);
  const choice = result?.choices[selected];
  const mood = busy ? "thinking" : message.kind ?? (result ? "happy" : "hello");
  const empty = !strokes.length && !drawing;
  const status = message.text || (empty
    ? "What will you start today?"
    : "Lovely. Stop about halfway, then press the yellow button.");

  function reset(newStrokes) {
    if (busy) return;
    setStrokes(newStrokes);
    setResult(null);
    setMessage({ text: "" });
  }

  function pickStarter(category) {
    reset(starters[category]);
    paper.current.scrollIntoView({ block: "nearest", behavior: reducedMotion() ? "auto" : "smooth" });
  }

  function showError(text) {
    setResult(null);
    setMessage({ text, kind: "oops" });
  }

  async function complete() {
    if (busy) return;
    setBusy(true);
    setMessage({ text: "Imagining three endings…" });
    try {
      const response = await fetch("api/complete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ strokes, seed: crypto.getRandomValues(new Uint32Array(1))[0] }),
      });
      const body = await response.json();
      if (response.ok) {
        setSelected(0);
        setResult(body);
        setMessage(body.unsure
          ? { text: "The AI is unsure what this is, so these are guesses. A few more lines may help.", kind: "unsure" }
          : { text: "Ta-da! Which one do you like?" });
      } else {
        showError(body.error);
      }
    } catch {
      showError("The app is not answering. Check that it is still running, then try again.");
    }
    setBusy(false);
  }

  return (
    <>
      <main>
        <header>
          <h1>Draw half a doodle.</h1>
          <p>The AI will imagine three ways to finish it.</p>
        </header>

        <section className="starters" aria-labelledby="starters-title">
          <h2 id="starters-title">Borrow a beginning</h2>
          <ul>
            {categories.map((category) => (
              <li key={category}>
                <button type="button" disabled={busy} onClick={() => pickStarter(category)}>
                  <Doodle strokes={starters[category]} />
                  {category}
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="easel" aria-label="Your drawing">
          <div className="paper" ref={paper}>
            <Hamster mood={mood} />
            <Rabbit out={Boolean(result) && !busy} />
            <div className="mat" />
            <Paws />
            <RabbitPaws out={Boolean(result) && !busy} />
            <Pad strokes={strokes} aiStrokes={choice?.ai_strokes ?? NO_LINES} locked={busy}
              onStart={() => { setDrawing(true); setResult(null); setMessage({ text: "" }); }}
              onStroke={(stroke) => { setDrawing(false); setStrokes((all) => [...all, stroke]); }} />
            {empty && <span className="hint" aria-hidden="true">draw here</span>}
          </div>
          <div className="tools">
            <button type="button" className="eraser main-action" aria-disabled={busy} onClick={complete}>Complete my doodle</button>
            <button type="button" className="eraser" disabled={busy || !strokes.length} onClick={() => reset(strokes.slice(0, -1))}>Undo</button>
            <button type="button" className="eraser" disabled={busy || !strokes.length} onClick={() => reset([])}>Clear</button>
          </div>
          <p className="status" role="status">{status}</p>
        </section>

        <section className="desk" aria-labelledby="desk-title" aria-busy={busy}>
          <Chick awake={Boolean(result) || busy} />
          <h2 id="desk-title">Three endings</h2>
          <div className="pictures">
            {[0, 1, 2].map((rank) => (result && !busy
              ? <Picture key={`${result.seed}-${rank}`} choice={result.choices[rank]} strokes={strokes}
                  selected={rank === selected} onSelect={() => setSelected(rank)} />
              : <div key={rank} className={busy ? "picture blank busy" : "picture blank"} />))}
          </div>
          {result && (
            <div className="tools">
              <button type="button" className="eraser" aria-disabled={busy} onClick={complete}>Try again</button>
              <button type="button" className="eraser" onClick={() => downloadPng(strokes, choice)}>Save picture</button>
            </div>
          )}
        </section>
      </main>

      <footer>
        <p className="key"><span className="you">your lines</span><span className="ai">AI lines</span></p>
        <p>The percentage is how sure the AI is about what you are drawing. It only knows these nine things, so it can
          be confidently wrong about anything else. Your drawing is sent only to this app and is not saved.</p>
        <p>Trained on Quick, Draw! by Google, CC BY 4.0. The beginnings come from its test drawings,
          which the AI did not see during training.</p>
      </footer>
    </>
  );
}
