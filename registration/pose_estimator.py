from enum import Enum
from typing import Optional, Tuple
import numpy as np

from config import (
    POSE_MIRROR_YAW,
    POSE_YAW_THRESHOLD,
    POSE_PITCH_UP_THRESHOLD,
    POSE_PITCH_DOWN_THRESHOLD,
)


class PoseLabel(str, Enum):
    """Label orientasi pose wajah pengguna."""
    FRONT = "FRONT"
    RIGHT = "RIGHT"
    LEFT = "LEFT"
    UP = "UP"
    DOWN = "DOWN"
    NONE = "NONE"


def estimate_pose(
    kps: Optional[np.ndarray],
    mirror_yaw: bool = POSE_MIRROR_YAW,
    yaw_th: float = POSE_YAW_THRESHOLD,
    pitch_up_th: float = POSE_PITCH_UP_THRESHOLD,
    pitch_down_th: float = POSE_PITCH_DOWN_THRESHOLD,
) -> PoseLabel:
    """Mengestimasi orientasi pose kepala berdasarkan 5 titik landmark wajah (kps).

    Args:
        kps: Array numpy (5, 2) berisi koordinat (x, y) untuk [left_eye, right_eye, nose, left_mouth, right_mouth].
        mirror_yaw: Boolean penyesuaian jika kamera menghasilkan citra mirrored.
        yaw_th: Ambang batas offset hidung horizontal untuk deteksi RIGHT/LEFT.
        pitch_up_th: Ambang batas rasio vertikal hidung untuk deteksi UP.
        pitch_down_th: Ambang batas rasio vertikal hidung untuk deteksi DOWN.

    Returns:
        PoseLabel: Orientasi pose yang terdeteksi (FRONT, RIGHT, LEFT, UP, DOWN, atau NONE).
    """
    if kps is None:
        return PoseLabel.NONE

    kps_arr = np.asarray(kps, dtype=np.float32)
    if kps_arr.shape != (5, 2):
        return PoseLabel.NONE

    left_eye = kps_arr[0]
    right_eye = kps_arr[1]
    nose = kps_arr[2]
    left_mouth = kps_arr[3]
    right_mouth = kps_arr[4]

    # 1. Hitung titik tengah mata dan jarak antar mata
    eye_mid = (left_eye + right_eye) / 2.0
    inter_eye_dist = float(np.linalg.norm(right_eye - left_eye))

    if inter_eye_dist < 1e-4:
        return PoseLabel.NONE

    # 2. Estimasi Yaw (Rotasi Horizontal)
    # Offset hidung relatif terhadap titik tengah mata, dinormalisasi dengan jarak antar mata
    dx = float((nose[0] - eye_mid[0]) / inter_eye_dist)
    if mirror_yaw:
        dx = -dx

    # 3. Estimasi Pitch (Rotasi Vertikal)
    mouth_mid = (left_mouth + right_mouth) / 2.0
    eye_mouth_dist = float(mouth_mid[1] - eye_mid[1])

    if abs(eye_mouth_dist) < 1e-4:
        return PoseLabel.NONE

    # Rasio posisi hidung di antara garis mata dan garis mulut (netral ~0.50)
    dy = float((nose[1] - eye_mid[1]) / eye_mouth_dist)

    # Evaluasi orientasi
    # Prioritaskan deviasi terbesar atau cek pitch dan yaw
    is_right = dx > yaw_th
    is_left = dx < -yaw_th
    is_up = dy < pitch_up_th
    is_down = dy > pitch_down_th

    if is_right:
        return PoseLabel.RIGHT
    elif is_left:
        return PoseLabel.LEFT
    elif is_up:
        return PoseLabel.UP
    elif is_down:
        return PoseLabel.DOWN
    else:
        return PoseLabel.FRONT
