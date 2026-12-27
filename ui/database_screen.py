from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QLineEdit,
)
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtCore import Qt, Signal, QRect, QEvent, QTimer

from database.player_database import DuplicateNimError
from ui.components.minecraft_button import MinecraftButton
from ui.components.overlay_base import BaseOverlayScreen
from ui.mc_assets import MCAssets, get_mc_font
from utils.sound_manager import SoundManager


_INPUT_STYLE = """
    QLineEdit {
        background-color: #141414;
        color: #FFFFFF;
        border: 2px solid #707070;
        padding: 3px 6px;
    }
    QLineEdit:focus {
        border: 2px solid #FFFFFF;
    }
"""


class DatabaseScreen(BaseOverlayScreen):
    """Minecraft-themed Player Database screen with search and inline Name/NIM edit."""

    closed = Signal()

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.mc_assets = MCAssets.get()
        self._players = []
        self._filtered = []
        self._selected_id = None
        self._selected_name = ""
        self._confirm_delete_active = False
        self.init_ui()

    def init_ui(self):
        self.container_widget = QWidget(self)

        self.layout_main = QVBoxLayout(self.container_widget)
        self.layout_main.setAlignment(Qt.AlignCenter)
        self.layout_main.setContentsMargins(14, 12, 14, 12)
        self.layout_main.setSpacing(6)

        # 1. Title
        self.label_title = QLabel("Player Database", self.container_widget)
        self.label_title.setFont(get_mc_font(14, bold=True))
        self.label_title.setAlignment(Qt.AlignCenter)
        self.label_title.setStyleSheet("color: white; background: transparent;")
        self.layout_main.addWidget(self.label_title)

        # 2. Search bar
        self.input_search = QLineEdit(self.container_widget)
        self.input_search.setFont(get_mc_font(8))
        self.input_search.setPlaceholderText("Search name or NIM...")
        self.input_search.setStyleSheet(_INPUT_STYLE)
        self.layout_main.addWidget(self.input_search)

        # 3. Table
        self.table = QTableWidget(self.container_widget)
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["PLAYER ID", "NAME", "NIM"])
        self.table.horizontalHeader().setFont(get_mc_font(9, bold=True))
        self.table.setFont(get_mc_font(9))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1A1A1A;
                color: #FFFFFF;
                gridline-color: #333333;
                border: 2px solid #808080;
            }
            QHeaderView::section {
                background-color: #2D2D2D;
                color: #FFFF55;
                padding: 4px 6px;
                border: 1px solid #444444;
            }
            QTableWidget::item:selected {
                background-color: #3C3C3C;
                color: #55FF55;
            }
        """)
        self.layout_main.addWidget(self.table, 1)

        # Empty State
        self.label_empty = QLabel("No players registered yet.", self.container_widget)
        self.label_empty.setFont(get_mc_font(9))
        self.label_empty.setAlignment(Qt.AlignCenter)
        self.label_empty.setStyleSheet("color: #AAAAAA; background: transparent; padding: 18px;")
        self.label_empty.hide()
        self.layout_main.addWidget(self.label_empty)

        # 4. Compact Inline Edit Bar (Name + NIM + Save)
        edit_row = QHBoxLayout()
        edit_row.setSpacing(5)
        self.input_edit_name = QLineEdit(self.container_widget)
        self.input_edit_name.setFont(get_mc_font(8))
        self.input_edit_name.setMinimumWidth(52)
        self.input_edit_name.setPlaceholderText("Edit Name")
        self.input_edit_name.setStyleSheet(_INPUT_STYLE)

        self.input_edit_nim = QLineEdit(self.container_widget)
        self.input_edit_nim.setFont(get_mc_font(8))
        self.input_edit_nim.setMinimumWidth(52)
        self.input_edit_nim.setPlaceholderText("Edit NIM")
        self.input_edit_nim.setStyleSheet(_INPUT_STYLE)

        self.btn_save = MinecraftButton("Save", width=56, height=26, parent=self.container_widget)
        self.btn_delete = MinecraftButton("Remove", width=64, height=26, parent=self.container_widget)
        edit_row.addWidget(self.input_edit_name, 1)
        edit_row.addWidget(self.input_edit_nim, 1)
        edit_row.addWidget(self.btn_save)
        edit_row.addWidget(self.btn_delete)
        self.layout_main.addLayout(edit_row)

        # Inline Delete Confirmation Panel (merged from Remove Face)
        self.confirm_widget = QWidget(self.container_widget)
        c_layout = QVBoxLayout(self.confirm_widget)
        c_layout.setContentsMargins(10, 8, 10, 8)
        c_layout.setSpacing(6)

        self.confirm_desc = QLabel("", self.confirm_widget)
        self.confirm_desc.setFont(get_mc_font(8, bold=True))
        self.confirm_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.confirm_desc.setWordWrap(True)
        self.confirm_desc.setStyleSheet("color: #FF8888; background: transparent;")
        c_layout.addWidget(self.confirm_desc)

        c_btns = QHBoxLayout()
        c_btns.setSpacing(6)
        self.btn_confirm_delete = MinecraftButton("Confirm Delete", width=120, height=28, parent=self.confirm_widget)
        self.btn_cancel_delete = MinecraftButton("Cancel", width=120, height=28, parent=self.confirm_widget)
        c_btns.addWidget(self.btn_confirm_delete, 1)
        c_btns.addWidget(self.btn_cancel_delete, 1)
        c_layout.addLayout(c_btns)

        self.confirm_widget.setStyleSheet("""
            QWidget {
                background-color: #251515;
                border: 2px solid #FF5555;
            }
        """)
        self.confirm_widget.hide()
        self.layout_main.addWidget(self.confirm_widget)

        self.label_feedback = QLabel("", self.container_widget)
        self.label_feedback.setFont(get_mc_font(7))
        self.label_feedback.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_feedback.setStyleSheet("color: #DCDCDC; background: transparent;")
        self.label_feedback.hide()
        self.layout_main.addWidget(self.label_feedback)

        # 5. Separated Minecraft Close row
        self.layout_main.addSpacing(6)
        self.btn_back = MinecraftButton("Close", width=280, height=30, parent=self.container_widget)
        self.layout_main.addWidget(self.btn_back, 0, Qt.AlignmentFlag.AlignCenter)

        self.input_search.textChanged.connect(self._apply_filter)
        self.table.currentCellChanged.connect(self._on_row_selected)
        self.btn_save.clicked.connect(self._on_save_clicked)
        self.btn_delete.clicked.connect(self._on_delete_clicked)
        self.btn_confirm_delete.clicked.connect(self._on_confirm_delete)
        self.btn_cancel_delete.clicked.connect(self._hide_confirm_delete)
        self.input_edit_nim.returnPressed.connect(self._on_save_clicked)
        self.btn_back.clicked.connect(self._close_screen)

        self.table.installEventFilter(self)
        self.btn_back.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if watched == self.btn_back and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                self._close_screen()
                return True
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.input_search.clear()
        self.label_feedback.hide()
        self._hide_confirm_delete()
        self.refresh_data()
        self._reposition_container()
        QTimer.singleShot(0, self.table.setFocus)

    def refresh_data(self):
        self._players = self.controller.list_players() if hasattr(self.controller, "list_players") else []
        self._apply_filter()

    def _apply_filter(self):
        q = self.input_search.text().strip().lower()
        if q:
            self._filtered = [
                p for p in self._players
                if q in str(p.name).lower() or q in str(p.nim).lower() or q in str(p.player_id).lower()
            ]
        else:
            self._filtered = list(self._players)

        self.table.setRowCount(0)
        if not self._filtered:
            self.table.hide()
            self.label_empty.show()
            self._selected_id = None
            self._selected_name = ""
            self.input_edit_name.clear()
            self.input_edit_nim.clear()
            self.btn_save.setEnabled(False)
            self.btn_delete.setEnabled(False)
            self._hide_confirm_delete()
            return

        self.label_empty.hide()
        self.table.show()
        self.btn_save.setEnabled(True)
        self.btn_delete.setEnabled(True)
        self.table.setRowCount(len(self._filtered))

        for row, player in enumerate(self._filtered):
            item_id = QTableWidgetItem(str(player.player_id))
            item_name = QTableWidgetItem(str(player.name))
            item_nim = QTableWidgetItem(str(player.nim))
            item_id.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_name.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            item_nim.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 0, item_id)
            self.table.setItem(row, 1, item_name)
            self.table.setItem(row, 2, item_nim)

        self.table.selectRow(0)
        self._on_row_selected(0, 0, -1, -1)

    def _on_row_selected(self, row, _col, _pr, _pc):
        if row < 0 or row >= len(self._filtered):
            self._selected_id = None
            self._selected_name = ""
            return
        p = self._filtered[row]
        self._selected_id = p.player_id
        self._selected_name = p.name
        self.input_edit_name.setText(p.name)
        self.input_edit_nim.setText(p.nim)
        self._hide_confirm_delete()

    def _on_delete_clicked(self):
        if not self._selected_id:
            return
        self._confirm_delete_active = True
        self.confirm_desc.setText(f"Remove {self._selected_name} ({self._selected_id})?")
        self.confirm_widget.show()

    def _on_confirm_delete(self):
        if self._selected_id and hasattr(self.controller, "delete_player"):
            removed_id = self._selected_id
            self.controller.delete_player(removed_id)
            self.label_feedback.setText(f"Removed {removed_id}")
            self.label_feedback.setStyleSheet("color: #FFFF55; background: transparent;")
            self.label_feedback.show()
        self._hide_confirm_delete()
        self.refresh_data()

    def _hide_confirm_delete(self):
        self._confirm_delete_active = False
        if hasattr(self, "confirm_widget"):
            self.confirm_widget.hide()

    def _reject_field(self, field: QLineEdit, message: str):
        try:
            SoundManager.get().play_deny()
        except Exception:
            pass
        self.label_feedback.setText(message)
        self.label_feedback.setStyleSheet("color: #FF5555; background: transparent;")
        self.label_feedback.show()
        error_style = """
            QLineEdit {
                background-color: #2A0E0E;
                color: #FFFFFF;
                border: 2px solid #FF5555;
                padding: 3px 6px;
            }
        """
        field.setStyleSheet(error_style)
        field.setFocus()
        field.selectAll()
        QTimer.singleShot(1100, lambda f=field: f.setStyleSheet(_INPUT_STYLE))

    def _on_save_clicked(self):
        if not self._selected_id or not hasattr(self.controller, "update_player"):
            return
        name = self.input_edit_name.text().strip()
        nim = self.input_edit_nim.text().strip()
        if not name:
            self._reject_field(self.input_edit_name, "Name cannot be empty.")
            return
        if not nim:
            self._reject_field(self.input_edit_nim, "NIM cannot be empty.")
            return
        if not nim.isdigit():
            self._reject_field(self.input_edit_nim, "NIM must contain numbers only.")
            return
        try:
            self.controller.update_player(self._selected_id, name, nim)
            self.label_feedback.setText(f"Updated {self._selected_id}")
            self.label_feedback.setStyleSheet("color: #55FF55; background: transparent;")
            self.label_feedback.show()
            self.refresh_data()
        except DuplicateNimError as e:
            self._reject_field(self.input_edit_nim, str(e))
        except ValueError as e:
            target = self.input_edit_nim if "nim" in str(e).lower() else self.input_edit_name
            self._reject_field(target, str(e))

    def _get_container_rect(self):
        return self.fit_standard_dialog()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_container()

    def _reposition_container(self):
        if not hasattr(self, "container_widget"):
            return
        rect = self._get_container_rect()
        self.container_widget.setFixedSize(rect.width(), rect.height())
        self.container_widget.move(rect.x(), rect.y())
        if hasattr(self, "btn_back"):
            self.btn_back.setFixedWidth(rect.width() - 32)

    def _close_screen(self):
        self._hide_confirm_delete()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and not event.isAutoRepeat():
            if self._confirm_delete_active:
                self._hide_confirm_delete()
            else:
                self._close_screen()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        self.draw_dialog_background(painter, self._get_container_rect(), scrim_alpha=180)
        painter.end()
