import time
from PySide6.QtCore import Qt, QRect, QTimer
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QWidget

from ui.mc_assets import get_mc_font


MIN_HOLD_SEC = 0.65
MAX_WAIT_SEC = 2.40
FADE_OUT_SEC = 0.36


class IntroOverlay(QWidget):
    """Minimalist pure-black intro where 'MINEFACE' text fills left-to-right as the loading progress."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._start_ts = time.monotonic()
        self._camera_ready = False
        self._fade_start_ts = None
        self._progress = 0.0
        self._opacity = 1.0

        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    def notify_camera_ready(self) -> None:
        if not self._camera_ready:
            self._camera_ready = True

    def _on_tick(self) -> None:
        now = time.monotonic()
        elapsed = now - self._start_ts

        if self._fade_start_ts is None:
            target_p = 1.0 if self._camera_ready else min(0.88, (elapsed / 1.35) * 0.88)
            self._progress += (target_p - self._progress) * 0.24
            if (self._camera_ready and elapsed >= MIN_HOLD_SEC and self._progress >= 0.97) or elapsed >= MAX_WAIT_SEC:
                self._progress = 1.0
                self._fade_start_ts = now
        else:
            ft = (now - self._fade_start_ts) / FADE_OUT_SEC
            if ft >= 1.0:
                self._opacity = 0.0
                self._timer.stop()
                self.hide()
                return
            self._opacity = (1.0 - ft) ** 2

        self.update()

    def paintEvent(self, event):
        if self._opacity <= 0.005:
            return

        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setOpacity(self._opacity)

        # Pure solid black background — zero borders, zero icons, zero separate bars
        painter.fillRect(self.rect(), QColor("#000000"))

        title = "MINEFACE"
        font_pt = max(18, min(36, int(w * 0.065)))
        font = get_mc_font(font_pt, bold=True)
        painter.setFont(font)
        fm = painter.fontMetrics()

        tw = fm.horizontalAdvance(title)
        th = fm.height() + 8
        tx = (w - tw) // 2
        ty = (h - th) // 2
        text_rect = QRect(tx, ty, tw + 4, th)

        # 1. Unfilled dim text track
        painter.setPen(QColor("#2E2E2E"))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)

        # 2. Bright white filled text clipped smoothly left -> right by progress
        fill_w = int(round(tw * max(0.0, min(1.0, self._progress))))
        if fill_w > 0:
            painter.save()
            painter.setClipRect(QRect(tx, ty, fill_w + 1, th))
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
            painter.restore()

        painter.end()
