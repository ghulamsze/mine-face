import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple
from PySide6.QtCore import Qt, QRect, QTimer, Signal, QEvent
from PySide6.QtGui import QPainter, QColor
from PySide6.QtWidgets import QWidget, QLineEdit

from ui.mc_assets import get_mc_font, get_mc_font_metrics, draw_mc_text


CHAT_HOLD_SEC = 10.0
CHAT_FADE_SEC = 1.5
CHAT_TOTAL_SEC = CHAT_HOLD_SEC + CHAT_FADE_SEC
MAX_CHAT_HISTORY = 24
MAX_SENT_HISTORY = 50


@dataclass
class _ChatLine:
    text: str
    color: QColor
    created_at: float


class ChatOverlay(QWidget):
    """Authentic bottom-left Minecraft chat feed + input with Up/Down history & live command preview."""

    message_submitted = Signal(str)
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._messages: List[_ChatLine] = []
        self._input_open = False

        # Authentic Minecraft sent-chat history (Up / Down arrows)
        self._sent_history: List[str] = []
        self._history_idx: int = 0
        self._draft_text: str = ""

        # Live command/target autocomplete preview provider:
        # fn(text: str) -> Tuple[prefix_to_keep, List[candidate_tokens]]
        self._suggestion_provider: Optional[Callable[[str], Tuple[str, List[str]]]] = None
        self._sugg_prefix: str = ""
        self._sugg_items: List[str] = []
        self._sugg_idx: int = 0
        self._sugg_navigated: bool = False
        self._tab_cycling: bool = False
        self._suppress_text_changed: bool = False
        self._sugg_rects: List[Tuple[QRect, str]] = []

        # Start mouse-transparent so passive chat never blocks clicking on players
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.input_box = QLineEdit(self)
        self.input_box.setFont(get_mc_font(9))
        self.input_box.setMaxLength(160)
        self.input_box.setStyleSheet("""
            QLineEdit {
                background-color: rgba(0, 0, 0, 195);
                color: #FFFFFF;
                border: 1px solid #555555;
                padding: 4px 7px;
            }
        """)
        self.input_box.hide()
        self.input_box.returnPressed.connect(self._on_return)
        self.input_box.textChanged.connect(self._on_text_changed)
        self.input_box.installEventFilter(self)

        self._fade_timer = QTimer(self)
        self._fade_timer.setInterval(80)
        self._fade_timer.timeout.connect(self._on_fade_tick)

    def set_suggestion_provider(self, provider: Callable[[str], Tuple[str, List[str]]]) -> None:
        self._suggestion_provider = provider

    @property
    def is_input_open(self) -> bool:
        return self._input_open

    def add_message(self, text: str, color: str = "#FFFFFF") -> None:
        clean = (text or "").strip()
        if not clean:
            return
        self._messages.append(_ChatLine(text=clean, color=QColor(color), created_at=time.monotonic()))
        if len(self._messages) > MAX_CHAT_HISTORY:
            self._messages = self._messages[-MAX_CHAT_HISTORY:]
        if not self._fade_timer.isActive():
            self._fade_timer.start()
        self.update()

    def clear_messages(self) -> None:
        self._messages.clear()
        if not self._input_open:
            self._fade_timer.stop()
        self.update()

    def open_input(self, prefix: str = "") -> None:
        self._input_open = True
        self._history_idx = len(self._sent_history)
        self._draft_text = prefix
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self._position_input()
        self.input_box.setText(prefix)
        self.input_box.show()
        self.input_box.setFocus()
        self.input_box.setCursorPosition(len(prefix))
        self._refresh_suggestions(prefix)
        self.update()

    def close_input(self) -> None:
        if not self._input_open:
            return
        self._input_open = False
        self._sugg_items = []
        self._sugg_rects = []
        self.input_box.clear()
        self.input_box.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.closed.emit()
        self.update()

    def _on_text_changed(self, text: str) -> None:
        if not self._input_open or self._suppress_text_changed:
            return
        self._tab_cycling = False
        self._refresh_suggestions(text)
        self.update()

    def _refresh_suggestions(self, text: str) -> None:
        if self._suggestion_provider is None or not text.startswith("/"):
            self._sugg_prefix = ""
            self._sugg_items = []
            self._sugg_idx = 0
            self._tab_cycling = False
            return
        prefix, items = self._suggestion_provider(text)
        max_sugg = 5 if self.height() < 540 else 7
        self._sugg_prefix = prefix or ""
        self._sugg_items = list(items[:max_sugg]) if items else []
        self._sugg_idx = 0
        self._sugg_navigated = False
        self._tab_cycling = False

    def _autocomplete_tab(self, reverse: bool = False) -> None:
        """Minecraft Java-style Tab autocomplete: fills active suggestion and cycles candidates on repeat Tab."""
        if not self._sugg_items:
            return
        cur_low = self.input_box.text().lower()
        chosen = self._sugg_items[self._sugg_idx]
        full_cur = f"{self._sugg_prefix}{chosen}".lower()

        if (self._tab_cycling or cur_low == full_cur) and len(self._sugg_items) > 1:
            step = -1 if reverse else 1
            self._sugg_idx = (self._sugg_idx + step) % len(self._sugg_items)
            chosen = self._sugg_items[self._sugg_idx]

        # Unique command match that takes an argument expands with trailing space to show targets immediately
        if len(self._sugg_items) == 1 and self._sugg_prefix == "" and chosen in ("/heal", "/kill", "/help"):
            self._tab_cycling = False
            self.input_box.setText(f"{chosen} ")
            self.input_box.setCursorPosition(len(self.input_box.text()))
            return

        new_text = f"{self._sugg_prefix}{chosen}"
        self._tab_cycling = len(self._sugg_items) > 1
        self._sugg_navigated = True
        self._suppress_text_changed = True
        try:
            self.input_box.setText(new_text)
            self.input_box.setCursorPosition(len(new_text))
        finally:
            self._suppress_text_changed = False
        self.update()

    def _apply_suggestion(self, idx: int, append_space: bool = False) -> None:
        if not (0 <= idx < len(self._sugg_items)):
            return
        chosen = self._sugg_items[idx]
        new_text = f"{self._sugg_prefix}{chosen}"
        if append_space and not new_text.endswith(" "):
            new_text += " "
        self.input_box.setText(new_text)
        self.input_box.setCursorPosition(len(new_text))

    def _navigate_history(self, delta: int) -> None:
        if not self._sent_history:
            return
        if self._history_idx == len(self._sent_history) and delta < 0:
            self._draft_text = self.input_box.text()
        new_idx = max(0, min(len(self._sent_history), self._history_idx + delta))
        if new_idx == self._history_idx:
            return
        self._history_idx = new_idx
        target_text = self._draft_text if new_idx == len(self._sent_history) else self._sent_history[new_idx]
        self.input_box.setText(target_text)
        self.input_box.setCursorPosition(len(target_text))

    def eventFilter(self, watched, event):
        if watched is self.input_box and event.type() == QEvent.Type.KeyPress and self._input_open:
            key = event.key()
            if key == Qt.Key.Key_Up:
                if self._sugg_items:
                    self._tab_cycling = False
                    self._sugg_idx = (self._sugg_idx - 1) % len(self._sugg_items)
                    self._sugg_navigated = True
                    self.update()
                else:
                    self._navigate_history(-1)
                return True
            if key == Qt.Key.Key_Down:
                if self._sugg_items:
                    self._tab_cycling = False
                    self._sugg_idx = (self._sugg_idx + 1) % len(self._sugg_items)
                    self._sugg_navigated = True
                    self.update()
                else:
                    self._navigate_history(+1)
                return True
            if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and self._sugg_items:
                self._autocomplete_tab(reverse=(key == Qt.Key.Key_Backtab))
                return True
            if key == Qt.Key.Key_Escape:
                self.close_input()
                return True
        return super().eventFilter(watched, event)

    def _on_return(self) -> None:
        if self._sugg_navigated and self._sugg_items and 0 <= self._sugg_idx < len(self._sugg_items):
            chosen = self._sugg_items[self._sugg_idx]
            if self._sugg_prefix == "" and chosen in ("/heal", "/kill", "/help"):
                # Selected a command that expects an argument: fill + space so user can pick target
                self.input_box.setText(f"{chosen} ")
                self.input_box.setCursorPosition(len(self.input_box.text()))
                return
            self.input_box.setText(f"{self._sugg_prefix}{chosen}")

        txt = self.input_box.text().strip()
        if txt:
            if not self._sent_history or self._sent_history[-1] != txt:
                self._sent_history.append(txt)
                if len(self._sent_history) > MAX_SENT_HISTORY:
                    self._sent_history = self._sent_history[-MAX_SENT_HISTORY:]
        self.close_input()
        if txt:
            self.message_submitted.emit(txt)

    def _on_fade_tick(self) -> None:
        now = time.monotonic()
        any_visible = any((now - m.created_at) < CHAT_TOTAL_SEC for m in self._messages)
        if not any_visible and not self._input_open:
            self._fade_timer.stop()
        self.update()

    def _bottom_clearance(self) -> int:
        """Reserves space above Hotbar/Hearts/Armor on narrow windows when HUD is visible."""
        if self.width() >= 900:
            return 10 if self._input_open else 108
        # Narrow / default / minimized-size window: keep chat cleanly above Hearts + Armor + Hotbar
        parent_win = self.window()
        hud = getattr(parent_win, "hud", None)
        if hud is not None and not hud.isVisible():
            return 10
        return 108

    def _position_input(self) -> None:
        w = max(180, min(420, self.width() - 20))
        h = 28
        x = 10
        y = max(54, self.height() - self._bottom_clearance() - h)
        self.input_box.setGeometry(x, y, w, h)

    def _reposition_container(self) -> None:
        self._position_input()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_input()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self._input_open:
            self.close_input()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self._input_open:
            pos = event.position().toPoint()
            for r, token in self._sugg_rects:
                if r.contains(pos):
                    add_sp = (self._sugg_prefix == "" and token in ("/heal", "/kill", "/help"))
                    self.input_box.setText(f"{self._sugg_prefix}{token}" + (" " if add_sp else ""))
                    self.input_box.setFocus()
                    self.input_box.setCursorPosition(len(self.input_box.text()))
                    return
            if not self.input_box.geometry().contains(pos):
                self.close_input()
                return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        now = time.monotonic()
        visible = []
        for msg in self._messages:
            age = now - msg.created_at
            if self._input_open:
                visible.append((msg, 1.0))
            elif age < CHAT_TOTAL_SEC:
                if age <= CHAT_HOLD_SEC:
                    alpha_f = 1.0
                else:
                    alpha_f = max(0.0, 1.0 - (age - CHAT_HOLD_SEC) / CHAT_FADE_SEC)
                if alpha_f > 0.01:
                    visible.append((msg, alpha_f))

        has_sugg = self._input_open and bool(self._sugg_items)
        if not visible and not has_sugg:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        font = get_mc_font(8)
        fm = get_mc_font_metrics(8)
        painter.setFont(font)

        chat_w = max(180, min(420, self.width() - 20))
        line_h = fm.height() + 5
        x = 10

        # Cap suggestion rows on compact windows so chat never collides with top HUD buttons
        max_sugg = 5 if self.height() < 540 else 7
        shown_sugg = self._sugg_items[:max_sugg] if has_sugg else []
        sugg_h = (len(shown_sugg) * line_h + 6) if shown_sugg else 0
        if self._input_open:
            self._position_input()
            bottom_y = self.input_box.y() - 4 - sugg_h
        else:
            bottom_y = self.height() - self._bottom_clearance() - 4

        if visible:
            max_lines = 10 if self._input_open else 7
            visible = visible[-max_lines:]
            for idx, (msg, alpha_f) in enumerate(reversed(visible)):
                y = bottom_y - (idx + 1) * line_h
                if y < 54:
                    break
                row_rect = QRect(x, y, chat_w, line_h)
                painter.fillRect(row_rect, QColor(0, 0, 0, int(130 * alpha_f)))

                fg = QColor(msg.color.red(), msg.color.green(), msg.color.blue(), int(255 * alpha_f))
                sh = QColor(32, 32, 32, int(230 * alpha_f))
                elided = fm.elidedText(msg.text, Qt.TextElideMode.ElideRight, chat_w - 12)
                draw_mc_text(
                    painter,
                    elided,
                    QRect(x + 6, y, chat_w - 12, line_h),
                    align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    color=fg,
                    shadow_color=sh,
                    shadow_offset=1,
                )

        # Draw Minecraft Java command/target suggestion preview box directly above input bar
        self._sugg_rects = []
        if shown_sugg:
            inp_rect = self.input_box.geometry()
            prefix_w = fm.horizontalAdvance(self._sugg_prefix)
            box_x = min(inp_rect.x() + 6 + prefix_w, max(10, self.width() - 140))
            max_item_w = max(fm.horizontalAdvance(it) for it in shown_sugg)
            box_w = max(104, min(chat_w - (box_x - x), max_item_w + 20))
            box_h = len(shown_sugg) * line_h
            box_y = max(54, inp_rect.y() - box_h - 3)

            painter.fillRect(QRect(box_x, box_y, box_w, box_h), QColor(0, 0, 0, 215))
            for i, item in enumerate(shown_sugg):
                ry = box_y + i * line_h
                r = QRect(box_x, ry, box_w, line_h)
                self._sugg_rects.append((r, item))
                is_active = (i == self._sugg_idx)
                if is_active:
                    painter.fillRect(r, QColor(50, 50, 50, 175))
                draw_mc_text(
                    painter,
                    item,
                    QRect(box_x + 7, ry, box_w - 14, line_h),
                    align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    color=QColor("#FFFF55") if is_active else QColor("#BEBEBE"),
                    shadow_color=QColor(25, 25, 25),
                    shadow_offset=1,
                )

            # Inline ghost preview inside input bar for the active completion (like Minecraft Java!)
            cur = self.input_box.text()
            active_full = f"{self._sugg_prefix}{self._sugg_items[self._sugg_idx]}"
            if active_full.lower().startswith(cur.lower()) and len(active_full) > len(cur):
                ghost_suffix = active_full[len(cur):]
                inp_fm = get_mc_font_metrics(9)
                cur_w = inp_fm.horizontalAdvance(cur)
                gx = inp_rect.x() + 8 + cur_w
                if gx < inp_rect.right() - 12:
                    painter.setFont(get_mc_font(9))
                    painter.setPen(QColor(150, 150, 150, 185))
                    painter.drawText(
                        QRect(gx, inp_rect.y(), inp_rect.right() - gx - 6, inp_rect.height()),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        ghost_suffix,
                    )

        painter.end()
