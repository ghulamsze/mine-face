from pathlib import Path
from PySide6.QtCore import Qt, QRect, Signal, QTimer, QPoint
from PySide6.QtGui import QPainter, QColor, QFont, QPen, QBrush, QPixmap
from PySide6.QtWidgets import QWidget, QPushButton
from config import ASSETS_DIR, XP_MAX_PEOPLE
from ui.mc_assets import MCAssets, get_mc_font, draw_mc_text
from ui.components.minecraft_button import MinecraftIconButton


class HudLayer(QWidget):
    """Lapisan HUD Authentic Minecraft Bedrock / Vanilla Edition."""
    emote_clicked = Signal()
    chat_clicked = Signal()
    menu_clicked = Signal()
    inventory_clicked = Signal()
    canvas_clicked = Signal(QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.BlankCursor)

        self.mc_assets = MCAssets.get()
        self.mouse_pos = None

        # Top 3 icons at Top Center: Emote | Chat | Menu
        self.emote_btn = MinecraftIconButton(icon_type="emote", parent=self)
        self.chat_btn = MinecraftIconButton(icon_type="chat", parent=self)
        self.menu_btn = MinecraftIconButton(icon_type="menu", parent=self)

        self.emote_btn.clicked.connect(self.emote_clicked.emit)
        self.chat_btn.clicked.connect(self.chat_clicked.emit)
        self.menu_btn.clicked.connect(self.menu_clicked.emit)

        self.detected_count = 0
        self.people_count = 0
        self.known_count = 0
        self.unknown_count = 0
        self.show_scoreboard = True
        self.selected_slot = 0
        self.video_rect = QRect()
        self.health = 20
        self.health_bars = [
            {"track_id": 0, "name": "", "health": 20, "max_health": 20, "recently_hurt": False}
        ]
        self.armor = 0
        self.hunger = 20
        self.xp_level = 0
        self.xp_progress = 0.0
        self.target_xp_progress = 0.0
        self.flash_timer_state = False

        # Flash timer hanya hidup saat ada bar yang sedang kena damage / low HP
        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(180)
        self._flash_timer.timeout.connect(self._toggle_flash)

    def _toggle_flash(self):
        needs_flash = any(
            b.get("recently_hurt") or (0 < b.get("health", 20) < 6)
            for b in self.health_bars
        )
        if needs_flash:
            self.flash_timer_state = not self.flash_timer_state
            self.update()
        else:
            self.flash_timer_state = False
            self._flash_timer.stop()
            self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.setFocus()

    def keyPressEvent(self, event):
        key = event.key()
        if Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            self.selected_slot = key - Qt.Key.Key_1
            self.update()
        elif key == Qt.Key.Key_Left:
            self.selected_slot = (self.selected_slot - 1) % 9
            self.update()
        elif key == Qt.Key.Key_Right:
            self.selected_slot = (self.selected_slot + 1) % 9
            self.update()
        else:
            super().keyPressEvent(event)

    def mouseMoveEvent(self, event):
        self.mouse_pos = event.position().toPoint()

    def mousePressEvent(self, event):
        click_pos = event.position().toPoint()
        slot_idx = self._hit_test_hotbar(click_pos)
        if slot_idx is not None:
            self.selected_slot = slot_idx
            self.update()
        else:
            if event.button() == Qt.MouseButton.LeftButton:
                self.canvas_clicked.emit(click_pos)
            super().mousePressEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta > 0:
            self.selected_slot = (self.selected_slot - 1) % 9
        elif delta < 0:
            self.selected_slot = (self.selected_slot + 1) % 9
        self.update()

    def _hit_test_hotbar(self, pos):
        scale = 2
        hotbar_w = 182 * scale
        hotbar_h = 22 * scale
        hotbar_x = (self.width() - hotbar_w) // 2
        hotbar_y = self.height() - hotbar_h - 8

        for i in range(9):
            sx = hotbar_x + (3 * scale) + (i * 20 * scale)
            sy = hotbar_y + (3 * scale)
            slot_rect = QRect(sx, sy, 18 * scale, 18 * scale)
            if slot_rect.contains(pos):
                return i
        return None

    def get_detected_count(self) -> int:
        """Mengembalikan jumlah wajah/track yang terdeteksi saat ini."""
        return self.detected_count

    def update_status(self, snapshot_or_count):
        """Memperbarui status tampilan HUD hanya jika nilai berubah."""
        if isinstance(snapshot_or_count, dict):
            new_detected = snapshot_or_count.get("track_count", 0)
            new_people = snapshot_or_count.get("people_count", new_detected)
            new_known = snapshot_or_count.get("known_count", 0)
            new_unknown = snapshot_or_count.get("unknown_count", 0)
            raw_bars = snapshot_or_count.get("health_bars") or []
        else:
            new_detected = int(snapshot_or_count)
            new_people = new_detected
            new_known = new_detected
            new_unknown = 0
            raw_bars = []

        if raw_bars:
            # FIFO order: index 0 = first person to enter (rendered at bottom bar)
            new_bars = [
                {
                    "track_id": int(b.get("track_id", i)),
                    "name": str(b.get("name", "")),
                    "health": int(b.get("health", 20)),
                    "max_health": int(b.get("max_health", 20)),
                    "recently_hurt": bool(b.get("recently_hurt", False)),
                }
                for i, b in enumerate(raw_bars)
            ]
        else:
            new_bars = [
                {"track_id": 0, "name": "", "health": 20, "max_health": 20, "recently_hurt": False}
            ]

        new_armor = 20 if new_detected > 0 else 0
        new_target_xp = min(1.0, float(new_people / max(1, XP_MAX_PEOPLE)))
        new_xp_progress = self.xp_progress + (new_target_xp - self.xp_progress) * 0.5
        if abs(new_target_xp - new_xp_progress) < 0.005:
            new_xp_progress = new_target_xp

        changed = (
            new_detected != self.detected_count
            or new_people != self.people_count
            or new_known != self.known_count
            or new_unknown != self.unknown_count
            or new_armor != self.armor
            or new_bars != self.health_bars
            or abs(new_xp_progress - self.xp_progress) > 0.001
        )

        self.detected_count = new_detected
        self.people_count = new_people
        self.known_count = new_known
        self.unknown_count = new_unknown
        self.health_bars = new_bars
        self.health = new_bars[0]["health"]
        self.armor = new_armor
        self.xp_level = new_people
        self.target_xp_progress = new_target_xp
        self.xp_progress = new_xp_progress

        needs_flash = any(b["recently_hurt"] or (0 < b["health"] < 6) for b in new_bars)
        if needs_flash and not self._flash_timer.isActive():
            self.flash_timer_state = True
            self._flash_timer.start()
        elif not needs_flash and self._flash_timer.isActive():
            self._flash_timer.stop()
            self.flash_timer_state = False

        if changed:
            self.update()

    def set_show_scoreboard(self, visible: bool):
        val = bool(visible)
        if val != self.show_scoreboard:
            self.show_scoreboard = val
            self.update()

    def set_video_rect(self, rect):
        if rect == self.video_rect:
            return
        self.video_rect = rect
        self.update()


    def resizeEvent(self, event):
        super().resizeEvent(event)
        
        # Top-Center 3-icon bar: Emote | Chat | Menu
        btn_sz = 34
        spacing = 8
        top_y = 12
        total_w = btn_sz * 3 + spacing * 2
        start_x = (self.width() - total_w) // 2

        self.emote_btn.setGeometry(start_x, top_y, btn_sz, btn_sz)
        self.chat_btn.setGeometry(start_x + (btn_sz + spacing), top_y, btn_sz, btn_sz)
        self.menu_btn.setGeometry(start_x + (btn_sz + spacing) * 2, top_y, btn_sz, btn_sz)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        # 1. Hotbar, XP Bar, Status Bars (Health, Armor, Hunger)
        self._draw_hotbar_and_bars(painter)

        # 2. Server Scoreboard (toggleable via Settings / /scoreboard)
        if self.show_scoreboard:
            self._draw_scoreboard(painter)

        painter.end()

    def _draw_hotbar_and_bars(self, painter: QPainter):
        scale = 2  # Pixel art 2x scale
        hotbar_src_w, hotbar_src_h = 182, 22
        hotbar_w = hotbar_src_w * scale
        hotbar_h = hotbar_src_h * scale

        hotbar_x = (self.width() - hotbar_w) // 2
        hotbar_y = self.height() - hotbar_h - 8

        # --- A. Draw Hotbar Background ---
        hotbar_pm = self.mc_assets.textures.get('hotbar')
        if hotbar_pm and not hotbar_pm.isNull():
            painter.drawPixmap(QRect(hotbar_x, hotbar_y, hotbar_w, hotbar_h), hotbar_pm)
        else:
            painter.fillRect(QRect(hotbar_x, hotbar_y, hotbar_w, hotbar_h), QColor(40, 40, 40, 200))
            painter.setPen(QPen(QColor(0, 0, 0), 2))
            painter.drawRect(QRect(hotbar_x, hotbar_y, hotbar_w, hotbar_h))

        # --- B. Draw Selected Slot Box ---
        slot_box_pm = self.mc_assets.textures.get('selected_slot')
        box_w = 24 * scale
        box_h = 24 * scale
        box_x = hotbar_x + (self.selected_slot * 20 * scale) - (1 * scale)
        box_y = hotbar_y - (1 * scale)

        if slot_box_pm and not slot_box_pm.isNull():
            painter.drawPixmap(QRect(box_x, box_y, box_w, box_h), slot_box_pm)
        else:
            painter.setPen(QPen(QColor(255, 255, 255), 3))
            painter.drawRect(QRect(box_x + 2, box_y + 2, box_w - 4, box_h - 4))

        # --- C. Draw Hotbar Item Icons (Empty by default) ---
        item_keys = [(None, "")] * 9

        item_font = get_mc_font(8, bold=True)
        painter.setFont(item_font)

        for i in range(9):
            sx = hotbar_x + (3 * scale) + (i * 20 * scale)
            sy = hotbar_y + (3 * scale)
            slot_rect = QRect(sx, sy, 16 * scale, 16 * scale)

            key, count_str = item_keys[i]
            if key and key in self.mc_assets.textures:
                pm = self.mc_assets.textures[key]
                if pm and not pm.isNull():
                    painter.drawPixmap(slot_rect, pm)

            if count_str and count_str != "" and count_str != "0":
                count_rect = QRect(sx, sy + (6 * scale), 16 * scale, 10 * scale)
                draw_mc_text(painter, count_str, count_rect, align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                             color=QColor(255, 255, 255), shadow_color=QColor(60, 60, 60), shadow_offset=1)

        # --- D. XP Bar ---
        xp_w = 182 * scale
        xp_h = 5 * scale
        xp_x = hotbar_x
        xp_y = hotbar_y - (6 * scale)

        xp_empty_pm = self.mc_assets.textures.get('xp_empty')
        xp_full_pm = self.mc_assets.textures.get('xp_full')

        if xp_empty_pm and not xp_empty_pm.isNull():
            painter.drawPixmap(QRect(xp_x, xp_y, xp_w, xp_h), xp_empty_pm)
        else:
            painter.fillRect(QRect(xp_x, xp_y, xp_w, xp_h), QColor(0, 0, 0, 180))

        fill_w = int(xp_w * self.xp_progress)
        if fill_w > 0:
            if xp_full_pm and not xp_full_pm.isNull():
                src_rect = QRect(0, 0, int(182 * self.xp_progress), 5)
                dst_rect = QRect(xp_x, xp_y, fill_w, xp_h)
                painter.drawPixmap(dst_rect, xp_full_pm, src_rect)
            else:
                painter.fillRect(QRect(xp_x, xp_y, fill_w, xp_h), QColor(128, 255, 32))

        # XP Level Text
        xp_font = get_mc_font(10, bold=True)
        painter.setFont(xp_font)
        lvl_str = f"{self.xp_level}"
        lvl_rect = QRect(xp_x, xp_y - 12, xp_w, 14)
        draw_mc_text(painter, lvl_str, lvl_rect, align=Qt.AlignmentFlag.AlignCenter,
                     color=QColor(128, 255, 32), shadow_color=QColor(0, 0, 0), shadow_offset=1)

        # --- E. Status Bars (FIFO Multi-Player Hearts, Armor above top Hearts, Hunger) ---
        icon_scale = 1.8
        icon_sz = int(9 * icon_scale)
        icon_step = int(8 * icon_scale)
        row_step = icon_sz + 3

        bars = self.health_bars if self.health_bars else [
            {"track_id": 0, "name": "", "health": 20, "max_health": 20, "recently_hurt": False}
        ]

        base_hearts_y = xp_y - icon_sz - 3
        hearts_x = hotbar_x

        # Armor bar always sits cleanly above the highest stacked FIFO heart bar
        armor_y = base_hearts_y - len(bars) * row_step
        armor_x = hearts_x

        hunger_y = base_hearts_y
        hunger_x = hotbar_x + xp_w - (10 * icon_step) - (1 * icon_scale)

        # 1. Draw Armor Bar
        if self.armor > 0:
            full_armor = self.armor // 2
            half_armor = self.armor % 2
            for i in range(10):
                ix = armor_x + (i * icon_step)
                target = QRect(ix, armor_y, icon_sz, icon_sz)
                bg_pm = self.mc_assets.textures.get('armor_empty')
                if bg_pm and not bg_pm.isNull():
                    painter.drawPixmap(target, bg_pm)

                if i < full_armor:
                    fg_pm = self.mc_assets.textures.get('armor_full')
                    if fg_pm and not fg_pm.isNull():
                        painter.drawPixmap(target, fg_pm)
                elif i == full_armor and half_armor > 0:
                    fg_pm = self.mc_assets.textures.get('armor_half')
                    if fg_pm and not fg_pm.isNull():
                        painter.drawPixmap(target, fg_pm)

        # 2. Draw FIFO Health Bars (index 0 = first entered -> bottom bar; index 1+ stacked upward)
        multi_bars = len(bars) >= 2
        if multi_bars:
            label_font = get_mc_font(7, bold=True)
            bar_right_x = hearts_x + 10 * icon_step + 4

        for bar_idx, bar in enumerate(bars):
            row_y = base_hearts_y - (bar_idx * row_step)
            hp = max(0, min(20, int(bar.get("health", 20))))
            full_hp = hp // 2
            half_hp = hp % 2
            is_flash = self.flash_timer_state and (bar.get("recently_hurt") or (0 < hp < 6))

            for i in range(10):
                ix = hearts_x + (i * icon_step)
                target = QRect(ix, row_y, icon_sz, icon_sz)

                bg_key = 'heart_flash_bg' if is_flash else 'heart_bg'
                bg_pm = self.mc_assets.textures.get(bg_key)
                if bg_pm and not bg_pm.isNull():
                    painter.drawPixmap(target, bg_pm)

                if i < full_hp:
                    fg_key = 'heart_flash_full' if is_flash else 'heart_full'
                    fg_pm = self.mc_assets.textures.get(fg_key)
                    if fg_pm and not fg_pm.isNull():
                        painter.drawPixmap(target, fg_pm)
                elif i == full_hp and half_hp > 0:
                    fg_key = 'heart_flash_half' if is_flash else 'heart_half'
                    fg_pm = self.mc_assets.textures.get(fg_key)
                    if fg_pm and not fg_pm.isNull():
                        painter.drawPixmap(target, fg_pm)

            if multi_bars:
                painter.setFont(label_font)
                pname = bar.get("name") or f"P{bar_idx + 1}"
                tag_txt = f"#{bar_idx + 1}" if bar_idx == 0 else f"#{bar_idx + 1} {pname}"
                max_lbl_w = (hunger_x - bar_right_x - 4) if bar_idx == 0 else 130
                if max_lbl_w > 18:
                    draw_mc_text(
                        painter,
                        tag_txt,
                        QRect(bar_right_x, row_y, int(max_lbl_w), icon_sz),
                        align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        color=QColor(235, 235, 235),
                        shadow_color=QColor(30, 30, 30),
                        shadow_offset=1,
                    )

        # 3. Draw Hunger Bar
        full_hunger = self.hunger // 2
        half_hunger = self.hunger % 2

        for i in range(10):
            ix = hunger_x + (i * icon_step)
            target = QRect(ix, hunger_y, icon_sz, icon_sz)

            bg_pm = self.mc_assets.textures.get('hunger_bg')
            if bg_pm and not bg_pm.isNull():
                painter.drawPixmap(target, bg_pm)

            if i < full_hunger:
                fg_pm = self.mc_assets.textures.get('hunger_full')
                if fg_pm and not fg_pm.isNull():
                    painter.drawPixmap(target, fg_pm)
            elif i == full_hunger and half_hunger > 0:
                fg_pm = self.mc_assets.textures.get('hunger_half')
                if fg_pm and not fg_pm.isNull():
                    painter.drawPixmap(target, fg_pm)

    def _draw_scoreboard(self, painter: QPainter):
        is_small = (self.width() < 700 or self.height() < 500)
        sb_w = 160 if is_small else 215
        sb_h = 90 if is_small else 105

        sb_x = self.width() - sb_w - 8
        sb_y = (self.height() - sb_h) // 2
        sb_rect = QRect(sb_x, sb_y, sb_w, sb_h)

        painter.fillRect(sb_rect, QColor(0, 0, 0, 130))

        title_font = get_mc_font(8 if is_small else 9, bold=True)
        body_font = get_mc_font(7 if is_small else 8)

        painter.setFont(title_font)
        draw_mc_text(painter, "MineFace Server", QRect(sb_x, sb_y + 4, sb_w, 14),
                     align=Qt.AlignmentFlag.AlignCenter, color=QColor(255, 255, 85), shadow_color=QColor(60, 60, 20))

        painter.setPen(QPen(QColor(255, 255, 255, 60), 1))
        painter.drawLine(sb_x + 4, sb_y + 20, sb_x + sb_w - 4, sb_y + 20)

        if self.detected_count > 0:
            status_text = "Active"
            status_color = QColor(85, 255, 85)
        else:
            status_text = "Searching..."
            status_color = QColor(255, 255, 85)

        lines = [
            ("Status:", status_text, status_color),
            ("ONLINE:", f"{self.known_count}", QColor(85, 255, 85)),
            ("UNKNOWN:", f"{self.unknown_count}", QColor(255, 85, 85) if self.unknown_count > 0 else QColor(170, 170, 170))
        ]

        painter.setFont(body_font)
        y_cursor = sb_y + 26
        line_height = 18 if not is_small else 16

        for idx, (label, val, val_color) in enumerate(lines):
            left_w = 55 if is_small else 65
            val_w = 75 if is_small else 115

            draw_mc_text(painter, label, QRect(sb_x + 6, y_cursor, left_w, 14),
                         align=Qt.AlignmentFlag.AlignLeft, color=QColor(220, 220, 220))
            draw_mc_text(painter, val, QRect(sb_x + 6 + left_w, y_cursor, val_w, 14),
                         align=Qt.AlignmentFlag.AlignLeft, color=val_color)

            draw_mc_text(painter, f"{3 - idx}", QRect(sb_x + sb_w - 18, y_cursor, 14, 14),
                         align=Qt.AlignmentFlag.AlignRight, color=QColor(255, 85, 85))
            y_cursor += line_height