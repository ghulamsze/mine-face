import time
import math
from typing import Optional, Dict
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPolygon, QPainterPath
from PySide6.QtCore import Qt, QRect, QTimer, QPoint

from ui.mc_assets import MCAssets, get_mc_font, draw_mc_text
from registration.registration_session import RegistrationStatus


STEP_LABELS = {
    "FRONT": "LOOK STRAIGHT",
    "RIGHT": "TURN RIGHT ->",
    "LEFT": "<- TURN LEFT",
    "UP": "TILT HEAD UP ^",
    "DOWN": "TILT HEAD DOWN v",
}

STATUS_HINTS = {
    RegistrationStatus.WAITING_POSE: "HOLD POSE STEADY...",
    RegistrationStatus.NO_FACE: "LOOK AT CAMERA",
    RegistrationStatus.MULTIPLE_FACES: "ONLY 1 FACE ALLOWED",
    RegistrationStatus.PARTIAL_OUT_OF_FRAME: "KEEP FACE IN CENTER",
    RegistrationStatus.TOO_SMALL: "MOVE CLOSER",
    RegistrationStatus.TOO_DARK: "LIGHTING TOO DARK",
    RegistrationStatus.BLURRY: "HOLD STILL",
    RegistrationStatus.NEED_VARIATION: "ADJUST ANGLE SLIGHTLY",
    RegistrationStatus.SAMPLE_ACCEPTED: "SAMPLE CAPTURED!",
    RegistrationStatus.STEP_COMPLETE: "STEP COMPLETED!",
    RegistrationStatus.READY: "SCAN COMPLETE!",
}


class ScanOverlay(QWidget):
    """Overlay pemindaian wajah terpandu (Guided Face Scan) bertema Minecraft."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.mc_assets = MCAssets.get()
        self.video_rect = QRect()

        # Data progress registrasi
        self.current_step = "FRONT"
        self.step_index = 0
        self.step_count = 5
        self.step_samples = 0
        self.samples_per_step = 2
        self.sample_count = 0
        self.target_samples = 10
        self.last_status = RegistrationStatus.INACTIVE
        self.is_ready = False

        # Flash efek langkah selesai
        self.last_step_complete_time = 0.0
        self.prev_step_index = 0

        # Animation timer (30 FPS, hanya aktif saat widget tampak)
        self.anim_timer = QTimer(self)
        self.anim_timer.setInterval(33)
        self.anim_timer.timeout.connect(self.update)

    def showEvent(self, event):
        super().showEvent(event)
        self.anim_timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.anim_timer.stop()

    def set_video_rect(self, rect: QRect):
        self.video_rect = rect
        self.update()

    def set_progress(self, progress: Dict):
        """Menerima snapshot progres dari controller.get_registration_progress()."""
        if not progress:
            return

        new_step_idx = progress.get("step_index", 0)
        if new_step_idx > self.step_index:
            self.last_step_complete_time = time.monotonic()

        self.current_step = progress.get("current_step", "FRONT")
        self.step_index = new_step_idx
        self.step_count = progress.get("step_count", 5)
        self.step_samples = progress.get("step_samples", 0)
        self.samples_per_step = progress.get("samples_per_step", 2)
        self.sample_count = progress.get("sample_count", 0)
        self.target_samples = progress.get("target_samples", 10)
        self.last_status = progress.get("last_status", RegistrationStatus.INACTIVE)
        self.is_ready = progress.get("is_ready", False)

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        vrect = self.video_rect if self.video_rect.isValid() and self.video_rect.width() > 50 else self.rect()
        t = time.monotonic()

        # 1. Gambar Corner Brackets berdenyut
        self._draw_corner_brackets(painter, vrect, t)

        # 2. Gambar Sweeping Scan Line
        self._draw_scan_line(painter, vrect, t)

        # 3. Banner Instruksi Langkah di Atas
        self._draw_instruction_banner(painter, vrect, t)

        # 4. Indikator Pips Langkah (Step Progress)
        self._draw_step_pips(painter, vrect, t)

        # 5. Quality Hints di Bawah
        self._draw_quality_hint(painter, vrect, t)

        painter.end()

    def _draw_corner_brackets(self, painter: QPainter, rect: QRect, t: float):
        """Menggambar sudut siku berdenyut di sekeliling area video."""
        alpha = int(170 + 80 * math.sin(t * 5.0))
        bracket_color = QColor(85, 255, 85, max(50, min(255, alpha)))
        pen = QPen(bracket_color, 3)
        painter.setPen(pen)

        margin = 12
        bracket_len = 24

        x1 = rect.x() + margin
        y1 = rect.y() + margin
        x2 = rect.x() + rect.width() - margin
        y2 = rect.y() + rect.height() - margin

        # Top-Left
        painter.drawLine(x1, y1, x1 + bracket_len, y1)
        painter.drawLine(x1, y1, x1, y1 + bracket_len)

        # Top-Right
        painter.drawLine(x2, y1, x2 - bracket_len, y1)
        painter.drawLine(x2, y1, x2, y1 + bracket_len)

        # Bottom-Left
        painter.drawLine(x1, y2, x1 + bracket_len, y2)
        painter.drawLine(x1, y2, x1, y2 - bracket_len)

        # Bottom-Right
        painter.drawLine(x2, y2, x2 - bracket_len, y2)
        painter.drawLine(x2, y2, x2, y2 - bracket_len)

    def _draw_scan_line(self, painter: QPainter, rect: QRect, t: float):
        """Menggambar garis pemindai horizontal yang bergerak menyapu frame."""
        margin = 14
        h = max(10, rect.height() - margin * 2)
        scan_y = rect.y() + margin + int(((t * 0.45) % 1.0) * h)

        # Garis utama pemindai
        painter.setPen(QPen(QColor(85, 255, 255, 140), 2))
        painter.drawLine(rect.x() + margin, scan_y, rect.x() + rect.width() - margin, scan_y)

        # Glow halus di sekitar garis
        glow_rect = QRect(rect.x() + margin, scan_y - 2, rect.width() - margin * 2, 5)
        painter.fillRect(glow_rect, QColor(85, 255, 255, 40))

    def _draw_instruction_banner(self, painter: QPainter, rect: QRect, t: float):
        """Banner instruksi orientasi pose langkah aktif di bagian atas frame."""
        banner_w = min(280, rect.width() - 30)
        banner_h = 36
        bx = rect.x() + (rect.width() - banner_w) // 2
        by = rect.y() + 20
        banner_rect = QRect(bx, by, banner_w, banner_h)

        # Background kotak Minecraft
        painter.fillRect(banner_rect, QColor(0, 0, 0, 180))
        painter.setPen(QPen(QColor(255, 255, 255, 180), 2))
        painter.drawRect(banner_rect)

        # Teks instruksi
        if self.is_ready:
            step_text = "SCAN COMPLETE!"
        else:
            step_text = STEP_LABELS.get(self.current_step, "SCANNING FACE...")

        # Warna teks berdenyut
        text_font = get_mc_font(9, bold=True)
        painter.setFont(text_font)

        # Render teks instruksi
        draw_mc_text(
            painter,
            step_text,
            QRect(bx + 4, by + 4, banner_w - 8, banner_h - 8),
            align=Qt.AlignmentFlag.AlignCenter,
            color=QColor(255, 255, 85) if not self.is_ready else QColor(85, 255, 85),
            shadow_color=QColor(60, 60, 20),
            shadow_offset=1
        )

    def _draw_step_pips(self, painter: QPainter, rect: QRect, t: float):
        """Indikator pips langkah di bawah banner instruksi."""
        pip_sz = 10
        pip_spacing = 6
        total_pips = max(1, self.step_count)
        total_w = total_pips * pip_sz + (total_pips - 1) * pip_spacing
        start_x = rect.x() + (rect.width() - total_w) // 2
        start_y = rect.y() + 62

        # Cek efek flash sukses jika baru saja menyelesaikan langkah
        is_flashing = (t - self.last_step_complete_time) < 0.45

        for i in range(total_pips):
            px = start_x + i * (pip_sz + pip_spacing)
            py = start_y
            pip_rect = QRect(px, py, pip_sz, pip_sz)

            if i < self.step_index or self.is_ready:
                # Langkah selesai: hijau solid
                painter.fillRect(pip_rect, QColor(85, 255, 85))
                painter.setPen(QPen(QColor(0, 120, 0), 1))
                painter.drawRect(pip_rect)
            elif i == self.step_index:
                # Langkah aktif: kuning/putih berdenyut
                if is_flashing:
                    painter.fillRect(pip_rect, QColor(255, 255, 255))
                else:
                    pulse_val = int(180 + 75 * math.sin(t * 8.0))
                    painter.fillRect(pip_rect, QColor(255, 255, 85, pulse_val))
                painter.setPen(QPen(QColor(120, 120, 0), 1))
                painter.drawRect(pip_rect)
            else:
                # Langkah belum: abu-abu redup
                painter.fillRect(pip_rect, QColor(60, 60, 60, 180))
                painter.setPen(QPen(QColor(30, 30, 30), 1))
                painter.drawRect(pip_rect)

    def _draw_quality_hint(self, painter: QPainter, rect: QRect, t: float):
        """Petunjuk kualitas / status pemindaian di atas tombol cancel."""
        hint_text = STATUS_HINTS.get(self.last_status, "")
        if not hint_text:
            return

        hint_w = min(260, rect.width() - 40)
        hint_h = 24
        hx = rect.x() + (rect.width() - hint_w) // 2
        hy = rect.y() + rect.height() - hint_h - 96
        hint_rect = QRect(hx, hy, hint_w, hint_h)

        # Background semi-transparan
        painter.fillRect(hint_rect, QColor(0, 0, 0, 160))

        # Tentukan warna teks berdasarkan status
        if self.last_status in (RegistrationStatus.SAMPLE_ACCEPTED, RegistrationStatus.STEP_COMPLETE, RegistrationStatus.READY):
            txt_color = QColor(85, 255, 85)
            sh_color = QColor(20, 80, 20)
        elif self.last_status in (RegistrationStatus.TOO_DARK, RegistrationStatus.TOO_SMALL, RegistrationStatus.PARTIAL_OUT_OF_FRAME, RegistrationStatus.MULTIPLE_FACES, RegistrationStatus.BLURRY):
            txt_color = QColor(255, 85, 85)
            sh_color = QColor(80, 20, 20)
        else:
            txt_color = QColor(255, 255, 255)
            sh_color = QColor(50, 50, 50)

        font = get_mc_font(8)
        painter.setFont(font)
        draw_mc_text(
            painter,
            hint_text,
            hint_rect,
            align=Qt.AlignmentFlag.AlignCenter,
            color=txt_color,
            shadow_color=sh_color,
            shadow_offset=1
        )
