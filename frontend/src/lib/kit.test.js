// Run with: node --test frontend/src/lib/kit.test.js
import assert from "node:assert/strict";
import test from "node:test";

import { addToFridge, isMuted, loadFridge, removeFromFridge, setMuted, stars } from "./kit.js";

function fakeStore() {
  const data = {};
  return { failures: 0, getItem: (key) => data[key] ?? null,
    setItem(key, value) {
      if (this.failures > 0) { this.failures -= 1; throw new Error("QuotaExceededError"); }
      data[key] = value;
    } };
}

test("stars", () => {
  assert.equal(stars(0.3), 1);
  assert.equal(stars(0.6), 2);
  assert.equal(stars(0.95), 3);
});

test("the fridge keeps the newest 12", () => {
  const store = fakeStore();
  for (let i = 0; i < 13; i += 1) addToFridge(`png${i}`, store);
  const items = loadFridge(store);
  assert.equal(items.length, 12);
  assert.equal(items[0].png, "png12");
  assert.equal(removeFromFridge(items[0].id, store)[0].png, "png11");
});

test("a full store drops old drawings instead of throwing", () => {
  const store = fakeStore();
  addToFridge("old1", store);
  addToFridge("old2", store);
  store.failures = 2;
  const items = addToFridge("new", store);
  assert.equal(items[0].png, "new");
  assert.equal(loadFridge(store)[0].png, "new");
});

test("bad data reads as an empty fridge", () => {
  const store = fakeStore();
  store.setItem("doodle-fridge", "not json");
  assert.deepEqual(loadFridge(store), []);
});

test("mute is remembered", () => {
  const store = fakeStore();
  assert.equal(isMuted(store), false);
  setMuted(true, store);
  assert.equal(isMuted(store), true);
});

test("removing the last drawing also removes it from storage", () => {
  const store = fakeStore();
  const [item] = addToFridge("only", store);
  assert.deepEqual(removeFromFridge(item.id, store), []);
  assert.deepEqual(loadFridge(store), []);
});
