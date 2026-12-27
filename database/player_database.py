import os
import json
import shutil
import tempfile
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Tuple
import numpy as np


class DatabaseError(Exception):
    """Base exception class untuk semua error database."""
    pass


class DuplicateNimError(DatabaseError):
    """Exception yang dilempar saat NIM sudah ada dalam database."""
    pass


class CorruptDatabaseError(DatabaseError):
    """Exception yang dilempar saat format JSON database corrupt."""
    pass


@dataclass
class Player:
    player_id: str
    name: str
    nim: str
    created_at: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Player":
        return cls(
            player_id=data["player_id"],
            name=data.get("name", data.get("nama", "")),
            nim=data["nim"],
            created_at=data.get("created_at", "")
        )


class PlayerDatabase:
    def __init__(self, database_dir: Optional[Path | str] = None):
        if database_dir is None:
            from config import DATABASE_DIR
            self.database_dir = Path(DATABASE_DIR)
        else:
            self.database_dir = Path(database_dir)

        self.db_file = self.database_dir / "players.json"
        self.embeddings_dir = self.database_dir / "embeddings"

        self.players: dict[str, Player] = {}
        self.next_id_counter: int = 1

        self._ensure_dirs()
        self.load()

    def _ensure_dirs(self) -> None:
        self.database_dir.mkdir(parents=True, exist_ok=True)
        self.embeddings_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _parse_id_num(player_id: str) -> int:
        pid = (player_id or "").strip()
        if pid.startswith("P") and pid[1:].isdigit():
            return int(pid[1:])
        return 0

    def _recompute_next_id_counter(self) -> int:
        max_id_num = max(
            (self._parse_id_num(pid) for pid in self.players.keys()),
            default=0,
        )
        return max_id_num + 1

    def _atomic_write_json(self, file_path: Path, data: dict) -> None:
        temp_file = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.database_dir,
            delete=False
        )
        temp_path = Path(temp_file.name)
        try:
            json.dump(data, temp_file, indent=2, ensure_ascii=False)
            temp_file.flush()
            os.fsync(temp_file.fileno())
            temp_file.close()
            os.replace(temp_path, file_path)
        except Exception:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            raise

    def _atomic_write_npy(self, file_path: Path, array: np.ndarray) -> None:
        temp_file = tempfile.NamedTemporaryFile(
            suffix=".npy",
            dir=self.embeddings_dir,
            delete=False
        )
        temp_path = Path(temp_file.name)
        temp_file.close()
        try:
            np.save(temp_path, array)
            os.replace(temp_path, file_path)
        except Exception:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            raise

    def load(self) -> None:
        if not self.db_file.exists():
            self.players = {}
            self.next_id_counter = 1
            return

        try:
            with open(self.db_file, "r", encoding="utf-8") as f:
                raw_content = f.read()
                if not raw_content.strip():
                    self.players = {}
                    self.next_id_counter = 1
                    return
                data = json.loads(raw_content)
        except Exception as e:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = self.database_dir / f"players.json.corrupt.{timestamp}"
            try:
                shutil.copy2(self.db_file, backup_file)
            except Exception:
                pass
            raise CorruptDatabaseError(
                f"File database corrupt: {e}. Backup dibuat di {backup_file}"
            ) from e

        self.players = {}

        if isinstance(data, list):
            for item in data:
                player = Player.from_dict(item)
                self.players[player.player_id] = player
            self.next_id_counter = self._recompute_next_id_counter()
        elif isinstance(data, dict):
            players_list = data.get("players", [])
            for item in players_list:
                player = Player.from_dict(item)
                self.players[player.player_id] = player

            self.next_id_counter = self._recompute_next_id_counter()
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = self.database_dir / f"players.json.corrupt.{timestamp}"
            try:
                shutil.copy2(self.db_file, backup_file)
            except Exception:
                pass
            raise CorruptDatabaseError(
                f"Format database tidak valid. Backup dibuat di {backup_file}"
            )

    def save(self) -> None:
        self.next_id_counter = self._recompute_next_id_counter()
        ordered_players = self.list_players()
        data = {
            "next_id_counter": self.next_id_counter,
            "players": [p.to_dict() for p in ordered_players]
        }
        self._atomic_write_json(self.db_file, data)

    def nim_exists(self, nim: str) -> bool:
        if nim is None:
            return False
        clean_nim = nim.strip()
        return any(p.nim == clean_nim for p in self.players.values())

    def create_player(self, name: str, nim: str) -> Player:
        if name is None or nim is None:
            raise ValueError("Nama dan NIM tidak boleh kosong.")
        clean_name = name.strip()
        clean_nim = nim.strip()
        if not clean_name:
            raise ValueError("Name cannot be empty.")
        if not clean_nim:
            raise ValueError("NIM cannot be empty.")
        if not clean_nim.isdigit():
            raise ValueError("NIM must contain numbers only.")

        if self.nim_exists(clean_nim):
            raise DuplicateNimError(f"NIM '{clean_nim}' is already registered.")

        next_num = self._recompute_next_id_counter()
        player_id = f"P{next_num:04d}"
        self.next_id_counter = next_num + 1
        created_at = datetime.now().isoformat()

        player = Player(
            player_id=player_id,
            name=clean_name,
            nim=clean_nim,
            created_at=created_at
        )
        self.players[player_id] = player
        self.save()
        return player

    def get_by_id(self, player_id: str) -> Optional[Player]:
        if not player_id:
            return None
        return self.players.get(player_id.strip())

    def get_by_nim(self, nim: str) -> Optional[Player]:
        if not nim:
            return None
        clean_nim = nim.strip()
        for player in self.players.values():
            if player.nim == clean_nim:
                return player
        return None

    def list_players(self) -> List[Player]:
        return sorted(
            self.players.values(),
            key=lambda p: (self._parse_id_num(p.player_id), p.player_id),
        )

    def update_player(self, player_id: str, name: str, nim: str) -> Player:
        if not player_id or player_id.strip() not in self.players:
            raise ValueError("Player not found.")
        clean_id = player_id.strip()
        clean_name = (name or "").strip()
        clean_nim = (nim or "").strip()
        if not clean_name:
            raise ValueError("Name cannot be empty.")
        if not clean_nim:
            raise ValueError("NIM cannot be empty.")
        if not clean_nim.isdigit():
            raise ValueError("NIM must contain numbers only.")
        for pid, p in self.players.items():
            if pid != clean_id and p.nim == clean_nim:
                raise DuplicateNimError(f"NIM '{clean_nim}' is already registered.")
        player = self.players[clean_id]
        player.name = clean_name
        player.nim = clean_nim
        self.save()
        return player

    def delete_player(self, player_id: str) -> bool:
        if not player_id:
            return False
        clean_id = player_id.strip()
        if clean_id not in self.players:
            return False

        del self.players[clean_id]
        self.next_id_counter = self._recompute_next_id_counter()
        self.save()

        # Hapus file embeddings terkait jika ada
        emb_path = self.embeddings_dir / f"{clean_id}.npy"
        if emb_path.exists():
            try:
                emb_path.unlink()
            except OSError:
                pass

        return True

    def save_embeddings(self, player_id: str, embeddings: np.ndarray) -> Path:
        if not player_id:
            raise ValueError("player_id tidak boleh kosong.")
        clean_id = player_id.strip()

        if not isinstance(embeddings, np.ndarray):
            raise TypeError("Embeddings harus bertipe numpy.ndarray.")

        if embeddings.ndim == 1:
            embeddings = embeddings.reshape(1, -1)
        elif embeddings.ndim != 2:
            raise ValueError(
                f"Embeddings harus berdimensi 2 (N x D), didapat dimensi {embeddings.ndim}."
            )

        if embeddings.shape[0] == 0:
            raise ValueError("Embeddings tidak boleh kosong (N > 0).")

        emb_float32 = embeddings.astype(np.float32, copy=False)
        target_file = self.embeddings_dir / f"{clean_id}.npy"
        self._atomic_write_npy(target_file, emb_float32)
        return target_file

    def load_embeddings(self, player_id: str) -> Optional[np.ndarray]:
        if not player_id:
            return None
        clean_id = player_id.strip()
        target_file = self.embeddings_dir / f"{clean_id}.npy"
        if not target_file.exists():
            return None
        try:
            arr = np.load(target_file)
            return arr.astype(np.float32, copy=False)
        except Exception as e:
            raise DatabaseError(f"Gagal memuat embeddings untuk {clean_id}: {e}") from e

    def count_embeddings(self, player_id: str) -> int:
        arr = self.load_embeddings(player_id)
        if arr is None:
            return 0
        return arr.shape[0]

    def load_all_embeddings(self) -> Tuple[np.ndarray, List[str]]:
        all_matrices = []
        player_ids = []

        for player_id in self.players.keys():
            emb = self.load_embeddings(player_id)
            if emb is not None and emb.shape[0] > 0:
                all_matrices.append(emb)
                player_ids.extend([player_id] * emb.shape[0])

        if not all_matrices:
            return np.empty((0, 0), dtype=np.float32), []

        stacked_matrix = np.vstack(all_matrices).astype(np.float32)
        return stacked_matrix, player_ids
