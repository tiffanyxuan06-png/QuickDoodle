import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useEffect, useRef, useState } from "react";

import { CRAYONS, MORE_CRAYONS, fill } from "./lib/colouring";
import Doodle from "./components/Doodle";
import burst from "./data/burst.json";
import { Chick, Hamster, Rabbit } from "./components/Friends";
import Hub from "./scenes/Hub";
import {
  BorrowIcon, ClearIcon, CrayonIcon, DownloadIcon, EraserIcon, FillIcon, HomeIcon, MuteIcon, PaletteIcon, PencilIcon,
  SoundIcon, StarIcon, UndoIcon, UploadIcon,
} from "./components/Icons";
import { addToFridge, isMuted, play, setMuted, stars } from "./lib/kit";
import Start from "./scenes/Start";
import starters from "./data/starters.json";
import {
  MARKER, OWN_MODEL_ONLY, SIZE, countPoints, downloadPng, downloadUrl, drawDoodle, inkFor, pictureCanvas, reducedMotion,
} from "./lib/strokes";

const NO_LINES = [];
const OFFLINE = "The app is not answering. Check that it is still running, then try again.";
const TOO_LARGE = "This is too large. Try a smaller photo, or clear the page and draw something simpler.";
const PHOTO_PRIVACY = "Your photo is sent to our server as soon as you choose it, to make the picture. We do not save it.";
const MODES = [
  { id: "finish", label: "Finish my half" },
  { id: "photo", label: "Photo to doodle" },
  { id: "prompt", label: "Type an idea" },
];
const STYLES = ["ai sketch", "pencil", "watercolour", "pop art", "crayon", "pixel art", "cartoon"];
// Picture cards for Type an idea. Cat, fish and flower are our own model's doodles, so those work offline too.
const IDEA_CARDS = [
  { prompt: "a rocket", label: "Rocket", strokes: [[[128, 160, 160, 128, 96, 96, 128], [30, 80, 180, 200, 180, 80, 30]],
    [[96, 66, 96], [140, 200, 180]], [[160, 190, 160], [140, 200, 180]], [[116, 140, 140, 116, 116], [92, 92, 116, 116, 92]],
    [[112, 128, 144], [206, 240, 206]]] },
  { prompt: "a robot", label: "Robot", strokes: [[[80, 176, 176, 80, 80], [60, 60, 130, 130, 60]], [[104], [90]], [[152], [90]],
    [[106, 150], [112, 112]], [[128, 128], [60, 34]], [[90, 166, 166, 90, 90], [140, 140, 222, 222, 140]],
    [[90, 58], [160, 196]], [[166, 198], [160, 124]]] },
  { prompt: "a birthday cake", label: "Cake", strokes: [[[60, 196, 196, 60, 60], [140, 140, 212, 212, 140]],
    [[82, 174, 174, 82, 82], [100, 100, 140, 140, 100]], [[128, 128], [100, 66]], [[128, 119, 128, 137, 128], [64, 52, 38, 52, 64]],
    [[60, 90, 120, 150, 180, 196], [162, 172, 160, 172, 160, 168]]] },
  { prompt: "a cat in a party hat", label: "Cat in a hat", strokes: burst.cat },
  { prompt: "a fish", label: "Fish", strokes: burst.fish },
  { prompt: "a flower", label: "Flower", strokes: burst.flower },
];
const capital = (text) => (text.startsWith("ai ") ? "AI" + text.slice(2) : text[0].toUpperCase() + text.slice(1));
const aOrAn = (word) => (/^[aeiou]/i.test(word) ? `an ${word}` : `a ${word}`);
// Online there is no Gemini, so the cards are the nine things our own model knows.
const OWN_CARDS = Object.entries(burst).map(([name, strokes]) => ({ prompt: aOrAn(name), label: capital(name), strokes }));

// "/" is the start page, "/studio" the meadow hub and "/studio?mode=…" one of the three notebooks.
function sceneFromAddress() {
  if (!location.pathname.endsWith("/studio")) return "start";
  const mode = new URLSearchParams(location.search).get("mode");
  return MODES.some((m) => m.id === mode) ? mode : "hub";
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

// What the hamster says about a live guess. How sure it is shows as stars.
function guessLine({ category, prob }) {
  if (prob < 0.5) return `Hmm… is it ${aOrAn(category)}?`;
  return prob < 0.8 ? `Is it ${aOrAn(category)}?` : `It's ${aOrAn(category)}!`;
}

function Stars({ prob }) {
  const count = stars(prob);
  const percent = Math.min(99, Math.max(1, Math.round(prob * 100)));
  return (
    <span className="stars" role="img" aria-label={`${count} of 3 stars, ${percent}% sure`}>
      {"\u2605".repeat(count)}<span className="off">{"\u2605".repeat(3 - count)}</span><small>{percent}%</small>
    </span>
  );
}

// A photo or picture made smaller, as a JPEG data address, so the fridge fits in the browser's storage.
function shrinkImage(source, longest = 360) {
  return new Promise((done) => {
    const image = new Image();
    image.onload = () => {
      const scale = Math.min(1, longest / Math.max(image.width, image.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(image.width * scale);
      canvas.height = Math.round(image.height * scale);
      const context = canvas.getContext("2d");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      done(canvas.toDataURL("image/jpeg", 0.85));
    };
    image.src = source;
  });
}

// ------------------------------------------------------------------ drawing

function Pad({ lines: canvas, strokes, aiStrokes, rainbow, ink, thick, locked, onStart, onStroke, label }) {
  const live = useRef(null);         // the stroke being drawn now

  function paint(aiPoints) {
    const all = live.current ? [...strokes, live.current.stroke] : strokes;
    drawDoodle(canvas.current.getContext("2d"), all, aiStrokes, aiPoints, rainbow, thick, ink);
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
  }, { dependencies: [strokes, aiStrokes, rainbow, ink, thick], revertOnUpdate: true });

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

function Picture({ strokes, aiStrokes, rainbow, ink, name, note, prob, selected, onSelect }) {
  return (
    <button type="button" className="picture" aria-pressed={selected} onClick={onSelect}>
      <Doodle strokes={strokes} aiStrokes={aiStrokes} rainbow={rainbow} ink={ink} />
      <span className="name">{name}</span>
      {prob == null ? <span className="sure">{note}</span> : <Stars prob={prob} />}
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

// Drag along the rainbow to pick your pen colour; the far left is the dark ink.
const HUES = [[0, "dark ink"], [20, "red"], [45, "orange"], [70, "yellow"], [160, "green"], [200, "teal"], [250, "blue"], [290, "purple"], [340, "pink"], [361, "red"]];
function PenColour({ label, hue, onPick }) {
  const name = HUES.find(([end]) => hue <= end)[1];
  return (
    <label className="pen-colour" style={{ "--ink": inkFor(hue) }}>
      <span>{label}</span>
      <input type="range" min="0" max="360" step="1" value={hue} aria-valuetext={name}
        onChange={(e) => onPick(Number(e.target.value))} />
    </label>
  );
}

// One grid of colour dots: the crayons while colouring.
function ColourGrid({ label, colours, value, onPick }) {
  return (
    <fieldset className="colour-grid">
      <legend>{label}</legend>
      <ul>
        {colours.map(([name, hex]) => (
          <li key={name}>
            <button type="button" aria-label={name} title={name} aria-pressed={value === hex} style={{ "--dot": hex }}
              onClick={() => onPick(hex)} />
          </li>
        ))}
      </ul>
    </fieldset>
  );
}

// A "More" button that opens a box with extra colours, for colouring in.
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

const THICKNESS = [["Thin", 0.6], ["Medium", 1], ["Thick", 1.7]];

function Thickness({ value, onPick }) {
  return (
    <fieldset className="thickness">
      <legend>Line size</legend>
      {THICKNESS.map(([name, size]) => (
        <button key={name} type="button" aria-label={`${name} lines`} aria-pressed={value === size} onClick={() => onPick(size)}>
          <span style={{ height: `${size * 6}px` }} />
        </button>
      ))}
    </fieldset>
  );
}

function Tool({ icon: Icon, label, pressed, ...props }) {
  return (
    <button type="button" className="tool" aria-pressed={pressed} {...props}><Icon />{label}</button>
  );
}

// ---------------------------------------------------------------- the notebook

function Studio({ categories, mode, onMode }) {
  const [strokes, setStrokes] = useState([]);
  const [result, setResult] = useState(null);      // the three endings
  const [selected, setSelected] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState({ text: "" });
  const [drawing, setDrawing] = useState(false);
  const [hue, setHue] = useState(0);           // the user's pen colour on the rainbow slider; the AI always draws in coral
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
  const [thick, setThick] = useState(1);
  const [toolsOpen, setToolsOpen] = useState(false);   // the panel turned back to the tools after a result
  const [stamp, setStamp] = useState(false);           // "Ta-da! On the fridge!"
  const lines = useRef(null);
  const colours = useRef(null);
  const history = useRef([]);          // colour snapshots for Undo
  const guessTurn = useRef(0);         // only the newest live guess is shown
  const fileInput = useRef(null);
  const studio = useRef(null);
  const choice = result?.choices[selected];

  useGSAP(() => {                   // the notebook opens out of the hub card
    if (reducedMotion()) return;
    // scale and lift only: rotating a large canvas makes slower laptops redraw it every frame
    gsap.from(".notebook", { y: 28, scale: 0.92, autoAlpha: 0, duration: 0.5, ease: "back.out(1.4)", force3D: true });
    gsap.from(".panel", { x: 40, autoAlpha: 0, duration: 0.45, delay: 0.1, ease: "power3.out", force3D: true });
  }, { scope: studio });

  useEffect(() => { setMessage({ text: "" }); setColouring(false); setBorrowing(false); }, [mode]);
  useEffect(() => setToolsOpen(false), [result, photoLines, drawn]);    // new results turn the panel over

  // What the paper shows in each mode.
  const promptLines = drawn ? (pick === "ours" ? drawn.our_strokes : drawn.ai_strokes) ?? NO_LINES : NO_LINES;
  const paperStrokes = mode === "finish" ? strokes : NO_LINES;
  const paperAi = { finish: choice?.ai_strokes ?? NO_LINES, photo: photoLines, prompt: promptLines }[mode];
  const empty = mode === "finish" ? !strokes.length && !drawing : !paperAi.length;
  const step = !photo ? 1 : photoLines.length ? 3 : 2;
  const showStyle = mode === "photo" && Boolean(styled) && !colouring;
  const hints = { finish: "draw here", photo: "", prompt: "your picture appears here" };
  const tips = {
    finish: empty ? ["Draw half of something!", "I'll guess while you draw, then finish it"]
      : ["Lovely!", "Stop about halfway, then press Finish it!"],
    photo: [["Show me a photo!", "I'll turn it into a doodle"], ["Nice photo!", "Slide for more or fewer lines"],
      ["Here's your doodle!", "Pick a style or colour it in"]][step - 1],
    prompt: ["Tell me what to draw!", OWN_MODEL_ONLY ? "Tap a card or type one of my 9 things" : "Tap a picture card or type your own idea"],
  };
  const hasResults = { finish: Boolean(result) || busy, photo: step === 3, prompt: Boolean(drawn) || busy }[mode];
  const flipped = hasResults && !toolsOpen && !colouring;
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

  const ink = inkFor(hue);
  const aiPen = mode === "photo" ? ink : MARKER;      // a photo doodle is the user's own, so it takes their colour
  const picture = (size) => pictureCanvas(paperStrokes, paperAi, aiPen, colours.current, thick, size, ink);

  async function saveToFridge() {
    addToFridge(showStyle ? await shrinkImage(styled.image) : await shrinkImage(picture(360).toDataURL("image/png")));
    play("tada");
    setStamp(true);
    setTimeout(() => setStamp(false), 1600);
  }

  function download() {
    if (showStyle) return downloadUrl(styled.image, `doodle-studio-${styled.style.replace(" ", "-")}.png`);
    const names = { finish: choice?.category ?? "drawing", photo: "photo", prompt: idea.slice(0, 30) || "idea" };
    downloadPng(picture(1024), names[mode]);
  }

  function startColouring() {
    setColouring(true);
    setBorrowing(false);
    setMessage({ text: "" });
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
    setMessage(body ? { text: guessLine(body), kind: body.prob < 0.5 ? "unsure" : undefined }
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
      play("tada");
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
    play("pop");
    setStyled(null);
    setMessage({ text: "" });
  }

  function finishPhoto() {
    setStrokes(photoLines);
    setResult(null);
    onMode("finish");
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
    if (!text.trim()) return oops(`Type what you would like to see first, for example: a cat${OWN_MODEL_ONLY ? "" : " wearing a hat"}.`);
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
    play("tada");
    setPick(body.ai_strokes ? "ai" : "ours");
    if (OWN_MODEL_ONLY) return setMessage({ text: `Ta-da! ${capital(aOrAn(body.category))}!`, small: "Drawn by our own AI" });
    setMessage(body.ai_problem
      ? { text: "Our model drew this one", small: body.ai_problem, kind: "unsure" }
      : { text: body.our_strokes ? "Two artists, one idea!" : "Ta-da!", small: body.our_strokes ? "tap a picture to see it big" : "" });
  }


  // ---- the panel, tools side
  const saveRow = (
    <div className="save-row">
      <button type="button" className="eraser main-action" disabled={busy || empty} onClick={saveToFridge}>Save to my fridge</button>
      <button type="button" className="eraser icon-button" aria-label="Download the picture" title="Download"
        disabled={busy || empty} onClick={download}><DownloadIcon /></button>
    </div>
  );
  const backTo = (label) => (
    <button type="button" className="eraser back-to" onClick={() => setToolsOpen(false)}>{label}</button>
  );
  const penGrid = <PenColour label="Your pen colour" hue={hue} onPick={setHue} />;

  const pickCrayon = (hex) => { setCrayon(hex); if (tool === "eraser") setTool("fill"); };

  function tools() {
    if (colouring) {
      return <>
        <h2>Colour it in</h2>
        <div className="tool-row">
          {[["fill", "Fill", FillIcon], ["crayon", "Crayon", CrayonIcon], ["eraser", "Eraser", EraserIcon]].map(([id, label, icon]) => (
            <Tool key={id} icon={icon} label={label} pressed={tool === id} onClick={() => setTool(id)} />
          ))}
        </div>
        <ColourGrid label="Crayons" colours={CRAYONS} value={crayon} onPick={pickCrayon} />
        <MoreColours id="more-crayons" colours={MORE_CRAYONS} value={crayon} onPick={pickCrayon} />
        <div className="tool-row">
          <Tool icon={UndoIcon} label="Undo" onClick={undoColour} />
        </div>
        {saveRow}
        <button type="button" className="eraser main-action big" onClick={() => setColouring(false)}>Done</button>
      </>;
    }
    if (mode === "finish") {
      return <>
        <h2>Your tools</h2>
        {!borrowing && penGrid}
        {!borrowing && <Thickness value={thick} onPick={setThick} />}
        <div className="tool-row">
          <Tool icon={UndoIcon} label="Undo" disabled={busy || !strokes.length} onClick={() => reset(strokes.slice(0, -1))} />
          <Tool icon={ClearIcon} label="Clear" disabled={busy || !strokes.length} onClick={() => reset([])} />
          <Tool icon={BorrowIcon} label="Need an idea?" pressed={borrowing} aria-expanded={borrowing} aria-controls="borrow"
            disabled={busy} onClick={() => setBorrowing(!borrowing)} />
        </div>
        {borrowing && (
          <div className="borrow" id="borrow" role="group" aria-labelledby="borrow-title"
            onKeyDown={(e) => e.key === "Escape" && setBorrowing(false)}>
            <h3 id="borrow-title">Start with half a doodle</h3>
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
        {result && backTo("See my endings")}
        <button type="button" className="eraser main-action big" aria-disabled={busy} onClick={complete}>
          <StarIcon />Finish it!
        </button>
      </>;
    }
    if (mode === "photo") {
      if (step === 1) {
        return <>
          <h2>Step 1: pick a photo</h2>
          <p className="note">A clear photo of one thing works best. {PHOTO_PRIVACY}</p>
          <button type="button" className="eraser main-action big" disabled={busy} onClick={() => fileInput.current.click()}>
            <UploadIcon />Choose a photo
          </button>
        </>;
      }
      return <>
        <h2>{step === 2 ? "Step 2: make a doodle" : "Change the doodle"}</h2>
        <div className="artists" role="group" aria-label="Who draws the doodle">
          {[["simple", "Simple lines", "more lines"], ["ai", "AI lines", "fewer, neater"]].map(([id, label, hint]) => (
            <button key={id} type="button" aria-pressed={artist === id} aria-disabled={busy}
              onClick={() => { if (busy || artist === id) return; setArtist(id); if (step === 3) photoToDoodle(id); }}>
              {label}<small>{hint}</small>
            </button>
          ))}
        </div>
        <label className="slider">
          <span>Lines <output>{detail}</output></span>
          <input type="range" min="1" max="10" step="1" value={detail} onChange={(e) => setDetail(Number(e.target.value))} />
          <span className="ends" aria-hidden="true"><span>simple</span><span>detailed</span></span>
        </label>
        <PenColour label="Line colour" hue={hue} onPick={setHue} />
        <div className="tool-row">
          <Tool icon={UploadIcon} label="New photo" disabled={busy} onClick={() => fileInput.current.click()} />
        </div>
        {step === 3 && backTo("See the styles")}
        <button type="button" className="eraser main-action big" aria-disabled={busy} onClick={() => photoToDoodle()}>
          {step === 2 ? "Make a doodle!" : "Trace again"}
        </button>
      </>;
    }
    return <>
      <h2>What should I draw?</h2>
      <ul className="idea-cards">
        {(OWN_MODEL_ONLY ? OWN_CARDS : IDEA_CARDS).map(({ prompt, label, strokes: lines }) => (
          <li key={label}>
            <button type="button" className="idea-card" disabled={busy} onClick={() => drawIdea(prompt)}>
              <Doodle aiStrokes={lines} rainbow={aiPen} />
              <span>{label}</span>
              {!OWN_MODEL_ONLY && categories.some((c) => prompt.includes(c)) && <small className="offline">works offline</small>}
            </button>
          </li>
        ))}
      </ul>
      <form className="idea" onSubmit={(e) => { e.preventDefault(); drawIdea(); }}>
        <label className="idea-field">
          <span>Type my own</span>
          <input type="text" maxLength="200" value={idea} placeholder={OWN_MODEL_ONLY ? "a cat" : "a dog on a skateboard"}
            onChange={(e) => setIdea(e.target.value)} />
        </label>
        <button type="submit" className="eraser main-action" aria-disabled={busy}>Draw it!</button>
      </form>
      {penGrid}
      {drawn && backTo("See the pictures")}
    </>;
  }

  // ---- the panel, results side
  function results() {
    const back = (
      <button type="button" className="back-tab" onClick={() => setToolsOpen(true)}>&larr; Back to tools</button>
    );
    const colourIt = <Tool icon={PaletteIcon} label="Colour it in" disabled={busy || empty || showStyle} onClick={startColouring} />;
    if (mode === "finish") {
      return <>
        {back}
        <h2>Three endings</h2>
        {[0, 1, 2].map((rank) => (result && !busy
          ? <Picture key={`${result.seed}-${rank}`} strokes={strokes} aiStrokes={result.choices[rank].ai_strokes}
              rainbow={aiPen} ink={ink} name={result.choices[rank].category} prob={result.choices[rank].prob}
              selected={rank === selected} onSelect={() => setSelected(rank)} />
          : <div key={rank} className="picture blank busy" />))}
        <div className="tool-row">
          {colourIt}
          <Tool icon={UndoIcon} label="Try again" aria-disabled={busy} onClick={complete} />
        </div>
        {saveRow}
      </>;
    }
    if (mode === "photo") {
      return <>
        {back}
        <h2>Step 3: pick a style</h2>
        <ul className="styles">
          <li>
            <button type="button" aria-pressed={!styled} onClick={() => artStyle(null)}>
              <Doodle aiStrokes={photoLines} rainbow={aiPen} className="doodle thumb" />Doodle
            </button>
          </li>
          {STYLES.map((style) => (
            <li key={style}>
              <button type="button" aria-pressed={styled?.style === style} aria-disabled={busy} onClick={() => artStyle(style)}>
                {previews[style] ? <img className="thumb" src={previews[style]} alt="" /> : <span className="thumb loading" />}
                {capital(style)}
              </button>
            </li>
          ))}
        </ul>
        <div className="tool-row">
          {colourIt}
          <Tool icon={PencilIcon} label="Draw on it" disabled={busy || showStyle} onClick={finishPhoto} />
        </div>
        {saveRow}
      </>;
    }
    return <>
      {back}
      <h2>Who drew it?</h2>
      {drawn && !busy ? <>
        {drawn.ai_strokes && <Picture aiStrokes={drawn.ai_strokes} rainbow={aiPen} name="The online AI"
          note="can draw any idea" selected={pick === "ai"} onSelect={() => setPick("ai")} />}
        {drawn.our_strokes && <Picture aiStrokes={drawn.our_strokes} rainbow={aiPen} name="Our model"
          note={`our own AI's ${drawn.category}`} selected={pick === "ours"} onSelect={() => setPick("ours")} />}
      </> : <><div className="picture blank busy" /><div className="picture blank busy" /></>}
      <div className="tool-row">{colourIt}</div>
      {saveRow}
    </>;
  }

  const friend = { finish: <Hamster mood={mood} />, photo: <Rabbit out />, prompt: <Chick awake /> }[mode];

  return (
    <div className={`scene mode-${mode} meadow faded`} ref={studio}>
      <svg className="sparkles" viewBox="0 0 1280 720" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <path d="M84 250l9 18 20 3-15 13 4 20-18-10-18 10 4-20-15-13 20-3z" stroke="#8cc4ee" fill="#dcefff" />
        <path d="M46 310l-12 8M60 318l-10 12" stroke="#8cc4ee" />
        <path d="M1206 560l8 17 19 3-14 13 3 19-16-9-17 9 3-19-14-13 19-3z" stroke="#f6b73c" fill="#fff3c9" />
        <path d="M1170 150c16-14 38-8 40 8 2 14-18 18-20 6-2-12 22-18 34-4" stroke="#a8d08d" />
        <path d="M96 560c-8-16 10-30 24-20 14-10 32 4 24 20l-24 22z" stroke="#f4a5c9" fill="#fde4ef" />
        <path d="M300 690c14-10 28-10 40 0s26 10 40 0" stroke="#f4a896" />
        <path d="M1000 694c20-14 40 6 60-8s40 6 60-8" stroke="#8cc4ee" />
        <path d="M1232 330l14 12M1228 352h20" stroke="#f9c74f" />
      </svg>
      <main className="desk">
        <section className="notebook" aria-label="Notebook">
          <div className="friend">
            {friend}
            <p className="bubble" role="status" key={`${bubble}|${bubbleSmall}`}>
              {bubble}
              {bubbleSmall && <small>{bubbleSmall}</small>}
            </p>
          </div>
          {mode === "photo" && !colouring && (
            <ol className="stickers" aria-label="Steps">
              {["Choose", "Doodle", "Style"].map((label, i) => (
                <li key={label} className={step > i + 1 ? "done" : undefined} aria-current={step === i + 1 ? "step" : undefined}>
                  <b aria-hidden="true">{step > i + 1 ? "\u2713" : i + 1}</b>{label}
                </li>
              ))}
            </ol>
          )}
          <div className="page">
            {/* the pet's head hides behind the page; its paws hold the top edge */}
            <svg className="friend-paws" viewBox="0 0 92 16" aria-hidden="true">
              {[26, 66].map((x) => (
                <g key={x}><ellipse cx={x} cy="8" rx="9" ry="6.6" /><path d={`M${x - 2.4} 10v4M${x + 2.4} 10v4`} /></g>
              ))}
            </svg>
            <div className="sheet">
              <ColourLayer canvas={colours} lines={lines} active={colouring} tool={tool} crayon={crayon}
                onBefore={() => { saveColourStep(); setMessage({ text: "" }); }}
                onMiss={() => { history.current.pop(); setMessage({ text: "That's a line!", small: "tap inside a shape to fill it" }); }} />
              <Pad lines={lines} strokes={paperStrokes} aiStrokes={paperAi} rainbow={aiPen} ink={ink} thick={thick} locked={busy}
                label={mode === "finish"
                  ? "Drawing paper. Draw with a mouse, finger or pen, or pick Need an idea? in the tools."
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
                  <small>or press Choose a photo</small>
                  <small>{PHOTO_PRIVACY}</small>
                  <input type="file" accept="image/*" disabled={busy} onChange={(e) => choosePhoto(e.target.files[0])} />
                </label>
              )}
              {mode === "photo" && step === 2 && <img className="photo" src={photo.src} alt="Your chosen photo" />}
              {showStyle && <Compare key={styled.image} before={photo.src} after={styled.image} style={styled.style} />}
            </div>
          </div>
          {stamp && <p className="stamp" role="status">Ta-da! On the fridge!</p>}
          {/* the hidden chooser behind "Choose a photo" and "New photo" */}
          <input ref={fileInput} type="file" accept="image/*" hidden
            onChange={(e) => { choosePhoto(e.target.files[0]); e.target.value = ""; }} />
        </section>

        <section className="panel" data-flipped={flipped || undefined} aria-busy={busy}>
          <div className="face front" inert={flipped}>{tools()}</div>
          <div className="face back" inert={!flipped}>{hasResults && results()}</div>
        </section>
      </main>
    </div>
  );
}

// ---------------------------------------------------------------------- page

function TopBar({ home, onHome, onStart, muted, onMute }) {
  return (
    <div className="topbar">
      {home ? <button type="button" className="round" aria-label="Home" title="Home" onClick={onHome}><HomeIcon /></button>
        : <button type="button" className="logo" aria-label="Back to start page" onClick={onStart}>Doodle Studio</button>}
      <button type="button" className="round" aria-label="Sound" aria-pressed={!muted} title={muted ? "Sound is off" : "Sound is on"}
        onClick={onMute}>{muted ? <MuteIcon /> : <SoundIcon />}</button>
    </div>
  );
}

export default function App({ categories }) {
  const [scene, setScene] = useState(sceneFromAddress);
  const [muted, setMute] = useState(isMuted);

  useEffect(() => {
    const back = () => setScene(sceneFromAddress());
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);

  useEffect(() => {
    const mode = MODES.find((m) => m.id === scene);
    document.title = mode ? `${mode.label} · Doodle Studio` : "Doodle Studio";
  }, [scene]);

  useEffect(() => {                  // a soft tap for every button (the cards and Start have their own pop)
    const tap = (event) => event.target.closest?.("button:not(.card, .start-button)") && play("tap");
    addEventListener("pointerdown", tap);
    return () => removeEventListener("pointerdown", tap);
  }, []);

  function go(next, replace = false) {
    const address = next === "start" ? "./" : next === "hub" ? "studio" : `studio?mode=${next}`;
    history[replace ? "replaceState" : "pushState"](null, "", address);
    scrollTo(0, 0);
    setScene(next);
  }

  function toggleMute() {
    setMuted(!muted);
    setMute(!muted);
  }

  if (scene === "start") return <Start onStart={() => go("hub")} />;
  return <>
    <TopBar home={scene !== "hub"} onHome={() => go("hub")} onStart={() => go("start")} muted={muted} onMute={toggleMute} />
    {scene === "hub" ? <Hub onOpen={go} /> : <Studio categories={categories} mode={scene} onMode={(m) => go(m, true)} />}
  </>;
}
