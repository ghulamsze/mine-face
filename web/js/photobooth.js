// Photobooth layouts, Minecraft mob borders, fast live multi-cam framed renderer & PNG exporter.

export const PHOTOBOOTH_LAYOUTS = Object.freeze([
  { key: "strip_4", label: "Strip 4 (1x4)", shots: 4, canvasW: 600, canvasH: 1800, cols: 1, rows: 4, dup: false },
  { key: "strip_3", label: "Strip 3 (1x3)", shots: 3, canvasW: 600, canvasH: 1500, cols: 1, rows: 3, dup: false },
  { key: "grid_2x2", label: "Grid 2x2 (4-Shot)", shots: 4, canvasW: 1200, canvasH: 1200, cols: 2, rows: 2, dup: false },
  { key: "print_4x6_2x2", label: "Print 4x6 (2x2)", shots: 4, canvasW: 1200, canvasH: 1800, cols: 2, rows: 2, dup: false },
  { key: "print_4x6_2x3", label: "Print 4x6 (2x3)", shots: 6, canvasW: 1200, canvasH: 1800, cols: 2, rows: 3, dup: false },
  { key: "double_strip_4x6", label: "Double Strip 4x6", shots: 4, canvasW: 1200, canvasH: 1800, cols: 1, rows: 4, dup: true },
  { key: "grid_3x3", label: "Grid 3x3 (9-Shot)", shots: 9, canvasW: 1500, canvasH: 1500, cols: 3, rows: 3, dup: false },
  { key: "polaroid_1x1", label: "Polaroid (1x1)", shots: 1, canvasW: 1080, canvasH: 1350, cols: 1, rows: 1, dup: false },
]);

export const LAYOUTS_BY_KEY = Object.fromEntries(PHOTOBOOTH_LAYOUTS.map((l) => [l.key, l]));

export const PHOTOBOOTH_FLASH_COLORS = Object.freeze([
  ["off", "Off", null],
  ["white", "White", "#FFFFFF"],
  ["warm_white", "Warm White", "#FFF1D6"],
  ["soft_pink", "Soft Pink", "#FFB8D2"],
  ["peach", "Peach", "#FFD2B3"],
  ["cool_blue", "Cool Blue", "#CBE8FF"],
  ["lavender", "Lavender", "#E0C7FF"],
  ["mint", "Mint", "#C4FFE4"],
  ["sunset_gold", "Sunset Gold", "#FFE082"],
  ["rgb_cycle", "RGB Cycle", "CYCLE"],
]);

const RGB_CYCLE = ["#FFB8D2", "#9BF6FF", "#FFE082", "#E0C7FF", "#C4FFE4"];

export function resolveFlashHex(key, idx = 0) {
  const found = PHOTOBOOTH_FLASH_COLORS.find(([k]) => k === key);
  if (!found) return "#FFFFFF";
  if (found[2] === "CYCLE") return RGB_CYCLE[Math.abs(idx) % RGB_CYCLE.length];
  return found[2];
}

export const PHOTOBOOTH_FRAME_THEMES = Object.freeze([
  ["white", "White", "#F8F8F8", "#2B2B2B"],
  ["obsidian", "Obsidian", "#181818", "#E6E6E6"],
  ["cream", "Cream", "#F6EFE2", "#3A3226"],
  ["pink", "Pastel Pink", "#FCE4EC", "#4A2735"],
  ["slate", "Minecraft Slate", "#2D2D2D", "#FFFF55"],
]);

export const PHOTOBOOTH_BORDER_DECOR = Object.freeze([
  ["none", "Clean"],
  ["creeper", "Creeper Blast"],
  ["pig", "Pig Stitch"],
  ["steve", "Steve Craft"],
  ["enderman", "Ender Void"],
  ["bee", "Honey Bee"],
]);

const MOB_SPRITES = {
  creeper: [
    ["gGgGggGg", "GggGGgGg", "gBBggBBg", "gBBggBBg", "gggBBggg", "ggBBBBgg", "ggBBBBgg", "ggBggBgg"],
    { g: "#4CAF50", G: "#388E3C", B: "#111111" },
  ],
  tnt: [
    ["rRrRrRrR", "RrRrRrRr", "WWWWWWWW", "WBWBWBWW", "WBBWBBWW", "WWWWWWWW", "rRrRrRrR", "RrRrRrRr"],
    { r: "#D32F2F", R: "#B71C1C", W: "#F5F5F5", B: "#1B1B1B" },
  ],
  pig: [
    ["pppppppp", "pPppppPp", "pppppppp", "BWppppWB", "ppSSSSpp", "ppDSDSpp", "ppSSSSpp", "pppppppp"],
    { p: "#F4A7B9", P: "#E58DA3", B: "#1B1B1B", W: "#FFFFFF", S: "#F7BFD0", D: "#B85C74" },
  ],
  pig_snout: [
    ["........", ".PPPPPP.", "PssssssP", "PsDDsDDs", "PsDDsDDs", "PssssssP", ".PPPPPP.", "........"],
    { P: "#D97C94", s: "#F7BFD0", D: "#8A364B" },
  ],
  steve: [
    ["hhhhhhhh", "hHhhhhHh", "hssssssh", "sWBssBWs", "sssnnnss", "sssmmmss", "ssmmmmss", "ssssssss"],
    { h: "#3B2412", H: "#4E321C", s: "#C69C7B", W: "#FFFFFF", B: "#4B4AE8", n: "#A97B59", m: "#6B4226" },
  ],
  pickaxe: [
    ["..ccccc.", ".cCCcCCc", "cC...CCc", ".....cC.", "....w...", "...w....", "..w.....", ".w......"],
    { c: "#26C6DA", C: "#80DEEA", w: "#6D4C41" },
  ],
  ender_eyes: [
    ["kkkkkkkk", "kKkkkkKk", "kkkkkkkk", "mPMkkMPm", "kkkkkkkk", "kkKkkKkk", "kkkkkkkk", "kkkkkkkk"],
    { k: "#16161C", K: "#23232E", m: "#AA00FF", M: "#AA00FF", P: "#FCE4FF" },
  ],
  bee: [
    ["..ww.ww.", ".yyyyyy.", "yBBbyyBy", "yBBbyyBy", "yyyyBByy", ".yyyyyy.", "..y..y..", "........"],
    { y: "#EDC343", B: "#302B37", b: "#7CC9D1", w: "#E6F7FF" },
  ],
  flower: [
    ["..rrrr..", ".rRyyRr.", ".rRyyRr.", "..rrrr..", "...gg...", "..gGgg..", "...gg...", "..gggg.."],
    { r: "#EF5350", R: "#C62828", y: "#FFEE58", g: "#4CAF50", G: "#2E7D32" },
  ],
};

function drawMobSprite(ctx, key, x, y, size) {
  const spec = MOB_SPRITES[key];
  if (!spec || size < 6) return;
  const [grid, pal] = spec;
  const cell = size / 8;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const col = pal[grid[r][c]];
      if (col) {
        ctx.fillStyle = col;
        ctx.fillRect(Math.round(x + c * cell), Math.round(y + r * cell), Math.ceil(cell), Math.ceil(cell));
      }
    }
  }
}

export function drawBorderDecor(ctx, borderKey, rx, ry, rw, rh, pad, footerH) {
  if (!borderKey || borderKey === "none") return;
  const u = Math.max(2, Math.floor(pad / 7));
  const isz = Math.max(10, Math.min(Math.floor(footerH * 0.62), Math.floor(rw * 0.14)));

  if (borderKey === "creeper") {
    const tntSz = Math.max(10, Math.floor(pad * 0.85));
    drawMobSprite(ctx, "tnt", rx + rw - tntSz - u, ry + u, tntSz);
    for (const [fx, fy, col] of [[0.04, 0.015, "#52B755"], [0.08, 0.03, "#111111"], [0.02, 0.04, "#388E3C"]]) {
      ctx.fillStyle = col;
      ctx.fillRect(rx + rw * fx, ry + rh * fy, u * 2, u * 2);
    }
    ctx.fillStyle = "#4CAF50";
    for (let y = ry + pad; y < ry + rh - footerH; y += Math.max(14, u * 7)) {
      ctx.fillRect(rx + u, y, u, u * 2);
      ctx.fillRect(rx + rw - u * 2, y, u, u * 2);
    }
    drawMobSprite(ctx, "creeper", rx + Math.max(4, pad * 0.4), ry + rh - isz - u * 2, isz);
  } else if (borderKey === "pig") {
    ctx.fillStyle = "#F48FB1";
    const dash = Math.max(6, u * 3);
    for (let x = rx + pad; x < rx + rw - pad; x += dash * 2) {
      ctx.fillRect(x, ry + u, dash, u);
      ctx.fillRect(x, ry + rh - u * 2, dash, u);
    }
    drawMobSprite(ctx, "pig", rx + rw - isz - u * 2, ry + rh - isz - u * 2, isz);
    drawMobSprite(ctx, "pig_snout", rx + u * 2, ry + u, Math.max(10, Math.floor(pad * 0.8)));
  } else if (borderKey === "steve") {
    const br = Math.max(6, u * 3);
    ctx.fillStyle = "#5D4037";
    ctx.fillRect(rx + u, ry + u, br, u);
    ctx.fillRect(rx + u, ry + u, u, br);
    ctx.fillRect(rx + rw - br - u, ry + u, br, u);
    ctx.fillRect(rx + rw - u * 2, ry + u, u, br);
    drawMobSprite(ctx, "steve", rx + u * 2, ry + rh - isz - u * 2, isz);
    drawMobSprite(ctx, "pickaxe", rx + rw - isz - u * 2, ry + rh - isz - u * 2, isz);
  } else if (borderKey === "enderman") {
    ctx.fillStyle = "#241436";
    ctx.fillRect(rx, ry, rw, u * 2);
    ctx.fillRect(rx, ry + rh - u * 2, rw, u * 2);
    for (const [fx, fy, col] of [[0.1, 0.03, "#D55EFF"], [0.88, 0.03, "#F6C4FF"], [0.12, 0.92, "#AA00FF"]]) {
      ctx.fillStyle = col;
      ctx.fillRect(rx + rw * fx, ry + rh * fy, u * 2, u * 2);
    }
    drawMobSprite(ctx, "ender_eyes", rx + rw - isz - u * 2, ry + rh - isz - u * 2, isz);
  } else if (borderKey === "bee") {
    const dw = Math.max(4, Math.floor(rw * 0.06));
    const pat = [0.36, 0.58, 0.28, 0.68, 0.42, 0.52, 0.3, 0.62];
    for (let i = 0, xp = rx; xp < rx + rw; i++, xp += dw) {
      ctx.fillStyle = i % 2 === 0 ? "#FFB300" : "#FFD54F";
      ctx.fillRect(xp, ry, Math.min(dw, rx + rw - xp), Math.max(2, pad * pat[i % pat.length]));
    }
    drawMobSprite(ctx, "bee", rx + rw - isz - u * 2, ry + u, isz);
    const fl = Math.max(9, Math.floor(isz * 0.9));
    drawMobSprite(ctx, "flower", rx + u * 2, ry + rh - fl - u * 2, fl);
    drawMobSprite(ctx, "flower", rx + rw - fl - u * 2, ry + rh - fl - u * 2, fl);
  }
}

const liveTemplateCache = new Map();

function buildTemplate(layoutKey, frameKey, borderKey, maxDim, stampText) {
  const layout = LAYOUTS_BY_KEY[layoutKey] || PHOTOBOOTH_LAYOUTS[0];
  const theme = PHOTOBOOTH_FRAME_THEMES.find(([k]) => k === frameKey) || PHOTOBOOTH_FRAME_THEMES[0];
  const [, , bgHex, fgHex] = theme;

  const scale = Math.min(1, maxDim / Math.max(layout.canvasW, layout.canvasH));
  const cw = Math.max(200, Math.round(layout.canvasW * scale));
  const ch = Math.max(200, Math.round(layout.canvasH * scale));
  const canvas = document.createElement("canvas");
  canvas.width = cw;
  canvas.height = ch;
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = bgHex;
  ctx.fillRect(0, 0, cw, ch);

  const slots = [];
  const registerRegion = (xOff, regW) => {
    const hasDecor = borderKey && borderKey !== "none";
    const pad = Math.max(hasDecor ? 14 : 10, Math.round(regW * (hasDecor ? 0.088 : 0.055)));
    const gap = Math.max(6, Math.round(regW * 0.032));
    const footerH = layout.key === "polaroid_1x1" ? Math.round(ch * 0.21) : Math.max(46, Math.round(ch * 0.118));
    const availW = regW - pad * 2 - gap * (layout.cols - 1);
    const availH = ch - pad - footerH - gap * (layout.rows - 1);
    const cellW = Math.max(32, Math.floor(availW / layout.cols));
    const cellH = Math.max(32, Math.floor(availH / layout.rows));
    const totW = cellW * layout.cols + gap * (layout.cols - 1);
    const sx = xOff + Math.floor((regW - totW) / 2);
    const sy = pad;

    for (let idx = 0; idx < layout.shots; idx++) {
      const r = Math.floor(idx / layout.cols);
      const c = idx % layout.cols;
      slots.push([sx + c * (cellW + gap), sy + r * (cellH + gap), cellW, cellH]);
    }
    drawBorderDecor(ctx, borderKey, xOff, 0, regW, ch, pad, footerH);

    ctx.fillStyle = fgHex;
    ctx.font = `bold ${Math.max(11, Math.round(regW * (stampText.length > 10 ? 0.036 : 0.055)))}px "Minecraft Ten", monospace`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(stampText, xOff + regW / 2, ch - footerH / 2);
  };

  if (layout.dup) {
    const half = Math.floor(cw / 2);
    registerRegion(0, half);
    registerRegion(half, cw - half);
    ctx.strokeStyle = "#999999";
    ctx.setLineDash([6, 6]);
    ctx.beginPath();
    ctx.moveTo(half, 10);
    ctx.lineTo(half, ch - 10);
    ctx.stroke();
    ctx.setLineDash([]);
  } else {
    registerRegion(0, cw);
  }
  return { canvas, slots };
}

export function getLiveTemplate(layoutKey, frameKey, borderKey) {
  const k = `${layoutKey}|${frameKey}|${borderKey}`;
  if (!liveTemplateCache.has(k)) {
    if (liveTemplateCache.size >= 16) liveTemplateCache.clear();
    liveTemplateCache.set(k, buildTemplate(layoutKey, frameKey, borderKey, 720, "MINEFACE"));
  }
  return liveTemplateCache.get(k);
}

function drawCover(ctx, src, dx, dy, dw, dh) {
  const sw = src.width;
  const sh = src.height;
  const srcAr = sw / Math.max(1, sh);
  const dstAr = dw / Math.max(1, dh);
  let sx = 0, sy = 0, cw = sw, ch = sh;
  if (srcAr > dstAr) {
    cw = Math.round(sh * dstAr);
    sx = Math.floor((sw - cw) / 2);
  } else {
    ch = Math.round(sw / dstAr);
    sy = Math.floor((sh - ch) / 2);
  }
  ctx.drawImage(src, sx, sy, cw, ch, dx, dy, dw, dh);
  return { sx, sy, cw, ch };
}

export function renderLiveFramedCanvas(srcCanvas, layoutKey, frameKey, borderKey, targetCanvas) {
  const { canvas: tpl, slots } = getLiveTemplate(layoutKey, frameKey, borderKey);
  if (targetCanvas.width !== tpl.width || targetCanvas.height !== tpl.height) {
    targetCanvas.width = tpl.width;
    targetCanvas.height = tpl.height;
  }
  const ctx = targetCanvas.getContext("2d");
  ctx.drawImage(tpl, 0, 0);
  let cropInfo = null;
  for (const [px, py, w, h] of slots) {
    cropInfo = drawCover(ctx, srcCanvas, px, py, w, h);
  }
  return { slots, cropInfo };
}

export function renderHighResPhotobooth(frameCanvases, layoutKey, frameKey, borderKey) {
  const now = new Date();
  const mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][now.getMonth()];
  const stamp = `MINEFACE · ${String(now.getDate()).padStart(2, "0")} ${mon} ${now.getFullYear()}`;
  const layout = LAYOUTS_BY_KEY[layoutKey] || PHOTOBOOTH_LAYOUTS[0];
  const { canvas, slots } = buildTemplate(layoutKey, frameKey, borderKey, Math.max(layout.canvasW, layout.canvasH), stamp);
  const ctx = canvas.getContext("2d");
  slots.forEach(([px, py, w, h], i) => {
    const shotIdx = layout.dup ? i % layout.shots : i;
    const src = frameCanvases[shotIdx] || frameCanvases[frameCanvases.length - 1];
    if (src) drawCover(ctx, src, px, py, w, h);
  });
  return canvas;
}

export function renderStripMiniPreview(previewCanvas, layoutKey, frameKey, borderKey, captured = [], activeShot = -1) {
  const { canvas: tpl, slots } = buildTemplate(layoutKey, frameKey, borderKey, 300, "MINEFACE");
  previewCanvas.width = tpl.width;
  previewCanvas.height = tpl.height;
  const ctx = previewCanvas.getContext("2d");
  ctx.drawImage(tpl, 0, 0);
  const layout = LAYOUTS_BY_KEY[layoutKey] || PHOTOBOOTH_LAYOUTS[0];
  slots.forEach(([px, py, w, h], i) => {
    const shotIdx = layout.dup ? i % layout.shots : i;
    if (shotIdx < captured.length) {
      drawCover(ctx, captured[shotIdx], px, py, w, h);
    } else {
      ctx.fillStyle = "#2A2E36";
      ctx.fillRect(px, py, w, h);
      ctx.strokeStyle = "#505662";
      ctx.lineWidth = 2;
      ctx.strokeRect(px, py, w, h);
      ctx.fillStyle = "#AAB2BE";
      ctx.font = `bold ${Math.max(12, Math.round(Math.min(w, h) * 0.28))}px "Minecraft Ten", monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(shotIdx + 1), px + w / 2, py + h / 2);
    }
    if (shotIdx === activeShot) {
      ctx.strokeStyle = "#FFFF55";
      ctx.lineWidth = 3;
      ctx.strokeRect(px + 1, py + 1, w - 2, h - 2);
    }
  });
}
