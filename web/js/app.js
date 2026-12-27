// Main MineFace Web controller: 60 FPS Canvas HUD, Webcam, Filters, Live Multi-Cam Layout,
// Photobooth, Combat VFX, Daily Attendance + Calendar Dialog, Live Chat & Keyboard Navigation.

import { Assets, Sound } from "./assets.js";
import { McSelect, closeAllDropdowns, isAnyDropdownOpen } from "./mc-select.js";
import {
  formatDateEn,
  getActiveSession,
  getAllCourses,
  getDefaultSessionForDate,
  getSessionsForDate,
  toIsoDate,
} from "./schedule.js";
import { MineFaceStore } from "./store.js";
import { BrowserFaceEngine } from "./face-engine.js";
import { PHOTOBOOTH_FILTERS, applyWebFilter } from "./filters.js";
import {
  PHOTOBOOTH_BORDER_DECOR,
  PHOTOBOOTH_FLASH_COLORS,
  PHOTOBOOTH_FRAME_THEMES,
  PHOTOBOOTH_LAYOUTS,
  LAYOUTS_BY_KEY,
  renderHighResPhotobooth,
  renderLiveFramedCanvas,
  renderStripMiniPreview,
  resolveFlashHex,
} from "./photobooth.js";

const $ = (id) => document.getElementById(id);

const store = new MineFaceStore();
const state = {
  devices: [],
  deviceIdx: 0,
  cameraReady: false,
  ambientLuma: 128,
  flashActive: false,
  flashLevel: 0,
  pbFlashOverride: 0,
  pbFlashColor: "#FFFFFF",
  brightBoost: 0,
  activeFilter: "none",
  liveLayout: "off",
  liveFrame: "white",
  liveBorder: "creeper",
  selectedSlot: 0,
  isGameOver: false,
  deadNames: [],
  lastDeathMsg: "",
  // Visual combat / drop FX
  hurtFlashes: new Map(),
  healFlashes: new Map(),
  damagePopups: [],
  hitSparks: [],
  deathPoofs: [],
  healHearts: [],
  droppedNametags: [],
  lastNametagSpecs: new Map(),
  cameraHurtTs: 0,
  cameraHurtDir: 1,
  killDotTracks: new Set(),
  // Hitbox mapping for current rendered video frame
  videoRect: { x: 0, y: 0, w: 0, h: 0 },
  srcRect: { x: 0, y: 0, w: 0, h: 0 },
  currentHitBoxes: [],
  // Photobooth runtime
  pbState: "closed", // closed | ready | options | capturing | preview
  pbTimerSec: 3,
  pbCaptured: [],
  pbTargetShots: 4,
  pbCountdown: 0,
  pbShutterBurst: false,
  pbUserFlashOverride: null,
  pbResultUrl: null,
  pbAlreadySaved: false,
  // Dashboard state
  dashMode: "daily",
  dashDate: new Date(),
  dashSessionId: "umum",
  dashPeriod: "today",
  dashHistoryCourse: "",
  dashSelectedPid: null,
  calViewYear: new Date().getFullYear(),
  calViewMonth: new Date().getMonth(),
  // Chat state
  chatOpen: false,
  chatHistory: [],
  chatHistIdx: 0,
  chatSuggPrefix: "",
  chatSuggItems: [],
  chatSuggIdx: 0,
  chatTabCycling: false,
  // Database selected
  dbSelectedId: null,
};

const video = $("webcam");
const stage = $("stage");
const sctx = stage.getContext("2d", { alpha: false });
const workCam = document.createElement("canvas");
const wctx = workCam.getContext("2d");
const lumaCanvas = document.createElement("canvas");
lumaCanvas.width = 32;
lumaCanvas.height = 18;
const lumaCtx = lumaCanvas.getContext("2d", { willReadFrequently: true });
const framedCanvas = document.createElement("canvas");

const dd = {}; // Custom icon-enabled Minecraft dropdown registry
let regTargetPlayerId = null;

const faceEngine = new BrowserFaceEngine(store, (playerName, res) => {
  const status = res.status || "PRESENT";
  if (status === "PRESENT") {
    showAdvancement("Advancement Made!", `${playerName} · ${res.time}`, "icon_book", "levelup");
  } else if (status === "LATE") {
    showAdvancement(`Late +${res.lateMinutes}m!`, `${playerName} · ${res.time}`, "icon_pickaxe", "orb");
  } else {
    showAdvancement(`Over Limit +${res.lateMinutes}m!`, `${playerName} · Absent`, "icon_pickaxe", "pop");
  }
});

// ============================================================
// INTRO & WEBCAM BOOT
// ============================================================

async function bootWebcam(deviceId = null) {
  $("camera-banner").classList.add("hidden");
  try {
    if (video.srcObject) {
      video.srcObject.getTracks().forEach((t) => t.stop());
    }
    const constraints = {
      video: deviceId
        ? { deviceId: { exact: deviceId }, width: { ideal: 640 }, height: { ideal: 480 } }
        : { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    };
    const stream = await navigator.mediaDevices.getUserMedia(constraints);
    video.srcObject = stream;
    await video.play();
    state.cameraReady = true;
    const all = await navigator.mediaDevices.enumerateDevices();
    state.devices = all.filter((d) => d.kind === "videoinput");
  } catch (err) {
    state.cameraReady = false;
    $("camera-banner-msg").textContent =
      err?.name === "NotAllowedError"
        ? "Camera permission denied. Allow camera access in browser settings and retry."
        : "No webcam detected or camera busy. You can still use Dashboard, Database & Chat.";
    $("camera-banner").classList.remove("hidden");
  }
}

function runIntroSplash() {
  const overlay = $("intro-overlay");
  const fill = $("intro-fill");
  const start = performance.now();
  function step(now) {
    const elapsed = (now - start) / 1000;
    const target = state.cameraReady ? 1 : Math.min(0.88, (elapsed / 1.4) * 0.88);
    const cur = parseFloat(fill.dataset.p || "0");
    const next = cur + (target - cur) * 0.2;
    fill.dataset.p = String(next);
    fill.style.width = `${Math.min(100, Math.round(next * 100))}%`;
    if ((state.cameraReady && elapsed >= 0.7 && next >= 0.96) || elapsed >= 2.2) {
      fill.style.width = "100%";
      overlay.style.opacity = "0";
      setTimeout(() => overlay.classList.add("hidden"), 380);
      return;
    }
    requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

// ============================================================
// ADVANCEMENT TOAST & CHAT
// ============================================================

let toastTimeout = null;
function showAdvancement(title, sub, iconKey = "icon_book", soundName = "levelup") {
  $("toast-title").textContent = title;
  $("toast-sub").textContent = sub;
  const img = Assets.images[iconKey];
  $("toast-icon").style.backgroundImage = img ? `url("${img.src}")` : "";
  $("advancement-toast").classList.remove("hidden");
  Sound.play(soundName, 0.88);
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => $("advancement-toast").classList.add("hidden"), 4500);
}

function addChatMessage(text, color = "#FFFFFF") {
  const log = $("chat-log");
  const div = document.createElement("div");
  div.className = "chat-line";
  div.style.color = color;
  div.textContent = text;
  log.appendChild(div);
  while (log.children.length > 10) log.firstChild.remove();
  setTimeout(() => {
    if (!state.chatOpen) div.style.opacity = "0.25";
  }, 9500);
  setTimeout(() => {
    if (!state.chatOpen && div.parentNode) div.remove();
  }, 11500);
}

function getChatSuggestions(text) {
  if (!text.startsWith("/")) return { prefix: "", items: [] };
  const cmds = [
    "/heal", "/kill", "/respawn", "/options", "/dashboard", "/database",
    "/register", "/photobooth", "/layout", "/nametag", "/flash",
    "/hud", "/scoreboard", "/autopresent", "/mirror", "/clear", "/help",
  ];
  if (!text.includes(" ")) {
    const low = text.toLowerCase();
    return { prefix: "", items: cmds.filter((c) => c.startsWith(low)).slice(0, 7) };
  }
  const [rawCmd, arg = ""] = text.split(/ (.*)/s);
  const cmd = rawCmd.toLowerCase();
  if (cmd === "/heal" || cmd === "/kill") {
    const names = faceEngine.getLivingTracks().map((t) => (t.isIdentified ? t.name : `Player${t.trackId}`));
    const cands = ["@s", ...(names.length >= 2 ? ["@a"] : []), ...new Set(names)];
    const aLow = arg.trim().toLowerCase();
    return { prefix: `${rawCmd} `, items: cands.filter((c) => c.toLowerCase().startsWith(aLow)).slice(0, 7) };
  }
  return { prefix: "", items: [] };
}

function renderChatSuggestions() {
  const box = $("chat-suggestions");
  if (!state.chatOpen || !state.chatSuggItems.length) {
    box.classList.add("hidden");
    return;
  }
  box.innerHTML = "";
  state.chatSuggItems.forEach((item, idx) => {
    const el = document.createElement("div");
    el.className = `sugg-item${idx === state.chatSuggIdx ? " active" : ""}`;
    el.textContent = item;
    el.onclick = () => {
      const addSp = state.chatSuggPrefix === "" && ["/heal", "/kill", "/help"].includes(item);
      $("chat-input").value = `${state.chatSuggPrefix}${item}${addSp ? " " : ""}`;
      $("chat-input").focus();
      refreshChatSuggestions();
    };
    box.appendChild(el);
  });
  box.classList.remove("hidden");
}

function refreshChatSuggestions() {
  const { prefix, items } = getChatSuggestions($("chat-input").value);
  state.chatSuggPrefix = prefix;
  state.chatSuggItems = items;
  state.chatSuggIdx = 0;
  state.chatTabCycling = false;
  renderChatSuggestions();
}

function openChat(prefix = "") {
  hideAllOverlays();
  state.chatOpen = true;
  state.chatHistIdx = state.chatHistory.length;
  const inp = $("chat-input");
  inp.value = prefix;
  inp.classList.remove("hidden");
  inp.focus();
  refreshChatSuggestions();
}

function closeChat() {
  state.chatOpen = false;
  $("chat-input").value = "";
  $("chat-input").classList.add("hidden");
  $("chat-suggestions").classList.add("hidden");
}

function handleChatCommand(raw) {
  const [cmdRaw, arg = ""] = raw.trim().split(/\s+(.*)/s);
  const cmd = cmdRaw.toLowerCase();
  if (cmd === "/dashboard") openDashboard();
  else if (cmd === "/database" || cmd === "/remove") openDatabase();
  else if (cmd === "/register") openRegister();
  else if (cmd === "/options" || cmd === "/settings") openOptions();
  else if (cmd === "/photobooth") openPhotobooth();
  else if (cmd === "/layout" || cmd === "/filter") openLiveLayout();
  else if (cmd === "/nametag") toggleNametagDrop();
  else if (cmd === "/flash") toggleManualFlash();
  else if (cmd === "/mirror") {
    store.saveSettings({ mirror: !store.settings.mirror });
    addChatMessage(`Mirror: ${store.settings.mirror ? "ON" : "OFF"}`, "#FFFF55");
  } else if (cmd === "/hud") {
    store.saveSettings({ showHud: !store.settings.showHud });
    syncHudVisibility();
  } else if (cmd === "/scoreboard") {
    store.saveSettings({ showScoreboard: !store.settings.showScoreboard });
  } else if (cmd === "/autopresent") {
    store.saveSettings({ autoPresent: !store.settings.autoPresent });
    if (store.settings.autoPresent) faceEngine.checkInstantAutoPresent();
    addChatMessage(`Auto Present: ${store.settings.autoPresent ? "ON" : "OFF"}`, "#FFFF55");
  } else if (cmd === "/heal") {
    const healed = faceEngine.healTargets(arg || "@s");
    if (healed.length) {
      healed.forEach((t) => {
        state.killDotTracks.delete(t.trackId);
        state.healFlashes.set(t.trackId, performance.now());
        spawnHealHearts(t.trackId);
      });
      Sound.playOrb();
      addChatMessage(`Healed ${healed.map((t) => t.displayName).join(", ")} to 20 HP`, "#55FF55");
    } else addChatMessage(`No matching player for '${arg || "@s"}'`, "#FF5555");
  } else if (cmd === "/kill") {
    const targets = faceEngine.resolveTargets(arg || "@s");
    if (!targets.length) {
      addChatMessage(`No matching player for '${arg || "@s"}'`, "#FF5555");
      return;
    }
    targets.forEach((t) => state.killDotTracks.add(t.trackId));
    tickKillDot();
  } else if (cmd === "/respawn") {
    respawnAll();
  } else if (cmd === "/clear") {
    $("chat-log").innerHTML = "";
  } else if (cmd === "/help") {
    addChatMessage("--- Help ---", "#55FF55");
    addChatMessage("/register (R)  /database (B)  /dashboard (H)", "#FFFFFF");
    addChatMessage("/photobooth (P) /layout (L)   /options (O)", "#FFFFFF");
    addChatMessage("/nametag (Q)   /flash (F)     /hud (F1)", "#FFFF55");
    addChatMessage("/heal @s       /kill @s       /respawn", "#FFFF55");
  } else {
    addChatMessage(`Unknown command: ${cmd} (try /help)`, "#FF5555");
  }
}

// ============================================================
// COMBAT, DEATH, RESPAWN & NAMETAG DROP
// ============================================================

function triggerDamageOnTrack(trackId, amount, clickX, clickY, cause = "was slain") {
  const res = faceEngine.damageTrack(trackId, amount);
  if (!res) return;
  const now = performance.now();
  state.hurtFlashes.set(trackId, now);
  state.cameraHurtTs = now;
  state.cameraHurtDir = Math.random() < 0.5 ? -1 : 1;
  state.damagePopups.push({
    x: clickX,
    y: clickY - 12,
    vx: (Math.random() - 0.5) * 44,
    vy: -88,
    amount,
    ts: now,
  });
  for (let i = 0; i < 6; i++) {
    state.hitSparks.push({
      x: clickX,
      y: clickY,
      vx: (Math.random() - 0.5) * 140,
      vy: -60 - Math.random() * 80,
      key: i % 2 === 0 ? "particle_crit" : "particle_damage",
      size: 12 + (i % 3) * 3,
      ts: now,
    });
  }
  Sound.playHurt();
  if (res.justDied) handleTrackDeath(trackId, res.label, cause);
}

function handleTrackDeath(trackId, label, cause = "was slain") {
  state.killDotTracks.delete(trackId);
  if (!state.deadNames.some((n) => n.toLowerCase() === label.toLowerCase())) {
    state.deadNames.push(label);
  }
  addChatMessage(`${label} ${cause}`, "#FFFFFF");
  // Spawn vanilla smoke poof
  const box = state.currentHitBoxes.find((b) => b.trackId === trackId);
  const cx = box ? (box.x1 + box.x2) * 0.5 : stage.width * 0.5;
  const cy = box ? (box.y1 + box.y2) * 0.5 : stage.height * 0.5;
  const now = performance.now();
  for (let i = 0; i < 12; i++) {
    state.deathPoofs.push({
      x: cx + (Math.random() - 0.5) * 70,
      y: cy + (Math.random() - 0.5) * 90,
      vx: (Math.random() - 0.5) * 40,
      vy: -25 - Math.random() * 45,
      size: 20 + Math.random() * 14,
      ts: now,
      dur: 700 + Math.random() * 250,
    });
  }

  if (!faceEngine.hasLivingTracks()) {
    const names = state.deadNames.length >= 2 ? state.deadNames.join(", ") : label;
    state.lastDeathMsg = `${names} ${cause}`;
    state.isGameOver = true;
    showDeathScreen();
  }
}

function spawnHealHearts(trackId) {
  const box = state.currentHitBoxes.find((b) => b.trackId === trackId);
  const cx = box ? (box.x1 + box.x2) * 0.5 : stage.width * 0.5;
  const cy = box ? (box.y1 + box.y2) * 0.5 : stage.height * 0.5;
  const now = performance.now();
  for (let i = 0; i < 7; i++) {
    state.healHearts.push({
      x: cx + (Math.random() - 0.5) * 110,
      y: cy + (Math.random() - 0.5) * 80,
      vx: (Math.random() - 0.5) * 20,
      vy: -38 - Math.random() * 25,
      phase: Math.random() * Math.PI * 2,
      size: 16 + (i % 3) * 2,
      ts: now + i * 25,
    });
  }
}

function tickKillDot() {
  for (const tid of [...state.killDotTracks]) {
    const box = state.currentHitBoxes.find((b) => b.trackId === tid);
    const cx = box ? (box.x1 + box.x2) * 0.5 : stage.width * 0.5;
    const cy = box ? (box.y1 + box.y2) * 0.5 : stage.height * 0.5;
    triggerDamageOnTrack(tid, 4, cx, cy, "was killed");
  }
}
setInterval(() => {
  if (state.killDotTracks.size > 0) tickKillDot();
}, 1000);

function showDeathScreen() {
  hideAllOverlays();
  $("death-reason").textContent = state.lastDeathMsg || "You died";
  $("death-overlay").classList.remove("hidden");
}

function respawnAll() {
  state.isGameOver = false;
  state.deadNames = [];
  state.lastDeathMsg = "";
  state.killDotTracks.clear();
  $("death-overlay").classList.add("hidden");
  const names = faceEngine.respawnDead();
  Sound.playOrb();
  names.forEach((n) => addChatMessage(`${n} respawned`, "#AAAAAA"));
}

function toggleManualFlash() {
  store.saveSettings({ manualFlash: !store.settings.manualFlash });
  if (state.pbState !== "closed") syncPhotoboothFromSettings();
}

function toggleNametagDrop() {
  const cur = store.settings.showNametags;
  if (cur) {
    const now = performance.now();
    for (const spec of state.lastNametagSpecs.values()) {
      const dir = Math.random() < 0.5 ? -1 : 1;
      state.droppedNametags.push({
        ...spec,
        vx: dir * (40 + Math.random() * 34),
        vy: -135 - Math.random() * 35,
        rotVel: dir * (18 + Math.random() * 14),
        ts: now,
      });
    }
    store.saveSettings({ showNametags: false });
    Sound.playDrop();
  } else {
    store.saveSettings({ showNametags: true });
    Sound.playPickup();
  }
}

// ============================================================
// OVERLAY MANAGEMENT
// ============================================================

const OVERLAY_IDS = [
  "menu-overlay",
  "options-overlay",
  "dashboard-overlay",
  "photobooth-overlay",
  "layout-overlay",
  "register-overlay",
  "database-overlay",
  "death-overlay",
];

function hideAllOverlays() {
  closeChat();
  closeAllDropdowns();
  stopPbCountdown();
  state.pbFlashOverride = 0;
  if (state.pbState !== "closed") state.pbState = "closed";
  faceEngine.cancelRegistration();
  regTargetPlayerId = null;
  OVERLAY_IDS.forEach((id) => $(id).classList.add("hidden"));
  syncHudVisibility();
}

function anyModalVisible() {
  return OVERLAY_IDS.some((id) => !$(id).classList.contains("hidden"));
}

function syncHudVisibility() {
  const show = store.settings.showHud && state.pbState === "closed";
  $("hud-top-bar").classList.toggle("hidden", !show);
}

function openMenu() {
  hideAllOverlays();
  $("menu-overlay").classList.remove("hidden");
}

function closeMenu() {
  $("menu-overlay").classList.add("hidden");
  if (state.isGameOver) showDeathScreen();
}

// ============================================================
// OPTIONS DIALOG
// ============================================================

function populateOptionSelects() {
  if (!dd.optRatio) {
    dd.optRatio = new McSelect($("opt-ratio"), {
      onChange: (v) => store.saveSettings({ aspectRatio: v }),
    });
  }
  dd.optRatio.setItems([
    { value: "native", label: "Ratio: Native" },
    { value: "9:16", label: "Ratio: 9:16 Portrait" },
    { value: "16:9", label: "Ratio: 16:9 Wide" },
    { value: "4:3", label: "Ratio: 4:3 Classic" },
    { value: "3:4", label: "Ratio: 3:4 Portrait" },
    { value: "1:1", label: "Ratio: 1:1 Square" },
    { value: "4:5", label: "Ratio: 4:5 Social" },
    { value: "2:3", label: "Ratio: 2:3 Print 4x6" },
    { value: "free", label: "Ratio: Fill Window" },
  ]);

  if (!dd.optFlashColor) {
    dd.optFlashColor = new McSelect($("opt-flash-color"), {
      onChange: (v) => store.saveSettings({ flashColor: v }),
    });
  }
  dd.optFlashColor.setItems(
    PHOTOBOOTH_FLASH_COLORS.filter(([k]) => k !== "off").map(([k, lbl, val]) => ({
      value: k,
      label: `Flash Color: ${lbl}`,
      icon: Assets.makeColorSwatchUrl(val),
    }))
  );
}

function syncOptionsUI() {
  const s = store.settings;
  $("opt-camera").textContent = `Camera #${state.deviceIdx}`;
  $("opt-mirror").textContent = `Mirror: ${s.mirror ? "ON" : "OFF"}`;
  dd.optRatio?.setValue(s.aspectRatio, true);
  $("opt-manual-flash").textContent = `Flash: ${s.manualFlash ? "ON" : "OFF"}`;
  $("opt-auto-flash").textContent = `Auto Flash: ${s.autoFlash ? "ON" : "OFF"}`;
  dd.optFlashColor?.setValue(s.flashColor, true);
  $("opt-flash-strength").value = s.flashStrength;
  $("opt-flash-strength").disabled = !(s.manualFlash || s.autoFlash);
  $("opt-flash-strength-lbl").textContent = `Flash: ${s.flashStrength === 0 ? "OFF" : s.flashStrength + "%"}`;
  $("opt-auto-bright").textContent = `Auto Brightness: ${s.autoBrightness ? "ON" : "OFF"}`;
  $("opt-bright-level").value = s.brightnessLevel;
  $("opt-bright-level").disabled = !s.autoBrightness;
  $("opt-bright-level-lbl").textContent = `Brightness: ${s.brightnessLevel === 0 ? "OFF" : s.brightnessLevel + "%"}`;
  $("opt-hud").textContent = `HUD: ${s.showHud ? "ON" : "OFF"}`;
  $("opt-scoreboard").textContent = `Server: ${s.showScoreboard ? "ON" : "OFF"}`;
  $("opt-nametag").textContent = `Nametag: ${s.showNametags ? "ON" : "OFF"}`;
  $("opt-sound").textContent = `Sound: ${s.soundMuted ? "OFF" : "ON"}`;
  $("opt-auto-present").textContent = `Auto Present: ${s.autoPresent ? "ON" : "OFF"}`;
  const lo = LAYOUTS_BY_KEY[state.liveLayout];
  const fPair = PHOTOBOOTH_FILTERS.find(([k]) => k === state.activeFilter);
  $("opt-layout-filter").textContent = lo
    ? `Layout: ${lo.label}`
    : state.activeFilter !== "none" && fPair
      ? `Layout: ${fPair[1]}`
      : "Layout & Filter";
}

function openOptions() {
  if (!$("options-overlay").classList.contains("hidden")) {
    hideAllOverlays();
    return;
  }
  hideAllOverlays();
  syncOptionsUI();
  $("options-overlay").classList.remove("hidden");
}

// ============================================================
// DAILY ATTENDANCE + STANDALONE CALENDAR DIALOG
// ============================================================

function openDashboard() {
  if (!$("dashboard-overlay").classList.contains("hidden")) {
    hideAllOverlays();
    return;
  }
  hideAllOverlays();
  state.dashDate = new Date();
  state.dashMode = "daily";
  $("calendar-dialog").classList.add("hidden");
  $("dashboard-main").classList.remove("hidden");
  populateDailyCourses();
  populateHistoryCourses();
  renderDashboard();
  $("dashboard-overlay").classList.remove("hidden");
}

function populateDailyCourses() {
  const sessions = getSessionsForDate(state.dashDate);
  const def = getDefaultSessionForDate(state.dashDate);
  state.dashSessionId = def.session_id;
  const sel = $("dash-course-select");
  sel.innerHTML = "";
  for (const s of sessions) {
    const o = document.createElement("option");
    o.value = s.session_id;
    o.textContent = s.shortLabel;
    sel.appendChild(o);
  }
  sel.value = def.session_id;
}

function populateHistoryCourses() {
  const sel = $("dash-history-course");
  sel.innerHTML = `<option value="">All Courses</option>`;
  for (const c of getAllCourses()) {
    const o = document.createElement("option");
    o.value = c.session_id;
    o.textContent = c.courseFilterLabel;
    sel.appendChild(o);
  }
  sel.value = state.dashHistoryCourse;
}

function renderDashboard() {
  const isDaily = state.dashMode === "daily";
  $("dash-title").textContent = isDaily ? "DAILY ATTENDANCE" : "ATTENDANCE SUMMARY";
  $("dash-mode-btn").classList.toggle("active", !isDaily);
  $("dash-daily-controls").classList.toggle("hidden", !isDaily);
  $("dash-status-bar").classList.toggle("hidden", !isDaily);
  $("dash-filter-status").classList.toggle("hidden", !isDaily);
  $("dash-history-controls").classList.toggle("hidden", isDaily);
  $("dash-auto-btn").textContent = `Auto: ${store.settings.autoPresent ? "ON" : "OFF"}`;

  const q = $("dash-search").value.trim().toLowerCase();
  const thead = $("dash-thead");
  const tbody = $("dash-tbody");
  tbody.innerHTML = "";

  if (isDaily) {
    const iso = toIsoDate(state.dashDate);
    $("dash-date-btn").textContent = `${formatDateEn(state.dashDate)} ▼`;
    const sess = getSessionsForDate(state.dashDate).find((s) => s.session_id === state.dashSessionId);
    $("dash-course-meta").textContent = sess?.metaLabel || "";

    const stFilter = $("dash-filter-status").value;
    const allRows = store.getDailyRows(iso, state.dashSessionId);
    const rows = allRows.filter(
      (r) =>
        (!stFilter || r.status === stFilter) &&
        (!q || r.name.toLowerCase().includes(q) || r.nim.toLowerCase().includes(q))
    );

    thead.innerHTML = "<tr><th>NAME</th><th>NIM</th><th>TIME</th><th>STATUS</th><th>NOTE</th></tr>";
    $("dash-empty").classList.toggle("hidden", rows.length > 0);
    if (!rows.some((r) => r.player_id === state.dashSelectedPid)) {
      state.dashSelectedPid = rows[0]?.player_id || null;
    }

    rows.forEach((r) => {
      const tr = document.createElement("tr");
      if (r.player_id === state.dashSelectedPid) tr.className = "selected";
      const stLabel = r.status === "LATE" && r.late_minutes > 0 ? `Late +${r.late_minutes}m` : r.status;
      tr.innerHTML = `<td class="left">${r.name}</td><td>${r.nim}</td><td>${r.time || "--:--"}</td><td class="st-${r.status}">${stLabel}</td><td class="left">${r.note || "-"}</td>`;
      tr.onclick = () => {
        state.dashSelectedPid = r.player_id;
        $("dash-status-select").value = r.status;
        $("dash-note-input").value = r.note || "";
        renderDashboard();
      };
      tr.ondblclick = () => {
        Sound.playClick();
        store.toggleAttendanceStatus(r.player_id, iso, state.dashSessionId);
        renderDashboard();
      };
      tbody.appendChild(tr);
    });

    const selRow = rows.find((r) => r.player_id === state.dashSelectedPid);
    if (selRow) {
      $("dash-status-select").value = selRow.status;
      if (document.activeElement !== $("dash-note-input")) $("dash-note-input").value = selRow.note || "";
    }

    const cnt = { PRESENT: 0, LATE: 0, EXCUSED: 0, SICK: 0, ABSENT: 0 };
    allRows.forEach((r) => { cnt[r.status] = (cnt[r.status] || 0) + 1; });
    const pct = allRows.length ? Math.round(((cnt.PRESENT + cnt.LATE) / allRows.length) * 100) : 0;
    $("dash-summary").textContent = `Present: ${cnt.PRESENT} | Late: ${cnt.LATE} | Excused: ${cnt.EXCUSED} | Sick: ${cnt.SICK} | Absent: ${cnt.ABSENT} (${pct}%)`;
  } else {
    const tabs = $("dash-period-tabs");
    tabs.innerHTML = "";
    for (const [k, lbl] of [["today", "Today"], ["3d", "3D"], ["1w", "1W"], ["1m", "1M"], ["1s", "1S"], ["all", "All"]]) {
      const b = document.createElement("button");
      b.className = `mc-btn${state.dashPeriod === k ? " active" : ""}`;
      b.textContent = lbl;
      b.onclick = () => {
        Sound.playClick();
        state.dashPeriod = k;
        renderDashboard();
      };
      tabs.appendChild(b);
    }

    const rows = store
      .getPeriodSummary(state.dashPeriod, state.dashHistoryCourse || null)
      .filter((r) => !q || r.name.toLowerCase().includes(q) || r.nim.toLowerCase().includes(q));
    thead.innerHTML = "<tr><th>NAME</th><th>PRES</th><th>LATE</th><th>EXC</th><th>ABS</th><th>RATE</th></tr>";
    $("dash-empty").classList.toggle("hidden", rows.length > 0);
    rows.forEach((r) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td class="left">${r.name}</td><td>${r.PRESENT}</td><td>${r.LATE}</td><td>${r.EXCUSED + r.SICK}</td><td>${r.ABSENT}</td><td>${r.rate}%</td>`;
      tbody.appendChild(tr);
    });
    const avg = rows.length ? Math.round(rows.reduce((s, r) => s + r.rate, 0) / rows.length) : 0;
    $("dash-summary").textContent = `Students: ${rows.length} | Average Rate: ${avg}%`;
  }
}

function openCalendarDialog() {
  state.calViewYear = state.dashDate.getFullYear();
  state.calViewMonth = state.dashDate.getMonth();
  $("dashboard-main").classList.add("hidden");
  $("calendar-dialog").classList.remove("hidden");
  renderCalendarDialog();
}

function closeCalendarDialog() {
  $("calendar-dialog").classList.add("hidden");
  $("dashboard-main").classList.remove("hidden");
}

function renderCalendarDialog() {
  const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const mSel = $("cal-month");
  if (!mSel.options.length) {
    months.forEach((m, i) => {
      const o = document.createElement("option");
      o.value = String(i);
      o.textContent = m;
      mSel.appendChild(o);
    });
  }
  const ySel = $("cal-year");
  const curY = new Date().getFullYear();
  if (!ySel.options.length) {
    for (let y = curY - 4; y <= curY; y++) {
      const o = document.createElement("option");
      o.value = String(y);
      o.textContent = String(y);
      ySel.appendChild(o);
    }
  }
  mSel.value = String(state.calViewMonth);
  ySel.value = String(state.calViewYear);

  const grid = $("cal-grid");
  grid.innerHTML = "";
  const firstDay = (new Date(state.calViewYear, state.calViewMonth, 1).getDay() + 6) % 7;
  const daysInMonth = new Date(state.calViewYear, state.calViewMonth + 1, 0).getDate();
  const todayIso = toIsoDate(new Date());
  const selIso = toIsoDate(state.dashDate);
  const recorded = store.getRecordedDates();

  for (let i = 0; i < firstDay; i++) {
    const empty = document.createElement("button");
    empty.className = "cal-day";
    empty.disabled = true;
    grid.appendChild(empty);
  }
  for (let d = 1; d <= daysInMonth; d++) {
    const dt = new Date(state.calViewYear, state.calViewMonth, d);
    const iso = toIsoDate(dt);
    const btn = document.createElement("button");
    btn.className = "cal-day";
    if (iso === selIso) btn.classList.add("selected");
    else if (iso === todayIso) btn.classList.add("today");
    else if (recorded.has(iso)) btn.classList.add("has-rec");
    btn.textContent = recorded.has(iso) ? `${d}·` : String(d);
    btn.disabled = iso > todayIso;
    btn.onclick = () => {
      Sound.playClick();
      state.dashDate = dt;
      closeCalendarDialog();
      populateDailyCourses();
      renderDashboard();
    };
    grid.appendChild(btn);
  }
}

// ============================================================
// PHOTOBOOTH (P) & LIVE LAYOUT (L)
// ============================================================

function populatePhotoboothSelects() {
  const layoutItems = PHOTOBOOTH_LAYOUTS.map((l) => ({ value: l.key, label: l.label }));
  const timerItems = [
    { value: "0", label: "0s", icon: Assets.urls.icon_clock_off || "" },
    { value: "3", label: "3s", icon: Assets.urls.icon_clock || "" },
    { value: "5", label: "5s", icon: Assets.urls.icon_clock || "" },
    { value: "10", label: "10s", icon: Assets.urls.icon_clock || "" },
  ];
  const flashItems = PHOTOBOOTH_FLASH_COLORS.map(([k, lbl, val]) => ({
    value: k,
    label: lbl,
    icon: Assets.makeColorSwatchUrl(val),
  }));
  const frameItems = PHOTOBOOTH_FRAME_THEMES.map(([k, lbl, bg, fg]) => ({
    value: k,
    label: lbl,
    icon: Assets.makeFrameIconUrl(bg, fg),
  }));
  const borderItems = PHOTOBOOTH_BORDER_DECOR.map(([k, lbl]) => ({
    value: k,
    label: lbl,
    icon: Assets.makeBorderIconUrl(k),
  }));
  const filterItems = PHOTOBOOTH_FILTERS.map(([k, lbl]) => ({
    value: k,
    label: lbl,
    icon: Assets.makeFilterIconUrl(k),
  }));

  const previewHover = (lKey, fKey, bKey) => {
    renderStripMiniPreview($("pb-left-preview"), lKey, fKey, bKey, state.pbCaptured);
  };

  if (!dd.pbLayout) {
    dd.pbLayout = new McSelect($("pb-layout"), {
      onChange: () => syncPhotoboothFromSettings(),
      onHover: (v) => previewHover(v, dd.pbFrame.getValue(), dd.pbBorder.getValue()),
    });
    dd.pbTimer = new McSelect($("pb-timer"), {
      onChange: (v) => { state.pbTimerSec = Number(v); syncPhotoboothFromSettings(); },
    });
    dd.pbFlash = new McSelect($("pb-flash"), {
      onChange: (k) => {
        state.pbUserFlashOverride = k;
        if (k !== "off") {
          store.saveSettings({ flashColor: k, manualFlash: true });
        } else {
          store.saveSettings({ manualFlash: false });
          state.pbFlashOverride = 0;
        }
      },
    });
    dd.pbFrame = new McSelect($("pb-frame"), {
      onChange: () => syncPhotoboothFromSettings(),
      onHover: (v) => previewHover(dd.pbLayout.getValue(), v, dd.pbBorder.getValue()),
    });
    dd.pbBorder = new McSelect($("pb-border"), {
      onChange: () => syncPhotoboothFromSettings(),
      onHover: (v) => previewHover(dd.pbLayout.getValue(), dd.pbFrame.getValue(), v),
    });
    dd.pbFilter = new McSelect($("pb-filter"), {
      onChange: (v) => { state.activeFilter = v; },
      onHover: (v) => { state.activeFilter = v; },
    });

    dd.llFilter = new McSelect($("ll-filter"), {
      onChange: (v) => { state.activeFilter = v; },
      onHover: (v) => { state.activeFilter = v; },
    });
    dd.llLayout = new McSelect($("ll-layout"), {
      onChange: (v) => { state.liveLayout = v; },
      onHover: (v) => { state.liveLayout = v; },
    });
    dd.llFrame = new McSelect($("ll-frame"), {
      onChange: (v) => { state.liveFrame = v; },
      onHover: (v) => { state.liveFrame = v; },
    });
    dd.llBorder = new McSelect($("ll-border"), {
      onChange: (v) => { state.liveBorder = v; },
      onHover: (v) => { state.liveBorder = v; },
    });
  }

  dd.pbLayout.setItems(layoutItems);
  dd.pbTimer.setItems(timerItems);
  dd.pbTimer.setValue(String(state.pbTimerSec), true);
  dd.pbFlash.setItems(flashItems);
  dd.pbFrame.setItems(frameItems);
  dd.pbBorder.setItems(borderItems);
  if (!dd.pbBorder.getValue() || dd.pbBorder.getValue() === "none") dd.pbBorder.setValue("creeper", true);
  dd.pbFilter.setItems(filterItems);

  dd.llFilter.setItems(filterItems);
  dd.llLayout.setItems([{ value: "off", label: "Off (Single Cam)" }, ...layoutItems]);
  dd.llFrame.setItems(frameItems);
  dd.llBorder.setItems(borderItems);
  if (!dd.llBorder.getValue() || dd.llBorder.getValue() === "none") dd.llBorder.setValue("creeper", true);
}

function getEffectivePbFlash() {
  if (state.pbUserFlashOverride !== null) return state.pbUserFlashOverride;
  const active = store.settings.manualFlash || (store.settings.autoFlash && state.flashActive);
  if (!active) return "off";
  return store.settings.flashColor || "white";
}

function syncPhotoboothFromSettings() {
  dd.pbFlash?.setValue(getEffectivePbFlash(), true);
  dd.pbFilter?.setValue(state.activeFilter, true);
  dd.pbTimer?.setValue(String(state.pbTimerSec), true);
  $("pb-autosave").textContent = `Auto Save: ${store.settings.photoboothAutoSave ? "ON" : "OFF"}`;
  $("pb-nametag").textContent = `Nametag: ${store.settings.showNametags ? "ON" : "OFF"}`;
  $("pb-timer-text").innerHTML = `${state.pbTimerSec}<span class="unit-s">s</span>`;
  const tIcon = $("pb-timer-icon");
  if (tIcon) tIcon.src = state.pbTimerSec > 0 ? (Assets.urls.icon_clock || "") : (Assets.urls.icon_clock_off || "");
  const lKey = dd.pbLayout?.getValue() || "strip_4";
  const fKey = dd.pbFrame?.getValue() || "white";
  const bKey = dd.pbBorder?.getValue() || "creeper";
  const lo = LAYOUTS_BY_KEY[lKey] || PHOTOBOOTH_LAYOUTS[0];
  $("pb-top-pill").innerHTML = `PHOTOBOOTH · ${lo.label} · ${state.pbTimerSec}<span class="unit-s">s</span>`;
  renderStripMiniPreview($("pb-left-preview"), lo.key, fKey, bKey, state.pbCaptured);
}

function openPhotobooth() {
  if (state.pbState !== "closed") {
    hideAllOverlays();
    return;
  }
  hideAllOverlays();
  state.pbUserFlashOverride = null;
  state.pbState = "ready";
  state.pbCaptured = [];
  $("photobooth-overlay").classList.remove("hidden");
  enterPbReady();
  syncHudVisibility();
}

function enterPbReady() {
  stopPbCountdown();
  state.pbState = "ready";
  state.pbCaptured = [];
  state.pbFlashOverride = 0;
  $("pb-top-pill").classList.remove("hidden");
  $("pb-left-wrap").classList.remove("hidden");
  $("pb-quick-timer").classList.remove("hidden");
  $("pb-outside-bar").classList.remove("hidden");
  $("pb-shutter").classList.remove("hidden");
  $("pb-options-btn").classList.remove("hidden");
  $("pb-exit-btn").textContent = "Close";
  $("pb-options-panel").classList.add("hidden");
  $("pb-preview-panel").classList.add("hidden");
  $("pb-countdown").classList.add("hidden");
  syncPhotoboothFromSettings();
}

let pbInterval = null;
function stopPbCountdown() {
  if (pbInterval) {
    clearInterval(pbInterval);
    pbInterval = null;
  }
}

function startPbCapture() {
  closeAllDropdowns();
  const lo = LAYOUTS_BY_KEY[dd.pbLayout?.getValue()] || PHOTOBOOTH_LAYOUTS[0];
  state.pbState = "capturing";
  state.pbTargetShots = lo.shots;
  state.pbCaptured = [];
  $("pb-options-panel").classList.add("hidden");
  $("pb-quick-timer").classList.add("hidden");
  $("pb-shutter").classList.add("hidden");
  $("pb-options-btn").classList.add("hidden");
  $("pb-exit-btn").textContent = "Cancel";
  beginNextPbShot();
}

function beginNextPbShot() {
  if (state.pbState !== "capturing") return;
  const lo = LAYOUTS_BY_KEY[dd.pbLayout?.getValue()] || PHOTOBOOTH_LAYOUTS[0];
  renderStripMiniPreview(
    $("pb-left-preview"),
    lo.key,
    dd.pbFrame?.getValue() || "white",
    dd.pbBorder?.getValue() || "creeper",
    state.pbCaptured,
    state.pbCaptured.length
  );
  const fk = getEffectivePbFlash();
  if (fk !== "off") {
    state.pbFlashOverride = 0.82;
    state.pbFlashColor = resolveFlashHex(fk, state.pbCaptured.length) || "#FFFFFF";
  } else {
    state.pbFlashOverride = 0;
  }
  $("pb-top-pill").textContent = `SHOT ${state.pbCaptured.length + 1} / ${state.pbTargetShots}`;
  if (state.pbTimerSec <= 0) {
    $("pb-countdown").classList.add("hidden");
    setTimeout(snapPbPhoto, 220);
    return;
  }
  state.pbCountdown = state.pbTimerSec;
  $("pb-countdown").innerHTML = `${state.pbCountdown}<span class="unit-s">s</span>`;
  $("pb-countdown").classList.remove("hidden");
  stopPbCountdown();
  pbInterval = setInterval(() => {
    if (state.pbState !== "capturing") {
      stopPbCountdown();
      return;
    }
    state.pbCountdown -= 1;
    if (state.pbCountdown <= 0) {
      stopPbCountdown();
      $("pb-countdown").classList.add("hidden");
      snapPbPhoto();
    } else {
      $("pb-countdown").innerHTML = `${state.pbCountdown}<span class="unit-s">s</span>`;
    }
  }, 1000);
}

function snapPbPhoto() {
  if (state.pbState !== "capturing") return;
  state.pbShutterBurst = true;
  const snap = document.createElement("canvas");
  snap.width = workCam.width || 640;
  snap.height = workCam.height || 480;
  const s = snap.getContext("2d");
  s.drawImage(workCam, 0, 0);
  // Burn nametags if enabled
  if (store.settings.showNametags) {
    for (const t of faceEngine.getLivingTracks()) {
      drawNametagOnCtx(s, t.bbox, t.displayName, t.nim, snap.width, snap.height);
    }
  }
  state.pbCaptured.push(snap);
  Sound.playPop();
  setTimeout(() => {
    state.pbShutterBurst = false;
    if (state.pbState !== "capturing") return;
    if (state.pbCaptured.length >= state.pbTargetShots) finishPbCapture();
    else setTimeout(beginNextPbShot, 300);
  }, 180);
}

function finishPbCapture() {
  stopPbCountdown();
  state.pbFlashOverride = 0;
  state.pbState = "preview";
  state.pbAlreadySaved = false;
  $("pb-top-pill").classList.add("hidden");
  $("pb-left-wrap").classList.add("hidden");
  $("pb-outside-bar").classList.add("hidden");
  const lo = LAYOUTS_BY_KEY[dd.pbLayout?.getValue()] || PHOTOBOOTH_LAYOUTS[0];
  const resultCanvas = renderHighResPhotobooth(
    state.pbCaptured,
    lo.key,
    dd.pbFrame?.getValue() || "white",
    dd.pbBorder?.getValue() || "creeper"
  );
  state.pbResultUrl = resultCanvas.toDataURL("image/png");
  $("pb-result-img").src = state.pbResultUrl;
  $("pb-preview-panel").classList.remove("hidden");
  if (store.settings.photoboothAutoSave) {
    savePbPng(true);
  } else {
    $("pb-save-btn").textContent = "Save PNG";
    $("pb-save-btn").disabled = false;
    $("pb-save-info").textContent = "Not saved yet";
    $("pb-save-info").className = "mc-notice";
  }
}

function savePbPng(auto = false) {
  if (state.pbAlreadySaved || !state.pbResultUrl) return;
  state.pbAlreadySaved = true;
  $("pb-save-btn").textContent = "Saved";
  $("pb-save-btn").disabled = true;
  const fname = `mineface_${dd.pbLayout?.getValue() || "strip_4"}_${Date.now()}.png`;
  const a = document.createElement("a");
  a.href = state.pbResultUrl;
  a.download = fname;
  document.body.appendChild(a);
  a.click();
  a.remove();
  Sound.playLevelup();
  $("pb-save-info").textContent = `${auto ? "Auto-saved" : "Saved"}: ${fname}`;
  $("pb-save-info").className = "mc-notice ok";
}

function openLiveLayout() {
  if (!$("layout-overlay").classList.contains("hidden")) {
    hideAllOverlays();
    return;
  }
  hideAllOverlays();
  dd.llFilter?.setValue(state.activeFilter, true);
  dd.llLayout?.setValue(state.liveLayout, true);
  dd.llFrame?.setValue(state.liveFrame, true);
  dd.llBorder?.setValue(state.liveBorder, true);
  $("layout-overlay").classList.remove("hidden");
}

// ============================================================
// REGISTER & DATABASE DIALOGS
// ============================================================

function openRegister(prefillPlayer = null) {
  hideAllOverlays();
  regTargetPlayerId = prefillPlayer ? prefillPlayer.player_id : null;
  $("reg-name").value = prefillPlayer ? prefillPlayer.name : "";
  $("reg-nim").value = prefillPlayer ? prefillPlayer.nim : "";
  $("reg-name").readOnly = Boolean(prefillPlayer);
  $("reg-nim").readOnly = Boolean(prefillPlayer);
  $("reg-name").classList.remove("invalid");
  $("reg-nim").classList.remove("invalid");
  $("reg-status").classList.add("hidden");
  $("reg-progress-wrap").classList.add("hidden");
  $("reg-start").classList.remove("hidden");
  $("reg-save").classList.add("hidden");
  $("register-overlay").classList.remove("hidden");
  if (prefillPlayer) {
    $("reg-status").textContent = `Scan face for ${prefillPlayer.name} (${prefillPlayer.player_id})`;
    $("reg-status").className = "mc-notice";
    $("reg-status").classList.remove("hidden");
    $("reg-start").focus();
  } else {
    $("reg-name").focus();
  }
}

function openDatabase() {
  if (!$("database-overlay").classList.contains("hidden")) {
    hideAllOverlays();
    return;
  }
  hideAllOverlays();
  $("db-search").value = "";
  $("db-feedback").classList.add("hidden");
  renderDatabase();
  $("database-overlay").classList.remove("hidden");
}

function renderDatabase() {
  const q = $("db-search").value.trim().toLowerCase();
  const list = store
    .listPlayers()
    .filter((p) => !q || p.name.toLowerCase().includes(q) || p.nim.includes(q) || p.player_id.toLowerCase().includes(q));
  const tbody = $("db-tbody");
  tbody.innerHTML = "";
  $("db-empty").classList.toggle("hidden", list.length > 0);
  if (!list.some((p) => p.player_id === state.dbSelectedId)) state.dbSelectedId = list[0]?.player_id || null;
  for (const p of list) {
    const tr = document.createElement("tr");
    if (p.player_id === state.dbSelectedId) tr.className = "selected";
    const hasFace = Array.isArray(p.descriptors) && p.descriptors.length > 0;
    const faceCell = hasFace ? `<span class="txt-green">OK</span>` : `<span class="txt-yellow">NONE</span>`;
    tr.innerHTML = `<td>${p.player_id}</td><td class="left">${p.name}</td><td>${p.nim}</td><td>${faceCell}</td>`;
    tr.onclick = () => {
      state.dbSelectedId = p.player_id;
      $("db-edit-name").value = p.name;
      $("db-edit-nim").value = p.nim;
      renderDatabase();
    };
    tbody.appendChild(tr);
  }
  const sel = list.find((p) => p.player_id === state.dbSelectedId);
  $("db-edit-name").value = sel ? sel.name : "";
  $("db-edit-nim").value = sel ? sel.nim : "";
  $("db-save-btn").disabled = !sel;
  $("db-scan-btn").disabled = !sel;
  $("db-delete-btn").disabled = !sel;
}

// ============================================================
// CANVAS RENDERING (VIDEO + FILTERS + LIVE LAYOUT + HUD + FX)
// ============================================================

function drawNametagOnCtx(ctx, bbox, name, nim, fw, fh) {
  const [x1, y1, x2, y2] = bbox;
  const bw = Math.max(24, x2 - x1);
  const bh = Math.max(24, y2 - y1);
  const pt = Math.max(10, Math.min(20, Math.round(bw * 0.14)));
  ctx.save();
  ctx.font = `bold ${pt}px "Minecraft Ten", monospace`;
  const nw = ctx.measureText(name).width;
  const subPt = Math.max(8, Math.round(pt * 0.65));
  ctx.font = `${subPt}px "Minecraft Ten", monospace`;
  const nimW = nim ? ctx.measureText(nim).width : 0;
  const padX = 8;
  const padY = 4;
  const tw = Math.max(54, Math.max(nw, nimW) + padX * 2);
  const th = pt + (nim ? subPt + 4 : 0) + padY * 2;
  const cx = (x1 + x2) * 0.5;
  const tx = Math.max(2, Math.min(fw - tw - 2, cx - tw * 0.5));
  const ty = Math.max(2, y1 - Math.max(8, bh * 0.12) - th);
  ctx.fillStyle = "rgba(0,0,0,0.45)";
  ctx.fillRect(tx, ty, tw, th);
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  ctx.font = `bold ${pt}px "Minecraft Ten", monospace`;
  ctx.fillStyle = "#282828";
  ctx.fillText(name, tx + tw * 0.5 + 1, ty + padY + 1);
  ctx.fillStyle = "#FFFFFF";
  ctx.fillText(name, tx + tw * 0.5, ty + padY);
  if (nim) {
    ctx.font = `${subPt}px "Minecraft Ten", monospace`;
    ctx.fillStyle = "#DCDCDC";
    ctx.fillText(nim, tx + tw * 0.5, ty + padY + pt + 3);
  }
  ctx.restore();
}

function targetRatioValue(code) {
  const map = { "9:16": 9 / 16, "16:9": 16 / 9, "4:3": 4 / 3, "3:4": 3 / 4, "1:1": 1, "4:5": 4 / 5, "2:3": 2 / 3 };
  return map[code] || null;
}

function drawMinecraftHud(ctx, W, H, nowMs) {
  if (!store.settings.showHud || state.pbState !== "closed") return;
  const gui = Assets.images.gui;
  const icons = Assets.images.icons;
  if (!gui || !icons) return;

  ctx.save();
  ctx.imageSmoothingEnabled = false;

  // Exact desktop scale = 2 (364x44px hotbar); scales smoothly down ONLY on narrow mobile <400px
  const scale = W < 400 ? Math.max(1.2, (W - 16) / 182) : 2;
  const hbW = Math.round(182 * scale);
  const hbH = Math.round(22 * scale);
  const hbX = Math.round((W - hbW) / 2);
  const hbY = H - hbH - 8;
  ctx.drawImage(gui, 0, 0, 182, 22, hbX, hbY, hbW, hbH);

  const selSz = Math.round(24 * scale);
  ctx.drawImage(
    gui,
    0,
    22,
    24,
    24,
    Math.round(hbX + state.selectedSlot * 20 * scale - scale),
    Math.round(hbY - scale),
    selSz,
    selSz
  );

  // XP bar directly above hotbar + bright green XP level number (matches ui/hud.py)
  const xpH = Math.round(5 * scale);
  const xpY = hbY - Math.round(6 * scale);
  ctx.drawImage(icons, 0, 64, 182, 5, hbX, xpY, hbW, xpH);
  const living = faceEngine.getLivingTracks();
  const peopleCount = living.length;
  const knownCount = living.filter((t) => t.isIdentified).length;
  const unknownCount = Math.max(0, peopleCount - knownCount);
  const xpFill = Math.min(1, peopleCount / 5);
  if (xpFill > 0) {
    ctx.drawImage(icons, 0, 69, Math.round(182 * xpFill), 5, hbX, xpY, Math.round(hbW * xpFill), xpH);
  }

  ctx.font = `bold ${Math.round(11 * (scale / 2))}px "Minecraft Ten", monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  const lvlY = xpY - 1;
  ctx.fillStyle = "#000000";
  ctx.fillText(String(peopleCount), hbX + hbW / 2 + 1, lvlY + 1);
  ctx.fillStyle = "#80FF20";
  ctx.fillText(String(peopleCount), hbX + hbW / 2, lvlY);

  // Status Bars: FIFO Multi-Player Hearts + Armor above top Hearts + Hunger (exact ui/hud.py math)
  const iconScale = 1.8 * (scale / 2);
  const iconSz = Math.max(10, Math.round(9 * iconScale));
  const iconStep = Math.max(8, Math.round(8 * iconScale));
  const rowStep = iconSz + 3;
  const bars = living.length ? living : [{ trackId: 0, displayName: "", health: 20, maxHealth: 20, lastDamageMs: 0 }];
  const baseHeartY = xpY - iconSz - 3;
  const hungerX = hbX + hbW - 10 * iconStep - Math.round(iconScale);

  // 1. Armor Bar (shown when at least 1 player is detected, sits cleanly above highest FIFO heart bar)
  if (peopleCount > 0) {
    const armorY = baseHeartY - bars.length * rowStep;
    for (let i = 0; i < 10; i++) {
      const ax = hbX + i * iconStep;
      ctx.drawImage(icons, 16, 9, 9, 9, ax, armorY, iconSz, iconSz);
      ctx.drawImage(icons, 34, 9, 9, 9, ax, armorY, iconSz, iconSz);
    }
  }

  // 2. FIFO Health Bars (index 0 = first entered -> bottom bar; index 1+ stacked upward + hurt/low-HP flash)
  const flashOn = Math.floor(nowMs / 180) % 2 === 0;
  const multiBars = bars.length >= 2;
  const barRightX = hbX + 10 * iconStep + 4;

  bars.forEach((tr, bIdx) => {
    const hy = baseHeartY - bIdx * rowStep;
    const hp = Math.max(0, Math.min(20, Math.round(tr.health)));
    const recentlyHurt = tr.lastDamageMs > 0 && nowMs - tr.lastDamageMs < 650;
    const isFlash = flashOn && (recentlyHurt || (hp > 0 && hp < 6));
    const bgU = isFlash ? 25 : 16;
    const fullU = isFlash ? 70 : 52;
    const halfU = isFlash ? 79 : 61;

    for (let i = 0; i < 10; i++) {
      const hx = hbX + i * iconStep;
      ctx.drawImage(icons, bgU, 0, 9, 9, hx, hy, iconSz, iconSz);
      const hpNeed = (i + 1) * 2;
      if (hp >= hpNeed) ctx.drawImage(icons, fullU, 0, 9, 9, hx, hy, iconSz, iconSz);
      else if (hp === hpNeed - 1) ctx.drawImage(icons, halfU, 0, 9, 9, hx, hy, iconSz, iconSz);
    }

    if (multiBars) {
      ctx.font = `bold 9px "Minecraft Ten", monospace`;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      const pname = tr.displayName && tr.displayName !== "???" ? tr.displayName : `P${bIdx + 1}`;
      const tagTxt = bIdx === 0 ? `#1` : `#${bIdx + 1} ${pname}`;
      ctx.fillStyle = "#1E1E1E";
      ctx.fillText(tagTxt, barRightX + 1, hy + iconSz / 2 + 1);
      ctx.fillStyle = "#EBEBEB";
      ctx.fillText(tagTxt, barRightX, hy + iconSz / 2);
    }
  });

  // 3. Hunger Bar (right side)
  for (let i = 0; i < 10; i++) {
    const hx = hungerX + i * iconStep;
    ctx.drawImage(icons, 16, 27, 9, 9, hx, baseHeartY, iconSz, iconSz);
    ctx.drawImage(icons, 52, 27, 9, 9, hx, baseHeartY, iconSz, iconSz);
  }

  // 4. MineFace Server Scoreboard (vertically centered right edge — exact ui/hud.py layout!)
  if (store.settings.showScoreboard && W >= 380) {
    const isSmall = W < 700 || H < 500;
    const sbW = isSmall ? 160 : 215;
    const sbH = isSmall ? 90 : 105;
    const sbX = W - sbW - 8;
    const sbY = Math.round((H - sbH) / 2);

    ctx.fillStyle = "rgba(0,0,0,0.51)";
    ctx.fillRect(sbX, sbY, sbW, sbH);

    ctx.font = `bold ${isSmall ? 10 : 12}px "Minecraft Ten", monospace`;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillStyle = "#3C3C14";
    ctx.fillText("MineFace Server", sbX + sbW / 2 + 1, sbY + 6);
    ctx.fillStyle = "#FFFF55";
    ctx.fillText("MineFace Server", sbX + sbW / 2, sbY + 5);

    ctx.fillStyle = "rgba(255,255,255,0.24)";
    ctx.fillRect(sbX + 4, sbY + 21, sbW - 8, 1);

    const statusText = peopleCount > 0 ? "Active" : "Searching...";
    const statusColor = peopleCount > 0 ? "#55FF55" : "#FFFF55";
    const lines = [
      ["Status:", statusText, statusColor],
      ["ONLINE:", String(knownCount), "#55FF55"],
      ["UNKNOWN:", String(unknownCount), unknownCount > 0 ? "#FF5555" : "#AAAAAA"],
    ];

    ctx.font = `${isSmall ? 9 : 11}px "Minecraft Ten", monospace`;
    const leftW = isSmall ? 58 : 72;
    const lineH = isSmall ? 17 : 20;
    let yCur = sbY + 28;
    lines.forEach(([lbl, val, col], idx) => {
      ctx.textAlign = "left";
      ctx.fillStyle = "#DCDCDC";
      ctx.fillText(lbl, sbX + 7, yCur);
      ctx.fillStyle = col;
      ctx.fillText(val, sbX + 7 + leftW, yCur);
      ctx.textAlign = "right";
      ctx.fillStyle = "#FF5555";
      ctx.fillText(String(3 - idx), sbX + sbW - 7, yCur);
      yCur += lineH;
    });
  }

  ctx.restore();
}

let frameTick = 0;
function renderLoop(nowMs) {
  requestAnimationFrame(renderLoop);
  const W = window.innerWidth;
  const H = window.innerHeight;
  if (stage.width !== W || stage.height !== H) {
    stage.width = W;
    stage.height = H;
  }

  faceEngine.tick(nowMs);
  const s = store.settings;

  // 1. Capture live camera frame into workCam (with mirror + brightness)
  const hasVid = state.cameraReady && video.videoWidth > 0 && video.videoHeight > 0;
  let activeCanvas = workCam;
  let liveLayoutSlots = null;
  let liveCropInfo = null;

  if (hasVid) {
    const vw = video.videoWidth;
    const vh = video.videoHeight;
    if (workCam.width !== vw || workCam.height !== vh) {
      workCam.width = vw;
      workCam.height = vh;
    }
    wctx.save();
    wctx.setTransform(1, 0, 0, 1, 0, 0);
    if (s.mirror) {
      wctx.translate(vw, 0);
      wctx.scale(-1, 1);
    }
    wctx.drawImage(video, 0, 0, vw, vh);
    wctx.restore();

    // Fast GPU-friendly brightness boost (no slow ctx.filter!)
    if (s.autoBrightness && state.brightBoost > 0.03) {
      wctx.save();
      wctx.globalCompositeOperation = "screen";
      wctx.fillStyle = `rgba(255,255,255,${Math.min(0.45, state.brightBoost * 0.42).toFixed(2)})`;
      wctx.fillRect(0, 0, vw, vh);
      wctx.restore();
    }

    // Ultra-fast ambient light sampling via tiny 32x18 canvas every 18 frames (<0.05ms, ZERO GPU stall!)
    frameTick += 1;
    if (frameTick % 18 === 1) {
      lumaCtx.drawImage(video, 0, 0, 32, 18);
      const sample = lumaCtx.getImageData(0, 0, 32, 18).data;
      let sum = 0, cnt = 0;
      for (let i = 0; i < sample.length; i += 16) {
        sum += sample[i] * 0.299 + sample[i + 1] * 0.587 + sample[i + 2] * 0.114;
        cnt += 1;
      }
      const luma = cnt ? sum / cnt : 128;
      state.ambientLuma = state.ambientLuma * 0.7 + luma * 0.3;
      if (s.autoFlash && s.flashStrength > 0) {
        if (!state.flashActive && state.ambientLuma < 75) state.flashActive = true;
        else if (state.flashActive && state.ambientLuma > 120) state.flashActive = false;
      } else state.flashActive = false;

      if (!$("options-overlay").classList.contains("hidden")) {
        $("opt-luma").textContent = `LIGHT: ${Math.round(state.ambientLuma)}`;
        const fs = $("opt-flash-state");
        if ((s.manualFlash || s.autoFlash) && (s.manualFlash || state.flashActive)) {
          fs.textContent = "FLASH ON";
          fs.className = "txt-yellow";
        } else if (s.autoBrightness && state.brightBoost > 0.05) {
          fs.textContent = "BRIGHTNESS+";
          fs.className = "txt-cyan";
        } else {
          fs.textContent = "BRIGHT";
          fs.className = "txt-green";
        }
      }
    }

    // Async face detection/recognition
    faceEngine.detectFromCanvas(workCam);

    // Update registration progress UI if open
    if (faceEngine.regSession && !$("register-overlay").classList.contains("hidden")) {
      const reg = faceEngine.regSession;
      $("reg-status").textContent = reg.status;
      $("reg-status").className = reg.done ? "mc-notice ok" : "mc-notice";
      $("reg-status").classList.remove("hidden");
      $("reg-progress-wrap").classList.remove("hidden");
      $("reg-progress-bar").style.width = `${Math.round((reg.samples.length / reg.target) * 100)}%`;
      if (reg.done) {
        $("reg-start").classList.add("hidden");
        $("reg-save").classList.remove("hidden");
      }
    }

    // Apply active live filter onto workCam
    const living = faceEngine.getLivingTracks();
    const faceBoxes = living.map((t) => t.bbox);
    if (state.activeFilter && state.activeFilter !== "none") {
      applyWebFilter(wctx, workCam, state.activeFilter, faceBoxes, nowMs / 1000);
    }

    // Live Multi-Cam Framed Mode (suspended during Photobooth!)
    const useLiveFrame = state.liveLayout !== "off" && state.pbState === "closed";
    if (useLiveFrame) {
      if (s.showNametags) {
        for (const t of living) drawNametagOnCtx(wctx, t.bbox, t.displayName, t.nim, vw, vh);
      }
      const res = renderLiveFramedCanvas(workCam, state.liveLayout, state.liveFrame, state.liveBorder, framedCanvas);
      liveLayoutSlots = res.slots;
      liveCropInfo = res.cropInfo;
      activeCanvas = framedCanvas;
    }
  }

  // Update smooth flash & brightness boost
  const flashCap = s.flashStrength / 100;
  const flashTarget = s.manualFlash ? flashCap : s.autoFlash && state.flashActive ? flashCap * 0.85 : 0;
  state.flashLevel += (flashTarget - state.flashLevel) * 0.18;
  const brightCap = s.brightnessLevel / 100;
  const brightTarget = s.autoBrightness ? Math.min(1, Math.max(0.25 * brightCap, (140 - state.ambientLuma) / 140)) : 0;
  state.brightBoost += (brightTarget - state.brightBoost) * 0.2;

  // 2. Paint stage background & screen flash
  const effFlash = state.pbFlashOverride > 0.01 ? state.pbFlashOverride : state.flashLevel;
  const effColor =
    state.pbFlashOverride > 0.01
      ? state.pbFlashColor
      : resolveFlashHex(s.flashColor, Math.floor(nowMs / 1800)) || "#FFFFFF";

  sctx.fillStyle = "#0b0b0b";
  sctx.fillRect(0, 0, W, H);
  if (effFlash > 0.01) {
    sctx.save();
    sctx.globalAlpha = Math.min(1, effFlash);
    sctx.fillStyle = effColor;
    sctx.fillRect(0, 0, W, H);
    sctx.restore();
  }

  // 3. Compute videoRect (preserving full frame + bottom Hotbar clearance for Live Layout!)
  state.currentHitBoxes = [];
  if (hasVid) {
    const fw = activeCanvas.width;
    const fh = activeCanvas.height;
    const useLiveFrame = state.liveLayout !== "off" && state.pbState === "closed";

    let sx = 0, sy = 0, sw = fw, sh = fh;
    let vx = 0, vy = 0, vwDraw = W, vhDraw = H;

    if (useLiveFrame) {
      const topPad = s.showHud ? 50 : 10;
      const botPad = s.showHud ? 120 : 10;
      const aw = Math.max(80, W - 16);
      const ah = Math.max(80, H - topPad - botPad);
      const sc = Math.min(aw / fw, ah / fh);
      vwDraw = Math.round(fw * sc);
      vhDraw = Math.round(fh * sc);
      vx = Math.round((W - vwDraw) / 2);
      vy = topPad + Math.round((ah - vhDraw) / 2);
    } else if (s.aspectRatio === "free") {
      const ar = W / Math.max(1, H);
      if (fw / fh > ar) {
        sw = Math.round(fh * ar);
        sx = Math.floor((fw - sw) / 2);
      } else {
        sh = Math.round(fw / ar);
        sy = Math.floor((fh - sh) / 2);
      }
      vx = 0; vy = 0; vwDraw = W; vhDraw = H;
    } else {
      const tAr = targetRatioValue(s.aspectRatio);
      if (tAr) {
        if (fw / fh > tAr) {
          sw = Math.round(fh * tAr);
          sx = Math.floor((fw - sw) / 2);
        } else {
          sh = Math.round(fw / tAr);
          sy = Math.floor((fh - sh) / 2);
        }
      }
      const sc = Math.min(W / sw, H / sh);
      vwDraw = Math.round(sw * sc);
      vhDraw = Math.round(sh * sc);
      vx = Math.round((W - vwDraw) / 2);
      vy = Math.round((H - vhDraw) / 2);
    }

    state.videoRect = { x: vx, y: vy, w: vwDraw, h: vhDraw };
    state.srcRect = { x: sx, y: sy, w: sw, h: sh };

    // Draw camera with Minecraft hurt tilt & shake
    sctx.save();
    sctx.beginPath();
    sctx.rect(vx, vy, vwDraw, vhDraw);
    sctx.clip();
    const dtShake = (nowMs - state.cameraHurtTs) / 1000;
    if (state.cameraHurtTs > 0 && dtShake >= 0 && dtShake < 0.34) {
      const ph = dtShake / 0.34;
      const env = Math.sin(ph * Math.PI);
      const cx = vx + vwDraw * 0.5;
      const cy = vy + vhDraw * 0.5;
      sctx.translate(cx + Math.sin(ph * Math.PI * 3) * 4 * (1 - ph) * state.cameraHurtDir, cy - 3 * env);
      sctx.rotate(((5.2 * env * state.cameraHurtDir) * Math.PI) / 180);
      sctx.scale(1.06, 1.06);
      sctx.translate(-cx, -cy);
    }
    sctx.drawImage(activeCanvas, sx, sy, sw, sh, vx, vy, vwDraw, vhDraw);

    // Map living track hitboxes to screen coordinates + draw hurt/heal flashes
    const living = faceEngine.getLivingTracks();
    const mapPt = (fx, fy) => [vx + ((fx - sx) / sw) * vwDraw, vy + ((fy - sy) / sh) * vhDraw];

    if (useLiveFrame && liveLayoutSlots && liveCropInfo) {
      for (const [px, py, cw, ch] of liveLayoutSlots) {
        for (const t of living) {
          const [bx1, by1, bx2, by2] = t.bbox;
          const tx1 = px + ((bx1 - liveCropInfo.sx) / liveCropInfo.cw) * cw;
          const ty1 = py + ((by1 - liveCropInfo.sy) / liveCropInfo.ch) * ch;
          const tx2 = px + ((bx2 - liveCropInfo.sx) / liveCropInfo.cw) * cw;
          const ty2 = py + ((by2 - liveCropInfo.sy) / liveCropInfo.ch) * ch;
          const [sx1, sy1] = mapPt(tx1, ty1);
          const [sx2, sy2] = mapPt(tx2, ty2);
          state.currentHitBoxes.push({ trackId: t.trackId, x1: sx1, y1: sy1, x2: sx2, y2: sy2 });
        }
      }
    } else {
      for (const t of living) {
        const [sx1, sy1] = mapPt(t.bbox[0], t.bbox[1]);
        const [sx2, sy2] = mapPt(t.bbox[2], t.bbox[3]);
        // Extend hitbox downwards to include torso/shoulders
        const bw = sx2 - sx1;
        const bh = sy2 - sy1;
        state.currentHitBoxes.push({
          trackId: t.trackId,
          x1: sx1 - bw * 0.35,
          y1: sy1 - bh * 0.2,
          x2: sx2 + bw * 0.35,
          y2: Math.min(vy + vhDraw, sy2 + bh * 1.9),
          head: [sx1, sy1, sx2, sy2],
          track: t,
        });
      }
    }

    // Red hurt flash & low-opacity green heal flash
    for (const hb of state.currentHitBoxes) {
      const ht = state.hurtFlashes.get(hb.trackId);
      if (ht && nowMs - ht < 420) {
        const a = Math.max(0, 1 - (nowMs - ht) / 420) * 0.45;
        sctx.fillStyle = `rgba(255, 24, 24, ${a.toFixed(2)})`;
        sctx.fillRect(hb.x1, hb.y1, hb.x2 - hb.x1, hb.y2 - hb.y1);
      }
      const gl = state.healFlashes.get(hb.trackId);
      if (gl && nowMs - gl < 900) {
        const a = Math.sin(((nowMs - gl) / 900) * Math.PI) * 0.25;
        sctx.fillStyle = `rgba(85, 255, 85, ${a.toFixed(2)})`;
        sctx.fillRect(hb.x1, hb.y1, hb.x2 - hb.x1, hb.y2 - hb.y1);
      }
    }
    sctx.restore();

    // Flash light border if video fills window
    if (effFlash > 0.05 && (W - vwDraw + H - vhDraw < 80 || state.pbFlashOverride > 0.05)) {
      const b = Math.max(18, Math.round(Math.min(W, H) * 0.06));
      sctx.save();
      sctx.globalAlpha = Math.min(0.92, effFlash);
      sctx.fillStyle = effColor;
      sctx.fillRect(0, 0, W, b);
      sctx.fillRect(0, H - b, W, b);
      sctx.fillRect(0, b, b, H - b * 2);
      sctx.fillRect(W - b, b, b, H - b * 2);
      sctx.restore();
    }

    // Photobooth shutter burst
    if (state.pbShutterBurst) {
      sctx.fillStyle = "rgba(255,255,255,0.75)";
      sctx.fillRect(0, 0, W, H);
    }

    // Nametags (normal mode)
    if (!useLiveFrame && s.showNametags) {
      state.lastNametagSpecs.clear();
      for (const hb of state.currentHitBoxes) {
        if (!hb.head || !hb.track) continue;
        const [hx1, hy1, hx2, hy2] = hb.head;
        drawNametagOnCtx(sctx, [hx1, hy1, hx2, hy2], hb.track.displayName, hb.track.nim, W, H);
        state.lastNametagSpecs.set(hb.trackId, {
          x: (hx1 + hx2) * 0.5,
          y: hy1 - 18,
          name: hb.track.displayName,
          nim: hb.track.nim,
        });
      }
    }
  }

  // 4. Dropped Nametags (Q)
  state.droppedNametags = state.droppedNametags.filter((d) => nowMs - d.ts < 850);
  for (const d of state.droppedNametags) {
    const dt = (nowMs - d.ts) / 1000;
    const prog = dt / 0.85;
    const px = d.x + d.vx * dt;
    const py = d.y + d.vy * dt + 340 * dt * dt;
    sctx.save();
    sctx.globalAlpha = prog < 0.58 ? 1 : Math.max(0, (1 - prog) / 0.42);
    sctx.translate(px, py);
    sctx.rotate(((d.rotVel * dt) * Math.PI) / 180);
    sctx.scale(1 - 0.34 * prog, 1 - 0.34 * prog);
    drawNametagOnCtx(sctx, [-30, 10, 30, 40], d.name, d.nim, W, H);
    sctx.restore();
  }

  // 5. Combat particles & white damage numbers
  sctx.save();
  sctx.imageSmoothingEnabled = false;
  state.hitSparks = state.hitSparks.filter((p) => nowMs - p.ts < 550);
  for (const p of state.hitSparks) {
    const dt = (nowMs - p.ts) / 1000;
    const img = Assets.images[p.key];
    if (!img) continue;
    sctx.globalAlpha = Math.max(0, 1 - dt / 0.55);
    sctx.drawImage(img, p.x + p.vx * dt - p.size / 2, p.y + p.vy * dt + 140 * dt * dt - p.size / 2, p.size, p.size);
  }
  state.deathPoofs = state.deathPoofs.filter((p) => nowMs - p.ts < p.dur);
  for (const p of state.deathPoofs) {
    const dt = (nowMs - p.ts) / 1000;
    const prog = (nowMs - p.ts) / p.dur;
    const fidx = Math.min(7, Math.floor(prog * 8));
    const img = Assets.images[`poof_${fidx}`];
    if (!img) continue;
    sctx.globalAlpha = Math.max(0, 1 - prog * 0.45);
    sctx.drawImage(img, p.x + p.vx * dt - p.size / 2, p.y + p.vy * dt - p.size / 2, p.size, p.size);
  }
  state.healHearts = state.healHearts.filter((h) => nowMs - h.ts < 1150);
  for (const h of state.healHearts) {
    const dt = (nowMs - h.ts) / 1000;
    if (dt < 0) continue;
    const img = Assets.images.particle_heart;
    if (!img) continue;
    const prog = dt / 1.15;
    sctx.globalAlpha = prog < 0.6 ? 1 : Math.max(0, (1 - prog) / 0.4);
    sctx.drawImage(img, h.x + h.vx * dt + Math.sin(dt * 6 + h.phase) * 8 - h.size / 2, h.y + h.vy * dt - h.size / 2, h.size, h.size);
  }
  sctx.globalAlpha = 1;
  state.damagePopups = state.damagePopups.filter((d) => nowMs - d.ts < 880);
  for (const d of state.damagePopups) {
    const dt = (nowMs - d.ts) / 1000;
    const alpha = dt < 0.58 ? 1 : Math.max(0, 1 - (dt - 0.58) / 0.3);
    const px = d.x + d.vx * dt;
    const py = d.y + d.vy * dt + 115 * dt * dt;
    sctx.globalAlpha = alpha;
    sctx.font = `bold 20px "Minecraft Ten", monospace`;
    sctx.textAlign = "center";
    sctx.strokeStyle = "#000";
    sctx.lineWidth = 4;
    sctx.strokeText(`-${d.amount}`, px, py);
    sctx.fillStyle = "#FFFFFF";
    sctx.fillText(`-${d.amount}`, px, py);
  }
  sctx.restore();

  // 6. Minecraft HUD
  drawMinecraftHud(sctx, W, H, nowMs);
}

// ============================================================
// HUD ICON DRAWING & EVENT BINDINGS
// ============================================================

function paintHudTopIcons() {
  const gui = Assets.images.gui;
  if (gui) {
    const specs = [
      ["hud-btn-emote", 236, 46],
      ["hud-btn-chat", 200, 82],
      ["hud-btn-menu", 200, 64],
    ];
    for (const [id, sx, sy] of specs) {
      const c = $(id)?.querySelector("canvas");
      if (!c) continue;
      const ctx = c.getContext("2d");
      ctx.imageSmoothingEnabled = false;
      ctx.clearRect(0, 0, 36, 36);
      ctx.drawImage(gui, sx, sy, 18, 18, 0, 0, 36, 36);
    }
  }
  const dashIco = $("dash-mode-icon");
  if (dashIco && Assets.urls.icon_player) dashIco.src = Assets.urls.icon_player;
  const pbTimerIco = $("pb-timer-icon");
  if (pbTimerIco && Assets.urls.icon_clock) {
    pbTimerIco.src = state.pbTimerSec > 0 ? Assets.urls.icon_clock : Assets.urls.icon_clock_off;
  }
}

function tryHitAt(x, y) {
  for (const hb of state.currentHitBoxes) {
    if (x >= hb.x1 && x <= hb.x2 && y >= hb.y1 && y <= hb.y2) {
      const dmg = Math.random() < 0.25 ? 3 : 2;
      triggerDamageOnTrack(hb.trackId, dmg, x, y, "was slain");
      return true;
    }
  }
  return false;
}

function bindEvents() {
  // Unlock Web Audio on first user interaction
  const unlock = () => Sound.unlock();
  window.addEventListener("pointerdown", unlock, { once: true });
  window.addEventListener("keydown", unlock, { once: true });

  // Click on stage canvas -> attack player
  stage.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || state.isGameOver || state.chatOpen) return;
    if (anyModalVisible() && state.pbState === "closed" && $("layout-overlay").classList.contains("hidden")) return;
    tryHitAt(e.clientX, e.clientY);
  });

  // Hover negative crosshair over live players
  stage.addEventListener("pointermove", (e) => {
    const over = state.currentHitBoxes.some(
      (hb) => e.clientX >= hb.x1 && e.clientX <= hb.x2 && e.clientY >= hb.y1 && e.clientY <= hb.y2
    );
    stage.style.cursor = over ? "var(--mc-cursor-pointer)" : "var(--mc-cursor-default)";
  });

  // Top HUD icons
  $("hud-btn-menu").onclick = () => { Sound.playClick(); openMenu(); };
  $("hud-btn-chat").onclick = () => { Sound.playClick(); openChat(""); };
  $("hud-btn-emote").onclick = () => { Sound.playClick(); openDashboard(); };
  $("btn-retry-camera").onclick = () => { Sound.playClick(); bootWebcam(); };

  // Game Menu
  $("menu-resume").onclick = () => { Sound.playClick(); closeMenu(); };
  $("menu-register").onclick = () => { Sound.playClick(); openRegister(); };
  $("menu-photobooth").onclick = () => { Sound.playClick(); openPhotobooth(); };
  $("menu-options").onclick = () => { Sound.playClick(); openOptions(); };
  $("menu-database").onclick = () => { Sound.playClick(); openDatabase(); };
  $("menu-dashboard").onclick = () => { Sound.playClick(); openDashboard(); };

  // Options
  $("opt-camera").onclick = () => {
    Sound.playClick();
    if (state.devices.length <= 1) {
      $("opt-notice").textContent = "Only 1 camera available";
      $("opt-notice").classList.remove("hidden");
      setTimeout(() => $("opt-notice").classList.add("hidden"), 2000);
      return;
    }
    state.deviceIdx = (state.deviceIdx + 1) % state.devices.length;
    bootWebcam(state.devices[state.deviceIdx].deviceId);
    syncOptionsUI();
  };
  $("opt-mirror").onclick = () => { Sound.playClick(); store.saveSettings({ mirror: !store.settings.mirror }); syncOptionsUI(); };
  $("opt-manual-flash").onclick = () => { Sound.playClick(); store.saveSettings({ manualFlash: !store.settings.manualFlash }); syncOptionsUI(); };
  $("opt-auto-flash").onclick = () => { Sound.playClick(); store.saveSettings({ autoFlash: !store.settings.autoFlash }); syncOptionsUI(); };
  $("opt-flash-strength").oninput = (e) => { store.saveSettings({ flashStrength: Number(e.target.value) }); syncOptionsUI(); };
  $("opt-auto-bright").onclick = () => { Sound.playClick(); store.saveSettings({ autoBrightness: !store.settings.autoBrightness }); syncOptionsUI(); };
  $("opt-bright-level").oninput = (e) => { store.saveSettings({ brightnessLevel: Number(e.target.value) }); syncOptionsUI(); };
  $("opt-hud").onclick = () => { Sound.playClick(); store.saveSettings({ showHud: !store.settings.showHud }); syncHudVisibility(); syncOptionsUI(); };
  $("opt-scoreboard").onclick = () => { Sound.playClick(); store.saveSettings({ showScoreboard: !store.settings.showScoreboard }); syncOptionsUI(); };
  $("opt-nametag").onclick = () => { Sound.playClick(); store.saveSettings({ showNametags: !store.settings.showNametags }); syncOptionsUI(); };
  $("opt-sound").onclick = () => {
    store.saveSettings({ soundMuted: !store.settings.soundMuted });
    Sound.setMuted(store.settings.soundMuted);
    Sound.playClick();
    syncOptionsUI();
  };
  $("opt-layout-filter").onclick = () => { Sound.playClick(); openLiveLayout(); };
  $("opt-auto-present").onclick = () => {
    Sound.playClick();
    store.saveSettings({ autoPresent: !store.settings.autoPresent });
    if (store.settings.autoPresent) faceEngine.checkInstantAutoPresent();
    syncOptionsUI();
  };
  $("opt-reset").onclick = () => {
    Sound.playClick();
    store.resetSettings();
    Sound.setMuted(store.settings.soundMuted);
    state.activeFilter = "none";
    state.liveLayout = "off";
    syncHudVisibility();
    syncOptionsUI();
  };
  $("opt-close").onclick = () => { Sound.playClick(); hideAllOverlays(); };

  // Dashboard & Standalone Calendar Dialog
  $("dash-mode-btn").onclick = () => {
    Sound.playClick();
    state.dashMode = state.dashMode === "daily" ? "history" : "daily";
    renderDashboard();
  };
  $("dash-date-btn").onclick = () => { Sound.playClick(); openCalendarDialog(); };
  $("cal-back").onclick = () => { Sound.playClick(); closeCalendarDialog(); };
  $("cal-prev").onclick = () => {
    Sound.playClick();
    state.calViewMonth -= 1;
    if (state.calViewMonth < 0) { state.calViewMonth = 11; state.calViewYear -= 1; }
    renderCalendarDialog();
  };
  $("cal-next").onclick = () => {
    Sound.playClick();
    const now = new Date();
    if (state.calViewYear < now.getFullYear() || (state.calViewYear === now.getFullYear() && state.calViewMonth < now.getMonth())) {
      state.calViewMonth += 1;
      if (state.calViewMonth > 11) { state.calViewMonth = 0; state.calViewYear += 1; }
      renderCalendarDialog();
    }
  };
  $("cal-today").onclick = () => {
    Sound.playClick();
    state.dashDate = new Date();
    closeCalendarDialog();
    populateDailyCourses();
    renderDashboard();
  };
  $("cal-month").onchange = (e) => { state.calViewMonth = Number(e.target.value); renderCalendarDialog(); };
  $("cal-year").onchange = (e) => { state.calViewYear = Number(e.target.value); renderCalendarDialog(); };
  $("dash-course-select").onchange = (e) => { state.dashSessionId = e.target.value; renderDashboard(); };
  $("dash-history-course").onchange = (e) => { state.dashHistoryCourse = e.target.value; renderDashboard(); };
  $("dash-search").oninput = () => renderDashboard();
  $("dash-filter-status").onchange = () => renderDashboard();
  $("dash-status-select").onchange = (e) => {
    if (!state.dashSelectedPid) return;
    Sound.playClick();
    store.setAttendanceStatus(state.dashSelectedPid, e.target.value, toIsoDate(state.dashDate), state.dashSessionId);
    renderDashboard();
  };
  $("dash-toggle-btn").onclick = () => {
    if (!state.dashSelectedPid) return;
    Sound.playClick();
    store.toggleAttendanceStatus(state.dashSelectedPid, toIsoDate(state.dashDate), state.dashSessionId);
    renderDashboard();
  };
  $("dash-all-present").onclick = () => {
    Sound.playClick();
    store.markAllPresent(toIsoDate(state.dashDate), state.dashSessionId);
    renderDashboard();
  };
  $("dash-auto-btn").onclick = () => {
    Sound.playClick();
    store.saveSettings({ autoPresent: !store.settings.autoPresent });
    if (store.settings.autoPresent) faceEngine.checkInstantAutoPresent();
    renderDashboard();
  };
  const saveNote = () => {
    if (!state.dashSelectedPid) return;
    Sound.playClick();
    store.setAttendanceNote(state.dashSelectedPid, $("dash-note-input").value, toIsoDate(state.dashDate), state.dashSessionId);
    renderDashboard();
  };
  $("dash-note-btn").onclick = saveNote;
  $("dash-note-input").onkeydown = (e) => { if (e.key === "Enter") saveNote(); };
  $("dash-export-btn").onclick = () => {
    Sound.playClick();
    if (state.dashMode === "daily") store.exportDailyCsv(toIsoDate(state.dashDate), state.dashSessionId);
    else store.exportPeriodCsv(state.dashPeriod, state.dashHistoryCourse || null);
    $("dash-toast").textContent = "CSV downloaded!";
    $("dash-toast").className = "mc-notice ok";
    $("dash-toast").classList.remove("hidden");
    setTimeout(() => $("dash-toast").classList.add("hidden"), 2200);
  };
  $("dash-close-btn").onclick = () => { Sound.playClick(); hideAllOverlays(); };

  // Photobooth
  $("pb-shutter").onclick = () => { Sound.playClick(); startPbCapture(); };
  $("pb-options-btn").onclick = () => {
    Sound.playClick();
    state.pbState = "options";
    $("pb-outside-bar").classList.add("hidden");
    $("pb-options-panel").classList.remove("hidden");
  };
  $("pb-mirror-btn").onclick = () => { Sound.playClick(); store.saveSettings({ mirror: !store.settings.mirror }); };
  $("pb-exit-btn").onclick = () => {
    Sound.playClick();
    if (state.pbState === "capturing") enterPbReady();
    else hideAllOverlays();
  };
  $("pb-options-done").onclick = () => { Sound.playClick(); enterPbReady(); };
  $("pb-quick-timer").onclick = () => {
    Sound.playClick();
    const order = [0, 3, 5, 10];
    state.pbTimerSec = order[(order.indexOf(state.pbTimerSec) + 1) % order.length];
    dd.pbTimer?.setValue(String(state.pbTimerSec), true);
    syncPhotoboothFromSettings();
  };
  $("pb-autosave").onclick = () => {
    Sound.playClick();
    store.saveSettings({ photoboothAutoSave: !store.settings.photoboothAutoSave });
    syncPhotoboothFromSettings();
  };
  $("pb-nametag").onclick = () => {
    Sound.playClick();
    store.saveSettings({ showNametags: !store.settings.showNametags });
    syncPhotoboothFromSettings();
  };
  $("pb-save-btn").onclick = () => savePbPng(false);
  $("pb-retake-btn").onclick = () => { Sound.playClick(); enterPbReady(); };
  $("pb-done-btn").onclick = () => { Sound.playClick(); hideAllOverlays(); };

  // Live Layout
  $("ll-reset").onclick = () => {
    Sound.playClick();
    state.activeFilter = "none";
    state.liveLayout = "off";
    dd.llFilter?.setValue("none", true);
    dd.llLayout?.setValue("off", true);
  };
  $("ll-done").onclick = () => { Sound.playClick(); hideAllOverlays(); };

  // Register Face
  $("reg-start").onclick = () => {
    const nameEl = $("reg-name");
    const nimEl = $("reg-nim");
    const name = nameEl.value.trim();
    const nim = nimEl.value.trim();
    nameEl.classList.remove("invalid");
    nimEl.classList.remove("invalid");
    if (!name) {
      Sound.playDeny();
      nameEl.classList.add("invalid");
      nameEl.focus();
      $("reg-status").textContent = "Name cannot be empty.";
      $("reg-status").className = "mc-notice err";
      $("reg-status").classList.remove("hidden");
      return;
    }
    if (!nim || !/^\d+$/.test(nim)) {
      Sound.playDeny();
      nimEl.classList.add("invalid");
      nimEl.focus();
      $("reg-status").textContent = "NIM must contain numbers only.";
      $("reg-status").className = "mc-notice err";
      $("reg-status").classList.remove("hidden");
      return;
    }
    if (!regTargetPlayerId) {
      const existing = store.listPlayers().find((p) => p.nim === nim);
      if (existing && Array.isArray(existing.descriptors) && existing.descriptors.length > 0) {
        Sound.playDeny();
        nimEl.classList.add("invalid");
        nimEl.focus();
        $("reg-status").textContent = `NIM '${nim}' is already registered.`;
        $("reg-status").className = "mc-notice err";
        $("reg-status").classList.remove("hidden");
        return;
      }
      if (existing) regTargetPlayerId = existing.player_id;
    }
    Sound.playClick();
    if (!faceEngine.ready) {
      try {
        const player = regTargetPlayerId
          ? store.getPlayer(regTargetPlayerId)
          : store.createPlayer(name, nim, []);
        Sound.playLevelup();
        addChatMessage(`Registered ${player.name} (${player.player_id})`, "#55FF55");
        hideAllOverlays();
      } catch (err) {
        Sound.playDeny();
        $("reg-status").textContent = err.message;
        $("reg-status").className = "mc-notice err";
        $("reg-status").classList.remove("hidden");
      }
      return;
    }
    faceEngine.startRegistration(name, nim, regTargetPlayerId);
  };
  $("reg-save").onclick = () => {
    const res = faceEngine.finalizeRegistration();
    if (!res.ok) {
      Sound.playDeny();
      $("reg-status").textContent = res.error;
      $("reg-status").className = "mc-notice err";
      return;
    }
    Sound.playLevelup();
    addChatMessage(`Registered ${res.player.name} (${res.player.player_id})`, "#55FF55");
    hideAllOverlays();
  };
  $("reg-cancel").onclick = () => { Sound.playClick(); hideAllOverlays(); };

  // Database
  $("db-search").oninput = () => renderDatabase();
  $("db-save-btn").onclick = () => {
    if (!state.dbSelectedId) return;
    try {
      store.updatePlayer(state.dbSelectedId, $("db-edit-name").value, $("db-edit-nim").value);
      Sound.playOrb();
      $("db-feedback").textContent = "Saved changes";
      $("db-feedback").className = "mc-notice ok";
      $("db-feedback").classList.remove("hidden");
      renderDatabase();
    } catch (err) {
      Sound.playDeny();
      $("db-feedback").textContent = err.message;
      $("db-feedback").className = "mc-notice err";
      $("db-feedback").classList.remove("hidden");
    }
  };
  $("db-scan-btn").onclick = () => {
    if (!state.dbSelectedId) return;
    const p = store.getPlayer(state.dbSelectedId);
    if (!p) return;
    Sound.playClick();
    openRegister(p);
  };
  $("db-delete-btn").onclick = () => {
    if (!state.dbSelectedId) return;
    Sound.playClick();
    store.deletePlayer(state.dbSelectedId);
    state.dbSelectedId = null;
    $("db-feedback").textContent = "Player removed";
    $("db-feedback").className = "mc-notice";
    $("db-feedback").classList.remove("hidden");
    renderDatabase();
  };
  $("db-close-btn").onclick = () => { Sound.playClick(); hideAllOverlays(); };

  // Death Screen
  $("death-respawn").onclick = () => { Sound.playClick(); respawnAll(); };
  $("death-menu").onclick = () => {
    Sound.playClick();
    $("death-overlay").classList.add("hidden");
    $("menu-overlay").classList.remove("hidden");
  };

  // Click outside overlays to close (or hit player in Photobooth / Live Layout; Calendar restores Daily!)
  document.querySelectorAll(".overlay").forEach((ov) => {
    ov.addEventListener("pointerdown", (e) => {
      if (e.target !== ov) return;
      if (ov.id === "death-overlay") return;
      if (ov.id === "dashboard-overlay" && !$("calendar-dialog").classList.contains("hidden")) {
        Sound.playClick();
        closeCalendarDialog();
        return;
      }
      if (ov.id === "photobooth-overlay" || ov.id === "layout-overlay") {
        if (tryHitAt(e.clientX, e.clientY)) return;
        if (ov.id === "layout-overlay") hideAllOverlays();
        return;
      }
      if (ov.id === "menu-overlay") closeMenu();
      else hideAllOverlays();
    });
  });

  // Chat Input keys (Up/Down history + Tab autocomplete + Enter + Esc)
  const chatInp = $("chat-input");
  chatInp.addEventListener("input", refreshChatSuggestions);
  chatInp.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      closeChat();
      return;
    }
    if (e.key === "Tab" && state.chatSuggItems.length) {
      e.preventDefault();
      if (state.chatTabCycling && state.chatSuggItems.length > 1) {
        state.chatSuggIdx = (state.chatSuggIdx + (e.shiftKey ? -1 : 1) + state.chatSuggItems.length) % state.chatSuggItems.length;
      }
      const chosen = state.chatSuggItems[state.chatSuggIdx];
      if (state.chatSuggItems.length === 1 && state.chatSuggPrefix === "" && ["/heal", "/kill", "/help"].includes(chosen)) {
        chatInp.value = `${chosen} `;
        refreshChatSuggestions();
        return;
      }
      chatInp.value = `${state.chatSuggPrefix}${chosen}`;
      state.chatTabCycling = state.chatSuggItems.length > 1;
      renderChatSuggestions();
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      if (state.chatSuggItems.length) {
        state.chatSuggIdx = (state.chatSuggIdx - 1 + state.chatSuggItems.length) % state.chatSuggItems.length;
        renderChatSuggestions();
      } else if (state.chatHistory.length && state.chatHistIdx > 0) {
        state.chatHistIdx -= 1;
        chatInp.value = state.chatHistory[state.chatHistIdx];
      }
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (state.chatSuggItems.length) {
        state.chatSuggIdx = (state.chatSuggIdx + 1) % state.chatSuggItems.length;
        renderChatSuggestions();
      } else if (state.chatHistIdx < state.chatHistory.length - 1) {
        state.chatHistIdx += 1;
        chatInp.value = state.chatHistory[state.chatHistIdx];
      } else {
        state.chatHistIdx = state.chatHistory.length;
        chatInp.value = "";
      }
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      const txt = chatInp.value.trim();
      closeChat();
      if (!txt) return;
      state.chatHistory.push(txt);
      if (txt.startsWith("/")) handleChatCommand(txt);
      else addChatMessage(`<${faceEngine.getPrimaryPlayerName()}> ${txt}`, "#FFFFFF");
    }
  });

  // Global keyboard shortcuts & universal dialog 4-way arrow navigation
  window.addEventListener("keydown", (e) => {
    if (state.chatOpen) return;
    const activeEl = document.activeElement;
    const typing = activeEl && ["INPUT", "TEXTAREA"].includes(activeEl.tagName) && activeEl.type !== "range";

    if (e.key === "Escape") {
      if (isAnyDropdownOpen()) {
        closeAllDropdowns();
        return;
      }
      if (!$("calendar-dialog").classList.contains("hidden")) {
        closeCalendarDialog();
        return;
      }
      if (state.pbState === "capturing" || state.pbState === "options") {
        enterPbReady();
        return;
      }
      if (!$("menu-overlay").classList.contains("hidden")) {
        closeMenu();
        return;
      }
      if (state.isGameOver) {
        respawnAll();
        return;
      }
      if (anyModalVisible()) {
        hideAllOverlays();
        return;
      }
      openMenu();
      return;
    }

    // 4-way arrow navigation inside any open modal dialog (sequential left -> right -> next row left)
    if (anyModalVisible() && !typing && !isAnyDropdownOpen() && ["ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight"].includes(e.key)) {
      if (activeEl?.tagName === "SELECT") return; // Let native select handle its own keys
      if (activeEl?.type === "range" && (e.key === "ArrowLeft" || e.key === "ArrowRight")) return;
      const openOverlay = OVERLAY_IDS.map((id) => $(id)).find((el) => !el.classList.contains("hidden"));
      if (openOverlay) {
        const focusables = [...openOverlay.querySelectorAll("button, select, input")]
          .filter((el) => el.offsetParent !== null && !el.disabled);
        if (focusables.length) {
          e.preventDefault();
          const curIdx = focusables.indexOf(activeEl);
          const step = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : -1;
          const nextIdx = curIdx === -1 ? (step > 0 ? 0 : focusables.length - 1) : (curIdx + step + focusables.length) % focusables.length;
          focusables[nextIdx].focus();
          return;
        }
      }
    }

    if (typing || state.isGameOver || e.ctrlKey || e.altKey || e.metaKey) return;

    if (e.key === "F1") {
      e.preventDefault();
      store.saveSettings({ showHud: !store.settings.showHud });
      syncHudVisibility();
      return;
    }
    if (e.key === " " && state.pbState === "ready") {
      e.preventDefault();
      startPbCapture();
      return;
    }
    const low = e.key.toLowerCase();
    if (low === "t") { e.preventDefault(); openChat(""); }
    else if (e.key === "/") { e.preventDefault(); openChat("/"); }
    else if (low === "q") { e.preventDefault(); toggleNametagDrop(); }
    else if (low === "f") { e.preventDefault(); toggleManualFlash(); }
    else if (low === "o") { e.preventDefault(); openOptions(); }
    else if (low === "p") { e.preventDefault(); openPhotobooth(); }
    else if (low === "l") { e.preventDefault(); openLiveLayout(); }
    else if (low === "h") { e.preventDefault(); openDashboard(); }
    else if (low === "b") { e.preventDefault(); openDatabase(); }
    else if (low === "r") { e.preventDefault(); openRegister(); }
    else if (e.key >= "1" && e.key <= "9") {
      state.selectedSlot = Number(e.key) - 1;
    }
  });
}

// ============================================================
// BOOTSTRAP
// ============================================================

async function main() {
  Sound.setMuted(store.settings.soundMuted);
  bindEvents();
  syncHudVisibility();
  runIntroSplash();
  requestAnimationFrame(renderLoop);

  await Assets.loadAll();
  populateOptionSelects();
  populatePhotoboothSelects();
  paintHudTopIcons();
  await bootWebcam();
  // Defer browser face model load slightly so splash intro & initial camera stay 60 FPS
  setTimeout(() => faceEngine.init(), 350);
}

main();
