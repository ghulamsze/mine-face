import os
from PySide6.QtWidgets import QWidget, QPushButton
from PySide6.QtGui import QPainter, QColor, QFont, QPen, QBrush, QPixmap
from PySide6.QtCore import Qt, QRect, Signal
from ui.mc_assets import MCAssets, get_mc_font, draw_mc_text


class InventoryWindow(QWidget):
    closed = Signal()

    def __init__(self, controller=None, parent=None):
        # Penanganan fleksibel jika hanya parent yang diteruskan secara posisional
        if isinstance(controller, QWidget) and parent is None:
            parent = controller
            controller = None
        super().__init__(parent)
        self.controller = controller
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.mc_assets = MCAssets.get()
        self.hovered_slot = -1
        self.selected_slot = 0
        self.detected_count = 0
        self.known_count = 0
        self.unknown_count = 0
        self.players = []

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_players()
        self.setFocus()

    def refresh_players(self):
        """Menyegarkan daftar pemain dari database controller."""
        if self.controller is not None and hasattr(self.controller, 'list_players'):
            raw_players = self.controller.list_players()
            self.players = []
            for p in raw_players:
                if isinstance(p, dict):
                    p_id = p.get('player_id', '')
                    name = p.get('name', p.get('nama', ''))
                    nim = p.get('nim', '')
                else:
                    p_id = getattr(p, 'player_id', '')
                    name = getattr(p, 'name', getattr(p, 'nama', ''))
                    nim = getattr(p, 'nim', '')

                count = 0
                if hasattr(self.controller, 'count_embeddings'):
                    count = self.controller.count_embeddings(p_id)
                self.players.append({
                    'player_id': p_id,
                    'name': name,
                    'nim': nim,
                    'embedding_count': count
                })
        self.update()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_E, Qt.Key.Key_Escape) and not event.isAutoRepeat():
            self.hide()
            self.closed.emit()
            return
        elif Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            self.selected_slot = key - Qt.Key.Key_1
            self.update()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        panel_rect = self._get_panel_rect()
        click_pos = event.position().toPoint()

        # Close if clicked outside main inventory panel
        if not panel_rect.contains(click_pos):
            self.hide()
            self.closed.emit()
        else:
            slot_idx = self._hit_test_slots(click_pos, panel_rect)
            if slot_idx is not None and 0 <= slot_idx < 9:
                self.selected_slot = slot_idx
                self.update()

    def mouseMoveEvent(self, event):
        panel_rect = self._get_panel_rect()
        slot_idx = self._hit_test_slots(event.position().toPoint(), panel_rect)
        if slot_idx != self.hovered_slot:
            self.hovered_slot = slot_idx
            self.update()

    def get_detected_count(self) -> int:
        """Mengembalikan jumlah wajah/track yang terdeteksi saat ini."""
        return self.detected_count

    def update_status(self, snapshot_or_count):
        """Memperbarui status inventory dari snapshot controller atau nilai hitungan."""
        if isinstance(snapshot_or_count, dict):
            self.detected_count = snapshot_or_count.get("track_count", 0)
            self.known_count = snapshot_or_count.get("known_count", 0)
            self.unknown_count = snapshot_or_count.get("unknown_count", 0)
        else:
            self.detected_count = int(snapshot_or_count)
            self.known_count = self.detected_count
            self.unknown_count = 0
        self.update()

    def _get_panel_rect(self):
        scale = 3  # 3x scale for pixel art (256x136 -> 768x408)
        w = 256 * scale
        h = 136 * scale
        x = (self.width() - w) // 2
        y = (self.height() - h) // 2
        return QRect(x, y, w, h)

    def _hit_test_slots(self, pos, panel_rect):
        scale = 3
        # Hotbar slots: 1x9 starting at (7, 115) in 256x136 space
        start_x = panel_rect.x() + (7 * scale)
        start_y = panel_rect.y() + (115 * scale)
        slot_size = 18 * scale

        for i in range(9):
            sx = start_x + (i * slot_size)
            s_rect = QRect(sx, start_y, slot_size, slot_size)
            if s_rect.contains(pos):
                return i
        return None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        # 1. Dark overlay background
        painter.fillRect(self.rect(), QColor(0, 0, 0, 160))

        # 2. Main Desktop Inventory Panel
        panel_rect = self._get_panel_rect()
        scale = 3

        inv_pm = self.mc_assets.textures.get('inventory_bg')
        if inv_pm and not inv_pm.isNull():
            painter.drawPixmap(panel_rect, inv_pm)
        else:
            # Fallback Minecraft GUI container style box
            painter.fillRect(panel_rect, QColor(198, 198, 198))
            painter.setPen(QPen(QColor(55, 55, 55), 4))
            painter.drawRect(panel_rect)

        # 3. Text Labels (Crafting & Inventory)
        title_font = get_mc_font(9, bold=True)
        painter.setFont(title_font)

        # "Crafting" label at top right of panel
        crafting_rect = QRect(panel_rect.x() + (97 * scale), panel_rect.y() + (6 * scale), 80 * scale, 12 * scale)
        draw_mc_text(painter, "Crafting", crafting_rect, align=Qt.AlignmentFlag.AlignLeft,
                     color=QColor(64, 64, 64), shadow_color=QColor(220, 220, 220), shadow_offset=1)

        # "Inventory" label over main inventory section
        inv_title_rect = QRect(panel_rect.x() + (7 * scale), panel_rect.y() + (72 * scale), 100 * scale, 12 * scale)
        draw_mc_text(painter, "Inventory", inv_title_rect, align=Qt.AlignmentFlag.AlignLeft,
                     color=QColor(64, 64, 64), shadow_color=QColor(220, 220, 220), shadow_offset=1)

        # 4. Player Entity Preview Box (Middle left area)
        player_box = QRect(panel_rect.x() + (25 * scale), panel_rect.y() + (7 * scale), 26 * scale, 54 * scale)

        # Draw player icon / face preview in entity window
        alex_pm = self.mc_assets.textures.get('icon_alex')
        if alex_pm and not alex_pm.isNull():
            avatar_rect = QRect(player_box.x() + (3 * scale), player_box.y() + (12 * scale), 20 * scale, 20 * scale)
            painter.drawPixmap(avatar_rect, alex_pm)

        # 5. Armor Slots (Helmet, Chestplate, Leggings, Boots)
        armor_keys = ['slot_helmet', 'slot_chestplate', 'slot_leggings', 'slot_boots']
        for idx, a_key in enumerate(armor_keys):
            ax = panel_rect.x() + (7 * scale)
            ay = panel_rect.y() + ((7 + idx * 18) * scale)
            a_rect = QRect(ax + (1 * scale), ay + (1 * scale), 16 * scale, 16 * scale)

            pm = self.mc_assets.textures.get(a_key)
            if pm and not pm.isNull():
                painter.drawPixmap(a_rect, pm)

        # 6. Offhand Slot
        offhand_rect = QRect(panel_rect.x() + (78 * scale), panel_rect.y() + (62 * scale), 16 * scale, 16 * scale)
        offhand_pm = self.mc_assets.textures.get('slot_shield')
        if offhand_pm and not offhand_pm.isNull():
            painter.drawPixmap(offhand_rect, offhand_pm)

        # 7. Hotbar Items (Registered Players) & Slot Selection Overlay
        hotbar_start_x = panel_rect.x() + (7 * scale)
        hotbar_y = panel_rect.y() + (115 * scale)
        slot_step = 18 * scale
        slot_sz = 16 * scale

        selected_pm = self.mc_assets.textures.get('selected_slot')

        for i in range(9):
            sx = hotbar_start_x + (i * slot_step)
            s_rect = QRect(sx, hotbar_y, slot_sz, slot_sz)

            # Render registered player as item slot
            if i < len(self.players):
                player = self.players[i]
                if alex_pm and not alex_pm.isNull():
                    icon_rect = QRect(sx + (1 * scale), hotbar_y + (1 * scale), 14 * scale, 14 * scale)
                    painter.drawPixmap(icon_rect, alex_pm)

                count = player.get('embedding_count', 0)
                if count > 0:
                    count_rect = QRect(sx, hotbar_y + (6 * scale), 15 * scale, 10 * scale)
                    draw_mc_text(
                        painter,
                        str(count),
                        count_rect,
                        align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                        color=QColor(255, 255, 255),
                        shadow_color=QColor(60, 60, 60),
                        shadow_offset=1
                    )

            # Highlight selected or hovered slot
            if i == self.selected_slot:
                if selected_pm and not selected_pm.isNull():
                    painter.drawPixmap(QRect(sx - (1 * scale), hotbar_y - (1 * scale), 18 * scale, 18 * scale), selected_pm)
                else:
                    painter.fillRect(s_rect, QColor(255, 255, 255, 80))
            elif i == self.hovered_slot:
                painter.fillRect(s_rect, QColor(255, 255, 255, 100))

        # 8. Detail info of selected player in crafting/info area
        info_font_bold = get_mc_font(8, bold=True)
        info_font_small = get_mc_font(7)

        if 0 <= self.selected_slot < len(self.players):
            sel_player = self.players[self.selected_slot]
            name_str = sel_player.get('name', '')
            nim_str = sel_player.get('nim', '')
            samples_str = f"Samples: {sel_player.get('embedding_count', 0)}"

            painter.setFont(info_font_bold)
            draw_mc_text(
                painter,
                name_str,
                QRect(panel_rect.x() + (100 * scale), panel_rect.y() + (20 * scale), 145 * scale, 14 * scale),
                align=Qt.AlignmentFlag.AlignLeft,
                color=QColor(255, 255, 85),
                shadow_color=QColor(60, 60, 20),
                shadow_offset=1
            )

            painter.setFont(info_font_small)
            draw_mc_text(
                painter,
                f"NIM: {nim_str}",
                QRect(panel_rect.x() + (100 * scale), panel_rect.y() + (34 * scale), 145 * scale, 12 * scale),
                align=Qt.AlignmentFlag.AlignLeft,
                color=QColor(220, 220, 220),
                shadow_color=QColor(50, 50, 50),
                shadow_offset=1
            )
            draw_mc_text(
                painter,
                samples_str,
                QRect(panel_rect.x() + (100 * scale), panel_rect.y() + (46 * scale), 145 * scale, 12 * scale),
                align=Qt.AlignmentFlag.AlignLeft,
                color=QColor(85, 255, 85),
                shadow_color=QColor(20, 60, 20),
                shadow_offset=1
            )
        elif len(self.players) == 0:
            painter.setFont(info_font_small)
            draw_mc_text(
                painter,
                "No registered players",
                QRect(panel_rect.x() + (100 * scale), panel_rect.y() + (30 * scale), 145 * scale, 14 * scale),
                align=Qt.AlignmentFlag.AlignLeft,
                color=QColor(170, 170, 170),
                shadow_color=QColor(50, 50, 50),
                shadow_offset=1
            )

        # Close instruction / Press 'E' hint at bottom of screen
        hint_rect = QRect(0, panel_rect.y() + panel_rect.height() + (10 * scale), self.width(), 20)
        draw_mc_text(painter, "Press 'E' or 'ESC' to Close Inventory", hint_rect,
                     align=Qt.AlignmentFlag.AlignCenter, color=QColor(255, 255, 160), shadow_color=QColor(0, 0, 0), shadow_offset=1)

        painter.end()