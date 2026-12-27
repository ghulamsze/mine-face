from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QApplication
)
from PySide6.QtGui import QPainter, QColor, QFont, QPen, QBrush
from PySide6.QtCore import Qt, Signal, QRect, QTimer, QEvent

from ui.components.minecraft_button import MinecraftButton
from ui.components.overlay_base import BaseOverlayScreen
from ui.mc_assets import MCAssets, get_mc_font, draw_mc_text
from utils.sound_manager import SoundManager
from registration.registration_session import RegistrationStatus, FinalizeResult
from database.player_database import DuplicateNimError

STATUS_MESSAGES = {
    RegistrationStatus.INACTIVE: "",
    RegistrationStatus.NO_FACE: "No face detected.",
    RegistrationStatus.MULTIPLE_FACES: "Warning: Multiple faces detected.",
    RegistrationStatus.PARTIAL_OUT_OF_FRAME: "Center your face in the frame.",
    RegistrationStatus.TOO_SMALL: "Move closer to the camera.",
    RegistrationStatus.TOO_DARK: "Lighting is too dark.",
    RegistrationStatus.BLURRY: "Hold still — image is blurry.",
    RegistrationStatus.NEED_VARIATION: "Adjust angle slightly...",
    RegistrationStatus.SAMPLE_ACCEPTED: "Sample captured!",
    RegistrationStatus.READY: "Scan complete! Saving...",
}


class RegisterScreen(BaseOverlayScreen):
    """Layar formulir dan pemindaian wajah untuk registrasi pemain baru bertema Minecraft."""
    closed = Signal()
    scan_started = Signal()
    scan_stopped = Signal()
    scan_progress_updated = Signal(dict)

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.mc_assets = MCAssets.get()
        self.is_scanning = False
        self.duplicate_warning_active = False
        self.last_dup_player_id = ""
        self.last_dup_sim = 0.0
        self._last_sample_count = 0

        self.init_ui()

        # Polling timer untuk memperbarui progress registrasi
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(50)
        self.poll_timer.timeout.connect(self._on_poll_progress)

    def init_ui(self):
        self.container_widget = QWidget(self)

        self.layout_main = QVBoxLayout(self.container_widget)
        self.layout_main.setAlignment(Qt.AlignCenter)
        self.layout_main.setContentsMargins(14, 12, 14, 12)
        self.layout_main.setSpacing(6)

        # 1. Judul Layar
        self.label_title = QLabel("Register Player", self.container_widget)
        self.label_title.setFont(get_mc_font(14, bold=True))
        self.label_title.setAlignment(Qt.AlignCenter)
        self.label_title.setStyleSheet("color: white; background: transparent;")
        self.layout_main.addWidget(self.label_title)

        # 2. Form Input: Nama
        self.label_name = QLabel("PLAYER NAME:", self.container_widget)
        self.label_name.setFont(get_mc_font(9, bold=True))
        self.label_name.setStyleSheet("color: #E0E0E0; background: transparent;")
        self.layout_main.addWidget(self.label_name)

        self.input_name = QLineEdit(self.container_widget)
        self.input_name.setFont(get_mc_font(10))
        self.input_name.setPlaceholderText("Full Name...")
        self.input_name.setStyleSheet("""
            QLineEdit {
                background-color: #000000;
                color: #FFFFFF;
                border: 2px solid #A0A0A0;
                padding: 4px 8px;
            }
            QLineEdit:focus {
                border: 2px solid #FFFFFF;
            }
        """)
        self.layout_main.addWidget(self.input_name)

        # 3. Form Input: NIM
        self.label_nim = QLabel("STUDENT NIM:", self.container_widget)
        self.label_nim.setFont(get_mc_font(9, bold=True))
        self.label_nim.setStyleSheet("color: #E0E0E0; background: transparent;")
        self.layout_main.addWidget(self.label_nim)

        self.input_nim = QLineEdit(self.container_widget)
        self.input_nim.setFont(get_mc_font(10))
        self.input_nim.setPlaceholderText("Student ID (NIM)...")
        self.input_nim.setStyleSheet("""
            QLineEdit {
                background-color: #000000;
                color: #FFFFFF;
                border: 2px solid #A0A0A0;
                padding: 4px 8px;
            }
            QLineEdit:focus {
                border: 2px solid #FFFFFF;
            }
        """)
        self.layout_main.addWidget(self.input_nim)

        # 4. Status Feedback (hidden unless error/progress — no instructional clutter)
        self.label_status = QLabel("", self.container_widget)
        self.label_status.setFont(get_mc_font(8))
        self.label_status.setAlignment(Qt.AlignCenter)
        self.label_status.setWordWrap(True)
        self.label_status.setStyleSheet("color: #FFFF55; background: transparent;")
        self.label_status.hide()
        self.layout_main.addWidget(self.label_status)

        # 5. Tombol Aksi (snug spacing, uniform 30px height, zero empty void)
        self.layout_main.addSpacing(4)
        self.btn_action = MinecraftButton("Start Face Scan", width=280, height=30, parent=self.container_widget)
        self.btn_cancel = MinecraftButton("Close", width=280, height=30, parent=self.container_widget)

        self.layout_main.addWidget(self.btn_action, 0, Qt.AlignmentFlag.AlignCenter)
        self.layout_main.addSpacing(4)
        self.layout_main.addWidget(self.btn_cancel, 0, Qt.AlignmentFlag.AlignCenter)

        # 6. Panel Peringatan Duplikasi Wajah (Hidden secara default)
        self.dup_dialog_widget = QWidget(self.container_widget)
        self.dup_layout = QVBoxLayout(self.dup_dialog_widget)
        self.dup_layout.setAlignment(Qt.AlignCenter)
        self.dup_layout.setContentsMargins(10, 10, 10, 10)
        self.dup_layout.setSpacing(6)

        self.dup_label_title = QLabel("WARNING: DUPLICATE FACE", self.dup_dialog_widget)
        self.dup_label_title.setFont(get_mc_font(10, bold=True))
        self.dup_label_title.setAlignment(Qt.AlignCenter)
        self.dup_label_title.setStyleSheet("color: #FF5555; background: transparent;")
        self.dup_layout.addWidget(self.dup_label_title)

        self.dup_label_desc = QLabel("", self.dup_dialog_widget)
        self.dup_label_desc.setFont(get_mc_font(8))
        self.dup_label_desc.setAlignment(Qt.AlignCenter)
        self.dup_label_desc.setWordWrap(True)
        self.dup_label_desc.setStyleSheet("color: #FFFFFF; background: transparent;")
        self.dup_layout.addWidget(self.dup_label_desc)

        self.dup_btn_layout = QHBoxLayout()
        self.dup_btn_layout.setSpacing(6)
        self.btn_dup_confirm = MinecraftButton("Register Anyway", width=120, height=30, parent=self.dup_dialog_widget)
        self.btn_dup_cancel = MinecraftButton("Cancel", width=120, height=30, parent=self.dup_dialog_widget)
        self.dup_btn_layout.addWidget(self.btn_dup_confirm)
        self.dup_btn_layout.addWidget(self.btn_dup_cancel)
        self.dup_layout.addLayout(self.dup_btn_layout)

        self.dup_dialog_widget.setStyleSheet("""
            QWidget {
                background-color: #222222;
                border: 2px solid #FF5555;
            }
        """)
        self.dup_dialog_widget.hide()
        self.layout_main.addWidget(self.dup_dialog_widget)

        # Koneksi sinyal & Event Filters untuk navigasi keyboard (Enter & Arrow Up/Down)
        self.input_name.installEventFilter(self)
        self.input_nim.installEventFilter(self)
        self.btn_action.installEventFilter(self)
        self.btn_cancel.installEventFilter(self)
        self.btn_dup_confirm.installEventFilter(self)
        self.btn_dup_cancel.installEventFilter(self)

        self.input_name.returnPressed.connect(self._focus_nim)
        self.input_nim.returnPressed.connect(self._on_action_clicked)

        self.btn_action.clicked.connect(self._on_action_clicked)
        self.btn_cancel.clicked.connect(self._on_cancel_clicked)
        self.btn_dup_confirm.clicked.connect(self._on_dup_confirm)
        self.btn_dup_cancel.clicked.connect(self._on_dup_cancel)

    def _focus_nim(self):
        self.input_nim.setFocus()
        self.input_nim.selectAll()

    def _focus_name(self):
        self.input_name.setFocus()
        self.input_name.selectAll()

    def _reject_field(self, field: QLineEdit, message: str):
        """Plays rejection sound, flashes red border, and focuses the offending field."""
        try:
            SoundManager.get().play_deny()
        except Exception:
            pass
        self.label_status.setText(message)
        self.label_status.setStyleSheet("color: #FF5555; background: transparent;")
        self.label_status.show()
        normal_style = """
            QLineEdit {
                background-color: #000000;
                color: #FFFFFF;
                border: 2px solid #A0A0A0;
                padding: 4px 8px;
            }
            QLineEdit:focus {
                border: 2px solid #FFFFFF;
            }
        """
        error_style = """
            QLineEdit {
                background-color: #2A0E0E;
                color: #FFFFFF;
                border: 2px solid #FF5555;
                padding: 4px 8px;
            }
        """
        field.setStyleSheet(error_style)
        field.setFocus()
        field.selectAll()
        QTimer.singleShot(1100, lambda f=field, s=normal_style: f.setStyleSheet(s))

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if watched == self.input_name:
                if key in (Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self._focus_nim()
                    return True
                elif key == Qt.Key.Key_Up:
                    self.btn_cancel.setFocus()
                    return True
            elif watched == self.input_nim:
                if key == Qt.Key.Key_Up:
                    self._focus_name()
                    return True
                elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self._on_action_clicked()
                    return True
                elif key == Qt.Key.Key_Down:
                    self.btn_action.setFocus()
                    return True
            elif watched == self.btn_action:
                if key == Qt.Key.Key_Up:
                    self._focus_nim()
                    return True
                elif key == Qt.Key.Key_Down:
                    self.btn_cancel.setFocus()
                    return True
                elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                    self._on_action_clicked()
                    return True
            elif watched == self.btn_cancel:
                if key == Qt.Key.Key_Up:
                    if not self.is_scanning:
                        self.btn_action.setFocus()
                    return True
                elif key == Qt.Key.Key_Down:
                    if not self.is_scanning:
                        self._focus_name()
                    return True
                elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                    self._on_cancel_clicked()
                    return True
            elif watched in (self.btn_dup_confirm, self.btn_dup_cancel):
                if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
                    if watched == self.btn_dup_confirm:
                        self.btn_dup_cancel.setFocus()
                    else:
                        self.btn_dup_confirm.setFocus()
                    return True
                elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                    if watched == self.btn_dup_confirm:
                        self._on_dup_confirm()
                    else:
                        self._on_dup_cancel()
                    return True
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.reset_form()
        self._reposition_container()
        # Defer focus agar widget sudah fully visible sebelum setFocus dipanggil
        # sehingga arrow up/down langsung bisa digunakan saat layar terbuka
        QTimer.singleShot(0, self._focus_name)

    def reset_form(self):
        self.is_scanning = False
        self.duplicate_warning_active = False
        self._last_sample_count = 0
        self.dup_dialog_widget.hide()
        self.label_title.show()
        self.label_name.show()
        self.input_name.show()
        self.label_nim.show()
        self.input_nim.show()
        self.btn_action.show()
        self.label_status.hide()
        self.btn_cancel.show()
        self.input_name.setEnabled(True)
        self.input_nim.setEnabled(True)
        self.input_name.clear()
        self.input_nim.clear()
        self.label_status.setText("")
        self.label_status.setStyleSheet("color: #FFFF55; background: transparent;")
        self.btn_action.setText("Start Face Scan")
        self.btn_action.setEnabled(True)
        self.poll_timer.stop()
        self.scan_stopped.emit()
        if hasattr(self.controller, "cancel_registration"):
            self.controller.cancel_registration()
        self._reposition_container()

    def _get_container_rect(self):
        if self.is_scanning:
            w = min(240, max(160, self.width() - 24))
            h = 56
            x = (self.width() - w) // 2
            y = max(12, self.height() - h - 20)
            return QRect(x, y, w, h)
        if self.duplicate_warning_active:
            return self.fit_dialog_rect(340, 310, 440, 340, w_ratio=0.88, h_ratio=0.68, margin=14)
        return self.fit_dialog_rect(340, 244, 440, 268, w_ratio=0.88, h_ratio=0.55, margin=14)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_container()

    def _reposition_container(self):
        if not hasattr(self, 'container_widget'):
            return
        rect = self._get_container_rect()
        self.container_widget.setFixedSize(rect.width(), rect.height())
        self.container_widget.move(rect.x(), rect.y())
        inner_w = rect.width() - 32
        if hasattr(self, 'btn_action'):
            self.btn_action.setFixedWidth(inner_w)
        if hasattr(self, 'btn_cancel'):
            self.btn_cancel.setFixedWidth(inner_w)

    def _on_action_clicked(self):
        if not self.is_scanning:
            name = self.input_name.text().strip()
            nim = self.input_nim.text().strip()

            if not name:
                self._reject_field(self.input_name, "Name is required.")
                return
            if not nim:
                self._reject_field(self.input_nim, "NIM is required.")
                return
            if not nim.isdigit():
                self._reject_field(self.input_nim, "NIM must contain numbers only.")
                return

            try:
                self.controller.begin_registration(name, nim)
            except DuplicateNimError as e:
                self._reject_field(self.input_nim, str(e))
                return
            except ValueError as e:
                target = self.input_nim if "nim" in str(e).lower() else self.input_name
                self._reject_field(target, str(e))
                return

            self.is_scanning = True
            self.input_name.setEnabled(False)
            self.input_nim.setEnabled(False)
            # Collapse formulir input agar wajah tampak penuh pada video
            self.label_title.hide()
            self.label_name.hide()
            self.input_name.hide()
            self.label_nim.hide()
            self.input_nim.hide()
            self.btn_action.hide()
            self.label_status.hide()
            self._reposition_container()

            self.scan_started.emit()
            self.poll_timer.start()
        else:
            self._on_cancel_clicked()

    def _on_poll_progress(self):
        if not self.is_scanning or not hasattr(self.controller, "get_registration_progress"):
            return

        prog = self.controller.get_registration_progress()
        self.scan_progress_updated.emit(prog)

        sample_count = prog.get("sample_count", 0)
        if sample_count > self._last_sample_count:
            self._last_sample_count = sample_count
            SoundManager.get().play_orb()

        status_enum = prog.get("last_status", RegistrationStatus.INACTIVE)
        is_ready = prog.get("is_ready", False)

        msg = STATUS_MESSAGES.get(status_enum, str(status_enum))
        self.label_status.setText(msg)

        if is_ready:
            self.poll_timer.stop()
            self._process_finalize(force=False)

    def _process_finalize(self, force=False):
        self.label_status.setText("Saving registration...")
        self.label_status.setStyleSheet("color: #55FF55; background: transparent;")
        self.label_status.show()

        result: FinalizeResult = self.controller.finalize_registration(force=force)

        if result.success:
            SoundManager.get().play_levelup()
            self.label_status.setText("Registered! Closing...")
            self.label_status.setStyleSheet("color: #55FF55; background: transparent;")
            self.scan_stopped.emit()
            QTimer.singleShot(600, self._close_and_return)
        elif result.is_duplicate_warning:
            SoundManager.get().play_pop()
            self.scan_stopped.emit()
            self.is_scanning = False
            self.label_title.show()
            self.label_status.show()
            self._reposition_container()
            self.duplicate_warning_active = True
            self.last_dup_player_id = result.duplicate_player_id or "Unknown"
            self.last_dup_sim = result.similarity
            self.dup_label_desc.setText(
                f"Face matches ID '{self.last_dup_player_id}' (Similarity: {self.last_dup_sim:.2f}). Register anyway?"
            )
            self.dup_dialog_widget.show()
            self.btn_action.hide()
            self.btn_cancel.hide()
        else:
            self.scan_stopped.emit()
            self.is_scanning = False
            self.reset_form()
            self.label_status.setText(f"Error: {result.message}")
            self.label_status.setStyleSheet("color: #FF5555; background: transparent;")
            self.label_status.show()

    def _on_dup_confirm(self):
        self.dup_dialog_widget.hide()
        self.duplicate_warning_active = False
        self._process_finalize(force=True)

    def _on_dup_cancel(self):
        self.dup_dialog_widget.hide()
        self.duplicate_warning_active = False
        self._on_cancel_clicked()

    def _on_cancel_clicked(self):
        self.reset_form()
        self._close_and_return()

    def _close_and_return(self):
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape and not event.isAutoRepeat():
            if self.duplicate_warning_active:
                self._on_dup_cancel()
            else:
                self._on_cancel_clicked()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        if not self.is_scanning:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.fillRect(self.rect(), QColor(0, 0, 0, 180))

            rect = self._get_container_rect()
            painter.fillRect(rect, QColor(45, 45, 45, 230))
            painter.setPen(QPen(QColor(160, 160, 160), 3))
            painter.drawRect(rect)
            painter.setPen(QPen(QColor(30, 30, 30), 1))
            painter.drawRect(rect.adjusted(2, 2, -2, -2))
            painter.end()
