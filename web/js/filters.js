// All 17 MineFace Web live camera & photobooth filters (zero-allocation 60 FPS HTML5 Canvas, desktop-matched scale).

import { Assets } from "./assets.js";

export const PHOTOBOOTH_FILTERS = Object.freeze([
  ["none", "None"],
  ["pig_face", "Pig Face"],
  ["diamond_helmet", "Diamond Helmet"],
  ["netherite_helmet", "Netherite Helmet"],
  ["golden_helmet", "Golden Helmet"],
  ["enderman_eyes", "Ender Aura"],
  ["creeper_mask", "Creeper Hood"],
  ["axolotl_cute", "Axolotl Frills"],
  ["bee_flower", "Honey Bee"],
  ["warm_film", "Kodak Film"],
  ["dreamy_glow", "Soft Dreamy"],
  ["cyber_neon", "Cyber Neon"],
  ["golden_hour", "Golden Hour"],
  ["bw_noir", "B&W Noir"],
  ["retro_vhs", "Retro VHS"],
  ["pixel_8bit", "8-Bit Arcade"],
  ["nether_glow", "Nether Ember"],
]);

const spriteCache = new Map();
const beeSmoothPos = new Map();

// Reusable offscreen scratch canvases (ZERO per-frame DOM allocations!)
const scratchSmall = document.createElement("canvas");
const scratchSmallCtx = scratchSmall.getContext("2d");

function makePixelSprite(grid, palette, mirrorX = false) {
  const h = grid.length;
  const w = grid[0].length;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  for (let r = 0; r < h; r++) {
    for (let col = 0; col < w; col++) {
      const ch = grid[r][col];
      const fill = palette[ch];
      if (fill) {
        ctx.fillStyle = fill;
        ctx.fillRect(mirrorX ? w - 1 - col : col, r, 1, 1);
      }
    }
  }
  return c;
}

function extractVanillaHelmet(imgKey, hasCheekGuards) {
  const img = Assets.images[imgKey];
  if (!img) return null;
  const rows = hasCheekGuards ? 10 : 7;
  const c = document.createElement("canvas");
  c.width = 10;
  c.height = rows;
  const ctx = c.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(img, 7, 6, 10, rows, 0, 0, 10, rows);
  ctx.clearRect(0, 0, 1, 2);
  ctx.clearRect(9, 0, 1, 2);
  return c;
}

function buildVanillaBeeFrame(wingPhase) {
  const tex = Assets.images.bee;
  if (!tex) return null;
  const c = document.createElement("canvas");
  c.width = 72;
  c.height = 64;
  const ctx = c.getContext("2d");
  ctx.imageSmoothingEnabled = false;

  const fx = 12;
  const fy = 26;
  const fw = 28;
  const fh = 28;
  const dx = 22;
  const dy = -10;
  const wDy = Math.round(-6 + wingPhase * 4.5);
  const w2Dy = Math.round(-1 + wingPhase * 5.0);

  // Back wing (vanilla UV [8..15, 18..24])
  ctx.save();
  ctx.globalAlpha = 0.92;
  ctx.drawImage(tex, 8, 18, 7, 6, fx + 16, fy - 16 + wDy, 22, 16);
  ctx.restore();

  // Tiny vanilla legs
  ctx.fillStyle = "#30222E";
  ctx.fillRect(fx + 14, fy + fh - 1, 3, 6);
  ctx.fillRect(fx + 26, fy + fh - 5, 3, 6);
  ctx.fillRect(fx + 36, fy + fh - 9, 3, 6);

  // Top striped body
  ctx.save();
  ctx.transform(1, 0, (dx / -dy) * -0.5, 0.45, fx + 11, fy - 10);
  ctx.drawImage(tex, 10, 0, 7, 10, 0, 0, fw, 22);
  ctx.restore();

  // Right striped side face (0.84 shade)
  ctx.save();
  ctx.transform(1, dy / dx, 0, 1, fx + fw, fy);
  ctx.drawImage(tex, 17, 10, 10, 7, 0, 0, dx, fh);
  ctx.fillStyle = "rgba(0,0,0,0.16)";
  ctx.fillRect(0, 0, dx, fh);
  ctx.restore();

  // Front iconic vanilla Bee face [10..17, 10..17]
  ctx.drawImage(tex, 10, 10, 7, 7, fx, fy, fw, fh);

  // Official dark antennae
  ctx.fillStyle = "#2B222E";
  ctx.fillRect(fx - 8, fy + 4, 8, 4);
  ctx.fillRect(fx + 2, fy + 4, 8, 4);
  ctx.fillRect(fx + 6, fy + 8, 4, 4);

  // Front flapping wing (vanilla UV [15..22, 24..30])
  ctx.drawImage(tex, 15, 24, 7, 6, fx + 18, fy - 10 + w2Dy, 26, 16);

  return c;
}

function getSprite(name) {
  if (spriteCache.has(name)) return spriteCache.get(name);
  let spr = null;
  if (name === "pig_snout") {
    spr = makePixelSprite(
      [".PPPPPP.", "PssssssP", "PsDDsDDs", "PsDDsDDs", "PssssssP", ".PPPPPP."],
      { P: "#D97C94", s: "#F7BFD0", D: "#8A364B" }
    );
  } else if (name === "pig_ear_l") {
    spr = makePixelSprite(
      [".PPP.", "PpppP", "PpddP", "PppdP", "PPPP."],
      { P: "#D97C94", p: "#F4A7B9", d: "#E0889F" }
    );
  } else if (name === "pig_ear_r") {
    spr = makePixelSprite(
      [".PPP.", "PpppP", "PpddP", "PppdP", "PPPP."],
      { P: "#D97C94", p: "#F4A7B9", d: "#E0889F" },
      true
    );
  } else if (name === "creeper_hood") {
    spr = makePixelSprite(
      [
        "..GGGGGGGGGGGG..",
        ".GgLgGgGgGgGgGD.",
        "GgLgGBBggBBgGgGD",
        "GgGgGBBggBBgGgGD",
        "GgGgggBBBBgggGgD",
        "GgGgggBBBBgggGgD",
        "GgGgGGBggBGgGgGD",
        "GgGD..........DG",
        "GgGD..........DG",
        ".GG............G",
      ],
      { G: "#256328", D: "#327D36", g: "#52B755", L: "#79D97B", B: "#111111" }
    );
  } else if (name === "axolotl_gill_l") {
    spr = makePixelSprite(
      [
        ".PP......", "PllP.....", ".PPllP...", "....PP...",
        "PP..PllP.", "PllPPllPP", ".PPPPPP..", "...PllP..",
        ".PPllP...", "PllPP....", ".PP......",
      ],
      { P: "#D94C8F", l: "#FF8FC5" }
    );
  } else if (name === "axolotl_gill_r") {
    spr = makePixelSprite(
      [
        ".PP......", "PllP.....", ".PPllP...", "....PP...",
        "PP..PllP.", "PllPPllPP", ".PPPPPP..", "...PllP..",
        ".PPllP...", "PllPP....", ".PP......",
      ],
      { P: "#D94C8F", l: "#FF8FC5" },
      true
    );
  } else if (name === "flower_crown") {
    spr = makePixelSprite(
      [
        "....RR....YY....WW....RR....",
        "...RrrR..YyyY..WyyW..RrrR...",
        ".ggRRRRggYYYYggWWWWggRRRRgg.",
        "gLLggggLLggggLLggggLLggggLLg",
        ".gg....gg....gg....gg....gg.",
      ],
      { R: "#D32F2F", r: "#FF6659", Y: "#FBC02D", y: "#FFF176", W: "#FFFFFF", g: "#388E3C", L: "#76D275" }
    );
  } else if (name === "ender_crown") {
    spr = makePixelSprite(
      [
        "....M......M....",
        "...MmM....MmM...",
        "M..mPm....mPm..M",
        "mM.KKM.MM.MKK.Mm",
        "KKmKKKmPPmKKKmKK",
        ".KKKKKKKKKKKKKK.",
      ],
      { K: "#1A1224", M: "#9C27B0", m: "#D55EFF", P: "#FCE4FF" }
    );
  } else if (name === "vanilla_diamond_helmet") {
    spr = extractVanillaHelmet("diamond_humanoid", false);
  } else if (name === "vanilla_netherite_helmet") {
    spr = extractVanillaHelmet("netherite_humanoid", true);
  } else if (name === "vanilla_gold_helmet") {
    spr = extractVanillaHelmet("gold_humanoid", false);
  } else if (name.startsWith("vanilla_bee_")) {
    const idx = Number(name.split("_").pop());
    const phases = [-1.0, -0.5, 0.0, 0.5, 1.0, 0.5, 0.0, -0.5];
    spr = buildVanillaBeeFrame(phases[idx % phases.length]);
  }
  if (spr) spriteCache.set(name, spr);
  return spr;
}

function drawVignette(ctx, w, h, alpha = 0.45, color = "0,0,0") {
  const g = ctx.createRadialGradient(w * 0.5, h * 0.5, Math.min(w, h) * 0.25, w * 0.5, h * 0.5, Math.max(w, h) * 0.72);
  g.addColorStop(0, `rgba(${color},0)`);
  g.addColorStop(1, `rgba(${color},${alpha})`);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
}

function drawSparkleStar(ctx, cx, cy, arm, color) {
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(cx - arm, cy);
  ctx.lineTo(cx + arm, cy);
  ctx.moveTo(cx, cy - arm);
  ctx.lineTo(cx, cy + arm);
  ctx.stroke();
  ctx.restore();
}

export function applyWebFilter(ctx, canvas, filterKey, faceBoxes = [], nowSec = performance.now() / 1000) {
  if (!filterKey || filterKey === "none") return;
  const w = canvas.width;
  const h = canvas.height;
  ctx.save();
  ctx.imageSmoothingEnabled = false;

  if (filterKey === "pig_face") {
    const earL = getSprite("pig_ear_l");
    const earR = getSprite("pig_ear_r");
    const snout = getSprite("pig_snout");
    for (const [x1, y1, x2, y2] of faceBoxes) {
      const bw = Math.max(24, x2 - x1);
      const bh = Math.max(24, y2 - y1);
      const cx = (x1 + x2) * 0.5;
      ctx.fillStyle = "rgba(245, 145, 185, 0.42)";
      const cr = Math.max(4, bw * 0.085);
      ctx.fillRect(x1 + bw * 0.2 - cr, y1 + bh * 0.57 - cr * 0.5, cr * 2, cr);
      ctx.fillRect(x2 - bw * 0.2 - cr, y1 + bh * 0.57 - cr * 0.5, cr * 2, cr);
      const ew = bw * 0.34;
      const eh = bh * 0.28;
      ctx.drawImage(earL, x1 - ew * 0.12, y1 - eh * 0.58, ew, eh);
      ctx.drawImage(earR, x2 - ew * 0.88, y1 - eh * 0.58, ew, eh);
      ctx.drawImage(snout, cx - bw * 0.22, y1 + bh * 0.46, bw * 0.44, bh * 0.26);
    }
  } else if (filterKey === "diamond_helmet" || filterKey === "netherite_helmet" || filterKey === "golden_helmet") {
    const map = {
      diamond_helmet: ["vanilla_diamond_helmet", false],
      netherite_helmet: ["vanilla_netherite_helmet", true],
      golden_helmet: ["vanilla_gold_helmet", false],
    };
    const [skey, hasGuards] = map[filterKey];
    const helmet = getSprite(skey);
    if (helmet) {
      const aspect = helmet.height / helmet.width;
      for (const [x1, y1, x2, y2] of faceBoxes) {
        const bw = Math.max(24, x2 - x1);
        const cx = (x1 + x2) * 0.5;
        const hw = bw * 1.34;
        const hh = Math.max(16, hw * aspect);
        ctx.drawImage(helmet, cx - hw * 0.5, y1 - hh * (hasGuards ? 0.34 : 0.52), hw, hh);
      }
    }
  } else if (filterKey === "enderman_eyes") {
    drawVignette(ctx, w, h, 0.56, "12,6,22");
    ctx.fillStyle = "rgba(85, 25, 130, 0.08)";
    ctx.fillRect(0, 0, w, h);
    const crown = getSprite("ender_crown");
    for (const [x1, y1, x2, y2] of faceBoxes) {
      const bw = Math.max(24, x2 - x1);
      const bh = Math.max(24, y2 - y1);
      const cx = (x1 + x2) * 0.5;
      const cw = bw * 1.02;
      const ch = bh * 0.35;
      const bob = Math.sin(nowSec * 2.4) * Math.max(2, bh * 0.025);
      ctx.drawImage(crown, cx - cw * 0.5, y1 - ch * 0.85 + bob, cw, ch);
      const orbs = [
        [-0.78, -0.22, 1.8, "#D24BFF"], [0.76, -0.28, 2.2, "#FF82F5"],
        [-0.68, 0.38, 1.5, "#B737EB"], [0.72, 0.28, 2.0, "#F596FF"],
        [-0.48, -0.58, 2.5, "#C85AFF"], [0.52, -0.54, 1.9, "#FFC8FF"],
      ];
      const ps = Math.max(3, bw * 0.04);
      orbs.forEach(([ox, oy, spd, col], i) => {
        const px = cx + ox * bw + Math.cos(nowSec * spd * 0.7 + i) * bw * 0.04;
        const py = y1 + bh * 0.5 + oy * bh + Math.sin(nowSec * spd + i * 1.1) * bh * 0.07;
        ctx.fillStyle = col;
        ctx.globalAlpha = 0.3;
        ctx.beginPath();
        ctx.arc(px, py, ps * 2.1, 0, Math.PI * 2);
        ctx.fill();
        ctx.globalAlpha = 1;
        ctx.fillRect(px - ps * 0.5, py - ps * 0.5, ps, ps);
      });
    }
  } else if (filterKey === "creeper_mask") {
    const hood = getSprite("creeper_hood");
    for (const [x1, y1, x2, y2] of faceBoxes) {
      const bw = Math.max(24, x2 - x1);
      const bh = Math.max(24, y2 - y1);
      const cx = (x1 + x2) * 0.5;
      const hw = bw * 1.34;
      const hh = bh * 0.84;
      ctx.drawImage(hood, cx - hw * 0.5, y1 - hh * 0.58, hw, hh);
    }
  } else if (filterKey === "axolotl_cute") {
    const gillL = getSprite("axolotl_gill_l");
    const gillR = getSprite("axolotl_gill_r");
    for (const [x1, y1, x2, y2] of faceBoxes) {
      const bw = Math.max(24, x2 - x1);
      const bh = Math.max(24, y2 - y1);
      const cx = (x1 + x2) * 0.5;
      const cy = y1 + bh * 0.54;
      // Subtle IG-style feathered horizontal blush fade (low opacity, zero round dots)
      for (const [bx, rx, a] of [
        [cx - bw * 0.23, bw * 0.23, 0.12],
        [cx + bw * 0.23, bw * 0.23, 0.12],
        [cx, bw * 0.25, 0.06],
      ]) {
        ctx.save();
        ctx.translate(bx, cy);
        ctx.scale(1, 0.5);
        const grad = ctx.createRadialGradient(0, 0, 0, 0, 0, rx);
        grad.addColorStop(0, `rgba(240, 146, 172, ${a})`);
        grad.addColorStop(1, "rgba(240, 146, 172, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(0, 0, rx, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
      const gw = bw * 0.39;
      const gh = bh * 0.54;
      const wig = Math.sin(nowSec * 3.0) * Math.max(1.5, bh * 0.015);
      ctx.drawImage(gillL, x1 - gw * 0.82, y1 + bh * 0.03 + wig, gw, gh);
      ctx.drawImage(gillR, x2 - gw * 0.18, y1 + bh * 0.03 - wig, gw, gh);

      // Rising subtle water bubbles (matches desktop utils/photobooth_filters.py)
      ctx.strokeStyle = "rgba(190, 235, 255, 0.65)";
      ctx.lineWidth = 1;
      for (const [i, [ox, oy]] of [[-0.72, -0.42], [0.74, -0.36], [0.66, 0.18]].entries()) {
        const by = y1 + bh * 0.5 + oy * bh - ((nowSec * 18 + i * 11) % 16);
        const bx = cx + ox * bw;
        const r = Math.max(2.5, bw * (i !== 2 ? 0.03 : 0.022));
        ctx.beginPath();
        ctx.arc(bx, by, r, 0, Math.PI * 2);
        ctx.stroke();
      }
    }
  } else if (filterKey === "bee_flower") {
    ctx.fillStyle = "rgba(255, 200, 90, 0.08)";
    ctx.fillRect(0, 0, w, h);
    const crown = getSprite("flower_crown");
    const wingIdx = Math.floor((nowSec * 16) % 8);
    const bee = getSprite(`vanilla_bee_${wingIdx}`);
    faceBoxes.forEach(([x1, y1, x2, y2], idx) => {
      const bw = Math.max(24, x2 - x1);
      const bh = Math.max(24, y2 - y1);
      const cx = (x1 + x2) * 0.5;
      const cw = bw * 1.24;
      const ch = bh * 0.26;
      // Exact desktop crown Y alignment (sits above forehead, never over eyes!)
      ctx.drawImage(crown, cx - cw * 0.5, y1 - ch * 0.58, cw, ch);
      if (bee) {
        const bwSpr = bw * 0.54;
        const bhSpr = bwSpr * (bee.height / bee.width);
        const tx = x2 + bw * 0.02 + Math.sin(nowSec * 1.8) * bw * 0.075;
        const ty = y1 - bh * 0.26 + Math.sin(nowSec * 3.6) * bh * 0.055;
        const prev = beeSmoothPos.get(idx);
        const sx = prev ? prev[0] + (tx - prev[0]) * 0.22 : tx;
        const sy = prev ? prev[1] + (ty - prev[1]) * 0.22 : ty;
        beeSmoothPos.set(idx, [sx, sy]);
        ctx.drawImage(bee, Math.round(sx), Math.round(sy), Math.round(bwSpr), Math.round(bhSpr));
      }
    });
  } else if (filterKey === "warm_film") {
    ctx.fillStyle = "rgba(255, 195, 110, 0.16)";
    ctx.fillRect(0, 0, w, h);
    const leak = ctx.createLinearGradient(0, 0, w * 0.22, 0);
    leak.addColorStop(0, "rgba(255, 120, 55, 0.24)");
    leak.addColorStop(1, "rgba(255, 120, 55, 0)");
    ctx.fillStyle = leak;
    ctx.fillRect(0, 0, w * 0.22, h);
    drawVignette(ctx, w, h, 0.32);
  } else if (filterKey === "dreamy_glow") {
    // Fast 1/4-res downscale bloom (10x faster than full-res ctx.filter blur!)
    const bw = Math.max(32, Math.floor(w / 6));
    const bh = Math.max(24, Math.floor(h / 6));
    if (scratchSmall.width !== bw || scratchSmall.height !== bh) {
      scratchSmall.width = bw;
      scratchSmall.height = bh;
    }
    scratchSmallCtx.imageSmoothingEnabled = true;
    scratchSmallCtx.drawImage(canvas, 0, 0, bw, bh);
    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.globalCompositeOperation = "screen";
    ctx.globalAlpha = 0.28;
    ctx.drawImage(scratchSmall, 0, 0, bw, bh, 0, 0, w, h);
    ctx.restore();
    for (const [i, [fx, fy]] of [[0.14, 0.16], [0.86, 0.2], [0.18, 0.78], [0.84, 0.76]].entries()) {
      const p = 0.4 + 0.6 * Math.abs(Math.sin(nowSec * 2.1 + i * 1.4));
      drawSparkleStar(ctx, w * fx, h * fy, 3 + 5 * p, `rgba(255,248,240,${0.7 * p})`);
    }
  } else if (filterKey === "cyber_neon") {
    const g = ctx.createLinearGradient(0, 0, w, h);
    g.addColorStop(0, "rgba(0, 229, 255, 0.22)");
    g.addColorStop(1, "rgba(255, 46, 147, 0.24)");
    ctx.globalCompositeOperation = "screen";
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
    ctx.globalCompositeOperation = "source-over";
    drawVignette(ctx, w, h, 0.44);
  } else if (filterKey === "golden_hour") {
    const sun = ctx.createRadialGradient(0, 0, 10, 0, 0, Math.max(w, h) * 0.85);
    sun.addColorStop(0, "rgba(255, 195, 70, 0.36)");
    sun.addColorStop(0.55, "rgba(255, 140, 55, 0.14)");
    sun.addColorStop(1, "rgba(255, 140, 55, 0)");
    ctx.fillStyle = sun;
    ctx.fillRect(0, 0, w, h);
  } else if (filterKey === "bw_noir") {
    // Fast desaturation via composite saturation blend (no slow full-res filter copy!)
    ctx.save();
    ctx.globalCompositeOperation = "saturation";
    ctx.fillStyle = "#000000";
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
    drawVignette(ctx, w, h, 0.5);
  } else if (filterKey === "retro_vhs") {
    ctx.fillStyle = "rgba(255, 60, 100, 0.07)";
    ctx.fillRect(2, 0, w, h);
    ctx.fillStyle = "rgba(0, 0, 0, 0.16)";
    for (let y = 0; y < h; y += 4) ctx.fillRect(0, y, w, 1);
  } else if (filterKey === "pixel_8bit") {
    // Zero-allocation reusable downscale canvas
    const pw = Math.max(48, Math.floor(w / 7));
    const ph = Math.max(36, Math.floor(h / 7));
    if (scratchSmall.width !== pw || scratchSmall.height !== ph) {
      scratchSmall.width = pw;
      scratchSmall.height = ph;
    }
    scratchSmallCtx.imageSmoothingEnabled = false;
    scratchSmallCtx.drawImage(canvas, 0, 0, pw, ph);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(scratchSmall, 0, 0, pw, ph, 0, 0, w, h);
  } else if (filterKey === "nether_glow") {
    ctx.fillStyle = "rgba(220, 60, 20, 0.18)";
    ctx.fillRect(0, 0, w, h);
    drawVignette(ctx, w, h, 0.45, "35,5,0");
    for (let i = 0; i < 10; i++) {
      const px = ((i * 0.107 + 0.05 + Math.sin(nowSec * 1.3 + i) * 0.025) % 1) * w;
      const py = (1 - ((nowSec * (0.14 + (i % 3) * 0.05) + i * 0.13) % 1)) * h;
      ctx.fillStyle = i % 2 === 0 ? "rgba(255, 190, 60, 0.85)" : "rgba(255, 115, 35, 0.85)";
      ctx.fillRect(px, py, 4, 4);
    }
  }

  ctx.restore();
}
