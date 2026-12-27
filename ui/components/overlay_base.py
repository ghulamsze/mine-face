"""
Kelas Dasar Layar Overlay Minecraft (ui/components/overlay_base.py).
Menyediakan utilitas scrim gelap, penengahan panel dialog,
pengelolaan fokus, dan penanganan tombol ESC untuk layar menu, registrasi, database, dan remove.
"""

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtCore import Qt, Signal, QRect


class BaseOverlayScreen(QWidget):
    """Kelas dasar untuk seluruh layar overlay bertema Minecraft."""
    closed = Signal()

    def __init__(self, parent=None, scrim_alpha=160):
        super().__init__(parent)
        self.scrim_alpha = scrim_alpha
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, event):
        """Menggambar background scrim gelap default."""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, self.scrim_alpha))
        painter.end()

    def fit_dialog_rect(
        self,
        pref_w: int,
        pref_h: int,
        max_w: int,
        max_h: int,
        w_ratio: float = 0.90,
        h_ratio: float = 0.86,
        margin: int = 12,
    ) -> QRect:
        """Computes a centered dialog rect that never overflows on small/minimized windows and scales cleanly when maximized."""
        avail_w = max(120, self.width() - margin * 2)
        avail_h = max(120, self.height() - margin * 2)
        target_w = max(pref_w, min(max_w, int(self.width() * w_ratio)))
        target_h = max(pref_h, min(max_h, int(self.height() * h_ratio)))
        w = min(avail_w, target_w)
        h = min(avail_h, target_h)
        return QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)

    def fit_standard_dialog(self) -> QRect:
        """Unified dialog size shared across all modal screens (balanced on small and maximized windows)."""
        return self.fit_dialog_rect(356, 468, 560, 560, w_ratio=0.88, h_ratio=0.84, margin=14)

    def _get_container_rect(self) -> QRect:
        """Menghitung bounding rect container default."""
        return self.fit_standard_dialog()

    def _reposition_container(self):
        """Menengahkan container_widget secara proporsional sesuai _get_container_rect()."""
        if hasattr(self, "container_widget") and self.container_widget is not None:
            rect = self._get_container_rect()
            self.container_widget.setFixedSize(rect.width(), rect.height())
            self.container_widget.move(rect.x(), rect.y())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_container()

    def showEvent(self, event):
        super().showEvent(event)
        self.setFocus()
        self._reposition_container()

    def _close_screen(self):
        """Menutup layar overlay dan memancarkan sinyal closed."""
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, event):
        """Penanganan tombol Escape default untuk menutup overlay."""
        if event.key() == Qt.Key.Key_Escape and not event.isAutoRepeat():
            self._close_screen()
            return
        super().keyPressEvent(event)

    def draw_dialog_background(self, painter: QPainter, rect: QRect, scrim_alpha: int = 180):
        """Menggambar background scrim dan panel box abu-abu khas Minecraft."""
        painter.fillRect(self.rect(), QColor(0, 0, 0, scrim_alpha))
        painter.fillRect(rect, QColor(45, 45, 45, 230))
        painter.setPen(QPen(QColor(160, 160, 160), 3))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor(30, 30, 30), 1))
        painter.drawRect(rect.adjusted(2, 2, -2, -2))
