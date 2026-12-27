import os
from pathlib import Path
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QPainter, QColor, QFont, QFontDatabase, QPixmap, QFontMetrics, QIcon, QPen
from config import ASSETS_DIR

# Custom Font loading & Caching
_MC_FONT_FAMILY = None
_FONT_CACHE: dict = {}
_METRICS_CACHE: dict = {}


def get_mc_font(size=10, bold=False) -> QFont:
    """Mengembalikan objek QFont dari cache untuk mencegah alokasi ulang berulang."""
    global _MC_FONT_FAMILY
    key = (int(size), bool(bold))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    if _MC_FONT_FAMILY is None:
        font_paths = [
            ASSETS_DIR / "font" / "minecraft-ten.ttf",
            ASSETS_DIR / "fonts" / "font-kamu.ttf"
        ]
        for font_path in font_paths:
            if font_path.exists():
                fid = QFontDatabase.addApplicationFont(str(font_path))
                if fid != -1:
                    fams = QFontDatabase.applicationFontFamilies(fid)
                    if fams:
                        _MC_FONT_FAMILY = fams[0]
                        break
        if _MC_FONT_FAMILY is None:
            _MC_FONT_FAMILY = "Monospace"

    font = QFont(_MC_FONT_FAMILY, size)
    font.setBold(bold)
    _FONT_CACHE[key] = font
    return font


def get_mc_lowercase_font(size=9, bold=True) -> QFont:
    """Returns a crisp monospace font with a genuine smaller lowercase 's' (never looks like '5')."""
    key = ("lower", int(size), bool(bold))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    font = QFont("Consolas", int(size))
    font.setBold(bold)
    _FONT_CACHE[key] = font
    return font


def get_mc_font_metrics(size=10, bold=False) -> QFontMetrics:
    """Mengembalikan QFontMetrics dari cache untuk kalkulasi ukuran teks berkecepatan tinggi."""
    key = (int(size), bool(bold))
    if key in _METRICS_CACHE:
        return _METRICS_CACHE[key]
    font = get_mc_font(size, bold)
    metrics = QFontMetrics(font)
    _METRICS_CACHE[key] = metrics
    return metrics


def draw_mc_text(painter: QPainter, text: str, rect: QRect, align=Qt.AlignmentFlag.AlignCenter,
                 color=QColor(255, 255, 255), shadow_color=QColor(63, 63, 63), shadow_offset=2):
    """Drawing text with classic Minecraft text shadow effect."""
    if not text:
        return
    # Draw shadow
    painter.setPen(shadow_color)
    shadow_rect = rect.adjusted(shadow_offset, shadow_offset, shadow_offset, shadow_offset)
    painter.drawText(shadow_rect, align, text)

    # Draw foreground text
    painter.setPen(color)
    painter.drawText(rect, align, text)


class MCAssets:
    _instance = None

    def __init__(self):
        self.textures = {}
        self._load_all()

    @classmethod
    def get(cls):
        if cls._instance is None:
            cls._instance = MCAssets()
        return cls._instance

    def _load_all(self):
        gui_path = ASSETS_DIR / "textures" / "gui" / "gui.png"
        icons_path = ASSETS_DIR / "textures" / "gui" / "icons.png"
        inv_path = ASSETS_DIR / "textures" / "ui" / "inventory_desktop.png"

        gui_pm = QPixmap(str(gui_path)) if gui_path.exists() else QPixmap()
        icons_pm = QPixmap(str(icons_path)) if icons_path.exists() else QPixmap()
        inv_pm = QPixmap(str(inv_path)) if inv_path.exists() else QPixmap()

        if not gui_pm.isNull():
            self.textures['hotbar'] = gui_pm.copy(QRect(0, 0, 182, 22))
            self.textures['selected_slot'] = gui_pm.copy(QRect(0, 22, 24, 24))
            self.textures['btn_normal'] = gui_pm.copy(QRect(0, 46, 200, 20))
            self.textures['btn_hover'] = gui_pm.copy(QRect(0, 66, 200, 20))
            self.textures['btn_disabled'] = gui_pm.copy(QRect(0, 86, 200, 20))

            # 100% PURE inner icon crops without ANY gray button borders or lines
            self.textures['icon_menu'] = gui_pm.copy(QRect(205, 68, 9, 8))   # Pure 3 horizontal lines (Hamburger)
            self.textures['icon_chat'] = gui_pm.copy(QRect(203, 85, 11, 10))  # Pure Chat speech bubble

        if not icons_pm.isNull():
            self.textures['crosshair'] = icons_pm.copy(QRect(0, 0, 16, 16))

            # Hearts
            self.textures['heart_bg'] = icons_pm.copy(QRect(16, 0, 9, 9))
            self.textures['heart_full'] = icons_pm.copy(QRect(52, 0, 9, 9))
            self.textures['heart_half'] = icons_pm.copy(QRect(61, 0, 9, 9))
            self.textures['heart_flash_bg'] = icons_pm.copy(QRect(25, 0, 9, 9))
            self.textures['heart_flash_full'] = icons_pm.copy(QRect(70, 0, 9, 9))
            self.textures['heart_flash_half'] = icons_pm.copy(QRect(79, 0, 9, 9))

            # Armor
            self.textures['armor_empty'] = icons_pm.copy(QRect(16, 9, 9, 9))
            self.textures['armor_half'] = icons_pm.copy(QRect(25, 9, 9, 9))
            self.textures['armor_full'] = icons_pm.copy(QRect(34, 9, 9, 9))

            # Hunger
            self.textures['hunger_bg'] = icons_pm.copy(QRect(16, 27, 9, 9))
            self.textures['hunger_full'] = icons_pm.copy(QRect(52, 27, 9, 9))
            self.textures['hunger_half'] = icons_pm.copy(QRect(61, 27, 9, 9))

            # XP Bar
            self.textures['xp_empty'] = icons_pm.copy(QRect(0, 64, 182, 5))
            self.textures['xp_full'] = icons_pm.copy(QRect(0, 69, 182, 5))

            # Air Bubbles
            self.textures['bubble_full'] = icons_pm.copy(QRect(16, 18, 9, 9))
            self.textures['bubble_empty'] = icons_pm.copy(QRect(25, 18, 9, 9))

        if not inv_pm.isNull():
            self.textures['inventory_bg'] = inv_pm

        # Pure transparent Emote / Emoji icon
        emote_path = ASSETS_DIR / "textures" / "ui" / "sidebar_icons" / "emotes.png"
        if emote_path.exists():
            self.textures['icon_emote'] = QPixmap(str(emote_path))

        # Direct loading of standalone icons
        ui_dir = ASSETS_DIR / "textures" / "ui"
        standalone_files = {
            'heart_bg': 'heart_background.png',
            'heart_full': 'heart.png',
            'heart_half': 'heart_half.png',
            'armor_empty': 'armor_empty.png',
            'armor_full': 'armor_full.png',
            'hunger_bg': 'hunger_background.png',
            'hunger_full': 'hunger_full.png',
            'selected_slot': 'selected_hotbar_slot.png',
            'icon_alex': 'icon_alex.png',
            'icon_apple': 'icon_apple.png',
            'icon_pickaxe': 'icon_iron_pickaxe.png',
            'icon_book': 'icon_book_writable.png',
            'icon_crafting': 'icon_crafting.png',
            'slot_helmet': 'empty_armor_slot_helmet.png',
            'slot_chestplate': 'empty_armor_slot_chestplate.png',
            'slot_leggings': 'empty_armor_slot_leggings.png',
            'slot_boots': 'empty_armor_slot_boots.png',
            'slot_shield': 'empty_armor_slot_shield.png',
            'btn_stroke': 'NormalButtonStroke.png',
            'btn_no_stroke': 'NormalButtonNoStroke.png',
            'btn_thin': 'NormalButtonThin.png'
        }

        for key, fname in standalone_files.items():
            if key not in self.textures or self.textures[key].isNull():
                fpath = ui_dir / fname
                if fpath.exists():
                    pm = QPixmap(str(fpath))
                    if not pm.isNull():
                        self.textures[key] = pm

        # Official vanilla Minecraft particle textures (extracted from vanilla client jar)
        part_dir = ASSETS_DIR / "textures" / "particle"
        if part_dir.exists():
            for i in range(8):
                p = part_dir / f"generic_{i}.png"
                if p.exists():
                    pm = QPixmap(str(p))
                    if not pm.isNull():
                        self.textures[f"particle_poof_{i}"] = pm
            for key, fname in (
                ("particle_crit", "critical_hit.png"),
                ("particle_damage", "damage.png"),
                ("particle_heart", "heart.png"),
            ):
                p = part_dir / fname
                if p.exists():
                    pm = QPixmap(str(p))
                    if not pm.isNull():
                        self.textures[key] = pm

        # Crisp custom 16x16 pixel-art Minecraft icons (Emerald, Clock, Player Head)
        self.textures['icon_emerald'] = self._build_pixel_icon(
            (
                ".....OOOOOO.....",
                "....OllGGddO....",
                "...OllGGGGddO...",
                "..OlwwGGGGdddO..",
                "..OlwGGGGGGddO..",
                "..OlGGGGGGdddO..",
                "..OlGGgGGGdddO..",
                "..OlGGggGGdddO..",
                "..OlGGggGGdddO..",
                "..OlGGGGGGdddO..",
                "..OllGGGGddddO..",
                "..OllGGGdddddO..",
                "...OllGGddddO...",
                "....OllGdddO....",
                ".....OOOOOO.....",
                "................",
            ),
            {
                "O": "#0A3A1A", "l": "#8CFF9E", "w": "#DCFFE4",
                "G": "#2AD656", "g": "#17A83E", "d": "#0E7A2C",
            },
        )
        self.textures['icon_clock'] = self._build_pixel_icon(
            (
                "....OOOOOOOO....",
                "...OyyyyyyyyO...",
                "..OyyYYYYYYyyO..",
                ".OyYYbbbbbbYYyO.",
                ".OyYbbssssbbYyO.",
                "OyYbbssSSssbbYyO",
                "OyYbbssSSssbbYyO",
                "OyYbbbbddbbbbYyO",
                "OyYbbddmmddbbYyO",
                "OyYbbddmmddbbYyO",
                ".OyYbbddddbbYyO.",
                ".OyYYbbbbbbYYyO.",
                "..OyyYYYYYYyyO..",
                "...OyyyyyyyyO...",
                "....OOOOOOOO....",
                "................",
            ),
            {
                "O": "#3A2606", "y": "#FBC02D", "Y": "#FFF176",
                "b": "#1B2848", "s": "#5CA8FF", "S": "#FFEB3B",
                "d": "#121A30", "m": "#CFD8DC",
            },
        )
        self.textures['icon_player'] = self._build_pixel_icon(
            (
                ".OOOOOOOOOOOOOO.",
                ".OhhhhhhhhhhhhO.",
                ".OhHhhhhhhhhHhO.",
                ".OhhhhhhhhhhhhO.",
                ".OhhsssssssshhO.",
                ".Ohssssssssssho.",
                ".OssssssssssssO.",
                ".OsWWBBssBBWWsO.",
                ".OsWWBBssBBWWsO.",
                ".OsssssnnnssssO.",
                ".OssssmmmmssssO.",
                ".OssmmssssmmssO.",
                ".OssmmmmmmmmssO.",
                ".OssmmmmmmmmssO.",
                ".OOOOOOOOOOOOOO.",
                "................",
            ),
            {
                "O": "#141414", "h": "#3B2412", "H": "#51331B", "o": "#3B2412",
                "s": "#C89B7B", "W": "#FFFFFF", "B": "#3B49C8",
                "n": "#A47255", "m": "#6B4226",
            },
        )

    @staticmethod
    def _build_pixel_icon(grid, palette) -> QPixmap:
        h = len(grid)
        w = len(grid[0]) if h else 16
        pm = QPixmap(w, h)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for r, row in enumerate(grid):
            for c, ch in enumerate(row):
                col = palette.get(ch)
                if col:
                    p.fillRect(c, r, 1, 1, QColor(col))
        p.end()
        return pm

    def draw_button_bg(self, painter: QPainter, rect: QRect, is_hover=False, is_pressed=False, disabled=False):
        """3-slice authentic Minecraft button renderer from gui.png atlas."""
        if disabled or is_pressed:
            source = self.textures.get('btn_normal')
        elif is_hover:
            source = self.textures.get('btn_disabled')
        else:
            source = self.textures.get('btn_hover')

        if source and not source.isNull():
            w = rect.width()
            h = rect.height()
            half_w = w // 2

            left_src = QRect(0, 0, 100, 20)
            right_src = QRect(100, 0, 100, 20)

            left_dst = QRect(rect.x(), rect.y(), half_w, h)
            right_dst = QRect(rect.x() + half_w, rect.y(), w - half_w, h)

            painter.drawPixmap(left_dst, source, left_src)
            painter.drawPixmap(right_dst, source, right_src)
        else:
            if is_pressed or disabled:
                bg_color = QColor(40, 40, 40)
            elif is_hover:
                bg_color = QColor(160, 160, 160)
            else:
                bg_color = QColor(120, 120, 120)
            painter.fillRect(rect, bg_color)
            painter.setPen(QColor(0, 0, 0))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))


def make_color_swatch_icon(hex_or_special: str | None, size: int = 12) -> QIcon:
    """Builds a crisp pixel color-preview square icon to show left of color names."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    if not hex_or_special or hex_or_special == "off":
        p.fillRect(0, 0, size, size, QColor("#242424"))
        p.setPen(QPen(QColor("#888888"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
        p.setPen(QPen(QColor("#FF5555"), 1))
        p.drawLine(2, size - 3, size - 3, 2)
    elif hex_or_special in ("CYCLE", "rgb_cycle"):
        stripes = ("#FFB8D2", "#9BF6FF", "#FFE082", "#C4FFE4")
        sw = max(1, (size - 2) // len(stripes))
        for i, col in enumerate(stripes):
            x0 = 1 + i * sw
            w = (size - 1 - x0) if i == len(stripes) - 1 else sw
            p.fillRect(x0, 1, max(1, w), size - 2, QColor(col))
        p.setPen(QPen(QColor("#787878"), 1))
        p.drawRect(0, 0, size - 1, size - 1)
    else:
        p.fillRect(1, 1, size - 2, size - 2, QColor(hex_or_special))
        p.setPen(QPen(QColor("#787878"), 1))
        p.drawRect(0, 0, size - 1, size - 1)

    p.end()
    return QIcon(pm)


def make_timer_icon(active: bool = True, size: int = 14) -> QIcon:
    """Builds a crisp Minecraft clock icon for photobooth timer options."""
    base = MCAssets.get().textures.get("icon_clock")
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    if base and not base.isNull():
        if not active:
            p.setOpacity(0.45)
        p.drawPixmap(QRect(0, 0, size, size), base)
        p.setOpacity(1.0)
    if not active:
        p.setPen(QPen(QColor("#FF5555"), 1))
        p.drawLine(2, size - 3, size - 3, 2)
    p.end()
    return QIcon(pm)
