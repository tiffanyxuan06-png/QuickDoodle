// Colouring in, like a colouring book. Colours live on their own canvas under the lines,
// so crayon never covers the drawing.
export const CRAYONS = [
  ["Red", "#e03131"], ["Orange", "#ee6c00"], ["Yellow", "#f5b800"], ["Green", "#2f9e44"], ["Blue", "#1c7ed6"], ["Purple", "#8e44d8"],
];
// The extra colours behind "More": more basics, then soft ones, dark ones, and skin, white and black.
export const MORE_CRAYONS = [
  ["Pink", "#e64980"], ["Brown", "#8d5524"], ["Teal", "#0c9a8d"], ["Lime", "#74a80f"], ["Sky", "#22a7d8"], ["Grey", "#868e96"],
  ["Soft red", "#ff8787"], ["Soft orange", "#ffa94d"], ["Soft green", "#69c97b"], ["Soft blue", "#74b9f5"], ["Soft purple", "#b794ef"], ["Soft pink", "#f58fb8"],
  ["Dark red", "#9b1c1c"], ["Dark orange", "#b04a00"], ["Dark green", "#1b6b2f"], ["Dark blue", "#154a8a"], ["Dark purple", "#5b2a91"], ["Dark pink", "#a61e4d"],
  ["Soft yellow", "#f9d976"], ["Peach", "#ffd0b0"], ["Light brown", "#c29271"], ["Light grey", "#c4beb5"], ["White", "#ffffff"], ["Black", "#2b2926"],
];
// The AI pen has the same colours, but not white: white lines would be invisible on the paper.
export const MORE_PENS = MORE_CRAYONS.map((crayon) => (crayon[0] === "White" ? ["Gold", "#c99700"] : crayon));
const GAP = 3;   // doodle lines often do not quite meet; paint will not leak through gaps this small

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [n >> 16, (n >> 8) & 255, n & 255];
}

// Walls: every pixel with a line on it, made GAP pixels fatter in each direction.
function walls(lines) {
  const { width: w, height: h } = lines;
  const ink = lines.getContext("2d").getImageData(0, 0, w, h).data;
  let wall = new Uint8Array(w * h);
  for (let i = 0; i < wall.length; i += 1) wall[i] = ink[i * 4 + 3] > 40 ? 1 : 0;
  for (const [dx, dy] of [[1, 0], [0, 1]]) {          // grow along x, then along y
    const grown = new Uint8Array(w * h);
    for (let y = 0; y < h; y += 1) {
      for (let x = 0; x < w; x += 1) {
        if (!wall[y * w + x]) continue;
        for (let d = -GAP; d <= GAP; d += 1) {
          const nx = x + d * dx, ny = y + d * dy;
          if (nx >= 0 && nx < w && ny >= 0 && ny < h) grown[ny * w + nx] = 1;
        }
      }
    }
    wall = grown;
  }
  return wall;
}

// Fill the shape around (x, y) on the colour canvas. Returns false if (x, y) is on a line.
export function fill(lines, colours, x, y, hex) {
  const { width: w, height: h } = colours;
  const wall = walls(lines);
  const start = Math.round(y) * w + Math.round(x);
  if (wall[start]) return false;
  const inside = new Uint8Array(w * h);
  const stack = new Int32Array(w * h);
  let top = 0;
  stack[top++] = start;
  inside[start] = 1;
  while (top) {
    const i = stack[--top];
    const px = i % w;
    for (const j of [px > 0 ? i - 1 : -1, px < w - 1 ? i + 1 : -1, i - w, i + w]) {
      if (j >= 0 && j < w * h && !inside[j] && !wall[j]) {
        inside[j] = 1;
        stack[top++] = j;
      }
    }
  }
  // Paint a little past the edge of the shape, under the line, so no white rim is left.
  const context = colours.getContext("2d");
  const image = context.getImageData(0, 0, w, h);
  const [r, g, b] = hexToRgb(hex);
  const reach = GAP + 2;
  for (let i = 0; i < inside.length; i += 1) {
    if (!inside[i]) continue;
    const px = i % w, py = (i - px) / w;
    const edge = !inside[i - 1] || !inside[i + 1] || !inside[i - w] || !inside[i + w];
    const spread = edge ? reach : 0;
    for (let dy = -spread; dy <= spread; dy += 1) {
      for (let dx = -spread; dx <= spread; dx += 1) {
        const nx = px + dx, ny = py + dy;
        if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
        const k = (ny * w + nx) * 4;
        image.data[k] = r; image.data[k + 1] = g; image.data[k + 2] = b; image.data[k + 3] = 255;
      }
    }
  }
  context.putImageData(image, 0, 0);
  return true;
}
