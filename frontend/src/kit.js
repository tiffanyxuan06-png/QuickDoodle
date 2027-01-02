// Small helpers with no React in them: confidence stars, the fridge of saved drawings, and soft sounds.
// `store` is localStorage in the app and a fake in kit.test.js.

const FRIDGE = "doodle-fridge";
const MUTED = "doodle-muted";
const FRIDGE_SIZE = 12;

export const stars = (prob) => (prob < 0.5 ? 1 : prob < 0.8 ? 2 : 3);

export function loadFridge(store = globalThis.localStorage) {
  try {
    const items = JSON.parse(store.getItem(FRIDGE));
    return Array.isArray(items) ? items : [];
  } catch {
    return [];
  }
}

// Save the list; when storage is full, drop the oldest drawings until it fits. Never throws.
function keep(items, store) {
  let list = items;
  do {                               // an empty list is saved too, so the last drawing can be removed
    try {
      store.setItem(FRIDGE, JSON.stringify(list));
      return list;
    } catch {
      // full (or blocked): try again with one fewer
    }
    list = list.slice(0, -1);
  } while (list.length);
  return [];
}

export function addToFridge(png, store = globalThis.localStorage) {
  const item = { id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, png, at: Date.now() };
  return keep([item, ...loadFridge(store)].slice(0, FRIDGE_SIZE), store);
}

export const removeFromFridge = (id, store = globalThis.localStorage) =>
  keep(loadFridge(store).filter((item) => item.id !== id), store);

export function isMuted(store = globalThis.localStorage) {
  try {
    return store.getItem(MUTED) === "1";
  } catch {
    return false;
  }
}

export function setMuted(on, store = globalThis.localStorage) {
  try {
    store.setItem(MUTED, on ? "1" : "0");
  } catch {
    // blocked storage: mute still works until the page reloads
  }
}

// Soft synthesised sounds, so there are no audio files to load or license.
const SOUNDS = {
  tap: [[660, 0, 0.06]],
  pop: [[520, 0, 0.08], [880, 0.06, 0.1]],
  tada: [[523, 0, 0.12], [659, 0.1, 0.12], [784, 0.2, 0.26]],
  swirl: [[330, 0, 0.1], [440, 0.08, 0.1], [587, 0.16, 0.1], [784, 0.24, 0.18]],
};
let audio = null;

export function play(name) {
  const Context = globalThis.AudioContext ?? globalThis.webkitAudioContext;
  if (!Context || isMuted() || !SOUNDS[name]) return;
  audio ??= new Context();
  const now = audio.currentTime;
  for (const [frequency, at, length] of SOUNDS[name]) {
    const tone = audio.createOscillator();
    const volume = audio.createGain();
    tone.type = "triangle";
    tone.frequency.value = frequency;
    volume.gain.setValueAtTime(0.0001, now + at);
    volume.gain.exponentialRampToValueAtTime(0.12, now + at + 0.015);
    volume.gain.exponentialRampToValueAtTime(0.0001, now + at + length);
    tone.connect(volume).connect(audio.destination);
    tone.start(now + at);
    tone.stop(now + at + length + 0.02);
  }
}
