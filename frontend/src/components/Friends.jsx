// The small characters around the page. Each is a few flat shapes and two dot eyes.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";

import { reducedMotion } from "../lib/strokes";

const SMILE = "M50.6 47.1C50.6 54.5 60.5 54.5 60.8 47.7C61.1 54.5 71.1 54.5 71.1 47.1";
const MOUTHS = {
  hello: SMILE,
  happy: SMILE,
  thinking: "M57 51h7.6",
  unsure: "M53 51.5q3.9-3.5 7.8 0t7.8 0",
  oops: "M58.2 52a2.6 3 0 1 0 5.2 0a2.6 3 0 1 0-5.2 0",
};

function useBlink(eyes, awake = true) {
  useGSAP(() => {
    if (!awake || reducedMotion()) return;
    gsap.timeline({ repeat: -1, repeatDelay: 4.5, delay: gsap.utils.random(1, 4) })
      .to(eyes.current, { scaleY: 0.1, transformOrigin: "50% 50%", duration: 0.09, yoyo: true, repeat: 1 });
  }, { dependencies: [awake], revertOnUpdate: true });
}

// The hamster looks over the top of the paper and reacts to what happens.
export function Hamster({ mood }) {
  const body = useRef(null);
  const eyes = useRef(null);
  useBlink(eyes);

  useGSAP(() => {
    if (reducedMotion()) return;
    const hamster = body.current;
    gsap.set(hamster, { transformOrigin: "50% 100%" });
    if (mood === "hello") {           // now and then it ducks and peeks out again
      gsap.timeline({ repeat: -1, repeatDelay: 9, delay: 6 })
        .to(hamster, { y: 42, duration: 0.7, ease: "sine.inOut" })
        .to(hamster, { y: 0, duration: 0.9, ease: "back.out(1.4)" }, "+=0.9");
    } else if (mood === "thinking") {
      gsap.fromTo(hamster, { rotation: -4 }, { rotation: 4, duration: 0.9, ease: "sine.inOut", yoyo: true, repeat: -1 });
    } else if (mood === "happy") {
      gsap.to(hamster, { y: -14, duration: 0.32, ease: "sine.out", yoyo: true, repeat: 3 });
    } else {
      gsap.to(hamster, { rotation: 9, duration: 0.6, ease: "back.out(2)" });
    }
  }, { dependencies: [mood], revertOnUpdate: true });

  return (
    <svg className="hamster" viewBox="0 0 120 72" aria-hidden="true">
      <g ref={body}>
        <g fill="#fdc770"><circle cx="31.9" cy="12.9" r="12.9" /><circle cx="91.6" cy="12.9" r="12.9" /></g>
        <g fill="#fda587"><circle cx="31.9" cy="13.2" r="7.8" /><circle cx="91.6" cy="13.2" r="7.8" /></g>
        <path d="M0 55C0 28 28 8.8 61 8.8S120 28 120 55C120 64 114 72 110 92H10C6 72 0 64 0 55z" fill="#fdc770" />
        <path d="M0 55.7C2 45 11 39 21.3 39C28 39 33 41.5 36.1 44.4C48 43.5 54.5 34 58.7 24.1Q61 20.3 63.5 24.1C67.5 34 74 43.5 85.4 44.4C89 41.5 94 39 100.3 39C110 39 118 45 120 54.5C120 64 114 72 110 92H10C6 72 0 64 0 55.7z" fill="#fff4e2" />
        <g fill="#fbc1ae"><ellipse cx="27.6" cy="46.7" rx="5.7" ry="3.7" /><ellipse cx="93.7" cy="46.7" rx="5.7" ry="3.7" /></g>
        <g ref={eyes} fill="#3d3a35">
          <circle cx="38.7" cy="37.5" r="4.2" />
          <circle cx="83" cy="37.5" r="4.2" />
        </g>
        {mood === "happy" && <path d="M55.6 51.6C56 60 65.6 60 66 51.6C63 52.4 61 50 60.8 48C60.6 50 58.6 52.4 55.6 51.6z" fill="#e87979" />}
        <path d="M56.7 42.4C56.7 41 58.5 40.8 60.8 40.8S64.9 41 64.9 42.4C64.9 44 62 46.9 60.8 46.9S56.7 44 56.7 42.4z" fill="#ffae92" />
        <path d={MOUTHS[mood]} fill="none" stroke="#3d3a35" strokeWidth="1.8" strokeLinecap="round" />
      </g>
    </svg>
  );
}

// The hamster's paws hold the edge of the paper, so they are drawn in front of it.
export function Paws() {
  return (
    <svg className="hamster" viewBox="0 0 120 72" aria-hidden="true">
      <g fill="#ffae92"><ellipse cx="29.7" cy="71" rx="9.3" ry="6.4" /><ellipse cx="88.4" cy="71" rx="9.3" ry="6.4" /></g>
      <path d="M26.6 72.5v3M32.8 72.5v3M85.3 72.5v3M91.5 72.5v3" stroke="#ff8c70" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

// The chick sleeps on the desk until there are pictures to look at.
export function Chick({ awake }) {
  const body = useRef(null);
  const eyes = useRef(null);
  useBlink(eyes, awake);

  useGSAP(() => {
    if (reducedMotion()) return;
    gsap.set(body.current, { transformOrigin: "50% 100%" });
    if (awake) {
      gsap.to(body.current, { y: -10, duration: 0.28, delay: 0.5, ease: "sine.out", yoyo: true, repeat: 3 });
    } else {                          // slow breathing
      gsap.to(body.current, { scaleY: 0.95, scaleX: 1.02, duration: 1.8, ease: "sine.inOut", yoyo: true, repeat: -1 });
    }
  }, { dependencies: [awake], revertOnUpdate: true });

  return (
    <svg className="chick" viewBox="0 0 80 74" aria-hidden="true">
      <g ref={body}>
        <path d="M41 6c19 0 32 17 33 39 1 20-10 29-34 29S5 64 7 44C9 22 22 6 41 6z" fill="#f9d976" />
        <path d="M36 36q5-4 10 0l-5 7z" fill="#f5a493" />
        {awake ? (
          <g ref={eyes} fill="#3d3a35">
            <circle cx="26" cy="33" r="3" />
            <circle cx="56" cy="33" r="3" />
          </g>
        ) : (
          <path d="M21 33q5 4 10 0M51 33q5 4 10 0" fill="none" stroke="#3d3a35" strokeWidth="2.6" strokeLinecap="round" />
        )}
      </g>
    </svg>
  );
}

// The rabbit leans out from behind the paper only when a drawing is finished (see .rabbit in style.css).
export function Rabbit({ out, happy }) {
  const eyes = useRef(null);
  useBlink(eyes, out && !happy);
  return (
    <svg className={out ? "rabbit out" : "rabbit"} viewBox="0 12 100 104" aria-hidden="true">
      <g fill="#e6b896"><ellipse cx="33" cy="33" rx="9.5" ry="20" transform="rotate(-10 33 33)" /><ellipse cx="67" cy="33" rx="9.5" ry="20" transform="rotate(10 67 33)" /></g>
      <g fill="#fda587"><ellipse cx="33" cy="35" rx="4.8" ry="14" transform="rotate(-10 33 35)" /><ellipse cx="67" cy="35" rx="4.8" ry="14" transform="rotate(10 67 35)" /></g>
      <path d="M4 84C4 58 24 46 50 46S96 58 96 84C96 104 78 116 50 116S4 104 4 84z" fill="#e6b896" />
      <ellipse cx="50" cy="88" rx="23" ry="15" fill="#fff4e2" />
      <g fill="#fba894"><ellipse cx="17" cy="86" rx="6" ry="4" /><ellipse cx="83" cy="86" rx="6" ry="4" /></g>
      {happy
        ? <path d="M22 77q6-8 12 0M66 77q6-8 12 0" fill="none" stroke="#3d3a35" strokeWidth="3.6" strokeLinecap="round" />
        : <g ref={eyes} fill="#3d3a35"><circle cx="28" cy="75" r="4.8" /><circle cx="72" cy="75" r="4.8" /></g>}
      <path d="M45.5 79.5q4.5-2 9 0q-1 4.5-4.5 5.5q-3.5-1-4.5-5.5z" fill="#e87979" />
      <path d="M41 86.5C41 93 49.5 93 50 86.5C50.5 93 59 93 59 86.5" fill="none" stroke="#3d3a35" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

// Its paws take hold of the edge first, in front of the mat, and then the head follows slowly.
export function RabbitPaws({ out }) {
  return (
    <svg className={out ? "rabbit-paws out" : "rabbit-paws"} viewBox="0 0 20 96" aria-hidden="true">
      {[82, 97].map((y) => (
        <g key={y}>
          <ellipse cx="10" cy={y} rx="9" ry="6.6" fill="#fbdcc4" />
          <path d={`M12 ${y - 2.4}h4M12 ${y + 2.4}h4`} stroke="#dfa27e" strokeWidth="1.5" strokeLinecap="round" />
        </g>
      ))}
    </svg>
  );
}
