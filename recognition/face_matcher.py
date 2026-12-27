from dataclasses import dataclass
from typing import Optional, List, Tuple
import numpy as np

from database.player_database import PlayerDatabase
from config import RECOGNITION_THRESHOLD, DUPLICATE_FACE_THRESHOLD


@dataclass
class MatchResult:
    """Hasil pencocokan embedding wajah terhadap database pemain."""
    player_id: Optional[str]
    similarity: float
    is_match: bool
    debug_best_player_id: Optional[str] = None
    debug_best_similarity: float = 0.0


class FaceMatcher:
    """Kelas untuk membandingkan vektor embedding wajah dengan basis data pemain."""

    def __init__(
        self,
        database: Optional[PlayerDatabase] = None,
        recognition_threshold: Optional[float] = None,
        duplicate_face_threshold: Optional[float] = None,
    ):
        self.database = database if database is not None else PlayerDatabase()
        self.recognition_threshold = (
            recognition_threshold
            if recognition_threshold is not None
            else RECOGNITION_THRESHOLD
        )
        self.duplicate_face_threshold = (
            duplicate_face_threshold
            if duplicate_face_threshold is not None
            else DUPLICATE_FACE_THRESHOLD
        )

        self.embedding_matrix: np.ndarray = np.empty((0, 0), dtype=np.float32)
        self.player_ids: List[str] = []
        self._player_indices: dict[str, List[int]] = {}

        self.reload()

    def reload(self) -> None:
        """Memuat ulang seluruh embeddings dari database ke dalam memori cache."""
        matrix, player_ids = self.database.load_all_embeddings()

        if matrix.shape[0] > 0:
            # Pastikan setiap baris ternormalisasi L2
            norms = np.linalg.norm(matrix, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            self.embedding_matrix = (matrix / norms).astype(np.float32)
            self.player_ids = player_ids

            # Buat indeks per player_id untuk pengelompokan skor
            self._player_indices = {}
            for idx, pid in enumerate(player_ids):
                if pid not in self._player_indices:
                    self._player_indices[pid] = []
                self._player_indices[pid].append(idx)
        else:
            self.embedding_matrix = np.empty((0, 0), dtype=np.float32)
            self.player_ids = []
            self._player_indices = {}

    def match(self, embedding: np.ndarray) -> MatchResult:
        """Mencocokkan satu vektor embedding query dengan database.

        Args:
            embedding: Vektor fitur 1D (atau 2D 1xD) berdimensi D.

        Returns:
            MatchResult berisi player_id jika similarity >= threshold, atau None (Unknown).
        """
        if (
            embedding is None
            or self.embedding_matrix.shape[0] == 0
            or len(self.player_ids) == 0
        ):
            return MatchResult(
                player_id=None,
                similarity=0.0,
                is_match=False,
                debug_best_player_id=None,
                debug_best_similarity=0.0,
            )

        query = np.asarray(embedding, dtype=np.float32).flatten()
        if query.shape[0] == 0:
            return MatchResult(
                player_id=None,
                similarity=0.0,
                is_match=False,
                debug_best_player_id=None,
                debug_best_similarity=0.0,
            )

        # Normalisasi query vector
        norm = float(np.linalg.norm(query))
        if norm == 0.0 or not np.isfinite(norm):
            return MatchResult(
                player_id=None,
                similarity=0.0,
                is_match=False,
                debug_best_player_id=None,
                debug_best_similarity=0.0,
            )
        query = query / norm

        # Hitung kemiripan kosinus dengan seluruh baris matriks
        row_sims = np.dot(self.embedding_matrix, query)

        best_player_id: Optional[str] = None
        best_similarity: float = -1.0

        # Skor per pemain adalah nilai maksimum dari embedding milik pemain tersebut
        for pid, indices in self._player_indices.items():
            player_max_sim = float(np.max(row_sims[indices]))
            if player_max_sim > best_similarity:
                best_similarity = player_max_sim
                best_player_id = pid

        if best_player_id is None or best_similarity < 0.0:
            return MatchResult(
                player_id=None,
                similarity=0.0,
                is_match=False,
                debug_best_player_id=None,
                debug_best_similarity=0.0,
            )

        is_match = best_similarity >= self.recognition_threshold

        return MatchResult(
            player_id=best_player_id if is_match else None,
            similarity=best_similarity,
            is_match=is_match,
            debug_best_player_id=best_player_id,
            debug_best_similarity=best_similarity,
        )

    def find_duplicate_face(
        self,
        embeddings: np.ndarray,
        threshold: Optional[float] = None,
    ) -> Optional[Tuple[str, float]]:
        """Mengecek apakah salah satu embedding query sudah terdaftar pada database.

        Args:
            embeddings: Vektor 1D (1 x D) atau 2D (N x D) berisi sampel embedding.
            threshold: Batas kemiripan duplikasi (jika None, gunakan default config).

        Returns:
            Tuple (player_id, highest_similarity) jika ditemukan duplikasi, atau None.
        """
        if threshold is None:
            threshold = self.duplicate_face_threshold

        if (
            embeddings is None
            or self.embedding_matrix.shape[0] == 0
            or len(self.player_ids) == 0
        ):
            return None

        embs = np.asarray(embeddings, dtype=np.float32)
        if embs.ndim == 1:
            embs = embs.reshape(1, -1)
        elif embs.ndim != 2 or embs.shape[0] == 0:
            return None

        # Normalisasi query embeddings
        norms = np.linalg.norm(embs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        embs = embs / norms

        # Hitung dot product matriks (K, D) x (D, M) -> (K, M)
        sim_matrix = np.dot(embs, self.embedding_matrix.T)

        max_idx = int(np.argmax(sim_matrix))
        k_idx, m_idx = np.unravel_index(max_idx, sim_matrix.shape)
        highest_sim = float(sim_matrix[k_idx, m_idx])
        matched_player_id = self.player_ids[m_idx]

        if highest_sim >= threshold:
            return matched_player_id, highest_sim

        return None
