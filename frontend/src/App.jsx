import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useEffect, useRef, useState } from "react";

import { CRAYONS, MORE_CRAYONS, MORE_PENS, fill } from "./colouring";
import Doodle from "./Doodle";
import { Hamster, Paws, Rabbit, RabbitPaws } from "./Friends";
import {
  BorrowIcon, ClearIcon, CrayonIcon, EraserIcon, FillIcon, IdeaIcon, PaletteIcon, PencilIcon, PhotoIcon, UndoIcon, UploadIcon,
} from "./Icons";
import Start from "./Start";
import starters from "./starters.json";
import { HIDE_IDEA, SIZE, countPoints, downloadPng, drawDoodle, reducedMotion } from "./strokes";

const NO_LINES = [];
const OFFLINE = "The app is not answering. Check that it is still running, then try again.";
const TOO_LARGE = "This is too large. Try a smaller photo, or clear the page and draw something simpler.";
const MODES = [
  { id: "finish", label: "Finish my half", icon: PencilIcon,
    title: "Draw half a doodle.", intro: "Stop about halfway. Our own AI imagines three ways to finish it." },
  { id: "photo", label: "Photo to doodle", icon: PhotoIcon,
    title: "Turn a photo into a doodle.", intro: "Three small steps. Your photo is sent to our server to make the picture. We do not save it." },
  { id: "prompt", label: "Type an idea", icon: IdeaIcon,
    title: "Type an idea.", intro: "Google’s Gemini draws it. If it is one of our nine things, our own model draws one too." },
].filter(({ id }) => !(HIDE_IDEA && id === "prompt"));
const STYLES = ["ai sketch", "pencil", "watercolour", "pop art", "crayon", "pixel art", "cartoon"];
const IDEAS = ["a rocket to the moon", "a robot waving", "a birthday cake", "a cat in a party hat"];
const capital = (text) => (text.startsWith("ai ") ? "AI" + text.slice(2) : text[0].toUpperCase() + text.slice(1));
const aOrAn = (word) => (/^[aeiou]/i.test(word) ? `an ${word}` : `a ${word}`);

function modeFromAddress() {
  if (!location.pathname.endsWith("/studio")) return null;
  const mode = new URLSearchParams(location.search).get("mode");
  return MODES.some((m) => m.id === mode) ? mode : "finish";
}

async function ask(url, options) {
  try {
    const response = await fetch(url, options);
    if (response.status === 413) return { error: TOO_LARGE };      // the web host may refuse it before our server sees it
    const body = await response.json();
    return response.ok ? { body } : { error: body.error };
  } catch {
    return { error: OFFLINE };
  }
}

async function toBlob(bitmap, longest) {
  const scale = Math.min(1, longest / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.9));
}

// Photos are shrunk in the browser, so uploads stay small and fast. A tiny copy makes the style previews.
async function shrinkPhoto(file) {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const blob = await toBlob(bitmap, 1280);
  return { blob, small: await toBlob(bitmap, 320), src: URL.createObjectURL(blob) };
}

function photoForm(blob, fields) {
  const form = new FormData();
  form.append("photo", blob, "photo.jpg");
  Object.entries(fields).forEach(([key, value]) => form.append(key, value));
  return form;
}

function sureness(prob) {
  const percent = Math.round(prob * 100);
  if (percent < 1) return "under 1% sure";
  return percent > 99 ? "over 99% sure" : `${percent}% sure`;
}

// What the hamster says about a live guess.
function guessLine({ category, prob }) {
  if (prob < 0.4) return `Hmm… ${aOrAn(category)}?`;
  return prob < 0.8 ? `Maybe ${aOrAn(category)}?` : `I think it's ${aOrAn(category)}!`;
}

// ------------------------------------------------------------------ drawing

function Pad({ lines: canvas, strokes, aiStrokes, rainbow, locked, onStart, onStroke, label }) {
  const live = useRef(null);         // the stroke being drawn now

  function paint(aiPoints) {
    const all = live.current ? [...strokes, live.current.stroke] : strokes;
    drawDoodle(canvas.current.getContext("2d"), all, aiStrokes, aiPoints, rainbow);
  }

  // An invisible pencil draws the AI's lines point by point, in the order they were made.
  useGSAP(() => {
    const total = countPoints(aiStrokes);
    if (total === 0 || reducedMotion()) {
      paint();
      return;
    }
    const drawn = { points: 1 };
    paint(1);
    gsap.to(drawn, {
      points: total, duration: gsap.utils.clamp(1.2, 4.5, total * 0.06), delay: 0.3, ease: "sine.inOut",
      onUpdate: () => paint(drawn.points),
    });
  }, { dependencies: [strokes, aiStrokes, rainbow], revertOnUpdate: true });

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

  const drawable = Boolean(onStroke);
  return (
    <canvas ref={canvas} width="1024" height="1024" role="img" aria-label={label}
      className={drawable ? "lines drawable" : "lines"}
      onPointerDown={drawable ? start : undefined} onPointerMove={drawable ? move : undefined}
      onPointerUp={drawable ? stop : undefined} onPointerCancel={drawable ? stop : undefined} />
  );
}

// The colouring canvas sits under the lines. Fill pours paint up to the lines; crayon and eraser draw freely.
function ColourLayer({ canvas, lines, active, tool, crayon, onBefore, onMiss }) {
  const last = useRef(null);
  function point(event) {
    const box = canvas.current.getBoundingClientRect();
    return [((event.clientX - box.left) / box.width) * canvas.current.width,
      ((event.clientY - box.top) / box.height) * canvas.current.height];
  }
  function down(event) {
    if (event.button !== 0) return;
    const [x, y] = point(event);
    onBefore();
    if (tool === "fill") {
      if (!fill(lines.current, canvas.current, x, y, crayon)) onMiss();
      return;
    }
    canvas.current.setPointerCapture(event.pointerId);
    last.current = { id: event.pointerId, x, y };
    move(event);
  }
  function move(event) {
    if (last.current?.id !== event.pointerId) return;
    const context = canvas.current.getContext("2d");
    const [x, y] = point(event);
    context.globalCompositeOperation = tool === "eraser" ? "destination-out" : "source-over";
    context.strokeStyle = crayon;
    context.lineWidth = canvas.current.width / (tool === "eraser" ? 22 : 34);
    context.lineCap = context.lineJoin = "round";
    context.beginPath();
    context.moveTo(last.current.x, last.current.y);
    context.lineTo(x + 0.01, y);
    context.stroke();
    last.current = { ...last.current, x, y };
  }
  const stop = () => { last.current = null; };
  return (
    <canvas ref={canvas} width="1024" height="1024" aria-hidden="true"
      className={active ? `colours active ${tool}` : "colours"}
      onPointerDown={active ? down : undefined} onPointerMove={active ? move : undefined}
      onPointerUp={stop} onPointerCancel={stop} />
  );
}

// ------------------------------------------------------------------ results

function Picture({ strokes, aiStrokes, rainbow, name, note, share, selected, onSelect }) {
  return (
    <button type="button" className="picture" aria-pressed={selected} onClick={onSelect}>
      <Doodle strokes={strokes} aiStrokes={aiStrokes} rainbow={rainbow} />
      <span className="name">{name}</span>
      <span className="sure">{note}
        {share !== undefined && <span className="bar" aria-hidden="true"><i style={{ width: `${Math.max(2, share * 100)}%` }} /></span>}
      </span>
    </button>
  );
}

// Before and after on the paper: drag the line or use the arrow keys.
function Compare({ before, after, style }) {
  const [at, setAt] = useState(50);
  return (
    <div className="compare">
      <img src={before} alt="Your photo" />
      <img src={after} alt={`Your photo as ${style}`} style={{ clipPath: `inset(0 0 0 ${at}%)` }} />
      <span className="divider" style={{ left: `${at}%` }} aria-hidden="true" />
      <input type="range" min="0" max="100" value={at} onChange={(e) => setAt(Number(e.target.value))}
        aria-label={`Compare your photo with the ${style} version`} aria-valuetext={`${100 - at}% ${style}`} />
    </div>
  );
}

// A "More" button that opens a box with extra colours. Used by the AI pen and by Colour it in.
function MoreColours({ id, colours, value, onPick }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const opener = useRef(null);
  const extra = colours.some(([, hex]) => hex === value);   // a colour from the box is in use

  useEffect(() => {
    if (!open) return;
    const outside = (event) => { if (!box.current.contains(event.target)) setOpen(false); };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  function close(event) {
    if (event.key !== "Escape" || !open) return;
    setOpen(false);
    opener.current.focus();
  }

  return (
    <div className="more-colours" ref={box} onKeyDown={close}>
      <button type="button" ref={opener} className={extra ? "opener extra" : "opener"} aria-expanded={open} aria-controls={id}
        style={extra ? { "--crayon": value } : undefined} onClick={() => setOpen(!open)}>
        <PaletteIcon />More
      </button>
      {open && (
        <div className="palette" id={id} role="group" aria-labelledby={`${id}-title`}>
          <h2 id={`${id}-title`}>More colours</h2>
          <Crayons colours={colours} value={value} onPick={onPick} />
        </div>
      )}
    </div>
  );
}

function Crayons({ colours, value, onPick }) {
  return (
    <ul className="crayons">
      {colours.map(([name, hex]) => (
        <li key={name}>
          <button type="button" aria-label={name} title={name} aria-pressed={value === hex} style={{ "--crayon": hex }}
            onClick={() => onPick(hex)} />
        </li>
      ))}
    </ul>
  );
}

// The colours for colouring in: six basics, and a box with more.
function CrayonBox({ crayon, onPick }) {
  return (
    <div className="crayon-box">
      <Crayons colours={CRAYONS} value={crayon} onPick={onPick} />
      <MoreColours id="more-crayons" colours={MORE_CRAYONS} value={crayon} onPick={onPick} />
    </div>
  );
}

// The colour the AI draws its lines in: rainbow, a basic colour, or one from the "More" box.
function PenPalette({ pen, onPick }) {
  return (
    <div className="pens" role="group" aria-labelledby="pens-title">
      <span id="pens-title">Line colour</span>
      <button type="button" className="rainbow" aria-label="Rainbow lines" title="Rainbow" aria-pressed={pen === true}
        onClick={() => onPick(true)} />
      <Crayons colours={CRAYONS} value={pen} onPick={onPick} />
      <MoreColours id="more-pens" colours={MORE_PENS} value={pen} onPick={onPick} />
    </div>
  );
}

function Tool({ icon: Icon, label, pressed, ...props }) {
  return (
    <button type="button" className="tool" aria-pressed={pressed} {...props}><Icon />{label}</button>
  );
}

// ---------------------------------------------------------------- the studio

function Tabs({ mode, onChange }) {
  const list = useRef(null);
  function keys(event) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const next = MODES[(MODES.findIndex((m) => m.id === mode) + step + MODES.length) % MODES.length].id;
    onChange(next);
    list.current.querySelector(`#tab-${next}`).focus();
  }
  return (
    <div className="tabs" role="tablist" aria-label="What would you like to make?" ref={list} onKeyDown={keys}>
      {MODES.map(({ id, label, icon: Icon }) => (
        <button key={id} id={`tab-${id}`} type="button" role="tab" aria-selected={mode === id}
          aria-controls="studio-panel" tabIndex={mode === id ? 0 : -1} onClick={() => onChange(id)}>
          <Icon />{label}
        </button>
      ))}
    </div>
  );
}

function Studio({ categories, mode, onMode, onHome }) {
  const [strokes, setStrokes] = useState([]);
  const [result, setResult] = useState(null);      // the three endings
  const [selected, setSelected] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState({ text: "" });
  const [drawing, setDrawing] = useState(false);
  const [pen, setPen] = useState(true);        // the AI pen: true = rainbow, or a colour
  const [borrowing, setBorrowing] = useState(false);
  const [photo, setPhoto] = useState(null);         // { blob, small, src }
  const [detail, setDetail] = useState(5);
  const [artist, setArtist] = useState("simple");   // who traces the photo: fixed steps or the network
  const [photoLines, setPhotoLines] = useState(NO_LINES);
  const [previews, setPreviews] = useState({});     // style -> small picture
  const [styled, setStyled] = useState(null);       // { style, image }
  const [dragging, setDragging] = useState(false);
  const [idea, setIdea] = useState("");
  const [drawn, setDrawn] = useState(null);         // what /api/prompt returned
  const [pick, setPick] = useState("ai");
  const [colouring, setColouring] = useState(false);
  const [tool, setTool] = useState("fill");
  const [crayon, setCrayon] = useState(CRAYONS[0][1]);
  const lines = useRef(null);
  const colours = useRef(null);
  const history = useRef([]);          // colour snapshots for Undo
  const guessTurn = useRef(0);         // only the newest live guess is shown
  const fileInput = useRef(null);
  const about = useRef(null);
  const studio = useRef(null);
  const current = MODES.find((m) => m.id === mode);
  const choice = result?.choices[selected];

  useGSAP(() => {                   // the paper settles in after the start page
    if (reducedMotion()) return;
    gsap.from(".paper", { scale: 0.86, rotation: -3, autoAlpha: 0, duration: 0.8, ease: "back.out(1.6)" });
    gsap.from(".topbar, .head, .rail, .results", { y: 18, autoAlpha: 0, duration: 0.6, stagger: 0.06, ease: "power3.out", delay: 0.1 });
  }, { scope: studio });

  useEffect(() => { setMessage({ text: "" }); setColouring(false); setBorrowing(false); }, [mode]);

  // What the paper shows in each mode.
  const promptLines = drawn ? (pick === "ours" ? drawn.our_strokes : drawn.ai_strokes) ?? NO_LINES : NO_LINES;
  const paperStrokes = mode === "finish" ? strokes : NO_LINES;
  const paperAi = { finish: choice?.ai_strokes ?? NO_LINES, photo: photoLines, prompt: promptLines }[mode];
  const empty = mode === "finish" ? !strokes.length && !drawing : !paperAi.length;
  const step = !photo ? 1 : photoLines.length ? 3 : 2;
  const showStyle = mode === "photo" && Boolean(styled) && !colouring;
  const hints = { finish: "draw here", photo: "", prompt: "your idea appears here" };
  const tips = {
    finish: empty ? ["Draw anything!", "I'll guess while you draw"] : ["Lovely!", "Stop about halfway, then press Complete"],
    photo: [["Got a photo?", "Step 1 of 3 · drop it on the paper"], ["Nice photo!", "Step 2 · choose the detail"],
      ["Here's your doodle!", "Step 3 · pick a style or colour it in"]][step - 1],
    prompt: ["What should I draw?", "Describe something simple"],
  };
  const [bubble, bubbleSmall] = colouring && !message.text
    ? ["Colouring time!", "Pick a colour, then tap inside a shape"]
    : message.text ? [message.text, message.small] : tips[mode];
  const mood = busy ? "thinking" : message.kind ?? (paperAi.length ? "happy" : "hello");

  function clearColours() {
    const canvas = colours.current;
    canvas?.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
    history.current = [];
  }
  // New lines on the paper (a new ending, photo or idea) start with a clean colouring page.
  useEffect(clearColours, [paperAi, mode]);

  function saveColourStep() {
    const canvas = colours.current;
    history.current = [...history.current.slice(-9), canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height)];
  }

  function undoColour() {
    const before = history.current.pop();
    if (before) colours.current.getContext("2d").putImageData(before, 0, 0);
  }

  function savePicture() {
    const names = { finish: choice?.category ?? "drawing", photo: "photo", prompt: idea.slice(0, 30) || "idea" };
    downloadPng(paperStrokes, { category: names[mode], ai_strokes: paperAi }, pen, colours.current);
  }

  const oops = (text) => setMessage({ text: "Oops!", small: text, kind: "oops" });

  // ---- finish my half
  function reset(newStrokes) {
    if (busy) return;
    guessTurn.current += 1;
    setStrokes(newStrokes);
    setResult(null);
    setMessage({ text: "" });
    if (!newStrokes.length) clearColours();
  }

  async function guess(all) {
    const turn = ++guessTurn.current;
    const { body } = await ask("api/guess", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ strokes: all }),
    });
    if (turn !== guessTurn.current) return;            // the drawing changed since
    setMessage(body ? { text: guessLine(body), small: sureness(body.prob), kind: body.prob < 0.4 ? "unsure" : undefined }
      : { text: "Keep going…", small: "a few more lines" });
  }

  function addStroke(stroke) {
    setDrawing(false);
    const all = [...strokes, stroke];
    setStrokes(all);
    guess(all);
  }

  function pickStarter(category) {
    reset(starters[category]);
    setBorrowing(false);
    guess(starters[category]);
  }

  async function complete() {
    if (busy) return;
    guessTurn.current += 1;
    setBusy(true);
    setMessage({ text: "Thinking…", small: "imagining three endings" });
    const { body, error } = await ask("api/complete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strokes, seed: crypto.getRandomValues(new Uint32Array(1))[0] }),
    });
    if (body) {
      setSelected(0);
      setResult(body);
      setMessage(body.unsure
        ? { text: "I'm not sure…", small: "these are guesses · a few more lines may help", kind: "unsure" }
        : { text: `Ta-da! ${capital(aOrAn(body.choices[0].category))}!`, small: "pick the ending you like" });
    } else {
      setResult(null);
      oops(error);
    }
    setBusy(false);
  }

  // ---- photo to doodle
  async function choosePhoto(file) {
    if (!file || busy) return;
    if (!file.type.startsWith("image/")) return oops("That file is not a photo. Try a JPG or PNG.");
    let shrunk;
    try {
      shrunk = await shrinkPhoto(file);
    } catch {
      return oops("That photo could not be opened. Try a JPG or PNG.");
    }
    if (photo) URL.revokeObjectURL(photo.src);
    setPhoto(shrunk);
    setPhotoLines(NO_LINES);
    setStyled(null);
    setColouring(false);
    setMessage({ text: "" });
    // Previews of each local style, made from the tiny copy while the user picks the detail.
    setPreviews({});
    for (const style of STYLES) {
      ask("api/style", { method: "POST", body: photoForm(shrunk.small, { style }) })
        .then(({ body }) => body && setPreviews((all) => ({ ...all, [style]: body.image })));
    }
  }

  async function photoToDoodle(by = artist) {
    if (busy) return;
    setBusy(true);
    setMessage({ text: by === "ai" ? "The AI is drawing…" : "Tracing the lines…" });
    const { body, error } = await ask("api/photo", { method: "POST", body: photoForm(photo.blob, { detail, artist: by }) });
    setBusy(false);
    if (!body) return oops(error);
    setPhotoLines(body.strokes);
    setStyled(null);
    setMessage({ text: "" });
  }

  async function artStyle(style) {
    if (busy) return;
    setColouring(false);
    if (style === null) return setStyled(null);
    setBusy(true);
    setMessage({ text: style === "ai sketch" ? "The AI is sketching…" : `Painting it as ${style}…` });
    const { body, error } = await ask("api/style", { method: "POST", body: photoForm(photo.blob, { style }) });
    setBusy(false);
    if (!body) return oops(error);
    setStyled({ style, image: body.image });
    setMessage({ text: `${capital(style)}!`, small: "drag the line to compare" });
  }

  // ---- type an idea
  async function drawIdea(text = idea) {
    if (busy) return;
    if (!text.trim()) return oops("Type what you would like to see first, for example: a cat wearing a hat.");
    setIdea(text);
    setBusy(true);
    setMessage({ text: "Sketching your idea…" });
    const { body, error } = await ask("api/prompt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: text, seed: crypto.getRandomValues(new Uint32Array(1))[0] }),
    });
    setBusy(false);
    if (!body) return oops(error);
    setDrawn(body);
    setPick(body.ai_strokes ? "ai" : "ours");
    setMessage(body.ai_problem
      ? { text: "Our model drew this one", small: body.ai_problem, kind: "unsure" }
      : { text: body.our_strokes ? "Two artists, one idea!" : "Ta-da!", small: body.our_strokes ? "tap a picture to see it big" : "" });
  }

  // ---- the tool rail
  function rail() {
    if (colouring) {
      return [["fill", "Fill", FillIcon], ["crayon", "Crayon", CrayonIcon], ["eraser", "Eraser", EraserIcon]].map(([id, label, icon]) => (
        <Tool key={id} icon={icon} label={label} pressed={tool === id} onClick={() => setTool(id)} />
      ));
    }
    if (mode === "finish") {
      return <>
        <Tool icon={PencilIcon} label="Draw" pressed={!borrowing} onClick={() => setBorrowing(false)} />
        <Tool icon={BorrowIcon} label="Borrow" pressed={borrowing} aria-expanded={borrowing} aria-controls="borrow"
          disabled={busy} onClick={() => setBorrowing(!borrowing)} />
        <hr />
        <Tool icon={UndoIcon} label="Undo" disabled={busy || !strokes.length} onClick={() => reset(strokes.slice(0, -1))} />
        <Tool icon={ClearIcon} label="Clear" disabled={busy || !strokes.length} onClick={() => reset([])} />
      </>;
    }
    if (mode === "photo" && photo) {
      return <Tool icon={UploadIcon} label="New photo" disabled={busy} onClick={() => fileInput.current.click()} />;
    }
    return null;
  }

  // ---- the row under the paper
  function actions() {
    const colourIt = (
      <button type="button" className="eraser colour-it" disabled={busy || empty || showStyle}
        onClick={() => { setColouring(true); setBorrowing(false); setMessage({ text: "" }); }}>
        <PaletteIcon />Colour it in
      </button>
    );
    if (mode === "finish") {
      return <>
        <button type="button" className="eraser main-action" aria-disabled={busy} onClick={complete}>Complete my doodle</button>
        {colourIt}
      </>;
    }
    if (mode === "photo") {
      if (step === 1) return null;
      return <>
        <div className="artists" role="group" aria-label="Who draws the doodle">
          {[["simple", "Simple lines", "more lines"], ["ai", "AI lines", "fewer, neater"]].map(([id, label, hint]) => (
            <button key={id} type="button" aria-pressed={artist === id} aria-disabled={busy}
              onClick={() => { if (busy || artist === id) return; setArtist(id); if (step === 3) photoToDoodle(id); }}>
              {label}<small>{hint}</small>
            </button>
          ))}
        </div>
        <label className="slider">
          <span>Detail <output>{detail}</output></span>
          <input type="range" min="1" max="10" step="1" value={detail} onChange={(e) => setDetail(Number(e.target.value))} />
          <span className="ends" aria-hidden="true"><span>simple</span><span>detailed</span></span>
        </label>
        <button type="button" className={step === 2 ? "eraser main-action" : "eraser"} aria-disabled={busy} onClick={() => photoToDoodle()}>
          {step === 2 ? "Turn into doodle" : "Trace again"}
        </button>
        {step === 3 && !showStyle && colourIt}
        {showStyle && <a className="eraser" href={styled.image} download={`doodle-studio-${styled.style.replace(" ", "-")}.png`}>Save picture</a>}
      </>;
    }
    return (
      <form className="idea" onSubmit={(e) => { e.preventDefault(); drawIdea(); }}>
        <label className="idea-field">
          <span>Your idea</span>
          <input type="text" maxLength="200" value={idea} placeholder="a cat wearing a party hat"
            onChange={(e) => setIdea(e.target.value)} />
        </label>
        <button type="submit" className="eraser main-action" aria-disabled={busy}>{drawn ? "Draw again" : "Draw it"}</button>
      </form>
    );
  }

  return (
    <div className="studio" ref={studio}>
      <div className="topbar">
        <button type="button" className="logo" onClick={onHome}>Doodle Studio</button>
        <Tabs mode={mode} onChange={onMode} />
        <button type="button" className="about-link" onClick={() => about.current.showModal()}>About &amp; privacy</button>
      </div>

      <main id="studio-panel" className={`mode-${mode}`} role="tabpanel" aria-labelledby={`tab-${mode}`}>
        <nav className="rail" aria-label="Tools">
          {rail()}
          {!colouring && <PenPalette pen={pen} onPick={setPen} />}
          {borrowing && mode === "finish" && !colouring && (
            <div className="borrow" id="borrow" role="group" aria-labelledby="borrow-title"
              onKeyDown={(e) => e.key === "Escape" && setBorrowing(false)}>
              <h2 id="borrow-title">Borrow a beginning</h2>
              <ul>
                {categories.map((category) => (
                  <li key={category}>
                    <button type="button" disabled={busy} onClick={() => pickStarter(category)}>
                      <Doodle strokes={starters[category]} />{category}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </nav>

        <section className="centre" aria-label="Paper">
          <div className="head">
            <h1>{colouring ? "Colour it in." : current.title}</h1>
            {(mode !== "photo" || colouring) && <p>{colouring ? "Pick a colour, then tap inside a shape. The crayon is for small bits." : current.intro}</p>}
            {mode === "photo" && !colouring && (
              <ol className="steps">
                {["Choose photo", "Doodle", "Style or colour"].map((label, i) => (
                  <li key={label} className={step > i + 1 ? "done" : undefined} aria-current={step === i + 1 ? "step" : undefined}>
                    <b aria-hidden="true">{step > i + 1 ? "\u2713" : i + 1}</b>{label}
                  </li>
                ))}
              </ol>
            )}
          </div>

          <div className="paper">
            <Hamster mood={mood} />
            <p className="bubble" role="status" key={`${bubble}|${bubbleSmall}`}>
              {bubble}{bubbleSmall && <small>{bubbleSmall}</small>}
            </p>
            <Rabbit out={Boolean(result) && !busy && mode === "finish"} />
            <div className="mat" />
            <div className="sheet">
              <ColourLayer canvas={colours} lines={lines} active={colouring} tool={tool} crayon={crayon}
                onBefore={() => { saveColourStep(); setMessage({ text: "" }); }}
                onMiss={() => { history.current.pop(); setMessage({ text: "That's a line!", small: "tap inside a shape to fill it" }); }} />
              <Pad lines={lines} strokes={paperStrokes} aiStrokes={paperAi} rainbow={pen} locked={busy}
                label={mode === "finish"
                  ? "Drawing paper. Draw with a mouse, finger or pen, or borrow a half doodle from the tools."
                  : `Paper showing ${empty ? "nothing yet" : "the doodle"}.`}
                onStart={() => { setDrawing(true); setResult(null); }}
                onStroke={mode === "finish" && !colouring ? addStroke : null} />
              {empty && hints[mode] && <span className="hint" aria-hidden="true">{hints[mode]}</span>}
              {mode === "photo" && step === 1 && (
                <label className={dragging ? "dropzone over" : "dropzone"}
                  onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={(e) => { e.preventDefault(); setDragging(false); choosePhoto(e.dataTransfer.files[0]); }}>
                  <UploadIcon />
                  <strong>Drop a photo here</strong>
                  <span>or</span>
                  <span className="eraser main-action fake-button">Choose a photo</span>
                  <small>JPG or PNG · a clear subject works best · we do not save it</small>
                  <input type="file" accept="image/*" disabled={busy} onChange={(e) => choosePhoto(e.target.files[0])} />
                </label>
              )}
              {mode === "photo" && step === 2 && <img className="photo" src={photo.src} alt="Your chosen photo" />}
              {showStyle && <Compare key={styled.image} before={photo.src} after={styled.image} style={styled.style} />}
            </div>
            <Paws />
            <RabbitPaws out={Boolean(result) && !busy && mode === "finish"} />
            {/* the hidden chooser behind "New photo" */}
            <input ref={fileInput} type="file" accept="image/*" hidden
              onChange={(e) => { choosePhoto(e.target.files[0]); e.target.value = ""; }} />
          </div>

          {colouring ? (
            <div className="dock">
              <CrayonBox crayon={crayon} onPick={(hex) => { setCrayon(hex); if (tool === "eraser") setTool("fill"); }} />
              <button type="button" className="eraser" onClick={undoColour}>Undo</button>
              <button type="button" className="eraser" onClick={savePicture}>Save</button>
              <button type="button" className="eraser main-action" onClick={() => setColouring(false)}>Done</button>
            </div>
          ) : (
            <div className="tools">{actions()}</div>
          )}
        </section>

        <section className="results" aria-labelledby="results-title" aria-busy={busy}>
          {mode === "finish" && <>
            <h2 id="results-title">Three endings</h2>
            {[0, 1, 2].map((rank) => (result && !busy
              ? <Picture key={`${result.seed}-${rank}`} strokes={strokes} aiStrokes={result.choices[rank].ai_strokes}
                  rainbow={pen} name={result.choices[rank].category} note={sureness(result.choices[rank].prob)} share={result.choices[rank].prob}
                  selected={rank === selected} onSelect={() => setSelected(rank)} />
              : <div key={rank} className={busy ? "picture blank busy" : "picture blank"} />))}
            {result
              ? <div className="tools">
                  <button type="button" className="eraser" aria-disabled={busy} onClick={complete}>Try again</button>
                  <button type="button" className="eraser" onClick={savePicture}>Save picture</button>
                </div>
              : <p className="note">Your endings appear here.</p>}
          </>}

          {mode === "photo" && <>
            <h2 id="results-title">{step === 3 ? "Make it yours" : "Art styles"}</h2>
            {step < 3 ? <>
              <div className="picture blank" /><div className="picture blank" />
              <p className="note">Styles open at step 3.</p>
            </> : <>
              <ul className="styles">
                <li>
                  <button type="button" aria-pressed={!styled} onClick={() => artStyle(null)}>
                    <Doodle aiStrokes={photoLines} rainbow={pen} className="doodle thumb" />Doodle
                  </button>
                </li>
                {STYLES.map((style) => (
                  <li key={style}>
                    <button type="button" aria-pressed={styled?.style === style}
                      aria-disabled={busy} onClick={() => artStyle(style)}>
                      {previews[style]
                        ? <img className="thumb" src={previews[style]} alt="" />
                        : <span className="thumb loading" />}
                      {capital(style)}
                    </button>
                  </li>
                ))}
              </ul>
              <p className="note">All styles are made on our server. Your photo is not saved.</p>
            </>}
          </>}

          {mode === "prompt" && <>
            <h2 id="results-title">Who drew it</h2>
            {drawn && !busy ? <>
              {drawn.ai_strokes && <Picture aiStrokes={drawn.ai_strokes} rainbow={pen} name="Gemini AI"
                note="any idea you type" selected={pick === "ai"} onSelect={() => setPick("ai")} />}
              {drawn.our_strokes && <Picture aiStrokes={drawn.our_strokes} rainbow={pen} name="Our model"
                note={`our LSTM's ${drawn.category}`} selected={pick === "ours"} onSelect={() => setPick("ours")} />}
              <div className="tools">
                <button type="button" className="eraser" onClick={savePicture}>Save picture</button>
                <button type="button" className="eraser colour-it" onClick={() => { setColouring(true); setMessage({ text: "" }); }}>Colour it in</button>
              </div>
            </> : busy ? <>
              <div className="picture blank busy" /><div className="picture blank busy" />
            </> : <p className="note">The AI&rsquo;s picture appears here. Type an idea above, or try one of these:</p>}
            <ul className="chips" aria-label="Ideas to try">
              {IDEAS.map((text) => (
                <li key={text}><button type="button" disabled={busy} onClick={() => drawIdea(text)}>{text}</button></li>
              ))}
            </ul>
          </>}
        </section>
      </main>

      <dialog className="about" ref={about} aria-labelledby="about-title">
        <h2 id="about-title">About Doodle Studio</h2>
        <p className="key"><span className="you">your lines</span><span className={pen === true ? "ai rainbow" : "ai"} style={pen === true ? undefined : { "--pen": pen }}>AI lines</span></p>
        <p>The percentage is how sure the AI is about what you are drawing. It only knows nine things, so it can be
          confidently wrong about anything else.</p>
        <p>Drawings and photos are sent to our server to make the pictures. We do not save them. Colouring in happens in your browser.
          {!HIDE_IDEA && <> Ideas you type are sent to Google&rsquo;s Gemini AI to make the picture; this app does not keep them.</>}</p>
        <p>AI lines and AI sketch use a ready-made network, Informative Drawings by Chan et al. (MIT licence). Our own models are trained on Quick, Draw! by Google, CC BY 4.0. The beginnings come from its test drawings, which the AI did
          not see during training.</p>
        <form method="dialog"><button className="eraser main-action">Close</button></form>
      </dialog>
    </div>
  );
}

// ---------------------------------------------------------------------- page

export default function App({ categories }) {
  const [mode, setMode] = useState(modeFromAddress);   // null = the start page

  useEffect(() => {
    const back = () => setMode(modeFromAddress());
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);

  useEffect(() => {
    document.title = mode ? `${MODES.find((m) => m.id === mode).label} · Doodle Studio` : "Doodle Studio";
  }, [mode]);

  function open(next) {
    history.pushState(null, "", `studio?mode=${next}`);
    scrollTo(0, 0);
    setMode(next);
  }

  function changeMode(next) {
    history.replaceState(null, "", `studio?mode=${next}`);
    setMode(next);
  }

  function home() {
    history.pushState(null, "", "./");
    setMode(null);
  }

  return mode
    ? <Studio categories={categories} mode={mode} onMode={changeMode} onHome={home} />
    : <Start onStart={open} />;
}
