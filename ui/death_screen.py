from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from PySide6.QtGui import QPainter, QColor, QLinearGradient
from PySide6.QtCore import Qt, Signal, QRect

from ui.components.minecraft_button import MinecraftButton
from ui.components.overlay_base import BaseOverlayScreen
from ui.mc_assets import get_mc_font


class DeathScreen(BaseOverlayScreen):
    """Authentic Minecraft 'You Died!' Game Over screen with Respawn button."""

    respawn_requested = Signal()
    menu_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent=parent, scrim_alpha=0)
        self._death_message = "Player was slain"
        self.init_ui()

    def init_ui(self):
        self.container_widget = QWidget(self)
        layout = QVBoxLayout(self.container_widget)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        self.lbl_title = QLabel("You Died!", self.container_widget)
        self.lbl_title.setFont(get_mc_font(22, bold=True))
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        layout.addWidget(self.lbl_title)

        self.lbl_reason = QLabel(self._death_message, self.container_widget)
        self.lbl_reason.setFont(get_mc_font(10))
        self.lbl_reason.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_reason.setStyleSheet("color: #E8E8E8; background: transparent;")
        layout.addWidget(self.lbl_reason)

        layout.addSpacing(14)

        self.btn_respawn = MinecraftButton("Respawn", width=260, height=34, parent=self.container_widget)
        self.btn_menu = MinecraftButton("Game Menu", width=260, height=34, parent=self.container_widget)

        layout.addWidget(self.btn_respawn, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.btn_menu, 0, Qt.AlignmentFlag.AlignCenter)

        self.btn_respawn.clicked.connect(self._on_respawn)
        self.btn_menu.clicked.connect(self._on_menu)

    def set_death_message(self, message: str):
        self._death_message = message or "Player was slain"
        self.lbl_reason.setText(self._death_message)

    def _on_respawn(self):
        self.hide()
        self.respawn_requested.emit()

    def _on_menu(self):
        self.hide()
        self.menu_requested.emit()

    def _get_container_rect(self) -> QRect:
        return self.fit_dialog_rect(280, 220, 400, 260, w_ratio=0.85, h_ratio=0.60)

    def _reposition_container(self):
        super()._reposition_container()
        if hasattr(self, "container_widget"):
            btn_w = max(200, self.container_widget.width() - 40)
            self.btn_respawn.setFixedWidth(btn_w)
            self.btn_menu.setFixedWidth(btn_w)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape and not event.isAutoRepeat():
            self._on_respawn()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and not event.isAutoRepeat():
            if self.btn_menu.hasFocus():
                self._on_menu()
            else:
                self._on_respawn()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        # Exact vanilla Minecraft DeathScreen crimson vertical gradient tint
        painter = QPainter(self)
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor(100, 12, 12, 145))
        grad.setColorAt(1.0, QColor(145, 18, 18, 190))
        painter.fillRect(self.rect(), grad)
        painter.end()
