import math
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List
import numpy as np
from PySide6.QtCore import Qt, QRect, QPoint, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap, QColor
from PySide6.QtWidgets import QWidget

from ui.mc_assets import MCAssets, get_mc_font, get_mc_font_metrics, draw_mc_text
from utils.sound_manager import SoundManager


HURT_FLASH_DURATION_SEC = 0.45
HEAL_GLOW_DURATION_SEC = 0.95
HEAL_HEART_DURATION_SEC = 1.15
DEATH_POOF_DURATION_SEC = 0.90
CAMERA_SHAKE_DURATION_SEC = 0.34
DAMAGE_POPUP_DURATION_SEC = 0.90
SPARK_DURATION_SEC = 0.55
NAMETAG_DROP_DURATION_SEC = 0.85


@dataclass
class _DamagePopup:
    x: float
    y: float
    vx: float
    vy: float
    amount: int
    is_crit: bool
    font_pt: int
    created_at: float


@dataclass
class _HitSpark:
    x: float
    y: float
    vx: float
    vy: float
    tex_key: str  # Official vanilla Minecraft texture: "particle_crit" or "particle_damage"
    size: int
    created_at: float


@dataclass
class _DeathPoof:
    x: float
    y: float
    vx: float
    vy: float
    size: int
    created_at: float
    duration: float


@dataclass
class _HealHeart:
    x: float
    y: float
    vx: float
    vy: float
    phase: float
    size: int
    created_at: float


@dataclass
class _DroppedNametag:
    x: float
    y: float
    w: int
    h: int
    vx: float
    vy: float
    rot_vel: float
    name: str
    nim: str
    title_pt: int
    sub_pt: int
    pad_y: int
    name_h: int
    gap: int
    created_at: float


class VideoView(QWidget):
    """Video display + native Qt nametags + screen flash + real full-body pixel hurt FX."""

    player_damaged = Signal(int, int)  # (track_id, damage_amount)

    def __init__(self, background_path, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        self._image = None
        self._frame_ref = None
        self._last_frame_id = -1
        self._frame_size = (0, 0)
        self._nametags = []

        self._bg = None
        self._bg_scaled = None
        self._flash_level = 0.0
        self._flash_color = QColor(255, 255, 255)
        self._flash_override_level = 0.0
        self._flash_override_color = QColor(255, 255, 255)
        self._aspect_ratio = "native"
        self._preserve_frame_aspect = False
        self._frame_top_pad = 0
        self._frame_bottom_pad = 0
        self._cached_video_rect = QRect()
        self._cached_src_rect = QRect()
        self._rect_dirty = True

        # Minecraft hurt-flash, heal green glow + hearts, vanilla smoke poof, camera hurt tilt/shake & damage numbers
        self._hurt_flashes: Dict[int, float] = {}  # track_id -> hit timestamp
        self._heal_flashes: Dict[int, float] = {}  # track_id -> heal timestamp
        self._heal_hearts: List[_HealHeart] = []
        self._death_poofs: List[_DeathPoof] = []
        self._dropped_nametags: List[_DroppedNametag] = []
        self._last_nametag_specs: Dict[int, dict] = {}
        self._last_track_rects: Dict[int, QRect] = {}
        self._camera_hurt_ts: float = 0.0
        self._camera_hurt_dir: float = 1.0
        self._damage_popups: List[_DamagePopup] = []
        self._hit_sparks: List[_HitSpark] = []
        self._fx_timer = QTimer(self)
        self._fx_timer.setInterval(16)
        self._fx_timer.timeout.connect(self._on_fx_tick)

        path = Path(background_path)
        if path.exists():
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                self._bg = pixmap

    # ========================================================
    # FRAME & NAMETAGS
    # ========================================================

    def set_frame(self, frame, frame_id=None, nametags=None, flash_level=None, flash_color=None):
        changed = False
        if frame is not None and (frame_id is None or frame_id != self._last_frame_id):
            if not frame.flags["C_CONTIGUOUS"]:
                frame = np.ascontiguousarray(frame)
            height, width = frame.shape[:2]
            if (width, height) != self._frame_size:
                self._frame_size = (width, height)
                self._rect_dirty = True

            self._frame_ref = frame
            self._image = QImage(
                frame.data,
                width,
                height,
                frame.strides[0],
                QImage.Format.Format_BGR888,
            )
            self._last_frame_id = frame_id if frame_id is not None else -1
            changed = True

        if nametags is not None:
            if nametags or self._nametags:
                self._nametags = nametags
                changed = True

        if flash_level is not None:
            clamped = max(0.0, min(1.0, float(flash_level)))
            if abs(clamped - self._flash_level) > 0.008:
                self._flash_level = clamped
                changed = True

        if flash_color is not None:
            col = QColor(flash_color) if not isinstance(flash_color, QColor) else flash_color
            if col.isValid() and col != self._flash_color:
                self._flash_color = col
                if self._flash_level > 0.01:
                    changed = True

        if changed:
            self.update()

    # ========================================================
    # REAL FULL-BODY PIXEL-MASK HIT DETECTION
    # ========================================================

    def set_aspect_ratio(self, ratio: str):
        clean = str(ratio or "native")
        if clean != self._aspect_ratio:
            self._aspect_ratio = clean
            self._rect_dirty = True
            self.update()

    def set_preserve_frame_aspect(self, enabled: bool, top_pad: int = 0, bottom_pad: int = 0):
        val = bool(enabled)
        tp = max(0, int(top_pad)) if val else 0
        bp = max(0, int(bottom_pad)) if val else 0
        if val != self._preserve_frame_aspect or tp != self._frame_top_pad or bp != self._frame_bottom_pad:
            self._preserve_frame_aspect = val
            self._frame_top_pad = tp
            self._frame_bottom_pad = bp
            self._rect_dirty = True
            self.update()

    def set_flash_override(self, level: float, color: QColor | str = "#FFFFFF"):
        """Overrides screen flash level & color (used by Photobooth multi-color studio flash)."""
        lvl = max(0.0, min(1.0, float(level)))
        col = QColor(color) if not isinstance(color, QColor) else color
        if abs(lvl - self._flash_override_level) > 0.005 or col != self._flash_override_color:
            self._flash_override_level = lvl
            self._flash_override_color = col
            self.update()

    def has_hit_target_at(self, pos: QPoint) -> bool:
        """Returns True if cursor is hovering over a live detected player's body/head."""
        vrect = self.video_rect()
        if vrect.isEmpty() or not self._nametags or not vrect.contains(pos):
            return False
        srect = self._cached_src_rect
        fw, fh = self._frame_size
        if srect.isEmpty() or fw <= 0 or fh <= 0:
            return False
        fx = srect.x() + ((pos.x() - vrect.x()) / max(1.0, float(vrect.width()))) * srect.width()
        fy = srect.y() + ((pos.y() - vrect.y()) / max(1.0, float(vrect.height()))) * srect.height()
        rel_x = fx / float(fw)
        rel_y = fy / float(fh)
        for tag in self._nametags:
            mask = tag.get("body_mask")
            if mask is not None and mask.ndim == 2:
                mh, mw = mask.shape
                mx = max(0, min(mw - 1, int(rel_x * mw)))
                my = max(0, min(mh - 1, int(rel_y * mh)))
                if mask[my, mx] > 127:
                    return True
            else:
                in_head, _ = self._is_point_in_face(pos, tag, vrect)
                if in_head:
                    return True
        return False

    def _frame_to_widget_point(self, fx: float, fy: float, vrect: QRect) -> tuple[float, float]:
        srect = self._cached_src_rect
        if srect.isEmpty():
            return float(vrect.x()), float(vrect.y())
        wx = vrect.x() + ((fx - srect.x()) / max(1.0, float(srect.width()))) * vrect.width()
        wy = vrect.y() + ((fy - srect.y()) / max(1.0, float(srect.height()))) * vrect.height()
        return wx, wy

    def _widget_to_frame_point(self, pos: QPoint, vrect: QRect) -> tuple[float, float]:
        srect = self._cached_src_rect
        if srect.isEmpty():
            return 0.0, 0.0
        fx = srect.x() + ((pos.x() - vrect.x()) / max(1.0, float(vrect.width()))) * srect.width()
        fy = srect.y() + ((pos.y() - vrect.y()) / max(1.0, float(vrect.height()))) * srect.height()
        return fx, fy

    def _is_point_in_face(self, pos: QPoint, tag: dict, vrect: QRect) -> tuple[bool, float]:
        """Checks if widget point is inside the detected face/head region and returns face width."""
        frame_w, frame_h = self._frame_size
        bbox = tag.get("bbox")
        if frame_w <= 0 or frame_h <= 0 or bbox is None or vrect.isEmpty():
            return False, 40.0

        x1, y1 = self._frame_to_widget_point(bbox[0], bbox[1], vrect)
        x2, y2 = self._frame_to_widget_point(bbox[2], bbox[3], vrect)
        fw = max(24.0, x2 - x1)
        fh = max(24.0, y2 - y1)

        in_head = (
            (x1 - fw * 0.12) <= pos.x() <= (x2 + fw * 0.12)
            and (y1 - fh * 0.24) <= pos.y() <= (y2 + fh * 0.06)
        )
        return in_head, fw

    def mousePressEvent(self, event):
        """Allows attacking players directly even when HUD is hidden (F1 / HUD OFF)."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.trigger_damage_at(event.position().toPoint())
            return
        super().mousePressEvent(event)

    def trigger_damage_at(self, pos: QPoint) -> bool:
        """Hits a player ONLY if the click lands on their real segmented body/head pixels."""
        vrect = self.video_rect()
        frame_w, frame_h = self._frame_size
        if vrect.isEmpty() or not self._nametags or not vrect.contains(pos) or frame_w <= 0 or frame_h <= 0:
            return False

        fx, fy = self._widget_to_frame_point(pos, vrect)
        rel_x = fx / float(frame_w)
        rel_y = fy / float(frame_h)
        now = time.monotonic()

        for idx, tag in enumerate(self._nametags):
            mask = tag.get("body_mask")
            in_head, fw = self._is_point_in_face(pos, tag, vrect)

            if mask is not None and mask.ndim == 2:
                mh, mw = mask.shape
                mx = max(0, min(mw - 1, int(rel_x * mw)))
                my = max(0, min(mh - 1, int(rel_y * mh)))
                hit_body_pixel = bool(mask[my, mx] > 127)
                if not hit_body_pixel:
                    continue
                is_crit = in_head
            else:
                # While segmentation model is still warming up on first frame, allow detected face bbox only
                if not in_head:
                    continue
                is_crit = True

            tid = int(tag.get("track_id", idx))
            self._hurt_flashes[tid] = now
            self._camera_hurt_ts = now
            # Tilt camera away from clicked side (or alternate) just like Minecraft GameRenderer.bobHurt
            self._camera_hurt_dir = -1.0 if rel_x >= 0.5 else 1.0

            # Realistic low Minecraft punch damage: Body 1-2 HP (0.5-1 heart), Head 2-3 HP (1-1.5 heart)
            dmg = random.randint(2, 3) if is_crit else random.randint(1, 2)

            base_pt = max(10, min(16, int(fw * 0.12)))
            font_pt = min(18, base_pt + 2) if is_crit else base_pt

            spawn_x = max(vrect.left() + 26.0, min(float(pos.x()), vrect.right() - 26.0))
            spawn_y = max(vrect.top() + 28.0, min(float(pos.y() - 8), vrect.bottom() - 20.0))

            self._damage_popups.append(
                _DamagePopup(
                    x=spawn_x,
                    y=spawn_y,
                    vx=random.uniform(-26.0, 26.0),
                    vy=random.uniform(-102.0, -76.0),
                    amount=dmg,
                    is_crit=is_crit,
                    font_pt=font_pt,
                    created_at=now,
                )
            )

            spark_count = 7 if is_crit else 5
            tex_key = "particle_crit" if is_crit else "particle_damage"
            for _ in range(spark_count):
                angle = random.uniform(0.0, math.tau)
                speed = random.uniform(45.0, 125.0)
                self._hit_sparks.append(
                    _HitSpark(
                        x=spawn_x + random.uniform(-10.0, 10.0),
                        y=float(pos.y()) + random.uniform(-10.0, 10.0),
                        vx=math.cos(angle) * speed,
                        vy=math.sin(angle) * speed - 35.0,
                        tex_key=tex_key,
                        size=random.choice((14, 16, 18)),
                        created_at=now,
                    )
                )

            try:
                SoundManager.get().play_hurt()
            except Exception:
                pass

            self.player_damaged.emit(tid, dmg)

            if not self._fx_timer.isActive():
                self._fx_timer.start()
            self.update()
            return True

        return False

    def _track_widget_rect(self, track_id: int) -> QRect:
        """Returns widget-space bbox for a track (live or cached last known rect)."""
        vrect = self.video_rect()
        if vrect.isEmpty():
            vrect = self.rect()
        for idx, tag in enumerate(self._nametags):
            if int(tag.get("track_id", idx)) == track_id:
                bbox = tag.get("bbox")
                if bbox is not None and self._frame_size[0] > 0:
                    x1, y1 = self._frame_to_widget_point(bbox[0], bbox[1], vrect)
                    x2, y2 = self._frame_to_widget_point(bbox[2], bbox[3], vrect)
                    r = QRect(int(x1), int(y1), max(32, int(x2 - x1)), max(32, int(y2 - y1)))
                    self._last_track_rects[track_id] = r
                    return r
        cached = self._last_track_rects.get(track_id)
        if cached and not cached.isEmpty():
            return cached
        cx, cy = vrect.center().x(), vrect.center().y()
        return QRect(cx - 55, cy - 65, 110, 130)

    def trigger_dot_hit(self, track_id: int, amount: int) -> None:
        """Plays full vanilla Minecraft hit feedback for per-second /kill damage ticks."""
        vrect = self.video_rect()
        if vrect.isEmpty():
            vrect = self.rect()
        now = time.monotonic()
        trect = self._track_widget_rect(track_id)
        cx = float(trect.center().x())
        cy = float(trect.center().y())

        self._hurt_flashes[track_id] = now
        self._camera_hurt_ts = now
        self._camera_hurt_dir = -1.0 if random.random() < 0.5 else 1.0

        self._damage_popups.append(
            _DamagePopup(
                x=cx + random.uniform(-16.0, 16.0),
                y=max(vrect.top() + 26.0, cy - 12.0),
                vx=random.uniform(-22.0, 22.0),
                vy=random.uniform(-92.0, -70.0),
                amount=max(1, int(amount)),
                is_crit=False,
                font_pt=14,
                created_at=now,
            )
        )

        for _ in range(5):
            angle = random.uniform(0.0, math.tau)
            speed = random.uniform(40.0, 105.0)
            self._hit_sparks.append(
                _HitSpark(
                    x=cx + random.uniform(-22.0, 22.0),
                    y=cy + random.uniform(-18.0, 32.0),
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed - 25.0,
                    tex_key="particle_damage",
                    size=random.choice((14, 16, 18)),
                    created_at=now,
                )
            )

        try:
            SoundManager.get().play_hurt()
        except Exception:
            pass

        if not self._fx_timer.isActive():
            self._fx_timer.start()
        self.update()

    def trigger_death_poof(self, track_id: int) -> None:
        """Spawns official vanilla Minecraft death smoke poof cloud (generic_0..7.png) when a player dies."""
        now = time.monotonic()
        trect = self._track_widget_rect(track_id)
        cx = float(trect.center().x())
        cy = float(trect.center().y())
        span_x = max(54.0, trect.width() * 0.95)
        span_y = max(72.0, trect.height() * 1.35)

        for _ in range(18):
            self._death_poofs.append(
                _DeathPoof(
                    x=cx + random.uniform(-span_x * 0.65, span_x * 0.65),
                    y=cy + random.uniform(-span_y * 0.35, span_y * 0.75),
                    vx=random.uniform(-28.0, 28.0),
                    vy=random.uniform(-48.0, -14.0),
                    size=random.choice((26, 32, 38, 44)),
                    created_at=now + random.uniform(0.0, 0.08),
                    duration=random.uniform(0.68, DEATH_POOF_DURATION_SEC),
                )
            )

        if not self._fx_timer.isActive():
            self._fx_timer.start()
        self.update()

    def trigger_heal_effect(self, track_ids=None) -> None:
        """Triggers low-opacity green full-body glow and vanilla Minecraft hearts on healed players."""
        vrect = self.video_rect()
        if vrect.isEmpty():
            vrect = self.rect()
        now = time.monotonic()
        id_filter = set(track_ids) if track_ids is not None else None

        matched_any = False
        if self._nametags:
            for idx, tag in enumerate(self._nametags):
                tid = int(tag.get("track_id", idx))
                if id_filter is not None and tid not in id_filter:
                    continue
                matched_any = True
                self._heal_flashes[tid] = now
                bbox = tag.get("bbox")
                if bbox is not None and self._frame_size[0] > 0:
                    x1, y1 = self._frame_to_widget_point(bbox[0], bbox[1], vrect)
                    x2, y2 = self._frame_to_widget_point(bbox[2], bbox[3], vrect)
                    cx = (x1 + x2) * 0.5
                    cy = (y1 + y2) * 0.5
                    span_x = max(48.0, (x2 - x1) * 1.15)
                    span_y = max(56.0, (y2 - y1) * 1.10)
                else:
                    cx, cy = vrect.center().x(), vrect.center().y()
                    span_x, span_y = 70.0, 80.0

                for _ in range(9):
                    hx = max(vrect.left() + 14.0, min(vrect.right() - 14.0, cx + random.uniform(-span_x, span_x)))
                    hy = max(vrect.top() + 18.0, min(vrect.bottom() - 18.0, cy + random.uniform(-span_y * 0.65, span_y * 0.85)))
                    self._heal_hearts.append(
                        _HealHeart(
                            x=hx,
                            y=hy,
                            vx=random.uniform(-14.0, 14.0),
                            vy=random.uniform(-62.0, -34.0),
                            phase=random.uniform(0.0, math.tau),
                            size=random.choice((16, 18, 20)),
                            created_at=now + random.uniform(0.0, 0.14),
                        )
                    )
        if not matched_any:
            cx, cy = float(vrect.center().x()), float(vrect.center().y())
            for _ in range(7):
                self._heal_hearts.append(
                    _HealHeart(
                        x=cx + random.uniform(-65.0, 65.0),
                        y=cy + random.uniform(-45.0, 45.0),
                        vx=random.uniform(-12.0, 12.0),
                        vy=random.uniform(-58.0, -34.0),
                        phase=random.uniform(0.0, math.tau),
                        size=random.choice((16, 18, 20)),
                        created_at=now + random.uniform(0.0, 0.12),
                    )
                )

        if not self._fx_timer.isActive():
            self._fx_timer.start()
        self.update()

    def _on_fx_tick(self):
        now = time.monotonic()
        self._hurt_flashes = {
            tid: ts for tid, ts in self._hurt_flashes.items()
            if (now - ts) < HURT_FLASH_DURATION_SEC
        }
        self._heal_flashes = {
            tid: ts for tid, ts in self._heal_flashes.items()
            if (now - ts) < HEAL_GLOW_DURATION_SEC
        }
        self._heal_hearts = [
            h for h in self._heal_hearts
            if (now - h.created_at) < HEAL_HEART_DURATION_SEC
        ]
        self._death_poofs = [
            p for p in self._death_poofs
            if (now - p.created_at) < p.duration
        ]
        self._damage_popups = [
            p for p in self._damage_popups
            if (now - p.created_at) < DAMAGE_POPUP_DURATION_SEC
        ]
        self._hit_sparks = [
            s for s in self._hit_sparks
            if (now - s.created_at) < SPARK_DURATION_SEC
        ]
        self._dropped_nametags = [
            d for d in self._dropped_nametags
            if (now - d.created_at) < NAMETAG_DROP_DURATION_SEC
        ]
        shake_active = (now - self._camera_hurt_ts) < CAMERA_SHAKE_DURATION_SEC if self._camera_hurt_ts > 0.0 else False
        if not shake_active:
            self._camera_hurt_ts = 0.0
        if (
            not self._hurt_flashes
            and not self._heal_flashes
            and not self._heal_hearts
            and not self._death_poofs
            and not self._damage_popups
            and not self._hit_sparks
            and not self._dropped_nametags
            and not shake_active
        ):
            self._fx_timer.stop()
        self.update()

    def trigger_nametag_drop(self) -> bool:
        """Spawns Minecraft dropped-item falling animation for all currently visible nametags."""
        vrect = self.video_rect()
        if vrect.isEmpty() or not self._nametags:
            return False

        now = time.monotonic()
        spawned = False
        for idx, tag in enumerate(self._nametags):
            if tag.get("hidden_label"):
                continue
            tid = int(tag.get("track_id", idx))
            spec = self._last_nametag_specs.get(tid)
            if spec is None:
                bbox = tag.get("bbox")
                if bbox is None:
                    continue
                x1, y1 = self._frame_to_widget_point(bbox[0], bbox[1], vrect)
                x2, y2 = self._frame_to_widget_point(bbox[2], bbox[3], vrect)
                face_w = max(24.0, x2 - x1)
                face_h = max(24.0, y2 - y1)
                name = tag.get("name") or "???"
                nim = tag.get("nim") or ""
                title_pt = max(9, min(int(face_w * 0.14), 20))
                sub_pt = max(7, int(title_pt * 0.65))
                title_fm = get_mc_font_metrics(title_pt, bold=True)
                name_w = title_fm.horizontalAdvance(name)
                name_h = title_fm.height()
                pad_x = max(8, int(title_pt * 0.75))
                pad_y = max(4, int(title_pt * 0.35))
                if nim:
                    sub_fm = get_mc_font_metrics(sub_pt, bold=False)
                    gap = max(2, int(title_pt * 0.15))
                    tag_w = max(name_w, sub_fm.horizontalAdvance(nim)) + pad_x * 2
                    tag_h = name_h + gap + sub_fm.height() + pad_y * 2
                else:
                    gap = 0
                    tag_w = max(name_w + pad_x * 2, 54)
                    tag_h = name_h + pad_y * 2
                cx = int((x1 + x2) * 0.5)
                tag_bottom = int(y1 - max(6, face_h * 0.12))
                tag_top = max(vrect.top() + 2, tag_bottom - tag_h)
                tag_left = max(vrect.left() + 2, min(cx - tag_w // 2, vrect.right() - tag_w - 2))
                spec = {
                    "cx": tag_left + tag_w * 0.5,
                    "cy": tag_top + tag_h * 0.5,
                    "w": tag_w,
                    "h": tag_h,
                    "name": name,
                    "nim": nim,
                    "title_pt": title_pt,
                    "sub_pt": sub_pt,
                    "pad_y": pad_y,
                    "name_h": name_h,
                    "gap": gap,
                }

            direction = random.choice((-1.0, 1.0))
            self._dropped_nametags.append(
                _DroppedNametag(
                    x=float(spec["cx"]),
                    y=float(spec["cy"]),
                    w=int(spec["w"]),
                    h=int(spec["h"]),
                    vx=direction * random.uniform(38.0, 74.0),
                    vy=random.uniform(-165.0, -125.0),
                    rot_vel=direction * random.uniform(18.0, 34.0),
                    name=str(spec["name"]),
                    nim=str(spec["nim"]),
                    title_pt=int(spec["title_pt"]),
                    sub_pt=int(spec["sub_pt"]),
                    pad_y=int(spec["pad_y"]),
                    name_h=int(spec["name_h"]),
                    gap=int(spec["gap"]),
                    created_at=now,
                )
            )
            spawned = True

        if spawned:
            if not self._fx_timer.isActive():
                self._fx_timer.start()
            self.update()
        return spawned

    # ========================================================
    # GEOMETRY
    # ========================================================

    def _target_ratio_value(self, frame_w: int, frame_h: int) -> float | None:
        table = {
            "9:16": 9.0 / 16.0,
            "16:9": 16.0 / 9.0,
            "4:3": 4.0 / 3.0,
            "3:4": 3.0 / 4.0,
            "1:1": 1.0,
            "4:5": 4.0 / 5.0,
            "2:3": 2.0 / 3.0,
        }
        if self._aspect_ratio == "free":
            return self.width() / max(1.0, float(self.height()))
        return table.get(self._aspect_ratio, None)

    def video_rect(self):
        if self._image is None:
            return QRect()

        if not self._rect_dirty:
            return self._cached_video_rect

        frame_w = self._image.width()
        frame_h = self._image.height()
        if frame_w <= 0 or frame_h <= 0:
            return QRect()

        if self._preserve_frame_aspect:
            self._cached_src_rect = QRect(0, 0, frame_w, frame_h)
            avail_w = max(80, self.width() - 16)
            avail_h = max(80, self.height() - self._frame_top_pad - self._frame_bottom_pad)
            scale = min(avail_w / float(frame_w), avail_h / float(frame_h))
            new_w = max(1, int(round(frame_w * scale)))
            new_h = max(1, int(round(frame_h * scale)))
            self._cached_video_rect = QRect(
                (self.width() - new_w) // 2,
                self._frame_top_pad + max(0, (avail_h - new_h) // 2),
                new_w,
                new_h,
            )
            self._rect_dirty = False
            return self._cached_video_rect

        target_ar = self._target_ratio_value(frame_w, frame_h)
        if target_ar is None:
            # Native camera aspect ratio
            src_x, src_y, src_w, src_h = 0, 0, frame_w, frame_h
        else:
            frame_ar = frame_w / float(frame_h)
            if frame_ar > target_ar:
                src_h = frame_h
                src_w = max(1, int(round(frame_h * target_ar)))
                src_x = (frame_w - src_w) // 2
                src_y = 0
            else:
                src_w = frame_w
                src_h = max(1, int(round(frame_w / target_ar)))
                src_x = 0
                src_y = (frame_h - src_h) // 2

        self._cached_src_rect = QRect(src_x, src_y, src_w, src_h)

        if self._aspect_ratio == "free":
            self._cached_video_rect = QRect(0, 0, self.width(), self.height())
        else:
            # Fit cleanly inside window preserving chosen aspect ratio
            scale = min(self.width() / float(src_w), self.height() / float(src_h))
            if self._aspect_ratio == "native":
                scale = min(scale, 1.0)
            new_w = max(1, int(round(src_w * scale)))
            new_h = max(1, int(round(src_h * scale)))
            self._cached_video_rect = QRect(
                (self.width() - new_w) // 2,
                (self.height() - new_h) // 2,
                new_w,
                new_h,
            )

        self._rect_dirty = False
        return self._cached_video_rect

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rect_dirty = True
        self._rebuild_background()

    def _rebuild_background(self):
        if self._bg is None:
            self._bg_scaled = None
            return

        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return

        scaled = self._bg.scaled(
            w,
            h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.FastTransformation,
        )
        x = max(0, (scaled.width() - w) // 2)
        y = max(0, (scaled.height() - h) // 2)
        self._bg_scaled = scaled.copy(x, y, w, h)

    # ========================================================
    # PAINT
    # ========================================================

    def paintEvent(self, event):
        painter = QPainter(self)
        rect = self.video_rect()
        srect = self._cached_src_rect
        if self._flash_override_level > 0.01:
            flash = self._flash_override_level
            fcol = self._flash_override_color
        else:
            flash = self._flash_level
            fcol = self._flash_color

        if rect != self.rect():
            if flash >= 0.98:
                painter.fillRect(self.rect(), fcol)
            else:
                if self._bg_scaled is not None:
                    painter.drawPixmap(0, 0, self._bg_scaled)
                else:
                    painter.fillRect(self.rect(), Qt.GlobalColor.black)
                if flash > 0.01:
                    painter.fillRect(self.rect(), QColor(fcol.red(), fcol.green(), fcol.blue(), int(flash * 255)))

        if not rect.isEmpty() and self._image is not None:
            # Minecraft camera hurt-tilt & micro-shake when taking damage
            painter.save()
            painter.setClipRect(rect)
            if self._camera_hurt_ts > 0.0:
                dt_shake = time.monotonic() - self._camera_hurt_ts
                if 0.0 <= dt_shake < CAMERA_SHAKE_DURATION_SEC:
                    phase = dt_shake / CAMERA_SHAKE_DURATION_SEC
                    env = math.sin(phase * math.pi)
                    tilt_deg = 5.5 * env * self._camera_hurt_dir
                    jitter_x = math.sin(phase * math.pi * 3.0) * 4.5 * (1.0 - phase) * self._camera_hurt_dir
                    jitter_y = -3.5 * env
                    cx = rect.x() + rect.width() * 0.5
                    cy = rect.y() + rect.height() * 0.5
                    painter.translate(cx + jitter_x, cy + jitter_y)
                    painter.rotate(tilt_deg)
                    painter.scale(1.08, 1.08)
                    painter.translate(-cx, -cy)

            if not srect.isEmpty():
                painter.drawImage(rect, self._image, srect)
            else:
                painter.drawImage(rect, self._image)

            # Real pixel-mask red Minecraft hurt flash & low-opacity green heal glow on full body
            if self._hurt_flashes and self._nametags:
                self._draw_hurt_flashes(painter, rect)
            if self._heal_flashes and self._nametags:
                self._draw_heal_flashes(painter, rect)
            painter.restore()

            if flash > 0.05:
                margin_space = (self.width() - rect.width()) + (self.height() - rect.height())
                if margin_space < 80 or self._flash_override_level > 0.05:
                    border = max(18, int(min(self.width(), self.height()) * 0.06))
                    fill_color = QColor(fcol.red(), fcol.green(), fcol.blue(), int(flash * 235))
                    w, h = self.width(), self.height()
                    painter.fillRect(QRect(0, 0, w, border), fill_color)
                    painter.fillRect(QRect(0, h - border, w, border), fill_color)
                    painter.fillRect(QRect(0, border, border, h - border * 2), fill_color)
                    painter.fillRect(QRect(w - border, border, border, h - border * 2), fill_color)

            if self._nametags:
                self._draw_nametags(painter, rect)

            if self._dropped_nametags:
                self._draw_dropped_nametags(painter)

            if self._hit_sparks or self._damage_popups:
                self._draw_damage_fx(painter)

            if self._death_poofs:
                self._draw_death_poofs(painter)

            if self._heal_hearts:
                self._draw_heal_hearts(painter)

        painter.end()

    def _draw_hurt_flashes(self, painter: QPainter, vrect: QRect):
        now = time.monotonic()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        for idx, tag in enumerate(self._nametags):
            tid = int(tag.get("track_id", idx))
            hit_ts = self._hurt_flashes.get(tid)
            if hit_ts is None:
                continue
            elapsed = now - hit_ts
            if elapsed >= HURT_FLASH_DURATION_SEC:
                continue

            if elapsed < 0.14:
                strength = 1.0
            else:
                rem = 1.0 - (elapsed - 0.14) / (HURT_FLASH_DURATION_SEC - 0.14)
                strength = max(0.0, rem * rem)

            alpha = int(155 * strength)
            if alpha <= 2:
                continue

            mask = tag.get("body_mask")
            srect = self._cached_src_rect
            frame_w, frame_h = self._frame_size
            if mask is not None and mask.ndim == 2 and frame_w > 0 and frame_h > 0:
                mh, mw = mask.shape
                rgba = np.zeros((mh, mw, 4), dtype=np.uint8)
                fg = mask > 127
                rgba[fg, 0] = 255
                rgba[fg, 1] = 24
                rgba[fg, 2] = 24
                rgba[fg, 3] = alpha
                hurt_img = QImage(
                    rgba.data,
                    mw,
                    mh,
                    mw * 4,
                    QImage.Format.Format_RGBA8888,
                )
                if not srect.isEmpty():
                    m_src = QRect(
                        int(round(srect.x() * mw / frame_w)),
                        int(round(srect.y() * mh / frame_h)),
                        max(1, int(round(srect.width() * mw / frame_w))),
                        max(1, int(round(srect.height() * mh / frame_h))),
                    )
                    painter.drawImage(vrect, hurt_img, m_src)
                else:
                    painter.drawImage(vrect, hurt_img)
            else:
                bbox = tag.get("bbox")
                if bbox is not None and frame_w > 0 and frame_h > 0:
                    x1, y1 = self._frame_to_widget_point(bbox[0], bbox[1], vrect)
                    x2, y2 = self._frame_to_widget_point(bbox[2], bbox[3], vrect)
                    r = QRect(int(x1), int(y1), int(x2 - x1), int(y2 - y1)).intersected(vrect)
                    painter.fillRect(r, QColor(255, 24, 24, alpha))

        painter.restore()

    def _draw_heal_flashes(self, painter: QPainter, vrect: QRect):
        """Renders low-opacity emerald green glow over the full segmented body when healed."""
        now = time.monotonic()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        for idx, tag in enumerate(self._nametags):
            tid = int(tag.get("track_id", idx))
            heal_ts = self._heal_flashes.get(tid)
            if heal_ts is None:
                continue
            elapsed = now - heal_ts
            if elapsed >= HEAL_GLOW_DURATION_SEC:
                continue

            phase = elapsed / HEAL_GLOW_DURATION_SEC
            # Smooth fade-in then soft fade-out, capped at low ~28% opacity (alpha <= 74)
            strength = math.sin(min(1.0, phase) * math.pi)
            alpha = int(74 * strength)
            if alpha <= 2:
                continue

            mask = tag.get("body_mask")
            srect = self._cached_src_rect
            frame_w, frame_h = self._frame_size
            if mask is not None and mask.ndim == 2 and frame_w > 0 and frame_h > 0:
                mh, mw = mask.shape
                rgba = np.zeros((mh, mw, 4), dtype=np.uint8)
                fg = mask > 127
                rgba[fg, 0] = 72
                rgba[fg, 1] = 255
                rgba[fg, 2] = 118
                rgba[fg, 3] = alpha
                heal_img = QImage(
                    rgba.data,
                    mw,
                    mh,
                    mw * 4,
                    QImage.Format.Format_RGBA8888,
                )
                if not srect.isEmpty():
                    m_src = QRect(
                        int(round(srect.x() * mw / frame_w)),
                        int(round(srect.y() * mh / frame_h)),
                        max(1, int(round(srect.width() * mw / frame_w))),
                        max(1, int(round(srect.height() * mh / frame_h))),
                    )
                    painter.drawImage(vrect, heal_img, m_src)
                else:
                    painter.drawImage(vrect, heal_img)
            else:
                bbox = tag.get("bbox")
                if bbox is not None and frame_w > 0 and frame_h > 0:
                    x1, y1 = self._frame_to_widget_point(bbox[0], bbox[1], vrect)
                    x2, y2 = self._frame_to_widget_point(bbox[2], bbox[3], vrect)
                    r = QRect(int(x1), int(y1), int(x2 - x1), int(y2 - y1)).intersected(vrect)
                    painter.fillRect(r, QColor(72, 255, 118, alpha))

        painter.restore()

    def _draw_death_poofs(self, painter: QPainter):
        """Renders official vanilla Minecraft generic_0..7.png mob-death smoke poof clouds."""
        now = time.monotonic()
        tex = MCAssets.get().textures
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        for p in self._death_poofs:
            dt = now - p.created_at
            if dt < 0.0 or dt >= p.duration:
                continue
            prog = dt / p.duration
            # Vanilla Minecraft POOF animates generic_7 -> generic_0 (large billow shrinking into wisps)
            frame_idx = max(0, min(7, 7 - int(prog * 8.0)))
            pm = tex.get(f"particle_poof_{frame_idx}")
            if pm is None or pm.isNull():
                continue
            px = int(p.x + p.vx * dt)
            py = int(p.y + p.vy * dt)
            sz = p.size
            painter.setOpacity(max(0.0, 1.0 - prog * 0.45))
            painter.drawPixmap(QRect(px - sz // 2, py - sz // 2, sz, sz), pm)

        painter.setOpacity(1.0)
        painter.restore()

    def _draw_heal_hearts(self, painter: QPainter):
        """Renders official vanilla Minecraft heart.png particles drifting upward around healed players."""
        now = time.monotonic()
        tex = MCAssets.get().textures
        heart_pm = tex.get("particle_heart") or tex.get("heart_full")
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        for h in self._heal_hearts:
            dt = now - h.created_at
            if dt < 0.0 or dt >= HEAL_HEART_DURATION_SEC:
                continue
            prog = dt / HEAL_HEART_DURATION_SEC
            sway = math.sin(dt * 6.0 + h.phase) * 8.0
            hx = int(h.x + h.vx * dt + sway)
            hy = int(h.y + h.vy * dt)
            opacity = 1.0 if prog < 0.6 else max(0.0, (1.0 - prog) / 0.4)
            painter.setOpacity(opacity)
            sz = h.size
            if heart_pm and not heart_pm.isNull():
                painter.drawPixmap(QRect(hx - sz // 2, hy - sz // 2, sz, sz), heart_pm)

        painter.setOpacity(1.0)
        painter.restore()

    def _draw_damage_fx(self, painter: QPainter):
        now = time.monotonic()
        tex = MCAssets.get().textures
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        for s in self._hit_sparks:
            dt = now - s.created_at
            if dt >= SPARK_DURATION_SEC:
                continue
            prog = dt / SPARK_DURATION_SEC
            sx = int(s.x + s.vx * dt)
            sy = int(s.y + s.vy * dt + 145.0 * dt * dt)
            pm = tex.get(s.tex_key)
            if pm and not pm.isNull():
                painter.setOpacity(max(0.0, 1.0 - prog))
                sz = s.size
                painter.drawPixmap(QRect(sx - sz // 2, sy - sz // 2, sz, sz), pm)
        painter.setOpacity(1.0)

        for p in self._damage_popups:
            dt = now - p.created_at
            if dt >= DAMAGE_POPUP_DURATION_SEC:
                continue

            px = int(p.x + p.vx * dt)
            py = int(p.y + p.vy * dt + 115.0 * dt * dt)

            fade_start = DAMAGE_POPUP_DURATION_SEC - 0.30
            alpha = 255 if dt < fade_start else int(255 * max(0.0, 1.0 - (dt - fade_start) / 0.30))

            text = f"-{p.amount}"
            font_pt = p.font_pt
            font = get_mc_font(font_pt, bold=True)
            fm = get_mc_font_metrics(font_pt, bold=True)
            tw = fm.horizontalAdvance(text) + 10
            th = fm.height() + 4
            trect = QRect(px - tw // 2, py - th // 2, tw, th)

            painter.setFont(font)
            outline = QColor(0, 0, 0, alpha)
            for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2), (2, 2)):
                painter.setPen(outline)
                painter.drawText(trect.adjusted(ox, oy, ox, oy), Qt.AlignmentFlag.AlignCenter, text)

            fg = QColor(255, 255, 255, alpha)
            painter.setPen(fg)
            painter.drawText(trect, Qt.AlignmentFlag.AlignCenter, text)

        painter.restore()

    def _draw_nametags(self, painter: QPainter, vrect: QRect):
        frame_w, frame_h = self._frame_size
        if frame_w <= 0 or frame_h <= 0:
            return

        now = time.monotonic()

        bg_color = QColor(0, 0, 0, 110)
        fg_color = QColor(255, 255, 255)
        nim_color = QColor(220, 220, 220)
        shadow_color = QColor(40, 40, 40)

        for idx, tag in enumerate(self._nametags):
            if tag.get("hidden_label"):
                continue
            bbox = tag.get("bbox")
            if bbox is None:
                continue

            x1, y1 = self._frame_to_widget_point(bbox[0], bbox[1], vrect)
            x2, y2 = self._frame_to_widget_point(bbox[2], bbox[3], vrect)

            face_w = max(24.0, x2 - x1)
            face_h = max(24.0, y2 - y1)

            name = tag.get("name") or "???"
            nim = tag.get("nim") or ""

            title_pt = max(9, min(int(face_w * 0.14), 20))
            sub_pt = max(7, int(title_pt * 0.65))

            title_font = get_mc_font(title_pt, bold=True)
            title_fm = get_mc_font_metrics(title_pt, bold=True)
            name_w = title_fm.horizontalAdvance(name)
            name_h = title_fm.height()

            pad_x = max(8, int(title_pt * 0.75))
            pad_y = max(4, int(title_pt * 0.35))

            if nim:
                sub_font = get_mc_font(sub_pt, bold=False)
                sub_fm = get_mc_font_metrics(sub_pt, bold=False)
                nim_w = sub_fm.horizontalAdvance(nim)
                nim_h = sub_fm.height()
                gap = max(2, int(title_pt * 0.15))
                tag_w = max(name_w, nim_w) + pad_x * 2
                tag_h = name_h + gap + nim_h + pad_y * 2
            else:
                sub_font = None
                nim_h = 0
                gap = 0
                tag_w = max(name_w + pad_x * 2, 54)
                tag_h = name_h + pad_y * 2

            tid = int(tag.get("track_id", idx))
            jolt_y = 0
            hit_ts = self._hurt_flashes.get(tid)
            if hit_ts is not None:
                dt_hit = now - hit_ts
                if dt_hit < 0.25:
                    jolt_y = int(-7 * math.sin((dt_hit / 0.25) * math.pi))

            cx = int((x1 + x2) * 0.5)
            tag_bottom = int(y1 - max(6, face_h * 0.12)) + jolt_y
            tag_top = max(vrect.top() + 2, tag_bottom - tag_h)
            tag_left = max(vrect.left() + 2, min(cx - tag_w // 2, vrect.right() - tag_w - 2))
            if tag_top + tag_h > vrect.bottom() - 2:
                tag_top = max(vrect.top() + 2, vrect.bottom() - tag_h - 2)

            tag_rect = QRect(tag_left, tag_top, tag_w, tag_h)
            self._last_nametag_specs[tid] = {
                "cx": tag_left + tag_w * 0.5,
                "cy": tag_top + tag_h * 0.5,
                "w": tag_w,
                "h": tag_h,
                "name": name,
                "nim": nim,
                "title_pt": title_pt,
                "sub_pt": sub_pt,
                "pad_y": pad_y,
                "name_h": name_h,
                "gap": gap,
            }
            painter.fillRect(tag_rect, bg_color)

            painter.setFont(title_font)
            name_rect = QRect(tag_left, tag_top + pad_y, tag_w, name_h)
            draw_mc_text(
                painter, name, name_rect,
                align=Qt.AlignmentFlag.AlignCenter,
                color=fg_color, shadow_color=shadow_color, shadow_offset=1,
            )

            if nim and sub_font is not None:
                painter.setFont(sub_font)
                nim_rect = QRect(tag_left, tag_top + pad_y + name_h + gap, tag_w, nim_h)
                draw_mc_text(
                    painter, nim, nim_rect,
                    align=Qt.AlignmentFlag.AlignCenter,
                    color=nim_color, shadow_color=shadow_color, shadow_offset=1,
                )

    def _draw_dropped_nametags(self, painter: QPainter):
        """Renders dropped nametags tossing upward then falling & fading like Minecraft Q-dropped items."""
        now = time.monotonic()
        for d in self._dropped_nametags:
            dt = now - d.created_at
            if dt < 0.0 or dt >= NAMETAG_DROP_DURATION_SEC:
                continue
            prog = dt / NAMETAG_DROP_DURATION_SEC
            # Parabolic item-drop toss arc (upward hop + gravity)
            px = d.x + d.vx * dt
            py = d.y + d.vy * dt + 680.0 * 0.5 * dt * dt
            angle = max(-28.0, min(28.0, d.rot_vel * dt))
            scale = max(0.62, 1.0 - 0.34 * prog)
            opacity = 1.0 if prog < 0.58 else max(0.0, (1.0 - prog) / 0.42)

            painter.save()
            painter.setOpacity(opacity)
            painter.translate(px, py)
            painter.rotate(angle)
            painter.scale(scale, scale)

            half_w = d.w // 2
            half_h = d.h // 2
            tag_rect = QRect(-half_w, -half_h, d.w, d.h)
            painter.fillRect(tag_rect, QColor(0, 0, 0, 125))

            painter.setFont(get_mc_font(d.title_pt, bold=True))
            name_rect = QRect(-half_w, -half_h + d.pad_y, d.w, d.name_h)
            draw_mc_text(
                painter,
                d.name,
                name_rect,
                align=Qt.AlignmentFlag.AlignCenter,
                color=QColor(255, 255, 255),
                shadow_color=QColor(40, 40, 40),
                shadow_offset=1,
            )

            if d.nim:
                sub_font = get_mc_font(d.sub_pt, bold=False)
                sub_h = get_mc_font_metrics(d.sub_pt, bold=False).height()
                painter.setFont(sub_font)
                nim_rect = QRect(-half_w, -half_h + d.pad_y + d.name_h + d.gap, d.w, sub_h)
                draw_mc_text(
                    painter,
                    d.nim,
                    nim_rect,
                    align=Qt.AlignmentFlag.AlignCenter,
                    color=QColor(220, 220, 220),
                    shadow_color=QColor(40, 40, 40),
                    shadow_offset=1,
                )

            painter.restore()
