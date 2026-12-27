import cv2
import numpy as np
from PIL import Image, ImageDraw


def get_text_size(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def wrap_name(draw, name, font, max_width):
    words = name.split()
    if not words:
        return []

    lines = []
    current = words[0]
    for word in words[1:]:
        test = current + " " + word
        width, _ = get_text_size(draw, test, font)
        if width <= max_width:
            current = test
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


class MinecraftNametag:
    """Renderer nametag bergaya Minecraft dengan sprite cache berkecepatan tinggi."""

    def __init__(self, font_manager):
        self.font_manager = font_manager
        self.name_cache = {}
        self._sprite_cache = {}
        # Kanvas dummy 1x1 untuk pengukuran bbox teks (bukan 1600x1000 per frame)
        self._measure_img = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        self._measure_draw = ImageDraw.Draw(self._measure_img)

    def _get_lines(self, name, font_size, max_width):
        if len(self.name_cache) > 256:
            self.name_cache.clear()
        key = (name, font_size, max_width)
        cached = self.name_cache.get(key)
        if cached is not None:
            return cached

        font = self.font_manager.get(font_size)
        if font is None:
            return []

        lines = wrap_name(self._measure_draw, name, font, max_width)
        self.name_cache[key] = lines
        return lines

    def _get_tag_sprite(self, name, clean_nim, title_size, max_name_width):
        if len(self._sprite_cache) > 128:
            self._sprite_cache.clear()

        key = (name, clean_nim, title_size, max_name_width)
        cached = self._sprite_cache.get(key)
        if cached is not None:
            return cached

        subtitle_size = max(11, int(title_size * 0.58))
        title_font = self.font_manager.get(title_size)
        subtitle_font = self.font_manager.get(subtitle_size)
        if title_font is None or subtitle_font is None:
            return None

        name_lines = self._get_lines(name, title_size, max_name_width)
        if not name_lines:
            return None

        line_spacing = max(2, int(title_size * 0.08))
        gap = max(5, int(title_size * 0.20))
        padding_x = max(18, int(title_size * 0.70))
        padding_y = max(10, int(title_size * 0.40))

        name_sizes = [get_text_size(self._measure_draw, line, title_font) for line in name_lines]
        name_width = max(w for w, _ in name_sizes)
        name_height = sum(h for _, h in name_sizes) + line_spacing * (len(name_lines) - 1)

        has_nim = bool(clean_nim)
        if has_nim:
            nim_width, nim_height = get_text_size(self._measure_draw, clean_nim, subtitle_font)
            tag_width = max(int(max(name_width, nim_width) + padding_x * 2), 220)
            tag_height = max(int(name_height + gap + nim_height + padding_y * 2), 60)
        else:
            nim_width, nim_height = 0, 0
            tag_width = max(int(name_width + padding_x * 2), 90)
            tag_height = max(int(name_height + padding_y * 2), 32)

        text_image = Image.new("RGBA", (tag_width, tag_height), (0, 0, 0, 0))
        text_draw = ImageDraw.Draw(text_image)

        current_y = padding_y if has_nim else int((tag_height - name_height) / 2)
        for line, (lw, lh) in zip(name_lines, name_sizes):
            text_x = int((tag_width - lw) / 2)
            text_draw.text((text_x + 2, current_y + 2), line, font=title_font, fill=(40, 40, 40, 255))
            text_draw.text((text_x, current_y), line, font=title_font, fill=(255, 255, 255, 255))
            current_y += lh + line_spacing

        if has_nim:
            nim_x = int((tag_width - nim_width) / 2)
            nim_y = current_y + gap
            text_draw.text((nim_x + 2, nim_y + 2), clean_nim, font=subtitle_font, fill=(40, 40, 40, 255))
            text_draw.text((nim_x, nim_y), clean_nim, font=subtitle_font, fill=(255, 255, 255, 255))

        rgba = np.asarray(text_image)
        bgr = rgba[:, :, 2::-1].copy()
        alpha = rgba[:, :, 3]
        mask = alpha > 0
        alpha_f = (alpha[mask].astype(np.float32) / 255.0)[:, None]
        bgr_masked = bgr[mask].astype(np.float32) * alpha_f
        inv_alpha = 1.0 - alpha_f

        sprite = (tag_width, tag_height, mask, bgr_masked, inv_alpha)
        self._sprite_cache[key] = sprite
        return sprite

    def draw(self, frame, face, name, nim):
        bbox_data = face.bbox if hasattr(face, "bbox") else face
        x1, y1, x2, y2 = map(int, bbox_data)

        face_width = max(1, x2 - x1)
        face_height = max(1, y2 - y1)

        # Quantize ke kelipatan 2px agar jitter bbox kecil tidak miss cache
        raw_title = max(18, min(int(face_width * 0.45), 60))
        title_size = (raw_title // 2) * 2
        raw_max_w = max(280, min(int(700 - face_width * 0.65), 650))
        max_name_width = (raw_max_w // 20) * 20

        clean_nim = str(nim).strip() if nim else ""
        sprite = self._get_tag_sprite(name, clean_nim, title_size, max_name_width)
        if sprite is None:
            return frame

        tag_width, tag_height, mask, bgr_masked, inv_alpha = sprite
        frame_height, frame_width = frame.shape[:2]
        if tag_width >= frame_width - 4 or tag_height >= frame_height - 4:
            return frame

        center_x = (x1 + x2) // 2
        tag_bottom = y1 - max(10, int(face_height * 0.15))
        tag_top = max(2, tag_bottom - tag_height)
        tag_left = max(2, min(int(center_x - tag_width / 2), frame_width - tag_width - 2))
        tag_right = tag_left + tag_width
        tag_bottom = tag_top + tag_height

        if tag_bottom >= frame_height:
            tag_bottom = frame_height - 2
            tag_top = tag_bottom - tag_height
            if tag_top < 2:
                return frame

        roi = frame[tag_top:tag_bottom, tag_left:tag_right]
        if roi.shape[0] != tag_height or roi.shape[1] != tag_width:
            return frame

        # Gelapkan background nametag langsung (tanpa zeros_like)
        cv2.convertScaleAbs(roi, dst=roi, alpha=0.75, beta=0)

        # Komposit hanya piksel teks yang tidak transparan
        roi_pixels = roi[mask].astype(np.float32)
        blended = bgr_masked + roi_pixels * inv_alpha
        roi[mask] = np.clip(blended, 0, 255).astype(np.uint8)
        return frame
