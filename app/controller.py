import time
import threading
from collections import deque
from datetime import date
from pathlib import Path
from typing import Optional, List, Tuple, Set
import cv2
import numpy as np
from config import (
    FLASH_ON_LUMA,
    FLASH_OFF_LUMA,
    FONT_DIR,
    STIFFNESS,
    MAX_MISSING_FRAMES,
    RECOGNITION_PENDING_COOLDOWN_SEC,
    RECOGNITION_UNKNOWN_COOLDOWN_SEC,
    RECOGNITION_VERIFIED_COOLDOWN_SEC,
)
from camera.camera_manager import CameraManager
from recognition.face_detector import AsyncFaceDetector
from recognition.body_segmenter import AsyncBodySegmenter, assign_masks_to_tracks
from recognition.face_encoder import FaceEncoder
from recognition.face_matcher import FaceMatcher
from database.player_database import PlayerDatabase
from database.attendance_store import AttendanceStore
from database.settings_store import SettingsStore
from database.schedule import (
    ScheduleSession,
    get_all_courses,
    get_sessions_for_date,
    get_default_session_for_date,
    get_active_session,
)
from registration.registration_session import (
    RegistrationSession,
    FinalizeResult,
)
from tracking.multi_face_tracker import MultiFaceTracker
from tracking.smooth_tracker import TrackedFace
from tracking.identity_verifier import VerificationState
from utils.font_manager import FontManager
from utils.perf import measure_stage, tick_frame
from utils.sound_manager import SoundManager
from utils.photobooth_filters import apply_photobooth_filter
from utils.photobooth_composer import render_live_framed_camera, map_tags_to_live_frame
from ui.nametag import MinecraftNametag


class ApplicationController:
    def __init__(self):
        self.camera = None
        self.detector = None
        self.body_segmenter = None
        self.tracker = MultiFaceTracker(
            stiffness=STIFFNESS,
            max_missing=MAX_MISSING_FRAMES,
        )
        self.nametag = MinecraftNametag(FontManager(FONT_DIR))
        self.last_frame_time = 0.0
        self._last_camera_frame_id = -1
        self.started = False

        # Database, Attendance, Settings, Recognition & Registration services
        self.database = PlayerDatabase()
        self.attendance = AttendanceStore(self.database.database_dir)
        self.settings_store = SettingsStore(self.database.database_dir)
        saved = self.settings_store.get_all()

        self.encoder = FaceEncoder()
        self.matcher = FaceMatcher(database=self.database)
        self.registration_session = RegistrationSession(
            database=self.database,
            encoder=self.encoder,
            matcher=self.matcher,
            mirror_yaw=bool(saved["mirror"]),
        )

        # Muat pengaturan tersimpan
        self.camera_index = int(saved["camera_index"])
        self.camera_mirror = bool(saved["mirror"])
        self.auto_flash_enabled = bool(saved["auto_flash"])
        self.manual_flash_enabled = bool(saved.get("manual_flash", False))
        self.flash_color = str(saved.get("flash_color", "white"))
        self.flash_strength = int(saved["flash_strength"])
        self.auto_brightness_enabled = bool(saved["auto_brightness"])
        self.brightness_level = int(saved["brightness_level"])
        self.show_nametags = bool(saved["show_nametags"])
        self.show_hud = bool(saved.get("show_hud", True))
        self.show_scoreboard = bool(saved.get("show_scoreboard", True))
        self.auto_present_enabled = bool(saved.get("auto_present", False))
        self.photobooth_auto_save = bool(saved.get("photobooth_auto_save", False))
        self._sound_muted = bool(saved["sound_muted"])
        self.aspect_ratio = str(saved.get("aspect_ratio", "native"))
        self.window_width = int(saved.get("window_width", 400))
        self.window_height = int(saved.get("window_height", 711))
        self._boot_thread = None

        self._ambient_luma = 128.0
        self._flash_active = False
        self._flash_level = 0.0
        self._brightness_boost = 0.0
        self._luma_sample_counter = 0
        self._lut_cache = {}
        self._cached_display_frame = None
        self._cached_display_frame_id = -1
        self._cached_display_lut_key = -1
        self.photobooth_filter = "none"
        self.live_layout_key = "off"
        self.live_frame_theme = "white"
        self.live_border_key = "creeper"
        self._live_layout_suspended = False
        self._filter_seq = 0

        # Antrean Advancement Toast (thread-safe, dikonsumsi main UI thread)
        self._toast_lock = threading.Lock()
        self._toast_queue: deque = deque(maxlen=12)

        # Thread synchronization locks
        self._tracker_lock = threading.Lock()

        # Registration worker thread (event-driven, latest-only)
        self._reg_lock = threading.Lock()
        self._reg_event = threading.Event()
        self._latest_reg_frame = None
        self._latest_reg_faces = None
        self._reg_running = False
        self._reg_thread = None

        # Continuous Face Recognition worker thread (event-driven & state-rate-limited)
        self._rec_lock = threading.Lock()
        self._rec_event = threading.Event()
        self._latest_rec_frame = None
        self._latest_rec_faces = []
        self._rec_running = False
        self._rec_thread = None

    def _boot_hardware_and_models(self):
        """Background startup worker: open camera immediately, init audio in parallel, stagger heavy ML."""
        def _init_audio():
            try:
                SoundManager.get().set_muted(self._sound_muted)
            except Exception:
                pass

        threading.Thread(target=_init_audio, daemon=True).start()

        if not self.started:
            return

        camera = CameraManager(self.camera_index, mirror=self.camera_mirror)
        if not camera.start():
            print("[Controller] Camera failed to start in background.")
            return
        if not self.started:
            camera.stop()
            return

        self.camera = camera
        self.camera_index = int(camera.source) if isinstance(camera.source, int) else 0
        self.detector = AsyncFaceDetector()
        self.detector.start()
        self.body_segmenter = AsyncBodySegmenter()
        self.body_segmenter.start()
        self.last_frame_time = time.time()
        self._last_camera_frame_id = -1
        self._start_recognition_worker()

    def start(self, async_init: bool = False):
        self.tracker = MultiFaceTracker(
            stiffness=STIFFNESS,
            max_missing=MAX_MISSING_FRAMES,
        )
        self.last_frame_time = time.time()
        self._last_camera_frame_id = -1
        self.started = True

        if async_init:
            self._boot_thread = threading.Thread(target=self._boot_hardware_and_models, daemon=True)
            self._boot_thread.start()
            return True

        camera = CameraManager(self.camera_index, mirror=self.camera_mirror)
        if not camera.start():
            self.started = False
            return False
        self.camera = camera
        self.camera_index = int(camera.source) if isinstance(camera.source, int) else 0
        self.detector = AsyncFaceDetector()
        self.detector.start()
        self.body_segmenter = AsyncBodySegmenter()
        self.body_segmenter.start()
        try:
            SoundManager.get().set_muted(self._sound_muted)
        except Exception:
            pass
        self._start_recognition_worker()
        return True

    def stop(self):
        if not self.started:
            return
        self.started = False
        self._stop_recognition_worker()
        self._stop_registration_worker()
        if self.detector:
            self.detector.stop()
        if self.body_segmenter:
            self.body_segmenter.stop()
        if self.camera:
            self.camera.stop()

    @staticmethod
    def _track_cooldown(track) -> float:
        state = track.verifier.state
        if state == VerificationState.VERIFIED:
            return RECOGNITION_VERIFIED_COOLDOWN_SEC
        if state == VerificationState.UNKNOWN:
            return RECOGNITION_UNKNOWN_COOLDOWN_SEC
        return RECOGNITION_PENDING_COOLDOWN_SEC

    def _track_needs_encoding(self, track, now: float) -> bool:
        if track.raw_face is None or not track.is_alive:
            return False
        return (now - track.last_encoded_time) >= self._track_cooldown(track)

    def _enqueue_attendance_toast(self, player_name: str, res: dict) -> None:
        status = res.get("status", "PRESENT")
        late_min = int(res.get("late_minutes", 0))
        time_str = res.get("time", "")
        kind = res.get("session_kind", "General")

        if status in ("LATE", "ABSENT"):
            icon_key = "icon_clock"
        elif kind == "Lab":
            icon_key = "icon_pickaxe"
        elif kind == "Class":
            icon_key = "icon_book"
        else:
            icon_key = "icon_emerald"

        if status == "PRESENT":
            title = "Advancement Made!"
            subtitle = f"{player_name} · {time_str}"
            frame_type = "task"
            sound_name = "levelup"
        elif status == "LATE":
            title = f"Late +{late_min}m!"
            subtitle = f"{player_name} · {time_str}"
            frame_type = "goal"
            sound_name = "orb"
        else:
            title = f"Over Limit +{late_min}m!"
            subtitle = f"{player_name} · Absent"
            frame_type = "late_over"
            sound_name = "pop"

        with self._toast_lock:
            self._toast_queue.append({
                "title": title,
                "subtitle": subtitle,
                "frame_type": frame_type,
                "icon_key": icon_key,
            })

        try:
            SoundManager.get().play(sound_name)
        except Exception:
            pass

    def pop_pending_toasts(self) -> List[dict]:
        with self._toast_lock:
            if not self._toast_queue:
                return []
            items = list(self._toast_queue)
            self._toast_queue.clear()
            return items

    def _recognition_worker_loop(self):
        """Worker thread untuk ekstraksi embedding, pencocokan wajah, & auto-presensi."""
        # Stagger heavy ArcFace ONNX load slightly so camera + detector boot with zero UI stutter
        if self._rec_running:
            self._rec_event.wait(timeout=0.75)
        if not self._rec_running:
            return
        try:
            self.encoder.warmup()
        except Exception as e:
            print(f"[Controller] Warmup FaceEncoder gagal: {e}")

        while self._rec_running:
            if not self._rec_event.wait(timeout=0.15):
                continue
            self._rec_event.clear()

            if not self._rec_running:
                break

            with self._rec_lock:
                frame = self._latest_rec_frame
                tracks_to_process = list(self._latest_rec_faces)
                self._latest_rec_frame = None
                self._latest_rec_faces = []

            if frame is None or not tracks_to_process:
                continue
            if self.matcher.embedding_matrix.shape[0] == 0:
                continue

            now = time.time()
            tracks_to_process.sort(
                key=lambda t: (0 if not t.is_identified else 1, t.last_encoded_time)
            )

            for track in tracks_to_process:
                if not self._rec_running:
                    break
                if not self._track_needs_encoding(track, now):
                    continue

                emb = self.encoder.encode(frame, track.raw_face)
                if emb is None:
                    continue

                match_res = self.matcher.match(emb)
                verified_pid = None
                verified_name = ""
                with self._tracker_lock:
                    track.update_identity(match_res, self.database)
                    if track.verifier.state == VerificationState.VERIFIED:
                        verified_pid = track.verifier.verified_player_id
                        verified_name = track.name

                if verified_pid and self.auto_present_enabled:
                    res = self.attendance.mark_present_auto(verified_pid)
                    if res.get("recorded"):
                        self._enqueue_attendance_toast(verified_name or verified_pid, res)

    def _start_recognition_worker(self):
        if self._rec_thread is None or not self._rec_thread.is_alive():
            self._rec_running = True
            self._rec_thread = threading.Thread(
                target=self._recognition_worker_loop,
                daemon=True,
            )
            self._rec_thread.start()

    def _stop_recognition_worker(self):
        self._rec_running = False
        self._rec_event.set()
        if self._rec_thread and self._rec_thread.is_alive():
            self._rec_thread.join(timeout=0.5)
        self._rec_thread = None

    def _registration_worker_loop(self):
        while self._reg_running:
            if not self._reg_event.wait(timeout=0.15):
                continue
            self._reg_event.clear()

            if not self._reg_running:
                break

            with self._reg_lock:
                frame = self._latest_reg_frame
                faces = self._latest_reg_faces
                self._latest_reg_frame = None
                self._latest_reg_faces = None

            if frame is not None and faces is not None and self.registration_session.is_active:
                self.registration_session.feed(frame, faces)

    def _start_registration_worker(self):
        if self._reg_thread is None or not self._reg_thread.is_alive():
            self._reg_running = True
            self._reg_thread = threading.Thread(
                target=self._registration_worker_loop,
                daemon=True,
            )
            self._reg_thread.start()

    def _stop_registration_worker(self):
        self._reg_running = False
        self._reg_event.set()
        if self._reg_thread and self._reg_thread.is_alive():
            self._reg_thread.join(timeout=0.5)
        self._reg_thread = None

    def begin_registration(self, name: str, nim: str) -> None:
        self.registration_session.start(name, nim)
        self._start_registration_worker()

    def cancel_registration(self) -> None:
        self.registration_session.cancel()
        with self._reg_lock:
            self._latest_reg_frame = None
            self._latest_reg_faces = None

    def get_registration_progress(self) -> dict:
        return self.registration_session.progress

    def finalize_registration(self, force: bool = False) -> FinalizeResult:
        result = self.registration_session.finalize(force=force)
        if result.success:
            with self._reg_lock:
                self._latest_reg_frame = None
                self._latest_reg_faces = None
        return result

    def list_players(self) -> list:
        return self.database.list_players()

    def count_embeddings(self, player_id: str) -> int:
        return self.database.count_embeddings(player_id)

    def delete_player(self, player_id: str) -> bool:
        success = self.database.delete_player(player_id)
        if success:
            self.attendance.remove_player(player_id)
            self.matcher.reload()
        return success

    def update_player(self, player_id: str, name: str, nim: str):
        return self.database.update_player(player_id, name, nim)

    # ========================================================
    # SCHEDULE & ATTENDANCE API (DASHBOARD)
    # ========================================================

    def get_all_courses(self) -> List[ScheduleSession]:
        return get_all_courses()

    def get_sessions_for_date(self, target_date: date) -> List[ScheduleSession]:
        return get_sessions_for_date(target_date)

    def get_default_session_for_date(self, target_date: date) -> ScheduleSession:
        return get_default_session_for_date(target_date)

    def get_recorded_dates(self) -> Set[str]:
        return self.attendance.get_recorded_dates()

    def get_daily_attendance(
        self,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Tuple[List[dict], dict]:
        players = self.database.list_players()
        rows = self.attendance.get_daily_rows(players, target_date=target_date, session_id=session_id)
        summary = self.attendance.get_summary(rows)
        return rows, summary

    def get_period_attendance(
        self,
        period_key: str = "today",
        session_id: Optional[str] = None,
    ) -> Tuple[List[dict], dict]:
        return self.attendance.get_period_user_summary(
            self.database.list_players(),
            period_key=period_key,
            session_id=session_id,
        )

    def toggle_attendance_status(
        self,
        player_id: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        return self.attendance.toggle_status(player_id, target_date=target_date, session_id=session_id)

    def cycle_attendance_status(
        self,
        player_id: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        return self.attendance.cycle_status(player_id, target_date=target_date, session_id=session_id)

    def set_attendance_status(
        self,
        player_id: str,
        status: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> dict:
        return self.attendance.set_status(player_id, status, target_date=target_date, session_id=session_id)

    def set_attendance_note(
        self,
        player_id: str,
        note: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> dict:
        return self.attendance.set_note(player_id, note, target_date=target_date, session_id=session_id)

    def mark_all_attendance(
        self,
        status: str,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> None:
        self.attendance.mark_all_status(self.database.list_players(), status, target_date=target_date, session_id=session_id)

    def get_player_attendance_history(
        self,
        player_id: str,
        period_key: str = "all",
        session_id: Optional[str] = None,
    ) -> List[dict]:
        return self.attendance.get_player_history(player_id, period_key=period_key, session_id=session_id)

    def export_attendance_csv(
        self,
        target_date: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Path:
        return self.attendance.export_csv(self.database.list_players(), target_date=target_date, session_id=session_id)

    def export_period_csv(
        self,
        period_key: str = "today",
        session_id: Optional[str] = None,
    ) -> Path:
        return self.attendance.export_period_csv(
            self.database.list_players(),
            period_key=period_key,
            session_id=session_id,
        )

    def export_matrix_csv(
        self,
        period_key: str = "1m",
        session_id: Optional[str] = None,
    ) -> Path:
        return self.attendance.export_matrix_csv(
            self.database.list_players(),
            period_key=period_key,
            session_id=session_id,
        )

    def get_active_session_info(self) -> ScheduleSession:
        return get_active_session()

    # ========================================================
    # PERSISTENT SETTINGS, CAMERA SWITCH & AMBIENT LIGHTING
    # ========================================================

    def switch_camera(self, new_index: int) -> bool:
        idx = max(0, int(new_index))
        if self.camera is not None:
            ok = self.camera.switch_source(idx)
            if not ok:
                return False
        self.camera_index = idx
        self.settings_store.update(camera_index=self.camera_index)
        return True

    def set_camera_mirror(self, enabled: bool) -> bool:
        self.camera_mirror = bool(enabled)
        if self.camera is not None:
            self.camera.set_mirror(self.camera_mirror)
        self.registration_session.mirror_yaw = self.camera_mirror
        self.settings_store.update(mirror=self.camera_mirror)
        return self.camera_mirror

    def set_auto_flash(self, enabled: bool) -> bool:
        self.auto_flash_enabled = bool(enabled)
        if not self.auto_flash_enabled:
            self._flash_active = False
        self.settings_store.update(auto_flash=self.auto_flash_enabled)
        return self.auto_flash_enabled

    def set_manual_flash(self, enabled: bool) -> bool:
        self.manual_flash_enabled = bool(enabled)
        self.settings_store.update(manual_flash=self.manual_flash_enabled)
        return self.manual_flash_enabled

    def set_flash_color(self, color_key: str) -> str:
        clean = str(color_key or "white").strip().lower()
        if clean == "off":
            clean = "white"
        self.flash_color = clean
        self.settings_store.update(flash_color=clean)
        return clean

    def get_flash_color_hex(self) -> str:
        from utils.photobooth_composer import resolve_flash_hex
        idx = int(time.monotonic() / 1.8)
        return resolve_flash_hex(self.flash_color, idx) or "#FFFFFF"

    def set_photobooth_auto_save(self, enabled: bool) -> bool:
        self.photobooth_auto_save = bool(enabled)
        self.settings_store.update(photobooth_auto_save=self.photobooth_auto_save)
        return self.photobooth_auto_save

    def set_flash_strength(self, percent: int) -> int:
        self.flash_strength = max(0, min(100, int(percent)))
        self.settings_store.update(flash_strength=self.flash_strength)
        return self.flash_strength

    def set_auto_brightness(self, enabled: bool) -> bool:
        self.auto_brightness_enabled = bool(enabled)
        self.settings_store.update(auto_brightness=self.auto_brightness_enabled)
        return self.auto_brightness_enabled

    def set_brightness_level(self, percent: int) -> int:
        self.brightness_level = max(0, min(100, int(percent)))
        self.settings_store.update(brightness_level=self.brightness_level)
        return self.brightness_level

    def set_show_nametags(self, enabled: bool) -> bool:
        self.show_nametags = bool(enabled)
        self.settings_store.update(show_nametags=self.show_nametags)
        return self.show_nametags

    def set_sound_muted(self, muted: bool) -> bool:
        val = bool(muted)
        self._sound_muted = val
        try:
            SoundManager.get().set_muted(val)
        except Exception:
            pass
        self.settings_store.update(sound_muted=val)
        return val

    def set_aspect_ratio(self, ratio: str) -> str:
        from database.settings_store import VALID_ASPECT_RATIOS
        clean = ratio if ratio in VALID_ASPECT_RATIOS else "native"
        self.aspect_ratio = clean
        self.settings_store.update(aspect_ratio=clean)
        return clean

    def set_window_size(self, width: int, height: int) -> tuple[int, int]:
        w = max(360, min(1920, int(width)))
        h = max(420, min(1200, int(height)))
        self.window_width = w
        self.window_height = h
        self.settings_store.update(window_width=w, window_height=h)
        return w, h

    def reset_settings_to_default(self) -> dict:
        defaults = self.settings_store.reset_defaults()
        self.set_camera_mirror(defaults["mirror"])
        self.set_auto_flash(defaults["auto_flash"])
        self.set_manual_flash(defaults["manual_flash"])
        self.set_flash_color(defaults["flash_color"])
        self.set_flash_strength(defaults["flash_strength"])
        self.set_auto_brightness(defaults["auto_brightness"])
        self.set_brightness_level(defaults["brightness_level"])
        self.set_show_nametags(defaults["show_nametags"])
        self.set_show_hud(defaults["show_hud"])
        self.set_show_scoreboard(defaults["show_scoreboard"])
        self.set_auto_present(defaults["auto_present"])
        self.set_photobooth_auto_save(defaults["photobooth_auto_save"])
        self.set_sound_muted(defaults["sound_muted"])
        self.set_aspect_ratio(defaults["aspect_ratio"])
        self.set_window_size(defaults["window_width"], defaults["window_height"])
        if defaults["camera_index"] != self.camera_index:
            self.switch_camera(defaults["camera_index"])
        return self.get_settings_state()

    def set_photobooth_filter(self, filter_key: str) -> str:
        val = str(filter_key or "none").strip().lower()
        if val != self.photobooth_filter:
            self.photobooth_filter = val
            self._filter_seq = (self._filter_seq + 1) & 0xFF
        return self.photobooth_filter

    def get_photobooth_filter(self) -> str:
        return self.photobooth_filter

    def set_live_layout(self, layout_key: str, frame_theme: str = "white", border_key: str = "creeper") -> Tuple[str, str, str]:
        lk = str(layout_key or "off").strip().lower()
        ft = str(frame_theme or "white").strip().lower()
        bk = str(border_key or "none").strip().lower()
        if (lk, ft, bk) != (self.live_layout_key, self.live_frame_theme, self.live_border_key):
            self.live_layout_key = lk
            self.live_frame_theme = ft
            self.live_border_key = bk
            self._filter_seq = (self._filter_seq + 1) & 0xFFF
        return (self.live_layout_key, self.live_frame_theme, self.live_border_key)

    def get_live_layout(self) -> Tuple[str, str, str]:
        return (self.live_layout_key, self.live_frame_theme, self.live_border_key)

    def set_live_layout_suspended(self, suspended: bool) -> None:
        val = bool(suspended)
        if val != self._live_layout_suspended:
            self._live_layout_suspended = val
            self._filter_seq = (self._filter_seq + 1) & 0xFFF

    def get_latest_capture_frame(self):
        """Returns latest camera frame (with brightness, active photobooth filter, & optional nametag)."""
        if self.camera is None:
            return None
        frame_id, raw_frame = self.camera.get_latest()
        if raw_frame is None:
            return None
        base = self._apply_brightness_if_needed(frame_id, raw_frame)
        with self._tracker_lock:
            living = [t for t in self.tracker.get_living_tracks() if t.bbox is not None]
            boxes = [t.bbox.tolist() for t in living]
            tags = [(t.bbox.tolist(), t.display_name, t.display_nim) for t in living]

        if self.photobooth_filter and self.photobooth_filter != "none":
            out = apply_photobooth_filter(base, self.photobooth_filter, boxes)
        else:
            out = base.copy()

        if self.show_nametags and tags:
            for bbox, name, nim in tags:
                out = self.nametag.draw(out, TrackedFace(bbox), name, nim)
        return out

    def get_flash_level(self) -> float:
        return self._flash_level

    def set_show_hud(self, enabled: bool) -> bool:
        self.show_hud = bool(enabled)
        self.settings_store.update(show_hud=self.show_hud)
        return self.show_hud

    def set_show_scoreboard(self, enabled: bool) -> bool:
        self.show_scoreboard = bool(enabled)
        self.settings_store.update(show_scoreboard=self.show_scoreboard)
        return self.show_scoreboard

    def set_auto_present(self, enabled: bool) -> bool:
        self.auto_present_enabled = bool(enabled)
        self.settings_store.update(auto_present=self.auto_present_enabled)
        if self.auto_present_enabled:
            # Immediately mark any currently verified living players present (no cooldown wait!)
            verified = []
            with self._tracker_lock:
                for t in self.tracker.get_living_tracks():
                    if t.verifier.state == VerificationState.VERIFIED and t.verifier.verified_player_id:
                        verified.append((t.verifier.verified_player_id, t.name))
            for pid, pname in verified:
                res = self.attendance.mark_present_auto(pid)
                if res.get("recorded"):
                    self._enqueue_attendance_toast(pname or pid, res)
        return self.auto_present_enabled

    def get_settings_state(self) -> dict:
        return {
            "camera_index": self.camera_index,
            "mirror": self.camera_mirror,
            "auto_flash": self.auto_flash_enabled,
            "manual_flash": self.manual_flash_enabled,
            "flash_color": self.flash_color,
            "flash_strength": self.flash_strength,
            "auto_brightness": self.auto_brightness_enabled,
            "brightness_level": self.brightness_level,
            "show_nametags": self.show_nametags,
            "show_hud": self.show_hud,
            "show_scoreboard": self.show_scoreboard,
            "auto_present": self.auto_present_enabled,
            "photobooth_auto_save": self.photobooth_auto_save,
            "sound_muted": self._sound_muted,
            "aspect_ratio": self.aspect_ratio,
            "window_width": self.window_width,
            "window_height": self.window_height,
            "luma": round(self._ambient_luma, 1),
            "flash_active": self._flash_active,
            "flash_level": self._flash_level,
            "brightness_boost": round(self._brightness_boost, 2),
        }

    def _get_brightness_lut(self, key: int) -> np.ndarray:
        lut = self._lut_cache.get(key)
        if lut is None:
            boost = key / 50.0
            gamma = 1.0 / (1.0 + boost * 1.20)
            gain = 1.0 + boost * 0.28
            x = np.arange(256, dtype=np.float32) / 255.0
            y = np.clip((x ** gamma) * gain, 0.0, 1.0) * 255.0
            lut = y.astype(np.uint8)
            self._lut_cache[key] = lut
        return lut

    def _update_ambient_lighting(self, raw_frame, is_new_frame: bool) -> None:
        if is_new_frame:
            self._luma_sample_counter += 1
            if self._luma_sample_counter % 6 == 1:
                small = raw_frame[::16, ::16]
                luma = float(
                    small[:, :, 2].mean() * 0.299
                    + small[:, :, 1].mean() * 0.587
                    + small[:, :, 0].mean() * 0.114
                )
                self._ambient_luma = self._ambient_luma * 0.65 + luma * 0.35

                if self.auto_flash_enabled and self.flash_strength > 0:
                    if not self._flash_active and self._ambient_luma < FLASH_ON_LUMA:
                        self._flash_active = True
                    elif self._flash_active and self._ambient_luma > FLASH_OFF_LUMA:
                        self._flash_active = False
                else:
                    self._flash_active = False

        flash_cap = self.flash_strength / 100.0
        if self.manual_flash_enabled and flash_cap > 0.0:
            self._flash_active = True
            flash_target = flash_cap
        elif self.auto_flash_enabled and self._flash_active and flash_cap > 0.0:
            span = max(1.0, FLASH_OFF_LUMA - 25.0)
            auto_ratio = min(1.0, max(0.70, (FLASH_OFF_LUMA - self._ambient_luma) / span))
            flash_target = auto_ratio * flash_cap
        else:
            flash_target = 0.0

        self._flash_level += (flash_target - self._flash_level) * 0.18
        if self._flash_level < 0.01 and flash_target == 0.0:
            self._flash_level = 0.0

        bright_cap = self.brightness_level / 100.0
        if self.auto_brightness_enabled and bright_cap > 0.0:
            target_luma = 120.0 + bright_cap * 55.0
            deficit = max(0.0, (target_luma - self._ambient_luma) / max(1.0, target_luma))
            bright_target = min(1.0, max(0.25 * bright_cap, deficit * (0.65 + 0.75 * bright_cap)))
        else:
            bright_target = 0.0

        self._brightness_boost += (bright_target - self._brightness_boost) * 0.20
        if self._brightness_boost < 0.015 and bright_target == 0.0:
            self._brightness_boost = 0.0

    def _apply_brightness_if_needed(self, frame_id: int, raw_frame):
        lut_key = int(round(self._brightness_boost * 50.0))
        if lut_key <= 0:
            self._cached_display_frame = None
            self._cached_display_lut_key = 0
            return raw_frame

        if (
            frame_id == self._cached_display_frame_id
            and lut_key == self._cached_display_lut_key
            and self._cached_display_frame is not None
        ):
            return self._cached_display_frame

        lut = self._get_brightness_lut(min(50, lut_key))
        bright = cv2.LUT(raw_frame, lut)
        self._cached_display_frame = bright
        self._cached_display_frame_id = frame_id
        self._cached_display_lut_key = lut_key
        return bright

    # ========================================================
    # FRAME PIPELINE (ZERO-COPY FAST PATH)
    # ========================================================

    def process_frame_fast(self):
        """Pipeline utama zero-copy: mengembalikan (frame_id, frame_bgr, nametags)."""
        cam = self.camera
        if cam is None:
            return None, None, []
        with measure_stage("camera_get_frame"):
            frame_id, raw_frame = cam.get_latest()
        if raw_frame is None:
            return None, None, []

        is_new_frame = frame_id != self._last_camera_frame_id
        if is_new_frame:
            self._last_camera_frame_id = frame_id
            self.last_frame_time = time.time()

        self._update_ambient_lighting(raw_frame, is_new_frame)
        frame = self._apply_brightness_if_needed(frame_id, raw_frame)
        display_frame_id = (frame_id << 6) | max(0, self._cached_display_lut_key)

        det = self.detector
        faces = []
        if det is not None:
            with measure_stage("detector_update"):
                if is_new_frame:
                    det.update_frame(frame, frame_id=display_frame_id)
                faces = det.get_faces()

        if is_new_frame and self.registration_session.is_active and faces is not None:
            with self._reg_lock:
                self._latest_reg_frame = frame
                self._latest_reg_faces = faces
            self._reg_event.set()

        with measure_stage("tracker_update"):
            with self._tracker_lock:
                active_tracks = self.tracker.update(faces if faces is not None else [])

        # Jalankan segmentasi seluruh badan hanya saat ada minimal 1 orang terdeteksi
        body_masks = {}
        if active_tracks and self.body_segmenter is not None:
            if is_new_frame:
                self.body_segmenter.update_frame(frame, frame_id=display_frame_id)
            raw_body_mask = self.body_segmenter.get_mask()
            if raw_body_mask is not None:
                body_masks = assign_masks_to_tracks(raw_body_mask, active_tracks, frame.shape)

        with self._tracker_lock:
            living_tracks = [t for t in active_tracks if t.bbox is not None and t.health > 0]
            if self.show_nametags:
                nametags = [
                    {
                        "track_id": track.track_id,
                        "bbox": track.bbox.tolist(),
                        "name": track.display_name,
                        "nim": track.display_nim,
                        "body_mask": body_masks.get(track.track_id),
                    }
                    for track in living_tracks
                ]
            else:
                nametags = [
                    {
                        "track_id": track.track_id,
                        "bbox": track.bbox.tolist(),
                        "name": "",
                        "nim": None,
                        "hidden_label": True,
                        "body_mask": body_masks.get(track.track_id),
                    }
                    for track in living_tracks
                ]

        if (
            active_tracks
            and not self.registration_session.is_active
            and self.matcher.embedding_matrix.shape[0] > 0
        ):
            now = time.time()
            due_tracks = [t for t in active_tracks if self._track_needs_encoding(t, now)]
            if due_tracks:
                with self._rec_lock:
                    self._latest_rec_frame = frame
                    self._latest_rec_faces = due_tracks
                self._rec_event.set()

        display_out = frame
        if self.photobooth_filter and self.photobooth_filter != "none":
            face_boxes = [t["bbox"] for t in nametags if t.get("bbox") is not None]
            display_out = apply_photobooth_filter(frame, self.photobooth_filter, face_boxes)
            self._filter_seq = (self._filter_seq + 1) & 0xFFF
            display_frame_id = (display_frame_id << 12) | self._filter_seq

        out_nametags = nametags
        if self.live_layout_key and self.live_layout_key != "off" and not self._live_layout_suspended:
            tile_src = display_out
            if self.show_nametags and nametags:
                if tile_src is frame:
                    tile_src = frame.copy()
                for tag in nametags:
                    if not tag.get("hidden_label") and tag.get("bbox") is not None:
                        tile_src = self.nametag.draw(
                            tile_src,
                            TrackedFace(tag["bbox"]),
                            tag["name"],
                            tag["nim"],
                        )
            display_out = render_live_framed_camera(
                tile_src,
                self.live_layout_key,
                self.live_frame_theme,
                self.live_border_key,
            )
            out_nametags = map_tags_to_live_frame(
                tile_src.shape,
                nametags,
                self.live_layout_key,
                self.live_frame_theme,
                self.live_border_key,
            )
            self._filter_seq = (self._filter_seq + 1) & 0xFFF
            display_frame_id = (display_frame_id << 12) | self._filter_seq

        tick_frame()
        return display_frame_id, display_out, out_nametags

    def process_frame(self):
        _, frame, nametags = self.process_frame_fast()
        if frame is None:
            return None
        if not nametags:
            return frame.copy()
        out = frame.copy()
        with measure_stage("nametag_render"):
            for tag in nametags:
                out = self.nametag.draw(
                    out,
                    TrackedFace(tag["bbox"]),
                    tag["name"],
                    tag["nim"],
                )
        return out

    def damage_track(self, track_id: int, amount: int):
        """Applies damage to a tracked player. Returns (hp, just_died, label) or None."""
        with self._tracker_lock:
            return self.tracker.apply_damage(track_id, amount)

    def has_living_tracks(self) -> bool:
        with self._tracker_lock:
            return self.tracker.has_living_tracks()

    def get_living_player_names(self) -> List[str]:
        """Returns names of currently living tracked players (for chat @s / name autocomplete)."""
        with self._tracker_lock:
            names = []
            seen = set()
            for t in self.tracker.get_living_tracks():
                lbl = t.display_name if t.display_name != "???" else f"Player{t.track_id}"
                key = lbl.lower()
                if key not in seen:
                    seen.add(key)
                    names.append(lbl)
            return names

    def resolve_target_tracks(self, selector: str = "@s") -> List[tuple[int, str]]:
        """Resolves @s / @a / <player_name> into list of (track_id, display_name)."""
        with self._tracker_lock:
            out = []
            for t in self.tracker.resolve_targets(selector):
                lbl = t.display_name if t.display_name != "???" else f"Player #{t.track_id}"
                out.append((t.track_id, lbl))
            return out

    def heal_target_tracks(self, selector: str = "@s") -> tuple[List[int], List[str]]:
        """Heals targeted tracks and returns (track_ids, display_names)."""
        with self._tracker_lock:
            targets = self.tracker.resolve_targets(selector)
            tids = [t.track_id for t in targets]
            names = self.tracker.heal_tracks(tids) if tids else []
            return tids, names

    def respawn_dead_tracks(self) -> List[str]:
        with self._tracker_lock:
            return self.tracker.respawn_all()

    def heal_all_tracks(self) -> None:
        with self._tracker_lock:
            self.tracker.heal_all()

    def kill_first_track(self):
        """Triggers 0 HP death on the first active FIFO track."""
        with self._tracker_lock:
            tracks = self.tracker.get_living_tracks()
            if not tracks:
                return None
            return self.tracker.apply_damage(tracks[0].track_id, tracks[0].max_health)

    def get_primary_player_name(self) -> str:
        with self._tracker_lock:
            tracks = self.tracker.get_living_tracks()
            for t in tracks:
                if t.display_name and t.display_name != "???":
                    return t.display_name
        return "Player"

    def get_detected_count(self) -> int:
        with self._tracker_lock:
            return len(self.tracker.get_living_tracks())

    def get_recognition_snapshot(self) -> dict:
        now = time.monotonic()
        with self._tracker_lock:
            tracks = self.tracker.get_living_tracks()  # Only living players show hearts/nametags
            known = sum(1 for t in tracks if t.verifier.state == VerificationState.VERIFIED)
            unknown = sum(1 for t in tracks if t.verifier.state == VerificationState.UNKNOWN)
            pending = sum(1 for t in tracks if t.verifier.state == VerificationState.PENDING)
            health_bars = [
                {
                    "track_id": t.track_id,
                    "name": t.display_name,
                    "health": t.health,
                    "max_health": t.max_health,
                    "recently_hurt": (now - t.last_damage_time) < 0.35 if t.last_damage_time > 0.0 else False,
                }
                for t in tracks
            ]
            return {
                "track_count": len(tracks),
                "people_count": len(tracks),
                "known_count": known,
                "unknown_count": unknown,
                "pending_count": pending,
                "health_bars": health_bars,
                "tracks": [
                    {
                        "track_id": t.track_id,
                        "name": t.name,
                        "nim": t.nim,
                        "health": t.health,
                        "is_identified": t.is_identified,
                        "state": t.verifier.state.name,
                        "bbox": t.bbox.tolist() if t.bbox is not None else None,
                    }
                    for t in tracks
                ],
            }

    def is_alive(self):
        # Tetap hidup selama controller aktif agar auto-reconnect kamera bisa bekerja
        return bool(self.started)
