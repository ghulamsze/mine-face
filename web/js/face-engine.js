// Browser-native face detection & 128-D recognition (@vladmandic/face-api via CDN),
// SCRFD-tight bbox normalization (fixes oversized web filters), smooth FIFO tracker & self-heal regen.

const FACE_API_CDN = "https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15/dist/face-api.esm.js";
const FACE_MODEL_CDN = "https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15/model/";

const NATURAL_REGEN_DELAY_MS = 5000;
const NATURAL_REGEN_INTERVAL_MS = 2000;
const MATCH_DISTANCE_THRESHOLD = 0.54;
const DETECT_INTERVAL_MS = 155;        // ~6.5 Hz lightweight detection; 60 FPS smooth interpolation
const RECOG_INTERVAL_UNKNOWN_MS = 2000; // Never spam heavy ResNet-34 back-to-back on main thread
const RECOG_INTERVAL_KNOWN_MS = 5000;

function iou(a, b) {
  const x1 = Math.max(a[0], b[0]);
  const y1 = Math.max(a[1], b[1]);
  const x2 = Math.min(a[2], b[2]);
  const y2 = Math.min(a[3], b[3]);
  const inter = Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
  const areaA = Math.max(1, (a[2] - a[0]) * (a[3] - a[1]));
  const areaB = Math.max(1, (b[2] - b[0]) * (b[3] - b[1]));
  return inter / (areaA + areaB - inter + 1e-6);
}

function euclidean(a, b) {
  let s = 0;
  for (let i = 0; i < a.length; i++) {
    const d = a[i] - b[i];
    s += d * d;
  }
  return Math.sqrt(s);
}

/**
 * TinyFaceDetector outputs a loose square crop (~35-45% wider/taller than InsightFace SCRFD).
 * Tighten to SCRFD's anatomical face box so AR helmets, ears, snout, bee & nametags match desktop scale!
 */
function tightenFaceBox(x, y, w, h, invScale) {
  const rawX1 = x * invScale;
  const rawY1 = y * invScale;
  const rawW = w * invScale;
  const rawH = h * invScale;
  const padX = rawW * 0.13;
  const padTop = rawH * 0.15;
  const padBot = rawH * 0.05;
  return [
    rawX1 + padX,
    rawY1 + padTop,
    rawX1 + rawW - padX,
    rawY1 + rawH - padBot,
  ];
}

export class FaceTrack {
  constructor(trackId, bbox) {
    this.trackId = trackId;
    this.target = [...bbox];
    this.bbox = [...bbox];
    this.missing = 0;
    this.playerId = null;
    this.name = "???";
    this.nim = "";
    this.isIdentified = false;
    this.health = 20;
    this.maxHealth = 20;
    this.lastDamageMs = 0;
    this.lastRegenMs = 0;
    this.lastRecognizedMs = 0;
    this.descriptor = null;
  }

  get isDead() {
    return this.health <= 0;
  }

  get displayName() {
    return this.isIdentified ? this.name : "???";
  }

  updateBox(box) {
    this.missing = 0;
    this.target = [...box];
    for (let i = 0; i < 4; i++) {
      this.bbox[i] += (this.target[i] - this.bbox[i]) * 0.42;
    }
  }

  smoothStep() {
    for (let i = 0; i < 4; i++) {
      this.bbox[i] += (this.target[i] - this.bbox[i]) * 0.24;
    }
  }

  takeDamage(amount) {
    const dmg = Math.max(0, Math.round(amount));
    if (dmg <= 0 || this.health <= 0) return { hp: this.health, justDied: false };
    const now = performance.now();
    this.health = Math.max(0, this.health - dmg);
    this.lastDamageMs = now;
    this.lastRegenMs = now;
    return { hp: this.health, justDied: this.health === 0 };
  }

  respawn() {
    this.health = this.maxHealth;
    this.lastDamageMs = 0;
    this.lastRegenMs = 0;
  }

  tickHealth(nowMs) {
    if (this.health <= 0 || this.health >= this.maxHealth) return;
    if (this.lastDamageMs <= 0) {
      this.lastDamageMs = nowMs;
      this.lastRegenMs = nowMs;
      return;
    }
    if (nowMs - this.lastDamageMs < NATURAL_REGEN_DELAY_MS) return;
    if (nowMs - this.lastRegenMs >= NATURAL_REGEN_INTERVAL_MS) {
      this.health = Math.min(this.maxHealth, this.health + 1);
      this.lastRegenMs = nowMs;
    }
  }
}

export class BrowserFaceEngine {
  constructor(store, onAutoPresent) {
    this.store = store;
    this.onAutoPresent = onAutoPresent;
    this.faceapi = null;
    this.ready = false;
    this.recogReady = false;
    this.loading = false;
    this._recogLoading = false;
    this.error = null;
    this.tracks = [];
    this._nextTrackId = 1;
    this._busy = false;
    this._lastDetectMs = 0;
    this._lastRecogAttemptMs = 0;
    this._workCanvas = document.createElement("canvas");
    this._workCtx = this._workCanvas.getContext("2d", { willReadFrequently: false });
    this._tinyOpts = null;

    // Registration capture session (supports new player OR attaching face to pre-seeded player)
    this.regSession = null;
  }

  async init() {
    if (this.ready || this.loading) return;
    this.loading = true;
    try {
      const mod = await import(/* webpackIgnore: true */ FACE_API_CDN);
      this.faceapi = mod;
      // Load ultra-fast TinyFaceDetector FIRST (~190 KB) so live filters & tracking start almost instantly
      await mod.nets.tinyFaceDetector.loadFromUri(FACE_MODEL_CDN);
      this._tinyOpts = new mod.TinyFaceDetectorOptions({ inputSize: 160, scoreThreshold: 0.42 });
      this.ready = true;

      // Only load heavy recognition weights immediately if players already have 128-D descriptors
      if (this.store.hasAnyFaceDescriptors()) {
        this.ensureRecognitionModels();
      }
    } catch (err) {
      this.error = err?.message || String(err);
      console.warn("[MineFace] Browser face-api unavailable, continuing in camera-only mode:", this.error);
    } finally {
      this.loading = false;
    }
  }

  async ensureRecognitionModels() {
    if (this.recogReady || this._recogLoading || !this.faceapi) return;
    this._recogLoading = true;
    try {
      await Promise.all([
        this.faceapi.nets.faceLandmark68TinyNet.loadFromUri(FACE_MODEL_CDN),
        this.faceapi.nets.faceRecognitionNet.loadFromUri(FACE_MODEL_CDN),
      ]);
      this.recogReady = true;
    } catch (err) {
      console.warn("[MineFace] Recognition models failed to load:", err?.message || err);
    } finally {
      this._recogLoading = false;
    }
  }

  getLivingTracks() {
    return this.tracks.filter((t) => !t.isDead).sort((a, b) => a.trackId - b.trackId);
  }

  hasLivingTracks() {
    return this.tracks.some((t) => !t.isDead);
  }

  getPrimaryPlayerName() {
    const living = this.getLivingTracks();
    const known = living.find((t) => t.isIdentified);
    if (known) return known.name;
    return living.length ? `Player${living[0].trackId}` : "Player";
  }

  resolveTargets(selector = "@s") {
    const sel = String(selector || "@s").trim().toLowerCase();
    const living = this.getLivingTracks();
    if (!living.length) return [];
    if (sel === "@a") return living;
    if (sel === "@s") return [living[0]];
    const exact = living.filter((t) => t.displayName.toLowerCase() === sel || `player${t.trackId}` === sel);
    if (exact.length) return exact;
    return living.filter((t) => t.displayName.toLowerCase().startsWith(sel));
  }

  healTargets(selector = "@s") {
    const targets = this.resolveTargets(selector);
    for (const t of targets) {
      t.health = t.maxHealth;
      t.lastDamageMs = 0;
      t.lastRegenMs = 0;
    }
    return targets;
  }

  respawnDead() {
    const names = [];
    for (const t of this.tracks) {
      if (t.isDead) {
        t.respawn();
        names.push(t.isIdentified ? t.name : `Player #${t.trackId}`);
      }
    }
    return names;
  }

  damageTrack(trackId, amount) {
    const t = this.tracks.find((x) => x.trackId === trackId);
    if (!t || t.isDead) return null;
    const { hp, justDied } = t.takeDamage(amount);
    return { hp, justDied, label: t.isIdentified ? t.name : `Player #${t.trackId}` };
  }

  checkInstantAutoPresent() {
    if (!this.store.settings.autoPresent) return;
    for (const t of this.getLivingTracks()) {
      if (t.isIdentified && t.playerId) {
        const res = this.store.markPresentAuto(t.playerId);
        if (res.recorded && this.onAutoPresent) this.onAutoPresent(t.name, res);
      }
    }
  }

  _matchDescriptor(desc) {
    if (!desc) return null;
    let best = null;
    let bestDist = Infinity;
    for (const p of this.store.listPlayers()) {
      if (!p.descriptors || !p.descriptors.length) continue;
      for (const ref of p.descriptors) {
        if (ref.length !== desc.length) continue;
        const d = euclidean(desc, ref);
        if (d < bestDist) {
          bestDist = d;
          best = p;
        }
      }
    }
    if (best && bestDist <= MATCH_DISTANCE_THRESHOLD) {
      return { player: best, similarity: Math.max(0, 1 - bestDist) };
    }
    return null;
  }

  startRegistration(name, nim, targetPlayerId = null) {
    this.ensureRecognitionModels();
    this.regSession = {
      name: String(name || "").trim(),
      nim: String(nim || "").trim(),
      targetPlayerId: targetPlayerId || null,
      samples: [],
      target: 5,
      lastSampleMs: 0,
      done: false,
      status: this.recogReady ? "Look directly at the camera..." : "Loading face recognition model...",
    };
  }

  cancelRegistration() {
    this.regSession = null;
  }

  finalizeRegistration() {
    if (!this.regSession || this.regSession.samples.length < this.regSession.target) {
      return { ok: false, error: "Not enough face samples yet." };
    }
    try {
      let player;
      if (this.regSession.targetPlayerId) {
        player = this.store.attachDescriptors(this.regSession.targetPlayerId, this.regSession.samples);
      } else {
        player = this.store.createPlayer(
          this.regSession.name,
          this.regSession.nim,
          this.regSession.samples
        );
      }
      this.regSession = null;
      return { ok: true, player };
    } catch (err) {
      return { ok: false, error: err.message };
    }
  }

  tick(nowMs) {
    for (const t of this.tracks) {
      t.smoothStep();
      t.tickHealth(nowMs);
    }
  }

  async detectFromCanvas(sourceCanvas) {
    if (!this.ready || this._busy || !sourceCanvas || sourceCanvas.width < 16) return;
    const now = performance.now();
    if (now - this._lastDetectMs < DETECT_INTERVAL_MS) return;
    this._busy = true;
    this._lastDetectMs = now;

    try {
      const targetW = 240;
      const scale = targetW / sourceCanvas.width;
      const targetH = Math.max(120, Math.round(sourceCanvas.height * scale));
      if (this._workCanvas.width !== targetW || this._workCanvas.height !== targetH) {
        this._workCanvas.width = targetW;
        this._workCanvas.height = targetH;
      }
      this._workCtx.drawImage(sourceCanvas, 0, 0, targetW, targetH);

      const isReg = this.regSession != null && !this.regSession.done;
      const hasSavedFaces = this.store.hasAnyFaceDescriptors();
      if (hasSavedFaces && !this.recogReady) {
        this.ensureRecognitionModels();
      }

      let runRecog = false;
      if (this.recogReady) {
        if (isReg) {
          runRecog = now - this.regSession.lastSampleMs >= 260;
        } else if (hasSavedFaces && this.tracks.length > 0) {
          const hasUnknown = this.tracks.some((t) => !t.isIdentified);
          const interval = hasUnknown ? RECOG_INTERVAL_UNKNOWN_MS : RECOG_INTERVAL_KNOWN_MS;
          if (now - this._lastRecogAttemptMs >= interval) {
            runRecog = true;
            this._lastRecogAttemptMs = now;
          }
        }
      }

      let dets;
      if (runRecog) {
        dets = await this.faceapi
          .detectAllFaces(this._workCanvas, this._tinyOpts)
          .withFaceLandmarks(true)
          .withFaceDescriptors();
      } else {
        dets = await this.faceapi.detectAllFaces(this._workCanvas, this._tinyOpts);
      }

      const inv = 1 / scale;
      const boxes = dets.map((d) => {
        const b = d.detection ? d.detection.box : d.box;
        return {
          bbox: tightenFaceBox(b.x, b.y, b.width, b.height, inv),
          descriptor: d.descriptor || null,
        };
      });

      this._updateTracks(boxes, now);
      this._feedRegistration(boxes, now);
    } catch {
      // Ignore single-frame inference hiccups
    } finally {
      this._busy = false;
    }
  }

  _updateTracks(detections, now) {
    const used = new Set();
    for (const track of this.tracks) {
      let bestIdx = -1;
      let bestScore = 0.18;
      for (let i = 0; i < detections.length; i++) {
        if (used.has(i)) continue;
        const s = iou(track.bbox, detections[i].bbox);
        if (s > bestScore) {
          bestScore = s;
          bestIdx = i;
        }
      }
      if (bestIdx >= 0) {
        used.add(bestIdx);
        track.updateBox(detections[bestIdx].bbox);
        if (detections[bestIdx].descriptor) {
          track.descriptor = detections[bestIdx].descriptor;
          track.lastRecognizedMs = now;
          const m = this._matchDescriptor(track.descriptor);
          if (m) {
            track.playerId = m.player.player_id;
            track.name = m.player.name;
            track.nim = m.player.nim;
            track.isIdentified = true;
            if (this.store.settings.autoPresent && !track.isDead) {
              const res = this.store.markPresentAuto(track.playerId);
              if (res.recorded && this.onAutoPresent) this.onAutoPresent(track.name, res);
            }
          } else {
            track.playerId = null;
            track.name = "???";
            track.nim = "";
            track.isIdentified = false;
          }
        }
      } else {
        track.missing += 1;
      }
    }

    // Create new tracks for unmatched detections (FIFO ascending trackId)
    for (let i = 0; i < detections.length; i++) {
      if (used.has(i)) continue;
      const tr = new FaceTrack(this._nextTrackId++, detections[i].bbox);
      if (detections[i].descriptor) {
        tr.descriptor = detections[i].descriptor;
        tr.lastRecognizedMs = now;
        const m = this._matchDescriptor(tr.descriptor);
        if (m) {
          tr.playerId = m.player.player_id;
          tr.name = m.player.name;
          tr.nim = m.player.nim;
          tr.isIdentified = true;
          if (this.store.settings.autoPresent) {
            const res = this.store.markPresentAuto(tr.playerId);
            if (res.recorded && this.onAutoPresent) this.onAutoPresent(tr.name, res);
          }
        }
      }
      this.tracks.push(tr);
    }

    this.tracks = this.tracks.filter((t) => t.missing <= 14);
  }

  _feedRegistration(detections, now) {
    const reg = this.regSession;
    if (!reg || reg.done) return;
    if (!this.recogReady) {
      reg.status = "Loading face recognition model...";
      return;
    }
    if (!detections.length) {
      reg.status = "No face detected — center your face";
      return;
    }
    if (detections.length > 1) {
      reg.status = "Multiple faces detected — 1 person only";
      return;
    }
    const det = detections[0];
    if (!det.descriptor) {
      reg.status = "Hold steady while scanning...";
      return;
    }
    if (now - reg.lastSampleMs < 260) return;
    reg.samples.push(det.descriptor);
    reg.lastSampleMs = now;
    reg.status = `Captured ${reg.samples.length} / ${reg.target} samples`;
    if (reg.samples.length >= reg.target) {
      reg.done = true;
      reg.status = "Scan complete!";
    }
  }
}
