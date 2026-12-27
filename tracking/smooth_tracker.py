import numpy as np


class SmoothTracker:

    def __init__(
        self,
        stiffness=0.25,
        max_missing=15
    ):

        self.current = None
        self.target = None

        self.stiffness = stiffness
        self.missing = 0
        self.max_missing = max_missing

    def update(self, target_bbox):

        # =====================================================
        # TIDAK ADA DETEKSI BARU
        # =====================================================

        if target_bbox is None:

            self.missing += 1

            # Selama belum melewati batas,
            # pertahankan posisi terakhir.
            if (
                self.current is not None
                and self.target is not None
                and self.missing <= self.max_missing
            ):

                self.current += (
                    self.target - self.current
                ) * self.stiffness

                return self.current.copy()

            # Kalau terlalu lama tidak ada wajah,
            # hapus tracker.
            if self.missing > self.max_missing:

                self.current = None
                self.target = None

            return None

        # =====================================================
        # ADA DETEKSI BARU
        # =====================================================

        self.missing = 0

        self.target = np.array(
            target_bbox,
            dtype=np.float32
        )

        # Kalau wajah baru muncul,
        # langsung mulai dari posisi wajah.
        if self.current is None:

            self.current = self.target.copy()

            return self.current.copy()

        # =====================================================
        # SMOOTH MOVEMENT
        # =====================================================

        self.current += (
            self.target - self.current
        ) * self.stiffness

        return self.current.copy()


class TrackedFace:

    def __init__(self, bbox):

        self.bbox = bbox