import { INK, aiColour, viewFor } from "../lib/strokes";

const NO_LINES = [];

// A small drawing as SVG: the user's lines in ink, the AI's lines in the AI pen, rainbow, or one `colour`.
export default function Doodle({ strokes = NO_LINES, aiStrokes = NO_LINES, rainbow = false, colour, ink = INK, className = "doodle" }) {
  const view = viewFor([...strokes, ...aiStrokes]);
  const line = (ink, i, [xs, ys]) => (
    <polyline key={i} stroke={ink} strokeWidth={view.size / 40} pathLength="1" style={{ "--order": i }}
      points={(xs.length > 1 ? xs : [xs[0], xs[0]]).map((x, j) => `${x},${ys[j] ?? ys[0]}`).join(" ")} />
  );
  return (
    <svg className={className} viewBox={`${view.left} ${view.top} ${view.size} ${view.size}`} aria-hidden="true">
      {strokes.map((stroke, i) => line(ink, i, stroke))}
      <g className="ai-lines">{aiStrokes.map((stroke, i) => line(colour ?? aiColour(rainbow, i), i, stroke))}</g>
    </svg>
  );
}
