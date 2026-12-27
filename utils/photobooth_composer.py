from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
import cv2
import numpy as np

from config import DATABASE_DIR, FONT_DIR


@dataclass(frozen=True)
class PhotoboothLayout:
    key: str
    label: str
    shots: int
    canvas_w: int
    canvas_h: int
    cols: int
    rows: int
    duplicate_strip: bool = False


PHOTOBOOTH_LAYOUTS: Tuple[PhotoboothLayout, ...] = (
    PhotoboothLayout("strip_4", "Strip 4 (1x4)", 4, 600, 1800, 1, 4),
    PhotoboothLayout("strip_3", "Strip 3 (1x3)", 3, 600, 1500, 1, 3),
    PhotoboothLayout("grid_2x2", "Grid 2x2 (4-Shot)", 4, 1200, 1200, 2, 2),
    PhotoboothLayout("print_4x6_2x2", "Print 4x6 (2x2)", 4, 1200, 1800, 2, 2),
    PhotoboothLayout("print_4x6_2x3", "Print 4x6 (2x3)", 6, 1200, 1800, 2, 3),
    PhotoboothLayout("double_strip_4x6", "Double Strip 4x6", 4, 1200, 1800, 1, 4, duplicate_strip=True),
    PhotoboothLayout("grid_3x3", "Grid 3x3 (9-Shot)", 9, 1500, 1500, 3, 3),
    PhotoboothLayout("polaroid_1x1", "Polaroid (1x1)", 1, 1080, 1350, 1, 1),
)

LAYOUTS_BY_KEY = {l.key: l for l in PHOTOBOOTH_LAYOUTS}

PHOTOBOOTH_FLASH_COLORS: Tuple[Tuple[str, str, Optional[str]], ...] = (
    ("off", "Off", None),
    ("white", "White", "#FFFFFF"),
    ("warm_white", "Warm White", "#FFF1D6"),
    ("soft_pink", "Soft Pink", "#FFB8D2"),
    ("peach", "Peach", "#FFD2B3"),
    ("cool_blue", "Cool Blue", "#CBE8FF"),
    ("lavender", "Lavender", "#E0C7FF"),
    ("mint", "Mint", "#C4FFE4"),
    ("sunset_gold", "Sunset Gold", "#FFE082"),
    ("rgb_cycle", "RGB Cycle", "CYCLE"),
)

_RGB_CYCLE_HEX = ("#FFB8D2", "#9BF6FF", "#FFE082", "#E0C7FF", "#C4FFE4")

PHOTOBOOTH_FRAME_THEMES: Tuple[Tuple[str, str, str, str], ...] = (
    ("white", "White", "#F8F8F8", "#2B2B2B"),
    ("obsidian", "Obsidian", "#181818", "#E6E6E6"),
    ("cream", "Cream", "#F6EFE2", "#3A3226"),
    ("pink", "Pastel Pink", "#FCE4EC", "#4A2735"),
    ("slate", "Minecraft Slate", "#2D2D2D", "#FFFF55"),
)

PHOTOBOOTH_BORDER_DECOR: Tuple[Tuple[str, str], ...] = (
    ("none", "Clean"),
    ("creeper", "Creeper Blast"),
    ("pig", "Pig Stitch"),
    ("steve", "Steve Craft"),
    ("enderman", "Ender Void"),
    ("bee", "Honey Bee"),
)

# Authentic 8x8 Minecraft pixel-art sprites shared between high-res PIL export & live Qt preview
MOB_SPRITES: Dict[str, Tuple[Tuple[str, ...], Dict[str, str]]] = {
    "creeper": (
        (
            "gGgGggGg",
            "GggGGgGg",
            "gBBggBBg",
            "gBBggBBg",
            "gggBBggg",
            "ggBBBBgg",
            "ggBBBBgg",
            "ggBggBgg",
        ),
        {"g": "#4CAF50", "G": "#388E3C", "B": "#111111"},
    ),
    "tnt": (
        (
            "rRrRrRrR",
            "RrRrRrRr",
            "WWWWWWWW",
            "WBWBWBWW",
            "WBBWBBWW",
            "WWWWWWWW",
            "rRrRrRrR",
            "RrRrRrRr",
        ),
        {"r": "#D32F2F", "R": "#B71C1C", "W": "#F5F5F5", "B": "#1B1B1B"},
    ),
    "pig": (
        (
            "pppppppp",
            "pPppppPp",
            "pppppppp",
            "BWppppWB",
            "ppSSSSpp",
            "ppDSDSpp",
            "ppSSSSpp",
            "pppppppp",
        ),
        {"p": "#F4A7B9", "P": "#E58DA3", "B": "#1B1B1B", "W": "#FFFFFF", "S": "#F7BFD0", "D": "#B85C74"},
    ),
    "pig_snout": (
        (
            "........",
            ".PPPPPP.",
            "PssssssP",
            "PsDDsDDs",
            "PsDDsDDs",
            "PssssssP",
            ".PPPPPP.",
            "........",
        ),
        {"P": "#D97C94", "s": "#F7BFD0", "D": "#8A364B"},
    ),
    "heart": (
        (
            "........",
            ".RR..RR.",
            "RppRRppR",
            "RppppppR",
            ".RppppR.",
            "..RppR..",
            "...RR...",
            "........",
        ),
        {"R": "#B71C1C", "p": "#FF5252"},
    ),
    "steve": (
        (
            "hhhhhhhh",
            "hhhhhhhh",
            "hssssssh",
            "ssssssss",
            "sWBssBWs",
            "sssnnnss",
            "ssmmmmss",
            "ssmmmmss",
        ),
        {"h": "#3B2412", "s": "#C89B7B", "W": "#FFFFFF", "B": "#3B49C8", "n": "#A47255", "m": "#6B4226"},
    ),
    "pickaxe": (
        (
            "..CCCC..",
            ".CccccC.",
            "Cc..wCc.",
            "....w.C.",
            "...w....",
            "..w.....",
            ".w......",
            "w.......",
        ),
        {"C": "#00ACC1", "c": "#55FFFF", "w": "#795548"},
    ),
    "sword": (
        (
            "......CC",
            ".....CcC",
            "....CcC.",
            ".ggCcC..",
            "..gCg...",
            ".w.gg...",
            "w.......",
            "........",
        ),
        {"C": "#00ACC1", "c": "#84FFFF", "g": "#00695C", "w": "#6D4C41"},
    ),
    "enderman": (
        (
            "dddddddd",
            "dDddddDd",
            "dddddddd",
            "dddddddd",
            "mPMddMPm",
            "dddddddd",
            "dDddddDd",
            "dddddddd",
        ),
        {"d": "#141414", "D": "#242424", "m": "#C84BFF", "M": "#C84BFF", "P": "#F6C4FF"},
    ),
    "ender_eyes": (
        (
            "........",
            "........",
            "dddddddd",
            "mPMddMPm",
            "mPMddMPm",
            "dddddddd",
            "........",
            "........",
        ),
        {"d": "#16101C", "m": "#B83BFF", "M": "#B83BFF", "P": "#FCE0FF"},
    ),
    "bee": (
        (
            "..ww.ww.",
            ".yyyyyy.",
            "yBBbyyBy",
            "yBBbyyBy",
            "yyyyBByy",
            ".yyyyyy.",
            "..y..y..",
            "........",
        ),
        {"y": "#EDC343", "B": "#302B37", "b": "#7CC9D1", "w": "#E6F7FF"},
    ),
    "flower": (
        (
            "..rrrr..",
            ".rRyyRr.",
            ".rRyyRr.",
            "..rrrr..",
            "...gg...",
            "..gGgg..",
            "...gg...",
            "..gggg..",
        ),
        {"r": "#EF5350", "R": "#C62828", "y": "#FFEE58", "g": "#4CAF50", "G": "#2E7D32"},
    ),
}


def resolve_flash_hex(flash_key: str, shot_index: int = 0) -> Optional[str]:
    for key, _, val in PHOTOBOOTH_FLASH_COLORS:
        if key == flash_key:
            if val == "CYCLE":
                return _RGB_CYCLE_HEX[shot_index % len(_RGB_CYCLE_HEX)]
            return val
    return "#FFFFFF"


def _load_caption_font(size: int):
    from PIL import ImageFont

    if FONT_DIR.exists():
        for p in FONT_DIR.iterdir():
            if p.suffix.lower() in (".ttf", ".otf"):
                try:
                    return ImageFont.truetype(str(p), size)
                except Exception:
                    pass
    return ImageFont.load_default()


def _draw_mob_sprite_pil(draw: Any, sprite_key: str, x: int, y: int, size: int):
    spec = MOB_SPRITES.get(sprite_key)
    if not spec or size < 6:
        return
    grid, pal = spec
    cell = size / 8.0
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            col = pal.get(ch)
            if col:
                x0 = int(round(x + c * cell))
                y0 = int(round(y + r * cell))
                x1 = int(round(x + (c + 1) * cell))
                y1 = int(round(y + (r + 1) * cell))
                draw.rectangle([x0, y0, max(x0, x1 - 1), max(y0, y1 - 1)], fill=col)


def draw_border_decor(
    border_key: str,
    rx: int,
    ry: int,
    rw: int,
    rh: int,
    pad: int,
    footer_h: int,
    fill_rect: Callable[[int, int, int, int, str], None],
    draw_sprite: Callable[[str, int, int, int], None],
) -> None:
    """
    Shared unique border renderer for BOTH high-res PIL output and Qt live preview.
    Every border variant has its own distinct motif, layout geometry, and accent positions.
    """
    if not border_key or border_key == "none":
        return

    u = max(2, int(round(rw * 0.015)))  # Base pixel unit scaled to region width
    isz = max(8, int(round(rw * 0.095)))

    if border_key == "creeper":
        # 1) CREEPER BLAST: staggered green pixel-camo side strips + TNT top-right + Creeper bottom-left
        blk = max(3, int(pad * 0.34))
        step = max(blk * 2, int(rh * 0.085))
        colors = ("#4CAF50", "#388E3C", "#2E7D32", "#66BB6A")
        idx = 0
        for yy in range(ry + pad, ry + rh - footer_h, step):
            col_l = colors[idx % len(colors)]
            col_r = colors[(idx + 2) % len(colors)]
            off_l = 0 if (idx % 2 == 0) else max(1, blk // 2)
            off_r = max(1, blk // 2) if (idx % 2 == 0) else 0
            fill_rect(rx + max(1, off_l), yy, blk, blk, col_l)
            fill_rect(rx + rw - blk - max(1, off_r), yy + blk // 2, blk, blk, col_r)
            idx += 1

        # Top-left pixel gunpowder sparks
        for sx, sy, col in ((0.06, 0.018, "#4CAF50"), (0.11, 0.025, "#1B1B1B"), (0.08, 0.036, "#81C784")):
            fill_rect(rx + int(rw * sx), ry + int(rh * sy), u * 2, u * 2, col)

        # TNT block stamped top-right
        tnt_sz = max(8, int(isz * 0.92))
        draw_sprite("tnt", rx + rw - tnt_sz - max(2, u * 2), ry + max(2, (pad - tnt_sz) // 2), tnt_sz)

        # Big Creeper face peeking bottom-left in footer
        cr_sz = max(10, int(isz * 1.15))
        fy = ry + rh - footer_h + max(1, (footer_h - cr_sz) // 2)
        draw_sprite("creeper", rx + max(2, int(pad * 0.5)), fy, cr_sz)

    elif border_key == "pig":
        # 2) PIG STITCH: pastel pink dashed perimeter stitch + centered top snout + hearts + bottom-right pig
        inset = max(2, int(pad * 0.28))
        dash = max(3, u * 3)
        gap = max(2, u * 2)
        thick = max(1, u)
        # Top & bottom horizontal stitches
        for xx in range(rx + inset, rx + rw - inset - dash, dash + gap):
            fill_rect(xx, ry + inset, dash, thick, "#F48FB1")
            fill_rect(xx, ry + rh - inset - thick, dash, thick, "#F48FB1")
        # Left & right vertical stitches
        for yy in range(ry + inset, ry + rh - inset - dash, dash + gap):
            fill_rect(rx + inset, yy, thick, dash, "#F48FB1")
            fill_rect(rx + rw - inset - thick, yy, thick, dash, "#F48FB1")

        # Pig snout badge centered in top header
        sn_sz = max(9, int(isz * 1.02))
        draw_sprite("pig_snout", rx + (rw - sn_sz) // 2, ry + max(1, (pad - sn_sz) // 2), sn_sz)

        # Small floating heart top-left
        h_sz = max(7, int(isz * 0.72))
        draw_sprite("heart", rx + max(2, int(pad * 0.45)), ry + max(2, (pad - h_sz) // 2), h_sz)

        # Pig face tucked bottom-right in footer
        pg_sz = max(10, int(isz * 1.08))
        fy = ry + rh - footer_h + max(1, (footer_h - pg_sz) // 2)
        draw_sprite("pig", rx + rw - pg_sz - max(2, int(pad * 0.55)), fy, pg_sz)

    elif border_key == "steve":
        # 3) STEVE CRAFT: chunky L-shaped oak & cyan corner brackets + mid-edge tools + top-right Steve badge
        arm = max(6, int(rw * 0.11))
        th = max(2, int(u * 1.6))
        m = max(2, int(pad * 0.25))
        # Oak outer L-corners + cyan inner pixel studs
        corners = (
            (rx + m, ry + m, 1, 1),
            (rx + rw - m, ry + m, -1, 1),
            (rx + m, ry + rh - m, 1, -1),
            (rx + rw - m, ry + rh - m, -1, -1),
        )
        for cx, cy, dx, dy in corners:
            hx = cx if dx > 0 else cx - arm
            hy = cy if dy > 0 else cy - th
            vx = cx if dx > 0 else cx - th
            vy = cy if dy > 0 else cy - arm
            fill_rect(hx, hy, arm, th, "#8D6E63")
            fill_rect(vx, vy, th, arm, "#6D4C41")
            # Cyan diamond stud on corner joint
            sx = cx if dx > 0 else cx - th
            sy = cy if dy > 0 else cy - th
            fill_rect(sx, sy, th, th, "#55FFFF")

        # Steve face at top-left beside header
        st_sz = max(9, int(isz * 1.0))
        draw_sprite("steve", rx + max(3, int(pad * 0.65)), ry + max(2, (pad - st_sz) // 2), st_sz)

        # Pickaxe on mid-left edge, Sword on mid-right edge
        tool_sz = max(8, int(isz * 0.90))
        mid_y = ry + pad + max(0, (rh - pad - footer_h - tool_sz) // 2)
        draw_sprite("pickaxe", rx + max(1, (pad - tool_sz) // 2), mid_y - tool_sz // 2, tool_sz)
        draw_sprite("sword", rx + rw - tool_sz - max(1, (pad - tool_sz) // 2), mid_y + tool_sz // 2, tool_sz)

    elif border_key == "enderman":
        # 4) ENDER VOID: obsidian/magenta vertical pinstripes + diagonal glowing eyes + asymmetric ender particles
        line_w = max(1, u)
        m1 = max(2, int(pad * 0.24))
        m2 = m1 + line_w + max(1, u)
        top_y = ry + pad
        bar_h = max(8, rh - pad - footer_h)
        fill_rect(rx + m1, top_y, line_w, bar_h, "#22122E")
        fill_rect(rx + m2, top_y, max(1, line_w // 2), bar_h, "#C84BFF")
        fill_rect(rx + rw - m1 - line_w, top_y, line_w, bar_h, "#22122E")
        fill_rect(rx + rw - m2 - max(1, line_w // 2), top_y, max(1, line_w // 2), bar_h, "#C84BFF")

        # Diagonal glowing Enderman eyes: top-left & bottom-right
        ey_sz = max(9, int(isz * 1.05))
        draw_sprite("ender_eyes", rx + max(3, int(pad * 0.55)), ry + max(2, (pad - ey_sz) // 2), ey_sz)
        fy = ry + rh - footer_h + max(1, (footer_h - ey_sz) // 2)
        draw_sprite("ender_eyes", rx + rw - ey_sz - max(3, int(pad * 0.55)), fy, ey_sz)

        # Scattered glowing magenta teleport pixels (top-right & bottom-left diagonal!)
        ps = max(2, int(u * 1.6))
        particles = (
            (0.84, 0.018, "#E040FB"),
            (0.90, 0.032, "#F6C4FF"),
            (0.78, 0.036, "#9C27B0"),
            (0.08, 0.905, "#E040FB"),
            (0.14, 0.925, "#F6C4FF"),
            (0.11, 0.955, "#AA00FF"),
        )
        for px_f, py_f, col in particles:
            fill_rect(rx + int(rw * px_f), ry + int(rh * py_f), ps, ps, col)

    elif border_key == "bee":
        # 5) HONEY BEE: golden honeycomb drip top bar + flying bee top-right with curved trail + flowers along bottom
        drip_w = max(3, int(rw * 0.055))
        drip_pattern = (0.36, 0.58, 0.28, 0.68, 0.42, 0.52, 0.30, 0.62)
        for i, x_pos in enumerate(range(rx, rx + rw, drip_w)):
            dh = max(2, int(pad * drip_pattern[i % len(drip_pattern)]))
            col = "#FFB300" if i % 2 == 0 else "#FFD54F"
            fill_rect(x_pos, ry, min(drip_w, rx + rw - x_pos), dh, col)

        # Dotted flight trail across top-left leading to flying bee at top-right
        dot = max(2, u)
        for i in range(5):
            dx = rx + int(rw * (0.14 + i * 0.11))
            dy = ry + max(2, int(pad * (0.45 + (0.18 if i % 2 == 0 else -0.10))))
            fill_rect(dx, dy, dot * 2, dot, "#5D4037")

        bee_sz = max(10, int(isz * 1.08))
        draw_sprite("bee", rx + rw - bee_sz - max(3, int(pad * 0.45)), ry + max(2, int(pad * 0.15)), bee_sz)

        # Flowers planted at bottom-left & bottom-right corners
        fl_sz = max(9, int(isz * 0.95))
        fy = ry + rh - fl_sz - max(2, u * 2)
        draw_sprite("flower", rx + max(3, int(pad * 0.45)), fy, fl_sz)
        draw_sprite("flower", rx + rw - fl_sz - max(3, int(pad * 0.45)), fy, fl_sz)


def _center_crop_resize_rgb(frame_bgr: np.ndarray, target_w: int, target_h: int) -> Any:
    from PIL import Image

    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    fh, fw = rgb.shape[:2]
    target_ar = target_w / float(max(1, target_h))
    src_ar = fw / float(max(1, fh))

    if src_ar > target_ar:
        crop_w = max(1, int(round(fh * target_ar)))
        x0 = (fw - crop_w) // 2
        cropped = rgb[:, x0:x0 + crop_w]
    else:
        crop_h = max(1, int(round(fw / target_ar)))
        y0 = (fh - crop_h) // 2
        cropped = rgb[y0:y0 + crop_h, :]

    img = Image.fromarray(cropped)
    return img.resize((target_w, target_h), Image.Resampling.LANCZOS)


def render_photobooth_image(
    frames_bgr: List[np.ndarray],
    layout_key: str = "strip_4",
    frame_theme_key: str = "white",
    border_key: str = "none",
) -> Any:
    """Renders captured BGR frames into an in-memory PIL Image (does NOT write to disk)."""
    from PIL import Image, ImageDraw

    layout = LAYOUTS_BY_KEY.get(layout_key, PHOTOBOOTH_LAYOUTS[0])
    bg_hex, text_hex = "#F8F8F8", "#2B2B2B"
    for k, _, bg, fg in PHOTOBOOTH_FRAME_THEMES:
        if k == frame_theme_key:
            bg_hex, text_hex = bg, fg
            break

    canvas = Image.new("RGB", (layout.canvas_w, layout.canvas_h), bg_hex)
    draw = ImageDraw.Draw(canvas)

    def _fill_rect_pil(x: int, y: int, w: int, h: int, color_hex: str):
        if w > 0 and h > 0:
            draw.rectangle([x, y, x + w - 1, y + h - 1], fill=color_hex)

    def _draw_sprite_pil(sprite_key: str, x: int, y: int, size: int):
        _draw_mob_sprite_pil(draw, sprite_key, x, y, size)

    def _draw_strip_region(x_off: int, region_w: int):
        has_decor = border_key not in ("", "none")
        pad = max(36 if has_decor else 24, int(region_w * (0.088 if has_decor else 0.055)))
        gap = max(16, int(region_w * 0.032))
        footer_h = max(126, int(layout.canvas_h * 0.118)) if layout.key != "polaroid_1x1" else int(layout.canvas_h * 0.21)

        avail_w = region_w - pad * 2 - gap * (layout.cols - 1)
        avail_h = layout.canvas_h - pad - footer_h - gap * (layout.rows - 1)
        cell_w = max(64, avail_w // layout.cols)
        cell_h = max(64, avail_h // layout.rows)

        total_w = cell_w * layout.cols + gap * (layout.cols - 1)
        start_x = x_off + (region_w - total_w) // 2
        start_y = pad

        for idx in range(layout.shots):
            r = idx // layout.cols
            c = idx % layout.cols
            frame = frames_bgr[idx] if idx < len(frames_bgr) else frames_bgr[-1]
            tile = _center_crop_resize_rgb(frame, cell_w, cell_h)
            px = start_x + c * (cell_w + gap)
            py = start_y + r * (cell_h + gap)
            canvas.paste(tile, (px, py))

        # Unique per-variant Minecraft border artwork
        draw_border_decor(
            border_key,
            x_off,
            0,
            region_w,
            layout.canvas_h,
            pad,
            footer_h,
            _fill_rect_pil,
            _draw_sprite_pil,
        )

        # Crisp footer stamp
        stamp_font = _load_caption_font(max(20, int(region_w * 0.036)))
        stamp = f"MINEFACE · {datetime.now().strftime('%d %b %Y')}"
        bbox = draw.textbbox((0, 0), stamp, font=stamp_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = x_off + (region_w - tw) // 2
        ty = layout.canvas_h - footer_h + (footer_h - th) // 2 - 4
        draw.text((tx, ty), stamp, fill=text_hex, font=stamp_font)

    if layout.duplicate_strip:
        half_w = layout.canvas_w // 2
        _draw_strip_region(0, half_w)
        _draw_strip_region(half_w, layout.canvas_w - half_w)
        for y in range(20, layout.canvas_h - 20, 22):
            draw.line([(half_w, y), (half_w, min(layout.canvas_h - 20, y + 10))], fill="#999999", width=2)
    else:
        _draw_strip_region(0, layout.canvas_w)

    return canvas


def save_photobooth_image(
    image: Any,
    layout_key: str = "strip_4",
    output_dir: Optional[Path] = None,
) -> Path:
    """Saves a rendered photobooth PIL Image to disk when the user explicitly clicks Save."""
    layout = LAYOUTS_BY_KEY.get(layout_key, PHOTOBOOTH_LAYOUTS[0])
    out_dir = Path(output_dir) if output_dir else (Path(DATABASE_DIR) / "photobooth")
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"mineface_{layout.key}_{ts}.png"
    image.save(str(out_path), format="PNG")
    return out_path


def compose_photobooth(
    frames_bgr: List[np.ndarray],
    layout_key: str = "strip_4",
    frame_theme_key: str = "white",
    border_key: str = "none",
    output_dir: Optional[Path] = None,
) -> Path:
    """Composes and saves a photobooth PNG in one step."""
    canvas = render_photobooth_image(
        frames_bgr,
        layout_key=layout_key,
        frame_theme_key=frame_theme_key,
        border_key=border_key,
    )
    return save_photobooth_image(canvas, layout_key=layout_key, output_dir=output_dir)


# ============================================================
# REAL-TIME LIVE FRAMED MULTI-CAMERA COMPOSITOR (<1ms/frame)
# ============================================================

_LIVE_TEMPLATE_CACHE: Dict[Tuple[str, str, str], Tuple[np.ndarray, List[Tuple[int, int, int, int]]]] = {}


def _build_live_frame_template(
    layout_key: str,
    frame_theme_key: str,
    border_key: str,
) -> Tuple[np.ndarray, List[Tuple[int, int, int, int]]]:
    """Builds & caches a fast live-resolution BGR frame template + slot rects for 1/3/4/6/8/9 live cams."""
    cache_key = (layout_key, frame_theme_key, border_key)
    cached = _LIVE_TEMPLATE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    from PIL import Image, ImageDraw

    layout = LAYOUTS_BY_KEY.get(layout_key, PHOTOBOOTH_LAYOUTS[0])
    bg_hex, text_hex = "#F8F8F8", "#2B2B2B"
    for k, _, bg, fg in PHOTOBOOTH_FRAME_THEMES:
        if k == frame_theme_key:
            bg_hex, text_hex = bg, fg
            break

    max_dim = 720.0
    scale = min(1.0, max_dim / float(max(layout.canvas_w, layout.canvas_h)))
    cw = max(200, int(round(layout.canvas_w * scale)))
    ch = max(200, int(round(layout.canvas_h * scale)))

    canvas = Image.new("RGB", (cw, ch), bg_hex)
    draw = ImageDraw.Draw(canvas)
    slots: List[Tuple[int, int, int, int]] = []

    def _fill_rect_pil(x: int, y: int, w: int, h: int, color_hex: str):
        if w > 0 and h > 0:
            draw.rectangle([x, y, x + w - 1, y + h - 1], fill=color_hex)

    def _draw_sprite_pil(sprite_key: str, x: int, y: int, size: int):
        _draw_mob_sprite_pil(draw, sprite_key, x, y, size)

    def _register_region(x_off: int, region_w: int):
        has_decor = border_key not in ("", "none")
        pad = max(14 if has_decor else 10, int(region_w * (0.088 if has_decor else 0.055)))
        gap = max(6, int(region_w * 0.032))
        footer_h = max(48, int(ch * 0.118)) if layout.key != "polaroid_1x1" else int(ch * 0.21)

        avail_w = region_w - pad * 2 - gap * (layout.cols - 1)
        avail_h = ch - pad - footer_h - gap * (layout.rows - 1)
        cell_w = max(32, avail_w // layout.cols)
        cell_h = max(32, avail_h // layout.rows)

        total_w = cell_w * layout.cols + gap * (layout.cols - 1)
        start_x = x_off + (region_w - total_w) // 2
        start_y = pad

        for idx in range(layout.shots):
            r = idx // layout.cols
            c = idx % layout.cols
            px = start_x + c * (cell_w + gap)
            py = start_y + r * (cell_h + gap)
            slots.append((px, py, cell_w, cell_h))

        draw_border_decor(
            border_key,
            x_off,
            0,
            region_w,
            ch,
            pad,
            footer_h,
            _fill_rect_pil,
            _draw_sprite_pil,
        )

        stamp_font = _load_caption_font(max(11, int(region_w * 0.052)))
        stamp = "MINEFACE"
        bbox = draw.textbbox((0, 0), stamp, font=stamp_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = x_off + (region_w - tw) // 2
        ty = ch - footer_h + (footer_h - th) // 2 - 2
        draw.text((tx, ty), stamp, fill=text_hex, font=stamp_font)

    if layout.duplicate_strip:
        half_w = cw // 2
        _register_region(0, half_w)
        _register_region(half_w, cw - half_w)
        for y in range(10, ch - 10, 12):
            draw.line([(half_w, y), (half_w, min(ch - 10, y + 6))], fill="#999999", width=1)
    else:
        _register_region(0, cw)

    template_bgr = cv2.cvtColor(np.array(canvas, dtype=np.uint8), cv2.COLOR_RGB2BGR)
    if len(_LIVE_TEMPLATE_CACHE) >= 16:
        _LIVE_TEMPLATE_CACHE.clear()
    _LIVE_TEMPLATE_CACHE[cache_key] = (template_bgr, slots)
    return template_bgr, slots


def render_live_framed_camera(
    frame_bgr: np.ndarray,
    layout_key: str,
    frame_theme_key: str = "white",
    border_key: str = "creeper",
) -> np.ndarray:
    """Tiles the live camera frame into all slots of a Photobooth layout with frame & mob border (<1ms)."""
    if frame_bgr is None or not layout_key or layout_key == "off":
        return frame_bgr

    template_bgr, slots = _build_live_frame_template(layout_key, frame_theme_key, border_key)
    if not slots:
        return frame_bgr

    out = template_bgr.copy()
    fh, fw = frame_bgr.shape[:2]
    _, _, cell_w, cell_h = slots[0]
    target_ar = cell_w / float(max(1, cell_h))
    src_ar = fw / float(max(1, fh))

    if src_ar > target_ar:
        crop_w = max(1, int(round(fh * target_ar)))
        x0 = (fw - crop_w) // 2
        cropped = frame_bgr[:, x0:x0 + crop_w]
    else:
        crop_h = max(1, int(round(fw / target_ar)))
        y0 = (fh - crop_h) // 2
        cropped = frame_bgr[y0:y0 + crop_h, :]

    interp = cv2.INTER_AREA if (cropped.shape[1] > cell_w or cropped.shape[0] > cell_h) else cv2.INTER_LINEAR
    tile = cv2.resize(cropped, (cell_w, cell_h), interpolation=interp)

    for px, py, w, h in slots:
        if w == cell_w and h == cell_h:
            out[py:py + h, px:px + w] = tile
        else:
            out[py:py + h, px:px + w] = cv2.resize(cropped, (w, h), interpolation=interp)

    return out


def map_tags_to_live_frame(
    src_shape: Tuple[int, int],
    nametags: List[dict],
    layout_key: str,
    frame_theme_key: str = "white",
    border_key: str = "creeper",
) -> List[dict]:
    """Maps live face hitboxes into every tiled slot so players can be hit in ANY multi-cam slot."""
    if not nametags or not layout_key or layout_key == "off":
        return []
    _, slots = _build_live_frame_template(layout_key, frame_theme_key, border_key)
    if not slots:
        return []

    fh, fw = src_shape[:2]
    if fw <= 0 or fh <= 0:
        return []

    _, _, cell_w, cell_h = slots[0]
    target_ar = cell_w / float(max(1, cell_h))
    src_ar = fw / float(max(1, fh))

    if src_ar > target_ar:
        crop_w = max(1, int(round(fh * target_ar)))
        x0, y0 = (fw - crop_w) // 2, 0
        crop_h = fh
    else:
        crop_h = max(1, int(round(fw / target_ar)))
        x0, y0 = 0, (fh - crop_h) // 2
        crop_w = fw

    mapped: List[dict] = []
    for px, py, w, h in slots:
        sx = w / float(max(1, crop_w))
        sy = h / float(max(1, crop_h))
        for tag in nametags:
            bbox = tag.get("bbox")
            if bbox is None:
                continue
            bx1 = px + max(0.0, min(float(w), (float(bbox[0]) - x0) * sx))
            by1 = py + max(0.0, min(float(h), (float(bbox[1]) - y0) * sy))
            bx2 = px + max(0.0, min(float(w), (float(bbox[2]) - x0) * sx))
            by2 = py + max(0.0, min(float(h), (float(bbox[3]) - y0) * sy))
            if (bx2 - bx1) >= 6.0 and (by2 - by1) >= 6.0:
                mapped.append({
                    "track_id": tag["track_id"],
                    "bbox": [bx1, by1, bx2, by2],
                    "name": tag.get("name", ""),
                    "nim": tag.get("nim"),
                    "hidden_label": True,
                    "body_mask": None,
                })
    return mapped
