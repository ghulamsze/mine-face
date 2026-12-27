"""
Real-time Photobooth & Live Camera filters:
- Minecraft AR: Pig Face, Vanilla Diamond/Netherite/Golden Helmets, Steve Classic,
  Ender Aura, Creeper Hood, Axolotl Frills (soft IG fade blush), Honey Bee.
- Studio & Cinematic Photo: Kodak Film, Soft Dreamy, Cyber Neon, Golden Hour,
  B&W Noir, Retro VHS, 8-Bit Arcade, Nether Ember.

All textures, LUTs, and vignette masks are lazily loaded and cached (<2ms/frame at 640x480).
"""

import math
import time
from typing import Dict, Optional, Sequence, Tuple
import cv2
import numpy as np

from config import ASSETS_DIR


PHOTOBOOTH_FILTERS: Tuple[Tuple[str, str], ...] = (
    ("none", "None"),
    ("pig_face", "Pig Face"),
    ("diamond_helmet", "Diamond Helmet"),
    ("netherite_helmet", "Netherite Helmet"),
    ("golden_helmet", "Golden Helmet"),
    ("enderman_eyes", "Ender Aura"),
    ("creeper_mask", "Creeper Hood"),
    ("axolotl_cute", "Axolotl Frills"),
    ("bee_flower", "Honey Bee"),
    ("warm_film", "Kodak Film"),
    ("dreamy_glow", "Soft Dreamy"),
    ("cyber_neon", "Cyber Neon"),
    ("golden_hour", "Golden Hour"),
    ("bw_noir", "B&W Noir"),
    ("retro_vhs", "Retro VHS"),
    ("pixel_8bit", "8-Bit Arcade"),
    ("nether_glow", "Nether Ember"),
)


_SPRITE_CACHE: Dict[str, np.ndarray] = {}
_LUT_CACHE: Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
_VIGNETTE_CACHE: Dict[Tuple[int, int, int], np.ndarray] = {}
_BEE_SMOOTH_POS: Dict[int, Tuple[float, float]] = {}


def _hex_to_bgr(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b, g, r)


def _build_sprite_rgba(grid: Sequence[str], palette: Dict[str, str]) -> np.ndarray:
    """Builds a crisp HxWx4 BGRA pixel-art sprite where '.' or space is transparent."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            col = palette.get(ch)
            if col:
                b, g, rr = _hex_to_bgr(col)
                arr[r, c] = (b, g, rr, 255)
    return arr


def _load_vanilla_helmet_bgra(material: str) -> np.ndarray:
    """Loads official vanilla Minecraft humanoid armor PNG and extracts the front-worn helmet UV."""
    path = ASSETS_DIR / "textures" / "armor" / f"{material}_humanoid.png"
    if path.exists():
        img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if img is not None and img.ndim == 3 and img.shape[2] == 4 and img.shape[0] >= 16 and img.shape[1] >= 18:
            # Official vanilla 64x32 humanoid UV:
            # Top bevel [6:8, 8:16] + 1px left/right temple wrap + 8px front visor [8:16, 7:17]
            crop = img[6:16, 7:17].copy()
            # Keep crown corners clean (top bevel comes only from cols 1..8)
            crop[0:2, 0] = 0
            crop[0:2, 9] = 0
            # Trim fully transparent bottom rows (diamond/gold have 7 active rows; netherite has 10 with cheek guards)
            nz_rows = np.where(crop[:, :, 3].max(axis=1) > 0)[0]
            if nz_rows.size > 0:
                crop = crop[: int(nz_rows[-1]) + 1, :, :]
            return np.ascontiguousarray(crop)
    return np.zeros((1, 1, 4), dtype=np.uint8)


def _load_vanilla_bee_3d_bgra(wing_phase: float = 0.0) -> np.ndarray:
    """Renders an authentic 3/4 isometric Minecraft Bee directly from official vanilla bee.png pixels.

    Uses a FIXED canvas frame across all wing_phase values (-1.0..+1.0) so the body NEVER jumps vertically
    when the wings flap!
    """
    path = ASSETS_DIR / "textures" / "entity" / "bee.png"
    if not path.exists():
        return np.zeros((1, 1, 4), dtype=np.uint8)
    tex = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if tex is None or tex.ndim != 3 or tex.shape[2] != 4 or tex.shape[0] < 32 or tex.shape[1] < 32:
        return np.zeros((1, 1, 4), dtype=np.uint8)

    # Official vanilla Minecraft Bee entity UV slices:
    front = tex[10:17, 10:17].copy()    # 7x7 iconic Bee face with cyan eyes
    side = tex[10:17, 17:27].copy()     # 7x10 yellow/black striped side
    top = tex[0:10, 10:17].copy()       # 10x7 yellow/black striped top
    wing_l = tex[24:30, 15:22].copy()   # 6x7 official vanilla wing
    wing_r = tex[18:24, 8:15].copy()    # 6x7 official vanilla wing

    # Fixed 64x72 transparent canvas (never cropped per-frame -> zero body bounce!)
    s = 4
    canvas = np.zeros((64, 72, 4), dtype=np.uint8)
    fx0, fy0 = 12, 26  # Front face top-left anchor (7*4 = 28x28)

    def _paint_quad(src_rgba: np.ndarray, dst_pts: np.ndarray, shade: float = 1.0):
        sh, sw = src_rgba.shape[:2]
        src_pts = np.array([[0, 0], [sw, 0], [sw, sh], [0, sh]], dtype=np.float32)
        M = cv2.getPerspectiveTransform(src_pts, dst_pts.astype(np.float32))
        warped = cv2.warpPerspective(
            src_rgba,
            M,
            (canvas.shape[1], canvas.shape[0]),
            flags=cv2.INTER_NEAREST,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0, 0),
        )
        mask = warped[:, :, 3] > 20
        if not np.any(mask):
            return
        if shade < 0.99:
            rgb = np.clip(warped[:, :, :3].astype(np.float32) * shade, 0, 255).astype(np.uint8)
            warped[:, :, :3] = rgb
        a = (warped[:, :, 3:4].astype(np.float32) / 255.0)
        dst_a = (canvas[:, :, 3:4].astype(np.float32) / 255.0)
        out_rgb = warped[:, :, :3].astype(np.float32) * a + canvas[:, :, :3].astype(np.float32) * (1.0 - a)
        out_a = np.clip(a + dst_a * (1.0 - a), 0.0, 1.0)
        canvas[mask, :3] = np.clip(out_rgb[mask], 0, 255).astype(np.uint8)
        canvas[mask, 3] = np.clip(out_a[mask, 0] * 255.0, 0, 255).astype(np.uint8)

    fw_px, fh_px = 7 * s, 7 * s
    dx, dy = 22, -10

    # Smooth wing offset from continuous wing_phase in [-1.0, +1.0]
    w_dy = int(round(-6.0 + wing_phase * 4.5))
    w2_dy = int(round(-1.0 + wing_phase * 5.0))

    # 1. Back wing (behind top body)
    _paint_quad(
        wing_r,
        np.array([
            [fx0 + 18, fy0 - 16 + w_dy],
            [fx0 + 40, fy0 - 20 + w_dy],
            [fx0 + 36, fy0 - 4],
            [fx0 + 14, fy0 - 2],
        ]),
        shade=0.92,
    )

    # 2. Tiny vanilla dangling legs beneath body
    leg_col = (46, 34, 48, 255)
    for lx, ly in ((fx0 + 14, fy0 + fh_px - 1), (fx0 + 26, fy0 + fh_px - 5), (fx0 + 36, fy0 + fh_px - 9)):
        canvas[ly:ly + 6, lx:lx + 3] = leg_col

    # 3. Top striped face
    _paint_quad(
        top,
        np.array([
            [fx0 + dx, fy0 + dy],
            [fx0 + fw_px + dx, fy0 + dy],
            [fx0 + fw_px, fy0],
            [fx0, fy0],
        ]),
        shade=1.0,
    )

    # 4. Right striped side face
    _paint_quad(
        side,
        np.array([
            [fx0 + fw_px, fy0],
            [fx0 + fw_px + dx, fy0 + dy],
            [fx0 + fw_px + dx, fy0 + fh_px + dy],
            [fx0 + fw_px, fy0 + fh_px],
        ]),
        shade=0.84,
    )

    # 5. Front iconic vanilla Bee face
    _paint_quad(
        front,
        np.array([
            [fx0, fy0],
            [fx0 + fw_px, fy0],
            [fx0 + fw_px, fy0 + fh_px],
            [fx0, fy0 + fh_px],
        ]),
        shade=1.0,
    )

    # 6. Official vanilla dark feelers/antennae sticking out front of face
    canvas[fy0 + 4:fy0 + 8, fx0 - 8:fx0] = leg_col
    canvas[fy0 + 8:fy0 + 12, fx0 + 6:fx0 + 10] = leg_col
    canvas[fy0 + 4:fy0 + 8, fx0 + 2:fx0 + 10] = leg_col

    # 7. Front flapping vanilla wing
    _paint_quad(
        wing_l,
        np.array([
            [fx0 + 16, fy0 - 8 + w2_dy],
            [fx0 + 46, fy0 - 12 + w2_dy],
            [fx0 + 42, fy0 + 2 + max(0, w2_dy // 2)],
            [fx0 + 18, fy0 + 2],
        ]),
        shade=1.0,
    )

    return np.ascontiguousarray(canvas)


def _get_sprite(name: str) -> np.ndarray:
    spr = _SPRITE_CACHE.get(name)
    if spr is not None:
        return spr

    if name == "vanilla_diamond_helmet":
        spr = _load_vanilla_helmet_bgra("diamond")
    elif name == "vanilla_netherite_helmet":
        spr = _load_vanilla_helmet_bgra("netherite")
    elif name == "vanilla_gold_helmet":
        spr = _load_vanilla_helmet_bgra("gold")
    elif name == "pig_snout":
        spr = _build_sprite_rgba(
            (
                ".PPPPPP.",
                "PssssssP",
                "PsDDsDDs",
                "PsDDsDDs",
                "PssssssP",
                ".PPPPPP.",
            ),
            {"P": "#D97C94", "s": "#F7BFD0", "D": "#8A364B"},
        )
    elif name == "pig_ear_l":
        spr = _build_sprite_rgba(
            (
                ".PPP.",
                "PpppP",
                "PpddP",
                "PppdP",
                "PPPP.",
            ),
            {"P": "#D97C94", "p": "#F4A7B9", "d": "#E0889F"},
        )
    elif name == "pig_ear_r":
        spr = np.ascontiguousarray(_get_sprite("pig_ear_l")[:, ::-1, :])
    elif name == "creeper_hood":
        spr = _build_sprite_rgba(
            (
                "..GGGGGGGGGGGG..",
                ".GgLgGgGgGgGgGD.",
                "GgLgGBBggBBgGgGD",
                "GgGgGBBggBBgGgGD",
                "GgGgggBBBBgggGgD",
                "GgGgggBBBBgggGgD",
                "GgGgGGBggBGgGgGD",
                "GgGD..........DG",
                "GgGD..........DG",
                ".GG............G",
            ),
            {"G": "#256328", "D": "#327D36", "g": "#52B755", "L": "#79D97B", "B": "#111111"},
        )
    elif name == "axolotl_gill_l":
        spr = _build_sprite_rgba(
            (
                ".PP......",
                "PllP.....",
                ".PPllP...",
                "....PP...",
                "PP..PllP.",
                "PllPPllPP",
                ".PPPPPP..",
                "...PllP..",
                ".PPllP...",
                "PllPP....",
                ".PP......",
            ),
            {"P": "#D94C8F", "l": "#FF8FC5"},
        )
    elif name == "axolotl_gill_r":
        spr = np.ascontiguousarray(_get_sprite("axolotl_gill_l")[:, ::-1, :])
    elif name == "flower_crown":
        spr = _build_sprite_rgba(
            (
                "....RR....YY....WW....RR....",
                "...RrrR..YyyY..WyyW..RrrR...",
                ".ggRRRRggYYYYggWWWWggRRRRgg.",
                "gLLggggLLggggLLggggLLggggLLg",
                ".gg....gg....gg....gg....gg.",
            ),
            {
                "R": "#D32F2F",
                "r": "#FF6659",
                "Y": "#FBC02D",
                "y": "#FFF176",
                "W": "#FFFFFF",
                "g": "#388E3C",
                "L": "#76D275",
            },
        )
    elif name.startswith("vanilla_bee_"):
        idx = int(name.rsplit("_", 1)[-1])
        phases = (-1.0, -0.5, 0.0, 0.5, 1.0, 0.5, 0.0, -0.5)
        spr = _load_vanilla_bee_3d_bgra(wing_phase=phases[idx % len(phases)])
    elif name == "ender_crown":
        spr = _build_sprite_rgba(
            (
                "....M......M....",
                "...MmM....MmM...",
                "M..mPm....mPm..M",
                "mM.KKM.MM.MKK.Mm",
                "KKmKKKmPPmKKKmKK",
                ".KKKKKKKKKKKKKK.",
            ),
            {"K": "#1A1224", "M": "#9C27B0", "m": "#D55EFF", "P": "#FCE4FF"},
        )
    else:
        spr = np.zeros((1, 1, 4), dtype=np.uint8)

    _SPRITE_CACHE[name] = spr
    return spr


def _blit_bgra(
    frame: np.ndarray,
    sprite_bgra: np.ndarray,
    x: int,
    y: int,
    w: int,
    h: int,
    opacity: float = 1.0,
    smooth: bool = False,
) -> None:
    """Alpha-blended BGRA blit safely clipped to frame bounds."""
    if w <= 1 or h <= 1 or sprite_bgra is None or sprite_bgra.size == 0:
        return
    fh, fw = frame.shape[:2]
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(fw, x + w), min(fh, y + h)
    if x1 >= x2 or y1 >= y2:
        return

    interp = cv2.INTER_LINEAR if smooth else cv2.INTER_NEAREST
    scaled = cv2.resize(sprite_bgra, (w, h), interpolation=interp)
    sx1, sy1 = x1 - x, y1 - y
    sx2, sy2 = sx1 + (x2 - x1), sy1 + (y2 - y1)
    patch = scaled[sy1:sy2, sx1:sx2]

    alpha_u8 = patch[:, :, 3]
    if not np.any(alpha_u8):
        return

    roi = frame[y1:y2, x1:x2]
    if not smooth and opacity >= 0.99 and np.all((alpha_u8 == 0) | (alpha_u8 == 255)):
        mask = alpha_u8 > 0
        roi[mask] = patch[:, :, :3][mask]
        return

    a = (alpha_u8.astype(np.float32) * (opacity / 255.0))[:, :, None]
    blended = roi.astype(np.float32) * (1.0 - a) + patch[:, :, :3].astype(np.float32) * a
    frame[y1:y2, x1:x2] = np.clip(blended, 0, 255).astype(np.uint8)


def _draw_soft_glow_dot(
    frame: np.ndarray,
    cx: int,
    cy: int,
    radius: int,
    bgr: Tuple[int, int, int],
    strength: float = 0.75,
) -> None:
    """Fast additive soft radial glow dot."""
    if radius <= 0:
        return
    fh, fw = frame.shape[:2]
    r = max(2, int(radius))
    x1, y1 = max(0, cx - r), max(0, cy - r)
    x2, y2 = min(fw, cx + r + 1), min(fh, cy + r + 1)
    if x1 >= x2 or y1 >= y2:
        return

    yy, xx = np.ogrid[y1 - cy:y2 - cy, x1 - cx:x2 - cx]
    dist2 = (xx * xx + yy * yy).astype(np.float32) / float(r * r)
    falloff = np.clip(1.0 - dist2, 0.0, 1.0) ** 2 * strength
    roi = frame[y1:y2, x1:x2].astype(np.float32)
    col = np.array(bgr, dtype=np.float32)[None, None, :]
    frame[y1:y2, x1:x2] = np.clip(roi + col * falloff[:, :, None], 0, 255).astype(np.uint8)


def _draw_sparkle_star(
    frame: np.ndarray,
    cx: int,
    cy: int,
    arm: int,
    bgr: Tuple[int, int, int],
    strength: float = 0.9,
) -> None:
    """Crisp 4-point star sparkle with soft center glow."""
    _draw_soft_glow_dot(frame, cx, cy, max(3, arm), bgr, strength * 0.55)
    fh, fw = frame.shape[:2]
    if 0 <= cx < fw and 0 <= cy < fh:
        cv2.line(frame, (max(0, cx - arm), cy), (min(fw - 1, cx + arm), cy), bgr, 1, cv2.LINE_AA)
        cv2.line(frame, (cx, max(0, cy - arm)), (cx, min(fh - 1, cy + arm)), bgr, 1, cv2.LINE_AA)


def _get_vignette_mask(fh: int, fw: int, strength_pct: int) -> np.ndarray:
    key = (fh, fw, strength_pct)
    mask = _VIGNETTE_CACHE.get(key)
    if mask is None:
        yy = np.linspace(-1.0, 1.0, fh, dtype=np.float32)[:, None]
        xx = np.linspace(-1.0, 1.0, fw, dtype=np.float32)[None, :]
        r2 = xx * xx + yy * yy
        s = strength_pct / 100.0
        mask = np.clip(1.0 - np.maximum(0.0, r2 - 0.35) * s, 0.25, 1.0)[:, :, None]
        if len(_VIGNETTE_CACHE) > 12:
            _VIGNETTE_CACHE.clear()
        _VIGNETTE_CACHE[key] = mask
    return mask


def _apply_lut_bgr(frame: np.ndarray, key: str, b_curve, g_curve, r_curve) -> None:
    luts = _LUT_CACHE.get(key)
    if luts is None:
        x = np.arange(256, dtype=np.float32) / 255.0
        lut_b = np.clip(b_curve(x) * 255.0, 0, 255).astype(np.uint8)
        lut_g = np.clip(g_curve(x) * 255.0, 0, 255).astype(np.uint8)
        lut_r = np.clip(r_curve(x) * 255.0, 0, 255).astype(np.uint8)
        luts = (lut_b, lut_g, lut_r)
        _LUT_CACHE[key] = luts
    frame[:, :, 0] = cv2.LUT(frame[:, :, 0], luts[0])
    frame[:, :, 1] = cv2.LUT(frame[:, :, 1], luts[1])
    frame[:, :, 2] = cv2.LUT(frame[:, :, 2], luts[2])


def _draw_ig_fade_blush(
    frame: np.ndarray,
    x1: float,
    y1: float,
    bw: float,
    bh: float,
    bgr: Tuple[int, int, int] = (165, 128, 252),
    strength: float = 0.24,
) -> None:
    """Instagram-style ultra-soft feathered horizontal cheek-and-nose-bridge flush (zero round circles)."""
    fh, fw = frame.shape[:2]
    cx = x1 + bw * 0.5
    cy = y1 + bh * 0.54

    rx = max(12.0, bw * 0.44)
    ry = max(8.0, bh * 0.16)
    bx1 = max(0, int(cx - rx * 1.35))
    by1 = max(0, int(cy - ry * 1.45))
    bx2 = min(fw, int(cx + rx * 1.35) + 1)
    by2 = min(fh, int(cy + ry * 1.45) + 1)
    if bx1 >= bx2 or by1 >= by2:
        return

    yy, xx = np.mgrid[by1:by2, bx1:bx2].astype(np.float32)
    # Wide twin Gaussian plumes under both eyes that melt seamlessly across the nose bridge
    lx = (xx - (cx - bw * 0.23)) / (bw * 0.22)
    rx_g = (xx - (cx + bw * 0.23)) / (bw * 0.22)
    ny = (yy - cy) / (bh * 0.115)
    bridge_x = (xx - cx) / (bw * 0.26)
    bridge_y = (yy - (cy - bh * 0.02)) / (bh * 0.085)

    left_plume = np.exp(-0.5 * (lx * lx + ny * ny))
    right_plume = np.exp(-0.5 * (rx_g * rx_g + ny * ny))
    nose_bridge = 0.48 * np.exp(-0.5 * (bridge_x * bridge_x + bridge_y * bridge_y))

    alpha = np.clip(np.maximum(np.maximum(left_plume, right_plume), nose_bridge), 0.0, 1.0) * strength
    roi = frame[by1:by2, bx1:bx2].astype(np.float32)
    col = np.array(bgr, dtype=np.float32)[None, None, :]
    frame[by1:by2, bx1:bx2] = np.clip(
        roi * (1.0 - alpha[:, :, None]) + col * alpha[:, :, None],
        0,
        255,
    ).astype(np.uint8)


# ============================================================
# 1. MINECRAFT FACE & VANILLA HELMET AR FILTERS
# ============================================================

def _apply_pig_face(frame: np.ndarray, bboxes: Sequence[Sequence[float]]) -> None:
    fh, fw = frame.shape[:2]
    ear_l = _get_sprite("pig_ear_l")
    ear_r = _get_sprite("pig_ear_r")
    snout = _get_sprite("pig_snout")

    for box in bboxes:
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
        bw, bh = max(24.0, x2 - x1), max(24.0, y2 - y1)
        cx = (x1 + x2) * 0.5

        cheek_r = max(4, int(bw * 0.09))
        cheek_y = int(y1 + bh * 0.57)
        for ch_x in (int(x1 + bw * 0.20), int(x2 - bw * 0.20)):
            rx1, ry1 = max(0, ch_x - cheek_r), max(0, cheek_y - cheek_r // 2)
            rx2, ry2 = min(fw, ch_x + cheek_r), min(fh, cheek_y + cheek_r // 2)
            if rx2 > rx1 and ry2 > ry1:
                roi = frame[ry1:ry2, rx1:rx2].astype(np.float32)
                pink = np.array([185.0, 145.0, 245.0], dtype=np.float32)
                frame[ry1:ry2, rx1:rx2] = np.clip(roi * 0.55 + pink * 0.45, 0, 255).astype(np.uint8)

        ear_w = int(bw * 0.36)
        ear_h = int(bh * 0.30)
        ear_y = int(y1 - ear_h * 0.58)
        _blit_bgra(frame, ear_l, int(x1 - ear_w * 0.12), ear_y, ear_w, ear_h)
        _blit_bgra(frame, ear_r, int(x2 - ear_w * 0.88), ear_y, ear_w, ear_h)

        snout_w = int(bw * 0.46)
        snout_h = int(bh * 0.28)
        _blit_bgra(frame, snout, int(cx - snout_w * 0.5), int(y1 + bh * 0.46), snout_w, snout_h)


def _apply_vanilla_helmet(
    frame: np.ndarray,
    bboxes: Sequence[Sequence[float]],
    sprite_key: str,
    has_cheek_guards: bool = False,
) -> None:
    """Renders pure official vanilla Minecraft helmet texture ONLY (no chestplate, no shiny stars)."""
    helmet = _get_sprite(sprite_key)
    if helmet.shape[0] <= 1 or helmet.shape[1] <= 1:
        return
    sh, sw = helmet.shape[:2]
    aspect = float(sh) / float(sw)

    for box in bboxes:
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
        bw, bh = max(24.0, x2 - x1), max(24.0, y2 - y1)
        cx = (x1 + x2) * 0.5

        hw = int(bw * 1.42)
        hh = max(16, int(round(hw * aspect)))
        hx0 = int(cx - hw * 0.5)
        # Align visor opening cleanly right over eye-line (~38% down face)
        hy0 = int(y1 - hh * (0.34 if has_cheek_guards else 0.52))
        _blit_bgra(frame, helmet, hx0, hy0, hw, hh)


def _apply_ender_aura(frame: np.ndarray, bboxes: Sequence[Sequence[float]]) -> None:
    """Obsidian vignette + floating Ender Crown + drifting purple Ender particles (no eye overlay)."""
    fh, fw = frame.shape[:2]
    vig = _get_vignette_mask(fh, fw, 62)
    arr = frame.astype(np.float32) * vig
    arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.04 + 6.0, 0, 255)
    arr[:, :, 1] = np.clip(arr[:, :, 1] * 0.94, 0, 255)
    arr[:, :, 2] = np.clip(arr[:, :, 2] * 1.02 + 4.0, 0, 255)
    frame[:] = arr.astype(np.uint8)

    crown = _get_sprite("ender_crown")
    t = time.monotonic()

    for box in bboxes:
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
        bw, bh = max(24.0, x2 - x1), max(24.0, y2 - y1)
        cx = (x1 + x2) * 0.5

        # Sleek floating Ender Crown above head
        cw = int(bw * 1.08)
        ch = int(bh * 0.38)
        bob = int(math.sin(t * 2.4) * max(2.0, bh * 0.025))
        _blit_bgra(frame, crown, int(cx - cw * 0.5), int(y1 - ch * 0.85) + bob, cw, ch)

        # Animated drifting Ender portal particles with soft bloom
        orbit_specs = (
            (-0.78, -0.22, 1.8, (255, 75, 210)),
            (0.76, -0.28, 2.2, (245, 130, 255)),
            (-0.68, 0.38, 1.5, (215, 55, 235)),
            (0.72, 0.28, 2.0, (255, 150, 245)),
            (-0.48, -0.58, 2.5, (230, 90, 255)),
            (0.52, -0.54, 1.9, (255, 200, 255)),
            (-0.84, 0.72, 1.7, (205, 65, 230)),
            (0.84, 0.66, 2.1, (255, 120, 240)),
        )
        p_sz = max(3, int(bw * 0.042))
        for i, (ox, oy, spd, col) in enumerate(orbit_specs):
            drift_y = math.sin(t * spd + i * 1.1) * bh * 0.07
            drift_x = math.cos(t * spd * 0.7 + i) * bw * 0.04
            px = int(cx + ox * bw + drift_x)
            py = int(y1 + bh * 0.5 + oy * bh + drift_y)
            _draw_soft_glow_dot(frame, px, py, p_sz * 3, col, strength=0.52)
            if 0 <= px - p_sz // 2 and px + p_sz // 2 < fw and 0 <= py - p_sz // 2 and py + p_sz // 2 < fh:
                frame[py - p_sz // 2:py + p_sz // 2 + 1, px - p_sz // 2:px + p_sz // 2 + 1] = col


def _apply_creeper_hood(frame: np.ndarray, bboxes: Sequence[Sequence[float]]) -> None:
    hood = _get_sprite("creeper_hood")
    t = time.monotonic()

    for box in bboxes:
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
        bw, bh = max(24.0, x2 - x1), max(24.0, y2 - y1)
        cx = (x1 + x2) * 0.5

        hw = int(bw * 1.42)
        hh = int(bh * 0.90)
        _blit_bgra(frame, hood, int(cx - hw * 0.5), int(y1 - hh * 0.58), hw, hh)

        for i, (ox, oy) in enumerate(((-0.76, -0.35), (0.76, -0.25))):
            pulse = 0.5 + 0.5 * math.sin(t * 2.5 + i * 2.1)
            _draw_sparkle_star(
                frame,
                int(cx + ox * bw),
                int(y1 + bh * 0.5 + oy * bh),
                max(3, int(bw * 0.06 * pulse)),
                (110, 255, 120),
                0.75 * pulse,
            )


def _apply_axolotl_cute(frame: np.ndarray, bboxes: Sequence[Sequence[float]]) -> None:
    _apply_lut_bgr(
        frame,
        "axolotl_pastel_soft",
        lambda x: np.clip(x * 0.99 + 0.012, 0.0, 1.0),
        lambda x: np.clip(x * 0.99 + 0.008, 0.0, 1.0),
        lambda x: np.clip(x * 1.01 + 0.014, 0.0, 1.0),
    )
    gill_l = _get_sprite("axolotl_gill_l")
    gill_r = _get_sprite("axolotl_gill_r")
    t = time.monotonic()

    for box in bboxes:
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
        bw, bh = max(24.0, x2 - x1), max(24.0, y2 - y1)
        cx = (x1 + x2) * 0.5

        # Subtle low-opacity IG-style feathered blush fade (natural, never overly pink)
        _draw_ig_fade_blush(frame, x1, y1, bw, bh, bgr=(172, 146, 240), strength=0.12)

        gw = int(bw * 0.42)
        gh = int(bh * 0.58)
        gy = int(y1 + bh * 0.02)
        wiggle = int(math.sin(t * 3.0) * max(1.5, bh * 0.015))
        _blit_bgra(frame, gill_l, int(x1 - gw * 0.82), gy + wiggle, gw, gh)
        _blit_bgra(frame, gill_r, int(x2 - gw * 0.18), gy - wiggle, gw, gh)

        for i, (ox, oy) in enumerate(((-0.72, -0.42), (0.74, -0.36), (0.66, 0.18))):
            by = int(y1 + bh * 0.5 + oy * bh - ((t * 18 + i * 11) % 16))
            bx = int(cx + ox * bw)
            r = max(3, int(bw * (0.032 if i != 2 else 0.024)))
            cv2.circle(frame, (bx, by), r, (255, 235, 190), 1, cv2.LINE_AA)
            _draw_soft_glow_dot(frame, bx - 1, by - 1, max(2, r), (255, 245, 220), 0.45)


def _apply_bee_flower(frame: np.ndarray, bboxes: Sequence[Sequence[float]]) -> None:
    _apply_lut_bgr(
        frame,
        "honey_warm",
        lambda x: np.clip(x * 0.93, 0.0, 1.0),
        lambda x: np.clip(x * 1.01 + 0.015, 0.0, 1.0),
        lambda x: np.clip(x * 1.05 + 0.025, 0.0, 1.0),
    )
    crown = _get_sprite("flower_crown")
    t = time.monotonic()
    # Smooth 8-phase sinusoidal wing-flutter on a fixed canvas (zero body jump!)
    wing_idx = int((t * 16.0) % 8)
    bee = _get_sprite(f"vanilla_bee_{wing_idx}")

    for idx, box in enumerate(bboxes):
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
        bw, bh = max(24.0, x2 - x1), max(24.0, y2 - y1)
        cx = (x1 + x2) * 0.5

        cw = int(bw * 1.32)
        ch = int(bh * 0.28)
        _blit_bgra(frame, crown, int(cx - cw * 0.5), int(y1 - ch * 0.58), cw, ch)

        if bee.shape[0] > 1 and bee.shape[1] > 1:
            bw_spr = int(bw * 0.58)
            bh_spr = max(16, int(round(bw_spr * (bee.shape[0] / float(bee.shape[1])))))
            # Smooth figure-8 hover with EMA position damping (no jitter, no shiny stars)
            target_x = x2 + bw * 0.02 + math.sin(t * 1.8) * bw * 0.075
            target_y = y1 - bh * 0.26 + math.sin(t * 3.6) * bh * 0.055
            prev = _BEE_SMOOTH_POS.get(idx)
            if prev is None:
                sx, sy = target_x, target_y
            else:
                sx = prev[0] + (target_x - prev[0]) * 0.22
                sy = prev[1] + (target_y - prev[1]) * 0.22
            _BEE_SMOOTH_POS[idx] = (sx, sy)
            _blit_bgra(frame, bee, int(round(sx)), int(round(sy)), bw_spr, bh_spr)


# ============================================================
# 2. CINEMATIC & STUDIO PHOTO FILTERS (NON-PIXEL)
# ============================================================

def _apply_kodak_film(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    _apply_lut_bgr(
        frame,
        "kodak_film",
        lambda x: 0.045 + 0.87 * (x ** 1.06),
        lambda x: 0.025 + 0.95 * (x ** 0.96),
        lambda x: 0.030 + 0.99 * (x ** 0.90),
    )
    vig = _get_vignette_mask(fh, fw, 32)
    arr = frame.astype(np.float32) * vig
    leak_w = max(16, fw // 5)
    grad = np.linspace(1.0, 0.0, leak_w, dtype=np.float32)[None, :, None]
    leak_col = np.array([14.0, 32.0, 58.0], dtype=np.float32)[None, None, :]
    arr[:, :leak_w] += grad * leak_col
    frame[:] = np.clip(arr, 0, 255).astype(np.uint8)


def _apply_dreamy_glow(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    small = cv2.resize(frame, (max(32, fw // 4), max(32, fh // 4)), interpolation=cv2.INTER_AREA)
    bright = np.clip(small.astype(np.float32) - 95.0, 0.0, 255.0) * 1.45
    blurred = cv2.GaussianBlur(bright.astype(np.uint8), (11, 11), 0)
    bloom = cv2.resize(blurred, (fw, fh), interpolation=cv2.INTER_LINEAR)

    _apply_lut_bgr(
        frame,
        "dreamy_pastel",
        lambda x: 0.03 + 0.95 * (x ** 0.96),
        lambda x: 0.02 + 0.96 * (x ** 0.95),
        lambda x: 0.035 + 0.96 * (x ** 0.93),
    )
    frame[:] = np.clip(frame.astype(np.float32) * 0.94 + bloom.astype(np.float32) * 0.42, 0, 255).astype(np.uint8)

    t = time.monotonic()
    for i, (fx, fy) in enumerate(((0.14, 0.16), (0.86, 0.20), (0.18, 0.78), (0.84, 0.76))):
        pulse = 0.4 + 0.6 * abs(math.sin(t * 2.1 + i * 1.4))
        _draw_sparkle_star(frame, int(fw * fx), int(fh * fy), int(7 * pulse) + 2, (255, 248, 240), 0.75 * pulse)


def _apply_cyber_neon(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    _apply_lut_bgr(
        frame,
        "cyber_neon",
        lambda x: np.clip(0.10 + 0.98 * (x ** 0.85), 0.0, 1.0),
        lambda x: np.clip(0.02 + 0.88 * (3 * x * x - 2 * x * x * x), 0.0, 1.0),
        lambda x: np.clip((x ** 1.18) * 1.15 + 0.02, 0.0, 1.0),
    )
    vig = _get_vignette_mask(fh, fw, 45)
    frame[:] = np.clip(frame.astype(np.float32) * vig, 0, 255).astype(np.uint8)


def _apply_golden_hour(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    _apply_lut_bgr(
        frame,
        "golden_hour",
        lambda x: np.clip(x * 0.82, 0.0, 1.0),
        lambda x: np.clip(0.02 + 0.99 * (x ** 0.94), 0.0, 1.0),
        lambda x: np.clip(0.04 + 1.04 * (x ** 0.86), 0.0, 1.0),
    )
    yy = np.linspace(1.0, 0.0, fh, dtype=np.float32)[:, None]
    xx = np.linspace(1.0, 0.0, fw, dtype=np.float32)[None, :]
    flare = np.clip((xx * 0.65 + yy * 0.65 - 0.35), 0.0, 1.0) ** 2
    sun = np.array([15.0, 48.0, 82.0], dtype=np.float32)[None, None, :]
    frame[:] = np.clip(frame.astype(np.float32) + flare[:, :, None] * sun, 0, 255).astype(np.uint8)


def _apply_bw_noir(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    lut = _LUT_CACHE.get("bw_noir_s")
    if lut is None:
        x = np.arange(256, dtype=np.float32) / 255.0
        s = np.clip((3.0 * x * x - 2.0 * x * x * x) * 1.06 - 0.03, 0.0, 1.0)
        u8 = (s * 255.0).astype(np.uint8)
        lut = (u8, u8, u8)
        _LUT_CACHE["bw_noir_s"] = lut
    graded = cv2.LUT(gray, lut[0])
    vig = _get_vignette_mask(fh, fw, 52)[:, :, 0]
    out_g = np.clip(graded.astype(np.float32) * vig, 0, 255).astype(np.uint8)
    frame[:, :, 0] = out_g
    frame[:, :, 1] = out_g
    frame[:, :, 2] = out_g


def _apply_retro_vhs(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    shift = max(2, fw // 160)
    b = frame[:, :, 0].copy()
    r = frame[:, :, 2].copy()
    frame[:, shift:, 2] = r[:, :-shift]
    frame[:, :-shift, 0] = b[:, shift:]

    _apply_lut_bgr(
        frame,
        "vhs_fade",
        lambda x: 0.06 + 0.88 * x,
        lambda x: 0.04 + 0.90 * x,
        lambda x: 0.05 + 0.91 * x,
    )
    frame[::3, :, :] = (frame[::3, :, :].astype(np.uint16) * 224 // 256).astype(np.uint8)


def _apply_pixel_8bit(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    pixel_w = max(48, fw // 7)
    pixel_h = max(36, fh // 7)
    small = cv2.resize(frame, (pixel_w, pixel_h), interpolation=cv2.INTER_AREA)
    small = ((small // 20) * 20).astype(np.uint8)
    frame[:] = cv2.resize(small, (fw, fh), interpolation=cv2.INTER_NEAREST)


def _apply_nether_ember(frame: np.ndarray) -> None:
    fh, fw = frame.shape[:2]
    _apply_lut_bgr(
        frame,
        "nether_ember",
        lambda x: np.clip(x * 0.56, 0.0, 1.0),
        lambda x: np.clip(x * 0.80 + 0.02, 0.0, 1.0),
        lambda x: np.clip(x * 1.15 + 0.06, 0.0, 1.0),
    )
    vig = _get_vignette_mask(fh, fw, 42)
    frame[:] = np.clip(frame.astype(np.float32) * vig, 0, 255).astype(np.uint8)

    t = time.monotonic()
    for i in range(10):
        px = int(((i * 0.107 + 0.05 + math.sin(t * 1.3 + i) * 0.025) % 1.0) * fw)
        py = int((1.0 - ((t * (0.14 + (i % 3) * 0.05) + i * 0.13) % 1.0)) * fh)
        col = (60, 185, 255) if i % 2 == 0 else (35, 115, 255)
        _draw_soft_glow_dot(frame, px, py, 5 + (i % 3) * 2, col, strength=0.72)


# ============================================================
# PUBLIC DISPATCH
# ============================================================

def apply_photobooth_filter(
    frame_bgr: np.ndarray,
    filter_key: str,
    face_bboxes: Optional[Sequence[Sequence[float]]] = None,
) -> np.ndarray:
    """Applies a live camera / photobooth filter and returns a new BGR frame."""
    if frame_bgr is None or not filter_key or filter_key == "none":
        return frame_bgr

    out = frame_bgr.copy()
    boxes = face_bboxes or ()

    if filter_key == "pig_face":
        _apply_pig_face(out, boxes)
    elif filter_key in ("diamond_helmet", "diamond_armor"):
        _apply_vanilla_helmet(out, boxes, "vanilla_diamond_helmet", has_cheek_guards=False)
    elif filter_key in ("netherite_helmet", "netherite_armor"):
        _apply_vanilla_helmet(out, boxes, "vanilla_netherite_helmet", has_cheek_guards=True)
    elif filter_key == "golden_helmet":
        _apply_vanilla_helmet(out, boxes, "vanilla_gold_helmet", has_cheek_guards=False)
    elif filter_key == "enderman_eyes":
        _apply_ender_aura(out, boxes)
    elif filter_key == "creeper_mask":
        _apply_creeper_hood(out, boxes)
    elif filter_key == "axolotl_cute":
        _apply_axolotl_cute(out, boxes)
    elif filter_key == "bee_flower":
        _apply_bee_flower(out, boxes)
    elif filter_key == "warm_film":
        _apply_kodak_film(out)
    elif filter_key == "dreamy_glow":
        _apply_dreamy_glow(out)
    elif filter_key == "cyber_neon":
        _apply_cyber_neon(out)
    elif filter_key == "golden_hour":
        _apply_golden_hour(out)
    elif filter_key == "bw_noir":
        _apply_bw_noir(out)
    elif filter_key == "retro_vhs":
        _apply_retro_vhs(out)
    elif filter_key == "pixel_8bit":
        _apply_pixel_8bit(out)
    elif filter_key == "nether_glow":
        _apply_nether_ember(out)

    return out
