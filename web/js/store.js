// Client-side persistence (localStorage) for Players (sequential IDs), Attendance (+ CSV export) & Settings.

import {
  GENERAL_SESSION,
  evaluateLateness,
  getActiveSession,
  getSessionById,
  toIsoDate,
} from "./schedule.js";
import { DEFAULT_ATTENDANCE, DEFAULT_PLAYERS } from "./seed-data.js";

const KEYS = {
  players: "mineface_players_v1",
  attendance: "mineface_attendance_v1",
  settings: "mineface_settings_v1",
  seeded: "mineface_seeded_v2",
};

export const DEFAULT_SETTINGS = Object.freeze({
  mirror: true,
  autoFlash: true,
  manualFlash: false,
  flashColor: "white",
  flashStrength: 100,
  autoBrightness: false,
  brightnessLevel: 60,
  showNametags: true,
  showHud: true,
  showScoreboard: true,
  autoPresent: false,
  photoboothAutoSave: false,
  soundMuted: false,
  aspectRatio: "native",
});

export const PERIOD_DAYS = {
  today: 1,
  "3d": 3,
  "1w": 7,
  "1m": 30,
  "1s": 180,
  all: null,
};

function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota errors
  }
}

function parseIdNum(pid) {
  const s = String(pid || "").trim();
  if (s.startsWith("P") && /^\d+$/.test(s.slice(1))) return Number(s.slice(1));
  return 0;
}

export class MineFaceStore {
  constructor() {
    const rawPlayers = readJson(KEYS.players, null);
    const rawRecords = readJson(KEYS.attendance, null);
    const alreadySeeded = readJson(KEYS.seeded, false);

    if (!alreadySeeded && (!Array.isArray(rawPlayers) || rawPlayers.length === 0)) {
      this.players = JSON.parse(JSON.stringify(DEFAULT_PLAYERS));
      this.records = JSON.parse(JSON.stringify(DEFAULT_ATTENDANCE));
      writeJson(KEYS.players, this.players);
      writeJson(KEYS.attendance, this.records);
      writeJson(KEYS.seeded, true);
    } else {
      this.players = Array.isArray(rawPlayers) ? rawPlayers : [];
      this.records = rawRecords && typeof rawRecords === "object" ? rawRecords : {};
      if (!alreadySeeded) writeJson(KEYS.seeded, true);
    }
    this.settings = { ...DEFAULT_SETTINGS, ...readJson(KEYS.settings, {}) };
    this._sortPlayers();
  }

  hasAnyFaceDescriptors() {
    return this.players.some((p) => Array.isArray(p.descriptors) && p.descriptors.length > 0);
  }

  attachDescriptors(playerId, descriptors = []) {
    const p = this.getPlayer(playerId);
    if (!p) throw new Error("Player not found.");
    p.descriptors = descriptors.map((d) => Array.from(d));
    this._savePlayers();
    return p;
  }

  _sortPlayers() {
    this.players.sort((a, b) => parseIdNum(a.player_id) - parseIdNum(b.player_id));
  }

  _savePlayers() {
    this._sortPlayers();
    writeJson(KEYS.players, this.players);
  }

  _saveAttendance() {
    writeJson(KEYS.attendance, this.records);
  }

  saveSettings(patch = {}) {
    this.settings = { ...this.settings, ...patch };
    writeJson(KEYS.settings, this.settings);
    return this.settings;
  }

  resetSettings() {
    this.settings = { ...DEFAULT_SETTINGS };
    writeJson(KEYS.settings, this.settings);
    return this.settings;
  }

  // ---- Players (sequential P0001.. with last-ID rollback on delete) ----
  listPlayers() {
    return [...this.players];
  }

  getPlayer(pid) {
    return this.players.find((p) => p.player_id === pid) || null;
  }

  _nextPlayerId() {
    const maxNum = this.players.reduce((mx, p) => Math.max(mx, parseIdNum(p.player_id)), 0);
    return `P${String(maxNum + 1).padStart(4, "0")}`;
  }

  createPlayer(name, nim, descriptors = []) {
    const cleanName = String(name || "").trim();
    const cleanNim = String(nim || "").trim();
    if (!cleanName) throw new Error("Name cannot be empty.");
    if (!cleanNim) throw new Error("NIM cannot be empty.");
    if (!/^\d+$/.test(cleanNim)) throw new Error("NIM must contain numbers only.");
    const existing = this.players.find((p) => p.nim === cleanNim);
    if (existing) {
      if (descriptors.length > 0 && (!existing.descriptors || existing.descriptors.length === 0)) {
        existing.name = cleanName || existing.name;
        existing.descriptors = descriptors.map((d) => Array.from(d));
        this._savePlayers();
        return existing;
      }
      throw new Error(`NIM '${cleanNim}' is already registered.`);
    }
    const player = {
      player_id: this._nextPlayerId(),
      name: cleanName,
      nim: cleanNim,
      created_at: new Date().toISOString(),
      descriptors: descriptors.map((d) => Array.from(d)),
    };
    this.players.push(player);
    this._savePlayers();
    return player;
  }

  updatePlayer(playerId, name, nim) {
    const p = this.getPlayer(playerId);
    if (!p) throw new Error("Player not found.");
    const cleanName = String(name || "").trim();
    const cleanNim = String(nim || "").trim();
    if (!cleanName) throw new Error("Name cannot be empty.");
    if (!cleanNim) throw new Error("NIM cannot be empty.");
    if (!/^\d+$/.test(cleanNim)) throw new Error("NIM must contain numbers only.");
    if (this.players.some((x) => x.player_id !== playerId && x.nim === cleanNim)) {
      throw new Error(`NIM '${cleanNim}' is already registered.`);
    }
    p.name = cleanName;
    p.nim = cleanNim;
    this._savePlayers();
    return p;
  }

  deletePlayer(playerId) {
    const before = this.players.length;
    this.players = this.players.filter((p) => p.player_id !== playerId);
    if (this.players.length === before) return false;
    this._savePlayers();
    // Clean attendance entries for removed ID so recycled IDs never inherit stale logs
    let changed = false;
    for (const day of Object.keys(this.records)) {
      for (const sid of Object.keys(this.records[day])) {
        if (this.records[day][sid][playerId]) {
          delete this.records[day][sid][playerId];
          changed = true;
        }
        if (!Object.keys(this.records[day][sid]).length) delete this.records[day][sid];
      }
      if (!Object.keys(this.records[day]).length) delete this.records[day];
    }
    if (changed) this._saveAttendance();
    return true;
  }

  // ---- Attendance ----
  markPresentAuto(playerId, now = new Date()) {
    const session = getActiveSession(now);
    const day = toIsoDate(now);
    const { status, lateMinutes } = evaluateLateness(session, now);
    const timeStr = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;

    if (!this.records[day]) this.records[day] = {};
    if (!this.records[day][session.session_id]) this.records[day][session.session_id] = {};
    const existing = this.records[day][session.session_id][playerId];
    if (existing && (existing.time || ["PRESENT", "LATE", "EXCUSED", "SICK"].includes(existing.status))) {
      return { recorded: false, ...existing, session };
    }
    this.records[day][session.session_id][playerId] = {
      status,
      time: timeStr,
      late_minutes: lateMinutes,
      source: "cam",
      note: existing?.note || "",
    };
    this._saveAttendance();
    return { recorded: true, status, lateMinutes, time: timeStr, session };
  }

  setAttendanceStatus(playerId, status, dayStr, sessionId = GENERAL_SESSION.session_id) {
    if (!this.records[dayStr]) this.records[dayStr] = {};
    if (!this.records[dayStr][sessionId]) this.records[dayStr][sessionId] = {};
    const prev = this.records[dayStr][sessionId][playerId] || {};
    const now = new Date();
    const nowTime = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
    this.records[dayStr][sessionId][playerId] = {
      status,
      time: status === "ABSENT" ? "" : prev.time || nowTime,
      late_minutes: status === "LATE" ? prev.late_minutes || 0 : 0,
      source: "manual",
      note: prev.note || "",
    };
    this._saveAttendance();
  }

  toggleAttendanceStatus(playerId, dayStr, sessionId = GENERAL_SESSION.session_id) {
    const cur = this.records[dayStr]?.[sessionId]?.[playerId]?.status || "ABSENT";
    const next = cur === "PRESENT" ? "ABSENT" : "PRESENT";
    this.setAttendanceStatus(playerId, next, dayStr, sessionId);
    return next;
  }

  markAllPresent(dayStr, sessionId = GENERAL_SESSION.session_id) {
    for (const p of this.players) {
      this.setAttendanceStatus(p.player_id, "PRESENT", dayStr, sessionId);
    }
  }

  setAttendanceNote(playerId, note, dayStr, sessionId = GENERAL_SESSION.session_id) {
    if (!this.records[dayStr]) this.records[dayStr] = {};
    if (!this.records[dayStr][sessionId]) this.records[dayStr][sessionId] = {};
    const prev = this.records[dayStr][sessionId][playerId] || { status: "ABSENT", time: "", late_minutes: 0, source: "manual" };
    this.records[dayStr][sessionId][playerId] = { ...prev, note: String(note || "").trim() };
    this._saveAttendance();
  }

  getRecordedDates() {
    const out = new Set();
    for (const [day, smaps] of Object.entries(this.records)) {
      for (const smap of Object.values(smaps)) {
        if (Object.values(smap).some((r) => r.status !== "ABSENT" || r.time)) {
          out.add(day);
          break;
        }
      }
    }
    return out;
  }

  getDailyRows(dayStr, sessionId = GENERAL_SESSION.session_id) {
    const smap = this.records[dayStr]?.[sessionId] || {};
    return this.players.map((p) => {
      const rec = smap[p.player_id] || { status: "ABSENT", time: "", late_minutes: 0, note: "" };
      return {
        player_id: p.player_id,
        name: p.name,
        nim: p.nim,
        status: rec.status || "ABSENT",
        time: rec.time || "",
        late_minutes: Number(rec.late_minutes || 0),
        note: rec.note || "",
      };
    });
  }

  getPeriodSummary(periodKey = "today", sessionId = null) {
    const days = PERIOD_DAYS[periodKey];
    const cutoff = days ? new Date(Date.now() - (days - 1) * 86400000) : null;
    const cutoffIso = cutoff ? toIsoDate(cutoff) : null;

    const counters = new Map();
    for (const p of this.players) {
      counters.set(p.player_id, {
        player_id: p.player_id,
        name: p.name,
        nim: p.nim,
        PRESENT: 0,
        LATE: 0,
        EXCUSED: 0,
        SICK: 0,
        ABSENT: 0,
      });
    }

    for (const [day, smaps] of Object.entries(this.records)) {
      if (cutoffIso && day < cutoffIso) continue;
      for (const [sid, smap] of Object.entries(smaps)) {
        if (sessionId && sid !== sessionId) continue;
        for (const [pid, rec] of Object.entries(smap)) {
          const c = counters.get(pid);
          if (!c) continue;
          const st = rec.status || "ABSENT";
          if (st in c) c[st] += 1;
        }
      }
    }

    return Array.from(counters.values()).map((c) => {
      const total = c.PRESENT + c.LATE + c.EXCUSED + c.SICK + c.ABSENT;
      const attended = c.PRESENT + c.LATE;
      return { ...c, total, rate: total > 0 ? Math.round((attended / total) * 100) : 0 };
    });
  }

  exportDailyCsv(dayStr, sessionId) {
    const sess = getSessionById(sessionId);
    const rows = this.getDailyRows(dayStr, sessionId);
    const lines = [
      ["No", "Player ID", "Name", "NIM", "Date", "Course", "Status", "Time", "Late (min)", "Note"].join(","),
      ...rows.map((r, i) =>
        [
          i + 1,
          r.player_id,
          `"${r.name.replace(/"/g, '""')}"`,
          `="${r.nim}"`,
          dayStr,
          `"${sess.name}"`,
          r.status,
          r.time || "--:--",
          r.late_minutes,
          `"${(r.note || "").replace(/"/g, '""')}"`,
        ].join(",")
      ),
    ];
    this._triggerDownload(`mineface_attendance_${dayStr}_${sess.session_id}.csv`, "\uFEFF" + lines.join("\r\n"), "text/csv;charset=utf-8");
  }

  exportPeriodCsv(periodKey, sessionId = null) {
    const rows = this.getPeriodSummary(periodKey, sessionId);
    const lines = [
      ["No", "Player ID", "Name", "NIM", "Present", "Late", "Excused", "Sick", "Absent", "Rate (%)"].join(","),
      ...rows.map((r, i) =>
        [i + 1, r.player_id, `"${r.name.replace(/"/g, '""')}"`, `="${r.nim}"`, r.PRESENT, r.LATE, r.EXCUSED, r.SICK, r.ABSENT, `${r.rate}%`].join(",")
      ),
    ];
    this._triggerDownload(`mineface_summary_${periodKey}.csv`, "\uFEFF" + lines.join("\r\n"), "text/csv;charset=utf-8");
  }

  _triggerDownload(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
