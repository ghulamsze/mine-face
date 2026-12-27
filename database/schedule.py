from dataclasses import dataclass
from datetime import date, datetime, time as dt_time
from typing import List, Optional, Tuple


MAX_LATE_MINUTES = 15
EARLY_CHECKIN_MINUTES = 15

_DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@dataclass(frozen=True)
class ScheduleSession:
    session_id: str
    day: int          # 0=Mon .. 6=Sun
    name: str
    kind: str         # "Class" | "Lab" | "General"
    lecturer: str
    start: str        # "HH:MM"
    end: str          # "HH:MM"
    room: str

    @property
    def start_time(self) -> Optional[dt_time]:
        if not self.start:
            return None
        hh, mm = self.start.split(":")
        return dt_time(int(hh), int(mm))

    @property
    def end_time(self) -> Optional[dt_time]:
        if not self.end:
            return None
        hh, mm = self.end.split(":")
        return dt_time(int(hh), int(mm))

    @property
    def short_label(self) -> str:
        tag = f"[{self.kind}] " if self.kind == "Lab" else ""
        if self.start:
            return f"{tag}{self.name} ({self.start})"
        return self.name

    @property
    def course_filter_label(self) -> str:
        if self.day < 0:
            return self.name
        day_lbl = _DAY_NAMES[self.day]
        return f"{self.name} ({self.kind} · {day_lbl} {self.start})"

    @property
    def meta_label(self) -> str:
        parts = [p for p in (self.kind if self.kind != "General" else "", self.room, self.lecturer, f"{self.start}-{self.end}" if self.start else "") if p]
        return " · ".join(parts)


GENERAL_SESSION = ScheduleSession(
    session_id="umum",
    day=-1,
    name="General Attendance",
    kind="General",
    lecturer="",
    start="",
    end="",
    room="",
)


WEEKLY_SCHEDULE: Tuple[ScheduleSession, ...] = (
    # Monday (0)
    ScheduleSession("sen_sdp_kuliah", 0, "Struktur Data & Pemrograman", "Class", "Pak Rahman", "08:30", "09:40", "E.205"),
    ScheduleSession("sen_sbd_prak", 0, "Sistem Basis Data", "Lab", "MFT, IKH, NRL", "09:50", "11:20", "Lab.401"),
    ScheduleSession("sen_rpl_kuliah", 0, "Rekayasa Perangkat Lunak", "Class", "Bu Farida", "13:20", "15:00", "E.101"),
    ScheduleSession("sen_mpsi_kuliah", 0, "Manajemen Proyek SI", "Class", "Pak Reza", "15:20", "16:50", "E.207"),

    # Tuesday (1)
    ScheduleSession("sel_akbis_kuliah", 1, "Akuntansi Bisnis", "Class", "Pak Jufriadi", "15:20", "16:50", "E.205"),

    # Thursday (3)
    ScheduleSession("kam_techno_kuliah", 3, "Technopreneurship", "Class", "Pak Syahrani", "10:00", "11:20", "E.207 > E.205"),
    ScheduleSession("kam_sbd_kuliah", 3, "Sistem Basis Data", "Class", "Pak Nahrun", "11:20", "12:50", "E.207"),
    ScheduleSession("kam_jarkom_prak", 3, "Jaringan Komputer", "Lab", "FBO, MNS", "15:25", "17:05", "Lab.403"),

    # Friday (4)
    ScheduleSession("jum_jarkom_kuliah", 4, "Jaringan Komputer", "Class", "Pak Muniardi", "09:50", "11:20", "E.101"),
    ScheduleSession("jum_sdp_prak", 4, "Struktur Data & Pemrograman", "Lab", "IDR, REY, NFL", "15:25", "17:05", "Lab.402"),
)

_SESSIONS_BY_ID = {s.session_id: s for s in WEEKLY_SCHEDULE}
_SESSIONS_BY_ID[GENERAL_SESSION.session_id] = GENERAL_SESSION


def get_session_by_id(session_id: str) -> ScheduleSession:
    return _SESSIONS_BY_ID.get(session_id, GENERAL_SESSION)


def get_all_courses() -> List[ScheduleSession]:
    """Returns all scheduled courses/labs plus General Attendance for course filtering."""
    return list(WEEKLY_SCHEDULE) + [GENERAL_SESSION]


def get_sessions_for_date(target_date: date) -> List[ScheduleSession]:
    """Returns scheduled sessions for target_date, always including General Attendance as fallback."""
    day_sessions = [s for s in WEEKLY_SCHEDULE if s.day == target_date.weekday()]
    day_sessions.sort(key=lambda s: s.start)
    if not day_sessions:
        return [GENERAL_SESSION]
    return day_sessions + [GENERAL_SESSION]


def _to_minutes(hhmm: str) -> int:
    hh, mm = hhmm.split(":")
    return int(hh) * 60 + int(mm)


def get_active_session(now: Optional[datetime] = None) -> ScheduleSession:
    """Finds currently active class/lab (from start -15m until end), otherwise General Attendance."""
    dt = now or datetime.now()
    now_min = dt.hour * 60 + dt.minute
    day_sessions = [s for s in WEEKLY_SCHEDULE if s.day == dt.weekday()]
    day_sessions.sort(key=lambda s: s.start)

    for s in day_sessions:
        start_m = _to_minutes(s.start)
        end_m = _to_minutes(s.end)
        if (start_m - EARLY_CHECKIN_MINUTES) <= now_min <= end_m:
            return s

    return GENERAL_SESSION


def get_default_session_for_date(target_date: date, now: Optional[datetime] = None) -> ScheduleSession:
    """Selects the default session to display in the Dashboard for a given date."""
    sessions = get_sessions_for_date(target_date)
    dt = now or datetime.now()
    if target_date == dt.date():
        active = get_active_session(dt)
        if active.session_id != GENERAL_SESSION.session_id:
            return active
        now_min = dt.hour * 60 + dt.minute
        for s in sessions:
            if s.end and _to_minutes(s.end) >= now_min:
                return s
    return sessions[0]


def evaluate_lateness(session: ScheduleSession, now: Optional[datetime] = None) -> Tuple[str, int]:
    """Evaluates attendance status & late minutes with a 15-minute maximum limit.

    - General or on-time (<= 0m): ("PRESENT", 0)
    - 1..15m late: ("LATE", late_minutes)
    - >15m late: ("ABSENT", late_minutes)
    """
    if not session.start:
        return "PRESENT", 0

    dt = now or datetime.now()
    start_m = _to_minutes(session.start)
    now_m = dt.hour * 60 + dt.minute
    late = max(0, now_m - start_m)

    if late == 0:
        return "PRESENT", 0
    if late <= MAX_LATE_MINUTES:
        return "LATE", late
    return "ABSENT", late
