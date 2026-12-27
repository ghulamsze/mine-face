import time
from enum import Enum
from dataclasses import dataclass
from typing import Optional, List, Tuple
import numpy as np
import cv2

from database.player_database import PlayerDatabase, Player, DuplicateNimError
from recognition.face_encoder import FaceEncoder
from recognition.face_matcher import FaceMatcher
from registration.pose_estimator import PoseLabel, estimate_pose
from config import (
    TARGET_REGISTRATION_SAMPLES,
    MIN_FACE_SIZE,
    MIN_FACE_BRIGHTNESS,
    MAX_FACE_BRIGHTNESS,
    MIN_LAPLACIAN_VAR,
    MIN_SAMPLE_INTERVAL_SEC,
    MAX_INTRA_SAMPLE_SIMILARITY,
    FRAME_MARGIN_RATIO,
    REGISTRATION_STEPS,
    SAMPLES_PER_STEP,
    POSE_HOLD_TIME_SEC,
    POSE_MIRROR_YAW,
)


class RegistrationStatus(str, Enum):
    """Status evaluasi frame dalam proses registrasi sampel wajah."""
    INACTIVE = "INACTIVE"
    NO_FACE = "NO_FACE"
    MULTIPLE_FACES = "MULTIPLE_FACES"
    PARTIAL_OUT_OF_FRAME = "PARTIAL_OUT_OF_FRAME"
    TOO_SMALL = "TOO_SMALL"
    TOO_DARK = "TOO_DARK"
    BLURRY = "BLURRY"
    WAITING_POSE = "WAITING_POSE"
    STEP_COMPLETE = "STEP_COMPLETE"
    NEED_VARIATION = "NEED_VARIATION"
    SAMPLE_ACCEPTED = "SAMPLE_ACCEPTED"
    READY = "READY"


@dataclass
class FinalizeResult:
    """Hasil akhir proses registrasi pemain ke database."""
    success: bool
    is_duplicate_warning: bool = False
    duplicate_player_id: Optional[str] = None
    similarity: float = 0.0
    message: str = ""
    player: Optional[Player] = None


class RegistrationSession:
    """Layanan alur registrasi wajah dan metadata pemain ke database."""

    def __init__(
        self,
        database: Optional[PlayerDatabase] = None,
        encoder: Optional[FaceEncoder] = None,
        matcher: Optional[FaceMatcher] = None,
        target_samples: int = TARGET_REGISTRATION_SAMPLES,
        min_face_size: int = MIN_FACE_SIZE,
        min_face_brightness: float = MIN_FACE_BRIGHTNESS,
        max_face_brightness: float = MAX_FACE_BRIGHTNESS,
        min_laplacian_var: float = MIN_LAPLACIAN_VAR,
        min_sample_interval_sec: float = MIN_SAMPLE_INTERVAL_SEC,
        max_intra_sample_similarity: float = MAX_INTRA_SAMPLE_SIMILARITY,
        frame_margin_ratio: float = FRAME_MARGIN_RATIO,
        steps: Optional[List[str]] = None,
        samples_per_step: Optional[int] = None,
        pose_hold_time_sec: Optional[float] = None,
        mirror_yaw: Optional[bool] = None,
    ):
        self.database = database if database is not None else PlayerDatabase()
        self.encoder = encoder if encoder is not None else FaceEncoder()
        self.matcher = matcher if matcher is not None else FaceMatcher(database=self.database)

        self.target_samples = target_samples
        self.min_face_size = min_face_size
        self.min_face_brightness = min_face_brightness
        self.max_face_brightness = max_face_brightness
        self.min_laplacian_var = min_laplacian_var
        self.min_sample_interval_sec = min_sample_interval_sec
        self.max_intra_sample_similarity = max_intra_sample_similarity
        self.frame_margin_ratio = frame_margin_ratio

        self.steps = list(steps) if steps is not None else list(REGISTRATION_STEPS)
        self.samples_per_step = samples_per_step if samples_per_step is not None else SAMPLES_PER_STEP
        self.pose_hold_time_sec = pose_hold_time_sec if pose_hold_time_sec is not None else POSE_HOLD_TIME_SEC
        self.mirror_yaw = mirror_yaw if mirror_yaw is not None else POSE_MIRROR_YAW

        self.name: str = ""
        self.nim: str = ""
        self.embeddings: List[np.ndarray] = []
        self.last_capture_time: float = 0.0
        self.is_active: bool = False
        self.last_status: RegistrationStatus = RegistrationStatus.INACTIVE

        self.step_index: int = 0
        self.step_samples: int = 0
        self.pose_start_time: float = 0.0
        self.last_detected_pose: PoseLabel = PoseLabel.NONE

    @property
    def current_step(self) -> str:
        if not self.steps:
            return "FRONT"
        idx = min(self.step_index, len(self.steps) - 1)
        return self.steps[idx]

    @property
    def step_count(self) -> int:
        return len(self.steps)

    @property
    def step_progress(self) -> Tuple[int, int]:
        return (self.step_samples, self.samples_per_step)

    @property
    def detected_pose(self) -> str:
        return self.last_detected_pose.value

    def start(self, name: str, nim: str) -> None:
        """Memulai sesi pendaftaran pemain baru.

        Args:
            name: Nama lengkap pemain/mahasiswa.
            nim: Nomor Induk Mahasiswa.

        Raises:
            ValueError: Jika nama atau NIM kosong.
            DuplicateNimError: Jika NIM sudah terdaftar di database.
        """
        if name is None or nim is None:
            raise ValueError("Nama dan NIM tidak boleh kosong.")

        clean_name = name.strip()
        clean_nim = nim.strip()

        if not clean_name:
            raise ValueError("Nama tidak boleh kosong.")
        if not clean_nim:
            raise ValueError("NIM tidak boleh kosong.")

        if self.database.nim_exists(clean_nim):
            raise DuplicateNimError(f"NIM '{clean_nim}' sudah terdaftar dalam sistem.")

        self.name = clean_name
        self.nim = clean_nim
        self.embeddings = []
        self.last_capture_time = 0.0
        self.is_active = True
        self.last_status = RegistrationStatus.INACTIVE
        self.step_index = 0
        self.step_samples = 0
        self.pose_start_time = 0.0
        self.last_detected_pose = PoseLabel.NONE

    def feed(self, frame: np.ndarray, faces: list) -> RegistrationStatus:
        """Mengevaluasi satu frame citra dan mengekstrak sampel embedding jika memenuhi kriteria.

        Args:
            frame: Citra kamera dalam format BGR.
            faces: Daftar objek Face yang terdeteksi pada frame tersebut.

        Returns:
            RegistrationStatus status hasil pengecekan kualitas.
        """
        if not self.is_active:
            self.last_status = RegistrationStatus.INACTIVE
            return RegistrationStatus.INACTIVE

        if len(self.embeddings) >= self.target_samples:
            self.last_status = RegistrationStatus.READY
            return RegistrationStatus.READY

        if frame is None or faces is None or len(faces) == 0:
            self.pose_start_time = 0.0
            self.last_detected_pose = PoseLabel.NONE
            self.last_status = RegistrationStatus.NO_FACE
            return RegistrationStatus.NO_FACE

        if len(faces) > 1:
            self.pose_start_time = 0.0
            self.last_detected_pose = PoseLabel.NONE
            self.last_status = RegistrationStatus.MULTIPLE_FACES
            return RegistrationStatus.MULTIPLE_FACES

        face = faces[0]
        bbox = getattr(face, "bbox", None)
        if bbox is None and isinstance(face, dict):
            bbox = face.get("bbox")

        if bbox is None or len(bbox) < 4:
            self.pose_start_time = 0.0
            self.last_detected_pose = PoseLabel.NONE
            self.last_status = RegistrationStatus.NO_FACE
            return RegistrationStatus.NO_FACE

        x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
        h, w = frame.shape[:2]

        # 1. Pengecekan tepi frame (Partial out of frame)
        margin_x = w * self.frame_margin_ratio
        margin_y = h * self.frame_margin_ratio
        if (
            x1 < margin_x
            or y1 < margin_y
            or x2 > (w - margin_x)
            or y2 > (h - margin_y)
        ):
            self.pose_start_time = 0.0
            self.last_status = RegistrationStatus.PARTIAL_OUT_OF_FRAME
            return RegistrationStatus.PARTIAL_OUT_OF_FRAME

        # 2. Pengecekan ukuran wajah
        face_w = x2 - x1
        face_h = y2 - y1
        if face_w < self.min_face_size or face_h < self.min_face_size:
            self.pose_start_time = 0.0
            self.last_status = RegistrationStatus.TOO_SMALL
            return RegistrationStatus.TOO_SMALL

        # Potong area wajah untuk analisis kualitas citra
        ix1, iy1 = max(0, int(x1)), max(0, int(y1))
        ix2, iy2 = min(w, int(x2)), min(h, int(y2))
        face_crop = frame[iy1:iy2, ix1:ix2]

        if face_crop.size == 0:
            self.pose_start_time = 0.0
            self.last_status = RegistrationStatus.PARTIAL_OUT_OF_FRAME
            return RegistrationStatus.PARTIAL_OUT_OF_FRAME

        # 3. Pengecekan kecerahan (Brightness check)
        if len(face_crop.shape) == 3:
            gray = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY)
        else:
            gray = face_crop

        mean_brightness = float(np.mean(gray))
        if (
            mean_brightness < self.min_face_brightness
            or mean_brightness > self.max_face_brightness
        ):
            self.pose_start_time = 0.0
            self.last_status = RegistrationStatus.TOO_DARK
            return RegistrationStatus.TOO_DARK

        # 4. Pengecekan blur (Laplacian variance)
        laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if laplacian_var < self.min_laplacian_var:
            self.pose_start_time = 0.0
            self.last_status = RegistrationStatus.BLURRY
            return RegistrationStatus.BLURRY

        # 5. Pengecekan pose kepala (Opsional / Fleksibel)
        current_time = time.time()
        kps = getattr(face, "kps", None)
        if kps is None and isinstance(face, dict):
            kps = face.get("kps")

        if kps is not None:
            detected = estimate_pose(kps, mirror_yaw=self.mirror_yaw)
            self.last_detected_pose = detected
            if self.steps and self.step_index < len(self.steps):
                target_pose = self.steps[self.step_index]
                if target_pose != "FRONT" and detected.value != target_pose:
                    self.last_status = RegistrationStatus.WAITING_POSE
                    return RegistrationStatus.WAITING_POSE
        else:
            self.last_detected_pose = PoseLabel.FRONT

        # 6. Pengecekan jeda waktu minimum antar sampel
        if (
            self.last_capture_time > 0.0
            and (current_time - self.last_capture_time) < self.min_sample_interval_sec
        ):
            self.last_status = RegistrationStatus.NEED_VARIATION
            return RegistrationStatus.NEED_VARIATION

        # 7. Ekstraksi embedding
        emb = self.encoder.encode(frame, face)
        if emb is None:
            self.last_status = RegistrationStatus.NEED_VARIATION
            return RegistrationStatus.NEED_VARIATION

        # 8. Pengecekan variasi antar sampel yang telah terkumpul (jika diaktifkan)
        if self.max_intra_sample_similarity < 0.999:
            for prev_emb in self.embeddings:
                sim = float(np.dot(emb, prev_emb))
                if sim > self.max_intra_sample_similarity:
                    self.last_status = RegistrationStatus.NEED_VARIATION
                    return RegistrationStatus.NEED_VARIATION

        # Sampel valid dan diterima
        self.embeddings.append(emb)
        self.last_capture_time = current_time
        self.step_samples += 1

        if len(self.embeddings) >= self.target_samples:
            self.last_status = RegistrationStatus.READY
            return RegistrationStatus.READY

        if self.step_samples >= self.samples_per_step:
            self.step_samples = 0
            self.step_index += 1
            self.pose_start_time = 0.0
            if self.step_index >= len(self.steps) or len(self.embeddings) >= self.target_samples:
                self.last_status = RegistrationStatus.READY
                return RegistrationStatus.READY
            else:
                self.last_status = RegistrationStatus.STEP_COMPLETE
                return RegistrationStatus.STEP_COMPLETE

        self.last_status = RegistrationStatus.SAMPLE_ACCEPTED
        return RegistrationStatus.SAMPLE_ACCEPTED

    def finalize(self, force: bool = False) -> FinalizeResult:
        """Menyelesaikan proses registrasi dan menyimpan pemain serta embeddings ke database.

        Args:
            force: Jika True, lewati peringatan duplikasi wajah dan tetap simpan.

        Returns:
            FinalizeResult hasil status penyimpanan atau peringatan duplikasi.
        """
        if not self.is_active:
            return FinalizeResult(
                success=False,
                message="Sesi registrasi tidak aktif."
            )

        if len(self.embeddings) == 0:
            return FinalizeResult(
                success=False,
                message="Belum ada sampel wajah yang berhasil dikumpulkan."
            )

        stacked_embeddings = np.vstack(self.embeddings).astype(np.float32)

        # Cek duplikasi wajah melalui FaceMatcher
        if not force:
            dup = self.matcher.find_duplicate_face(stacked_embeddings)
            if dup is not None:
                dup_pid, dup_sim = dup
                return FinalizeResult(
                    success=False,
                    is_duplicate_warning=True,
                    duplicate_player_id=dup_pid,
                    similarity=dup_sim,
                    message=(
                        f"Wajah terdeteksi memiliki kemiripan tinggi ({dup_sim:.2f}) "
                        f"dengan pemain ID '{dup_pid}' yang sudah terdaftar."
                    )
                )

        # Simpan pemain baru ke database JSON
        player = self.database.create_player(self.name, self.nim)

        # Simpan berkas .npy embeddings dengan mekanisme rollback jika gagal
        try:
            self.database.save_embeddings(player.player_id, stacked_embeddings)
        except Exception as err:
            self.database.delete_player(player.player_id)
            return FinalizeResult(
                success=False,
                message=f"Gagal menyimpan embeddings, registrasi dibatalkan (rollback): {err}"
            )

        # Refresh cache matcher
        self.matcher.reload()
        self.is_active = False

        return FinalizeResult(
            success=True,
            player=player,
            message="Pemain berhasil didaftarkan dan disimpan ke database."
        )

    def cancel(self) -> None:
        """Membatalkan sesi registrasi yang sedang berlangsung."""
        self.name = ""
        self.nim = ""
        self.embeddings = []
        self.last_capture_time = 0.0
        self.is_active = False
        self.last_status = RegistrationStatus.INACTIVE
        self.step_index = 0
        self.step_samples = 0
        self.pose_start_time = 0.0
        self.last_detected_pose = PoseLabel.NONE

    @property
    def progress(self) -> dict:
        """Mengembalikan data kemajuan sesi registrasi saat ini untuk antarmuka UI."""
        count = len(self.embeddings)
        ratio = float(count / self.target_samples) if self.target_samples > 0 else 0.0
        return {
            "sample_count": count,
            "target_samples": self.target_samples,
            "progress_ratio": min(1.0, ratio),
            "last_status": self.last_status,
            "is_active": self.is_active,
            "is_ready": count >= self.target_samples,
            "current_step": self.current_step,
            "step_index": self.step_index,
            "step_count": self.step_count,
            "step_samples": self.step_samples,
            "samples_per_step": self.samples_per_step,
            "detected_pose": self.detected_pose,
        }
