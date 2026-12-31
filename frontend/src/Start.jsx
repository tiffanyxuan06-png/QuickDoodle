import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";

import burst from "./burst.json";
import Doodle from "./Doodle";
import { Hamster } from "./Friends";
import { IdeaIcon, PencilIcon, PhotoIcon } from "./Icons";
import starters from "./starters.json";
import { RAINBOW, reducedMotion } from "./strokes";

gsap.registerPlugin(useGSAP);

// Whole doodles drawn by our own LSTM (one per category), released by the Start button.
const ANIMALS = Object.entries(burst);

const NOTES = [
  { mode: "finish", label: "Finish my half", icon: PencilIcon, strokes: starters.cat },
  { mode: "photo", label: "Photo to doodle", icon: PhotoIcon, ai: burst.house },
  { mode: "prompt", label: "Type an idea", icon: IdeaIcon, ai: burst.butterfly },
];

export default function Start({ onStart }) {
  const page = useRef(null);
  const leaving = useRef(false);
  const { contextSafe } = useGSAP({ scope: page });

  // The one big moment: the button squishes, our model's doodles burst out and draw themselves,
  // then the start page clears away and the studio takes over.
  const start = contextSafe((mode) => {
    if (leaving.current) return;
    leaving.current = true;
    if (reducedMotion()) {
      onStart(mode);
      return;
    }
    const reach = Math.min(innerWidth, innerHeight) * 0.42;
    const timeline = gsap.timeline({ onComplete: () => onStart(mode) });
    timeline
      .to(".start-button", { scaleX: 1.14, scaleY: 0.8, duration: 0.12, ease: "power2.out" })
      .to(".start-button", { scaleX: 1, scaleY: 1, duration: 0.7, ease: "elastic.out(1, 0.35)" })
      .to(".start .hamster", { y: -26, duration: 0.22, ease: "power2.out", yoyo: true, repeat: 1 }, 0);
    gsap.utils.toArray(".burst svg").forEach((animal, i) => {
      const angle = (i / ANIMALS.length) * Math.PI * 2 - Math.PI / 2 + gsap.utils.random(-0.18, 0.18);
      const distance = reach * gsap.utils.random(0.8, 1.15);
      timeline
        .fromTo(animal, { x: 0, y: 0, scale: 0.15, rotation: 0, autoAlpha: 0 }, {
          x: Math.cos(angle) * distance * 1.35, y: Math.sin(angle) * distance, scale: 1,
          rotation: gsap.utils.random(-16, 16), autoAlpha: 1, duration: 0.95, ease: "back.out(1.5)",
        }, 0.12 + i * 0.045)
        .fromTo(animal.querySelectorAll("polyline"), { strokeDashoffset: 1 },
          { strokeDashoffset: 0, duration: 0.65, stagger: 0.04, ease: "power1.inOut" }, 0.22 + i * 0.045);
    });
    timeline
      .to(".start-copy, .notes, .start-foot", { autoAlpha: 0, y: -14, duration: 0.35, ease: "power2.in" }, 1.05)
      .to(".burst svg", { scale: 1.5, autoAlpha: 0, filter: "blur(3px)", duration: 0.5, ease: "power2.in", stagger: 0.025 }, 1.65)
      .to(".start-button", { scale: 0.6, autoAlpha: 0, duration: 0.35, ease: "power2.in" }, 1.7);
  });

  return (
    <div className="start" ref={page}>
      <div className="start-copy">
        <h1>Doodle Studio</h1>
        <p>Draw half and let the AI finish it, turn a photo into pen lines, or type an idea and watch it draw itself in colour.</p>
      </div>

      <div className="launch">
        <div className="burst" aria-hidden="true">
          {ANIMALS.map(([name, strokes], i) => (
            <Doodle key={name} aiStrokes={strokes} colour={RAINBOW[i % RAINBOW.length]} className="doodle" />
          ))}
        </div>
        <Hamster mood="hello" />
        <button type="button" className="eraser main-action start-button" onClick={() => start("finish")}>
          Start doodling
        </button>
      </div>

      <ul className="notes" aria-label="Or jump straight to">
        {NOTES.map(({ mode, label, icon: Icon, strokes, ai }) => (
          <li key={mode}>
            <button type="button" onClick={() => start(mode)}>
              <Doodle strokes={strokes} aiStrokes={ai} rainbow />
              <span><Icon />{label}</span>
            </button>
          </li>
        ))}
      </ul>

      <p className="start-foot">Every animal that jumps out of the button was drawn by our own model, trained on Google&rsquo;s Quick, Draw! doodles.</p>
    </div>
  );
}
