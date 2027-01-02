// The drawing is kept as strokes, not as a picture: [[x...], [y...]] with
// coordinates from 0 to 255. This is the format the models were trained on.
export const SIZE = 255;
export const INK = "#3d3a35";      // the user's lines
export const MARKER = "#e87979";   // the AI's lines
// Rainbow mode: each AI stroke takes the next colour. All are at least 3:1 against white paper.
export const RAINBOW = ["#d95f5f", "#c8701c", "#a68512", "#4f9a55", "#3a88c4", "#8a6cc9", "#cf5f9c"];
// The AI pen: true = rainbow, a colour string = that colour, anything else = the coral marker.
export const aiColour = (pen, i) => (pen === true ? RAINBOW[i % RAINBOW.length] : typeof pen === "string" ? pen : MARKER);

// True in the online version, where the server hides Type an idea.
export const HIDE_IDEA = document.getElementById("root").hasAttribute("data-hide-idea");
export const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
export const countPoints = (strokes) => strokes.reduce((sum, [xs]) => sum + xs.length, 0);

// AI lines sometimes leave the page. If so, shrink everything to fit.
export function viewFor(strokes) {
  const xs = strokes.flatMap((stroke) => stroke[0]);
  const ys = strokes.flatMap((stroke) => stroke[1]);
  const left = Math.min(0, ...xs.map((x) => x - 6));
  const top = Math.min(0, ...ys.map((y) => y - 6));
  const right = Math.max(SIZE, ...xs.map((x) => x + 6));
  const bottom = Math.max(SIZE, ...ys.map((y) => y + 6));
  const size = Math.max(right - left, bottom - top);
  return { left: (left + right - size) / 2, top: (top + bottom - size) / 2, size };
}

function drawStroke(context, [xs, ys], color, view) {
  const pixels = context.canvas.width;
  const scale = pixels / view.size;
  const at = (i) => [(xs[i] - view.left) * scale, (ys[i] - view.top) * scale];
  context.strokeStyle = context.fillStyle = color;
  context.lineWidth = pixels / 78;
  context.lineCap = context.lineJoin = "round";
  context.beginPath();
  if (xs.length === 1) {
    context.arc(...at(0), pixels / 156, 0, 7);
    context.fill();
    return;
  }
  context.moveTo(...at(0));
  for (let i = 1; i < xs.length; i += 1) context.lineTo(...at(i));
  context.stroke();
}

// The first `count` points of a stroke. 2.5 means two points and half of the next line.
function firstPart([xs, ys], count) {
  const whole = Math.max(1, Math.floor(count));
  if (whole >= xs.length) return [xs, ys];
  const share = Math.max(0, count - whole);
  const next = (values) => values[whole - 1] + (values[whole] - values[whole - 1]) * share;
  return [[...xs.slice(0, whole), next(xs)], [...ys.slice(0, whole), next(ys)]];
}

// Draw the user's strokes and the first `aiPoints` points of the AI's strokes.
export function drawDoodle(context, strokes, aiStrokes, aiPoints = Infinity, rainbow = false) {
  const view = viewFor([...strokes, ...aiStrokes]);
  context.clearRect(0, 0, context.canvas.width, context.canvas.height);
  strokes.forEach((stroke) => drawStroke(context, stroke, INK, view));
  let left = aiPoints;
  for (const [i, stroke] of aiStrokes.entries()) {
    if (left <= 0) break;
    drawStroke(context, firstPart(stroke, left), aiColour(rainbow, i), view);
    left -= stroke[0].length;
  }
}

export function downloadPng(strokes, choice, rainbow = false, colours = null) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 1024;
  const context = canvas.getContext("2d");
  drawDoodle(context, strokes, choice.ai_strokes, Infinity, rainbow);
  context.globalCompositeOperation = "destination-over";   // colouring, then white paper, behind the lines
  if (colours) context.drawImage(colours, 0, 0, canvas.width, canvas.height);
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  canvas.toBlob((blob) => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `doodle-${choice.category}.png`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
}
