// Shared vanilla Minecraft textures, authentic UI icon/button builders & Web Audio sound manager.

const IMAGE_PATHS = {
  gui: "./assets/textures/gui/gui.png",
  icons: "./assets/textures/gui/icons.png",
  diamond_humanoid: "./assets/textures/armor/diamond_humanoid.png",
  netherite_humanoid: "./assets/textures/armor/netherite_humanoid.png",
  gold_humanoid: "./assets/textures/armor/gold_humanoid.png",
  diamond_helmet_icon: "./assets/textures/armor/diamond_helmet_icon.png",
  netherite_helmet_icon: "./assets/textures/armor/netherite_helmet_icon.png",
  golden_helmet_icon: "./assets/textures/armor/golden_helmet_icon.png",
  bee: "./assets/textures/entity/bee.png",
  particle_crit: "./assets/textures/particle/critical_hit.png",
  particle_damage: "./assets/textures/particle/damage.png",
  particle_heart: "./assets/textures/particle/heart.png",
  poof_0: "./assets/textures/particle/generic_0.png",
  poof_1: "./assets/textures/particle/generic_1.png",
  poof_2: "./assets/textures/particle/generic_2.png",
  poof_3: "./assets/textures/particle/generic_3.png",
  poof_4: "./assets/textures/particle/generic_4.png",
  poof_5: "./assets/textures/particle/generic_5.png",
  poof_6: "./assets/textures/particle/generic_6.png",
  poof_7: "./assets/textures/particle/generic_7.png",
  icon_pickaxe: "./assets/textures/ui/icon_iron_pickaxe.png",
  icon_book: "./assets/textures/ui/icon_book_writable.png",
  icon_alex: "./assets/textures/ui/icon_alex.png",
  emote_icon: "./assets/textures/ui/sidebar_icons/emotes.png",
};

const SOUND_PATHS = {
  click: "./assets/audio/click.mp3",
  orb: "./assets/audio/orb.mp3",
  levelup: "./assets/audio/levelup.mp3",
  pop: "./assets/audio/pop.mp3",
  hurt1: "./assets/audio/hurt1.ogg",
  hurt2: "./assets/audio/hurt2.ogg",
  hurt3: "./assets/audio/hurt3.ogg",
  deny: "./assets/audio/deny.ogg",
  drop1: "./assets/audio/drop1.ogg",
  drop2: "./assets/audio/drop2.ogg",
  drop3: "./assets/audio/drop3.ogg",
  pickup: "./assets/audio/pickup.ogg",
};

const MOB_ICON_SPRITES = {
  creeper: [
    ["gGgGggGg", "GggGGgGg", "gBBggBBg", "gBBggBBg", "gggBBggg", "ggBBBBgg", "ggBBBBgg", "ggBggBgg"],
    { g: "#4CAF50", G: "#388E3C", B: "#111111" },
  ],
  pig: [
    ["pppppppp", "pPppppPp", "pppppppp", "BWppppWB", "ppSSSSpp", "ppDSDSpp", "ppSSSSpp", "pppppppp"],
    { p: "#F4A7B9", P: "#E58DA3", B: "#1B1B1B", W: "#FFFFFF", S: "#F7BFD0", D: "#B85C74" },
  ],
  steve: [
    ["hhhhhhhh", "hHhhhhHh", "hssssssh", "sWBssBWs", "sssnnnss", "sssmmmss", "ssmmmmss", "ssssssss"],
    { h: "#3B2412", H: "#4E321C", s: "#C69C7B", W: "#FFFFFF", B: "#4B4AE8", n: "#A97B59", m: "#6B4226" },
  ],
  enderman: [
    ["kkkkkkkk", "kKkkkkKk", "kkkkkkkk", "mPMkkMPm", "kkkkkkkk", "kkKkkKkk", "kkkkkkkk", "kkkkkkkk"],
    { k: "#16161C", K: "#23232E", m: "#AA00FF", M: "#AA00FF", P: "#FCE4FF" },
  ],
  bee: [
    ["..ww.ww.", ".yyyyyy.", "yBBbyyBy", "yBBbyyBy", "yyyyBByy", ".yyyyyy.", "..y..y..", "........"],
    { y: "#EDC343", B: "#302B37", b: "#7CC9D1", w: "#E6F7FF" },
  ],
};

function buildPixelUrl(grid, palette, scale = 1) {
  const h = grid.length;
  const w = grid[0].length;
  const c = document.createElement("canvas");
  c.width = w * scale;
  c.height = h * scale;
  const ctx = c.getContext("2d");
  for (let r = 0; r < h; r++) {
    for (let col = 0; col < w; col++) {
      const fill = palette[grid[r][col]];
      if (fill) {
        ctx.fillStyle = fill;
        ctx.fillRect(col * scale, r * scale, scale, scale);
      }
    }
  }
  return c.toDataURL();
}

function drawMobToCtx(ctx, key, x, y, size) {
  const spec = MOB_ICON_SPRITES[key];
  if (!spec) return;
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

const iconUrlCache = new Map();

export const Assets = {
  images: {},
  urls: {},
  loaded: false,

  async loadAll() {
    const jobs = Object.entries(IMAGE_PATHS).map(
      ([key, src]) =>
        new Promise((resolve) => {
          const img = new Image();
          img.onload = () => {
            this.images[key] = img;
            resolve();
          };
          img.onerror = () => resolve();
          img.src = src;
        })
    );
    await Promise.all(jobs);
    this.loaded = true;
    this._buildProceduralIcons();
    this.applyCustomCursors();
    this.applyButtonTextures();
  },

  _buildProceduralIcons() {
    // 16x16 Steve Player Head icon (matches desktop ui/mc_assets.py icon_player)
    this.urls.icon_player = buildPixelUrl(
      [
        ".OOOOOOOOOOOOOO.",
        ".OhhhhhhhhhhhhO.",
        ".OhHhhhhhhhhHhO.",
        ".OhhhhhhhhhhhhO.",
        ".OhhsssssssshhO.",
        ".Ohssssssssssho.",
        ".OssssssssssssO.",
        ".OsWWBBssBBWWsO.",
        ".OsWWBBssBBWWsO.",
        ".OsssssnnnssssO.",
        ".OssssmmmmssssO.",
        ".OssmmssssmmssO.",
        ".OssmmmmmmmmssO.",
        ".OssmmmmmmmmssO.",
        ".OOOOOOOOOOOOOO.",
        "................",
      ],
      {
        O: "#141414", h: "#3B2412", H: "#51331B", o: "#3B2412",
        s: "#C89B7B", W: "#FFFFFF", B: "#3B49C8", n: "#A47255", m: "#6B4226",
      },
      2
    );

    // 16x16 Minecraft Clock icon (matches desktop ui/mc_assets.py icon_clock)
    const clockGrid = [
      "....OOOOOOOO....",
      "...OyyyyyyyyO...",
      "..OyyYYYYYYyyO..",
      ".OyYYbbbbbbYYyO.",
      ".OyYbbssssbbYyO.",
      "OyYbbssSSssbbYyO",
      "OyYbbssSSssbbYyO",
      "OyYbbbbddbbbbYyO",
      "OyYbbddmmddbbYyO",
      "OyYbbddmmddbbYyO",
      ".OyYbbddddbbYyO.",
      ".OyYYbbbbbbYYyO.",
      "..OyyYYYYYYyyO..",
      "...OyyyyyyyyO...",
      "....OOOOOOOO....",
      "................",
    ];
    const clockPal = {
      O: "#3A2606", y: "#FBC02D", Y: "#FFF176",
      b: "#1B2848", s: "#5CA8FF", S: "#FFEB3B",
      d: "#121A30", m: "#CFD8DC",
    };
    this.urls.icon_clock = buildPixelUrl(clockGrid, clockPal, 2);

    // Dimmed Clock with red slash for 0s (Off)
    const cOff = document.createElement("canvas");
    cOff.width = 16;
    cOff.height = 16;
    const xOff = cOff.getContext("2d");
    xOff.globalAlpha = 0.45;
    for (let r = 0; r < 16; r++) {
      for (let col = 0; col < 16; col++) {
        const fill = clockPal[clockGrid[r][col]];
        if (fill) {
          xOff.fillStyle = fill;
          xOff.fillRect(col, r, 1, 1);
        }
      }
    }
    xOff.globalAlpha = 1;
    xOff.strokeStyle = "#FF5555";
    xOff.lineWidth = 1.5;
    xOff.beginPath();
    xOff.moveTo(2, 13);
    xOff.lineTo(13, 2);
    xOff.stroke();
    this.urls.icon_clock_off = cOff.toDataURL();
  },

  applyButtonTextures() {
    const gui = this.images.gui;
    if (!gui) return;
    // Matches desktop ui/mc_assets.py draw_button_bg:
    // gui.png rows: y=46 (disabled/trough), y=66 (normal stone), y=86 (hover blue-tinted)
    const slice = (sy) => {
      const c = document.createElement("canvas");
      c.width = 200;
      c.height = 20;
      const ctx = c.getContext("2d");
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(gui, 0, sy, 200, 20, 0, 0, 200, 20);
      return `url("${c.toDataURL()}")`;
    };
    const root = document.documentElement.style;
    root.setProperty("--mc-btn-disabled", slice(46));
    root.setProperty("--mc-btn-normal", slice(66));
    root.setProperty("--mc-btn-hover", slice(86));
  },

  makeColorSwatchUrl(val) {
    const k = `swatch:${val}`;
    if (iconUrlCache.has(k)) return iconUrlCache.get(k);
    const c = document.createElement("canvas");
    c.width = 14;
    c.height = 14;
    const ctx = c.getContext("2d");
    if (!val) {
      ctx.fillStyle = "#222222";
      ctx.fillRect(1, 1, 12, 12);
      ctx.strokeStyle = "#FF5555";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(2, 11);
      ctx.lineTo(11, 2);
      ctx.stroke();
    } else if (val === "CYCLE") {
      const cols = ["#FF70A6", "#FFD166", "#70D6FF", "#9BF6FF", "#B5FF9B"];
      for (let i = 0; i < 12; i++) {
        ctx.fillStyle = cols[Math.floor((i / 12) * cols.length)];
        ctx.fillRect(1 + i, 1, 1, 12);
      }
    } else {
      ctx.fillStyle = val;
      ctx.fillRect(1, 1, 12, 12);
    }
    ctx.strokeStyle = "#888888";
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, 0.5, 13, 13);
    const url = c.toDataURL();
    iconUrlCache.set(k, url);
    return url;
  },

  makeFrameIconUrl(bgHex, fgHex) {
    const k = `frame:${bgHex}:${fgHex}`;
    if (iconUrlCache.has(k)) return iconUrlCache.get(k);
    const c = document.createElement("canvas");
    c.width = 14;
    c.height = 14;
    const ctx = c.getContext("2d");
    ctx.fillStyle = bgHex;
    ctx.fillRect(0, 0, 14, 14);
    ctx.strokeStyle = "#787878";
    ctx.strokeRect(0.5, 0.5, 13, 13);
    ctx.fillStyle = "#242830";
    ctx.fillRect(3, 2, 8, 7);
    ctx.fillStyle = fgHex;
    ctx.fillRect(4, 11, 6, 1);
    const url = c.toDataURL();
    iconUrlCache.set(k, url);
    return url;
  },

  makeBorderIconUrl(borderKey) {
    const k = `border:${borderKey}`;
    if (iconUrlCache.has(k)) return iconUrlCache.get(k);
    const c = document.createElement("canvas");
    c.width = 16;
    c.height = 16;
    const ctx = c.getContext("2d");
    if (MOB_ICON_SPRITES[borderKey]) {
      ctx.fillStyle = "#181818";
      ctx.fillRect(0, 0, 16, 16);
      drawMobToCtx(ctx, borderKey, 1, 1, 14);
      ctx.strokeStyle = "#6E6E6E";
      ctx.strokeRect(0.5, 0.5, 15, 15);
    } else {
      ctx.fillStyle = "#242424";
      ctx.fillRect(0, 0, 16, 16);
      ctx.strokeStyle = "#9E9E9E";
      ctx.strokeRect(1.5, 1.5, 13, 13);
    }
    const url = c.toDataURL();
    iconUrlCache.set(k, url);
    return url;
  },

  makeFilterIconUrl(filterKey) {
    const k = `filter:${filterKey}`;
    if (iconUrlCache.has(k)) return iconUrlCache.get(k);
    const c = document.createElement("canvas");
    c.width = 16;
    c.height = 16;
    const ctx = c.getContext("2d");
    ctx.imageSmoothingEnabled = false;

    const vanillaArmor = {
      diamond_helmet: "diamond_helmet_icon",
      netherite_helmet: "netherite_helmet_icon",
      golden_helmet: "golden_helmet_icon",
    };
    if (vanillaArmor[filterKey] && this.images[vanillaArmor[filterKey]]) {
      ctx.drawImage(this.images[vanillaArmor[filterKey]], 0, 0, 16, 16);
      const url = c.toDataURL();
      iconUrlCache.set(k, url);
      return url;
    }
    if (filterKey === "bee_flower" && this.images.bee) {
      ctx.drawImage(this.images.bee, 10, 10, 7, 7, 1, 1, 14, 14);
      ctx.strokeStyle = "#D08E48";
      ctx.strokeRect(0.5, 0.5, 15, 15);
      const url = c.toDataURL();
      iconUrlCache.set(k, url);
      return url;
    }

    const rect = (x, y, w, h, col) => {
      ctx.fillStyle = col;
      ctx.fillRect(x, y, w, h);
    };
    const border = (col) => {
      ctx.strokeStyle = col;
      ctx.strokeRect(0.5, 0.5, 15, 15);
    };

    if (filterKey === "none") {
      rect(0, 0, 16, 16, "#242424");
      border("#888888");
      ctx.strokeStyle = "#FF5555";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(2, 13);
      ctx.lineTo(13, 2);
      ctx.stroke();
    } else if (filterKey === "pig_face") {
      rect(0, 0, 16, 16, "#F4A7B9");
      drawMobToCtx(ctx, "pig", 1, 1, 14);
      border("#B85C74");
    } else if (filterKey === "creeper_mask") {
      rect(0, 0, 16, 16, "#388E3C");
      drawMobToCtx(ctx, "creeper", 1, 1, 14);
      border("#1B4D1E");
    } else if (filterKey === "enderman_eyes") {
      rect(0, 0, 16, 16, "#14101A");
      rect(3, 6, 10, 6, "#241933");
      rect(3, 3, 2, 3, "#D55EFF");
      rect(11, 3, 2, 3, "#D55EFF");
      rect(7, 6, 2, 2, "#FCE4FF");
      border("#D55EFF");
    } else if (filterKey === "axolotl_cute") {
      rect(0, 0, 16, 16, "#FCE4EC");
      rect(1, 3, 2, 2, "#D94C8F");
      rect(1, 8, 2, 2, "#D94C8F");
      rect(13, 3, 2, 2, "#D94C8F");
      rect(13, 8, 2, 2, "#D94C8F");
      rect(3, 3, 10, 10, "#FF9ECD");
      rect(5, 7, 2, 2, "#212121");
      rect(9, 7, 2, 2, "#212121");
      border("#D94C8F");
    } else if (filterKey === "warm_film") {
      rect(1, 1, 14, 14, "#C67C3B");
      rect(2, 2, 12, 12, "#F2C57C");
      rect(4, 4, 8, 8, "#8D5524");
      border("#FFD580");
    } else if (filterKey === "dreamy_glow") {
      rect(1, 1, 14, 14, "#4A3B6B");
      rect(3, 3, 10, 10, "#B39DDB");
      rect(7, 2, 2, 12, "#FFFFFF");
      rect(2, 7, 12, 2, "#FFFFFF");
      border("#E1BEE7");
    } else if (filterKey === "cyber_neon") {
      rect(1, 1, 7, 14, "#00E5FF");
      rect(8, 1, 7, 14, "#FF2E93");
      border("#FFFFFF");
    } else if (filterKey === "golden_hour") {
      rect(1, 1, 14, 14, "#E65100");
      rect(2, 2, 12, 6, "#FFB300");
      rect(5, 5, 6, 6, "#FFF59D");
      border("#FFD54F");
    } else if (filterKey === "bw_noir") {
      rect(1, 1, 7, 14, "#111111");
      rect(8, 1, 7, 14, "#F5F5F5");
      border("#9E9E9E");
    } else if (filterKey === "retro_vhs") {
      rect(1, 1, 14, 14, "#1C1C28");
      rect(2, 3, 12, 2, "#FF4D6D");
      rect(2, 7, 12, 2, "#4CC9F0");
      rect(2, 11, 12, 2, "#80ED99");
      border("#8D99AE");
    } else if (filterKey === "pixel_8bit") {
      const cols = ["#55FF55", "#55FFFF", "#FFFF55", "#FF5555"];
      for (let r = 0; r < 4; r++) {
        for (let col = 0; col < 4; col++) {
          rect(2 + col * 3, 2 + r * 3, 3, 3, cols[(r + col) % 4]);
        }
      }
      border("#6E6E6E");
    } else if (filterKey === "nether_glow") {
      rect(1, 1, 14, 14, "#6E1414");
      rect(2, 9, 12, 5, "#D84315");
      rect(4, 11, 2, 2, "#FFB300");
      rect(10, 10, 2, 2, "#FFD54F");
      border("#FF7043");
    } else {
      rect(1, 1, 14, 14, "#555555");
    }
    const url = c.toDataURL();
    iconUrlCache.set(k, url);
    return url;
  },

  applyCustomCursors() {
    const icons = this.images.icons;
    if (!icons) return;
    // Normal vanilla crosshair cursor (24x24)
    const c1 = document.createElement("canvas");
    c1.width = 24;
    c1.height = 24;
    const x1 = c1.getContext("2d");
    x1.imageSmoothingEnabled = false;
    x1.drawImage(icons, 0, 0, 16, 16, 4, 4, 16, 16);

    // Inverted negative crosshair cursor for clickable elements (27x27)
    const raw = document.createElement("canvas");
    raw.width = 16;
    raw.height = 16;
    const rx = raw.getContext("2d");
    rx.drawImage(icons, 0, 0, 16, 16, 0, 0, 16, 16);
    const idata = rx.getImageData(0, 0, 16, 16).data;

    const c2 = document.createElement("canvas");
    c2.width = 18;
    c2.height = 18;
    const x2 = c2.getContext("2d");
    const opaque = [];
    for (let y = 0; y < 16; y++) {
      for (let x = 0; x < 16; x++) {
        const i = (y * 16 + x) * 4;
        if (idata[i + 3] > 40) opaque.push([x, y, idata[i], idata[i + 1], idata[i + 2]]);
      }
    }
    x2.fillStyle = "rgba(255,255,255,0.95)";
    for (const [x, y] of opaque) {
      x2.fillRect(x, y + 1, 1, 1);
      x2.fillRect(x + 2, y + 1, 1, 1);
      x2.fillRect(x + 1, y, 1, 1);
      x2.fillRect(x + 1, y + 2, 1, 1);
    }
    for (const [x, y, r, g, b] of opaque) {
      x2.fillStyle = `rgb(${255 - r},${255 - g},${255 - b})`;
      x2.fillRect(x + 1, y + 1, 1, 1);
    }

    const scaledNeg = document.createElement("canvas");
    scaledNeg.width = 27;
    scaledNeg.height = 27;
    const sn = scaledNeg.getContext("2d");
    sn.imageSmoothingEnabled = false;
    sn.drawImage(c2, 0, 0, 18, 18, 0, 0, 27, 27);

    document.documentElement.style.setProperty(
      "--mc-cursor-default",
      `url("${c1.toDataURL()}") 12 12, crosshair`
    );
    document.documentElement.style.setProperty(
      "--mc-cursor-pointer",
      `url("${scaledNeg.toDataURL()}") 13 13, pointer`
    );
  },
};

class SoundEngine {
  constructor() {
    this.muted = false;
    this._ctx = null;
    this._buffers = {};
    this._loading = false;
  }
  _ensureCtx() {
    if (!this._ctx && typeof window !== "undefined") {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) this._ctx = new AC();
    }
    if (this._ctx && this._ctx.state === "suspended") {
      this._ctx.resume().catch(() => {});
    }
    if (!this._loading) {
      this._loading = true;
      this._preloadAll();
    }
  }
  async _preloadAll() {
    if (!this._ctx) return;
    await Promise.all(
      Object.entries(SOUND_PATHS).map(async ([name, url]) => {
        try {
          const resp = await fetch(url);
          if (!resp.ok) return;
          const arr = await resp.arrayBuffer();
          this._buffers[name] = await this._ctx.decodeAudioData(arr);
        } catch {
          // Ignore unsupported codec fallback
        }
      })
    );
  }
  unlock() {
    this._ensureCtx();
  }
  setMuted(m) {
    this.muted = Boolean(m);
  }
  play(name, volume = 0.8) {
    if (this.muted) return;
    this._ensureCtx();
    const buf = this._buffers[name];
    if (buf && this._ctx) {
      try {
        const src = this._ctx.createBufferSource();
        const gain = this._ctx.createGain();
        gain.gain.value = volume;
        src.buffer = buf;
        src.connect(gain);
        gain.connect(this._ctx.destination);
        src.start(0);
      } catch {
        // Ignore playback races
      }
    }
  }
  playClick() { this.play("click", 0.72); }
  playOrb() { this.play("orb", 0.85); }
  playLevelup() { this.play("levelup", 0.88); }
  playPop() { this.play("pop", 0.8); }
  playDeny() { this.play("deny", 0.88); }
  playPickup() { this.play("pickup", 0.85); }
  playHurt() {
    const keys = ["hurt1", "hurt2", "hurt3"].filter((k) => this._buffers[k]);
    this.play(keys.length ? keys[Math.floor(Math.random() * keys.length)] : "pop", 0.9);
  }
  playDrop() {
    const keys = ["drop1", "drop2", "drop3"].filter((k) => this._buffers[k]);
    this.play(keys.length ? keys[Math.floor(Math.random() * keys.length)] : "pop", 0.9);
  }
}

export const Sound = new SoundEngine();
