from pathlib import Path

from PIL import ImageFont


class FontManager:

    def __init__(self, font_dir):

        self.font_dir = Path(
            font_dir
        )

        self.font_path = (
            self._find_font()
        )

        self.cache = {}

    def _find_font(self):

        if not self.font_dir.exists():
            return None

        for path in self.font_dir.iterdir():

            if path.suffix.lower() in (
                ".ttf",
                ".otf"
            ):
                return path

        return None

    def get(self, size):

        if self.font_path is None:
            return None

        size = int(size)

        if size not in self.cache:

            try:

                self.cache[size] = (
                    ImageFont.truetype(
                        str(
                            self.font_path
                        ),
                        size
                    )
                )

            except Exception:

                return None

        return self.cache[size]