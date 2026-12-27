// Shared vanilla Minecraft textures & Web Audio sound manager for MineFace Web.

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

export const Assets = {
  images: {},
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
    this.applyCustomCursors();
  },
  applyCustomCursors() {
    const icons = this.images.icons;
    if (!icons) return;
    // Build normal vanilla crosshair cursor (24x24)
    const c1 = document.createElement("canvas");
    c1.width = 24;
    c1.height = 24;
    const x1 = c1.getContext("2d");
    x1.imageSmoothingEnabled = false;
    x1.drawImage(icons, 0, 0, 16, 16, 4, 4, 16, 16);

    // Build negative/inverted crosshair cursor for clickable elements (26x26)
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
          // Audio format fallback silently ignored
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
