import time
from dataclasses import dataclass
from typing import List
from PySide6.QtCore import Qt, QRect, QTimer
from PySide6.QtGui import QPainter, QColor, QPixmap
from PySide6.QtWidgets import QWidget

from ui.mc_assets import MCAssets, get_mc_font, get_mc_font_metrics, draw_mc_text


# Exact Minecraft Java Edition AdvancementToast.java / ToastComponent.java constants
TOAST_LOGICAL_W = 160
TOAST_LOGICAL_H = 32
SLIDE_IN_SEC = 0.60
DISPLAY_HOLD_SEC = 5.00
SLIDE_OUT_SEC = 0.60
TOTAL_LIFE_SEC = SLIDE_IN_SEC + DISPLAY_HOLD_SEC + SLIDE_OUT_SEC
MAX_VISIBLE_TOASTS = 4


@dataclass
class _ToastItem:
    title: str
    subtitle: str
    frame_type: str  # "task" (HADIR), "goal" (TELAT), "late_over" (>15m ALPA)
    icon_key: str
    created_at: float


def _build_vanilla_toast_panel() -> QPixmap:
    """Membangun sprite toast 160x32 piksel 1:1 sesuai Minecraft Java toasts.png."""
    pm = QPixmap(TOAST_LOGICAL_W, TOAST_LOGICAL_H)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    w, h = TOAST_LOGICAL_W, TOAST_LOGICAL_H

    # 1. Outer black outline (1px) dengan sudut notched 1px khas Minecraft
    black = QColor("#000000")
    p.fillRect(1, 0, w - 2, 1, black)
    p.fillRect(1, h - 1, w - 2, 1, black)
    p.fillRect(0, 1, 1, h - 2, black)
    p.fillRect(w - 1, 1, 1, h - 2, black)
    p.fillRect(1, 1, 1, 1, black)
    p.fillRect(w - 2, 1, 1, 1, black)
    p.fillRect(1, h - 2, 1, 1, black)
    p.fillRect(w - 2, h - 2, 1, 1, black)

    # 2. Inner gray pixel bevel (#555555) + recessed corners (#373737)
    bevel = QColor("#555555")
    corner_dark = QColor("#373737")
    p.fillRect(2, 1, w - 4, 1, bevel)
    p.fillRect(2, h - 2, w - 4, 1, bevel)
    p.fillRect(1, 2, 1, h - 4, bevel)
    p.fillRect(w - 2, 2, 1, h - 4, bevel)
    p.fillRect(2, 2, 1, 1, corner_dark)
    p.fillRect(w - 3, 2, 1, 1, corner_dark)
    p.fillRect(2, h - 3, 1, 1, corner_dark)
    p.fillRect(w - 3, h - 3, 1, 1, corner_dark)

    # 3. Inner shadow lip (#141414) + charcoal fill (#212121)
    p.fillRect(2, 2, w - 4, h - 4, QColor("#141414"))
    p.fillRect(3, 3, w - 6, h - 6, QColor("#212121"))

    # Re-apply recessed inner corners agar pixel-art identik
    p.fillRect(2, 2, 1, 1, bevel)
    p.fillRect(w - 3, 2, 1, 1, bevel)
    p.fillRect(2, h - 3, 1, 1, bevel)
    p.fillRect(w - 3, h - 3, 1, 1, bevel)

    p.end()
    return pm


def _build_badge_frame(frame_type: str) -> QPixmap:
    """Frame 22x22 piksel di sekitar ikon 16x16 (khas advancement task/goal/challenge)."""
    pm = QPixmap(22, 22)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    if frame_type == "goal":
        outer, mid, hi, inner = "#2D1806", "#DCA41A", "#FFF287", "#3A2A10"
    elif frame_type == "late_over":
        outer, mid, hi, inner = "#250606", "#B82A2A", "#FF8585", "#351414"
    else:
        # Task / Advancement Made (emerald-gold vanilla accent)
        outer, mid, hi, inner = "#1B261B", "#3A8F3A", "#8DFF8D", "#1E301E"

    p.fillRect(1, 0, 20, 22, QColor(outer))
    p.fillRect(0, 1, 22, 20, QColor(outer))
    p.fillRect(2, 1, 18, 20, QColor(mid))
    p.fillRect(1, 2, 20, 18, QColor(mid))
    p.fillRect(2, 1, 18, 1, QColor(hi))
    p.fillRect(1, 2, 1, 18, QColor(hi))
    p.fillRect(3, 3, 16, 16, QColor(inner))
    p.end()
    return pm


class AdvancementToastOverlay(QWidget):
    """Overlay toast Advancement 100% Minecraft Java (160x32, slide kanan-atas, 5 detik)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.mc_assets = MCAssets.get()

        self._toasts: List[_ToastItem] = []
        self._panel_pm = _build_vanilla_toast_panel()
        self._frames = {
            "task": _build_badge_frame("task"),
            "goal": _build_badge_frame("goal"),
            "late_over": _build_badge_frame("late_over"),
        }

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._on_anim_tick)

    def push(
        self,
        title: str,
        subtitle: str,
        frame_type: str = "task",
        icon_key: str = "icon_book",
    ) -> None:
        item = _ToastItem(
            title=title,
            subtitle=subtitle,
            frame_type=frame_type if frame_type in self._frames else "task",
            icon_key=icon_key,
            created_at=time.monotonic(),
        )
        self._toasts.append(item)
        if len(self._toasts) > MAX_VISIBLE_TOASTS:
            self._toasts = self._toasts[-MAX_VISIBLE_TOASTS:]
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def _on_anim_tick(self):
        now = time.monotonic()
        self._toasts = [t for t in self._toasts if (now - t.created_at) < TOTAL_LIFE_SEC]
        if not self._toasts:
            self._anim_timer.stop()
        self.update()

    @staticmethod
    def _slide_progress(elapsed: float) -> float:
        """Mengembalikan 0.0 (tersembunyi di luar kanan) .. 1.0 (tampil penuh)."""
        if elapsed < SLIDE_IN_SEC:
            u = max(0.0, min(1.0, elapsed / SLIDE_IN_SEC))
            # Cubic-out ease masuk (identik ToastComponent.java)
            return 1.0 - (1.0 - u) ** 3
        if elapsed < (SLIDE_IN_SEC + DISPLAY_HOLD_SEC):
            return 1.0
        out_t = (elapsed - SLIDE_IN_SEC - DISPLAY_HOLD_SEC) / SLIDE_OUT_SEC
        u = max(0.0, min(1.0, out_t))
        return 1.0 - (u ** 3)

    def paintEvent(self, event):
        if not self._toasts:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        now = time.monotonic()
        # Skala 2x penuh (320x64) pada layar >= 420px, atau presisi 1.8x (288x58) di portrait 400px
        scale = 2.0 if self.width() >= 420 else 1.8
        toast_w = int(round(TOAST_LOGICAL_W * scale))
        toast_h = int(round(TOAST_LOGICAL_H * scale))
        # Di layar sempit mulai di bawah tombol top HUD (y=54); di layar lebar di pojok kanan atas (y=10)
        base_y = 10 if self.width() >= 640 else 54
        gap_y = int(round(3 * scale))

        title_pt = 9 if scale >= 2.0 else 8
        sub_pt = 8 if scale >= 2.0 else 7
        title_font = get_mc_font(title_pt, bold=True)
        sub_font = get_mc_font(sub_pt, bold=False)
        sub_fm = get_mc_font_metrics(sub_pt, bold=False)

        for idx, toast in enumerate(self._toasts):
            elapsed = now - toast.created_at
            prog = self._slide_progress(elapsed)
            if prog <= 0.001:
                continue

            x = int(round(self.width() - (toast_w + 4) * prog))
            y = base_y + idx * (toast_h + gap_y)

            # 1. Gambar panel toasts.png 160x32
            painter.drawPixmap(QRect(x, y, toast_w, toast_h), self._panel_pm)

            # 2. Frame ikon 22x22 + ikon item 16x16 di kiri (logical 5,5)
            frame_sz = int(round(22 * scale))
            fx = x + int(round(5 * scale))
            fy = y + int(round(5 * scale))
            frame_pm = self._frames.get(toast.frame_type, self._frames["task"])
            painter.drawPixmap(QRect(fx, fy, frame_sz, frame_sz), frame_pm)

            icon_pm = self.mc_assets.textures.get(toast.icon_key) or self.mc_assets.textures.get("icon_book")
            if icon_pm and not icon_pm.isNull():
                icon_sz = int(round(16 * scale))
                ix = x + int(round(8 * scale))
                iy = y + int(round(8 * scale))
                painter.drawPixmap(QRect(ix, iy, icon_sz, icon_sz), icon_pm)

            # 3. Teks 2 baris (logical x=31)
            text_x = x + int(round(31 * scale))
            text_w = toast_w - int(round(36 * scale))
            line1_rect = QRect(text_x, y + int(round(5 * scale)), text_w, int(round(12 * scale)))
            line2_rect = QRect(text_x, y + int(round(17 * scale)), text_w, int(round(11 * scale)))

            if toast.frame_type == "goal":
                title_color, title_shadow = QColor("#FFAA00"), QColor("#4A2E00")
            elif toast.frame_type == "late_over":
                title_color, title_shadow = QColor("#FF5555"), QColor("#4A1414")
            else:
                title_color, title_shadow = QColor("#FFFF55"), QColor("#3F3F15")

            painter.setFont(title_font)
            draw_mc_text(
                painter,
                toast.title,
                line1_rect,
                align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                color=title_color,
                shadow_color=title_shadow,
                shadow_offset=1,
            )

            painter.setFont(sub_font)
            elided_sub = sub_fm.elidedText(toast.subtitle, Qt.TextElideMode.ElideRight, text_w)
            draw_mc_text(
                painter,
                elided_sub,
                line2_rect,
                align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                color=QColor("#FFFFFF"),
                shadow_color=QColor("#3F3F3F"),
                shadow_offset=1,
            )

        painter.end()
