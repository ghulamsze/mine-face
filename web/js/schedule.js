// 1:1 port of MineFace weekly class & lab schedule + 15-minute late tolerance.

export const MAX_LATE_MINUTES = 15;
export const EARLY_CHECKIN_MINUTES = 15;

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function makeSession(session_id, day, name, kind, lecturer, start, end, room) {
  const shortLabel = start ? `${kind === "Lab" ? "[Lab] " : ""}${name} (${start})` : name;
  const courseFilterLabel = day < 0 ? name : `${name} (${kind} · ${DAY_NAMES[day]} ${start})`;
  const metaParts = [kind !== "General" ? kind : "", room, lecturer, start ? `${start}-${end}` : ""].filter(Boolean);
  return Object.freeze({
    session_id,
    day,
    name,
    kind,
    lecturer,
    start,
    end,
    room,
    shortLabel,
    courseFilterLabel,
    metaLabel: metaParts.join(" · "),
  });
}

export const GENERAL_SESSION = makeSession("umum", -1, "General Attendance", "General", "", "", "", "");

export const WEEKLY_SCHEDULE = Object.freeze([
  // Monday (0)
  makeSession("sen_sdp_kuliah", 0, "Struktur Data & Pemrograman", "Class", "Pak Rahman", "08:30", "09:40", "E.205"),
  makeSession("sen_sbd_prak", 0, "Sistem Basis Data", "Lab", "MFT, IKH, NRL", "09:50", "11:20", "Lab.401"),
  makeSession("sen_rpl_kuliah", 0, "Rekayasa Perangkat Lunak", "Class", "Bu Farida", "13:20", "15:00", "E.101"),
  makeSession("sen_mpsi_kuliah", 0, "Manajemen Proyek SI", "Class", "Pak Reza", "15:20", "16:50", "E.207"),
  // Tuesday (1)
  makeSession("sel_akbis_kuliah", 1, "Akuntansi Bisnis", "Class", "Pak Jufriadi", "15:20", "16:50", "E.205"),
  // Thursday (3)
  makeSession("kam_techno_kuliah", 3, "Technopreneurship", "Class", "Pak Syahrani", "10:00", "11:20", "E.207 > E.205"),
  makeSession("kam_sbd_kuliah", 3, "Sistem Basis Data", "Class", "Pak Nahrun", "11:20", "12:50", "E.207"),
  makeSession("kam_jarkom_prak", 3, "Jaringan Komputer", "Lab", "FBO, MNS", "15:25", "17:05", "Lab.403"),
  // Friday (4)
  makeSession("jum_jarkom_kuliah", 4, "Jaringan Komputer", "Class", "Pak Muniardi", "09:50", "11:20", "E.101"),
  makeSession("jum_sdp_prak", 4, "Struktur Data & Pemrograman", "Lab", "IDR, REY, NFL", "15:25", "17:05", "Lab.402"),
]);

const BY_ID = Object.fromEntries([...WEEKLY_SCHEDULE, GENERAL_SESSION].map((s) => [s.session_id, s]));

export function getSessionById(id) {
  return BY_ID[id] || GENERAL_SESSION;
}

export function getAllCourses() {
  return [...WEEKLY_SCHEDULE, GENERAL_SESSION];
}

// JS Date.getDay(): 0=Sun..6=Sat -> Python weekday: 0=Mon..6=Sun
export function pyWeekday(d) {
  return (d.getDay() + 6) % 7;
}

export function toIsoDate(d = new Date()) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function formatDateEn(d) {
  const wd = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][d.getDay()];
  const mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getMonth()];
  return `${wd}, ${String(d.getDate()).padStart(2, "0")} ${mon} ${d.getFullYear()}`;
}

function toMinutes(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

export function getSessionsForDate(targetDate) {
  const wd = pyWeekday(targetDate);
  const list = WEEKLY_SCHEDULE.filter((s) => s.day === wd).sort((a, b) => a.start.localeCompare(b.start));
  return list.length ? [...list, GENERAL_SESSION] : [GENERAL_SESSION];
}

export function getActiveSession(now = new Date()) {
  const wd = pyWeekday(now);
  const nowMin = now.getHours() * 60 + now.getMinutes();
  const dayList = WEEKLY_SCHEDULE.filter((s) => s.day === wd).sort((a, b) => a.start.localeCompare(b.start));
  for (const s of dayList) {
    if (toMinutes(s.start) - EARLY_CHECKIN_MINUTES <= nowMin && nowMin <= toMinutes(s.end)) {
      return s;
    }
  }
  return GENERAL_SESSION;
}

export function getDefaultSessionForDate(targetDate, now = new Date()) {
  if (toIsoDate(targetDate) === toIsoDate(now)) {
    return getActiveSession(now);
  }
  return getSessionsForDate(targetDate)[0];
}

export function evaluateLateness(session, now = new Date()) {
  if (!session.start) return { status: "PRESENT", lateMinutes: 0 };
  const late = Math.max(0, now.getHours() * 60 + now.getMinutes() - toMinutes(session.start));
  if (late === 0) return { status: "PRESENT", lateMinutes: 0 };
  if (late <= MAX_LATE_MINUTES) return { status: "LATE", lateMinutes: late };
  return { status: "ABSENT", lateMinutes: late };
}
