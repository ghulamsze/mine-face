from enum import Enum
from collections import deque
from typing import Optional, List, Tuple
import numpy as np

from config import (
    VERIFICATION_WINDOW_SIZE,
    VERIFICATION_MIN_MATCHES,
    VERIFICATION_MIN_SIMILARITY,
    VERIFICATION_SWITCH_STREAK,
)
from recognition.face_matcher import MatchResult


class VerificationState(str, Enum):
    """Status verifikasi temporal identitas pemain."""
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    UNKNOWN = "UNKNOWN"


class IdentityVerifier:
    """Memverifikasi konsistensi temporal identitas wajah antar frame dengan mekanisme histeresis."""

    def __init__(
        self,
        window_size: int = VERIFICATION_WINDOW_SIZE,
        min_matches: int = VERIFICATION_MIN_MATCHES,
        min_similarity: float = VERIFICATION_MIN_SIMILARITY,
        switch_streak: int = VERIFICATION_SWITCH_STREAK,
    ):
        self.window_size = window_size
        self.min_matches = min_matches
        self.min_similarity = min_similarity
        self.switch_streak = switch_streak

        self.window: deque = deque(maxlen=window_size)
        self.state: VerificationState = VerificationState.PENDING
        self.verified_player_id: Optional[str] = None
        self.verified_similarity: float = 0.0

        # Pelacak histeresis untuk pergantian identitas
        self.switch_candidate_id: Optional[str] = None
        self.switch_streak_count: int = 0

    def add_result(self, match_result: Optional[MatchResult]) -> VerificationState:
        """Menambahkan hasil pencocokan baru ke jendela riwayat dan memperbarui status verifikasi.

        Args:
            match_result: Objek MatchResult atau None.

        Returns:
            VerificationState status verifikasi saat ini.
        """
        if match_result is None or not match_result.is_match or match_result.player_id is None:
            pid = None
            sim = float(match_result.similarity) if match_result is not None else 0.0
            is_match = False
        else:
            pid = match_result.player_id
            sim = float(match_result.similarity)
            is_match = True

        self.window.append((pid, sim, is_match))

        # 1. State: PENDING
        if self.state == VerificationState.PENDING:
            # Cari kandidat pemain yang memiliki frekuensi kemunculan >= min_matches
            player_counts = {}
            for p, s, m in self.window:
                if p is not None and m:
                    player_counts[p] = player_counts.get(p, 0) + 1

            # Evaluasi apakah ada kandidat yang lolos verifikasi awal
            verified_candidate = None
            best_mean_sim = 0.0
            for candidate_id, count in player_counts.items():
                if count >= self.min_matches:
                    sims = [s for p, s, m in self.window if p == candidate_id]
                    mean_sim = float(np.mean(sims)) if sims else 0.0
                    if mean_sim >= self.min_similarity and mean_sim > best_mean_sim:
                        verified_candidate = candidate_id
                        best_mean_sim = mean_sim

            if verified_candidate is not None:
                self.state = VerificationState.VERIFIED
                self.verified_player_id = verified_candidate
                self.verified_similarity = best_mean_sim
                self.switch_candidate_id = None
                self.switch_streak_count = 0
                return self.state

            # Cek jika mayoritas hasil jendela adalah UNKNOWN (None)
            unknown_count = sum(1 for p, _, _ in self.window if p is None)
            if unknown_count >= self.min_matches and len(self.window) >= self.min_matches:
                self.state = VerificationState.UNKNOWN
                self.verified_player_id = None
                self.verified_similarity = 0.0
                return self.state

        # 2. State: VERIFIED
        elif self.state == VerificationState.VERIFIED:
            current_id = self.verified_player_id

            if pid != current_id:
                # Terjadi pembacaan yang berbeda (bisa noise atau pergantian subjek)
                if pid == self.switch_candidate_id:
                    self.switch_streak_count += 1
                else:
                    self.switch_candidate_id = pid
                    self.switch_streak_count = 1

                # Pergantian identitas hanya terjadi jika didukung bukti berturut-turut (histeresis)
                if self.switch_streak_count >= self.switch_streak:
                    if self.switch_candidate_id is not None:
                        cand_sims = [s for p, s, _ in self.window if p == self.switch_candidate_id]
                        mean_cand_sim = float(np.mean(cand_sims)) if cand_sims else 0.0
                        if mean_cand_sim >= self.min_similarity:
                            self.verified_player_id = self.switch_candidate_id
                            self.verified_similarity = mean_cand_sim
                            self.state = VerificationState.VERIFIED
                    else:
                        # Runtunan unknown yang konsisten mengubah status menjadi UNKNOWN
                        self.verified_player_id = None
                        self.verified_similarity = 0.0
                        self.state = VerificationState.UNKNOWN

                    self.switch_candidate_id = None
                    self.switch_streak_count = 0
            else:
                # Pembacaan konsisten dengan identitas saat ini -> reset streak pergantian
                self.switch_candidate_id = None
                self.switch_streak_count = 0
                sims = [s for p, s, _ in self.window if p == current_id]
                if sims:
                    self.verified_similarity = float(np.mean(sims))

        # 3. State: UNKNOWN
        elif self.state == VerificationState.UNKNOWN:
            player_counts = {}
            for p, s, m in self.window:
                if p is not None and m:
                    player_counts[p] = player_counts.get(p, 0) + 1

            for candidate_id, count in player_counts.items():
                if count >= self.min_matches:
                    sims = [s for p, s, _ in self.window if p == candidate_id]
                    mean_sim = float(np.mean(sims)) if sims else 0.0
                    if mean_sim >= self.min_similarity:
                        self.state = VerificationState.VERIFIED
                        self.verified_player_id = candidate_id
                        self.verified_similarity = mean_sim
                        self.switch_candidate_id = None
                        self.switch_streak_count = 0
                        break

        return self.state

    def reset(self) -> None:
        """Mereset status verifikator ke kondisi awal PENDING."""
        self.window.clear()
        self.state = VerificationState.PENDING
        self.verified_player_id = None
        self.verified_similarity = 0.0
        self.switch_candidate_id = None
        self.switch_streak_count = 0
