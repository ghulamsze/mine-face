import os
from pathlib import Path
from typing import List, Optional
import cv2
import numpy as np
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
)
from PySide6.QtGui import QPainter, QColor, QPixmap, QPen, QImage, QIcon
from PySide6.QtCore import Qt, Signal, QRect, QTimer, QSize

from config import ASSETS_DIR
from ui.components.minecraft_button import MinecraftButton
from ui.components.overlay_base import BaseOverlayScreen
from ui.mc_assets import (
    MCAssets, get_mc_font, get_mc_lowercase_font, draw_mc_text,
    make_color_swatch_icon, make_timer_icon,
)
from utils.sound_manager import SoundManager
from utils.photobooth_composer import (
    PHOTOBOOTH_LAYOUTS,
    LAYOUTS_BY_KEY,
    PHOTOBOOTH_FLASH_COLORS,
    PHOTOBOOTH_FRAME_THEMES,
    PHOTOBOOTH_BORDER_DECOR,
    MOB_SPRITES,
    draw_border_decor,
    resolve_flash_hex,
    render_photobooth_image,
    save_photobooth_image,
)
from utils.photobooth_filters import PHOTOBOOTH_FILTERS


_COMBO_STYLE = """
    QComboBox {
        background-color: #1A1A1A;
        color: #FFFFFF;
        border: 2px solid #6E6E6E;
        padding: 3px 8px;
        min-height: 22px;
    }
    QComboBox:hover {
        border: 2px solid #A8A8A8;
    }
    QComboBox:focus {
        border: 2px solid #FFFF55;
    }
    QComboBox::drop-down {
        border: none;
        width: 22px;
    }
    QComboBox QAbstractItemView {
        background-color: #1E1E1E;
        color: #FFFFFF;
        selection-background-color: #3A3A3A;
        selection-color: #FFFF55;
        border: 2px solid #808080;
    }
"""

_TIMER_OPTIONS = (
    (0, "0s"),
    (3, "3s"),
    (5, "5s"),
    (10, "10s"),
)


def _draw_mob_sprite_qt(painter: QPainter, border_key: str, x: int, y: int, size: int):
    spec = MOB_SPRITES.get(border_key)
    if not spec or size < 6:
        return
    grid, pal = spec
    cell = size / 8.0
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            col = pal.get(ch)
            if col:
                x0 = int(round(x + c * cell))
                y0 = int(round(y + r * cell))
                w = max(1, int(round(x + (c + 1) * cell)) - x0)
                h = max(1, int(round(y + (r + 1) * cell)) - y0)
                painter.fillRect(x0, y0, w, h, QColor(col))


def _make_frame_icon(bg_hex: str, fg_hex: str, size: int = 14) -> QIcon:
    """Miniature framed photo icon showing outer frame theme color + inner dark photo pane."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.fillRect(0, 0, size, size, QColor(bg_hex))
    p.setPen(QPen(QColor("#787878"), 1))
    p.drawRect(0, 0, size - 1, size - 1)
    # Inner dark photo window + tiny footer line in theme foreground color
    p.fillRect(3, 2, size - 6, size - 7, QColor("#242830"))
    p.fillRect(4, size - 3, size - 8, 1, QColor(fg_hex))
    p.end()
    return QIcon(pm)


def _make_border_icon(border_key: str, size: int = 14) -> QIcon:
    """Crisp pixel-art Minecraft mob icon for Photobooth Border options."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    if border_key in MOB_SPRITES:
        p.fillRect(0, 0, size, size, QColor("#181818"))
        _draw_mob_sprite_qt(p, border_key, 1, 1, size - 2)
        p.setPen(QPen(QColor("#6E6E6E"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    else:
        p.fillRect(0, 0, size, size, QColor("#242424"))
        p.setPen(QPen(QColor("#9E9E9E"), 1))
        p.drawRect(1, 1, size - 3, size - 3)
    p.end()
    return QIcon(pm)


def make_filter_icon(filter_key: str, size: int = 14) -> QIcon:
    """Crisp 14x14 icon left of every filter option (uses official vanilla helmet PNGs for armor)."""
    vanilla_icons = {
        "diamond_helmet": ASSETS_DIR / "textures" / "armor" / "diamond_helmet_icon.png",
        "netherite_helmet": ASSETS_DIR / "textures" / "armor" / "netherite_helmet_icon.png",
        "golden_helmet": ASSETS_DIR / "textures" / "armor" / "golden_helmet_icon.png",
    }
    if filter_key in vanilla_icons and vanilla_icons[filter_key].exists():
        raw = QPixmap(str(vanilla_icons[filter_key]))
        if not raw.isNull():
            pm = QPixmap(size, size)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawPixmap(QRect(0, 0, size, size), raw)
            p.end()
            return QIcon(pm)

    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    if filter_key == "none":
        p.fillRect(0, 0, size, size, QColor("#242424"))
        p.setPen(QPen(QColor("#888888"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
        p.setPen(QPen(QColor("#FF5555"), 1))
        p.drawLine(2, size - 3, size - 3, 2)
    elif filter_key == "pig_face":
        p.fillRect(0, 0, size, size, QColor("#F4A7B9"))
        _draw_mob_sprite_qt(p, "pig", 1, 1, size - 2)
        p.setPen(QPen(QColor("#B85C74"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "creeper_mask":
        p.fillRect(0, 0, size, size, QColor("#388E3C"))
        _draw_mob_sprite_qt(p, "creeper", 1, 1, size - 2)
        p.setPen(QPen(QColor("#1B4D1E"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "enderman_eyes":
        p.fillRect(0, 0, size, size, QColor("#14101A"))
        p.fillRect(3, 5, 8, 5, QColor("#241933"))
        p.fillRect(3, 3, 2, 2, QColor("#D55EFF"))
        p.fillRect(9, 3, 2, 2, QColor("#D55EFF"))
        p.fillRect(6, 5, 2, 2, QColor("#FCE4FF"))
        p.setPen(QPen(QColor("#D55EFF"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "axolotl_cute":
        p.fillRect(0, 0, size, size, QColor("#FCE4EC"))
        p.fillRect(1, 3, 2, 2, QColor("#D94C8F"))
        p.fillRect(1, 7, 2, 2, QColor("#D94C8F"))
        p.fillRect(size - 3, 3, 2, 2, QColor("#D94C8F"))
        p.fillRect(size - 3, 7, 2, 2, QColor("#D94C8F"))
        p.fillRect(3, 3, size - 6, size - 6, QColor("#FF9ECD"))
        p.fillRect(5, 6, 1, 2, QColor("#212121"))
        p.fillRect(size - 6, 6, 1, 2, QColor("#212121"))
        p.setPen(QPen(QColor("#D94C8F"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "bee_flower":
        bee_tex_path = ASSETS_DIR / "textures" / "entity" / "bee.png"
        if bee_tex_path.exists():
            raw = QPixmap(str(bee_tex_path))
            if not raw.isNull():
                # Official vanilla 7x7 Minecraft Bee front face at (10, 10, 7, 7)
                face_pm = raw.copy(10, 10, 7, 7)
                p.drawPixmap(QRect(1, 1, size - 2, size - 2), face_pm)
                p.setPen(QPen(QColor("#D08E48"), 1))
                p.drawRect(0, 0, size - 1, size - 1)
                p.end()
                return QIcon(pm)
        p.fillRect(0, 0, size, size, QColor("#FFF8E1"))
        _draw_mob_sprite_qt(p, "bee", 1, 1, size - 2)
        p.setPen(QPen(QColor("#FBC02D"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "warm_film":
        p.fillRect(1, 1, size - 2, size - 2, QColor("#C67C3B"))
        p.fillRect(2, 2, size - 4, size - 4, QColor("#F2C57C"))
        p.fillRect(3, 4, size - 6, size - 8, QColor("#8D5524"))
        p.setPen(QPen(QColor("#FFD580"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "dreamy_glow":
        p.fillRect(1, 1, size - 2, size - 2, QColor("#4A3B6B"))
        p.fillRect(3, 3, size - 6, size - 6, QColor("#B39DDB"))
        p.fillRect(6, 2, 2, size - 4, QColor("#FFFFFF"))
        p.fillRect(2, 6, size - 4, 2, QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#E1BEE7"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "cyber_neon":
        p.fillRect(1, 1, (size - 2) // 2, size - 2, QColor("#00E5FF"))
        p.fillRect(1 + (size - 2) // 2, 1, size - 2 - (size - 2) // 2, size - 2, QColor("#FF2E93"))
        p.setPen(QPen(QColor("#FFFFFF"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "golden_hour":
        p.fillRect(1, 1, size - 2, size - 2, QColor("#E65100"))
        p.fillRect(2, 2, size - 4, (size - 4) // 2, QColor("#FFB300"))
        p.fillRect(4, 4, 5, 5, QColor("#FFF59D"))
        p.setPen(QPen(QColor("#FFD54F"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "bw_noir":
        p.fillRect(1, 1, (size - 2) // 2, size - 2, QColor("#111111"))
        p.fillRect(1 + (size - 2) // 2, 1, size - 2 - (size - 2) // 2, size - 2, QColor("#F5F5F5"))
        p.setPen(QPen(QColor("#9E9E9E"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "retro_vhs":
        p.fillRect(1, 1, size - 2, size - 2, QColor("#1C1C28"))
        p.fillRect(2, 3, size - 4, 2, QColor("#FF4D6D"))
        p.fillRect(2, 6, size - 4, 2, QColor("#4CC9F0"))
        p.fillRect(2, 9, size - 4, 2, QColor("#80ED99"))
        p.setPen(QPen(QColor("#8D99AE"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "pixel_8bit":
        cols = ("#55FF55", "#55FFFF", "#FFFF55", "#FF5555")
        cell = max(2, (size - 2) // 4)
        for r in range(4):
            for c in range(4):
                p.fillRect(1 + c * cell, 1 + r * cell, cell, cell, QColor(cols[(r + c) % 4]))
        p.setPen(QPen(QColor("#6E6E6E"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    elif filter_key == "nether_glow":
        p.fillRect(1, 1, size - 2, size - 2, QColor("#6E1414"))
        p.fillRect(2, size - 6, size - 4, 4, QColor("#D84315"))
        p.fillRect(4, size - 4, 2, 2, QColor("#FFB300"))
        p.fillRect(size - 6, size - 5, 2, 2, QColor("#FFD54F"))
        p.setPen(QPen(QColor("#FF7043"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    else:
        p.fillRect(1, 1, size - 2, size - 2, QColor("#555555"))

    p.end()
    return QIcon(pm)


_make_filter_icon = make_filter_icon


class _PhotoboothLayoutPreview(QWidget):
    """Live miniature preview on the left side of the screen (updates on layout/border hover & live capture)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._layout_key = "strip_4"
        self._frame_key = "white"
        self._border_key = "creeper"
        self._thumbs: List[QPixmap] = []
        self._active_shot = -1

    def set_config(self, layout_key: str, frame_key: str, border_key: str = "none"):
        self._layout_key = layout_key or "strip_4"
        self._frame_key = frame_key or "white"
        self._border_key = border_key or "none"
        self.update()

    def set_captured_frames(self, frames_bgr: List[np.ndarray], active_shot: int = -1):
        thumbs = []
        for f in frames_bgr:
            if f is None:
                continue
            rgb = cv2.cvtColor(cv2.resize(f, (160, 120), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            img = QImage(rgb.data, 160, 120, 160 * 3, QImage.Format.Format_RGB888).copy()
            thumbs.append(QPixmap.fromImage(img))
        self._thumbs = thumbs
        self._active_shot = active_shot
        self.update()

    def _theme_colors(self):
        for k, _, bg, fg in PHOTOBOOTH_FRAME_THEMES:
            if k == self._frame_key:
                return QColor(bg), QColor(fg)
        return QColor("#F8F8F8"), QColor("#2B2B2B")

    def paper_rect(self) -> QRect:
        """Computes the exact centered paper-strip QRect inside this widget."""
        layout = LAYOUTS_BY_KEY.get(self._layout_key, PHOTOBOOTH_LAYOUTS[0])
        avail_w = max(20, self.width() - 8)
        avail_h = max(20, self.height() - 8)
        ar = layout.canvas_w / float(max(1, layout.canvas_h))
        if avail_w / float(avail_h) > ar:
            paper_h = avail_h
            paper_w = max(24, int(round(paper_h * ar)))
        else:
            paper_w = avail_w
            paper_h = max(24, int(round(paper_w / ar)))
        px0 = (self.width() - paper_w) // 2
        py0 = (self.height() - paper_h) // 2
        return QRect(px0, py0, paper_w, paper_h)

    def paper_rect_in_parent(self) -> QRect:
        r = self.paper_rect()
        return r.translated(self.x(), self.y())

    def paintEvent(self, event):
        layout = LAYOUTS_BY_KEY.get(self._layout_key, PHOTOBOOTH_LAYOUTS[0])
        bg_col, fg_col = self._theme_colors()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        paper_rect = self.paper_rect()
        px0, py0, paper_w, paper_h = paper_rect.x(), paper_rect.y(), paper_rect.width(), paper_rect.height()

        painter.fillRect(paper_rect.adjusted(3, 3, 3, 3), QColor(0, 0, 0, 130))
        painter.fillRect(paper_rect, bg_col)
        painter.setPen(QPen(QColor("#606060"), 1))
        painter.drawRect(paper_rect)

        has_decor = self._border_key not in ("", "none")

        def _fill_rect_qt(x: int, y: int, w: int, h: int, color_hex: str):
            if w > 0 and h > 0:
                painter.fillRect(x, y, w, h, QColor(color_hex))

        def _draw_sprite_qt(sprite_key: str, x: int, y: int, size: int):
            _draw_mob_sprite_qt(painter, sprite_key, x, y, size)

        def _draw_region(rx: int, rw: int):
            pad = max(7 if has_decor else 4, int(rw * (0.09 if has_decor else 0.06)))
            gap = max(3, int(rw * 0.035))
            footer_h = max(14, int(paper_h * (0.20 if layout.key == "polaroid_1x1" else 0.12)))

            aw = max(8, rw - pad * 2 - gap * (layout.cols - 1))
            ah = max(8, paper_h - pad - footer_h - gap * (layout.rows - 1))
            cw = max(6, aw // layout.cols)
            ch = max(6, ah // layout.rows)

            tot_w = cw * layout.cols + gap * (layout.cols - 1)
            sx = rx + (rw - tot_w) // 2
            sy = py0 + pad

            painter.setFont(get_mc_font(7, bold=True))

            for idx in range(layout.shots):
                r = idx // layout.cols
                c = idx % layout.cols
                slot = QRect(sx + c * (cw + gap), sy + r * (ch + gap), cw, ch)

                if idx < len(self._thumbs):
                    pm = self._thumbs[idx]
                    scaled = pm.scaled(
                        slot.width(), slot.height(),
                        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.FastTransformation,
                    )
                    cx = max(0, (scaled.width() - slot.width()) // 2)
                    cy = max(0, (scaled.height() - slot.height()) // 2)
                    painter.drawPixmap(slot, scaled, QRect(cx, cy, slot.width(), slot.height()))
                else:
                    painter.fillRect(slot, QColor(42, 46, 54))
                    painter.setPen(QPen(QColor(80, 86, 98), 1))
                    painter.drawRect(slot)
                    painter.setPen(QColor(170, 178, 190))
                    painter.drawText(slot, Qt.AlignmentFlag.AlignCenter, str(idx + 1))

                if idx == self._active_shot:
                    painter.setPen(QPen(QColor("#FFFF55"), 2))
                    painter.drawRect(slot.adjusted(0, 0, -1, -1))

            if has_decor:
                draw_border_decor(
                    self._border_key,
                    rx,
                    py0,
                    rw,
                    paper_h,
                    pad,
                    footer_h,
                    _fill_rect_qt,
                    _draw_sprite_qt,
                )

            foot_rect = QRect(rx + 2, py0 + paper_h - footer_h, rw - 4, footer_h)
            painter.setFont(get_mc_font(5, bold=True))
            painter.setPen(fg_col)
            painter.drawText(foot_rect, Qt.AlignmentFlag.AlignCenter, "MINEFACE")

        if layout.duplicate_strip:
            half = paper_w // 2
            _draw_region(px0, half)
            _draw_region(px0 + half, paper_w - half)
            painter.setPen(QPen(QColor("#888888"), 1, Qt.PenStyle.DashLine))
            painter.drawLine(px0 + half, py0 + 3, px0 + half, py0 + paper_h - 3)
        else:
            _draw_region(px0, paper_w)

        painter.end()


def _draw_mc_seconds_text(
    painter: QPainter,
    num_str: str,
    x: int,
    y_center: int,
    num_pt: int,
    color: QColor,
    shadow_color: QColor,
    shadow_offset: int = 1,
) -> int:
    """Draws big Minecraft digits + unmistakable crisp lowercase 's' aligned cleanly at the baseline."""
    num_font = get_mc_font(num_pt, bold=True)
    unit_pt = max(6, int(round(num_pt * 0.72)))
    unit_font = get_mc_lowercase_font(unit_pt, bold=True)

    painter.setFont(num_font)
    num_fm = painter.fontMetrics()
    num_w = num_fm.horizontalAdvance(num_str)
    num_h = num_fm.height()
    baseline_y = y_center + (num_fm.ascent() - num_fm.descent()) // 2

    painter.setFont(unit_font)
    unit_fm = painter.fontMetrics()
    unit_w = unit_fm.horizontalAdvance("s")

    # Draw shadow first, then foreground
    for dx, dy, col in ((shadow_offset, shadow_offset, shadow_color), (0, 0, color)):
        painter.setPen(col)
        painter.setFont(num_font)
        painter.drawText(x + dx, baseline_y + dy, num_str)
        painter.setFont(unit_font)
        painter.drawText(x + num_w + 1 + dx, baseline_y + dy, "s")

    return num_w + 1 + unit_w


class _QuickTimerButton(MinecraftButton):
    """Compact Minecraft timer toggle sitting directly beneath left_preview (hidden during capture/preview)."""

    def __init__(self, parent=None):
        super().__init__("3s", width=96, height=26, parent=parent)
        self._sec = 3

    def set_seconds(self, sec: int):
        self._sec = int(sec)
        self.setText(f"{self._sec}s")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        rect = self.rect()
        has_focus = self.hasFocus() or self.keyboard_focused
        is_hover = self.underMouse() or has_focus
        self.mc_assets.draw_button_bg(
            painter,
            rect,
            is_hover=is_hover,
            is_pressed=self.isDown(),
            disabled=not self.isEnabled(),
        )
        if has_focus and not self.isDown():
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawRect(rect.adjusted(1, 1, -2, -2))

        icon_sz = 14
        num_str = str(self._sec)
        painter.setFont(get_mc_font(8, bold=True))
        num_w = painter.fontMetrics().horizontalAdvance(num_str)
        painter.setFont(get_mc_lowercase_font(6, bold=True))
        unit_w = painter.fontMetrics().horizontalAdvance("s")
        tw = num_w + 1 + unit_w
        gap = 5
        total_w = icon_sz + gap + tw
        x0 = (rect.width() - total_w) // 2
        iy = (rect.height() - icon_sz) // 2

        clock_pm = MCAssets.get().textures.get("icon_clock")
        if clock_pm and not clock_pm.isNull():
            if self._sec <= 0:
                painter.setOpacity(0.45)
            painter.drawPixmap(QRect(x0, iy, icon_sz, icon_sz), clock_pm)
            painter.setOpacity(1.0)
        if self._sec <= 0:
            painter.setPen(QPen(QColor("#FF5555"), 1))
            painter.drawLine(x0 + 2, iy + icon_sz - 3, x0 + icon_sz - 3, iy + 2)

        txt_col = QColor("#FFFF55") if is_hover else (QColor("#FFFFFF") if self._sec > 0 else QColor("#B0B0B0"))
        _draw_mc_seconds_text(
            painter,
            num_str,
            x0 + icon_sz + gap,
            rect.height() // 2,
            num_pt=8,
            color=txt_col,
            shadow_color=QColor("#383838"),
            shadow_offset=1,
        )
        painter.end()


class PhotoboothScreen(BaseOverlayScreen):
    """Live-camera-first Photobooth: outside shutter button, live left preview, hover preview & mob borders."""

    closed = Signal()
    flash_changed = Signal(float, str)
    photo_saved = Signal(str)

    def __init__(self, controller, parent=None):
        super().__init__(parent=parent, scrim_alpha=175)
        self.controller = controller
        # States: "ready" (outside live shutter), "options" (setup panel), "capturing", "preview"
        self._state = "ready"
        self._captured_frames: List = []
        self._target_shots = 4
        self._countdown_sec = 0
        self._shutter_burst = False
        self._pending_image = None
        self._pending_layout_key = "strip_4"
        self._already_saved = False
        self._last_saved_path: Optional[Path] = None
        self._preview_pm: Optional[QPixmap] = None
        self._user_flash_override: Optional[str] = None

        self.init_ui()

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._on_countdown_tick)

    def init_ui(self):
        # Persistent left-side live strip preview + quick timer toggle directly below it
        self.left_preview = _PhotoboothLayoutPreview(self)
        self.btn_quick_timer = _QuickTimerButton(self)

        # Bottom outside camera shutter bar (visible in Ready & Capturing!)
        self.outside_bar = QWidget(self)
        ob_layout = QVBoxLayout(self.outside_bar)
        ob_layout.setContentsMargins(6, 6, 6, 6)
        ob_layout.setSpacing(6)

        row_top = QHBoxLayout()
        row_top.setSpacing(6)
        self.btn_shutter = MinecraftButton("Take Photo", width=130, height=30, parent=self.outside_bar)
        self.btn_options = MinecraftButton("Options", width=96, height=30, parent=self.outside_bar)
        self.btn_live_mirror = MinecraftButton("Mirror", width=80, height=30, parent=self.outside_bar)
        row_top.addWidget(self.btn_shutter, 2)
        row_top.addWidget(self.btn_options, 1)
        row_top.addWidget(self.btn_live_mirror, 1)
        ob_layout.addLayout(row_top)

        self.btn_exit_ready = MinecraftButton("Close", width=260, height=30, parent=self.outside_bar)
        ob_layout.addWidget(self.btn_exit_ready, 0, Qt.AlignmentFlag.AlignCenter)

        # Dialog container (used for Options & Result Preview)
        self.container_widget = QWidget(self)
        layout = QVBoxLayout(self.container_widget)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        self.lbl_title = QLabel("PHOTOBOOTH OPTIONS", self.container_widget)
        self.lbl_title.setFont(get_mc_font(12, bold=True))
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        layout.addWidget(self.lbl_title)

        # --- Options Form ---
        self.options_widget = QWidget(self.container_widget)
        s_layout = QVBoxLayout(self.options_widget)
        s_layout.setContentsMargins(0, 0, 0, 0)
        s_layout.setSpacing(6)

        def _row(label_text: str, combo: QComboBox):
            r = QHBoxLayout()
            r.setSpacing(6)
            lbl = QLabel(label_text, self.options_widget)
            lbl.setFont(get_mc_font(8, bold=True))
            lbl.setFixedWidth(58)
            lbl.setStyleSheet("color: #DCDCDC; background: transparent;")
            combo.setFont(get_mc_font(8, bold=True))
            combo.setStyleSheet(_COMBO_STYLE)
            r.addWidget(lbl)
            r.addWidget(combo, 1)
            s_layout.addLayout(r)

        self.combo_layout = QComboBox(self.options_widget)
        for item in PHOTOBOOTH_LAYOUTS:
            self.combo_layout.addItem(item.label, item.key)
        _row("Layout:", self.combo_layout)

        self.combo_timer = QComboBox(self.options_widget)
        self.combo_timer.setIconSize(QSize(14, 14))
        for sec, lbl in _TIMER_OPTIONS:
            self.combo_timer.addItem(make_timer_icon(active=(sec > 0)), lbl, sec)
        self.combo_timer.setCurrentIndex(1)  # Default 3s
        _row("Timer:", self.combo_timer)
        # Use genuine lowercase font so '3s' / '5s' never renders like '35' / '55'
        self.combo_timer.setFont(get_mc_lowercase_font(9, bold=True))
        if self.combo_timer.view() is not None:
            self.combo_timer.view().setFont(get_mc_lowercase_font(9, bold=True))

        self.combo_flash = QComboBox(self.options_widget)
        self.combo_flash.setIconSize(QSize(12, 12))
        for key, lbl, val in PHOTOBOOTH_FLASH_COLORS:
            self.combo_flash.addItem(make_color_swatch_icon(val), lbl, key)
        self.combo_flash.setCurrentIndex(1)
        _row("Flash:", self.combo_flash)

        self.combo_frame = QComboBox(self.options_widget)
        self.combo_frame.setIconSize(QSize(14, 14))
        for key, lbl, bg_hex, fg_hex in PHOTOBOOTH_FRAME_THEMES:
            self.combo_frame.addItem(_make_frame_icon(bg_hex, fg_hex), lbl, key)
        _row("Frame:", self.combo_frame)

        self.combo_border = QComboBox(self.options_widget)
        self.combo_border.setIconSize(QSize(14, 14))
        for key, lbl in PHOTOBOOTH_BORDER_DECOR:
            self.combo_border.addItem(_make_border_icon(key), lbl, key)
        self.combo_border.setCurrentIndex(1)  # Default Creeper Blast theme
        _row("Border:", self.combo_border)

        self.combo_filter = QComboBox(self.options_widget)
        self.combo_filter.setIconSize(QSize(14, 14))
        self.combo_filter.setMaxVisibleItems(10)
        for key, lbl in PHOTOBOOTH_FILTERS:
            self.combo_filter.addItem(_make_filter_icon(key), lbl, key)
        _row("Filter:", self.combo_filter)

        # Toggle row: Auto Save | Nametag
        toggle_row = QHBoxLayout()
        toggle_row.setSpacing(6)
        self.btn_pb_autosave = MinecraftButton("Auto Save: OFF", width=110, height=28, parent=self.options_widget)
        self.btn_pb_nametag = MinecraftButton("Nametag: ON", width=110, height=28, parent=self.options_widget)
        toggle_row.addWidget(self.btn_pb_autosave, 1)
        toggle_row.addWidget(self.btn_pb_nametag, 1)
        s_layout.addLayout(toggle_row)

        s_layout.addSpacing(4)
        self.btn_options_done = MinecraftButton("Apply & Back", width=220, height=30, parent=self.options_widget)
        s_layout.addWidget(self.btn_options_done, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.options_widget)

        # --- Result Preview (manual Save — never auto-saves to disk!) ---
        self.preview_widget = QWidget(self.container_widget)
        p_layout = QVBoxLayout(self.preview_widget)
        p_layout.setContentsMargins(0, 0, 0, 0)
        p_layout.setSpacing(6)

        self.lbl_preview_img = QLabel(self.preview_widget)
        self.lbl_preview_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_preview_img.setStyleSheet("background-color: #141414; border: 2px solid #666666;")
        p_layout.addWidget(self.lbl_preview_img, 1)

        self.lbl_saved_info = QLabel("", self.preview_widget)
        self.lbl_saved_info.setFont(get_mc_font(7))
        self.lbl_saved_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_saved_info.setStyleSheet("color: #DCDCDC; background: transparent;")
        p_layout.addWidget(self.lbl_saved_info)

        p_btns = QHBoxLayout()
        p_btns.setSpacing(6)
        self.btn_save = MinecraftButton("Save", width=90, height=30, parent=self.preview_widget)
        self.btn_retake = MinecraftButton("Retake", width=90, height=30, parent=self.preview_widget)
        self.btn_folder = MinecraftButton("Folder", width=80, height=30, parent=self.preview_widget)
        p_btns.addWidget(self.btn_save, 1)
        p_btns.addWidget(self.btn_retake, 1)
        p_btns.addWidget(self.btn_folder, 1)
        p_layout.addLayout(p_btns)

        p_layout.addSpacing(6)
        self.btn_done = MinecraftButton("Close", width=240, height=30, parent=self.preview_widget)
        p_layout.addWidget(self.btn_done, 0, Qt.AlignmentFlag.AlignCenter)
        self.preview_widget.hide()
        layout.addWidget(self.preview_widget, 1)

        # Signals — including LIVE HOVER preview on layout, frame, border & face filter dropdowns!
        self.combo_layout.currentIndexChanged.connect(self._sync_preview)
        self.combo_frame.currentIndexChanged.connect(self._sync_preview)
        self.combo_border.currentIndexChanged.connect(self._sync_preview)
        self.combo_filter.currentIndexChanged.connect(self._sync_filter)
        self.combo_timer.currentIndexChanged.connect(self._sync_quick_timer_btn)
        self.combo_layout.highlighted.connect(self._on_layout_hovered)
        self.combo_frame.highlighted.connect(self._on_frame_hovered)
        self.combo_border.highlighted.connect(self._on_border_hovered)
        self.combo_filter.highlighted.connect(self._on_filter_hovered)
        self.combo_flash.currentIndexChanged.connect(self._on_flash_changed)
        self.btn_pb_autosave.clicked.connect(self._toggle_autosave)
        self.btn_pb_nametag.clicked.connect(self._toggle_nametag)
        self.btn_quick_timer.clicked.connect(self._cycle_quick_timer)

        self.btn_shutter.clicked.connect(self._on_shutter_clicked)
        self.btn_options.clicked.connect(self._open_options)
        self.btn_live_mirror.clicked.connect(self._toggle_live_mirror)
        self.btn_exit_ready.clicked.connect(self._on_exit_ready_clicked)
        self.btn_options_done.clicked.connect(self._enter_ready_mode)
        self.btn_save.clicked.connect(self._save_current_photo)
        self.btn_retake.clicked.connect(self._enter_ready_mode)
        self.btn_folder.clicked.connect(self._open_output_folder)
        self.btn_done.clicked.connect(self._close_screen)

        self._sync_from_settings()
        self._sync_preview()

    # ========================================================
    # LIVE PREVIEW & HOVER SYNC
    # ========================================================

    def _align_quick_timer(self):
        """Centers the quick timer button cleanly directly beneath the drawn white paper strip."""
        if not hasattr(self, "btn_quick_timer") or not hasattr(self, "left_preview"):
            return
        pr = self.left_preview.paper_rect_in_parent()
        btn_w = max(68, min(148, pr.width()))
        btn_x = pr.x() + (pr.width() - btn_w) // 2
        btn_y = pr.bottom() + 8
        self.btn_quick_timer.setFixedSize(btn_w, 26)
        self.btn_quick_timer.move(btn_x, btn_y)

    def _sync_preview(self):
        lkey = self.combo_layout.currentData() or "strip_4"
        fkey = self.combo_frame.currentData() or "white"
        bkey = self.combo_border.currentData() or "none"
        self.left_preview.set_config(lkey, fkey, bkey)
        self._align_quick_timer()

    def _on_layout_hovered(self, idx: int):
        lkey = self.combo_layout.itemData(idx)
        if lkey:
            self.left_preview.set_config(
                lkey,
                self.combo_frame.currentData() or "white",
                self.combo_border.currentData() or "none",
            )
            self._align_quick_timer()

    def _on_frame_hovered(self, idx: int):
        fkey = self.combo_frame.itemData(idx)
        if fkey:
            self.left_preview.set_config(
                self.combo_layout.currentData() or "strip_4",
                fkey,
                self.combo_border.currentData() or "none",
            )

    def _on_border_hovered(self, idx: int):
        bkey = self.combo_border.itemData(idx)
        if bkey:
            self.left_preview.set_config(
                self.combo_layout.currentData() or "strip_4",
                self.combo_frame.currentData() or "white",
                bkey,
            )

    def _sync_filter(self):
        fkey = self.combo_filter.currentData() or "none"
        if hasattr(self.controller, "set_photobooth_filter"):
            self.controller.set_photobooth_filter(fkey)

    def _on_filter_hovered(self, idx: int):
        fkey = self.combo_filter.itemData(idx)
        if fkey and hasattr(self.controller, "set_photobooth_filter"):
            self.controller.set_photobooth_filter(fkey)

    def _sync_quick_timer_btn(self):
        sec = int(self.combo_timer.currentData() or 0)
        self.btn_quick_timer.set_seconds(sec)
        self.update()

    def _cycle_quick_timer(self):
        if self._state in ("capturing", "preview"):
            return
        nxt = (self.combo_timer.currentIndex() + 1) % self.combo_timer.count()
        self.combo_timer.setCurrentIndex(nxt)

    def _toggle_autosave(self):
        if hasattr(self.controller, "get_settings_state") and hasattr(self.controller, "set_photobooth_auto_save"):
            cur = bool(self.controller.get_settings_state().get("photobooth_auto_save", False))
            val = self.controller.set_photobooth_auto_save(not cur)
            self._autosave_enabled = val
            self.btn_pb_autosave.setText(f"Auto Save: {'ON' if val else 'OFF'}")
        else:
            self._autosave_enabled = not getattr(self, "_autosave_enabled", False)
            self.btn_pb_autosave.setText(f"Auto Save: {'ON' if self._autosave_enabled else 'OFF'}")

    def _is_global_flash_active(self) -> bool:
        if not hasattr(self.controller, "get_settings_state"):
            return False
        st = self.controller.get_settings_state()
        return bool(st.get("manual_flash", False) or (st.get("auto_flash", True) and st.get("flash_active", False)))

    def _effective_flash_key(self) -> str:
        """Follows global flash ON/OFF state (defaulting to White when ON), unless explicitly overridden in Photobooth."""
        if self._user_flash_override is not None:
            return self._user_flash_override
        if not self._is_global_flash_active():
            return "off"
        if hasattr(self.controller, "get_settings_state"):
            col = str(self.controller.get_settings_state().get("flash_color", "white") or "white")
            return col if col != "off" else "white"
        return "white"

    def sync_flash_from_global(self):
        """Called when user toggles global flash (e.g. F key) while Photobooth is open."""
        self._user_flash_override = None
        self._sync_from_settings()
        if self._state == "capturing":
            self._apply_live_flash(0.82)

    def _sync_from_settings(self):
        """Syncs Photobooth flash (follows global flash, default White when ON), timer, auto-save, and nametag."""
        self._sync_quick_timer_btn()
        if not hasattr(self.controller, "get_settings_state"):
            return
        st = self.controller.get_settings_state()

        # Sync Auto Save toggle
        on = bool(st.get("photobooth_auto_save", False))
        self._autosave_enabled = on
        self.btn_pb_autosave.setText(f"Auto Save: {'ON' if on else 'OFF'}")

        # Sync Flash from global state unless explicitly overridden in this Photobooth session
        target_flash = self._effective_flash_key()
        f_idx = self.combo_flash.findData(target_flash)
        if f_idx >= 0:
            self.combo_flash.blockSignals(True)
            self.combo_flash.setCurrentIndex(f_idx)
            self.combo_flash.blockSignals(False)

        # Sync active Filter from controller (shared seamlessly with normal Live Layout mode!)
        if hasattr(self.controller, "get_photobooth_filter"):
            cur_f = self.controller.get_photobooth_filter() or "none"
            fi = self.combo_filter.findData(cur_f)
            if fi >= 0:
                self.combo_filter.blockSignals(True)
                self.combo_filter.setCurrentIndex(fi)
                self.combo_filter.blockSignals(False)

        # Sync Nametag toggle
        nt_on = bool(st.get("show_nametags", True))
        self.btn_pb_nametag.setText(f"Nametag: {'ON' if nt_on else 'OFF'}")

    def _on_flash_changed(self):
        key = self.combo_flash.currentData() or "off"
        self._user_flash_override = key
        if key != "off":
            if hasattr(self.controller, "set_flash_color"):
                self.controller.set_flash_color(key)
            # Selecting any flash color in Photobooth automatically turns flash ON!
            if hasattr(self.controller, "set_manual_flash"):
                self.controller.set_manual_flash(True)
        else:
            if hasattr(self.controller, "set_manual_flash"):
                self.controller.set_manual_flash(False)
            self._apply_live_flash(0.0)

    def _toggle_nametag(self):
        if hasattr(self.controller, "get_settings_state") and hasattr(self.controller, "set_show_nametags"):
            cur = bool(self.controller.get_settings_state().get("show_nametags", True))
            val = self.controller.set_show_nametags(not cur)
            self.btn_pb_nametag.setText(f"Nametag: {'ON' if val else 'OFF'}")

    def _apply_live_flash(self, intensity: float):
        key = self._effective_flash_key()
        if key == "off" or intensity <= 0.0:
            self.flash_changed.emit(0.0, "#FFFFFF")
            return
        hex_col = resolve_flash_hex(key, len(self._captured_frames)) or "#FFFFFF"
        self.flash_changed.emit(intensity, hex_col)

    def _toggle_live_mirror(self):
        if hasattr(self.controller, "get_settings_state") and hasattr(self.controller, "set_camera_mirror"):
            st = self.controller.get_settings_state()
            self.controller.set_camera_mirror(not st.get("mirror", True))

    # ========================================================
    # STATE FLOW (READY OUTSIDE -> OPTIONS / CAPTURING -> PREVIEW)
    # ========================================================

    def _enter_ready_mode(self):
        self._countdown_timer.stop()
        self._apply_live_flash(0.0)
        self._state = "ready"
        self._shutter_burst = False
        self._captured_frames = []
        self._pending_image = None
        self._already_saved = False
        self._sync_preview()
        self._sync_filter()
        self._sync_from_settings()
        self.left_preview.set_captured_frames([], active_shot=-1)
        self.left_preview.show()
        self.btn_quick_timer.show()

        self.container_widget.hide()
        self.outside_bar.show()
        self.btn_shutter.setText("Take Photo")
        self.btn_shutter.show()
        self.btn_options.show()
        self.btn_live_mirror.show()
        self.btn_exit_ready.setText("Close")
        self._reposition_container()
        self.update()

    def _open_options(self):
        if self._state == "capturing":
            return
        self._sync_from_settings()
        self._state = "options"
        self.outside_bar.hide()
        self.left_preview.show()
        self.btn_quick_timer.show()
        self.lbl_title.setText("PHOTOBOOTH OPTIONS")
        self.lbl_title.show()
        self.preview_widget.hide()
        self.options_widget.show()
        self.container_widget.show()
        self._reposition_container()
        self.update()

    def _on_shutter_clicked(self):
        if self._state == "ready":
            self._start_capture()

    def _on_exit_ready_clicked(self):
        if self._state == "capturing":
            self._enter_ready_mode()
        else:
            self._close_screen()

    def _start_capture(self):
        layout_key = self.combo_layout.currentData() or "strip_4"
        layout = LAYOUTS_BY_KEY.get(layout_key, PHOTOBOOTH_LAYOUTS[0])
        self._target_shots = layout.shots
        self._captured_frames = []
        self._state = "capturing"
        self._shutter_burst = False

        self._sync_preview()
        self.left_preview.set_captured_frames([], active_shot=0)
        self.left_preview.show()
        self.btn_quick_timer.hide()

        self.container_widget.hide()
        self.outside_bar.show()
        self.btn_shutter.hide()
        self.btn_options.hide()
        self.btn_live_mirror.show()
        self.btn_exit_ready.setText("Cancel")
        self._reposition_container()
        self._begin_next_shot()

    def _begin_next_shot(self):
        if self._state != "capturing":
            return
        self.left_preview.set_captured_frames(
            self._captured_frames,
            active_shot=len(self._captured_frames),
        )
        timer_sec = int(self.combo_timer.currentData() or 0)
        self._apply_live_flash(0.82)
        if timer_sec <= 0:
            self._countdown_sec = 0
            QTimer.singleShot(220, self._snap_photo)
        else:
            self._countdown_sec = timer_sec
            self._countdown_timer.start()
        self.update()

    def _on_countdown_tick(self):
        if self._state != "capturing":
            self._countdown_timer.stop()
            return
        self._countdown_sec -= 1
        if self._countdown_sec <= 0:
            self._countdown_timer.stop()
            self._snap_photo()
        else:
            self.update()

    def _snap_photo(self):
        if self._state != "capturing":
            return
        self._shutter_burst = True
        self._apply_live_flash(1.0)
        self.update()

        frame = self.controller.get_latest_capture_frame() if hasattr(self.controller, "get_latest_capture_frame") else None
        if frame is not None:
            self._captured_frames.append(frame)
            self.left_preview.set_captured_frames(
                self._captured_frames,
                active_shot=len(self._captured_frames),
            )

        try:
            SoundManager.get().play_pop()
        except Exception:
            pass

        QTimer.singleShot(180, self._after_shutter_burst)

    def _after_shutter_burst(self):
        self._shutter_burst = False
        self.update()
        if self._state != "capturing":
            return
        if len(self._captured_frames) >= self._target_shots:
            self._finish_capture()
        else:
            QTimer.singleShot(320, self._begin_next_shot)

    def _finish_capture(self):
        self._countdown_timer.stop()
        self._apply_live_flash(0.0)
        self.left_preview.hide()
        self.btn_quick_timer.hide()
        self.outside_bar.hide()

        if not self._captured_frames:
            self._enter_ready_mode()
            return

        layout_key = self.combo_layout.currentData() or "strip_4"
        frame_key = self.combo_frame.currentData() or "white"
        border_key = self.combo_border.currentData() or "none"
        # Render strictly in memory — do NOT auto-save to disk!
        pil_img = render_photobooth_image(
            self._captured_frames,
            layout_key=layout_key,
            frame_theme_key=frame_key,
            border_key=border_key,
        )
        self._pending_image = pil_img
        self._pending_layout_key = layout_key
        self._last_saved_path = None
        self._already_saved = False

        rgb_arr = np.ascontiguousarray(np.array(pil_img.convert("RGB")))
        h, w = rgb_arr.shape[:2]
        qimg = QImage(rgb_arr.data, w, h, w * 3, QImage.Format.Format_RGB888).copy()
        self._preview_pm = QPixmap.fromImage(qimg)

        self._state = "preview"
        self.lbl_title.setText("PHOTOBOOTH PREVIEW")
        self.lbl_title.show()
        self.options_widget.hide()
        self.preview_widget.show()
        self.container_widget.show()

        auto_save = bool(getattr(self, "_autosave_enabled", False))
        if auto_save:
            # Save strictly ONCE and lock button so it can never double-save!
            self._save_current_photo(auto=True)
        else:
            self.btn_save.setText("Save")
            self.btn_save.setEnabled(True)
            self.lbl_saved_info.setText("Not saved yet")
            self.lbl_saved_info.setStyleSheet("color: #FFFF55; background: transparent;")
        self._reposition_container()
        self._update_preview_pixmap()

    def _save_current_photo(self, auto: bool = False):
        if self._already_saved or self._pending_image is None:
            return
        # Lock immediately BEFORE disk write to prevent rapid double-click duplicate saves
        self._already_saved = True
        self.btn_save.setText("Saved")
        self.btn_save.setEnabled(False)
        out_path = save_photobooth_image(self._pending_image, layout_key=self._pending_layout_key)
        self._last_saved_path = out_path
        prefix = "Auto-saved" if auto else "Saved"
        self.lbl_saved_info.setText(f"{prefix}: {out_path.name}")
        self.lbl_saved_info.setStyleSheet("color: #55FF55; background: transparent;")
        try:
            SoundManager.get().play_levelup()
        except Exception:
            pass
        self.photo_saved.emit(out_path.name)

    def _update_preview_pixmap(self):
        if self._preview_pm and not self._preview_pm.isNull():
            max_w = max(140, self.container_widget.width() - 40)
            max_h = max(160, self.container_widget.height() - 140)
            scaled = self._preview_pm.scaled(
                max_w, max_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.lbl_preview_img.setPixmap(scaled)

    def _open_output_folder(self):
        target = self._last_saved_path.parent if self._last_saved_path else None
        if target is None:
            from config import DATABASE_DIR
            target = Path(DATABASE_DIR) / "photobooth"
            target.mkdir(parents=True, exist_ok=True)
        if target.exists():
            try:
                os.startfile(str(target))
            except Exception:
                pass

    def showEvent(self, event):
        super().showEvent(event)
        self._user_flash_override = None
        self._enter_ready_mode()

    def hideEvent(self, event):
        self._countdown_timer.stop()
        self._apply_live_flash(0.0)
        # Keep active filter running seamlessly in normal mode if user chose one!
        self.left_preview.hide()
        self.btn_quick_timer.hide()
        self.outside_bar.hide()
        super().hideEvent(event)

    def _get_container_rect(self) -> QRect:
        if self._state == "preview":
            return self.fit_standard_dialog()
        if self._state == "options":
            # Dock Options on the right edge so the live camera face preview stays clear & unobstructed
            margin = 10
            lp_right = self.left_preview.geometry().right() + 10 if self.left_preview.isVisible() else margin
            max_w = max(210, self.width() - lp_right - margin)
            target_w = max(220, min(280, int(self.width() * 0.34)))
            w = min(max_w, target_w)
            h = min(max(260, self.height() - 28), 388)
            x = max(lp_right, self.width() - w - margin)
            y = (self.height() - h) // 2
            return QRect(x, y, w, h)
        # In Ready / Capturing: outside bar anchored cleanly near bottom
        w = min(max(240, self.width() - 24), 360)
        h = 78
        return QRect((self.width() - w) // 2, max(54, self.height() - h - 12), w, h)

    def _reposition_container(self):
        if not hasattr(self, "container_widget"):
            return

        # Compute bottom bar rect first so left_preview + quick_timer NEVER collide with outside_bar or top badge!
        top_safe = 48
        bar_h = 78
        timer_reserve = 34 if self._state in ("ready", "options") else 0
        bottom_safe = (self.height() - bar_h - 20) if self._state in ("ready", "capturing") else (self.height() - 16)
        usable_h = max(110, bottom_safe - top_safe - timer_reserve)

        lp_w = max(84, min(168, int(self.width() * 0.24)))
        lp_h = min(usable_h, max(100, min(330, int(self.height() * 0.50))))
        group_h = lp_h + timer_reserve
        lp_y = top_safe + max(0, (bottom_safe - top_safe - group_h) // 2)
        self.left_preview.setGeometry(10, lp_y, lp_w, lp_h)
        self._align_quick_timer()

        rect = self._get_container_rect()
        if self._state in ("ready", "capturing"):
            self.outside_bar.setGeometry(rect)
            inner_w = max(180, rect.width() - 12)
            self.btn_exit_ready.setFixedWidth(inner_w)
            if self._state == "ready":
                w_snap = int(inner_w * 0.44)
                w_opt = int(inner_w * 0.30)
                w_mir = max(60, inner_w - 12 - w_snap - w_opt)
                self.btn_shutter.setFixedWidth(w_snap)
                self.btn_options.setFixedWidth(w_opt)
                self.btn_live_mirror.setFixedWidth(w_mir)
            else:
                self.btn_live_mirror.setFixedWidth(inner_w)
        else:
            self.container_widget.setFixedSize(rect.width(), rect.height())
            self.container_widget.move(rect.x(), rect.y())
            inner_w = max(150, rect.width() - 28)
            half_t = (inner_w - 6) // 2
            self.btn_pb_autosave.setFixedWidth(half_t)
            self.btn_pb_nametag.setFixedWidth(inner_w - 6 - half_t)
            self.btn_options_done.setFixedWidth(inner_w)
            if self._state == "preview":
                third_w = max(60, (inner_w - 12) // 3)
                rem_w = inner_w - 12 - third_w * 2
                self.btn_save.setFixedWidth(third_w)
                self.btn_retake.setFixedWidth(third_w)
                self.btn_folder.setFixedWidth(rem_w)
                self.btn_done.setFixedWidth(inner_w)
                self._update_preview_pixmap()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._state in ("ready", "options", "capturing"):
            pos = event.position().toPoint()
            in_ui = (
                (self.outside_bar.isVisible() and self.outside_bar.geometry().contains(pos))
                or (self.container_widget.isVisible() and self.container_widget.geometry().contains(pos))
                or (self.btn_quick_timer.isVisible() and self.btn_quick_timer.geometry().contains(pos))
            )
            if not in_ui:
                pwin = self.window()
                view = getattr(pwin, "view", None)
                if view is not None and view.trigger_damage_at(pos):
                    return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape and not event.isAutoRepeat():
            if self._state in ("capturing", "options"):
                self._enter_ready_mode()
            else:
                self._close_screen()
            return
        if key == Qt.Key.Key_Space and self._state == "ready" and not event.isAutoRepeat():
            self._start_capture()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        if self._state == "ready":
            # Clean unobstructed live camera view with subtle top mode pill (true lowercase 's')
            lkey = self.combo_layout.currentData() or "strip_4"
            lbl = LAYOUTS_BY_KEY.get(lkey, PHOTOBOOTH_LAYOUTS[0]).label
            sec = int(self.combo_timer.currentData() or 0)
            prefix = f"PHOTOBOOTH · {lbl} · "
            num_str = str(sec)
            mc_f = get_mc_font(8, bold=True)
            low_f = get_mc_lowercase_font(6, bold=True)
            painter.setFont(mc_f)
            fm_mc = painter.fontMetrics()
            pw_pre = fm_mc.horizontalAdvance(prefix)
            pw_num = fm_mc.horizontalAdvance(num_str)
            painter.setFont(low_f)
            pw_s = painter.fontMetrics().horizontalAdvance("s")
            total_tw = pw_pre + pw_num + 1 + pw_s
            pill_w = min(max(220, total_tw + 20), self.width() - 24)
            badge = QRect((self.width() - pill_w) // 2, 14, pill_w, 26)
            painter.fillRect(badge, QColor(0, 0, 0, 165))
            tx = badge.x() + max(6, (badge.width() - total_tw) // 2)
            base_y = badge.center().y() + (fm_mc.ascent() - fm_mc.descent()) // 2
            for dx, dy, col in ((1, 1, QColor("#383838")), (0, 0, QColor("#FFFF55"))):
                painter.setPen(col)
                painter.setFont(mc_f)
                painter.drawText(tx + dx, base_y + dy, prefix + num_str)
                painter.setFont(low_f)
                painter.drawText(tx + pw_pre + pw_num + 1 + dx, base_y + dy, "s")
        elif self._state == "capturing":
            if self._shutter_burst:
                key = self._effective_flash_key()
                if key != "off":
                    hex_col = resolve_flash_hex(key, len(self._captured_frames)) or "#FFFFFF"
                    c = QColor(hex_col)
                    painter.fillRect(self.rect(), QColor(c.red(), c.green(), c.blue(), 195))

            shot_no = min(len(self._captured_frames) + 1, self._target_shots)
            badge = QRect((self.width() - 150) // 2, 16, 150, 28)
            painter.fillRect(badge, QColor(0, 0, 0, 175))
            painter.setFont(get_mc_font(9, bold=True))
            draw_mc_text(painter, f"SHOT {shot_no} / {self._target_shots}", badge, color=QColor("#FFFF55"))

            if self._countdown_sec > 0:
                num_str = str(self._countdown_sec)
                painter.setFont(get_mc_font(44, bold=True))
                nw = painter.fontMetrics().horizontalAdvance(num_str)
                painter.setFont(get_mc_lowercase_font(31, bold=True))
                sw = painter.fontMetrics().horizontalAdvance("s")
                cx0 = (self.width() - (nw + 2 + sw)) // 2
                _draw_mc_seconds_text(
                    painter,
                    num_str,
                    cx0,
                    self.height() // 2,
                    num_pt=44,
                    color=QColor("#FFFFFF"),
                    shadow_color=QColor("#000000"),
                    shadow_offset=4,
                )
        elif self._state == "options":
            # No dark scrim behind Options so user clearly sees live face + filters!
            self.draw_dialog_background(painter, self._get_container_rect(), scrim_alpha=0)
        else:
            self.draw_dialog_background(painter, self._get_container_rect(), scrim_alpha=155)

        painter.end()


class LiveLayoutOverlay(BaseOverlayScreen):
    """Right-docked transparent Live Layout & Filter overlay usable outside Photobooth (L / Options)."""

    closed = Signal()
    live_layout_changed = Signal(str, str, str)  # (layout_key or "off", frame_key, border_key)

    def __init__(self, controller, parent=None):
        super().__init__(parent=parent, scrim_alpha=0)
        self.controller = controller
        self._init_ui()

    def _init_ui(self):
        self.container_widget = QWidget(self)
        layout = QVBoxLayout(self.container_widget)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        lbl_title = QLabel("LIVE LAYOUT", self.container_widget)
        lbl_title.setFont(get_mc_font(11, bold=True))
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        layout.addWidget(lbl_title)

        def _row(label_text: str, combo: QComboBox):
            r = QHBoxLayout()
            r.setSpacing(6)
            lbl = QLabel(label_text, self.container_widget)
            lbl.setFont(get_mc_font(8, bold=True))
            lbl.setFixedWidth(56)
            lbl.setStyleSheet("color: #DCDCDC; background: transparent;")
            combo.setFont(get_mc_font(8, bold=True))
            combo.setStyleSheet(_COMBO_STYLE)
            r.addWidget(lbl)
            r.addWidget(combo, 1)
            layout.addLayout(r)

        self.combo_filter = QComboBox(self.container_widget)
        self.combo_filter.setIconSize(QSize(14, 14))
        self.combo_filter.setMaxVisibleItems(10)
        for key, lbl in PHOTOBOOTH_FILTERS:
            self.combo_filter.addItem(make_filter_icon(key), lbl, key)
        _row("Filter:", self.combo_filter)

        self.combo_layout = QComboBox(self.container_widget)
        self.combo_layout.addItem("Off (Single Cam)", "off")
        for item in PHOTOBOOTH_LAYOUTS:
            self.combo_layout.addItem(item.label, item.key)
        _row("Layout:", self.combo_layout)

        self.combo_frame = QComboBox(self.container_widget)
        self.combo_frame.setIconSize(QSize(14, 14))
        for key, lbl, bg_hex, fg_hex in PHOTOBOOTH_FRAME_THEMES:
            self.combo_frame.addItem(_make_frame_icon(bg_hex, fg_hex), lbl, key)
        _row("Frame:", self.combo_frame)

        self.combo_border = QComboBox(self.container_widget)
        self.combo_border.setIconSize(QSize(14, 14))
        for key, lbl in PHOTOBOOTH_BORDER_DECOR:
            self.combo_border.addItem(_make_border_icon(key), lbl, key)
        self.combo_border.setCurrentIndex(1)
        _row("Border:", self.combo_border)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.btn_clear = MinecraftButton("Reset", width=90, height=28, parent=self.container_widget)
        self.btn_close = MinecraftButton("Done", width=120, height=28, parent=self.container_widget)
        btn_row.addWidget(self.btn_clear, 1)
        btn_row.addWidget(self.btn_close, 1)
        layout.addSpacing(4)
        layout.addLayout(btn_row)

        self.combo_filter.currentIndexChanged.connect(self._apply_filter)
        self.combo_filter.highlighted.connect(self._on_filter_hovered)
        self.combo_layout.currentIndexChanged.connect(self._emit_layout)
        self.combo_layout.highlighted.connect(self._on_layout_hovered)
        self.combo_frame.currentIndexChanged.connect(self._emit_layout)
        self.combo_frame.highlighted.connect(self._on_frame_hovered)
        self.combo_border.currentIndexChanged.connect(self._emit_layout)
        self.combo_border.highlighted.connect(self._on_border_hovered)
        self.btn_clear.clicked.connect(self._reset_all)
        self.btn_close.clicked.connect(self._close_screen)

    def _apply_filter(self):
        fkey = self.combo_filter.currentData() or "none"
        if hasattr(self.controller, "set_photobooth_filter"):
            self.controller.set_photobooth_filter(fkey)

    def _on_filter_hovered(self, idx: int):
        fkey = self.combo_filter.itemData(idx)
        if fkey and hasattr(self.controller, "set_photobooth_filter"):
            self.controller.set_photobooth_filter(fkey)

    def _emit_layout(self):
        lkey = self.combo_layout.currentData() or "off"
        fkey = self.combo_frame.currentData() or "white"
        bkey = self.combo_border.currentData() or "none"
        self.live_layout_changed.emit(lkey, fkey, bkey)

    def _on_layout_hovered(self, idx: int):
        lkey = self.combo_layout.itemData(idx)
        if lkey:
            self.live_layout_changed.emit(
                lkey,
                self.combo_frame.currentData() or "white",
                self.combo_border.currentData() or "none",
            )

    def _on_frame_hovered(self, idx: int):
        fkey = self.combo_frame.itemData(idx)
        if fkey:
            self.live_layout_changed.emit(
                self.combo_layout.currentData() or "off",
                fkey,
                self.combo_border.currentData() or "none",
            )

    def _on_border_hovered(self, idx: int):
        bkey = self.combo_border.itemData(idx)
        if bkey:
            self.live_layout_changed.emit(
                self.combo_layout.currentData() or "off",
                self.combo_frame.currentData() or "white",
                bkey,
            )

    def _reset_all(self):
        self.combo_filter.setCurrentIndex(0)
        self.combo_layout.setCurrentIndex(0)
        self._apply_filter()
        self._emit_layout()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self.controller, "get_photobooth_filter"):
            cur = self.controller.get_photobooth_filter() or "none"
            idx = self.combo_filter.findData(cur)
            if idx >= 0:
                self.combo_filter.blockSignals(True)
                self.combo_filter.setCurrentIndex(idx)
                self.combo_filter.blockSignals(False)
        if hasattr(self.controller, "get_live_layout"):
            lk, ft, bk = self.controller.get_live_layout()
            for combo, val in ((self.combo_layout, lk), (self.combo_frame, ft), (self.combo_border, bk)):
                i = combo.findData(val)
                if i >= 0:
                    combo.blockSignals(True)
                    combo.setCurrentIndex(i)
                    combo.blockSignals(False)
        self._reposition_container()

    def _get_container_rect(self) -> QRect:
        margin = 10
        w = max(216, min(276, int(self.width() * 0.34), self.width() - margin * 2))
        h = min(max(210, self.height() - 28), 248)
        x = max(margin, self.width() - w - margin)
        y = (self.height() - h) // 2
        return QRect(x, y, w, h)

    def _reposition_container(self):
        if not hasattr(self, "container_widget"):
            return
        rect = self._get_container_rect()
        self.container_widget.setFixedSize(rect.width(), rect.height())
        self.container_widget.move(rect.x(), rect.y())
        inner_w = max(140, rect.width() - 28)
        half_w = (inner_w - 6) // 2
        self.btn_clear.setFixedWidth(half_w)
        self.btn_close.setFixedWidth(inner_w - 6 - half_w)

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        if not self._get_container_rect().contains(pos):
            if event.button() == Qt.MouseButton.LeftButton:
                pwin = self.window()
                view = getattr(pwin, "view", None)
                if view is not None and view.has_hit_target_at(pos):
                    view.trigger_damage_at(pos)
                    return
            self._close_screen()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        self.draw_dialog_background(painter, self._get_container_rect(), scrim_alpha=0)
        painter.end()
