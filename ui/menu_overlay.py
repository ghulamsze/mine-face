"""
Modul Layar Menu Pause Minecraft (ui/menu_overlay.py).
Menampilkan menu pause khas Minecraft dengan navigasi keyboard dan mouse.
"""

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QHBoxLayout
from PySide6.QtGui import QPainter, QColor
from PySide6.QtCore import Qt, Signal, QRect, QTimer
from ui.mc_assets import get_mc_font
from ui.components.minecraft_button import MinecraftButton
from ui.components.overlay_base import BaseOverlayScreen


class MenuOverlay(BaseOverlayScreen):
    """Layar Pause / Game Menu khas Minecraft Vanilla."""
    resume_requested = Signal()
    quit_requested = Signal()
    register_requested = Signal()
    remove_requested = Signal()
    database_requested = Signal()
    photobooth_requested = Signal()
    settings_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent=parent, scrim_alpha=160)
        self._dialog_nav_enabled = False  # Uses dedicated index navigation below
        self.selected_idx = -1  # Default tidak ada tombol terseleksi
        self.init_ui()

    def showEvent(self, event):
        super().showEvent(event)
        self.selected_idx = -1  # Reset: tidak ada seleksi panah awal
        self._update_button_focus()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape and not event.isAutoRepeat():
            self.resume_requested.emit()
            return
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_W):
            if self.selected_idx == -1:
                self.selected_idx = len(self.buttons) - 1
            else:
                self.selected_idx = (self.selected_idx - 1) % len(self.buttons)
            self._update_button_focus()
            return
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_S):
            if self.selected_idx == -1:
                self.selected_idx = 0
            else:
                self.selected_idx = (self.selected_idx + 1) % len(self.buttons)
            self._update_button_focus()
            return
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_A):
            if self.selected_idx == 2:
                self.selected_idx = 1
            elif self.selected_idx == -1:
                self.selected_idx = 0
            else:
                self.selected_idx = (self.selected_idx - 1) % len(self.buttons)
            self._update_button_focus()
            return
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_D):
            if self.selected_idx == 1:
                self.selected_idx = 2
            elif self.selected_idx == -1:
                self.selected_idx = 0
            else:
                self.selected_idx = (self.selected_idx + 1) % len(self.buttons)
            self._update_button_focus()
            return
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if 0 <= self.selected_idx < len(self.buttons):
                btn = self.buttons[self.selected_idx]
                btn.setDown(True)
                btn.update()

                # Trigger click dengan animasi tekan singkat
                def trigger_btn(target_btn=btn):
                    target_btn.setDown(False)
                    target_btn.update()
                    target_btn.click()

                QTimer.singleShot(150, trigger_btn)
            return
        super().keyPressEvent(event)

    def _update_button_focus(self):
        for idx, btn in enumerate(self.buttons):
            btn.keyboard_focused = (idx == self.selected_idx)
            btn.update()

    def mousePressEvent(self, event):
        # Tutup game menu jika klik di luar kotak menu
        click_pos = event.position().toPoint()
        container_rect = self._get_container_rect()
        if not container_rect.contains(click_pos):
            self.resume_requested.emit()
        else:
            super().mousePressEvent(event)

    def _get_container_rect(self):
        return self.fit_standard_dialog()

    def init_ui(self):
        # Center Container Widget
        self.container_widget = QWidget(self)

        container_layout = QVBoxLayout(self.container_widget)
        container_layout.setAlignment(Qt.AlignCenter)
        container_layout.setContentsMargins(14, 12, 14, 12)
        container_layout.setSpacing(6)
        container_layout.addStretch(1)

        # Title: Game Menu
        self.title_label = QLabel("Game Menu", self.container_widget)
        self.title_label.setFont(get_mc_font(16, bold=True))
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setStyleSheet("color: white; background: transparent; padding-bottom: 6px;")
        container_layout.addWidget(self.title_label)

        # Buttons (Remove merged into Database; Database placed directly above Quit)
        self.btn_resume = MinecraftButton("Back to Game")
        self.btn_register = MinecraftButton("Register Face")
        self.btn_photobooth = MinecraftButton("Photobooth")
        self.btn_settings = MinecraftButton("Options")
        self.btn_database = MinecraftButton("Database")
        self.btn_quit = MinecraftButton("Save and Quit to Title")

        self.buttons = [
            self.btn_resume,
            self.btn_register,
            self.btn_photobooth,
            self.btn_settings,
            self.btn_database,
            self.btn_quit,
        ]

        self.row1_layout = QHBoxLayout()
        self.row1_layout.setSpacing(6)
        self.row1_layout.setAlignment(Qt.AlignCenter)
        self.row1_layout.addWidget(self.btn_register)
        self.row1_layout.addWidget(self.btn_photobooth)

        container_layout.addWidget(self.btn_resume)
        container_layout.addLayout(self.row1_layout)
        container_layout.addWidget(self.btn_settings)
        container_layout.addWidget(self.btn_database)
        container_layout.addSpacing(6)
        container_layout.addWidget(self.btn_quit)
        container_layout.addStretch(1)

        self.btn_resume.clicked.connect(self.resume_requested.emit)
        self.btn_register.clicked.connect(self.register_requested.emit)
        self.btn_photobooth.clicked.connect(self.photobooth_requested.emit)
        self.btn_settings.clicked.connect(self.settings_requested.emit)
        self.btn_database.clicked.connect(self.database_requested.emit)
        self.btn_quit.clicked.connect(self.quit_requested.emit)

        self._reposition_container()

    def _reposition_container(self):
        if not hasattr(self, 'container_widget'):
            return

        rect = self._get_container_rect()
        btn_w = rect.width() - 28
        half_w = (btn_w - 6) // 2
        rem_w = btn_w - 6 - half_w
        btn_h = 30

        self.container_widget.setFixedSize(rect.width(), rect.height())
        self.container_widget.move(rect.x(), rect.y())

        self.btn_resume.setFixedSize(btn_w, btn_h)
        self.btn_register.setFixedSize(half_w, btn_h)
        self.btn_photobooth.setFixedSize(rem_w, btn_h)
        self.btn_settings.setFixedSize(btn_w, btn_h)
        self.btn_database.setFixedSize(btn_w, btn_h)
        self.btn_quit.setFixedSize(btn_w, btn_h)