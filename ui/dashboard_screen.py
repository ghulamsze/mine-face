import calendar
from datetime import date
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QFrame, QPushButton,
    QComboBox, QLineEdit,
)
from PySide6.QtGui import QPainter, QColor, QPen, QBrush
from PySide6.QtCore import Qt, Signal, QRect, QTimer

from ui.components.minecraft_button import MinecraftButton
from ui.components.overlay_base import BaseOverlayScreen
from ui.mc_assets import MCAssets, get_mc_font
from utils.sound_manager import SoundManager


_DAYS_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS_SHORT = (
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
_MONTHS_FULL = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

_STATUS_OPTIONS = (
    ("PRESENT", "Present"),
    ("LATE", "Late"),
    ("EXCUSED", "Excused"),
    ("SICK", "Sick"),
    ("ABSENT", "Absent"),
)
_STATUS_LABEL_MAP = dict(_STATUS_OPTIONS)

_STATUS_COLORS = {
    "PRESENT": QColor("#55FF55"),
    "LATE": QColor("#FFAA00"),
    "EXCUSED": QColor("#55FFFF"),
    "SICK": QColor("#FFCC66"),
    "ABSENT": QColor("#FF5555"),
}

_PERIOD_TABS = (
    ("today", "Today"),
    ("3d", "3 Days"),
    ("1w", "1 Week"),
    ("1m", "1 Month"),
    ("1s", "1 Sem"),
    ("all", "All"),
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

_INPUT_STYLE = """
    QLineEdit {
        background-color: #161616;
        color: #FFFFFF;
        border: 2px solid #606060;
        padding: 3px 7px;
        min-height: 20px;
    }
    QLineEdit:focus {
        border: 2px solid #C8C8C8;
    }
"""


def format_date_en(d: date) -> str:
    return f"{_DAYS_EN[d.weekday()]}, {d.day:02d} {_MONTHS_SHORT[d.month]} {d.year}"


class _UserIconButton(QPushButton):
    """Icon-only user button to toggle between Daily Attendance and Attendance Summary."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self.mc_assets = MCAssets.get()
        self.active = False
        self.clicked.connect(lambda: SoundManager.get().play_click())

    def set_active(self, active: bool):
        self.active = bool(active)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        rect = self.rect()
        hovered = self.underMouse()
        pressed = self.isDown()
        self.mc_assets.draw_button_bg(painter, rect, is_hover=hovered or self.active, is_pressed=pressed)

        if self.active:
            painter.setPen(QPen(QColor("#FFFF55"), 2))
            painter.drawRect(rect.adjusted(1, 1, -2, -2))

        pm = self.mc_assets.textures.get("icon_player") or self.mc_assets.textures.get("icon_alex")
        if pm and not pm.isNull():
            painter.drawPixmap(QRect(5, 5, 20, 20), pm)
        else:
            painter.fillRect(11, 6, 8, 8, QColor("#FFFFFF"))
            painter.fillRect(8, 16, 14, 7, QColor("#FFFFFF"))
        painter.end()


class _MinecraftCalendarWidget(QFrame):
    """Full calendar picker with Month + Year selectors and clickable day grid."""

    date_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._selected = date.today()
        self._view_year = self._selected.year
        self._view_month = self._selected.month
        self._recorded_dates = set()
        self._syncing = False

        self.setStyleSheet("""
            QFrame {
                background-color: #181818;
                border: 2px solid #808080;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        nav = QHBoxLayout()
        nav.setSpacing(4)
        self.btn_prev_m = MinecraftButton("<", width=26, height=26, parent=self)

        self.combo_month = QComboBox(self)
        self.combo_month.setFont(get_mc_font(8, bold=True))
        self.combo_month.setStyleSheet(_COMBO_STYLE)
        for m in range(1, 13):
            self.combo_month.addItem(_MONTHS_FULL[m], m)

        self.combo_year = QComboBox(self)
        self.combo_year.setFont(get_mc_font(8, bold=True))
        self.combo_year.setStyleSheet(_COMBO_STYLE)
        cur_year = date.today().year
        for y in range(cur_year - 4, cur_year + 1):
            self.combo_year.addItem(str(y), y)

        self.btn_next_m = MinecraftButton(">", width=26, height=26, parent=self)
        self.btn_today = MinecraftButton("Today", width=56, height=26, parent=self)

        nav.addWidget(self.btn_prev_m)
        nav.addWidget(self.combo_month, 1)
        nav.addWidget(self.combo_year)
        nav.addWidget(self.btn_next_m)
        nav.addWidget(self.btn_today)
        layout.addLayout(nav)

        self.grid = QGridLayout()
        self.grid.setSpacing(2)
        hdr_font = get_mc_font(8, bold=True)
        for col, htxt in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            lbl = QLabel(htxt, self)
            lbl.setFont(hdr_font)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet("color: #AAAAAA; background: transparent; border: none;")
            self.grid.addWidget(lbl, 0, col)

        self._day_buttons = []
        btn_font = get_mc_font(8, bold=True)
        for r in range(6):
            row_btns = []
            for c in range(7):
                btn = QPushButton("", self)
                btn.setFont(btn_font)
                btn.setFixedHeight(30)
                btn.clicked.connect(lambda _chk=False, b=btn: self._on_day_clicked(b))
                self.grid.addWidget(btn, r + 1, c)
                row_btns.append(btn)
            self._day_buttons.append(row_btns)
        layout.addLayout(self.grid)

        self.btn_prev_m.clicked.connect(lambda: self._shift_month(-1))
        self.btn_next_m.clicked.connect(lambda: self._shift_month(1))
        self.btn_today.clicked.connect(self._pick_today)
        self.combo_month.currentIndexChanged.connect(self._on_month_year_changed)
        self.combo_year.currentIndexChanged.connect(self._on_month_year_changed)

    def open_for(self, selected: date, recorded_dates: set):
        self._selected = selected
        self._view_year = selected.year
        self._view_month = selected.month
        self._recorded_dates = set(recorded_dates)
        self._rebuild()

    def _on_month_year_changed(self):
        if self._syncing:
            return
        m = self.combo_month.currentData()
        y = self.combo_year.currentData()
        if m is None or y is None:
            return
        today = date.today()
        if (y, m) > (today.year, today.month):
            y, m = today.year, today.month
        self._view_year, self._view_month = int(y), int(m)
        self._rebuild()

    def _shift_month(self, delta: int):
        m = self._view_month + delta
        y = self._view_year
        if m < 1:
            m = 12
            y -= 1
        elif m > 12:
            m = 1
            y += 1
        today = date.today()
        if y < today.year - 4 or (y, m) > (today.year, today.month):
            return
        self._view_year, self._view_month = y, m
        self._rebuild()

    def _pick_today(self):
        today = date.today()
        self._selected = today
        self.date_selected.emit(today)

    def _on_day_clicked(self, btn: QPushButton):
        d = btn.property("mc_date")
        if isinstance(d, date):
            SoundManager.get().play_click()
            self._selected = d
            self.date_selected.emit(d)

    def _rebuild(self):
        today = date.today()
        self._syncing = True
        self.combo_month.setCurrentIndex(max(0, self._view_month - 1))
        y_idx = self.combo_year.findData(self._view_year)
        if y_idx >= 0:
            self.combo_year.setCurrentIndex(y_idx)
        self._syncing = False

        self.btn_next_m.setEnabled((self._view_year, self._view_month) < (today.year, today.month))
        self.btn_prev_m.setEnabled((self._view_year, self._view_month) > (today.year - 4, 1))

        first_wd, num_days = calendar.monthrange(self._view_year, self._view_month)
        day_num = 1
        for r in range(6):
            for c in range(7):
                btn = self._day_buttons[r][c]
                cell_idx = r * 7 + c
                if cell_idx < first_wd or day_num > num_days:
                    btn.setText("")
                    btn.setEnabled(False)
                    btn.setProperty("mc_date", None)
                    btn.setStyleSheet("QPushButton { background: transparent; border: none; }")
                    continue

                d = date(self._view_year, self._view_month, day_num)
                iso = d.isoformat()
                is_future = d > today
                is_selected = d == self._selected
                is_today = d == today
                has_rec = iso in self._recorded_dates

                btn.setText(f"{day_num}·" if has_rec else str(day_num))
                btn.setProperty("mc_date", d)
                btn.setEnabled(not is_future)

                if is_selected:
                    bg, fg, bd = "#295C29", "#55FF55", "#55FF55"
                elif is_today:
                    bg, fg, bd = "#3A3518", "#FFFF55", "#FFFF55"
                elif is_future:
                    bg, fg, bd = "#151515", "#505050", "#262626"
                elif has_rec:
                    bg, fg, bd = "#233223", "#A8FFA8", "#4D7A4D"
                else:
                    bg, fg, bd = "#262626", "#E0E0E0", "#3D3D3D"

                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {bg};
                        color: {fg};
                        border: 1px solid {bd};
                    }}
                    QPushButton:hover:enabled {{
                        background-color: #444444;
                        border: 1px solid #FFFF55;
                    }}
                """)
                day_num += 1


class DashboardScreen(BaseOverlayScreen):
    """Attendance dashboard: full calendar, course filter, notes, search, drill-down & matrix CSV."""

    closed = Signal()

    def __init__(self, controller, parent=None):
        super().__init__(parent=parent, scrim_alpha=180)
        self.controller = controller
        self.selected_date = date.today()
        self._sessions = []
        self._selected_session_id = "umum"
        self._all_rows = []
        self._rows = []
        self._mode = "daily"  # "daily" | "history" | "detail"
        self._period_key = "today"
        self._history_course_id = None
        self._detail_player = None  # (player_id, name)
        self._syncing_controls = False
        self._calendar_open = False

        self.init_ui()

        self._live_timer = QTimer(self)
        self._live_timer.setInterval(1000)
        self._live_timer.timeout.connect(self._on_live_tick)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

    def init_ui(self):
        self.container_widget = QWidget(self)
        layout = QVBoxLayout(self.container_widget)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        # 1. Header: Back (detail only) | Title | User Icon Button
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        self.btn_detail_back = MinecraftButton("<", width=28, height=28, parent=self.container_widget)
        self.btn_detail_back.hide()
        self._hdr_spacer = QWidget(self.container_widget)
        self._hdr_spacer.setFixedSize(28, 28)

        self.label_title = QLabel("DAILY ATTENDANCE", self.container_widget)
        self.label_title.setFont(get_mc_font(12, bold=True))
        self.label_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        self.btn_user_mode = _UserIconButton(self.container_widget)

        hdr_row.addWidget(self.btn_detail_back)
        hdr_row.addWidget(self._hdr_spacer)
        hdr_row.addWidget(self.label_title, 1)
        hdr_row.addWidget(self.btn_user_mode)
        layout.addLayout(hdr_row)

        # 2A. Daily Filters: Date Button (opens separate Calendar Dialog) + Course Dropdown
        self.daily_filter_widget = QWidget(self.container_widget)
        df_layout = QVBoxLayout(self.daily_filter_widget)
        df_layout.setContentsMargins(0, 0, 0, 0)
        df_layout.setSpacing(4)

        self.btn_date = MinecraftButton(format_date_en(self.selected_date), width=320, height=26, parent=self.daily_filter_widget)
        self.btn_date.set_fluid_width(26)
        df_layout.addWidget(self.btn_date)

        self.combo_daily_course = QComboBox(self.daily_filter_widget)
        self.combo_daily_course.setFont(get_mc_font(8, bold=True))
        self.combo_daily_course.setStyleSheet(_COMBO_STYLE)
        df_layout.addWidget(self.combo_daily_course)

        self.lbl_course_meta = QLabel("", self.daily_filter_widget)
        self.lbl_course_meta.setFont(get_mc_font(7))
        self.lbl_course_meta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_course_meta.setStyleSheet("color: #BFBFBF; background: transparent;")
        df_layout.addWidget(self.lbl_course_meta)
        layout.addWidget(self.daily_filter_widget)

        # Standalone Calendar Dialog (replaces Daily Attendance dialog while open; Back / outside click returns)
        self.calendar_dialog = QWidget(self)
        cal_layout = QVBoxLayout(self.calendar_dialog)
        cal_layout.setContentsMargins(14, 12, 14, 12)
        cal_layout.setSpacing(8)

        self.lbl_calendar_title = QLabel("SELECT DATE", self.calendar_dialog)
        self.lbl_calendar_title.setFont(get_mc_font(12, bold=True))
        self.lbl_calendar_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_calendar_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        cal_layout.addWidget(self.lbl_calendar_title)

        self.calendar_widget = _MinecraftCalendarWidget(self.calendar_dialog)
        cal_layout.addWidget(self.calendar_widget, 1)

        self.btn_calendar_back = MinecraftButton("Back", width=220, height=30, parent=self.calendar_dialog)
        self.btn_calendar_back.set_fluid_width(30)
        cal_layout.addWidget(self.btn_calendar_back)
        self.calendar_dialog.hide()

        # 2B. History Filters: Period Tabs + Per-Course Dropdown
        self.history_filter_widget = QWidget(self.container_widget)
        hf_layout = QVBoxLayout(self.history_filter_widget)
        hf_layout.setContentsMargins(0, 0, 0, 0)
        hf_layout.setSpacing(5)

        period_row = QHBoxLayout()
        period_row.setSpacing(4)
        self._period_buttons = {}
        p_font = get_mc_font(8, bold=True)
        for pkey, plabel in _PERIOD_TABS:
            btn = QPushButton(plabel, self.history_filter_widget)
            btn.setFont(p_font)
            btn.setFixedHeight(26)
            btn.clicked.connect(lambda _chk=False, k=pkey: self._select_period(k))
            period_row.addWidget(btn, 1)
            self._period_buttons[pkey] = btn
        hf_layout.addLayout(period_row)

        self.combo_history_course = QComboBox(self.history_filter_widget)
        self.combo_history_course.setFont(get_mc_font(9, bold=True))
        self.combo_history_course.setStyleSheet(_COMBO_STYLE)
        hf_layout.addWidget(self.combo_history_course)

        self.history_filter_widget.hide()
        layout.addWidget(self.history_filter_widget)

        # 2C. Search + Filter Status Bar (compact single row)
        self.search_row_widget = QWidget(self.container_widget)
        sr_layout = QHBoxLayout(self.search_row_widget)
        sr_layout.setContentsMargins(0, 0, 0, 0)
        sr_layout.setSpacing(6)

        self.input_search = QLineEdit(self.search_row_widget)
        self.input_search.setFont(get_mc_font(8))
        self.input_search.setPlaceholderText("Search name or NIM...")
        self.input_search.setStyleSheet(_INPUT_STYLE)

        self.combo_filter_status = QComboBox(self.search_row_widget)
        self.combo_filter_status.setFont(get_mc_font(8, bold=True))
        self.combo_filter_status.setStyleSheet(_COMBO_STYLE)
        self.combo_filter_status.addItem("All Status", None)
        for code, lbl in _STATUS_OPTIONS:
            self.combo_filter_status.addItem(lbl, code)

        sr_layout.addWidget(self.input_search, 1)
        sr_layout.addWidget(self.combo_filter_status)
        layout.addWidget(self.search_row_widget)

        # 3. Status Control Bar ABOVE Table (Select Option + Toggle + All Present + Auto + Note)
        self.status_bar_widget = QWidget(self.container_widget)
        sb_outer = QVBoxLayout(self.status_bar_widget)
        sb_outer.setContentsMargins(0, 0, 0, 0)
        sb_outer.setSpacing(4)

        sb_row = QHBoxLayout()
        sb_row.setSpacing(5)
        self.lbl_status_ctl = QLabel("Status:", self.status_bar_widget)
        self.lbl_status_ctl.setFont(get_mc_font(8, bold=True))
        self.lbl_status_ctl.setStyleSheet("color: #DCDCDC; background: transparent;")

        self.combo_status = QComboBox(self.status_bar_widget)
        self.combo_status.setFont(get_mc_font(8, bold=True))
        self.combo_status.setMinimumWidth(70)
        self.combo_status.setStyleSheet(_COMBO_STYLE)
        for code, label in _STATUS_OPTIONS:
            self.combo_status.addItem(label, code)

        self.btn_toggle_status = MinecraftButton("Toggle", width=62, height=24, parent=self.status_bar_widget)
        sb_row.addWidget(self.lbl_status_ctl)
        sb_row.addWidget(self.combo_status, 1)
        sb_row.addWidget(self.btn_toggle_status)
        sb_outer.addLayout(sb_row)

        bulk_row = QHBoxLayout()
        bulk_row.setSpacing(5)
        self.btn_all_present = MinecraftButton("All Present", width=110, height=24, parent=self.status_bar_widget)
        self.btn_auto_present = MinecraftButton("Auto: OFF", width=110, height=24, parent=self.status_bar_widget)
        self.btn_all_present.set_fluid_width(24)
        self.btn_auto_present.set_fluid_width(24)
        bulk_row.addWidget(self.btn_all_present, 1)
        bulk_row.addWidget(self.btn_auto_present, 1)
        sb_outer.addLayout(bulk_row)

        note_row = QHBoxLayout()
        note_row.setSpacing(5)
        self.input_note = QLineEdit(self.status_bar_widget)
        self.input_note.setFont(get_mc_font(8))
        self.input_note.setPlaceholderText("Note for selected student...")
        self.input_note.setStyleSheet(_INPUT_STYLE)
        self.btn_save_note = MinecraftButton("Note", width=58, height=24, parent=self.status_bar_widget)
        note_row.addWidget(self.input_note, 1)
        note_row.addWidget(self.btn_save_note)
        sb_outer.addLayout(note_row)

        layout.addWidget(self.status_bar_widget)

        # 4. Main Readable Table
        self.table = QTableWidget(self.container_widget)
        self.table.setMinimumHeight(130)
        self.table.horizontalHeader().setFont(get_mc_font(9, bold=True))
        self.table.setFont(get_mc_font(9))
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(29)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setShowGrid(True)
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
                background-color: #3A3A3A;
                color: #FFFFFF;
            }
        """)
        layout.addWidget(self.table, 1)

        # Empty State
        self.label_empty = QLabel("No records found.", self.container_widget)
        self.label_empty.setFont(get_mc_font(9))
        self.label_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_empty.setStyleSheet("color: #AAAAAA; background: transparent; padding: 18px;")
        self.label_empty.hide()
        layout.addWidget(self.label_empty)

        # 5. Plain Unabbreviated Monochrome Summary BELOW Table
        self.summary_frame = QFrame(self.container_widget)
        self.summary_frame.setStyleSheet("""
            QFrame {
                background-color: #1B1B1B;
                border: 1px solid #4F4F4F;
            }
        """)
        sf_layout = QVBoxLayout(self.summary_frame)
        sf_layout.setContentsMargins(10, 6, 10, 6)
        self.lbl_summary = QLabel("", self.summary_frame)
        self.lbl_summary.setFont(get_mc_font(8))
        self.lbl_summary.setWordWrap(True)
        self.lbl_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_summary.setStyleSheet("color: #DCDCDC; background: transparent; border: none;")
        sf_layout.addWidget(self.lbl_summary)
        layout.addWidget(self.summary_frame)

        # Transient Export Toast
        self.label_toast = QLabel("", self.container_widget)
        self.label_toast.setFont(get_mc_font(8))
        self.label_toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_toast.setStyleSheet("color: #DCDCDC; background: transparent;")
        self.label_toast.hide()
        layout.addWidget(self.label_toast)

        # 6. Action Row + Separate Minecraft Close Row
        self.action_row_widget = QWidget(self.container_widget)
        btn_row = QHBoxLayout(self.action_row_widget)
        btn_row.setContentsMargins(0, 0, 0, 0)
        btn_row.setSpacing(6)
        self.btn_matrix_csv = MinecraftButton("Matrix CSV", width=110, height=30, parent=self.action_row_widget)
        self.btn_matrix_csv.hide()
        self.btn_export = MinecraftButton("Export CSV", width=110, height=30, parent=self.action_row_widget)
        self.btn_csv_folder = MinecraftButton("Folder", width=80, height=30, parent=self.action_row_widget)
        btn_row.addWidget(self.btn_matrix_csv, 1)
        btn_row.addWidget(self.btn_export, 1)
        btn_row.addWidget(self.btn_csv_folder, 1)
        layout.addWidget(self.action_row_widget)

        layout.addSpacing(6)
        self.btn_close = MinecraftButton("Close", width=260, height=30, parent=self.container_widget)
        layout.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignCenter)

        # Signals
        self.btn_user_mode.clicked.connect(self._toggle_user_mode)
        self.btn_detail_back.clicked.connect(self._exit_detail_mode)
        self.btn_date.clicked.connect(self._open_calendar)
        self.calendar_widget.date_selected.connect(self._on_calendar_picked)
        self.btn_calendar_back.clicked.connect(lambda _chk=False: self._close_calendar(restore_daily=True))
        self.combo_daily_course.currentIndexChanged.connect(self._on_daily_course_changed)
        self.combo_history_course.currentIndexChanged.connect(self._on_history_course_changed)
        self.input_search.textChanged.connect(lambda: self.refresh_data())
        self.combo_filter_status.currentIndexChanged.connect(lambda: self.refresh_data())
        self.combo_status.currentIndexChanged.connect(self._on_status_combo_changed)
        self.btn_toggle_status.clicked.connect(self._on_toggle_status_clicked)
        self.btn_all_present.clicked.connect(self._on_mark_all_present)
        self.btn_auto_present.clicked.connect(self._on_toggle_auto_present)
        self.btn_save_note.clicked.connect(self._on_save_note)
        self.input_note.returnPressed.connect(self._on_save_note)
        self.table.currentCellChanged.connect(self._on_row_selected)
        self.table.cellDoubleClicked.connect(self._on_cell_double_clicked)
        self.btn_matrix_csv.clicked.connect(self._export_matrix_csv)
        self.btn_export.clicked.connect(self._export_csv)
        self.btn_csv_folder.clicked.connect(self._open_csv_folder)
        self.btn_close.clicked.connect(self._close_screen)

    # ========================================================
    # MODE & FILTERS
    # ========================================================

    def _toggle_user_mode(self):
        self._close_calendar(restore_daily=False)
        self._detail_player = None
        self._mode = "history" if self._mode == "daily" else "daily"
        self.btn_user_mode.set_active(self._mode != "daily")
        self._apply_mode_visibility()
        self.refresh_data()

    def _exit_detail_mode(self):
        self._detail_player = None
        self._mode = "history"
        self._apply_mode_visibility()
        self.refresh_data()

    def _apply_mode_visibility(self):
        is_daily = self._mode == "daily"
        is_history = self._mode == "history"
        is_detail = self._mode == "detail"

        if is_daily:
            self.label_title.setText("DAILY ATTENDANCE")
        elif is_history:
            self.label_title.setText("ATTENDANCE SUMMARY")
        else:
            pname = self._detail_player[1] if self._detail_player else "Student"
            self.label_title.setText(f"{pname.upper()} HISTORY")

        self.btn_detail_back.setVisible(is_detail)
        self._hdr_spacer.setVisible(not is_detail)
        self.daily_filter_widget.setVisible(is_daily)
        self.status_bar_widget.setVisible(is_daily)
        self.history_filter_widget.setVisible(is_history)
        self.search_row_widget.setVisible(not is_detail)
        self.combo_filter_status.setVisible(is_daily)
        self.btn_matrix_csv.setVisible(is_history)
        self.btn_export.setVisible(not is_detail)
        self.btn_csv_folder.setVisible(not is_detail)
        self.action_row_widget.setVisible(not is_detail)
        self._reposition_container()

    def _open_calendar(self):
        """Hides the Daily Attendance dialog and opens the standalone Calendar dialog."""
        recorded = self.controller.get_recorded_dates() if hasattr(self.controller, "get_recorded_dates") else set()
        self.calendar_widget.open_for(self.selected_date, recorded)
        self._calendar_open = True
        self.container_widget.hide()
        self.calendar_dialog.show()
        self._reposition_container()
        self.calendar_dialog.raise_()
        self.setFocus()
        self.update()

    def _close_calendar(self, restore_daily: bool = True):
        if not self._calendar_open and not self.calendar_dialog.isVisible():
            return
        self._calendar_open = False
        self.calendar_dialog.hide()
        if restore_daily:
            self.container_widget.show()
            self._reposition_container()
            self.btn_date.setFocus()
        self.update()

    def _on_calendar_picked(self, picked_date: date):
        self.selected_date = picked_date
        self._close_calendar(restore_daily=True)
        self._populate_daily_courses()
        self.refresh_data()

    def _populate_daily_courses(self):
        self._sessions = self.controller.get_sessions_for_date(self.selected_date)
        default_s = self.controller.get_default_session_for_date(self.selected_date)
        self._selected_session_id = default_s.session_id

        self._syncing_controls = True
        self.combo_daily_course.clear()
        sel_idx = 0
        for idx, s in enumerate(self._sessions):
            self.combo_daily_course.addItem(s.short_label, s.session_id)
            if s.session_id == default_s.session_id:
                sel_idx = idx
        self.combo_daily_course.setCurrentIndex(sel_idx)
        self._syncing_controls = False

    def _populate_history_courses(self):
        self._syncing_controls = True
        prev = self._history_course_id
        self.combo_history_course.clear()
        self.combo_history_course.addItem("All Courses", None)
        sel_idx = 0
        for idx, c in enumerate(self.controller.get_all_courses(), start=1):
            self.combo_history_course.addItem(c.course_filter_label, c.session_id)
            if c.session_id == prev:
                sel_idx = idx
        self.combo_history_course.setCurrentIndex(sel_idx)
        self._syncing_controls = False

    def _on_daily_course_changed(self):
        if self._syncing_controls:
            return
        sid = self.combo_daily_course.currentData()
        if sid:
            self._selected_session_id = sid
            self.refresh_data()

    def _on_history_course_changed(self):
        if self._syncing_controls:
            return
        self._history_course_id = self.combo_history_course.currentData()
        self.refresh_data()

    def _select_period(self, period_key: str):
        SoundManager.get().play_click()
        self._period_key = period_key
        self.refresh_data()

    def _update_period_tab_styles(self):
        for key, btn in self._period_buttons.items():
            if key == self._period_key:
                btn.setStyleSheet(
                    "QPushButton { background-color: #3A3A3A; color: #FFFF55; border: 2px solid #B0B0B0; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background-color: #222222; color: #CCCCCC; border: 1px solid #4A4A4A; }"
                    "QPushButton:hover { background-color: #323232; color: #FFFFFF; }"
                )

    # ========================================================
    # STATUS, NOTES & BULK ACTIONS
    # ========================================================

    def _on_row_selected(self, row, _col, _prev_row, _prev_col):
        if self._mode != "daily" or row < 0 or row >= len(self._rows):
            return
        rec = self._rows[row]
        self._syncing_controls = True
        idx = self.combo_status.findData(rec["status"])
        if idx >= 0:
            self.combo_status.setCurrentIndex(idx)
        if not self.input_note.hasFocus():
            self.input_note.setText(rec.get("note", ""))
        self._syncing_controls = False

    def _on_status_combo_changed(self):
        if self._syncing_controls or self._mode != "daily":
            return
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rows):
            return
        new_status = self.combo_status.currentData()
        if not new_status:
            return
        pid = self._rows[row]["player_id"]
        self.controller.set_attendance_status(
            pid,
            new_status,
            target_date=self.selected_date.isoformat(),
            session_id=self._selected_session_id,
        )
        SoundManager.get().play_click()
        self.refresh_data(keep_row=row)

    def _on_toggle_status_clicked(self):
        row = self.table.currentRow()
        if row < 0 and self._rows:
            row = 0
        if row >= 0:
            self._toggle_row(row, play_sound=False)

    def _on_mark_all_present(self):
        if self._mode != "daily" or not hasattr(self.controller, "mark_all_attendance"):
            return
        self.controller.mark_all_attendance(
            "PRESENT",
            target_date=self.selected_date.isoformat(),
            session_id=self._selected_session_id,
        )
        self.refresh_data()

    def _on_save_note(self):
        if self._mode != "daily":
            return
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rows):
            return
        pid = self._rows[row]["player_id"]
        note = self.input_note.text().strip()
        if hasattr(self.controller, "set_attendance_note"):
            self.controller.set_attendance_note(
                pid,
                note,
                target_date=self.selected_date.isoformat(),
                session_id=self._selected_session_id,
            )
            self.refresh_data(keep_row=row)

    def _on_cell_double_clicked(self, row: int, _col: int):
        if self._mode == "daily":
            self._toggle_row(row, play_sound=True)
        elif self._mode == "history" and 0 <= row < len(self._rows):
            r = self._rows[row]
            self._detail_player = (r["player_id"], r["name"])
            self._mode = "detail"
            SoundManager.get().play_click()
            self._apply_mode_visibility()
            self.refresh_data()

    def _toggle_row(self, row: int, play_sound: bool = False):
        if self._mode != "daily" or row < 0 or row >= len(self._rows):
            return
        pid = self._rows[row]["player_id"]
        self.controller.toggle_attendance_status(
            pid,
            target_date=self.selected_date.isoformat(),
            session_id=self._selected_session_id,
        )
        if play_sound:
            SoundManager.get().play_click()
        self.refresh_data(keep_row=row)

    def _show_toast(self, text: str):
        self.label_toast.setText(text)
        self.label_toast.show()
        self._toast_timer.start(2500)

    def _export_csv(self):
        if self._mode == "daily":
            out_path = self.controller.export_attendance_csv(
                self.selected_date.isoformat(),
                session_id=self._selected_session_id,
            )
        else:
            out_path = self.controller.export_period_csv(
                self._period_key,
                session_id=self._history_course_id,
            )
        self._last_export_dir = out_path.parent
        self._show_toast(f"Saved: exports/attendance/{out_path.name}")

    def _export_matrix_csv(self):
        if hasattr(self.controller, "export_matrix_csv"):
            out_path = self.controller.export_matrix_csv(
                self._period_key,
                session_id=self._history_course_id,
            )
            self._last_export_dir = out_path.parent
            self._show_toast(f"Saved: exports/attendance/{out_path.name}")

    def _open_csv_folder(self):
        import os
        from pathlib import Path
        from config import BASE_DIR
        target = getattr(self, "_last_export_dir", None)
        if target is None:
            if hasattr(self.controller, "attendance") and hasattr(self.controller.attendance, "get_export_dir"):
                target = self.controller.attendance.get_export_dir()
            else:
                target = Path(BASE_DIR) / "exports" / "attendance"
                target.mkdir(parents=True, exist_ok=True)
        if target and Path(target).exists():
            try:
                os.startfile(str(target))
            except Exception:
                pass

    def _hide_toast(self):
        self.label_toast.hide()

    def _on_live_tick(self):
        if not self.isVisible() or self._calendar_open:
            return
        if self.input_search.hasFocus() or self.input_note.hasFocus():
            return
        if self._mode == "daily" and self.selected_date == date.today():
            self.refresh_data(keep_row=self.table.currentRow())

    # ========================================================
    # DATA REFRESH
    # ========================================================

    def refresh_data(self, keep_row: int = -1):
        if self._mode == "daily":
            self._refresh_daily(keep_row=keep_row)
        elif self._mode == "history":
            self._refresh_history(keep_row=keep_row)
        else:
            self._refresh_detail()

    def _current_session_obj(self):
        for s in self._sessions:
            if s.session_id == self._selected_session_id:
                return s
        return self._sessions[0] if self._sessions else None

    def _refresh_daily(self, keep_row: int = -1):
        day_str = self.selected_date.isoformat()
        self.btn_date.setText(format_date_en(self.selected_date))

        sess = self._current_session_obj()
        meta = sess.meta_label if sess else ""
        self.lbl_course_meta.setText(meta)
        self.lbl_course_meta.setVisible(bool(meta))

        all_rows, summary = self.controller.get_daily_attendance(day_str, session_id=self._selected_session_id)
        self._all_rows = all_rows

        q = self.input_search.text().strip().lower()
        st_filter = self.combo_filter_status.currentData()
        rows = [
            r for r in all_rows
            if (not q or q in r["name"].lower() or q in r["nim"].lower())
            and (not st_filter or r["status"] == st_filter)
        ]
        self._rows = rows

        self.lbl_summary.setText(
            f"Present: {summary['present']}   |   Late: {summary['late']}   |   "
            f"Excused: {summary['excused']}   |   Sick: {summary['sick']}   |   "
            f"Absent: {summary['absent']}   ({summary['percent']}%)"
        )

        has_rows = bool(rows)
        self.combo_status.setEnabled(has_rows)
        self.btn_toggle_status.setEnabled(has_rows)
        self.input_note.setEnabled(has_rows)
        self.btn_save_note.setEnabled(has_rows)

        if not has_rows:
            self.table.hide()
            self.label_empty.show()
            return

        self.label_empty.hide()
        self.table.show()

        self.table.setUpdatesEnabled(False)
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["NAME", "NIM", "TIME", "STATUS", "NOTE"])

        self.table.setRowCount(len(rows))
        for idx, r in enumerate(rows):
            item_name = QTableWidgetItem(r["name"])
            item_nim = QTableWidgetItem(r["nim"])
            item_time = QTableWidgetItem(r["time_display"])
            item_status = QTableWidgetItem(_STATUS_LABEL_MAP.get(r["status"], r["status"]))
            item_note = QTableWidgetItem(r.get("note", "") or "-")

            item_name.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            item_nim.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_time.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_status.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_note.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

            item_status.setForeground(QBrush(_STATUS_COLORS.get(r["status"], QColor("#FFFFFF"))))
            if r["late_minutes"] > 15:
                item_time.setForeground(QBrush(QColor("#FF5555")))
            elif r["late_minutes"] > 0:
                item_time.setForeground(QBrush(QColor("#FFAA00")))
            elif r["status"] == "PRESENT":
                item_time.setForeground(QBrush(QColor("#E8E8E8")))
            else:
                item_time.setForeground(QBrush(QColor("#8C8C8C")))

            if not r.get("note"):
                item_note.setForeground(QBrush(QColor("#6E6E6E")))

            self.table.setItem(idx, 0, item_name)
            self.table.setItem(idx, 1, item_nim)
            self.table.setItem(idx, 2, item_time)
            self.table.setItem(idx, 3, item_status)
            self.table.setItem(idx, 4, item_note)
        self.table.setUpdatesEnabled(True)
        self._apply_table_columns()

        target_row = keep_row if 0 <= keep_row < len(rows) else 0
        self.table.selectRow(target_row)
        self._on_row_selected(target_row, 0, -1, -1)

    def _refresh_history(self, keep_row: int = -1):
        self._update_period_tab_styles()
        all_rows, summary = self.controller.get_period_attendance(
            self._period_key,
            session_id=self._history_course_id,
        )
        q = self.input_search.text().strip().lower()
        rows = [r for r in all_rows if not q or q in r["name"].lower() or q in r["nim"].lower()]
        self._rows = rows

        self.lbl_summary.setText(
            f"Sessions: {summary['sessions']}   |   Present: {summary['present']}   |   "
            f"Late: {summary['late']}   |   Excused: {summary['excused']}   |   "
            f"Sick: {summary['sick']}   |   Absent: {summary['absent']}   ({summary['percent']}%)"
        )

        if not rows:
            self.table.hide()
            self.label_empty.show()
            return

        self.label_empty.hide()
        self.table.show()

        self.table.setUpdatesEnabled(False)
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["NAME", "PRESENT", "LATE", "EXCUSED", "ABSENT", "RATE"])

        self.table.setRowCount(len(rows))
        for idx, r in enumerate(rows):
            vals = [
                r["name"],
                str(r["present"]),
                str(r["late"]),
                str(r["excused"] + r["sick"]),
                str(r["absent"]),
                f"{r['percent']}%",
            ]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setTextAlignment(
                    (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                    if col == 0 else Qt.AlignmentFlag.AlignCenter
                )
                # Flag < 75% exam eligibility threshold subtly on Rate column
                if col == 5 and r["sessions"] > 0 and r["percent"] < 75:
                    item.setForeground(QBrush(QColor("#FF7777")))
                self.table.setItem(idx, col, item)
        self.table.setUpdatesEnabled(True)
        self._apply_table_columns()

        if 0 <= keep_row < len(rows):
            self.table.selectRow(keep_row)

    def _refresh_detail(self):
        if not self._detail_player:
            return
        pid, _ = self._detail_player
        hist = self.controller.get_player_attendance_history(
            pid,
            period_key=self._period_key,
            session_id=self._history_course_id,
        )
        self._rows = hist
        pres = sum(1 for h in hist if h["status"] == "PRESENT")
        late = sum(1 for h in hist if h["status"] == "LATE")
        exc = sum(1 for h in hist if h["status"] == "EXCUSED")
        sick = sum(1 for h in hist if h["status"] == "SICK")
        ab = sum(1 for h in hist if h["status"] == "ABSENT")
        pct = int(round(((pres + late) / len(hist)) * 100)) if hist else 0
        self.lbl_summary.setText(
            f"Sessions: {len(hist)}   |   Present: {pres}   |   Late: {late}   |   "
            f"Excused: {exc}   |   Sick: {sick}   |   Absent: {ab}   ({pct}%)"
        )

        if not hist:
            self.table.hide()
            self.label_empty.show()
            return

        self.label_empty.hide()
        self.table.show()

        self.table.setUpdatesEnabled(False)
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["DATE", "COURSE", "TIME", "STATUS", "NOTE"])

        self.table.setRowCount(len(hist))
        for idx, h in enumerate(hist):
            vals = [
                h["date"],
                h["course"],
                h["time_display"],
                _STATUS_LABEL_MAP.get(h["status"], h["status"]),
                h.get("note", "") or "-",
            ]
            for col, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setTextAlignment(
                    (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                    if col in (1, 4) else Qt.AlignmentFlag.AlignCenter
                )
                if col == 3:
                    item.setForeground(QBrush(_STATUS_COLORS.get(h["status"], QColor("#FFFFFF"))))
                self.table.setItem(idx, col, item)
        self.table.setUpdatesEnabled(True)

    # ========================================================
    # LIFECYCLE & LAYOUT
    # ========================================================

    def showEvent(self, event):
        super().showEvent(event)
        self.selected_date = date.today()
        self._calendar_open = False
        self.calendar_dialog.hide()
        self.container_widget.show()
        self._detail_player = None
        if self._mode == "detail":
            self._mode = "history"
        self.input_search.clear()
        self._populate_daily_courses()
        self._populate_history_courses()
        self._sync_auto_present_btn()
        self._apply_mode_visibility()
        self.refresh_data()
        self._reposition_container()
        self._live_timer.start()
        QTimer.singleShot(0, self.table.setFocus)

    def hideEvent(self, event):
        self._live_timer.stop()
        super().hideEvent(event)

    def _sync_auto_present_btn(self):
        if hasattr(self.controller, "get_settings_state"):
            on = bool(self.controller.get_settings_state().get("auto_present", False))
        else:
            on = False
        self.btn_auto_present.setText(f"Auto: {'ON' if on else 'OFF'}")

    def _on_toggle_auto_present(self):
        if hasattr(self.controller, "get_settings_state") and hasattr(self.controller, "set_auto_present"):
            cur = bool(self.controller.get_settings_state().get("auto_present", False))
            val = self.controller.set_auto_present(not cur)
            self._sync_auto_present_btn()
            self._show_toast(f"Auto Present: {'ON' if val else 'OFF'}")

    def _get_container_rect(self) -> QRect:
        return self.fit_standard_dialog()

    def _get_calendar_rect(self) -> QRect:
        return self.fit_dialog_rect(320, 340, 460, 390, w_ratio=0.88, h_ratio=0.68)

    def _get_active_dialog_rect(self) -> QRect:
        return self._get_calendar_rect() if self._calendar_open else self._get_container_rect()

    def _apply_table_columns(self):
        """Guarantees Player NAME (or Course) column NEVER collapses to 0px on small/minimized windows."""
        if not hasattr(self, "table") or self.table.columnCount() <= 0:
            return
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        vp_w = max(260, self.container_widget.width() - 34)
        cols = self.table.columnCount()

        if self._mode == "daily" and cols == 5:
            # NAME | NIM | TIME | STATUS | NOTE
            min_w = [118, 76, 56, 72, 84]
            total_min = sum(min_w)
            if vp_w >= total_min:
                header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
                header.setMinimumSectionSize(52)
                for c in range(1, 5):
                    header.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                    self.table.setColumnWidth(c, min_w[c])
            else:
                for c in range(5):
                    header.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                    self.table.setColumnWidth(c, min_w[c])
        elif self._mode == "history" and cols == 6:
            # NAME | PRESENT | LATE | EXCUSED | ABSENT | RATE
            min_w = [120, 60, 48, 62, 56, 52]
            total_min = sum(min_w)
            if vp_w >= total_min:
                header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
                for c in range(1, 6):
                    header.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                    self.table.setColumnWidth(c, min_w[c])
            else:
                for c in range(6):
                    header.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                    self.table.setColumnWidth(c, min_w[c])
        elif self._mode == "detail" and cols == 5:
            # DATE | COURSE | TIME | STATUS | NOTE
            min_w = [82, 128, 56, 72, 84]
            total_min = sum(min_w)
            if vp_w >= total_min:
                header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
                for c in (0, 2, 3, 4):
                    header.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                    self.table.setColumnWidth(c, min_w[c])
            else:
                for c in range(5):
                    header.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
                    self.table.setColumnWidth(c, min_w[c])

    def _reposition_container(self):
        if not hasattr(self, "container_widget"):
            return
        rect = self._get_container_rect()
        self.container_widget.setFixedSize(rect.width(), rect.height())
        self.container_widget.move(rect.x(), rect.y())

        if hasattr(self, "calendar_dialog"):
            crect = self._get_calendar_rect()
            self.calendar_dialog.setFixedSize(crect.width(), crect.height())
            self.calendar_dialog.move(crect.x(), crect.y())

        inner_w = rect.width() - 28
        if self._mode == "history":
            w_m = int((inner_w - 12) * 0.38)
            w_e = int((inner_w - 12) * 0.38)
            w_f = max(60, inner_w - 12 - w_m - w_e)
            self.btn_matrix_csv.setFixedWidth(w_m)
            self.btn_export.setFixedWidth(w_e)
            self.btn_csv_folder.setFixedWidth(w_f)
        elif self._mode == "daily":
            w_f = max(72, int(inner_w * 0.28))
            self.btn_export.setFixedWidth(inner_w - 6 - w_f)
            self.btn_csv_folder.setFixedWidth(w_f)
        # Close always sits alone on its own full-width bottom Minecraft row
        self.btn_close.setFixedWidth(inner_w)
        self._apply_table_columns()

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        if self._calendar_open:
            if not self._get_calendar_rect().contains(pos):
                SoundManager.get().play_click()
                self._close_calendar(restore_daily=True)
            return
        if not self._get_container_rect().contains(pos):
            self._close_screen()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape and not event.isAutoRepeat():
            if self._calendar_open:
                self._close_calendar(restore_daily=True)
            elif self._mode == "detail":
                self._exit_detail_mode()
            else:
                self._close_screen()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if not self._calendar_open and self._mode == "daily" and self.table.hasFocus() and self.table.currentRow() >= 0:
                self._on_toggle_status_clicked()
                return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        self.draw_dialog_background(painter, self._get_active_dialog_rect(), scrim_alpha=180)
        painter.end()
