import time
import numpy as np
from typing import List, Optional, Tuple
from config import STIFFNESS, MAX_MISSING_FRAMES
from recognition.face_matcher import MatchResult
from tracking.identity_verifier import IdentityVerifier, VerificationState


NATURAL_REGEN_DELAY_SEC = 5.0     # Starts self-healing 5s after last damage
NATURAL_REGEN_INTERVAL_SEC = 2.0  # Restores +1 HP (half-heart) every 2s until 20 HP




def compute_iou(box1: np.ndarray, box2: np.ndarray) -> float:
    """Menghitung Intersection over Union (IoU) antara dua bounding box."""
    xA = max(box1[0], box2[0])
    yA = max(box1[1], box2[1])
    xB = min(box1[2], box2[2])
    yB = min(box1[3], box2[3])

    inter_w = max(0.0, xB - xA)
    inter_h = max(0.0, yB - yA)
    inter_area = inter_w * inter_h

    box1_area = max(0.0, box1[2] - box1[0]) * max(0.0, box1[3] - box1[1])
    box2_area = max(0.0, box2[2] - box2[0]) * max(0.0, box2[3] - box2[1])

    union_area = box1_area + box2_area - inter_area
    if union_area <= 0.0:
        return 0.0
    return float(inter_area / union_area)


def compute_centroid_distance(box1: np.ndarray, box2: np.ndarray) -> float:
    """Menghitung jarak euclidean antara titik pusat dua bounding box."""
    cx1 = (box1[0] + box1[2]) / 2.0
    cy1 = (box1[1] + box1[3]) / 2.0
    cx2 = (box2[0] + box2[2]) / 2.0
    cy2 = (box2[1] + box2[3]) / 2.0
    return float(np.sqrt((cx1 - cx2) ** 2 + (cy1 - cy2) ** 2))


class FaceTrack:
    """Menyimpan status pelacakan dan identitas pengenalan untuk satu wajah individu."""

    def __init__(
        self,
        track_id: int,
        bbox: np.ndarray,
        face=None,
        stiffness: float = STIFFNESS,
        max_missing: int = MAX_MISSING_FRAMES,
    ):
        self.track_id = track_id
        self.stiffness = stiffness
        self.max_missing = max_missing
        self.missing = 0

        self.target = np.array(bbox, dtype=np.float32)
        self.current = self.target.copy()
        self.raw_face = face

        # Status pengenalan & verifikasi temporal wajah
        self.verifier = IdentityVerifier()
        self.match_result: Optional[MatchResult] = None
        self.name: str = "???"
        self.nim: str = ""
        self.is_identified: bool = False
        self.last_encoded_time: float = 0.0
        self.encode_count: int = 0

        # Per-player Minecraft health (FIFO order by ascending track_id)
        self.max_health: int = 20
        self.health: int = 20
        self.last_damage_time: float = 0.0
        self.last_regen_time: float = 0.0
        self.zero_hp_since: float = 0.0

    def take_damage(self, amount: int) -> tuple[int, bool]:
        """Applies damage (0..20). Returns (new_health, just_died)."""
        dmg = max(0, int(amount))
        if dmg == 0 or self.health <= 0:
            return self.health, False
        now = time.monotonic()
        self.health = max(0, self.health - dmg)
        self.last_damage_time = now
        self.last_regen_time = now
        just_died = self.health == 0
        if just_died:
            self.zero_hp_since = now
        return self.health, just_died

    def respawn(self) -> None:
        """Restores track health back to full 20 HP."""
        self.health = self.max_health
        self.zero_hp_since = 0.0
        self.last_damage_time = 0.0
        self.last_regen_time = 0.0

    def tick_health(self, now: Optional[float] = None) -> None:
        """Natural Minecraft regeneration: heals +1 HP every 2s after 5s out of combat (dead stays dead)."""
        if self.health <= 0 or self.health >= self.max_health:
            return
        t = time.monotonic() if now is None else float(now)
        if self.last_damage_time <= 0.0:
            self.last_damage_time = t
            self.last_regen_time = t
            return
        if (t - self.last_damage_time) < NATURAL_REGEN_DELAY_SEC:
            return
        if (t - self.last_regen_time) >= NATURAL_REGEN_INTERVAL_SEC:
            self.health = min(self.max_health, self.health + 1)
            self.last_regen_time = t

    @property
    def is_dead(self) -> bool:
        return self.health <= 0

    @property
    def display_name(self) -> str:
        """Mengembalikan teks nama untuk nametag: nama pemain jika VERIFIED, ??? jika UNKNOWN/PENDING."""
        if self.verifier.state == VerificationState.VERIFIED:
            return self.name
        return "???"

    @property
    def display_nim(self) -> Optional[str]:
        """Mengembalikan NIM jika VERIFIED, atau None jika UNKNOWN/PENDING."""
        if self.verifier.state == VerificationState.VERIFIED and self.nim:
            return self.nim
        return None

    def update_identity(self, match_result: Optional[MatchResult], database=None) -> None:
        """Memperbarui hasil pengenalan wajah melalui verifikasi temporal."""
        self.match_result = match_result
        self.encode_count += 1
        self.last_encoded_time = time.time()

        state = self.verifier.add_result(match_result)

        if state == VerificationState.VERIFIED and self.verifier.verified_player_id:
            if database is not None:
                player = database.get_by_id(self.verifier.verified_player_id)
                if player:
                    self.name = player.name
                    self.nim = player.nim
                    self.is_identified = True
                    return

            self.name = self.verifier.verified_player_id
            self.nim = ""
            self.is_identified = True
        else:
            self.name = "???"
            self.nim = ""
            self.is_identified = False


    def update(self, target_bbox: Optional[np.ndarray], face=None) -> Optional[np.ndarray]:
        """Memperbarui posisi bounding box dengan formula smoothing posisi."""
        if target_bbox is None:
            self.missing += 1
            if (
                self.current is not None
                and self.target is not None
                and self.missing <= self.max_missing
            ):
                self.current += (self.target - self.current) * self.stiffness
                return self.current.copy()

            if self.missing > self.max_missing:
                self.current = None
                self.target = None
            return None

        self.missing = 0
        self.target = np.array(target_bbox, dtype=np.float32)
        if face is not None:
            self.raw_face = face

        if self.current is None:
            self.current = self.target.copy()
            return self.current.copy()

        # Smooth movement formula
        self.current += (self.target - self.current) * self.stiffness
        return self.current.copy()

    @property
    def bbox(self) -> Optional[np.ndarray]:
        return self.current

    @property
    def is_alive(self) -> bool:
        return self.current is not None and self.missing <= self.max_missing


class MultiFaceTracker:
    """Melacak banyak wajah sekaligus antar frame dengan asosiasi asosiasi greedy IoU."""

    def __init__(
        self,
        stiffness: float = STIFFNESS,
        max_missing: int = MAX_MISSING_FRAMES,
        iou_threshold: float = 0.20,
        max_centroid_dist: float = 120.0,
    ):
        self.stiffness = stiffness
        self.max_missing = max_missing
        self.iou_threshold = iou_threshold
        self.max_centroid_dist = max_centroid_dist

        self.tracks: List[FaceTrack] = []
        self._next_track_id: int = 1

    def update(self, detected_faces: list) -> List[FaceTrack]:
        """Memperbarui asosiasi pelacak dengan deteksi wajah baru."""
        if detected_faces is None:
            detected_faces = []

        # Ekstrak bboxes dari deteksi wajah
        det_bboxes = []
        for face in detected_faces:
            bbox = getattr(face, "bbox", None)
            if bbox is None and isinstance(face, dict):
                bbox = face.get("bbox")
            if bbox is not None and len(bbox) >= 4:
                det_bboxes.append(np.array(bbox[:4], dtype=np.float32))
            else:
                det_bboxes.append(None)

        active_tracks = [t for t in self.tracks if t.is_alive]
        matched_track_indices = set()
        matched_det_indices = set()

        if active_tracks and det_bboxes:
            # Hitung skor IoU dan jarak antar pasangan
            pairs = []
            for t_idx, track in enumerate(active_tracks):
                t_box = track.current if track.current is not None else track.target
                for d_idx, d_box in enumerate(det_bboxes):
                    if d_box is None:
                        continue
                    iou = compute_iou(t_box, d_box)
                    dist = compute_centroid_distance(t_box, d_box)
                    pairs.append((iou, -dist, t_idx, d_idx))

            # Urutkan berdasarkan IoU tertinggi lalu jarak terdekat
            pairs.sort(key=lambda x: (x[0], x[1]), reverse=True)

            for iou, neg_dist, t_idx, d_idx in pairs:
                if t_idx in matched_track_indices or d_idx in matched_det_indices:
                    continue
                dist = -neg_dist

                # Cek batas IoU atau jarak centroid
                if iou >= self.iou_threshold or dist <= self.max_centroid_dist:
                    active_tracks[t_idx].update(det_bboxes[d_idx], detected_faces[d_idx])
                    matched_track_indices.add(t_idx)
                    matched_det_indices.add(d_idx)

        # 1. Update track yang tidak terdeteksi pada frame ini (missing)
        for t_idx, track in enumerate(active_tracks):
            if t_idx not in matched_track_indices:
                track.update(None)

        # 2. Buat track baru untuk deteksi yang belum cocok
        for d_idx, d_box in enumerate(det_bboxes):
            if d_idx not in matched_det_indices and d_box is not None:
                new_track = FaceTrack(
                    track_id=self._next_track_id,
                    bbox=d_box,
                    face=detected_faces[d_idx],
                    stiffness=self.stiffness,
                    max_missing=self.max_missing,
                )
                self._next_track_id += 1
                self.tracks.append(new_track)

        # 3. Bersihkan track yang sudah mati (urutkan FIFO berdasarkan track_id menaik)
        now = time.monotonic()
        alive = []
        for t in self.tracks:
            if t.is_alive:
                t.tick_health(now)
                alive.append(t)
        alive.sort(key=lambda t: t.track_id)
        self.tracks = alive

        return self.tracks

    def get_tracks(self) -> List[FaceTrack]:
        """Mengembalikan seluruh track aktif dalam urutan FIFO (orang pertama masuk di indeks 0)."""
        alive = [t for t in self.tracks if t.is_alive]
        alive.sort(key=lambda t: t.track_id)
        return alive

    def get_living_tracks(self) -> List[FaceTrack]:
        """Mengembalikan hanya player yang masih hidup (health > 0) dalam urutan FIFO."""
        living = [t for t in self.tracks if t.is_alive and t.health > 0]
        living.sort(key=lambda t: t.track_id)
        return living

    def has_living_tracks(self) -> bool:
        return any(t.is_alive and t.health > 0 for t in self.tracks)

    def resolve_targets(self, selector: str = "@s") -> List[FaceTrack]:
        """Resolves Minecraft target selector: @s (self/first), @a (all), or player name."""
        living = self.get_living_tracks()
        if not living:
            return []
        sel = (selector or "@s").strip().lower()
        if sel in ("", "@s"):
            return [living[0]]
        if sel == "@a":
            return list(living)

        # Exact match first
        exact = []
        prefix = []
        for t in living:
            dname = (t.display_name if t.display_name != "???" else f"Player{t.track_id}").strip().lower()
            raw_name = (t.name or "").strip().lower()
            aliases = {dname, raw_name, f"player{t.track_id}", f"player#{t.track_id}", f"#{t.track_id}"}
            if sel in aliases:
                exact.append(t)
            elif any(a.startswith(sel) for a in aliases if a and a != "???"):
                prefix.append(t)
        return exact or prefix

    def apply_damage(self, track_id: int, amount: int) -> Optional[tuple[int, bool, str]]:
        """Reduces health on a track. Returns (hp, just_died, display_name) or None."""
        for t in self.tracks:
            if t.track_id == track_id and t.is_alive and t.health > 0:
                hp, just_died = t.take_damage(amount)
                label = t.display_name if t.display_name != "???" else f"Player #{t.track_id}"
                return hp, just_died, label
        return None

    def respawn_all(self) -> List[str]:
        """Respawns all dead (0 HP) tracks and returns their display names."""
        respawned = []
        for t in self.tracks:
            if t.is_alive and t.health <= 0:
                t.respawn()
                label = t.display_name if t.display_name != "???" else f"Player #{t.track_id}"
                respawned.append(label)
        return respawned

    def heal_tracks(self, track_ids: Optional[List[int]] = None) -> List[str]:
        """Heals specified living tracks (or all living tracks if None) to full HP."""
        healed = []
        id_set = set(track_ids) if track_ids is not None else None
        for t in self.tracks:
            if not t.is_alive or t.health <= 0:
                continue
            if id_set is None or t.track_id in id_set:
                t.respawn()
                label = t.display_name if t.display_name != "???" else f"Player #{t.track_id}"
                healed.append(label)
        return healed

    def heal_all(self) -> None:
        self.heal_tracks(None)
