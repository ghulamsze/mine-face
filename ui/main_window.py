import time
from PySide6.QtCore import Qt, QTimer, QRect, QEvent
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QApplication, QLineEdit, QAbstractButton,
    QComboBox, QSpinBox, QAbstractItemView,
)
from PySide6.QtGui import QPainter, QColor, QPen, QPixmap, QImage, QCursor
from config import (
    WINDOW_NAME,
    BASE_WIDTH,
    BASE_HEIGHT,
    BACKGROUND_PATH,
)
from ui.video_view import VideoView
from ui.hud import HudLayer
from ui.menu_overlay import MenuOverlay
from ui.inventory_window import InventoryWindow
from ui.register_screen import RegisterScreen
from ui.remove_screen import RemoveScreen
from ui.database_screen import DatabaseScreen
from ui.dashboard_screen import DashboardScreen
from ui.settings_screen import SettingsScreen
from ui.photobooth_screen import PhotoboothScreen, LiveLayoutOverlay
from ui.scan_overlay import ScanOverlay
from ui.advancement_toast import AdvancementToastOverlay
from ui.chat_overlay import ChatOverlay
from ui.death_screen import DeathScreen
from ui.intro_overlay import IntroOverlay
from ui.components.minecraft_button import MinecraftSlider
from ui.mc_assets import MCAssets
from utils.sound_manager import SoundManager


FRAME_INTERVAL_MS = 16


def _build_negative_crosshair_pixmap(base_pm: QPixmap) -> QPixmap:
    """Builds a negative/inverted version of the vanilla Minecraft crosshair (black core + white edge)."""
    if base_pm is None or base_pm.isNull():
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.fillRect(6, 1, 4, 14, QColor("#FFFFFF"))
        p.fillRect(1, 6, 14, 4, QColor("#FFFFFF"))
        p.fillRect(7, 2, 2, 12, QColor("#000000"))
        p.fillRect(2, 7, 12, 2, QColor("#000000"))
        p.end()
        return pm

    src = base_pm.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = src.width(), src.height()
    # Create padded (w+2 x h+2) image for crisp 1px white inverted halo around dark inverted core
    out = QImage(w + 2, h + 2, QImage.Format.Format_RGBA8888)
    out.fill(Qt.GlobalColor.transparent)

    # Collect opaque crosshair pixels
    opaque = []
    for y in range(h):
        for x in range(w):
            c = src.pixelColor(x, y)
            if c.alpha() > 40:
                opaque.append((x, y, c))

    # 1px bright negative outline around vanilla crosshair shape
    for x, y, _ in opaque:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            out.setPixelColor(x + 1 + dx, y + 1 + dy, QColor(255, 255, 255, 240))

    # True RGB-inverted core pixels (255 - R, 255 - G, 255 - B)
    for x, y, c in opaque:
        out.setPixelColor(x + 1, y + 1, QColor(255 - c.red(), 255 - c.green(), 255 - c.blue(), 255))

    return QPixmap.fromImage(out)


def _build_pixel_text_pixmap() -> QPixmap:
    """Custom 16x16 pixel-art Minecraft text I-beam cursor."""
    grid = [
        "....########....",
        "....#WWWWWW#....",
        "....###WW###....",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "......#WW#......",
        "....###WW###....",
        "....#WWWWWW#....",
        "....########....",
    ]
    pm = QPixmap(16, 16)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    palette = {"#": QColor("#000000"), "W": QColor("#FFFFFF")}
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            col = palette.get(ch)
            if col is not None:
                p.fillRect(x, y, 1, 1, col)
    p.end()
    return pm


class SplitControlOverlay(QWidget):
    """Top-most vanilla Minecraft crosshair overlay (turns negative on clickable hover, pixel I-beam on text)."""

    CROSSHAIR_SIZE = 24
    NEG_CROSSHAIR_SIZE = 27

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.mc_assets = MCAssets.get()
        self.mouse_pos = None
        self.cursor_mode = "crosshair"  # "crosshair" | "pointer" (negative crosshair) | "text"
        self._neg_crosshair_pm = _build_negative_crosshair_pixmap(self.mc_assets.textures.get("crosshair"))
        self._text_pm = _build_pixel_text_pixmap()

    def _cursor_rect(self, pos) -> QRect:
        pad = 30
        return QRect(pos.x() - pad, pos.y() - pad, pad * 2, pad * 2)

    def set_mouse_state(self, pos, mode: str = "crosshair"):
        if pos == self.mouse_pos and mode == self.cursor_mode:
            return
        old_pos = self.mouse_pos
        self.mouse_pos = pos
        self.cursor_mode = mode
        if old_pos is not None:
            self.update(self._cursor_rect(old_pos))
        if pos is not None:
            self.update(self._cursor_rect(pos))

    def set_mouse_pos(self, pos):
        self.set_mouse_state(pos, self.cursor_mode)

    def paintEvent(self, event):
        if self.mouse_pos is None:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        cx = self.mouse_pos.x()
        cy = self.mouse_pos.y()

        if self.cursor_mode == "pointer":
            # Negative / inverted vanilla Minecraft crosshair on clickable elements
            sz = self.NEG_CROSSHAIR_SIZE
            painter.drawPixmap(cx - sz // 2, cy - sz // 2, sz, sz, self._neg_crosshair_pm)
        elif self.cursor_mode == "text":
            sz = 22
            painter.drawPixmap(cx - sz // 2, cy - sz // 2, sz, sz, self._text_pm)
        else:
            crosshair_pm = self.mc_assets.textures.get("crosshair")
            size = self.CROSSHAIR_SIZE
            if crosshair_pm and not crosshair_pm.isNull():
                painter.drawPixmap(cx - size // 2, cy - size // 2, size, size, crosshair_pm)
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 230), 2))
                painter.drawLine(cx - 9, cy, cx + 9, cy)
                painter.drawLine(cx, cy - 9, cx, cy + 9)
        painter.end()


class MainWindow(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setWindowTitle(WINDOW_NAME)
        self.setMinimumSize(360, 460)

        st = self.controller.get_settings_state() if hasattr(self.controller, "get_settings_state") else {}
        init_w = int(st.get("window_width", BASE_WIDTH))
        init_h = int(st.get("window_height", BASE_HEIGHT))
        self.resize(init_w, init_h)

        # Hide OS cursor ONLY inside client central_container (keeps Windows Title Bar _, □, X cursor visible!)
        self.central_container = QWidget(self)
        self.central_container.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.central_container.setCursor(Qt.CursorShape.BlankCursor)
        self.setCentralWidget(self.central_container)

        self.view = VideoView(BACKGROUND_PATH, self.central_container)
        self.view.set_aspect_ratio(str(st.get("aspect_ratio", "native")))
        self.hud = HudLayer(self.central_container)
        self.hud.set_show_scoreboard(bool(st.get("show_scoreboard", True)))
        self._hud_enabled = bool(st.get("show_hud", True))
        self.hud.setVisible(self._hud_enabled)

        # Window Inventory
        self.inventory_window = InventoryWindow(self.controller, self.central_container)
        self.inventory_window.hide()
        self._frame_count = 0
        self._last_video_rect = QRect()
        self._return_to_menu_on_close = False

        # Pause Menu
        self.menu_overlay = MenuOverlay(self.central_container)
        self.menu_overlay.hide()

        # Register Screen Overlay
        self.register_screen = RegisterScreen(self.controller, self.central_container)
        self.register_screen.hide()

        # Remove Screen Overlay
        self.remove_screen = RemoveScreen(self.controller, self.central_container)
        self.remove_screen.hide()

        # Database Screen Overlay
        self.database_screen = DatabaseScreen(self.controller, self.central_container)
        self.database_screen.hide()

        # Daily Attendance Dashboard (Emote)
        self.dashboard_screen = DashboardScreen(self.controller, self.central_container)
        self.dashboard_screen.hide()

        # Quick Camera & Display Settings (C / Chat icon)
        self.settings_screen = SettingsScreen(self.controller, self.central_container)
        self.settings_screen.hide()

        # Photobooth Overlay (P / Menu / /photobooth)
        self.photobooth_screen = PhotoboothScreen(self.controller, self.central_container)
        self.photobooth_screen.hide()

        # Live Multi-Cam Layout & Filter Overlay usable outside Photobooth (L / Options)
        self._live_layout_key = "off"
        self.live_layout_overlay = LiveLayoutOverlay(self.controller, self.central_container)
        self.live_layout_overlay.hide()

        # Scan Overlay
        self.scan_overlay = ScanOverlay(self.central_container)
        self.scan_overlay.hide()

        # Bottom-Left Live Minecraft Chat (T or /)
        self.chat_overlay = ChatOverlay(self.central_container)

        # Minecraft 'You Died!' Death Screen (persists across Game Menu until Respawn)
        self.death_screen = DeathScreen(self.central_container)
        self.death_screen.hide()
        self._is_game_over = False
        self._last_death_msg = ""
        self._dead_players_session = []  # List[(player_label, cause)] until Respawn
        self._popup_close_guard_ts = 0.0

        # Minecraft Java Advancement Toast Overlay (top-right)
        self.advancement_toast = AdvancementToastOverlay(self.central_container)

        # Clean Minecraft startup splash intro (hides initial camera/ML warm-up)
        self.intro_overlay = IntroOverlay(self.central_container)

        # Split control top-most overlay
        self.split_overlay = SplitControlOverlay(self.central_container)

        # Enable mouse tracking globally across all widgets
        self.setMouseTracking(True)
        self.central_container.setMouseTracking(True)
        QApplication.instance().installEventFilter(self)

        # Connect signals
        self.hud.menu_clicked.connect(self._toggle_menu)
        self.hud.inventory_clicked.connect(self._toggle_inventory)
        self.hud.emote_clicked.connect(self._toggle_dashboard)
        self.hud.chat_clicked.connect(self._toggle_chat)
        self.hud.canvas_clicked.connect(self.view.trigger_damage_at)
        self.view.player_damaged.connect(self._on_player_damaged)

        self.inventory_window.closed.connect(self._on_overlay_closed)
        self.register_screen.closed.connect(self._on_overlay_closed)
        self.register_screen.scan_started.connect(self._on_scan_started)
        self.register_screen.scan_stopped.connect(self._on_scan_stopped)
        self.register_screen.scan_progress_updated.connect(self.scan_overlay.set_progress)
        self.remove_screen.closed.connect(self._on_overlay_closed)
        self.database_screen.closed.connect(self._on_overlay_closed)
        self.dashboard_screen.closed.connect(self._on_quick_overlay_closed)
        self.settings_screen.closed.connect(self._on_quick_overlay_closed)
        self.settings_screen.aspect_ratio_changed.connect(self._on_aspect_ratio_changed)
        self.settings_screen.window_size_requested.connect(self._on_window_size_requested)
        self.settings_screen.hud_toggled.connect(self._on_hud_toggled)
        self.settings_screen.scoreboard_toggled.connect(self._on_scoreboard_toggled)
        self.settings_screen.layout_requested.connect(self._open_or_toggle_live_layout)
        self.photobooth_screen.closed.connect(self._on_quick_overlay_closed)
        self.photobooth_screen.flash_changed.connect(self.view.set_flash_override)
        self.photobooth_screen.photo_saved.connect(
            lambda fname: self.chat_overlay.add_message(f"Saved photobooth: {fname}", "#55FF55")
        )
        self.live_layout_overlay.closed.connect(self._on_quick_overlay_closed)
        self.live_layout_overlay.live_layout_changed.connect(self._on_live_layout_changed)
        self.menu_overlay.resume_requested.connect(self._hide_menu)
        self.menu_overlay.quit_requested.connect(self.close)

        self.menu_overlay.register_requested.connect(lambda: self._show_register_screen(from_menu=True))
        self.menu_overlay.database_requested.connect(lambda: self._show_database_screen(from_menu=True))
        self.menu_overlay.photobooth_requested.connect(self._open_or_toggle_photobooth)
        self.menu_overlay.settings_requested.connect(self._open_or_toggle_settings)

        self.chat_overlay.message_submitted.connect(self._on_chat_submitted)
        self.chat_overlay.closed.connect(self._on_quick_overlay_closed)
        self.chat_overlay.set_suggestion_provider(self._get_chat_suggestions)
        self.death_screen.respawn_requested.connect(self._on_respawn_requested)
        self.death_screen.menu_requested.connect(self._on_death_menu_requested)

        # Per-second /kill damage-over-time timer (4 HP / sec so player visibly takes damage until death)
        self._kill_dot_tracks = set()
        self._kill_dot_timer = QTimer(self)
        self._kill_dot_timer.setInterval(1000)
        self._kill_dot_timer.timeout.connect(self._on_kill_dot_tick)

        # Build custom negative Minecraft crosshair QCursor for QComboBox dropdown popups (never native arrow!)
        popup_pm = self.split_overlay._neg_crosshair_pm.scaled(
            SplitControlOverlay.NEG_CROSSHAIR_SIZE,
            SplitControlOverlay.NEG_CROSSHAIR_SIZE,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self._mc_popup_cursor = QCursor(popup_pm, popup_pm.width() // 2, popup_pm.height() // 2)

        # Apply BlankCursor ONLY to in-window child widgets (never top-level title bar)
        for child in self.central_container.findChildren(QWidget):
            if child.window() is self:
                child.setCursor(Qt.CursorShape.BlankCursor)
                child.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
            if isinstance(child, QComboBox):
                self._apply_combo_popup_cursor(child)

        self.timer = QTimer(self)
        self.timer.setInterval(FRAME_INTERVAL_MS)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    def _apply_combo_popup_cursor(self, combo: QComboBox):
        view = combo.view()
        if view is not None:
            view.setCursor(self._mc_popup_cursor)
            if view.viewport() is not None:
                view.viewport().setCursor(self._mc_popup_cursor)
            pwin = view.window()
            if pwin is not None and pwin is not self:
                pwin.setCursor(self._mc_popup_cursor)

    def _resolve_cursor_mode(self, global_pos, local_pos) -> str:
        """Determines custom pixel cursor shape based on interactive widget or player under cursor."""
        w = QApplication.widgetAt(global_pos)
        curr = w
        while curr is not None and curr is not self:
            if isinstance(curr, (QLineEdit, QSpinBox)):
                return "text"
            if isinstance(curr, (QAbstractButton, MinecraftSlider, QComboBox)):
                return "pointer" if curr.isEnabled() else "crosshair"
            if isinstance(curr, QAbstractItemView):
                return "pointer"
            curr = curr.parentWidget()

        # On live view, Photobooth camera area, or Live Layout: show negative crosshair over live detected player
        can_hit_live = (
            not self.chat_overlay.is_input_open
            and (
                not self._any_modal_visible()
                or (self.photobooth_screen.isVisible() and self.photobooth_screen._state in ("ready", "options", "capturing"))
                or self.live_layout_overlay.isVisible()
            )
        )
        if can_hit_live:
            if not self._any_modal_visible() and self.hud.isVisible() and self.hud._hit_test_hotbar(local_pos) is not None:
                return "pointer"
            if self.view.has_hit_target_at(local_pos):
                return "pointer"

        return "crosshair"

    def _active_nav_dialog(self):
        """Returns the currently active modal dialog (if any) for universal 4-way arrow + Enter routing."""
        for dlg in (
            self.death_screen,
            self.menu_overlay,
            self.register_screen,
            self.remove_screen,
            self.database_screen,
            self.dashboard_screen,
            self.settings_screen,
            self.photobooth_screen,
            self.live_layout_overlay,
        ):
            if dlg.isVisible():
                return dlg
        return None

    def eventFilter(self, watched, event):
        event_type = event.type()
        if event_type == QEvent.Type.KeyPress:
            popup = QApplication.activePopupWidget()
            if popup is not None:
                if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
                    self._popup_close_guard_ts = time.monotonic()
                return super().eventFilter(watched, event)
            # Universal 4-way arrow + Enter routing for ALL dialogs (guarded right after a dropdown closes!)
            if not self.chat_overlay.is_input_open:
                if (
                    event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                    and (time.monotonic() - self._popup_close_guard_ts) < 0.25
                ):
                    return True
                active_dlg = self._active_nav_dialog()
                if active_dlg is not None and hasattr(active_dlg, "handle_external_nav_key"):
                    if active_dlg.handle_external_nav_key(event):
                        return True
            if self._handle_global_shortcut(event):
                return True
        elif event_type in (
            QEvent.Type.HoverMove,
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonRelease,
            QEvent.Type.Enter,
        ):
            if hasattr(self, "central_container") and self.central_container is not None:
                # Keep our custom negative Minecraft crosshair over open QComboBox dropdown popups (no native arrow!)
                popup = QApplication.activePopupWidget()
                if popup is not None:
                    if popup.cursor().shape() != Qt.CursorShape.BitmapCursor:
                        popup.setCursor(self._mc_popup_cursor)
                        for pchild in popup.findChildren(QWidget):
                            pchild.setCursor(self._mc_popup_cursor)
                    self.split_overlay.set_mouse_state(None, "crosshair")
                    return super().eventFilter(watched, event)

                global_pos = self.cursor().pos()
                local_pos = self.central_container.mapFromGlobal(global_pos)
                if self.central_container.rect().contains(local_pos):
                    if (
                        isinstance(watched, QWidget)
                        and watched.window() is self
                        and self.central_container.isAncestorOf(watched)
                        and watched.cursor().shape() != Qt.CursorShape.BlankCursor
                    ):
                        watched.setCursor(Qt.CursorShape.BlankCursor)
                    mode = self._resolve_cursor_mode(global_pos, local_pos)
                    self.split_overlay.set_mouse_state(local_pos, mode)
                    children = self.central_container.children()
                    if not children or children[-1] is not self.split_overlay:
                        self.split_overlay.raise_()
                    self.hud.mouse_pos = local_pos
                else:
                    # Mouse moved onto Windows title bar (_, □, X) or outside window -> hide custom overlay
                    self.split_overlay.set_mouse_state(None, "crosshair")
                    self.hud.mouse_pos = None
        elif event_type in (QEvent.Type.Leave, QEvent.Type.HoverLeave, QEvent.Type.WindowDeactivate):
            if hasattr(self, "central_container") and self.central_container is not None:
                cursor_global = self.cursor().pos()
                local_pos = self.central_container.mapFromGlobal(cursor_global)
                if not self.central_container.rect().contains(local_pos) or QApplication.activePopupWidget() is not None:
                    self.split_overlay.set_mouse_state(None, "crosshair")
                    if hasattr(self, "hud"):
                        self.hud.mouse_pos = None
        return super().eventFilter(watched, event)

    def _sync_all_geometries(self):
        if not hasattr(self, "central_container") or self.central_container is None:
            return
        rect = self.central_container.rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return
        for overlay in (
            self.view,
            self.hud,
            self.scan_overlay,
            self.inventory_window,
            self.menu_overlay,
            self.register_screen,
            self.remove_screen,
            self.database_screen,
            self.dashboard_screen,
            self.settings_screen,
            self.photobooth_screen,
            self.live_layout_overlay,
            self.chat_overlay,
            self.death_screen,
            self.advancement_toast,
            self.intro_overlay,
            self.split_overlay,
        ):
            overlay.setGeometry(rect)
            if hasattr(overlay, "_reposition_container"):
                overlay._reposition_container()
        self._raise_top_layers()
        vrect = self.view.video_rect()
        self._last_video_rect = vrect
        self.hud.set_video_rect(vrect)
        self.scan_overlay.set_video_rect(vrect)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_all_geometries()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                self.split_overlay.set_mouse_state(None, "crosshair")
            else:
                # Re-sync every dialog & HUD geometry cleanly after restore / maximize
                QTimer.singleShot(0, self._sync_all_geometries)

    def _toggle_menu(self):
        if self.register_screen.isVisible():
            self.register_screen.hide()
            self.register_screen.reset_form()
        if self.remove_screen.isVisible():
            self.remove_screen.hide()
        if self.database_screen.isVisible():
            self.database_screen.hide()
        if self.dashboard_screen.isVisible():
            self.dashboard_screen.hide()
        if self.settings_screen.isVisible():
            self.settings_screen.hide()
        if self.photobooth_screen.isVisible():
            self.photobooth_screen.hide()
            self._sync_hud_visibility()
        if self.live_layout_overlay.isVisible():
            self.live_layout_overlay.hide()
        if self.inventory_window.isVisible():
            self.inventory_window.hide()
        if self.menu_overlay.isVisible():
            self._hide_menu()
        else:
            self._show_menu()

    def _raise_top_layers(self):
        if not self._any_modal_visible():
            self.chat_overlay.raise_()
        elif self.death_screen.isVisible():
            self.death_screen.raise_()
            self.chat_overlay.raise_()
        self.advancement_toast.raise_()
        if hasattr(self, "intro_overlay") and self.intro_overlay.isVisible():
            self.intro_overlay.raise_()
        self.split_overlay.raise_()

    def _any_modal_visible(self) -> bool:
        return (
            self.menu_overlay.isVisible()
            or self.register_screen.isVisible()
            or self.remove_screen.isVisible()
            or self.database_screen.isVisible()
            or self.dashboard_screen.isVisible()
            or self.settings_screen.isVisible()
            or self.photobooth_screen.isVisible()
            or self.live_layout_overlay.isVisible()
            or self.inventory_window.isVisible()
            or self.death_screen.isVisible()
        )

    def _show_menu(self):
        self.menu_overlay.raise_()
        self._raise_top_layers()
        self.menu_overlay.show()
        self.menu_overlay.setFocus()

    def _hide_menu(self):
        self.menu_overlay.hide()
        # If player was dead when opening Game Menu, return straight to DeathScreen until Respawn!
        if self._is_game_over:
            self._show_death_screen()
            return
        self._raise_top_layers()
        self.hud.setFocus()

    def _handle_global_shortcut(self, event) -> bool:
        """Spread-out mnemonic hotkeys (zero WASD):
        Q=Nametag Drop, R=Register, T or /=Chat, F=Flash, H=Dashboard, B=Database, O=Options, P=Photobooth, F1=HUD."""
        if event.isAutoRepeat():
            return False
        # Do not intercept keys while typing in any QLineEdit (Chat, Search, Register, Edit)
        focus_w = QApplication.focusWidget()
        if isinstance(focus_w, (QLineEdit, QSpinBox)) or self.chat_overlay.is_input_open:
            return False
        if self.register_screen.isVisible() or self.death_screen.isVisible():
            return False

        key = event.key()
        mods = event.modifiers()
        # Allow Shift for '/' on keyboards where '/' requires Shift, disallow Ctrl/Alt
        if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            return False

        if key == Qt.Key.Key_F1 and mods == Qt.KeyboardModifier.NoModifier:
            self._toggle_hud()
            return True
        if key == Qt.Key.Key_T and mods == Qt.KeyboardModifier.NoModifier:
            self._open_chat(prefix="")
            return True
        if key == Qt.Key.Key_Slash:
            self._open_chat(prefix="/")
            return True
        if mods != Qt.KeyboardModifier.NoModifier:
            return False

        if key == Qt.Key.Key_Q:
            self._toggle_nametag_drop()
            return True
        if key == Qt.Key.Key_F:
            self._toggle_manual_flash(announce=False)
            return True
        if key == Qt.Key.Key_O:
            self._open_or_toggle_settings()
            return True
        if key == Qt.Key.Key_P:
            self._open_or_toggle_photobooth()
            return True
        if key == Qt.Key.Key_L:
            # Never stack Live Layout over Photobooth — close Photobooth cleanly if active
            if self.photobooth_screen.isVisible():
                self.photobooth_screen.hide()
            self._open_or_toggle_live_layout()
            return True
        if key == Qt.Key.Key_H:
            self._open_or_toggle_dashboard()
            return True
        if key == Qt.Key.Key_B:
            if self.database_screen.isVisible():
                self.database_screen._close_screen()
            else:
                self._show_database_screen(from_menu=False)
            return True
        if key == Qt.Key.Key_R:
            self._show_register_screen(from_menu=False)
            return True
        return False

    def _toggle_manual_flash(self, announce: bool = False):
        if hasattr(self.controller, "get_settings_state") and hasattr(self.controller, "set_manual_flash"):
            st = self.controller.get_settings_state()
            val = self.controller.set_manual_flash(not st.get("manual_flash", False))
            if self.photobooth_screen.isVisible():
                self.photobooth_screen.sync_flash_from_global()
            if announce:
                self.chat_overlay.add_message(f"Flash: {'ON' if val else 'OFF'}", "#FFFF55")

    def _toggle_nametag_drop(self):
        """Q hotkey: drops nametags with Minecraft drop sound + falling-item animation, or pops them back on."""
        if not (hasattr(self.controller, "get_settings_state") and hasattr(self.controller, "set_show_nametags")):
            return
        cur = bool(self.controller.get_settings_state().get("show_nametags", True))
        if cur:
            self.view.trigger_nametag_drop()
            self.controller.set_show_nametags(False)
            try:
                SoundManager.get().play_drop()
            except Exception:
                pass
        else:
            self.controller.set_show_nametags(True)
            try:
                SoundManager.get().play_pickup()
            except Exception:
                pass

    def _open_chat(self, prefix: str = ""):
        self._hide_all_overlays()
        self.chat_overlay.raise_()
        self.advancement_toast.raise_()
        self.split_overlay.raise_()
        self.chat_overlay.open_input(prefix=prefix)

    def _toggle_chat(self):
        if self.chat_overlay.is_input_open:
            self.chat_overlay.close_input()
        else:
            self._open_chat(prefix="")

    def _on_chat_submitted(self, text: str):
        if text.startswith("/"):
            self._handle_chat_command(text)
        else:
            sender = self.controller.get_primary_player_name() if hasattr(self.controller, "get_primary_player_name") else "Player"
            self.chat_overlay.add_message(f"<{sender}> {text}", "#FFFFFF")
        self._raise_top_layers()

    def _get_chat_suggestions(self, text: str):
        """Minecraft Java-style autocomplete suggestions for commands and live player targets (@s, @a, names)."""
        if not text.startswith("/"):
            return "", []
        all_cmds = (
            "/heal", "/kill", "/respawn", "/options", "/dashboard", "/database",
            "/register", "/photobooth", "/layout", "/filter", "/nametag", "/flash",
            "/autoflash", "/hud", "/scoreboard", "/autopresent", "/mirror", "/brightness", "/clear", "/help",
        )
        if " " not in text:
            low = text.lower()
            matches = [c for c in all_cmds if c.startswith(low)]
            return "", matches

        parts = text.split(" ", 1)
        cmd = parts[0].lower()
        arg = parts[1]
        if cmd in ("/heal", "/kill"):
            prefix = f"{parts[0]} "
            names = self.controller.get_living_player_names() if hasattr(self.controller, "get_living_player_names") else []
            # When 2+ players exist, surface @s, @a, and every detected player name in live preview
            candidates = ["@s"]
            if len(names) >= 2:
                candidates.append("@a")
            for n in names:
                if n.lower() not in {c.lower() for c in candidates}:
                    candidates.append(n)
            if not arg.strip():
                return prefix, candidates
            arg_low = arg.strip().lower()
            return prefix, [c for c in candidates if c.lower().startswith(arg_low)]
        if cmd == "/help":
            prefix = f"{parts[0]} "
            topics = (
                "register", "database", "dashboard", "photobooth", "layout", "options",
                "nametag", "flash", "hud", "scoreboard", "autopresent", "heal", "kill", "respawn", "clear",
            )
            if not arg.strip():
                return prefix, list(topics)
            arg_low = arg.strip().lstrip("/").lower()
            return prefix, [t for t in topics if t.startswith(arg_low)]
        return "", []

    def _on_kill_dot_tick(self):
        if not self._kill_dot_tracks:
            self._kill_dot_timer.stop()
            return
        finished = []
        for tid in list(self._kill_dot_tracks):
            res = self.controller.damage_track(tid, 4) if hasattr(self.controller, "damage_track") else None
            if res is None:
                finished.append(tid)
                continue
            _, just_died, label = res
            self.view.trigger_dot_hit(tid, 4)
            self.hud.update_status(self.controller.get_recognition_snapshot())
            if just_died:
                finished.append(tid)
                self._handle_track_death(tid, label, cause="was killed")
        for tid in finished:
            self._kill_dot_tracks.discard(tid)
        if not self._kill_dot_tracks:
            self._kill_dot_timer.stop()

    def _handle_chat_command(self, raw: str):
        parts = raw.strip().split(None, 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd in ("/dashboard", "/attendance"):
            self._open_or_toggle_dashboard()
        elif cmd in ("/database", "/db", "/remove"):
            self._show_database_screen(from_menu=False)
        elif cmd == "/register":
            self._show_register_screen(from_menu=False)
        elif cmd in ("/options", "/settings", "/cam", "/camera"):
            self._open_or_toggle_settings()
        elif cmd in ("/photobooth", "/photo", "/booth"):
            self._open_or_toggle_photobooth()
        elif cmd in ("/layout", "/filter"):
            self._open_or_toggle_live_layout()
        elif cmd == "/mirror":
            st = self.controller.get_settings_state()
            val = self.controller.set_camera_mirror(not st["mirror"])
            self.chat_overlay.add_message(f"Camera mirror: {'ON' if val else 'OFF'}", "#FFFF55")
        elif cmd == "/flash":
            self._toggle_manual_flash(announce=False)
        elif cmd == "/nametag":
            self._toggle_nametag_drop()
        elif cmd == "/autoflash":
            st = self.controller.get_settings_state()
            val = self.controller.set_auto_flash(not st["auto_flash"])
            self.chat_overlay.add_message(f"Auto flash: {'ON' if val else 'OFF'}", "#FFFF55")
        elif cmd == "/brightness":
            st = self.controller.get_settings_state()
            val = self.controller.set_auto_brightness(not st["auto_brightness"])
            self.chat_overlay.add_message(f"Auto brightness: {'ON' if val else 'OFF'}", "#FFFF55")
        elif cmd == "/hud":
            self._toggle_hud()
            self.chat_overlay.add_message(f"HUD: {'ON' if self._hud_enabled else 'OFF'}", "#FFFF55")
        elif cmd == "/scoreboard":
            st = self.controller.get_settings_state()
            val = self.controller.set_show_scoreboard(not st.get("show_scoreboard", True))
            self._on_scoreboard_toggled(val)
            self.chat_overlay.add_message(f"Server scoreboard: {'ON' if val else 'OFF'}", "#FFFF55")
        elif cmd == "/autopresent":
            st = self.controller.get_settings_state()
            val = self.controller.set_auto_present(not st.get("auto_present", False))
            self.chat_overlay.add_message(f"Auto present: {'ON' if val else 'OFF'}", "#FFFF55")
        elif cmd == "/heal":
            selector = arg or "@s"
            if hasattr(self.controller, "heal_target_tracks"):
                tids, names = self.controller.heal_target_tracks(selector)
            else:
                self.controller.heal_all_tracks()
                tids, names = [], []
            if tids:
                for tid in tids:
                    self._kill_dot_tracks.discard(tid)
                self.view.trigger_heal_effect(track_ids=tids)
                try:
                    SoundManager.get().play_orb()
                except Exception:
                    pass
                self.hud.update_status(self.controller.get_recognition_snapshot())
                who = ", ".join(names) if names else selector
                self.chat_overlay.add_message(f"Healed {who} to 20 HP", "#55FF55")
            else:
                self.chat_overlay.add_message(f"No matching player for '{selector}'", "#FF5555")
        elif cmd == "/respawn":
            self._on_respawn_requested()
        elif cmd == "/kill":
            selector = arg or "@s"
            targets = self.controller.resolve_target_tracks(selector) if hasattr(self.controller, "resolve_target_tracks") else []
            if not targets:
                self.chat_overlay.add_message(f"No matching player for '{selector}'", "#FF5555")
                return
            for tid, _ in targets:
                self._kill_dot_tracks.add(tid)
            # Immediate first tick + per-second damage ticks until death!
            self._on_kill_dot_tick()
            if self._kill_dot_tracks and not self._kill_dot_timer.isActive():
                self._kill_dot_timer.start()
        elif cmd == "/clear":
            self.chat_overlay.clear_messages()
        elif cmd == "/help":
            self._show_chat_help(arg)
        else:
            self.chat_overlay.add_message(f"Unknown command: {cmd} (try /help)", "#FF5555")

    def _show_chat_help(self, topic: str = ""):
        clean = (topic or "").strip().lstrip("/").lower()
        help_topics = {
            "register": (
                ("--- /register (Key: R) ---", "#55FF55"),
                ("Register a new face & NIM", "#FFFFFF"),
                ("Usage: /register", "#FFFF55"),
            ),
            "database": (
                ("--- /database (Key: B) ---", "#55FF55"),
                ("Search, edit, or remove faces", "#FFFFFF"),
                ("Usage: /database | /remove", "#FFFF55"),
            ),
            "dashboard": (
                ("--- /dashboard (Key: H) ---", "#55FF55"),
                ("Daily attendance & CSV export", "#FFFFFF"),
                ("Usage: /dashboard", "#FFFF55"),
            ),
            "photobooth": (
                ("--- /photobooth (Key: P) ---", "#55FF55"),
                ("Live camera booth & filters", "#FFFFFF"),
                ("Usage: /photobooth (Space=Snap)", "#FFFF55"),
            ),
            "layout": (
                ("--- /layout (Key: L) ---", "#55FF55"),
                ("Live filter & strip layout mode", "#FFFFFF"),
                ("Usage: /layout | /filter", "#FFFF55"),
            ),
            "options": (
                ("--- /options (Key: O) ---", "#55FF55"),
                ("Camera, flash, ratio & toggles", "#FFFFFF"),
                ("Usage: /options | /settings", "#FFFF55"),
            ),
            "nametag": (
                ("--- /nametag (Key: Q) ---", "#55FF55"),
                ("Drop or show player nametags", "#FFFFFF"),
                ("Usage: /nametag", "#FFFF55"),
            ),
            "flash": (
                ("--- /flash (Key: F) ---", "#55FF55"),
                ("Toggle manual screen flash", "#FFFFFF"),
                ("Usage: /flash | /autoflash", "#FFFF55"),
            ),
            "hud": (
                ("--- /hud (Key: F1) ---", "#55FF55"),
                ("Show or hide the game HUD", "#FFFFFF"),
                ("Usage: /hud", "#FFFF55"),
            ),
            "scoreboard": (
                ("--- /scoreboard ---", "#55FF55"),
                ("Toggle MineFace Server panel", "#FFFFFF"),
                ("Usage: /scoreboard", "#FFFF55"),
            ),
            "autopresent": (
                ("--- /autopresent ---", "#55FF55"),
                ("Toggle auto camera check-in", "#FFFFFF"),
                ("Usage: /autopresent", "#FFFF55"),
            ),
            "heal": (
                ("--- /heal <target> ---", "#55FF55"),
                ("Restore 20 HP + heart VFX", "#FFFFFF"),
                ("Usage: /heal @s | @a | <name>", "#FFFF55"),
            ),
            "kill": (
                ("--- /kill <target> ---", "#55FF55"),
                ("Deal 4 HP/sec damage until 0", "#FFFFFF"),
                ("Usage: /kill @s | @a | <name>", "#FFFF55"),
            ),
            "respawn": (
                ("--- /respawn ---", "#55FF55"),
                ("Revive all vanished players", "#FFFFFF"),
                ("Usage: /respawn", "#FFFF55"),
            ),
            "clear": (
                ("--- /clear ---", "#55FF55"),
                ("Clear chat message history", "#FFFFFF"),
                ("Usage: /clear", "#FFFF55"),
            ),
        }
        aliases = {"db": "database", "remove": "database", "settings": "options", "cam": "options", "attendance": "dashboard", "photo": "photobooth", "filter": "layout"}
        clean = aliases.get(clean, clean)

        if clean:
            lines = help_topics.get(clean)
            if lines:
                for msg, col in lines:
                    self.chat_overlay.add_message(msg, col)
            else:
                self.chat_overlay.add_message(f"No help topic: {clean} (try /help)", "#FF5555")
            return

        overview = (
            ("--- Help (/help <cmd>) ---", "#55FF55"),
            ("/register (R)  /database (B)", "#FFFFFF"),
            ("/dashboard (H) /photobooth (P)", "#FFFFFF"),
            ("/options (O)   /layout (L)", "#FFFFFF"),
            ("/nametag (Q)   /flash (F)", "#FFFF55"),
            ("/hud (F1)      /scoreboard", "#FFFF55"),
            ("/heal @s       /kill @s", "#FFFF55"),
            ("/respawn       /clear", "#AAAAAA"),
            ("Tip: /help register | layout", "#AAAAAA"),
        )
        for msg, col in overview:
            self.chat_overlay.add_message(msg, col)

    def _handle_track_death(self, track_id: int, player_label: str, cause: str = "was slain"):
        """Handles a single player's death: vanilla smoke poof + vanish; Game Over ONLY if 0 players remain alive."""
        self._kill_dot_tracks.discard(track_id)
        if not any(n.lower() == player_label.lower() for n, _ in self._dead_players_session):
            self._dead_players_session.append((player_label, cause))
        death_msg = f"{player_label} {cause}"
        self.chat_overlay.add_message(death_msg, "#FFFFFF")
        self.view.trigger_death_poof(track_id)
        self.hud.update_status(self.controller.get_recognition_snapshot())

        still_alive = self.controller.has_living_tracks() if hasattr(self.controller, "has_living_tracks") else False
        if not still_alive:
            if len(self._dead_players_session) >= 2:
                all_names = ", ".join(n for n, _ in self._dead_players_session)
                combined_msg = f"{all_names} {cause}"
            else:
                combined_msg = death_msg
            self._trigger_player_death(player_label, death_msg=combined_msg)

    def _show_death_screen(self):
        self._hide_all_overlays()
        self.death_screen.set_death_message(self._last_death_msg or "You died")
        self.death_screen.show()
        self.death_screen.raise_()
        self.chat_overlay.raise_()
        self.advancement_toast.raise_()
        self.split_overlay.raise_()
        self.death_screen.setFocus()

    def _trigger_player_death(self, player_label: str, death_msg: str = ""):
        self._last_death_msg = death_msg or f"{player_label} was slain"
        self._is_game_over = True
        self._show_death_screen()

    def _on_respawn_requested(self):
        self._is_game_over = False
        self._last_death_msg = ""
        self._dead_players_session.clear()
        self._kill_dot_tracks.clear()
        self._kill_dot_timer.stop()
        self.death_screen.hide()
        names = self.controller.respawn_dead_tracks() if hasattr(self.controller, "respawn_dead_tracks") else []
        try:
            SoundManager.get().play_orb()
        except Exception:
            pass
        for n in names:
            self.chat_overlay.add_message(f"{n} respawned", "#AAAAAA")
        self.hud.update_status(self.controller.get_recognition_snapshot())
        self._on_quick_overlay_closed()

    def _on_death_menu_requested(self):
        # Keep dead state active — do NOT respawn until user clicks Respawn (or /respawn)!
        self.death_screen.hide()
        self._show_menu()

    def _hide_all_overlays(self):
        if self.register_screen.isVisible():
            self.register_screen.hide()
            self.register_screen.reset_form()
        if self.chat_overlay.is_input_open:
            self.chat_overlay.close_input()
        self.scan_overlay.hide()
        self.remove_screen.hide()
        self.database_screen.hide()
        self.dashboard_screen.hide()
        self.settings_screen.hide()
        self.photobooth_screen.hide()
        self.live_layout_overlay.hide()
        self.inventory_window.hide()
        self.menu_overlay.hide()
        self.death_screen.hide()
        self._sync_hud_visibility()

    def _open_or_toggle_dashboard(self):
        if self.dashboard_screen.isVisible():
            self.dashboard_screen.hide()
            self._on_quick_overlay_closed()
        else:
            self._hide_all_overlays()
            self.dashboard_screen.raise_()
            self._raise_top_layers()
            self.dashboard_screen.show()
            self.dashboard_screen.setFocus()

    def _open_or_toggle_settings(self):
        if self.settings_screen.isVisible():
            self.settings_screen.hide()
            self._on_quick_overlay_closed()
        else:
            self._hide_all_overlays()
            self.settings_screen.raise_()
            self._raise_top_layers()
            self.settings_screen.show()
            self.settings_screen.setFocus()

    def _open_or_toggle_photobooth(self):
        if self.photobooth_screen.isVisible():
            self.photobooth_screen.hide()
            self._sync_hud_visibility()
            self._on_quick_overlay_closed()
        else:
            self._hide_all_overlays()
            # Suspend live multi-cam frame & hide HUD while Photobooth is active so zero overlap occurs
            if hasattr(self.controller, "set_live_layout_suspended"):
                self.controller.set_live_layout_suspended(True)
            self.view.set_preserve_frame_aspect(False)
            self.hud.hide()
            self.photobooth_screen.raise_()
            self._raise_top_layers()
            self.photobooth_screen.show()
            self.photobooth_screen.setFocus()

    def _on_live_layout_changed(self, layout_key: str, frame_key: str, border_key: str):
        self._live_layout_key = layout_key or "off"
        if hasattr(self.controller, "set_live_layout"):
            self.controller.set_live_layout(self._live_layout_key, frame_key, border_key)
        self._sync_live_frame_mode()

    def _sync_live_frame_mode(self):
        pb_open = self.photobooth_screen.isVisible()
        if hasattr(self.controller, "set_live_layout_suspended"):
            self.controller.set_live_layout_suspended(pb_open)
        use_framed_aspect = (self._live_layout_key not in ("", "off")) and not pb_open
        if use_framed_aspect:
            if self._hud_enabled:
                # Reserve clean top & bottom padding so live framed layout NEVER touches/covers Hotbar!
                self.view.set_preserve_frame_aspect(True, top_pad=46, bottom_pad=116)
            else:
                self.view.set_preserve_frame_aspect(True, top_pad=10, bottom_pad=10)
        else:
            self.view.set_preserve_frame_aspect(False)

    def _open_or_toggle_live_layout(self):
        if self.live_layout_overlay.isVisible():
            self.live_layout_overlay.hide()
            self._on_quick_overlay_closed()
        else:
            self._hide_all_overlays()
            self._sync_live_frame_mode()
            self.live_layout_overlay.raise_()
            self.live_layout_overlay.show()
            self._raise_top_layers()
            self.live_layout_overlay.setFocus()

    def _sync_hud_visibility(self):
        self.hud.setVisible(self._hud_enabled and not self.photobooth_screen.isVisible())
        self._sync_live_frame_mode()

    def _toggle_hud(self):
        new_val = not self._hud_enabled
        if hasattr(self.controller, "set_show_hud"):
            new_val = self.controller.set_show_hud(new_val)
        self._on_hud_toggled(new_val)

    def _on_hud_toggled(self, visible: bool):
        self._hud_enabled = bool(visible)
        self._sync_hud_visibility()

    def _on_scoreboard_toggled(self, visible: bool):
        self.hud.set_show_scoreboard(bool(visible))

    def _on_aspect_ratio_changed(self, ratio: str):
        self.view.set_aspect_ratio(ratio)
        vrect = self.view.video_rect()
        self._last_video_rect = vrect
        self.hud.set_video_rect(vrect)

    def _on_window_size_requested(self, w: int, h: int, center: bool = False):
        if self.isMaximized() or self.isFullScreen():
            self.showNormal()
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(w, avail.width())
            h = min(h, avail.height())
            self.resize(w, h)
            if center:
                x = avail.x() + (avail.width() - w) // 2
                y = avail.y() + (avail.height() - h) // 2
                self.move(x, y)
        else:
            self.resize(w, h)
        QTimer.singleShot(0, self._sync_all_geometries)

    def _show_register_screen(self, from_menu: bool = False):
        self._hide_all_overlays()
        self._return_to_menu_on_close = from_menu
        self.register_screen.raise_()
        self._raise_top_layers()
        self.register_screen.show()
        self.register_screen.setFocus()

    def _show_remove_screen(self, from_menu: bool = False):
        self._hide_all_overlays()
        self._return_to_menu_on_close = from_menu
        self.remove_screen.raise_()
        self._raise_top_layers()
        self.remove_screen.show()
        self.remove_screen.setFocus()

    def _show_database_screen(self, from_menu: bool = False):
        self._hide_all_overlays()
        self._return_to_menu_on_close = from_menu
        self.database_screen.raise_()
        self._raise_top_layers()
        self.database_screen.show()
        self.database_screen.setFocus()

    def _toggle_dashboard(self):
        if (
            self.register_screen.isVisible()
            or self.remove_screen.isVisible()
            or self.database_screen.isVisible()
            or self.menu_overlay.isVisible()
            or self.inventory_window.isVisible()
        ):
            return
        self._open_or_toggle_dashboard()

    def _toggle_settings(self):
        if (
            self.register_screen.isVisible()
            or self.remove_screen.isVisible()
            or self.database_screen.isVisible()
            or self.menu_overlay.isVisible()
            or self.inventory_window.isVisible()
        ):
            return
        self._open_or_toggle_settings()

    def _toggle_photobooth(self):
        if (
            self.register_screen.isVisible()
            or self.remove_screen.isVisible()
            or self.database_screen.isVisible()
            or self.menu_overlay.isVisible()
            or self.inventory_window.isVisible()
        ):
            return
        self._open_or_toggle_photobooth()

    def _on_quick_overlay_closed(self):
        if self._is_game_over:
            self._show_death_screen()
            return
        self._sync_hud_visibility()
        self._raise_top_layers()
        if self.hud.isVisible():
            self.hud.setFocus()
        else:
            self.setFocus()

    def _toggle_inventory(self):
        if (
            self.register_screen.isVisible()
            or self.remove_screen.isVisible()
            or self.database_screen.isVisible()
            or self.dashboard_screen.isVisible()
            or self.settings_screen.isVisible()
            or self.menu_overlay.isVisible()
        ):
            return
        if self.inventory_window.isVisible():
            self.inventory_window.hide()
            self._on_overlay_closed()
        else:
            self.inventory_window.refresh_players()
            self.inventory_window.raise_()
            self.split_overlay.raise_()
            self.inventory_window.show()
            self.inventory_window.setFocus()

    def _on_overlay_closed(self):
        """Kembali ke Game Menu jika dibuka dari menu, atau ke HUD jika dari shortcut."""
        self.scan_overlay.hide()
        if self._return_to_menu_on_close:
            self._return_to_menu_on_close = False
            self._show_menu()
        else:
            self._on_quick_overlay_closed()

    def _on_player_damaged(self, track_id: int, amount: int):
        if self.death_screen.isVisible():
            return
        if hasattr(self.controller, "damage_track"):
            res = self.controller.damage_track(track_id, amount)
            self.hud.update_status(self.controller.get_recognition_snapshot())
            if res is not None:
                _, just_died, label = res
                if just_died:
                    self._handle_track_death(track_id, label, cause="was slain")

    def _on_scan_started(self):
        self.scan_overlay.set_video_rect(self.view.video_rect())
        self.scan_overlay.show()
        self.scan_overlay.raise_()
        self.register_screen.raise_()
        self.split_overlay.raise_()

    def _on_scan_stopped(self):
        self.scan_overlay.hide()

    def _tick(self):
        frame_id, frame, nametags = self.controller.process_frame_fast()
        if frame is not None:
            intro_active = hasattr(self, "intro_overlay") and self.intro_overlay.isVisible()
            if intro_active:
                self.intro_overlay.notify_camera_ready()
            flash_level = self.controller.get_flash_level() if hasattr(self.controller, "get_flash_level") else 0.0
            flash_color = self.controller.get_flash_color_hex() if hasattr(self.controller, "get_flash_color_hex") else "#FFFFFF"
            self.view.set_frame(frame, frame_id=frame_id, nametags=nametags, flash_level=flash_level, flash_color=flash_color)
            vrect = self.view.video_rect()
            if vrect != self._last_video_rect:
                self._last_video_rect = vrect
                self.hud.set_video_rect(vrect)

            self._frame_count += 1
            if not intro_active and self._frame_count % 5 == 0:
                snapshot = self.controller.get_recognition_snapshot()
                self.hud.update_status(snapshot)
                if self.inventory_window.isVisible():
                    self.inventory_window.update_status(snapshot)

        # Konsumsi antrean Minecraft Advancement Toast
        if hasattr(self.controller, "pop_pending_toasts"):
            for toast in self.controller.pop_pending_toasts():
                self.advancement_toast.push(
                    title=toast["title"],
                    subtitle=toast["subtitle"],
                    frame_type=toast.get("frame_type", "task"),
                    icon_key=toast.get("icon_key", "icon_book"),
                )

        if not self.controller.is_alive():
            self.close()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            if not (
                self.register_screen.isVisible()
                or self.remove_screen.isVisible()
                or self.database_screen.isVisible()
                or self.dashboard_screen.isVisible()
                or self.settings_screen.isVisible()
                or self.photobooth_screen.isVisible()
                or self.live_layout_overlay.isVisible()
                or self.inventory_window.isVisible()
                or self.death_screen.isVisible()
                or self.chat_overlay.is_input_open
            ):
                self._toggle_menu()
            return
        elif Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            self.hud.selected_slot = key - Qt.Key.Key_1
            self.inventory_window.selected_slot = key - Qt.Key.Key_1
            self.hud.update()
            if self.inventory_window.isVisible():
                self.inventory_window.update()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self._kill_dot_timer.stop()
        self.timer.stop()
        self.controller.stop()
        super().closeEvent(event)
