from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QFrame, QHBoxLayout, QComboBox, QSpinBox, QScrollArea,
)
from PySide6.QtGui import QPainter
from PySide6.QtCore import Qt, Signal, QRect, QTimer, QSize

from ui.components.minecraft_button import MinecraftButton, MinecraftSlider
from ui.components.overlay_base import BaseOverlayScreen
from ui.mc_assets import get_mc_font, make_color_swatch_icon
from utils.photobooth_composer import PHOTOBOOTH_FLASH_COLORS


_ASPECT_OPTIONS = (
    ("native", "Ratio: Native"),
    ("9:16", "Ratio: 9:16 Portrait"),
    ("16:9", "Ratio: 16:9 Wide"),
    ("4:3", "Ratio: 4:3 Classic"),
    ("3:4", "Ratio: 3:4 Portrait"),
    ("1:1", "Ratio: 1:1 Square"),
    ("4:5", "Ratio: 4:5 Social"),
    ("2:3", "Ratio: 2:3 Print 4x6"),
    ("free", "Ratio: Fill Window"),
)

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

_SPIN_STYLE = """
    QSpinBox {
        background-color: #161616;
        color: #FFFFFF;
        border: 2px solid #606060;
        padding: 2px 5px;
        min-height: 22px;
    }
    QSpinBox:focus {
        border: 2px solid #FFFF55;
    }
    QSpinBox[mc_editing="true"] {
        background-color: #1D2B1D;
        border: 2px solid #55FF55;
    }
"""


class SettingsScreen(BaseOverlayScreen):
    """Persistent camera, lighting, aspect ratio, window size & reset settings panel (C / /settings)."""

    closed = Signal()
    aspect_ratio_changed = Signal(str)
    window_size_requested = Signal(int, int, bool)  # (width, height, center_on_screen)
    hud_toggled = Signal(bool)
    scoreboard_toggled = Signal(bool)
    layout_requested = Signal()

    def __init__(self, controller, parent=None):
        super().__init__(parent=parent, scrim_alpha=170)
        self.controller = controller
        self._syncing = False
        self.init_ui()

        self._live_timer = QTimer(self)
        self._live_timer.setInterval(400)
        self._live_timer.timeout.connect(self._sync_light_status)

        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._clear_notice)

    def init_ui(self):
        self.container_widget = QWidget(self)
        outer = QVBoxLayout(self.container_widget)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(6)

        self.label_title = QLabel("OPTIONS", self.container_widget)
        self.label_title.setFont(get_mc_font(12, bold=True))
        self.label_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        outer.addWidget(self.label_title)

        # Frameless scroll area so Options never clips on small/minimized windows
        self.scroll_area = QScrollArea(self.container_widget)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical { background: #1A1A1A; width: 6px; border: none; }
            QScrollBar::handle:vertical { background: #666666; min-height: 20px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)
        self.scroll_content = QWidget(self.scroll_area)
        layout = QVBoxLayout(self.scroll_content)
        layout.setContentsMargins(0, 0, 2, 0)
        layout.setSpacing(5)
        self.scroll_area.setWidget(self.scroll_content)
        outer.addWidget(self.scroll_area, 1)

        # Live ambient light bar
        self.light_bar = QFrame(self.scroll_content)
        self.light_bar.setStyleSheet("""
            QFrame {
                background-color: #1A1A1A;
                border: 2px solid #5A5A5A;
            }
        """)
        lb_layout = QHBoxLayout(self.light_bar)
        lb_layout.setContentsMargins(8, 4, 8, 4)
        lb_layout.setSpacing(6)

        self.lbl_luma = QLabel("LIGHT: --", self.light_bar)
        self.lbl_luma.setFont(get_mc_font(8, bold=True))
        self.lbl_luma.setStyleSheet("color: #E0E0E0; background: transparent; border: none;")

        self.lbl_flash = QLabel("BRIGHT", self.light_bar)
        self.lbl_flash.setFont(get_mc_font(8, bold=True))
        self.lbl_flash.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_flash.setStyleSheet("color: #55FF55; background: transparent; border: none;")

        lb_layout.addWidget(self.lbl_luma)
        lb_layout.addStretch(1)
        lb_layout.addWidget(self.lbl_flash)
        layout.addWidget(self.light_bar)

        # Row 1: Camera Index | Mirror
        row_cam = QHBoxLayout()
        row_cam.setSpacing(6)
        self.btn_camera = MinecraftButton("Camera #0", width=120, height=28, parent=self.scroll_content)
        self.btn_mirror = MinecraftButton("Mirror: ON", width=120, height=28, parent=self.scroll_content)
        self.btn_camera.set_fluid_width(28)
        self.btn_mirror.set_fluid_width(28)
        row_cam.addWidget(self.btn_camera, 1)
        row_cam.addWidget(self.btn_mirror, 1)
        layout.addLayout(row_cam)

        # Row 2: Aspect Ratio Dropdown (9:16 + all standard ratios)
        self.combo_ratio = QComboBox(self.scroll_content)
        self.combo_ratio.setFont(get_mc_font(8, bold=True))
        self.combo_ratio.setMinimumWidth(60)
        self.combo_ratio.setStyleSheet(_COMBO_STYLE)
        for code, lbl in _ASPECT_OPTIONS:
            self.combo_ratio.addItem(lbl, code)
        layout.addWidget(self.combo_ratio)

        # Row 3: Custom Window Size (Width x Height + Apply) — compact min widths so zero right clipping!
        size_row = QHBoxLayout()
        size_row.setSpacing(5)
        self.spin_width = QSpinBox(self.scroll_content)
        self.spin_width.setRange(360, 1920)
        self.spin_width.setSingleStep(20)
        self.spin_width.setPrefix("W:")
        self.spin_width.setMinimumWidth(58)
        self.spin_width.setFont(get_mc_font(8, bold=True))
        self.spin_width.setStyleSheet(_SPIN_STYLE)

        self.spin_height = QSpinBox(self.scroll_content)
        self.spin_height.setRange(420, 1200)
        self.spin_height.setSingleStep(20)
        self.spin_height.setPrefix("H:")
        self.spin_height.setMinimumWidth(58)
        self.spin_height.setFont(get_mc_font(8, bold=True))
        self.spin_height.setStyleSheet(_SPIN_STYLE)

        self.btn_apply_size = MinecraftButton("Apply", width=58, height=26, parent=self.scroll_content)
        size_row.addWidget(self.spin_width, 1)
        size_row.addWidget(self.spin_height, 1)
        size_row.addWidget(self.btn_apply_size)
        layout.addLayout(size_row)

        # Row 4: Manual Flash | Auto Flash + Color Dropdown + Slider
        row_flash = QHBoxLayout()
        row_flash.setSpacing(6)
        self.btn_manual_flash = MinecraftButton("Flash: OFF", width=120, height=28, parent=self.scroll_content)
        self.btn_auto_flash = MinecraftButton("Auto Flash: ON", width=120, height=28, parent=self.scroll_content)
        self.btn_manual_flash.set_fluid_width(28)
        self.btn_auto_flash.set_fluid_width(28)
        row_flash.addWidget(self.btn_manual_flash, 1)
        row_flash.addWidget(self.btn_auto_flash, 1)
        layout.addLayout(row_flash)

        self.combo_flash_color = QComboBox(self.scroll_content)
        self.combo_flash_color.setFont(get_mc_font(8, bold=True))
        self.combo_flash_color.setIconSize(QSize(12, 12))
        self.combo_flash_color.setMinimumWidth(60)
        self.combo_flash_color.setStyleSheet(_COMBO_STYLE)
        for key, lbl, val in PHOTOBOOTH_FLASH_COLORS:
            if key == "off":
                continue
            self.combo_flash_color.addItem(make_color_swatch_icon(val), f"Flash Color: {lbl}", key)
        layout.addWidget(self.combo_flash_color)

        self.slider_flash = MinecraftSlider("Flash", value=100, width=200, height=24, parent=self.scroll_content)
        self.slider_flash.set_fluid_width(24)
        layout.addWidget(self.slider_flash)

        # Row 5: Auto Brightness + Slider
        self.btn_auto_bright = MinecraftButton("", width=200, height=28, parent=self.scroll_content)
        self.btn_auto_bright.set_fluid_width(28)
        self.slider_bright = MinecraftSlider("Brightness", value=60, width=200, height=24, parent=self.scroll_content)
        self.slider_bright.set_fluid_width(24)
        layout.addWidget(self.btn_auto_bright)
        layout.addWidget(self.slider_bright)

        # Row 6: HUD | Server Scoreboard
        row_hud = QHBoxLayout()
        row_hud.setSpacing(6)
        self.btn_hud = MinecraftButton("HUD: ON", width=120, height=28, parent=self.scroll_content)
        self.btn_scoreboard = MinecraftButton("Server: ON", width=120, height=28, parent=self.scroll_content)
        self.btn_hud.set_fluid_width(28)
        self.btn_scoreboard.set_fluid_width(28)
        row_hud.addWidget(self.btn_hud, 1)
        row_hud.addWidget(self.btn_scoreboard, 1)
        layout.addLayout(row_hud)

        # Row 7: Nametag | Sound
        row_misc = QHBoxLayout()
        row_misc.setSpacing(6)
        self.btn_nametag = MinecraftButton("", width=120, height=28, parent=self.scroll_content)
        self.btn_sound = MinecraftButton("", width=120, height=28, parent=self.scroll_content)
        self.btn_nametag.set_fluid_width(28)
        self.btn_sound.set_fluid_width(28)
        row_misc.addWidget(self.btn_nametag, 1)
        row_misc.addWidget(self.btn_sound, 1)
        layout.addLayout(row_misc)

        # Row 7.5: Live Layout & Filter (active outside Photobooth)
        self.btn_live_layout = MinecraftButton("Layout & Filter", width=200, height=28, parent=self.scroll_content)
        self.btn_live_layout.set_fluid_width(28)
        layout.addWidget(self.btn_live_layout)

        # Row 8: Auto Present | Reset Defaults
        row_extra = QHBoxLayout()
        row_extra.setSpacing(6)
        self.btn_auto_present = MinecraftButton("Auto Present: OFF", width=120, height=28, parent=self.scroll_content)
        self.btn_reset = MinecraftButton("Reset Defaults", width=120, height=28, parent=self.scroll_content)
        self.btn_auto_present.set_fluid_width(28)
        self.btn_reset.set_fluid_width(28)
        row_extra.addWidget(self.btn_auto_present, 1)
        row_extra.addWidget(self.btn_reset, 1)
        layout.addLayout(row_extra)

        self.lbl_notice = QLabel("", self.scroll_content)
        self.lbl_notice.setFont(get_mc_font(7))
        self.lbl_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_notice.setStyleSheet("color: #FFFF55; background: transparent;")
        self.lbl_notice.hide()
        layout.addWidget(self.lbl_notice)
        layout.addStretch(1)

        self.btn_close = MinecraftButton("Close", width=200, height=30, parent=self.container_widget)
        self.btn_close.set_fluid_width(30)
        outer.addWidget(self.btn_close)

        self.full_controls = [
            self.slider_flash,
            self.btn_auto_bright,
            self.slider_bright,
        ]

        # Signals
        self.btn_camera.clicked.connect(self._cycle_camera)
        self.btn_mirror.clicked.connect(self._toggle_mirror)
        self.combo_ratio.currentIndexChanged.connect(self._on_ratio_changed)
        self.btn_apply_size.clicked.connect(self._on_apply_size)
        self.btn_manual_flash.clicked.connect(self._toggle_manual_flash)
        self.btn_auto_flash.clicked.connect(self._toggle_auto_flash)
        self.combo_flash_color.currentIndexChanged.connect(self._on_flash_color_changed)
        self.slider_flash.value_changed.connect(self._on_flash_slider)
        self.btn_auto_bright.clicked.connect(self._toggle_auto_brightness)
        self.slider_bright.value_changed.connect(self._on_bright_slider)
        self.btn_hud.clicked.connect(self._toggle_hud)
        self.btn_scoreboard.clicked.connect(self._toggle_scoreboard)
        self.btn_nametag.clicked.connect(self._toggle_nametag)
        self.btn_sound.clicked.connect(self._toggle_sound)
        self.btn_live_layout.clicked.connect(self._on_layout_clicked)
        self.btn_auto_present.clicked.connect(self._toggle_auto_present)
        self.btn_reset.clicked.connect(self._on_reset_defaults)
        self.btn_close.clicked.connect(self._close_screen)

    def _show_notice(self, text: str):
        self.lbl_notice.setText(text)
        self.lbl_notice.show()
        self._notice_timer.start(2200)

    def _clear_notice(self):
        self.lbl_notice.hide()

    def _cycle_camera(self):
        st = self.controller.get_settings_state()
        curr = st.get("camera_index", 0)
        for step in (1, 2):
            candidate = (curr + step) % 3
            if self.controller.switch_camera(candidate):
                self._clear_notice()
                self._sync_ui()
                return
        self._show_notice("Only 1 camera available")

    def _toggle_mirror(self):
        st = self.controller.get_settings_state()
        self.controller.set_camera_mirror(not st["mirror"])
        self._sync_ui()

    def _on_ratio_changed(self):
        if self._syncing:
            return
        code = self.combo_ratio.currentData() or "native"
        self.controller.set_aspect_ratio(code)
        self.aspect_ratio_changed.emit(code)

    def _on_apply_size(self):
        w = self.spin_width.value()
        h = self.spin_height.value()
        w, h = self.controller.set_window_size(w, h)
        self.window_size_requested.emit(w, h, False)
        self._show_notice(f"Size set to {w} x {h}")

    def _toggle_manual_flash(self):
        st = self.controller.get_settings_state()
        self.controller.set_manual_flash(not st.get("manual_flash", False))
        self._sync_ui()

    def _toggle_auto_flash(self):
        st = self.controller.get_settings_state()
        self.controller.set_auto_flash(not st["auto_flash"])
        self._sync_ui()

    def _on_flash_color_changed(self):
        if self._syncing:
            return
        ckey = self.combo_flash_color.currentData() or "white"
        if hasattr(self.controller, "set_flash_color"):
            self.controller.set_flash_color(ckey)

    def _on_flash_slider(self, val: int):
        self.controller.set_flash_strength(val)
        self._sync_light_status()

    def _toggle_auto_brightness(self):
        st = self.controller.get_settings_state()
        self.controller.set_auto_brightness(not st["auto_brightness"])
        self._sync_ui()

    def _on_bright_slider(self, val: int):
        self.controller.set_brightness_level(val)
        self._sync_light_status()

    def _toggle_hud(self):
        st = self.controller.get_settings_state()
        val = self.controller.set_show_hud(not st.get("show_hud", True))
        self.hud_toggled.emit(val)
        self._sync_ui()

    def _toggle_scoreboard(self):
        st = self.controller.get_settings_state()
        val = self.controller.set_show_scoreboard(not st.get("show_scoreboard", True))
        self.scoreboard_toggled.emit(val)
        self._sync_ui()

    def _toggle_auto_present(self):
        st = self.controller.get_settings_state()
        self.controller.set_auto_present(not st.get("auto_present", False))
        self._sync_ui()

    def _toggle_nametag(self):
        st = self.controller.get_settings_state()
        self.controller.set_show_nametags(not st["show_nametags"])
        self._sync_ui()

    def _toggle_sound(self):
        st = self.controller.get_settings_state()
        self.controller.set_sound_muted(not st["sound_muted"])
        self._sync_ui()

    def _on_layout_clicked(self):
        self.hide()
        self.layout_requested.emit()

    def _on_reset_defaults(self):
        st = self.controller.reset_settings_to_default()
        self._sync_ui()
        self.aspect_ratio_changed.emit(st["aspect_ratio"])
        self.hud_toggled.emit(bool(st.get("show_hud", True)))
        self.scoreboard_toggled.emit(bool(st.get("show_scoreboard", True)))
        self.window_size_requested.emit(st["window_width"], st["window_height"], True)
        self._show_notice("Restored default settings")

    def _sync_ui(self):
        self._syncing = True
        st = self.controller.get_settings_state()
        self.btn_camera.setText(f"Camera #{st.get('camera_index', 0)}")
        self.btn_mirror.setText(f"Mirror: {'ON' if st['mirror'] else 'OFF'}")

        r_idx = self.combo_ratio.findData(st.get("aspect_ratio", "native"))
        if r_idx >= 0:
            self.combo_ratio.setCurrentIndex(r_idx)

        self.spin_width.setValue(int(st.get("window_width", 400)))
        self.spin_height.setValue(int(st.get("window_height", 711)))

        manual_on = bool(st.get("manual_flash", False))
        self.btn_manual_flash.setText(f"Flash: {'ON' if manual_on else 'OFF'}")
        self.btn_auto_flash.setText(f"Auto Flash: {'ON' if st['auto_flash'] else 'OFF'}")
        fc_idx = self.combo_flash_color.findData(st.get("flash_color", "white"))
        if fc_idx >= 0:
            self.combo_flash_color.setCurrentIndex(fc_idx)
        self.slider_flash.set_value(st["flash_strength"], emit_signal=False)
        self.slider_flash.setEnabled(manual_on or st["auto_flash"])

        self.btn_auto_bright.setText(f"Auto Brightness: {'ON' if st['auto_brightness'] else 'OFF'}")
        self.slider_bright.set_value(st["brightness_level"], emit_signal=False)
        self.slider_bright.setEnabled(st["auto_brightness"])

        self.btn_hud.setText(f"HUD: {'ON' if st.get('show_hud', True) else 'OFF'}")
        self.btn_scoreboard.setText(f"Server: {'ON' if st.get('show_scoreboard', True) else 'OFF'}")
        self.btn_nametag.setText(f"Nametag: {'ON' if st['show_nametags'] else 'OFF'}")
        self.btn_sound.setText(f"Sound: {'OFF' if st['sound_muted'] else 'ON'}")
        live_lk = self.controller.get_live_layout()[0] if hasattr(self.controller, "get_live_layout") else "off"
        cur_filter = self.controller.get_photobooth_filter() if hasattr(self.controller, "get_photobooth_filter") else "none"
        if live_lk and live_lk != "off":
            from utils.photobooth_composer import LAYOUTS_BY_KEY
            lo = LAYOUTS_BY_KEY.get(live_lk)
            self.btn_live_layout.setText(f"Layout: {lo.label if lo else live_lk}")
        elif cur_filter and cur_filter != "none":
            from utils.photobooth_filters import PHOTOBOOTH_FILTERS
            lbl_map = dict(PHOTOBOOTH_FILTERS)
            self.btn_live_layout.setText(f"Layout: {lbl_map.get(cur_filter, cur_filter)}")
        else:
            self.btn_live_layout.setText("Layout & Filter")
        self.btn_auto_present.setText(f"Auto Present: {'ON' if st.get('auto_present', False) else 'OFF'}")
        self._syncing = False
        self._sync_light_status(st)

    def _sync_light_status(self, st=None):
        if st is None:
            st = self.controller.get_settings_state()
        luma = int(round(st["luma"]))
        self.lbl_luma.setText(f"LIGHT: {luma}")

        if (st.get("manual_flash", False) or st["auto_flash"]) and st["flash_active"]:
            self.lbl_flash.setText("FLASH ON")
            self.lbl_flash.setStyleSheet("color: #FFFF55; background: transparent; border: none;")
        elif st["auto_brightness"] and st["brightness_boost"] > 0.05:
            self.lbl_flash.setText("BRIGHTNESS+")
            self.lbl_flash.setStyleSheet("color: #55FFFF; background: transparent; border: none;")
        else:
            self.lbl_flash.setText("BRIGHT")
            self.lbl_flash.setStyleSheet("color: #55FF55; background: transparent; border: none;")

    def showEvent(self, event):
        super().showEvent(event)
        self._clear_notice()
        self._sync_ui()
        self._reposition_container()
        self._live_timer.start()

    def hideEvent(self, event):
        self._live_timer.stop()
        super().hideEvent(event)

    def _get_container_rect(self) -> QRect:
        return self.fit_standard_dialog()

    def _reposition_container(self):
        if not hasattr(self, "container_widget"):
            return
        rect = self._get_container_rect()
        self.container_widget.setFixedSize(rect.width(), rect.height())
        self.container_widget.move(rect.x(), rect.y())

    def mousePressEvent(self, event):
        if not self._get_container_rect().contains(event.position().toPoint()):
            self._close_screen()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        self.draw_dialog_background(painter, self._get_container_rect(), scrim_alpha=170)
        painter.end()
