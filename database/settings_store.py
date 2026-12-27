import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Optional

from config import (
    BASE_WIDTH,
    BASE_HEIGHT,
    CAMERA_SOURCE,
    CAMERA_MIRROR,
    AUTO_FLASH_ENABLED,
    FLASH_STRENGTH_DEFAULT,
    AUTO_BRIGHTNESS_ENABLED,
    BRIGHTNESS_LEVEL_DEFAULT,
)


VALID_ASPECT_RATIOS = (
    "native",
    "9:16",
    "16:9",
    "4:3",
    "3:4",
    "1:1",
    "4:5",
    "2:3",
    "free",
)

DEFAULT_SETTINGS = {
    "camera_index": int(CAMERA_SOURCE) if isinstance(CAMERA_SOURCE, int) else 0,
    "mirror": bool(CAMERA_MIRROR),
    "auto_flash": bool(AUTO_FLASH_ENABLED),
    "manual_flash": False,
    "flash_color": "white",
    "flash_strength": int(FLASH_STRENGTH_DEFAULT),
    "auto_brightness": bool(AUTO_BRIGHTNESS_ENABLED),
    "brightness_level": int(BRIGHTNESS_LEVEL_DEFAULT),
    "show_nametags": True,
    "show_hud": True,
    "show_scoreboard": True,
    "auto_present": False,
    "photobooth_auto_save": False,
    "sound_muted": False,
    "aspect_ratio": "native",
    "window_width": int(BASE_WIDTH),
    "window_height": int(BASE_HEIGHT),
}


class SettingsStore:
    """Persistent settings store (database/settings.json) with reset-to-defaults."""

    def __init__(self, database_dir: Optional[Path | str] = None):
        if database_dir is None:
            from config import DATABASE_DIR
            self.database_dir = Path(DATABASE_DIR)
        else:
            self.database_dir = Path(database_dir)

        self.file_path = self.database_dir / "settings.json"
        self._lock = threading.Lock()
        self.database_dir.mkdir(parents=True, exist_ok=True)
        self._data = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> dict:
        with self._lock:
            merged = dict(DEFAULT_SETTINGS)
            if self.file_path.exists():
                try:
                    raw = self.file_path.read_text(encoding="utf-8").strip()
                    loaded = json.loads(raw) if raw else {}
                    if isinstance(loaded, dict):
                        for key, default_val in DEFAULT_SETTINGS.items():
                            if key in loaded:
                                val = loaded[key]
                                if isinstance(default_val, bool):
                                    merged[key] = bool(val)
                                elif isinstance(default_val, int):
                                    merged[key] = int(val)
                                else:
                                    merged[key] = str(val)
                except Exception:
                    pass

            merged["flash_strength"] = max(0, min(100, int(merged["flash_strength"])))
            merged["brightness_level"] = max(0, min(100, int(merged["brightness_level"])))
            merged["camera_index"] = max(0, int(merged["camera_index"]))
            merged["window_width"] = max(360, min(1920, int(merged["window_width"])))
            merged["window_height"] = max(420, min(1200, int(merged["window_height"])))
            if merged["aspect_ratio"] not in VALID_ASPECT_RATIOS:
                merged["aspect_ratio"] = "native"
            self._data = merged
            return dict(self._data)

    def get_all(self) -> dict:
        with self._lock:
            return dict(self._data)

    def update(self, **kwargs) -> dict:
        with self._lock:
            changed = False
            for k, v in kwargs.items():
                if k in DEFAULT_SETTINGS and self._data.get(k) != v:
                    self._data[k] = v
                    changed = True
            if changed:
                self._save_unlocked()
            return dict(self._data)

    def reset_defaults(self) -> dict:
        with self._lock:
            self._data = dict(DEFAULT_SETTINGS)
            self._save_unlocked()
            return dict(self._data)

    def _save_unlocked(self) -> None:
        tmp = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.database_dir,
            delete=False,
        )
        tmp_path = Path(tmp.name)
        try:
            json.dump(self._data, tmp, indent=2, ensure_ascii=False)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp_path, self.file_path)
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise
