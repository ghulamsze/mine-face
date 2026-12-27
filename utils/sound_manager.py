import os
from pathlib import Path
import random
from config import ASSETS_DIR


class SoundManager:
    """Pengelola audio efek suara bertema Minecraft Vanilla.
    
    Menggunakan pygame.mixer untuk pemutaran MP3 murni yang ringan,
    bebas log FFmpeg, dan mendukung tumpang tindih suara (overlapping sound).
    """
    _instance = None

    def __init__(self):
        # Lazy import pygame so app window & camera open before SDL mixer initializes
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame

        self._pygame = pygame
        pygame.mixer.init()
        self.muted = False
        self._sounds: dict = {}
        self._init_sounds()

    @classmethod
    def get(cls) -> "SoundManager":
        if cls._instance is None:
            cls._instance = SoundManager()
        return cls._instance

    def _init_sounds(self):
        audio_dir = ASSETS_DIR / "audio"

        sounds = {
            "click": "click.mp3",
            "orb": "orb.mp3",
            "levelup": "levelup.mp3",
            "pop": "pop.mp3",
            "hurt1": "hurt1.ogg",
            "hurt2": "hurt2.ogg",
            "hurt3": "hurt3.ogg",
            "deny": "deny.ogg",
            "drop1": "drop1.ogg",
            "drop2": "drop2.ogg",
            "drop3": "drop3.ogg",
            "pickup": "pickup.ogg",
        }

        for name, filename in sounds.items():
            file_path = audio_dir / filename
            if file_path.exists():
                try:
                    self._sounds[name] = self._pygame.mixer.Sound(str(file_path))
                except Exception as e:
                    print(f"[SoundManager] Gagal memuat {filename}: {e}")

    def set_muted(self, muted: bool):
        self.muted = bool(muted)

    def play(self, sound_name: str, volume: float = 0.8):
        """Memutar suara sesuai nama kunci ('click', 'orb', 'levelup', 'pop')."""
        if self.muted:
            return
        sound = self._sounds.get(sound_name)
        if sound:
            sound.set_volume(volume)
            sound.play()  # Memutar suara secara asinkron tanpa menahan program

    def play_click(self):
        self.play("click", 0.75)

    def play_orb(self):
        self.play("orb", 0.85)

    def play_levelup(self):
        self.play("levelup", 0.90)

    def play_pop(self):
        self.play("pop", 0.80)

    def play_hurt(self):
        """Memutar suara hurt vanilla Minecraft secara acak (hit1..hit3)."""
        available = [k for k in ("hurt1", "hurt2", "hurt3") if k in self._sounds]
        if available:
            self.play(random.choice(available), 0.90)
        else:
            self.play_pop()

    def play_deny(self):
        """Plays vanilla Minecraft rejection sound (Villager No)."""
        if "deny" in self._sounds:
            self.play("deny", 0.90)
        else:
            self.play_pop()

    def play_drop(self):
        """Plays official vanilla Minecraft item drop sound."""
        available = [k for k in ("drop1", "drop2", "drop3") if k in self._sounds]
        if available:
            self.play(random.choice(available), 0.90)
        else:
            self.play_pop()

    def play_pickup(self):
        """Plays official vanilla Minecraft item pickup pop sound."""
        if "pickup" in self._sounds:
            self.play("pickup", 0.85)
        else:
            self.play_pop()