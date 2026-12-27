"""
Kelas Dasar Layar Overlay Minecraft (ui/components/overlay_base.py).
Menyediakan utilitas scrim gelap, penengahan panel dialog, navigasi keyboard 4-arah
(Up/Down/Left/Right + Enter) untuk seluruh dialog, dan penanganan tombol ESC.
"""

import time
from PySide6.QtWidgets import (
    QWidget, QAbstractButton, QComboBox, QLineEdit, QSpinBox,
    QTableWidget, QScrollArea, QApplication,
)
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtCore import Qt, Signal, QRect, QEvent, QPoint


class BaseOverlayScreen(QWidget):
    """Kelas dasar untuk seluruh layar overlay bertema Minecraft."""
    closed = Signal()

    def __init__(self, parent=None, scrim_alpha=160):
        super().__init__(parent)
        self.scrim_alpha = scrim_alpha
        self._dialog_nav_enabled = True
        self._nav_filtered_ids: set[int] = set()
        self._editing_spinbox: QSpinBox | None = None
        self._last_popup_close_ts: float = 0.0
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
        self._install_nav_filters()
        self.setFocus()
        self._reposition_container()

    def _close_screen(self):
        """Menutup layar overlay dan memancarkan sinyal closed."""
        self._set_editing_spinbox(None)
        self.hide()
        self.closed.emit()

    def _set_editing_spinbox(self, spin: QSpinBox | None):
        prev = self._editing_spinbox
        if prev is spin:
            return
        if prev is not None:
            prev.setProperty("mc_editing", False)
            prev.style().unpolish(prev)
            prev.style().polish(prev)
            prev.update()
        self._editing_spinbox = spin
        if spin is not None:
            spin.setProperty("mc_editing", True)
            spin.style().unpolish(spin)
            spin.style().polish(spin)
            spin.selectAll()
            spin.update()

    # ========================================================
    # UNIVERSAL 4-WAY ARROW + ENTER DIALOG NAVIGATION
    # ========================================================

    @staticmethod
    def _is_nav_widget(w: QWidget) -> bool:
        from ui.components.minecraft_button import MinecraftSlider

        if not isinstance(w, (QAbstractButton, QComboBox, MinecraftSlider, QLineEdit, QSpinBox, QTableWidget)):
            return False
        # Skip internal child line-edits / buttons owned by QSpinBox or QComboBox
        p = w.parentWidget()
        if isinstance(p, (QSpinBox, QComboBox)):
            return False
        return True

    def _install_nav_filters(self):
        if not self._dialog_nav_enabled:
            return
        for child in self.findChildren(QWidget):
            if self._is_nav_widget(child):
                wid = id(child)
                if wid not in self._nav_filtered_ids:
                    child.installEventFilter(self)
                    self._nav_filtered_ids.add(wid)
                    if isinstance(child, QComboBox) and child.view() is not None:
                        v = child.view()
                        if id(v) not in self._nav_filtered_ids:
                            v.installEventFilter(self)
                            self._nav_filtered_ids.add(id(v))

    def _get_navigable_widgets(self) -> list[QWidget]:
        items = []
        for child in self.findChildren(QWidget):
            if self._is_nav_widget(child) and child.isVisible() and child.isEnabled():
                if child.width() > 2 and child.height() > 2:
                    items.append(child)
        # Sort cleanly in reading order (top-to-bottom, left-to-right)
        items.sort(key=lambda w: (self._widget_center(w).y() // 12, self._widget_center(w).x()))
        return items

    def _widget_center(self, w: QWidget) -> QPoint:
        return w.mapTo(self, w.rect().center())

    def _focus_widget(self, target: QWidget):
        if target is None:
            return
        # Ensure scrolled widgets inside SettingsScreen's QScrollArea stay visible
        p = target.parentWidget()
        while p is not None and p is not self:
            if isinstance(p, QScrollArea):
                p.ensureWidgetVisible(target, 16, 24)
                break
            p = p.parentWidget()
        target.setFocus(Qt.FocusReason.TabFocusReason)
        target.update()

    def _group_into_rows(self, widgets: list[QWidget]) -> list[list[QWidget]]:
        """Groups visible navigable widgets into horizontal visual rows (left-to-right, top-to-bottom)."""
        by_y = sorted(widgets, key=lambda w: (self._widget_center(w).y(), self._widget_center(w).x()))
        rows: list[list[QWidget]] = []
        row_ys: list[float] = []
        for w in by_y:
            wy = float(self._widget_center(w).y())
            if rows and abs(wy - row_ys[-1]) <= 18.0:
                rows[-1].append(w)
                row_ys[-1] = sum(float(self._widget_center(x).y()) for x in rows[-1]) / len(rows[-1])
            else:
                rows.append([w])
                row_ys.append(wy)
        for row in rows:
            row.sort(key=lambda w: self._widget_center(w).x())
        return rows

    def _navigate_focus(self, key: int, current: QWidget | None) -> bool:
        self._set_editing_spinbox(None)
        widgets = self._get_navigable_widgets()
        if not widgets:
            return False

        rows = self._group_into_rows(widgets)
        flat = [w for row in rows for w in row]

        if current not in flat:
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Left):
                self._focus_widget(rows[-1][0])
            else:
                self._focus_widget(rows[0][0])
            return True

        if len(flat) == 1:
            return True

        r_idx, c_idx = 0, 0
        for ri, row in enumerate(rows):
            if current in row:
                r_idx = ri
                c_idx = row.index(current)
                break

        cur_row = rows[r_idx]

        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            step = 1 if key == Qt.Key.Key_Down else -1
            # Dense 7-column calendar grids move week-by-week vertically; normal 1..4-item rows flow left -> right -> next row left
            target_row = rows[(r_idx + step) % len(rows)]
            if len(cur_row) >= 5 and len(target_row) >= 5:
                cur_x = self._widget_center(current).x()
                best = min(target_row, key=lambda w: abs(self._widget_center(w).x() - cur_x))
                self._focus_widget(best)
            else:
                idx = flat.index(current)
                self._focus_widget(flat[(idx + step) % len(flat)])
            return True

        if key == Qt.Key.Key_Right:
            if c_idx + 1 < len(cur_row):
                self._focus_widget(cur_row[c_idx + 1])
            else:
                idx = flat.index(current)
                self._focus_widget(flat[(idx + 1) % len(flat)])
            return True

        if key == Qt.Key.Key_Left:
            if c_idx > 0:
                self._focus_widget(cur_row[c_idx - 1])
            else:
                idx = flat.index(current)
                self._focus_widget(flat[(idx - 1) % len(flat)])
            return True

        return False

    def _handle_nav_key(self, watched: QWidget, event) -> bool:
        from ui.components.minecraft_button import MinecraftSlider

        if not self._dialog_nav_enabled or not self.isVisible():
            return False
        if event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            return False

        # Unwrap internal QLineEdit owned by QSpinBox so spinbox navigation & Enter-to-edit work reliably
        if isinstance(watched, QLineEdit) and isinstance(watched.parentWidget(), QSpinBox):
            watched = watched.parentWidget()

        key = event.key()
        if key == Qt.Key.Key_Escape:
            if self._editing_spinbox is not None:
                self._set_editing_spinbox(None)
                return True
            # Let QComboBox close its own popup first before overlay handles Esc
            if isinstance(watched, QComboBox) and watched.view() is not None and watched.view().isVisible():
                return False
            self.keyPressEvent(event)
            return True

        is_arrow = key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right)
        is_enter = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
        if not is_arrow and not is_enter:
            return False

        # 1. QComboBox: popup open -> native Qt; popup closed -> Enter opens (guarded against close-bounce loop!)
        if isinstance(watched, QComboBox):
            if watched.view() is not None and watched.view().isVisible():
                return False
            if is_enter:
                if not event.isAutoRepeat() and (time.monotonic() - self._last_popup_close_ts) >= 0.25:
                    watched.showPopup()
                return True
            return self._navigate_focus(key, watched)

        # 2. MinecraftSlider: Left/Right adjust value; Up/Down navigate between controls
        if isinstance(watched, MinecraftSlider):
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                return False
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                return self._navigate_focus(key, watched)
            return False

        # 3. QLineEdit: Left/Right edit text, Enter triggers returnPressed, Up/Down navigate controls
        if isinstance(watched, QLineEdit):
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                return self._navigate_focus(key, watched)
            return False

        # 4. QSpinBox: Arrows navigate by default (do NOT change DPI/size!); press Enter first to edit with Up/Down!
        if isinstance(watched, QSpinBox):
            if self._editing_spinbox is watched:
                if is_enter:
                    if not event.isAutoRepeat():
                        self._set_editing_spinbox(None)
                    return True
                # In edit mode: Up/Down adjust DPI/size natively, Left/Right edit digits natively
                return False
            if is_enter:
                if not event.isAutoRepeat():
                    self._set_editing_spinbox(watched)
                return True
            return self._navigate_focus(key, watched)

        # 5. QTableWidget: Up/Down navigate rows (escape at top/bottom edge); Left/Right escape horizontally
        if isinstance(watched, QTableWidget):
            rc = watched.rowCount()
            cur_r = watched.currentRow()
            if key == Qt.Key.Key_Up:
                if rc == 0 or cur_r <= 0:
                    return self._navigate_focus(key, watched)
                return False
            if key == Qt.Key.Key_Down:
                if rc == 0 or cur_r >= rc - 1:
                    return self._navigate_focus(key, watched)
                return False
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                return self._navigate_focus(key, watched)
            return False

        # 6. Buttons (MinecraftButton, Calendar day QPushButton, QuickTimerButton, UserIconButton)
        if isinstance(watched, QAbstractButton):
            if is_enter:
                if not event.isAutoRepeat():
                    watched.click()
                return True
            if is_arrow:
                return self._navigate_focus(key, watched)

        return False

    def handle_external_nav_key(self, event) -> bool:
        """Handles 4-way arrows, Enter & SpinBox Esc routed from MainWindow even if focus drifted."""
        if not self._dialog_nav_enabled or not self.isVisible():
            return False
        key = event.key()
        if key == Qt.Key.Key_Escape and self._editing_spinbox is not None:
            self._set_editing_spinbox(None)
            return True
        if key not in (
            Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right,
            Qt.Key.Key_Return, Qt.Key.Key_Enter,
        ):
            return False
        fw = QApplication.focusWidget()
        if fw is not None and self.isAncestorOf(fw):
            return self._handle_nav_key(fw, event)
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right):
            return self._navigate_focus(key, None)
        return False

    def eventFilter(self, watched, event):
        etype = event.type()
        if etype == QEvent.Type.Hide and not isinstance(watched, QComboBox):
            # Track QComboBox popup hide so the closing Enter key never re-opens the popup in a loop
            if isinstance(watched, QWidget) and isinstance(watched.parentWidget(), QWidget):
                self._last_popup_close_ts = time.monotonic()
        elif etype == QEvent.Type.FocusOut and self._editing_spinbox is not None:
            if watched is self._editing_spinbox:
                self._set_editing_spinbox(None)
        elif etype == QEvent.Type.KeyPress and isinstance(watched, QWidget):
            if self._handle_nav_key(watched, event):
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        """Penanganan tombol Escape & 4-arah + Enter saat overlay sendiri memegang fokus."""
        key = event.key()
        if key == Qt.Key.Key_Escape and not event.isAutoRepeat():
            self._close_screen()
            return
        if self._dialog_nav_enabled and key in (
            Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right,
        ):
            fw = QApplication.focusWidget()
            cur = fw if (fw is not None and self.isAncestorOf(fw)) else None
            if self._navigate_focus(key, cur):
                return
        if self._dialog_nav_enabled and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            fw = QApplication.focusWidget()
            if isinstance(fw, QAbstractButton) and self.isAncestorOf(fw):
                fw.click()
                return
            if isinstance(fw, QComboBox) and self.isAncestorOf(fw):
                if (time.monotonic() - self._last_popup_close_ts) >= 0.25:
                    fw.showPopup()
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
