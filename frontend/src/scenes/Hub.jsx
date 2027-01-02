import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef, useState } from "react";

import burst from "../data/burst.json";
import Doodle from "../components/Doodle";
import { Chick, Hamster, Rabbit } from "../components/Friends";
import { IdeaIcon, PencilIcon, PhotoIcon } from "../components/Icons";
import { loadFridge, play, removeFromFridge } from "../lib/kit";
import starters from "../data/starters.json";
import { OWN_MODEL_ONLY, reducedMotion } from "../lib/strokes";

const CARDS = [
  { mode: "finish", label: "Finish my half", say: "I finish your drawings!", icon: PencilIcon, friend: <Hamster mood="hello" />, strokes: starters.cat },
  { mode: "photo", label: "Photo to doodle", say: "I turn photos into doodles!", icon: PhotoIcon, friend: <Rabbit out />, ai: burst.house },
  { mode: "prompt", label: "Type an idea", say: "Tell me what to draw!", icon: IdeaIcon, friend: <Chick awake />, ai: burst.butterfly },
];

export default function Hub({ onOpen }) {
  const page = useRef(null);
  const opening = useRef(false);
  const grownUps = useRef(null);
  const [fridge, setFridge] = useState(loadFridge);
  const [looking, setLooking] = useState(null);       // the fridge drawing shown big
  const { contextSafe } = useGSAP(() => {
    if (reducedMotion() || "revealing" in document.documentElement.dataset) return;
    gsap.from([".hub-title", ".sparkles"], { y: 12, autoAlpha: 0, duration: 0.45, stagger: 0.08, ease: "power2.out" });
    gsap.from(".stand", { y: 60, autoAlpha: 0, duration: 0.7, stagger: 0.1, ease: "back.out(1.5)" });
    gsap.from(".fridge", { x: 40, autoAlpha: 0, duration: 0.6, delay: 0.25, ease: "power3.out" });
  }, { scope: page });

  // The card grows towards the viewer, like walking into that mascot's notebook.
  const open = contextSafe((mode, card) => {
    if (opening.current) return;
    opening.current = true;
    play("pop");
    if (reducedMotion()) return onOpen(mode);
    gsap.to(card.closest(".stand"), { scale: 1.25, autoAlpha: 0, duration: 0.35, ease: "power2.in", onComplete: () => onOpen(mode) });
  });

  function remove(id) {
    setFridge(removeFromFridge(id));
    setLooking(null);
  }

  return (
    <div className="hub" ref={page}>
      <svg className="sparkles" viewBox="0 0 1280 720" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <path d="M104 136l9 18 20 3-15 13 4 20-18-10-18 10 4-20-15-13 20-3z" stroke="#8cc4ee" fill="#dcefff" />
        <path d="M66 196l-12 8M80 204l-10 12" stroke="#8cc4ee" />
        <path d="M1196 590l8 17 19 3-14 13 3 19-16-9-17 9 3-19-14-13 19-3z" stroke="#f6b73c" fill="#fff3c9" />
        <path d="M1150 196c16-14 38-8 40 8 2 14-18 18-20 6-2-12 22-18 34-4" stroke="#a8d08d" />
        <path d="M300 116l16 14M296 140h22" stroke="#f9c74f" />
        <path d="M340 676c14-10 28-10 40 0s26 10 40 0" stroke="#f4a896" />
        <path d="M1090 680c20-14 40 6 60-8s40 6 60-8" stroke="#8cc4ee" />
      </svg>
      <h1 className="hub-title">What shall we make?</h1>

      <ul className="stands">
        {CARDS.map(({ mode, label, say, icon: Icon, friend, strokes, ai }) => (
          <li key={mode} className={`stand stand-${mode}`}>
            <div className="friend-peek">{friend}</div>
            <button type="button" className="card" onClick={(e) => open(mode, e.currentTarget)}>
              <Doodle strokes={strokes} aiStrokes={ai} rainbow />
              <strong><Icon />{label}</strong>
              <small>{say}</small>
            </button>
            {/* the same soft paws as the rabbit on the studio pages, holding the card edge */}
            <svg className="paws" viewBox="0 0 100 16" aria-hidden="true">
              {[30, 70].map((x) => (
                <g key={x}><ellipse cx={x} cy="8" rx="9" ry="6.6" /><path d={`M${x - 2.4} 10v4M${x + 2.4} 10v4`} /></g>
              ))}
            </svg>
          </li>
        ))}
      </ul>

      <section className="fridge" aria-labelledby="fridge-title">
        <svg className="fridge-rings" viewBox="0 0 230 44" aria-hidden="true">
          {[20, 66, 112, 158, 204].map((x) => <path key={x} d={`M${x} 36V14a9 9 0 0 1 18 0`} />)}
        </svg>
        <h2 id="fridge-title">My fridge</h2>
        {fridge.length ? (<>
          <p>Your last 12 drawings</p>
          <ul>
            {fridge.map((item, i) => (
              <li key={item.id} style={{ "--tilt": `${(i % 3) - 1}deg` }}>
                <button type="button" onClick={() => setLooking(item)} aria-label={`Drawing ${i + 1}, see it big`}>
                  <img src={item.png} alt="" />
                </button>
              </li>
            ))}
          </ul>
        </>) : <p>Your drawings go here! Press Save after you make one.</p>}
      </section>

      <button type="button" className="grown-ups" onClick={() => grownUps.current.showModal()}>
        <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.6 2.7-6 6-6s6 2.4 6 6" /><circle cx="17" cy="9" r="2.5" /><path d="M16 14.2c3 .2 5 2.4 5 5.3" /></svg>
        For grown-ups
      </button>

      {looking && (
        <dialog className="about big-look" open aria-label="Your drawing"
          onKeyDown={(e) => e.key === "Escape" && setLooking(null)}>
          <img src={looking.png} alt="Your saved drawing" />
          <div className="row">
            <button type="button" className="eraser" onClick={() => remove(looking.id)}>Remove</button>
            <button type="button" className="eraser main-action" autoFocus onClick={() => setLooking(null)}>Close</button>
          </div>
        </dialog>
      )}

      <dialog className="about" ref={grownUps} aria-labelledby="grown-ups-title">
        <h2 id="grown-ups-title">For grown-ups</h2>
        <p><b>How the AI works.</b> Finish my half uses our own LSTM, trained on Google&rsquo;s Quick, Draw! doodles
          of nine things (apple, cat, dog, fish, flower, house, butterfly, car, tree). A CNN classifier makes the live
          guess; the stars show how sure it is (1 star under 50%, 2 stars under 80%, 3 stars above). Photo to doodle
          traces the photo&rsquo;s edges (XDoG), or with a ready-made network, Informative Drawings by
          Chan et al. (MIT licence), for AI lines and AI sketch.{OWN_MODEL_ONLY
            ? <> Type an idea also uses our own LSTM. It draws only those nine things, without extra details such as hats or colours.</>
            : <> Typed ideas use Google&rsquo;s Gemini online AI.</>}</p>
        <p><b>Privacy.</b> Drawings and photos are sent to our server to make the pictures. We do not save them there.
          {OWN_MODEL_ONLY && <> Ideas you type are also sent to our server, and we do not save them.</>}{" "}
          Colouring in happens in your browser. If you press Save to my fridge, the picture is kept only in this
          browser, on this device: the last 12, until you remove them. Anyone who uses this browser can see them.
          {!OWN_MODEL_ONLY && <> On the laptop version, our server is this computer. On the website, it is Vercel. Ideas you type are sent to
            Google&rsquo;s Gemini to make the picture; this app does not keep them. Some unsafe words are blocked before
            anything is sent.</>}</p>
        <p>Trained on Quick, Draw! by Google, CC BY 4.0. The half-drawing ideas come from its test drawings, which the
          AI did not see during training.</p>
        <form method="dialog"><button className="eraser main-action">Close</button></form>
      </dialog>
    </div>
  );
}
