from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QLineEdit,
)
from PySide6.QtGui import QPainter
from PySide6.QtCore import Qt, Signal, QRect, QTimer

from ui.components.minecraft_button import MinecraftButton
from ui.components.overlay_base import BaseOverlayScreen
from ui.mc_assets import MCAssets, get_mc_font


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


class RemoveScreen(BaseOverlayScreen):
    """Consistent Minecraft-themed Remove Player screen matching Database & Dashboard UI."""

    closed = Signal()

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.mc_assets = MCAssets.get()
        self._players = []
        self._filtered = []
        self.selected_player_id = None
        self.selected_player_name = ""
        self.confirm_dialog_active = False

        self.init_ui()

    def init_ui(self):
        self.container_widget = QWidget(self)

        self.layout_main = QVBoxLayout(self.container_widget)
        self.layout_main.setContentsMargins(14, 12, 14, 12)
        self.layout_main.setSpacing(6)

        # 1. Title
        self.label_title = QLabel("Remove Player", self.container_widget)
        self.label_title.setFont(get_mc_font(14, bold=True))
        self.label_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        self.layout_main.addWidget(self.label_title)

        # 2. Search bar (consistent with Database & Dashboard)
        self.input_search = QLineEdit(self.container_widget)
        self.input_search.setFont(get_mc_font(8))
        self.input_search.setPlaceholderText("Search name or NIM...")
        self.input_search.setStyleSheet(_INPUT_STYLE)
        self.layout_main.addWidget(self.input_search)

        # 3. Consistent 3-column Table
        self.table = QTableWidget(self.container_widget)
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["PLAYER ID", "NAME", "NIM"])
        self.table.horizontalHeader().setFont(get_mc_font(9, bold=True))
        self.table.setFont(get_mc_font(9))
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(29)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1A1A1A;
                alternate-background-color: #212121;
                color: #F0F0F0;
                gridline-color: #323232;
                border: 2px solid #787878;
            }
            QHeaderView::section {
                background-color: #2B2B2B;
                color: #FFFFFF;
                padding: 5px 6px;
                border: 1px solid #444444;
            }
            QTableWidget::item {
                padding: 3px 6px;
            }
            QTableWidget::item:selected {
                background-color: #552222;
                color: #FF7777;
            }
        """)
        self.layout_main.addWidget(self.table, 1)

        # Compatibility alias for existing callers/tests referencing list_widget
        self.list_widget = self.table

        # Empty State
        self.label_empty = QLabel("No registered players found.", self.container_widget)
        self.label_empty.setFont(get_mc_font(9))
        self.label_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_empty.setStyleSheet("color: #AAAAAA; background: transparent; padding: 18px;")
        self.label_empty.hide()
        self.layout_main.addWidget(self.label_empty)

        # 4. Inline Confirmation Box (hidden until Remove clicked)
        self.confirm_widget = QWidget(self.container_widget)
        self.confirm_layout = QVBoxLayout(self.confirm_widget)
        self.confirm_layout.setContentsMargins(10, 8, 10, 8)
        self.confirm_layout.setSpacing(6)

        self.confirm_title = QLabel("CONFIRM DELETION", self.confirm_widget)
        self.confirm_title.setFont(get_mc_font(9, bold=True))
        self.confirm_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.confirm_title.setStyleSheet("color: #FF5555; background: transparent;")
        self.confirm_layout.addWidget(self.confirm_title)

        self.confirm_desc = QLabel("", self.confirm_widget)
        self.confirm_desc.setFont(get_mc_font(8))
        self.confirm_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.confirm_desc.setWordWrap(True)
        self.confirm_desc.setStyleSheet("color: #FFFFFF; background: transparent;")
        self.confirm_layout.addWidget(self.confirm_desc)

        self.confirm_btn_layout = QHBoxLayout()
        self.confirm_btn_layout.setSpacing(6)
        self.btn_confirm_delete = MinecraftButton("Confirm Delete", width=120, height=30, parent=self.confirm_widget)
        self.btn_cancel_delete = MinecraftButton("Cancel", width=120, height=30, parent=self.confirm_widget)
        self.confirm_btn_layout.addWidget(self.btn_confirm_delete, 1)
        self.confirm_btn_layout.addWidget(self.btn_cancel_delete, 1)
        self.confirm_layout.addLayout(self.confirm_btn_layout)

        self.confirm_widget.setStyleSheet("""
            QWidget {
                background-color: #251515;
                border: 2px solid #FF5555;
            }
        """)
        self.confirm_widget.hide()
        self.layout_main.addWidget(self.confirm_widget)

        # 5. Action Row + Separated Minecraft Bottom Close Row
        self.btn_remove = MinecraftButton("Remove Selected", width=260, height=30, parent=self.container_widget)
        self.btn_remove.setEnabled(False)
        self.layout_main.addWidget(self.btn_remove, 0, Qt.AlignmentFlag.AlignCenter)

        self.layout_main.addSpacing(6)
        self.btn_back = MinecraftButton("Close", width=260, height=30, parent=self.container_widget)
        self.layout_main.addWidget(self.btn_back, 0, Qt.AlignmentFlag.AlignCenter)

        # Signals
        self.input_search.textChanged.connect(self._apply_filter)
        self.table.currentCellChanged.connect(self._on_row_selected)
        self.btn_remove.clicked.connect(self._on_remove_clicked)
        self.btn_back.clicked.connect(self._close_screen)
        self.btn_confirm_delete.clicked.connect(self._on_confirm_delete)
        self.btn_cancel_delete.clicked.connect(self._on_cancel_delete)

    def showEvent(self, event):
        super().showEvent(event)
        self.input_search.clear()
        self._hide_confirm_dialog()
        self.refresh_list()
        self._reposition_container()
        QTimer.singleShot(0, self.table.setFocus)

    def refresh_list(self):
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
            self.selected_player_id = None
            self.selected_player_name = ""
            self.btn_remove.setEnabled(False)
            return

        self.label_empty.hide()
        self.table.show()
        self.table.setRowCount(len(self._filtered))

        for row, p in enumerate(self._filtered):
            item_id = QTableWidgetItem(str(p.player_id))
            item_name = QTableWidgetItem(str(p.name))
            item_nim = QTableWidgetItem(str(p.nim))
            item_id.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_name.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            item_nim.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 0, item_id)
            self.table.setItem(row, 1, item_name)
            self.table.setItem(row, 2, item_nim)

        self.table.selectRow(0)
        self._on_row_selected(0, 0, -1, -1)

    def _on_row_selected(self, row, _col, _pr, _pc):
        if 0 <= row < len(self._filtered):
            p = self._filtered[row]
            self.selected_player_id = p.player_id
            self.selected_player_name = p.name
            self.btn_remove.setEnabled(True)
        else:
            self.selected_player_id = None
            self.selected_player_name = ""
            self.btn_remove.setEnabled(False)

    def _on_remove_clicked(self):
        if not self.selected_player_id:
            return
        self.confirm_dialog_active = True
        self.confirm_desc.setText(f"Delete {self.selected_player_name} ({self.selected_player_id})?")
        self.confirm_widget.show()

    def _on_confirm_delete(self):
        if self.selected_player_id and hasattr(self.controller, "delete_player"):
            self.controller.delete_player(self.selected_player_id)
        self._hide_confirm_dialog()
        self.refresh_list()

    def _on_cancel_delete(self):
        self._hide_confirm_dialog()

    def _hide_confirm_dialog(self):
        self.confirm_dialog_active = False
        self.confirm_widget.hide()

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
        inner_w = max(160, rect.width() - 32)
        self.btn_remove.setFixedWidth(inner_w)
        self.btn_back.setFixedWidth(inner_w)
        cw = max(70, (inner_w - 28) // 2)
        self.btn_confirm_delete.setFixedWidth(cw)
        self.btn_cancel_delete.setFixedWidth(cw)

    def _close_screen(self):
        self._hide_confirm_dialog()
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and not event.isAutoRepeat():
            if self.confirm_dialog_active:
                self._hide_confirm_dialog()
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
