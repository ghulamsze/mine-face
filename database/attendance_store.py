import csv
import json
import os
import re
import tempfile
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set

from config import BASE_DIR
from database.schedule import (
    GENERAL_SESSION,
    get_active_session,
    get_session_by_id,
    evaluate_lateness,
)


_STATUS_READABLE = {
    "PRESENT": "Present",
    "LATE": "Late",
    "EXCUSED": "Excused",
    "SICK": "Sick",
    "ABSENT": "Absent",
}

_PERIOD_READABLE = {
    "today": "Today",
    "3d": "Last 3 Days",
    "1w": "Last 7 Days",
    "1m": "Last 30 Days",
    "1s": "Last Semester (180 Days)",
    "all": "All Time",
}


def _safe_filename_part(text: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "_", (text or "").strip()).strip("_")
    return clean[:40] or "General"


ATTENDANCE_STATUSES = ("PRESENT", "LATE", "EXCUSED", "SICK", "ABSENT")

_STATUS_ALIASES = {
    "HADIR": "PRESENT",
    "TELAT": "LATE",
    "IZIN": "EXCUSED",
    "SAKIT": "SICK",
    "ALPA": "ABSENT",
    "PRESENT": "PRESENT",
    "LATE": "LATE",
    "EXCUSED": "EXCUSED",
    "SICK": "SICK",
    "ABSENT": "ABSENT",
}

PERIOD_DAYS = {
    "today": 1,
    "3d": 3,
    "1w": 7,
    "1m": 30,
    "1s": 180,
    "all": None,
}


def normalize_status(raw: str) -> str:
    return _STATUS_ALIASES.get((raw or "").upper().strip(), "ABSENT")


class AttendanceStore:
    """Persistent daily & per-course attendance store (atomic JSON + CSV export)."""

    def __init__(self, database_dir: Optional[Path | str] = None):
        if database_dir is None:
            from config import DATABASE_DIR
            self.database_dir = Path(DATABASE_DIR)
        else:
            self.database_dir = Path(database_dir)

        self.file_path = self.database_dir / "attendance.json"
        self._lock = threading.Lock()
        # Schema v2: records[YYYY-MM-DD][session_id][player_id] = {status, time, late_minutes, source}
        self._records: Dict[str, Dict[str, Dict[str, dict]]] = {}
        self.database_dir.mkdir(parents=True, exist_ok=True)
        self.load()

    @staticmethod
    def today_str() -> str:
        return date.today().isoformat()

    @staticmethod
    def _normalize_session_map(smap: dict) -> Dict[str, dict]:
        out = {}
        for pid, rec in smap.items():
            if not isinstance(rec, dict):
                continue
            out[pid] = {
                "status": normalize_status(rec.get("status", "ABSENT")),
                "time": str(rec.get("time", "")),
                "late_minutes": int(rec.get("late_minutes", 0) or 0),
                "source": str(rec.get("source", "")),
                "note": str(rec.get("note", "")),
            }
        return out

    def load(self) -> None:
        with self._lock:
            if not self.file_path.exists():
                self._records = {}
                return
            try:
                raw = self.file_path.read_text(encoding="utf-8").strip()
                data = json.loads(raw) if raw else {}
                raw_recs = data.get("records", {}) if isinstance(data, dict) else {}
                normalized: Dict[str, Dict[str, Dict[str, dict]]] = {}

                if isinstance(raw_recs, dict):
                    for day_key, day_val in raw_recs.items():
                        if not isinstance(day_val, dict):
                            continue
                        is_legacy = any(
                            isinstance(v, dict) and "status" in v
                            for v in day_val.values()
                        )
                        if is_legacy:
                            normalized[day_key] = {
                                GENERAL_SESSION.session_id: self._normalize_session_map(day_val)
                            }
                        else:
                            normalized[day_key] = {
                                sid: self._normalize_session_map(smap)
                                for sid, smap in day_val.items()
                                if isinstance(smap, dict)
                            }
                self._records = normalized
            except Exception:
                self._records = {}

    def _save_unlocked(self) -> None:
        payload = {"version": 2, "records": self._records}
        tmp = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.database_dir,
            delete=False,
        )
        tmp_path = Path(tmp.name)
        try:
            json.dump(payload, tmp, indent=2, ensure_ascii=False)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp_path, self.file_path)
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise

    def mark_present_auto(
        self,
        player_id: str,
        target_date: Optional[str] = None,
        now: Optional[datetime] = None,
        session_id: Optional[str] = None,
    ) -> dict:
        """Auto-records camera check-in using active schedule & 15-min late rule."""
        dt = now or datetime.now()
        session = get_session_by_id(session_id) if session_id else get_active_session(dt)
        day = target_date or dt.date().isoformat()
        pid = (player_id or "").strip()

        base_res = {
            "recorded": False,
            "status": "ABSENT",
            "late_minutes": 0,
            "time": "",
            "session_id": session.session_id,
            "session_name": session.name,
            "session_kind": session.kind,
        }
        if not pid:
            return base_res

        status, late_min = evaluate_lateness(session, dt)
        now_time = dt.strftime("%H:%M")

        with self._lock:
            day_map = self._records.setdefault(day, {})
            sess_map = day_map.setdefault(session.session_id, {})
            existing = sess_map.get(pid)
            if existing and existing.get("time"):
                base_res["status"] = existing.get("status", "ABSENT")
                base_res["late_minutes"] = int(existing.get("late_minutes", 0))
                base_res["time"] = existing.get("time", "")
                return base_res
            if existing and existing.get("status") in ("PRESENT", "LATE", "EXCUSED", "SICK"):
                base_res["status"] = existing["status"]
                base_res["late_minutes"] = int(existing.get("late_minutes", 0))
                base_res["time"] = existing.get("time", "")
                return base_res

            sess_map[pid] = {
                "status": status,
                "time": now_time,
                "late_minutes": late_min,
                "source": "cam",
                "note": existing.get("note", "") if existing else "",
            }
            self._save_unlocked()

        base_res.update({
            "recorded": True,
            "status": status,
            "late_minutes": late_min,
            "time": now_time,
        })
        return base_res

    def set_status(
        self,
        player_id: str,
        status: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
        source: str = "manual",
        note: Optional[str] = None,
    ) -> dict:
        day = target_date or self.today_str()
        sid = session_id or GENERAL_SESSION.session_id
        pid = player_id.strip()
        clean_status = normalize_status(status)

        with self._lock:
            day_map = self._records.setdefault(day, {})
            sess_map = day_map.setdefault(sid, {})
            prev = sess_map.get(pid, {})
            if clean_status == "ABSENT":
                entry_time = ""
                late_min = 0
            else:
                entry_time = prev.get("time") or datetime.now().strftime("%H:%M")
                late_min = int(prev.get("late_minutes", 0)) if clean_status == "LATE" else 0

            entry = {
                "status": clean_status,
                "time": entry_time,
                "late_minutes": late_min,
                "source": source,
                "note": prev.get("note", "") if note is None else str(note).strip(),
            }
            sess_map[pid] = entry
            self._save_unlocked()
            return dict(entry)

    def set_note(
        self,
        player_id: str,
        note: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> dict:
        day = target_date or self.today_str()
        sid = session_id or GENERAL_SESSION.session_id
        pid = player_id.strip()
        with self._lock:
            day_map = self._records.setdefault(day, {})
            sess_map = day_map.setdefault(sid, {})
            prev = sess_map.get(pid, {})
            entry = {
                "status": normalize_status(prev.get("status", "ABSENT")),
                "time": prev.get("time", ""),
                "late_minutes": int(prev.get("late_minutes", 0)),
                "source": prev.get("source", "manual") or "manual",
                "note": str(note or "").strip(),
            }
            sess_map[pid] = entry
            self._save_unlocked()
            return dict(entry)

    def mark_all_status(
        self,
        players: list,
        status: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> None:
        day = target_date or self.today_str()
        sid = session_id or GENERAL_SESSION.session_id
        clean_status = normalize_status(status)
        now_time = datetime.now().strftime("%H:%M")

        with self._lock:
            day_map = self._records.setdefault(day, {})
            sess_map = day_map.setdefault(sid, {})
            for p in players:
                pid = str(getattr(p, "player_id", "")).strip()
                if not pid:
                    continue
                prev = sess_map.get(pid, {})
                sess_map[pid] = {
                    "status": clean_status,
                    "time": "" if clean_status == "ABSENT" else (prev.get("time") or now_time),
                    "late_minutes": 0,
                    "source": "manual",
                    "note": prev.get("note", ""),
                }
            self._save_unlocked()

    def toggle_status(
        self,
        player_id: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Quick 1-click toggle between PRESENT and ABSENT."""
        day = target_date or self.today_str()
        sid = session_id or GENERAL_SESSION.session_id
        pid = player_id.strip()
        with self._lock:
            current = self._records.get(day, {}).get(sid, {}).get(pid, {}).get("status", "ABSENT")
        next_status = "ABSENT" if current == "PRESENT" else "PRESENT"
        self.set_status(pid, next_status, target_date=day, session_id=sid, source="manual")
        return next_status

    def cycle_status(
        self,
        player_id: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Cycles status: ABSENT -> PRESENT -> LATE -> EXCUSED -> SICK -> ABSENT."""
        day = target_date or self.today_str()
        sid = session_id or GENERAL_SESSION.session_id
        pid = player_id.strip()
        order = ("ABSENT", "PRESENT", "LATE", "EXCUSED", "SICK")

        with self._lock:
            current = self._records.get(day, {}).get(sid, {}).get(pid, {}).get("status", "ABSENT")
        try:
            next_status = order[(order.index(current) + 1) % len(order)]
        except ValueError:
            next_status = "PRESENT"

        self.set_status(pid, next_status, target_date=day, session_id=sid, source="manual")
        return next_status

    def remove_player(self, player_id: str) -> bool:
        """Remove all attendance entries belonging to a deleted player_id."""
        pid = (player_id or "").strip()
        if not pid:
            return False
        changed = False
        with self._lock:
            for day_key in list(self._records.keys()):
                sess_dict = self._records[day_key]
                for sid in list(sess_dict.keys()):
                    smap = sess_dict[sid]
                    if pid in smap:
                        del smap[pid]
                        changed = True
                    if not smap:
                        del sess_dict[sid]
                if not sess_dict:
                    del self._records[day_key]
            if changed:
                self._save_unlocked()
        return changed

    def get_recorded_dates(self) -> Set[str]:
        with self._lock:
            dates = set()
            for day_key, sess_dict in self._records.items():
                for smap in sess_dict.values():
                    if any(rec.get("status") != "ABSENT" or rec.get("time") for rec in smap.values()):
                        dates.add(day_key)
                        break
            return dates

    def get_daily_rows(
        self,
        players: list,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[dict]:
        day = target_date or self.today_str()
        sid = session_id or GENERAL_SESSION.session_id
        with self._lock:
            sess_map = dict(self._records.get(day, {}).get(sid, {}))

        rows = []
        for p in sorted(players, key=lambda x: str(getattr(x, "name", "")).lower()):
            pid = str(getattr(p, "player_id", ""))
            rec = sess_map.get(pid, {})
            status = normalize_status(rec.get("status", "ABSENT"))
            time_str = rec.get("time", "") or "--:--"
            late_min = int(rec.get("late_minutes", 0))
            if late_min > 0 and time_str != "--:--":
                time_display = f"{time_str} (+{late_min}m)"
            else:
                time_display = time_str
            rows.append({
                "player_id": pid,
                "name": str(getattr(p, "name", "")),
                "nim": str(getattr(p, "nim", "")),
                "time": time_str,
                "time_display": time_display,
                "late_minutes": late_min,
                "status": status,
                "source": rec.get("source", ""),
                "note": rec.get("note", ""),
            })
        return rows

    @staticmethod
    def get_summary(rows: List[dict]) -> dict:
        total = len(rows)
        present = sum(1 for r in rows if r["status"] == "PRESENT")
        late = sum(1 for r in rows if r["status"] == "LATE")
        excused = sum(1 for r in rows if r["status"] == "EXCUSED")
        sick = sum(1 for r in rows if r["status"] == "SICK")
        absent = total - present - late - excused - sick
        attended = present + late
        percent = int(round((attended / total) * 100)) if total > 0 else 0
        return {
            "total": total,
            "present": present,
            "late": late,
            "excused": excused,
            "sick": sick,
            "absent": absent,
            "attended": attended,
            "percent": percent,
        }

    def get_period_user_summary(
        self,
        players: list,
        period_key: str = "today",
        session_id: Optional[str] = None,
        ref_date: Optional[date] = None,
    ) -> tuple[List[dict], dict]:
        """Aggregates attendance per student over a period and optional course filter."""
        end_d = ref_date or date.today()
        span_days = PERIOD_DAYS.get(period_key, 1)
        start_d = (end_d - timedelta(days=span_days - 1)) if span_days is not None else None

        with self._lock:
            snapshot = {
                d: {sid: dict(smap) for sid, smap in sdict.items()}
                for d, sdict in self._records.items()
            }

        session_slots = []
        for day_str, sess_dict in snapshot.items():
            try:
                d_obj = date.fromisoformat(day_str)
            except ValueError:
                continue
            if d_obj > end_d:
                continue
            if start_d is not None and d_obj < start_d:
                continue
            for sid, smap in sess_dict.items():
                if session_id and sid != session_id:
                    continue
                if smap:
                    session_slots.append((day_str, sid, smap))

        total_sessions = len(session_slots)
        rows = []
        agg_present = agg_late = agg_excused = agg_sick = agg_absent = 0

        for p in sorted(players, key=lambda x: str(getattr(x, "name", "")).lower()):
            pid = str(getattr(p, "player_id", ""))
            present = late = excused = sick = absent = 0
            late_samples = []

            for _, _, smap in session_slots:
                rec = smap.get(pid)
                st = normalize_status(rec.get("status", "ABSENT")) if rec else "ABSENT"
                if st == "PRESENT":
                    present += 1
                elif st == "LATE":
                    late += 1
                    lm = int(rec.get("late_minutes", 0))
                    if lm > 0:
                        late_samples.append(lm)
                elif st == "EXCUSED":
                    excused += 1
                elif st == "SICK":
                    sick += 1
                else:
                    absent += 1

            attended = present + late
            pct = int(round((attended / total_sessions) * 100)) if total_sessions > 0 else 0
            avg_late = int(round(sum(late_samples) / len(late_samples))) if late_samples else 0

            agg_present += present
            agg_late += late
            agg_excused += excused
            agg_sick += sick
            agg_absent += absent

            rows.append({
                "player_id": pid,
                "name": str(getattr(p, "name", "")),
                "nim": str(getattr(p, "nim", "")),
                "present": present,
                "late": late,
                "excused": excused,
                "sick": sick,
                "absent": absent,
                "sessions": total_sessions,
                "avg_late": avg_late,
                "percent": pct,
            })

        total_slots_all = total_sessions * len(players)
        overall_pct = int(round(((agg_present + agg_late) / total_slots_all) * 100)) if total_slots_all > 0 else 0
        summary = {
            "sessions": total_sessions,
            "players": len(players),
            "present": agg_present,
            "late": agg_late,
            "excused": agg_excused,
            "sick": agg_sick,
            "absent": agg_absent,
            "percent": overall_pct,
        }
        return rows, summary

    def get_player_history(
        self,
        player_id: str,
        period_key: str = "all",
        session_id: Optional[str] = None,
        ref_date: Optional[date] = None,
    ) -> List[dict]:
        """Returns chronological session-by-session history for one student."""
        end_d = ref_date or date.today()
        span_days = PERIOD_DAYS.get(period_key, None)
        start_d = (end_d - timedelta(days=span_days - 1)) if span_days is not None else None
        pid = (player_id or "").strip()

        with self._lock:
            snapshot = {
                d: {sid: dict(smap) for sid, smap in sdict.items()}
                for d, sdict in self._records.items()
            }

        history = []
        for day_str in sorted(snapshot.keys(), reverse=True):
            try:
                d_obj = date.fromisoformat(day_str)
            except ValueError:
                continue
            if d_obj > end_d:
                continue
            if start_d is not None and d_obj < start_d:
                continue
            for sid, smap in snapshot[day_str].items():
                if session_id and sid != session_id:
                    continue
                if not smap:
                    continue
                sess = get_session_by_id(sid)
                rec = smap.get(pid, {})
                status = normalize_status(rec.get("status", "ABSENT"))
                t_str = rec.get("time", "") or "--:--"
                late_m = int(rec.get("late_minutes", 0))
                t_disp = f"{t_str} (+{late_m}m)" if (late_m > 0 and t_str != "--:--") else t_str
                history.append({
                    "date": day_str,
                    "course": sess.name,
                    "kind": sess.kind,
                    "time_display": t_disp,
                    "status": status,
                    "note": rec.get("note", ""),
                })
        return history

    def get_export_dir(self) -> Path:
        """Dedicated clean folder for readable Excel-friendly attendance CSV exports."""
        # If using a custom/temp database_dir in tests, keep exports under it; otherwise use project exports/attendance/
        default_db = Path(BASE_DIR) / "database"
        if Path(self.database_dir).resolve() == default_db.resolve():
            out_dir = Path(BASE_DIR) / "exports" / "attendance"
        else:
            out_dir = Path(self.database_dir) / "exports" / "attendance"
        out_dir.mkdir(parents=True, exist_ok=True)
        return out_dir

    def export_csv(
        self,
        players: list,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Path:
        day = target_date or self.today_str()
        sid = session_id or GENERAL_SESSION.session_id
        session = get_session_by_id(sid)
        rows = self.get_daily_rows(players, target_date=day, session_id=sid)

        export_dir = self.get_export_dir()
        course_slug = _safe_filename_part(session.name)
        out_path = export_dir / f"Daily_{day}_{course_slug}.csv"

        counts = {"PRESENT": 0, "LATE": 0, "EXCUSED": 0, "SICK": 0, "ABSENT": 0}
        for r in rows:
            st = normalize_status(r.get("status", "ABSENT"))
            counts[st] = counts.get(st, 0) + 1
        total = len(rows)
        attended = counts["PRESENT"] + counts["LATE"]
        rate = int(round((attended / total) * 100)) if total else 0

        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["MINEFACE DAILY ATTENDANCE REPORT"])
            writer.writerow(["Date", day, "Course", f"{session.name} ({session.kind})"])
            sched_str = f"{session.start} - {session.end}" if session.start else "-"
            writer.writerow(["Schedule", sched_str, "Room", session.room or "-"])
            writer.writerow(["Lecturer / Asst", session.lecturer or "-", "Exported", datetime.now().strftime("%Y-%m-%d %H:%M")])
            writer.writerow([])
            writer.writerow(["No", "NIM", "Student Name", "Status", "Check-in Time", "Late (Min)", "Method", "Notes"])
            for idx, r in enumerate(rows, start=1):
                st = normalize_status(r.get("status", "ABSENT"))
                src = (r.get("source") or "").strip().lower()
                method = "Camera" if src == "auto" else ("Manual" if src == "manual" else "-")
                late_val = r["late_minutes"] if st == "LATE" and int(r.get("late_minutes", 0)) > 0 else "-"
                writer.writerow([
                    idx,
                    r["nim"],
                    r["name"],
                    _STATUS_READABLE.get(st, st),
                    r["time"] or "-",
                    late_val,
                    method,
                    r["note"] or "-",
                ])
            writer.writerow([])
            writer.writerow(["SUMMARY", f"Total: {total}", f"Present: {counts['PRESENT']}", f"Late: {counts['LATE']}", f"Excused: {counts['EXCUSED']}", f"Sick: {counts['SICK']}", f"Absent: {counts['ABSENT']}", f"Attendance Rate: {rate}%"])
        return out_path

    def export_matrix_csv(
        self,
        players: list,
        period_key: str = "1m",
        session_id: Optional[str] = None,
        ref_date: Optional[date] = None,
    ) -> Path:
        """Exports readable meeting-by-meeting matrix CSV into exports/attendance/."""
        end_d = ref_date or date.today()
        span_days = PERIOD_DAYS.get(period_key, None)
        start_d = (end_d - timedelta(days=span_days - 1)) if span_days is not None else None

        with self._lock:
            snapshot = {
                d: {sid: dict(smap) for sid, smap in sdict.items()}
                for d, sdict in self._records.items()
            }

        slots = []
        for day_str in sorted(snapshot.keys()):
            try:
                d_obj = date.fromisoformat(day_str)
            except ValueError:
                continue
            if d_obj > end_d or (start_d is not None and d_obj < start_d):
                continue
            for sid in sorted(snapshot[day_str].keys()):
                if session_id and sid != session_id:
                    continue
                if snapshot[day_str][sid]:
                    sess = get_session_by_id(sid)
                    slots.append((day_str, sid, f"{day_str} ({sess.name})", snapshot[day_str][sid]))

        course_name = get_session_by_id(session_id).name if session_id else "All Courses"
        export_dir = self.get_export_dir()
        out_path = export_dir / f"Matrix_{period_key}_{_safe_filename_part(course_name)}_{end_d.isoformat()}.csv"
        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["MINEFACE ATTENDANCE MATRIX"])
            writer.writerow(["Period", _PERIOD_READABLE.get(period_key, period_key), "Course", course_name])
            writer.writerow(["Meetings", len(slots), "Exported", datetime.now().strftime("%Y-%m-%d %H:%M")])
            writer.writerow([])
            header = ["No", "NIM", "Student Name"] + [col_lbl for _, _, col_lbl, _ in slots] + [
                "Present", "Late", "Excused", "Sick", "Absent", "Rate (%)"
            ]
            writer.writerow(header)
            for idx, p in enumerate(sorted(players, key=lambda x: str(getattr(x, "name", "")).lower()), start=1):
                pid = str(getattr(p, "player_id", ""))
                pres = late = exc = sick = ab = 0
                cells = []
                for _, _, _, smap in slots:
                    rec = smap.get(pid, {})
                    st = normalize_status(rec.get("status", "ABSENT"))
                    if st == "PRESENT":
                        pres += 1
                    elif st == "LATE":
                        late += 1
                    elif st == "EXCUSED":
                        exc += 1
                    elif st == "SICK":
                        sick += 1
                    else:
                        ab += 1
                    lm = int(rec.get("late_minutes", 0))
                    lbl = _STATUS_READABLE.get(st, st)
                    cells.append(f"{lbl} (+{lm}m)" if (st == "LATE" and lm > 0) else lbl)
                rate = int(round(((pres + late) / len(slots)) * 100)) if slots else 0
                writer.writerow([idx, p.nim, p.name] + cells + [pres, late, exc, sick, ab, f"{rate}%"])
        return out_path

    def export_period_csv(
        self,
        players: list,
        period_key: str = "today",
        session_id: Optional[str] = None,
    ) -> Path:
        rows, summary = self.get_period_user_summary(players, period_key=period_key, session_id=session_id)
        today = self.today_str()
        course_name = get_session_by_id(session_id).name if session_id else "All Courses"
        export_dir = self.get_export_dir()
        out_path = export_dir / f"Summary_{period_key}_{_safe_filename_part(course_name)}_{today}.csv"
        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["MINEFACE ATTENDANCE SUMMARY REPORT"])
            writer.writerow(["Period", _PERIOD_READABLE.get(period_key, period_key), "Course", course_name])
            writer.writerow(["Exported", datetime.now().strftime("%Y-%m-%d %H:%M"), "Students", len(rows)])
            writer.writerow([])
            writer.writerow(["No", "NIM", "Student Name", "Sessions", "Present", "Late", "Excused", "Sick", "Absent", "Avg Late (Min)", "Rate (%)"])
            for idx, r in enumerate(rows, start=1):
                writer.writerow([
                    idx,
                    r["nim"],
                    r["name"],
                    r["sessions"],
                    r["present"],
                    r["late"],
                    r["excused"],
                    r["sick"],
                    r["absent"],
                    r["avg_late"] if r["avg_late"] else "-",
                    f"{r['percent']}%",
                ])
            writer.writerow([])
            writer.writerow([
                "TOTAL", "", "", "",
                summary.get("present", 0),
                summary.get("late", 0),
                summary.get("excused", 0),
                summary.get("sick", 0),
                summary.get("absent", 0),
                "",
                f"{summary.get('percent', 0)}%",
            ])
        return out_path
