import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef, useState } from "react";
import { flushSync } from "react-dom";

import burst from "./burst.json";
import Doodle from "./Doodle";
import { Rabbit } from "./Friends";
import { PencilIcon } from "./Icons";
import { play } from "./kit";
import { RAINBOW, reducedMotion } from "./strokes";

gsap.registerPlugin(useGSAP);

// Small hand-drawn shapes (40 x 40) mixed with four whole doodles drawn by our own LSTM.
const SHAPES = [
  ["#e8a93a", "M20 4l4.7 10 10.8 1.3-8 7.4 2.1 10.7L20 28l-9.6 5.4 2.1-10.7-8-7.4 10.8-1.3z"],
  ["#e87979", "M20 34C8 26 4 19 4 13.5 4 8.8 7.7 5.5 12 5.5c3.4 0 6.3 2 8 5 1.7-3 4.6-5 8-5 4.3 0 8 3.3 8 8 0 5.5-4 12.5-16 20.5z"],
  ["#5aa9e6", "M20 6a14 14 0 1 1-.1 0z"],
  ["#6bb86f", "M4 24c5-10 9-10 12 0s7 10 12 0 7-10 8-4"],
  ["#e58fb6", "M20 4v10M20 26v10M4 20h10M26 20h10"],
  ["#9b84d6", "M5 30c6-18 16-22 18-14s-8 10-6 2 10-12 18-12"],
];
const PIECES = SHAPES.flatMap((shape, i) => {
  const doodle = Object.entries(burst)[i];
  return i < 4 && doodle ? [shape, doodle] : [shape];
});
const TURNS = [-14, 10, -6, 16, -10, 8, -16, 12, -4, 14];
const IDLE = "inset 0 -5px 0 #e9c457, 0 12px 20px -12px rgba(61, 58, 53, .45)";
const PRESSED = "inset 0 -2px 0 #e9c457, 0 3px 6px -4px rgba(61, 58, 53, .45)";
const around = (box) =>
  `inset(${box.top}px ${innerWidth - box.right}px ${innerHeight - box.bottom}px ${box.left}px round 44px)`;

export default function Start({ onStart }) {
  const page = useRef(null);
  const timeline = useRef(null);
  const [happy, setHappy] = useState(false);
  const { contextSafe } = useGSAP({ scope: page });

  // The real hub is drawn at once and shown through a window the shape of the button, which
  // grows to fill the screen (a View Transition), so the button becomes the next page instead
  // of a blank sheet that is swapped out. Browsers without View Transitions just switch.
  const reveal = (box) => {
    play("swirl");
    if (!document.startViewTransition) return onStart();
    // the reveal is the hub's entrance, so the hub skips its own (two at once stutter on slower laptops)
    document.documentElement.dataset.revealing = "";
    const swap = document.startViewTransition(() => flushSync(onStart));
    swap.finished.finally(() => delete document.documentElement.dataset.revealing);
    swap.ready.then(() => document.documentElement.animate(
      { clipPath: [around(box), "inset(0px 0px 0px 0px round 0px)"] },
      { duration: 650, easing: "cubic-bezier(0.77, 0, 0.175, 1)", pseudoElement: "::view-transition-new(root)" },
    ));
  };

  // About 0.9 s of press and doodle burst, then the reveal above.
  // One press only; any later tap or key skips to the reveal.
  const start = contextSafe((event) => {
    if (timeline.current) return;
    const button = event.currentTarget;
    button.setAttribute("aria-disabled", "true");
    setHappy(true);
    play("tap");
    if (reducedMotion()) {
      timeline.current = gsap.timeline({ onComplete: onStart }).to(page.current, { autoAlpha: 0, duration: 0.3 });
      return;
    }
    const reach = Math.min(innerWidth, innerHeight) * 0.36;
<<<<<<< HEAD
    const box = button.getBoundingClientRect();
=======
    const { top, height } = button.getBoundingClientRect(), middle = top + height / 2;
>>>>>>> 86761a38ad01cc510490c1f787338fffba0c5a3f
    const bits = gsap.utils.toArray(".burst svg");
    const tl = gsap.timeline({ onComplete: () => reveal(button.getBoundingClientRect()) });
    timeline.current = tl;
    tl.set(".float", { animationPlayState: "paused" })
      .to(button, { scale: 0.92, boxShadow: PRESSED, duration: 0.12, ease: "power2.out" })
      .to(button, { scale: 1, boxShadow: IDLE, duration: 0.45, ease: "back.out(2.2)" })
      .to(".start .rabbit", { y: -16, duration: 0.18, ease: "power2.out", yoyo: true, repeat: 1 }, 0.05)
      .to(".start-copy", { autoAlpha: 0, y: -12, duration: 0.3, ease: "power2.in" }, 0.15)
<<<<<<< HEAD
      // with the words gone the button would sit low, so it glides to the middle of the window
      .to(".launch", { y: innerHeight / 2 - (box.top + box.height / 2), duration: 0.5, ease: "power2.inOut" }, 0.15);
=======
      .to(".launch", { y: innerHeight * 0.48 - middle, duration: 0.5, ease: "power2.inOut" }, 0.3);
>>>>>>> 86761a38ad01cc510490c1f787338fffba0c5a3f
    bits.forEach((bit, i) => {
      const angle = (i / bits.length) * Math.PI * 2 - Math.PI / 2 + (i % 2 ? 0.16 : -0.08);
      const far = reach * (i % 2 ? 0.8 : 1);
      tl.fromTo(bit, { x: 0, y: 0, scale: 0.3, rotation: 0, autoAlpha: 0 }, {
        x: Math.cos(angle) * far * 1.3, y: Math.sin(angle) * far, scale: 1, rotation: TURNS[i % TURNS.length],
        autoAlpha: 1, duration: 0.5, ease: "back.out(1.4)",
      }, 0.12 + i * 0.03)
        .fromTo(bit.querySelectorAll("polyline, path"), { strokeDashoffset: 1 },
          { strokeDashoffset: 0, duration: 0.45, stagger: 0.03, ease: "power1.inOut" }, 0.14 + i * 0.03);
    });
  });

  const skip = () => timeline.current?.progress(1);
  return (
    <div className="start" ref={page} onPointerDown={skip} onKeyDown={(e) => e.key !== "Tab" && skip()}>
      <div className="start-copy">
        <h1>Doodle Studio</h1>
        <p>Draw, doodle and dream up pictures with a friendly AI.</p>
      </div>

      <div className="launch">
        <div className="burst" aria-hidden="true">
          {PIECES.map(([key, value], i) => typeof value === "string"
            ? <svg key={key + i} className="bit" viewBox="0 0 40 40"><path d={value} pathLength="1" fill="none" stroke={key} strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round" /></svg>
            : <Doodle key={key} aiStrokes={value} colour={RAINBOW[i % RAINBOW.length]} className="doodle" />)}
        </div>
        <div className="float">
          <Rabbit happy={happy} />
          <button type="button" className="eraser main-action start-button" onClick={start}>
            <PencilIcon /> Start creating
          </button>
        </div>
      </div>
    </div>
  );
}
