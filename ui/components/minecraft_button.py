"""
Komponen Tombol Khas Minecraft (ui/components/minecraft_button.py).
Menyediakan MinecraftButton (3-slice GUI box) dan MinecraftIconButton (HUD icon).
"""

from pathlib import Path
from PySide6.QtWidgets import QPushButton, QWidget, QSizePolicy
from PySide6.QtGui import QPainter, QColor, QFont, QPen, QPixmap
from PySide6.QtCore import Qt, QRect, Signal

from config import ASSETS_DIR
from ui.mc_assets import MCAssets, get_mc_font, draw_mc_text
from utils.sound_manager import SoundManager


class MinecraftButton(QPushButton):
    """Tombol kustom dengan tekstur asli 3-slice Minecraft Vanilla gui.png."""
    def __init__(self, text="", width=340, height=34, parent=None):
        super().__init__(text, parent)
        self.setFixedSize(width, height)
        self.mc_assets = MCAssets.get()
        self.mc_font = get_mc_font(10, bold=True)
        self.setFont(self.mc_font)
        self.keyboard_focused = False
        self.clicked.connect(lambda: SoundManager.get().play_click())

    def set_fluid_width(self, height: int | None = None):
        """Allows layout managers to stretch/shrink width cleanly without clipping on narrow windows."""
        h = int(height) if height is not None else self.height()
        self.setMinimumSize(44, h)
        self.setMaximumSize(16777215, h)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        rect = self.rect()
        has_focus = self.hasFocus() or self.keyboard_focused
        is_hover = self.underMouse() or has_focus
        is_pressed = self.isDown()
        is_disabled = not self.isEnabled()

        # 1. Gambar background tombol 3-slice Minecraft
        self.mc_assets.draw_button_bg(painter, rect, is_hover=is_hover, is_pressed=is_pressed, disabled=is_disabled)

        # Gambar garis batas fokus keyboard berwarna putih
        if has_focus and not is_pressed:
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawRect(rect.adjusted(1, 1, -2, -2))

        # 2. Gambar teks dengan efek bayangan Minecraft (auto-fit font on narrow buttons)
        text = self.text()
        if text:
            font = self.mc_font
            avail_w = max(20, rect.width() - 10)
            for pt in (10, 9, 8, 7):
                cand = get_mc_font(pt, bold=True)
                painter.setFont(cand)
                if painter.fontMetrics().horizontalAdvance(text) <= avail_w or pt == 7:
                    font = cand
                    break
            painter.setFont(font)
            if is_disabled or is_pressed:
                text_color = QColor(140, 140, 140)
                shadow_color = QColor(30, 30, 30)
            elif is_hover:
                text_color = QColor(255, 255, 160)  # Kuning cerah saat hover/fokus
                shadow_color = QColor(63, 63, 20)
            else:
                text_color = QColor(224, 224, 224)  # Putih default
                shadow_color = QColor(63, 63, 63)

            draw_mc_text(
                painter,
                text,
                rect,
                align=Qt.AlignmentFlag.AlignCenter,
                color=text_color,
                shadow_color=shadow_color,
                shadow_offset=2
            )

        painter.end()


class MinecraftIconButton(QPushButton):
    """Tombol icon HUD Minecraft Bedrock (Icon murni tanpa background box)."""
    def __init__(self, icon_type="menu", parent=None):
        super().__init__(parent)
        self.icon_type = icon_type
        # Ukuran dasar dari gui.png adalah 18x18, kita skalakan 2x agar proporsional
        self.scale_factor = 2
        self.base_size = 18
        self.setFixedSize(self.base_size * self.scale_factor, self.base_size * self.scale_factor)

        self.mc_assets = MCAssets.get()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.clicked.connect(lambda: SoundManager.get().play_click())

        # Ekstrak (crop) ikon spesifik dari gui.png dan cache ukuran scaled
        self.icon_pixmap = self._crop_icon_from_gui()
        self._scaled_normal = None
        self._scaled_pressed = None
        if self.icon_pixmap and not self.icon_pixmap.isNull():
            normal_sz = self.base_size * self.scale_factor
            pressed_sz = int(15 * self.scale_factor)
            self._scaled_normal = self.icon_pixmap.scaled(
                normal_sz, normal_sz,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            self._scaled_pressed = self.icon_pixmap.scaled(
                pressed_sz, pressed_sz,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )

    def _crop_icon_from_gui(self):
        gui_pm = self.mc_assets.textures.get('gui')
        if not gui_pm or gui_pm.isNull():
            gui_path = str(Path(ASSETS_DIR) / "textures" / "gui" / "gui.png")
            gui_pm = QPixmap(gui_path)

        if gui_pm and not gui_pm.isNull():
            if self.icon_type == "emote":
                return gui_pm.copy(236, 46, 18, 18)  # Crop Emoji (18x18)
            elif self.icon_type == "chat":
                return gui_pm.copy(200, 82, 18, 18)  # Crop Chat (18x18)
            elif self.icon_type == "menu":
                return gui_pm.copy(200, 64, 18, 18)  # Crop Hamburger Menu (18x18)
        if self.icon_type == "photobooth":
            return self._build_pixel_camera_icon()
        return None

    @staticmethod
    def _build_pixel_camera_icon() -> QPixmap:
        """Crisp 18x18 Minecraft Bedrock-style pixel camera icon matching gui.png top HUD icons."""
        grid = [
            "..................",
            "..................",
            "......######......",
            ".....#WWWWWW#.....",
            "..####WW##WW####..",
            ".#WWWWWWWWWWWWWW#.",
            ".#WGGGGGGGGGGGGW#.",
            ".#WG####GG##GGGW#.",
            ".#WG#WW#GGGGGGGW#.",
            ".#WG#W##G####GGW#.",
            ".#WG####G#WW#GGW#.",
            ".#WGGGGG#W##W#GW#.",
            ".#WGGGGG#WWWW#GW#.",
            ".#WGGGGGG####GGW#.",
            ".#WWWWWWWWWWWWWW#.",
            "..##############..",
            "..................",
            "..................",
        ]
        pm = QPixmap(18, 18)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pal = {
            "#": QColor(42, 42, 42, 235),
            "W": QColor(235, 235, 235, 255),
            "G": QColor(150, 150, 150, 235),
        }
        for y, row in enumerate(grid):
            for x, ch in enumerate(row):
                col = pal.get(ch)
                if col is not None:
                    p.fillRect(x, y, 1, 1, col)
        p.end()
        return pm

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        rect = self.rect()
        is_hover = self.underMouse()
        is_pressed = self.isDown()

        scaled = self._scaled_pressed if is_pressed else self._scaled_normal

        if scaled and not scaled.isNull():
            ix = (rect.width() - scaled.width()) // 2
            iy = (rect.height() - scaled.height()) // 2

            if is_pressed:
                painter.setOpacity(0.65)
            elif is_hover:
                painter.setOpacity(1.0)
            else:
                painter.setOpacity(0.85)

            painter.drawPixmap(ix, iy, scaled)
        else:
            self._draw_fallback_icon(painter, rect)

        painter.end()

    def _draw_fallback_icon(self, painter, rect):
        if self.icon_type == "menu":
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawLine(3, 4, 14, 4)
            painter.drawLine(3, 8, 14, 8)
            painter.drawLine(3, 12, 14, 12)
        elif self.icon_type == "chat":
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawRect(2, 2, 13, 9)
            painter.drawLine(4, 11, 2, 14)
        elif self.icon_type == "emote":
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawEllipse(2, 2, 13, 13)


class MinecraftSlider(QWidget):
    """Slider bergaya Minecraft Vanilla (seperti Volume Adjust di Options)."""

    value_changed = Signal(int)

    def __init__(self, label: str, value: int = 100, width: int = 260, height: int = 28, parent=None):
        super().__init__(parent)
        self.label = label
        self._value = max(0, min(100, int(value)))
        self._dragging = False
        self.mc_assets = MCAssets.get()
        self.mc_font = get_mc_font(9, bold=True)
        self.setFixedSize(width, height)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

    def set_fluid_width(self, height: int | None = None):
        """Allows layout managers to size slider width cleanly to viewport without right-edge clipping."""
        h = int(height) if height is not None else self.height()
        self.setMinimumSize(80, h)
        self.setMaximumSize(16777215, h)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def value(self) -> int:
        return self._value

    def set_value(self, value: int, emit_signal: bool = False):
        clamped = max(0, min(100, int(value)))
        if clamped != self._value:
            self._value = clamped
            self.update()
            if emit_signal:
                self.value_changed.emit(self._value)

    def _value_from_x(self, x: float) -> int:
        knob_w = 16
        usable = max(1, self.width() - knob_w)
        ratio = (x - knob_w / 2.0) / usable
        return max(0, min(100, int(round(ratio * 100))))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._dragging = True
            self.set_value(self._value_from_x(event.position().x()), emit_signal=True)
            self.update()

    def mouseMoveEvent(self, event):
        if self._dragging and self.isEnabled():
            self.set_value(self._value_from_x(event.position().x()), emit_signal=True)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            SoundManager.get().play_click()
            self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def keyPressEvent(self, event):
        if not self.isEnabled():
            super().keyPressEvent(event)
            return
        if event.key() == Qt.Key.Key_Left:
            self.set_value(self._value - 5, emit_signal=True)
            return
        if event.key() == Qt.Key.Key_Right:
            self.set_value(self._value + 5, emit_signal=True)
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        rect = self.rect()
        enabled = self.isEnabled()
        hovered = (self.underMouse() or self._dragging or self.hasFocus()) and enabled

        # 1. Track gelap khas slider Minecraft (menggunakan tekstur disabled/trough)
        self.mc_assets.draw_button_bg(painter, rect, is_hover=False, is_pressed=True, disabled=True)

        # 2. Knob geser 16px (seperti slider Volume Minecraft)
        knob_w = 16
        usable = max(0, rect.width() - knob_w)
        knob_x = int(round((self._value / 100.0) * usable))
        knob_rect = QRect(knob_x, rect.y(), knob_w, rect.height())
        self.mc_assets.draw_button_bg(painter, knob_rect, is_hover=hovered, is_pressed=False, disabled=not enabled)

        if self.hasFocus() and enabled:
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.drawRect(rect.adjusted(1, 1, -2, -2))

        # 3. Label teks di tengah (e.g., "Flash: 100%" / "Brightness: 60%")
        val_text = "OFF" if self._value == 0 else f"{self._value}%"
        display_text = f"{self.label}: {val_text}"
        painter.setFont(self.mc_font)
        if not enabled:
            fg, sh = QColor(140, 140, 140), QColor(30, 30, 30)
        elif hovered:
            fg, sh = QColor(255, 255, 160), QColor(63, 63, 20)
        else:
            fg, sh = QColor(224, 224, 224), QColor(63, 63, 63)

        draw_mc_text(
            painter,
            display_text,
            rect,
            align=Qt.AlignmentFlag.AlignCenter,
            color=fg,
            shadow_color=sh,
            shadow_offset=2,
        )
        painter.end()
