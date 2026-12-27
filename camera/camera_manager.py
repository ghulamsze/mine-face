import cv2
import threading
import time

from config import CAMERA_WIDTH, CAMERA_HEIGHT, CAMERA_FPS, CAMERA_MIRROR


class CameraManager:
    """Mengelola pengambilan frame dari kamera native dengan dukungan switch & auto-reconnect."""

    def __init__(self, source=0, width=CAMERA_WIDTH, height=CAMERA_HEIGHT, fps=CAMERA_FPS, mirror=CAMERA_MIRROR):
        self.source = int(source) if isinstance(source, (int, str)) and str(source).isdigit() else source
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.mirror = bool(mirror)
        self.cap = None
        self.frame = None
        self.frame_id = 0
        self.running = False
        self.lock = threading.Lock()
        self._cap_lock = threading.Lock()
        self.connected = False
        self.thread = None

    def _open_capture(self, index):
        """Membuka kamera native dengan DirectShow lalu fallback ke backend default."""
        for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY):
            cap = cv2.VideoCapture(index, backend)
            if not cap.isOpened():
                cap.release()
                continue

            # MJPG + 640x480 + buffersize=1 mencegah bottleneck YUY2 10-15fps pada Windows
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_FPS, self.fps)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            ret, frame = cap.read()
            if ret and frame is not None:
                if self.mirror:
                    frame = cv2.flip(frame, 1)
                return cap, frame
            cap.release()
        return None, None

    def start(self):
        cap, frame = self._open_capture(self.source)
        if cap is None and self.source != 0:
            # Fallback ke indeks 0 jika indeks tersimpan sebelumnya sudah dicabut
            cap, frame = self._open_capture(0)
            if cap is not None:
                self.source = 0

        if cap is None:
            print(f"[CameraManager] Gagal membuka kamera native pada indeks {self.source}.")
            self.connected = False
            return False

        with self._cap_lock:
            self.cap = cap
        self.connected = True
        self.running = True

        with self.lock:
            self.frame = frame
            self.frame_id = 1

        actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"[CameraManager] Kamera native terhubung (Indeks {self.source}, {actual_w}x{actual_h})")
        self.thread = threading.Thread(target=self._reader_loop, daemon=True)
        self.thread.start()
        return True

    def switch_source(self, new_source: int) -> bool:
        """Ganti kamera secara live (mis. native #0 <-> webcam eksternal #1)."""
        target = max(0, int(new_source))
        if target == self.source and self.connected:
            return True

        with self._cap_lock:
            old_cap = self.cap
            self.cap = None
            if old_cap is not None:
                old_cap.release()

            new_cap, frame = self._open_capture(target)
            if new_cap is None:
                # Pulihkan kamera sebelumnya agar aplikasi tidak mati
                fallback_cap, fallback_frame = self._open_capture(self.source)
                self.cap = fallback_cap
                self.connected = fallback_cap is not None
                if fallback_frame is not None:
                    with self.lock:
                        self.frame = fallback_frame
                        self.frame_id += 1
                return False

            self.source = target
            self.cap = new_cap
            self.connected = True
            with self.lock:
                self.frame = frame
                self.frame_id += 1
            print(f"[CameraManager] Beralih ke kamera indeks {target}")
            return True

    def _reader_loop(self):
        fail_streak = 0
        while self.running:
            with self._cap_lock:
                cap = self.cap
                if cap is None or not cap.isOpened():
                    ret, frame = False, None
                else:
                    ret, frame = cap.read()

            if not ret or frame is None:
                fail_streak += 1
                if fail_streak >= 30:
                    self.connected = False
                    # Coba reconnect otomatis tiap ~0.8 detik
                    time.sleep(0.5)
                    if not self.running:
                        break
                    with self._cap_lock:
                        if self.cap is not None:
                            self.cap.release()
                            self.cap = None
                        new_cap, new_frame = self._open_capture(self.source)
                        if new_cap is not None:
                            self.cap = new_cap
                            self.connected = True
                            fail_streak = 0
                            with self.lock:
                                self.frame = new_frame
                                self.frame_id += 1
                            print(f"[CameraManager] Reconnect berhasil (Indeks {self.source})")
                else:
                    time.sleep(0.015)
                continue

            fail_streak = 0
            if self.mirror:
                frame = cv2.flip(frame, 1)

            with self.lock:
                self.frame = frame
                self.frame_id += 1
                self.connected = True

    def set_mirror(self, enabled: bool):
        self.mirror = bool(enabled)

    def get_latest(self):
        """Mengembalikan (frame_id, frame) tanpa copy untuk pipeline read-only."""
        with self.lock:
            return self.frame_id, self.frame

    def get_frame(self):
        with self.lock:
            if self.frame is None:
                return None
            return self.frame.copy()

    def is_connected(self):
        return self.connected

    def stop(self):
        self.running = False
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=0.8)
        self.thread = None
        with self._cap_lock:
            if self.cap is not None:
                self.cap.release()
                self.cap = None
        with self.lock:
            self.frame = None
        self.connected = False
